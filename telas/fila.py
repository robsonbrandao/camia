"""
Página Fila (tela inicial): quem está esperando, em que ordem, e o que cada
um dos 5 boxes está fazendo. Atualiza sozinha a cada poucos segundos.

A IA classifica cada paciente assim que a anamnese entra (PDF solto na pasta
de anamneses, lido sozinho a cada 10 s; lote de PDFs; digitado aqui ou pela
página Triagem) e a fila se ordena sozinha:
Vermelho fura a fila; os outros, pelo tempo que falta até estourar o tempo
máximo da cor. O humano entra no box (página Box).
"""

from __future__ import annotations

import streamlit as st

import fila
import pastas
import romeo
import servicos
import triagem
import ui

ui.aplicar_estilo()
ui.css_fila()
ui.titulo_pagina("fila", "Fila de atendimento",
                 "Caminho do paciente: Fila → Box → Atendimento. A CamIA classifica quem chega e ordena a fila; "
                 "no box, o atendente confere a cor e abre o atendimento.")

triador, _ = servicos.obter_triador()
con = fila.conectar()
SIM = fila.simulando(con)


def ir_para_box(b: int):
    st.session_state.box_atual = b
    try:
        st.switch_page("telas/box.py", query_params={"box": str(b)})
    except TypeError:          # Streamlit antigo, sem query_params
        st.switch_page("telas/box.py")


def selos(t: fila.Ticket) -> list[tuple[str, bool]]:
    out = []
    if t.dados.get("alerta_vermelho"):
        out.append(("sinal de emergência", True))
    if t.conferir:
        out.append(("conferir no box", True))
    if t.dados.get("confianca"):
        out.append((f"confiança {t.dados['confianca']}", False))
    if any("subiu" in x or "dúvida" in x for x in t.dados.get("travas", [])):
        out.append(("subiu por segurança", False))
    out.append((fila.ORIGENS.get(t.origem, t.origem), False))
    return out


