"""Localização do relógio e áreas seguras (casa, escola).

- Só grava posição de quem tem a localização autorizada no painel.
- Fora de TODAS as áreas ativas avisa uma vez; ao voltar para alguma, avisa de novo.
- Posição imprecisa (erro maior que metade do raio) não decide nada.
"""
import logging
import math
import re
from datetime import timedelta

import requests
from django.core.cache import cache
from django.utils import timezone

from .dispositivo_service import ErroPareamento, _data, _numero, _texto
from .models import AreaSegura, Localizacao, PessoaMonitorada

logger = logging.getLogger(__name__)

DIAS_LOCALIZACAO = 30
# Posição mais velha que isso não serve para dizer onde a pessoa está agora.
POSICAO_VALIDA = timedelta(minutes=40)
RAIOS = (50, 100, 150, 200, 300, 500, 1000, 2000, 5000)
RAIO_PADRAO = 100
RAIO_MINIMO, RAIO_MAXIMO = 50, 20000
# Abaixo disto a tela avisa sobre precisão (a precisão do GPS varia: mediana ~20 m, às vezes 100 m).
RAIO_AVISO_PRECISAO = 150
MAX_AREAS = 10
TERMO_AUTORIZACAO = (
    "Declaro que sou o responsável legal pela pessoa monitorada ou que ela autorizou o envio da localização do relógio."
)


