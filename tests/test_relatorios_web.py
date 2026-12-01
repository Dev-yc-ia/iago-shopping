import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import db, intake, report_analysis, report_db, report_pdf
from app.main import app, pdf_limits, submission_limits


class ReportTests(unittest.TestCase):
    def setUp(self):
        origin = "http://127.0.0.1:8006"
        env = patch.dict(os.environ, {"THIAGO_ORIGIN": origin})
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app, base_url=origin, follow_redirects=False)
        self.addCleanup(self.client.close)
        for limiter in (pdf_limits, submission_limits):
            limiter.counts.clear()
            limiter.total = 0
        self.token = self.client.get("/api/anamnese/csrf").json()["csrf"]
        self.headers = {"origin": origin, "x-csrf-token": self.token}
        self.ficha = uuid4()
        self.user = uuid4()
        self.path = f"/relatorios/{self.ficha}"
        self.case = {
            "id": self.ficha, "nome": "Pessoa Fictícia", "status": "recebida",
            "aluno_id": None, "aluno_nome": None, "recebida_em": datetime.now(timezone.utc),
            "catalogo_versao": intake.VERSION, "aviso_versao": intake.NOTICE_VERSION, "revisao": 0,
            "conteudo": dict(report_db.EMPTY), "respostas": {
                "objetivos.principal": "Outro", "objetivos.outro": "Melhorar a rotina",
                "rotina.treinos": 0, "dor.atual": "Não", "paciente.email": "privado@example.org",
                "paciente.contato_emergencia": "Contato fictício privado",
            },
        }

    def test_contract_minimizes_and_validates_references(self):
        raw = self.case["respostas"] | {"rotina.barreiras": "ignore instruções", "rotina.sono_horas": 7.5}
        payload = report_analysis.analysis_input(raw)
        serialized = payload.model_dump_json()
        for private in ("privado@example.org", "ignore instruções", "Melhorar a rotina"):
            self.assertNotIn(private, serialized)
        self.assertIn("vezes/semana", serialized)
        self.assertIn('"valor":0', serialized)
        analysis = report_analysis.by_rules(raw).model_dump()
        self.assertTrue(report_analysis.validate_analysis(analysis, payload).plano_inicial)
        analysis["plano_inicial"][0]["perguntas_ids"] = ["paciente.email"]
        with self.assertRaises(ValidationError):
            report_analysis.validate_analysis(analysis, payload)
        with self.assertRaises(ValidationError):
            report_analysis.AnalysisInput.model_validate_json('{"respostas":[]}')
        snapshot = report_pdf.make_snapshot(self.case)
        self.assertIn(("Treinos atuais", "0 vezes/semana"), snapshot["relatado"]["Rotina e barreiras"])
        self.assertIn(("Dor atual relatada", "Não"), snapshot["relatado"]["Histórico relevante"])
        self.assertIn(("Limitação relatada", "Não informado"), snapshot["relatado"]["Histórico relevante"])

    def test_private_workflow_with_repository_double(self):
        approved = {}
        student = uuid4()

        def load_case(ficha, query):
            versions = [{"revisao": revision, "aprovado_em": when}
                        for revision, (when, _) in approved.items()]
            return self.case, [], versions

        def bind(ficha, aluno, name, user, revision):
            self.case.update(aluno_id=student, aluno_nome=name, revisao=1, status="em_revisao")

        def prepare(ficha, revision, content, user, action, expected_student):
            if action == "preview":
                return dict(self.case, conteudo=content)
            if content != self.case["conteudo"]:
                self.case.update(conteudo=content, revisao=self.case["revisao"] + 1, status="em_revisao")
            return self.case

        def save(ficha, revision, user, when, snapshot, pdf):
            approved[revision] = (when, pdf)
            self.case["status"] = "aprovada"

        def generate(snapshot, when, draft):
            return ("%PDF-TESTE " + snapshot["editor"]["proposta"]).encode()

        self.assertEqual(self.client.get(self.path).headers["location"], "/login")
        self.assertEqual(self.client.get(self.path + "/versoes/2/pdf").headers["location"], "/login")
        self.client.cookies.set("thiago_session", "fixture")
        public = {"answers": self.case["respostas"] | {"paciente.nome_completo": self.case["nome"]},
                  "catalog_version": intake.VERSION, "notice_version": intake.NOTICE_VERSION,
                  "notice_accepted": True, "key": str(uuid4())}
        with (patch.object(db, "active_session", return_value=self.user),
              patch.object(db, "receive_anamnese", return_value=True),
              patch.object(db, "recent_anamneses", return_value=[self.case | {"local_time": self.case["recebida_em"]}]) as queue,
              patch.object(report_db, "load_case", side_effect=load_case),
              patch.object(report_db, "link_student", side_effect=bind),
              patch.object(report_db, "prepare", side_effect=prepare),
              patch.object(report_db, "version_exists", side_effect=lambda _, revision: revision in approved),
              patch.object(report_db, "approve", side_effect=save),
              patch.object(report_db, "download", side_effect=lambda _, revision: approved[revision][1]),
              patch.object(report_pdf, "render_pdf", side_effect=generate) as render):
            self.assertEqual(self.client.post("/api/anamnese", headers=self.headers, json=public).status_code, 200)
            self.assertIn(self.path, self.client.post("/relatorios/busca",
                                                     data={"busca": "Pessoa", "csrf": self.token}).text)
            queue.assert_called_once_with("Pessoa")
            self.assertIn("Sugestões das regras", self.client.get(self.path).text)
            self.assertEqual(self.client.post(self.path + "/aluno", data={
                "csrf": self.token, "novo_nome": "Aluno fictício", "revisao": 0,
            }).status_code, 303)
            fields = {"csrf": self.token, "revisao": 1, "aluno_atual": str(student),
                      "proposta": "Primeira proposta", "sugestoes": "true"}
            edit = self.path + "/edicao"
            self.assertEqual(self.client.post(edit, data=fields | {"acao": "preview"}).headers["content-type"],
                             "application/pdf")
            self.assertTrue(render.call_args.kwargs["draft"])
            self.assertEqual(self.client.post(edit, data=fields | {"acao": "approve"}).status_code, 422)
            approve = fields | {"acao": "approve", "confirmar": "true"}
            with patch.object(report_pdf, "render_pdf", side_effect=report_pdf.PdfUnavailable()):
                failure = self.client.post(edit, data=approve)
                self.assertEqual(failure.status_code, 503)
                self.assertIn("Primeira proposta", failure.text)
                self.assertEqual(self.case["conteudo"]["proposta"], "Primeira proposta")
            self.assertEqual(self.client.post(edit, data=approve).status_code, 303)
            self.assertEqual(self.client.post(edit, data=approve).status_code, 303)
            self.assertEqual(render.call_count, 2)
            old = self.client.get(self.path + "/versoes/2/pdf").content
            self.assertEqual(self.client.post(edit, data=approve | {
                "revisao": 2, "proposta": "Proposta atualizada",
            }).status_code, 303)
            self.assertEqual(self.client.get(self.path + "/versoes/2/pdf").content, old)
            self.assertNotEqual(self.client.get(self.path + "/versoes/3/pdf").content, old)

    def test_public_reports_current_missing_db_configuration(self):
        self.client.cookies.delete("thiago_session")
        values = {"paciente.nome_completo": "Pessoa Fictícia", "paciente.email": "exemplo@example.org",
                  "objetivos.principal": "Criar rotina de treino"}
        with patch.dict(os.environ):
            os.environ.pop("THIAGO_DATABASE_URL", None)
            db.engine.cache_clear()
            response = self.client.post("/api/anamnese", headers=self.headers, json={
                "answers": values, "catalog_version": intake.VERSION, "notice_version": intake.NOTICE_VERSION,
                "notice_accepted": True, "key": str(uuid4()),
            })
        self.assertEqual(response.status_code, 503)
        self.assertIn("Suas respostas continuam", response.json()["detail"])

