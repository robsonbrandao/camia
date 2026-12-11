"""
CamIA: ponto de entrada.  streamlit run app.py

Duas páginas na barra lateral:
  Triagem         relato por voz/texto/PDF -> sugestão de cor -> confirmação
  Administração   (com senha) importar PDFs, cor do professor, treinar,
                  versões, avaliar, estado do sistema e ajustes
"""

from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).parent
AVATAR = str(RAIZ / "assets" / "camia_avatar.png")

st.set_page_config(page_title="CamIA", page_icon=AVATAR, layout="wide")
pagina = st.navigation([
    st.Page(RAIZ / "telas" / "tela_triagem.py", title="Triagem", icon=":material/emergency:", default=True),
    st.Page(RAIZ / "telas" / "administracao.py", title="Administração", icon=":material/admin_panel_settings:",
            url_path="administracao"),
])
st.sidebar.caption("CamIA · Interface 3.0")
pagina.run()
