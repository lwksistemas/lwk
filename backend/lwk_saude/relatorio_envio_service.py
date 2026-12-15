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
# "quedas" não é medição: liga a seção de possíveis quedas do PDF.
INDICADORES = frozenset(chave for chave, _ in TIPOS_MEDICAO) | {"quedas"}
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
    envio.indicadores = [chave for chave, _ in TIPOS_MEDICAO if chave in indicadores] + (["quedas"] if "quedas" in indicadores else [])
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


class DocumentoIndisponivel(Exception):
    """O PDF original existe no registro, mas não pôde ser lido (ou não bate com o hash)."""


AVISO_RECONSTRUIDO = "Documento original não armazenado. Esta visualização foi gerada novamente com os dados disponíveis."
PASTA_RELATORIOS = "saude-relatorios"


def _dias(rel) -> int:
    return max(1, round((rel.ate - rel.desde).total_seconds() / 86400))


def _gerar_novo(loja, rel, aviso: str = "") -> bytes:
    from .relatorio_service import gerar_pdf
    from .resumo_service import resumo_pessoa

    return gerar_pdf(loja, rel.pessoa, resumo_pessoa(rel.pessoa, _dias(rel), rel.desde, rel.ate), rel.indicadores, aviso=aviso)


def _guardar(loja, rel, pdf: bytes) -> None:
    """Guarda o PDF original na pasta privada da conta no servidor de mídia.
    Mesmo conteúdo (mesmo SHA-256) já guardado nesta conta: reaproveita, sem cópia nova."""
    import hashlib

    from core.media_storage import media_upload

    from .models import RelatorioEnviado

    sha = hashlib.sha256(pdf).hexdigest()
    igual = RelatorioEnviado.objects.filter(documento_sha256=sha).exclude(documento_url="").exclude(pk=rel.pk).first()
    # O servidor de mídia aceita "<nome>/pdf" (pasta privada da conta, token por conta).
    pasta = f"{PASTA_RELATORIOS}-p{rel.pessoa_id}/pdf"
    url = igual.documento_url if igual else media_upload(loja, pdf, filename=f"{sha[:32]}.pdf", folder=pasta)
    if not url:
        # Sem servidor de mídia: envia mesmo assim, mas o histórico avisa que o original não ficou guardado.
        logger.error("LWK Saúde: PDF do relatório %s não foi guardado no servidor de mídia", rel.id)
        return
    rel.documento_url, rel.documento_sha256, rel.documento_tamanho = url, sha, len(pdf)
    rel.documento_gerado_em = timezone.now()
    rel.save(update_fields=["documento_url", "documento_sha256", "documento_tamanho", "documento_gerado_em"])


def documento(rel) -> bytes:
    """PDF original guardado, conferido pelo SHA-256. Erro se não puder ser lido como estava."""
    import hashlib

    from core.media_storage import media_baixar_arquivo

    pdf = media_baixar_arquivo(rel.documento_url)
    if not pdf:
        raise DocumentoIndisponivel("Não foi possível ler o documento original no servidor de mídia.")
    if hashlib.sha256(pdf).hexdigest() != rel.documento_sha256:
        raise DocumentoIndisponivel("O documento guardado não confere com o original (hash diferente).")
    return pdf


def _gerar(loja, rel):
    """PDF a enviar e nome do arquivo. Já tem original: usa o original (reenvio e novas tentativas mandam o mesmo).
    Primeira vez: gera, guarda e usa."""
    from .relatorio_service import nome_arquivo

    nome = nome_arquivo(rel.pessoa, rel.desde, rel.ate)
    if rel.versao > 1:
        nome = nome.replace(".pdf", f"_v{rel.versao}.pdf")
    if rel.documento_url:
        return documento(rel), nome, _dias(rel)
    pdf = _gerar_novo(loja, rel)
    _guardar(loja, rel, pdf)
    return pdf, nome, _dias(rel)


def pdf_para_ver(loja, rel) -> tuple[bytes, str, bool]:
    """(PDF, nome, é o original?). Registro antigo sem original: gera de novo COM o aviso no topo."""
    from .relatorio_service import nome_arquivo

    if rel.documento_url:
        pdf, nome, _ = _gerar(loja, rel)
        return pdf, nome, True
    return _gerar_novo(loja, rel, aviso=AVISO_RECONSTRUIDO), nome_arquivo(rel.pessoa, rel.desde, rel.ate), False


