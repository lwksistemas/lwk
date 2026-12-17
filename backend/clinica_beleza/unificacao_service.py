"""Unificação manual de dois cadastros da mesma loja.

A origem passa a apontar para o principal. Os vínculos mudam de dono, sem cópia
e sem lançamento novo. A operação só acontece quando uma pessoa autorizada confirma.
"""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal

from django.db import connection, connections
from django.db.models import Sum
from django.utils import timezone

from .codigo_cliente import formatar_codigo_cliente, id_da_busca_por_codigo
from .estoque_service import tenant_atomic
from .cpf_paciente import cpf_valido
from core.cpf_utils import somente_digitos_documento

CAMPOS = (
    "nome",
    "cpf",
    "data_nascimento",
    "sexo",
    "telefone",
    "email",
    "endereco",
    "cidade",
    "estado",
    "convenio_id",
    "observacoes",
    "allow_whatsapp",
    "foto_url",
    "id_sistema_anterior",
    "tipo_registro_original",
    "data_cadastro_original",
    "data_importacao",
)

ROTULOS_CAMPO = {
    "nome": "Nome completo",
    "cpf": "CPF",
    "data_nascimento": "Data de nascimento",
    "sexo": "Sexo",
    "telefone": "Telefone",
    "email": "E-mail",
    "endereco": "Endereço",
    "cidade": "Cidade",
    "estado": "Estado",
    "convenio_id": "Convênio",
    "observacoes": "Observações",
    "allow_whatsapp": "WhatsApp (LGPD)",
    "foto_url": "Foto",
    "id_sistema_anterior": "ID no sistema anterior",
    "tipo_registro_original": "Tipo original",
    "data_cadastro_original": "Cadastro original",
    "data_importacao": "Data da importação",
}

ROTULOS_MODELO = {
    "appointment": "Agendamentos",
    "consulta": "Atendimentos",
    "consultaevolucao": "Evoluções",
    "prescricaomemed": "Receitas e atestados",
    "pacientefotoacompanhamento": "Fotografias",
    "documentoclinico": "Documentos",
    "orcamentoconsulta": "Orçamentos",
    "protocolocontrato": "Contratos e protocolos",
    "procedimentoanterior": "Procedimentos anteriores",
    "pedidocomprapaciente": "Pedidos de compra",
    "vendabalcao": "Vendas de balcão",
    "resultadoexamepaciente": "Exames",
    "patientanamnese": "Anamneses",
    "consultaassinaturatermo": "Termos assinados",
}

CAMPOS_IMPORTADOS = (
    "id_sistema_anterior",
    "tipo_registro_original",
    "data_cadastro_original",
    "data_importacao",
)

CAMPOS_PRESERVADOS = CAMPOS_IMPORTADOS + ("observacoes",)

ORDEM_REGISTROS = (
    "patientanamnese",
    "appointment",
    "consulta",
    "consultaevolucao",
    "pacientefotoacompanhamento",
    "retornos_isentos",
    "retornos_com_valor",
    "pagamentos",
    "parcelas",
    "orcamentoconsulta",
)


class UnificacaoErro(Exception):
    def __init__(self, message: str, *, conflitos: list | None = None, pausada: bool = False):
        self.message = message
        self.conflitos = conflitos or []
        self.pausada = pausada
        super().__init__(message)


def _vazio(valor) -> bool:
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    if isinstance(valor, bool):
        return False
    return False


def _digitos_telefone(valor) -> str:
    digitos = re.sub(r"\D", "", str(valor or ""))
    if digitos.startswith("55") and len(digitos) >= 12:
        digitos = digitos[2:]
    return digitos


def _formatar_telefone(valor) -> str:
    digitos = _digitos_telefone(valor)
    if len(digitos) == 11:
        return f"({digitos[:2]}) {digitos[2:7]}-{digitos[7:]}"
    if len(digitos) == 10:
        return f"({digitos[:2]}) {digitos[2:6]}-{digitos[6:]}"
    return "" if valor is None else str(valor)


def _formatar_data(valor) -> str:
    if not valor:
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y")
    texto = str(valor)
    achado = re.match(r"^(\d{4})-(\d{2})-(\d{2})", texto)
    if achado:
        return f"{achado.group(3)}/{achado.group(2)}/{achado.group(1)}"
    return texto


def _dados_lidos(paciente) -> dict:
    cache = getattr(paciente, "_leitura_unificacao", None)
    if cache is None:
        from .dados_cadastro import montar_dados_cadastro

        cache = montar_dados_cadastro(paciente)
        paciente._leitura_unificacao = cache
    return cache


