"""Ponto de submissão da Etapa B. A transação termina com ficha e consumo."""
from datetime import date, datetime, timezone
from sqlalchemy import select
from anamnese.db.models import Anamnese, Convite
from anamnese.domain.questionario import QUESTIONS, VERSION
from anamnese.domain.schemas import clean, validate
from anamnese.services.convites import InviteUnavailable, status, token_hash

NOTICE_VERSION = 'homologacao-b-v1'
SECTION_KEYS = ('paciente','saude','dor','rotina','objetivos')

class InvalidAnswers(ValueError):
    def __init__(self, errors):
        super().__init__('Revise os campos indicados.')
        self.errors=errors

def snapshot(answers, show_exams=True):
    data=clean(answers,show_exams)
    result={name:{} for name in SECTION_KEYS}
    for q in QUESTIONS:
        if q.id in data:
            value=data[q.id]
            result[SECTION_KEYS[q.section]][q.id]=value.isoformat() if isinstance(value,date) else value
    return result

def flatten(data):
    return {key:value for section in data.values() for key,value in section.items()}

def submit(factory, token, answers, notice_accepted, show_exams=True):
    hashed=token_hash(token)
    with factory.begin() as s:
        invite=s.scalar(select(Convite).where(Convite.token_hash==hashed).with_for_update())
        if invite is None: raise InviteUnavailable('Convite indisponível.')
        state=status(invite)  # evaluated AFTER acquiring the row lock
        if state=='usado': return 'recebida'
        if state!='pendente': raise InviteUnavailable('Convite indisponível: expirado ou revogado.')
        errors=validate(answers,show_exams=show_exams)
        if notice_accepted is not True: errors['aviso']='Confirme a leitura do aviso.'
        if errors: raise InvalidAnswers(errors)
        s.add(Anamnese(aluno_id=invite.aluno_id,convite_id=invite.id,catalogo_versao=VERSION,aviso_versao=NOTICE_VERSION,respostas=snapshot(answers,show_exams)))
        invite.consumido_em=datetime.now(timezone.utc)
        s.flush()
    # The context manager has committed before returning confirmation.
    return 'recebida'
