"""Importação e conciliação de fatura. A prévia não grava compra nem mexe no saldo."""
from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

from django.utils import timezone

from financeiro.cartao_service import ciclo_aberto
from financeiro.compra_service import _cartao_cobranca, _ciclo_da_competencia, criar as criar_compra
from financeiro.conciliacao_service import compras_nao_encontradas, identificar
from financeiro.fatura_service import _foto, _saldo, _total, garantir_fatura_atual
from financeiro.importacao_parser import ArquivoInvalido, ler_arquivo
from financeiro.lancamento_service import _atomico
from financeiro.arquivo_service import excluir as excluir_midia
from financeiro.arquivo_service import guardar as guardar_midia
from financeiro.models import (
    AuditoriaFatura,
    Cartao,
    Categoria,
    CompraCartao,
    FaturaCartao,
    ImportacaoFatura,
    ImportacaoFaturaItem,
    Lancamento,
    MapeamentoFaturaCsv,
    ParcelaCompra,
)
from financeiro.painel_service import dinheiro


class ImportacaoInvalida(Exception):
    def __init__(self, erros: dict):
        self.erros = erros


class ImportacaoProtegida(Exception):
    def __init__(self, detalhe: dict, codigo: int = 409):
        self.detalhe = detalhe
        self.codigo = codigo


def _competencia(valor) -> date:
    texto = str(valor or "").strip()
    if len(texto) == 7 and texto[2] == "/":
        texto = f"{texto[3:]}-{texto[:2]}-01"
    elif len(texto) == 7:
        texto = f"{texto}-01"
    try:
        return date.fromisoformat(texto[:10]).replace(day=1)
    except ValueError as exc:
        raise ImportacaoInvalida({"competencia": "Informe a competência em MM/AAAA."}) from exc


def _data(valor, campo: str) -> date:
    try:
        return date.fromisoformat(str(valor or "")[:10])
    except ValueError as exc:
        raise ImportacaoInvalida({campo: "Informe a data no formato AAAA-MM-DD."}) from exc


def _cartao(cartao_id) -> Cartao:
    cartao = Cartao.objects.filter(pk=cartao_id, ativo=True).select_related("principal").first()
    if cartao is None:
        raise ImportacaoInvalida({"cartao_id": "Escolha um cartão ativo da loja."})
    return cartao


def _fatura_escolhida(cartao: Cartao, dados: dict, hoje: date) -> FaturaCartao:
    cobranca = _cartao_cobranca(cartao)
    if dados.get("fatura_id"):
        fatura = FaturaCartao.objects.filter(pk=dados.get("fatura_id"), cartao=cobranca).first()
        if fatura is None:
            raise ImportacaoInvalida({"fatura_id": "Escolha a fatura desta loja."})
        return fatura
    competencia_txt = dados.get("competencia") or dados.get("competencia_lida")
    if competencia_txt:
        competencia = _competencia(competencia_txt)
        ciclo = _ciclo_da_competencia(competencia, cobranca.dia_fechamento, cobranca.dia_vencimento)
        fatura, _ = FaturaCartao.objects.get_or_create(
            cartao=cobranca,
            competencia=competencia,
            defaults={"fechamento": ciclo["fechamento"], "vencimento": ciclo["vencimento"], "situacao": FaturaCartao.ABERTA},
        )
        if dados.get("fechamento"):
            fatura.fechamento = _data(dados.get("fechamento"), "fechamento")
        if dados.get("vencimento"):
            fatura.vencimento = _data(dados.get("vencimento"), "vencimento")
        fatura.save(update_fields=["fechamento", "vencimento", "atualizado_em"])
        return fatura
    return garantir_fatura_atual(cobranca, hoje)


def _sugerir_categoria(descricao: str) -> str:
    anterior = (
        CompraCartao.objects.filter(descricao__iexact=descricao, categoria__isnull=False)
        .select_related("categoria")
        .first()
    )
    if anterior and anterior.categoria_id:
        return anterior.categoria.nome
    return ""


