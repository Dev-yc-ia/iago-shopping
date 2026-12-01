"""Serviços internos: cada operação reconsulta autorização no servidor."""
from datetime import date
from uuid import UUID
from sqlalchemy import or_, select
from anamnese.db.models import Aluno, Anamnese, Convite, Parecer, PARECER_TYPES
from anamnese.domain.schemas import validate
from anamnese.services.auth import require_user

class InputError(ValueError):
    pass

def list_students(factory, identity, search=''):
    with factory.begin() as s:
        require_user(s,identity)
        stmt=select(Aluno).order_by(Aluno.nome,Aluno.id)
        if search.strip(): stmt=stmt.where(Aluno.nome.ilike('%'+search.strip()+'%',escape=None))
        return list(s.scalars(stmt))

def save_student(factory, identity, name, email='', phone='', student_id=None):
    with factory.begin() as s:
        require_user(s,identity)
        if not isinstance(name,str) or not 1 <= len(name.strip()) <=200: raise InputError('Informe um nome de até 200 caracteres.')
        errors=validate({'paciente.nome_completo':name,'paciente.email':email,'paciente.telefone':phone},section=0)
        if errors: raise InputError(' '.join(errors.values()))
        student=s.get(Aluno,student_id) if student_id else Aluno()
        if student is None: raise InputError('Aluno não encontrado.')
        student.nome=name.strip();student.email=email.strip() or None;student.telefone=phone.strip() or None
        s.add(student);s.flush()
        return student.id

def list_invites(factory, identity):
    with factory.begin() as s:
        require_user(s,identity)
        return list(s.scalars(select(Convite).order_by(Convite.criado_em.desc())))

def list_records(factory, identity, search=''):
    with factory.begin() as s:
        require_user(s,identity)
        stmt=select(Anamnese).order_by(Anamnese.enviada_em.desc())
        if search.strip():
            # Search the submitted snapshot, never the mutable student name.
            name=Anamnese.respostas['paciente']['paciente.nome_completo'].astext
            stmt=stmt.where(name.ilike('%'+search.strip()+'%'))
        return list(s.scalars(stmt))

def get_record(factory, identity, record_id):
    with factory.begin() as s:
        require_user(s,identity)
        record=s.get(Anamnese,record_id)
        if record is None: raise InputError('Ficha não encontrada.')
        notes=list(s.scalars(select(Parecer).where(Parecer.anamnese_id==record_id).order_by(Parecer.criado_em)))
        return record,notes

def add_opinion(factory, identity, record_id, kind, day, text):
    with factory.begin() as s:
        author=require_user(s,identity)
        if kind not in PARECER_TYPES or not isinstance(day,date) or day > date.today() or not isinstance(text,str) or not text.strip():
            raise InputError('Informe tipo, data válida e texto do parecer.')
        if s.get(Anamnese,record_id) is None: raise InputError('Ficha não encontrada.')
        note=Parecer(anamnese_id=record_id,tipo=kind,data=day,texto=text.strip(),autor_id=author.id)
        s.add(note);s.flush()
        return note.id
