"""Leitura e conferência do bloco técnico gravado em Observações na importação.

A migração só retira o bloco quando o texto remontado é igual ao original.
Valores de última compra e ticket médio permanecem texto: não viram lançamento.
"""
from __future__ import annotations

import re
from datetime import datetime

CHAVES_IMPORTACAO = (
    "ID antigo",
    "Origem",
    "CEP",
    "Bairro",
    "Cadastro antigo",
    "Ult. compra",
    "Valor ult. compra",
    "Ticket medio",
)


def _normalizar_texto(valor: str) -> str:
    return re.sub(r"\s+", " ", (valor or "").strip())


def _data_br(valor: str):
    texto = (valor or "").strip()
    if not texto:
        return None
    for fmt in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(texto, fmt).date()
        except ValueError:
            continue
    return None


def _formatar_data(valor) -> str:
    if not valor:
        return ""
    if hasattr(valor, "strftime"):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def partir_observacoes(texto: str) -> tuple[dict[str, str], list[str]]:
    """Separa rótulos conhecidos do que não dá para interpretar."""
    campos: dict[str, str] = {}
    sobras: list[str] = []
    for parte in (texto or "").split("|"):
        trecho = parte.strip()
        if not trecho:
            continue
        if ":" not in trecho:
            sobras.append(trecho)
            continue
        chave, valor = trecho.split(":", 1)
        chave = chave.strip()
        valor = valor.strip()
        if chave in CHAVES_IMPORTACAO and chave not in campos:
            campos[chave] = valor
        else:
            sobras.append(trecho)
    return campos, sobras


def reconstruir_bloco(campos: dict[str, str]) -> str:
    partes = []
    for chave in CHAVES_IMPORTACAO:
        valor = (campos.get(chave) or "").strip()
        if valor:
            partes.append(f"{chave}: {valor}")
    return " | ".join(partes)


def avaliar_observacoes(texto: str) -> dict:
    """Diz se o bloco técnico pode sair de Observações sem perder texto."""
    original = texto or ""
    if "ID antigo:" not in original:
        return {
            "importado": False,
            "seguro": False,
            "campos": {},
            "sobras": [],
            "reconstruido": "",
            "restante": original,
        }
    campos, sobras = partir_observacoes(original)
    reconstruido = reconstruir_bloco(campos)
    seguro = bool(campos.get("ID antigo")) and not sobras and _normalizar_texto(reconstruido) == _normalizar_texto(original)
    return {
        "importado": True,
        "seguro": seguro,
        "campos": campos,
        "sobras": sobras,
        "reconstruido": reconstruido,
        "restante": "" if seguro else original,
    }


def _cep_valido(valor: str) -> str:
    digitos = re.sub(r"\D", "", valor or "")
    if len(digitos) != 8:
        return ""
    return f"{digitos[:5]}-{digitos[5:]}"


def analisar_endereco(endereco: str, cep_importado: str, bairro_importado: str) -> dict:
    """Sugere CEP e bairro só quando o campo correspondente está vazio."""
    endereco = endereco or ""
    cep = _cep_valido(cep_importado)
    bairro = (bairro_importado or "").strip()
    if bairro in {"-", "--"}:
        bairro = ""
    cep_no_endereco = ""
    achado = re.search(r"CEP\s*(\d{5}-?\d{3})", endereco, flags=re.IGNORECASE)
    if achado:
        cep_no_endereco = _cep_valido(achado.group(1))
    partes = [p.strip() for p in re.sub(r",?\s*CEP\s*\d{5}-?\d{3}", "", endereco, flags=re.IGNORECASE).split(",") if p.strip()]
    bairro_no_endereco = partes[1] if len(partes) > 1 else ""
    divergencias = []
    if cep and cep_no_endereco and cep_no_endereco != cep:
        divergencias.append("cep")
    if bairro and bairro_no_endereco and bairro.casefold() != bairro_no_endereco.casefold():
        divergencias.append("bairro")
    return {
        "cep_importado": cep,
        "bairro_importado": bairro,
        "sugestao_cep": bool(cep) and not cep_no_endereco and "cep" not in divergencias,
        "sugestao_bairro": bool(bairro) and not bairro_no_endereco and "bairro" not in divergencias,
        "divergencias": divergencias,
    }


def campos_modelo_de_avaliacao(avaliacao: dict, criado_em=None) -> dict:
    """Valores para gravar no cadastro. Datas inválidas ficam de fora, o texto original permanece."""
    campos = avaliacao.get("campos") or {}
    data_cadastro = _data_br(campos.get("Cadastro antigo", ""))
    ultima = _data_br(campos.get("Ult. compra", ""))
    return {
        "id_sistema_anterior": (campos.get("ID antigo") or "")[:40],
        "tipo_registro_original": (campos.get("Origem") or "")[:80],
        "data_cadastro_original": data_cadastro,
        "data_importacao": criado_em.date() if hasattr(criado_em, "date") else criado_em,
        "ultima_compra_em": ultima,
        "ultima_compra_valor": (campos.get("Valor ult. compra") or "")[:40],
        "ticket_medio_importado": (campos.get("Ticket medio") or "")[:40],
        "cep_importado": _cep_valido(campos.get("CEP", ""))[:9],
        "bairro_importado": (campos.get("Bairro") or "")[:120],
    }


