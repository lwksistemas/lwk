"""Views da clínica. O erro genérico, a paginação e a busca de registro vêm da plataforma.
A clínica só acrescenta a regra de andamento de outro profissional.
"""
from core.api_support import (
    MSG_ERRO_INTERNO,
    MSG_ERRO_PDF,
    GetObjectMixin as _GetObjectMixin,
    map_field_names,
    resposta_erro_interno,
)
from core.loja_request import _loja_id_se_usuario_pode, resolve_loja_id_from_request  # noqa: F401

__all__ = [
    "MSG_ERRO_INTERNO",
    "MSG_ERRO_PDF",
    "GetObjectMixin",
    "map_field_names",
    "resposta_erro_interno",
    "resolve_loja_id_from_request",
]


class GetObjectMixin(_GetObjectMixin):
    def recusar_objeto(self, obj):
        if getattr(self, "bloquear_andamento_alheio", False):
            from .permissions import recusar_andamento_alheio

            return recusar_andamento_alheio(getattr(self, "request", None), obj)
        return None
