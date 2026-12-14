"""Envio automático do relatório: WhatsApp com link seguro e e-mail com o PDF anexo.

O link é assinado com a SECRET_KEY (não fica em tabela) e vale DIAS_LINK dias.
O worker chama enviar_devidos() a cada 5 min (ensure_lwk_saude_alertas_schedule).
"""
import logging
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.utils import timezone

from .models import PERIODICIDADES, TIPOS_MEDICAO, ContatoAlerta, DestinoAlerta, EnvioRelatorio, PessoaMonitorada

logger = logging.getLogger(__name__)

DIAS_PERIODO = {"diario": 1, "semanal": 7, "mensal": 30}
NOME_PERIODICIDADE = dict(PERIODICIDADES)
DIAS_SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
INDICADORES = frozenset(chave for chave, _ in TIPOS_MEDICAO)
MAX_ENVIOS_POR_PESSOA = 5
DIAS_LINK = 7
SAL_LINK = "lwk_saude.relatorio_link"


# --- Agenda ------------------------------------------------------------------------------

def calcular_proximo(envio: EnvioRelatorio, depois=None):
    """Próximo horário de envio (no fuso da conta) estritamente depois de `depois`."""
    depois = depois or timezone.now()
    fuso = timezone.get_current_timezone()
    local = timezone.localtime(depois, fuso)
    for soma in range(0, 400):
        dia = local.date() + timedelta(days=soma)
        if envio.periodicidade == "semanal" and dia.weekday() != envio.dia_semana:
            continue
        if envio.periodicidade == "mensal" and dia.day != envio.dia_mes:
            continue
        momento = timezone.make_aware(datetime.combine(dia, envio.hora), fuso)
        if momento > depois:
            return momento
    return None


def descricao_agenda(envio: EnvioRelatorio) -> str:
    hora = envio.hora.strftime("%H:%M")
    if envio.periodicidade == "diario":
        return f"Todo dia às {hora}"
    if envio.periodicidade == "semanal":
        return f"Toda {DIAS_SEMANA[envio.dia_semana]} às {hora}"
    return f"Todo dia {envio.dia_mes} às {hora}"


def envio_dict(envio: EnvioRelatorio) -> dict:
    return {
        "id": envio.id,
        "pessoa_id": envio.pessoa_id,
        "ativo": envio.ativo,
        "periodicidade": envio.periodicidade,
        "dia_semana": envio.dia_semana,
        "dia_mes": envio.dia_mes,
        "hora": envio.hora.strftime("%H:%M"),
        "contatos": list(envio.contatos or []),
        "por_whatsapp": envio.por_whatsapp,
        "por_email": envio.por_email,
        "indicadores": list(envio.indicadores or []),
        "agenda": descricao_agenda(envio),
        "proximo_envio": envio.proximo_envio.isoformat() if envio.proximo_envio else None,
        "ultimo_envio": envio.ultimo_envio.isoformat() if envio.ultimo_envio else None,
        "ultimo_resultado": list(envio.ultimo_resultado or []),
    }


def aplicar_envio(envio: EnvioRelatorio, dados) -> str | None:
    """Valida e copia os dados do painel. Devolve a mensagem de erro ou None."""
    if not isinstance(dados, dict):
        return "Dados inválidos."
    if envio.pk is None and EnvioRelatorio.objects.filter(pessoa=envio.pessoa).count() >= MAX_ENVIOS_POR_PESSOA:
        return f"Cada pessoa pode ter até {MAX_ENVIOS_POR_PESSOA} envios automáticos."
    periodicidade = dados.get("periodicidade", envio.periodicidade)
    if periodicidade not in DIAS_PERIODO:
        return "Escolha diário, semanal ou mensal."
    try:
        dia_semana = int(dados.get("dia_semana", envio.dia_semana))
        dia_mes = int(dados.get("dia_mes", envio.dia_mes))
    except (TypeError, ValueError):
        return "Dia inválido."
    if not 0 <= dia_semana <= 6:
        return "Dia da semana inválido."
    if not 1 <= dia_mes <= 28:
        return "No envio mensal, escolha um dia de 1 a 28."
    bruta = dados.get("hora", envio.hora.strftime("%H:%M") if envio.hora else "08:00")
    try:
        hora = time.fromisoformat(str(bruta)[:5])
    except ValueError:
        return "Horário inválido."
    contatos = dados.get("contatos", envio.contatos)
    if not isinstance(contatos, list) or not contatos:
        return "Escolha pelo menos um contato."
    try:
        contatos = sorted({int(c) for c in contatos})
    except (TypeError, ValueError):
        return "Contato inválido."
    # Só contatos de alerta desta pessoa.
    da_pessoa = set(DestinoAlerta.objects.filter(pessoa=envio.pessoa).values_list("contato_id", flat=True))
    if not set(contatos) <= da_pessoa:
        return "Escolha só contatos de alerta desta pessoa."
    por_whatsapp = dados.get("por_whatsapp", envio.por_whatsapp) is True
    por_email = dados.get("por_email", envio.por_email) is True
    if not por_whatsapp and not por_email:
        return "Escolha WhatsApp, e-mail ou os dois."
    indicadores = dados.get("indicadores", envio.indicadores)
    if not isinstance(indicadores, list) or any(i not in INDICADORES for i in indicadores):
        return "Indicador inválido."
    envio.periodicidade = periodicidade
    envio.dia_semana = dia_semana
    envio.dia_mes = dia_mes
    envio.hora = hora
    envio.contatos = contatos
    envio.por_whatsapp = por_whatsapp
    envio.por_email = por_email
    envio.indicadores = [chave for chave, _ in TIPOS_MEDICAO if chave in indicadores]
    if "ativo" in dados:
        envio.ativo = dados.get("ativo") is True
    envio.proximo_envio = calcular_proximo(envio) if envio.ativo else None
    return None