def _exibir(paciente, campo: str) -> str:
    if campo in CAMPOS_IMPORTADOS:
        return str(_dados_lidos(paciente).get(campo) or "")
    valor = getattr(paciente, campo, None)
    if campo == "convenio_id":
        convenio = getattr(paciente, "convenio", None)
        return (getattr(convenio, "nome", "") or "") if paciente.convenio_id else ""
    if campo == "allow_whatsapp":
        return "Autorizado" if valor else "Não autorizado"
    if campo == "sexo":
        return {"M": "Masculino", "F": "Feminino"}.get(valor or "", "")
    if campo == "telefone":
        return _formatar_telefone(valor)
    if hasattr(valor, "strftime"):
        return _formatar_data(valor)
    return "" if valor is None else str(valor)


def _valor_bruto(paciente, campo: str):
    valor = getattr(paciente, campo, None)
    if isinstance(valor, bool):
        return valor
    if valor is None:
        return None
    if hasattr(valor, "isoformat"):
        return valor.isoformat()[:10]
    return valor


def _foto(paciente) -> dict:
    return {
        "codigo": formatar_codigo_cliente(paciente.id),
        "id": paciente.id,
        "nome": paciente.nome or "",
        "criado_em": paciente.created_at.isoformat() if paciente.created_at else "",
        "campos": {campo: _exibir(paciente, campo) for campo in CAMPOS},
        "valores": {campo: _valor_bruto(paciente, campo) for campo in CAMPOS},
    }


def _relacoes():
    from .models import Patient

    for rel in Patient._meta.related_objects:
        if rel.field.name == "unificado_em":
            continue
        yield rel


def _classificar_retornos(paciente_id: int) -> tuple[int, int]:
    """Mesma leitura do prontuário: isento não tem taxa nem procedimento; com valor mantém a marcação."""
    from decimal import Decimal

    from .models import Consulta

    isentos = 0
    com_valor = 0
    consultas = Consulta.objects.filter(
        patient_id=paciente_id,
        retorno_gratuito=True,
    ).select_related("appointment", "appointment__procedure")
    for consulta in consultas:
        total = Decimal(str(consulta.valor_consulta or 0))
        agenda = consulta.appointment
        if agenda is not None:
            total += Decimal(str(agenda.valor_total or 0))
        if total > Decimal("0.009"):
            com_valor += 1
        else:
            isentos += 1
    return isentos, com_valor


def mensagem_bloqueio_lancamento(paciente) -> str:
    """Cadastro unificado não recebe movimento novo. A transferência usa update() e não passa por aqui."""
    if paciente is None:
        return ""
    paciente_id = paciente if isinstance(paciente, int) else getattr(paciente, "pk", None)
    if not paciente_id:
        return ""
    from .models import Patient

    if Patient.objects.filter(pk=paciente_id, unificado_em_id__isnull=False).exists():
        return "Este cadastro foi unificado e não recebe novas movimentações."
    return ""


def _contagens(paciente_id: int) -> dict:
    from .models.financeiro import PaymentParcela

    mapa = {}
    for rel in _relacoes():
        chave = rel.related_model._meta.model_name
        total = rel.related_model.objects.filter(**{rel.field.name: paciente_id}).count()
        mapa[chave] = {
            "rotulo": ROTULOS_MODELO.get(chave, str(rel.related_model._meta.verbose_name_plural)),
            "quantidade": total,
            "exclusivo": bool(rel.one_to_one),
        }
    isentos, com_valor = _classificar_retornos(paciente_id)
    mapa["retornos_isentos"] = {
        "rotulo": "Retornos isentos",
        "quantidade": isentos,
        "exclusivo": False,
    }
    mapa["retornos_com_valor"] = {
        "rotulo": "Retornos com valor",
        "quantidade": com_valor,
        "exclusivo": False,
    }
    pagamentos = _ids_pagamento(paciente_id)
    mapa["pagamentos"] = {
        "rotulo": "Pagamentos",
        "quantidade": len(pagamentos),
        "exclusivo": False,
    }
    mapa["parcelas"] = {
        "rotulo": "Parcelamentos",
        "quantidade": PaymentParcela.objects.filter(payment_id__in=pagamentos).count() if pagamentos else 0,
        "exclusivo": False,
    }
    return mapa


def _quantidades(paciente_id: int) -> dict:
    itens = []
    for chave, info in _contagens(paciente_id).items():
        if not info["quantidade"]:
            continue
        itens.append({"chave": chave, "rotulo": info["rotulo"], "quantidade": info["quantidade"]})
    return {"itens": itens}


