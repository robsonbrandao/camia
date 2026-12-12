"""
CamIA: ponto de entrada.  streamlit run app.py

Três páginas na barra lateral:
  Triagem         relato por voz/texto/PDF -> sugestão de cor -> confirmação
  Atendimento     depois da triagem: clínica, procedimentos, complicação,
                  conduta e retorno; exporta exemplo para e-SUS APS e RNDS
  Paciente simulado  treino de anamnese com pacientes fictícios: o aluno
                  pergunta, escolhe a cor e vê o que faltou perguntar
  Painel do gestor  volume por cor e destino, espera real x tempo máximo
  Administração   (com senha) importar PDFs, cor do professor, treinar,
                  versões, avaliar, estado do sistema e ajustes

Em todas as páginas, a mascote do canto inferior direito tira dúvidas de
como usar o app (ajuda.py + docs/manual_camia.md). Na barra lateral, "Voz da
CamIA" liga a leitura em voz alta das respostas (fala.py).
"""

from pathlib import Path

import streamlit as st

import fala
import mascote

RAIZ = Path(__file__).parent
AVATAR = str(RAIZ / "assets" / "camia_avatar.png")

st.set_page_config(page_title="CamIA", page_icon=AVATAR, layout="wide")
pagina = st.navigation([
    st.Page(RAIZ / "telas" / "tela_triagem.py", title="Triagem", icon=":material/emergency:", default=True),
    st.Page(RAIZ / "telas" / "atendimento.py", title="Atendimento", icon=":material/stethoscope:",
            url_path="atendimento"),
    st.Page(RAIZ / "telas" / "paciente_simulado.py", title="Paciente simulado", icon=":material/school:",
            url_path="paciente-simulado"),
    st.Page(RAIZ / "telas" / "gestor.py", title="Painel do gestor", icon=":material/monitoring:",
            url_path="gestor"),
    st.Page(RAIZ / "telas" / "administracao.py", title="Administração", icon=":material/admin_panel_settings:",
            url_path="administracao"),
])
fala.painel_lateral()
st.sidebar.caption("CamIA · Interface 3.8")
# Mascote de ajuda (canto inferior direito): antes de pagina.run() porque
# algumas páginas param no meio (st.stop) e ela precisa aparecer em todas.
mascote.mostrar()
pagina.run()
