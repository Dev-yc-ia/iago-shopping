from alembic import op

revision = "tp_0003_relatorios"
down_revision = "tp_0002_anamneses"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE thiago_personal.alunos (
            id uuid PRIMARY KEY,
            nome text NOT NULL CHECK (length(nome) BETWEEN 1 AND 300)
        )
    """)
    op.execute("""
        ALTER TABLE thiago_personal.anamneses
        ADD FOREIGN KEY (aluno_id) REFERENCES thiago_personal.alunos (id),
        ADD CHECK (status IN ('recebida', 'em_revisao', 'aprovada'))
    """)
    op.execute("""
        CREATE TABLE thiago_personal.relatorio_rascunhos (
            ficha_id uuid PRIMARY KEY REFERENCES thiago_personal.anamneses (id),
            revisao integer NOT NULL CHECK (revisao > 0),
            conteudo jsonb NOT NULL,
            autor uuid NOT NULL REFERENCES thiago_personal.profissionais (auth_user_id),
            alterado_em timestamptz NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE thiago_personal.relatorio_versoes (
            ficha_id uuid REFERENCES thiago_personal.anamneses (id),
            revisao integer CHECK (revisao > 0),
            autor uuid NOT NULL REFERENCES thiago_personal.profissionais (auth_user_id),
            aprovado_em timestamptz NOT NULL,
            conteudo jsonb NOT NULL,
            pdf bytea NOT NULL CHECK (octet_length(pdf) BETWEEN 5 AND 5242880),
            PRIMARY KEY (ficha_id, revisao)
        )
    """)
    op.execute("""
        REVOKE ALL ON thiago_personal.alunos, thiago_personal.relatorio_rascunhos,
            thiago_personal.relatorio_versoes FROM PUBLIC
    """)
    op.execute("""
        GRANT SELECT (aluno_id, catalogo_versao, aviso_versao, respostas), UPDATE (aluno_id, status)
            ON thiago_personal.anamneses TO thiago_personal_app
    """)
    op.execute("""
        GRANT SELECT, INSERT ON thiago_personal.alunos, thiago_personal.relatorio_rascunhos,
            thiago_personal.relatorio_versoes TO thiago_personal_app
    """)
    op.execute("""
        GRANT UPDATE (revisao, conteudo, autor, alterado_em)
            ON thiago_personal.relatorio_rascunhos TO thiago_personal_app
    """)


def downgrade():
    raise RuntimeError("Reversão de estrutura exige plano próprio de preservação dos dados.")

