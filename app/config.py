import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.thiago", encoding="utf-8-sig")

RUNTIME_ROLE = "thiago_personal_app"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def connection_url(variable: str):
    raw = os.getenv(variable)
    if not raw:
        raise RuntimeError(f"Configure {variable}.")
    try:
        url = make_url(raw)
    except ArgumentError:
        raise RuntimeError(f"Confira o formato de {variable}.") from None
    if url.drivername != "postgresql+psycopg" or not url.host or not url.database:
        raise RuntimeError("Use uma URL PostgreSQL com psycopg e host explícito.")
    if set(url.query) - {"sslmode", "sslrootcert"}:
        raise RuntimeError("Parâmetros de conexão inválidos.")
    if variable == "THIAGO_DATABASE_URL":
        if url.username not in {RUNTIME_ROLE, f"{RUNTIME_ROLE}.{project_ref()}"}:
            raise RuntimeError("Configure o papel restrito de execução.")
    if url.host in LOCAL_HOSTS:
        return url
    ref = project_ref()
    direct = url.host == f"db.{ref}.supabase.co" and url.port in (None, 5432)
    pooler = (
        url.host.endswith(".pooler.supabase.com")
        and url.port == 5432
        and (url.username or "").endswith(f".{ref}")
    )
    if not ref or not (direct or pooler) or url.query.get("sslmode") != "verify-full":
        raise RuntimeError("Confirme o projeto de teste, a conexão direta ou pooler de sessão e TLS verify-full.")
    return url


def project_ref():
    ref = os.getenv("THIAGO_SUPABASE_TEST_REF", "")
    if ref and not re.fullmatch("[a-z0-9]{20}", ref):
        raise RuntimeError("Referência do projeto Supabase inválida.")
    return ref


def origin():
    value = os.getenv("THIAGO_ORIGIN", "http://127.0.0.1:8006").rstrip("/")
    parts = urlsplit(value)
    if (
        not parts.hostname or parts.path or parts.query or parts.fragment or parts.username is not None
        or not (parts.scheme == "https" or parts.scheme == "http" and parts.hostname in LOCAL_HOSTS)
    ):
        raise RuntimeError("Configure a origem exata do Thiago. HTTPS é obrigatório fora do loopback.")
    return value