def _totais(fatura: FaturaCartao, itens: list[dict], valor_informado, nao_encontradas=None) -> dict:
    ja = _total(fatura)
    existentes = novas = revisao = creditos = tarifas = Decimal("0.00")
    for item in itens:
        valor = abs(dinheiro(item["valor"]))
        situacao = item.get("situacao")
        acao = item.get("acao")
        if situacao in {ImportacaoFaturaItem.EXISTENTE, ImportacaoFaturaItem.CONCILIADA} or acao == "conciliar":
            existentes += valor
            continue
        if situacao in {ImportacaoFaturaItem.REVISAO, ImportacaoFaturaItem.POSSIVEL} and acao in {"", "revisar"}:
            revisao += valor
            continue
        if acao == "ignorar" or situacao == ImportacaoFaturaItem.IGNORADA:
            if item.get("natureza") == "credito":
                creditos += valor
            continue
        if item.get("natureza") == "credito" or dinheiro(item["valor"]) < 0:
            creditos += valor
        elif item.get("natureza") == "tarifa":
            tarifas += valor
        else:
            novas += valor
    calculado = ja + novas + tarifas - creditos
    informado = dinheiro(valor_informado) if valor_informado not in (None, "") else calculado
    diferenca = informado - calculado
    faltando = nao_encontradas or []
    origem = []
    if revisao:
        origem.append(f"Há R$ {revisao:.2f} em linhas com revisão necessária.")
    if faltando:
        origem.append(f"{len(faltando)} compra(s) já cadastrada(s) não apareceram no documento.")
    if diferenca:
        origem.append("A diferença permanece até a conferência das linhas. Nenhum ajuste automático será criado.")
    return {
        "valor_informado": f"{informado:f}",
        "compras_cadastradas": f"{ja:f}",
        "compras_existentes": f"{existentes:f}",
        "compras_novas": f"{novas:f}",
        "possiveis_duplicidades": f"{revisao:f}",
        "creditos": f"{creditos:f}",
        "tarifas": f"{tarifas:f}",
        "compras_nao_encontradas": faltando,
        "total_calculado": f"{calculado:f}",
        "diferenca": f"{diferenca:f}",
        "divergente": diferenca != 0,
        "origem_divergencia": origem,
    }


def _apresentar_item(item: ImportacaoFaturaItem) -> dict:
    return {
        "id": item.id,
        "linha": item.linha,
        "data_compra": item.data_compra.isoformat(),
        "descricao": item.descricao,
        "estabelecimento": item.estabelecimento,
        "valor": f"{dinheiro(item.valor):f}",
        "natureza": item.natureza,
        "parcela": f"{item.parcela_numero}/{item.parcela_total}",
        "parcela_numero": item.parcela_numero,
        "parcela_total": item.parcela_total,
        "cartao_final": item.cartao_final,
        "cartao_id": item.cartao_id,
        "identificacao_externa": item.identificacao_externa,
        "categoria_sugerida": item.categoria_sugerida,
        "subcategoria_sugerida": item.subcategoria_sugerida,
        "categoria_id": item.categoria_id_sugerida,
        "subcategoria_id": item.subcategoria_id_sugerida,
        "situacao": item.situacao,
        "acao": item.acao,
        "justificativa": item.justificativa,
        "revisao_feita": item.revisao_feita,
        "candidatas": item.candidatas or [],
        "despesas_parecidas": item.despesas_parecidas or [],
        "compra_id": item.compra_id,
        "compra_descricao": item.compra.descricao if item.compra_id else "",
        "compra_categoria": item.compra.categoria.nome if item.compra_id and item.compra.categoria_id else "",
        "compra_subcategoria": item.compra.subcategoria.nome if item.compra_id and item.compra.subcategoria_id else "",
        "compra_responsavel": (
            __import__("financeiro.visao_service", fromlist=["rotulo_responsavel"]).rotulo_responsavel(
                item.compra.responsavel_usuario_id, item.compra.compartilhado,
            ) if item.compra_id else ""
        ),
    }


def _contagens(importacao: ImportacaoFatura) -> dict:
    itens = list(importacao.itens.all())
    criadas = sum(1 for item in itens if item.situacao == ImportacaoFaturaItem.CRIADA)
    conciliadas = sum(1 for item in itens if item.situacao == ImportacaoFaturaItem.CONCILIADA)
    ignoradas = sum(1 for item in itens if item.situacao == ImportacaoFaturaItem.IGNORADA)
    desfeitas = criadas if importacao.situacao == ImportacaoFatura.DESFEITA else 0
    return {
        "criadas": criadas,
        "conciliadas": conciliadas,
        "ignoradas": ignoradas,
        "desfeitas": desfeitas,
        "linhas": len(itens),
    }


