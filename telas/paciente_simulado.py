"""
Página "Paciente simulado": treino de anamnese com pacientes FICTÍCIOS.

  1. O aluno escolhe (ou sorteia) um paciente. Só vê idade, sexo e a frase
     de abertura; a cor fica escondida.
  2. Faz perguntas por texto ou voz. O paciente responde SÓ com o que está
     escrito no caso (paciente_simulado.py).
  3. Escolhe a cor. A CamIA compara com o gabarito do caso e mostra o que
     faltou perguntar, os sinais que mudariam a cor e a sugestão que ela
     mesma daria com o que o aluno levantou.

Nada desta página é gravado na base de casos. Casos e gabaritos são
proposta da equipe CamIA, a validar pela professora.
"""

from __future__ import annotations

import random
import tempfile
from pathlib import Path

import streamlit as st

import base_casos
import campos_rapidos as cr
import classificacao
import confianca
import contrafactual
import fala
import llm_local
import paciente_simulado as ps
import triagem
import ui
import voice

BASE_DIR = Path(__file__).resolve().parents[1]
AVATAR = str(BASE_DIR / "assets" / "camia_avatar.png")
P = "ps_"          # prefixo das chaves desta página

ui.aplicar_estilo()
ui.titulo_pagina("pessoas", "Paciente simulado",
                 "Treino de anamnese: converse com um paciente fictício, escolha a cor e veja o que faltou perguntar")


@st.cache_resource(show_spinner="Carregando os casos de referência...")
def obter_triador():
    casos, _ = triagem.carregar_casos()
    return triagem.Triador(casos, usar_llm=False)


@st.cache_data(ttl=30, show_spinner=False)
def llm_ok() -> bool:
    return llm_local.disponivel()


@st.cache_data(ttl=30, show_spinner=False)
def voz_faltando() -> list[dict]:
    return voice.faltando()


def nome_professora() -> str:
    try:
        return base_casos.ajuste(base_casos.conectar(), "nome_professora", "") or ""
    except Exception:
        return ""


def chip(cor: str) -> str:
    return ui.chip_classificacao({**classificacao.nivel_por_cor(cor), "rotulo": triagem.ROTULO[cor]}, cheio=True)


for k, v in {"caso": None, "conversa": [], "revelados": [], "n_perguntas": 0, "correcao": None,
             "cor_aluno": None}.items():
    st.session_state.setdefault(P + k, v)
g = st.session_state


def comecar(cid: str):
    g[P + "caso"] = cid
    caso = ps.caso_por_id(cid)
    g[P + "conversa"] = [{"quem": "paciente", "texto": caso["abertura"]}]
    g[P + "revelados"] = []
    g[P + "n_perguntas"] = 0
    g[P + "correcao"] = None
    g[P + "cor_aluno"] = None


def sortear():
    atual = g[P + "caso"]
    opcoes = [c["id"] for c in ps.casos() if c["id"] != atual] or [c["id"] for c in ps.casos()]
    comecar(random.choice(opcoes))


def perguntar(pergunta: str):
    pergunta = (pergunta or "").strip()
    caso = ps.caso_por_id(g[P + "caso"])
    if not pergunta or caso is None or g[P + "correcao"]:
        return
    r = ps.responder(pergunta, caso, usar_llm=llm_ok())
    g[P + "conversa"] = g[P + "conversa"] + [{"quem": "aluno", "texto": pergunta},
                                             {"quem": "paciente", "texto": r.texto}]
    g[P + "revelados"] = list(dict.fromkeys(g[P + "revelados"] + r.revelados))
    g[P + "n_perguntas"] += 1


def enviar_texto():
    perguntar(g.get(P + "entrada", ""))
    g[P + "entrada"] = ""


def enviar_voz(audio):
    voz_faltando.clear()
    if voice.faltando():
        g["_ps_erro_voz"] = "A voz não está instalada neste computador. Digite a pergunta."
        return
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(audio.getvalue())
    try:
        perguntar(voice.transcrever(tmp.name, idioma="pt"))
    except Exception as e:      # Whisper ausente, áudio inválido, ffmpeg...
        g["_ps_erro_voz"] = f"Não consegui transcrever este áudio: {e}"


