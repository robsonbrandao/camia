"""
Página Painel do gestor: volume por cor e por destino, e espera real contra o
tempo máximo de cada cor. Lê os atendimentos registrados (página Atendimento)
ou, para apresentar, um exemplo fictício gerado na hora (nada é gravado).
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import atendimento as at
import classificacao
import painel_gestor as pg
import ui

ui.aplicar_estilo()
ui.titulo_pagina("medidor", "Painel do gestor", "Quantos pacientes por cor e por destino, e se a espera ficou "
                                                "dentro do tempo máximo de cada cor")

HEX = {n["cor"]: n["cor_hex"] for n in classificacao.NIVEIS}


def pct(x):
    return "—" if x is None else f"{x:.0%}"


def minutos(x):
    return "—" if x is None else f"{x:.0f} min"


reais = at.todos()
f1, f2, f3 = st.columns([1.6, 1, 1])
fonte = f1.radio(
    "Dados", ["Atendimentos registrados", "Exemplo fictício"], key="gestor_fonte", horizontal=True,
    index=0 if reais else 1,
    help="O exemplo fictício serve para apresentar o painel. É gerado na hora e nunca é gravado.")
periodo = f2.selectbox("Período", [7, 30, 0], format_func={7: "Últimos 7 dias", 30: "Últimos 30 dias",
                                                           0: "Tudo"}.get, key="gestor_periodo")
incluir_demo = f3.checkbox("Incluir modo demonstração", key="gestor_demo",
                           disabled=fonte != "Atendimentos registrados")

if fonte == "Exemplo fictício":
    regs = pg.exemplo_ficticio()
    ui.neutro("Dados <b>fictícios</b>, gerados para a apresentação. Para ver os reais, escolha "
              "<b>Atendimentos registrados</b>.", rotulo="Exemplo")
else:
    regs = pg.registros(at.todos(incluir_demo=incluir_demo))
regs = pg.filtrar_periodo(regs, periodo or None)
r = pg.resumo(regs)



def cartao_curva():
    import base_casos as bc
    import curva_tela
    with st.container(key="card_g_curva"):
        ui.titulo_cartao("medidor", "A CamIA aprendendo",
                         "Acerto da triagem a cada versão da base de casos (cada retreino usa o checkout da professora)")
        curva_tela.mostrar(bc.conectar(), "gestor_curva")


if not regs:
    st.info("Ainda não há atendimentos neste período. Eles aparecem aqui quando o clínico clica em "
            "**Abrir atendimento** na Triagem e salva o atendimento. Para ver o painel funcionando, escolha "
            "**Exemplo fictício** acima.")
    cartao_curva()
    st.stop()

k1, k2, k3, k4 = st.columns(4)
k1.metric("Atendimentos", r["total"])
k2.metric("Dentro do tempo da cor", pct(r["no_prazo"]),
          help="Entre os atendimentos com hora de chegada e de início.")
k3.metric("Espera mediana", minutos(r["mediana_espera"]))
k4.metric("Graves fora do tempo", r["graves_fora"],
          help="Vermelho e Laranja que esperaram mais que o tempo máximo da cor. O ideal é zero.")
if r["com_espera"] < r["total"]:
    st.caption(f"{r['total'] - r['com_espera']} atendimento(s) sem hora de chegada ficaram fora das contas de espera.")

esq, dir_ = st.columns(2, gap="medium")
dc = pd.DataFrame(r["por_cor"])
ordem = list(dc["rotulo"])
with esq, st.container(key="card_g_cor"):
    ui.titulo_cartao("medidor", "Pacientes por cor", "Cor dada na triagem")
    graf = alt.Chart(dc).mark_bar(cornerRadiusEnd=4, height=22).encode(
        y=alt.Y("rotulo:N", sort=ordem, title=None),
        x=alt.X("n:Q", title="Atendimentos", axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("cor:N", scale=alt.Scale(domain=list(HEX), range=list(HEX.values())), legend=None),
        tooltip=[alt.Tooltip("rotulo:N", title="Cor"), alt.Tooltip("n:Q", title="Atendimentos")])
    rot = alt.Chart(dc).mark_text(align="left", dx=6, color="#13262C").encode(
        y=alt.Y("rotulo:N", sort=ordem), x="n:Q", text="n:Q")
    st.altair_chart((graf + rot).properties(height=230), use_container_width=True)

with dir_, st.container(key="card_g_destino"):
    ui.titulo_cartao("rota", "Pacientes por destino", "Direcionamento da triagem")
    dd = pd.DataFrame(r["por_destino"])
    graf = alt.Chart(dd).mark_bar(cornerRadiusEnd=4, height=22, color="#0B6F81").encode(
        y=alt.Y("destino:N", sort=list(dd["destino"]), title=None, axis=alt.Axis(labelLimit=220)),
        x=alt.X("n:Q", title="Atendimentos", axis=alt.Axis(tickMinStep=1)),
        tooltip=[alt.Tooltip("destino:N", title="Destino"), alt.Tooltip("n:Q", title="Atendimentos")])
    rot = alt.Chart(dd).mark_text(align="left", dx=6, color="#13262C").encode(
        y=alt.Y("destino:N", sort=list(dd["destino"])), x="n:Q", text="n:Q")
    st.altair_chart((graf + rot).properties(height=230), use_container_width=True)

with st.container(key="card_g_espera"):
    ui.titulo_cartao("pulso", "Espera real contra o tempo máximo da cor",
                     "Barra: espera mediana. Traço escuro: tempo máximo da cor. Linha fina: 9 em cada 10 esperaram até ali")
    de = dc[dc["com_espera"] > 0].copy()
    if de.empty:
        st.caption("Sem atendimentos com hora de chegada neste período.")
    else:
        de["no_prazo_txt"] = de["no_prazo"].map(pct)
        tip = [alt.Tooltip("rotulo:N", title="Cor"), alt.Tooltip("com_espera:Q", title="Atendimentos"),
               alt.Tooltip("mediana:Q", title="Espera mediana (min)", format=".0f"),
               alt.Tooltip("p90:Q", title="9 em 10 até (min)", format=".0f"),
               alt.Tooltip("previsto:Q", title="Tempo máximo (min)"),
               alt.Tooltip("no_prazo_txt:N", title="Dentro do tempo")]
        y = alt.Y("rotulo:N", sort=ordem, title=None)
        barra = alt.Chart(de).mark_bar(cornerRadiusEnd=4, height=20).encode(
            y=y, x=alt.X("mediana:Q", title="Minutos"),
            color=alt.Color("cor:N", scale=alt.Scale(domain=list(HEX), range=list(HEX.values())), legend=None),
            tooltip=tip)
        p90 = alt.Chart(de).mark_rule(color="#66787D", strokeWidth=1.5).encode(y=y, x="mediana:Q", x2="p90:Q",
                                                                               tooltip=tip)
        limite = alt.Chart(de).mark_tick(color="#13262C", thickness=3, size=30).encode(y=y, x="previsto:Q",
                                                                                      tooltip=tip)
        st.altair_chart((barra + p90 + limite).properties(height=250), use_container_width=True)
    tab = pd.DataFrame([{"Cor": c["rotulo"], "Atendimentos": c["n"],
                         "Tempo máximo": "imediato" if c["previsto"] == 0 else minutos(c["previsto"]),
                         "Espera mediana": minutos(c["mediana"]), "9 em 10 até": minutos(c["p90"]),
                         "Dentro do tempo": pct(c["no_prazo"]), "Fora do tempo": c["fora_prazo"]}
                        for c in r["por_cor"]])
    st.dataframe(tab, hide_index=True, use_container_width=True)

if len(r["por_dia"]) > 1:
    with st.container(key="card_g_dia"):
        ui.titulo_cartao("arquivo", "Atendimentos por dia", "Pela data de chegada")
        dd = pd.DataFrame([{"Dia": d.strftime("%d/%m"), "Atendimentos": n} for d, n in r["por_dia"]])
        st.altair_chart(alt.Chart(dd).mark_bar(cornerRadiusEnd=4, color="#64C4D2", size=28).encode(
            x=alt.X("Dia:O", title=None, sort=list(dd["Dia"]), axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Atendimentos:Q", axis=alt.Axis(tickMinStep=1)),
            tooltip=["Dia", "Atendimentos"]).properties(height=200),
            use_container_width=True)

# ------------------------------------------------------------ IA x box (fila)
import fila  # noqa: E402

_conc = fila.concordancia(incluir_simulacao=fonte == "Exemplo fictício" or incluir_demo)
_recl = fila.reclassificacoes(incluir_simulacao=fonte == "Exemplo fictício" or incluir_demo)
if _conc["n"]:
    with st.container(key="card_g_fila"):
        ui.titulo_cartao("decisao", "Cor da IA x cor do box",
                         "Pacientes da Fila: quantos o atendente manteve, subiu ou desceu, e por quê")
        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Atendidos pela fila", _conc["n"])
        a2.metric("Box manteve a cor da IA", pct(_conc["taxa"]))
        a3.metric("Box subiu a cor", _conc["subiu"], help="A IA deu uma cor menos grave (subtriagem da IA).")
        a4.metric("Box desceu a cor", _conc["desceu"], help="A IA deu uma cor mais grave (sobretriagem da IA).")
        _aj = fila.pedidos_de_ajuda(incluir_simulacao=fonte == "Exemplo fictício" or incluir_demo)
        if _aj["total"]:
            st.caption(f"Pedidos de ajuda à professora: **{_aj['total']}**, dos quais **{_aj['pela_ia']}** "
                       "vieram do aviso de confiança baixa da CamIA.")
        if _recl:
            st.dataframe(pd.DataFrame([{"Quando": r["quando"].replace("T", " ")[:16], "Senha": r["senha"],
                                        "Box": r["box"], "IA disse": (r["de"] or "").capitalize(),
                                        "Box mudou para": (r["para"] or "").capitalize(), "Motivo": r["motivo"]}
                                       for r in _recl[:50]]), hide_index=True, use_container_width=True)
        st.caption("Esses motivos mostram onde a IA erra. Para virar treino, a professora confirma a cor do caso "
                   "na Administração (aba Cor do professor).")

cartao_curva()

ui.rodape("Tempos máximos: " + classificacao.CITACAO_CURTA_TEMPOS + ". Espera = início do atendimento menos a "
          "chegada (página Atendimento). Sem nome nem documento de paciente: só cor, destino e horários.")
