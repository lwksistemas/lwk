"""Cadastro de contatos de alerta e de quem recebe os alertas de cada pessoa."""
import re

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from .models import ContatoAlerta, DestinoAlerta


def _texto(valor, limite):
    return str(valor or "").replace("\x00", "").strip()[:limite]


def normalizar_whatsapp(bruto) -> tuple[str, str | None]:
    """Só dígitos; sem código do país, assume Brasil (55). Vazio é permitido."""
    digitos = re.sub(r"\D", "", str(bruto or ""))
    if not digitos:
        return "", None
    if len(digitos) in (10, 11):
        digitos = "55" + digitos
    if not 12 <= len(digitos) <= 15:
        return "", "WhatsApp inválido. Use DDD + número, ex.: (16) 98140-2966."
    return digitos, None


def aplicar_contato(contato: ContatoAlerta, dados, parcial: bool) -> str | None:
    if "nome" in dados or not parcial:
        nome = _texto(dados.get("nome"), 120)
        if not nome:
            return "Informe o nome do contato."
        contato.nome = nome
    if "whatsapp" in dados or not parcial:
        numero, erro = normalizar_whatsapp(dados.get("whatsapp"))
        if erro:
            return erro
        contato.whatsapp = numero
    if "email" in dados or not parcial:
        email = _texto(dados.get("email"), 254).lower()
        if email:
            try:
                validate_email(email)
            except ValidationError:
                return "E-mail inválido."
        contato.email = email
    if "observacoes" in dados:
        contato.observacoes = _texto(dados.get("observacoes"), 200)
    if "ativo" in dados:
        contato.ativo = dados.get("ativo") in (True, "true", "1", 1)
    if not contato.whatsapp and not contato.email:
        return "Informe pelo menos um WhatsApp ou um e-mail."
    return None


def contato_dict(c: ContatoAlerta) -> dict:
    return {
        "id": c.id,
        "nome": c.nome,
        "whatsapp": c.whatsapp,
        "email": c.email,
        "observacoes": c.observacoes,
        "ativo": c.ativo,
        "pessoas": [d.pessoa.nome for d in c.destinos.all()],
        "vinculos": [
            {
                "pessoa_id": d.pessoa_id,
                "pessoa": d.pessoa.nome,
                "ordem": d.ordem,
                "whatsapp": d.por_whatsapp and bool(c.whatsapp),
                "email": d.por_email and bool(c.email),
            }
            for d in c.destinos.all()
        ],
    }


def destino_dict(d: DestinoAlerta) -> dict:
    return {
        "contato_id": d.contato_id,
        "nome": d.contato.nome,
        "whatsapp": d.contato.whatsapp,
        "email": d.contato.email,
        "ativo": d.contato.ativo,
        "ordem": d.ordem,
        "por_whatsapp": d.por_whatsapp,
        "por_email": d.por_email,
    }


def salvar_destinos(pessoa, itens) -> str | None:
    """Troca a lista de quem recebe os alertas da pessoa. itens: [{contato_id, por_whatsapp, por_email}] em ordem."""
    if not isinstance(itens, list) or len(itens) > 30:
        return "Lista de contatos inválida."
    ids = []
    for item in itens:
        if not isinstance(item, dict):
            return "Lista de contatos inválida."
        try:
            ids.append(int(item.get("contato_id")))
        except (TypeError, ValueError):
            return "Lista de contatos inválida."
    if len(set(ids)) != len(ids):
        return "Contato repetido na lista."
    contatos = {c.id: c for c in ContatoAlerta.objects.filter(id__in=ids)}
    if len(contatos) != len(ids):
        return "Contato não encontrado."
    with transaction.atomic(using=pessoa._state.db):
        DestinoAlerta.objects.filter(pessoa=pessoa).delete()
        for ordem, (item, cid) in enumerate(zip(itens, ids, strict=True), start=1):
            DestinoAlerta(
                pessoa=pessoa,
                contato=contatos[cid],
                ordem=ordem,
                por_whatsapp=item.get("por_whatsapp", True) in (True, "true", 1),
                por_email=item.get("por_email", True) in (True, "true", 1),
            ).save()
    return None
