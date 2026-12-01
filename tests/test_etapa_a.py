import unittest
from streamlit.testing.v1 import AppTest
from anamnese.domain.questionario import QUESTIONS, INTERNAL_FIELDS
from anamnese.domain.schemas import clean, validate, warnings

class DomainTests(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len({q.id for q in QUESTIONS}),len(QUESTIONS))
        expected={0:range(2,12),1:list(range(2,25))+list(range(27,36)),2:range(2,9),3:range(2,15),4:range(2,14)}
        for section,lines in expected.items():
            self.assertEqual({int(q.source.split(':')[1]) for q in QUESTIONS if q.section==section},set(lines))
        self.assertEqual(len(INTERNAL_FIELDS),4)
        self.assertFalse(any(q.id.startswith('equipe.') for q in QUESTIONS))
    def test_validation(self):
        a={'paciente.nome_completo':'Pessoa Exemplo','paciente.email':'aluno@example.com','objetivos.principal':'Outro','objetivos.outro':'Rotina','dor.atual':'Sim','dor.intensidade':0,'rotina.treinos':0,'objetivos.importancia':0}
        self.assertEqual(validate(a),{})
        a['paciente.email']='errado'
        self.assertIn('paciente.email',validate(a))
        a['dor.intensidade']=11
        self.assertIn('dor.intensidade',validate(a))
        a['objetivos.outro']=' '
        self.assertIn('objetivos.outro',validate(a))
        self.assertIn('paciente.email',validate({'paciente.nome_completo':'Exemplo'},0))
    def test_hidden_and_warnings(self):
        a={'dor.atual':'Não','dor.intensidade':0,'objetivos.principal':'Outro','objetivos.outro':'Teste','exames.hemograma':'Sim'}
        self.assertNotIn('dor.intensidade',clean(a))
        a['objetivos.principal']='Criar rotina de treino'
        self.assertNotIn('objetivos.outro',clean(a))
        self.assertNotIn('exames.hemograma',clean(a,False))
        self.assertTrue(warnings({'saude.condicao':'Não','saude.diabetes':'Sim'}))

class FlowTests(unittest.TestCase):
    def test_complete_flow(self):
        app=AppTest.from_file('anamnese/app.py',default_timeout=15).run()
        def click(label):
            next(b for b in app.button if b.label==label).click().run()
            self.assertFalse(app.exception)
        app.checkbox[0].check().run(); click('Iniciar')
        click('Continuar'); self.assertTrue(app.error)
        app.text_input(key='widget:paciente.nome_completo').input('Pessoa Exemplo').run()
        app.text_input(key='widget:paciente.email').input('aluno@example.com').run()
        click('Continuar'); click('Voltar')
        self.assertEqual(app.text_input(key='widget:paciente.nome_completo').value,'Pessoa Exemplo')
        click('Continuar'); click('Continuar')
        app.selectbox(key='widget:dor.atual').select('Sim').run()
        app.selectbox(key='widget:dor.intensidade').select(0).run()
        click('Continuar'); click('Voltar')
        self.assertEqual(app.selectbox(key='widget:dor.intensidade').value,0)
        app.selectbox(key='widget:dor.atual').select('Não').run()
        self.assertNotIn('dor.intensidade',app.session_state['answers'])
        click('Continuar'); click('Continuar')
        app.selectbox(key='widget:objetivos.principal').select('Outro').run()
        click('Revisar'); self.assertTrue(app.error)
        app.text_area(key='widget:objetivos.outro').input('Ter rotina').run()
        app.selectbox(key='widget:objetivos.comprometimento').select(10).run()
        self.assertIn('O que ajudaria a manter essa nota?',[x.label for x in app.text_area])
        click('Revisar'); click('Corrigir Dados pessoais')
        self.assertEqual(app.text_input(key='widget:paciente.email').value,'aluno@example.com')
        for _ in range(4): click('Continuar')
        click('Revisar'); click('Confirmar demonstração')
        self.assertEqual(app.title[0].value,'Demonstração concluída')
        self.assertEqual(app.session_state['ficha']['respostas']['objetivos.outro'],'Ter rotina')
        self.assertFalse(app.exception)

if __name__=='__main__': unittest.main()