def corrigir():
    caso = ps.caso_por_id(g[P + "caso"])
    cor = g.get(P + "cor_escolha")
    if not cor:
        g["_ps_erro"] = "Escolha uma cor antes de corrigir."
        return
    g[P + "cor_aluno"] = cor
    g[P + "correcao"] = ps.corrigir(caso, g[P + "revelados"], cor, g[P + "n_perguntas"], obter_triador())


ui.neutro("Pacientes <b>fictícios</b>, escritos para o treino (nunca os casos reais). O paciente só responde o "
          "que está escrito no caso. Os casos e as cores do gabarito são " + ui.esc(ps.selo(nome_professora()))
          + ". Nada deste treino é gravado na base de casos.", rotulo="Treino")

# ------------------------------------------------------------- escolher paciente
casos = ps.casos()
rot = {c["id"]: f"{c['titulo']} · {c['idade']} anos · {'mulher' if c['sexo'] == 'F' else 'homem'}" for c in casos}
c1, c2, c3 = st.columns([2.2, 1, 1])
escolha = c1.selectbox("Paciente", list(rot), format_func=rot.get, key=P + "escolha_caso",
                       label_visibility="collapsed")
c2.button("Começar com este", icon=":material/play_arrow:", on_click=comecar, args=(escolha,),
          use_container_width=True, type="primary" if not g[P + "caso"] else "secondary")
c3.button("Sortear paciente", icon=":material/shuffle:", on_click=sortear, use_container_width=True)

caso = ps.caso_por_id(g[P + "caso"]) if g[P + "caso"] else None
if caso is None:
    ui.mini_aviso("pessoas", "Escolha um paciente e clique em <b>Começar</b>. Você vê só a idade, o sexo e o que "
                  "ele diz ao chegar; o resto, você descobre perguntando.")
    st.stop()

# ------------------------------------------------------------- conversa
esq, dir_ = st.columns([1.25, 1], gap="medium")
with esq, st.container(key="card_conversa"):
    ui.titulo_cartao("mic", "Conversa com o paciente",
                     f"{caso['titulo']} · {caso['idade']} anos · {'mulher' if caso['sexo'] == 'F' else 'homem'}", "01")
    with st.container(height=420, border=False):
        for m in g[P + "conversa"]:
            if m["quem"] == "aluno":
                with st.chat_message("user", avatar=":material/school:"):
                    st.write(m["texto"])
            else:
                with st.chat_message("assistant", avatar=":material/person:"):
                    st.write(m["texto"])
    ultima = next((m for m in reversed(g[P + "conversa"]) if m["quem"] == "paciente"), None)
    if ultima:
        # Voz do paciente: feminina ou masculina conforme o caso (e mais aguda para criança)
        fala.botao(ultima["texto"], papel="paciente", sexo=caso["sexo"], idade=caso["idade"],
                   rotulo="Ouvir o paciente", ajuda="Ouvir a última fala do paciente")
    fechado = bool(g[P + "correcao"])
    st.text_input("Sua pergunta ao paciente", key=P + "entrada", on_change=enviar_texto, disabled=fechado,
                  placeholder="Ex.: Desde quando está doendo? Teve febre? Toma algum remédio todo dia?")
    v1, v2 = st.columns([1.4, 1])
    with v1:
        if voz_faltando():
            st.caption("Voz indisponível neste computador: digite a pergunta e aperte Enter.")
        elif hasattr(st, "audio_input") and not fechado:
            audio = st.audio_input("Perguntar por voz", key=P + f"audio_{g[P + 'n_perguntas']}",
                                   label_visibility="collapsed")
            if audio is not None:
                st.button("Enviar a pergunta falada", icon=":material/graphic_eq:", on_click=enviar_voz,
                          args=(audio,), use_container_width=True)
    with v2:
        st.button("Enviar", icon=":material/send:", on_click=enviar_texto, disabled=fechado,
                  use_container_width=True)
    if g.get("_ps_erro_voz"):
        st.warning(g.pop("_ps_erro_voz"))
    with st.expander("Dicas de perguntas"):
        st.caption("Uma pergunta pode tocar mais de um assunto. O paciente só conta o que perguntam.")
        st.markdown("\n".join(f"- {v['rotulo']}" for v in ps.TOPICOS.values()))

with dir_, st.container(key="card_levantado"):
    ui.titulo_cartao("arquivo", "Anamnese que você levantou", f"{g[P + 'n_perguntas']} perguntas até agora", "02")
    st.write(ps.relato(caso, g[P + "revelados"]))
    cp = ps.campos(caso, g[P + "revelados"])
    if not cp.vazio():
        st.caption("Perguntas rápidas respondidas: " + "; ".join(cr.linhas(cp)) + ".")

