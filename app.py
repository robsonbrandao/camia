"""
CamIA — Assistente educacional de apoio a estagiários de odontologia
Prova de conceito em Streamlit.

Funcionalidades desta PoC:
  • Fluxo de abertura (cirurgião, período, paciente) + anamnese estruturada
  • Tela de atendimento com os 12 passos do fluxo universal
  • Dois níveis de resposta: Nível 1 (quebra-gelo) e COLA (detalhe sob demanda)
  • Campo de NOTAS RÁPIDAS sempre acessível na lateral
  • Relatório final na tela + exportação em PDF
  • Registro de sessão auditável (JSON, compatível com ciência aberta / LGPD)
  • NOVO: RAG local — colas e perguntas livres respondidas SÓ a partir dos
    PDFs internos e CSVs de casos, por LLM open source na própria máquina,
    sempre com citação (documento/página ou ID do caso) ou recusa.

Rodar:  streamlit run app.py
"""

import os
import json
import datetime as dt
from pathlib import Path

import streamlit as st

from knowledge_base import buscar_na_base, buscar_todas_na_base, FLUXO_UNIVERSAL
from kb_connector import connector, ItemBase
import config
import llm_local
from rag_index import indice_global, Indice
from report import gerar_pdf
import voice
import ai_text
import persona
import classificacao

# --------------------------------------------------------------------------
# Configuração geral
# --------------------------------------------------------------------------
BASE_DIR = Path(__file__).parent
ASSETS = BASE_DIR / "assets"
AVATAR = str(ASSETS / "camia_avatar.png")
SESSOES_DIR = BASE_DIR / "sessoes"
SESSOES_DIR.mkdir(exist_ok=True)


def asset(nome: str) -> str:
    """Caminho de uma ilustração em assets/ (string)."""
    return str(ASSETS / nome)


def asset_existe(nome: str) -> bool:
    return (ASSETS / nome).exists()

st.set_page_config(page_title="CamIA · Apoio ao Estagiário", page_icon="🦷", layout="wide")

