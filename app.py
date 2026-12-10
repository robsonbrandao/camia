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
import ui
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

st.set_page_config(page_title="CamIA · Apoio ao estagiário", page_icon=AVATAR, layout="wide")
ui.aplicar_estilo()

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
    with st.expander(f"Trechos citados ({len(citacoes)}) · confira na fonte",
                     icon=":material/format_quote:"):
        for c in citacoes:
            tipo = "Caso" if c.get("tipo") == "caso" else "Documento"
            ui.md(f'<span class="cm-cit">[{c["n"]}]</span> <b>{ui.esc(c["citacao"])}</b>'
                  f' <span class="cm-fonte">· {tipo} · similaridade {c.get("sim", 0):.2f}</span>'
                  f'<div class="cm-trecho">{ui.esc(c["trecho"])}</div>')


# --------------------------------------------------------------------------
# Classificação de urgência por cores (únicas cores "quentes" da interface)
# --------------------------------------------------------------------------
def selo_classificacao():
    c = st.session_state.get("classificacao")
    ui.md('<div class="cm-trilha-rot" style="margin-top:0">Urgência</div>'
          + ui.chip_classificacao(c, cheio=bool(c)))


def tela_classificacao(passo_titulo: str):
    ui.secao("", "Classificação de urgência", "Escolha com o supervisor")
    st.caption("Toque no nível que corresponde ao paciente. A CamIA mostra as definições "
               "literais da tabela de classificação por cores e registra a escolha no relatório.")
    atual = (st.session_state.get("classificacao") or {}).get("codigo")
    ui.css_seletor_classificacao(classificacao.NIVEIS, atual)
    for n in classificacao.NIVEIS:
        with st.container(key=f"tri_{n['codigo']}"):
            marca = "  ✓" if n["codigo"] == atual else ""
            definicao = n["definicao"]
            if definicao.lower().startswith(n["rotulo"].lower() + ":"):
                definicao = definicao.split(":", 1)[1].strip()
            if st.button(f"**{n['rotulo']}**{marca}  ·  {definicao}",
                         key=f"btn_tri_{n['codigo']}", use_container_width=True):
                if n["codigo"] != atual:
                    st.session_state.classificacao = classificacao.registro(n["codigo"], passo_titulo)
                    st.rerun()
    if atual in classificacao.GRAVES:
        ui.atencao("Acione o supervisor agora e siga o protocolo de emergência do serviço.",
                   rotulo="Classificação grave")
    ui.md(f'<div class="cm-fonte"><b>Fonte:</b> {ui.esc(classificacao.FONTE)}</div>')


def estado_motor():
    ind = indice_global()
    return llm_local.disponivel(), (ind.meta.get("n_trechos", 0) if ind else None)


def tela_atual() -> str:
    return "base" if st.session_state.get("_ver_base") else st.session_state.etapa


# --------------------------------------------------------------------------
# Cabeçalho
# --------------------------------------------------------------------------
def cabecalho():
    llm_ok, n_trechos = estado_motor()
    ui.cabecalho(AVATAR, llm_ok, config.LLM_MODEL, n_trechos)
    ui.etapas(tela_atual())


