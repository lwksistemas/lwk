"""Ficha do equipamento. Não reescreve saldo, custo nem finalidade dos produtos."""

from datetime import date
from decimal import Decimal

from .models import Despesa, EquipamentoClinica, Fornecedor, ProdutoEstoque, UsoEquipamento

OPERACOES = ("mercadoria", "equipamento", "remessa")
PROPRIEDADES = ("proprio", "alugado", "comodato", "emprestado")
TERCEIROS = ("alugado", "comodato", "emprestado")
SITUACOES_PROPRIO = ("disponivel", "em_uso", "manutencao", "indisponivel", "baixado")
SITUACOES_TERCEIRO = ("disponivel", "em_uso", "manutencao", "indisponivel", "a_devolver", "devolvido")
SITUACOES_ATENDIMENTO = ("disponivel", "em_uso")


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
    if isinstance(valor, Decimal):
        return valor
    texto = "".join(str(valor or "0").replace("R$", "").split())
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return Decimal(texto or "0")
    except Exception as exc:
        raise ValueError("Informe um valor válido.") from exc


def chave_locacao(equipamento_id: int, competencia: str) -> str:
    return f"LOC{int(equipamento_id):010d}{str(competencia or '').replace('-', '')}"[:44]


def chave_fechamento_locacao(fechamento_id: int) -> str:
    return f"LOCF{int(fechamento_id):010d}"[:44]


def despesa_vinculada_locacao(chave: str) -> bool:
    texto = (chave or "").strip()
    return texto.startswith("LOC")


def validar_alteracao_despesa_locacao(despesa, dados: dict) -> None:
    """O valor e o vínculo da conta nascem da locação. O pagamento muda o status, não o contrato."""
    if not despesa_vinculada_locacao(getattr(despesa, "chave_nfe", "")):
        return
    if "chave_nfe" in dados and (dados.get("chave_nfe") or "") != despesa.chave_nfe:
        raise ValueError("A chave que vincula esta despesa à locação não pode ser alterada.")
    if "valor" in dados and _decimal(dados.get("valor")) != despesa.valor:
        raise ValueError("O valor desta conta acompanha a locação. Use a correção da locação para alterá-lo.")
    if "categoria" in dados:
        informado = dados.get("categoria")
        if informado in (None, ""):
            informado_id = None
        else:
            try:
                informado_id = int(informado)
            except (TypeError, ValueError):
                informado_id = informado
        if informado_id != despesa.categoria_id:
            raise ValueError("A categoria desta conta acompanha a locação.")


def rotulo_pagamento(status: str) -> str:
    return ROTULOS_PAGAMENTO.get(status or "", status or "—")


MODALIDADES_DISPARO = ("por_disparo", "disparo_isencao", "fixo_disparo")
NOME_CATEGORIA_LOCACAO = "Locação de equipamentos"
ROTULOS_PAGAMENTO = {
    "PENDING": "Pagamento pendente",
    "PAID": "Pago",
    "PARTIAL": "Pagamento parcial",
    "CANCELLED": "Cancelado",
    "DRAFT": "Rascunho",
}
# A raiz "equipamentos" é recusada pelo servidor de mídia. A foto fica dentro de fotos/.
PASTA_FOTO_EQUIPAMENTO = "fotos/equipamentos"
PASTA_FOTO_VISOR = "fotos/visores"
PASTA_FOTO_DEVOLUCAO = "fotos/devolucoes"
CONDICOES_DEVOLUCAO = {
    "boas": "Boas condições",
    "avaria_leve": "Avaria leve",
    "avaria_relevante": "Avaria relevante",
    "incompleto": "Incompleto",
}
_EXTENSOES_FOTO = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def _texto_foto(equipamento: EquipamentoClinica) -> str:
    valor = getattr(equipamento, "foto", "") or ""
    if hasattr(valor, "name"):
        return (valor.name or "").strip()
    return str(valor).strip()


