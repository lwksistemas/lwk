"""Limite por IP para views Django puras. Vale para qualquer app."""
from core.client_ip import client_ip


def check_rate_limit(request, scope: str, rate: str) -> bool:
    """Contagem atômica (add + incr) para não furar o teto sob workers concorrentes.

    rate no formato 'N/unit' (ex.: '10/min', '30/min').
    Em falha de leitura da taxa, permite a requisição.
    """
    from django.core.cache import cache

    try:
        num, period = rate.split("/")
        num = int(num)
        seconds = {"min": 60, "hour": 3600, "day": 86400}.get(period, 60)
    except (ValueError, KeyError):
        return True

    ip = client_ip(request)
    cache_key = f"throttle_{scope}_{ip}"

    cache.add(cache_key, 0, seconds)
    try:
        count = cache.incr(cache_key)
    except ValueError:
        cache.set(cache_key, 1, seconds)
        count = 1
    return count <= num
