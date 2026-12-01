"""Etapa B: alunos, usuários OIDC, convites, fichas e pareceres."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision='0001_etapa_b'
down_revision=None
branch_labels=None
depends_on=None

def upgrade():
    op.create_table('usuarios',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('issuer',sa.String(512),nullable=False),
        sa.Column('subject',sa.String(512),nullable=False),
        sa.Column('papel',sa.String(30),nullable=False),
        sa.Column('ativo',sa.Boolean(),nullable=False),
        sa.Column('criado_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint('issuer','subject',name='uq_usuario_oidc'),
        sa.CheckConstraint("papel IN ('profissional','admin')",name='ck_usuario_papel'))
    op.create_table('alunos',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('nome',sa.String(200),nullable=False),
        sa.Column('email',sa.String(320)),sa.Column('telefone',sa.String(40)),
        sa.Column('criado_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column('atualizado_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint('length(trim(nome)) > 0',name='ck_aluno_nome'))
    op.create_table('convites',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('aluno_id',sa.Uuid(),sa.ForeignKey('alunos.id'),nullable=False),
        sa.Column('token_hash',sa.String(64),nullable=False,unique=True),
        sa.Column('expira_em',sa.DateTime(timezone=True),nullable=False),
        sa.Column('revogado_em',sa.DateTime(timezone=True)),sa.Column('consumido_em',sa.DateTime(timezone=True)),
        sa.Column('autor_id',sa.Uuid(),sa.ForeignKey('usuarios.id'),nullable=False),
        sa.Column('criado_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint('id','aluno_id',name='uq_convite_aluno'),
        sa.CheckConstraint('expira_em > criado_em',name='ck_convite_validade'),
        sa.CheckConstraint('NOT (consumido_em IS NOT NULL AND revogado_em IS NOT NULL)',name='ck_convite_estado'))
    op.create_index('ix_convites_aluno_id','convites',['aluno_id'])
    op.create_table('anamneses',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('aluno_id',sa.Uuid(),sa.ForeignKey('alunos.id'),nullable=False),
        sa.Column('convite_id',sa.Uuid(),nullable=False),
        sa.Column('catalogo_versao',sa.String(30),nullable=False),sa.Column('aviso_versao',sa.String(30),nullable=False),
        sa.Column('enviada_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column('respostas',postgresql.JSONB(),nullable=False),
        sa.UniqueConstraint('convite_id',name='uq_anamnese_convite'),
        sa.ForeignKeyConstraint(['convite_id','aluno_id'],['convites.id','convites.aluno_id'],name='fk_anamnese_convite_aluno'))
    op.create_index('ix_anamneses_aluno_id','anamneses',['aluno_id'])
    op.create_index('ix_anamneses_enviada_em','anamneses',['enviada_em'])
    op.create_table('pareceres_equipe',
        sa.Column('id',sa.Uuid(),primary_key=True),
        sa.Column('anamnese_id',sa.Uuid(),sa.ForeignKey('anamneses.id'),nullable=False),
        sa.Column('tipo',sa.String(40),nullable=False),sa.Column('data',sa.Date(),nullable=False),sa.Column('texto',sa.Text(),nullable=False),
        sa.Column('autor_id',sa.Uuid(),sa.ForeignKey('usuarios.id'),nullable=False),
        sa.Column('criado_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column('atualizado_em',sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.CheckConstraint("tipo IN ('endocrinologista','nutricionista','fisioterapeuta','observacoes_integradas')",name='ck_parecer_tipo'),
        sa.CheckConstraint('length(trim(texto)) > 0',name='ck_parecer_texto'))
    op.create_index('ix_pareceres_equipe_anamnese_id','pareceres_equipe',['anamnese_id'])

def downgrade():
    for table in ('pareceres_equipe','anamneses','convites','alunos','usuarios'): op.drop_table(table)
