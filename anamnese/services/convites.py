import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from sqlalchemy import select
from anamnese.db.models import Aluno, Convite
from anamnese.services.auth import require_user
from anamnese.services.painel import InputError

class InviteUnavailable(ValueError):
    pass

def token_hash(token):
    if not isinstance(token,str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):
        raise InviteUnavailable('Convite indisponível.')
    return hashlib.sha256(token.encode('ascii')).hexdigest()

def status(invite, now=None):
    now=now or datetime.now(timezone.utc)
    if invite.consumido_em is not None: return 'usado'
    if invite.revogado_em is not None: return 'revogado'
    if invite.expira_em <= now: return 'expirado'
    return 'pendente'

def create_invite(factory, identity, student_id, config):
    with factory.begin() as s:
        author=require_user(s,identity)
        if s.get(Aluno,student_id) is None: raise InputError('Selecione um aluno cadastrado.')
        token=secrets.token_urlsafe(32)
        invite=Convite(aluno_id=student_id,token_hash=token_hash(token),expira_em=datetime.now(timezone.utc)+timedelta(hours=config.invite_hours),autor_id=author.id)
        s.add(invite);s.flush()
        invite_id=invite.id
    return invite_id, config.public_base_url+'/?'+urlencode({'convite':token})

def inspect_invite(factory, token):
    hashed=token_hash(token)
    with factory.begin() as s:
        invite=s.scalar(select(Convite).where(Convite.token_hash==hashed))
        if invite is None: raise InviteUnavailable('Convite indisponível.')
        state=status(invite)
        if state in ('revogado','expirado'): raise InviteUnavailable('Convite indisponível: expirado ou revogado. Solicite outro link ao Thiago.')
        # No identifiers or private data ever leave this public capability check.
        return state

def revoke_invite(factory, identity, invite_id):
    with factory.begin() as s:
        require_user(s,identity)
        invite=s.scalar(select(Convite).where(Convite.id==invite_id).with_for_update())
        if invite is None or status(invite)!='pendente': raise InputError('Somente convites pendentes podem ser revogados.')
        invite.revogado_em=datetime.now(timezone.utc)
