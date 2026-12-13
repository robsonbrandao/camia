"""
Administração da CamIA: tudo do treino em botões, sem Terminal.

Protegida por senha (criada no primeiro acesso, guardada só como hash no
banco local; ou fixa pela variável CAMIA_ADMIN_SENHA). Lógica em base_casos.py.
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st

import base_casos as bc
import config
import consolidacao as cons
import pastas
import triagem
import ui

ui.aplicar_estilo()

ROT = triagem.ROTULO
CORES = triagem.CORES
con = bc.conectar()

ui.titulo_pagina("engrenagem", "Administração", "Checkout da professora, treino, versões, avaliação, pastas e zerar")

# ------------------------------------------------------------------ senha
if not st.session_state.get("admin_ok"):
    if not bc.senha_definida(con):
        st.info("Primeiro acesso: crie a senha da Administração. Passe-a só para quem vai cuidar do treino "
                "(professor/supervisor). Ela fica guardada neste Mac, cifrada.")
        with st.form("criar_senha"):
            s1 = st.text_input("Nova senha", type="password")
            s2 = st.text_input("Repita a senha", type="password")
            if st.form_submit_button("Criar senha", type="primary"):
                if len(s1) < 6:
                    st.error("Use pelo menos 6 caracteres.")
                elif s1 != s2:
                    st.error("As senhas não são iguais.")
                else:
                    bc.definir_senha(con, s1)
                    st.session_state.admin_ok = True
                    st.rerun()
    else:
        with st.form("entrar"):
            s = st.text_input("Senha da Administração", type="password")
            if st.form_submit_button("Entrar", type="primary"):
                if bc.conferir_senha(con, s):
                    st.session_state.admin_ok = True
                    st.rerun()
                st.error("Senha incorreta.")
    st.stop()

if st.sidebar.button("Sair da Administração"):
    st.session_state.admin_ok = False
    st.rerun()


def pct(x):
    return "—" if x is None else f"{x:.0%}"


def metr(m: dict) -> str:
    if not m or not m.get("n_teste"):
        return "sem casos de teste ainda"
    return f"acerto {pct(m.get('acuracia'))} · subtriagem {pct(m.get('subtriagem'))} ({m['n_teste']} casos de teste)"


def texto_caso(d: dict) -> str:
    return triagem.texto_entrada(d["queixa"] or "", d["detalhes"] or "", d["idade"], d["faixa"] or "",
                                 d["sexo"] or "", [k for k, v in d["itens"].items() if v])


cons.conectar(con)
r = bc.resumo(con)
al = cons.alerta(con)
if al["novos"]:
    quando = (al["desde"] or "").replace("T", " às ")[:19]
    ui.mini_aviso("pulso", f"<b>Retreinar:</b> {al['novos']} atendimento(s) novo(s) desde o último treino "
                  f"(versão {al['ultima_versao'] or '—'}, {quando}). Esperando o checkout da professora: "
                  f"<b>{al['sem_checkout']}</b>. Já podem entrar no treino: <b>{al['elegiveis']}</b>. "
                  "Faça o checkout na aba <b>2</b> e treine na aba <b>3</b>.")
cols = st.columns(6)
for c, (rot, k) in zip(cols, [("No modelo ativo", "treinado"), ("Prontos p/ treino", "elegivel"),
                              ("Em carência", "carencia"), ("Sem checkout", "sem_rotulo"),
                              ("Teste (nunca treina)", "teste"), ("Possível repetição", "suspeito")]):
    c.metric(rot, r[k])
st.caption(f"Modelo ativo: **versão {r['versao_ativa'] or '—'}** · carência: **{r['carencia_dias']} dias** · "
           f"total de casos: {r['total']} · descartados: {r['descartado']}")

abas = st.tabs(["Painel", "1 · Importar antigas", "2 · Checkout da professora", "3 · Treinar", "4 · Versões",
                "5 · Avaliar", "6 · Casos", "7 · Sistema", "8 · Ajustes", "9 · Pastas", "10 · Equipe",
                "11 · Zerar"])
painel, abas = abas[0], abas[1:]

# ------------------------------------------------------------ painel
ENTRADAS = {"so_texto": "Só o relato (voz ou digitação)", "ficha": "Ficha de anamnese (PDF)"}
METRICAS = [("acuracia", "Acerto", "#0B6F81", []), ("ate_1_nivel", "Até 1 nível", "#64C4D2", []),
            ("subtriagem", "Subtriagem", "#13262C", []),
            ("sobretriagem", "Sobretriagem", "#8A9A9E", [5, 4])]


def config_avaliacao(h: dict) -> str:
    if h["tipo"] == "novos":
        return "Casos que nenhuma versão viu · sem LLM"
    if h["tipo"] == "teste_fixo":
        return "Conjunto de teste fixo (sem LLM)"
    motor = "LLM + embeddings" if h["llm"] and h["embeddings"] else (
        "LLM" if h["llm"] else ("embeddings, sem LLM" if h["embeddings"] else "sem LLM"))
    return f"{ENTRADAS.get(h['entrada'], h['entrada'])} · {motor}"


with painel:
    import altair as alt

    import curva_tela

    with st.container(key="card_adm_curva"):
        ui.titulo_cartao("medidor", "Curva de aprendizado",
                         "O acerto da CamIA a cada versão da base: a versão 1 são os 50 casos da professora, "
                         "e cada retreino com o checkout dela cria a próxima")
        curva_tela.mostrar(con, "adm_curva")
    st.markdown("**Todas as avaliações**")
    hist = bc.historico(con)
    st.write("Como a CamIA está se saindo a cada versão do modelo. **Acerto**: mesma cor da professora. "
             "**Subtriagem**: sugeriu cor *menos* grave (o erro perigoso, quanto menor melhor). "
             "**Sobretriagem**: sugeriu cor mais grave (custa fila, não põe o paciente em risco).")
    if not hist:
        st.info("Ainda não há avaliações gravadas. Rode uma na aba **5 · Avaliar**: o resultado aparece aqui.")
    else:
        df = pd.DataFrame(hist)
        df["config"] = [config_avaliacao(h) for h in hist]
        opcoes = list(dict.fromkeys(df.sort_values("acuracia", ascending=False)["config"]))
        escolha = st.selectbox("Tipo de avaliação", opcoes,
                               help="Compare versões sempre com o mesmo tipo de avaliação.")
        sel = df[df["config"] == escolha].sort_values(["versao", "quando"]).groupby("versao").tail(1)
        ult = sel.iloc[-1]
        ant = sel.iloc[-2] if len(sel) > 1 else None
        cols = st.columns(4)
        for col, (k, rot, _cor, _d) in zip(cols, METRICAS):
            val = ult[k]
            delta = None
            if ant is not None and pd.notna(val) and pd.notna(ant[k]):
                delta = f"{(val - ant[k]) * 100:+.0f} pontos vs versão {int(ant['versao'])}"
            col.metric(f"{rot} · versão {int(ult['versao'])}", pct(val) if pd.notna(val) else "—", delta,
                       delta_color="inverse" if k in ("subtriagem", "sobretriagem") else "normal")
        if pd.notna(ult.get("base_mais_comum")):
            st.caption(f"Referência: chutar sempre a cor mais comum acertaria {pct(ult['base_mais_comum'])}. "
                       f"Avaliado em {int(ult['n'])} casos · {ult['origem']}"
                       + (f" · {ult['nota']}" if ult.get("nota") else ""))
        longo = sel.melt(id_vars=["versao"], value_vars=[m[0] for m in METRICAS],
                         var_name="m", value_name="valor").dropna()
        nomes = {m[0]: m[1] for m in METRICAS}
        longo["Métrica"] = longo["m"].map(nomes)
        longo["Versão"] = longo["versao"].astype(int).astype(str)
        escala = alt.Scale(domain=[m[1] for m in METRICAS], range=[m[2] for m in METRICAS])
        base = alt.Chart(longo).encode(
            x=alt.X("Versão:O", title="Versão do modelo", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("valor:Q", title=None, scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
            color=alt.Color("Métrica:N", scale=escala, legend=alt.Legend(orient="bottom", title=None)),
            strokeDash=alt.StrokeDash("Métrica:N", scale=alt.Scale(
                domain=[m[1] for m in METRICAS], range=[m[3] for m in METRICAS]), legend=None),
            tooltip=["Versão", "Métrica", alt.Tooltip("valor:Q", format=".0%")])
        graf = base.mark_line(strokeWidth=2.5) + base.mark_point(size=80, filled=True)
        rotulos = base.mark_text(dx=10, align="left", fontSize=12).encode(text=alt.Text("valor:Q", format=".0%"))
        st.altair_chart((graf + rotulos).properties(height=320), use_container_width=True)
        if len(sel) == 1:
            st.caption("Só uma versão até agora. A cada retreino (aba 3), rode a avaliação de novo para o "
                       "gráfico mostrar a evolução.")
        st.caption("Cada versão é avaliada nos próprios casos (deixa um de fora). O conjunto de teste fixo, que "
                   "nunca treina, é a comparação mais justa entre versões quando tiver casos suficientes.")
        # O que cada peça acrescenta, na versão mais recente avaliada (mesma entrada)
        vmax = int(ult["versao"])
        mesma = df[(df["versao"] == vmax) & (df["tipo"] == "loo") & (df["entrada"] == ult["entrada"])]
        mesma = mesma.sort_values("quando").groupby("config").tail(1)
        if len(mesma) > 1 or (len(mesma) == 1 and pd.notna(mesma.iloc[0]["base_mais_comum"])):
            barras = [{"Configuração": "Chutar sempre a cor mais comum", "Métrica": "Acerto",
                       "valor": float(mesma["base_mais_comum"].dropna().iloc[0])}] \
                if mesma["base_mais_comum"].notna().any() else []
            for _, h in mesma.sort_values("acuracia").iterrows():
                nome = h["config"].split(" · ", 1)[-1].replace("sem LLM", "CamIA sem LLM").replace(
                    "LLM + embeddings", "CamIA com LLM + embeddings")
                barras += [{"Configuração": nome, "Métrica": "Acerto", "valor": h["acuracia"]},
                           {"Configuração": nome, "Métrica": "Subtriagem", "valor": h["subtriagem"]}]
            st.markdown(f"**O que cada parte acrescenta** · versão {vmax}, "
                        f"{ENTRADAS.get(ult['entrada'], ult['entrada']).lower()}")
            bdf = pd.DataFrame(barras)
            ordem = list(dict.fromkeys(bdf["Configuração"]))
            bb = alt.Chart(bdf).encode(
                y=alt.Y("Configuração:N", sort=ordem, title=None, axis=alt.Axis(labelLimit=260)),
                x=alt.X("valor:Q", title=None, scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
                yOffset="Métrica:N",
                color=alt.Color("Métrica:N", scale=alt.Scale(domain=["Acerto", "Subtriagem"],
                                                             range=["#0B6F81", "#13262C"]),
                                legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Configuração", "Métrica", alt.Tooltip("valor:Q", format=".0%")])
            st.altair_chart((bb.mark_bar(height=14) + bb.mark_text(dx=6, align="left", fontSize=12).encode(
                text=alt.Text("valor:Q", format=".0%"))).properties(height=60 + 46 * len(ordem)),
                use_container_width=True)
        with st.expander("Todas as avaliações gravadas"):
            st.dataframe(pd.DataFrame([{
                "Quando": (h["quando"] or "").replace("T", " "), "Versão": h["versao"], "Tipo": config_avaliacao(h),
                "Casos": h["n"], "Acerto": pct(h["acuracia"]), "Até 1 nível": pct(h["ate_1_nivel"]),
                "Subtriagem": pct(h["subtriagem"]), "Sobretriagem": pct(h["sobretriagem"]),
                "Origem": h["origem"]} for h in reversed(hist)]), hide_index=True, use_container_width=True)

# ------------------------------------------------------------ 1 importar antigas
with abas[0]:
    st.write("Os pacientes de agora chegam pela **pasta de anamneses** e passam pela fila: não precisa importar. "
             "Use esta aba só para **anamneses antigas** que não passaram pela fila e que a professora quer "
             "classificar para o treino. Os PDFs são lidos só em memória (nada é copiado).")
    antigas = st.file_uploader("Anamneses antigas (Impressão de Anamnese, PDF)", type=["pdf"],
                               accept_multiple_files=True, key="adm_import_pdfs")
    st.caption("O mesmo PDF com outro nome, ou reimpresso noutro dia, é reconhecido e não entra de novo.")
    if st.button("Registrar na base de casos", type="primary", icon=":material/inbox:", disabled=not antigas):
        with st.spinner("Lendo os PDFs..."):
            st.session_state.ultimo_import = bc.registrar_pdfs([(f.name, f.getvalue()) for f in antigas], con)
        st.rerun()
    res = st.session_state.get("ultimo_import")
    if res:
        st.success(f"Novos: {len(res.novos)} · já estavam na base: {len(res.repetidos)} · "
                   f"possível repetição: {len(res.suspeitos)} · com problema: {len(res.problemas)}. Os novos "
                   "esperam a cor da professora na aba 2.")
        for titulo, lista_ in (("Já estavam na base", res.repetidos),
                               ("Possível repetição: confira na aba Casos", res.suspeitos),
                               ("Não consegui ler", res.problemas)):
            if lista_:
                with st.expander(f"{titulo} ({len(lista_)})"):
                    st.write("\n".join(f"- {x}" for x in lista_))

lista = bc.listar(con)

# ------------------------------------------------------------ 2 checkout da professora
with abas[1]:
    st.write("No atendimento, **o estagiário decide** a cor no box, com a IA ajudando. Aqui a professora faz o "
             "**checkout**: aprova a cor do estagiário ou corrige. **Só caso com checkout entra no treino.** "
             "É o filtro para a CamIA não aprender um erro sem ninguém ver.")
    pend_ck = cons.lista_checkout(con)
    ui.titulo_cartao("decisao", f"Casos encerrados no box esperando checkout ({len(pend_ck)})",
                     "Marque os que estão certos e aprove de uma vez. Para mudar a cor, use o quadro abaixo.")
    if not pend_ck:
        st.success("Nenhum caso encerrado esperando checkout.")
    else:
        tab_ck = pd.DataFrame([{
            "Aprovar": False, "Senha": d["senha"], "Encerrado": (d["quando"] or "")[:16].replace("T", " "),
            "Estagiário": d.get("clinico") or "", "IA": ROT.get(d["cor_ia"], ""), "Estagiário decidiu": ROT.get(d["cor_box"], ""),
            "Motivo da mudança": "; ".join(d["motivos"]), "Queixa": (d["queixa"] or "")[:90],
            "_id": d["ticket_id"]} for d in pend_ck])
        if st.button("Marcar todos", key="ck_todos"):
            st.session_state.ck_marcar_todos = True
        if st.session_state.pop("ck_marcar_todos", False):
            tab_ck["Aprovar"] = True
        ed = st.data_editor(tab_ck, hide_index=True, use_container_width=True, key=f"ck_editor_{len(pend_ck)}",
                            column_config={"_id": None, "Aprovar": st.column_config.CheckboxColumn(width="small")},
                            disabled=[c for c in tab_ck.columns if c != "Aprovar"])
        marcados = [int(i) for i in ed.loc[ed["Aprovar"], "_id"]]
        if st.button(f"Aprovar {len(marcados)} caso(s): a cor do estagiário vira gabarito", type="primary",
                     icon=":material/done_all:", disabled=not marcados, key="ck_aprovar"):
            n = cons.aprovar(marcados, con)
            st.session_state.msg_ck = f"{n} caso(s) aprovados. Entram no treino depois da carência."
            st.rerun()
        with st.container(border=True):
            st.markdown("**Corrigir a cor de um caso**")
            op = {d["ticket_id"]: d for d in pend_ck}
            tid = st.selectbox("Caso", list(op), key="ck_caso",
                               format_func=lambda i: f"{op[i]['senha']} · estagiário: {ROT.get(op[i]['cor_box'], '')}"
                                                     f" · {(op[i]['queixa'] or '')[:60]}")
            d = op[tid]
            st.text(triagem.texto_entrada(d["queixa"] or "", d["detalhes"] or "", d["idade"], "", d["sexo"] or "", []))
            c1, c2, c3 = st.columns([3, 1, 1])
            cor_ck = c1.radio("Cor da professora", CORES, format_func=ROT.get, horizontal=True, index=None,
                              key=f"ck_cor_{tid}")
            if c2.button("Gravar", type="primary", disabled=not cor_ck, key=f"ck_g_{tid}"):
                cons.corrigir(tid, cor_ck, con=con)
                st.session_state.msg_ck = f"{d['senha']}: cor da professora gravada ({ROT[cor_ck]})."
                st.rerun()
            if c3.button("Descartar", key=f"ck_d_{tid}", help="Não serve para treino (ficha incompleta etc.)"):
                cons.descartar(tid, con)
                st.rerun()
    if st.session_state.get("msg_ck"):
        st.success(st.session_state.pop("msg_ck"))

    div = cons.divergencias(con)
    if div["n"]:
        st.subheader("Onde a cor diverge da professora", anchor=False)
        c1, c2 = st.columns(2)
        c1.metric("Estagiários iguais à professora", pct(div["estagiario"]["taxa"]),
                  help=f"{div['estagiario']['iguais']} de {div['n']} casos com checkout")
        c2.metric("IA igual à professora", pct(div["ia"]["taxa"]),
                  help=f"{div['ia']['iguais']} de {div['n']} casos com checkout")
        st.caption(f"Estagiário deu cor **menos grave** que a professora em {div['estagiario']['abaixo']} caso(s) "
                   f"(o erro perigoso); a IA, em {div['ia']['abaixo']}.")
        if div["trocas"]:
            st.dataframe(pd.DataFrame([{"Estagiário deu": x["estagiario"], "Professora corrigiu para": x["professora"],
                                        "Casos": x["n"]} for x in div["trocas"]]), hide_index=True,
                         use_container_width=True)
        st.caption("Bom para o ensino: as trocas mais comuns mostram o que revisar com a turma. Por estagiário, "
                   "veja a aba 10.")

    pend = [d for d in lista if d["status"] == "sem_rotulo" and not d["codigo"] in {x["caso_codigo"] for x in pend_ck}]
    if pend:
        st.subheader(f"Outros casos sem a cor da professora ({len(pend)})", anchor=False)
        st.caption("Anamneses antigas importadas na aba 1 (não passaram pela fila). A sugestão da CamIA não "
                   "aparece, de propósito, para não influenciar.")
    for d in pend[:25]:
        with st.container(border=True):
            st.markdown(f"**{d['codigo']}** · atendimento {d['data_atendimento'] or '—'}")
            st.text(texto_caso(d))
            if d["cor"]:
                st.caption(f"Cor dada na tela por {bc.PAPEIS.get(d['rotulo_papel'], '?')}: {ROT[d['cor']]}")
            c1, c2, c3 = st.columns([3, 1, 1])
            cor = c1.radio("Cor do professor", CORES, format_func=ROT.get, horizontal=True, index=None,
                           key=f"cor_{d['codigo']}")
            if c2.button("Gravar", key=f"g_{d['codigo']}", type="primary", disabled=not cor):
                bc.rotular(d["codigo"], cor, "professor", con=con)
                st.rerun()
            if c3.button("Descartar", key=f"d_{d['codigo']}", help="Não serve para treino (ficha incompleta etc.)"):
                bc.mudar_situacao(d["codigo"], "descartado", "descartado pelo professor", con=con)
                st.rerun()
    if len(pend) > 25:
        st.caption(f"Mostrando 25 de {len(pend)}. Grave estes para ver os próximos.")

# ------------------------------------------------------------ 3 treinar
with abas[2]:
    p = bc.plano_retreino(con)
    ag = p["aguardando"]
    st.write(f"O modelo ativo (versão {p['versao_ativa'] or '—'}) usa **{len(p['base'])}** casos. "
             f"Prontos para entrar: **{len(p['novos'])}** (checkout da professora + carência cumprida). "
             f"Ainda fora: {ag['carencia']} em carência, {ag['sem_rotulo']} sem checkout, "
             f"{ag['suspeito']} possíveis repetições.")
    with st.expander("As regras do treino (as mesmas desde a versão 1)", icon=":material/verified:"):
        st.markdown("\n".join(f"{i}. {x}" for i, x in enumerate(cons.REGRAS_TREINO, 1)))
    fora_motivo = {"carencia": None, "sem_rotulo": "Sem checkout da professora", "teste": "Teste fixo: nunca treina",
                   "suspeito": "Possível repetição: conferir na aba Casos", "descartado": "Descartado"}

    def _linha(d, motivo):
        return {"Caso": d["codigo"], "Cor": ROT.get(d["cor"], "") if d["cor"] else "",
                "Quem deu a cor": bc.PAPEIS.get(d["rotulo_papel"] or "", ""), "Motivo": motivo,
                "Queixa": (d["queixa"] or "")[:80]}
    entram = [_linha(d, "Checkout feito e carência cumprida") for d in p["novos"]]
    fora = [_linha(d, fora_motivo[d["status"]] or d["status_desc"]) for d in lista if d["status"] in fora_motivo]
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Entram no próximo treino ({len(entram)})**")
        if entram:
            st.dataframe(pd.DataFrame(entram), hide_index=True, use_container_width=True, height=min(400, 38 + 35 * len(entram)))
        else:
            st.caption("Nenhum ainda.")
    with c2:
        st.markdown(f"**Ficam de fora agora ({len(fora)}) e por quê**")
        if fora:
            st.dataframe(pd.DataFrame(fora), hide_index=True, use_container_width=True, height=min(400, 38 + 35 * len(fora)))
        else:
            st.caption("Nenhum.")
    st.caption("Passo 1: ver a prévia (nada é gravado). Passo 2: confirmar. Dá para voltar atrás na aba Versões.")
    if st.button("1. Ver prévia do treino", icon=":material/preview:", disabled=not p["novos"]):
        with st.spinner("Medindo no conjunto de teste..."):
            st.session_state.previa = bc.simular_retreino(con)
    pv = st.session_state.get("previa")
    if pv and pv["novos"]:
        c1, c2 = st.columns(2)
        c1.metric("Acerto no teste: modelo atual", pct(pv["antes"].get("acuracia")))
        c2.metric("Acerto no teste: nova versão", pct(pv["depois"].get("acuracia")),
                  None if pv["antes"].get("acuracia") is None or pv["depois"].get("acuracia") is None
                  else f"{(pv['depois']['acuracia'] - pv['antes']['acuracia']) * 100:+.0f} pontos")
        c1.metric("Subtriagem (erro perigoso): atual", pct(pv["antes"].get("subtriagem")))
        c2.metric("Subtriagem: nova versão", pct(pv["depois"].get("subtriagem")),
                  None if pv["antes"].get("subtriagem") is None or pv["depois"].get("subtriagem") is None
                  else f"{(pv['depois']['subtriagem'] - pv['antes']['subtriagem']) * 100:+.0f} pontos",
                  delta_color="inverse")
        n = pv["depois"].get("n_teste", 0)
        if n < 10:
            st.warning(f"Só {n} caso(s) de teste: a comparação ainda varia muito. Use com cautela.")
        desc = st.text_input("Descrição da versão (opcional)", placeholder="Ex.: casos de novembro")
        b1, b2 = st.columns(2)
        if b1.button(f"2. Confirmar: criar versão com +{len(pv['novos'])} casos", type="primary"):
            res = bc.retreinar(con, desc)
            st.session_state.previa = None
            st.session_state.msg_treino = (f"Versão {res['criada']} criada e ativada. A tela de triagem já usa a "
                                           f"versão nova. Se precisar, volte na aba Versões.")
            st.rerun()
        if b2.button("Cancelar"):
            st.session_state.previa = None
            st.rerun()
    if st.session_state.get("msg_treino"):
        st.success(st.session_state.pop("msg_treino"))

# ------------------------------------------------------------ 4 versões
with abas[3]:
    vs = bc.versoes(con)
    if not vs:
        st.caption("Nenhuma versão ainda. Coloque a planilha dos casos em dados_triagem/ ou treine com casos novos.")
    else:
        st.dataframe(pd.DataFrame([{
            "Versão": v["versao"], "Ativa": "✔" if v["ativa"] else "", "Criada em": v["criada_em"].replace("T", " "),
            "Casos": v["n_casos"], "Descrição": v["descricao"],
            "No teste": metr(v["metricas"].get("teste_depois", {})) if v["metricas"].get("teste_depois") else ""}
            for v in reversed(vs)]), hide_index=True, use_container_width=True)
        c1, c2 = st.columns([1, 3])
        alvo = c1.selectbox("Versão", [v["versao"] for v in reversed(vs)])
        c2.write("")
        if c2.button("Usar esta versão", icon=":material/undo:", disabled=alvo == r["versao_ativa"]):
            bc.ativar_versao(alvo, con)
            st.rerun()
        st.caption("Voltar de versão não apaga nada: os casos que só estavam nas versões mais novas voltam a "
                   "ficar 'prontos para treino'. Se algum deles era o problema, descarte-o na aba Casos.")

def mostrar_vies(rel: dict):
    """Relatório de viés: acerto e subtriagem por grupo, com aviso de amostra pequena."""
    import altair as alt

    st.subheader("Relatório de viés", anchor=False)
    g = rel["geral"]
    st.write(f"A CamIA erra mais para algum grupo? Mesmo teste acima (sugestão final), separado por grupo. "
             f"No geral: acerto **{pct(g['acuracia'])}** (intervalo de 95%: {pct(g['ic_baixo'])} a "
             f"{pct(g['ic_alto'])}), subtriagem **{pct(g['subtriagem'])}**.")
    df = pd.DataFrame([{
        "Dimensão": r["dimensao"], "Grupo": r["grupo"], "Casos": r["n"], "Acerto": r["acuracia"],
        "IC baixo": r["ic_baixo"], "IC alto": r["ic_alto"], "Até 1 nível": r["ate_1_nivel"],
        "Subtriagem": r["subtriagem"], "Sobretriagem": r["sobretriagem"],
        "Amostra": "pequena (menos de 10)" if r["amostra_pequena"] else "ok"} for r in rel["linhas"]])
    df["Rótulo"] = df["Grupo"] + " (" + df["Casos"].astype(str) + ")"
    df["Geral"] = g["acuracia"]
    for dim in df["Dimensão"].unique():
        sub = df[df["Dimensão"] == dim]
        base = alt.Chart(sub).encode(
            y=alt.Y("Rótulo:N", sort=list(sub["Rótulo"]), title=None, axis=alt.Axis(labelLimit=220)),
            tooltip=["Grupo", "Casos", alt.Tooltip("Acerto:Q", format=".0%"),
                     alt.Tooltip("IC baixo:Q", format=".0%", title="IC 95% de"),
                     alt.Tooltip("IC alto:Q", format=".0%", title="IC 95% até"),
                     alt.Tooltip("Subtriagem:Q", format=".0%"), "Amostra"])
        barra = base.mark_rule(strokeWidth=2, color="#64C4D2").encode(
            x=alt.X("IC baixo:Q", axis=alt.Axis(format="%", title="Acerto (ponto) e intervalo de 95% (linha)"),
                    scale=alt.Scale(domain=[0, 1])), x2="IC alto:Q")
        ponto = base.mark_point(size=90, filled=True, color="#0B6F81").encode(
            x="Acerto:Q", opacity=alt.condition("datum.Amostra == 'ok'", alt.value(1), alt.value(0.45)))
        geral = base.mark_tick(color="#8A9A9E", thickness=1.5).encode(x="Geral:Q")
        st.caption(f"**{dim}**")
        st.altair_chart(alt.layer(barra, geral, ponto).properties(height=alt.Step(34)), use_container_width=True)
    tab = df[["Dimensão", "Grupo", "Casos", "Acerto", "Até 1 nível", "Subtriagem", "Sobretriagem", "Amostra"]].copy()
    for c in ("Acerto", "Até 1 nível", "Subtriagem", "Sobretriagem"):
        tab[c] = tab[c].map(pct)
    with st.expander("Ver a tabela"):
        st.dataframe(tab, hide_index=True, use_container_width=True)
        st.download_button("Baixar a tabela (CSV)", tab.to_csv(index=False).encode("utf-8"),
                           file_name="camia_relatorio_vies.csv", mime="text/csv")
    for a in rel["alertas"]:
        ui.mini_aviso("pulso", ui.esc(a))
    st.caption("Traço cinza: acerto geral. Ponto claro: grupo com menos de 10 casos. Com 50 casos, intervalos "
               "largos e sobrepostos querem dizer que não dá para afirmar diferença entre os grupos: o relatório "
               "mostra onde olhar, não prova viés. Comorbidade = alguma doença marcada na anamnese (pressão alta, "
               "coração, diabetes, sangramento, respiratória, rim, fígado, tireoide, saúde mental...).")


# ------------------------------------------------------------ 5 avaliar
with abas[4]:
    st.write("Testa o modelo ativo deixando um caso de fora de cada vez: a CamIA tenta acertar a cor que o "
             "professor deu, sem ver a resposta. Subtriagem = sugeriu cor **menos grave** (o erro perigoso).")
    c1, c2, c3 = st.columns(3)
    usar_llm = c1.checkbox("Com o LLM local", help="Bem mais lento (minutos). Precisa do Ollama ligado.")
    usar_emb = c2.checkbox("Com embeddings (bge-m3)", help="Precisa do Ollama ligado.")
    entrada = c3.radio("Entrada", ["ficha", "so_texto"], horizontal=True,
                       format_func={"ficha": "Ficha (PDF)", "so_texto": "Só o relato (voz)"}.get)
    if st.button("Avaliar agora", type="primary", icon=":material/analytics:"):
        import avaliar_triagem as av
        casos, _ = triagem.carregar_casos()
        with st.spinner(f"Avaliando {len(casos)} casos..."):
            y, preds, _det = av.avaliar(casos, entrada, usar_llm, usar_emb)
        import vies
        st.session_state.vies = vies.relatorio(casos, y, preds["final"])
        nomes = {"sempre_mais_comum": "Chutar sempre a cor mais comum", "knn": "Só casos parecidos",
                 "classificador": "Só classificador", "combinado": "Combinado", "final": "CamIA (sugestão final)"}
        metodos = {k: av.metricas(y, pr) for k, pr in preds.items()}
        av.gravar_no_painel(metodos, entrada, usar_llm, usar_emb, origem="tela")
        st.session_state.msg_aval = "Resultado gravado no Painel (primeira aba)."
        st.session_state.aval = pd.DataFrame([{
            "Método": nomes[k], **{rot: pct(av.metricas(y, pr)[m]) for rot, m in
                                   (("Acerto", "acuracia"), ("Até 1 nível", "ate_1_nivel"),
                                    ("Subtriagem", "subtriagem"), ("Sobretriagem", "sobretriagem"))}}
            for k, pr in preds.items()])
    if st.session_state.get("aval") is not None:
        st.dataframe(st.session_state.aval, hide_index=True, use_container_width=True)
        if st.session_state.get("msg_aval"):
            st.caption(st.session_state.msg_aval)
    if st.session_state.get("vies"):
        mostrar_vies(st.session_state.vies)
    else:
        st.caption("Depois de avaliar, aparece aqui o **relatório de viés**: o acerto separado por faixa etária, "
                   "sexo e comorbidade.")
    teste = bc.casos_de_teste(con)
    if teste:
        st.write(f"Conjunto de teste (nunca treinou): {metr(bc.avaliar_no_teste(bc.casos_do_modelo(con), teste))}.")

# ------------------------------------------------------------ 6 casos
with abas[5]:
    estados = {"todos": "Todos", "sem_rotulo": "Aguardando cor do professor", "carencia": "Em carência",
               "elegivel": "Pronto para treino", "treinado": "No modelo ativo", "teste": "Teste",
               "suspeito": "Possível repetição", "descartado": "Descartado"}
    filtro = st.selectbox("Mostrar", list(estados), format_func=estados.get)
    sel = [d for d in lista if filtro == "todos" or d["status"] == filtro]
    st.dataframe(pd.DataFrame([{
        "Caso": d["codigo"], "Estado": d["status_desc"], "Cor": ROT.get(d["cor"], "") if d["cor"] else "",
        "Quem deu a cor": bc.PAPEIS.get(d["rotulo_papel"] or "", ""), "Origem": d["origem"],
        "Atendimento": d["data_atendimento"] or "", "1ª versão que usou": str(d["primeira_versao"] or ""),
        "Queixa": (d["queixa"] or "")[:100], "Nota": d["nota"] or ""} for d in sel]),
        hide_index=True, use_container_width=True)
    if sel:
        c1, c2 = st.columns([1, 3])
        cod = c1.selectbox("Caso", [d["codigo"] for d in sel])
        d = next(x for x in sel if x["codigo"] == cod)
        with c2:
            st.text(texto_caso(d))
            b1, b2 = st.columns(2)
            if d["situacao"] != "descartado" and b1.button("Descartar (nunca treina)", key="desc_caso"):
                bc.mudar_situacao(cod, "descartado", "descartado na Administração", con=con)
                st.rerun()
            if d["situacao"] != "ok" and b2.button("Liberar (não é repetição / desfazer descarte)", key="lib_caso"):
                bc.mudar_situacao(cod, "ok", "liberado na Administração", con=con)
                st.rerun()

# ------------------------------------------------------------ 7 sistema
with abas[6]:
    def ollama_modelos() -> set[str] | None:
        try:
            with urllib.request.urlopen(f"{config.LLM_URL}/api/tags", timeout=3) as resp:
                return {m.get("name", "") for m in json.loads(resp.read()).get("models", [])}
        except Exception:
            return None

    def tem(nomes, alvo):
        return alvo in nomes or f"{alvo}:latest" in nomes

    mods = ollama_modelos() if config.LLM_BACKEND == "ollama" else None
    import voice
    checks = [
        ("Ollama ligado", mods is not None, "Abra o app Ollama no Mac (ou rode `ollama serve`)."),
        (f"Modelo de linguagem baixado ({config.LLM_MODEL})", bool(mods) and tem(mods, config.LLM_MODEL),
         f"No Terminal: `ollama pull {config.LLM_MODEL}`"),
        (f"Modelo de embeddings baixado ({config.EMBED_MODEL})", bool(mods) and tem(mods, config.EMBED_MODEL),
         f"No Terminal: `ollama pull {config.EMBED_MODEL}`"),
    ] + [(f"Voz: {d['item']}" + ("" if d["obrigatorio"] else " (opcional)"),
          d["ok"], d["como_resolver"] + f"  \n  Situação: {d['detalhe']}") for d in voice.diagnostico()] + [
        (f"Modelo ativo com casos (versão {r['versao_ativa'] or '—'}, {r['treinado']} casos)", r["treinado"] > 0,
         "Coloque a planilha dos 50 casos em dados_triagem/ e recarregue."),
    ]
    st.caption("Atalho para a voz: no Terminal, dentro da pasta camia, rode `bash instalar_voz.sh` "
               "e depois feche e abra a CamIA de novo.")
    for nome, ok, dica in checks:
        marca = "🟢" if ok else ("⚪" if "(opcional)" in nome else "🔴")
        st.markdown(f"{marca} **{nome}**" + ("" if ok else f"  \n  {dica}"))
    st.caption(f"Banco: `{bc.arquivo_banco()}` · Anamneses: `{pastas.obter('anamneses')}` · "
               f"Treino: `{pastas.obter('treino')}`")
    if st.button("Verificar de novo"):
        st.rerun()

# ------------------------------------------------------------ 8 ajustes
with abas[7]:
    with st.form("ajustes"):
        dias = st.number_input("Carência: dias entre o atendimento e a entrada no treino", 0, 365,
                               bc.carencia_dias(con), step=1)
        nome_prof = st.text_input("Nome da professora responsável pela validação (aparece só neste Mac)",
                                  bc.ajuste(con, "nome_professora", "") or "",
                                  placeholder="Ex.: Profa. Fulana",
                                  help="Mostrado no aviso 'a validar' dos próximos passos e no PDF exportado. "
                                       "Fica no banco local, nunca no GitHub.")
        frac = st.slider("Parte dos casos novos reservada para TESTE (nunca treina)", 0, 50,
                         int(round(bc.fracao_teste(con) * 100)), step=5, format="%d%%",
                         help="Vale para os casos que entrarem daqui para frente.")
        if st.form_submit_button("Salvar ajustes", type="primary"):
            bc.definir_ajuste(con, "carencia_dias", int(dias))
            bc.definir_ajuste(con, "fracao_teste", frac / 100)
            bc.definir_ajuste(con, "nome_professora", nome_prof.strip())
            st.success("Ajustes salvos.")
            st.rerun()
    if not config._env("CAMIA_ADMIN_SENHA", ""):
        with st.form("trocar_senha"):
            st.write("Trocar a senha da Administração")
            n1 = st.text_input("Nova senha", type="password")
            n2 = st.text_input("Repita", type="password")
            if st.form_submit_button("Trocar senha"):
                if len(n1) < 6 or n1 != n2:
                    st.error("Senhas diferentes ou com menos de 6 caracteres.")
                else:
                    bc.definir_senha(con, n1)
                    st.success("Senha trocada.")
    st.caption("Esqueceu a senha? No Terminal, dentro da pasta camia: `python casos.py nova-senha`.")

# ------------------------------------------------------------ 9 pastas
with abas[8]:
    st.write("A CamIA usa **só 3 lugares** no seu computador. Aponte cada um para onde quiser (ex.: uma pasta "
             "do OneDrive). A escolha fica no arquivo `camia_pastas.json`, na pasta do app, que **nunca vai "
             "para o GitHub**.")
    st.caption("Dica no Mac: no Finder, clique na pasta com o botão direito, segure a tecla Option e escolha "
               "\"Copiar ... como Nome do Caminho\". Depois cole aqui.")
    for chave, (nome, para_que, _env, _sub) in pastas.PASTAS.items():
        with st.container(key=f"card_pasta_{chave}"):
            atual = pastas.obter(chave)
            ui.titulo_cartao("arquivo", nome, para_que)
            if not atual.exists():
                situacao = "**pasta ainda não existe** (a CamIA cria quando precisar)"
            elif chave == "anamneses":
                situacao = (f"**{pastas.n_pdfs(atual)}** PDF(s) esperando · {pastas.n_pdfs(atual / pastas.LIDOS) or 0} "
                            f"em lidos/ · {pastas.n_pdfs(atual / pastas.COM_PROBLEMA) or 0} em com_problema/")
            elif chave == "treino":
                situacao = (f"**{pastas.n_arquivos(atual)}** atendimento(s) esperando o próximo treino · "
                            f"{sum(1 for _ in atual.rglob('versao_*/*.json'))} já usados (em versao_N/)")
            else:
                arq = atual / bc.DB.name
                situacao = (f"arquivo `{arq.name}` " + (f"({arq.stat().st_size / 1e6:.1f} MB)" if arq.exists() else
                                                         "(ainda não existe)"))
            st.markdown(f"Agora: `{atual}` ({pastas.de_onde(chave)}) · {situacao}")
            if chave == "banco" and bc.DB != bc._DB_PADRAO:
                st.caption(f"O banco está fixo pela variável CAMIA_BASE_CASOS ({bc.DB}); esta escolha não vale.")
            with st.form(f"form_pasta_{chave}"):
                novo = st.text_input("Caminho completo da pasta", value=str(atual), key=f"pasta_{chave}")
                criar = st.checkbox("Criar a pasta se não existir", key=f"criar_{chave}")
                c1, c2 = st.columns(2)
                salvar = c1.form_submit_button("Salvar esta pasta", type="primary", use_container_width=True)
                padrao = c2.form_submit_button("Voltar ao padrão", use_container_width=True,
                                               help=f"Padrão: {pastas.padrao(chave)}")
            if salvar or padrao:
                try:
                    if chave == "banco":
                        destino = pastas.padrao("banco") if padrao else pastas.validar(novo, criar)
                        destino.mkdir(parents=True, exist_ok=True)
                        st.session_state.msg_pasta = bc.levar_banco_para(destino)
                        if padrao:
                            pastas.voltar_ao_padrao("banco")
                    elif padrao:
                        pastas.voltar_ao_padrao(chave)
                    else:
                        st.session_state.msg_pasta = f"Salvo: {pastas.definir(chave, novo, criar=criar)}"
                    st.rerun()
                except (ValueError, OSError) as e:
                    st.error(str(e))
    if st.session_state.get("msg_pasta"):
        st.success(st.session_state.pop("msg_pasta"))
    erros = con.execute("SELECT COUNT(*) FROM consolidados WHERE erro IS NOT NULL").fetchone()[0]
    if erros:
        st.warning(f"{erros} atendimento(s) não foram gravados na pasta de treino (a pasta estava fora do ar?). "
                   "Eles estão seguros no banco.")
        if st.button("Gravar de novo na pasta de treino", key="regravar"):
            cons.regravar_com_erro(con)
            st.rerun()
    for velha in pastas.antigas_com_pdfs():
        with st.container(border=True):
            st.markdown(f"**{velha['nome']}**: `{velha['pasta']}` ainda tem **{len(velha['pdfs'])}** PDF(s). "
                        "Desde a Interface 4.0 a CamIA usa só a pasta de anamneses.")
            if st.button(f"Mover os {len(velha['pdfs'])} PDFs para Anamneses › lidos/", key=f"trazer_{velha['chave']}",
                         help="Ficam guardados e a simulação da Fila pode usá-los. NÃO entram na fila real. Para "
                              "classificá-los para o treino, use a aba 1 · Importar antigas."):
                st.session_state.msg_pasta = f"{pastas.trazer_antiga(velha['pasta'])} PDF(s) movidos."
                st.rerun()

# ------------------------------------------------------------ 10 equipe e desempenho
with abas[9]:
    import fila as fl
    ui.titulo_cartao("pessoas", "Equipe", "Quem pode atender nos boxes. No box, cada um escolhe o nome nesta lista: "
                                          "assim os relatórios não têm o mesmo nome escrito de jeitos diferentes.")
    with st.form("form_equipe", clear_on_submit=True):
        c1, c2, c3 = st.columns([3, 2, 1])
        novo_nome = c1.text_input("Nome completo", placeholder="Ex.: Ana Souza")
        novo_papel = c2.selectbox("Papel", list(fl.PAPEIS_EQUIPE), format_func=fl.PAPEIS_EQUIPE.get)
        c3.write("")
        add = c3.form_submit_button("Cadastrar", type="primary", use_container_width=True)
    if add:
        try:
            st.session_state.msg_eq = f"{fl.cadastrar(novo_nome, novo_papel, con)} cadastrado(a)."
            st.rerun()
        except fl.FilaErro as e:
            st.error(str(e))
    if st.session_state.get("msg_eq"):
        st.success(st.session_state.pop("msg_eq"))
    membros = fl.equipe(con)
    if membros:
        for m in membros:
            c1, c2, c3 = st.columns([3, 2, 1])
            c1.markdown(f"**{m['nome']}**")
            c2.caption(fl.PAPEIS_EQUIPE.get(m["papel"], m["papel"]))
            if c3.button("Tirar da lista", key=f"eq_out_{m['id']}", help="Some da lista do box; o histórico fica."):
                fl.desativar(m["id"], con)
                st.rerun()
    else:
        st.caption("Ninguém cadastrado ainda. Sem equipe, o box pede para cadastrar antes de conferir a cor.")
    st.divider()
    st.write("Desempenho e evolução de cada estagiário, pelo nome que ele escolhe no box. "
             "**Concordância** = mesma cor que a professora deu no checkout. **Subtriagem** = deu cor menos grave "
             "que a professora (o erro perigoso). Os nomes ficam só neste computador.")
    des = cons.desempenho(con)
    if not des:
        st.info("Ainda não há atendimentos encerrados no box.")
    else:
        st.dataframe(pd.DataFrame([{
            "Estagiário": x["clinico"], "Pacientes": x["pacientes"], "Com checkout": x["com_checkout"],
            "Concordância": pct(x["concordancia"]), "Subtriagem": pct(x["subtriagem"]),
            "Reclassificou no box": x["reclassificou"],
            "Tempo médio de atendimento": f"{x['tempo_medio_min']} min" if x["tempo_medio_min"] is not None else "—"}
            for x in des]), hide_index=True, use_container_width=True)
        evo = pd.DataFrame([{"Estagiário": x["clinico"], "Mês": e["mes"], "Concordância": e["concordancia"],
                             "Casos": e["n"]} for x in des for e in x["evolucao"]])
        if not evo.empty:
            import altair as alt
            base_e = alt.Chart(evo).encode(
                x=alt.X("Mês:O", axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Concordância:Q", scale=alt.Scale(domain=[0, 1]), axis=alt.Axis(format="%")),
                color=alt.Color("Estagiário:N", legend=alt.Legend(orient="bottom", title=None)),
                tooltip=["Estagiário", "Mês", alt.Tooltip("Concordância:Q", format=".0%"), "Casos"])
            st.markdown("**Evolução da concordância com a professora, mês a mês**")
            st.altair_chart((base_e.mark_line(strokeWidth=2.5) + base_e.mark_point(size=70, filled=True))
                            .properties(height=280), use_container_width=True)
        st.caption("Com poucos casos por mês, a porcentagem varia muito: olhe a tendência e o número de casos.")

# ------------------------------------------------------------ 11 zerar
with abas[10]:
    z = cons.o_que_zerar(con)
    st.write(f"**Recomeçar do zero.** Volta a CamIA ao marco zero: **versão 1, com os {z['casos_v1']} casos da "
             "planilha da professora**. Use ao terminar a fase de testes.")
    st.markdown(f"""O que será **apagado** (com backup antes):
