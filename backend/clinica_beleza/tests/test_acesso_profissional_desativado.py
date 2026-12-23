"""Desativar profissional da clínica corta login, API e sessão."""
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from clinica_beleza.models import Professional
from superadmin.authentication import invalidate_session_cache
from superadmin.models import ProfissionalUsuario, UserSession
from superadmin.session_manager import SessionManager

from .tenant_test_case import ClinicaBelezaIntegrationTestCase


class AcessoProfissionalDesativadoTests(ClinicaBelezaIntegrationTestCase):
    def setUp(self):
        super().setUp()
        self.professional = Professional.objects.create(
            nome="Profissional Acesso",
            especialidade="Estética",
            telefone="16999990000",
            loja_id=self.loja.id,
            is_active=True,
        )
        self.prof_user = User.objects.create_user(
            username="prof-acesso",
            email="prof-acesso@test.com",
            password="pass12345",
        )
        ProfissionalUsuario.objects.create(
            user=self.prof_user,
            loja=self.loja,
            professional_id=self.professional.id,
            perfil=ProfissionalUsuario.PERFIL_ADMINISTRADOR,
            precisa_trocar_senha=False,
        )

    def _client_profissional(self):
        invalidate_session_cache(self.prof_user.id)
        client = APIClient()
        token = str(RefreshToken.for_user(self.prof_user).access_token)
        sid = SessionManager.create_session(self.prof_user.id, token)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}", HTTP_X_SESSION_ID=sid)
        return client

    def _login(self):
        return APIClient().post(
            "/api/auth/loja/login/",
            {
                "username": "prof-acesso",
                "password": "pass12345",
                "loja_slug": self.loja.slug,
            },
            format="json",
        )

    def test_profissional_ativo_entra_e_acessa_a_clinica(self):
        login = self._login()
        self.assertEqual(login.status_code, 200, login.content)
        client = self._client_profissional()
        response = client.get("/api/clinica-beleza/professionals/", **self.tenant_headers())
        self.assertEqual(response.status_code, 200, response.content)

    def test_desativar_bloqueia_login_api_e_sessao(self):
        client_prof = self._client_profissional()
        self.assertTrue(UserSession.objects.filter(user=self.prof_user).exists())

        owner = self.api_client_as_owner()
        desativar = owner.delete(
            f"/api/clinica-beleza/professionals/{self.professional.id}/",
            **self.tenant_headers(),
        )
        self.assertEqual(desativar.status_code, 200, desativar.content)
        self.professional.refresh_from_db()
        self.assertFalse(self.professional.is_active)
        self.assertTrue(
            ProfissionalUsuario.objects.filter(user=self.prof_user, loja=self.loja).exists()
        )
        self.assertFalse(UserSession.objects.filter(user=self.prof_user).exists())

        login = self._login()
        self.assertEqual(login.status_code, 403, login.content)
        self.assertEqual(login.json().get("code"), "PROFESSIONAL_INACTIVE")

        bloqueado = client_prof.get("/api/clinica-beleza/professionals/", **self.tenant_headers())
        self.assertIn(bloqueado.status_code, (401, 403), bloqueado.content)

    def test_reativar_devolve_o_mesmo_login(self):
        owner = self.api_client_as_owner()
        desativar = owner.delete(
            f"/api/clinica-beleza/professionals/{self.professional.id}/",
            **self.tenant_headers(),
        )
        self.assertEqual(desativar.status_code, 200, desativar.content)

        reativar = owner.patch(
            f"/api/clinica-beleza/professionals/{self.professional.id}/",
            {"is_active": True},
            format="json",
            **self.tenant_headers(),
        )
        self.assertEqual(reativar.status_code, 200, reativar.content)
        self.professional.refresh_from_db()
        self.assertTrue(self.professional.is_active)

        login = self._login()
        self.assertEqual(login.status_code, 200, login.content)
        vinculo = ProfissionalUsuario.objects.get(user=self.prof_user, loja=self.loja)
        self.assertEqual(vinculo.perfil, ProfissionalUsuario.PERFIL_ADMINISTRADOR)
        self.assertEqual(vinculo.professional_id, self.professional.id)
