import os
import re
import unittest
from unittest.mock import patch
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app import auth, db
from app.config import connection_url
from app.main import app, limits


class FoundationTests(unittest.TestCase):
    def setUp(self):
        self.origin = "http://127.0.0.1:8006"
        env = patch.dict(os.environ, {"THIAGO_ORIGIN": self.origin})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app, base_url=self.origin, follow_redirects=False)
        self.addCleanup(self.client.close)
        self.uid = str(uuid4())
        self.result = {"user": {"id": self.uid}, "expires_in": 1800, "access_token": "fixture-token"}
        limits.counts.clear()
        limits.total = 0

    def csrf(self, path="/login"):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200)
        return re.search(r'name="csrf" value="([^"]+)"', response.text).group(1)

    def test_public_entry_and_assets(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(re.findall(r'aria-hidden="true">[1-5]</span><span>([^<]+)', response.text),
                         ["Dados pessoais", "Saúde", "Dor e mobilidade", "Rotina", "Objetivos"])
        self.assertIn("Iniciar anamnese", response.text)
        self.assertIn("/marca/logo_thiago_escuro.png", response.text)
        for asset in ("logo_thiago_escuro.png", "logo_thiago.png", "fundo_tela_thiago.png"):
            self.assertTrue(self.client.get(f"/marca/{asset}").content.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get("/marca/arquivo.png").status_code, 404)
        self.assertEqual(self.client.get("/api/health").json()["service"], "thiago-personal")

    def test_private_without_session(self):
        for path in ("/relatorios", "/acompanhamento"):
            self.assertEqual(self.client.get(path).headers["location"], "/login")

    def test_login_private_logout_and_revoked_session(self):
        sessions = {}

        def save(token, uid, seconds, previous):
            self.assertEqual(seconds, 1800)
            sessions[token] = uid

        with (patch.object(auth, "password_login", return_value=self.result),
              patch.object(db, "professional", return_value=True),
              patch.object(db, "create_session", side_effect=save),
              patch.object(db, "recent_anamneses", return_value=[]),
              patch("app.assessment_db.history", return_value=([], [])),
              patch.object(db, "active_session", side_effect=sessions.get),
              patch.object(db, "end_session", side_effect=sessions.pop)):
            form = {"email": "fixture@example.org", "password": "Fixture!Senha", "csrf": self.csrf()}
            response = self.client.post("/login", data=form)
            self.assertEqual(response.headers["location"], "/relatorios")
            self.assertIn("HttpOnly", response.headers["set-cookie"])
            self.assertIn("SameSite=lax", response.headers["set-cookie"])
            token = self.client.cookies.get("thiago_session")
            self.assertEqual(self.client.get("/relatorios").status_code, 200)
            self.assertEqual(self.client.get("/acompanhamento").status_code, 200)
            logout = self.client.post("/logout", data={"csrf": self.csrf("/relatorios")})
            self.assertEqual(logout.headers["location"], "/login")
            self.client.cookies.set("thiago_session", token)
            self.assertEqual(self.client.get("/acompanhamento").headers["location"], "/login")

    def test_other_shared_auth_user_and_csrf(self):
        with (patch.object(auth, "password_login", return_value=self.result) as login,
              patch.object(db, "professional", return_value=False),
              patch.object(db, "create_session") as create):
            form = {"email": "outro@example.org", "password": "Fixture!Senha", "csrf": "invalido"}
            self.assertEqual(self.client.post("/login", data=form).status_code, 403)
            form["csrf"] = self.csrf()
            self.assertEqual(self.client.post("/login", data=form, headers={"Origin": "https://outro.example"}).status_code, 403)
            login.assert_not_called()
            self.assertEqual(self.client.post("/login", data=form).status_code, 401)
            create.assert_not_called()

    def test_expiration_and_rate_limit(self):
        self.client.cookies.set("thiago_session", "session-expirada")
        with patch.object(db, "active_session", return_value=None):
            self.assertEqual(self.client.get("/relatorios").headers["location"], "/login")
        form = {"email": "fixture@example.org", "password": "Fixture!Senha", "csrf": self.csrf()}
        with patch.object(auth, "password_login", return_value=None):
            for _ in range(10):
                self.assertEqual(self.client.post("/login", data=form).status_code, 401)
            self.assertEqual(self.client.post("/login", data=form).status_code, 429)

    def test_expired_recovery_cookie_and_https_flags(self):
        key = Fernet.generate_key()
        expired = Fernet(key).encrypt_at_time(b'["fixture", "expired"]', 1).decode()
        self.client.cookies.set("thiago_recovery", expired)
        with patch.dict(os.environ, {"THIAGO_RECOVERY_KEY": key.decode(),
                                     "THIAGO_ORIGIN": "https://127.0.0.1:8006"}):
            self.assertEqual(self.client.get("/login/nova-senha").headers["location"],
                             "/login/recuperar")
            response = self.client.get("/login")
            self.assertIn("Secure", response.headers["set-cookie"])

    def test_recovery_scope_and_password_reset(self):
        key = Fernet.generate_key().decode()
        with (patch.dict("os.environ", {"THIAGO_RECOVERY_KEY": key}),
              patch.object(auth, "supabase", return_value={}) as endpoint,
              patch.object(db, "recovery_allowed", return_value=True),
              patch.object(auth, "recovery_exchange", return_value=self.result) as exchange,
              patch.object(db, "professional", return_value=True),
              patch.object(db, "end_professional_sessions") as revoke,
              patch.object(auth, "recovery_finish", return_value={}) as finish):
            self.assertEqual(self.client.get("/login/retorno?code=fixture").headers["location"],
                             "/login/recuperar")
            form = {"email": "fixture@example.org", "csrf": self.csrf("/login/recuperar")}
            response = self.client.post("/login/recuperar", data=form)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(endpoint.call_args.kwargs["params"]["redirect_to"],
                             "http://127.0.0.1:8006/login/retorno")
            response = self.client.get("/login/retorno", params={"code": "fixture", "next": "https://other.example"})
            self.assertEqual(response.headers["location"], "/login/nova-senha")
            self.assertEqual(exchange.call_args.args[0], "fixture")
            self.assertEqual(self.client.get("/relatorios").headers["location"], "/login")
            form = {"password": "Fixture!NovaSenha", "csrf": self.csrf("/login/nova-senha")}
            self.assertEqual(self.client.post("/login/nova-senha", data=form).headers["location"], "/login")
            finish.assert_called_once_with("fixture-token", "Fixture!NovaSenha")
            revoke.assert_called_with(self.uid)

    def test_unknown_recovery_address_does_not_trigger_supabase(self):
        with (patch.dict("os.environ", {"THIAGO_RECOVERY_KEY": Fernet.generate_key().decode()}),
              patch.object(db, "recovery_allowed", return_value=False),
              patch.object(auth, "recovery_start") as send):
            form = {"email": "outro@example.org", "csrf": self.csrf("/login/recuperar")}
            self.assertEqual(self.client.post("/login/recuperar", data=form).status_code, 200)
            send.assert_not_called()

    def test_runtime_connection_is_project_bound_and_requires_tls(self):
        ref = "abcdefghijklmnopqrst"
        base = f"postgresql+psycopg://thiago_personal_app@db.{ref}.supabase.co/postgres"
        with patch.dict(os.environ, {"THIAGO_SUPABASE_TEST_REF": ref}):
            for candidate in (base, base.replace(ref, "differentprojectxxxx") + "?sslmode=verify-full",
                              base.replace("thiago_personal_app", "postgres") + "?sslmode=verify-full"):
                with self.subTest(candidate=candidate):
                    with patch.dict(os.environ, {"THIAGO_DATABASE_URL": candidate}):
                        with self.assertRaises(RuntimeError):
                            connection_url("THIAGO_DATABASE_URL")
            with patch.dict(os.environ, {"THIAGO_DATABASE_URL": base + "?sslmode=verify-full"}):
                self.assertEqual(connection_url("THIAGO_DATABASE_URL").host, f"db.{ref}.supabase.co")


if __name__ == "__main__":
    unittest.main()
