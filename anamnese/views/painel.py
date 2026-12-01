"""Painel privado. Nenhuma operação interna depende de parâmetros de URL."""
from datetime import date, datetime
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from streamlit.errors import StreamlitSecretNotFoundError
from anamnese.branding import header
from anamnese.db.session import session_factory
from anamnese.services.auth import AccessDenied, identity_from_claims, require_user
from anamnese.services.convites import create_invite, revoke_invite, status
from anamnese.services.painel import InputError, add_opinion, get_record, list_invites, list_records, list_students, save_student
from anamnese.services.submissao import flatten
from anamnese.settings import ConfigurationError, settings
from anamnese.views.formulario import review

OPINIONS = {'endocrinologista':'Parecer de médico endocrinologista','nutricionista':'Parecer de nutricionista esportiva','fisioterapeuta':'Parecer de fisioterapeuta esportivo','observacoes_integradas':'Observações integradas do Thiago'}

def oidc_config():
    try:
        auth=dict(st.secrets.get('auth', {}))
        issuer=st.secrets.get('tb', {}).get('oidc_issuer', '')
    except StreamlitSecretNotFoundError:
        return None
    required=('redirect_uri','cookie_secret','client_id','client_secret','server_metadata_url')
    if not all(isinstance(auth.get(k),str) and auth[k].strip() and 'SUBSTITUA' not in auth[k] for k in required): return None
    if not isinstance(issuer,str) or not issuer.startswith('https://') or issuer=='https://PROVEDOR': return None
    return issuer

def render():
    header()
    st.caption('Área interna · homologação · somente dados fictícios')
    st.title('Painel de anamneses')
    issuer=oidc_config()
    if issuer is None:
        st.warning('O login OIDC ainda não foi configurado. O painel permanece protegido. Configure o provedor e autorize a conta pelo procedimento do README.')
        return
    if not getattr(st.user, "is_logged_in", False):
        st.info('Entre com sua conta autorizada para consultar alunos e fichas.')
        if st.button('Entrar com OIDC',type='primary'): st.login()
        return
    st.button('Sair',on_click=st.logout)
    try:
        identity=identity_from_claims(st.user.to_dict(),getattr(st.user, "is_logged_in", False),issuer)
        factory=session_factory()
        with factory.begin() as s: require_user(s,identity)
        private_views(factory,identity)
    except AccessDenied as exc:
        # Do not retain any rendered private data when an identity loses access.
        st.error(str(exc))
    except (ConfigurationError, SQLAlchemyError):
        st.error('Não foi possível acessar o banco de homologação. Confira a configuração e a migração.')
    except InputError as exc:
        st.error(str(exc))

def private_views(factory,identity):
    if st.session_state.get('painel:flash'): st.success(st.session_state.pop('painel:flash'))
    students=list_students(factory,identity)
    tab=st.radio('Área',['Alunos e convites','Fichas e pareceres'],horizontal=False,key='painel:area')
    if tab=='Alunos e convites':
        st.subheader('Cadastrar aluno fictício')
        with st.form('painel:cadastro',clear_on_submit=True):
            name=st.text_input('Nome completo *',max_chars=200)
            email=st.text_input('E-mail',max_chars=320)
            phone=st.text_input('Telefone / WhatsApp',max_chars=40)
            sent=st.form_submit_button('Cadastrar aluno')
        if sent:
            save_student(factory,identity,name,email,phone)
            st.success('Aluno cadastrado.')
            students=list_students(factory,identity)
        st.subheader('Alunos cadastrados')
        if not students:
            st.info('Cadastre um aluno para criar um convite.');return
        labels={s.id:f'{s.nome} · {s.email or s.telefone} · {str(s.id)[:8]}' for s in students}
        student_id=st.selectbox('Selecione explicitamente o aluno',list(labels),format_func=labels.get,index=None,key='painel:aluno')
        if st.button('Gerar convite individual',disabled=student_id is None):
            _,link=create_invite(factory,identity,student_id,settings())
            st.success('Convite criado. Copie o link agora: ele só é exibido nesta criação.')
            st.code(link,language=None)
        st.subheader('Convites')
        invites=list_invites(factory,identity)
        names={s.id:s.nome for s in students}
        state_filter=st.selectbox('Estado do convite',['Todos','pendente','usado','expirado','revogado'])
        for invite in invites:
            current=status(invite)
            if state_filter!='Todos' and state_filter!=current: continue
            st.text(f'{names.get(invite.aluno_id, "Aluno")} · {current}\nValidade: {invite.expira_em.astimezone().strftime("%d/%m/%Y %H:%M %Z")} · {str(invite.id)[:8]}')
            if current=='pendente' and st.button('Revogar convite',key='revoke:'+str(invite.id)):
                revoke_invite(factory,identity,invite.id)
                st.session_state['painel:flash']='Convite revogado.'
                st.rerun()
    else:
        st.subheader('Fichas recebidas')
        search=st.text_input('Buscar pelo nome informado na ficha',key='painel:busca')
        records=list_records(factory,identity,search)
        if not records:
            st.info('Nenhuma ficha encontrada.');return
        labels={r.id:f'{flatten(r.respostas).get("paciente.nome_completo", "Ficha")} · {r.enviada_em.astimezone().strftime("%d/%m/%Y %H:%M")} · {str(r.id)[:8]}' for r in records}
        chosen=st.selectbox('Abrir ficha',list(labels),format_func=labels.get,index=None,key='painel:ficha')
        if chosen is None: return
        record,notes=get_record(factory,identity,chosen)
        st.caption(f'Ficha {record.id} · aluno {record.aluno_id} · catálogo {record.catalogo_versao} · aviso {record.aviso_versao}')
        with st.expander('Ficha original do aluno',expanded=True): review(flatten(record.respostas),editable=False)
        st.subheader('Pareceres internos')
        for note in notes:
            st.write(f'{OPINIONS[note.tipo]} · {note.data.strftime("%d/%m/%Y")}')
            st.text(note.texto)
        with st.form('painel:parecer:'+str(chosen),clear_on_submit=True):
            kind=st.selectbox('Tipo de parecer',list(OPINIONS),format_func=OPINIONS.get)
            day=st.date_input('Data do parecer',value=date.today(),max_value=date.today(),format='DD/MM/YYYY')
            content=st.text_area('Texto conforme relatado pelo profissional / observações do Thiago')
            sent=st.form_submit_button('Gravar parecer')
        if sent:
            add_opinion(factory,identity,chosen,kind,day,content)
            st.success('Parecer gravado. Reabra a ficha para conferir o histórico.')