def aplicar_migracao_no_paciente(paciente) -> str:
    """Move o bloco técnico quando a conferência fecha. Reexecutar não duplica.

    Retorna seguro, divergente, ja_migrado ou nada. Não mexe no endereço nem no financeiro.
    """
    if (getattr(paciente, "id_sistema_anterior", "") or "") and "ID antigo:" not in (paciente.observacoes or ""):
        return "ja_migrado"
    avaliacao = avaliar_observacoes(paciente.observacoes or "")
    if not avaliacao["importado"]:
        return "nada"
    if not avaliacao["seguro"]:
        return "divergente"
    if not (getattr(paciente, "observacoes_importacao_original", "") or ""):
        paciente.observacoes_importacao_original = paciente.observacoes or ""
    for campo, valor in campos_modelo_de_avaliacao(avaliacao, getattr(paciente, "created_at", None)).items():
        setattr(paciente, campo, valor)
    paciente.observacoes = avaliacao["restante"]
    return "seguro"


def restaurar_observacoes_do_cadastro(paciente) -> bool:
    """Devolve o bloco original para Observações. A cópia de auditoria permanece."""
    if not (getattr(paciente, "id_sistema_anterior", "") or ""):
        return False
    if "ID antigo:" in (paciente.observacoes or ""):
        return False
    original = (getattr(paciente, "observacoes_importacao_original", "") or "").strip()
    if original:
        atual = (paciente.observacoes or "").strip()
        paciente.observacoes = f"{atual} | {original}".strip(" |") if atual else original
        return True
    campos = {
        "ID antigo": paciente.id_sistema_anterior,
        "Origem": paciente.tipo_registro_original,
        "CEP": paciente.cep_importado,
        "Bairro": paciente.bairro_importado,
        "Cadastro antigo": _formatar_data(paciente.data_cadastro_original),
        "Ult. compra": _formatar_data(paciente.ultima_compra_em),
        "Valor ult. compra": paciente.ultima_compra_valor,
        "Ticket medio": paciente.ticket_medio_importado,
    }
    bloco = reconstruir_bloco(campos)
    if not bloco:
        return False
    atual = (paciente.observacoes or "").strip()
    paciente.observacoes = f"{atual} | {bloco}".strip(" |") if atual else bloco
    return True


_ROTULO_BLOCO = re.compile(r"Observações do Cliente (\d+):")


def campos_observacoes_proprias(paciente, texto: str | None = None) -> dict[str, str]:
    """Lê só o bloco deste cadastro. O bloco do outro cliente não atravessa o limite."""
    bruto = texto if texto is not None else (getattr(paciente, "observacoes", "") or "")
    codigo = ""
    pk = getattr(paciente, "id", None) or getattr(paciente, "pk", None)
    if pk:
        codigo = f"{int(pk):06d}"
    marcas = list(_ROTULO_BLOCO.finditer(bruto or ""))
    if not marcas:
        campos, _sobras = partir_observacoes(bruto)
        return campos
    corpo = ""
    for indice, marca in enumerate(marcas):
        if marca.group(1) != codigo:
            continue
        fim = marcas[indice + 1].start() if indice + 1 < len(marcas) else len(bruto)
        corpo = bruto[marca.end():fim]
        break
    campos, _sobras = partir_observacoes(corpo)
    return campos


def _linha_historico(paciente, situacao: str, snapshot: dict | None = None) -> dict:
    from .codigo_cliente import formatar_codigo_cliente

    valores = (snapshot or {}).get("valores") or {}
    texto = (getattr(paciente, "observacoes", "") or "").strip()
    if not texto:
        texto = (valores.get("observacoes") or "").strip()
    lidos = campos_observacoes_proprias(paciente, texto)
    identificador = (getattr(paciente, "id_sistema_anterior", "") or "").strip() or (lidos.get("ID antigo") or "").strip()
    if not identificador:
        identificador = (valores.get("id_sistema_anterior") or "").strip()
    tipo = (getattr(paciente, "tipo_registro_original", "") or "").strip() or (lidos.get("Origem") or "").strip()
    if not tipo:
        tipo = (valores.get("tipo_registro_original") or "").strip()
    data = _formatar_data(getattr(paciente, "data_cadastro_original", None))
    if not data:
        data = _formatar_data(_data_br(lidos.get("Cadastro antigo") or ""))
    if not data:
        data = _formatar_data(_data_br(str(valores.get("data_cadastro_original") or "")))
    if data and _data_br(data) is None:
        data = ""
    return {
        "codigo": formatar_codigo_cliente(getattr(paciente, "id", None)),
        "id_sistema_anterior": identificador,
        "data_cadastro_original": data,
        "tipo_registro_original": tipo,
        "situacao": situacao,
    }


