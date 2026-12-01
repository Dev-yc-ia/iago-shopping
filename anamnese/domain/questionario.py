from dataclasses import dataclass

VERSION = '0.2'
SECTIONS = ('Dados pessoais', 'Saúde e histórico clínico', 'Dor e mobilidade', 'Rotina e hábitos', 'Objetivos e expectativas')
YES = ('Sim', 'Não', 'Não sei', 'Prefiro não responder')
@dataclass(frozen=True)
class Question:
    id: str
    section: int
    source: str
    label: str
    kind: str = 'text'
    options: tuple = ()
    minimum: float | None = None
    maximum: float | None = None
    unit: str = ''
    when: tuple | None = None
    required: bool = False
    exam: bool = False

QUESTIONS = []
def q(id, section, line, label, kind='text', **kw):
    QUESTIONS.append(Question(id, section, f'{("Paciente", "Saude", "Dor_e_Mobilidade", "Rotina", "Objetivos")[section]}:{line}', label, kind, **kw))
def yn(id, section, line, label, detail=None, **kw):
    q(id, section, line, label, 'select', options=YES, **kw)
    if detail: q(id + '_detalhes', section, line, detail, 'textarea', when=(id, ('Sim',)))

for id, line, label, kind in [
 ('nome_completo',2,'Qual é seu nome completo?','text'),('nome_preferencia',3,'Como prefere ser chamado(a)?','text'),
 ('nascimento',4,'Qual é sua data de nascimento?','date'),('sexo',5,'Qual é seu sexo biológico?','select'),
 ('profissao',6,'Qual é sua profissão?','text'),('email',7,'Qual é seu e-mail?','text'),('telefone',8,'Qual é seu telefone ou WhatsApp?','text'),
 ('bairro',9,'Em qual bairro você mora?','text'),('cidade',9,'Em qual cidade você mora?','text'),
 ('contato_emergencia',10,'Quem é seu contato de emergência?','text'),('telefone_emergencia',11,'Qual é o telefone desse contato?','text')]:
    q('paciente.'+id,0,line,label,kind,required=id=='nome_completo',options=('Feminino','Masculino','Intersexo','Prefiro não responder') if id=='sexo' else ())
yn('saude.condicao',1,2,'Você tem alguma condição diagnosticada?')
q('saude.condicoes',1,3,'Quais condições foram diagnosticadas?','textarea',when=('saude.condicao',('Sim',)))
for id,line,label,detail in [
 ('hipertensao',4,'Você tem diagnóstico de hipertensão?',None),
 ('diabetes',5,'Você tem diagnóstico de diabetes?','Qual é o tipo (1 ou 2), se souber?'),
 ('pre_diabetes',6,'Você tem diagnóstico de pré-diabetes ou resistência insulínica?','Qual condição foi diagnosticada?'),
 ('dislipidemia',7,'Você tem diagnóstico de dislipidemia?',None),
 ('tireoide',8,'Você tem diagnóstico de hipotireoidismo ou hipertireoidismo?','Qual condição da tireoide?'),
 ('cardiovascular',10,'Você tem diagnóstico de doença cardiovascular?','Qual doença cardiovascular? (opcional)'),
 ('respiratoria',11,'Você tem diagnóstico de doença respiratória?','Qual doença respiratória? (opcional)'),
 ('renal_hepatica',12,'Você tem diagnóstico de doença renal ou hepática?','Qual condição renal ou hepática?'),
 ('autoimune',13,'Você tem diagnóstico de doença autoimune?','Qual doença autoimune? (opcional)'),
 ('transtorno_alimentar',15,'Você tem ou já teve diagnóstico de transtorno alimentar?',None),
 ('ansiedade_depressao',16,'Você tem diagnóstico de ansiedade ou depressão?','Qual condição foi diagnosticada?'),
 ('cirurgia',17,'Você já fez alguma cirurgia?','Qual procedimento e em qual data ou período?'),
 ('internacao',18,'Você teve internações nos últimos 12 meses?','Detalhes das internações (opcional)'),
 ('medicamento',19,'Você usa medicamento contínuo?','Liste os medicamentos com nome, dose e horário (um por linha, opcional).'),
 ('suplemento',20,'Você usa suplementos?','Liste os suplementos com nome e dose (um por linha, opcional).'),
 ('pre_treino',21,'Você usa termogênico ou pré-treino?','Quais? (opcional)'),
 ('hormonios',22,'Você usa hormônios ou anabolizantes?','Detalhes (opcional)'),
 ('alcool',23,'Você consome álcool?','Com qual frequência? (opcional)'),
 ('tabaco',24,'Você fuma ou usa vape?','Detalhes do consumo (opcional)')]: yn('saude.'+id,1,line,label,detail)
q('saude.sop',1,9,'Você tem diagnóstico de síndrome dos ovários policísticos (SOP)?','select',options=YES+('Não se aplica',))
q('saude.cancer',1,14,'Você tem ou já teve diagnóstico de câncer?','select',options=('Atual','Anterior','Atual e anterior','Não','Não sei','Prefiro não responder'))
# Keep original spreadsheet order, including conditional details.
QUESTIONS.sort(key=lambda x: (x.section, int(x.source.split(':')[1])))
for line,id,label in [(27,'hemograma','Hemograma'),(28,'glicemia','Glicemia de jejum / HbA1c'),(29,'insulina','Insulina de jejum / HOMA-IR'),(30,'lipidico','Perfil lipídico'),(31,'tsh','TSH / T4 livre'),(32,'vitamina_d','Vitamina D'),(33,'ferro','Ferritina / ferro'),(34,'creatinina','Creatinina / ureia'),(35,'tgo','TGO / TGP')]:
    key='exames.'+id
    q(key,1,line,f'Você tem resultado de {label}?','select',options=YES,exam=True)
    q(key+'_data',1,line,f'{label}: data do exame (opcional)','date',when=(key,('Sim',)),exam=True)
    q(key+'_resultado',1,line,f'{label}: resultado e unidade (opcional)','textarea',when=(key,('Sim',)),exam=True)