def _registros(origem_id: int, principal_id: int) -> list[dict]:
    """Quantidade que ficará de fato no cadastro principal, sem somar o que não pode ser transferido."""
    origem = _contagens(origem_id)
    principal = _contagens(principal_id)
    chaves = list(ORDEM_REGISTROS)
    for chave in list(origem) + list(principal):
        if chave not in chaves:
            chaves.append(chave)
    linhas = []
    for chave in chaves:
        item_origem = origem.get(chave) or {"rotulo": chave, "quantidade": 0, "exclusivo": False}
        item_principal = principal.get(chave) or item_origem
        qtd_origem = int((origem.get(chave) or {}).get("quantidade") or 0)
        qtd_principal = int((principal.get(chave) or {}).get("quantidade") or 0)
        if not qtd_origem and not qtd_principal:
            continue
        exclusivo = bool(item_origem.get("exclusivo") or item_principal.get("exclusivo"))
        fica = qtd_principal if exclusivo and qtd_origem and qtd_principal else qtd_origem + qtd_principal
        linhas.append({
            "chave": chave,
            "rotulo": item_principal.get("rotulo") or item_origem.get("rotulo") or chave,
            "origem": qtd_origem,
            "principal": qtd_principal,
            "apos": fica,
        })
    return linhas


def _ids_pagamento(paciente_id: int) -> set[int]:
    from .models import Payment

    ids = set(Payment.objects.filter(appointment__patient_id=paciente_id).values_list("id", flat=True))
    ids |= set(Payment.objects.filter(venda_balcao__paciente_id=paciente_id).values_list("id", flat=True))
    return ids


def _financeiro(paciente_id: int) -> dict:
    from .models import Payment, ProcedimentoAnterior

    ids = _ids_pagamento(paciente_id)
    total = Decimal("0")
    if ids:
        total = Payment.objects.filter(pk__in=ids).aggregate(s=Sum("amount"))["s"] or Decimal("0")
    anterior = ProcedimentoAnterior.objects.filter(patient_id=paciente_id).aggregate(
        valor=Sum("valor"), pago=Sum("valor_pago"),
    )
    saldo = (anterior["valor"] or Decimal("0")) - (anterior["pago"] or Decimal("0"))
    return {
        "valor_pagamentos": f"{total:.2f}",
        "saldo_procedimentos_anteriores": f"{saldo:.2f}",
    }


def _soma_financeiro(a: dict, b: dict) -> dict:
    return {
        "valor_pagamentos": f"{(Decimal(a['valor_pagamentos']) + Decimal(b['valor_pagamentos'])):.2f}",
        "saldo_procedimentos_anteriores": (
            f"{(Decimal(a['saldo_procedimentos_anteriores']) + Decimal(b['saldo_procedimentos_anteriores'])):.2f}"
        ),
    }


def _principal_final(paciente):
    vistos = set()
    atual = paciente
    while atual.unificado_em_id:
        if atual.id in vistos:
            raise UnificacaoErro("Os cadastros formam uma referência circular.")
        vistos.add(atual.id)
        atual = atual.unificado_em
    return atual


def _carregar_par(origem_id: int, principal_id: int):
    from .models import Patient

    if origem_id == principal_id:
        raise UnificacaoErro("Escolha dois cadastros diferentes.")
    origem = Patient.objects.select_related("convenio", "unificado_em").filter(pk=origem_id).first()
    principal = Patient.objects.select_related("convenio", "unificado_em").filter(pk=principal_id).first()
    if origem is None or principal is None:
        raise UnificacaoErro("Cadastro não encontrado nesta clínica.")
    from tenants.middleware import get_current_loja_id

    loja_atual = get_current_loja_id()
    if origem.loja_id != principal.loja_id or (
        loja_atual and (origem.loja_id != loja_atual or principal.loja_id != loja_atual)
    ):
        raise UnificacaoErro("Os cadastros precisam ser da mesma clínica.")
    if origem.unificado_em_id:
        raise UnificacaoErro(
            f"O {formatar_codigo_cliente(origem.id)} já foi unificado ao "
            f"{formatar_codigo_cliente(origem.unificado_em_id)}."
        )
    principal = _principal_final(principal)
    if principal.id == origem.id:
        raise UnificacaoErro("Esse destino aponta de volta para o cadastro de origem.")
    return origem, principal


