"""Catálogo sugerido por perfil. A conta só recebe o que o usuário confirmar.

Transferência entre contas próprias, aplicação e resgate do principal de um
investimento não são receita nem despesa, e por isso não entram aqui.
"""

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
    ("filhos", "Filhos"),
    ("lazer", "Lazer"),
    ("viagem", "Viagem"),
    ("assinatura", "Assinatura"),
    ("pet", "Animal"),
    ("presente", "Presente"),
    ("doacao", "Doação"),
    ("financeiro", "Financeiro"),
    ("pessoal", "Pessoa"),
    ("restaurante", "Refeição"),
    ("mercado", "Mercado"),
    ("farmacia", "Farmácia"),
    ("energia", "Energia"),
    ("agua", "Água"),
    ("internet", "Internet"),
    ("imposto", "Imposto"),
    ("folha", "Equipe"),
    ("fornecedor", "Fornecedor"),
    ("seguro", "Proteção"),
    ("banco", "Banco"),
    ("renda", "Renda extra"),
)
CORES_VALIDAS = {cor for cor, _nome in CORES}
ICONES_VALIDOS = {icone for icone, _nome in ICONES}


def frase_categorias(perfil: str) -> str:
    if perfil == "pessoal":
        return "Organize as receitas e despesas do seu dia a dia."
    if perfil == "empresarial":
        return "Organize as receitas e despesas da sua empresa."
    return "Organize as receitas e despesas da sua família."


def _item(chave, nome, cor, icone, subs, descricao=""):
    return {
        "chave": chave,
        "nome": nome,
        "cor": cor,
        "icone": icone,
        "descricao": descricao,
        "subcategorias": [
            {"chave": sub[0], "nome": sub[1], "icone": sub[2] if len(sub) > 2 else "doc"}
            for sub in subs
        ],
    }


