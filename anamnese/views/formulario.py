from copy import deepcopy
from datetime import date
import streamlit as st
from anamnese.domain.questionario import QUESTIONS, SECTIONS, VERSION, visible
from anamnese.domain.schemas import clean, validate, warnings
from anamnese.branding import header
from anamnese.db.session import session_factory
from anamnese.services.convites import InviteUnavailable
from anamnese.services.submissao import InvalidAnswers, submit
from anamnese.settings import ConfigurationError
from sqlalchemy.exc import SQLAlchemyError
import hashlib

# This review switch is intentionally local; no environment/legacy settings are read.
SHOW_EXAMS = True

def save(key):
    st.session_state.answers[key] = st.session_state['widget:'+key]
    prune()

def prune():
    st.session_state.answers = clean(st.session_state.answers, SHOW_EXAMS)
    for q in QUESTIONS:
        if not visible(q, st.session_state.answers, SHOW_EXAMS):
            st.session_state.pop('widget:'+q.id, None)

def go(page):
    st.session_state.page = page
    st.session_state.errors = {}

def advance(page):
    st.session_state.errors = validate(st.session_state.answers, page, SHOW_EXAMS)
    if not st.session_state.errors: go(page+1)

def confirm():
    if st.session_state.get('_form_mode', 'demo') == 'convite':
        try:
            submit(session_factory(), st.session_state.get('_invite_token'),
                   st.session_state.answers, st.session_state.get('aviso') is True, SHOW_EXAMS)
        except InvalidAnswers as exc:
            st.session_state.errors = exc.errors
            return
        except InviteUnavailable as exc:
            st.session_state.errors = {'convite': str(exc)}
            return
        except (SQLAlchemyError, ConfigurationError):
            st.session_state.errors = {'gravacao': 'Não foi possível confirmar a gravação. Suas respostas continuam nesta sessão. Tente novamente.'}
            return
        st.session_state.pop('ficha', None)
        go(6)
        return
    st.session_state.errors = validate(st.session_state.answers, show_exams=SHOW_EXAMS)
    if not st.session_state.get('aviso'): st.session_state.errors['aviso'] = 'Confirme o aviso no Início.'
    if not st.session_state.errors:
        st.session_state.ficha = {'catalogo': VERSION, 'aviso': 'demo-v1', 'respostas': deepcopy(clean(st.session_state.answers, SHOW_EXAMS))}
        go(6)

# Store independent drafts, never transfer answers between modes or invitations.
FORM_KEYS = ('answers', 'page', 'errors', 'aviso', 'ficha')
def activate_scope(mode='demo', token=None):
    scope = mode + (':' + hashlib.sha256(token.encode()).hexdigest() if token else '')
    previous = st.session_state.get('_form_scope')
    drafts = st.session_state.setdefault('_form_drafts', {})
    if scope != previous:
        if previous is not None:
            drafts[previous] = {key: deepcopy(st.session_state[key]) for key in FORM_KEYS if key in st.session_state}
        for key in list(st.session_state):
            if key in FORM_KEYS or key.startswith('widget:') or key.startswith('edit:'):
                del st.session_state[key]
        for key, value in drafts.get(scope, {}).items(): st.session_state[key] = deepcopy(value)
        st.session_state['_form_scope'] = scope
    st.session_state['_form_mode'] = mode
    st.session_state['_invite_token'] = token


def start():
    if st.session_state.get('aviso'): go(0)
    else: st.session_state.errors = {'aviso': 'Confirme a leitura do aviso para começar.'}

def field(q):
    answers = st.session_state.answers
    key = 'widget:'+q.id
    if key not in st.session_state: st.session_state[key] = answers.get(q.id)
    label = q.label + (' *' if q.required else '')
    if q.id=='objetivos.subir_ponto' and answers.get('objetivos.comprometimento')==10:
        label = 'O que ajudaria a manter essa nota?'
    kwargs = dict(key=key, on_change=save, args=(q.id,))
    if q.kind in ('text','textarea'):
        if st.session_state[key] is None: st.session_state[key]=''
        (st.text_area if q.kind=='textarea' else st.text_input)(label, **kwargs)
    elif q.kind in ('select','scale'):
        opts = q.options if q.kind=='select' else tuple(range(int(q.minimum),int(q.maximum)+1))
        st.selectbox(label, opts, index=None, placeholder='Selecione uma resposta', **kwargs)
    elif q.kind=='date':
        st.date_input(label, value=None, min_value=date(1900,1,1), max_value=date.today(), format='DD/MM/YYYY', **kwargs)
    else:
        integer=q.kind=='integer'
        st.number_input(label, min_value=int(q.minimum) if integer else float(q.minimum), max_value=int(q.maximum) if integer else float(q.maximum), value=None, step=1 if integer else 0.1, help=f'Unidade: {q.unit}. Limites propostos para revisão: {q.minimum} a {q.maximum}.', **kwargs)
    if q.id in st.session_state.errors: st.error(st.session_state.errors[q.id])

