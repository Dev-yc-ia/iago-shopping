"""Private report workflow. Changes serialize on the source receipt."""
from uuid import uuid4

from psycopg.types.json import Jsonb
from sqlalchemy import text

from .db import engine

EMPTY = {"proposta": "", "justificativa": "", "passos": "", "notas": "", "sugestoes": True}


class ReportError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


def get_case(conn, ficha, lock=False):
    if lock:
        conn.execute(text("SELECT id FROM thiago_personal.anamneses WHERE id = :id FOR UPDATE"),
                     {"id": ficha}).first()
    query = """
        SELECT a.id, a.nome, a.recebida_em, a.status, a.aluno_id, a.catalogo_versao,
               a.aviso_versao, a.respostas, s.nome AS aluno_nome, d.revisao, d.conteudo
        FROM thiago_personal.anamneses a
        LEFT JOIN thiago_personal.alunos s ON s.id = a.aluno_id
        LEFT JOIN thiago_personal.relatorio_rascunhos d ON d.ficha_id = a.id
        WHERE a.id = :id
    """
    row = conn.execute(text(query), {"id": ficha}).mappings().first()
    if row is None:
        raise ReportError("Ficha não encontrada.", 404)
    return dict(row, revisao=row["revisao"] or 0, conteudo=row["conteudo"] or dict(EMPTY))


def load_case(ficha, student_query):
    with engine().connect() as conn:
        case = get_case(conn, ficha)
        students = conn.execute(text("""
            SELECT id, nome FROM thiago_personal.alunos
            WHERE id = :linked OR strpos(lower(nome), lower(:term)) > 0 OR :term = ''
            ORDER BY nome, id LIMIT 100
        """), {"linked": case["aluno_id"], "term": student_query}).mappings().all()
        versions = conn.execute(text("""
            SELECT revisao, aprovado_em, autor
            FROM thiago_personal.relatorio_versoes
            WHERE ficha_id = :id ORDER BY revisao DESC
        """), {"id": ficha}).mappings().all()
    return case, students, versions


def _write_draft(conn, case, content, user):
    revision = case["revisao"] + 1
    conn.execute(text("""
        INSERT INTO thiago_personal.relatorio_rascunhos (ficha_id, revisao, conteudo, autor)
        VALUES (:id, :revision, :content, :user)
        ON CONFLICT (ficha_id) DO UPDATE SET
            revisao = EXCLUDED.revisao, conteudo = EXCLUDED.conteudo,
            autor = EXCLUDED.autor, alterado_em = now()
    """), {"id": case["id"], "revision": revision, "content": Jsonb(content), "user": user})
    conn.execute(text("""
        UPDATE thiago_personal.anamneses SET status = 'em_revisao' WHERE id = :id
    """), {"id": case["id"]})
    return dict(case, revisao=revision, conteudo=content, status="em_revisao")


def link_student(ficha, student, new_name, user, revision):
    with engine().begin() as conn:
        case = get_case(conn, ficha, lock=True)
        if new_name and new_name.casefold() == (case["aluno_nome"] or "").casefold():
            return
        if not new_name and student and student == case["aluno_id"]:
            return
        if revision != case["revisao"]:
            raise ReportError("A ficha mudou. Confira o vínculo atual e tente novamente.")
        if new_name:
            student = uuid4()
            conn.execute(text("INSERT INTO thiago_personal.alunos (id, nome) VALUES (:id, :name)"),
                         {"id": student, "name": new_name})
        elif not conn.scalar(text("SELECT id FROM thiago_personal.alunos WHERE id = :id"), {"id": student}):
            raise ReportError("Selecione um aluno cadastrado.", 422)
        if student != case["aluno_id"]:
            conn.execute(text("UPDATE thiago_personal.anamneses SET aluno_id = :student WHERE id = :id"),
                         {"student": student, "id": ficha})
            _write_draft(conn, case, case["conteudo"], user)


def prepare(ficha, revision, content, user, action, expected_student):
    with engine().begin() as conn:
        case = get_case(conn, ficha, lock=True)
        replay = (case["revisao"] == revision + 1 and content == case["conteudo"] and action != "preview")
        if expected_student != case["aluno_id"] or (revision != case["revisao"] and not replay):
            raise ReportError("A ficha mudou em outra edição. Confira a revisão atual antes de prosseguir.")
        if action == "approve" and (not case["aluno_id"] or not content["proposta"]):
            raise ReportError("Vincule um aluno e escreva a proposta inicial antes de aprovar.", 422)
        if action == "preview":
            return dict(case, conteudo=content)
        if case["revisao"] == 0 or content != case["conteudo"]:
            return _write_draft(conn, case, content, user)
        return case


def version_exists(ficha, revision):
    with engine().connect() as conn:
        return conn.scalar(text("""
            SELECT EXISTS(SELECT FROM thiago_personal.relatorio_versoes
                          WHERE ficha_id = :id AND revisao = :revision)
        """), {"id": ficha, "revision": revision})


def approve(ficha, revision, user, approved_at, snapshot, pdf):
    with engine().begin() as conn:
        current = get_case(conn, ficha, lock=True)
        if current["revisao"] != revision:
            raise ReportError("A revisão mudou durante a geração. Confira o conteúdo atual e tente novamente.")
        conn.execute(text("""
            INSERT INTO thiago_personal.relatorio_versoes
                (ficha_id, revisao, autor, aprovado_em, conteudo, pdf)
            VALUES (:id, :revision, :user, :approved, :content, :pdf)
            ON CONFLICT (ficha_id, revisao) DO NOTHING
        """), {"id": ficha, "revision": revision, "user": user, "approved": approved_at,
               "content": Jsonb(snapshot), "pdf": pdf})
        conn.execute(text("UPDATE thiago_personal.anamneses SET status = 'aprovada' WHERE id = :id"),
                     {"id": ficha})


def download(ficha, revision):
    with engine().connect() as conn:
        return conn.scalar(text("""
            SELECT pdf FROM thiago_personal.relatorio_versoes
            WHERE ficha_id = :id AND revisao = :revision
        """), {"id": ficha, "revision": revision})

