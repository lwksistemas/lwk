"""Avisos internos de vencimento. Não envia WhatsApp nem e-mail."""

from datetime import timedelta

from financeiro.lancamento_service import dinheiro
from financeiro.models import Aviso, AvisoPreferencia, Lancamento
from financeiro.permissao import pode


def _preferencia(usuario_id: int | None) -> AvisoPreferencia:
    pref = AvisoPreferencia.objects.filter(usuario_id=usuario_id).first()
    if pref is None:
        pref = AvisoPreferencia.objects.create(usuario_id=usuario_id)
    return pref


def apresentar_preferencia(pref: AvisoPreferencia) -> dict:
    return {"ativo": pref.ativo, "no_dia": pref.no_dia, "um_dia": pref.um_dia, "tres_dias": pref.tres_dias}


def listar_avisos(hoje, user=None, loja=None) -> dict:
    from financeiro.recorrencia_service import preparar_leitura

    preparar_leitura(hoje)
    usuario_id = getattr(user, "id", None)
    pref = _preferencia(usuario_id)
    if not pref.ativo:
        return {"preferencia": apresentar_preferencia(pref), "avisos": []}
    dias = [valor for valor, ligado in ((0, pref.no_dia), (1, pref.um_dia), (3, pref.tres_dias)) if ligado]
    avisos = []
    abertos = Lancamento.objects.filter(status=Lancamento.PREVISTO, suspensa=False).exclude(tipo=Lancamento.TRANSFERENCIA)
    for item in abertos:
        if user is not None and loja is not None:
            if item.compartilhado:
                if not pode(user, loja, "ver_compartilhados"):
                    continue
            elif item.responsavel_usuario_id != user.id:
                continue
        if dinheiro(item.valor_pago) >= dinheiro(item.valor):
            continue
        for antecedencia in dias:
            if item.data_vencimento - timedelta(days=antecedencia) != hoje:
                continue
            aviso, _criado = Aviso.objects.get_or_create(
                lancamento=item, usuario_id=usuario_id, dias_antes=antecedencia, vencimento=item.data_vencimento,
            )
            if aviso.lido:
                continue
            avisos.append({
                "id": aviso.id,
                "lancamento_id": item.id,
                "descricao": item.descricao,
                "tipo": item.tipo,
                "vencimento": item.data_vencimento.isoformat(),
                "valor": f"{dinheiro(item.valor) - dinheiro(item.valor_pago):f}",
                "dias_antes": antecedencia,
            })
    return {"preferencia": apresentar_preferencia(pref), "avisos": avisos}


def salvar_preferencia(dados, usuario_id: int | None) -> dict:
    pref = _preferencia(usuario_id)
    for campo in ("ativo", "no_dia", "um_dia", "tres_dias"):
        if campo in dados:
            setattr(pref, campo, bool(dados.get(campo)))
    pref.save()
    return apresentar_preferencia(pref)


def marcar_lido(aviso_id: int, usuario_id: int | None):
    Aviso.objects.filter(pk=aviso_id, usuario_id=usuario_id).update(lido=True)