# --------------------------------------------------------------------------
# Painel lateral: NOTAS RÁPIDAS (sempre acessível)
# --------------------------------------------------------------------------
def painel_notas():
    with st.sidebar:
        n_notas = len(st.session_state.notas)
        ui.md(f'<div class="cm-side-t">Notas rápidas{f"<span>{n_notas}</span>" if n_notas else ""}</div>')
        st.caption("Anote observações sem sair do atendimento.")

        # Form limpa o campo automaticamente ao enviar (sem mexer em session_state
        # de um widget já instanciado -> evita o StreamlitAPIException).
        with st.form("form_nota", clear_on_submit=True, border=False):
            nova = st.text_area(
                "Nova observação", height=90,
                placeholder="Ex.: paciente relata dor pulsátil à noite...",
                label_visibility="collapsed",
            )
            enviar = st.form_submit_button("Adicionar nota", icon=":material/add:",
                                           use_container_width=True)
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
                    col_a, col_b = st.columns([5, 1], vertical_alignment="top")
                    col_a.markdown(f'<div class="cm-nota-h">{ui.esc(n["hora"])}</div>'
                                   f'<div class="cm-nota-t">{ui.esc(n["texto"])}</div>',
                                   unsafe_allow_html=True)
                    if col_b.button("", key=f"del_nota_{real_i}", help="Apagar nota",
                                    icon=":material/close:", type="tertiary"):
                        st.session_state.notas.pop(real_i)
                        st.rerun()
        else:
            ui.md('<div class="cm-vazio" style="font-size:.88rem">Nenhuma nota ainda.</div>')

        st.divider()
        if st.session_state.etapa != "abertura":
            selo_classificacao()
            st.write("")
        if st.session_state.etapa == "atendimento" and not st.session_state.get("_ver_base"):
            if st.button("Encerrar e gerar relatório", icon=":material/assignment_turned_in:",
                         use_container_width=True):
                st.session_state.etapa = "relatorio"
                st.rerun()

        ver_base = st.session_state.get("_ver_base", False)
        rotulo = "Voltar ao atendimento" if ver_base else "Base de conhecimento"
        icone = ":material/arrow_back:" if ver_base else ":material/menu_book:"
        if st.button(rotulo, icon=icone, use_container_width=True):
            st.session_state["_ver_base"] = not ver_base
            st.rerun()

        st.caption(f"Interface {ui.VERSAO} · Streamlit {st.__version__}")


# --------------------------------------------------------------------------
# TELA 1 — Abertura
# --------------------------------------------------------------------------
def tela_abertura():
    ui.fala(persona.saudacao(), AVATAR)
    if persona.apresentacao():
        with st.expander("Quem é a CamIA?", icon=":material/info:"):
            st.markdown(ui.sem_emoji(persona.apresentacao()))
            st.caption("A persona define só o jeito de falar. O conteúdo clínico vem "
                       "exclusivamente dos documentos internos, sempre com a fonte.")

    ui.secao("01", "Identificação")
    c1, c2, c3 = st.columns([2, 1, 1.4])
    cirurgiao = c1.text_input("Nome do cirurgião (aluno)", st.session_state.cirurgiao)
    periodo = c2.text_input("Período / semestre", st.session_state.periodo,
                            placeholder="Ex.: 7º período")
    paciente = c3.text_input("Paciente (identificador anonimizado)",
                             st.session_state.paciente, placeholder="Ex.: PAC-0427")

    ui.secao("02", "Anamnese", "Digite, cole ou capte pela voz do paciente")

    # ---- Captura de voz (Whisper) ----
    with st.expander("Captar anamnese por voz", icon=":material/mic:", expanded=False):
        if not voice.whisper_disponivel():
            st.warning(
                "Transcrição por voz indisponível neste ambiente. "
                "Instale com `pip install openai-whisper` e tenha o `ffmpeg` no sistema. "
                "Você pode seguir digitando normalmente.", icon=":material/mic_off:"
            )
        st.caption("Grave a fala do paciente ou envie um arquivo de áudio (wav/mp3/m4a). "
                   "A CamIA organiza a transcrição nos campos abaixo.")

        audio_val = None
        # st.audio_input existe no Streamlit recente; cai para file_uploader se não houver
        if hasattr(st, "audio_input"):
            audio_val = st.audio_input("Gravar fala do paciente")
        arquivo = st.file_uploader("...ou enviar arquivo de áudio",
                                   type=["wav", "mp3", "m4a", "ogg"])

        fonte_audio = audio_val or arquivo
        if fonte_audio is not None and st.button("Transcrever e organizar",
                                                 icon=":material/graphic_eq:"):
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
    a["queixa"] = st.text_area("Queixa principal", a["queixa"], height=100,
                               placeholder="O que trouxe o paciente hoje, nas palavras dele...")
    col1, col2 = st.columns(2)
    a["historico"] = col1.text_area("Histórico médico/odontológico", a["historico"], height=120)
    a["sinais"] = col2.text_area("Sinais e sintomas", a["sinais"], height=120)
    col3, col4 = st.columns(2)
    a["alergias"] = col3.text_area("Alergias", a["alergias"], height=90)
    a["medicacoes"] = col4.text_area("Medicações em uso", a["medicacoes"], height=90)
    col5, col6 = st.columns(2)
    a["comorbidades"] = col5.text_area("Comorbidades / gestação / hábitos", a["comorbidades"], height=90)
    a["outros"] = col6.text_area("Outras observações", a["outros"], height=90)

    st.write("")
    _, cbtn = st.columns([2, 1])
    if cbtn.button("Iniciar atendimento", type="primary", icon=":material/arrow_forward:",
                   icon_position="right", use_container_width=True):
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
def render_cola(idx: int, fi: int, ref: dict):
    """Uma fonte da cola: selo de origem, conteúdo e referência conferível."""
    with st.container(border=True, key=f"cola_card_{idx}_{fi}"):
        ui.md(ui.selo(ref["selo"]))
        secoes = ref.get("secoes") or []
        if ref.get("tipo") == "rag":
            st.markdown(ref["detalhe"])
            mostrar_citacoes(ref.get("citacoes") or [], f"cola_{idx}_{fi}")
        elif secoes:
            ui.md(f'<div class="cm-lead" style="font-size:1rem">{ref["detalhe"]}</div>')
            html = ['<div class="cola-rica">']
            for si, sec in enumerate(secoes, start=1):
                html.append(f'<h4><span class="sec-num">{si:02d}</span>{sec["titulo"]}</h4><ul>')
                for it in sec["itens"]:
                    if isinstance(it, dict):
                        html.append(f'<li><b>{it["termo"]}:</b> {it["texto"]}</li>')
                    else:
                        html.append(f'<li>{it}</li>')
                html.append('</ul>')
            html.append('</div>')
            ui.md("".join(html))
        else:
            ui.md(f'<div style="margin:2px 0 8px;">{ref["detalhe"]}</div>')
            sub = ref.get("passos") or []
            if sub:
                feitos = 0
                for j, item in enumerate(sub):
                    if st.checkbox(item, key=f"cola_{idx}_f{fi}_sub_{j}"):
                        feitos += 1
                st.progress(feitos / len(sub),
                            text=f"{feitos} de {len(sub)} itens concluídos")

        autor = f" · {ui.esc(ref['autor'])}" if ref.get("autor") else ""
        ui.md(f'<div class="cm-fonte"><b>Fonte:</b> {ui.esc(ref["fonte"])}{autor}</div>')