def url_foto_equipamento(equipamento: EquipamentoClinica, loja) -> str:
    """Devolve a URL pública. Foto antiga no disco da API sobe uma vez para a mídia."""
    from pathlib import Path

    from django.conf import settings

    valor = _texto_foto(equipamento)
    if valor.startswith("https://") or valor.startswith("http://"):
        return valor
    if not valor or loja is None:
        return ""
    raiz = Path(settings.MEDIA_ROOT).resolve()
    try:
        caminho = (raiz / valor.lstrip("/")).resolve()
    except OSError:
        return ""
    if not str(caminho).startswith(str(raiz)) or not caminho.is_file():
        return ""
    from core.media_storage import media_upload, url_midia_sem_assinatura

    url = media_upload(loja, caminho.read_bytes(), filename=caminho.name, folder=PASTA_FOTO_EQUIPAMENTO)
    url = url_midia_sem_assinatura(url) if url else ""
    if not url:
        return ""
    equipamento.foto = url
    equipamento.save(update_fields=["foto", "updated_at"])
    return url


def _nome_foto(arquivo, padrao: str) -> str:
    from pathlib import Path

    nome = (getattr(arquivo, "name", "") or padrao).rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    extensao = Path(nome).suffix.lower()
    if extensao and extensao not in _EXTENSOES_FOTO:
        raise ValueError("Envie a foto em JPG, PNG ou WEBP.")
    return nome or padrao


def gravar_foto_equipamento(equipamento: EquipamentoClinica, arquivo, loja) -> str:
    from core.media_storage import media_delete_by_url, media_upload, url_midia_sem_assinatura

    if loja is None:
        raise ValueError("Não foi possível identificar a clínica para enviar a foto.")
    conteudo = arquivo.read()
    if not conteudo:
        raise ValueError("Envie a foto do equipamento.")
    nome = _nome_foto(arquivo, "foto.jpg")
    url = media_upload(loja, conteudo, filename=nome, folder=PASTA_FOTO_EQUIPAMENTO)
    url = url_midia_sem_assinatura(url) if url else ""
    if not url:
        raise ValueError("Não foi possível enviar a foto para o servidor de mídia.")
    anterior = _texto_foto(equipamento)
    equipamento.foto = url
    equipamento.save(update_fields=["foto", "updated_at"])
    if anterior.startswith("http"):
        media_delete_by_url(anterior)
    return url


def gravar_foto_visor(fechamento, arquivo, loja) -> str:
    """A foto do visor fica só no fechamento. Não troca a foto do cadastro."""
    from core.media_storage import media_delete_by_url, media_upload, url_midia_sem_assinatura

    if loja is None:
        raise ValueError("Não foi possível identificar a clínica para enviar a foto.")
    conteudo = arquivo.read()
    if not conteudo:
        raise ValueError("Envie a foto do visor.")
    nome = _nome_foto(arquivo, "visor.jpg")
    url = media_upload(loja, conteudo, filename=nome, folder=PASTA_FOTO_VISOR)
    url = url_midia_sem_assinatura(url) if url else ""
    if not url:
        raise ValueError("Não foi possível enviar a foto do visor para o servidor de mídia.")
    anterior = (fechamento.foto_visor or "").strip()
    fechamento.foto_visor = url
    fechamento.save(update_fields=["foto_visor"])
    if anterior.startswith("http") and anterior != url:
        media_delete_by_url(anterior)
    return url


def remover_foto_visor(fechamento) -> None:
    from core.media_storage import media_delete_by_url

    anterior = (getattr(fechamento, "foto_visor", "") or "").strip()
    if hasattr(anterior, "name"):
        anterior = anterior.name or ""
    if not anterior:
        return
    fechamento.foto_visor = ""
    fechamento.save(update_fields=["foto_visor"])
    if str(anterior).startswith("http"):
        media_delete_by_url(str(anterior))


