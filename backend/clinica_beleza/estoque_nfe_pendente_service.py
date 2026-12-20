"""Fila de NF-e de fornecedor. A entrada no estoque só ocorre na confirmação."""
from __future__ import annotations

import logging
import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from core.cpf_utils import eh_cnpj, normalizar_cpf_cnpj

logger = logging.getLogger(__name__)

MSG_JA_IMPORTADA = "Esta nota já entrou no estoque."
MSG_DESTINATARIO = "O destinatário da nota não é o CNPJ desta clínica."
MSG_SEM_XML = "Esta nota ainda não tem o XML completo. Aguarde a próxima consulta à SEFAZ."
MSG_SEM_CERTIFICADO = "Cadastre o certificado A1 nas configurações da nota de serviço da clínica."
MSG_SEM_CNPJ = "A consulta automática exige o CNPJ da loja. CPF não recebe NF-e de produto pela SEFAZ."
MSG_CIENCIA_ESPERA = "Ciência registrada. O XML completo entra na próxima consulta liberada pela SEFAZ."


def so_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor or "")


def documento_da_loja(loja_id: int | None) -> str:
    from superadmin.models import Loja

    if not loja_id:
        return ""
    loja = Loja.objects.using("default").filter(id=loja_id).only("cpf_cnpj").first()
    return so_digitos(getattr(loja, "cpf_cnpj", "") or "")


def destinatario_confere(documento_loja: str, documento_nota: str) -> bool:
    loja = so_digitos(documento_loja)
    nota = so_digitos(documento_nota)
    return bool(loja and nota and loja == nota)


def numero_da_chave(chave: str) -> str:
    if len(chave) != 44:
        return ""
    return chave[25:34].lstrip("0") or "0"


def _data(valor: str):
    from clinica_beleza.estoque_xml_import_service import _parse_date

    return _parse_date((valor or "")[:10])


