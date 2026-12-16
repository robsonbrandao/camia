"""
CamIA: ponto de entrada.  streamlit run app.py

Páginas na barra lateral. Caminho do paciente: Fila -> Box -> Atendimento.
  Fila            (tela inicial) quem espera, em que ordem, e os 5 boxes;
                  chegada de pacientes (PDFs, pasta, digitado) e modo simulação
  Box             tela do atendente: chamar próximo, a mesma ficha da Triagem,
                  confirmar ou reclassificar a cor, pedir ajuda, abrir o
                  atendimento e encerrar
  Triagem avulsa  (outras ferramentas) para casos fora da fila        relato por voz/texto/PDF -> sugestão de cor -> confirmação
  Atendimento     depois da triagem: clínica, procedimentos, complicação,
                  conduta e retorno; exporta exemplo para e-SUS APS e RNDS
  Paciente simulado  treino de anamnese com pacientes fictícios: o aluno
                  pergunta, escolhe a cor e vê o que faltou perguntar
  Integração ROMEO  demonstração da proposta: o ROMEO (sistema da faculdade)
                  manda só o código do caso e o relato sem identificação; a
                  CamIA devolve o atendimento pelo código (romeo.py)
  Painel do gestor  volume por cor e destino, espera real x tempo máximo
  Administração   (com senha) importar PDFs, cor do professor, treinar,
                  versões, avaliar, estado do sistema e ajustes

Em todas as páginas, a mascote do canto inferior direito tira dúvidas de
como usar o app (ajuda.py + docs/manual_camia.md).
"""

from pathlib import Path

import streamlit as st

import marca
import mascote

RAIZ = Path(__file__).parent

# Ícone da aba = os dois balões da logo (assets/marca, ver marca.py)
st.set_page_config(page_title="CamIA", page_icon=marca.ICONE_ABA, layout="wide")
marca.mostrar_na_barra_lateral()
pagina = st.navigation({
    # Caminho do paciente: Fila -> Box -> Atendimento
    "Atendimento do paciente": [
        st.Page(RAIZ / "telas" / "fila.py", title="1 · Fila", icon=":material/format_list_numbered:", default=True),
        st.Page(RAIZ / "telas" / "box.py", title="2 · Box", icon=":material/desktop_windows:", url_path="box"),
        st.Page(RAIZ / "telas" / "atendimento.py", title="3 · Atendimento", icon=":material/stethoscope:",
                url_path="atendimento"),
    ],
    "Outras ferramentas": [
        st.Page(RAIZ / "telas" / "tela_triagem.py", title="Triagem avulsa", icon=":material/emergency:",
                url_path="triagem"),
        st.Page(RAIZ / "telas" / "paciente_simulado.py", title="Paciente simulado", icon=":material/school:",
                url_path="paciente-simulado"),
        st.Page(RAIZ / "telas" / "romeo.py", title="Integração ROMEO", icon=":material/sync_alt:",
                url_path="romeo"),
        st.Page(RAIZ / "telas" / "gestor.py", title="Painel do gestor", icon=":material/monitoring:",
                url_path="gestor"),
        st.Page(RAIZ / "telas" / "administracao.py", title="Administração", icon=":material/admin_panel_settings:",
                url_path="administracao"),
    ],
})
st.sidebar.caption("CamIA · Interface 4.3")
# Mascote de ajuda (canto inferior direito): antes de pagina.run() porque
# algumas páginas param no meio (st.stop) e ela precisa aparecer em todas.
mascote.mostrar()
pagina.run()
