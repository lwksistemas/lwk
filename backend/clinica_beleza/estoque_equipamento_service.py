"""Ficha do equipamento. Não reescreve saldo, custo nem finalidade dos produtos."""

from datetime import date
from decimal import Decimal

from .models import Despesa, EquipamentoClinica, ProdutoEstoque, UsoEquipamento

OPERACOES = ("mercadoria", "equipamento", "remessa")
PROPRIEDADES = ("proprio", "alugado", "comodato", "emprestado")
TERCEIROS = ("alugado", "comodato", "emprestado")
SITUACOES = ("em_uso", "manutencao", "a_devolver", "devolvido", "baixado")


def operacao_normalizada(valor) -> str:
    operacao = (valor or "mercadoria").strip().lower()
    if operacao not in OPERACOES:
        raise ValueError("Confirme se a nota é compra de mercadoria, compra de equipamento ou remessa.")
    return operacao


def propriedade_da_operacao(operacao: str, propriedade: str) -> str:
    escolha = (propriedade or "").strip().lower()
    if operacao == "remessa":
        if escolha not in TERCEIROS:
            raise ValueError("Na remessa, informe se o equipamento é alugado, comodato ou emprestado.")
        return escolha
    if operacao == "equipamento":
        return escolha if escolha in PROPRIEDADES else "proprio"
    return ""


def _data(valor):
    if not valor:
        return None
    if isinstance(valor, date):
        return valor
    texto = str(valor)[:10]
    try:
        ano, mes, dia = texto.split("-")
        return date(int(ano), int(mes), int(dia))
    except ValueError as exc:
        raise ValueError("Informe a data no formato ano-mês-dia.") from exc


def _decimal(valor) -> Decimal:
    try:
        return Decimal(str(valor or "0"))
    except Exception as exc:
        raise ValueError("Informe um valor válido.") from exc


def salvar_equipamento(dados: dict, *, loja_id: int, equipamento_id: int | None = None) -> EquipamentoClinica:
    propriedade = (dados.get("propriedade") or "").strip().lower()
    if propriedade not in PROPRIEDADES:
        raise ValueError("Escolha se o equipamento é próprio, alugado, comodato ou emprestado.")
    nome = (dados.get("nome") or "").strip()
    if not nome:
        raise ValueError("Informe o nome do equipamento.")
    situacao = (dados.get("situacao") or "em_uso").strip().lower()
    if situacao not in SITUACOES:
        raise ValueError("Situação do equipamento inválida.")
    modalidade = (dados.get("modalidade_locacao") or "").strip().lower()
    if propriedade != "alugado":
        modalidade = ""
    elif modalidade and modalidade not in ("mensal", "periodo", "por_uso"):
        raise ValueError("A locação pode ser mensal, por período ou por uso.")
    produto = None
    produto_id = dados.get("produto_id") or dados.get("produto")
    if produto_id:
        produto = ProdutoEstoque.objects.filter(pk=produto_id).first()
        if produto is None:
            raise ValueError("Produto não encontrado.")
        if produto.tipo_item != "equipamento":
            raise ValueError("Produto de consumo não vira equipamento. O saldo dele permanece como está.")
    campos = {
        "loja_id": loja_id,
        "produto": produto,
        "nome": nome[:200],
        "propriedade": propriedade,
        "marca": (dados.get("marca") or "")[:100],
        "modelo": (dados.get("modelo") or "")[:100],
        "numero_serie": (dados.get("numero_serie") or "")[:80],
        "proprietario_nome": (dados.get("proprietario_nome") or "")[:200],
        "proprietario_documento": (dados.get("proprietario_documento") or "")[:20],
        "data_entrada": _data(dados.get("data_entrada")),
        "previsao_devolucao": _data(dados.get("previsao_devolucao")) if propriedade in TERCEIROS else None,
        "valor": _decimal(dados.get("valor")) if propriedade in ("proprio", "alugado") else Decimal("0"),
        "modalidade_locacao": modalidade,
        "situacao": situacao,
        "documento_tipo": (dados.get("documento_tipo") or "")[:20],
        "chave_nfe": (dados.get("chave_nfe") or "")[:44],
        "numero_nota": (dados.get("numero_nota") or "")[:20],
        "observacoes": dados.get("observacoes") or "",
    }
    if equipamento_id:
        equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
        if equipamento is None:
            raise LookupError("Equipamento não encontrado.")
        for campo, valor in campos.items():
            if campo == "loja_id":
                continue
            setattr(equipamento, campo, valor)
        equipamento.save()
        return equipamento
    return EquipamentoClinica.objects.create(**campos)


def devolver_equipamento(equipamento_id: int, *, quando=None) -> EquipamentoClinica:
    equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
    if equipamento is None:
        raise LookupError("Equipamento não encontrado.")
    if equipamento.propriedade not in TERCEIROS:
        raise ValueError("Só equipamento de terceiro tem devolução.")
    equipamento.situacao = "devolvido"
    equipamento.data_devolucao = _data(quando) or date.today()
    equipamento.save(update_fields=["situacao", "data_devolucao", "updated_at"])
    return equipamento