# ------------------------------------------------------------------ painel (atualiza sozinho)
@st.fragment(run_every=3 if SIM else 10)
def painel():
    con = fila.conectar()
    fila.passo_simulacao(con)
    if not fila.simulando(con):
        # Leitura automática da pasta de anamneses (poucos PDFs por vez, para a tela não travar)
        r = fila.ler_pasta_anamneses(triador, con=con, limite=1 if servicos.llm_ok() else 5)
        if r["novos"] or r["repetidos"] or r["problemas"]:
            st.session_state.fila_auto = r
    # ROMEO (se conectado): anamneses novas entram na fila; devoluções pendentes são reenviadas
    rr = romeo.sincronizar(triador, con, limite=1 if servicos.llm_ok() else 5)
    if rr:
        st.session_state.fila_romeo = rr
    ag = fila.agora(con)
    sim = fila.simulando(con)
    ordem = fila.fila_ordenada(con, ag)
    bx = fila.boxes(con)
    auto = fila.boxes_automaticos(con)
    extra = ""
    if sim:
        c = fila.config_sim(con)
        extra = (f"1 minuto real = {c.get('fator', 1):g} minutos da fila · faltam chegar "
                 f"{fila.restam_chegar(con)} de {c.get('total', 0)}")
    ui.relogio_fila(ag.strftime("%H:%M"), sim, extra)

    estourados = [t for t in ordem if t.estourou(ag)]
    ajuda = [t for t in bx.values() if t and t.ajuda]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Na fila", len(ordem))
    k2.metric("Tempo estourado", len(estourados),
              help="Estes pacientes precisam ser reavaliados: a dor pode ter piorado.")
    k3.metric("Boxes livres", sum(1 for t in bx.values() if t is None), help=f"De {fila.N_BOXES} boxes.")
    k4.metric("Pedidos de ajuda", len(ajuda), help="Atendentes que chamaram a professora. A fila não para.")

    vermelhos = [t for t in ordem if t.cor == "vermelho"]
    aberto = fila.box_emergencia_aberto(con, bx, ordem)
    if aberto:
        ui.atencao(f"<b>Box {fila.BOX_EMERGENCIA} de emergência ABERTO:</b> todos os outros boxes estão ocupados e há "
                   "paciente Vermelho esperando. Chame-o pelo box de emergência agora.", rotulo="Emergência")
    elif vermelhos:
        ui.atencao("Paciente <b>Vermelho</b> na fila (" + ", ".join(ui.esc(t.senha) for t in vermelhos)
                   + "): atendimento imediato. Chame o supervisor e o primeiro box livre.", rotulo="Emergência")
    if estourados:
        ui.mini_aviso("relogio", "<b>Espera estourada:</b> " + ", ".join(
            f"{ui.esc(t.senha)} ({ui.esc(t.cor.capitalize())}, {ui.esc(fila.texto_tempo(t, ag))})" for t in estourados[:6])
            + ". Reavalie esses pacientes (dor, inchaço, febre) e reclassifique no box se mudou.")
    for t in ajuda:
        c1, c2 = st.columns([4, 1])
        ui.mini_aviso("ajuda", f"<b>Box {t.box} pediu ajuda</b> com o paciente {ui.esc(t.senha)} "
                      f"({ui.esc(t.cor.capitalize())}).", alvo=c1)
        c2.button("Ajuda atendida", key=f"aj_ok_{t.id}", on_click=fila.ajuda_atendida, args=(t.id,),
                  use_container_width=True)

    itens = []
    for b, t in bx.items():
        if t is None:
            itens.append({"box": b, "auto": b in auto, "reservado": b == fila.BOX_EMERGENCIA,
                          "aberto": b == fila.BOX_EMERGENCIA and aberto})
            continue
        if t.estado == "em_atendimento":
            det = f"há {int((ag - t.inicio_em).total_seconds() // 60)} min"
        else:
            det = "a caminho"
        itens.append({"box": b, "senha": t.senha, "cor": t.cor, "estado": fila.ESTADOS[t.estado], "detalhe": det,
                      "ajuda": t.ajuda, "auto": b in auto})
    ui.cartoes_boxes(itens)
    cols = st.columns(fila.N_BOXES)
    for i, (b, t) in enumerate(bx.items()):
        if b == fila.BOX_EMERGENCIA and t is None and b not in auto:
            if cols[i].button("Chamar agora" if aberto else f"Box {b} fechado", key=f"ir_box_{b}",
                              use_container_width=True, type="primary" if aberto else "secondary",
                              disabled=not aberto, icon=":material/emergency:",
                              help="Reservado para emergência: só abre com Vermelho esperando e os outros boxes ocupados"):
                try:
                    fila.chamar_proximo(b, con)
                except fila.FilaErro as ex:
                    st.session_state.box_erro = str(ex)
                ir_para_box(b)
        elif b in auto:
            if cols[i].button(f"Ver box {b}", key=f"ir_box_{b}", use_container_width=True,
                              icon=":material/visibility:", help="Box automático da simulação: só leitura"):
                ir_para_box(b)
        elif t is None:
            if cols[i].button(f"Chamar p/ box {b}", key=f"ir_box_{b}", use_container_width=True,
                              type="primary" if ordem else "secondary", disabled=not ordem,
                              icon=":material/campaign:",
                              help="Chama o primeiro da fila para este box e abre a ficha dele"):
                try:
                    fila.chamar_proximo(b, con)
                except fila.FilaErro as ex:
                    st.session_state.box_erro = str(ex)
                ir_para_box(b)
        elif cols[i].button(f"Abrir box {b}", key=f"ir_box_{b}", use_container_width=True,
                            icon=":material/desktop_windows:", help="Ficha do paciente que está neste box"):
            ir_para_box(b)

    ui.titulo_cartao("fila", "Ordem de chamada",
                     "Vermelho fura a fila; os outros, pelo tempo que falta até estourar o limite da cor")
    ui.lista_fila([{"pos": i + 1, "senha": t.senha, "cor": t.cor, "resumo": t.resumo(),
                    "tempo": fila.texto_tempo(t, ag), "espera": fila.texto_espera(t, ag),
                    "estourou": t.estourou(ag), "selos": selos(t)} for i, t in enumerate(ordem)])
    if ordem:
        with st.expander("Paciente foi embora antes de ser chamado"):
            c1, c2 = st.columns([3, 1])
            escolha = c1.selectbox("Paciente", [t.id for t in ordem], key="embora_sel",
                                   format_func=lambda i: next(f"{t.senha} · {t.cor.capitalize()} · {t.resumo(60)}"
                                                              for t in ordem if t.id == i),
                                   label_visibility="collapsed")
            if c2.button("Marcar que desistiu", use_container_width=True, key="embora_btn"):
                fila.encerrar(escolha, "desistiu", con=con)
                st.rerun(scope="fragment")
    fim = fila.finalizados_hoje(con)
    if fim:
        st.caption(f"Hoje: {sum(1 for t in fim if t.estado == 'finalizado')} finalizados, "
                   f"{sum(1 for t in fim if t.estado == 'encaminhado')} encaminhados, "
                   f"{sum(1 for t in fim if t.estado == 'desistiu')} desistências.")


