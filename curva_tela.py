"""
Desenho da curva de aprendizado (Administração › Painel e Painel do gestor).
A conta fica em curva_aprendizado.py.
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

import curva_aprendizado as ca
import ui

SERIES = [("acuracia", "Acerto (mesma cor da professora)", "#0B6F81", []),
          ("subtriagem", "Subtriagem (cor menos grave: o erro perigoso)", "#13262C", [5, 4])]


def grafico(ps: list[dict], altura: int = 300):
    df = pd.DataFrame(ps)
    df["Versão"] = [f"v{p['versao']} · {p['n_casos']} casos" for p in ps]
    longo = df.melt(id_vars=["Versão", "descricao"], value_vars=[s[0] for s in SERIES],
                    var_name="m", value_name="valor").dropna()
    nomes = {s[0]: s[1] for s in SERIES}
    longo["Medida"] = longo["m"].map(nomes)
    dom = [s[1] for s in SERIES]
    base = alt.Chart(longo).encode(
        x=alt.X("Versão:O", sort=list(df["Versão"]), title="Versão da base de casos",
                axis=alt.Axis(labelAngle=0)),
        y=alt.Y("valor:Q", title=None, scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
        color=alt.Color("Medida:N", scale=alt.Scale(domain=dom, range=[s[2] for s in SERIES]),
                        legend=alt.Legend(orient="bottom", title=None, labelLimit=400, symbolType="stroke",
                                                symbolStrokeWidth=3)),
        strokeDash=alt.StrokeDash("Medida:N", scale=alt.Scale(domain=dom, range=[s[3] for s in SERIES]),
                                  legend=None),
        tooltip=["Versão", alt.Tooltip("descricao:N", title="O que mudou"), "Medida",
                 alt.Tooltip("valor:Q", format=".0%")])
    linhas = base.mark_line(strokeWidth=2.5) + base.mark_point(size=90, filled=True)
    rot = base.mark_text(dy=-12, fontSize=12, color="#13262C").encode(text=alt.Text("valor:Q", format=".0%"))
    st.altair_chart((linhas + rot).properties(height=altura), use_container_width=True)


def mostrar(con, chave: str, botao: bool = True):
    """Cartão completo: escolha da medida, gráfico, frase-resumo e o exemplo
    fictício (só com a chave ligada, sempre com selo)."""
    if botao:
        try:
            with st.spinner("Medindo as versões que faltam..."):
                ca.atualizar(con)
        except Exception as ex:  # a curva nunca derruba a página
            st.caption(f"Não consegui medir agora ({ex}).")
    c1, c2 = st.columns([2, 1])
    demo = c2.toggle("Exemplo fictício", key=f"{chave}_demo",
                     help="Para apresentar a ideia enquanto só existe a versão 1. Os números do exemplo "
                          "NÃO são medições (só a versão 1 é real).")
    if demo:
        ex = ca.exemplo()
        ui.neutro("Curva <b>fictícia</b>, para mostrar como o gráfico fica depois de alguns retreinos. "
                  "Só a versão 1 (50 casos) é medição real.", rotulo="Exemplo")
        grafico(ex["pontos"])
        st.caption(ca.resumo_texto(ex["pontos"]) + " (exemplo)")
        return
    medidas = ca.medidas_disponiveis(con)
    if len(medidas) > 1:
        medida = c1.radio("Medida", medidas, format_func=ca.MEDIDAS.get, horizontal=True, key=f"{chave}_medida",
                          help="As duas usam só o relato e não usam o LLM, para medir todas as versões do mesmo jeito.")
    else:
        medida = medidas[0]
        c1.caption(f"Medida: **{ca.MEDIDAS[medida]}** · só o relato, sem LLM")
    ps = ca.pontos(con, medida)
    if not ps:
        st.info("Ainda não há versões medidas.")
        return
    grafico(ps)
    st.caption(ca.resumo_texto(ps))
    if medida == "loo":
        st.caption("Cada caso da versão é escondido e a CamIA tenta acertar a cor da professora aprendendo só "
                   "com os outros. Quando houver 5 ou mais casos com checkout que ainda não treinaram, aparece a "
                   "medida **Casos que nenhuma versão viu**, que testa todas as versões nos mesmos casos.")
    else:
        st.caption(f"Todas as versões testadas nos mesmos {ps[-1]['n_teste']} casos com cor da professora que "
                   "nenhuma versão usou para aprender.")