def excluir_equipamento(equipamento_id: int) -> dict:
    """Remove o cadastro e a locação. Não apaga atendimento, cliente nem lançamento já pago."""
    from django.db.models import ProtectedError, Q

    from .estoque_service import tenant_atomic
    from .models import ComprovanteEnvio, EquipamentoAnexo, FechamentoLocacao, FechamentoRevisao

    with tenant_atomic():
        equipamento = EquipamentoClinica.objects.select_for_update().filter(pk=equipamento_id).first()
        if equipamento is None:
            raise LookupError("Equipamento não encontrado.")
        fechamentos = list(FechamentoLocacao.objects.filter(locacao__equipamento=equipamento))
        filtro = Q(chave_nfe__startswith=chave_locacao(equipamento.id, ""))
        for fechamento in fechamentos:
            filtro |= Q(chave_nfe=chave_fechamento_locacao(fechamento.id))
        despesas = list(Despesa.objects.filter(filtro).exclude(chave_nfe=""))
        if any(despesa.status in ("PAID", "PARTIAL") for despesa in despesas):
            raise ValueError("Esta locação já tem pagamento no financeiro. Estorne o lançamento antes de excluir o equipamento.")
        fotos = []
        for url in [_texto_foto(equipamento), *(fechamento.foto_visor or "" for fechamento in fechamentos), *(locacao.devolucao_foto or "" for locacao in equipamento.locacoes.all())]:
            if str(url).startswith("http"):
                fotos.append(str(url))
        anexos = list(EquipamentoAnexo.objects.filter(equipamento=equipamento))
        if despesas:
            Despesa.objects.filter(pk__in=[despesa.pk for despesa in despesas]).delete()
        if fechamentos:
            FechamentoRevisao.objects.filter(fechamento__in=fechamentos).delete()
            ComprovanteEnvio.objects.filter(fechamento__in=fechamentos).delete()
            FechamentoLocacao.objects.filter(pk__in=[fechamento.pk for fechamento in fechamentos]).delete()
        for anexo in anexos:
            if anexo.arquivo:
                anexo.arquivo.delete(save=False)
        produto = equipamento.produto if equipamento.produto_id else None
        nome = equipamento.nome
        identificador = equipamento.pk
        equipamento.delete()
        if (
            produto is not None
            and produto.tipo_item == "equipamento"
            and produto.quantidade_atual == 0
            and not EquipamentoClinica.objects.filter(produto=produto).exists()
        ):
            try:
                produto.delete()
            except ProtectedError:
                pass
    return {"id": identificador, "nome": nome, "fotos": fotos}


def remover_foto_equipamento(equipamento: EquipamentoClinica) -> None:
    from core.media_storage import media_delete_by_url

    anterior = _texto_foto(equipamento)
    if not anterior:
        return
    equipamento.foto = ""
    equipamento.save(update_fields=["foto", "updated_at"])
    if anterior.startswith("http"):
        media_delete_by_url(anterior)


def situacoes_da_propriedade(propriedade: str) -> tuple[str, ...]:
    if propriedade == "proprio":
        return SITUACOES_PROPRIO
    return SITUACOES_TERCEIRO


def normalizar_situacao(propriedade: str, situacao, atual: str = "") -> str:
    """Aceita a situação da propriedade. Valor já gravado e não reenviado permanece."""
    escolha = (situacao or "disponivel").strip().lower()
    if escolha in situacoes_da_propriedade(propriedade):
        return escolha
    if atual and escolha == atual:
        return escolha
    raise ValueError("Essa situação não vale para a propriedade do equipamento.")


def disponibilidade_por_situacoes(situacoes) -> bool:
    """Sem ficha, o produto antigo continua utilizável. Com ficha, só disponível ou em uso."""
    lista = list(situacoes)
    if not lista:
        return True
    return any(item in SITUACOES_ATENDIMENTO for item in lista)


def produto_equipamento_disponivel(produto_id: int) -> bool:
    fichas = list(EquipamentoClinica.objects.filter(produto_id=produto_id))
    if not fichas:
        return True
    from .locacao_equipamento_service import aceita_atendimento

    return any(aceita_atendimento(item) for item in fichas)


def _produto_para_procedimento(nome: str, marca: str, loja_id: int, numero_nota: str) -> ProdutoEstoque:
    """Espelha a ficha no atendimento. Quantidade e custo ficam zerados para não repetir o valor."""
    return ProdutoEstoque.objects.create(
        loja_id=loja_id,
        nome=nome[:200],
        marca=(marca or "")[:100],
        tipo_item="equipamento",
        quantidade_atual=0,
        quantidade_minima=0,
        preco_custo=0,
        unidade_medida="unidade",
        uso_em_procedimentos=True,
        uso_interno=False,
        vende_ao_cliente=False,
        finalidade_revisada=True,
        numero_nota=(numero_nota or "")[:50],
    )


