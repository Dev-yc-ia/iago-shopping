"""Integration test for a disposable, already migrated PostgreSQL database."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app import db, intake
from app.config import LOCAL_HOSTS, connection_url


@unittest.skipUnless(os.getenv("THIAGO_INTAKE_TEST_URL"), "Configure o banco local descartável.")
class PostgresIntakeTests(unittest.TestCase):
    def test_concurrent_receipt_and_isolation(self):
        owner_url = connection_url("THIAGO_INTAKE_TEST_URL")
        runtime_url = connection_url("THIAGO_DATABASE_URL")
        self.assertIn(owner_url.host, LOCAL_HOSTS)
        self.assertTrue(owner_url.database.endswith("_test"))
        self.assertEqual(
            (owner_url.host, owner_url.port, owner_url.database),
            (runtime_url.host, runtime_url.port, runtime_url.database),
        )
        owner = create_engine(owner_url, hide_parameters=True)
        self.addCleanup(owner.dispose)
        key = uuid4()

        def remove_fixture():
            with owner.begin() as conn:
                conn.execute(text("DELETE FROM thiago_personal.anamneses WHERE chave_envio = :key"),
                             {"key": key})

        self.addCleanup(remove_fixture)
        answers = {"paciente.nome_completo": f"Ficha fictícia {key}", "paciente.email": "teste@example.org",
                   "dor.atual": "Sim", "dor.intensidade": 0,
                   "objetivos.principal": "Criar rotina de treino"}
        ready = Barrier(2, timeout=10)

        def submit():
            ready.wait()
            return db.receive_anamnese(key, answers)

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(submit), pool.submit(submit)]
            self.assertEqual([job.result(timeout=20) for job in jobs], [True, True])

        self.assertFalse(db.receive_anamnese(key, dict(answers, **{"dor.intensidade": 1})))
        with owner.connect() as conn:
            row = conn.execute(text("""
                SELECT aluno_id, status, catalogo_versao, aviso_versao, respostas
                FROM thiago_personal.anamneses WHERE chave_envio = :key
            """), {"key": key}).one()
        self.assertEqual(tuple(row), (None, "recebida", intake.VERSION, intake.NOTICE_VERSION, answers))
        self.assertIn(answers["paciente.nome_completo"], [row["nome"] for row in db.recent_anamneses()])
        with db.engine().connect() as conn, self.assertRaises(DBAPIError) as denied:
            conn.execute(text("UPDATE thiago_personal.anamneses SET respostas = '{}' WHERE chave_envio = :key"),
                         {"key": key})
        self.assertEqual(denied.exception.orig.sqlstate, "42501")