def _comparar_campos(origem, principal) -> list[dict]:
    cpf_origem = somente_digitos_documento(origem.cpf)
    cpf_principal = somente_digitos_documento(principal.cpf)
    bloqueio_cpf = bool(
        cpf_valido(cpf_origem) and cpf_valido(cpf_principal) and cpf_origem != cpf_principal
    )
    linhas = []
    for campo in CAMPOS:
        vo = getattr(origem, campo, None)
        vp = getattr(principal, campo, None)
        if campo == "telefone":
            igual = _digitos_telefone(vo) == _digitos_telefone(vp)
        else:
            igual = _exibir(origem, campo) == _exibir(principal, campo)
        sugestao = "principal"
        if campo == "allow_whatsapp" and bool(vo) != bool(vp):
            sugestao = "origem" if not vo else "principal"
            if not vp:
                sugestao = "principal"
            if not vo:
                sugestao = "origem"
        elif _vazio(vp) and not _vazio(vo):
            sugestao = "origem"
        elif _vazio(vo) and not _vazio(vp):
            sugestao = "principal"
        linhas.append({
            "campo": campo,
            "rotulo": ROTULOS_CAMPO[campo],
            "origem": _exibir(origem, campo),
            "principal": _exibir(principal, campo),
            "diferente": not igual,
            "sugestao": sugestao,
            "preserva_ambos": campo in CAMPOS_PRESERVADOS,
        })
    return linhas, bloqueio_cpf


def prever(origem_id: int, principal_id: int, usuario=None) -> dict:
    origem, principal = _carregar_par(origem_id, principal_id)
    linhas, bloqueio_cpf = _comparar_campos(origem, principal)
    fin_origem = _financeiro(origem.id)
    fin_principal = _financeiro(principal.id)
    avisos = []
    for rel in _relacoes():
        if not rel.one_to_one:
            continue
        campo = rel.field.name
        tem_origem = rel.related_model.objects.filter(**{campo: origem.id}).exists()
        tem_principal = rel.related_model.objects.filter(**{campo: principal.id}).exists()
        if tem_origem and tem_principal:
            rotulo = ROTULOS_MODELO.get(rel.related_model._meta.model_name, rel.related_model._meta.verbose_name)
            avisos.append(
                f"{rotulo}: os dois cadastros já têm esse registro. O da origem permanece nele, sem cópia."
            )
    if any(linha["campo"] == "allow_whatsapp" and linha["diferente"] for linha in linhas):
        avisos.append(
            "A autorização de WhatsApp recusada permanece recusada. A unificação não concede essa autorização."
        )
    return {
        "origem": _foto(origem),
        "principal": _foto(principal),
        "campos": linhas,
        "bloqueio_cpf": bloqueio_cpf,
        "quantidades_origem": _quantidades(origem.id),
        "quantidades_principal": _quantidades(principal.id),
        "registros": _registros(origem.id, principal.id),
        "financeiro_origem": fin_origem,
        "financeiro_principal": fin_principal,
        "financeiro_resultado": _soma_financeiro(fin_origem, fin_principal),
        "avisos": avisos,
        "revisao": {"origem": _marcar_revisao(origem), "principal": _marcar_revisao(principal)},
        "execucao_habilitada": execucao_deste_par(origem, principal, usuario),
        "mensagem_execucao": _mensagem_execucao(origem, principal, usuario),
        "mensagem": (
            f"O {formatar_codigo_cliente(principal.id)} permanece ativo. "
            f"O {formatar_codigo_cliente(origem.id)} fica com a situação Unificado "
            f"e os vínculos passam para o {formatar_codigo_cliente(principal.id)}."
        ),
    }


def execucao_habilitada() -> bool:
    """A execução fica pausada até a primeira unificação real ser autorizada.

    As permissões definitivas não dependem desta chave.
    """
    from django.conf import settings

    return bool(getattr(settings, "UNIFICACAO_EXECUCAO_HABILITADA", False))


def _restricao() -> dict:
    from django.conf import settings

    valor = getattr(settings, "UNIFICACAO_EXECUCAO_RESTRICAO", None) or {}
    return valor if isinstance(valor, dict) else {}


def _ids_regra(regra: dict, chave: str) -> list[int]:
    ids = []
    for item in regra.get(chave) or []:
        try:
            ids.append(int(item))
        except (TypeError, ValueError):
            continue
    return ids


def _pares_regra(regra: dict) -> list[tuple[int, int]]:
    pares = []
    for item in regra.get("pares") or []:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        try:
            pares.append((int(item[0]), int(item[1])))
        except (TypeError, ValueError):
            continue
    return pares


def _motivo_restricao(origem, principal, usuario) -> str | None:
    """None quando não há trava ou quando este usuário, esta loja e este par estão autorizados."""
    regra = _restricao()
    if not regra:
        return None
    usuarios = _ids_regra(regra, "usuario_ids")
    if usuarios and getattr(usuario, "id", None) not in usuarios:
        return "Esta operação não está liberada para este usuário."
    lojas = _ids_regra(regra, "loja_ids")
    if lojas and getattr(origem, "loja_id", None) not in lojas:
        return "Esta operação não está liberada para esta clínica."
    pares = _pares_regra(regra)
    if pares and (origem.id, principal.id) not in pares:
        return "Esta operação não está liberada para este par de cadastros."
    return None


