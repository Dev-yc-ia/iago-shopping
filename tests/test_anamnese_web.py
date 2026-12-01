import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import db, intake
from app.main import app, submission_limits, validation_limits


class IntakeTests(unittest.TestCase):
    def setUp(self):
        origin = "http://127.0.0.1:8006"
        env = patch.dict(os.environ, {"THIAGO_ORIGIN": origin})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app, base_url=origin, follow_redirects=False)
        self.addCleanup(self.client.close)
        for limiter in (submission_limits, validation_limits):
            limiter.counts.clear()
            limiter.total = 0
        token = self.client.get("/api/anamnese/csrf").json()["csrf"]
        self.headers = {"origin": origin, "x-csrf-token": token}
        self.answers = {
            "paciente.nome_completo": "Pessoa Fictícia",
            "paciente.email": "fixture@example.org",
            "paciente.nascimento": "2000-02-29",
            "dor.atual": "Sim",
            "dor.intensidade": "0",
            "rotina.agua": "2,5",
            "objetivos.principal": "Criar rotina de treino",
        }
        self.payload = {"key": str(uuid4()), "catalog_version": intake.VERSION,
                        "notice_version": intake.NOTICE_VERSION, "notice_accepted": True,
                        "answers": self.answers}

    def post(self):
        return self.client.post("/api/anamnese", json=self.payload, headers=self.headers)

    def test_validation_and_normalization(self):
        self.answers.update({"exames.hemograma_data": "2099-01-01",
                             "equipe.endocrinologista": "ignorar"})
        with patch.object(db, "receive_anamnese", return_value=True) as save:
            self.assertEqual(self.post().json(), {"status": "recebida"})
            _, saved = save.call_args.args
            self.assertNotIn("exames.hemograma_data", saved)
            self.assertNotIn("equipe.endocrinologista", saved)
            self.assertEqual(saved["dor.intensidade"], 0)
            self.assertEqual(saved["rotina.agua"], 2.5)
            self.assertEqual(saved["paciente.nascimento"], "2000-02-29")
            self.answers["dor.atual"] = "Não"
            self.assertEqual(self.post().status_code, 200)
            self.assertNotIn("dor.intensidade", save.call_args.args[1])

    def test_contact_other_dates_numbers_options_and_notice(self):
        self.answers.pop("paciente.email")
        self.answers.update({"objetivos.principal": "Outro", "paciente.nascimento": "2001-02-29",
                             "rotina.treinos": "2,5", "dor.intensidade": False, "rotina.sono": "inventado"})
        self.payload["notice_accepted"] = "sim"
        with patch.object(db, "receive_anamnese") as save:
            result = self.post()
            self.assertEqual(result.status_code, 422)
            self.assertEqual(set(result.json()["errors"]), {
                "paciente.email", "objetivos.outro", "paciente.nascimento", "rotina.treinos",
                "dor.intensidade", "rotina.sono", "aviso",
            })
            save.assert_not_called()

    def test_stage_validation_and_payload_limits(self):
        result = self.client.post("/api/anamnese/validar", headers=self.headers,
                                  json={"answers": {}, "section": 0})
        self.assertEqual(result.status_code, 422)
        result = self.client.post("/api/anamnese/validar", headers=self.headers,
                                  json={"answers": {}, "section": 1})
        self.assertEqual(result.status_code, 200)
        large = self.client.post("/api/anamnese", content=b" " * (intake.MAX_BODY + 1),
                                 headers={**self.headers, "content-type": "application/json"})
        self.assertEqual(large.status_code, 413)

    def test_retry_conflict_and_generic_confirmation(self):
        receipts = {}

        def receive(key, answers):
            digest = intake.receipt_digest(answers)
            return receipts.setdefault(key, digest) == digest

        with patch.object(db, "receive_anamnese", side_effect=receive) as save:
            self.assertEqual(self.post().json(), {"status": "recebida"})
            self.assertEqual(self.post().json(), {"status": "recebida"})
            self.answers["rotina.agua"] = "2.50"
            self.assertEqual(self.post().status_code, 200)
            self.answers["rotina.agua"] = "3"
            self.assertEqual(self.post().status_code, 409)
            self.assertEqual(len(receipts), 1)
            self.assertEqual(save.call_count, 4)

    def test_unavailable_db_allows_retry_and_never_echoes_answers(self):
        with patch.object(db, "receive_anamnese", side_effect=[RuntimeError("secret"), True]) as save:
            result = self.post()
            self.assertEqual(result.status_code, 503)
            self.assertNotIn("secret", result.text)
            self.assertNotIn("Fictícia", result.text)
            self.assertEqual(self.post().status_code, 200)
            self.assertEqual(save.call_args_list[0], save.call_args_list[1])

    def test_csrf_public_visibility_and_authenticated_receipts(self):
        with patch.object(db, "recent_anamneses") as queue:
            self.assertEqual(self.client.get("/relatorios").headers["location"], "/login")
            self.assertEqual(self.client.get("/api/anamnese").status_code, 405)
            self.assertEqual(self.client.get(f"/api/anamnese/{uuid4()}").status_code, 404)
            denied = self.client.post("/api/anamnese", json=self.payload,
                                      headers={**self.headers, "origin": "https://externo.example"})
            self.assertEqual(denied.status_code, 403)
            queue.assert_not_called()
            self.client.cookies.set("thiago_session", "fixture")
            queue.return_value = [{"nome": "<Pessoa Fictícia>", "status": "recebida",
                                   "local_time": datetime.now(timezone.utc),
                                   "respostas": "Este conteúdo não deve aparecer"}]
            with patch.object(db, "active_session", return_value=uuid4()):
                page = self.client.get("/relatorios")
            self.assertIn("&lt;Pessoa Fictícia&gt;", page.text)
            self.assertIn("Recebida", page.text)
            self.assertNotIn(queue.return_value[0]["respostas"], page.text)


if __name__ == "__main__":
    unittest.main()