def nova_versao(loja, rel, usuario: str = ""):
    """Gera uma versão atualizada (mesmo período e indicadores), sem tocar no original nem enviar."""
    from .models import RelatorioEnviado

    raiz = rel.versao_de or rel
    ultima = RelatorioEnviado.objects.filter(models_q_versao(raiz)).order_by("-versao").values_list("versao", flat=True).first() or 1
    nova = RelatorioEnviado.objects.create(
        pessoa=rel.pessoa, agendamento=rel.agendamento, origem="manual", periodicidade=rel.periodicidade, desde=rel.desde, ate=rel.ate,
        indicadores=rel.indicadores, usuario=(usuario or "")[:150], versao=ultima + 1, versao_de=raiz, teste=rel.teste, loja_id=rel.loja_id,
    )
    pdf = _gerar_novo(loja, nova)
    _guardar(loja, nova, pdf)
    return nova


def models_q_versao(raiz):
    from django.db.models import Q

    return Q(pk=raiz.pk) | Q(versao_de=raiz)


def _autorizado_relatorio(item) -> str:
    """'' se o contato ainda pode receber o relatório desta pessoa por este canal."""
    c = item.contato
    if c is None:
        return "Contato excluído."
    c.refresh_from_db(fields=["ativo", "whatsapp", "email"])
    if not c.ativo:
        return "Contato desativado."
    if not DestinoAlerta.objects.filter(pessoa_id=item.relatorio.pessoa_id, contato=c).exists():
        return "Contato não recebe mais as informações desta pessoa."
    item.destino = (c.whatsapp if item.canal == "whatsapp" else c.email)[:254]
    return "" if item.destino else f"Contato sem {'WhatsApp' if item.canal == 'whatsapp' else 'e-mail'}."


def criar_registro(envio: EnvioRelatorio, agora, origem: str = "automatico", usuario: str = "", reenvio_de=None, contatos=None, canais=None):
    """Registro do relatório + uma tarefa por contato e canal escolhidos."""
    from .models import RelatorioEnviado, RelatorioEnvio

    if reenvio_de is not None:
        desde, ate, indicadores, periodicidade = reenvio_de.desde, reenvio_de.ate, reenvio_de.indicadores, reenvio_de.periodicidade
        pessoa = reenvio_de.pessoa
    else:
        _, desde, ate = _periodo(envio, agora)
        indicadores, periodicidade, pessoa = list(envio.indicadores or []), envio.periodicidade, envio.pessoa
    rel = RelatorioEnviado.objects.create(
        pessoa=pessoa, agendamento=envio, origem=origem, periodicidade=periodicidade, desde=desde, ate=ate,
        indicadores=indicadores, usuario=(usuario or "")[:150], reenvio_de=reenvio_de, loja_id=pessoa.loja_id,
    )
    ids = contatos if contatos is not None else (envio.contatos if envio else [])
    canais = canais or [c for c, ligado in (("whatsapp", envio.por_whatsapp), ("email", envio.por_email)) if ligado]
    for c in ContatoAlerta.objects.filter(id__in=ids or [], ativo=True).order_by("nome"):
        for canal in canais:
            destino = c.whatsapp if canal == "whatsapp" else c.email
            if destino:
                RelatorioEnvio.objects.create(
                    relatorio=rel, contato=c, contato_nome=c.nome[:120], canal=canal, destino=destino[:254],
                    proxima_tentativa_em=agora, loja_id=pessoa.loja_id,
                )
    return rel


