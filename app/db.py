from functools import lru_cache
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import create_engine, text
from psycopg.types.json import Jsonb

from . import intake

from .config import connection_url


@lru_cache
def engine():
    return create_engine(
        connection_url("THIAGO_DATABASE_URL"),
        connect_args={"connect_timeout": 5},
        pool_pre_ping=True,
        hide_parameters=True,
        isolation_level="READ COMMITTED",
    )


def professional(uid):
    with engine().connect() as conn:
        return bool(conn.scalar(text(
            "SELECT ativo FROM thiago_personal.profissionais WHERE auth_user_id = :uid"
        ), {"uid": UUID(uid)}))


def recovery_allowed(email):
    with engine().connect() as conn:
        return bool(conn.scalar(text(
            "SELECT ativo FROM thiago_personal.profissionais WHERE email = :email"
        ), {"email": email}))


def digest(token):
    return sha256(token.encode()).hexdigest()


def create_session(token, uid, seconds, previous):
    with engine().begin() as conn:
        conn.execute(text("DELETE FROM thiago_personal.sessoes WHERE expira_em <= now() OR token_hash = :old"),
                     {"old": digest(previous)})
        conn.execute(text("""
            INSERT INTO thiago_personal.sessoes (token_hash, auth_user_id, expira_em)
            VALUES (:hash, :uid, now() + make_interval(secs => :seconds))
        """), {"hash": digest(token), "uid": UUID(uid), "seconds": seconds})


def active_session(token):
    with engine().connect() as conn:
        return conn.scalar(text("""
            SELECT s.auth_user_id FROM thiago_personal.sessoes s
            JOIN thiago_personal.profissionais p USING (auth_user_id)
            WHERE s.token_hash = :hash AND s.expira_em > now() AND p.ativo
        """), {"hash": digest(token)})


def end_session(token):
    with engine().begin() as conn:
        conn.execute(text("DELETE FROM thiago_personal.sessoes WHERE token_hash = :hash"),
                     {"hash": digest(token)})


def end_professional_sessions(uid):
    with engine().begin() as conn:
        conn.execute(text("DELETE FROM thiago_personal.sessoes WHERE auth_user_id = :uid"),
                     {"uid": UUID(uid)})


def receive_anamnese(key, answers):
    fingerprint = intake.receipt_digest(answers)
    with engine().connect().execution_options(isolation_level="READ COMMITTED") as conn, conn.begin():
        inserted = conn.scalar(text("""
            INSERT INTO thiago_personal.anamneses
                (id, nome, catalogo_versao, aviso_versao, respostas, chave_envio, hash_envio)
            VALUES (:id, :name, :version, :notice, :answers, :key, :fingerprint)
            ON CONFLICT (chave_envio) DO NOTHING
            RETURNING id
        """), {"id": uuid4(), "name": answers["paciente.nome_completo"],
               "version": intake.VERSION, "notice": intake.NOTICE_VERSION,
               "answers": Jsonb(answers), "key": key, "fingerprint": fingerprint})
        if inserted:
            return True
        # A separate statement takes a fresh snapshot after a concurrent insert commits.
        prior = conn.scalar(text("""
            SELECT hash_envio FROM thiago_personal.anamneses WHERE chave_envio = :key
        """), {"key": key})
        return prior == fingerprint


def recent_anamneses(query=""):
    with engine().connect() as conn:
        rows = conn.execute(text("""
            SELECT id, nome, recebida_em, status
            FROM thiago_personal.anamneses
            WHERE :term = '' OR strpos(lower(nome), lower(:term)) > 0
            ORDER BY recebida_em DESC, id DESC
            LIMIT 50
        """), {"term": query}).mappings()
        return [dict(row, local_time=row["recebida_em"].astimezone(intake.PRACTITIONER_ZONE))
                for row in rows]