def _limite_atingido(loja_id: int) -> bool:
    regra = _restricao()
    if regra.get("maximo") is None:
        return False
    try:
        maximo = int(regra["maximo"])
    except (TypeError, ValueError):
        return False
    from .models import UnificacaoCadastro

    concluidas = UnificacaoCadastro.objects.filter(
        loja_id=loja_id,
        situacao=UnificacaoCadastro.SITUACAO_CONCLUIDA,
    ).count()
    return concluidas >= maximo


def execucao_deste_par(origem, principal, usuario) -> bool:
    if not execucao_habilitada():
        return False
    if not acesso(usuario, getattr(origem, "loja_id", None)).get("pode_unificar"):
        return False
    if _motivo_restricao(origem, principal, usuario):
        return False
    if _limite_atingido(getattr(origem, "loja_id", None)):
        return False
    return True


def _mensagem_execucao(origem, principal, usuario) -> str:
    if execucao_deste_par(origem, principal, usuario):
        return ""
    if not execucao_habilitada():
        return (
            "A comparação está disponível. A execução permanece pausada "
            "até a aprovação da primeira unificação controlada."
        )
    if not acesso(usuario, getattr(origem, "loja_id", None)).get("pode_unificar"):
        return "Você não tem permissão para esta operação."
    if _limite_atingido(getattr(origem, "loja_id", None)):
        return (
            "A primeira unificação controlada já foi registrada. "
            "As demais permanecem bloqueadas até a conferência."
        )
    return _motivo_restricao(origem, principal, usuario) or "A execução controlada não está liberada."


def _exigir_autorizacao(usuario, loja_id, *, reverter_operacao: bool = False) -> None:
    info = acesso(usuario, loja_id)
    if info.get("pode_reverter" if reverter_operacao else "pode_unificar"):
        return
    raise UnificacaoErro("Você não tem permissão para esta operação.")


def _exigir_restricao(origem, principal, usuario) -> None:
    motivo = _motivo_restricao(origem, principal, usuario)
    if motivo:
        raise UnificacaoErro(motivo, pausada=True)


def principal_ativo_id(paciente_id: int | None) -> int | None:
    """Segue a cadeia até o cadastro que permanece ativo."""
    if not paciente_id:
        return None
    from .models import Patient

    atual = paciente_id
    vistos: set[int] = set()
    while atual and atual not in vistos:
        vistos.add(atual)
        destino = Patient.objects.filter(pk=atual).values_list("unificado_em_id", flat=True).first()
        if not destino:
            break
        atual = destino
    if atual == paciente_id:
        return None
    return atual


def _marcar_revisao(paciente) -> str:
    return paciente.updated_at.isoformat() if paciente.updated_at else ""


def _aplicar_campos(origem, principal, escolhas: dict) -> None:
    cpf_origem = somente_digitos_documento(origem.cpf)
    cpf_principal = somente_digitos_documento(principal.cpf)
    if cpf_valido(cpf_origem) and cpf_valido(cpf_principal) and cpf_origem != cpf_principal:
        raise UnificacaoErro(
            "Os dois cadastros têm CPFs válidos diferentes. Esclareça a divergência antes de unificar."
        )
    for campo in CAMPOS:
        escolha = (escolhas or {}).get(campo) or "principal"
        if escolha not in ("origem", "principal"):
            raise UnificacaoErro("A escolha de um campo é inválida.")
        if campo in CAMPOS_PRESERVADOS or escolha != "origem":
            continue
        valor = getattr(origem, campo)
        if campo == "allow_whatsapp" and not bool(getattr(principal, campo)) and bool(valor):
            continue
        if _vazio(valor) and not _vazio(getattr(principal, campo)):
            continue
        setattr(principal, campo, valor)


def _mover_vinculos(origem_id: int, principal_id: int) -> dict:
    movidos = {}
    for rel in _relacoes():
        campo = rel.field.name
        modelo = rel.related_model
        ids = list(modelo.objects.filter(**{campo: origem_id}).values_list("pk", flat=True))
        if not ids:
            continue
        chave = modelo._meta.model_name
        if rel.one_to_one and modelo.objects.filter(**{campo: principal_id}).exists():
            movidos[chave] = {"ids": ids, "movidos": [], "permaneceram": ids}
            continue
        modelo.objects.filter(pk__in=ids).update(**{campo: principal_id})
        if chave == "patientanamnese":
            modelo.objects.filter(pk__in=ids).update(cadastro_origem_id=origem_id)
        movidos[chave] = {"ids": ids, "movidos": ids, "permaneceram": []}
    return movidos


def _conexao_tenant():
    from tenants.middleware import get_current_tenant_db

    db = get_current_tenant_db()
    if db and db != "default":
        return connections[db]
    return connection


