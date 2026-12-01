import os

from sqlalchemy import text

from .config import RUNTIME_ROLE


def verify_isolation(conn, remote, installed):
    runtime = {"role": RUNTIME_ROLE}
    role = conn.execute(text("""
        SELECT rolcanlogin AND NOT (rolsuper OR rolcreaterole OR rolcreatedb
             OR rolreplication OR rolbypassrls) AS restricted,
             rolname = current_user AS migration_is_runtime,
             EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid) AS memberships
        FROM pg_roles WHERE rolname = :role
    """), runtime).one_or_none()
    if not role or not role.restricted or role.migration_is_runtime or role.memberships:
        raise RuntimeError("Provisione um papel de execução distinto e sem privilégios administrativos ou vínculos.")

    other_roles = {"anon", "authenticated", "service_role"}
    iago_roles = set(os.getenv("THIAGO_IAGO_DB_ROLES", "").split())
    if remote and not iago_roles:
        raise RuntimeError("Informe os papéis SQL efetivos do Iago de teste.")
    other_roles.update(iago_roles)
    required_roles = other_roles if remote else iago_roles
    if required_roles:
        found = conn.scalars(text("SELECT rolname FROM pg_roles WHERE rolname = ANY(:roles)"),
                             {"roles": sorted(required_roles)}).all()
        if set(found) != required_roles:
            raise RuntimeError("Algum papel informado do Iago ou da API está ausente no destino.")

    cross_access = conn.execute(text("""
        SELECT n.nspname, c.relname
        FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'thiago_personal')
          AND n.nspname NOT LIKE 'pg_%'
          AND has_schema_privilege(:role, n.oid, 'USAGE')
          AND CASE
            WHEN c.relkind = 'S' THEN has_sequence_privilege(:role, c.oid, 'USAGE,SELECT,UPDATE')
            WHEN c.relkind IN ('r','p','v','m','f')
              THEN has_table_privilege(:role, c.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                   OR has_any_column_privilege(:role, c.oid, 'SELECT,INSERT,UPDATE,REFERENCES')
            ELSE false
          END
        LIMIT 1
    """), runtime).first()
    schema_create = conn.scalar(text("""
        SELECT EXISTS (
            SELECT FROM pg_namespace WHERE nspname <> 'thiago_personal'
            AND nspname NOT LIKE 'pg_%' AND has_schema_privilege(:role, oid, 'CREATE')
        ) OR has_database_privilege(:role, current_database(), 'CREATE')
    """), runtime)
    public_definer = conn.scalar(text("""
        SELECT EXISTS (
            SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema', 'thiago_personal')
              AND p.prosecdef AND has_schema_privilege(:role, n.oid, 'USAGE')
              AND has_function_privilege(:role, p.oid, 'EXECUTE')
        )
    """), runtime)
    if cross_access or schema_create or public_definer:
        raise RuntimeError("O papel Thiago tem acesso efetivo fora do schema dedicado. Revise grants e PUBLIC.")

    schema = conn.scalar(text("SELECT to_regnamespace('thiago_personal')"))
    if not schema and not installed:
        return
    outsiders = conn.scalar(text("""
        SELECT EXISTS (
           SELECT FROM pg_roles WHERE rolname = ANY(:roles)
             AND has_schema_privilege(oid, 'thiago_personal', 'USAGE,CREATE')
        ) OR EXISTS (
           SELECT FROM pg_namespace n, aclexplode(coalesce(n.nspacl, acldefault('n', n.nspowner))) acl
             WHERE n.nspname = 'thiago_personal' AND acl.grantee = 0
        )
    """), {"roles": sorted(other_roles)})
    if outsiders:
        raise RuntimeError("Há acesso efetivo de outros aplicativos, clientes da API ou PUBLIC ao schema Thiago.")
    if not installed:
        return

    correct = conn.scalar(text("""
        SELECT has_schema_privilege(:role, 'thiago_personal', 'USAGE')
            AND NOT has_schema_privilege(:role, 'thiago_personal', 'CREATE')
            AND has_table_privilege(:role, 'thiago_personal.profissionais', 'SELECT')
            AND NOT has_table_privilege(:role, 'thiago_personal.profissionais', 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
            AND NOT has_any_column_privilege(:role, 'thiago_personal.profissionais', 'INSERT,UPDATE,REFERENCES')
            AND has_table_privilege(:role, 'thiago_personal.sessoes', 'SELECT')
            AND has_table_privilege(:role, 'thiago_personal.sessoes', 'INSERT')
            AND has_table_privilege(:role, 'thiago_personal.sessoes', 'DELETE')
            AND NOT has_table_privilege(:role, 'thiago_personal.sessoes', 'UPDATE,TRUNCATE,REFERENCES,TRIGGER')
            AND NOT has_any_column_privilege(:role, 'thiago_personal.sessoes', 'UPDATE,REFERENCES')
            AND NOT has_table_privilege(:role, 'thiago_personal.alembic_version',
                'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
    """), runtime)
    if not correct:
        raise RuntimeError("Os privilégios instalados divergem do contrato da fundação.")

    revision = conn.scalar(text("SELECT version_num FROM thiago_personal.alembic_version"))
    assessments = revision == "tp_0004_avaliacoes"
    reports = assessments or revision == "tp_0003_relatorios"
    if conn.scalar(text("SELECT to_regclass('thiago_personal.anamneses') IS NOT NULL")):
        verify_intake_grants(conn, runtime, reports)
    elif reports or revision == "tp_0002_anamneses":
        raise RuntimeError("A tabela de recebimentos não foi criada.")
    if reports:
        for table in ("alunos", "relatorio_rascunhos", "relatorio_versoes"):
            verify_report_grants(conn, runtime, sorted(other_roles), table)
    if assessments:
        verify_report_grants(conn, runtime, sorted(other_roles), "avaliacao_versoes")


