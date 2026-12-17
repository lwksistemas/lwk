"""CPF do paciente: dígitos, unicidade na loja e trava contra cadastro simultâneo.

O índice único parcial fica para depois que a unificação existir. Até lá, a trava
da transação e a consulta normalizada impedem o segundo cadastro com o mesmo CPF válido.
Um cadastro unificado no futuro guarda o CPF como referência e aponta para o principal.
"""
from __future__ import annotations

import hashlib

from django.core.exceptions import ValidationError
from django.db import connection

from core.cpf_utils import somente_digitos_documento
from core.validators import validate_cpf

from .codigo_cliente import formatar_codigo_cliente
from .patient_search import _digits_expr


def cpf_valido(valor) -> bool:
    digitos = somente_digitos_documento(valor)
    if len(digitos) != 11:
        return False
    try:
        validate_cpf(digitos)
    except ValidationError:
        return False
    return True


def _chave_trava(loja_id: int, digitos: str) -> int:
    digest = hashlib.sha256(f"paciente-cpf:{loja_id}:{digitos}".encode()).digest()
    return int.from_bytes(digest[:8], "big", signed=True)


def travar_cpf_paciente(loja_id: int | None, valor) -> None:
    """Serializa dois cadastros simultâneos do mesmo CPF nesta loja, no PostgreSQL."""
    digitos = somente_digitos_documento(valor)
    if not loja_id or not cpf_valido(digitos):
        return
    # Índice único definitivo fica para depois: CPF normalizado, só em cadastro
    # que não foi unificado (unificado_em nulo) e só quando o valor tem dígito
    # verificador válido. Arquivado entra. Unificado fica de fora para o código
    # antigo guardar a cópia histórica. Enquanto houver CPF inválido ou dois
    # cadastros ativos com o mesmo CPF, a trava abaixo é a proteção.
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [_chave_trava(loja_id, digitos)])


def _principal(paciente):
    destino_id = getattr(paciente, "unificado_em_id", None)
    if not destino_id:
        return paciente, "ativo" if paciente.is_active else "arquivado"
    from .models import Patient

    destino = Patient.objects.filter(pk=destino_id).first()
    if destino is None:
        return paciente, "unificado"
    return destino, "unificado"


def localizar_cpf(valor, *, exclude_pk=None):
    """Acha o cadastro da loja com o mesmo CPF válido, inclusive arquivado e, no futuro, unificado."""
    digitos = somente_digitos_documento(valor)
    if not cpf_valido(digitos):
        return None
    from .models import Patient

    qs = Patient.objects.annotate(_cpf_digits=_digits_expr("cpf")).filter(_cpf_digits=digitos)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    paciente = qs.order_by("-is_active", "id").first()
    if paciente is None:
        return None
    principal, situacao = _principal(paciente)
    return {
        "paciente_id": paciente.id,
        "codigo": formatar_codigo_cliente(paciente.id),
        "nome": paciente.nome,
        "situacao": situacao,
        "principal_id": principal.id,
        "principal_codigo": formatar_codigo_cliente(principal.id),
        "principal_nome": principal.nome,
    }


def mensagem_cpf_existente(info: dict) -> str:
    if info["situacao"] == "arquivado":
        return (
            f"Este CPF está no cadastro arquivado {info['codigo']} — {info['nome']}. "
            "Consulte esse cadastro antes de criar outro."
        )
    if info["situacao"] == "unificado":
        return (
            f"Este CPF pertence ao {info['principal_codigo']} — {info['principal_nome']}, "
            "cadastro principal."
        )
    return f"Este CPF já está no {info['codigo']} — {info['nome']}."


def cadastro_exige_cpf() -> bool:
    from .models import ClinicaCadastroConfig

    config = ClinicaCadastroConfig.objects.order_by("id").first()
    return bool(config and config.exigir_cpf_novos_clientes)


def sugerir_duplicidades(*, nome="", telefone="", email="", nascimento=None, cpf="", exclude_pk=None) -> dict:
    """CPF válido bloqueia. Nome, telefone, e-mail e nascimento só avisam."""
    from .models import Patient

    cpf_info = localizar_cpf(cpf, exclude_pk=exclude_pk) if cpf else None
    vistos = {cpf_info["paciente_id"]} if cpf_info else set()
    if exclude_pk:
        vistos.add(exclude_pk)
    achados: dict[int, dict] = {}

    def registrar(paciente, motivo: str):
        if paciente.id in vistos:
            return
        item = achados.get(paciente.id)
        if item is None:
            principal, situacao = _principal(paciente)
            item = {
                "paciente_id": principal.id,
                "codigo": formatar_codigo_cliente(principal.id),
                "nome": principal.nome,
                "situacao": situacao,
                "motivos": [],
            }
            achados[paciente.id] = item
        if motivo not in item["motivos"]:
            item["motivos"].append(motivo)

    digitos_tel = "".join(c for c in (telefone or "") if c.isdigit())
    if len(digitos_tel) >= 10:
        finais = digitos_tel[-9:]
        for paciente in (
            Patient.objects.annotate(_tel=_digits_expr("telefone"))
            .filter(_tel__endswith=finais)
            .order_by("nome")[:12]
        ):
            registrar(paciente, "telefone")

    email_limpo = (email or "").strip()
    if "@" in email_limpo:
        for paciente in Patient.objects.filter(email__iexact=email_limpo).order_by("nome")[:8]:
            registrar(paciente, "email")

    chave = _nome_comparavel(nome)
    if len(chave) >= 5:
        primeiro = chave.split()[0]
        for paciente in Patient.objects.filter(nome__icontains=primeiro).order_by("nome")[:40]:
            outra = _nome_comparavel(paciente.nome)
            if not outra:
                continue
            if outra == chave:
                registrar(paciente, "nome")
            elif _nomes_parecidos(chave, outra):
                registrar(paciente, "nome semelhante")
            if nascimento and paciente.data_nascimento == nascimento and (
                outra == chave or _nomes_parecidos(chave, outra)
            ):
                registrar(paciente, "nascimento")

    semelhantes = list(achados.values())[:8]
    return {"cpf": cpf_info, "semelhantes": semelhantes}


def _nome_comparavel(nome: str) -> str:
    import unicodedata

    texto = unicodedata.normalize("NFD", (nome or "").strip().casefold())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return " ".join(texto.split())


def _nomes_parecidos(a: str, b: str) -> bool:
    from difflib import SequenceMatcher

    if not a or not b:
        return False
    if a == b:
        return True
    partes_a = a.split()
    partes_b = b.split()
    if len(partes_a) >= 2 and len(partes_b) >= 2 and partes_a[0] == partes_b[0] and partes_a[-1] == partes_b[-1]:
        return True
    return SequenceMatcher(None, a, b).ratio() >= 0.9


def usuario_pode_dispensar_cpf(request) -> bool:
    if request is None or not getattr(request.user, "is_authenticated", False):
        return False
    if request.user.is_superuser:
        return True
    from superadmin.models import ProfissionalUsuario

    from .permissions import _loja_and_profissional

    loja, prof = _loja_and_profissional(request)
    if prof == "superuser":
        return True
    if loja and loja.owner_id == request.user.id:
        return True
    return bool(prof and prof.perfil == ProfissionalUsuario.PERFIL_ADMINISTRADOR)
