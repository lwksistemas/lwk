"""Resposta de erro, busca de registro e nomes de campo. Vale para qualquer app."""
import logging

from rest_framework import status
from rest_framework.response import Response

MSG_ERRO_INTERNO = "Não foi possível concluir a operação. Tente novamente."
MSG_ERRO_PDF = "Não foi possível gerar o PDF. Tente novamente."


def resposta_erro_interno(log: logging.Logger, mensagem: str, exc: BaseException | None = None, *, error=MSG_ERRO_INTERNO):
    """500 genérico: loga o traceback e não devolve str(exc) no JSON."""
    if exc is not None:
        log.exception("%s: %s", mensagem, exc)
    else:
        log.exception("%s", mensagem)
    return Response({"error": error}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class GetObjectMixin:
    """get_object(pk) com DoesNotExist. Exige model_class e not_found_message.

    recusar_objeto devolve uma Response para bloquear o registro, ou None para seguir.
    Cada app implementa a regra dele. A plataforma não conhece paciente nem alerta.
    """

    model_class = None
    not_found_message = "Registro não encontrado"
    select_related_fields = None
    prefetch_related_fields = None

    def get_object(self, pk):
        qs = self.model_class.objects
        if self.select_related_fields:
            qs = qs.select_related(*self.select_related_fields)
        if self.prefetch_related_fields:
            qs = qs.prefetch_related(*self.prefetch_related_fields)
        try:
            return qs.get(pk=pk)
        except self.model_class.DoesNotExist:
            return None

    def recusar_objeto(self, obj):
        return None

    def object_or_404(self, pk):
        """Retorna (obj, None) ou (None, Response)."""
        obj = self.get_object(pk)
        if obj is None:
            return None, Response(
                {"error": self.not_found_message},
                status=status.HTTP_404_NOT_FOUND,
            )
        bloqueio = self.recusar_objeto(obj)
        if bloqueio is not None:
            return None, bloqueio
        return obj, None


def map_field_names(raw_data, field_map, null_to_empty_fields=None):
    """Copia o dict e troca nomes (inglês → português) quando o destino ainda não veio."""
    data = raw_data.copy() if hasattr(raw_data, "copy") else dict(raw_data)
    for en, pt in field_map.items():
        if en in data and pt not in data:
            data[pt] = data.pop(en)
    if null_to_empty_fields:
        for field in null_to_empty_fields:
            if field in data and data[field] is None:
                data[field] = ""
    return data