def _usuario(usuario_id: int | None) -> str:
    if not usuario_id:
        return "Sistema"
    from django.contrib.auth.models import User

    usuario = User.objects.filter(pk=usuario_id).first()
    if usuario is None:
        return ""
    return usuario.get_full_name() or usuario.username


def _fatura_paga(fatura: FaturaCartao | None) -> bool:
    return bool(fatura and (fatura.situacao in {FaturaCartao.PAGA, FaturaCartao.PARCIAL} or dinheiro(fatura.valor_pago) > 0))


def _bloquear_pagamento(fatura: FaturaCartao | None):
    if _fatura_paga(fatura):
        raise ImportacaoProtegida({
            "detail": "A importação ou a reversão de fatura paga ou parcialmente paga fica bloqueada até a etapa de pagamento de faturas.",
            "bloqueio_pagamento": True,
        })


def apresentar(importacao: ImportacaoFatura) -> dict:
    fatura = importacao.fatura
    return {
        "id": importacao.id,
        "hash_arquivo": importacao.hash_arquivo,
        "cartao_id": importacao.cartao_id,
        "cartao": importacao.cartao.nome,
        "final": importacao.cartao.final,
        "fatura_id": importacao.fatura_id,
        "competencia": f"{importacao.competencia.month:02d}/{importacao.competencia.year}",
        "fechamento": importacao.fechamento.isoformat(),
        "vencimento": importacao.vencimento.isoformat(),
        "fatura_situacao": fatura.situacao if fatura else "",
        "formato": importacao.formato,
        "nome_arquivo": importacao.nome_arquivo,
        "situacao": importacao.situacao,
        "totais": importacao.totais,
        "itens": [_apresentar_item(item) for item in importacao.itens.select_related("compra", "compra__categoria", "compra__subcategoria", "cartao")],
        "contagens": _contagens(importacao),
        "usuario": _usuario(importacao.usuario_id),
        "criado_em": importacao.criado_em.isoformat() if importacao.criado_em else "",
        "confirmado_em": importacao.confirmado_em.isoformat() if importacao.confirmado_em else "",
        "desfeito_em": importacao.desfeito_em.isoformat() if importacao.desfeito_em else "",
        "arquivo_url": importacao.arquivo_url,
        "exige_fatura_fechada": bool(fatura and fatura.situacao == FaturaCartao.FECHADA),
        "exige_fatura_paga": False,
        "bloqueio_pagamento": _fatura_paga(fatura),
        "instituicao_lida": importacao.instituicao_lida,
        "cartao_final_lido": importacao.cartao_final_lido,
        "cartao_sugerido_id": importacao.cartao_sugerido_id,
        "aviso_cartao": importacao.aviso_cartao,
        "paginas": importacao.paginas,
        "custo_ia": f"{importacao.custo_ia:.6f}",
        "aviso_ia": "A fatura em PDF foi processada por um serviço externo de IA. Confira e confirme antes de gravar." if importacao.formato == "pdf" else "",
        "aviso_classificacao": (importacao.totais or {}).get("aviso_classificacao") or "",
        "retencao": "O arquivo original fica no servidor de mídia da loja enquanto o histórico existir. A exclusão do arquivo não apaga o histórico.",
    }


def _mapeamento(dados: dict, cartao: Cartao | None):
    bruto = dados.get("mapeamento")
    if isinstance(bruto, str) and bruto.strip():
        import json
        try:
            bruto = json.loads(bruto)
        except ValueError as exc:
            raise ImportacaoInvalida({"mapeamento": "O mapeamento das colunas é inválido."}) from exc
    if isinstance(bruto, dict) and bruto:
        return bruto
    if cartao and cartao.instituicao_codigo:
        salvo = MapeamentoFaturaCsv.objects.filter(instituicao_codigo=cartao.instituicao_codigo).first()
        if salvo and salvo.mapeamento:
            return salvo.mapeamento
    return None


