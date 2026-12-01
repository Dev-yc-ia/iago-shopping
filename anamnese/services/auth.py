"""Identidade obtida exclusivamente do OIDC verificado pelo Streamlit."""
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy import select
from anamnese.db.models import Usuario

class AccessDenied(PermissionError):
    pass

@dataclass(frozen=True)
class Identity:
    issuer: str
    subject: str

def identity_from_claims(claims, logged_in, expected_issuer):
    if not logged_in or not expected_issuer or claims.get('iss') != expected_issuer:
        raise AccessDenied('Acesso não autorizado.')
    sub = claims.get('sub')
    if not isinstance(sub, str) or not sub.strip():
        raise AccessDenied('Acesso não autorizado.')
    # Streamlit cookies can outlive the identity token. Require a fresh login.
    exp = claims.get('exp')
    if not isinstance(exp, (int,float)) or exp <= datetime.now(timezone.utc).timestamp():
        raise AccessDenied('Sessão expirada. Entre novamente.')
    return Identity(expected_issuer, sub)

def require_user(session, identity):
    if not isinstance(identity, Identity):
        raise AccessDenied('Acesso não autorizado.')
    user = session.scalar(select(Usuario).where(Usuario.issuer==identity.issuer, Usuario.subject==identity.subject))
    if user is None or not user.ativo or user.papel not in ('profissional','admin'):
        raise AccessDenied('Conta sem autorização para o painel.')
    return user