_SALARIOS = (
    ("salario", "Salário", "trabalho"),
    ("decimo", "13º salário", "trabalho"),
    ("ferias", "Férias", "lazer"),
    ("hora-extra", "Hora extra", "trabalho"),
)
_RENDIMENTOS = (
    ("juros", "Juros", "grafico"),
    ("dividendos", "Dividendos", "grafico"),
    ("aluguel-recebido", "Aluguel recebido", "casa"),
)
_RENDAS_EXTRAS = (
    ("freelance", "Freelance", "renda"),
    ("vendas-ocasionais", "Vendas ocasionais", "compras"),
    ("reembolsos", "Reembolsos", "doc"),
)
_OUTRAS_RECEITAS = (
    ("presentes-recebidos", "Presentes recebidos", "presente"),
    ("restituicao", "Restituição", "banco"),
)
_MORADIA = (
    ("aluguel", "Aluguel", "casa"),
    ("financiamento", "Financiamento imobiliário", "banco"),
    ("condominio", "Condomínio", "casa"),
    ("iptu", "IPTU", "imposto"),
    ("manutencao", "Manutenção", "doc"),
)
_ALIMENTACAO = (
    ("supermercado", "Supermercado", "mercado"),
    ("padaria", "Padaria", "restaurante"),
    ("feira", "Feira", "mercado"),
    ("restaurantes", "Restaurantes", "restaurante"),
    ("delivery", "Delivery", "restaurante"),
)
_TRANSPORTE = (
    ("combustivel", "Combustível", "carro"),
    ("publico", "Transporte público", "carro"),
    ("aplicativos", "Aplicativos", "carro"),
    ("estacionamento", "Estacionamento", "carro"),
    ("veiculo", "Manutenção do veículo", "carro"),
    ("seguro-veiculo", "Seguro do veículo", "seguro"),
)
_SAUDE = (
    ("plano", "Plano de saúde", "saude"),
    ("farmacia", "Farmácia", "farmacia"),
    ("consultas", "Consultas", "saude"),
    ("exames", "Exames", "saude"),
    ("odontologia", "Odontologia", "saude"),
)
_EDUCACAO = (
    ("escola", "Escola", "educacao"),
    ("material", "Material escolar", "educacao"),
    ("cursos", "Cursos", "educacao"),
    ("mensalidade", "Mensalidade", "educacao"),
)
_CONTAS_CASA = (
    ("energia", "Energia", "energia"),
    ("agua", "Água", "agua"),
    ("internet", "Internet", "internet"),
    ("gas", "Gás", "energia"),
    ("telefone", "Telefone", "internet"),
)
_FILHOS = (
    ("mesada", "Mesada", "filhos"),
    ("atividades", "Atividades", "filhos"),
    ("roupas-infantis", "Roupas", "filhos"),
    ("cuidados", "Cuidados", "filhos"),
)
_PESSOAIS = (
    ("cuidados-pessoais", "Cuidados pessoais", "pessoal"),
    ("vestuario", "Vestuário", "pessoal"),
    ("academia", "Academia", "pessoal"),
)
_LAZER = (
    ("viagens", "Viagens", "viagem"),
    ("passeios", "Passeios", "lazer"),
    ("cinema", "Cinema", "lazer"),
    ("streaming", "Streaming", "assinatura"),
)
_ASSINATURAS = (
    ("streaming-assinatura", "Streaming", "assinatura"),
    ("software", "Software", "assinatura"),
    ("clubes", "Clubes", "assinatura"),
    ("jornais", "Jornais e revistas", "assinatura"),
)
_PETS = (
    ("racao", "Ração", "pet"),
    ("veterinaria", "Veterinária", "pet"),
    ("higiene-pet", "Higiene", "pet"),
    ("acessorios-pet", "Acessórios", "pet"),
)
_FINANCEIRAS = (
    ("tarifas", "Tarifas bancárias", "financeiro"),
    ("juros-pagos", "Juros", "financeiro"),
    ("anuidade", "Anuidade", "financeiro"),
    ("iof", "IOF", "financeiro"),
)
_PRESENTES = (
    ("presentes", "Presentes", "presente"),
    ("doacoes", "Doações", "doacao"),
    ("contribuicoes", "Contribuições", "doacao"),
)
_OUTRAS_DESPESAS = (("diversos", "Diversos", "doc"),)

_DESCRICAO_FINANCEIRA = "Tarifas, juros e anuidades. Transferência, aplicação e resgate do principal não entram aqui."


def _despesas_familia(incluir_filhos: bool):
    itens = [
        _item("moradia", "Moradia", "#7C3AED", "casa", _MORADIA),
        _item("alimentacao", "Alimentação", "#16A34A", "compras", _ALIMENTACAO),
        _item("transporte", "Transporte", "#0E7490", "carro", _TRANSPORTE),
        _item("saude", "Saúde", "#BE123C", "saude", _SAUDE),
        _item("educacao", "Educação", "#1D4ED8", "educacao", _EDUCACAO),
        _item("contas-da-casa", "Contas da casa", "#0F766E", "contas", _CONTAS_CASA),
    ]
    if incluir_filhos:
        itens.append(_item("filhos", "Filhos", "#7C3AED", "filhos", _FILHOS))
    itens.extend([
        _item("despesas-pessoais", "Despesas pessoais", "#0E7490", "pessoal", _PESSOAIS),
        _item("lazer-viagens", "Lazer e viagens", "#EA580C", "lazer", _LAZER),
        _item("assinaturas", "Assinaturas", "#1D4ED8", "assinatura", _ASSINATURAS),
        _item("pets", "Animais de estimação", "#EA580C", "pet", _PETS),
        _item("despesas-financeiras", "Despesas financeiras", "#64748B", "financeiro", _FINANCEIRAS, _DESCRICAO_FINANCEIRA),
        _item("presentes-doacoes", "Presentes e doações", "#BE123C", "presente", _PRESENTES),
        _item("outras-despesas", "Outras despesas", "#64748B", "doc", _OUTRAS_DESPESAS),
    ])
    return itens


