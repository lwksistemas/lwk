"""Pareamento do celular por QR code e recebimento das medições.

O QR leva só o endereço da API, a conta e um código de uso único (10 minutos).
Ao parear, o celular recebe um token que nunca é salvo em texto: no banco fica o SHA-256.
"""
import base64
import hashlib
import io
import json
import logging
import math
import secrets
from contextlib import contextmanager
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from .models import CHAVES_TIPO, CodigoPareamento, Dispositivo, Medicao, PessoaMonitorada

logger = logging.getLogger(__name__)

VALIDADE_CODIGO = timedelta(minutes=10)
MAX_MEDICOES_POR_ENVIO = 2000
# Medição com data no futuro além disso é recusada (relógio do celular errado).
TOLERANCIA_FUTURO = timedelta(minutes=10)
# O Samsung Health grava os passos do dia com fim às 23:59: intervalos podem terminar no futuro.
TIPOS_INTERVALO = frozenset({
    "passos", "calorias", "calorias_ativas", "distancia", "andares", "elevacao",
    "sono", "exercicio", "temp_pele",
})
TOLERANCIA_FUTURO_INTERVALO = timedelta(hours=24)
# O app manda no máximo 30 dias de histórico no primeiro envio.
JANELA_PASSADO = timedelta(days=31)
CAMPOS_ATUALIZAVEIS = ["inicio", "fim", "momento", "valor", "valor2", "valor_min", "valor_max", "detalhe", "observacao", "gravado_no_hc", "lido_em", "enviado_em"]
# App antigo não marca a importação: chegou mais de 1 h depois de ir ao Health Connect = histórico.
LIMITE_IMPORTACAO = timedelta(hours=1)


class ErroPareamento(Exception):
    """Mensagem segura para devolver ao celular."""


def _hash(valor: str) -> str:
    return hashlib.sha256(valor.encode()).hexdigest()


def _api_base() -> str:
    return (getattr(settings, "API_BASE_URL", "") or "https://api.lwksistemas.com.br").rstrip("/")


