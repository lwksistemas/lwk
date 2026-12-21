"""Lê o aparelho a partir do User-Agent. Campo vazio quando não dá para saber."""


def identificar_aparelho(user_agent: str) -> dict:
    texto = (user_agent or "").strip()
    if not texto:
        return {"dispositivo": "", "sistema": "", "navegador": ""}
    return {
        "dispositivo": _dispositivo(texto),
        "sistema": _sistema(texto),
        "navegador": _navegador(texto),
    }


def _dispositivo(texto: str) -> str:
    if "iPad" in texto or "Tablet" in texto:
        return "Tablet"
    if "Android" in texto and "Mobile" not in texto:
        return "Tablet"
    if "Mobile" in texto or "iPhone" in texto or "Android" in texto:
        return "Celular"
    if any(nome in texto for nome in ("Windows", "Macintosh", "Linux", "CrOS")):
        return "Computador"
    return ""


def _sistema(texto: str) -> str:
    if "iPhone" in texto or "iPad" in texto:
        return "iOS"
    if "Android" in texto:
        return "Android"
    if "Windows" in texto:
        return "Windows"
    if "CrOS" in texto:
        return "ChromeOS"
    if "Macintosh" in texto or "Mac OS" in texto:
        return "macOS"
    if "Linux" in texto:
        return "Linux"
    return ""


def _navegador(texto: str) -> str:
    if "Edg/" in texto or "Edge/" in texto:
        return "Edge"
    if "SamsungBrowser" in texto:
        return "Samsung Internet"
    if "Firefox/" in texto:
        return "Firefox"
    if "Chrome/" in texto or "CriOS/" in texto:
        return "Chrome"
    if "Safari/" in texto:
        return "Safari"
    return ""