def salvar_equipamento(dados: dict, *, loja_id: int, equipamento_id: int | None = None) -> EquipamentoClinica:
    propriedade = (dados.get("propriedade") or "").strip().lower()
    if propriedade not in PROPRIEDADES:
        raise ValueError("Escolha se o equipamento é próprio, alugado, comodato ou emprestado.")
    nome = (dados.get("nome") or "").strip()
    if not nome:
        raise ValueError("Informe o nome do equipamento.")
    atual = ""
    if equipamento_id:
        gravado = EquipamentoClinica.objects.filter(pk=equipamento_id).only("situacao").first()
        atual = gravado.situacao if gravado else ""
    situacao = normalizar_situacao(propriedade, dados.get("situacao"), atual)
    modalidade = (dados.get("modalidade_locacao") or "").strip().lower()
    modalidade_nova = (dados.get("modalidade") or "").strip().lower()
    if propriedade != "alugado":
        modalidade = ""
    elif modalidade_nova:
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
    if produto is None:
        produto = _produto_para_procedimento(nome, dados.get("marca") or "", loja_id, dados.get("numero_nota") or "")
    fornecedor = None
    if propriedade == "proprio" and dados.get("fornecedor_id"):
        fornecedor = Fornecedor.objects.filter(pk=dados.get("fornecedor_id")).first()
        if fornecedor is None:
            raise ValueError("Fornecedor não encontrado.")
    proprietario = (dados.get("proprietario_nome") or "")[:200]
    if propriedade == "proprio" and fornecedor is not None and not proprietario:
        proprietario = (fornecedor.nome_fantasia or fornecedor.razao_social or "")[:200]
    campos = {
        "loja_id": loja_id,
        "produto": produto,
        "fornecedor": fornecedor,
        "nome": nome[:200],
        "propriedade": propriedade,
        "marca": (dados.get("marca") or "")[:100],
        "modelo": (dados.get("modelo") or "")[:100],
        "numero_serie": (dados.get("numero_serie") or "")[:80],
        "registro_anvisa": (dados.get("registro_anvisa") or "")[:40],
        "proprietario_nome": proprietario if propriedade in TERCEIROS or fornecedor is not None else "",
        "proprietario_documento": (dados.get("proprietario_documento") or "")[:20] if propriedade in TERCEIROS else "",
        "data_entrada": _data(dados.get("data_entrada")),
        "previsao_devolucao": _data(dados.get("previsao_devolucao")) if propriedade in TERCEIROS else None,
        "valor": _decimal(dados.get("valor")) if propriedade in ("proprio", "alugado") else Decimal("0"),
        "modalidade_locacao": modalidade,
        "situacao": situacao,
        "documento_tipo": (dados.get("documento_tipo") or "")[:20],
        "chave_nfe": "" if propriedade in TERCEIROS else (dados.get("chave_nfe") or "")[:44],
        "numero_nota": "" if propriedade in TERCEIROS else (dados.get("numero_nota") or "")[:20],
        "numero_remessa": "",
        "numero_contrato": "",
        "observacoes": dados.get("observacoes") or "",
        "exige_anvisa": bool(dados.get("exige_anvisa") or dados.get("registro_anvisa")),
    }
    if not campos["exige_anvisa"]:
        campos["registro_anvisa"] = ""
    serie = campos["numero_serie"].strip()
    if serie:
        conflito = EquipamentoClinica.objects.filter(numero_serie__iexact=serie, marca__iexact=campos["marca"].strip())
        if equipamento_id:
            conflito = conflito.exclude(pk=equipamento_id)
        if conflito.exists():
            raise ValueError("Já existe um equipamento desta marca com este número de série. Use a ficha existente.")
    if equipamento_id:
        equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
        if equipamento is None:
            raise LookupError("Equipamento não encontrado.")
        if propriedade in TERCEIROS:
            campos["chave_nfe"] = equipamento.chave_nfe
            campos["numero_nota"] = equipamento.numero_nota
            campos["numero_remessa"] = equipamento.numero_remessa
            campos["numero_contrato"] = equipamento.numero_contrato
        campos = _preservar_locacao_finalizada(equipamento, campos, dados)
        for campo, valor in campos.items():
            if campo == "loja_id":
                continue
            setattr(equipamento, campo, valor)
        equipamento.save()
        _depois_de_salvar(equipamento, dados)
        return equipamento
    equipamento = EquipamentoClinica.objects.create(**campos)
    _depois_de_salvar(equipamento, dados)
    return equipamento