def qr_svg_base64(conteudo: str) -> str:
    """QR em SVG (data URL) para a tela mostrar sem biblioteca no navegador."""
    import qrcode
    import qrcode.image.svg

    imagem = qrcode.make(conteudo, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    saida = io.BytesIO()
    imagem.save(saida)
    return "data:image/svg+xml;base64," + base64.b64encode(saida.getvalue()).decode()


def gerar_codigo_pareamento(loja, pessoa: PessoaMonitorada) -> dict:
    """Cria um código novo e invalida os anteriores ainda não usados desta pessoa."""
    agora = timezone.now()
    CodigoPareamento.objects.filter(pessoa=pessoa, usado_em__isnull=True).update(usado_em=agora)
    codigo = secrets.token_urlsafe(18)
    registro = CodigoPareamento(
        pessoa=pessoa,
        codigo_hash=_hash(codigo),
        expira_em=agora + VALIDADE_CODIGO,
    )
    registro.save()
    # O app só aceita API em *.lwksistemas.com.br (um QR falso não desvia os dados).
    conteudo = json.dumps(
        {"lwksaude": 1, "api": _api_base(), "loja": loja.slug, "codigo": codigo},
        separators=(",", ":"),
    )
    return {
        "expira_em": registro.expira_em.isoformat(),
        "validade_minutos": int(VALIDADE_CODIGO.total_seconds() // 60),
        "qr": qr_svg_base64(conteudo),
    }


@contextmanager
def contexto_da_loja(loja):
    """Rotas do celular não têm JWT: entra no schema da conta só durante a chamada.
    Ao sair, volta para o contexto anterior (chamada dentro de outra, ex.: tarefa rodando sem fila)."""
    from core.db_config import ensure_loja_database_config
    from tenants.middleware import get_current_loja_id, get_current_tenant_db, set_current_loja_id, set_current_tenant_db

    if not ensure_loja_database_config(loja.database_name, conn_max_age=0):
        raise ErroPareamento("Conta indisponível no momento.")
    loja_antes, banco_antes = get_current_loja_id(), get_current_tenant_db()
    set_current_loja_id(loja.id)
    set_current_tenant_db(loja.database_name)
    try:
        yield
    finally:
        set_current_loja_id(loja_antes)
        set_current_tenant_db(banco_antes)


def loja_saude_por_slug(slug: str):
    from superadmin.models import Loja

    from .permissions import loja_e_saude

    slug = (slug or "").strip()
    if not slug or len(slug) > 60:
        return None
    loja = Loja.objects.using("default").select_related("tipo_loja").filter(slug=slug, is_active=True).first()
    if loja is None or not loja.database_created or not loja_e_saude(loja):
        return None
    return loja


def parear(loja, codigo: str, nome_aparelho: str, versao_app: str, modelo: str = "") -> tuple[str, PessoaMonitorada]:
    """Troca o código do QR por um token do celular. Chamar dentro de contexto_da_loja."""
    codigo = (codigo or "").strip()
    if not codigo or len(codigo) > 64:
        raise ErroPareamento("Código inválido. Gere um QR novo no painel.")
    agora = timezone.now()
    with transaction.atomic(using=loja.database_name):
        registro = (
            CodigoPareamento.objects.select_for_update()
            .select_related("pessoa")
            .filter(codigo_hash=_hash(codigo))
            .first()
        )
        if registro is None or registro.usado_em is not None or registro.expira_em < agora:
            raise ErroPareamento("Código vencido ou já usado. Gere um QR novo no painel.")
        if not registro.pessoa.ativo:
            raise ErroPareamento("Esta pessoa está desativada no painel.")
        registro.usado_em = agora
        registro.save(update_fields=["usado_em"])
        token = secrets.token_urlsafe(32)
        Dispositivo(
            pessoa=registro.pessoa,
            nome=_texto(nome_aparelho, 120),
            modelo=_texto(modelo, 60),
            versao_app=(versao_app or "")[:20],
            token_hash=_hash(token),
            ultimo_contato_em=agora,
        ).save()
    return token, registro.pessoa


def dispositivo_pelo_token(token: str):
    """Celular ativo dono do token. Chamar dentro de contexto_da_loja."""
    token = (token or "").strip()
    if not token or len(token) > 128:
        return None
    return (
        Dispositivo.objects.select_related("pessoa")
        .filter(token_hash=_hash(token), revogado_em__isnull=True, pessoa__ativo=True)
        .first()
    )


def _data(valor):
    if not isinstance(valor, str) or len(valor) > 40:
        return None
    data = parse_datetime(valor)
    if data is None or timezone.is_naive(data):
        return None
    return data


def _numero(valor):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    numero = float(valor)
    return numero if math.isfinite(numero) else None


def _texto(valor, limite: int) -> str:
    if not isinstance(valor, str):
        return ""
    return valor.replace("\x00", "").strip()[:limite]


# Apps de aparelhos que gravam no Health Connect (o app do celular manda o pacote quando não conhece).
APPS_CONHECIDOS = {
    "jp.co.omron.healthcare.omron_connect": "OMRON connect",
    "com.omronhealthcare.omronconnect": "OMRON connect",
    "com.withings.wiscale2": "Withings",
    "com.qardio.android": "Qardio",
    "com.ihealthlabs.myvitalspro": "iHealth",
    "com.viatom.checkmebp": "Checkme BP",
}
# Pressão vinda destes apps é de aparelho Bluetooth (não do relógio).
APPS_APARELHO_PRESSAO = frozenset(APPS_CONHECIDOS.values())


def _nome_origem(bruto: str) -> str:
    return APPS_CONHECIDOS.get(bruto, bruto)


def _medicao_valida(item, agora):
    """Devolve os campos limpos ou None se o item não presta."""
    if not isinstance(item, dict):
        return None
    tipo = item.get("tipo")
    chave = _texto(item.get("chave"), 160)
    inicio = _data(item.get("inicio"))
    fim = _data(item.get("fim"))
    valor = _numero(item.get("valor"))
    if tipo not in CHAVES_TIPO or not chave or inicio is None or fim is None or valor is None:
        return None
    tolerancia = TOLERANCIA_FUTURO_INTERVALO if tipo in TIPOS_INTERVALO else TOLERANCIA_FUTURO
    if fim < inicio or inicio > agora + TOLERANCIA_FUTURO or fim > agora + tolerancia or fim < agora - JANELA_PASSADO:
        return None
    valor2 = _numero(item.get("valor2")) if item.get("valor2") is not None else None
    valor_min = _numero(item.get("valor_min")) if item.get("valor_min") is not None else None
    valor_max = _numero(item.get("valor_max")) if item.get("valor_max") is not None else None
    gravado = _data(item.get("gravado_no_hc"))
    referencia = gravado or agora
    momento = min(fim, referencia)
    # Importação = dado antigo. Um registro recém-gravado que veio no reenvio do histórico conta como novo.
    antigo = agora - (gravado or momento) > LIMITE_IMPORTACAO
    marcado = item.get("importacao")
    importacao = antigo if not isinstance(marcado, bool) else (marcado and antigo)
    lido = _data(item.get("lido_em"))
    return {
        "tipo": tipo,
        "chave": chave,
        "inicio": inicio,
        "fim": fim,
        "valor": valor,
        "valor2": valor2,
        "valor_min": valor_min,
        "valor_max": valor_max,
        "detalhe": _texto(item.get("detalhe") or item.get("qualidade"), 120),
        "observacao": _observacao_fc(item) if tipo == "frequencia_cardiaca" else "",
        "origem": _nome_origem(_texto(item.get("origem"), 80)),
        "aparelho": _texto(item.get("aparelho"), 120),
        "gravado_no_hc": gravado,
        "momento": momento,
        "lido_em": lido if lido and lido <= agora + TOLERANCIA_FUTURO else None,
        "importacao": importacao,
        "fonte": "bluetooth" if tipo == "pressao" and _nome_origem(_texto(item.get("origem"), 80)) in APPS_APARELHO_PRESSAO else "health_connect",
        "revisao": _texto(item.get("revisao"), 80),
    }


def _total_mais_novo(atual, campos) -> bool:
    """Atualiza o total diário só com leitura mais nova. Não soma acumulados."""
    novo = campos.get("gravado_no_hc") or campos.get("fim")
    velho = atual.gravado_no_hc or atual.fim
    if novo is None or velho is None:
        return bool(novo and velho is None)
    return novo > velho


def _com_rota(campos, item, rota):
    rota_item = _texto((item or {}).get("rota_envio") or rota, 20)
    if not rota_item or campos is None:
        return campos
    obs = campos.get("observacao") or ""
    if f"rota_envio={rota_item}" in obs:
        return campos
    if "rota_envio=" in obs and f"rota_reenvio={rota_item}" not in obs:
        marca = f"rota_reenvio={rota_item}"
    else:
        marca = f"rota_envio={rota_item}"
    campos["observacao"] = _texto((obs + "; " if obs else "") + marca, 300)
    return campos


def _observacao_fc(item) -> str:
    """Guarda só o que o relógio informou: horário e qualidade da mínima/máxima, contagens e origem."""
    partes = []
    for chave in (
        "inicio_min", "inicio_max", "qualidade_min", "qualidade_max",
        "amostras_validas", "amostras_invalidas", "origem",
    ):
        valor = item.get(chave)
        if valor in (None, ""):
            continue
        partes.append(f"{chave}={valor}")
    return _texto("; ".join(partes), 300)


def _gravidade_fc(valor, pessoa) -> float:
    """Quanto o batimento saiu da faixa. 0 = dentro do limite."""
    maxima = getattr(pessoa, "fc_maxima", None) or 0
    minima = getattr(pessoa, "fc_minima", None) or 0
    if maxima and valor > maxima:
        return valor - maxima
    if minima and valor < minima:
        return minima - valor
    return 0.0


def _gravidade_campos_fc(campos, pessoa) -> float:
    """Usa o valor e os extremos válidos, para um minuto já agrupado não esconder o pico."""
    valores = [campos.get("valor"), campos.get("valor_min"), campos.get("valor_max")]
    graves = [_gravidade_fc(v, pessoa) for v in valores if v is not None and v > 0]
    return max(graves) if graves else 0.0


def _qualidade_fc(campos) -> str:
    return str((campos or {}).get("detalhe") or "")


def _fc_confirmada_campos(campos) -> bool:
    from .alerta_service import fc_confirmada

    if not campos:
        return False
    return fc_confirmada(campos.get("valor"), _qualidade_fc(campos))


def _extremos_fc_campos(campos) -> tuple[list, list]:
    """Mínima e máxima só com valores de qualidade confirmada. Não inventa extremo ausente."""
    from .alerta_service import fc_confirmada

    mins, maxs = [], []
    if not campos:
        return mins, maxs
    qualidade = _qualidade_fc(campos)
    if fc_confirmada(campos.get("valor"), qualidade):
        mins.append(campos["valor"])
        maxs.append(campos["valor"])
    if campos.get("valor_min") is not None and fc_confirmada(campos.get("valor_min"), qualidade):
        mins.append(campos["valor_min"])
    if campos.get("valor_max") is not None and fc_confirmada(campos.get("valor_max"), qualidade):
        maxs.append(campos["valor_max"])
    return mins, maxs


def _observacao_mais_completa(atual, nova) -> str:
    a = str((atual or {}).get("observacao") or "")
    n = str((nova or {}).get("observacao") or "")
    if a.count("=") > n.count("="):
        return a
    if n.count("=") > a.count("="):
        return n
    return n or a


def _preferir_fc(atual: dict, nova: dict, pessoa) -> dict:
    """No mesmo minuto fica a batida fora da faixa; se as duas estão normais, a mais nova.

    A escolha usa o valor e os extremos já gravados. Não troca o representativo
    pelo maior número só porque ele é maior.
    """
    atual_ok = _fc_confirmada_campos(atual)
    nova_ok = _fc_confirmada_campos(nova)
    if atual_ok and not nova_ok:
        return atual
    if nova_ok and not atual_ok:
        return nova
    ga = _gravidade_campos_fc(atual, pessoa)
    gn = _gravidade_campos_fc(nova, pessoa)
    if gn != ga:
        return nova if gn > ga else atual
    return nova if (nova["inicio"], nova["valor"]) >= (atual["inicio"], atual["valor"]) else atual


def _mesclar_fc_minuto(atual: dict, nova: dict, pessoa) -> dict:
    """Une dois registros do mesmo minuto preservando extremos, qualidade, horário e origem."""
    escolhida = dict(_preferir_fc(atual, nova, pessoa))
    mins, maxs = [], []
    for campos in (atual, nova):
        c_mins, c_maxs = _extremos_fc_campos(campos)
        mins.extend(c_mins)
        maxs.extend(c_maxs)
    if mins:
        escolhida["valor_min"] = min(mins)
    if maxs:
        escolhida["valor_max"] = max(maxs)
    escolhida["observacao"] = _observacao_mais_completa(atual, nova)
    if not escolhida.get("origem"):
        escolhida["origem"] = atual.get("origem") or nova.get("origem") or ""
    if not escolhida.get("aparelho"):
        escolhida["aparelho"] = atual.get("aparelho") or nova.get("aparelho") or ""
    return escolhida


def _campos_fc_gravados(medicao) -> dict:
    return {
        "tipo": medicao.tipo,
        "chave": medicao.chave,
        "inicio": medicao.inicio,
        "fim": medicao.fim,
        "valor": medicao.valor,
        "valor2": medicao.valor2,
        "valor_min": medicao.valor_min,
        "valor_max": medicao.valor_max,
        "detalhe": medicao.detalhe,
        "observacao": medicao.observacao,
        "origem": medicao.origem,
        "aparelho": medicao.aparelho,
        "gravado_no_hc": medicao.gravado_no_hc,
        "momento": medicao.momento,
        "lido_em": medicao.lido_em,
        "enviado_em": medicao.enviado_em,
        "fonte": medicao.fonte,
        "importacao": medicao.importacao,
    }


def _resumir_fc_relogio(limpas: list, pessoa) -> list:
    """Uma frequência do relógio por minuto. Cada batida por segundo inchava a tabela e a fila."""
    outras = []
    grupos = {}
    for campos in limpas:
        chave = campos.get("chave") or ""
        if campos.get("tipo") != "frequencia_cardiaca" or not chave.startswith("relogio-fc-"):
            outras.append(campos)
            continue
        minuto = campos["inicio"].replace(second=0, microsecond=0)
        atual = grupos.get(minuto)
        grupos[minuto] = dict(campos) if atual is None else _mesclar_fc_minuto(atual, campos, pessoa)
    for minuto, campos in grupos.items():
        campos["chave"] = f"relogio-fc-m-{int(minuto.timestamp())}"
        outras.append(campos)
    return outras


def _e_leitura_fc_solta(chave) -> bool:
    """Batida por segundo. A linha consolidada do minuto usa a chave relogio-fc-m-."""
    texto = str(chave or "")
    return texto.startswith("relogio-fc-") and not texto.startswith("relogio-fc-m-")


def _apagar_fc_solta(pessoa, limpas: list) -> None:
    """Tira só as batidas por segundo dos minutos que este lote acabou de gravar.

    A ausência de um minuto no lote não é pedido de exclusão. A linha consolidada
    de outro minuto, inclusive a gravada pelo canal prioritário, permanece.
    Só remove a leitura solta depois que a linha estável daquele minuto existe.
    """
    minutos = []
    chaves_minuto = []
    for c in limpas:
        chave = str(c.get("chave", ""))
        if not chave.startswith("relogio-fc-m-") or c.get("inicio") is None:
            continue
        minuto = c["inicio"].replace(second=0, microsecond=0)
        minutos.append(minuto)
        chaves_minuto.append(chave)
    if not minutos or pessoa is None:
        return
    consolidadas = {
        m.chave: m
        for m in Medicao.objects.filter(
            pessoa=pessoa,
            tipo="frequencia_cardiaca",
            chave__in=chaves_minuto,
        )
    }
    if not consolidadas:
        return
    from .alerta_service import fc_confirmada
    from .models import Ocorrencia

    presas = set(
        Ocorrencia.objects.filter(encerrada_por_id__isnull=False).values_list("encerrada_por_id", flat=True)
    )
    apagar = []
    for minuto, chave in zip(minutos, chaves_minuto):
        consolidada = consolidadas.get(chave)
        if consolidada is None:
            continue
        soltas = Medicao.objects.filter(
            pessoa=pessoa,
            tipo="frequencia_cardiaca",
            inicio__gte=minuto,
            inicio__lt=minuto + timedelta(minutes=1),
            chave__startswith="relogio-fc-",
        ).exclude(chave__startswith="relogio-fc-m-")
        for solta in soltas:
            if solta.id in presas:
                continue
            if _solta_representada(solta, consolidada, fc_confirmada):
                apagar.append(solta.id)
    if apagar:
        Medicao.objects.filter(id__in=apagar).delete()


def _solta_representada(solta, consolidada, fc_confirmada) -> bool:
    """A leitura solta só sai se a linha consolidada já contém o valor válido dela."""
    if not fc_confirmada(solta.valor, solta.detalhe):
        return True
    vmin = consolidada.valor_min if consolidada.valor_min is not None else consolidada.valor
    vmax = consolidada.valor_max if consolidada.valor_max is not None else consolidada.valor
    if vmin is None or vmax is None:
        return False
    return vmin <= solta.valor <= vmax


def compactar_frequencia_relogio() -> int:
    """Apaga o histórico de uma batida por segundo e deixa a mais recente de cada minuto."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            """
            DELETE FROM lwk_saude_medicao AS m
            USING (
                SELECT id
                FROM (
                    SELECT id,
                           row_number() OVER (
                               PARTITION BY pessoa_id, date_trunc('minute', inicio)
                               ORDER BY inicio DESC, id DESC
                           ) AS n
                    FROM lwk_saude_medicao
                    WHERE tipo = 'frequencia_cardiaca'
                      AND chave LIKE 'relogio-fc-%%'
                      AND chave NOT LIKE 'relogio-fc-m-%%'
                      AND id NOT IN (
                          SELECT encerrada_por_id FROM lwk_saude_ocorrencia
                          WHERE encerrada_por_id IS NOT NULL
                      )
                ) ranked
                WHERE n > 1
            ) AS extra
            WHERE m.id = extra.id
            """
        )
        return cursor.rowcount


def _nivel(valor):
    numero = _numero(valor)
    if numero is None or not 0 <= numero <= 100:
        return None
    return int(round(numero))


CHAVE_CARREGADOR = "lwk_saude:carregador:{}"


def _lembrar_carregador(dispositivo_id: int, agora, carregando: bool = True, estava: bool = False) -> None:
    """Guarda o último momento em que o relógio esteve (ou saiu) do carregador e desde quando está nele.
    Sem Redis: some e o aviso volta ao normal."""
    from django.core.cache import cache

    chave = CHAVE_CARREGADOR.format(dispositivo_id)
    try:
        atual = cache.get(chave) or {}
        if isinstance(atual, str):  # formato antigo
            atual = {"ultimo": atual}
        desde = atual.get("desde") if (carregando and estava) else (agora.isoformat() if carregando else None)
        cache.set(chave, {"ultimo": agora.isoformat(), "desde": desde}, 7 * 24 * 3600)
    except Exception:
        pass


def _ler_carregador(dispositivo_id: int) -> dict:
    from django.core.cache import cache

    try:
        d = cache.get(CHAVE_CARREGADOR.format(dispositivo_id)) or {}
    except Exception:
        return {}
    return {"ultimo": parse_datetime(d.get("ultimo") or ""), "desde": parse_datetime(d.get("desde") or "")} if isinstance(d, dict) else {}


def ultimo_carregador(dispositivo_id: int):
    return _ler_carregador(dispositivo_id).get("ultimo")


def inicio_carregador(dispositivo_id: int):
    return _ler_carregador(dispositivo_id).get("desde")


def aplicar_bateria(dispositivo: Dispositivo, dados, agora) -> list[str]:
    """Grava a bateria do celular e do relógio. dados: {"celular": {nivel, carregando}, "relogio": {nivel, carregando, em, nome}}."""
    if not isinstance(dados, dict):
        return []
    campos = []
    celular = dados.get("celular")
    if isinstance(celular, dict) and _nivel(celular.get("nivel")) is not None:
        dispositivo.bateria_celular = _nivel(celular.get("nivel"))
        dispositivo.celular_carregando = celular.get("carregando") is True
        dispositivo.bateria_celular_em = agora
        campos += ["bateria_celular", "celular_carregando", "bateria_celular_em"]
    relogio = dados.get("relogio")
    if isinstance(relogio, dict) and _nivel(relogio.get("nivel")) is not None:
        em = _data(relogio.get("em")) or agora
        if em <= agora + TOLERANCIA_FUTURO and (dispositivo.bateria_relogio_em is None or em >= dispositivo.bateria_relogio_em):
            estava = dispositivo.relogio_carregando
            dispositivo.bateria_relogio = _nivel(relogio.get("nivel"))
            dispositivo.relogio_carregando = relogio.get("carregando") is True
            if dispositivo.relogio_carregando or estava:
                _lembrar_carregador(dispositivo.id, agora, carregando=dispositivo.relogio_carregando, estava=estava)
            if estava != dispositivo.relogio_carregando:
                from .estado_relogio import invalidar_pulso_atual

                invalidar_pulso_atual(dispositivo.id)
            if "no_pulso" in relogio:
                from .estado_relogio import registrar_no_pulso

                registrar_no_pulso(
                    dispositivo.id,
                    relogio.get("no_pulso"),
                    agora,
                    efetivo=_data(relogio.get("no_pulso_efetivo_em")),
                    identificado=_data(relogio.get("no_pulso_identificado_em")),
                )
            if "economia" in relogio or "baixa_sistema" in relogio:
                from .estado_relogio import registrar_energia

                registrar_energia(
                    dispositivo.id, relogio.get("economia"), relogio.get("economia_desde"),
                    relogio.get("baixa_sistema"), _nivel(relogio.get("nivel")), agora,
                )
            dispositivo.bateria_relogio_em = min(em, agora)
            nome = _texto(relogio.get("nome"), 80)
            if nome:
                dispositivo.relogio_nome = nome
            campos += ["bateria_relogio", "relogio_carregando", "bateria_relogio_em", "relogio_nome"]
    return campos


def _aceitas_persistidas(pessoa, limpas, originais) -> list[str]:
    """Confirma só o que está gravado. Registro já existente também volta, para a fila não ficar presa."""
    candidatos = list(limpas) + list(originais)
    if not candidatos:
        return []
    chaves = []
    for c in candidatos:
        chaves.append(c["chave"])
        if c.get("tipo") == "frequencia_cardiaca" and c.get("inicio") is not None:
            minuto = c["inicio"].replace(second=0, microsecond=0)
            chaves.append(f"relogio-fc-m-{int(minuto.timestamp())}")
            chaves.append(f"relogio-fc-m-{int(minuto.timestamp()) // 60}")
    gravadas = {
        (m.tipo, m.chave)
        for m in Medicao.objects.filter(pessoa=pessoa, chave__in=chaves)
    }
    saida = []
    vistos = set()
    for campos in list(originais) + list(limpas):
        chave_ok = (campos["tipo"], campos["chave"]) in gravadas
        if not chave_ok and campos.get("tipo") == "frequencia_cardiaca" and campos.get("inicio") is not None:
            minuto = campos["inicio"].replace(second=0, microsecond=0)
            chave_ok = ("frequencia_cardiaca", f"relogio-fc-m-{int(minuto.timestamp())}") in gravadas
        if not chave_ok:
            continue
        equivalentes = [campos["chave"]]
        if campos.get("tipo") == "frequencia_cardiaca" and campos.get("inicio") is not None:
            minuto = campos["inicio"].replace(second=0, microsecond=0)
            equivalentes.append(f"relogio-fc-m-{int(minuto.timestamp())}")
            equivalentes.append(f"relogio-fc-m-{int(minuto.timestamp()) // 60}")
        for chave in equivalentes:
            ident = f"{campos['tipo']}:{chave}"
            if ident in vistos:
                continue
            vistos.add(ident)
            saida.append(ident)
        revisao = str(campos.get("revisao") or "").strip()
        if revisao:
            ident_rev = f"{campos['tipo']}:{campos['chave']}#{revisao}"
            if ident_rev not in vistos:
                vistos.add(ident_rev)
                saida.append(ident_rev)
    return saida


def receber_medicoes(
    dispositivo: Dispositivo, itens, versao_app: str = "", bateria=None, enviado_em=None, aparelho=None, modelo=None, rota=None
) -> dict:
    """Grava as medições novas. Repetidas (mesma pessoa, tipo e chave) são ignoradas."""
    if not isinstance(itens, list):
        raise ErroPareamento("Formato inválido.")
    if len(itens) > MAX_MEDICOES_POR_ENVIO:
        raise ErroPareamento(f"Envie no máximo {MAX_MEDICOES_POR_ENVIO} medições por vez.")
    agora = timezone.now()
    enviado = _data(enviado_em)
    if enviado is not None and (enviado > agora + TOLERANCIA_FUTURO or enviado < agora - JANELA_PASSADO):
        enviado = None
    # Mesma chave repetida no envio (ex.: total de passos do dia lido várias vezes): vale a leitura mais nova.
    por_chave = {}
    rejeitadas = []
    for item in itens:
        campos = _com_rota(_medicao_valida(item, agora), item if isinstance(item, dict) else None, rota)
        if campos is None:
            if isinstance(item, dict):
                tipo = _texto(item.get("tipo"), 40)
                chave = _texto(item.get("chave"), 160)
                if tipo and chave:
                    rejeitadas.append(f"{tipo}:{chave}")
            continue
        campos["enviado_em"] = enviado
        if dispositivo.tipo == "relogio":
            # Medido pelo app LWK no relógio, sem passar pelo Samsung Health nem pelo celular.
            campos["fonte"] = "relogio"
        chave_unica = (campos["tipo"], campos["chave"])
        atual = por_chave.get(chave_unica)
        if atual is None or (campos["gravado_no_hc"] or campos["fim"]) >= (atual["gravado_no_hc"] or atual["fim"]):
            if atual is not None and campos["fim"] < atual["fim"]:
                if campos["tipo"] == "frequencia_cardiaca":
                    mins = [v for v in (atual.get("valor_min"), atual.get("valor"), campos.get("valor_min"), campos.get("valor")) if v is not None]
                    maxs = [v for v in (atual.get("valor_max"), atual.get("valor"), campos.get("valor_max"), campos.get("valor")) if v is not None]
                    atual["valor_min"] = min(mins) if mins else atual.get("valor")
                    atual["valor_max"] = max(maxs) if maxs else atual.get("valor")
                continue
            if atual is not None and campos["tipo"] == "frequencia_cardiaca":
                mins = [v for v in (atual.get("valor_min"), atual.get("valor"), campos.get("valor_min"), campos.get("valor")) if v is not None]
                maxs = [v for v in (atual.get("valor_max"), atual.get("valor"), campos.get("valor_max"), campos.get("valor")) if v is not None]
                campos["valor_min"] = min(mins) if mins else campos.get("valor")
                campos["valor_max"] = max(maxs) if maxs else campos.get("valor")
            por_chave[chave_unica] = campos
        elif campos["tipo"] == "frequencia_cardiaca":
            mins = [v for v in (atual.get("valor_min"), atual.get("valor"), campos.get("valor_min"), campos.get("valor")) if v is not None]
            maxs = [v for v in (atual.get("valor_max"), atual.get("valor"), campos.get("valor_max"), campos.get("valor")) if v is not None]
            atual["valor_min"] = min(mins) if mins else atual.get("valor")
            atual["valor_max"] = max(maxs) if maxs else atual.get("valor")
    originais = list(por_chave.values())
    limpas = _resumir_fc_relogio(originais, dispositivo.pessoa)

    pessoa = dispositivo.pessoa
    novas = 0
    atualizadas = 0
    from .atomicidade import atomic_loja

    with atomic_loja(dispositivo):
        novas, atualizadas = _gravar_medicoes(dispositivo, pessoa, limpas, agora, bateria, versao_app, aparelho, modelo)
        _apagar_fc_solta(pessoa, limpas)
    aceitas = _aceitas_persistidas(pessoa, limpas, originais)
    return {
        "recebidas": len(itens),
        "validas": len(limpas),
        "novas": novas,
        "atualizadas": atualizadas,
        "aceitas": aceitas,
        "rejeitadas": rejeitadas,
        # O relógio só coleta posição quando o responsável autorizou no painel.
        "localizacao": bool(pessoa.localizacao_ativa),
        # O relógio confere cada leitura e, fora destes limites, envia na hora (sem esperar os 15 min).
        "limites": limites_da_pessoa(pessoa),
    }


def _gravar_medicoes(dispositivo, pessoa, limpas, agora, bateria, versao_app, aparelho, modelo):
    novas = 0
    atualizadas = 0
    if limpas:
        existentes = {
            (m.tipo, m.chave): m
            for m in Medicao.objects.filter(pessoa=pessoa, chave__in=[c["chave"] for c in limpas])
        }
        objetos = []
        mudadas = []
        pendentes_fc = []
        for campos in limpas:
            atual = existentes.get((campos["tipo"], campos["chave"]))
            if atual is None:
                modelo = {k: v for k, v in campos.items() if k != "revisao"}
                objetos.append(Medicao(pessoa=pessoa, dispositivo=dispositivo, loja_id=dispositivo.loja_id, **modelo))
                if campos.get("tipo") == "frequencia_cardiaca" and str(campos.get("chave", "")).startswith("relogio-fc-m-"):
                    pendentes_fc.append(campos)
                continue
            if campos.get("tipo") == "frequencia_cardiaca" and str(campos.get("chave", "")).startswith("relogio-fc-"):
                campos = {**campos, **_mesclar_fc_minuto(_campos_fc_gravados(atual), campos, pessoa)}
                campos["chave"] = atual.chave
                mudou = any(getattr(atual, campo) != campos.get(campo) for campo in CAMPOS_ATUALIZAVEIS)
                if mudou:
                    for campo in CAMPOS_ATUALIZAVEIS:
                        setattr(atual, campo, campos[campo])
                    mudadas.append(atual)
                continue
            # Total do dia: vale a leitura mais nova. Reenvio igual não duplica. Leitura antiga não substitui a nova.
            # Valor menor com horário mais novo é correção da fonte, não soma.
            if _total_mais_novo(atual, campos):
                for campo in CAMPOS_ATUALIZAVEIS:
                    setattr(atual, campo, campos[campo])
                mudadas.append(atual)
            elif "rota_envio=" in str(campos.get("observacao") or "") and campos["observacao"] != (atual.observacao or ""):
                atual.observacao = campos["observacao"]
                mudadas.append(atual)
        if objetos:
            Medicao.objects.bulk_create(objetos, ignore_conflicts=True, batch_size=500)
            novas = Medicao.objects.filter(
                pessoa=pessoa,
                tipo__in={o.tipo for o in objetos},
                chave__in=[o.chave for o in objetos],
            ).count()
        # A outra rota pode ter gravado o mesmo minuto no mesmo instante: o insert ignorado ainda precisa unir extremos.
        if pendentes_fc:
            gravadas = {
                m.chave: m
                for m in Medicao.objects.filter(pessoa=pessoa, chave__in=[c["chave"] for c in pendentes_fc])
            }
            for campos in pendentes_fc:
                atual = gravadas.get(campos["chave"])
                if atual is None:
                    continue
                mesclado = {**campos, **_mesclar_fc_minuto(_campos_fc_gravados(atual), campos, pessoa)}
                mesclado["chave"] = atual.chave
                if any(getattr(atual, campo) != mesclado.get(campo) for campo in CAMPOS_ATUALIZAVEIS):
                    for campo in CAMPOS_ATUALIZAVEIS:
                        setattr(atual, campo, mesclado[campo])
                    mudadas.append(atual)
        if mudadas:
            unicas = {m.id: m for m in mudadas}
            mudadas = list(unicas.values())
            Medicao.objects.bulk_update(mudadas, CAMPOS_ATUALIZAVEIS, batch_size=500)
            atualizadas = len(mudadas)

    campos_update = ["ultimo_contato_em"]
    dispositivo.ultimo_contato_em = agora
    if novas or atualizadas:
        mais_recente = min(max(c["momento"] for c in limpas), agora)
        if dispositivo.ultima_medicao_em is None or mais_recente > dispositivo.ultima_medicao_em:
            dispositivo.ultima_medicao_em = mais_recente
            campos_update.append("ultima_medicao_em")
    campos_update += aplicar_bateria(dispositivo, bateria, agora)
    versao = _texto(versao_app, 20)
    if versao and versao != dispositivo.versao_app:
        dispositivo.versao_app = versao
        campos_update.append("versao_app")
    # O nome do aparelho pode mudar no celular (Configurações > Sobre o telefone).
    for campo, valor, limite in (("nome", aparelho, 120), ("modelo", modelo, 60)):
        texto = _texto(valor, limite)
        if texto and texto != getattr(dispositivo, campo):
            setattr(dispositivo, campo, texto)
            campos_update.append(campo)
    dispositivo.save(update_fields=campos_update)
    try:
        from .historico_tecnico_service import observar_pessoa

        observar_pessoa(pessoa)
    except Exception:
        pass
    return novas, atualizadas


def limites_da_pessoa(pessoa) -> dict:
    """Limites vigentes, com versão estável dos valores e horário da última alteração da pessoa."""
    import hashlib
    import json as _json

    bateria = _niveis_bateria_relogio(pessoa)
    base = _json.dumps(
        {
            "pessoa_id": pessoa.id,
            "fc_minima": pessoa.fc_minima,
            "fc_maxima": pessoa.fc_maxima,
            "spo2_minima": pessoa.spo2_minima,
            "bateria": bateria,
        },
        sort_keys=True,
        default=str,
    )
    versao = hashlib.sha256(base.encode()).hexdigest()[:16]
    alterado = getattr(pessoa, "atualizado_em", None)
    return {
        "pessoa_id": pessoa.id,
        "fc_maxima": pessoa.fc_maxima,
        "fc_minima": pessoa.fc_minima,
        "spo2_minima": pessoa.spo2_minima,
        "versao": versao,
        "alterado_em": alterado.isoformat() if alterado else "",
        # Níveis de bateria: o relógio avisa na própria tela e envia na hora ao entrar em cada faixa.
        "bateria": bateria,
    }


def _niveis_bateria_relogio(pessoa) -> list:
    try:
        from .bateria_service import para_relogio

        return para_relogio(pessoa)
    except Exception:
        return []


def revogar_dispositivo(dispositivo: Dispositivo) -> None:
    if dispositivo.revogado_em is None:
        dispositivo.revogado_em = timezone.now()
        dispositivo.save(update_fields=["revogado_em"])