painel()


# ------------------------------------------------------------------ chegada de pacientes
def _pdfs_para_fila():
    arqs = st.session_state.get("fila_pdfs") or []
    novos, repetidos, problemas = [], [], []
    for a in arqs:
        try:
            e = fila.entrada_do_pdf(a.getvalue())
        except Exception as ex:
            problemas.append(f"{a.name}: {ex}")
            continue
        t = fila.triar_e_adicionar(triador, e, "lote")
        (novos if t else repetidos).append(t.senha if t else a.name)
    st.session_state.fila_msg = (novos, repetidos, problemas)


def _digitado_para_fila():
    texto = (st.session_state.get("fila_relato") or "").strip()
    if len(texto.split()) < 3:
        st.session_state.fila_msg = ([], [], ["Escreva o relato do paciente (pelo menos uma frase)."])
        return
    idade = st.session_state.get("fila_idade") or None
    e = {"relato": texto, "texto_triagem": texto, "itens": None, "idade": idade, "sexo": "", "queixa": texto,
         "detalhes": "", "ref": fila.ref_texto(texto)}
    t = fila.triar_e_adicionar(triador, e, "recepcao")
    st.session_state.fila_relato = ""
    st.session_state.fila_idade = None
    st.session_state.fila_msg = ([t.senha], [], [])


with st.container(key="card_fila_chegada"):
    ui.titulo_cartao("pessoas", "Chegada de pacientes",
                     "A anamnese entra, a CamIA classifica e o paciente já cai na fila" +
                     (" (entra na simulação)" if SIM else ""))
    msg = st.session_state.pop("fila_msg", None)
    if msg:
        novos, repetidos, problemas = msg
        if novos:
            st.success(f"Na fila: {', '.join(novos)}.")
        if repetidos:
            st.info(f"Já estavam na fila (não entraram de novo): {', '.join(repetidos)}.")
        for p in problemas:
            st.warning(p)
    if romeo.ligado(con):
        _rr = st.session_state.get("fila_romeo") or {}
        st.caption("**ROMEO conectado:** as anamneses novas do ROMEO entram na fila sozinhas, só com o código do "
                   "caso (sem nome nem CPF). Veja a página Integração ROMEO."
                   + (f" Último aviso: ROMEO não respondeu ({_rr['erro']}); a pasta de anamneses continua "
                      "valendo." if _rr.get("erro") else ""))
    t2, t1, t3 = st.tabs(["Pasta de anamneses", "Enviar PDFs", "Digitar o relato"])
    with t1:
        st.file_uploader("Uma ou várias 'Impressão de Anamnese' (PDF)", type=["pdf"], accept_multiple_files=True,
                         key="fila_pdfs", help="Lidos só em memória. Nome, documentos e datas são descartados.")
        st.button("Classificar e pôr na fila", type="primary", icon=":material/playlist_add:",
                  on_click=_pdfs_para_fila, disabled=not st.session_state.get("fila_pdfs"), key="fila_pdfs_btn")
        if servicos.llm_ok():
            st.caption("Com a IA local ligada, cada PDF leva alguns segundos para ser classificado.")
    with t2:
        pasta = pastas.obter("anamneses")
        n = pastas.n_pdfs(pasta) or 0
        st.markdown(f"Solte os PDFs em `{pasta}`. A CamIA **lê sozinha a cada 10 segundos**, classifica e põe "
                    f"na fila. Esperando agora: **{n}**." + (" Durante a simulação a leitura automática fica "
                                                            "pausada." if SIM else ""))
        auto = st.session_state.get("fila_auto")
        if auto:
            partes = []
            if auto["novos"]:
                partes.append(f"na fila: {', '.join(auto['novos'])}")
            if auto["repetidos"]:
                partes.append(f"{len(auto['repetidos'])} repetido(s) (já estiveram na fila)")
            if auto["problemas"]:
                partes.append(f"{len(auto['problemas'])} ilegível(is)")
            st.caption("Última leitura automática: " + "; ".join(partes) + ".")
        if st.button("Ler a pasta agora", icon=":material/folder_open:", disabled=n == 0 or SIM, key="fila_pasta_btn"):
            with st.spinner("Classificando..."):
                r = fila.ler_pasta_anamneses(triador)
            st.session_state.fila_msg = (r["novos"], r["repetidos"], r["problemas"])
            st.rerun()
        st.caption("Lidos vão para lidos/. Repetidos ou ilegíveis vão para com_problema/ e não entram duas vezes. "
                   "Para usar outra pasta do seu computador: Administração > Pastas.")
    with t3:
        st.text_area("Relato do paciente", key="fila_relato", height=110,
                     placeholder="Ex.: Dor forte no dente de trás há 2 dias, não dormiu, rosto começou a inchar.")
        c1, c2 = st.columns([1, 2])
        c1.number_input("Idade (opcional)", 0, 110, step=1, key="fila_idade", value=None)
        c2.write("")
        c2.button("Classificar e pôr na fila", type="primary", icon=":material/playlist_add:",
                  on_click=_digitado_para_fila, use_container_width=True, key="fila_txt_btn")
        st.caption("Para falar (voz) ou usar as perguntas rápidas, use a página Triagem avulsa e clique em "
                   "**Pôr na fila** depois de classificar.")