def _preservar_locacao_finalizada(equipamento: EquipamentoClinica, campos: dict, dados: dict | None = None) -> dict:
    """Salvar a ficha depois do fechamento não reabre a locação nem apaga o período."""
    from .locacao_equipamento_service import locacao_aberta

    aberta = locacao_aberta(equipamento)
    if aberta is not None and aberta.data_inicio is not None:
        return campos
    finalizada = equipamento.locacoes.filter(situacao="finalizada").order_by("-numero", "-id").first()
    if finalizada is None:
        return campos
    if equipamento.situacao == "devolvido" and not (dados or {}).get("confirmar_nova_locacao"):
        campos["situacao"] = "devolvido"
    campos["fornecedor"] = equipamento.fornecedor
    campos["proprietario_nome"] = equipamento.proprietario_nome
    campos["proprietario_documento"] = equipamento.proprietario_documento
    if not campos.get("data_entrada"):
        campos["data_entrada"] = equipamento.data_entrada or finalizada.data_inicio
    if campos.get("previsao_devolucao") is None:
        campos["previsao_devolucao"] = equipamento.previsao_devolucao or finalizada.previsao_devolucao
    return campos


def _depois_de_salvar(equipamento: EquipamentoClinica, dados: dict) -> None:
    from .locacao_equipamento_service import locacao_aberta, salvar_vinculos, sincronizar_locacao_da_ficha

    sincronizar_locacao_da_ficha(equipamento, dados)
    aberta = locacao_aberta(equipamento)
    serie = (equipamento.numero_serie or "")[:80]
    if aberta is not None and aberta.numero_serie != serie:
        aberta.numero_serie = serie
        aberta.save(update_fields=["numero_serie", "updated_at"])
    salvar_vinculos(equipamento, dados)


def _momento_devolucao(quando, hora):
    from datetime import datetime, time

    from django.utils import timezone

    dia = _data(quando) or timezone.localdate()
    texto = str(hora or "").strip()
    if texto:
        partes = texto.split(":")
        try:
            marcado = time(int(partes[0]), int(partes[1]) if len(partes) > 1 else 0)
        except (TypeError, ValueError) as exc:
            raise ValueError("Informe um horário válido para a devolução.") from exc
    else:
        agora = timezone.localtime()
        marcado = agora.time().replace(second=0, microsecond=0)
        if not quando:
            return agora
    combinado = datetime.combine(dia, marcado)
    if timezone.is_naive(combinado):
        combinado = timezone.make_aware(combinado, timezone.get_current_timezone())
    return combinado


def gravar_foto_devolucao(arquivo, loja) -> str:
    """A foto da devolução fica na locação. Não substitui a foto do equipamento."""
    from core.media_storage import media_upload, url_midia_sem_assinatura

    if loja is None:
        raise ValueError("Não foi possível identificar a clínica para enviar a foto.")
    conteudo = arquivo.read()
    if not conteudo:
        raise ValueError("Envie a foto da devolução.")
    nome = _nome_foto(arquivo, "devolucao.jpg")
    url = media_upload(loja, conteudo, filename=nome, folder=PASTA_FOTO_DEVOLUCAO)
    url = url_midia_sem_assinatura(url) if url else ""
    if not url:
        raise ValueError("Não foi possível enviar a foto da devolução para o servidor de mídia.")
    return url


def devolver_equipamento(
    equipamento_id: int,
    *,
    quando=None,
    hora=None,
    responsavel="",
    representante="",
    observacao="",
    condicao="",
    foto=None,
) -> EquipamentoClinica:
    from django.utils import timezone

    from superadmin.models import Loja

    equipamento = EquipamentoClinica.objects.filter(pk=equipamento_id).first()
    if equipamento is None:
        raise LookupError("Equipamento não encontrado.")
    recebedor = (representante or "").strip()
    if len(recebedor) < 2:
        raise ValueError("Informe o representante que recebeu o equipamento.")
    codigo = (condicao or "").strip()
    if codigo not in CONDICOES_DEVOLUCAO:
        raise ValueError("Informe a condição do equipamento na devolução.")
    momento = _momento_devolucao(quando, hora)
    url_foto = ""
    if foto:
        url_foto = gravar_foto_devolucao(foto, Loja.objects.filter(pk=equipamento.loja_id).first())
    from .estoque_service import tenant_atomic

    with tenant_atomic():
        equipamento = EquipamentoClinica.objects.select_for_update().filter(pk=equipamento_id).first()
        if equipamento is None:
            raise LookupError("Equipamento não encontrado.")
        if equipamento.propriedade not in TERCEIROS:
            raise ValueError("Só equipamento de terceiro tem devolução.")
        locacao = equipamento.locacoes.select_for_update().order_by("-numero", "-id").first()
        if locacao is None or locacao.situacao != "finalizada":
            raise ValueError("Finalize a locação antes de registrar a devolução.")
        if equipamento.situacao == "devolvido" or locacao.situacao_devolucao == "devolvida":
            raise ValueError("Esta locação já teve a devolução registrada.")
        equipamento.situacao = "devolvido"
        equipamento.data_devolucao = timezone.localtime(momento).date()
        equipamento.save(update_fields=["situacao", "data_devolucao", "updated_at"])
        locacao.situacao_devolucao = "devolvida"
        locacao.devolucao_em = momento
        locacao.devolucao_responsavel = (responsavel or "")[:200]
        locacao.devolucao_representante = recebedor[:200]
        locacao.devolucao_observacao = observacao or ""
        locacao.devolucao_condicao = codigo
        if url_foto:
            locacao.devolucao_foto = url_foto
        locacao.save(update_fields=[
            "situacao_devolucao",
            "devolucao_em",
            "devolucao_responsavel",
            "devolucao_representante",
            "devolucao_observacao",
            "devolucao_condicao",
            "devolucao_foto",
            "updated_at",
        ])
    return equipamento