def verify_intake_grants(conn, runtime, reports=False):
    select_columns = ["id", "nome", "recebida_em", "status", "chave_envio", "hash_envio"]
    if reports:
        select_columns += ["aluno_id", "catalogo_versao", "aviso_versao", "respostas"]
    correct = conn.scalar(text("""
        SELECT bool_and(
            has_column_privilege(:role, c.oid, a.attnum, 'SELECT') =
                (a.attname = ANY(:select_columns))
            AND has_column_privilege(:role, c.oid, a.attnum, 'INSERT') =
                (a.attname IN ('id','nome','catalogo_versao','aviso_versao','respostas','chave_envio','hash_envio'))
            AND has_column_privilege(:role, c.oid, a.attnum, 'UPDATE') =
                (:reports AND a.attname IN ('aluno_id', 'status'))
            AND NOT has_column_privilege(:role, c.oid, a.attnum, 'REFERENCES')
        )
        AND NOT has_table_privilege(:role, 'thiago_personal.anamneses',
            'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
        FROM pg_class c JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE c.oid = 'thiago_personal.anamneses'::regclass
          AND a.attnum > 0 AND NOT a.attisdropped
    """), {**runtime, "select_columns": select_columns, "reports": reports})
    if not correct:
        raise RuntimeError("Os privilégios da tabela de recebimentos excedem ou divergem do contrato.")


def verify_report_grants(conn, runtime, outsiders, table):
    correct = conn.scalar(text("""
        SELECT has_table_privilege(:role, c.oid, 'SELECT')
            AND has_table_privilege(:role, c.oid, 'INSERT')
            AND NOT has_table_privilege(:role, c.oid, 'UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
            AND NOT EXISTS (
                SELECT FROM pg_roles r WHERE r.rolname = ANY(:outsiders)
                  AND (has_table_privilege(r.oid, c.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                       OR has_any_column_privilege(r.oid, c.oid, 'SELECT,INSERT,UPDATE,REFERENCES'))
            )
            AND NOT EXISTS (
                SELECT FROM aclexplode(coalesce(c.relacl, acldefault('r', c.relowner))) AS acl
                 WHERE acl.grantee = 0
            )
            AND (
                SELECT bool_and(
                    has_column_privilege(:role, c.oid, a.attnum, 'UPDATE') =
                        (:draft AND a.attname IN ('revisao', 'conteudo', 'autor', 'alterado_em'))
                    AND NOT has_column_privilege(:role, c.oid, a.attnum, 'REFERENCES')
                    AND NOT EXISTS (
                        SELECT FROM aclexplode(a.attacl) AS acl WHERE acl.grantee = 0
                    )
                ) FROM pg_attribute a
                WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
            )
        FROM pg_class c WHERE c.oid = to_regclass(:table)
    """), {**runtime, "outsiders": outsiders, "table": f"thiago_personal.{table}",
           "draft": table == "relatorio_rascunhos"})
    if not correct:
        raise RuntimeError("Os privilégios dos relatórios excedem ou divergem do contrato.")