def _travar(loja_id: int, origem_id: int, principal_id: int) -> None:
    conn = _conexao_tenant()
    if conn.vendor != "postgresql":
        return
    chave = f"unificacao:{loja_id}:{min(origem_id, principal_id)}:{max(origem_id, principal_id)}"
    valor = int.from_bytes(hashlib.sha256(chave.encode()).digest()[:8], "big", signed=True)
    with conn.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [valor])


def _juntar_observacoes(origem, principal) -> str:
    def normalizar(texto: str) -> str:
        return re.sub(r"\s+", " ", (texto or "").strip())

    atual = (principal.observacoes or "").strip()
    vindo = (origem.observacoes or "").strip()
    atual_norm = normalizar(atual)
    vindo_norm = normalizar(vindo)
    if not vindo_norm or vindo_norm == atual_norm or (atual_norm and vindo_norm in atual_norm):
        return atual
    if not atual_norm or atual_norm in vindo_norm:
        return vindo
    return (
        f"Observações do {formatar_codigo_cliente(principal.id)}:\n{atual}\n\n"
        f"Observações do {formatar_codigo_cliente(origem.id)}:\n{vindo}"
    )


def _ids_antigos(paciente) -> list[str]:
    vistos: list[str] = []

    def acrescentar(valor) -> None:
        texto = str(valor or "").strip()
        if texto and texto not in vistos:
            vistos.append(texto[:40])

    acrescentar(getattr(paciente, "id_sistema_anterior", ""))
    for item in getattr(paciente, "ids_sistema_anterior", None) or []:
        acrescentar(item)
    acrescentar(_dados_lidos(paciente).get("id_sistema_anterior"))
    return vistos


def _unir_ids(origem, principal) -> list[str]:
    juntos: list[str] = []
    for item in _ids_antigos(principal) + _ids_antigos(origem):
        if item not in juntos:
            juntos.append(item)
    return juntos


def confirmar(*, origem_id: int, principal_id: int, motivo: str, escolhas: dict, usuario, revisao: dict | None = None) -> dict:
    if not execucao_habilitada():
        raise UnificacaoErro(
            "A execução da unificação está pausada até a aprovação da primeira operação controlada.",
            pausada=True,
        )
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise UnificacaoErro("Informe o motivo da unificação.")
    from .models import Patient, UnificacaoCadastro

    with tenant_atomic():
        origem, principal = _carregar_par(origem_id, principal_id)
        origem = Patient.objects.select_for_update().get(pk=origem.id)
        principal = Patient.objects.select_for_update().get(pk=principal.id)
        _travar(origem.loja_id, origem.id, principal.id)
        _exigir_autorizacao(usuario, origem.loja_id)
        _exigir_restricao(origem, principal, usuario)
        if _limite_atingido(origem.loja_id):
            raise UnificacaoErro(
                "A primeira unificação controlada já foi registrada. As demais permanecem bloqueadas até a conferência.",
                pausada=True,
            )
        if not revisao or revisao.get("origem") != _marcar_revisao(origem) or revisao.get("principal") != _marcar_revisao(principal):
            raise UnificacaoErro("Os cadastros mudaram desde a conferência. Abra a comparação novamente.")
        if UnificacaoCadastro.objects.filter(
            origem_id=origem.id, situacao=UnificacaoCadastro.SITUACAO_CONCLUIDA,
        ).exists():
            raise UnificacaoErro("Esta unificação já foi registrada.")
        antes = {"origem": _foto(origem), "principal": _foto(principal)}
        antes["origem"]["ids_sistema_anterior"] = list(origem.ids_sistema_anterior or [])
        antes["principal"]["ids_sistema_anterior"] = list(principal.ids_sistema_anterior or [])
        fin_antes = {"origem": _financeiro(origem.id), "principal": _financeiro(principal.id)}
        _aplicar_campos(origem, principal, escolhas)
        principal.observacoes = _juntar_observacoes(origem, principal)
        principal.ids_sistema_anterior = _unir_ids(origem, principal)
        principal.save()
        vinculos = _mover_vinculos(origem.id, principal.id)
        vinculos.update(_mover_vinculos(origem.id, principal.id))
        redirecionados = list(Patient.objects.filter(unificado_em=origem).values_list("pk", flat=True))
        if redirecionados:
            Patient.objects.filter(pk__in=redirecionados).update(unificado_em=principal)
            vinculos["cadastros_redirecionados"] = {"ids": redirecionados, "movidos": redirecionados, "permaneceram": []}
        agora = timezone.now()
        origem.unificado_em = principal
        origem.unificado_em_data = agora
        origem.is_active = False
        origem.save(update_fields=["unificado_em", "unificado_em_data", "is_active", "updated_at"])
        quantidades = {
            "origem": _quantidades(origem.id),
            "principal": _quantidades(principal.id),
        }
        mensagem = (
            f"O {formatar_codigo_cliente(principal.id)} permanece ativo. "
            f"O {formatar_codigo_cliente(origem.id)} fica com a situação Unificado "
            f"e os vínculos passam para o {formatar_codigo_cliente(principal.id)}."
        )
        registro = UnificacaoCadastro.objects.create(
            loja_id=origem.loja_id,
            origem_id=origem.id,
            principal_id=principal.id,
            origem_codigo=formatar_codigo_cliente(origem.id),
            principal_codigo=formatar_codigo_cliente(principal.id),
            motivo=motivo[:500],
            usuario_id=getattr(usuario, "id", None),
            usuario_nome=((getattr(usuario, "get_full_name", lambda: "")() or getattr(usuario, "username", "")) or "")[:150],
            dados_antes=antes,
            dados_depois={"principal": _foto(principal), "origem": _foto(origem)},
            vinculos=vinculos,
            quantidades=quantidades,
            financeiro_antes=fin_antes,
            financeiro_depois={"principal": _financeiro(principal.id), "origem": _financeiro(origem.id)},
        )
    return {"id": registro.id, "principal_id": principal.id, "mensagem": mensagem}


