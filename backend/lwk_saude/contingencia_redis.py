"""Cotas locais quando o Redis das cotas do aparelho não responde.

O arquivo compartilhado, com trava, impede que os workers multipliquem o teto.
A memória do processo só entra se o arquivo falhar. Cada reserva — comum,
frequência cardíaca, localização, bateria, queda e limites ausentes — divide
o próprio teto pelo número efetivo de processos, com divisão inteira para
baixo. As reservas continuam independentes entre si.

A quantidade de processos segue a precedência do Gunicorn: --workers na
linha de comando, depois GUNICORN_CMD_ARGS, depois variáveis explícitas da
aplicação e só então WEB_CONCURRENCY. Sem configuração segura, a memória
usa o divisor conservador 8 e o painel marca a quantidade como indeterminada.

Limites da memória: o contador some se o processo reinicia; cada processo
conta só o próprio teto reduzido; se arquivo e Redis falham juntos, a soma
entre processos pode passar do teto publicado após reinicializações. A
memória é proteção de emergência, sem garantia absoluta do teto global.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

_trava = threading.Lock()
_local: dict[str, tuple[float, int]] = {}
_estado = {
    "ativo": False,
    "desde": None,
    "recebidas": 0,
    "admitidas": 0,
    "limitadas": 0,
    "prioritarias": 0,
    "falhas": 0,
    "controle": "redis",
    "espera_trava_ms_max": 0.0,
    "recuperado_em": None,
    "redis_ok": True,
}
ESCOPOS_PRIORITARIOS = frozenset({
    "saude_prioridade",
    "saude_evento",
    "saude_bateria",
    "saude_local_evento",
    "saude_limites_ausentes",
})
_ESPERA_COMUM_S = 0.20
_ESPERA_PRIORITARIA_S = 0.05
# Sem quantidade segura: divide por 8 para a cota por processo ficar menor
# do que a configuração atual, sem fixar o número de workers no código.
DIVISOR_CONSERVADOR = 8
COTAS_PUBLICADAS = (
    ("normal", 120),
    ("cardiaca", 120),
    ("localizacao", 60),
    ("bateria", 30),
    ("queda", 600),
    ("limites_ausentes", 120),
)


def _pids_proc() -> list[int]:
    try:
        return [int(item.name) for item in Path("/proc").iterdir() if item.name.isdigit()]
    except OSError:
        return [pid for pid in (os.getpid(), os.getppid(), 1) if pid > 0]


def _args_de(pid: int) -> list[str]:
    try:
        bruto = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return []
    return [parte.decode("utf-8", "ignore") for parte in bruto.split(b"\0") if parte]


def _ppid_de(pid: int) -> int | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        resto = stat[stat.rfind(")") + 2 :].split()
        return int(resto[1])
    except (OSError, IndexError, ValueError):
        return None


def _workers_de_args(args: list[str]) -> int | None:
    if "--workers" in args:
        idx = args.index("--workers")
        if idx + 1 < len(args) and args[idx + 1].isdigit() and int(args[idx + 1]) > 0:
            return int(args[idx + 1])
    for arg in args:
        if arg.startswith("--workers="):
            valor = arg.split("=", 1)[1]
            if valor.isdigit() and int(valor) > 0:
                return int(valor)
    return None


def _workers_da_linha_de_comando() -> int | None:
    """Lê --workers do Gunicorn em execução. A linha de comando vence WEB_CONCURRENCY."""
    vistos = set()
    for pid in [os.getpid(), os.getppid(), 1, *_pids_proc()]:
        if pid in vistos or pid <= 0:
            continue
        vistos.add(pid)
        args = _args_de(pid)
        if not args or "gunicorn" not in " ".join(args).lower():
            continue
        encontrado = _workers_de_args(args)
        if encontrado:
            return encontrado
    return None


def _workers_do_comando() -> int | None:
    """--workers da linha de comando ou de GUNICORN_CMD_ARGS."""
    linha = _workers_da_linha_de_comando()
    if linha:
        return linha
    extra = (os.environ.get("GUNICORN_CMD_ARGS") or "").split()
    return _workers_de_args(extra)


def _workers_em_execucao() -> int | None:
    """Conta workers pelo /proc: o processo cujo pai também é gunicorn. Sem o comando ps."""
    gunicorn = []
    for pid in _pids_proc():
        args = _args_de(pid)
        if args and "gunicorn" in " ".join(args).lower():
            gunicorn.append(pid)
    if not gunicorn:
        return None
    conjunto = set(gunicorn)
    # O master tem filhos gunicorn. O worker não. Assim o runuser do pid 1,
    # cujo cmdline também cita gunicorn, não faz o master entrar na conta.
    workers = [
        pid for pid in gunicorn
        if _ppid_de(pid) in conjunto and not any(_ppid_de(filho) == pid for filho in gunicorn)
    ]
    return len(workers) if workers else None


def _inteiro_positivo(nome: str) -> int | None:
    bruto = (os.environ.get(nome) or "").strip()
    if bruto.isdigit() and int(bruto) > 0:
        return int(bruto)
    return None


def configuracao_processos() -> dict:
    """Quantidade efetiva, origem e cotas da memória. Sem dado clínico."""
    linha = _workers_da_linha_de_comando()
    extra = _workers_de_args((os.environ.get("GUNICORN_CMD_ARGS") or "").split())
    gunicorn_workers = _inteiro_positivo("GUNICORN_WORKERS")
    lwk_workers = _inteiro_positivo("LWK_GUNICORN_WORKERS")
    web = _inteiro_positivo("WEB_CONCURRENCY")
    em_execucao = _workers_em_execucao()
    if linha:
        quantidade, origem, determinado = linha, "gunicorn --workers", True
    elif extra:
        quantidade, origem, determinado = extra, "GUNICORN_CMD_ARGS", True
    elif gunicorn_workers:
        quantidade, origem, determinado = gunicorn_workers, "GUNICORN_WORKERS", True
    elif lwk_workers:
        quantidade, origem, determinado = lwk_workers, "LWK_GUNICORN_WORKERS", True
    elif web:
        quantidade, origem, determinado = web, "WEB_CONCURRENCY", True
    elif em_execucao:
        quantidade, origem, determinado = em_execucao, "processos em execução", True
    else:
        quantidade, origem, determinado = DIVISOR_CONSERVADOR, "indeterminado", False
    cotas = {nome: teto // quantidade for nome, teto in COTAS_PUBLICADAS}
    return {
        "quantidade": quantidade,
        "origem": origem,
        "determinado": determinado,
        "em_execucao": em_execucao,
        "divisor_conservador": DIVISOR_CONSERVADOR,
        "cotas_memoria": cotas,
    }


def processos_web() -> int:
    return int(configuracao_processos()["quantidade"])


def cota_por_processo(limite: int) -> int:
    """Divisão inteira para baixo: a soma das cotas não ultrapassa o teto publicado."""
    processos = processos_web()
    if processos <= 0:
        processos = DIVISOR_CONSERVADOR
    return int(limite) // processos


def diretorio() -> Path:
    env = (os.environ.get("LWK_SAUDE_CONTINGENCIA_DIR") or "").strip()
    if env:
        caminho = Path(env)
    elif Path("/app/backups").is_dir():
        caminho = Path("/app/backups/lwk-saude-contingencia")
    else:
        caminho = Path("/tmp/lwk-saude-contingencia")
    try:
        caminho.mkdir(parents=True, exist_ok=True)
    except OSError:
        _falha("diretorio")
    return caminho


def _arquivo_escopo(escopo: str) -> Path:
    seguro = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (escopo or "comum"))
    return diretorio() / f"{seguro}.json"


def _arquivo_estado() -> Path:
    return diretorio() / "estado.json"


def reiniciar(diretorio_teste: str | None = None) -> None:
    global _local, _estado
    with _trava:
        _local = {}
        _estado = {
            "ativo": False,
            "desde": None,
            "recebidas": 0,
            "admitidas": 0,
            "limitadas": 0,
            "prioritarias": 0,
            "falhas": 0,
            "controle": "redis",
            "espera_trava_ms_max": 0.0,
            "recuperado_em": None,
            "redis_ok": True,
        }
    if diretorio_teste:
        os.environ["LWK_SAUDE_CONTINGENCIA_DIR"] = diretorio_teste
    pasta = diretorio()
    for item in pasta.glob("*.json"):
        item.unlink()


def _agora() -> float:
    return time.time()


def _ler_json(caminho: Path) -> dict:
    if not caminho.exists():
        return {}
    bruto = caminho.read_text(encoding="utf-8")
    if not bruto.strip():
        return {}
    dados = json.loads(bruto)
    if not isinstance(dados, dict):
        raise ValueError("arquivo inválido")
    return dados


def _gravar_json(caminho: Path, dados: dict) -> None:
    tmp = caminho.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados), encoding="utf-8")
    tmp.replace(caminho)


def _falha(motivo: str) -> None:
    del motivo
    with _trava:
        _estado["falhas"] += 1


def _atualizar_estado_arquivo() -> None:
    try:
        with _trava:
            dados = dict(_estado)
        _gravar_json(_arquivo_estado(), dados)
    except OSError:
        _falha("estado")


def estado() -> dict:
    agora = _agora()
    base = dict(_estado)
    try:
        disco = _ler_json(_arquivo_estado())
        if isinstance(disco, dict) and disco:
            for chave in ("recebidas", "admitidas", "limitadas", "prioritarias", "falhas"):
                base[chave] = max(int(base.get(chave) or 0), int(disco.get(chave) or 0))
            if disco.get("desde") and (base.get("desde") is None or disco["desde"] < base["desde"]):
                base["desde"] = disco["desde"]
            if disco.get("ativo"):
                base["ativo"] = True
            if disco.get("recuperado_em"):
                base["recuperado_em"] = disco["recuperado_em"]
            base["espera_trava_ms_max"] = max(
                float(base.get("espera_trava_ms_max") or 0),
                float(disco.get("espera_trava_ms_max") or 0),
            )
            if disco.get("controle"):
                base["controle"] = disco["controle"]
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    desde = base.get("desde")
    base["duracao_s"] = round(agora - float(desde), 1) if base.get("ativo") and desde else 0
    base["processos"] = processos_web()
    return base


def marcar_redis_disponivel() -> None:
    with _trava:
        _estado["redis_ok"] = True
        if _estado["ativo"]:
            _estado["ativo"] = False
            _estado["recuperado_em"] = _agora()
            _estado["controle"] = "redis"
    _atualizar_estado_arquivo()


def _marcar_fora(controle: str) -> None:
    with _trava:
        _estado["redis_ok"] = False
        if not _estado["ativo"]:
            _estado["ativo"] = True
            _estado["desde"] = _agora()
        _estado["recebidas"] += 1
        _estado["controle"] = controle


def _registrar(admitido: bool, prioritario: bool) -> None:
    with _trava:
        if admitido:
            _estado["admitidas"] += 1
            if prioritario:
                _estado["prioritarias"] += 1
        else:
            _estado["limitadas"] += 1
    _atualizar_estado_arquivo()


def _limpar_vencidas(dados: dict, agora: float, duracao: float) -> dict:
    saida = {}
    for chave, valor in dados.items():
        try:
            inicio, total = float(valor[0]), int(valor[1])
        except (TypeError, ValueError, IndexError):
            continue
        if agora - inicio < duracao:
            saida[chave] = [inicio, total]
    return saida


def _travar(handle, espera_s: float) -> bool:
    import fcntl

    inicio = time.monotonic()
    while True:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            espera_ms = (time.monotonic() - inicio) * 1000
            with _trava:
                if espera_ms > float(_estado["espera_trava_ms_max"] or 0):
                    _estado["espera_trava_ms_max"] = round(espera_ms, 2)
            return True
        except BlockingIOError:
            if time.monotonic() - inicio >= espera_s:
                return False
            time.sleep(0.004)


def _contar_arquivo(escopo: str, chave: str, limite: int, duracao: float, agora: float, espera_s: float) -> tuple[bool, float] | None:
    caminho = _arquivo_escopo(escopo)
    try:
        with caminho.open("a+", encoding="utf-8") as handle:
            if not _travar(handle, espera_s):
                _falha("trava")
                return None
            try:
                handle.seek(0)
                bruto = handle.read()
                try:
                    dados = json.loads(bruto) if bruto.strip() else {}
                    if not isinstance(dados, dict):
                        raise ValueError("arquivo inválido")
                except (json.JSONDecodeError, ValueError):
                    _falha("corrompido")
                    return None
                dados = _limpar_vencidas(dados, agora, duracao)
                inicio, total = dados.get(chave, [agora, 0])
                try:
                    inicio, total = float(inicio), int(total)
                except (TypeError, ValueError):
                    inicio, total = agora, 0
                if agora - inicio >= duracao:
                    inicio, total = agora, 0
                with _trava:
                    mem = _local.get(chave)
                if mem and agora - mem[0] < duracao:
                    if mem[0] < inicio:
                        inicio = mem[0]
                    if mem[1] > total:
                        total = mem[1]
                if total >= limite:
                    dados[chave] = [inicio, total]
                    handle.seek(0)
                    handle.truncate()
                    handle.write(json.dumps(dados))
                    handle.flush()
                    with _trava:
                        _local[chave] = (inicio, total)
                    return False, inicio
                total += 1
                dados[chave] = [inicio, total]
                handle.seek(0)
                handle.truncate()
                handle.write(json.dumps(dados))
                handle.flush()
                with _trava:
                    _local[chave] = (inicio, total)
                return True, inicio
            finally:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        _falha("arquivo")
        return None


def _contar_memoria(chave: str, limite: int, duracao: float, agora: float) -> tuple[bool, float]:
    with _trava:
        inicio, total = _local.get(chave, (agora, 0))
        if agora - inicio >= duracao:
            inicio, total = agora, 0
        if total >= limite:
            _local[chave] = (inicio, total)
            return False, inicio
        total += 1
        _local[chave] = (inicio, total)
        return True, inicio


def _espelhar(escopo: str, chave: str, total: int, inicio: float, duracao: float, agora: float) -> None:
    caminho = _arquivo_escopo(escopo)
    try:
        with caminho.open("a+", encoding="utf-8") as handle:
            if not _travar(handle, _ESPERA_COMUM_S):
                return
            try:
                handle.seek(0)
                bruto = handle.read()
                try:
                    dados = json.loads(bruto) if bruto.strip() else {}
                    if not isinstance(dados, dict):
                        dados = {}
                except json.JSONDecodeError:
                    dados = {}
                dados = _limpar_vencidas(dados, agora, duracao)
                atual = dados.get(chave)
                if atual:
                    try:
                        if int(atual[1]) >= total and agora - float(atual[0]) < duracao:
                            return
                    except (TypeError, ValueError, IndexError):
                        pass
                dados[chave] = [inicio, total]
                handle.seek(0)
                handle.truncate()
                handle.write(json.dumps(dados))
                handle.flush()
            finally:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        _falha("espelho")


def semear_redis(throttle) -> None:
    """Na volta do Redis, a cota continua de onde o arquivo parou."""
    chave = getattr(throttle, "key", None) or throttle.get_cache_key(getattr(throttle, "_request", None), None)
    if not chave:
        return
    escopo = str(getattr(throttle, "scope", "") or "comum")
    try:
        dados = _ler_json(_arquivo_escopo(escopo))
    except (OSError, ValueError, json.JSONDecodeError):
        return
    valor = dados.get(chave)
    if not valor:
        return
    try:
        inicio, total = float(valor[0]), int(valor[1])
    except (TypeError, ValueError, IndexError):
        return
    duracao = float(throttle.duration)
    agora = throttle.timer() if hasattr(throttle, "timer") else _agora()
    if agora - inicio >= duracao or total <= 0:
        return
    cache = throttle.cache
    atual = cache.get(chave)
    try:
        atual_n = int(atual) if atual is not None else 0
    except (TypeError, ValueError):
        atual_n = 0
    if atual_n >= total:
        return
    resto = max(1, int(duracao - (agora - inicio)))
    cache.set(chave, total, resto)
    cache.set(f"{chave}:inicio", inicio, resto)


def admitir_throttle(throttle, request, view) -> bool:
    """Aplica o teto publicado sem Redis."""
    if getattr(throttle, "rate", None) is None:
        _marcar_fora("arquivo")
        _registrar(True, False)
        return True
    throttle.key = throttle.get_cache_key(request, view)
    if throttle.key is None:
        _marcar_fora("arquivo")
        _registrar(True, False)
        return True
    throttle.now = throttle.timer()
    limite = int(throttle.num_requests)
    duracao = float(throttle.duration)
    escopo = str(getattr(throttle, "scope", "") or "comum")
    prioritario = escopo in ESCOPOS_PRIORITARIOS
    espera = _ESPERA_PRIORITARIA_S if prioritario else _ESPERA_COMUM_S
    resultado = _contar_arquivo(escopo, throttle.key, limite, duracao, throttle.now, espera)
    controle = "arquivo"
    if resultado is None:
        controle = "memoria"
        teto = cota_por_processo(limite)
        resultado = _contar_memoria(throttle.key, teto, duracao, throttle.now)
    _marcar_fora(controle)
    admitido, inicio = resultado
    throttle._inicio = inicio
    throttle.history = [throttle.now]
    _registrar(admitido, prioritario and admitido)
    return admitido


def espelhar_apos_redis(throttle) -> None:
    chave = getattr(throttle, "key", None)
    if not chave:
        return
    historico = getattr(throttle, "history", None) or []
    total = len(historico)
    inicio = getattr(throttle, "_inicio", None) or throttle.timer()
    _espelhar(
        str(getattr(throttle, "scope", "") or "comum"),
        chave,
        total,
        float(inicio),
        float(throttle.duration),
        throttle.timer(),
    )


def painel() -> dict:
    """Indicadores técnicos para o Superadmin. Sem dado clínico ou pessoal."""
    info = estado()
    cfg = configuracao_processos()
    redis_cotas = "disponivel" if info.get("redis_ok") and not info.get("ativo") else "indisponivel"
    try:
        from django.core.cache import cache

        cache.get("lwk_saude:contingencia:ping")
        from .filas import redis_em_pausa

        redis_filas = "indisponivel" if redis_em_pausa() else "disponivel"
    except Exception:
        redis_filas = "indisponivel"
    pendentes = None
    idade = None
    try:
        from django.utils import timezone

        from superadmin.models import Loja

        from .dispositivo_service import contexto_da_loja
        from .models import EnvioNotificacao
        from .permissions import loja_e_saude

        agora = timezone.now()
        total = 0
        mais_antigo = None
        for loja in Loja.objects.filter(database_created=True, is_active=True).select_related("tipo_loja"):
            if not loja_e_saude(loja):
                continue
            with contexto_da_loja(loja):
                qs = EnvioNotificacao.objects.filter(prioritario=True, estado__in=("aguardando", "enviando"))
                total += qs.count()
                primeiro = qs.order_by("criado_em").values_list("criado_em", flat=True).first()
                if primeiro and (mais_antigo is None or primeiro < mais_antigo):
                    mais_antigo = primeiro
        pendentes = total
        idade = round((agora - mais_antigo).total_seconds(), 1) if mais_antigo else None
    except Exception:
        pendentes = None
        idade = None
    agora_ts = _agora()
    atualizado_em = None
    desatualizado = False
    try:
        caminho_estado = _arquivo_estado()
        if caminho_estado.exists():
            atualizado_em = caminho_estado.stat().st_mtime
            desatualizado = (agora_ts - atualizado_em) > 180 and bool(info.get("ativo"))
    except OSError:
        desatualizado = True
    recuperado_em = info.get("recuperado_em")
    if desatualizado:
        situacao = "desatualizado"
    elif info.get("ativo"):
        situacao = "contingencia"
    elif redis_cotas != "disponivel" or redis_filas != "disponivel":
        situacao = "indisponivel"
    elif recuperado_em and (agora_ts - float(recuperado_em)) < 3600:
        situacao = "recuperado"
    else:
        situacao = "disponivel"
    return {
        "situacao": situacao,
        "redis_cotas": redis_cotas,
        "redis_filas": redis_filas,
        "contingencia_ativa": bool(info.get("ativo")),
        "inicio": info.get("desde"),
        "duracao_s": info.get("duracao_s") or 0,
        "controle": info.get("controle") or "redis",
        "recebidas": info.get("recebidas") or 0,
        "aceitas": info.get("admitidas") or 0,
        "limitadas": info.get("limitadas") or 0,
        "prioritarias": info.get("prioritarias") or 0,
        "alertas_prioritarios_pendentes": pendentes,
        "alerta_pendente_mais_antigo_s": idade,
        "falhas_alternativo": info.get("falhas") or 0,
        "recuperado_em": recuperado_em,
        "atualizado_em": atualizado_em,
        "desatualizado": desatualizado,
        "espera_trava_ms_max": info.get("espera_trava_ms_max") or 0,
        "processos": cfg["quantidade"],
        "processos_origem": cfg["origem"],
        "processos_determinado": cfg["determinado"],
        "processos_em_execucao": cfg["em_execucao"],
        "divisor_conservador": cfg["divisor_conservador"],
        "cotas_memoria": cfg["cotas_memoria"],
        "memoria_garantia_absoluta": False,
    }
