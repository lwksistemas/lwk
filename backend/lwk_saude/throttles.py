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
    """Cache (Redis) fora do ar: libera a requisição em vez de responder erro ao aparelho."""

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return True


class DispositivoThrottle(_SemCacheLibera, SimpleRateThrottle):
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


class PrioridadeThrottle(_SemCacheLibera, SimpleRateThrottle):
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


class LocalizacaoEventoThrottle(_SemCacheLibera, SimpleRateThrottle):
    """Eventos de localização: reserva própria, para o trajeto não esgotar a capacidade cardíaca."""

    scope = "saude_local_evento"
    rate = "60/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class BateriaCriticaThrottle(_SemCacheLibera, SimpleRateThrottle):
    """Bateria crítica: reserva própria, separada da FC e da localização."""

    scope = "saude_bateria"
    rate = "30/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}


class EventoThrottle(_SemCacheLibera, SimpleRateThrottle):
    """Evento do relógio (queda): limite próprio, separado das medições, e alto.
    Um evento de segurança não pode ser recusado porque o aparelho mandou muitas medições."""

    scope = "saude_evento"
    rate = "600/hour"

    def get_cache_key(self, request, view):
        token = (request.headers.get("X-Dispositivo-Token") or "").strip()
        ident = hashlib.sha256(token.encode()).hexdigest()[:32] if token else _get_client_ip(request)
        return self.cache_format % {"scope": self.scope, "ident": ident}