def processar_registro(loja, rel, agora=None) -> list[dict]:
    """Manda as tarefas pendentes do relatório. Cada contato e canal é independente; falha temporária tenta de novo."""
    from .alerta_service import _config_whatsapp
    from .entrega_service import ESPERAS, VALIDADE, _definitivo
    from .mensagem_service import assunto as assunto_de, construir, html_email, texto_whatsapp

    agora = agora or timezone.now()
    pendentes = list(rel.itens.filter(estado="aguardando", proxima_tentativa_em__lte=agora).select_related("contato"))
    if pendentes:
        validos = []
        for item in pendentes:
            motivo = "Não enviado — prazo de envio excedido." if agora - rel.gerado_em > VALIDADE["relatorio"] else _autorizado_relatorio(item)
            if motivo:
                item.estado = "expirado" if motivo.startswith("Não enviado") else "cancelado"
                item.erro, item.proxima_tentativa_em = motivo[:300], None
                item.historico = [*item.historico, {"em": agora.isoformat(), "ok": False, "erro": motivo}]
                item.save(update_fields=["estado", "erro", "proxima_tentativa_em", "historico"])
            else:
                validos.append(item)
        if validos:
            try:
                pdf, nome, dias = _gerar(loja, rel)
            except DocumentoIndisponivel as exc:
                for item in validos:
                    item.estado, item.erro, item.proxima_tentativa_em = "aguardando", str(exc)[:300], agora + timedelta(minutes=15)
                    item.historico = [*item.historico, {"em": agora.isoformat(), "ok": False, "erro": str(exc)}]
                    item.save(update_fields=["estado", "erro", "proxima_tentativa_em", "historico"])
                validos = []
        if validos:
            base = {
                "tipo_relatorio": NOME_PERIODICIDADE.get(rel.periodicidade, rel.periodicidade),
                "periodo": f"{timezone.localtime(rel.desde):%d/%m/%Y} a {timezone.localtime(rel.ate):%d/%m/%Y}",
                **({"teste": True} if rel.teste else {}),
            }
            config = _config_whatsapp(loja) if any(i.canal == "whatsapp" for i in validos) else None
            validos.sort(key=lambda i: (i.canal != "whatsapp", i.id))
            for item in validos:
                inicio = timezone.now()
                item.estado, item.tentativas = "enviando", item.tentativas + 1
                item.save(update_fields=["estado", "tentativas", "destino"])
                m = construir(rel.pessoa, "relatorio", conta=getattr(loja, "nome", ""), extra={**base, "contato": item.contato_nome})
                try:
                    if item.canal == "whatsapp":
                        ok, erro = _enviar_pdf_whatsapp(
                            config, item.destino, pdf, nome, texto_whatsapp(m), loja, rel.pessoa, rel.desde, rel.ate, dias, rel.indicadores,
                        )
                    else:
                        ok, erro = _enviar_email_pdf(item.destino, assunto_de(m, rel.pessoa.nome), texto_whatsapp(m).replace("*", ""), pdf, nome, html_email(m))
                except Exception as exc:
                    logger.exception("LWK Saúde: relatório item %s falhou: %s", item.id, exc)
                    ok, erro = False, "Falha inesperada no envio."
                fim = timezone.now()
                item.historico = [*item.historico, {"inicio": inicio.isoformat(), "em": fim.isoformat(), "ok": bool(ok), "erro": erro or ""}]
                if ok:
                    item.estado, item.erro, item.enviado_em, item.proxima_tentativa_em = "enviado", "", fim, None
                elif _definitivo(erro) or item.tentativas > len(ESPERAS):
                    item.estado, item.erro, item.proxima_tentativa_em = "falhou", (erro or "Falha no envio.")[:300], None
                else:
                    item.estado, item.erro = "aguardando", (erro or "Falha temporária.")[:300]
                    item.proxima_tentativa_em = fim + ESPERAS[item.tentativas - 1]
                item.save(update_fields=["estado", "erro", "enviado_em", "proxima_tentativa_em", "historico"])
    resumo = [
        {"contato": i.contato_nome, "canal": i.canal, "ok": i.estado == "enviado", "erro": i.erro, "estado": i.estado}
        for i in rel.itens.order_by("canal", "id")
    ]
    if rel.agendamento_id:
        EnvioRelatorio.objects.filter(pk=rel.agendamento_id).update(ultimo_resultado=resumo)
    return resumo


def enviar(loja, envio: EnvioRelatorio, agora=None, origem: str = "automatico", usuario: str = "") -> list[dict]:
    """Cria o registro no histórico e envia na hora. Devolve o resultado de cada contato e canal."""
    agora = agora or timezone.now()
    rel = criar_registro(envio, agora, origem, usuario)
    return processar_registro(loja, rel, agora)


