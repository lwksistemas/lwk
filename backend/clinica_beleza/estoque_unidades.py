"""Catálogo e equivalência de unidades de medida do estoque (sem migrar dados)."""
from __future__ import annotations

import re
import unicodedata

# value canônico → (rótulo, sigla) — espelha o frontend.
UNIDADES_PADRAO = {
    "unidade": ("Unidade", "UN"),
    "peca": ("Peça", "PC"),
    "ml": ("Mililitro", "mL"),
    "l": ("Litro", "L"),
    "mg": ("Miligrama", "mg"),
    "g": ("Grama", "g"),
    "kg": ("Quilograma", "kg"),
    "ui": ("Unidade Internacional", "UI"),
    "ampola": ("Ampola", "AMP"),
    "frasco": ("Frasco", "FR"),
    "frasco-ampola": ("Frasco-ampola", "FA"),
    "caixa": ("Caixa", "CX"),
    "pacote": ("Pacote", "PCT"),
    "kit": ("Kit", "KIT"),
    "comprimido": ("Comprimido", "COMP"),
    "capsula": ("Cápsula", "CAP"),
    "bisnaga": ("Bisnaga", "BIS"),
    "rolo": ("Rolo", "RL"),
    "par": ("Par", "PAR"),
}

_ALIASES = {
    "unidade": "unidade",
    "un": "unidade",
    "und": "unidade",
    "un.": "unidade",
    "u": "unidade",
    "peca": "peca",
    "pc": "peca",
    "ml": "ml",
    "mililitro": "ml",
    "mililitros": "ml",
    "l": "l",
    "litro": "l",
    "litros": "l",
    "mg": "mg",
    "miligrama": "mg",
    "miligramas": "mg",
    "g": "g",
    "grama": "g",
    "gramas": "g",
    "kg": "kg",
    "quilograma": "kg",
    "quilogramas": "kg",
    "ui": "ui",
    "ampola": "ampola",
    "amp": "ampola",
    "ampolas": "ampola",
    "frasco": "frasco",
    "fr": "frasco",
    "frascos": "frasco",
    "frasco-ampola": "frasco-ampola",
    "frasco ampola": "frasco-ampola",
    "fa": "frasco-ampola",
    "caixa": "caixa",
    "cx": "caixa",
    "pacote": "pacote",
    "pct": "pacote",
    "kit": "kit",
    "comprimido": "comprimido",
    "comp": "comprimido",
    "capsula": "capsula",
    "cap": "capsula",
    "bisnaga": "bisnaga",
    "bis": "bisnaga",
    "rolo": "rolo",
    "rl": "rolo",
    "par": "par",
}


def _strip_accents(texto: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", texto) if unicodedata.category(ch) != "Mn"
    )


def normalizar_unidade_key(raw: str | None) -> str:
    texto = _strip_accents((raw or "").strip().lower())
    texto = re.sub(r"\s+", " ", texto)
    return texto


def familia_unidade(raw: str | None) -> str:
    key = normalizar_unidade_key(raw)
    if not key:
        return ""
    return _ALIASES.get(key, "")


def unidades_equivalentes(a: str | None, b: str | None) -> bool:
    fa = familia_unidade(a)
    fb = familia_unidade(b)
    if fa and fb:
        return fa == fb
    return normalizar_unidade_key(a) == normalizar_unidade_key(b)


def produto_tem_movimentacao_ou_saldo(produto) -> bool:
    from decimal import Decimal

    from .models import MovimentacaoEstoque

    saldo = Decimal(str(getattr(produto, "quantidade_atual", 0) or 0))
    if saldo != 0:
        return True
    return MovimentacaoEstoque.objects.filter(produto_id=produto.pk).exists()