with dir_, st.container(key="card_cor_aluno"):
    ui.titulo_cartao("decisao", "Sua classificação", "Escolha a cor quando terminar a anamnese", "03")
    st.segmented_control("Cor", [n["cor"] for n in classificacao.NIVEIS], key=P + "cor_escolha",
                         format_func=lambda c: triagem.ROTULO[c], label_visibility="collapsed",
                         disabled=bool(g[P + "correcao"]))
    st.button("Terminei: corrigir", type="primary", icon=":material/check:", on_click=corrigir,
              disabled=bool(g[P + "correcao"]), use_container_width=True)
    if g.get("_ps_erro"):
        st.error(g.pop("_ps_erro"))

# ------------------------------------------------------------- correção
c: ps.Correcao | None = g[P + "correcao"]
if c:
    a, b = st.columns([1.25, 1], gap="medium")
    with a, st.container(key="card_correcao"):
        ui.titulo_cartao("medidor", "Correção", f"Gabarito: {ps.selo(nome_professora())}", "04")
        ui.md(f'<p>Sua cor: {chip(c.cor_aluno)} &nbsp; Gabarito: {chip(c.cor_gabarito)}</p>')
        if c.resultado == "subtriagem":
            ui.atencao(ui.esc(c.mensagem()), rotulo="Subtriagem")
        elif c.resultado == "sobretriagem":
            ui.mini_aviso("pulso", ui.esc(c.mensagem()))
        else:
            st.success(c.mensagem())
        ui.md(f'<p><b>Por que o gabarito é {ui.esc(triagem.ROTULO[c.cor_gabarito])}.</b> '
              f'{ui.esc(caso["por_que_gabarito"])}</p>')
        total_ess = len(c.essenciais_feitas) + len(c.faltou_essencial)
        ui.md(f"<p><b>Perguntas essenciais:</b> você fez {len(c.essenciais_feitas)} de {total_ess}, "
              f"em {c.n_perguntas} perguntas.</p>")
        if c.faltou_essencial:
            ui.md("<b>Faltou perguntar (essencial para a cor):</b><ul>"
                  + "".join(f"<li><b>{ui.esc(f['rotulo'])}</b>: {ui.esc(f['por_que'])}</li>" for f in c.faltou_essencial)
                  + "</ul>")
        else:
            st.caption("Você perguntou tudo o que era essencial para a cor deste caso.")
        if c.faltou_recomendado:
            ui.md("<b>Também era bom perguntar:</b> " + ui.esc(", ".join(f["rotulo"] for f in c.faltou_recomendado))
                  + ".")
    with b, st.container(key="card_correcao_camia"):
        ui.titulo_cartao("lupa", "O que a CamIA vê no que você levantou", "Sinais fixos e o que mudaria a cor")
        s = c.sugestao_com_o_que_levantou
        if s is not None:
            texto_lev = c.relato_levantado + ("\n" + cr.frase(c.campos_levantados) if cr.frase(c.campos_levantados) else "")
            ui.caixa_contrafactual(contrafactual.calcular(s, texto_lev, c.campos_levantados), classificacao.NIVEIS,
                                   cr.selo(nome_professora()))
            with st.expander("Ver a sugestão da CamIA com o que você levantou"):
                ui.md(f"<p>Sugestão: {chip(s.cor)} · confiança {ui.esc(s.confianca)}</p>")
                ui.caixa_confianca(s.confianca_detalhe, confianca.selo(nome_professora()))
                st.caption("A sugestão da CamIA também pode errar. Por isso, com confiança baixa, a regra é chamar "
                           "o professor.")
        resumo = ps.texto_resumo(caso, g[P + "conversa"], c)
        st.download_button("Baixar o resumo do treino", resumo.encode("utf-8"), icon=":material/description:",
                           file_name=f"treino_{caso['id']}.txt", mime="text/plain", use_container_width=True)
        st.button("Treinar outro paciente", icon=":material/shuffle:", on_click=sortear, type="primary",
                  use_container_width=True)

ui.rodape("Treino com pacientes fictícios. O paciente só revela o que está escrito no caso; o LLM local, se ligado, "
          "só ajuda a entender a pergunta e nunca inventa a resposta.")
