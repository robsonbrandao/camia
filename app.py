"""
CamIA: ponto de entrada.  streamlit run app.py

Duas páginas na barra lateral:
  Triagem         relato por voz/texto/PDF -> sugestão de cor -> confirmação
  Administração   (com senha) importar PDFs, cor do professor, treinar,
                  versões, avaliar, estado do sistema e ajustes

Versão online (Streamlit Community Cloud): as variáveis CAMIA_* vêm dos
"Secrets" do app (ver .streamlit/secrets.toml.exemplo e NUVEM.md).
"""

import hmac
import os
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).parent
AVATAR = str(RAIZ / "assets" / "camia_avatar.png")


def _segredos_para_ambiente():
    """Copia os segredos CAMIA_* do Streamlit para variáveis de ambiente
    ANTES de qualquer import de config.py (que lê tudo do ambiente)."""
    try:
        itens = dict(st.secrets)
    except Exception:           # sem secrets.toml (uso local no Mac)
        return
    for chave, valor in itens.items():
        if chave.startswith("CAMIA_") and isinstance(valor, (str, int, float, bool)) \
                and not os.environ.get(chave):
            os.environ[chave] = str(valor)


_segredos_para_ambiente()

import config  # noqa: E402  (depois dos segredos)

st.set_page_config(page_title="CamIA", page_icon=AVATAR, layout="wide")


def _porta_de_entrada():
    """Se CAMIA_SENHA_ACESSO estiver definida, pede a senha antes de abrir."""
    if not config.SENHA_ACESSO or st.session_state.get("_acesso_ok"):
        return
    st.title("CamIA")
    st.write("Versão de avaliação. Digite a senha de acesso que você recebeu.")
    with st.form("acesso"):
        senha = st.text_input("Senha de acesso", type="password")
        if st.form_submit_button("Entrar", type="primary"):
            if hmac.compare_digest(senha.encode(), config.SENHA_ACESSO.encode()):
                st.session_state["_acesso_ok"] = True
                st.rerun()
            st.error("Senha incorreta.")
    st.stop()


_porta_de_entrada()

if config.NUVEM:
    st.warning(
        "**Versão de avaliação online, uso educacional.** Use só casos fictícios: não digite nem fale "
        "nome, documento, datas ou outros dados reais de pacientes. O texto e o áudio são processados "
        "por um modelo open source hospedado fora da USP. A CamIA não substitui o(a) supervisor(a) "
        "nem o julgamento clínico; as regras de emergência e encaminhamento ainda estão em validação.",
        icon=":material/school:")

pagina = st.navigation([
    st.Page(RAIZ / "telas" / "tela_triagem.py", title="Triagem", icon=":material/emergency:", default=True),
    st.Page(RAIZ / "telas" / "administracao.py", title="Administração", icon=":material/admin_panel_settings:",
            url_path="administracao"),
])
st.sidebar.caption("CamIA · Interface 3.1" + (" · versão online de avaliação" if config.NUVEM else ""))
pagina.run()
