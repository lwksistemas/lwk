"""Unificação manual de dois cadastros da mesma loja.

A origem passa a apontar para o principal. Os vínculos mudam de dono, sem cópia
e sem lançamento novo. A operação só acontece quando uma pessoa autorizada confirma.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal

from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from .codigo_cliente import formatar_codigo_cliente, id_da_busca_por_codigo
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


def _exibir(paciente, campo: str) -> str:
    valor = getattr(paciente, campo, None)
    if campo == "convenio_id":
        convenio = getattr(paciente, "convenio", None)
        return (getattr(convenio, "nome", "") or "") if paciente.convenio_id else ""
    if campo == "allow_whatsapp":
        return "Autorizado" if valor else "Não autorizado"
    if campo == "sexo":
        return {"M": "Masculino", "F": "Feminino"}.get(valor or "", "")
    if hasattr(valor, "isoformat"):
        return valor.isoformat()[:10]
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


def _quantidades(paciente_id: int) -> dict:
    from .models import Consulta, Payment
    from .models.financeiro import PaymentParcela

    itens = []
    for rel in _relacoes():
        chave = rel.related_model._meta.model_name
        total = rel.related_model.objects.filter(**{rel.field.name: paciente_id}).count()
        if not total:
            continue
        itens.append({
            "chave": chave,
            "rotulo": ROTULOS_MODELO.get(chave, rel.related_model._meta.verbose_name_plural),
            "quantidade": total,
        })
    retornos = Consulta.objects.filter(patient_id=paciente_id, retorno_gratuito=True).count()
    if retornos:
        itens.append({"chave": "retornos", "rotulo": "Retornos", "quantidade": retornos})
    pagamentos = _ids_pagamento(paciente_id)
    if pagamentos:
        itens.append({"chave": "pagamentos", "rotulo": "Pagamentos", "quantidade": len(pagamentos)})
        parcelas = PaymentParcela.objects.filter(payment_id__in=pagamentos).count()
        if parcelas:
            itens.append({"chave": "parcelas", "rotulo": "Parcelamentos", "quantidade": parcelas})
    return {"itens": itens}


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
    if origem.loja_id != principal.loja_id:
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
        })
    return linhas, bloqueio_cpf


def prever(origem_id: int, principal_id: int) -> dict:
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
        "financeiro_origem": fin_origem,
        "financeiro_principal": fin_principal,
        "financeiro_resultado": _soma_financeiro(fin_origem, fin_principal),
        "avisos": avisos,
        "revisao": {"origem": _marcar_revisao(origem), "principal": _marcar_revisao(principal)},
        "execucao_habilitada": execucao_habilitada(),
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
        if escolha != "origem":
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
        movidos[chave] = {"ids": ids, "movidos": ids, "permaneceram": []}
    return movidos


def _travar(loja_id: int, origem_id: int, principal_id: int) -> None:
    if connection.vendor != "postgresql":
        return
    chave = f"unificacao:{loja_id}:{min(origem_id, principal_id)}:{max(origem_id, principal_id)}"
    valor = int.from_bytes(hashlib.sha256(chave.encode()).digest()[:8], "big", signed=True)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [valor])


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

    with transaction.atomic():
        origem, principal = _carregar_par(origem_id, principal_id)
        origem = Patient.objects.select_for_update().get(pk=origem.id)
        principal = Patient.objects.select_for_update().get(pk=principal.id)
        _travar(origem.loja_id, origem.id, principal.id)
        if not revisao or revisao.get("origem") != _marcar_revisao(origem) or revisao.get("principal") != _marcar_revisao(principal):
            raise UnificacaoErro("Os cadastros mudaram desde a conferência. Abra a comparação novamente.")
        if UnificacaoCadastro.objects.filter(
            origem_id=origem.id, situacao=UnificacaoCadastro.SITUACAO_CONCLUIDA,
        ).exists():
            raise UnificacaoErro("Esta unificação já foi registrada.")
        antes = {"origem": _foto(origem), "principal": _foto(principal)}
        fin_antes = {"origem": _financeiro(origem.id), "principal": _financeiro(principal.id)}
        _aplicar_campos(origem, principal, escolhas)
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

    with transaction.atomic():
        registro = UnificacaoCadastro.objects.select_for_update().filter(pk=unificacao_id).first()
        if registro is None:
            raise UnificacaoErro("Unificação não encontrada.")
        if registro.situacao != UnificacaoCadastro.SITUACAO_CONCLUIDA:
            raise UnificacaoErro("Esta unificação já foi revertida.")
        origem = Patient.objects.select_for_update().filter(pk=registro.origem_id).first()
        principal = Patient.objects.select_for_update().filter(pk=registro.principal_id).first()
        if origem is None or principal is None:
            raise UnificacaoErro("Um dos cadastros não está mais disponível.")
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
            rel.related_model.objects.filter(pk__in=ids, **{rel.field.name: principal.id}).update(
                **{rel.field.name: origem.id}
            )
        dados = (registro.dados_antes or {}).get("principal") or {}
        valores = dados.get("valores") or {}
        for campo, valor in valores.items():
            if campo in ("data_nascimento", "data_cadastro_original", "data_importacao"):
                setattr(principal, campo, valor or None)
            else:
                setattr(principal, campo, valor)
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


def localizar_principal(codigo_ou_id: str, *, origem_id: int):
    from .models import Patient

    bruto = (codigo_ou_id or "").strip()
    ident = id_da_busca_por_codigo(bruto)
    if ident is None and bruto.isdigit():
        ident = int(bruto)
    if ident is None:
        raise UnificacaoErro("Informe o código do cadastro principal.")
    if not Patient.objects.filter(pk=ident).exists():
        raise UnificacaoErro("Nenhum cadastro com esse código nesta clínica.")
    return prever(origem_id, ident)


def acesso(user, loja_id) -> dict:
    """Proprietário e administrador unificam. A reversão pede concessão explícita, salvo o proprietário."""
    from superadmin.models import Loja, ProfissionalUsuario

    from .models import PermissaoUnificacao

    superuser = bool(getattr(user, "is_superuser", False))
    loja = Loja.objects.filter(pk=loja_id).only("owner_id").first() if loja_id else None
    proprietario = superuser or bool(loja and loja.owner_id == getattr(user, "id", None))
    perfil = None
    if loja_id:
        perfil = (
            ProfissionalUsuario.objects.filter(user=user, loja_id=loja_id)
            .values_list("perfil", flat=True)
            .first()
        )
    admin = perfil == ProfissionalUsuario.PERFIL_ADMINISTRADOR
    perm = PermissaoUnificacao.objects.filter(loja_id=loja_id, user_id=getattr(user, "id", None)).first() if loja_id else None
    return {
        "pode_unificar": proprietario or admin or bool(perm and perm.pode_unificar),
        "pode_reverter": proprietario or bool(admin and perm and perm.pode_reverter),
    }


def paciente_unificado(paciente_id: int) -> bool:
    from .models import Patient

    return Patient.objects.filter(pk=paciente_id, unificado_em_id__isnull=False).exists()