def registrar_uso_da_consulta(produto, consulta):
    """Grava o uso quando já existe ficha. Não cria ficha nem movimenta estoque."""
    produto_id = getattr(produto, "id", None)
    if not produto_id or getattr(produto, "tipo_item", "consumo") != "equipamento":
        return None
    equipamento = (
        EquipamentoClinica.objects.filter(produto_id=produto_id)
        .exclude(situacao__in=("devolvido", "baixado"))
        .order_by("id")
        .first()
    )
    if equipamento is None:
        return None
    uso, _criado = UsoEquipamento.objects.get_or_create(
        equipamento=equipamento,
        consulta=consulta,
        defaults={
            "loja_id": equipamento.loja_id,
            "appointment_id": getattr(consulta, "appointment_id", None),
            "profissional_id": getattr(consulta, "professional_id", None),
            "observacao": "Uso no atendimento",
        },
    )
    return uso


def lancar_despesa_locacao(equipamento_id: int, *, competencia: str, vencimento: str) -> dict:
    equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
    if equipamento is None:
        raise LookupError("Equipamento não encontrado.")
    if equipamento.propriedade != "alugado":
        raise ValueError("Só a locação gera esta despesa.")
    if equipamento.valor <= 0 or not equipamento.modalidade_locacao:
        raise ValueError("Informe o valor e a modalidade da locação antes de lançar.")
    chave = f"LOC{equipamento.id:010d}{competencia.replace('-', '')}"[:44]
    existente = Despesa.objects.filter(chave_nfe=chave).first()
    if existente is not None:
        return {"lancado": False, "ja_existia": True, "despesa_id": existente.id}
    if equipamento.chave_nfe and Despesa.objects.filter(chave_nfe=equipamento.chave_nfe).exists():
        return {"lancado": False, "ja_existia": True, "despesa_id": Despesa.objects.filter(chave_nfe=equipamento.chave_nfe).first().id}
    despesa = Despesa.objects.create(
        loja_id=equipamento.loja_id,
        descricao=f"Locação {equipamento.nome} {competencia}"[:200],
        valor=equipamento.valor,
        status="PENDING",
        data_vencimento=_data(vencimento),
        fornecedor_nome=equipamento.proprietario_nome,
        numero_nota=equipamento.numero_nota,
        chave_nfe=chave,
        parcela=1,
        observacoes="Locação confirmada na ficha do equipamento. A nota de remessa não gera esta despesa.",
    )
    return {"lancado": True, "ja_existia": False, "despesa_id": despesa.id}


def registrar_bens_da_nota(itens: list[dict], *, loja_id: int, operacao: str, propriedade: str) -> dict:
    """Cria a ficha sem somar quantidade nem custo no estoque de consumo."""
    from .estoque_xml_import_service import nome_do_cadastro

    criados = 0
    ignorados = 0
    for item in itens:
        acao = (item.get("acao") or "").strip()
        if acao == "ignorar":
            ignorados += 1
            continue
        nome = nome_do_cadastro(item)
        produto = None
        if operacao == "equipamento" and acao == "vincular":
            existente = ProdutoEstoque.objects.filter(pk=item.get("produto_id"), is_active=True).first()
            if existente is None:
                raise ValueError(f'O produto vinculado a "{nome}" não está mais no estoque.')
            if existente.tipo_item != "equipamento":
                raise ValueError(
                    f'"{existente.nome}" é produto de consumo. A nota de equipamento não altera o saldo dele.'
                )
            produto = existente
        elif operacao == "equipamento" and acao == "novo":
            produto = ProdutoEstoque.objects.create(
                loja_id=loja_id,
                nome=nome,
                tipo_item="equipamento",
                quantidade_atual=0,
                preco_custo=0,
                unidade_medida=item.get("unidade_estoque") or item.get("unidade_medida") or "unidade",
                numero_nota=(item.get("numero_nota") or "")[:50],
            )
        quantidade = Decimal(str(item.get("quantidade") or "0"))
        custo = Decimal(str(item.get("preco_custo") or "0"))
        valor = Decimal("0") if operacao == "remessa" else (quantidade * custo)
        EquipamentoClinica.objects.create(
            loja_id=loja_id,
            produto=produto,
            nome=nome,
            propriedade=propriedade,
            valor=valor if propriedade in ("proprio", "alugado") else Decimal("0"),
            situacao="em_uso",
            documento_tipo="remessa" if operacao == "remessa" else "compra",
            chave_nfe=(item.get("chave") or "")[:44],
            numero_nota=(item.get("numero_nota") or "")[:20],
            proprietario_nome=(item.get("fornecedor") or "")[:200],
            data_entrada=date.today(),
        )
        criados += 1
    return {"criados": criados, "atualizados": 0, "ignorados": ignorados, "consumos": 0, "erros": []}