# Paleta / estilo acolhedor (tons suaves: verde-sálvia, azul-petróleo, rosa, areia)
st.markdown(
    """
    <style>
      :root{
        --salvia:#7FB4A6; --salvia-bg:#E7F2EE;
        --petroleo:#4E8290; --petroleo-bg:#E4EFF1;
        --rosa:#E8A6B8; --rosa-bg:#FBEDF1;
        --areia:#EBC88B; --areia-bg:#FBF1DD;
        --tinta:#2E4A4F;
      }
      .stApp { background: #FAF7F2; }
      .block-container { padding-top: 1.4rem; max-width: 920px; }
      html, body, [class*="css"] { font-size: 17px; }
      h1{ font-size:2.1rem; } h2{ font-size:1.7rem; } h3{ font-size:1.35rem; } h4{ font-size:1.15rem; }
      h1,h2,h3,h4 { color:#2E4A4F; }
      p, li, label, .stMarkdown { font-size:1.05rem; line-height:1.6; }

      .camia-bubble {
        background:var(--salvia-bg); border-left:5px solid var(--salvia);
        padding:20px 22px; border-radius:18px; margin-bottom:16px;
        font-size:1.15rem; line-height:1.6; color:#234;
      }
      .cola-card {
        background:#fff; border:1px solid #ECE6DC; border-radius:18px;
        padding:20px 22px; margin-bottom:14px; box-shadow:0 2px 10px rgba(46,74,79,.06);
      }
      .alerta {
        background:#FCEBEB; border-left:5px solid #E57373;
        padding:20px 22px; border-radius:18px; margin-bottom:16px; color:#7A2222;
        font-size:1.08rem;
      }
      .selo {
        display:inline-block; padding:5px 16px; border-radius:999px;
        font-size:0.92rem; font-weight:700; margin-bottom:10px;
      }
      .fonte { color:#8A8174; font-size:0.9rem; font-style:italic; }

      /* Campos bem maiores e mais macios */
      .stTextArea textarea, .stTextInput input {
        border-radius:14px !important; font-size:1.1rem !important; line-height:1.55 !important;
        background:#FFFDFA !important; border:1.5px solid #E6DFD3 !important; padding:12px 14px !important;
      }
      .stTextArea textarea:focus, .stTextInput input:focus {
        border-color:var(--salvia) !important; box-shadow:0 0 0 3px rgba(127,180,166,.20) !important;
      }
      .stTextArea label, .stTextInput label { font-size:1.05rem !important; font-weight:600 !important; }
      /* Botões arredondados e acolhedores */
      .stButton > button, .stFormSubmitButton > button {
        border-radius:14px; padding:0.65rem 1.1rem; font-weight:600; font-size:1.05rem; border:1px solid #E6DFD3;
      }
      .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"]{
        background:var(--salvia); border-color:var(--salvia); color:#fff;
      }
      section[data-testid="stSidebar"] { background:#FFFDFA; border-right:1px solid #EFE9DF; }
      .stProgress > div > div > div { background:var(--salvia) !important; }

      /* Cola rica estruturada (modelo do video) */
      .cola-rica h4 { color:#2E4A4F; margin:14px 0 6px; font-size:1.18rem; }
      .cola-rica ul { margin:4px 0 10px; padding-left:22px; }
      .cola-rica li { font-size:1.06rem; line-height:1.6; margin-bottom:5px; }
      .cola-rica .sec-num {
        display:inline-flex; width:26px; height:26px; border-radius:50%;
        background:var(--salvia); color:#fff; align-items:center; justify-content:center;
        font-size:0.95rem; font-weight:700; margin-right:8px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

# --------------------------------------------------------------------------
# Estado da sessão
# --------------------------------------------------------------------------
def init_state():
    defaults = {
        "etapa": "abertura",        # abertura -> atendimento -> relatorio
        "cirurgiao": "",
        "periodo": "",
        "paciente": "",
        "anamnese": {
            "queixa": "", "historico": "", "sinais": "",
            "alergias": "", "medicacoes": "", "comorbidades": "", "outros": "",
        },
        "passo_atual": 0,           # índice em FLUXO_UNIVERSAL
        "passos_feitos": {},        # idx -> {"conduta": str, "cola": bool}
        "notas": [],                # lista de dicts {hora, texto}
        "classificacao": None,      # classificação de urgência por cores (classificacao.registro)
        "consultas": [],            # perguntas à base (auditoria): pergunta, resposta, citações
        "iniciado_em": dt.datetime.now().isoformat(timespec="seconds"),
    }
    for k, v in defaults.items():
        st.session_state.setdefault(k, v)

init_state()


# --------------------------------------------------------------------------
# Renderização de resposta ancorada (RAG)
# --------------------------------------------------------------------------
def mostrar_citacoes(citacoes: list, chave: str):
    if not citacoes:
        return
    with st.expander(f"🔎 Ver {len(citacoes)} trecho(s) citado(s) — confira na fonte"):
        for c in citacoes:
            icone = "🗂️" if c.get("tipo") == "caso" else "📄"
            st.markdown(f"**[{c['n']}] {icone} {c['citacao']}**  ·  _similaridade {c.get('sim', 0):.2f}_")
            st.caption(c["trecho"])


# --------------------------------------------------------------------------
# Classificação de urgência por cores
# --------------------------------------------------------------------------
def _faixa_html(n: dict, destaque: bool = False) -> str:
    borda = "4px solid #2E4A4F" if destaque else "1px solid rgba(0,0,0,.08)"
    return (f'<div style="display:flex;border-radius:12px;overflow:hidden;margin-bottom:8px;border:{borda};">'
            f'<div style="background:{n["cor_hex"]};color:{n["cor_texto"]};min-width:150px;'
            f'padding:10px 12px;font-weight:800;font-size:.85rem;display:flex;align-items:center;">'
            f'{n["rotulo_faixa"]}</div>'
            f'<div style="background:{n["cor_hex"]};color:{n["cor_texto"]};opacity:.92;padding:10px 14px;'
            f'font-size:.98rem;line-height:1.45;">{n["definicao"]}</div></div>')


def selo_classificacao():
    c = st.session_state.get("classificacao")
    if not c:
        st.caption("🚦 Urgência: _ainda não classificada_")
        return
    st.markdown(f'<span class="selo" style="background:{c["cor_hex"]};color:{c["cor_texto"]};">'
                f'🚦 {c["rotulo"]}</span>', unsafe_allow_html=True)


def tela_classificacao(passo_titulo: str):
    st.markdown("#### 🚦 Classificação de urgência")
    st.caption("Escolha com o supervisor. A CamIA mostra as definições da tabela de "
               "classificação por cores e registra sua escolha no relatório.")
    atual = (st.session_state.get("classificacao") or {}).get("codigo")
    for n in classificacao.NIVEIS:
        st.markdown(_faixa_html(n, destaque=(n["codigo"] == atual)), unsafe_allow_html=True)
    opcoes = [n["codigo"] for n in classificacao.NIVEIS]
    escolha = st.radio("Classificação deste paciente", opcoes, horizontal=True,
                       index=opcoes.index(atual) if atual in opcoes else None,
                       format_func=lambda c: classificacao.nivel(c)["rotulo"],
                       key="radio_classificacao")
    if escolha and escolha != atual:
        st.session_state.classificacao = classificacao.registro(escolha, passo_titulo)
        st.rerun()
    if atual in classificacao.GRAVES:
        st.markdown('<div class="alerta">⚠️ <b>Classificação grave:</b> acione o supervisor '
                    "agora e siga o protocolo de emergência do serviço.</div>",
                    unsafe_allow_html=True)
    st.caption(f"Fonte: {classificacao.FONTE}")


def status_ia() -> str:
    ind = indice_global()
    llm = "🟢" if llm_local.disponivel() else "🔴"
    base = f"🟢 {ind.meta.get('n_trechos', 0)} trechos" if ind else "🔴 não indexada"
    return f"LLM local {llm} `{config.LLM_MODEL}` · Base {base}"


# --------------------------------------------------------------------------
# Cabeçalho com avatar
# --------------------------------------------------------------------------
def cabecalho():
    c1, c2 = st.columns([1, 6])
    with c1:
        if os.path.exists(AVATAR):
            st.image(AVATAR, width=110)
    with c2:
        st.markdown("## CamIA 🦷")
        st.caption(
            "Sua assistente de apoio à decisão e à memória de protocolo. "
            "**Não substitui** o julgamento clínico do aluno, do supervisor ou da professora."
        )


# --------------------------------------------------------------------------
# Painel lateral: NOTAS RÁPIDAS (sempre acessível)
# --------------------------------------------------------------------------
def painel_notas():
    with st.sidebar:
        if os.path.exists(AVATAR):
            st.image(AVATAR, width=110)

        n_notas = len(st.session_state.notas)
        st.markdown(f"### 📝 Notas rápidas{f'  ·  {n_notas}' if n_notas else ''}")
        st.caption("Anote observações sem sair do atendimento.")

        # Form limpa o campo automaticamente ao enviar (sem mexer em session_state
        # de um widget já instanciado -> evita o StreamlitAPIException).
        with st.form("form_nota", clear_on_submit=True):
            nova = st.text_area(
                "Nova observação", height=80,
                placeholder="Ex.: paciente relata dor pulsátil à noite...",
                label_visibility="collapsed",
            )
            enviar = st.form_submit_button("➕ Adicionar nota", use_container_width=True)
        if enviar and nova.strip():
            st.session_state.notas.append({
                "hora": dt.datetime.now().strftime("%H:%M"),
                "texto": nova.strip(),
            })
            st.rerun()

        if st.session_state.notas:
            for i, n in enumerate(reversed(st.session_state.notas)):
                real_i = len(st.session_state.notas) - 1 - i
                with st.container(border=True):
                    col_a, col_b = st.columns([6, 1])
                    col_a.markdown(f"🕒 **{n['hora']}**  \n{n['texto']}")
                    if col_b.button("✕", key=f"del_nota_{real_i}", help="Apagar nota"):
                        st.session_state.notas.pop(real_i)
                        st.rerun()
        else:
            st.caption("_Nenhuma nota ainda._")

        st.markdown("---")
        selo_classificacao()
        st.caption(status_ia())
        if st.session_state.etapa == "atendimento":
            if st.button("✅ Encerrar e gerar relatório", use_container_width=True):
                st.session_state.etapa = "relatorio"
                st.rerun()

        ver_base = st.session_state.get("_ver_base", False)
        rotulo = "↩ Voltar ao atendimento" if ver_base else "📚 Base de conhecimento"
        if st.button(rotulo, use_container_width=True):
            st.session_state["_ver_base"] = not ver_base
            st.rerun()


# --------------------------------------------------------------------------
# TELA 1 — Abertura
# --------------------------------------------------------------------------
def tela_abertura():
    bw1, bw2 = st.columns([5, 1])
    bw1.markdown(f'<div class="camia-bubble">{persona.saudacao()}</div>',
                 unsafe_allow_html=True)
    if persona.apresentacao():
        with bw1.expander("Quem é a CamIA?"):
            st.markdown(persona.apresentacao())
            st.caption("A persona define só o jeito de falar. O conteúdo clínico vem "
                       "exclusivamente dos documentos internos, sempre com a fonte.")
    if asset_existe("doctors_heart.png"):
        bw2.image(asset("doctors_heart.png"), width=92)

    st.markdown("#### 👋 Identificação")
    c1, c2 = st.columns(2)
    cirurgiao = c1.text_input("Nome do cirurgião (aluno)", st.session_state.cirurgiao)
    periodo = c2.text_input("Período / semestre", st.session_state.periodo,
                            placeholder="Ex.: 7º período")
    paciente = st.text_input("Nome do paciente ou identificador anonimizado",
                            st.session_state.paciente, placeholder="Ex.: PAC-0427")

    st.markdown("#### 📝 Anamnese")
    st.caption("Pode digitar, colar ou usar a **voz do paciente**. A CamIA organiza nos campos.")

    # ---- Captura de voz (Whisper) ----
    with st.expander("🎙️ Captar anamnese por voz", expanded=False):
        if not voice.whisper_disponivel():
            st.warning(
                "Transcrição por voz indisponível neste ambiente. "
                "Instale com `pip install openai-whisper` e tenha o `ffmpeg` no sistema. "
                "Você pode seguir digitando normalmente."
            )
        st.caption("Grave a fala do paciente ou envie um arquivo de áudio (wav/mp3/m4a).")

        audio_val = None
        # st.audio_input existe no Streamlit recente; cai para file_uploader se não houver
        if hasattr(st, "audio_input"):
            audio_val = st.audio_input("Gravar fala do paciente")
        arquivo = st.file_uploader("...ou enviar arquivo de áudio",
                                   type=["wav", "mp3", "m4a", "ogg"])

        fonte_audio = audio_val or arquivo
        if fonte_audio is not None and st.button("Transcrever e organizar"):
            if not voice.whisper_disponivel():
                st.error("Whisper não está instalado neste ambiente.")
            else:
                import tempfile
                with st.spinner("Transcrevendo com Whisper..."):
                    suf = ".wav"
                    with tempfile.NamedTemporaryFile(delete=False, suffix=suf) as tmp:
                        tmp.write(fonte_audio.getvalue())
                        tmp_path = tmp.name
                    try:
                        texto = voice.transcrever(tmp_path, idioma="pt")
                        estrut = voice.estruturar_anamnese(texto)
                        # Mescla no estado, sem sobrescrever o que já estava preenchido
                        for k, v in estrut.items():
                            if v and not st.session_state.anamnese.get(k):
                                st.session_state.anamnese[k] = v
                        st.session_state["_transcricao_bruta"] = texto
                        st.success("Transcrição organizada nos campos abaixo. Revise antes de seguir.")
                        st.rerun()
                    except voice.WhisperIndisponivel as e:
                        st.error(str(e))
                    except voice.ModeloIndisponivel as e:
                        st.error("Não foi possível preparar o modelo de transcrição.")
                        st.code(str(e), language="text")
                        st.info("Você pode continuar preenchendo a anamnese digitando "
                                "normalmente — a transcrição é opcional.")

        if st.session_state.get("_transcricao_bruta"):
            st.caption("Transcrição bruta (auditoria):")
            st.text(st.session_state["_transcricao_bruta"])

    a = st.session_state.anamnese
    a["queixa"] = st.text_area("Queixa principal", a["queixa"], height=120,
                               placeholder="O que trouxe o paciente hoje, nas palavras dele...")
    col1, col2 = st.columns(2)
    a["historico"] = col1.text_area("Histórico médico/odontológico", a["historico"], height=160)
    a["sinais"] = col2.text_area("Sinais e sintomas", a["sinais"], height=160)
    col3, col4 = st.columns(2)
    a["alergias"] = col3.text_area("Alergias", a["alergias"], height=120)
    a["medicacoes"] = col4.text_area("Medicações em uso", a["medicacoes"], height=120)
    col5, col6 = st.columns(2)
    a["comorbidades"] = col5.text_area("Comorbidades / gestação / hábitos", a["comorbidades"], height=120)
    a["outros"] = col6.text_area("Outras observações", a["outros"], height=120)

    if st.button("Iniciar atendimento ➜", type="primary", use_container_width=True):
        if not (cirurgiao.strip() and periodo.strip() and paciente.strip()):
            st.error("Preencha cirurgião, período e identificação do paciente.")
        elif not a["queixa"].strip():
            st.error("Informe ao menos a queixa principal.")
        else:
            st.session_state.cirurgiao = cirurgiao.strip()
            st.session_state.periodo = periodo.strip()
            st.session_state.paciente = paciente.strip()
            st.session_state.etapa = "atendimento"
            st.rerun()


# --------------------------------------------------------------------------
# TELA 2 — Atendimento (fluxo passo a passo)
# --------------------------------------------------------------------------
def tela_atendimento():
    idx = st.session_state.passo_atual
    total = len(FLUXO_UNIVERSAL)
    passo = FLUXO_UNIVERSAL[idx]

    # Trilha de progresso
    st.progress((idx) / total, text=f"Passo {idx+1} de {total}")
    with st.expander("Ver fluxo completo (12 passos)", expanded=False):
        for i, p in enumerate(FLUXO_UNIVERSAL):
            mark = "✅" if i in st.session_state.passos_feitos else ("👉" if i == idx else "▫️")
            st.markdown(f"{mark} **{i+1}. {p['titulo']}**")

    # Cabeçalho do passo com ilustração
    ch1, ch2 = st.columns([1, 5])
    ic = passo.get("icone", "")
    if ic and asset_existe(ic):
        ch1.image(asset(ic), width=84)
    ch2.markdown(f"### Passo {idx+1} — {passo['titulo']}")
    st.markdown(f'<div class="camia-bubble">{passo["nivel1"]}</div>', unsafe_allow_html=True)

    # Alerta de segurança clínica, se aplicável
    if passo.get("alerta"):
        st.markdown(f'<div class="alerta">⚠️ <b>Segurança clínica:</b> {passo["alerta"]}</div>',
                    unsafe_allow_html=True)

    if passo["chave"] == "risco":
        tela_classificacao(passo["titulo"])

    # COLA sob demanda — gerada a partir dos documentos internos (RAG local),
    # cada uma com selo de origem e citações conferíveis.
    rotulo_btn = "📋 Me dá a cola — como fazer este passo"
    mostrar_cola = st.toggle(rotulo_btn, key=f"cola_{idx}")

    if mostrar_cola:
        with st.spinner("CamIA está consultando os documentos internos..."):
            fontes = buscar_todas_na_base(passo["chave"],
                                          contexto=st.session_state.anamnese.get("queixa", ""))
        if not fontes:
            st.markdown(
                '<div class="alerta">🔎 Isso não está no material de referência curado. '
                "Recomendo consultar o supervisor presencial antes de prosseguir. "
                "<b>A CamIA não inventa condutas.</b></div>",
                unsafe_allow_html=True,
            )
        else:
            st.caption(f"💡 {len(fontes)} fonte(s) validada(s) para este passo. "
                       "Cada cola mostra sua origem.")
            for fi, ref in enumerate(fontes):
                selo = ref["selo"]
                st.markdown(
                    f'<div class="cola-card">'
                    f'<span class="selo" style="background:{selo["bg"]};color:{selo["fg"]};">'
                    f'{selo["emoji"]} {selo["rotulo"]}</span>',
                    unsafe_allow_html=True,
                )

                secoes = ref.get("secoes") or []
                if ref.get("tipo") == "rag":
                    st.markdown(ref["detalhe"])
                    mostrar_citacoes(ref.get("citacoes") or [], f"cola_{idx}_{fi}")
                elif secoes:
                    # Cola RICA: cabeçalho com avatar + seções numeradas (modelo do vídeo)
                    av1, av2 = st.columns([1, 9])
                    if os.path.exists(AVATAR):
                        av1.image(AVATAR, width=46)
                    av2.markdown(f"**CamIA:** {ref['detalhe']}")
                    html = ['<div class="cola-rica">']
                    for si, sec in enumerate(secoes, start=1):
                        html.append(f'<h4><span class="sec-num">{si}</span>{sec["titulo"]}</h4><ul>')
                        for it in sec["itens"]:
                            if isinstance(it, dict):
                                html.append(f'<li><b>{it["termo"]}:</b> {it["texto"]}</li>')
                            else:
                                html.append(f'<li>{it}</li>')
                        html.append('</ul>')
                    html.append('</div>')
                    st.markdown("".join(html), unsafe_allow_html=True)
                else:
                    st.markdown(f'<div style="margin:2px 0 8px;">{ref["detalhe"]}</div>',
                                unsafe_allow_html=True)
                    sub = ref.get("passos") or []
                    if sub:
                        feitos = 0
                        for j, item in enumerate(sub):
                            if st.checkbox(item, key=f"cola_{idx}_f{fi}_sub_{j}"):
                                feitos += 1
                        st.progress(feitos / len(sub),
                                    text=f"{feitos} de {len(sub)} itens concluídos")

                st.markdown(f'<span class="fonte">Fonte: {ref["fonte"]}'
                            f'{" · " + ref["autor"] if ref.get("autor") else ""}</span></div>',
                            unsafe_allow_html=True)

    # Pergunta livre à base (sempre ancorada; fora da base → recusa)
    with st.expander("💬 Pergunte à CamIA (só responde com os documentos internos)", expanded=False):
        with st.form(f"form_pergunta_{idx}", clear_on_submit=False):
            pergunta = st.text_input("Sua dúvida", key=f"pergunta_{idx}",
                                     placeholder="Ex.: como diferenciar pulpite reversível de irreversível?")
            perguntar = st.form_submit_button("Perguntar")
        if perguntar and pergunta.strip():
            with st.spinner("Buscando nos documentos e casos..."):
                r = connector.responder(pergunta.strip(),
                                        st.session_state.anamnese.get("queixa", "")) \
                    if hasattr(connector, "responder") else None
            if r is None:
                st.info("O conector atual não suporta perguntas livres (CAMIA_KB=json).")
            else:
                st.session_state.consultas.append({
                    "hora": dt.datetime.now().strftime("%H:%M"), "passo": passo["titulo"],
                    "pergunta": r["pergunta"], "resposta": r["resposta"], "modo": r["modo"],
                    "recusou": r["recusou"], "modelo": r["modelo"],
                    "citacoes": [{k: c[k] for k in ("n", "citacao", "doc", "pagina", "caso_id")}
                                 for c in r["citacoes"]],
                })
        ultimas = [c for c in st.session_state.consultas if c["passo"] == passo["titulo"]]
        for c in reversed(ultimas[-3:]):
            st.markdown(f"**🧑‍⚕️ {c['pergunta']}**")
            if c["recusou"]:
                st.markdown(f'<div class="alerta">🔎 {c["resposta"]}</div>', unsafe_allow_html=True)
            else:
                if c["modo"] == "extrativo":
                    st.caption("LLM local desligado: mostrando os trechos literais mais próximos.")
                st.markdown(c["resposta"])
                st.caption("Fontes: " + "; ".join(f"[{x['n']}] {x['citacao']}" for x in c["citacoes"]))

    # Registro da conduta executada neste passo
    conduta = st.text_area("✍️ O que você executou / observou neste passo?",
                            value=st.session_state.passos_feitos.get(idx, {}).get("conduta", ""),
                            key=f"conduta_{idx}", height=130,
                            placeholder="Descreva com suas palavras o que foi feito...")

    nav1, nav2, nav3 = st.columns([1, 2, 1])
    if nav1.button("⬅ Voltar", disabled=(idx == 0), use_container_width=True):
        st.session_state.passo_atual = max(0, idx - 1)
        st.rerun()

    rotulo_avancar = "Confirmar e avançar ➜" if idx + 1 < total else "Confirmar e finalizar ✓"
    if nav2.button(rotulo_avancar, type="primary", use_container_width=True):
        st.session_state.passos_feitos[idx] = {
            "titulo": passo["titulo"],
            "conduta": conduta.strip(),
            "cola": bool(mostrar_cola),
        }
        if idx + 1 < total:
            st.session_state.passo_atual = idx + 1
        else:
            st.session_state.etapa = "relatorio"
        st.rerun()

    if nav3.button("Pular ⤳", use_container_width=True):
        if idx + 1 < total:
            st.session_state.passo_atual = idx + 1
            st.rerun()


# --------------------------------------------------------------------------
# TELA 3 — Relatório final
# --------------------------------------------------------------------------
def montar_dados_relatorio():
    return {
        "cirurgiao": st.session_state.cirurgiao,
        "periodo": st.session_state.periodo,
        "paciente": st.session_state.paciente,
        "iniciado_em": st.session_state.iniciado_em,
        "encerrado_em": dt.datetime.now().isoformat(timespec="seconds"),
        "anamnese": st.session_state.anamnese,
        "passos_feitos": st.session_state.passos_feitos,
        "notas": st.session_state.notas,
        "consultas_base": st.session_state.consultas,
        "classificacao_urgencia": st.session_state.get("classificacao"),
        "fluxo": FLUXO_UNIVERSAL,
    }


def tela_relatorio():
    dados = montar_dados_relatorio()

    rh1, rh2 = st.columns([5, 1])
    rh1.markdown("## 📄 Relatório final do atendimento")
    rh1.caption("Resumo do caso, condutas e aprendizado. Disponível na tela e em PDF.")
    if asset_existe("line_graph.png"):
        rh2.image(asset("line_graph.png"), width=92)

    c1, c2, c3 = st.columns(3)
    c1.metric("Cirurgião", dados["cirurgiao"])
    c2.metric("Período", dados["periodo"])
    c3.metric("Paciente", dados["paciente"])

    # ---- Documentação clínica redigida com apoio da IA ----
    st.markdown("### 🩺 Documentação clínica do caso")
    if ai_text.ia_disponivel():
        st.caption("A CamIA reescreve suas anotações em uma documentação profissional. "
                   "Os fatos são preservados; apenas a forma é aprimorada.")
    else:
        st.caption("Documentação automática. _(Para reescrita avançada por IA, configure "
                   "a chave da API — veja o README. Sem ela, é gerado um resumo simples.)_")

    dados_tmp = dict(dados)
    dados_tmp["aprendizado"] = st.session_state.get("aprendizado", "")

    if st.button("✍️ Gerar documentação com a CamIA", type="primary"):
        with st.spinner("CamIA está redigindo a documentação do caso..."):
            st.session_state["_doc_clinica"] = ai_text.redigir_resumo_caso(dados_tmp)

    if st.session_state.get("_doc_clinica"):
        dc1, dc2 = st.columns([1, 11])
        if os.path.exists(AVATAR):
            dc1.image(AVATAR, width=52)
        dc2.markdown(
            f'<div class="camia-bubble" style="margin-top:0;">'
            f'{st.session_state["_doc_clinica"]}</div>',
            unsafe_allow_html=True,
        )
        st.caption("📝 Texto redigido com apoio da IA a partir das anotações do aluno. "
                   "Revise antes de validar.")

    st.markdown("### 🚦 Classificação de urgência")
    cu = dados.get("classificacao_urgencia")
    if cu:
        st.markdown(_faixa_html({**classificacao.nivel(cu["codigo"])}, destaque=True),
                    unsafe_allow_html=True)
        st.caption(f"Registrada às {cu['hora']} ({cu['passo']}). Fonte: {cu['fonte']}")
    else:
        st.info("Urgência não classificada neste atendimento.")

    st.markdown("### Anamnese")
    a = dados["anamnese"]
    st.markdown(
        f"- **Queixa principal:** {a['queixa'] or '—'}\n"
        f"- **Histórico:** {a['historico'] or '—'}\n"
        f"- **Sinais/sintomas:** {a['sinais'] or '—'}\n"
        f"- **Alergias:** {a['alergias'] or '—'}\n"
        f"- **Medicações:** {a['medicacoes'] or '—'}\n"
        f"- **Comorbidades/hábitos:** {a['comorbidades'] or '—'}\n"
        f"- **Outros:** {a['outros'] or '—'}"
    )

    st.markdown("### Passos executados")
    if dados["passos_feitos"]:
        for i in sorted(dados["passos_feitos"].keys()):
            p = dados["passos_feitos"][i]
            cola_tag = " · _consultou a cola_" if p.get("cola") else ""
            st.markdown(f"**{i+1}. {p['titulo']}**{cola_tag}")
            st.markdown(f"> {p['conduta'] or '_(sem registro de conduta)_'}")
    else:
        st.info("Nenhum passo registrado.")

    st.markdown("### Notas rápidas do atendimento")
    if dados["notas"]:
        for n in dados["notas"]:
            st.markdown(f"- **{n['hora']}** — {n['texto']}")
    else:
        st.info("Nenhuma nota registrada.")

    if dados.get("consultas_base"):
        st.markdown("### 💬 Consultas à base durante o atendimento")
        for c in dados["consultas_base"]:
            fontes_txt = "; ".join(x["citacao"] for x in c["citacoes"]) or "sem evidência (recusou)"
            st.markdown(f"- **{c['hora']}** ({c['passo']}) — _{c['pergunta']}_ → {fontes_txt}")

    st.markdown("### 🎓 O que levo deste caso (aprendizado)")
    aprendizado = st.text_area(
        "Síntese do aluno sobre o caso",
        placeholder="Ex.: aprendi a conduzir a anamnese antes da anestesia e a "
                    "reconhecer sinais de risco sistêmico...",
        height=160, key="aprendizado",
    )

    st.markdown("---")
    cga, cgb = st.columns([1, 1])

    if cga.button("📥 Gerar PDF do relatório", type="primary"):
        dados["aprendizado"] = aprendizado.strip()
        dados["doc_clinica"] = st.session_state.get("_doc_clinica", "")
        nome_pdf = f"relatorio_{dados['paciente']}_{dt.datetime.now():%Y%m%d_%H%M}.pdf"
        caminho = SESSOES_DIR / nome_pdf
        gerar_pdf(dados, str(caminho), avatar_path=AVATAR if os.path.exists(AVATAR) else None)
        # Persistência auditável (ciência aberta / LGPD)
        with open(SESSOES_DIR / nome_pdf.replace(".pdf", ".json"), "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        with open(caminho, "rb") as f:
            st.download_button("⬇️ Baixar relatório em PDF", f.read(),
                            file_name=nome_pdf, mime="application/pdf",
                            use_container_width=True)
        st.success("Relatório gerado e sessão registrada (JSON auditável).")

    if cgb.button("🔄 Novo atendimento"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()


# --------------------------------------------------------------------------
# TELA — Base de conhecimento (fontes + área de contribuição do aluno)
# --------------------------------------------------------------------------
def tela_base():
    st.markdown("## 📚 Base de conhecimento da professora")
    st.caption("A CamIA responde **exclusivamente** com este material. Item ausente → "
               "ela avisa que não está na base e recomenda o supervisor. Nunca inventa.")

    st.markdown("### ⚙️ Motor local")
    st.markdown(status_ia())
    st.caption(f"PDFs em `{config.DOCS_DIR}` · CSVs de casos em `{config.CASOS_DIR}` · "
               f"embedding `{config.EMBED_MODEL}` · limiar de evidência {config.MIN_SIM}")
    if not llm_local.disponivel():
        st.info(f"LLM local não encontrado. No terminal: `ollama pull {config.LLM_MODEL}` "
                "e deixe o Ollama aberto. Sem ele, a CamIA mostra só os trechos literais.")
    if st.button("🔄 (Re)indexar documentos e casos"):
        with st.spinner("Indexando (só arquivos novos ou alterados)..."):
            try:
                r = Indice().construir(progresso=lambda m: None)
                indice_global(recarregar=True)
                if hasattr(connector, "limpar_cache"):
                    connector.limpar_cache()
                st.success(f"{r['n_trechos']} trechos de {r['n_arquivos']} arquivos indexados.")
                for av in r["avisos"]:
                    st.warning(av)
            except Exception as e:
                st.error(f"Falha ao indexar: {e}. O Ollama está rodando com `{config.EMBED_MODEL}`?")

    st.markdown("### Fontes ativas (validadas)")
    fontes = connector.listar_fontes()
    if fontes:
        for f in fontes:
            st.markdown(f"- **[{f['tipo']}]** {f['fonte']} · _autor: {f['autor']}_")
    else:
        st.info("Nenhuma fonte carregada.")

    st.markdown("---")
    st.markdown("### Área de contribuição do aluno")
    st.caption("Papers e anotações entram aqui. Só passam para a base ativa **após validação**, "
               "preservando a autoria (ciência aberta).")

    with st.form("nova_contrib", clear_on_submit=True):
        cc1, cc2 = st.columns(2)
        chave = cc1.selectbox("Passo do fluxo", [p["chave"] for p in FLUXO_UNIVERSAL])
        tipo = cc2.selectbox("Tipo", ["paper", "anotacao", "ficha", "memorial"])
        autor = st.text_input("Autor (aluno)")
        fonte = st.text_input("Fonte / referência citável", placeholder="Ex.: Silva et al., 2024")
        detalhe = st.text_area("Conteúdo da contribuição", height=90)
        if st.form_submit_button("Enviar para validação"):
            if detalhe.strip() and autor.strip() and fonte.strip():
                connector.adicionar_contribuicao(ItemBase(
                    chave=chave, detalhe=detalhe.strip(), fonte=fonte.strip(),
                    tipo=tipo, autor=autor.strip(), validado=False))
                st.success("Contribuição enviada. Aguardando validação da professora.")
            else:
                st.error("Preencha autor, fonte e conteúdo.")

    contribs = connector.listar_contribuicoes()
    if contribs:
        st.markdown("#### Pendentes de validação")
        for i, c in enumerate(contribs):
            with st.container(border=True):
                st.markdown(f"**[{c['tipo']}]** {c['chave']} · _autor: {c['autor']}_")
                st.markdown(f"> {c['detalhe']}")
                st.caption(f"Fonte: {c['fonte']}")
                vc1, vc2 = st.columns([3, 1])
                validador = vc1.text_input("Validado por", key=f"val_{i}",
                                           placeholder="Nome da professora/supervisor")
                if vc2.button("✅ Validar", key=f"btn_val_{i}"):
                    if validador.strip():
                        connector.validar_contribuicao(i, validador.strip())
                        st.success("Promovido para a base ativa.")
                        st.rerun()
                    else:
                        st.error("Informe quem validou.")


# --------------------------------------------------------------------------
# Roteamento
# --------------------------------------------------------------------------
cabecalho()
painel_notas()
st.markdown("---")

if st.session_state.get("_ver_base"):
    tela_base()
elif st.session_state.etapa == "abertura":
    tela_abertura()
elif st.session_state.etapa == "atendimento":
    tela_atendimento()
elif st.session_state.etapa == "relatorio":
    tela_relatorio()
