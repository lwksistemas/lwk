"""IP visto pelo proxy. Vale para qualquer app."""


def client_ip(request) -> str:
    """IP que o proxy acrescentou no fim de X-Forwarded-For.

    O primeiro endereço da lista é enviado pelo cliente e não serve de limite.
    Sem o cabeçalho, vale o endereço da conexão.
    """
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    partes = [parte.strip() for parte in forwarded.split(",") if parte.strip()]
    if partes:
        return partes[-1]
    return request.META.get("REMOTE_ADDR", "0.0.0.0")
