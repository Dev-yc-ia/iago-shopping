import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app import assessment, assessment_db, assessment_pdf, db
from app.main import app


class AssessmentTests(unittest.TestCase):
    def test_measurement_validation(self):
        data, errors = assessment.parse({
            "data": "2026-01-13", "teste_data": "2026-01-13", "protocolo": "Esteira",
            "velocidade_unidade": "km/h", "teste_peso": "79", "bio_peso": "79,1",
            "p_3_esquerdo": "31,5", "p_3_direito": "30,5", "mets": "12",
            "linha_0_minuto": "5", "linha_0_velocidade": "5", "linha_0_fc": "112",
            "linha_1_minuto": "11", "linha_1_velocidade": "11", "linha_1_fc": "173",
            "linha_2_minuto": "12", "linha_2_velocidade": "12",
        }, True)
        self.assertFalse(errors)
        values = assessment.form_values(data)
        self.assertEqual((values["teste_peso"], values["bio_peso"], values["mets"]), ("79", "79.1", "12"))
        self.assertEqual((values["p_3_esquerdo"], values["p_3_direito"]), ("31.5", "30.5"))
        self.assertEqual([line["fc"] for line in data["linhas"]], [112, 173, None])
        self.assertNotIn("vo2", values)
        self.assertIn("vo2", assessment.parse({"data": "2026-01-13", "vo2": "40"}, False)[1])
        self.assertEqual(assessment_pdf.suggestions("Peso: 79,1 kg\nMassa de gordura: 12 kg\nMassa de gordura: 15 kg"),
                         {"bio_peso": "79.1"})

    def test_routes_private_upload_retry_and_confirmation(self):
        student, other, author, key = uuid4(), uuid4(), uuid4(), uuid4()
        base = f"/acompanhamento/{student}/{key}"
        pdf = b"%PDF-1.7\nfixture\n%%EOF"
        rows = []
        students = [{"id": student, "nome": "Aluno fictício"}, {"id": other, "nome": "Outro aluno"}]

        def save(_student, _key, revision, content, user, status, file):
            rows.append(dict(id=key, data=date.fromisoformat(content["data"]), revisao=revision + 1,
                             status=status, autor=user, registrada_em=datetime.now(timezone.utc),
                             conteudo=content, anexo=bool(file or (rows and rows[-1]["anexo"]))))
            return revision + 1

        origin = "http://127.0.0.1:8006"
        with TestClient(app, base_url=origin, follow_redirects=False) as client:
            token = client.get("/api/anamnese/csrf").json()["csrf"]
            self.assertEqual(client.get(base + "/1/laudo").status_code, 303)
            client.cookies.set("thiago_session", "fixture")
            with (patch.object(db, "active_session", return_value=author) as active,
                  patch.object(db, "end_session"),
                  patch.object(assessment_db, "history", side_effect=lambda s: (students, rows if s == student else [])),
                  patch.object(assessment_db, "load", side_effect=lambda *args: rows[-1] if rows else None),
                  patch.object(assessment_db, "versions", side_effect=lambda *args: list(reversed(rows))),
                  patch.object(assessment_db, "save", side_effect=save),
                  patch.object(assessment_db, "original", return_value=pdf)):
                self.assertIn("Outro aluno", client.get("/acompanhamento").text)
                self.assertIn("Nova avaliação", client.get(f"/acompanhamento/{other}/nova").text)
                fields = {"csrf": token, "revisao": "0", "data": "2026-01-13", "acao": "extract"}
                def post(payload, file):
                    return client.post(base, data=payload, files={"laudo": file}, headers={"origin": origin})
                bad = post(fields, ("invalid.pdf", b"invalid", "application/pdf"))
                self.assertEqual(bad.status_code, 422)
                self.assertFalse(rows)
                with patch.object(assessment_pdf, "extract", return_value=({"bio_peso": "79.0"}, "")):
                    self.assertEqual(post(fields, ("fixture.pdf", pdf, "application/pdf")).status_code, 303)
                self.assertIn("Usar sugestão", client.get(base).text)
                self.assertEqual(client.get(base + "/1/laudo").content, pdf)
                fields.update(acao="confirm", revisao="1", bio_peso="79,1", bio_peso_origem="laudo")
                self.assertEqual(post(fields, ("", b"", "application/octet-stream")).status_code, 303)
                self.assertIn("Confirmada", client.get(f"/acompanhamento?aluno={student}").text)
                self.assertEqual(rows[-1]["conteudo"]["medicoes"][0]["valor"], "79.1")
                client.post("/logout", data={"csrf": token})
                active.return_value = None
                self.assertEqual(client.get(base + "/1/laudo").status_code, 303)

