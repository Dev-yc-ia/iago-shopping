from alembic import op

revision = "tp_0002_anamneses"
down_revision = "tp_0001_fundacao"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE thiago_personal.anamneses (
            id uuid PRIMARY KEY,
            recebida_em timestamptz NOT NULL DEFAULT now(),
            status text NOT NULL DEFAULT 'recebida',
            aluno_id uuid,
            nome text NOT NULL,
            catalogo_versao text NOT NULL,
            aviso_versao text NOT NULL,
            respostas jsonb NOT NULL CHECK (jsonb_typeof(respostas) = 'object'),
            chave_envio uuid NOT NULL UNIQUE,
            hash_envio text NOT NULL CHECK (length(hash_envio) = 64)
        )
    """)
    op.execute("""
        CREATE INDEX anamneses_fila_idx
        ON thiago_personal.anamneses (recebida_em DESC, id DESC)
    """)
    op.execute("REVOKE ALL ON thiago_personal.anamneses FROM PUBLIC")
    op.execute("""
        GRANT INSERT (id, nome, catalogo_versao, aviso_versao, respostas, chave_envio, hash_envio),
              SELECT (id, nome, recebida_em, status, chave_envio, hash_envio)
        ON thiago_personal.anamneses TO thiago_personal_app
    """)


def downgrade():
    raise RuntimeError("Reversão de estrutura exige plano próprio de preservação dos dados.")

