"""Possível queda: alerta na hora, sem esperar GPS nem endereço; a localização vem depois, na mesma ocorrência.

Fluxo:
1. O relógio manda o evento (com id único) assim que detecta. O servidor abre a Ocorrencia e avisa os contatos.
   Se já existe uma posição do momento da queda, o mapa vai junto (endereço só se já estiver em cache).
2. O relógio busca a posição e manda de novo o mesmo evento com "localizacao" (ou ela chega no envio normal).
   O servidor manda UMA mensagem complementar "Localização da possível queda" (com endereço).
3. Atraso: < 15 min alerta normal; até a janela (24 h) "recebida com atraso"; depois só histórico.
   Nenhuma queda válida é descartada sem registro.
"""
import logging
from datetime import timedelta

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Localizacao, Ocorrencia

logger = logging.getLogger(__name__)

# Sem id do relógio (app antigo): eventos a menos disso um do outro são a mesma queda.
MESMA_QUEDA_SEM_ID = timedelta(minutes=2)
# Depois disso não manda mais o complemento de localização (a informação já não ajuda).
VALIDADE_COMPLEMENTO = timedelta(hours=2)


def _gravar_posicao(pessoa, dispositivo, localizacao) -> Localizacao | None:
    """Posição que veio junto do evento (só com a localização autorizada no painel)."""
    from .localizacao_service import receber

    if not isinstance(localizacao, dict) or not pessoa.localizacao_ativa:
        return None
    if receber(dispositivo, [localizacao]) == 0:
        return None
    return Localizacao.objects.filter(pessoa=pessoa).order_by("-id").first()


def _posicao_para(pessoa, em, so_atual: bool = False) -> Localizacao | None:
    """Posição mais próxima do horário da queda.
    so_atual=False: aceita até 40 min antes (sai como "última localização conhecida").
    so_atual=True: só a capturada a partir de 5 min antes da queda (complemento)."""
    from .localizacao_service import POSICAO_DO_EVENTO, POSICAO_VALIDA

    inicio = em - (POSICAO_DO_EVENTO if so_atual else POSICAO_VALIDA)
    candidatas = list(
        Localizacao.objects.filter(pessoa=pessoa, momento__gte=inicio, momento__lte=em + VALIDADE_COMPLEMENTO)
        .select_related("dispositivo")
        .order_by("-momento")[:50]
    )
    if not candidatas:
        return None
    return min(candidatas, key=lambda p: abs((p.momento - em).total_seconds()))


def registrar_queda(
    loja, pessoa, dispositivo, chave: str, em, agora, localizacao=None, enviado_em=None, com_id=True,
    simulado=False, tempos_aparelho=None,
) -> dict:
    from .alerta_service import ATRASO_QUEDA_AVISO, disparar, janela_queda_atrasada
    from .localizacao_service import dados_posicao

    posicao = _gravar_posicao(pessoa, dispositivo, localizacao)
    existente = Ocorrencia.objects.filter(pessoa=pessoa, tipo="queda", chave=chave).first()
    if existente is None and not com_id:
        existente = Ocorrencia.objects.filter(
            pessoa=pessoa, tipo="queda", referencia_em__gte=em - MESMA_QUEDA_SEM_ID, referencia_em__lte=em + MESMA_QUEDA_SEM_ID,
        ).first()
    if existente is not None:
        # Mesma ocorrência reenviada: não repete o alerta. Se agora veio a posição, manda o complemento.
        if posicao is not None:
            agendar_complemento(loja, existente)
        return {"alertado": False, "repetido": True, "localizacao": posicao is not None}

    try:
        with transaction.atomic(using=pessoa._state.db):
            ocorrencia = Ocorrencia.objects.create(
                pessoa=pessoa, tipo="queda", chave=chave, aberta_em=agora, referencia_em=em, loja_id=pessoa.loja_id,
                dados={"local_enviado": False, "dispositivo_id": dispositivo.id, **({"simulado": True} if simulado else {})},
            )
    except IntegrityError:
        # Dois envios do mesmo evento ao mesmo tempo: o outro já abriu a ocorrência.
        return {"alertado": False, "repetido": True}

    atraso = agora - em
    if atraso < ATRASO_QUEDA_AVISO:
        tipo = "queda"
    elif atraso <= janela_queda_atrasada():
        tipo = "queda_atrasada"
    else:
        tipo = "queda_historica"
    from .teste_service import rede_do_item

    # Rede no instante da queda e rota do envio (relatadas pelo relógio): diagnóstico e motivo do atraso.
    extra = {"recebido_em": agora, **rede_do_item(tempos_aparelho or {})}
    destinos = None
    if simulado:
        from .teste_service import destinos_de_teste, tempos_do_aparelho

        destinos = destinos_de_teste(pessoa)
        extra.update({"teste": True, "simulado": True, "tempos_aparelho": tempos_do_aparelho(tempos_aparelho or {})})
    melhor = posicao or (_posicao_para(pessoa, em) if pessoa.localizacao_ativa else None)
    if melhor is not None:
        extra.update(dados_posicao(melhor, em, buscar_endereco=False))
    completo = bool(melhor is not None and extra.get("endereco") and not extra.get("posicao_antiga"))
    ocorrencia.dados = {
        **ocorrencia.dados,
        "tipo_alerta": tipo,
        "atraso_s": int(atraso.total_seconds()),
        "posicao_alerta_id": melhor.id if melhor is not None else None,
        # Alerta já saiu com posição atual e endereço: não precisa de complemento.
        "local_enviado": completo or tipo == "queda_historica",
    }
    ocorrencia.save(update_fields=["dados"])
    # Simulado sem contato de teste configurado: só histórico.
    enviar = tipo != "queda_historica" and (not simulado or destinos is not None)
    disparar(
        loja, pessoa, tipo, "", em, recebido_em=agora, extra=extra, ocorrencia=ocorrencia,
        enviado_aparelho_em=enviado_em, enviar=enviar, destinos=destinos if simulado else None,
    )
    # Posição atual sem endereço: o complemento busca o endereço. Sem posição atual: espera o relógio mandar.
    if not completo and tipo != "queda_historica" and melhor is not None and not extra.get("posicao_antiga"):
        agendar_complemento(loja, ocorrencia)
    return {"alertado": tipo != "queda_historica", "id": chave, "tipo": tipo}


