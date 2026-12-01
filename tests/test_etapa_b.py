"""Aceite B em PostgreSQL real e banco descartável exclusivo (*_test)."""
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from types import SimpleNamespace
from uuid import uuid4
from urllib.parse import parse_qs, urlparse

from alembic import command
from alembic.config import Config
from sqlalchemy import event, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from streamlit.testing.v1 import AppTest
from anamnese.db.models import Aluno, Anamnese, Base, Convite, Parecer, Usuario
from anamnese.db.session import factory_for
from anamnese.services.auth import AccessDenied, Identity, identity_from_claims
from anamnese.services.convites import InviteUnavailable, create_invite, inspect_invite, revoke_invite, token_hash
from anamnese.services.painel import add_opinion, get_record, list_invites, list_records, list_students, save_student
from anamnese.services.submissao import InvalidAnswers, flatten, submit
from anamnese.settings import ROOT, Settings

IDENTITY=Identity('https://oidc.example.test','test-only-professional')
ANSWERS={'paciente.nome_completo':'Pessoa Fictícia','paciente.email':'aluno@example.com','paciente.nascimento':date(1990,1,2),'objetivos.principal':'Criar rotina de treino','dor.atual':'Sim','dor.intensidade':0}

class PostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        url=os.getenv('TEST_DATABASE_URL','')
        if not url: raise unittest.SkipTest('Configure TEST_DATABASE_URL; SQLite não substitui estes testes.')
        parsed=make_url(url)
        if parsed.host not in ('localhost','127.0.0.1') or not parsed.database.endswith('_test') or url==os.getenv('DATABASE_URL'):
            raise RuntimeError('Recusado: use somente banco PostgreSQL local terminado em _test, diferente de DATABASE_URL.')
        cls.factory=factory_for(url)
        cls.engine=cls.factory.kw['bind']
        cls.config=Settings(url,'http://localhost:8502',72)
        cfg=Config(str(ROOT/'alembic.ini'))
        with cls.engine.begin() as connection:
            cfg.attributes['connection']=connection
            command.upgrade(cfg,'head')

    def setUp(self):
        with self.engine.begin() as c:
            c.execute(text('TRUNCATE pareceres_equipe, anamneses, convites, alunos, usuarios CASCADE'))
        with self.factory.begin() as s:
            user=Usuario(issuer=IDENTITY.issuer,subject=IDENTITY.subject,papel='profissional',ativo=True)
            s.add(user);s.flush();self.user_id=user.id
        self.student=save_student(self.factory,IDENTITY,'Aluno Fictício','cadastro@example.com')

    def invite(self, student=None):
        ident,link=create_invite(self.factory,IDENTITY,student or self.student,self.config)
        return ident,parse_qs(urlparse(link).query)['convite'][0]

    def test_migration_schema_and_hash_only(self):
        names=inspect(self.engine).get_table_names()
        self.assertTrue(set(Base.metadata.tables).issubset(names))
        self.assertEqual(inspect(self.engine).get_columns('anamneses')[-1]['type'].__class__.__name__,'JSONB')
        with self.engine.connect() as c:
            self.assertEqual(c.scalar(text('select version_num from alembic_version')),'0001_etapa_b')
        ident,token=self.invite()
        with self.factory() as s:
            row=s.get(Convite,ident)
            self.assertEqual(row.token_hash,token_hash(token))
            self.assertNotIn(token,str(row.__dict__))
        self.assertNotIn('token', {c['name'] for c in inspect(self.engine).get_columns('convites')})

    def test_authorization_every_internal_operation(self):
        record_id=uuid4()
        with self.factory.begin() as s:
            s.add(Usuario(issuer=IDENTITY.issuer,subject='inactive',papel='profissional',ativo=False))
        calls=[lambda i:list_students(self.factory,i),lambda i:save_student(self.factory,i,'Teste','teste@example.com'),lambda i:list_invites(self.factory,i),lambda i:create_invite(self.factory,i,self.student,self.config),lambda i:revoke_invite(self.factory,i,uuid4()),lambda i:list_records(self.factory,i),lambda i:get_record(self.factory,i,record_id),lambda i:add_opinion(self.factory,i,record_id,'endocrinologista',date.today(),'Texto fictício')]
        for identity in (None,Identity(IDENTITY.issuer,'unknown'),Identity(IDENTITY.issuer,'inactive'),Identity('https://other.example.test',IDENTITY.subject)):
            for call in calls:
                with self.subTest(identity=identity,operation=call):
                    with self.assertRaises(AccessDenied): call(identity)
        self.assertEqual(len(list_students(self.factory,IDENTITY)),1)
        with self.factory.begin() as s: s.get(Usuario,self.user_id).ativo=False
        with self.assertRaises(AccessDenied): list_students(self.factory,IDENTITY)

    def test_oidc_claims_fail_closed(self):
        claims={'iss':IDENTITY.issuer,'sub':IDENTITY.subject,'exp':datetime.now(timezone.utc).timestamp()+600}
        self.assertEqual(identity_from_claims(claims,True,IDENTITY.issuer),IDENTITY)
        for updates,login in [({},False),({'iss':'https://wrong.example.test'},True),({'sub':''},True),({'exp':0},True),({'email':'test@example.com','sub':None},True)]:
            with self.assertRaises(AccessDenied): identity_from_claims({**claims,**updates},login,IDENTITY.issuer)

    def test_submission_snapshot_restart_and_opinions(self):
        ident,token=self.invite()
        self.assertEqual(submit(self.factory,token,ANSWERS,True),'recebida')
        # New engine/session simulates process restart; no application session required.
        self.engine.dispose()
        records=list_records(self.factory,IDENTITY,'Pessoa Fictícia')
        self.assertEqual(len(records),1)
        record=records[0]
        self.assertEqual(record.aluno_id,self.student)
        self.assertEqual(flatten(record.respostas)['dor.intensidade'],0)
        self.assertEqual(flatten(record.respostas)['paciente.nascimento'],'1990-01-02')
        save_student(self.factory,IDENTITY,'Nome alterado','alterado@example.com',student_id=self.student)
        self.assertEqual(flatten(get_record(self.factory,IDENTITY,record.id)[0].respostas)['paciente.nome_completo'],'Pessoa Fictícia')
        for kind in ('endocrinologista','nutricionista','fisioterapeuta','observacoes_integradas'):
            add_opinion(self.factory,IDENTITY,record.id,kind,date.today(),'Parecer fictício, sem valor clínico.')
        self.engine.dispose()
        _,notes=get_record(self.factory,IDENTITY,record.id)
        self.assertEqual(len(notes),4)
        self.assertTrue(all(n.autor_id==self.user_id for n in notes))
        with self.assertRaises(AccessDenied): get_record(self.factory,None,record.id)
        self.assertEqual(inspect_invite(self.factory,token),'usado')
        self.assertEqual(submit(self.factory,token,{},False),'recebida')
        self.assertEqual(len(list_records(self.factory,IDENTITY)),1)

    def test_two_concurrent_submissions_single_record(self):
        ident,token=self.invite()
        barrier=threading.Barrier(2)
        def send():
            barrier.wait(timeout=10)
            return submit(self.factory,token,ANSWERS,True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(send) for _ in range(2)]
            self.assertEqual([f.result(timeout=15) for f in futures],['recebida','recebida'])
        self.assertEqual(len(list_records(self.factory,IDENTITY)),1)
        with self.factory() as s: self.assertIsNotNone(s.get(Convite,ident).consumido_em)

    def test_commit_failure_rolls_back_both_and_can_retry(self):
        ident,token=self.invite()
        class FailingSession(Session): pass
        @event.listens_for(FailingSession,'before_commit')
        def fail_after_flush(session):
            session.flush()
            raise RuntimeError('Falha de commit simulada somente no teste')
        failing=sessionmaker(self.engine,class_=FailingSession,expire_on_commit=False)
        with self.assertRaises(RuntimeError): submit(failing,token,ANSWERS,True)
        self.assertEqual(len(list_records(self.factory,IDENTITY)),0)
        with self.factory() as s: self.assertIsNone(s.get(Convite,ident).consumido_em)
        submit(self.factory,token,ANSWERS,True)
        self.assertEqual(len(list_records(self.factory,IDENTITY)),1)

    def test_invalid_expired_revoked_and_confirm_rechecks_expiry(self):
        with self.assertRaises(InviteUnavailable): inspect_invite(self.factory,'invalid')
        _,unknown=self.invite()
        with self.assertRaises(InviteUnavailable): inspect_invite(self.factory,'a'*43)
        ident,token=self.invite()
        self.assertEqual(inspect_invite(self.factory,token),'pendente')
        with self.factory.begin() as s:
            row=s.get(Convite,ident)
            row.criado_em=datetime.now(timezone.utc)-timedelta(days=3)
            row.expira_em=datetime.now(timezone.utc)-timedelta(days=1)
        with self.assertRaises(InviteUnavailable): inspect_invite(self.factory,token)
        with self.assertRaises(InviteUnavailable): submit(self.factory,token,ANSWERS,True)
        ident,token=self.invite()
        revoke_invite(self.factory,IDENTITY,ident)
        with self.assertRaises(InviteUnavailable): inspect_invite(self.factory,token)
        with self.assertRaises(InviteUnavailable): submit(self.factory,token,ANSWERS,True)
        self.assertEqual(len(list_records(self.factory,IDENTITY)),0)

    def test_server_validation_and_hidden_fields(self):
        ident,token=self.invite()
        for data,notice in [({},True),(ANSWERS,False),({**ANSWERS,'paciente.email':12},True),({**ANSWERS,'dor.intensidade':11},True)]:
            with self.assertRaises(InvalidAnswers): submit(self.factory,token,data,notice)
        self.assertEqual(inspect_invite(self.factory,token),'pendente')
        submit(self.factory,token,{**ANSWERS,'dor.atual':'Não','extra':'ignored','equipe.texto':'not allowed'},True)
        record=list_records(self.factory,IDENTITY)[0]
        flat=flatten(record.respostas)
        self.assertNotIn('dor.intensidade',flat)
        self.assertNotIn('extra',flat)
        self.assertNotIn('equipe.texto',flat)

    def test_cross_student_binding_and_database_uniqueness(self):
        other=save_student(self.factory,IDENTITY,'Outro Aluno','outro@example.com')
        first,t1=self.invite()
        second,t2=self.invite(other)
        submit(self.factory,t1,{**ANSWERS,'aluno_id':str(other)},True)
        submit(self.factory,t2,{**ANSWERS,'paciente.nome_completo':'Outro Fictício'},True)
        rows=list_records(self.factory,IDENTITY)
        self.assertEqual({r.convite_id:r.aluno_id for r in rows},{first:self.student,second:other})
        with self.assertRaises(IntegrityError):
            with self.factory.begin() as s:
                s.add(Anamnese(aluno_id=self.student,convite_id=first,catalogo_versao='0.2',aviso_versao='test',respostas={}))
        third,t3=self.invite()
        with self.assertRaises(IntegrityError):
            with self.factory.begin() as s:
                s.add(Anamnese(aluno_id=other,convite_id=third,catalogo_versao='0.2',aviso_versao='test',respostas={}))

    def test_streamlit_invite_scope_confirm_and_used_privacy(self):
        _,token=self.invite()
        _,other=self.invite()
        with patch('anamnese.views.formulario.session_factory',return_value=self.factory), patch('anamnese.db.session.session_factory',return_value=self.factory):
            app=AppTest.from_file(str(ROOT/'anamnese/app.py'),default_timeout=15)
            app.query_params['convite']=token
            app.run()
            self.assertFalse(app.exception)
            app.checkbox[0].check().run()
            next(b for b in app.button if b.label=='Iniciar').click().run()
            app.text_input(key='widget:paciente.nome_completo').input('Rascunho exclusivo').run()
            del app.query_params['convite'];app.query_params['modo']='demo';app.run()
            self.assertEqual(app.session_state['answers'],{})
            del app.query_params['modo'];app.query_params['convite']=other;app.run()
            self.assertEqual(app.session_state['answers'],{})
            app.query_params['convite']=token;app.run()
            self.assertEqual(app.text_input(key='widget:paciente.nome_completo').value,'Rascunho exclusivo')
            app.text_input(key='widget:paciente.email').input('aluno@example.com').run()
            for _ in range(4): next(b for b in app.button if b.label=='Continuar').click().run()
            app.selectbox(key='widget:objetivos.principal').select('Criar rotina de treino').run()
            next(b for b in app.button if b.label=='Revisar').click().run()
            with patch('anamnese.views.formulario.submit',side_effect=SQLAlchemyError('Falha simulada')):
                next(b for b in app.button if b.label=='Enviar anamnese').click().run()
            self.assertTrue(app.error)
            self.assertEqual(app.session_state['page'],5)
            self.assertEqual(app.session_state['answers']['paciente.nome_completo'],'Rascunho exclusivo')
            next(b for b in app.button if b.label=='Enviar anamnese').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.title[0].value,'Anamnese recebida')
            self.assertFalse(app.text_input)
            self.assertFalse(app.expander)
            self.assertEqual(len(list_records(self.factory,IDENTITY)),1)
            app2=AppTest.from_file(str(ROOT/'anamnese/app.py'))
            app2.query_params['convite']=token;app2.run()
            self.assertEqual(app2.title[0].value,'Anamnese recebida')
            self.assertNotIn('Rascunho exclusivo',' '.join(x.value for x in app2.text))

    def test_branding_on_form_and_panel_with_and_without_logo(self):
        for present in (True,False):
            with patch('anamnese.branding.LOGO_PATH') as logo:
                logo.is_file.return_value=present
                logo.__str__.return_value=str(ROOT/'anamnese/assets/logo_thiago.png')
                demo=AppTest.from_file(str(ROOT/'anamnese/app.py')).run()
                self.assertFalse(demo.exception)
                panel=AppTest.from_file(str(ROOT/'anamnese/app.py'))
                panel.query_params['pagina']='painel';panel.run()
                self.assertFalse(panel.exception)
                if present:
                    self.assertTrue(demo.get('imgs'))
                    self.assertTrue(panel.get('imgs'))
                else:
                    self.assertTrue(any('THIAGO BUSTAMANTE' in m.value for m in demo.markdown))
                    self.assertTrue(any('THIAGO BUSTAMANTE' in m.value for m in panel.markdown))
                self.assertTrue(panel.warning)
                self.assertFalse(panel.text_input)

    def test_panel_render_authorized_and_revoked_access(self):
        _,token=self.invite()
        submit(self.factory,token,ANSWERS,True)
        # Identity simulation exists ONLY in the tests. No runtime shortcut.
        claims={'iss':IDENTITY.issuer,'sub':IDENTITY.subject,'exp':datetime.now(timezone.utc).timestamp()+600}
        user=SimpleNamespace(is_logged_in=True,to_dict=lambda:claims)
        with patch('streamlit.user',user), patch('anamnese.views.painel.oidc_config',return_value=IDENTITY.issuer),patch('anamnese.views.painel.session_factory',return_value=self.factory):
            app=AppTest.from_file(str(ROOT/'anamnese/app.py'))
            app.query_params['pagina']='painel'
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any('Cadastrar aluno fictício'==s.value for s in app.subheader))
            app.radio[0].set_value('Fichas e pareceres').run()
            app.selectbox(key='painel:ficha').select(list_records(self.factory,IDENTITY)[0].id).run()
            self.assertTrue(any('Pareceres internos'==s.value for s in app.subheader))
            app.text_area[0].input('Parecer de teste persistente').run()
            next(b for b in app.button if b.label=='Gravar parecer').click().run()
            self.assertTrue(any('Parecer gravado' in s.value for s in app.success))
            self.assertEqual(len(get_record(self.factory,IDENTITY,list_records(self.factory,IDENTITY)[0].id)[1]),1)
            with self.factory.begin() as s: s.get(Usuario,self.user_id).ativo=False
            app.run()
            self.assertFalse(app.text_input)
            self.assertTrue(app.error)

if __name__=='__main__': unittest.main()