# --- Link seguro -------------------------------------------------------------------------

def criar_link(loja, pessoa, desde, ate, dias: int, indicadores) -> str:
    token = signing.dumps(
        {"l": loja.id, "p": pessoa.id, "d": desde.isoformat(), "a": ate.isoformat(), "n": dias, "i": list(indicadores or [])},
        salt=SAL_LINK,
        compress=True,
    )
    base = getattr(settings, "API_BASE_URL", "").rstrip("/") or "https://api.lwksistemas.com.br"
    return f"{base}/api/lwk-saude/relatorio/{token}/"


def ler_link(token: str) -> dict | None:
    """Dados do link, ou None se foi alterado ou venceu."""
    try:
        return signing.loads(token, salt=SAL_LINK, max_age=timedelta(days=DIAS_LINK))
    except signing.BadSignature:
        return None


# --- Envio -------------------------------------------------------------------------------

def _periodo(envio: EnvioRelatorio, agora):
    dias = DIAS_PERIODO[envio.periodicidade]
    return dias, agora - timedelta(days=dias), agora


def _enviar_email_pdf(email: str, assunto: str, texto: str, pdf: bytes, nome_arquivo: str, html: str | None = None) -> tuple[bool, str]:
    try:
        from core.email_delivery import create_email_multipart, send_prepared

        from core.email_sync_context import email_sync_only

        msg = create_email_multipart(assunto, texto, [email], html=html)
        msg.attach(nome_arquivo, pdf, "application/pdf")
        marca = email_sync_only.set(True)
        try:
            send_prepared(msg, fail_silently=False)
        finally:
            email_sync_only.reset(marca)
        return True, ""
    except Exception as exc:
        logger.warning("LWK Saúde: relatório por e-mail para %s falhou: %s", email, exc)
        return False, "Falha ao enviar o e-mail."


def _enviar_pdf_whatsapp(config, telefone, pdf: bytes, nome: str, legenda: str, loja, pessoa, desde, ate, dias, indicadores):
    """Manda o PDF como documento no WhatsApp (Evolution aceita o arquivo em base64, sem link público).
    Só a API oficial da Meta exige URL: nesse caso vai o link seguro."""
    import base64

    from .alerta_service import _enviar_whatsapp

    if config is None:
        return False, "WhatsApp não conectado. Conecte em Configurações → WhatsApp."
    try:
        from whatsapp.models import WhatsAppConfig
        from whatsapp.services import _get_provider, _send_whatsapp_document_evolution

        if _get_provider(config) == WhatsAppConfig.PROVIDER_EVOLUTION:
            ok, erro = _send_whatsapp_document_evolution(
                telefone, base64.b64encode(pdf).decode("ascii"), nome, caption=legenda, config=config,
            )
            return bool(ok), erro or ""
    except Exception as exc:
        logger.exception("LWK Saúde: PDF pelo WhatsApp falhou: %s", exc)
        return False, "Falha ao enviar o PDF pelo WhatsApp."
    link = criar_link(loja, pessoa, desde, ate, dias, indicadores)
    return _enviar_whatsapp(config, telefone, f"{legenda}\n\nAbrir o PDF: {link}\nO link vale {DIAS_LINK} dias.")


