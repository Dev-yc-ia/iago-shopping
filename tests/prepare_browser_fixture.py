"""Fixture opcional de navegador: somente PostgreSQL local *_test, nunca homologação principal."""
import json
import os
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.engine import make_url
from anamnese.db.models import Usuario
from anamnese.db.session import factory_for
from anamnese.services.auth import Identity
from anamnese.services.convites import create_invite
from anamnese.services.painel import save_student
from anamnese.settings import ROOT, Settings

def main():
    url=os.environ['TEST_DATABASE_URL']
    parsed=make_url(url)
    if parsed.host not in ('localhost','127.0.0.1') or not parsed.database.endswith('_test') or url==os.getenv('DATABASE_URL'):
        raise RuntimeError('Use somente o banco local descartável *_test.')
    factory=factory_for(url)
    identity=Identity('https://oidc.example.test','browser-fixture-only')
    with factory.begin() as s:
        user=s.scalar(select(Usuario).where(Usuario.issuer==identity.issuer,Usuario.subject==identity.subject))
        if user is None: s.add(Usuario(issuer=identity.issuer,subject=identity.subject,papel='profissional',ativo=True))
    student=save_student(factory,identity,'Aluno Navegador Fictício','navegador@example.com')
    _,url=create_invite(factory,identity,student,Settings(url,'http://localhost:8503',72))
    folder=ROOT/'work';folder.mkdir(exist_ok=True)
    (folder/'browser-fixture.json').write_text(json.dumps({'url':url}),encoding='utf-8')
    print('Fixture criada no banco de testes. Link temporário em work/browser-fixture.json; não registrar em logs.')

if __name__=='__main__': main()