def reverter(*, unificacao_id: int, motivo: str, usuario) -> dict:
    if not execucao_habilitada():
        raise UnificacaoErro(
            "A execução da unificação está pausada até a aprovação da primeira operação controlada.",
            pausada=True,
        )
    motivo = (motivo or "").strip()
    if len(motivo) < 5:
        raise UnificacaoErro("Informe o motivo da reversão.")
    from .models import Patient, UnificacaoCadastro

    with tenant_atomic():
        registro = UnificacaoCadastro.objects.select_for_update().filter(pk=unificacao_id).first()
        if registro is None:
            raise UnificacaoErro("Unificação não encontrada.")
        if registro.situacao != UnificacaoCadastro.SITUACAO_CONCLUIDA:
            raise UnificacaoErro("Esta unificação já foi revertida.")
        origem = Patient.objects.select_for_update().filter(pk=registro.origem_id).first()
        principal = Patient.objects.select_for_update().filter(pk=registro.principal_id).first()
        if origem is None or principal is None:
            raise UnificacaoErro("Um dos cadastros não está mais disponível.")
        if origem.loja_id != principal.loja_id or registro.loja_id not in (None, origem.loja_id):
            raise UnificacaoErro("Os cadastros precisam ser da mesma clínica.")
        _exigir_autorizacao(usuario, origem.loja_id, reverter_operacao=True)
        _exigir_restricao(origem, principal, usuario)
        _travar(registro.loja_id, origem.id, principal.id)
        conflitos = _conflitos_reversao(registro, origem, principal)
        if conflitos:
            raise UnificacaoErro(
                "A reversão automática foi bloqueada. Há alterações posteriores.",
                conflitos=conflitos,
            )
        redirecionados = ((registro.vinculos or {}).get("cadastros_redirecionados") or {}).get("movidos") or []
        if redirecionados:
            Patient.objects.filter(pk__in=redirecionados, unificado_em_id=principal.id).update(unificado_em_id=origem.id)
        for chave, info in (registro.vinculos or {}).items():
            if chave == "cadastros_redirecionados":
                continue
            ids = info.get("movidos") or []
            if not ids:
                continue
            rel = next((item for item in _relacoes() if item.related_model._meta.model_name == chave), None)
            if rel is None:
                continue
            atualizacao = {rel.field.name: origem.id}
            if chave == "patientanamnese":
                atualizacao["cadastro_origem_id"] = None
            rel.related_model.objects.filter(pk__in=ids, **{rel.field.name: principal.id}).update(**atualizacao)
        dados = (registro.dados_antes or {}).get("principal") or {}
        valores = dados.get("valores") or {}
        for campo, valor in valores.items():
            if campo in ("data_nascimento", "data_cadastro_original", "data_importacao"):
                setattr(principal, campo, valor or None)
            else:
                setattr(principal, campo, valor)
        if "ids_sistema_anterior" in dados:
            principal.ids_sistema_anterior = list(dados.get("ids_sistema_anterior") or [])
        principal.save()
        origem.unificado_em = None
        origem.unificado_em_data = None
        origem.is_active = True
        origem.save(update_fields=["unificado_em", "unificado_em_data", "is_active", "updated_at"])
        registro.situacao = UnificacaoCadastro.SITUACAO_REVERTIDA
        registro.revertida_em = timezone.now()
        registro.revertida_por_id = getattr(usuario, "id", None)
        registro.revertida_por_nome = ((getattr(usuario, "get_full_name", lambda: "")() or getattr(usuario, "username", "")) or "")[:150]
        registro.motivo_reversao = motivo[:500]
        registro.save()
    return {"id": registro.id, "mensagem": "A unificação foi revertida. Os vínculos informados voltaram ao cadastro de origem."}


