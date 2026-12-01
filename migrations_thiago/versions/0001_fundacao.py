from alembic import op

revision = "tp_0001_fundacao"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("REVOKE ALL ON SCHEMA thiago_personal FROM PUBLIC")
    op.execute("""
        CREATE TABLE thiago_personal.profissionais (
            auth_user_id uuid PRIMARY KEY,
            email text NOT NULL UNIQUE CHECK (email = lower(btrim(email))),
            ativo boolean NOT NULL DEFAULT true
        )
    """)
    op.execute("""
        CREATE TABLE thiago_personal.sessoes (
            token_hash char(64) PRIMARY KEY,
            auth_user_id uuid NOT NULL REFERENCES thiago_personal.profissionais ON DELETE CASCADE,
            expira_em timestamptz NOT NULL
        )
    """)
    op.execute("CREATE INDEX sessoes_expira_em_idx ON thiago_personal.sessoes (expira_em)")
    op.execute("CREATE INDEX sessoes_auth_user_id_idx ON thiago_personal.sessoes (auth_user_id)")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA thiago_personal FROM PUBLIC")
    op.execute("GRANT USAGE ON SCHEMA thiago_personal TO thiago_personal_app")
    op.execute("GRANT SELECT ON thiago_personal.profissionais TO thiago_personal_app")
    op.execute("GRANT SELECT, INSERT, DELETE ON thiago_personal.sessoes TO thiago_personal_app")


def downgrade():
    raise RuntimeError("Reversão de estrutura exige plano próprio de preservação dos dados.")