- {z['fila']} paciente(s) da fila (inclusive a simulação) e {z['atendimentos']} ficha(s) de atendimento
- {z['consolidados']} atendimento(s) consolidado(s) e {z['casos_novos']} caso(s) novo(s) da base
- {z['versoes']} versão(ões) do modelo depois da versão 1

O que **fica**: os {z['casos_v1']} casos da versão 1, a equipe, a senha, os ajustes e as pastas. Os PDFs da pasta de
anamneses não são tocados. Os {z['arquivos_treino']} arquivo(s) da pasta de treino vão para o backup.""")
    st.caption(f"Backup: cópia do banco e dos arquivos de treino em `{bc.arquivo_banco().parent / 'backups'}`. "
               "Para desfazer, troque o arquivo base_casos.sqlite pela cópia (com a CamIA fechada).")
    with st.form("form_zerar"):
        s_zerar = st.text_input("Senha da Administração", type="password")
        frase = st.text_input("Para confirmar, escreva ZERAR")
        ir = st.form_submit_button("Zerar e voltar à versão 1", type="primary", icon=":material/restart_alt:")
    if ir:
        if frase.strip() != "ZERAR":
            st.error("Escreva ZERAR, em maiúsculas, para confirmar.")
        elif not bc.conferir_senha(con, s_zerar):
            st.error("Senha incorreta.")
        else:
            res_z = cons.zerar(con)
            st.cache_resource.clear()
            st.session_state.msg_zerar = (f"Pronto: a CamIA voltou à versão 1. Backup em {res_z['backup']} "
                                          f"({res_z['arquivos_guardados']} arquivo(s) de treino guardados).")
            st.rerun()
    if st.session_state.get("msg_zerar"):
        st.success(st.session_state.pop("msg_zerar"))