def registrar_uso_da_consulta(produto, consulta):
    """Grava o uso quando já existe ficha. Não cria ficha nem movimenta estoque."""
    produto_id = getattr(produto, "id", None)
    if not produto_id or getattr(produto, "tipo_item", "consumo") != "equipamento":
        return None
    compativeis = list(
        EquipamentoClinica.objects.filter(produto_id=produto_id, situacao__in=SITUACOES_ATENDIMENTO).order_by("id")
    )
    if consulta is not None and getattr(consulta, "appointment_id", None):
        from .models import AppointmentProcedure

        marcado = (
            AppointmentProcedure.objects.filter(
                appointment_id=consulta.appointment_id,
                equipamento__produto_id=produto_id,
            )
            .select_related("equipamento")
            .first()
        )
        if marcado is not None and marcado.equipamento_id:
            equipamento = marcado.equipamento
        elif len(compativeis) == 1:
            equipamento = compativeis[0]
        else:
            return None
    elif len(compativeis) == 1:
        equipamento = compativeis[0]
    else:
        return None
    if equipamento is None:
        return None
    from .locacao_equipamento_service import aceita_atendimento, locacao_vigente

    if not aceita_atendimento(equipamento):
        return None
    uso, _criado = UsoEquipamento.objects.get_or_create(
        equipamento=equipamento,
        consulta=consulta,
        defaults={
            "loja_id": equipamento.loja_id,
            "appointment_id": getattr(consulta, "appointment_id", None),
            "profissional_id": getattr(consulta, "professional_id", None),
            "locacao": locacao_vigente(equipamento),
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
    locacao = equipamento.locacoes.order_by("-numero", "-id").first()
    por_disparo = locacao is not None and locacao.modalidade in MODALIDADES_DISPARO
    fechamento = None
    if por_disparo:
        from .models import FechamentoLocacao

        fechamento = FechamentoLocacao.objects.filter(locacao=locacao).first()
        if locacao.situacao != "finalizada" or fechamento is None:
            raise ValueError("Finalize a locação e calcule os disparos antes de lançar o valor no financeiro.")
        valor = fechamento.valor_total
        if valor <= 0:
            raise ValueError("O fechamento ainda não tem valor para lançar.")
        chave = chave_fechamento_locacao(fechamento.id)
        descricao = f"Locação {equipamento.nome} {fechamento.numero_comprovante or locacao.numero}"[:200]
        nota = locacao.numero_nota
        fornecedor = locacao.proprietario_nome or equipamento.proprietario_nome
    else:
        if equipamento.valor <= 0 or not equipamento.modalidade_locacao:
            raise ValueError("Informe o valor e a modalidade da locação antes de lançar.")
        valor = equipamento.valor
        chave = chave_locacao(equipamento.id, competencia)
        descricao = f"Locação {equipamento.nome} {competencia}"[:200]
        nota = equipamento.numero_nota
        fornecedor = equipamento.proprietario_nome
    existente = Despesa.objects.filter(chave_nfe=chave).select_related("categoria").first()
    if existente is not None:
        _aplicar_categoria_locacao(existente)
        return {"lancado": False, "ja_existia": True, "despesa_id": existente.id}
    if equipamento.chave_nfe and Despesa.objects.filter(chave_nfe=equipamento.chave_nfe).exists():
        return {"lancado": False, "ja_existia": True, "despesa_id": Despesa.objects.filter(chave_nfe=equipamento.chave_nfe).first().id}
    despesa = Despesa.objects.create(
        loja_id=equipamento.loja_id,
        descricao=descricao,
        categoria=_categoria_locacao(equipamento.loja_id),
        valor=valor,
        status="PENDING",
        data_vencimento=_data(vencimento),
        fornecedor_nome=fornecedor,
        numero_nota=nota,
        chave_nfe=chave,
        parcela=1,
        observacoes="Conta a pagar da locação. Não confirma pagamento, conferência nem devolução.",
    )
    return {"lancado": True, "ja_existia": False, "despesa_id": despesa.id}


def _categoria_locacao(loja_id: int):
    from .models import CategoriaDespesa

    existente = (
        CategoriaDespesa.objects.filter(loja_id=loja_id, nome__iexact=NOME_CATEGORIA_LOCACAO)
        .order_by("id")
        .first()
    )
    if existente is not None:
        return existente
    return CategoriaDespesa.objects.create(loja_id=loja_id, nome=NOME_CATEGORIA_LOCACAO)


def _aplicar_categoria_locacao(despesa):
    if despesa.categoria_id or not despesa_vinculada_locacao(despesa.chave_nfe):
        return despesa
    despesa.categoria = _categoria_locacao(despesa.loja_id)
    despesa.save(update_fields=["categoria", "updated_at"])
    return despesa


def buscar_despesa_locacao(locacao):
    """A despesa da locação por disparo segue o fechamento. A de valor fixo segue a competência."""
    from django.utils import timezone

    from .models import Despesa, FechamentoLocacao

    if locacao.modalidade in MODALIDADES_DISPARO:
        fechamento = getattr(locacao, "fechamento", None)
        if fechamento is None:
            fechamento = FechamentoLocacao.objects.filter(locacao=locacao).first()
        if fechamento is None:
            return None
        return Despesa.objects.select_related("categoria").filter(chave_nfe=chave_fechamento_locacao(fechamento.id)).first()
    chave = chave_locacao(locacao.equipamento_id, timezone.localdate().strftime("%Y-%m"))
    return Despesa.objects.select_related("categoria").filter(chave_nfe=chave).first()


def despesas_da_locacao(locacao):
    from .models import Despesa, FechamentoLocacao

    if locacao.modalidade in MODALIDADES_DISPARO:
        fechamento = getattr(locacao, "fechamento", None)
        if fechamento is None:
            fechamento = FechamentoLocacao.objects.filter(locacao=locacao).first()
        if fechamento is None:
            return []
        encontrada = Despesa.objects.select_related("categoria").filter(chave_nfe=chave_fechamento_locacao(fechamento.id)).first()
        return [encontrada] if encontrada is not None else []
    chaves = [chave_locacao(locacao.equipamento_id, competencia) for competencia in _competencias_locacao(locacao)]
    if not chaves:
        return []
    return list(Despesa.objects.select_related("categoria").filter(chave_nfe__in=chaves).order_by("data_vencimento", "id"))


def _competencias_locacao(locacao) -> list[str]:
    from django.utils import timezone

    inicio = locacao.data_inicio
    fim = locacao.data_fim or locacao.data_encerramento or timezone.localdate()
    if inicio is None:
        return []
    ano, mes = inicio.year, inicio.month
    limite = (fim.year, fim.month)
    meses = []
    while (ano, mes) <= limite and len(meses) < 36:
        meses.append(f"{ano:04d}-{mes:02d}")
        mes += 1
        if mes == 13:
            mes = 1
            ano += 1
    return meses


def resumo_despesa(despesa) -> dict:
    _aplicar_categoria_locacao(despesa)
    categoria = despesa.categoria.nome if despesa.categoria_id else ""
    return {
        "id": despesa.id,
        "descricao": despesa.descricao,
        "valor": str(despesa.valor),
        "status": despesa.status,
        "status_rotulo": rotulo_pagamento(despesa.status),
        "data_vencimento": despesa.data_vencimento.isoformat() if despesa.data_vencimento else None,
        "categoria_nome": categoria,
        "numero_nota": despesa.numero_nota,
        "fornecedor_nome": despesa.fornecedor_nome,
        "chave_nfe": despesa.chave_nfe,
    }


def sincronizar_despesa_do_fechamento(fechamento) -> None:
    """A correção do fechamento acompanha a conta pendente. Conta paga ou cancelada não é reescrita."""
    from .models import Despesa

    despesa = Despesa.objects.filter(chave_nfe=chave_fechamento_locacao(fechamento.id)).first()
    if despesa is None:
        return
    if despesa.status in ("PAID", "PARTIAL", "CANCELLED"):
        raise ValueError("A despesa desta locação já foi paga ou cancelada. O fechamento não pode divergir do financeiro.")
    if despesa.valor != fechamento.valor_total:
        despesa.valor = fechamento.valor_total
        despesa.save(update_fields=["valor", "updated_at"])


def _anexar_documento_na_ficha(ficha: EquipamentoClinica, item: dict, *, operacao: str) -> None:
    """Grava o documento na ficha. Não altera saldo, custo nem o XML já guardado da nota."""
    chave = (item.get("chave") or "")[:44]
    numero = (item.get("numero_nota") or "")[:20]
    if chave:
        ficha.chave_nfe = chave
    if numero:
        ficha.numero_nota = numero
    if operacao == "remessa":
        ficha.documento_tipo = "remessa"
        if numero:
            ficha.numero_remessa = numero[:40]
    elif ficha.valor <= 0 and ficha.propriedade in ("proprio", "alugado"):
        quantidade = Decimal(str(item.get("quantidade") or "0"))
        custo = Decimal(str(item.get("preco_custo") or "0"))
        ficha.valor = quantidade * custo
    if not ficha.proprietario_nome:
        ficha.proprietario_nome = (item.get("fornecedor") or "")[:200]
    ficha.save()


def registrar_bens_da_nota(itens: list[dict], *, loja_id: int, operacao: str, propriedade: str) -> dict:
    """Cria ou vincula a ficha sem somar quantidade nem custo no estoque de consumo."""
    from .estoque_xml_import_service import nome_do_cadastro

    criados = 0
    atualizados = 0
    ignorados = 0
    for item in itens:
        acao = (item.get("acao") or "").strip()
        if acao == "ignorar":
            ignorados += 1
            continue
        nome = nome_do_cadastro(item)
        ficha_id = item.get("equipamento_id")
        if ficha_id:
            ficha = EquipamentoClinica.objects.filter(pk=ficha_id).first()
            if ficha is None:
                raise ValueError(f'O equipamento vinculado a "{nome}" não foi encontrado.')
            _anexar_documento_na_ficha(ficha, item, operacao=operacao)
            atualizados += 1
            continue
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
            fichas = list(EquipamentoClinica.objects.filter(produto_id=produto.id).order_by("id"))
            if len(fichas) == 1:
                _anexar_documento_na_ficha(fichas[0], item, operacao=operacao)
                atualizados += 1
                continue
            if len(fichas) > 1:
                raise ValueError(
                    f'"{produto.nome}" já tem mais de uma ficha. Escolha qual equipamento recebe esta nota.'
                )
        elif operacao == "equipamento" and acao == "novo":
            produto = _produto_para_procedimento(
                nome,
                "",
                loja_id,
                item.get("numero_nota") or "",
            )
        elif operacao == "remessa":
            produto = _produto_para_procedimento(nome, "", loja_id, "")
        quantidade = Decimal(str(item.get("quantidade") or "0"))
        custo = Decimal(str(item.get("preco_custo") or "0"))
        valor = Decimal("0") if operacao == "remessa" else (quantidade * custo)
        EquipamentoClinica.objects.create(
            loja_id=loja_id,
            produto=produto,
            nome=nome,
            propriedade=propriedade,
            valor=valor if propriedade in ("proprio", "alugado") else Decimal("0"),
            situacao="disponivel",
            documento_tipo="remessa" if operacao == "remessa" else "compra",
            chave_nfe=(item.get("chave") or "")[:44],
            numero_nota=(item.get("numero_nota") or "")[:20],
            numero_remessa=(item.get("numero_nota") or "")[:40] if operacao == "remessa" else "",
            proprietario_nome=(item.get("fornecedor") or "")[:200],
            data_entrada=date.today(),
        )
        criados += 1
    return {"criados": criados, "atualizados": atualizados, "ignorados": ignorados, "consumos": 0, "erros": []}
