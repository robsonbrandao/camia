"""
Aba "Base de casos": pasta de entrada, cor do professor, carência, retreino e versões.
Tudo fica no Mac (dados_triagem/, fora do git). Lógica em base_casos.py.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

import base_casos as bc
import triagem
import ui

AVATAR = str(Path(__file__).resolve().parents[1] / "assets" / "camia_avatar.png")
st.set_page_config(page_title="CamIA · Base de casos", page_icon=AVATAR, layout="wide")
ui.aplicar_estilo()

ROT = triagem.ROTULO
CORES = triagem.CORES
con = bc.conectar()


def pct(x):
    return "—" if x is None else f"{x:.0%}"


def metr(m: dict) -> str:
    if not m or not m.get("n_teste"):
        return "sem casos de teste ainda"
    return f"acerto {pct(m.get('acuracia'))} · subtriagem {pct(m.get('subtriagem'))} em {m['n_teste']} casos de teste"


st.title("Base de casos")
st.caption(f"Banco local: `{bc.DB}` · carência: **{bc.CARENCIA_DIAS} dias** entre o atendimento e o treino "
           f"(muda com a variável CAMIA_CARENCIA_DIAS) · {int(bc.FRACAO_TESTE * 100)}% dos casos novos vão "
           "para o conjunto de teste, que nunca treina.")

r = bc.resumo(con)
cols = st.columns(6)
for c, (rot, k) in zip(cols, [("No modelo ativo", "treinado"), ("Prontos p/ treino", "elegivel"),
                              ("Em carência", "carencia"), ("Sem cor do professor", "sem_rotulo"),
                              ("Teste", "teste"), ("Possível repetição", "suspeito")]):
    c.metric(rot, r[k])
st.caption(f"Modelo ativo: versão {r['versao_ativa'] or '—'} · total de casos: {r['total']} · "
           f"descartados: {r['descartado']}")

# ------------------------------------------------------------ pasta de entrada
ui.secao("01", "Pasta de entrada", "PDFs de anamnese ainda não usados")
bc.ENTRADA.mkdir(parents=True, exist_ok=True)
pdfs = [p for p in bc.ENTRADA.iterdir() if p.suffix.lower() == ".pdf"]
st.write(f"Solte os PDFs em `{bc.ENTRADA}`. Há **{len(pdfs)}** PDF(s) esperando.")
if st.button("Ler pasta de entrada", icon=":material/inbox:", disabled=not pdfs):
    res = bc.ler_entrada(con)
    st.success(f"Novos: {len(res.novos)} · já estavam na base: {len(res.repetidos)} · "
               f"possível repetição: {len(res.suspeitos)} · com problema: {len(res.problemas)}")
    for x in res.repetidos:
        st.caption(f"Repetido (não entrou de novo): {x}")
    for x in res.problemas:
        st.warning(x)

lista = bc.listar(con)

# ------------------------------------------------------------ cor do professor
ui.secao("02", "Cor do professor", "Só esta cor serve para treinar")
pend = [d for d in lista if d["status"] == "sem_rotulo"]
if not pend:
    st.caption("Nenhum caso aguardando a cor do professor.")
else:
    prof = st.checkbox("Sou professor(a)/supervisor(a) e vou dar a cor destes casos", key="sou_prof")
    st.caption("A sugestão da CamIA não aparece aqui de propósito, para não influenciar a decisão.")
    for d in pend[:30]:
        with st.expander(f"{d['codigo']} · {(d['queixa'] or '')[:90]}"):
            st.text(triagem.texto_entrada(d["queixa"] or "", d["detalhes"] or "", d["idade"], d["faixa"] or "",
                                          d["sexo"] or "", [k for k, v in d["itens"].items() if v]))
            if d["cor"]:
                st.caption(f"Cor dada na tela por {bc.PAPEIS.get(d['rotulo_papel'], '?')}: {ROT[d['cor']]}")
            cor = st.radio("Cor", CORES, format_func=ROT.get, horizontal=True, index=None,
                           key=f"cor_{d['codigo']}", disabled=not prof)
            a, b = st.columns([1, 1])
            if a.button("Gravar cor do professor", key=f"g_{d['codigo']}", disabled=not (prof and cor),
                        type="primary"):
                bc.rotular(d["codigo"], cor, "professor", con=con)
                st.rerun()
            if b.button("Descartar (não serve para treino)", key=f"d_{d['codigo']}", disabled=not prof):
                bc.mudar_situacao(d["codigo"], "descartado", "descartado pelo professor", con=con)
                st.rerun()
    if len(pend) > 30:
        st.caption(f"Mostrando 30 de {len(pend)}. Grave estes para ver os próximos.")

sus = [d for d in lista if d["status"] == "suspeito"]
if sus:
    ui.secao("", "Possíveis repetições", "Mesmo texto ou mesma queixa/idade/sexo de outro caso")
    for d in sus:
        c1, c2, c3 = st.columns([4, 1, 1])
        c1.write(f"**{d['codigo']}** ({d['nota']}): {(d['queixa'] or '')[:120]}")
        if c2.button("Não é repetição", key=f"l_{d['codigo']}"):
            bc.mudar_situacao(d["codigo"], "ok", "conferido: não é repetição", con=con)
            st.rerun()
        if c3.button("Descartar", key=f"ds_{d['codigo']}"):
            bc.mudar_situacao(d["codigo"], "descartado", "repetição", con=con)
            st.rerun()

# ------------------------------------------------------------ retreino
ui.secao("03", "Retreinar", "Usa só casos com cor do professor e carência cumprida")
p = bc.plano_retreino(con)
ag = p["aguardando"]
st.write(f"O modelo ativo (versão {p['versao_ativa'] or '—'}) usa **{len(p['base'])}** casos. "
         f"Prontos para entrar: **{len(p['novos'])}**. Ficam de fora por enquanto: {ag['carencia']} em "
         f"carência, {ag['sem_rotulo']} sem cor do professor, {ag['suspeito']} possíveis repetições.")
if st.button("Retreinar agora", type="primary", icon=":material/model_training:", disabled=not p["novos"]):
    with st.spinner("Criando a nova versão e medindo no conjunto de teste..."):
        res = bc.retreinar(con)
    st.success(f"Versão {res['criada']} criada e ativada. A tela de triagem já passa a usá-la.")
    st.write(f"Antes: {metr(res['antes'])}  \nDepois: {metr(res['depois'])}")
    if res["depois"].get("n_teste", 0) < 10:
        st.caption("Menos de 10 casos de teste: o número ainda varia muito.")

# ------------------------------------------------------------ versões
ui.secao("04", "Versões do modelo", "Dá para voltar atrás")
vs = bc.versoes(con)
if vs:
    st.dataframe(pd.DataFrame([{
        "Versão": v["versao"], "Ativa": "sim" if v["ativa"] else "", "Criada em": v["criada_em"].replace("T", " "),
        "Casos": v["n_casos"], "Descrição": v["descricao"],
        "Teste": metr(v["metricas"].get("teste_depois", {})) if v["metricas"].get("teste_depois") else ""}
        for v in vs]), hide_index=True, use_container_width=True)
    c1, c2 = st.columns([1, 3])
    alvo = c1.selectbox("Usar a versão", [v["versao"] for v in vs], index=len(vs) - 1)
    if c2.button("Ativar esta versão", disabled=alvo == r["versao_ativa"]):
        bc.ativar_versao(alvo, con)
        st.rerun()
else:
    st.caption("Nenhuma versão ainda. Coloque a planilha dos casos em dados_triagem/ ou retreine.")

# ------------------------------------------------------------ todos os casos
ui.secao("05", "Todos os casos", "")
if lista:
    st.dataframe(pd.DataFrame([{
        "Caso": d["codigo"], "Estado": d["status_desc"], "Cor": ROT.get(d["cor"], "") if d["cor"] else "",
        "Quem deu a cor": bc.PAPEIS.get(d["rotulo_papel"] or "", ""), "Origem": d["origem"],
        "Atendimento": d["data_atendimento"] or "", "1ª versão que usou": d["primeira_versao"] or "",
        "Queixa": (d["queixa"] or "")[:100]} for d in lista]), hide_index=True, use_container_width=True)
