"""Limites das rotas usadas pelo celular (sem JWT)."""
import hashlib

from rest_framework.throttling import SimpleRateThrottle

from core.client_ip import client_ip as _get_client_ip


class PareamentoThrottle(SimpleRateThrottle):
    """10 tentativas por hora por IP: o código do QR não pode ser adivinhado aos poucos."""

    scope = "saude_pareamento"
    rate = "10/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": _get_client_ip(request)}


class _SemCacheLibera:
    """Redis fora: aplica a cota local. Não libera o envio comum sem limite."""

    def allow_request(self, request, view):
        from .contingencia_redis import (
            admitir_throttle,
            espelhar_apos_redis,
            marcar_redis_disponivel,
            semear_redis,
        )

        self._request = request
        try:
            if getattr(self, "key", None) is None:
                self.key = self.get_cache_key(request, view)
            semear_redis(self)
            ok = super().allow_request(request, view)
        except Exception:
            return admitir_throttle(self, request, view)
        marcar_redis_disponivel()
        try:
            espelhar_apos_redis(self)
        except Exception:
            pass
        return ok


class _CotaAtomica:
    """Janela fixa com INCR. Evita a corrida get/set do SimpleRateThrottle em pedidos simultâneos."""

    def allow_request(self, request, view):
        if self.rate is None:
            return True
        self.key = self.get_cache_key(request, view)
        if self.key is None:
            return True
        self.now = self.timer()
        chave_n = self.key
        chave_t = f"{self.key}:inicio"
        if self.cache.add(chave_n, 1, self.duration):
            # Nova janela: o início acompanha a chave do contador, com o mesmo prazo.
            self.cache.set(chave_t, self.now, self.duration)
            self._inicio = self.now
            self.history = [self.now]
            return True
        try:
            atual = self.cache.incr(chave_n)
        except ValueError:
            if self.cache.add(chave_n, 1, self.duration):
                self.cache.set(chave_t, self.now, self.duration)
                self._inicio = self.now
                self.history = [self.now]
                return True
            atual = self.cache.incr(chave_n)
        self._inicio = self.cache.get(chave_t) or self.now
        self.history = [self.now] * min(atual, self.num_requests)
        if atual > self.num_requests:
            return self.throttle_failure()
        return True

    def wait(self):
        inicio = getattr(self, "_inicio", None)
        if inicio is None:
            return self.duration
        restante = self.duration - (self.now - inicio)
        return max(1, restante)


class DispositivoThrottle(_SemCacheLibera, _CotaAtomica, SimpleRateThrottle):
    """Envio de medições: o app manda a cada 15 min; 120/h cobre reenvios e o histórico inicial."""

    scope = "saude_dispositivo"
    rate = "120/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class RelogioConsultaThrottle(SimpleRateThrottle):
    """O relógio pergunta a cada 10 s enquanto mostra o código (10 min = 60 consultas)."""

    scope = "saude_relogio_consulta"
    rate = "240/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": _get_client_ip(request)}


class RelatorioLinkThrottle(SimpleRateThrottle):
    """Link do relatório (sem login): 30 aberturas por hora por IP. Gerar o PDF pesa no servidor."""

    scope = "saude_relatorio_link"
    rate = "30/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": _get_client_ip(request)}


class ConfirmacaoThrottle(SimpleRateThrottle):
    """Link de confirmação do familiar (sem login): 60 acessos por hora por IP."""

    scope = "saude_confirmacao"
    rate = "60/hour"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": _get_client_ip(request)}


class PrioridadeThrottle(_SemCacheLibera, _CotaAtomica, SimpleRateThrottle):
    """Reserva cardíaca: FC alta/baixa. Independente das medições normais, da localização e da bateria.

    120/h por aparelho cobre o intervalo mínimo de 30 s do envio urgente, sem abrir um canal ilimitado.
    Queda continua no EventoThrottle (600/h), com prioridade maior.
    """

    scope = "saude_prioridade"
    rate = "120/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class LocalizacaoEventoThrottle(_SemCacheLibera, _CotaAtomica, SimpleRateThrottle):
    """Eventos de localização: reserva própria, para o trajeto não esgotar a capacidade cardíaca."""

    scope = "saude_local_evento"
    rate = "60/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class BateriaCriticaThrottle(_SemCacheLibera, _CotaAtomica, SimpleRateThrottle):
    """Bateria crítica: reserva própria, separada da FC e da localização."""

    scope = "saude_bateria"
    rate = "30/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class LimitesAusentesThrottle(_SemCacheLibera, _CotaAtomica, SimpleRateThrottle):
    """Contingência de homologação: FC fora do limite real quando o relógio ainda não tem limites.

    120/h cobre a cadência urgente. Só entra depois que o servidor confirma FC fora
    dos limites da pessoa e o canal normal já recusou. Medição normal não consome esta cota.
    A contingência deixa de valer quando o relógio confirma a sincronização.
    """

    scope = "saude_limites_ausentes"
    rate = "120/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class EventoThrottle(_SemCacheLibera, _CotaAtomica, SimpleRateThrottle):
    """Evento do relógio (queda): limite próprio, separado das medições, e alto.
    Um evento de segurança não pode ser recusado porque o aparelho mandou muitas medições."""

    scope = "saude_evento"
    rate = "600/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
