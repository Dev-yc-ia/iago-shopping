from psycopg.types.json import Jsonb
from sqlalchemy import text

from .db import engine


class AssessmentConflict(Exception):
    pass


def history(student):
    with engine().connect() as conn:
        students = conn.execute(text("SELECT id, nome FROM thiago_personal.alunos ORDER BY nome, id")).mappings().all()
        rows = conn.execute(text("""
            SELECT id, revisao, data, status, registrada_em FROM (
                SELECT DISTINCT ON (id) id, revisao, data, status, registrada_em
                FROM thiago_personal.avaliacao_versoes
                WHERE aluno_id = :student ORDER BY id, revisao DESC
            ) AS latest ORDER BY data DESC, registrada_em DESC
        """), {"student": student}).mappings().all() if student else []
    return students, rows


def load(student, key, revision=None):
    with engine().connect() as conn:
        return conn.execute(text("""
            SELECT id, revisao, data, status, autor, registrada_em, conteudo, laudo IS NOT NULL AS anexo
            FROM thiago_personal.avaliacao_versoes
            WHERE aluno_id = :student AND id = :key AND
                (CAST(:revision AS integer) IS NULL OR revisao = :revision)
            ORDER BY revisao DESC LIMIT 1
        """), {"student": student, "key": key, "revision": revision}).mappings().first()


def versions(student, key):
    with engine().connect() as conn:
        return conn.execute(text("""
            SELECT revisao, autor, status, registrada_em FROM thiago_personal.avaliacao_versoes
            WHERE aluno_id = :student AND id = :key ORDER BY revisao DESC
        """), {"student": student, "key": key}).mappings().all()


def original(student, key, revision):
    with engine().connect() as conn:
        return conn.scalar(text("""
            SELECT laudo FROM thiago_personal.avaliacao_versoes
            WHERE aluno_id = :student AND id = :key AND revisao = :revision
        """), {"student": student, "key": key, "revision": revision})


def save(student, key, revision, content, author, status, file):
    with engine().begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(CAST(:key AS text), 4006))"), {"key": key})
        prior = conn.execute(text("""
            SELECT aluno_id, revisao, conteudo, status, laudo
            FROM thiago_personal.avaliacao_versoes WHERE id = :key ORDER BY revisao DESC LIMIT 1
        """), {"key": key}).mappings().first()
        latest = prior["revisao"] if prior else 0
        if prior and prior["aluno_id"] != student:
            raise AssessmentConflict
        previous_file = prior["laudo"] if prior else None
        attachment = file if file is not None else previous_file
        if prior and (prior["conteudo"], prior["status"], previous_file) == (content, status, attachment):
            return latest
        if latest != revision or (prior and prior["status"] == "confirmada"):
            raise AssessmentConflict
        conn.execute(text("""
            INSERT INTO thiago_personal.avaliacao_versoes
                (id, revisao, aluno_id, data, status, autor, conteudo, laudo)
            VALUES (:key, :revision, :student, CAST(:date AS date), :status, :author, :content, :file)
        """), {"key": key, "revision": latest + 1, "student": student, "date": content["data"],
               "status": status, "author": author, "content": Jsonb(content), "file": attachment})
    return latest + 1