def tela_atendimento():
    idx = st.session_state.passo_atual
    total = len(FLUXO_UNIVERSAL)
    passo = FLUXO_UNIVERSAL[idx]
    feitos = set(st.session_state.passos_feitos.keys())

    col_trilha, col_passo = st.columns([1, 3.2], gap="large")
    with col_trilha:
        ui.trilha(FLUXO_UNIVERSAL, idx, feitos)
        ui.md(f'<div class="cm-fonte" style="margin-top:18px">Paciente '
              f'<span class="cm-cit">{ui.esc(st.session_state.paciente)}</span><br>'
              f'{ui.esc(st.session_state.cirurgiao)} · {ui.esc(st.session_state.periodo)}</div>')

    with col_passo:
        ui.segmentos(total, idx, feitos)
        ui.md(f'<div class="cm-passo-n">Passo {idx+1:02d} de {total}</div>'
              f'<div class="cm-passo-t">{ui.esc(passo["titulo"])}</div>')
        ui.fala(passo["nivel1"], AVATAR)

        # Alerta de segurança clínica, se aplicável
        if passo.get("alerta"):
            ui.atencao(passo["alerta"])

        if passo["chave"] == "risco":
            tela_classificacao(passo["titulo"])
            st.write("")

        # COLA sob demanda — gerada a partir dos documentos internos (RAG local),
        # cada uma com selo de origem e citações conferíveis.
        mostrar_cola = st.toggle("Mostrar a cola: como fazer este passo", key=f"cola_{idx}")

        if mostrar_cola:
            with st.spinner("Consultando os documentos internos..."):
                fontes = buscar_todas_na_base(passo["chave"],
                                              contexto=st.session_state.anamnese.get("queixa", ""))
            if not fontes:
                ui.neutro("Isso não está no material de referência curado. "
                          "Consulte o supervisor presencial antes de prosseguir. "
                          "A CamIA não inventa condutas.")
            else:
                st.caption(f"{len(fontes)} fonte(s) validada(s) para este passo. "
                           "Cada uma mostra sua origem.")
                for fi, ref in enumerate(fontes):
                    render_cola(idx, fi, ref)

        # Pergunta livre à base (sempre ancorada; fora da base → recusa)
        with st.expander("Perguntar à base (responde só com os documentos internos)",
                         icon=":material/search:", expanded=False):
            with st.form(f"form_pergunta_{idx}", clear_on_submit=False, border=False):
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
                ui.md(f'<div class="cm-pergunta">Pergunta · <span class="cm-cit">{c["hora"]}</span></div>'
                      f'<div class="cm-q">{ui.esc(c["pergunta"])}</div>')
                if c["recusou"]:
                    ui.neutro(ui.esc(c["resposta"]))
                else:
                    if c["modo"] == "extrativo":
                        st.caption("LLM local desligado: mostrando os trechos literais mais próximos.")
                    st.markdown(c["resposta"])
                    ui.md('<div class="cm-fonte"><b>Fontes:</b> ' + "; ".join(
                        f'<span class="cm-cit">[{x["n"]}]</span> {ui.esc(x["citacao"])}'
                        for x in c["citacoes"]) + "</div>")

        # Registro da conduta executada neste passo
        conduta = st.text_area("Registro deste passo: o que você executou ou observou?",
                               value=st.session_state.passos_feitos.get(idx, {}).get("conduta", ""),
                               key=f"conduta_{idx}", height=110,
                               placeholder="Descreva com suas palavras o que foi feito...")

        nav1, nav2, nav3 = st.columns([1, 2, 1])
        if nav1.button("Voltar", icon=":material/arrow_back:", disabled=(idx == 0),
                       use_container_width=True):
            st.session_state.passo_atual = max(0, idx - 1)
            st.rerun()

        ultimo = idx + 1 >= total
        rotulo_avancar = "Confirmar e finalizar" if ultimo else "Confirmar e avançar"
        if nav2.button(rotulo_avancar, type="primary",
                       icon=":material/check:" if ultimo else ":material/arrow_forward:",
                       icon_position="right", use_container_width=True):
            st.session_state.passos_feitos[idx] = {
                "titulo": passo["titulo"],
                "conduta": conduta.strip(),
                "cola": bool(mostrar_cola),
            }
            if not ultimo:
                st.session_state.passo_atual = idx + 1
            else:
                st.session_state.etapa = "relatorio"
            st.rerun()

        if nav3.button("Pular", icon=":material/skip_next:", icon_position="right",
                       disabled=ultimo, use_container_width=True):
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