def previa(arquivo, dados: dict, hoje: date, usuario_id: int | None, visao=None) -> dict:
    nome = getattr(arquivo, "name", "") or dados.get("nome_arquivo") or "fatura.csv"
    conteudo = arquivo.read() if hasattr(arquivo, "read") else (arquivo or b"")
    if isinstance(conteudo, str):
        conteudo = conteudo.encode("utf-8")
    cartao = _cartao(dados.get("cartao_id")) if dados.get("cartao_id") else None
    try:
        lido = ler_arquivo(nome, conteudo, _mapeamento(dados, cartao), usuario_id)
    except ArquivoInvalido as exc:
        raise ImportacaoInvalida(exc.erros) from exc
    except Exception as exc:
        from financeiro.ia_service import IaFinanceiraLimite
        if isinstance(exc, IaFinanceiraLimite):
            raise ImportacaoProtegida({"detail": exc.mensagem, "manual": True}, codigo=429) from exc
        raise
    if lido.get("precisa_mapeamento"):
        lido["instituicao_codigo"] = cartao.instituicao_codigo if cartao else ""
        return lido
    if cartao is None:
        cartao = _cartao(dados.get("cartao_id"))
    if dados.get("salvar_mapeamento") and dados.get("mapeamento") and cartao.instituicao_codigo:
        MapeamentoFaturaCsv.objects.update_or_create(
            instituicao_codigo=cartao.instituicao_codigo,
            defaults={"mapeamento": _mapeamento(dados, None) or {}},
        )
    if not dados.get("competencia") and lido.get("competencia"):
        dados = {**dados, "competencia_lida": lido.get("competencia")}
    if not dados.get("fechamento") and lido.get("fechamento"):
        dados = {**dados, "fechamento": lido.get("fechamento")}
    if not dados.get("vencimento") and lido.get("vencimento"):
        dados = {**dados, "vencimento": lido.get("vencimento")}
    fatura = _fatura_escolhida(cartao, dados, hoje)
    _bloquear_pagamento(fatura)
    hash_arquivo = hashlib.sha256(conteudo).hexdigest()
    repetida = ImportacaoFatura.objects.filter(hash_arquivo=hash_arquivo, situacao=ImportacaoFatura.CONFIRMADA).first()
    if repetida:
        raise ImportacaoProtegida({"detail": "Este arquivo já foi importado nesta loja.", "importacao_id": repetida.id})
    cobranca = _cartao_cobranca(cartao)
    grupo = {cobranca.final: cobranca}
    for vinculado in cobranca.vinculados.all():
        grupo[vinculado.final] = vinculado
    aviso_cartao = ""
    sugerido = None
    final_lido = str(lido.get("cartao_final") or "")
    if final_lido:
        sugerido = next((item for item in [cobranca, *list(cobranca.vinculados.all())] if item.final == final_lido), None)
        if sugerido is None:
            outro = Cartao.objects.filter(final=final_lido, ativo=True).exclude(pk=cobranca.id).first()
            if outro:
                aviso_cartao = f"O documento indica o cartão final {final_lido}, diferente do cartão escolhido."
            else:
                aviso_cartao = f"O documento indica o cartão final {final_lido}. Confirme o cartão antes de gravar."
        elif sugerido.id != cartao.id:
            aviso_cartao = f"O documento indica o cartão {sugerido.nome} · {sugerido.final}. Confirme o cartão da fatura."
    usados: set[int] = set()
    itens_lidos = []
    from financeiro.ia_service import aproximar_estabelecimentos, classificar_compras
    from financeiro.models import CompraCartao as CompraModelo

    classificados_lista = classificar_compras([
        {**bruto, "categoria_sugerida": bruto.get("categoria_sugerida") or _sugerir_categoria(bruto["descricao"])}
        for bruto in lido["itens"]
    ], usuario_id)
    classificados = {item.get("linha"): item for item in classificados_lista}
    from financeiro.ia_service import ia_disponivel
    aviso_classificacao = ""
    if not ia_disponivel() or (
        ia_disponivel()
        and classificados_lista
        and all(item.get("classificacao_automatica") is False for item in classificados_lista)
    ):
        aviso_classificacao = "A classificação automática não foi realizada. Você pode classificar as compras novas manualmente."
    pendentes_ia = []
    for bruto in lido["itens"]:
        usado = grupo.get(bruto.get("cartao_final") or "") or cartao
        achado = identificar(usado, bruto, fatura, usados, visao)
        acao = achado["acao"]
        if bruto["natureza"] == "credito" and achado["situacao"] == "nova":
            acao = "ignorar"
        extra = classificados.get(bruto["linha"]) or {}
        linha = {
            **bruto,
            "estabelecimento": bruto.get("estabelecimento") or bruto["descricao"],
            "cartao": usado,
            "compra": achado["compra"],
            "situacao": achado["situacao"],
            "acao": acao,
            "candidatas": achado["candidatas"],
            "despesas_parecidas": achado["despesas"],
            "categoria_sugerida": extra.get("categoria_sugerida") or _sugerir_categoria(bruto["descricao"]),
            "subcategoria_sugerida": extra.get("subcategoria_sugerida") or "",
            "categoria_id": extra.get("categoria_id") or bruto.get("categoria_id"),
            "subcategoria_id": extra.get("subcategoria_id") or bruto.get("subcategoria_id"),
        }
        itens_lidos.append(linha)
        if linha["situacao"] in {"revisao_necessaria", "possivel_duplicata"}:
            pendentes_ia.append(linha)
    aproximados = aproximar_estabelecimentos(pendentes_ia, usuario_id)
    for linha in itens_lidos:
        compra_id = aproximados.get(linha["linha"])
        if not compra_id or compra_id in usados:
            continue
        compra = CompraModelo.objects.filter(pk=compra_id).select_related("cartao", "categoria").first()
        if compra is None:
            continue
        usados.add(compra.id)
        linha["compra"] = compra
        linha["situacao"] = "existente"
        linha["acao"] = "conciliar"
    faltando = compras_nao_encontradas(cartao, fatura, usados)
    totais = _totais(fatura, itens_lidos, dados.get("valor_informado") or lido.get("valor_informado"), faltando)
    if lido.get("leitura_incompleta"):
        totais["leitura_incompleta"] = True
        totais["divergente"] = True
        totais.setdefault("origem_divergencia", []).append("A leitura do documento ficou incompleta. A confirmação permanece bloqueada.")
    if aviso_classificacao:
        totais["aviso_classificacao"] = aviso_classificacao
    with _atomico():
        ImportacaoFatura.objects.filter(hash_arquivo=hash_arquivo, situacao=ImportacaoFatura.PREVIA).delete()
        url = guardar_midia(nome, conteudo, "docs")
        importacao = ImportacaoFatura.objects.create(
            cartao=cobranca,
            fatura=fatura,
            competencia=fatura.competencia,
            fechamento=fatura.fechamento,
            vencimento=fatura.vencimento,
            formato=lido["formato"],
            nome_arquivo=nome[:180],
            hash_arquivo=hash_arquivo,
            conteudo=b"" if url else conteudo,
            arquivo_url=url,
            tamanho=len(conteudo),
            valor_informado=dinheiro(totais["valor_informado"]),
            totais=totais,
            usuario_id=usuario_id,
            instituicao_lida=str(lido.get("instituicao") or "")[:120],
            cartao_final_lido=final_lido[:4],
            cartao_sugerido_id=sugerido.id if sugerido else None,
            aviso_cartao=aviso_cartao,
            paginas=int(lido.get("paginas") or 0),
            custo_ia=Decimal(str(lido.get("custo_ia") or 0)),
        )
        for item in itens_lidos:
            ImportacaoFaturaItem.objects.create(
                importacao=importacao,
                linha=item["linha"],
                data_compra=item["data_compra"],
                descricao=item["descricao"],
                estabelecimento=item.get("estabelecimento") or "",
                valor=item["valor"],
                natureza=item["natureza"],
                parcela_numero=item["parcela_numero"],
                parcela_total=item["parcela_total"],
                cartao_final=item.get("cartao_final") or "",
                cartao=item["cartao"],
                identificacao_externa=item.get("identificacao_externa") or "",
                categoria_sugerida=item.get("categoria_sugerida") or "",
                subcategoria_sugerida=item.get("subcategoria_sugerida") or "",
                categoria_id_sugerida=item.get("categoria_id"),
                subcategoria_id_sugerida=item.get("subcategoria_id"),
                situacao=item["situacao"],
                acao=item["acao"],
                candidatas=item.get("candidatas") or [],
                despesas_parecidas=item.get("despesas_parecidas") or [],
                compra=item["compra"],
            )
    return apresentar(importacao)