# ------------------------------------------------------------------ simulação para a demo
with st.container(key="card_fila_sim"):
    ui.titulo_cartao("medidor", "Modo simulação", "Para a apresentação: pacientes chegam sozinhos e o relógio "
                                                  "anda mais rápido. Nada vai para a base de casos.")
    if SIM:
        c = fila.config_sim(con)
        fonte = "anamneses da pasta" if c.get("fonte") == "pdfs" else "casos fictícios de exemplo"
        st.markdown(f"**Simulação ligada** com {c.get('total', 0)} {fonte}. Chega um paciente a cada "
                    f"{c.get('intervalo_seg')} s; 1 minuto real = {c.get('fator'):g} minutos da fila; "
                    f"boxes automáticos: {', '.join(map(str, fila.boxes_automaticos(con))) or 'nenhum'}. "
                    f"Apresente pelo **box {fila.box_apresentacao()}**.")
        if st.button("Parar e apagar a simulação", icon=":material/stop_circle:", key="sim_parar"):
            fila.limpar_simulacao(con)
            st.rerun()
    else:
        f = fila.fontes_simulacao()
        if f["usa_pdfs"]:
            st.markdown(f"Vai usar as **{len(f['pdfs'])} anamneses em PDF** da pasta de anamneses "
                        f"(`{f['pasta']}`, primeiro as de lidos/; até 30). Nada é movido e nada vai para a base.")
        else:
            st.markdown(f"Nenhum PDF em `{f['pasta']}` (nem em lidos/). A simulação usa os PDFs da pasta de "
                        "anamneses, sem mover nada; sem eles, usa os 5 casos fictícios do modo demonstração.")
        c1, c2, c3 = st.columns(3)
        intervalo = c1.slider("Chega um paciente a cada (segundos)", 3, 30, 8, key="sim_intervalo")
        fator = c2.slider("Velocidade do relógio (x)", 1, 30, 10, key="sim_fator",
                          help="10 = cada minuto real vale 10 minutos na fila. Assim dá para ver um Laranja "
                               "estourar os 10 minutos durante a apresentação.")
        n_auto = c3.slider("Boxes automáticos", 0, fila.N_BOXES - 2, fila.N_BOXES - 2, key="sim_auto",
                           help="Os boxes do fim atendem sozinhos (15 a 35 min da fila por paciente). "
                                f"O box {fila.box_apresentacao()} fica sempre com você; o box {fila.BOX_EMERGENCIA} "
                                f"(emergência) abre sozinho quando chega um Vermelho e os outros estão ocupados.")
        if st.button("Iniciar simulação", type="primary", icon=":material/play_arrow:", key="sim_iniciar"):
            with st.spinner("Lendo e classificando as anamneses..."):
                r = fila.iniciar_simulacao(triador, intervalo_seg=intervalo, fator=fator, boxes_auto=n_auto)
            for p in r["problemas"]:
                st.warning(p)
            st.rerun()
        st.caption("Na simulação a classificação usa os casos de referência e as regras, sem a IA local, para "
                   "não travar a apresentação. A fila real fica guardada e volta quando a simulação para.")

ui.rodape("A fila é decidida pela CamIA; o atendente do box confirma ou reclassifica com motivo, e pode pedir "
          "ajuda à professora. Tudo fica neste computador.")
