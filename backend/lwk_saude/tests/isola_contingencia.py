"""Isola o arquivo de cotas para os testes não reaproveitarem /tmp."""
import tempfile

from lwk_saude import contingencia_redis as cont


class IsolaContingenciaMixin:
    def setUp(self):
        super().setUp()
        self._cont_tmp = tempfile.TemporaryDirectory()
        cont.reiniciar(self._cont_tmp.name)
        self.addCleanup(self._cont_tmp.cleanup)