CATALOGO = {
    "pessoal": {
        "receitas": [
            _item("salario", "Salário", "#0B1F3A", "trabalho", _SALARIOS),
            _item("rendimentos", "Rendimentos", "#0E7490", "grafico", _RENDIMENTOS),
            _item("rendas-extras", "Rendas extras", "#0F766E", "renda", _RENDAS_EXTRAS),
            _item("outras-receitas", "Outras receitas", "#64748B", "doc", _OUTRAS_RECEITAS),
        ],
        "despesas": _despesas_familia(False),
    },
    "familiar": {
        "receitas": [
            _item("salarios", "Salários", "#0B1F3A", "trabalho", _SALARIOS),
            _item("rendimentos", "Rendimentos", "#0E7490", "grafico", _RENDIMENTOS),
            _item("rendas-extras", "Rendas extras", "#0F766E", "renda", _RENDAS_EXTRAS),
            _item("outras-receitas", "Outras receitas", "#64748B", "doc", _OUTRAS_RECEITAS),
        ],
        "despesas": _despesas_familia(True),
    },
    "empresarial": {
        "receitas": [
            _item("vendas", "Vendas", "#0B1F3A", "trabalho", (("produtos", "Produtos", "compras"), ("mercadorias", "Mercadorias", "fornecedor"))),
            _item("servicos", "Serviços", "#0E7490", "grafico", (("prestacao", "Prestação de serviços", "trabalho"), ("contratos", "Contratos", "doc"))),
            _item("rendimentos", "Rendimentos", "#0F766E", "grafico", (("juros-recebidos", "Juros recebidos", "grafico"), ("rendimentos-aplicacoes", "Rendimentos de aplicações", "grafico"))),
            _item("outras-receitas", "Outras receitas", "#64748B", "doc", (("reembolsos", "Reembolsos", "doc"), ("restituicao", "Restituição", "banco"))),
        ],
        "despesas": [
            _item("fornecedores", "Fornecedores", "#7C3AED", "fornecedor", (("mercadorias", "Mercadorias", "fornecedor"), ("insumos", "Insumos", "compras"))),
            _item("folha", "Folha", "#0F766E", "folha", (("salarios", "Salários", "folha"), ("encargos", "Encargos", "imposto"), ("beneficios", "Benefícios", "saude"))),
            _item("impostos", "Impostos", "#BE123C", "imposto", (("federais", "Federais", "imposto"), ("estaduais", "Estaduais", "imposto"), ("municipais", "Municipais", "imposto"))),
            _item("ocupacao", "Ocupação", "#1D4ED8", "casa", (("aluguel", "Aluguel", "casa"), ("condominio", "Condomínio", "casa"), ("energia", "Energia", "energia"))),
            _item("operacao", "Operação", "#EA580C", "contas", (("marketing", "Marketing", "grafico"), ("deslocamento", "Deslocamento", "carro"), ("materiais", "Materiais", "doc"))),
            _item("transporte", "Transporte", "#0E7490", "carro", (("combustivel", "Combustível", "carro"), ("manutencao", "Manutenção", "carro"), ("viagens", "Viagens", "viagem"))),
            _item("assinaturas", "Assinaturas e sistemas", "#1D4ED8", "assinatura", (("software", "Software", "assinatura"), ("sistemas", "Sistemas", "internet"), ("telefonia", "Telefonia", "internet"))),
            _item("despesas-financeiras", "Despesas financeiras", "#64748B", "financeiro", (("tarifas", "Tarifas bancárias", "financeiro"), ("juros-pagos", "Juros", "financeiro"), ("taxas", "Taxas", "banco")), _DESCRICAO_FINANCEIRA),
            _item("outras-despesas", "Outras despesas", "#64748B", "doc", _OUTRAS_DESPESAS),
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
