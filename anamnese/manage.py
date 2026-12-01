"""Comando local de administração, exclusivo do operador com acesso ao banco."""
import argparse
from sqlalchemy import select
from anamnese.db.models import Usuario
from anamnese.db.session import session_factory

def main():
    parser=argparse.ArgumentParser(description='Provisão explícita de identidade OIDC; não autentica usuários.')
    parser.add_argument('action',choices=['autorizar-usuario','desativar-usuario'])
    parser.add_argument('--issuer',required=True)
    parser.add_argument('--subject',required=True)
    args=parser.parse_args()
    if not args.issuer.startswith('https://') or not args.subject.strip(): parser.error('Informe issuer HTTPS e subject exatos do provedor.')
    with session_factory().begin() as session:
        user=session.scalar(select(Usuario).where(Usuario.issuer==args.issuer,Usuario.subject==args.subject))
        if args.action=='desativar-usuario':
            if user: user.ativo=False
        else:
            if user is None:
                user=Usuario(issuer=args.issuer,subject=args.subject,papel='profissional',ativo=True)
                session.add(user)
            else: user.ativo=True
    print('Autorização atualizada. O acesso continua exigindo login OIDC válido.')

if __name__=='__main__': main()