def enviar_agora(loja, envio: EnvioRelatorio, usuario: str = "") -> list[dict]:
    """Botão "Enviar agora" do painel: não muda a agenda."""
    agora = timezone.now()
    envios = enviar(loja, envio, agora, origem="manual", usuario=usuario)
    envio.ultimo_envio = agora
    envio.ultimo_resultado = envios
    envio.save(update_fields=["ultimo_envio", "ultimo_resultado"])
    return envios


def reenviar_registro(loja, rel, usuario: str = ""):
    """Reenvia o mesmo relatório (mesmo período e indicadores) para os mesmos contatos e canais, se ainda autorizados."""
    contatos = sorted({i.contato_id for i in rel.itens.all() if i.contato_id})
    canais = sorted({i.canal for i in rel.itens.all()})
    if not contatos or not canais:
        return None
    novo = criar_registro(rel.agendamento, timezone.now(), "reenvio", usuario, reenvio_de=rel, contatos=contatos, canais=canais)
    # Mesmo documento original (não gera outro).
    novo.versao, novo.versao_de = rel.versao, rel.versao_de
    novo.documento_url, novo.documento_sha256 = rel.documento_url, rel.documento_sha256
    novo.documento_tamanho, novo.documento_gerado_em, novo.teste = rel.documento_tamanho, rel.documento_gerado_em, rel.teste
    novo.save(update_fields=["versao", "versao_de", "documento_url", "documento_sha256", "documento_tamanho", "documento_gerado_em", "teste"])
    processar_registro(loja, novo)
    return novo


def registro_dict(rel) -> dict:
    from .entrega_service import rotulo_estado

    itens = list(rel.itens.order_by("contato_nome", "canal"))
    return {
        "id": rel.id,
        "pessoa_id": rel.pessoa_id,
        "pessoa": rel.pessoa.nome,
        "origem": rel.origem,
        "tipo": NOME_PERIODICIDADE.get(rel.periodicidade, rel.periodicidade),
        "desde": rel.desde.isoformat(),
        "ate": rel.ate.isoformat(),
        "indicadores": rel.indicadores,
        "gerado_em": rel.gerado_em.isoformat(),
        "usuario": rel.usuario or None,
        "reenvio_de": rel.reenvio_de_id,
        "versao": rel.versao,
        "versao_de": rel.versao_de_id,
        "documento": (
            {"sha256": rel.documento_sha256, "tamanho": rel.documento_tamanho, "gerado_em": rel.documento_gerado_em.isoformat() if rel.documento_gerado_em else None}
            if rel.documento_url else None
        ),
        "itens": [
            {
                "contato": i.contato_nome,
                "canal": i.canal,
                "destino": i.destino,
                "estado": i.estado,
                "estado_nome": rotulo_estado(i.estado, i.canal, i.tentativas, i.erro),
                "tentativas": i.tentativas,
                "enviado_em": i.enviado_em.isoformat() if i.enviado_em else None,
                "proxima_tentativa_em": i.proxima_tentativa_em.isoformat() if i.estado == "aguardando" and i.proxima_tentativa_em else None,
                "erro": i.erro or None,
            }
            for i in itens
        ],
    }


def reprocessar_relatorios() -> int:
    """Tarefa do worker, separada da fila de alertas: novas tentativas dos relatórios."""
    from superadmin.models import Loja

    from .dispositivo_service import contexto_da_loja
    from .models import RelatorioEnviado
    from .permissions import loja_e_saude

    agora = timezone.now()
    total = 0
    for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
        if not loja_e_saude(loja):
            continue
        try:
            with contexto_da_loja(loja):
                ids = set(RelatorioEnviado.objects.filter(itens__estado="aguardando", itens__proxima_tentativa_em__lte=agora).values_list("id", flat=True)[:50])
                for rel in RelatorioEnviado.objects.filter(id__in=ids).select_related("pessoa", "agendamento"):
                    trava = f"lwk_saude:relatorio_reenvio:{loja.id}:{rel.id}"
                    if not cache.add(trava, 1, 600):
                        continue
                    try:
                        processar_registro(loja, rel, agora)
                        total += 1
                    finally:
                        cache.delete(trava)
        except Exception:
            logger.exception("LWK Saúde: novas tentativas de relatório falharam na loja %s", loja.id)
    return total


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
