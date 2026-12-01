from pathlib import Path
import streamlit as st

ASSETS = Path(__file__).resolve().parent / 'assets'
LOGO_PATH = ASSETS / 'logo_thiago_antiga.png'
if not LOGO_PATH.is_file():
    LOGO_PATH = ASSETS / 'logo_thiago.png'

def header():
    st.markdown('''<style>.stApp {border-top:6px solid #86CE14} h1,h2,h3 {color:#064E37} div[data-testid="stMainBlockContainer"] {max-width:760px} button {min-height:44px}</style>''',unsafe_allow_html=True)
    if LOGO_PATH.is_file(): st.image(str(LOGO_PATH),width=180)
    else: st.markdown('**THIAGO BUSTAMANTE · PERSONAL**')