yn('dor.atual',2,2,'Você sente dor atualmente?')
for id,line,label,kind in [('local',3,'Onde sente dor?','text'),('intensidade',4,'Qual é a intensidade da dor, de 0 a 10?','scale'),('quando',5,'Quando a dor aparece?','text')]:
    q('dor.'+id,2,line,label,kind,when=('dor.atual',('Sim',)),minimum=0 if kind=='scale' else None,maximum=10 if kind=='scale' else None)
yn('dor.lesoes',2,6,'Você já teve lesões?','Em qual região, de que tipo e quando?')
yn('dor.fisioterapia',2,7,'Você já fez fisioterapia ou reabilitação?','Detalhes da fisioterapia ou reabilitação (opcional)')
yn('dor.mobilidade',2,8,'Você percebe alguma limitação de mobilidade?','Qual limitação?')
for id,line,label,kind,lo,hi,unit in [
 ('treinos',2,'Quantas vezes por semana você treina atualmente?','integer',0,35,'vezes/semana'),
 ('sentado',5,'Em média, quantas horas por dia você passa sentado(a)?','number',0,24,'horas'),
 ('refeicoes',8,'Quantas refeições você faz por dia?','integer',0,30,'refeições'),
 ('agua',9,'Quantos litros de água bebe por dia, em média?','number',0,30,'litros'),
 ('sono_horas',10,'Quantas horas costuma dormir por noite?','number',0,24,'horas')]: q('rotina.'+id,3,line,label,kind,minimum=lo,maximum=hi,unit=unit)
q('rotina.periodo',3,3,'Em qual período do dia prefere treinar?','select',options=('Manhã','Tarde','Noite','Sem preferência','Outro'))
q('rotina.periodo_outro',3,3,'Qual outro período?','text',when=('rotina.periodo',('Outro',)))
q('rotina.estresse',3,4,'Como avalia seu nível de estresse de 1 a 5?','scale',minimum=1,maximum=5)
for id,line,label in [('trabalho',6,'Qual é seu horário de trabalho?'),('barreiras',7,'Quais são suas principais barreiras para treinar?'),('intestinal',12,'Como é seu funcionamento intestinal? (opcional)')]: q('rotina.'+id,3,line,label,'textarea')
q('rotina.sono',3,11,'Como avalia a qualidade do seu sono?','select',options=('Muito ruim','Ruim','Regular','Boa','Muito boa','Não sei','Prefiro não responder'))
q('rotina.sono_detalhes',3,11,'Quer acrescentar algo sobre o sono? (opcional)','textarea')
yn('rotina.alergias',3,13,'Você tem alergias ou intolerâncias?','Quais alergias ou intolerâncias?')
yn('rotina.restricao',3,14,'Você tem alguma restrição alimentar?','Qual restrição alimentar?')
q('objetivos.principal',4,2,'Qual é seu objetivo principal com o acompanhamento?','select',options=('Criar rotina de treino','Melhorar condicionamento','Ganhar força e massa muscular','Emagrecimento','Saúde e qualidade de vida','Outro'),required=True)
q('objetivos.outro',4,3,'Se escolheu “Outro”, qual é o objetivo?','textarea',when=('objetivos.principal',('Outro',)),required=True)
for id,line,label in [('importancia',4,'De 0 a 10, qual é a importância desse objetivo para você?'),('confianca',11,'De 0 a 10, quanta confiança você tem no acompanhamento?'),('comprometimento',12,'De 0 a 10, como avalia seu comprometimento neste momento?')]: q('objetivos.'+id,4,line,label,'scale',minimum=0,maximum=10)
for id,line,label in [('prazo',5,'Em quanto tempo espera começar a perceber resultados?'),('mudancas',6,'Quais mudanças gostaria de conquistar?'),('experiencia',9,'Em poucas palavras, como gostaria que fosse a experiência com o acompanhamento?'),('ouviu',10,'O que você já ouviu sobre o trabalho do Thiago? (opcional)'),('subir_ponto',13,'O que faria esse comprometimento subir um ponto?')]: q('objetivos.'+id,4,line,label,'textarea')
yn('objetivos.tentativas',4,7,'Você já tentou fazer essas mudanças antes?')
q('objetivos.tentativas_detalhes',4,8,'O que funcionou e o que não funcionou nessas tentativas?','textarea',when=('objetivos.tentativas',('Sim',)))
QUESTIONS.sort(key=lambda x: (x.section, int(x.source.split(':')[1])))
INTERNAL_FIELDS = (
 {'id':'equipe.endocrinologista','source':'Equipe:3','type':'data e texto'},
 {'id':'equipe.nutricionista','source':'Equipe:4','type':'data e texto'},
 {'id':'equipe.fisioterapeuta','source':'Equipe:5','type':'data e texto'},
 {'id':'equipe.observacoes_integradas','source':'Equipe:6','type':'texto do Thiago'},
)
def visible(question, answers, show_exams=True):
    return (show_exams or not question.exam) and (not question.when or answers.get(question.when[0]) in question.when[1])