def enviar(loja, envio: EnvioRelatorio, agora=None) -> list[dict]:
    """Gera o relatório do período e manda para os contatos escolhidos. Devolve o resultado de cada envio."""
    from .alerta_service import _config_whatsapp
    from .relatorio_service import gerar_pdf
    from .resumo_service import resumo_pessoa

    agora = agora or timezone.now()
    pessoa = envio.pessoa
    dias, desde, ate = _periodo(envio, agora)
    contatos = list(ContatoAlerta.objects.filter(id__in=envio.contatos or [], ativo=True).order_by("nome"))
    from .mensagem_service import assunto as assunto_de, construir, html_email, texto_whatsapp
    from .relatorio_service import nome_arquivo

    base = {
        "tipo_relatorio": NOME_PERIODICIDADE[envio.periodicidade],
        "periodo": f"{timezone.localtime(desde):%d/%m/%Y} a {timezone.localtime(ate):%d/%m/%Y}",
    }

    def mensagem(contato):
        # Uma mensagem por contato: "Olá, <nome do contato>!".
        return construir(pessoa, "relatorio", conta=getattr(loja, "nome", ""), extra={**base, "contato": contato.nome})

    envios = []
    com_whatsapp = [c for c in contatos if envio.por_whatsapp and c.whatsapp]
    com_email = [c for c in contatos if envio.por_email and c.email]
    if not com_whatsapp and not com_email:
        return envios
    # Um PDF só para os dois canais.
    pdf = gerar_pdf(loja, pessoa, resumo_pessoa(pessoa, dias, desde, ate), envio.indicadores)
    nome = nome_arquivo(pessoa, desde, ate)

    if com_whatsapp:
        config = _config_whatsapp(loja)
        for c in com_whatsapp:
            legenda = texto_whatsapp(mensagem(c))
            ok, erro = _enviar_pdf_whatsapp(config, c.whatsapp, pdf, nome, legenda, loja, pessoa, desde, ate, dias, envio.indicadores)
            envios.append({"contato": c.nome, "canal": "whatsapp", "ok": ok, "erro": erro})

    for c in com_email:
        m = mensagem(c)
        ok, erro = _enviar_email_pdf(c.email, assunto_de(m, pessoa.nome), texto_whatsapp(m).replace("*", ""), pdf, nome, html_email(m))
        envios.append({"contato": c.nome, "canal": "email", "ok": ok, "erro": erro})
    return envios


def enviar_agora(loja, envio: EnvioRelatorio) -> list[dict]:
    """Botão "Enviar agora" do painel: não muda a agenda."""
    agora = timezone.now()
    envios = enviar(loja, envio, agora)
    envio.ultimo_envio = agora
    envio.ultimo_resultado = envios
    envio.save(update_fields=["ultimo_envio", "ultimo_resultado"])
    return envios


def _enviar_devidos_loja(loja, agora) -> int:
    total = 0
    devidos = EnvioRelatorio.objects.filter(ativo=True, proximo_envio__lte=agora, pessoa__ativo=True).select_related("pessoa")
    for envio in devidos:
        # Duas rodadas ao mesmo tempo não mandam o mesmo relatório duas vezes.
        chave = f"lwk_saude:relatorio:{loja.id}:{envio.id}"
        if not cache.add(chave, 1, 600):
            continue
        try:
            envio.ultimo_resultado = enviar(loja, envio, agora)
            envio.ultimo_envio = agora
            total += 1
        except Exception:
            logger.exception("LWK Saúde: relatório automático falhou loja=%s envio=%s", loja.id, envio.id)
            envio.ultimo_resultado = [{"contato": "", "canal": "", "ok": False, "erro": "Falha ao gerar o relatório."}]
        finally:
            envio.proximo_envio = calcular_proximo(envio, agora)
            envio.save(update_fields=["ultimo_envio", "ultimo_resultado", "proximo_envio"])
            cache.delete(chave)
    return total


def enviar_devidos() -> int:
    """Tarefa do worker: manda os relatórios cujo horário chegou, só nas contas LWK Saúde."""
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude

    agora = timezone.now()
    total = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        try:
            with contexto_da_loja(loja):
                total += _enviar_devidos_loja(loja, agora)
        except Exception:
            logger.exception("LWK Saúde: relatórios automáticos falharam na loja %s", loja.id)
    if total:
        logger.info("LWK Saúde: %d relatório(s) automático(s) enviados", total)
    return total


def pdf_do_link(token: str) -> tuple[bytes, str] | None:
    """(PDF, nome do arquivo) do link seguro (gerado na hora), ou None se o link é inválido, venceu ou a pessoa não existe mais."""
    from datetime import datetime as _dt

    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .permissions import loja_e_saude
    from .relatorio_service import gerar_pdf, nome_arquivo
    from .resumo_service import resumo_pessoa

    dados = ler_link(token)
    if not dados:
        return None
    loja = Loja.objects.select_related("tipo_loja").filter(id=dados.get("l"), is_active=True).first()
    if loja is None or not loja_e_saude(loja):
        return None
    try:
        desde, ate = _dt.fromisoformat(dados["d"]), _dt.fromisoformat(dados["a"])
    except (KeyError, TypeError, ValueError):
        return None
    with contexto_da_loja(loja):
        pessoa = PessoaMonitorada.objects.filter(id=dados.get("p")).first()
        if pessoa is None:
            return None
        pdf = gerar_pdf(loja, pessoa, resumo_pessoa(pessoa, int(dados.get("n") or 7), desde, ate), dados.get("i") or [])
        return pdf, nome_arquivo(pessoa, desde, ate)