def _decimal(valor: str) -> Decimal | None:
    if not valor:
        return None
    try:
        return Decimal(str(valor).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None


def nota_importada(chave: str) -> bool:
    from .models import NotaEntradaNfe

    if not chave:
        return False
    return NotaEntradaNfe.objects.filter(chave=chave, status=NotaEntradaNfe.STATUS_IMPORTADA).exists()


def listar_abertas():
    from .models import NotaEntradaNfe

    notas = NotaEntradaNfe.objects.filter(
        status__in=[NotaEntradaNfe.STATUS_RESUMO, NotaEntradaNfe.STATUS_PENDENTE],
    ).order_by("-data_emissao", "-id")
    return [serializar_nota(nota) for nota in notas[:50]]


def serializar_nota(nota) -> dict:
    return {
        "id": nota.id,
        "chave": nota.chave,
        "numero": nota.numero,
        "fornecedor": nota.fornecedor_nome,
        "data_emissao": nota.data_emissao.isoformat() if nota.data_emissao else "",
        "status": nota.status,
        "status_display": nota.get_status_display(),
        "origem": nota.origem,
        "tem_xml": bool(nota.xml),
        "ultimo_erro": nota.ultimo_erro,
    }


def guardar_xml(xml_content: bytes, *, loja_id: int | None, origem: str) -> dict:
    """Grava ou atualiza a nota como pendente. Recusa destinatário diferente e nota já importada."""
    from .estoque_xml_import_service import parse_nfe_xml

    parsed = parse_nfe_xml(xml_content)
    chave = parsed.get("chave") or ""
    if len(chave) != 44:
        raise ValueError("O XML não tem a chave da NF-e.")
    if nota_importada(chave):
        raise ValueError(MSG_JA_IMPORTADA)
    doc_loja = documento_da_loja(loja_id)
    if not destinatario_confere(doc_loja, parsed.get("destinatario_documento") or ""):
        raise ValueError(MSG_DESTINATARIO)
    nota = _salvar_completo(parsed, xml_content, origem=origem, loja_id=loja_id)
    return serializar_nota(nota)


def _salvar_completo(parsed: dict, xml_content: bytes, *, origem: str, loja_id: int | None):
    from .models import NotaEntradaNfe

    chave = parsed["chave"]
    nota = NotaEntradaNfe.objects.filter(chave=chave).first()
    if nota and nota.status == NotaEntradaNfe.STATUS_IGNORADA and origem != NotaEntradaNfe.ORIGEM_ARQUIVO:
        return nota
    if nota is None:
        nota = NotaEntradaNfe(chave=chave, loja_id=loja_id)
    nota.numero = parsed.get("numero_nota") or numero_da_chave(chave)
    nota.fornecedor_nome = (parsed.get("fornecedor") or "")[:200]
    nota.fornecedor_documento = so_digitos(parsed.get("emitente_documento") or "")[:20]
    nota.destinatario_documento = so_digitos(parsed.get("destinatario_documento") or "")[:20]
    nota.data_emissao = _data(parsed.get("data_emissao") or "")
    nota.xml = xml_content.decode("utf-8", errors="replace")
    nota.status = NotaEntradaNfe.STATUS_PENDENTE
    nota.origem = origem
    nota.ultimo_erro = ""
    nota.save()
    return nota


def preview_da_nota(nota_id: int, *, loja_id: int | None) -> dict:
    from .estoque_xml_import_service import importar_produtos_xml
    from .models import NotaEntradaNfe

    nota = NotaEntradaNfe.objects.filter(pk=nota_id).first()
    if nota is None:
        raise LookupError("Nota não encontrada.")
    if nota.status == NotaEntradaNfe.STATUS_IMPORTADA:
        raise ValueError(MSG_JA_IMPORTADA)
    if not nota.xml:
        raise ValueError(MSG_SEM_XML)
    resultado = importar_produtos_xml(nota.xml.encode("utf-8"), loja_id=loja_id)
    return {"id": nota.id, "preview": True, "status": nota.status, **resultado}


def confirmar_nota(
    nota_id: int,
    produtos: list | None,
    *,
    loja_id: int | None,
    usuario: str = "",
    operacao: str = "mercadoria",
    propriedade: str = "",
    lancar_despesa: bool = False,
) -> dict:
    from .estoque_xml_import_service import importar_produtos_xml
    from .models import NotaEntradaNfe

    nota = NotaEntradaNfe.objects.filter(pk=nota_id).first()
    if nota is None:
        raise LookupError("Nota não encontrada.")
    if nota.status == NotaEntradaNfe.STATUS_IMPORTADA or nota_importada(nota.chave):
        raise ValueError(MSG_JA_IMPORTADA)
    if not nota.xml:
        raise ValueError(MSG_SEM_XML)
    importado = importar_produtos_xml(nota.xml.encode("utf-8"), loja_id=loja_id)
    preparados = importado["produtos"]
    if produtos:
        from .views_estoque_xml import _mesclar_overrides_categoria

        _mesclar_overrides_categoria(preparados, produtos, loja_id)
    return _aplicar_estoque(
        nota,
        preparados,
        loja_id,
        usuario=usuario,
        pagamento=importado.get("pagamento") or {},
        operacao=operacao,
        propriedade=propriedade,
        lancar_despesa=lancar_despesa,
    )


def confirmar_arquivo(
    xml_content: bytes,
    produtos: list,
    *,
    loja_id: int | None,
    usuario: str = "",
    operacao: str = "mercadoria",
    propriedade: str = "",
    lancar_despesa: bool = False,
) -> dict:
    """Confirma um XML enviado na mão e trava a chave para não somar o estoque de novo."""
    from .estoque_xml_import_service import parse_nfe_xml
    from .models import NotaEntradaNfe

    parsed = parse_nfe_xml(xml_content)
    chave = parsed.get("chave") or ""
    if chave and nota_importada(chave):
        raise ValueError(MSG_JA_IMPORTADA)
    nota = None
    if chave and destinatario_confere(documento_da_loja(loja_id), parsed.get("destinatario_documento") or ""):
        nota = _salvar_completo(parsed, xml_content, origem=NotaEntradaNfe.ORIGEM_ARQUIVO, loja_id=loja_id)
    elif chave:
        nota = NotaEntradaNfe.objects.filter(chave=chave).first()
    return _aplicar_estoque(
        nota,
        produtos,
        loja_id,
        chave=chave,
        usuario=usuario,
        pagamento=parsed.get("pagamento") or {},
        operacao=operacao,
        propriedade=propriedade,
        lancar_despesa=lancar_despesa,
    )


def _aplicar_estoque(
    nota,
    produtos: list,
    loja_id: int | None,
    *,
    chave: str = "",
    usuario: str = "",
    pagamento: dict | None = None,
    operacao: str = "mercadoria",
    propriedade: str = "",
    lancar_despesa: bool = False,
) -> dict:
    from .estoque_service import tenant_atomic
    from .estoque_xml_import_service import confirmar_importacao_xml, nome_do_cadastro
    from .models import NotaEntradaNfe

    if not produtos:
        raise ValueError("A nota não tem itens para lançar.")
    with tenant_atomic():
        if nota is not None:
            nota = NotaEntradaNfe.objects.select_for_update().get(pk=nota.pk)
            if nota.status == NotaEntradaNfe.STATUS_IMPORTADA:
                raise ValueError(MSG_JA_IMPORTADA)
        elif chave and nota_importada(chave):
            raise ValueError(MSG_JA_IMPORTADA)
        resultado = confirmar_importacao_xml(
            produtos,
            loja_id=loja_id,
            usuario=usuario,
            operacao=operacao,
            propriedade=propriedade,
        )
        from .estoque_equipamento_service import operacao_normalizada

        operacao_nota = operacao_normalizada(operacao)
        if nota is not None:
            nota.operacao_confirmada = operacao_nota
        lanca_financeiro = operacao_nota == "mercadoria" or (operacao_nota == "equipamento" and lancar_despesa)
        if operacao_nota == "remessa":
            resultado["financeiro"] = {"lancado": False, "situacao": "remessa"}
        elif lanca_financeiro and resultado["criados"] + resultado["atualizados"] + resultado.get("consumos", 0) > 0:
            from .estoque_nfe_pagamento import publicar_despesa_nfe

            primeiro = produtos[0] if produtos else {}
            numero = (getattr(nota, "numero", "") if nota is not None else "") or primeiro.get("numero_nota") or ""
            fornecedor = (
                primeiro.get("fornecedor")
                or (getattr(nota, "fornecedor_nome", "") if nota is not None else "")
                or ""
            )
            chave_nota = (
                (getattr(nota, "chave", "") if nota is not None else "")
                or chave
                or primeiro.get("chave")
                or ""
            )
            nomes = []
            for item in produtos:
                acao_item = (item.get("acao") or "").strip()
                if acao_item == "ignorar":
                    continue
                if acao_item == "novo":
                    nome = nome_do_cadastro(item)
                else:
                    nome = (item.get("nome") or "").strip()
                if nome and nome not in nomes:
                    nomes.append(nome)
            resultado["financeiro"] = publicar_despesa_nfe(
                loja_id,
                pagamento or {},
                numero=numero,
                fornecedor=fornecedor,
                chave=chave_nota,
                nomes=nomes,
            )
        if nota is not None:
            nota.status = NotaEntradaNfe.STATUS_IMPORTADA
            nota.importada_em = timezone.now()
            nota.ultimo_erro = ""
            nota.save(update_fields=["status", "operacao_confirmada", "importada_em", "ultimo_erro", "updated_at"])
        elif chave:
            NotaEntradaNfe.objects.create(
                loja_id=loja_id,
                chave=chave,
                numero=numero_da_chave(chave),
                status=NotaEntradaNfe.STATUS_IMPORTADA,
                operacao_confirmada=operacao_nota,
                origem=NotaEntradaNfe.ORIGEM_ARQUIVO,
                importada_em=timezone.now(),
            )
    return resultado


def ignorar_nota(nota_id: int) -> None:
    from .models import NotaEntradaNfe

    nota = NotaEntradaNfe.objects.filter(pk=nota_id).first()
    if nota is None:
        raise LookupError("Nota não encontrada.")
    if nota.status == NotaEntradaNfe.STATUS_IMPORTADA:
        raise ValueError(MSG_JA_IMPORTADA)
    nota.status = NotaEntradaNfe.STATUS_IGNORADA
    nota.save(update_fields=["status", "updated_at"])


def _credencial_loja(loja):
    from core.encryption import decrypt_value
    from nfse_integration.certificado_armazenado import ler_pfx

    from .estoque_nfe_sefaz import SefazNfeErro, pem_do_pfx
    from .models import ClinicaBelezaNFSeConfig

    cnpj = so_digitos(getattr(loja, "cpf_cnpj", "") or "")
    if not eh_cnpj(normalizar_cpf_cnpj(cnpj)):
        raise SefazNfeErro(MSG_SEM_CNPJ)
    config = ClinicaBelezaNFSeConfig.objects.first()
    pfx = ler_pfx(getattr(config, "issnet_certificado", None) if config else None)
    senha = decrypt_value(getattr(config, "issnet_senha_certificado", "") or "") if config else ""
    if not pfx or not senha:
        raise SefazNfeErro(MSG_SEM_CERTIFICADO)
    key_pem, cert_pem = pem_do_pfx(pfx, senha)
    return {
        "cnpj": cnpj,
        "uf": (getattr(loja, "uf", "") or "").upper(),
        "homologacao": bool(getattr(config, "issnet_ambiente_homologacao", False)),
        "key_pem": key_pem,
        "cert_pem": cert_pem,
    }


def _nsu_int(valor: str) -> int:
    digitos = "".join(c for c in (valor or "") if c.isdigit())
    return int(digitos or "0")


def _pode_consultar(estado) -> bool:
    """SEFAZ: com ultNSU=maxNSU (ou após 656) só consultar de novo após 1 hora."""
    if estado.consultado_em is None:
        return True
    passou_uma_hora = timezone.now() - estado.consultado_em >= timedelta(hours=1)
    if "consumo indevido" in (estado.ultimo_erro or "").lower():
        return passou_uma_hora
    if estado.ult_nsu != estado.max_nsu:
        return True
    return passou_uma_hora


def _detalhe_bloqueio(estado) -> str:
    if "consumo indevido" in (estado.ultimo_erro or "").lower():
        return _msg_aguardando(estado)
    hora = timezone.localtime((estado.consultado_em or timezone.now()) + timedelta(hours=1)).strftime("%H:%M")
    return f"Próxima consulta à SEFAZ liberada após {hora}."


def _msg_aguardando(estado) -> str:
    liberacao = (estado.consultado_em or timezone.now()) + timedelta(hours=1)
    hora = timezone.localtime(liberacao).strftime("%H:%M")
    return (
        f"A SEFAZ pediu para aguardar 1 hora (consumo indevido). "
        f"Tente de novo após {hora}. O sistema usa o último NSU gravado."
    )


def _registrar_erro_sefaz(estado, exc) -> str:
    """Grava o erro e, se a SEFAZ mandou ultNSU no 656, avança o cursor."""
    from .estoque_nfe_sefaz import SefazNfeErro

    campos = ["ultimo_erro", "consultado_em"]
    estado.consultado_em = timezone.now()
    if isinstance(exc, SefazNfeErro):
        if _nsu_int(exc.ult_nsu) > 0 and _nsu_int(exc.ult_nsu) >= _nsu_int(estado.ult_nsu):
            estado.ult_nsu = exc.ult_nsu
            campos.append("ult_nsu")
        if _nsu_int(exc.max_nsu) > 0 and _nsu_int(exc.max_nsu) >= _nsu_int(estado.max_nsu):
            estado.max_nsu = exc.max_nsu
            campos.append("max_nsu")
        if exc.consumo_indevido:
            estado.ultimo_erro = _msg_aguardando(estado)[:500]
            estado.save(update_fields=campos)
            return estado.ultimo_erro
    estado.ultimo_erro = str(exc)[:500]
    estado.save(update_fields=campos)
    return estado.ultimo_erro


def sincronizar_loja(loja) -> dict:
    """Busca notas novas e, para cada resumo, pede o XML dos produtos pela chave.

    A fila (NSU) entrega o resumo e segue em frente. O XML completo só volta
    numa consulta desta chave, depois da ciência. As duas etapas não podem
    ficar atrás de um erro da fila: senão a nota permanece "Aguardando XML".
    """
    from .estoque_nfe_sefaz import (
        SefazNfeErro,
        classificar_documento,
        consultar_distribuicao,
    )
    from .models import NfeDistribuicaoEstado

    try:
        cred = _credencial_loja(loja)
    except SefazNfeErro as exc:
        return {"ok": False, "detail": str(exc), "novas": 0}

    estado, _criado = NfeDistribuicaoEstado.objects.get_or_create(
        loja_id=loja.id,
        defaults={"ult_nsu": "000000000000000", "max_nsu": "000000000000000"},
    )
    bloqueado = not _pode_consultar(estado)
    erro = ""
    novas = 0
    if not bloqueado:
        try:
            novas += _puxar_lote(loja, cred, estado, consultar_distribuicao, classificar_documento)
        except SefazNfeErro as exc:
            erro = _registrar_erro_sefaz(estado, exc)
            bloqueado = True
    # Ciência é outro serviço. Roda mesmo com a fila em espera.
    # A consulta pela chave usa o mesmo serviço da fila: não roda dentro da hora do 656.
    falhas = _ciencias(cred, avisar_espera=bloqueado)
    if not bloqueado:
        baixadas, erro_xml = _baixar_xmls(cred, estado, falhas)
        novas += baixadas
        if erro_xml:
            return {"ok": False, "detail": erro_xml, "novas": novas}
    if bloqueado:
        return {"ok": False, "detail": erro or _detalhe_bloqueio(estado), "novas": novas}
    return {"ok": True, "detail": "Consulta concluída.", "novas": novas}


def _ciencia_recente(nota, agora) -> bool:
    if not (nota.ultimo_erro or "").startswith("Ciência registrada"):
        return False
    atualizado = getattr(nota, "updated_at", None)
    return bool(atualizado and agora - atualizado < timedelta(hours=1))


def _ciencias(cred, *, avisar_espera: bool) -> set[int]:
    from .estoque_nfe_sefaz import SefazNfeErro, enviar_ciencia
    from .models import NotaEntradaNfe

    agora = timezone.now()
    falhas: set[int] = set()
    notas = NotaEntradaNfe.objects.filter(status=NotaEntradaNfe.STATUS_RESUMO).order_by("id")[:20]
    for nota in notas:
        if _ciencia_recente(nota, agora):
            continue
        try:
            enviar_ciencia(
                cnpj=cred["cnpj"],
                chave=nota.chave,
                homologacao=cred["homologacao"],
                key_pem=cred["key_pem"],
                cert_pem=cred["cert_pem"],
            )
        except SefazNfeErro as exc:
            nota.ultimo_erro = str(exc)[:500]
            nota.save(update_fields=["ultimo_erro", "updated_at"])
            falhas.add(nota.id)
            continue
        if avisar_espera:
            nota.ultimo_erro = MSG_CIENCIA_ESPERA
            nota.save(update_fields=["ultimo_erro", "updated_at"])
    return falhas


def _aplicar_consulta_chave(nota, ret, *, cnpj_loja: str, ciencia_ok: bool = True) -> bool:
    """Grava o XML completo. Resumo, rejeição ou destinatário errado não viram nota pendente."""
    from .estoque_nfe_sefaz import (
        classificar_documento,
        mensagem_sem_xml_completo,
        xml_completo_da_distribuicao,
    )
    from .models import NotaEntradaNfe

    xml = xml_completo_da_distribuicao(ret, nota.chave)
    if not xml:
        mensagem = mensagem_sem_xml_completo(ret)[:500]
        # A consulta pela chave ainda devolve o resumo quando a ciência não saiu.
        # Nesse caso o erro da ciência permanece visível na nota.
        if ciencia_ok or not (nota.ultimo_erro or "").strip() or not mensagem.startswith("Ciência registrada"):
            nota.ultimo_erro = mensagem
            nota.save(update_fields=["ultimo_erro", "updated_at"])
        return False
    info = classificar_documento(xml)
    parsed = (info or {}).get("parsed") or {}
    if not destinatario_confere(cnpj_loja, parsed.get("destinatario_documento") or ""):
        nota.ultimo_erro = MSG_DESTINATARIO
        nota.save(update_fields=["ultimo_erro", "updated_at"])
        return False
    _salvar_completo(parsed, xml, origem=NotaEntradaNfe.ORIGEM_SEFAZ, loja_id=nota.loja_id)
    logger.info("NF-e %s passou de resumo para pendente (loja %s)", nota.numero, nota.loja_id)
    return True


def _baixar_xmls(cred, estado, falhas_ciencia: set[int] | None = None) -> tuple[int, str]:
    from .estoque_nfe_sefaz import SefazNfeErro, consultar_por_chave
    from .models import NotaEntradaNfe

    novas = 0
    falhas = falhas_ciencia or set()
    notas = list(
        NotaEntradaNfe.objects.filter(status=NotaEntradaNfe.STATUS_RESUMO).order_by("id")[:20]
    )
    for nota in notas:
        if len(nota.chave or "") != 44:
            continue
        try:
            ret = consultar_por_chave(
                cnpj=cred["cnpj"],
                uf=cred["uf"],
                chave=nota.chave,
                homologacao=cred["homologacao"],
                key_pem=cred["key_pem"],
                cert_pem=cred["cert_pem"],
            )
        except SefazNfeErro as exc:
            if exc.consumo_indevido:
                return novas, _registrar_erro_sefaz(estado, exc)
            nota.ultimo_erro = str(exc)[:500]
            nota.save(update_fields=["ultimo_erro", "updated_at"])
            continue
        if _aplicar_consulta_chave(nota, ret, cnpj_loja=cred["cnpj"], ciencia_ok=nota.id not in falhas):
            novas += 1
    return novas, ""


def _puxar_lote(loja, cred, estado, consultar, classificar) -> int:
    novas = 0
    for _ in range(3):
        ret = consultar(
            cnpj=cred["cnpj"],
            uf=cred["uf"],
            ult_nsu=estado.ult_nsu,
            homologacao=cred["homologacao"],
            key_pem=cred["key_pem"],
            cert_pem=cred["cert_pem"],
        )
        estado.ult_nsu = ret["ult_nsu"]
        estado.max_nsu = ret["max_nsu"]
        estado.consultado_em = timezone.now()
        estado.ultimo_erro = ""
        estado.save()
        for doc in ret["documentos"]:
            if _absorver_documento(doc, classificar, cred["cnpj"], loja.id):
                novas += 1
        if ret["vazio"] or estado.ult_nsu >= estado.max_nsu:
            break
    return novas


def _absorver_documento(doc: dict, classificar, cnpj_loja: str, loja_id: int) -> bool:
    from .models import NotaEntradaNfe

    try:
        info = classificar(doc["xml"])
    except Exception:
        logger.warning("Documento NSU %s ignorado", doc.get("nsu"))
        return False
    if not info:
        return False
    if info["tipo"] == "resumo":
        if so_digitos(info["emitente_documento"]) == cnpj_loja:
            return False
        return _guardar_resumo(info, doc.get("nsu") or "", loja_id)
    parsed = info["parsed"]
    if not destinatario_confere(cnpj_loja, parsed.get("destinatario_documento") or ""):
        return False
    if nota_importada(parsed["chave"]):
        return False
    antes = NotaEntradaNfe.objects.filter(chave=parsed["chave"], status=NotaEntradaNfe.STATUS_PENDENTE).exists()
    _salvar_completo(parsed, info["xml"], origem=NotaEntradaNfe.ORIGEM_SEFAZ, loja_id=loja_id)
    return not antes


def _guardar_resumo(info: dict, nsu: str, loja_id: int) -> bool:
    from .models import NotaEntradaNfe

    nota = NotaEntradaNfe.objects.filter(chave=info["chave"]).first()
    if nota is not None:
        return False
    NotaEntradaNfe.objects.create(
        loja_id=loja_id,
        chave=info["chave"],
        numero=numero_da_chave(info["chave"]),
        fornecedor_nome=(info.get("fornecedor_nome") or "")[:200],
        fornecedor_documento=so_digitos(info.get("emitente_documento") or "")[:20],
        data_emissao=_data(info.get("data_emissao") or ""),
        valor=_decimal(info.get("valor") or ""),
        status=NotaEntradaNfe.STATUS_RESUMO,
        origem=NotaEntradaNfe.ORIGEM_SEFAZ,
        nsu=nsu[:20],
    )
    return True


def sincronizar_nfe_fornecedores() -> int:
    """Job do worker: consulta a SEFAZ em cada loja da clínica."""
    from core.db_config import ensure_loja_database_config
    from tenants.middleware import set_current_loja_id, set_current_tenant_db

    from .catalogo_service import lojas_clinica_beleza_com_schema

    total = 0
    for loja in lojas_clinica_beleza_com_schema(apenas_ativas=True):
        if not ensure_loja_database_config(loja.database_name, conn_max_age=0):
            continue
        try:
            set_current_loja_id(loja.id)
            set_current_tenant_db(loja.database_name)
            resultado = sincronizar_loja(loja)
            total += int(resultado.get("novas") or 0)
            if not resultado.get("ok"):
                logger.info("NF-e entrada loja %s: %s", loja.id, resultado.get("detail"))
        except Exception:
            logger.exception("NF-e entrada loja %s", loja.id)
        finally:
            set_current_loja_id(None)
            set_current_tenant_db("default")
    return total
