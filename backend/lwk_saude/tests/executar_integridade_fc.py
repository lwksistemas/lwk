"""Prepara um SQLite só com lwk_saude e executa os testes de gravação."""
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connection


def main():
    destino = Path("/tmp/lwk-saude-integridade-fc.sqlite3")
    if destino.exists():
        destino.unlink()
    django.setup()
    settings.DATABASES["default"]["NAME"] = str(destino)
    settings.DATABASE_ROUTERS = []
    connection.close()
    os.environ["LWK_SAUDE_TESTE_GRAVACAO"] = "1"
    call_command("migrate", "contenttypes", verbosity=0, interactive=False)
    call_command("migrate", "auth", verbosity=0, interactive=False)
    call_command("migrate", "lwk_saude", verbosity=0, interactive=False)
    from lwk_saude.tests.test_integridade_fc import executar_gravacao
    from lwk_saude.tests.test_recuperacao_fc import executar_recuperacao

    executar_gravacao()
    executar_recuperacao()
    destino.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