def agendar_complemento(loja, ocorrencia) -> None:
    from .filas import FILA_SAUDE_ALERTAS, enfileirar

    if ocorrencia.dados.get("local_enviado"):
        return
    try:
        enfileirar(
            FILA_SAUDE_ALERTAS,
            f"lwk-saude-queda-local-{loja.id}-{ocorrencia.id}",
            "lwk_saude.queda_service.enviar_complemento",
            loja.id,
            ocorrencia.id,
        )
    except Exception:
        logger.exception("LWK Saúde: não enfileirou a localização da queda %s", ocorrencia.id)


def enviar_complemento(loja_id: int, ocorrencia_id: int) -> int:
    """Tarefa da fila: manda "Localização da possível queda" uma vez por ocorrência."""
    from .filas import liberar_conexoes

    try:
        return _enviar_complemento(loja_id, ocorrencia_id)
    finally:
        liberar_conexoes()


def _enviar_complemento(loja_id: int, ocorrencia_id: int) -> int:
    from superadmin.models import Loja

    from .alerta_service import disparar
    from .dispositivo_service import contexto_da_loja
    from .localizacao_service import dados_posicao

    loja = Loja.objects.filter(id=loja_id).first()
    if loja is None:
        return 0
    trava = f"lwk_saude:queda_local:{loja_id}:{ocorrencia_id}"
    if not cache.add(trava, 1, 120):
        return 0
    try:
        with contexto_da_loja(loja):
            ocorrencia = Ocorrencia.objects.select_related("pessoa").filter(id=ocorrencia_id, tipo="queda").first()
            if ocorrencia is None or ocorrencia.dados.get("local_enviado"):
                return 0
            pessoa = ocorrencia.pessoa
            if not pessoa.localizacao_ativa or timezone.now() - ocorrencia.aberta_em > VALIDADE_COMPLEMENTO:
                return 0
            # Só posição do momento da queda ou depois; a antiga já foi no alerta como "última conhecida".
            posicao = _posicao_para(pessoa, ocorrencia.referencia_em, so_atual=True)
            if posicao is None:
                return 0
            extra = dados_posicao(posicao, ocorrencia.referencia_em, buscar_endereco=True)
            destinos = None
            if ocorrencia.dados.get("simulado"):
                from .teste_service import destinos_de_teste

                destinos = destinos_de_teste(pessoa)
                if destinos is None:
                    return 0
                extra.update({"teste": True, "simulado": True})
            disparar(loja, pessoa, "queda_local", "", ocorrencia.referencia_em, extra=extra, ocorrencia=ocorrencia, destinos=destinos)
            ocorrencia.dados = {**ocorrencia.dados, "local_enviado": True, "posicao_id": posicao.id}
            ocorrencia.save(update_fields=["dados"])
            return 1
    finally:
        cache.delete(trava)


def posicao_recebida(loja, pessoa) -> None:
    """Chegou posição no envio normal: completa as quedas recentes que ainda estão sem localização."""
    if not pessoa.localizacao_ativa:
        return
    abertas = Ocorrencia.objects.filter(
        pessoa=pessoa, tipo="queda", aberta_em__gte=timezone.now() - VALIDADE_COMPLEMENTO,
    )
    for ocorrencia in abertas:
        if not ocorrencia.dados.get("local_enviado") and ocorrencia.dados.get("tipo_alerta") != "queda_historica":
            agendar_complemento(loja, ocorrencia)
