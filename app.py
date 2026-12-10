"""
CamIA — triagem de urgência odontológica (tela única).

  1. O relato do paciente entra por voz (Whisper, local) ou digitado.
  2. A CamIA sugere a cor de urgência numa caixa destacada, com os sinais
     que pesaram e os casos parecidos já classificados pela professora.
  3. O clínico confirma ou troca a cor; a decisão vira um novo caso.

Rodar:  streamlit run app.py
O fluxo antigo de 12 passos continua em:  streamlit run app_fluxo_completo.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import streamlit as st

import classificacao
import config
import llm_local
import triagem
import ui
import voice

BASE_DIR = Path(__file__).parent
AVATAR = str(BASE_DIR / "assets" / "camia_avatar.png")

st.set_page_config(page_title="CamIA · Triagem de urgência", page_icon=AVATAR, layout="wide")
ui.aplicar_estilo()


def _assinatura_dados() -> tuple:
    """Muda quando uma planilha ou confirmação muda -> recarrega o triador."""
    arqs = sorted(triagem.DADOS_DIR.glob("*")) if triagem.DADOS_DIR.exists() else []
    return tuple((p.name, p.stat().st_mtime) for p in arqs)


@st.cache_resource(show_spinner="Carregando os casos de referência...")
def obter_triador(_assinatura: tuple):
    casos, exemplo = triagem.carregar_casos()
    return triagem.Triador(casos), exemplo


@st.cache_data(ttl=30, show_spinner=False)
def llm_ok() -> bool:
    return llm_local.disponivel()


def chip(cor: str) -> dict:
    return {**classificacao.nivel_por_cor(cor), "rotulo": triagem.ROTULO[cor]}


# ------------------------------------------------------------------ estado
for k, v in {"relato": "", "sugestao": None, "relato_analisado": "", "confirmado": None,
             "cor_escolhida": None, "transcricao": ""}.items():
    st.session_state.setdefault(k, v)

triador, exemplo = obter_triador(_assinatura_dados())
ui.cabecalho(AVATAR, llm_ok(), config.LLM_MODEL, len(triador.casos),
             rotulo_base="casos de referência", vazio_base="Sem casos de referência")
if exemplo:
    ui.neutro("Usando <b>casos fictícios de exemplo</b>. Coloque a planilha real de casos em "
              "<code>dados_triagem/</code> (fica fora do git) e recarregue.",
              rotulo="Base de exemplo")


def transcrever(audio):
    if not voice.whisper_disponivel():
        st.session_state["_erro_voz"] = ("Transcrição por voz indisponível: instale "
                                         "`openai-whisper` e o `ffmpeg`. Você pode digitar.")
        return
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(audio.getvalue())
    try:
        texto = voice.transcrever(tmp.name, idioma="pt")
        st.session_state.transcricao = texto
        atual = st.session_state.relato.strip()
        st.session_state.relato = f"{atual}\n{texto}".strip() if atual else texto
    except (voice.WhisperIndisponivel, voice.ModeloIndisponivel) as e:
        st.session_state["_erro_voz"] = str(e)


def analisar():
    texto = st.session_state.relato.strip()
    if not texto:
        st.session_state["_erro"] = "Escreva ou dite o relato do paciente primeiro."
        return
    idade = st.session_state.get("idade") or None
    st.session_state.sugestao = triador.sugerir(texto, idade=idade)
    st.session_state.relato_analisado = texto
    st.session_state.cor_escolhida = st.session_state.sugestao.cor
    st.session_state.confirmado = None


col_relato, col_sug = st.columns([1.05, 1], gap="large")

# ------------------------------------------------------------- relato
with col_relato:
    ui.secao("01", "Relato do paciente", "Fale ou digite")
    audio = st.audio_input("Gravar a fala do paciente") if hasattr(st, "audio_input") else None
    if audio is not None:
        st.button("Transcrever para a caixa de texto", icon=":material/graphic_eq:",
                  on_click=transcrever, args=(audio,))
    if st.session_state.get("_erro_voz"):
        st.warning(st.session_state.pop("_erro_voz"))
    st.text_area("Relato (queixa, há quanto tempo, sinais, remédios, doenças, hábitos)",
                 key="relato", height=230,
                 placeholder="Ex.: Dor no dente de baixo há 3 dias, lateja à noite, tomou dipirona "
                             "e não passou. Rosto inchado desde ontem. Hipertensa, toma losartana.")
    c1, c2 = st.columns([1, 2])
    c1.number_input("Idade (opcional)", min_value=0, max_value=110, value=None, step=1, key="idade")
    c2.write("")
    c2.button("Classificar urgência", type="primary", icon=":material/arrow_forward:",
              icon_position="right", use_container_width=True, on_click=analisar)
    if st.session_state.get("_erro"):
        st.error(st.session_state.pop("_erro"))
    if st.session_state.transcricao:
        with st.expander("Transcrição bruta (auditoria)"):
            st.text(st.session_state.transcricao)

# ------------------------------------------------------------- sugestão
with col_sug:
    ui.secao("02", "Classificação de urgência", "Sugestão para confirmar")
    s: triagem.Sugestao | None = st.session_state.sugestao
    if s and st.session_state.relato.strip() != st.session_state.relato_analisado:
        st.caption("O relato mudou desde a última análise. Clique em Classificar de novo.")
    if not s:
        ui.caixa_sugestao(None)
    else:
        meta = ""
        if s.escalado_de:
            meta = (f"Subiu de {triagem.ROTULO[s.escalado_de]} para {triagem.ROTULO[s.cor]}: "
                    "na dúvida ou com sinal de alerta, fica a cor mais grave.")
        ui.caixa_sugestao(classificacao.nivel_por_cor(s.cor), s.confianca, meta)
        if s.alerta_vermelho:
            ui.atencao("Sinal de emergência no relato: chame o supervisor <b>agora</b>. "
                       + "; ".join(ui.esc(x["descricao"]) for x in s.sinais if x["nivel"] == "vermelho") + ".",
                       rotulo="Emergência")
        ui.md(f'<p><b>Por quê.</b> {ui.esc(s.justificativa)}</p>')
        if s.sinais:
            ui.md('<p style="margin-bottom:4px"><b>Sinais que pesaram</b></p>' + "".join(
                f'<div class="cm-fonte">• {ui.esc(x["descricao"])} '
                f'<span style="font-family:var(--mono)">“{ui.esc(x["trecho"])}”</span></div>'
                for x in s.sinais))
        if s.similares:
            ui.md('<p style="margin:14px 0 2px"><b>Casos parecidos e a cor que receberam</b></p>')
            for v in s.similares:
                ui.caso_parecido(chip(v["cor"]), v["resumo"], v["sim"])
        ui.md(f'<div class="cm-fonte"><b>Método:</b> {ui.esc(s.metodo)} · '
              f'<b>Sinais:</b> {ui.esc(triagem.FONTE_SINAIS[:90])}…</div>')

        # ---------------------------------------------- confirmação do clínico
        ui.secao("03", "Decisão do clínico", "Confirme ou troque")
        escolhida = st.session_state.cor_escolhida
        ui.css_seletor_classificacao(classificacao.NIVEIS, classificacao.nivel_por_cor(escolhida)["codigo"])
        for n in classificacao.NIVEIS:
            with st.container(key=f"tri_{n['codigo']}"):
                rotulo = f"{triagem.ROTULO[n['cor']]} · {n['rotulo']}"
                if n["cor"] == s.cor:
                    rotulo += "  (sugestão)"
                if st.button(rotulo, key=f"b_{n['codigo']}", use_container_width=True):
                    st.session_state.cor_escolhida = n["cor"]
                    st.rerun()
        comentario = st.text_input("Comentário (opcional, sem nome do paciente)",
                                   placeholder="Ex.: troquei porque há trismo importante")
        rot = "Confirmar sugestão" if escolhida == s.cor else f"Registrar como {triagem.ROTULO[escolhida]}"
        if st.button(rot, type="primary", icon=":material/check:", disabled=bool(st.session_state.confirmado)):
            triagem.registrar_confirmacao(st.session_state.relato_analisado, s, escolhida, comentario,
                                          idade=st.session_state.get("idade") or None)
            st.session_state.confirmado = escolhida
            st.rerun()
        if st.session_state.confirmado:
            st.success(f"Registrado como {triagem.ROTULO[st.session_state.confirmado]}. "
                       "Este caso passa a servir de referência para os próximos.")

ui.md('<div class="cm-aviso" style="margin-top:28px">A cor é uma sugestão para apoiar o '
      'estagiário. Quem decide é o clínico responsável. O fluxo completo de 12 passos continua '
      'disponível em <code>streamlit run app_fluxo_completo.py</code>.</div>')

st.caption(f"Interface {ui.VERSAO} · Streamlit {st.__version__}")