def _categoria(nome: str):
    if not nome:
        return None
    return Categoria.objects.filter(nome=nome, tipo="despesa", pai__isnull=True).first()


def confirmar(importacao: ImportacaoFatura, dados: dict, hoje: date, usuario_id: int | None) -> dict:
    if importacao.situacao != ImportacaoFatura.PREVIA:
        raise ImportacaoProtegida({"detail": "Esta importação já foi confirmada ou desfeita."})
    if dados.get("previa_id") and int(dados.get("previa_id")) != importacao.id:
        raise ImportacaoProtegida({"detail": "A prévia está desatualizada. Leia o arquivo novamente."})
    if dados.get("hash_arquivo") and str(dados.get("hash_arquivo")) != importacao.hash_arquivo:
        raise ImportacaoProtegida({"detail": "A prévia está desatualizada. Leia o arquivo novamente."})
    fatura = importacao.fatura
    if fatura is None:
        raise ImportacaoInvalida({"fatura_id": "Escolha a fatura correspondente."})
    _bloquear_pagamento(fatura)
    if (importacao.totais or {}).get("leitura_incompleta"):
        raise ImportacaoProtegida({"detail": "A leitura do documento ficou incompleta. Envie o arquivo novamente."})
    if importacao.aviso_cartao and not dados.get("confirmar_cartao"):
        raise ImportacaoProtegida({
            "detail": importacao.aviso_cartao,
            "exige_cartao": True,
        })
    if fatura.situacao == FaturaCartao.FECHADA and not dados.get("confirmar_fatura_fechada"):
        raise ImportacaoProtegida({
            "detail": "A fatura já está fechada. Confirme para conciliar as compras nesta fatura.",
            "exige_fatura_fechada": True,
        })
    ajustes = {int(item["id"]): item for item in dados.get("itens") or [] if item.get("id")}
    pendentes = []
    usadas = set()
    for item in importacao.itens.all():
        ajuste = ajustes.get(item.id, {})
        acao = ajuste.get("acao") or item.acao
        revisao = item.situacao in {ImportacaoFaturaItem.REVISAO, ImportacaoFaturaItem.POSSIVEL} or bool(item.despesas_parecidas)
        if revisao and (acao in {"", "revisar"} or not (ajuste.get("revisao_feita") or item.revisao_feita)):
            pendentes.append(item.descricao)
        if acao == "ignorar" and revisao and not str(ajuste.get("justificativa") or item.justificativa or "").strip():
            raise ImportacaoProtegida({
                "detail": f"A linha {item.linha} precisa de justificativa para ser ignorada.",
                "exige_justificativa": True,
            })
        if acao == "conciliar":
            compra_id = ajuste.get("compra_id") or item.compra_id
            if not compra_id:
                raise ImportacaoInvalida({"itens": f"A linha {item.linha} precisa de uma compra existente para conciliar."})
            if int(compra_id) in usadas:
                raise ImportacaoProtegida({"detail": "A mesma compra não pode conciliar duas linhas da fatura."})
            usadas.add(int(compra_id))
        if item.natureza == "credito" and acao in {"", "revisar"}:
            pendentes.append(item.descricao)
        if item.parcela_total > 1 and ajuste.get("gerar_parcelas") and not dados.get("confirmar_parcelas"):
            raise ImportacaoProtegida({
                "detail": "Há compra parcelada. Confirme se as demais parcelas devem ser geradas.",
                "exige_parcelas": True,
            })
    if pendentes:
        raise ImportacaoProtegida({
            "detail": "Há linha com revisão necessária. Trate cada possível duplicidade antes de confirmar.",
            "exige_revisao": True,
            "linhas": pendentes,
        })
    totais = importacao.totais or {}
    if totais.get("divergente") and not dados.get("confirmar_divergencia"):
        raise ImportacaoProtegida({
            "detail": "O total calculado diverge do valor informado. Resolva a diferença ou confirme a origem da divergência.",
            "exige_divergencia": True,
            "diferenca": totais.get("diferenca"),
            "origem_divergencia": totais.get("origem_divergencia") or [],
        })
    antes = _foto(fatura)
    with _atomico():
        travada = ImportacaoFatura.objects.select_for_update().filter(pk=importacao.pk).first()
        if travada is None or travada.situacao != ImportacaoFatura.PREVIA:
            raise ImportacaoProtegida({"detail": "Esta importação já foi confirmada ou desfeita."})
        importacao = travada
        repetida = ImportacaoFatura.objects.select_for_update().filter(
            hash_arquivo=importacao.hash_arquivo, situacao=ImportacaoFatura.CONFIRMADA,
        ).exclude(pk=importacao.pk).first()
        if repetida:
            raise ImportacaoProtegida({"detail": "Este arquivo já foi importado nesta loja.", "importacao_id": repetida.id})
        for item in importacao.itens.select_related("cartao", "compra"):
            ajuste = ajustes.get(item.id, {})
            acao = ajuste.get("acao") or item.acao
            if ajuste.get("cartao_id"):
                item.cartao = _cartao(ajuste.get("cartao_id"))
            item.acao = acao
            if ajuste.get("justificativa"):
                item.justificativa = str(ajuste.get("justificativa") or "")[:240]
            if ajuste.get("revisao_feita"):
                item.revisao_feita = True
            if acao == "ignorar" or (item.natureza == "credito" and acao != "conciliar"):
                item.situacao = ImportacaoFaturaItem.IGNORADA
                item.save(update_fields=["acao", "cartao", "situacao", "justificativa", "revisao_feita"])
                continue
            if acao == "conciliar":
                compra = item.compra
                if ajuste.get("compra_id"):
                    compra = CompraCartao.objects.filter(pk=ajuste.get("compra_id")).first()
                if compra is None:
                    raise ImportacaoInvalida({"itens": f"A linha {item.linha} precisa de uma compra existente para conciliar."})
                if item.identificacao_externa and not compra.identificacao_externa:
                    compra.identificacao_externa = item.identificacao_externa
                    compra.conciliacao = CompraCartao.CONCILIADA
                    compra.save(update_fields=["identificacao_externa", "conciliacao", "atualizado_em"])
                else:
                    compra.conciliacao = CompraCartao.CONCILIADA
                    compra.save(update_fields=["conciliacao", "atualizado_em"])
                item.compra = compra
                item.situacao = ImportacaoFaturaItem.CONCILIADA
                item.save(update_fields=["acao", "cartao", "compra", "situacao", "justificativa", "revisao_feita"])
                continue
            categoria = None
            if ajuste.get("categoria_id") or item.categoria_id_sugerida:
                categoria = Categoria.objects.filter(pk=ajuste.get("categoria_id") or item.categoria_id_sugerida, tipo="despesa", pai__isnull=True).first()
            if categoria is None:
                categoria = _categoria(ajuste.get("categoria") or item.categoria_sugerida)
            subcategoria = None
            if categoria and (ajuste.get("subcategoria_id") or item.subcategoria_id_sugerida):
                subcategoria = Categoria.objects.filter(pk=ajuste.get("subcategoria_id") or item.subcategoria_id_sugerida, pai=categoria).first()
            parcelas = 1
            tipo = "avista"
            valor = abs(dinheiro(item.valor))
            primeira = fatura.competencia
            if item.parcela_total > 1 and ajuste.get("gerar_parcelas") and dados.get("confirmar_parcelas"):
                ja_parcelada = ParcelaCompra.objects.filter(
                    compra__cartao=item.cartao or importacao.cartao,
                    compra__descricao__iexact=item.descricao,
                    numero=item.parcela_numero,
                ).exists()
                if ja_parcelada:
                    raise ImportacaoProtegida({
                        "detail": f"A parcela {item.parcela_numero}/{item.parcela_total} já existe. As demais parcelas não serão geradas automaticamente.",
                    })
                parcelas = item.parcela_total
                tipo = "parcelada"
                valor = abs(dinheiro(item.valor)) * item.parcela_total
                mes = fatura.competencia.month - (item.parcela_numero - 1)
                ano = fatura.competencia.year
                while mes <= 0:
                    mes += 12
                    ano -= 1
                primeira = date(ano, mes, 1)
            compra, repetida = criar_compra({
                "cartao_id": (item.cartao or importacao.cartao).id,
                "descricao": item.descricao,
                "estabelecimento": item.estabelecimento or item.descricao,
                "data_compra": item.data_compra.isoformat(),
                "competencia": item.data_compra.replace(day=1).isoformat(),
                "primeira_fatura": primeira.isoformat(),
                "valor_total": f"{valor:.2f}".replace(".", ","),
                "categoria_id": categoria.id if categoria else None,
                "subcategoria_id": subcategoria.id if subcategoria else None,
                "tipo_compra": tipo,
                "parcelas": parcelas,
                "origem": CompraCartao.IMPORTACAO,
                "identificacao_externa": item.identificacao_externa,
                "chave_idempotencia": f"imp-{importacao.id}-{item.id}",
                "importacao": True,
            }, hoje, usuario_id)
            compra.conciliacao = CompraCartao.CONCILIADA
            compra.save(update_fields=["conciliacao", "atualizado_em"])
            item.compra = compra
            item.situacao = ImportacaoFaturaItem.CONCILIADA if repetida else ImportacaoFaturaItem.CRIADA
            item.save(update_fields=["acao", "cartao", "compra", "situacao"])
        fatura.refresh_from_db()
        if dinheiro(fatura.valor_pago) > 0:
            fatura.situacao = FaturaCartao.PARCIAL if _saldo(fatura) > 0 else FaturaCartao.PAGA
            fatura.save(update_fields=["situacao", "atualizado_em"])
        importacao.situacao = ImportacaoFatura.CONFIRMADA
        importacao.confirmado_em = timezone.now()
        # Mantém os totais da conferência. Recalcular depois de gravar somaria de novo as compras novas.
        importacao.save(update_fields=["situacao", "confirmado_em"])
        AuditoriaFatura.objects.create(
            fatura=fatura, fatura_rotulo=f"{fatura.cartao.nome} · {fatura.competencia.month:02d}/{fatura.competencia.year}",
            acao="importada", antes=antes, depois=_foto(fatura), usuario_id=usuario_id,
        )
    return apresentar(importacao)


