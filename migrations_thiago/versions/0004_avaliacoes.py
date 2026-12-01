from alembic import op

revision = "tp_0004_avaliacoes"
down_revision = "tp_0003_relatorios"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE thiago_personal.avaliacao_versoes (
            id uuid NOT NULL,
            revisao integer NOT NULL CHECK (revisao > 0),
            aluno_id uuid NOT NULL REFERENCES thiago_personal.alunos(id),
            data date NOT NULL,
            status text NOT NULL CHECK (status IN ('rascunho', 'confirmada')),
            autor uuid NOT NULL REFERENCES thiago_personal.profissionais(auth_user_id),
            registrada_em timestamptz NOT NULL DEFAULT now(),
            conteudo jsonb NOT NULL CHECK (jsonb_typeof(conteudo) = 'object'),
            laudo bytea CHECK (octet_length(laudo) BETWEEN 5 AND 5242880),
            PRIMARY KEY (id, revisao)
        )
    """)
    op.execute("CREATE INDEX avaliacao_aluno_idx ON thiago_personal.avaliacao_versoes (aluno_id, id, revisao DESC)")
    op.execute("REVOKE ALL ON thiago_personal.avaliacao_versoes FROM PUBLIC")
    op.execute("GRANT SELECT, INSERT ON thiago_personal.avaliacao_versoes TO thiago_personal_app")


def downgrade():
    raise RuntimeError("Reversão exige preservar as avaliações e os laudos.")

