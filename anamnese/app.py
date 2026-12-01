import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from anamnese.branding import header
from anamnese.db.session import session_factory
from anamnese.settings import ConfigurationError
from anamnese.services.convites import InviteUnavailable, inspect_invite
from anamnese.views.formulario import activate_scope, render

st.set_page_config(page_title='TB · Anamnese',page_icon='🌿',layout='centered')
# Login returns to the root URL; authenticated accounts land in the private panel.
page=st.query_params.get('pagina','')
token=st.query_params.get('convite')
explicit_demo=st.query_params.get('modo')=='demo'
if page=='painel' or not token and not explicit_demo and getattr(st.user, "is_logged_in", False):
    activate_scope('painel')
    from anamnese.views.painel import render as panel
    panel()
elif token is not None:
    activate_scope('convite',token)
    try:
        state=inspect_invite(session_factory(),token)
    except InviteUnavailable as exc:
        header();st.error(str(exc))
    except (ConfigurationError, SQLAlchemyError):
        header();st.error('Não foi possível verificar o convite. Tente novamente em alguns instantes.')
    else:
        if state=='usado':
            header();st.caption('Convite individual · homologação')
            st.title('Anamnese recebida')
            st.success('O recebimento deste convite já foi confirmado. Obrigado!')
            st.write('A ficha está disponível somente ao profissional autorizado no painel privado.')
        else: render(mode='convite',token=token)
else:
    render()

st.divider()
st.link_button('Área interna','/?pagina=painel')
st.link_button('Demonstração temporária','/?modo=demo')