def desfazer(importacao: ImportacaoFatura, dados: dict, usuario_id: int | None) -> dict:
    if importacao.situacao != ImportacaoFatura.CONFIRMADA:
        raise ImportacaoProtegida({"detail": "Só é possível desfazer uma importação confirmada."})
    fatura = importacao.fatura
    _bloquear_pagamento(fatura)
    with _atomico():
        for item in importacao.itens.select_related("compra"):
            if item.situacao != ImportacaoFaturaItem.CRIADA or item.compra_id is None:
                continue
            compra = item.compra
            if compra.origem != CompraCartao.IMPORTACAO:
                continue
            lancamentos = []
            for parcela in compra.parcelas.select_related("lancamento"):
                lancamento = parcela.lancamento
                if lancamento and (lancamento.status == Lancamento.REALIZADO or dinheiro(lancamento.valor_pago) > 0):
                    raise ImportacaoProtegida({"detail": "Há compra importada com vínculo financeiro. O desfazer foi interrompido."})
                if lancamento:
                    lancamentos.append(lancamento)
            item.compra = None
            item.save(update_fields=["compra"])
            compra.parcelas.all().delete()
            for lancamento in lancamentos:
                lancamento.delete()
            compra.delete()
        importacao.situacao = ImportacaoFatura.DESFEITA
        importacao.desfeito_em = timezone.now()
        importacao.save(update_fields=["situacao", "desfeito_em"])
        if fatura:
            AuditoriaFatura.objects.create(
                fatura=fatura, fatura_rotulo=f"{fatura.cartao.nome} · {fatura.competencia.month:02d}/{fatura.competencia.year}",
                acao="importacao_desfeita", antes={}, depois={"importacao_id": importacao.id}, usuario_id=usuario_id,
            )
    return apresentar(importacao)