def _hora(iso: str) -> str:
    try:
        return dt.datetime.fromisoformat(iso).strftime("%d/%m %H:%M")
    except Exception:
        return iso or "—"


def tela_relatorio():
    dados = montar_dados_relatorio()

    st.markdown("## Relatório do atendimento")
    st.caption("Resumo do caso, condutas e aprendizado. Disponível na tela e em PDF.")
    ui.ficha([("Cirurgião (aluno)", dados["cirurgiao"], False),
              ("Período", dados["periodo"], False),
              ("Paciente", dados["paciente"], True),
              ("Início", _hora(dados["iniciado_em"]), True),
              ("Encerramento", _hora(dados["encerrado_em"]), True)])

    # ---- Documentação clínica redigida com apoio da IA ----
    ui.secao("01", "Documentação clínica do caso")
    if ai_text.ia_disponivel():
        st.caption("A CamIA reescreve suas anotações em uma documentação profissional. "
                   "Os fatos são preservados; apenas a forma é aprimorada.")
    else:
        st.caption("LLM local indisponível: será gerado um resumo simples a partir das anotações.")

    dados_tmp = dict(dados)
    dados_tmp["aprendizado"] = st.session_state.get("aprendizado", "")

    if st.button("Redigir documentação com a CamIA", icon=":material/edit_note:"):
        with st.spinner("Redigindo a documentação do caso..."):
            st.session_state["_doc_clinica"] = ai_text.redigir_resumo_caso(dados_tmp)

    if st.session_state.get("_doc_clinica"):
        ui.md('<div class="cm-doc">' + st.session_state["_doc_clinica"].replace("\n", "<br>") + "</div>")
        st.caption("Texto redigido com apoio da IA a partir das anotações do aluno. "
                   "Revise antes de validar.")

    ui.secao("02", "Classificação de urgência")
    cu = dados.get("classificacao_urgencia")
    if cu:
        n = classificacao.nivel(cu["codigo"]) or cu
        ui.faixa_classificacao(n, rodape=f"Registrada às {cu['hora']} · {cu['passo']} · Fonte: {cu['fonte']}")
    else:
        ui.md('<div class="cm-tri-vazio">Urgência não classificada neste atendimento.</div>')

    ui.secao("03", "Anamnese")
    a = dados["anamnese"]
    ui.lista_def([
        ("Queixa principal", a["queixa"]), ("Histórico", a["historico"]),
        ("Sinais e sintomas", a["sinais"]), ("Alergias", a["alergias"]),
        ("Medicações", a["medicacoes"]), ("Comorbidades / hábitos", a["comorbidades"]),
        ("Outros", a["outros"]),
    ])

    n_feitos = len(dados["passos_feitos"])
    ui.secao("04", "Passos executados", f"{n_feitos} de {len(FLUXO_UNIVERSAL)}")
    if dados["passos_feitos"]:
        linhas = []
        for i in sorted(dados["passos_feitos"].keys()):
            p = dados["passos_feitos"][i]
            tag = '<span class="tag">consultou a cola</span>' if p.get("cola") else ""
            cond = ui.esc(p["conduta"]) if p["conduta"] else '<span class="cm-vazio">sem registro de conduta</span>'
            linhas.append(f'<div class="cm-linha-passo"><span class="n">{i+1:02d}</span><div>'
                          f'<span class="t">{ui.esc(p["titulo"])}</span>{tag}'
                          f'<div class="c">{cond}</div></div></div>')
        ui.md("".join(linhas))
    else:
        ui.md('<div class="cm-vazio">Nenhum passo registrado.</div>')

    ui.secao("05", "Notas rápidas do atendimento")
    if dados["notas"]:
        ui.md("".join(f'<div class="cm-linha-passo"><span class="n">{ui.esc(n["hora"])}</span>'
                      f'<div class="c" style="margin:0">{ui.esc(n["texto"])}</div></div>'
                      for n in dados["notas"]))
    else:
        ui.md('<div class="cm-vazio">Nenhuma nota registrada.</div>')

    if dados.get("consultas_base"):
        ui.secao("06", "Consultas à base durante o atendimento")
        linhas = []
        for c in dados["consultas_base"]:
            fontes_txt = "; ".join(x["citacao"] for x in c["citacoes"]) or "sem evidência (recusou)"
            linhas.append(f'<div class="cm-linha-passo"><span class="n">{c["hora"]}</span><div>'
                          f'<span class="t">{ui.esc(c["pergunta"])}</span>'
                          f'<div class="c">{ui.esc(c["passo"])} · {ui.esc(fontes_txt)}</div></div></div>')
        ui.md("".join(linhas))

    ui.secao("07" if dados.get("consultas_base") else "06", "O que levo deste caso")
    aprendizado = st.text_area(
        "Síntese do aluno sobre o caso",
        placeholder="Ex.: aprendi a conduzir a anamnese antes da anestesia e a "
                    "reconhecer sinais de risco sistêmico...",
        height=140, key="aprendizado",
    )

    st.write("")
    cga, cgb, _ = st.columns([1.2, 1, 1.4])

    if cga.button("Gerar PDF do relatório", type="primary", icon=":material/picture_as_pdf:",
                  use_container_width=True):
        dados["aprendizado"] = aprendizado.strip()
        dados["doc_clinica"] = st.session_state.get("_doc_clinica", "")
        nome_pdf = f"relatorio_{dados['paciente']}_{dt.datetime.now():%Y%m%d_%H%M}.pdf"
        caminho = SESSOES_DIR / nome_pdf
        gerar_pdf(dados, str(caminho), avatar_path=AVATAR if os.path.exists(AVATAR) else None)
        # Persistência auditável (ciência aberta / LGPD)
        with open(SESSOES_DIR / nome_pdf.replace(".pdf", ".json"), "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=2)
        with open(caminho, "rb") as f:
            cga.download_button("Baixar PDF", f.read(), icon=":material/download:",
                                file_name=nome_pdf, mime="application/pdf",
                                use_container_width=True)
        st.success("Relatório gerado e sessão registrada (JSON auditável).")

    if cgb.button("Novo atendimento", icon=":material/restart_alt:", use_container_width=True):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()


# --------------------------------------------------------------------------
# TELA — Base de conhecimento (fontes + área de contribuição do aluno)
# --------------------------------------------------------------------------
def tela_base():
    st.markdown("## Base de conhecimento da professora")
    st.caption("A CamIA responde exclusivamente com este material. Item ausente: ela avisa "
               "que não está na base e recomenda o supervisor. Nunca inventa.")

    llm_ok, n_trechos = estado_motor()
    ui.secao("01", "Motor local")
    ui.lista_def([
        ("LLM", f"{config.LLM_MODEL} · {'disponível' if llm_ok else 'não encontrado'}"),
        ("Embeddings", config.EMBED_MODEL),
        ("Índice", f"{n_trechos} trechos" if n_trechos else "não indexado"),
        ("Limiar de evidência", str(config.MIN_SIM)),
        ("PDFs", str(config.DOCS_DIR)),
        ("CSVs de casos", str(config.CASOS_DIR)),
    ])
    if not llm_ok:
        st.info(f"LLM local não encontrado. No terminal: `ollama pull {config.LLM_MODEL}` "
                "e deixe o Ollama aberto. Sem ele, a CamIA mostra só os trechos literais.")
    st.write("")
    if st.button("(Re)indexar documentos e casos", icon=":material/sync:"):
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

    ui.secao("02", "Fontes ativas (validadas)")
    fontes = connector.listar_fontes()
    if fontes:
        ui.md("".join(f'<div class="cm-linha-passo" style="grid-template-columns:110px 1fr">'
                      f'<span class="n">{ui.esc(f["tipo"])}</span><div><span class="t">'
                      f'{ui.esc(f["fonte"])}</span><div class="c">autor: {ui.esc(f["autor"])}</div>'
                      f'</div></div>' for f in fontes))
    else:
        st.info("Nenhuma fonte carregada.")

    ui.secao("03", "Área de contribuição do aluno")
    st.caption("Papers e anotações entram aqui. Só passam para a base ativa após validação, "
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
        ui.secao("04", "Pendentes de validação", f"{len(contribs)}")
        for i, c in enumerate(contribs):
            with st.container(border=True):
                ui.md(f'<span class="cm-cit">{ui.esc(c["tipo"])}</span> · <b>{ui.esc(c["chave"])}</b>'
                      f' <span class="cm-fonte">· autor: {ui.esc(c["autor"])}</span>')
                st.markdown(f"> {c['detalhe']}")
                st.caption(f"Fonte: {c['fonte']}")
                vc1, vc2 = st.columns([3, 1], vertical_alignment="bottom")
                validador = vc1.text_input("Validado por", key=f"val_{i}",
                                           placeholder="Nome da professora/supervisor")
                if vc2.button("Validar", key=f"btn_val_{i}", icon=":material/verified:",
                              use_container_width=True):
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

if st.session_state.get("_ver_base"):
    tela_base()
elif st.session_state.etapa == "abertura":
    tela_abertura()
elif st.session_state.etapa == "atendimento":
    tela_atendimento()
elif st.session_state.etapa == "relatorio":
    tela_relatorio()
