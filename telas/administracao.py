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
import triagem
import ui

ui.aplicar_estilo()

ROT = triagem.ROTULO
CORES = triagem.CORES
con = bc.conectar()

st.title("Administração")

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


r = bc.resumo(con)
cols = st.columns(6)
for c, (rot, k) in zip(cols, [("No modelo ativo", "treinado"), ("Prontos p/ treino", "elegivel"),
                              ("Em carência", "carencia"), ("Sem cor do professor", "sem_rotulo"),
                              ("Teste (nunca treina)", "teste"), ("Possível repetição", "suspeito")]):
    c.metric(rot, r[k])
st.caption(f"Modelo ativo: **versão {r['versao_ativa'] or '—'}** · carência: **{r['carencia_dias']} dias** · "
           f"total de casos: {r['total']} · descartados: {r['descartado']}")

abas = st.tabs(["1 · Importar PDFs", "2 · Cor do professor", "3 · Treinar", "4 · Versões",
                "5 · Avaliar", "6 · Casos", "7 · Sistema", "8 · Ajustes"])

# ------------------------------------------------------------ 1 importar
with abas[0]:
    bc.ENTRADA.mkdir(parents=True, exist_ok=True)
    pdfs = sorted(p for p in bc.ENTRADA.iterdir() if p.suffix.lower() == ".pdf")
    st.write(f"Copie os PDFs de anamnese (Impressão de Anamnese) para a pasta abaixo, pelo Finder, e clique em "
             f"**Importar**. Há **{len(pdfs)}** PDF(s) esperando.")
    st.code(str(bc.ENTRADA), language=None)
    st.caption("O mesmo PDF com outro nome, ou reimpresso noutro dia, é reconhecido e não entra de novo.")
    if st.button("Importar PDFs da pasta", type="primary", icon=":material/inbox:", disabled=not pdfs):
        with st.spinner("Lendo os PDFs..."):
            res = bc.ler_entrada(con)
        st.session_state.ultimo_import = res
        st.rerun()
    res = st.session_state.get("ultimo_import")
    if res:
        st.success(f"Novos: {len(res.novos)} · já estavam na base: {len(res.repetidos)} · "
                   f"possível repetição: {len(res.suspeitos)} · com problema: {len(res.problemas)}")
        for titulo, lista in (("Já estavam na base (movidos para entrada/repetidos)", res.repetidos),
                              ("Possível repetição: confira na aba Casos", res.suspeitos),
                              ("Não consegui ler (movidos para entrada/com_problema)", res.problemas)):
            if lista:
                with st.expander(f"{titulo} ({len(lista)})"):
                    st.write("\n".join(f"- {x}" for x in lista))
    st.caption("Os PDFs importados vão para `entrada/lidos/`. Eles têm dados do paciente: apague-os quando "
               "não precisar mais (o banco não depende deles).")

lista = bc.listar(con)

# ------------------------------------------------------------ 2 cor do professor
with abas[1]:
    pend = [d for d in lista if d["status"] == "sem_rotulo"]
    st.write("Só a cor dada aqui (ou marcada como Professor na tela de triagem) é usada para treinar. "
             "A sugestão da CamIA não aparece, de propósito, para não influenciar.")
    if not pend:
        st.success("Nenhum caso aguardando a cor do professor.")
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
             f"Prontos para entrar: **{len(p['novos'])}** (cor do professor + carência cumprida). "
             f"Ainda fora: {ag['carencia']} em carência, {ag['sem_rotulo']} sem cor do professor, "
             f"{ag['suspeito']} possíveis repetições.")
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
        nomes = {"sempre_mais_comum": "Chutar sempre a cor mais comum", "knn": "Só casos parecidos",
                 "classificador": "Só classificador", "combinado": "Combinado", "final": "CamIA (sugestão final)"}
        st.session_state.aval = pd.DataFrame([{
            "Método": nomes[k], **{rot: pct(av.metricas(y, pr)[m]) for rot, m in
                                   (("Acerto", "acuracia"), ("Até 1 nível", "ate_1_nivel"),
                                    ("Subtriagem", "subtriagem"), ("Sobretriagem", "sobretriagem"))}}
            for k, pr in preds.items()])
    if st.session_state.get("aval") is not None:
        st.dataframe(st.session_state.aval, hide_index=True, use_container_width=True)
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
        ("Transcrição por voz (Whisper)", voice.whisper_disponivel(), "Opcional: `pip install openai-whisper` e ffmpeg."),
        (f"Modelo ativo com casos (versão {r['versao_ativa'] or '—'}, {r['treinado']} casos)", r["treinado"] > 0,
         "Coloque a planilha dos 50 casos em dados_triagem/ e recarregue."),
    ]
    for nome, ok, dica in checks:
        st.markdown(f"{'🟢' if ok else '🔴'} **{nome}**" + ("" if ok else f"  \n  {dica}"))
    st.caption(f"Banco: `{bc.DB}` · Pasta de entrada: `{bc.ENTRADA}`")
    if st.button("Verificar de novo"):
        st.rerun()

# ------------------------------------------------------------ 8 ajustes
with abas[7]:
    with st.form("ajustes"):
        dias = st.number_input("Carência: dias entre o atendimento e a entrada no treino", 0, 365,
                               bc.carencia_dias(con), step=1)
        frac = st.slider("Parte dos casos novos reservada para TESTE (nunca treina)", 0, 50,
                         int(round(bc.fracao_teste(con) * 100)), step=5, format="%d%%",
                         help="Vale para os casos que entrarem daqui para frente.")
        if st.form_submit_button("Salvar ajustes", type="primary"):
            bc.definir_ajuste(con, "carencia_dias", int(dias))
            bc.definir_ajuste(con, "fracao_teste", frac / 100)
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