def distancia_m(lat1, lon1, lat2, lon2) -> float:
    """Haversine em metros."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _coordenadas(lat, lon):
    lat, lon = _numero(lat), _numero(lon)
    if lat is None or lon is None or not -90 <= lat <= 90 or not -180 <= lon <= 180 or (lat == 0 and lon == 0):
        return None
    return lat, lon


def link_mapa(lat, lon) -> str:
    """Link que o contato abre no Google Maps (app ou site) na posição do relógio."""
    return f"https://www.google.com/maps/search/?api=1&query={lat:.6f},{lon:.6f}"


def distancia_texto(metros: float) -> str:
    if metros < 1000:
        return f"{int(round(metros, -1))} m"
    return f"{metros / 1000:.1f}".replace(".0", "").replace(".", ",") + " km"


# --- Recebimento (relógio) ---------------------------------------------------------------

def receber(dispositivo, itens) -> int:
    """Grava as posições enviadas pelo relógio. Ignora tudo se a localização não está autorizada."""
    pessoa = dispositivo.pessoa
    if not pessoa.localizacao_ativa or not isinstance(itens, list):
        return 0
    agora = timezone.now()
    novas = []
    for item in itens[:200]:
        if not isinstance(item, dict):
            continue
        coord = _coordenadas(item.get("latitude"), item.get("longitude"))
        momento = _data(item.get("em"))
        if coord is None or momento is None or momento > agora + timedelta(minutes=10) or agora - momento > timedelta(days=2):
            continue
        precisao = _numero(item.get("precisao_m"))
        momento = min(momento, agora)
        # Mesma posição já gravada (mesmo aparelho e horário original): não duplica.
        # Posição nova, com outro horário, continua entrando.
        if Localizacao.objects.filter(pessoa=pessoa, dispositivo=dispositivo, momento=momento).exists():
            continue
        if any(p.momento == momento for p in novas):
            continue
        novas.append(Localizacao(
            pessoa=pessoa,
            dispositivo=dispositivo,
            latitude=coord[0],
            longitude=coord[1],
            precisao_m=precisao if precisao is not None and 0 <= precisao <= 100000 else None,
            momento=momento,
            loja_id=dispositivo.loja_id,
        ))
    if novas:
        Localizacao.objects.bulk_create(novas)
    return len(novas)


def ultima(pessoa):
    return Localizacao.objects.filter(pessoa=pessoa).order_by("-momento").first()


# Posição até isso antes/depois do evento conta como "da ocorrência"; mais velha vira "última conhecida".
POSICAO_DO_EVENTO = timedelta(minutes=5)


def endereco_em_cache(lat: float, lon: float) -> str:
    """Endereço já consultado para o ponto (sem ir à internet). Vazio se ainda não houver."""
    return cache.get(f"lwk_saude:rev:{lat:.4f},{lon:.4f}") or ""


def dados_posicao(pos: Localizacao, referencia, buscar_endereco: bool = False) -> dict:
    """Campos de localização para a mensagem: mapa, endereço, horário, precisão, aparelho e se é antiga.
    buscar_endereco=False: não espera a consulta do endereço (alerta de queda não pode atrasar)."""
    endereco = endereco_da_posicao(pos.latitude, pos.longitude) if buscar_endereco else endereco_em_cache(pos.latitude, pos.longitude)
    aparelho = ""
    if pos.dispositivo_id:
        d = pos.dispositivo
        aparelho = (d.relogio_nome or d.nome or d.modelo or "").strip() if d.tipo == "relogio" else (d.nome or d.modelo or "").strip()
    return {
        "mapa": link_mapa(pos.latitude, pos.longitude),
        "endereco": endereco,
        "posicao_em": pos.momento,
        "precisao_m": pos.precisao_m,
        "aparelho_local": aparelho,
        # Antiga = capturada bem ANTES do evento; depois = capturada bem DEPOIS (a pessoa pode ter se deslocado).
        "posicao_antiga": (referencia - pos.momento).total_seconds() > POSICAO_DO_EVENTO.total_seconds(),
        "posicao_depois": (pos.momento - referencia).total_seconds() > POSICAO_DO_EVENTO.total_seconds(),
    }


def extra_ultima_posicao(pessoa) -> dict:
    """Última posição para a mensagem de teste: mapa, endereço e precisão. Vazio se não houver."""
    if not getattr(pessoa, "pk", None) or not getattr(pessoa, "localizacao_ativa", False):
        return {}
    pos = ultima(pessoa)
    if pos is None:
        return {}
    return dados_posicao(pos, timezone.now(), buscar_endereco=True)


def ultima_posicao_texto(pessoa) -> str:
    """Para o alerta de queda: onde estava (se autorizado e recente)."""
    if not pessoa.localizacao_ativa:
        return ""
    pos = ultima(pessoa)
    if pos is None or timezone.now() - pos.momento > POSICAO_VALIDA:
        return ""
    return "|" + link_mapa(pos.latitude, pos.longitude) + "|" + endereco_da_posicao(pos.latitude, pos.longitude)


# --- Painel ----------------------------------------------------------------------------

def area_dict(a: AreaSegura) -> dict:
    return {
        "id": a.id,
        "nome": a.nome,
        "endereco": a.endereco,
        "latitude": a.latitude,
        "longitude": a.longitude,
        "raio_m": a.raio_m,
        "ativo": a.ativo,
        "avisar_saida": a.avisar_saida,
        "avisar_retorno": a.avisar_retorno,
        "saida_individual": a.saida_individual,
        "dias": a.dias or [],
        "hora_inicio": a.hora_inicio.strftime("%H:%M") if a.hora_inicio else "",
        "hora_fim": a.hora_fim.strftime("%H:%M") if a.hora_fim else "",
        "reforco": a.reforco,
        "vigente": _vigente(a),
    }


def _vigente(a) -> bool:
    from .area_service import vigente

    return vigente(a)


def _sem_acento(texto: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower().strip()


_TIPOS_LOGRADOURO = re.compile(r"^(rua|r\.|avenida|av\.?|travessa|tv\.?|alameda|al\.?|rodovia|rod\.?|praca|estrada|est\.?|largo|viela)\s+")


def _faixa_serve(complemento: str, numero: int | None) -> bool | None:
    """O CEP vale para este número? Lê "até 999/1000", "de 1001/1002 ao fim", "de 1 a 99", "lado par/ímpar".
    None = faixa que não sei ler."""
    texto = _sem_acento(complemento)
    if not texto:
        return True
    if numero is None:
        return None
    if "lado impar" in texto and numero % 2 == 0:
        return False
    if "lado par" in texto and numero % 2 == 1:
        return False
    numeros = lambda trecho: [int(n) for n in re.findall(r"\d+", trecho)]  # noqa: E731
    m = re.search(r"de\s+([\d/]+)\s+a\s+([\d/]+)", texto)
    if m:
        return min(numeros(m.group(1))) <= numero <= max(numeros(m.group(2)))
    m = re.search(r"de\s+([\d/]+)\s+ao fim", texto)
    if m:
        return numero >= min(numeros(m.group(1)))
    m = re.search(r"ate\s+([\d/]+)", texto)
    if m:
        return numero <= max(numeros(m.group(1)))
    if "lado" in texto:
        return True
    return None


def cep_dos_correios(uf: str, cidade: str, rua: str, numero: str) -> str:
    """CEP pela base dos Correios (ViaCEP): o do OpenStreetMap é aproximado e erra em rua com mais de um CEP.
    Vazio quando não dá para decidir com segurança."""
    from urllib.parse import quote

    if len(uf) != 2 or len(cidade) < 3 or len(rua) < 3:
        return ""
    nome = _TIPOS_LOGRADOURO.sub("", _sem_acento(rua))
    if len(nome) < 3:
        return ""
    chave = f"lwk_saude:viacep:{uf}:{_sem_acento(cidade)}:{nome}"
    lista = cache.get(chave)
    if lista is None:
        try:
            resposta = requests.get(f"https://viacep.com.br/ws/{quote(uf)}/{quote(cidade)}/{quote(nome)}/json/", timeout=5)
            resposta.raise_for_status()
            lista = resposta.json() if isinstance(resposta.json(), list) else []
        except Exception as exc:
            logger.warning("LWK Saúde: ViaCEP falhou: %s", exc)
            return ""
        cache.set(chave, lista, 30 * 86400)
    # Só a mesma rua (a busca do ViaCEP traz também nomes parecidos).
    mesma_rua = [i for i in lista if isinstance(i, dict) and _TIPOS_LOGRADOURO.sub("", _sem_acento(i.get("logradouro", ""))) == nome]
    num = int(re.match(r"\d+", numero).group()) if re.match(r"\d+", numero or "") else None
    servem = [i for i in mesma_rua if _faixa_serve(i.get("complemento", ""), num) is True]
    ceps = {i.get("cep") for i in servem if i.get("cep")}
    return ceps.pop() if len(ceps) == 1 else ""


def _endereco_curto(dados: dict) -> str:
    """"Rua X, 640 · Bairro · Cidade - UF · CEP" a partir do endereço detalhado do OpenStreetMap."""
    a = dados.get("address") if isinstance(dados.get("address"), dict) else {}
    uf_bruta = (a.get("ISO3166-2-lvl4") or "").replace("BR-", "")
    cidade_bruta = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or ""
    rua_bruta = a.get("road") or ""
    if rua_bruta and cidade_bruta and uf_bruta:
        a = {**a, "postcode": cep_dos_correios(uf_bruta, cidade_bruta, rua_bruta, a.get("house_number") or "")}
    else:
        a = {**a, "postcode": ""}
    rua = a.get("road") or a.get("pedestrian") or a.get("footway") or ""
    if rua and a.get("house_number"):
        rua = f"{rua}, {a['house_number']}"
    bairro = a.get("suburb") or a.get("neighbourhood") or a.get("quarter") or ""
    cidade = a.get("city") or a.get("town") or a.get("village") or a.get("municipality") or ""
    uf = (a.get("ISO3166-2-lvl4") or "").replace("BR-", "")
    if cidade and uf:
        cidade = f"{cidade} - {uf}"
    partes = [x for x in (rua, bairro, cidade) if x]
    if partes:
        texto = " · ".join(partes)
        return f"{texto} · CEP {a['postcode']}" if a.get("postcode") else texto
    return _texto(dados.get("display_name"), 300)


def endereco_da_posicao(lat: float, lon: float) -> str:
    """Endereço aproximado de uma coordenada (OpenStreetMap). Guardado 7 dias por ponto (~11 m)."""
    chave = f"lwk_saude:rev:{lat:.4f},{lon:.4f}"
    guardado = cache.get(chave)
    if guardado is not None:
        return guardado
    try:
        resposta = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "format": "jsonv2", "addressdetails": 1, "zoom": 18},
            headers={"User-Agent": "LWK-Saude/1.0 (suporte@lwksistemas.com.br)", "Accept-Language": "pt-BR"},
            timeout=5,
        )
        resposta.raise_for_status()
        dados = resposta.json()
    except Exception as exc:
        logger.warning("LWK Saúde: endereço da posição falhou: %s", exc)
        return ""
    texto = _endereco_curto(dados) if isinstance(dados, dict) else ""
    if texto:
        cache.set(chave, texto, 7 * 86400)
    return texto


def posicao_dict(p: Localizacao | None, areas=None, com_endereco: bool = False) -> dict | None:
    if p is None:
        return None
    saida = {
        "latitude": p.latitude,
        "longitude": p.longitude,
        "precisao_m": p.precisao_m,
        "em": p.momento.isoformat(),
        "mapa": link_mapa(p.latitude, p.longitude),
        "endereco": endereco_da_posicao(p.latitude, p.longitude) if com_endereco else "",
    }
    if areas:
        mais_perto = min(areas, key=lambda a: distancia_m(p.latitude, p.longitude, a.latitude, a.longitude))
        dist = distancia_m(p.latitude, p.longitude, mais_perto.latitude, mais_perto.longitude)
        saida["area_mais_proxima"] = {"nome": mais_perto.nome, "distancia_m": round(dist), "dentro": dist <= mais_perto.raio_m}
    return saida


def situacao(pessoa: PessoaMonitorada) -> dict:
    areas = list(AreaSegura.objects.filter(pessoa=pessoa))
    ativas = [a for a in areas if a.ativo]
    pos = ultima(pessoa)
    relogio = pessoa.dispositivos.filter(tipo="relogio", revogado_em__isnull=True).order_by("-pareado_em").first()
    return {
        "ativa": pessoa.localizacao_ativa,
        "autorizada_em": pessoa.localizacao_autorizada_em.isoformat() if pessoa.localizacao_autorizada_em else None,
        "autorizada_por": pessoa.localizacao_autorizada_por,
        "termo": TERMO_AUTORIZACAO,
        "fora_da_area_desde": pessoa.fora_da_area_desde.isoformat() if pessoa.fora_da_area_desde else None,
        "ultima": posicao_dict(pos, ativas, com_endereco=True),
        "areas": [area_dict(a) for a in areas],
        "raios": list(RAIOS),
        "tem_relogio_direto": relogio is not None,
        # None: o relógio ainda não informou (app antigo ou ainda não enviou depois de ligar).
        "relogio_permite": relogio.localizacao_permitida if relogio else None,
        "relogio_ultimo_envio": relogio.ultimo_contato_em.isoformat() if relogio and relogio.ultimo_contato_em else None,
        "dias_guardados": DIAS_LOCALIZACAO,
        **_monitoramento_dict(pessoa, relogio, pos),
    }


def _monitoramento_dict(pessoa, relogio, pos) -> dict:
    from .area_service import (
        MODOS, REFORCO_DURACOES, REFORCO_INTERVALOS, estado_localizacao, estatisticas_24h, reforco_ativo, situacao_config,
    )
    from .estado_relogio import energia_dispositivo

    ativo = reforco_ativo(pessoa)
    return {
        "raio_padrao": RAIO_PADRAO,
        "raio_minimo": RAIO_MINIMO,
        "raio_maximo": RAIO_MAXIMO,
        "raio_aviso_precisao": RAIO_AVISO_PRECISAO,
        "estado_localizacao": estado_localizacao(pessoa, relogio, pos),
        "monitoramento": {
            "modo": pessoa.localizacao_modo or "economico",
            "modos": [{
                "chave": k, "nome": v["nome"], "intervalo_s": v["intervalo_s"], "aviso_min": v["aviso_min"],
                "aviso_efetivo_min": v["aviso_min"] + v["intervalo_s"] // 60,
            } for k, v in MODOS.items()],
            "aviso_sem_localizacao": pessoa.aviso_sem_localizacao,
            "reforco_ligado": pessoa.reforco_ligado,
            "reforco_intervalo_s": pessoa.reforco_intervalo_s,
            "reforco_duracao_min": pessoa.reforco_duracao_min,
            "reforco_intervalos": list(REFORCO_INTERVALOS),
            "reforco_duracoes": list(REFORCO_DURACOES),
            "config": situacao_config(pessoa, relogio),
            "estatisticas_24h": estatisticas_24h(pessoa),
        },
        "reforco": {
            "ativo": ativo,
            "desde": pessoa.reforco_desde.isoformat() if ativo and pessoa.reforco_desde else None,
            "ate": pessoa.reforco_ate.isoformat() if ativo and pessoa.reforco_ate else None,
            "motivo": pessoa.reforco_motivo if ativo else "",
            "bateria": relogio.bateria_relogio if relogio else None,
            "economia": energia_dispositivo(relogio.id).get("economia") if relogio else None,
        },
    }


def salvar_monitoramento(pessoa, dados) -> str | None:
    """Configurações de monitoramento da localização (painel). Não altera nada sem estar no pedido."""
    from .area_service import MODOS, REFORCO_DURACOES, REFORCO_INTERVALOS

    if not isinstance(dados, dict):
        return "Dados inválidos."
    campos = []
    if "modo" in dados:
        if dados["modo"] not in MODOS:
            return "Frequência de localização inválida."
        pessoa.localizacao_modo = dados["modo"]
        campos.append("localizacao_modo")
    for chave, campo in (("aviso_sem_localizacao", "aviso_sem_localizacao"), ("reforco_ligado", "reforco_ligado")):
        if chave in dados:
            setattr(pessoa, campo, dados[chave] is True)
            campos.append(campo)
    if "reforco_intervalo_s" in dados:
        if dados["reforco_intervalo_s"] not in REFORCO_INTERVALOS:
            return "Intervalo do acompanhamento reforçado inválido."
        pessoa.reforco_intervalo_s = dados["reforco_intervalo_s"]
        campos.append("reforco_intervalo_s")
    if "reforco_duracao_min" in dados:
        if dados["reforco_duracao_min"] not in REFORCO_DURACOES:
            return "Duração do acompanhamento reforçado inválida."
        pessoa.reforco_duracao_min = dados["reforco_duracao_min"]
        campos.append("reforco_duracao_min")
    if campos:
        pessoa.save(update_fields=campos)
    return None


def autorizar(pessoa: PessoaMonitorada, ativa, aceite, usuario) -> str | None:
    if ativa is True:
        if aceite is not True:
            return "Confirme a autorização para ligar a localização."
        pessoa.localizacao_ativa = True
        pessoa.localizacao_autorizada_em = timezone.now()
        nome = (getattr(usuario, "get_full_name", lambda: "")() or getattr(usuario, "email", "") or getattr(usuario, "username", ""))
        pessoa.localizacao_autorizada_por = str(nome)[:150]
    elif ativa is False:
        pessoa.localizacao_ativa = False
        pessoa.fora_da_area_desde = None
        # Sem localização não há estado de área nem acompanhamento.
        pessoa.area_estado, pessoa.area_estado_em, pessoa.area_atual = "", None, None
        pessoa.reforco_ate = None
        pessoa.sem_localizacao_avisado_em = None
        AreaSegura.objects.filter(pessoa=pessoa).update(dentro_desde=None)
        # Desligou: apaga o histórico de posições (o responsável retirou a autorização).
        Localizacao.objects.filter(pessoa=pessoa).delete()
    else:
        return "Informe se a localização fica ligada ou desligada."
    pessoa.save(update_fields=[
        "localizacao_ativa", "localizacao_autorizada_em", "localizacao_autorizada_por", "fora_da_area_desde",
        "area_estado", "area_estado_em", "area_atual", "reforco_ate", "sem_localizacao_avisado_em",
    ])
    return None


def salvar_area(pessoa, dados, area: AreaSegura | None = None) -> tuple[AreaSegura | None, str | None]:
    if not isinstance(dados, dict):
        return None, "Dados inválidos."
    area = area or AreaSegura(pessoa=pessoa, loja_id=pessoa.loja_id)
    if area.pk is None and AreaSegura.objects.filter(pessoa=pessoa).count() >= MAX_AREAS:
        return None, f"Cada pessoa pode ter até {MAX_AREAS} áreas."
    nome = _texto(dados.get("nome", area.nome), 60)
    if not nome:
        return None, "Dê um nome para a área (ex.: Casa, Escola)."
    coord = _coordenadas(dados.get("latitude", area.latitude if area.pk else None), dados.get("longitude", area.longitude if area.pk else None))
    if coord is None:
        return None, "Escolha o endereço na busca ou use a localização atual."
    raio = _numero(dados.get("raio_m", area.raio_m if area.pk else RAIO_PADRAO))
    if raio is None or not RAIO_MINIMO <= raio <= RAIO_MAXIMO:
        return None, "O raio deve ficar entre 50 m e 20 km."
    dias = dados.get("dias", area.dias)
    if dias is not None and (not isinstance(dias, list) or any(not isinstance(d, int) or not 0 <= d <= 6 for d in dias)):
        return None, "Dias da semana inválidos."
    horas = []
    for campo in ("hora_inicio", "hora_fim"):
        bruto = dados.get(campo, getattr(area, campo).strftime("%H:%M") if getattr(area, campo) else None)
        if bruto in (None, ""):
            horas.append(None)
            continue
        try:
            from datetime import time as _time

            h, m = str(bruto).split(":")[:2]
            horas.append(_time(int(h), int(m)))
        except (ValueError, TypeError):
            return None, "Horário inválido (use HH:MM)."
    if (horas[0] is None) != (horas[1] is None) or (horas[0] is not None and horas[0] == horas[1]):
        return None, "Informe horário inicial e final diferentes, ou deixe os dois vazios (24 horas)."
    # Mudou o que define a área (centro, raio, horário, pausa): o estado ligado a ela zera SEM aviso de saída.
    antes = (area.latitude, area.longitude, area.raio_m, area.ativo, area.dias, area.hora_inicio, area.hora_fim) if area.pk else None
    area.nome = nome
    area.endereco = _texto(dados.get("endereco", area.endereco), 300)
    area.latitude, area.longitude = coord
    area.raio_m = int(raio)
    area.dias = sorted(set(dias)) if dias else None
    area.hora_inicio, area.hora_fim = horas
    if "ativo" in dados:
        area.ativo = dados.get("ativo") is True
    for campo in ("avisar_saida", "avisar_retorno", "saida_individual", "reforco"):
        if campo in dados:
            setattr(area, campo, dados.get(campo) is True)
    area.save()
    depois = (area.latitude, area.longitude, area.raio_m, area.ativo, area.dias, area.hora_inicio, area.hora_fim)
    if antes is not None and antes != depois:
        from .area_service import area_alterada

        area_alterada(area)
    return area, None


def buscar_endereco(texto: str) -> list[dict]:
    """Endereço -> coordenadas (OpenStreetMap Nominatim). Resultado guardado 1 dia no cache."""
    texto = _texto(texto, 200)
    if len(texto) < 5:
        raise ErroPareamento("Digite o endereço com rua, número e cidade.")
    chave = "lwk_saude:geo2:" + texto.lower()
    guardado = cache.get(chave)
    if guardado is not None:
        return guardado
    try:
        resposta = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params={"q": texto, "format": "jsonv2", "limit": 5, "countrycodes": "br", "addressdetails": 0},
            headers={"User-Agent": "LWK-Saude/1.0 (suporte@lwksistemas.com.br)", "Accept-Language": "pt-BR"},
            timeout=8,
        )
        resposta.raise_for_status()
        itens = resposta.json()
    except Exception as exc:
        logger.warning("LWK Saúde: busca de endereço falhou: %s", exc)
        raise ErroPareamento("A busca de endereço não respondeu. Tente de novo ou use a localização atual.") from exc
    saida = []
    def numero(v):
        # O Nominatim manda as coordenadas como texto ("-23.5648865").
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    for item in itens if isinstance(itens, list) else []:
        if not isinstance(item, dict):
            continue
        coord = _coordenadas(numero(item.get("lat")), numero(item.get("lon")))
        if coord:
            saida.append({"endereco": _texto(item.get("display_name"), 300), "latitude": coord[0], "longitude": coord[1]})
    if saida:
        cache.set(chave, saida, 86400)
    return saida


# --- Verificação (worker) ----------------------------------------------------------------

def verificar_areas(pessoa: PessoaMonitorada, agora) -> list:
    """Candidatos de saída/retorno (area_service.verificar). Mantido como ponto de entrada."""
    from .area_service import encerrar_reforco_se_voltou, verificar

    candidatos = verificar(pessoa, agora)
    encerrar_reforco_se_voltou(pessoa)
    return candidatos


def limpar_antigas(agora) -> int:
    apagadas, _ = Localizacao.objects.filter(momento__lt=agora - timedelta(days=DIAS_LOCALIZACAO)).delete()
    return apagadas
