from datetime import date, datetime
from uuid import UUID, uuid4
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Usuario(Base):
    __tablename__ = 'usuarios'
    __table_args__ = (UniqueConstraint('issuer','subject',name='uq_usuario_oidc'), CheckConstraint("papel IN ('profissional','admin')",name='ck_usuario_papel'))
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    issuer: Mapped[str] = mapped_column(String(512))
    subject: Mapped[str] = mapped_column(String(512))
    papel: Mapped[str] = mapped_column(String(30), default='profissional')
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())

class Aluno(Base):
    __tablename__ = 'alunos'
    __table_args__ = (CheckConstraint("length(trim(nome)) > 0",name='ck_aluno_nome'),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    nome: Mapped[str] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    telefone: Mapped[str | None] = mapped_column(String(40))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())

class Convite(Base):
    __tablename__ = 'convites'
    __table_args__ = (
        UniqueConstraint('id','aluno_id',name='uq_convite_aluno'),
        CheckConstraint('expira_em > criado_em',name='ck_convite_validade'),
        CheckConstraint('NOT (consumido_em IS NOT NULL AND revogado_em IS NOT NULL)',name='ck_convite_estado'),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True,default=uuid4)
    aluno_id: Mapped[UUID] = mapped_column(ForeignKey('alunos.id'),index=True)
    token_hash: Mapped[str] = mapped_column(String(64),unique=True)
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revogado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consumido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    autor_id: Mapped[UUID] = mapped_column(ForeignKey('usuarios.id'))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())

class Anamnese(Base):
    __tablename__ = 'anamneses'
    __table_args__ = (
        UniqueConstraint('convite_id',name='uq_anamnese_convite'),
        ForeignKeyConstraint(['convite_id','aluno_id'],['convites.id','convites.aluno_id'],name='fk_anamnese_convite_aluno'),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True,default=uuid4)
    aluno_id: Mapped[UUID] = mapped_column(ForeignKey('alunos.id'),index=True)
    convite_id: Mapped[UUID] = mapped_column()
    catalogo_versao: Mapped[str] = mapped_column(String(30))
    aviso_versao: Mapped[str] = mapped_column(String(30))
    enviada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now(),index=True)
    respostas: Mapped[dict] = mapped_column(JSONB)

PARECER_TYPES = ('endocrinologista','nutricionista','fisioterapeuta','observacoes_integradas')
class Parecer(Base):
    __tablename__ = 'pareceres_equipe'
    __table_args__ = (CheckConstraint("tipo IN ('endocrinologista','nutricionista','fisioterapeuta','observacoes_integradas')",name='ck_parecer_tipo'),CheckConstraint('length(trim(texto)) > 0',name='ck_parecer_texto'))
    id: Mapped[UUID] = mapped_column(primary_key=True,default=uuid4)
    anamnese_id: Mapped[UUID] = mapped_column(ForeignKey('anamneses.id'),index=True)
    tipo: Mapped[str] = mapped_column(String(40))
    data: Mapped[date] = mapped_column(Date)
    texto: Mapped[str] = mapped_column(Text)
    autor_id: Mapped[UUID] = mapped_column(ForeignKey('usuarios.id'))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now(),onupdate=func.now())

