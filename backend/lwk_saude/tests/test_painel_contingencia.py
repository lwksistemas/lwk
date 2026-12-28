"""Painel técnico da contingência. Sem dado clínico ou pessoal."""
from django.test import SimpleTestCase, override_settings

from lwk_saude.contingencia_redis import painel
from lwk_saude.tests.isola_contingencia import IsolaContingenciaMixin

CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "painel-contingencia"}}
PROIBIDOS = ("nome", "cpf", "telefone", "fc", "bpm", "pessoa", "token", "mensagem")


@override_settings(CACHES=CACHE)
class PainelContingenciaTests(IsolaContingenciaMixin, SimpleTestCase):
    def test_painel_traz_indicadores_tecnicos_sem_dado_pessoal(self):
        dados = painel()
        for chave in (
            "redis_cotas", "redis_filas", "contingencia_ativa", "inicio", "duracao_s",
            "controle", "recebidas", "aceitas", "limitadas", "prioritarias",
            "alertas_prioritarios_pendentes", "alerta_pendente_mais_antigo_s",
            "falhas_alternativo", "recuperado_em", "situacao", "desatualizado",
            "memoria_garantia_absoluta", "processos", "processos_origem",
            "processos_determinado", "processos_em_execucao", "cotas_memoria",
            "divisor_conservador",
        ):
            self.assertIn(chave, dados)
        self.assertIn(dados["situacao"], ("disponivel", "indisponivel", "contingencia", "recuperado", "desatualizado"))
        self.assertFalse(dados["memoria_garantia_absoluta"])
        self.assertIn("normal", dados["cotas_memoria"])
        self.assertIn("cardiaca", dados["cotas_memoria"])
        self.assertIn("limites_ausentes", dados["cotas_memoria"])
        texto = " ".join(str(k) for k in dados).lower()
        texto += " " + " ".join(str(k) for k in dados["cotas_memoria"]).lower()
        for proibido in PROIBIDOS:
            self.assertNotIn(proibido, texto)
