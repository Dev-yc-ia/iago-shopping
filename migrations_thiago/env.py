import os

from alembic import context
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.config import LOCAL_HOSTS, RUNTIME_ROLE, connection_url, project_ref
from app.isolation import verify_isolation

OPTIONS = {"version_table": "alembic_version", "version_table_schema": "thiago_personal"}
BOOTSTRAP = "CREATE SCHEMA IF NOT EXISTS thiago_personal"


def offline():
    context.configure(dialect_name="postgresql", **OPTIONS)
    with context.begin_transaction():
        context.execute(BOOTSTRAP)
        context.run_migrations()


def online():
    url = connection_url("THIAGO_MIGRATION_URL")
    remote = url.host not in LOCAL_HOSTS
    engine = create_engine(url, poolclass=NullPool, hide_parameters=True,
                           connect_args={"connect_timeout": 5})
    if context.get_x_argument(as_dictionary=True).get("audit") == "1":
        with engine.begin() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            installed = conn.scalar(text(
                "SELECT to_regclass('thiago_personal.alembic_version') IS NOT NULL"
            ))
            verify_isolation(conn, remote, installed)
        print("Verificação SQL concluída.")
        return

    if remote and os.getenv("THIAGO_CONFIRMED_MIGRATION_REF") != project_ref():
        raise RuntimeError("Confirme o destino de teste após a revisão do projeto e do SQL.")
    with engine.begin() as conn:
        conn.execute(text("SELECT pg_advisory_xact_lock(1935806019, 8006)"))
        verify_isolation(conn, remote, installed=False)
        existing = conn.scalar(text("SELECT to_regnamespace('thiago_personal') IS NOT NULL"))
        if existing and not conn.scalar(text("""
            SELECT nspowner = to_regrole(current_user)
               AND to_regclass('thiago_personal.alembic_version') IS NOT NULL
            FROM pg_namespace WHERE nspname = 'thiago_personal'
        """)):
            raise RuntimeError("O schema existente precisa pertencer ao operador e ter o histórico Thiago.")
        conn.execute(text(BOOTSTRAP))
        context.configure(connection=conn, **OPTIONS)
        context.run_migrations()
        verify_isolation(conn, remote, installed=True)


if context.is_offline_mode():
    offline()
else:
    online()
