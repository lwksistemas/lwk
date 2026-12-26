"""Leitura de fatura em OFX, CSV e PDF. Excel entra na subetapa seguinte."""
from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

LIMITE_ARQUIVO = 2 * 1024 * 1024
LIMITE_PDF = 5 * 1024 * 1024
FORMATOS = {".ofx": "ofx", ".csv": "csv", ".txt": "csv", ".pdf": "pdf"}
PROXIMOS = {".xlsx": "Excel", ".xls": "Excel"}

TARIFAS = ("iof", "juros", "multa", "anuidade", "tarifa", "encargo", "mora")
CREDITOS = ("estorno", "crédito", "credito", "pagamento recebido", "descconto", "desconto")
PARCELA = re.compile(r"(?:parc(?:ela)?\s*)?(\d{1,2})\s*/\s*(\d{1,2})", re.I)
FINAL = re.compile(r"(?:final|cart[aã]o)?\s*(\d{4})\b", re.I)


class ArquivoInvalido(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


def _extensao(nome: str) -> str:
    texto = (nome or "").strip().lower()
    if "." not in texto:
        return ""
    return "." + texto.rsplit(".", 1)[-1]


def validar_arquivo(nome: str, conteudo: bytes) -> str:
    if not conteudo:
        raise ArquivoInvalido({"arquivo": "Envie o arquivo da fatura."})
    extensao = _extensao(nome)
    limite = LIMITE_PDF if extensao == ".pdf" else LIMITE_ARQUIVO
    if len(conteudo) > limite:
        raise ArquivoInvalido({"arquivo": "O arquivo deve ter no máximo 5 MB." if extensao == ".pdf" else "O arquivo deve ter no máximo 2 MB."})
    if extensao in PROXIMOS:
        raise ArquivoInvalido({"arquivo": f"A importação de {PROXIMOS[extensao]} entra na próxima subetapa. Envie PDF, OFX ou CSV."})
    if extensao not in FORMATOS:
        raise ArquivoInvalido({"arquivo": "Envie a fatura em PDF, OFX ou CSV."})
    if extensao == ".pdf" and not conteudo.startswith(b"%PDF"):
        raise ArquivoInvalido({"arquivo": "O arquivo PDF da fatura é inválido."})
    if extensao == ".pdf" and b"/Encrypt" in (conteudo[: min(len(conteudo), 250000)] + conteudo[-20000:]):
        raise ArquivoInvalido({"arquivo": "O PDF está protegido por senha. Remova a senha no dispositivo e envie novamente."})
    if extensao == ".ofx" and b"OFX" not in conteudo.upper() and b"<STMTTRN" not in conteudo.upper():
        raise ArquivoInvalido({"arquivo": "O arquivo OFX não contém lançamentos de fatura."})
    return FORMATOS[extensao]


def _texto_arquivo(conteudo: bytes) -> str:
    for codec in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return conteudo.decode(codec)
        except UnicodeDecodeError:
            continue
    return conteudo.decode("latin-1", errors="replace")


def _valor(texto) -> Decimal:
    bruto = str(texto or "").strip()
    if not bruto:
        raise ArquivoInvalido({"arquivo": "Há linha sem valor."})
    negativo = bruto.startswith("-") or bruto.startswith("(")
    limpo = bruto.replace("R$", "").replace(" ", "").replace("(", "").replace(")", "")
    if "," in limpo and "." in limpo:
        if limpo.rfind(",") > limpo.rfind("."):
            limpo = limpo.replace(".", "").replace(",", ".")
        else:
            limpo = limpo.replace(",", "")
    elif "," in limpo:
        limpo = limpo.replace(",", ".")
    try:
        valor = Decimal(limpo)
    except InvalidOperation as exc:
        raise ArquivoInvalido({"arquivo": "Há valor inválido no arquivo."}) from exc
    if negativo and valor > 0:
        valor = -valor
    return valor.quantize(Decimal("0.01"))


def _data(texto) -> date:
    bruto = str(texto or "").strip()
    if not bruto:
        raise ArquivoInvalido({"arquivo": "Há linha sem data."})
    if len(bruto) >= 8 and bruto[:8].isdigit() and "-" not in bruto and "/" not in bruto:
        return datetime.strptime(bruto[:8], "%Y%m%d").date()
    for formato in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(bruto[:10], formato).date()
        except ValueError:
            continue
    raise ArquivoInvalido({"arquivo": "Há data inválida no arquivo."})


def _natureza(descricao: str, valor: Decimal) -> str:
    texto = descricao.lower()
    if valor < 0 or any(palavra in texto for palavra in CREDITOS):
        return "credito"
    if any(palavra in texto for palavra in TARIFAS):
        return "tarifa"
    return "compra"


def _natureza_ofx(descricao: str, valor: Decimal, tipo: str) -> str:
    texto = descricao.lower()
    tipo = (tipo or "").upper()
    if tipo in {"CREDIT", "PAYMENT", "DEP", "DIRECTDEP", "INT"} or any(palavra in texto for palavra in CREDITOS):
        return "credito"
    if tipo in {"FEE", "SRVCHG"} or any(palavra in texto for palavra in TARIFAS):
        return "tarifa"
    if tipo in {"DEBIT", "POS", "ATM", "CHECK", "XFER"}:
        return "compra"
    if valor < 0:
        return "compra"
    return "compra"


def _total_informado(itens: list[dict]) -> Decimal:
    total = Decimal("0.00")
    for item in itens:
        valor = abs(item["valor"])
        if item["natureza"] == "credito":
            total -= valor
        else:
            total += valor
    return total


def _parcela(descricao: str) -> tuple[int, int]:
    achado = PARCELA.search(descricao or "")
    if not achado:
        return 1, 1
    numero, total = int(achado.group(1)), int(achado.group(2))
    if numero < 1 or total < 1 or numero > total:
        return 1, 1
    return numero, total


def _final(texto: str) -> str:
    achado = FINAL.search(texto or "")
    return achado.group(1) if achado else ""


def _campo_ofx(bloco: str, nome: str) -> str:
    achado = re.search(rf"<{nome}>([^<\r\n]+)", bloco, re.I)
    return (achado.group(1).strip() if achado else "")


def ler_ofx(conteudo: bytes) -> dict:
    texto = _texto_arquivo(conteudo)
    blocos = re.findall(r"<STMTTRN>(.*?)</STMTTRN>", texto, re.I | re.S)
    if not blocos:
        blocos = re.split(r"<STMTTRN>", texto, flags=re.I)[1:]
    if not blocos:
        raise ArquivoInvalido({"arquivo": "O OFX não trouxe compras da fatura."})
    conta = _campo_ofx(texto, "ACCTID")
    itens = []
    for indice, bloco in enumerate(blocos, start=1):
        descricao = _campo_ofx(bloco, "MEMO") or _campo_ofx(bloco, "NAME") or "Compra importada"
        valor = _valor(_campo_ofx(bloco, "TRNAMT"))
        natureza = _natureza_ofx(descricao, valor, _campo_ofx(bloco, "TRNTYPE"))
        valor = -abs(valor) if natureza == "credito" else abs(valor)
        numero, total = _parcela(descricao)
        itens.append({
            "linha": indice,
            "data_compra": _data(_campo_ofx(bloco, "DTPOSTED")),
            "descricao": descricao[:200],
            "estabelecimento": descricao[:160],
            "valor": valor,
            "natureza": natureza,
            "parcela_numero": numero,
            "parcela_total": total,
            "cartao_final": _final(descricao) or (conta[-4:] if len(conta) >= 4 and conta[-4:].isdigit() else ""),
            "identificacao_externa": (_campo_ofx(bloco, "FITID") or "")[:80],
        })
    total = _total_informado(itens)
    informado = _campo_ofx(texto, "BALAMT") or _campo_ofx(texto, "TOTAL")
    return {
        "formato": "ofx",
        "itens": itens,
        "valor_informado": abs(_valor(informado)) if informado else total,
        "cartao_final": conta[-4:] if len(conta) >= 4 and conta[-4:].isdigit() else "",
    }


def _cabecalho(nome: str) -> str:
    texto = re.sub(r"[^a-z0-9]", "", (nome or "").strip().lower())
    mapa = {
        "data": "data", "date": "data", "datacompra": "data", "dtposted": "data",
        "descricao": "descricao", "description": "descricao", "historico": "descricao",
        "title": "descricao", "memo": "descricao", "estabelecimento": "descricao",
        "valor": "valor", "amount": "valor", "trnamt": "valor",
        "parcela": "parcela", "parcelas": "parcela",
        "cartao": "cartao", "final": "cartao", "card": "cartao",
        "id": "id", "fitid": "id", "identificador": "id",
        "estabelecimento": "estabelecimento", "loja": "estabelecimento",
    }
    return mapa.get(texto, "")


def ler_csv(conteudo: bytes, mapeamento: dict | None = None) -> dict:
    texto = _texto_arquivo(conteudo)
    amostra = texto[:2048]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t")
    except csv.Error:
        dialeto = csv.excel
        dialeto.delimiter = ";" if amostra.count(";") >= amostra.count(",") else ","
    leitor = csv.reader(io.StringIO(texto), dialeto)
    linhas = [linha for linha in leitor if any(str(celula).strip() for celula in linha)]
    if len(linhas) < 2:
        raise ArquivoInvalido({"arquivo": "O CSV precisa de cabeçalho e ao menos uma compra."})
    cabecalhos = [str(item).strip() for item in linhas[0]]
    indices = {}
    if mapeamento:
        for destino, origem in mapeamento.items():
            if origem in cabecalhos:
                indices[destino] = cabecalhos.index(origem)
    else:
        for indice, nome in enumerate(cabecalhos):
            chave = _cabecalho(nome)
            if chave and chave not in indices:
                indices[chave] = indice
    faltando = [campo for campo in ("data", "descricao", "valor") if campo not in indices]
    if faltando:
        return {
            "formato": "csv",
            "precisa_mapeamento": True,
            "cabecalhos": cabecalhos,
            "amostra": linhas[1:4],
            "itens": [],
            "valor_informado": None,
            "cartao_final": "",
        }
    itens = []
    for numero, linha in enumerate(linhas[1:], start=1):
        def celula(chave):
            indice = indices.get(chave)
            if indice is None or indice >= len(linha):
                return ""
            return str(linha[indice]).strip()

        descricao = celula("descricao") or "Compra importada"
        valor = _valor(celula("valor"))
        parcela_txt = celula("parcela") or descricao
        numero_parcela, total_parcela = _parcela(parcela_txt)
        itens.append({
            "linha": numero,
            "data_compra": _data(celula("data")),
            "descricao": descricao[:200],
            "estabelecimento": (celula("estabelecimento") or descricao)[:160],
            "valor": valor,
            "natureza": _natureza(descricao, valor),
            "parcela_numero": numero_parcela,
            "parcela_total": total_parcela,
            "cartao_final": _final(celula("cartao")) or _final(descricao),
            "identificacao_externa": (celula("id") or "")[:80],
        })
    return {
        "formato": "csv",
        "precisa_mapeamento": False,
        "cabecalhos": cabecalhos,
        "itens": itens,
        "valor_informado": _total_informado(itens),
        "cartao_final": "",
    }


def ler_arquivo(nome: str, conteudo: bytes, mapeamento: dict | None = None, usuario_id: int | None = None) -> dict:
    formato = validar_arquivo(nome, conteudo)
    if formato == "ofx":
        return ler_ofx(conteudo)
    if formato == "pdf":
        from financeiro.ia_service import ler_fatura_pdf
        return ler_fatura_pdf(conteudo, usuario_id)
    return ler_csv(conteudo, mapeamento)