def _conflitos_reversao(registro, origem, principal) -> list[str]:
    from .models import Patient

    conflitos = []
    if origem.unificado_em_id != principal.id:
        conflitos.append("O cadastro de origem não aponta mais para esse principal.")
    if principal.unificado_em_id:
        conflitos.append("O cadastro principal também foi unificado depois desta operação.")
    from .models import UnificacaoCadastro

    if UnificacaoCadastro.objects.filter(
        origem_id=principal.id,
        situacao=UnificacaoCadastro.SITUACAO_CONCLUIDA,
    ).exclude(pk=registro.pk).exists():
        conflitos.append("Existe uma unificação posterior a partir deste cadastro principal.")
    redirecionados = ((registro.vinculos or {}).get("cadastros_redirecionados") or {}).get("movidos") or []
    if redirecionados and Patient.objects.filter(pk__in=redirecionados).exclude(unificado_em_id=principal.id).exists():
        conflitos.append("Um cadastro já unificado a esta origem não aponta mais para o principal.")
    if Patient.objects.filter(unificado_em=origem).exclude(pk=origem.id).exists():
        conflitos.append("Outro cadastro passou a apontar para a origem depois da unificação.")
    for chave, info in (registro.vinculos or {}).items():
        movidos = set(info.get("movidos") or [])
        rel = next((item for item in _relacoes() if item.related_model._meta.model_name == chave), None)
        if rel is None:
            continue
        atuais = set(rel.related_model.objects.filter(**{rel.field.name: principal.id}).values_list("pk", flat=True))
        novos = atuais - movidos - set(info.get("permaneceram") or [])
        # Records that were already on the principal before the merge are not "new".
        # We only stored moved ids. Anything on the principal that is not in movidos
        # may be pre-existing. Compare with created time when the model has it.
        campo_data = "created_at" if any(f.name == "created_at" for f in rel.related_model._meta.fields) else None
        if campo_data and registro.criado_em:
            posteriores = rel.related_model.objects.filter(
                **{rel.field.name: principal.id, f"{campo_data}__gt": registro.criado_em},
            ).exclude(pk__in=movidos)
            if posteriores.exists():
                conflitos.append(
                    f"{ROTULOS_MODELO.get(chave, chave)}: há registro novo no cadastro principal depois da unificação."
                )
        faltando = movidos - atuais
        if faltando:
            conflitos.append(
                f"{ROTULOS_MODELO.get(chave, chave)}: {len(faltando)} registro(s) transferido(s) não está mais no principal."
            )
        del novos
    return conflitos


def localizar_principal(codigo_ou_id: str, *, origem_id: int, usuario=None):
    from .models import Patient

    bruto = (codigo_ou_id or "").strip()
    ident = id_da_busca_por_codigo(bruto)
    if ident is None and bruto.isdigit():
        ident = int(bruto)
    if ident is None:
        raise UnificacaoErro("Informe o código do cadastro principal.")
    if not Patient.objects.filter(pk=ident).exists():
        raise UnificacaoErro("Nenhum cadastro com esse código nesta clínica.")
    return prever(origem_id, ident, usuario=usuario)


def acesso(user, loja_id) -> dict:
    """Dono da loja ou perfil Administrador nesta loja. O mesmo vínculo das demais funções administrativas.

    Não consulta especialidade nem a opção de atuar como profissional.
    Um administrador numa loja e profissional noutra só unifica onde o perfil é Administrador.
    """
    from superadmin.models import Loja, ProfissionalUsuario

    superuser = bool(getattr(user, "is_superuser", False))
    loja = Loja.objects.filter(pk=loja_id).only("owner_id").first() if loja_id else None
    proprietario = superuser or bool(loja and loja.owner_id == getattr(user, "id", None))
    admin = False
    if loja_id and not proprietario:
        admin = ProfissionalUsuario.objects.filter(
            user_id=getattr(user, "id", None),
            loja_id=loja_id,
            perfil=ProfissionalUsuario.PERFIL_ADMINISTRADOR,
        ).exists()
    autorizado = proprietario or admin
    return {"pode_unificar": autorizado, "pode_reverter": autorizado}


def paciente_unificado(paciente_id: int) -> bool:
    from .models import Patient

    return Patient.objects.filter(pk=paciente_id, unificado_em_id__isnull=False).exists()