def render(mode="demo", token=None):
    activate_scope(mode, token)
    invited = mode == "convite"
    # Keep widget state alive across pages; answers are stored independently.
    for key in list(st.session_state):
        if key.startswith("widget:") or key == "aviso":
            st.session_state[key] = st.session_state[key]
    st.session_state.setdefault('answers', {})
    st.session_state.setdefault('page', -1)
    st.session_state.setdefault('errors', {})
    header()
    st.caption('Convite individual · homologação · dados fictícios' if invited else 'Demonstração · dados fictícios')
    page=st.session_state.page
    if page==-1:
        st.title('Vamos conhecer sua rotina?')
        st.write('Responda cinco etapas e revise antes de confirmar. Os campos com * são obrigatórios; informe também pelo menos um contato.')
        st.info('Use somente dados fictícios. Ao confirmar, suas respostas serão gravadas no banco de homologação e ficarão disponíveis ao profissional autorizado. Antes da confirmação, o rascunho é temporário e pode ser perdido ao fechar a sessão. Não há IA, PDF ou e-mail nesta etapa.' if invited else 'Use somente dados fictícios. As respostas ficam temporariamente nesta sessão. Recarregar, fechar a sessão ou reiniciar a aplicação pode apagar o preenchimento. Esta demonstração não envia sua ficha, não gera relatório e não envia e-mail.')
        st.checkbox('Li o aviso de homologação e usarei somente dados fictícios. *' if invited else 'Li o aviso de demonstração e usarei somente dados fictícios. *',key='aviso')
        st.button('Iniciar', type='primary', on_click=start)
        if 'aviso' in st.session_state.errors: st.error(st.session_state.errors['aviso'])
        return
    if page==6 and invited:
        st.title('Anamnese recebida')
        st.success('O recebimento deste convite já foi confirmado. Obrigado!')
        st.write('A ficha está disponível somente ao profissional autorizado no painel privado.')
        return
    if page==6:
        st.title('Demonstração concluída')
        st.success('Sua ficha fictícia foi confirmada nesta sessão.')
        st.write('Os dados são temporários e podem ser perdidos ao fechar ou recarregar a sessão. Nenhum envio externo foi realizado.')
        st.caption(f'Catálogo {st.session_state.ficha["catalogo"]} · confirmação de demonstração')
        with st.expander('Consultar ficha fictícia confirmada'):
            review(st.session_state.ficha['respostas'], editable=False)
        if st.button('Iniciar nova demonstração'):
            st.session_state.get('_form_drafts', {}).pop(st.session_state.get('_form_scope'), None)
            for key in list(st.session_state):
                if key in FORM_KEYS or key.startswith('widget:'): del st.session_state[key]
            st.rerun()
        return
    if page<5:
        st.caption(f'Etapa {page+1} de 5')
        st.progress((page+1)/5)
        st.title(SECTIONS[page])
        st.caption('As perguntas sem * são opcionais. Deixe em branco se não quiser informar.')
        prune()
        for q in QUESTIONS:
            if q.section==page and visible(q, st.session_state.answers, SHOW_EXAMS):
                if q.id=='exames.hemograma':
                    st.subheader('Exames (opcionais)')
                    st.caption('Sem envio de laudos. Informe componentes em linhas separadas, com valor e unidade conforme o resultado. A exibição deste bloco será revisada com Thiago.')
                field(q)
        for message in warnings(st.session_state.answers): st.warning(message)
        st.button('Continuar' if page<4 else 'Revisar', type='primary', on_click=advance, args=(page,))
        st.button('Voltar', on_click=go, args=(page-1,))
    else:
        st.title('Revise sua anamnese' if invited else 'Revise sua ficha fictícia')
        review(clean(st.session_state.answers,SHOW_EXAMS))
        for message in warnings(st.session_state.answers): st.warning(message)
        if st.session_state.errors: st.error('Há campos para corrigir. Use “Corrigir” na categoria correspondente. '+ ' '.join(st.session_state.errors.values()))
        st.caption('A confirmação grava a ficha no banco de homologação.' if invited else 'Confirmar conserva a ficha apenas na sessão temporária.')
        st.button('Enviar anamnese' if invited else 'Confirmar demonstração', type='primary', on_click=confirm)
        st.button('Voltar aos objetivos', on_click=go, args=(4,))
        st.button('Voltar ao Início', on_click=go, args=(-1,))

def review(answers, editable=True):
    for index,title in enumerate(SECTIONS):
        st.subheader(title)
        if editable: st.button('Corrigir '+title, key=f'edit:{index}', on_click=go, args=(index,))
        for q in QUESTIONS:
            if q.section==index and visible(q,answers,SHOW_EXAMS):
                st.write(q.label)
                value=answers.get(q.id)
                if isinstance(value,date): value=value.strftime('%d/%m/%Y')
                st.text('Não informado' if value is None or value=='' else str(value)+(f' {q.unit}' if q.unit else ''))