def listar() -> dict:
    return {
        "importacoes": [
            {
                "id": item.id,
                "nome_arquivo": item.nome_arquivo,
                "formato": item.formato,
                "situacao": item.situacao,
                "competencia": f"{item.competencia.month:02d}/{item.competencia.year}",
                "cartao": item.cartao.nome,
                "final": item.cartao.final,
                "usuario": _usuario(item.usuario_id),
                "criado_em": item.criado_em.isoformat() if item.criado_em else "",
                "confirmado_em": item.confirmado_em.isoformat() if item.confirmado_em else "",
                "desfeito_em": item.desfeito_em.isoformat() if item.desfeito_em else "",
                "contagens": _contagens(item),
                "arquivo_disponivel": bool(item.arquivo_url or item.conteudo),
            }
            for item in ImportacaoFatura.objects.select_related("cartao").prefetch_related("itens")[:50]
        ]
    }


def excluir_arquivo(importacao: ImportacaoFatura) -> dict:
    excluir_midia(importacao.arquivo_url)
    importacao.conteudo = b""
    importacao.arquivo_url = ""
    importacao.tamanho = 0
    importacao.detalhe = "Arquivo original excluído. O histórico da importação permanece."
    importacao.save(update_fields=["conteudo", "arquivo_url", "tamanho", "detalhe"])
    return apresentar(importacao)