def historico_cadastros(paciente) -> dict:
    """Cadastros reunidos nesta pessoa. Não altera observações nem identificadores."""
    texto = getattr(paciente, "observacoes", "") or ""
    ids = list(getattr(paciente, "ids_sistema_anterior", None) or [])
    unificado = bool(getattr(paciente, "unificado_em_id", None))
    if not unificado and "Observações do Cliente" not in texto and len(ids) <= 1:
        return {"linhas": [], "primeiro_cadastro": ""}

    from .models import Patient, UnificacaoCadastro

    if unificado:
        principal = Patient.objects.filter(pk=paciente.unificado_em_id).first() or paciente
    else:
        principal = paciente
    registros = list(
        UnificacaoCadastro.objects.filter(
            principal_id=principal.id,
            situacao=UnificacaoCadastro.SITUACAO_CONCLUIDA,
        ).order_by("id")
    )
    if not registros and not unificado:
        return {"linhas": [], "primeiro_cadastro": ""}

    linhas = [_linha_historico(principal, "Principal")]
    for registro in registros:
        origem = Patient.objects.filter(pk=registro.origem_id).first()
        snapshot = ((registro.dados_antes or {}).get("origem") or {})
        if origem is None:
            origem = _paciente_do_snapshot(registro.origem_id, snapshot)
        linhas.append(_linha_historico(origem, "Unificado", snapshot))
    datas = [data for data in (_data_br(linha.get("data_cadastro_original") or "") for linha in linhas) if data]
    return {
        "linhas": linhas,
        "primeiro_cadastro": _formatar_data(min(datas)) if datas else "",
    }


def _paciente_do_snapshot(paciente_id: int, snapshot: dict):
    valores = snapshot.get("valores") or {}

    class _Referencia:
        id = paciente_id
        observacoes = valores.get("observacoes") or ""
        id_sistema_anterior = valores.get("id_sistema_anterior") or ""
        tipo_registro_original = valores.get("tipo_registro_original") or ""
        data_cadastro_original = valores.get("data_cadastro_original") or None

    return _Referencia()


def montar_dados_cadastro(paciente) -> dict:
    """Seção Dados do cadastro. Cadastro feito na LWK não lista campos de importação vazios."""
    from .codigo_cliente import formatar_codigo_cliente

    texto = getattr(paciente, "observacoes", "") or ""
    campos = campos_observacoes_proprias(paciente, texto)
    if getattr(paciente, "id_sistema_anterior", ""):
        campos.setdefault("ID antigo", paciente.id_sistema_anterior)
    if getattr(paciente, "tipo_registro_original", ""):
        campos.setdefault("Origem", paciente.tipo_registro_original)
    if getattr(paciente, "cep_importado", ""):
        campos.setdefault("CEP", paciente.cep_importado)
    if getattr(paciente, "bairro_importado", ""):
        campos.setdefault("Bairro", paciente.bairro_importado)
    if getattr(paciente, "data_cadastro_original", None):
        campos.setdefault("Cadastro antigo", _formatar_data(paciente.data_cadastro_original))
    if getattr(paciente, "ultima_compra_em", None):
        campos.setdefault("Ult. compra", _formatar_data(paciente.ultima_compra_em))
    if getattr(paciente, "ultima_compra_valor", ""):
        campos.setdefault("Valor ult. compra", paciente.ultima_compra_valor)
    if getattr(paciente, "ticket_medio_importado", ""):
        campos.setdefault("Ticket medio", paciente.ticket_medio_importado)

    importado = bool(campos.get("ID antigo")) or ("ID antigo:" in texto)
    criado = getattr(paciente, "created_at", None)
    data_importacao = getattr(paciente, "data_importacao", None) or (criado if importado else None)
    endereco = analisar_endereco(
        getattr(paciente, "endereco", "") or "",
        campos.get("CEP", ""),
        campos.get("Bairro", ""),
    )
    dados = {
        "codigo": formatar_codigo_cliente(getattr(paciente, "id", None)),
        "origem": "Importação" if importado else "Cadastro na LWK",
        "importado": importado,
        "criado_em": _formatar_data(criado),
        "endereco_importado": endereco,
    }
    if not importado:
        if getattr(paciente, "cpf_dispensa_motivo", ""):
            dados["cpf_dispensa_motivo"] = paciente.cpf_dispensa_motivo
            dados["cpf_dispensa_em"] = _formatar_data(getattr(paciente, "cpf_dispensa_em", None))
            dados["cpf_dispensa_usuario"] = getattr(paciente, "cpf_dispensa_usuario_nome", "") or ""
        return dados
    dados.update({
        "id_sistema_anterior": campos.get("ID antigo", ""),
        "tipo_registro_original": campos.get("Origem", ""),
        "data_cadastro_original": campos.get("Cadastro antigo", ""),
        "data_importacao": _formatar_data(data_importacao),
        "ultima_compra_em": campos.get("Ult. compra", ""),
        "ultima_compra_valor": campos.get("Valor ult. compra", ""),
        "ticket_medio": campos.get("Ticket medio", ""),
    })
    dados = {chave: valor for chave, valor in dados.items() if valor not in ("", None, [], {})}
    dados["endereco_importado"] = endereco
    dados["importado"] = True
    dados["origem"] = "Importação"
    dados["codigo"] = formatar_codigo_cliente(getattr(paciente, "id", None))
    return dados
