"""Catálogo sugerido por perfil. A conta só recebe o que o usuário confirmar."""

CORES = (
    ("#0B1F3A", "Marinho"),
    ("#16A34A", "Verde"),
    ("#0E7490", "Azul"),
    ("#7C3AED", "Roxo"),
    ("#BE123C", "Vermelho"),
    ("#EA580C", "Laranja"),
    ("#0F766E", "Verde-água"),
    ("#1D4ED8", "Azul-royal"),
    ("#64748B", "Cinza"),
)
ICONES = (
    ("casa", "Casa"),
    ("compras", "Compras"),
    ("carro", "Transporte"),
    ("saude", "Saúde"),
    ("educacao", "Educação"),
    ("contas", "Contas"),
    ("trabalho", "Trabalho"),
    ("grafico", "Rendimento"),
    ("doc", "Documento"),
)
CORES_VALIDAS = {cor for cor, _nome in CORES}
ICONES_VALIDOS = {icone for icone, _nome in ICONES}


def frase_categorias(perfil: str) -> str:
    if perfil == "pessoal":
        return "Organize as receitas e despesas do seu dia a dia."
    if perfil == "empresarial":
        return "Organize as receitas e despesas da sua empresa."
    return "Organize as receitas e despesas da sua família."


def _item(chave, nome, cor, icone, subs):
    return {
        "chave": chave,
        "nome": nome,
        "cor": cor,
        "icone": icone,
        "subcategorias": [{"chave": sub[0], "nome": sub[1], "icone": "doc"} for sub in subs],
    }


_MORADIA = ("aluguel", "Aluguel"), ("financiamento", "Financiamento imobiliário"), ("condominio", "Condomínio"), ("iptu", "IPTU"), ("manutencao", "Manutenção")
_ALIMENTACAO = ("supermercado", "Supermercado"), ("padaria", "Padaria"), ("restaurantes", "Restaurantes"), ("delivery", "Delivery")
_TRANSPORTE = ("combustivel", "Combustível"), ("publico", "Transporte público"), ("aplicativos", "Aplicativos"), ("veiculo", "Manutenção do veículo")
_SAUDE = ("plano", "Plano de saúde"), ("farmacia", "Farmácia"), ("consultas", "Consultas")
_RENDIMENTOS = ("juros", "Juros"), ("dividendos", "Dividendos")
_OUTRAS = ("reembolsos", "Reembolsos"), ("presentes", "Presentes")
_SALARIO = ("salario", "Salário"), ("decimo", "13º salário"), ("ferias", "Férias")

CATALOGO = {
    "pessoal": {
        "receitas": [
            _item("salario", "Salário", "#0B1F3A", "trabalho", _SALARIO),
            _item("rendimentos", "Rendimentos", "#0E7490", "grafico", _RENDIMENTOS),
            _item("outras-receitas", "Outras receitas", "#64748B", "doc", _OUTRAS),
        ],
        "despesas": [
            _item("moradia", "Moradia", "#7C3AED", "casa", _MORADIA),
            _item("alimentacao", "Alimentação", "#16A34A", "compras", _ALIMENTACAO),
            _item("transporte", "Transporte", "#0E7490", "carro", _TRANSPORTE),
            _item("saude", "Saúde", "#BE123C", "saude", _SAUDE),
            _item("lazer", "Lazer", "#EA580C", "grafico", (("viagens", "Viagens"), ("streaming", "Streaming"), ("passeios", "Passeios"))),
        ],
    },
    "familiar": {
        "receitas": [
            _item("salarios", "Salários", "#0B1F3A", "trabalho", _SALARIO),
            _item("rendimentos", "Rendimentos", "#0E7490", "grafico", _RENDIMENTOS),
            _item("outras-receitas", "Outras receitas", "#64748B", "doc", _OUTRAS),
        ],
        "despesas": [
            _item("moradia", "Moradia", "#7C3AED", "casa", _MORADIA),
            _item("alimentacao", "Alimentação", "#16A34A", "compras", _ALIMENTACAO),
            _item("transporte", "Transporte", "#0E7490", "carro", _TRANSPORTE),
            _item("saude", "Saúde", "#BE123C", "saude", _SAUDE),
            _item("educacao", "Educação", "#1D4ED8", "educacao", (("escola", "Escola"), ("material", "Material escolar"), ("cursos", "Cursos"))),
            _item("contas-da-casa", "Contas da casa", "#0F766E", "contas", (("energia", "Energia"), ("agua", "Água"), ("internet", "Internet"), ("gas", "Gás"))),
        ],
    },
    "empresarial": {
        "receitas": [
            _item("vendas", "Vendas", "#0B1F3A", "trabalho", (("produtos", "Produtos"), ("mercadorias", "Mercadorias"))),
            _item("servicos", "Serviços", "#0E7490", "grafico", (("prestacao", "Prestação de serviços"), ("contratos", "Contratos"))),
            _item("outras-receitas", "Outras receitas", "#64748B", "doc", (("juros-recebidos", "Juros recebidos"), ("reembolsos", "Reembolsos"))),
        ],
        "despesas": [
            _item("fornecedores", "Fornecedores", "#7C3AED", "compras", (("mercadorias", "Mercadorias"), ("insumos", "Insumos"))),
            _item("folha", "Folha", "#0F766E", "trabalho", (("salarios", "Salários"), ("encargos", "Encargos"), ("beneficios", "Benefícios"))),
            _item("impostos", "Impostos", "#BE123C", "doc", (("federais", "Federais"), ("estaduais", "Estaduais"), ("municipais", "Municipais"))),
            _item("ocupacao", "Ocupação", "#1D4ED8", "casa", (("aluguel", "Aluguel"), ("condominio", "Condomínio"), ("energia", "Energia"))),
            _item("operacao", "Operação", "#EA580C", "contas", (("marketing", "Marketing"), ("sistemas", "Sistemas"), ("deslocamento", "Deslocamento"))),
        ],
    },
}


def perfil_valido(perfil: str) -> str:
    texto = (perfil or "").strip().lower()
    if texto in CATALOGO:
        return texto
    return "familiar"


def itens_catalogo(perfil: str) -> list[dict]:
    dados = CATALOGO[perfil_valido(perfil)]
    itens = []
    for tipo, grupo in (("receita", "receitas"), ("despesa", "despesas")):
        for item in dados[grupo]:
            itens.append({**item, "tipo": tipo})
    return itens
