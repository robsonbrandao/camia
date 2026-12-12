"""
Página Box: a tela do atendente de um dos 5 boxes.

  Box livre       -> "Chamar próximo" (o paciente fica travado para este box)
  Paciente chamado -> confere a cor da IA: confirma, reclassifica (motivo
                      obrigatório) ou pede ajuda à professora; "Iniciar"
                      ou "Não veio: devolver à fila"
  Em atendimento  -> abre a ficha de Atendimento (página que já existe) e,
                      no fim, encerra (finalizado, encaminhado ou desistiu)

Cada computador pode abrir o seu box pelo endereço ...?box=3 (guarde nos favoritos).
"""

from __future__ import annotations

import streamlit as st

import classificacao
import fila
import triagem
import ui

ui.aplicar_estilo()
ui.css_fila()

# ------------------------------------------------------------------ qual box
qp = st.query_params.get("box")
if qp and qp.isdigit() and 1 <= int(qp) <= fila.N_BOXES:
    st.session_state.box_atual = int(qp)
st.session_state.setdefault("box_atual", 1)


def trocar_box():
    b = st.session_state.box_sel
    if b:
        st.session_state.box_atual = b
        st.query_params["box"] = str(b)


st.session_state.box_sel = st.session_state.box_atual
c1, c2 = st.columns([3, 2])
with c1:
    ui.titulo_pagina("box", f"Box {st.session_state.box_atual}",
                     "Chame o próximo, confira a cor e atenda. A fila é da CamIA; a decisão no box é sua.")
c2.segmented_control("Este computador é o box", list(range(1, fila.N_BOXES + 1)), key="box_sel",
                     on_change=trocar_box, format_func=lambda b: f"Box {b}")
BOX = st.session_state.box_atual

con = fila.conectar()
ag = fila.agora(con)
if fila.simulando(con):
    ui.relogio_fila(ag.strftime("%H:%M"), True)
    if BOX in fila.boxes_automaticos(con):
        ui.mini_aviso("box", f"Na simulação o box {BOX} é <b>automático</b>. Use o box 1 para apresentar.")
        st.stop()


def erro(ex: Exception):
    st.session_state.box_erro = str(ex)


def acao(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except fila.FilaErro as ex:
        erro(ex)


if st.session_state.get("box_erro"):
    st.error(st.session_state.pop("box_erro"))

t = fila.boxes(con).get(BOX)

# ------------------------------------------------------------------ box livre
if t is None:
    @st.fragment(run_every=5)
    def livre():
        con = fila.conectar()
        ag = fila.agora(con)
        ordem = fila.fila_ordenada(con, ag)
        with st.container(key="card_box_livre"):
            ui.titulo_cartao("fila", "Box livre", f"{len(ordem)} paciente(s) esperando")
            if ordem:
                st.button(f"Chamar próximo: {ordem[0].senha} ({ordem[0].cor.capitalize()})", type="primary",
                          icon=":material/campaign:", use_container_width=True, key="chamar_prox",
                          on_click=acao, args=(fila.chamar_proximo, BOX))
                ui.lista_fila([{"pos": i + 1, "senha": x.senha, "cor": x.cor, "resumo": x.resumo(90),
                                "tempo": fila.texto_tempo(x, ag), "espera": fila.texto_espera(x, ag),
                                "estourou": x.estourou(ag),
                                "selos": [("conferir no box", True)] if x.conferir else []}
                               for i, x in enumerate(ordem[:5])])
                with st.expander("Chamar outro paciente (ex.: o paciente já está na sua frente)"):
                    esc = st.selectbox("Paciente", [x.id for x in ordem], key="chamar_outro",
                                       format_func=lambda i: next(f"{x.senha} · {x.cor.capitalize()} · {x.resumo(60)}"
                                                                  for x in ordem if x.id == i))
                    st.caption("A ordem da fila existe por segurança: chame fora da ordem só com um bom motivo.")
                    if st.button("Chamar este paciente", key="chamar_outro_btn"):
                        acao(fila.chamar, esc, BOX)
                        st.rerun()
            else:
                ui.lista_fila([])
        # Alguém chamou para este box por outra aba: recarrega a página inteira
        if fila.boxes(con).get(BOX):
            st.rerun()

    livre()
    ui.rodape("Ao chamar, o paciente fica travado para este box: nenhum outro box consegue chamá-lo.")
    st.stop()

# ------------------------------------------------------------------ paciente no box
d = t.dados
nivel = classificacao.nivel_por_cor(t.cor)
esq, dir_ = st.columns([1.1, 1], gap="medium")
with esq, st.container(key="card_box_paciente"):
    ui.titulo_cartao("pessoas", fila.ESTADOS[t.estado],
                     f"Chegou às {t.chegada:%H:%M} · esperou {fila.texto_espera(t, ag)} · "
                     f"{fila.ORIGENS.get(t.origem, t.origem)}")
    extra = []
    if d.get("idade"):
        extra.append(f"{d['idade']} anos")
    if d.get("sexo"):
        extra.append({"F": "feminino", "M": "masculino"}.get(d["sexo"], d["sexo"]))
    extra.append(classificacao.linha_tempo(nivel, com_fonte=False))
    ui.paciente_no_box(t.senha, t.cor, " · ".join(x for x in extra if x))
    if t.cor != t.cor_ia:
        st.caption(f"A CamIA deu **{triagem.ROTULO[t.cor_ia]}**; reclassificado no box para "
                   f"**{triagem.ROTULO[t.cor]}**.")
    if d.get("alerta_vermelho"):
        ui.atencao("Sinal de emergência no relato: chame o supervisor <b>agora</b>.", rotulo="Emergência")
    if t.conferir:
        ui.mini_aviso("lupa", "<b>Conferir no box:</b> a CamIA não teve certeza ou viu um sinal de alerta. "
                      "Confirme a cor depois de examinar.")
    for x in d.get("travas", []):
        ui.mini_aviso("escudo", ui.esc(x))
    st.markdown("**Relato**")
    ui.md(f'<div class="cm-grifo">{ui.esc(t.relato()).replace(chr(10), "<br>")}</div>')
    if d.get("perguntas_rapidas"):
        st.caption("Perguntas rápidas: " + " · ".join(d["perguntas_rapidas"]))
    with st.expander("Por que a CamIA deu essa cor"):
        st.write(d.get("justificativa") or "—")
        if d.get("motivos_confianca"):
            st.markdown("**Confiança " + (d.get("confianca") or "") + ":** " + " ".join(d["motivos_confianca"]))
        st.caption(f"Método: {d.get('metodo', '')}")

with dir_, st.container(key="card_box_decisao"):
    ui.titulo_cartao("decisao", "Sua decisão", "Confirme a cor ou reclassifique com um motivo curto")
    if t.confirmado:
        st.success(f"Cor {triagem.ROTULO[t.cor]} conferida no box.")
    else:
        st.button(f"Confirmar {triagem.ROTULO[t.cor]}", type="primary", icon=":material/check:",
                  use_container_width=True, on_click=acao, args=(fila.confirmar, t.id, BOX), key="box_confirmar")
    with st.expander("Reclassificar", expanded=not t.confirmado and t.conferir, icon=":material/swap_vert:"):
        st.radio("Nova cor", [c for c in triagem.CORES if c != t.cor], horizontal=True, key=f"recl_cor_{t.id}",
                        format_func=lambda c: triagem.ROTULO[c])
        st.text_input("Motivo (obrigatório, sem nome do paciente)", key=f"recl_mot_{t.id}",
                               placeholder="Ex.: ao exame, inchaço endurecido e trismo")
        def _reclassificar():
            try:
                fila.reclassificar(t.id, st.session_state[f"recl_cor_{t.id}"], st.session_state[f"recl_mot_{t.id}"], BOX)
                st.session_state[f"recl_mot_{t.id}"] = ""
            except fila.FilaErro as ex:
                erro(ex)

        st.button("Reclassificar", icon=":material/swap_vert:", key="box_recl", on_click=_reclassificar)
        st.caption("Fica registrado (IA disse X, box mudou para Y porque...). Vai para o Painel do gestor; para "
                   "treinar a CamIA, a professora confirma a cor na Administração.")
    if t.ajuda:
        ui.mini_aviso("ajuda", f"<b>Ajuda pedida</b> às {t.ajuda_em:%H:%M}. A professora vê o pedido na Fila.")
        st.button("A professora já veio", on_click=fila.ajuda_atendida, args=(t.id,), key="box_aj_ok")
    else:
        st.button("Pedir ajuda à professora", icon=":material/support_agent:", use_container_width=True,
                  on_click=acao, args=(fila.pedir_ajuda, t.id, BOX), key="box_ajuda",
                  help="Avisa a professora pela tela da Fila. A fila continua andando.")

with dir_, st.container(key="card_box_acoes"):
    if t.estado == "chamado":
        ui.titulo_cartao("rota", "O paciente chegou?", f"Chamado às {t.chamado_em:%H:%M}")
        st.button("Paciente chegou: iniciar atendimento", type="primary", icon=":material/play_arrow:",
                  use_container_width=True, on_click=acao, args=(fila.iniciar, t.id, BOX), key="box_iniciar")
        b1, b2 = st.columns(2)
        b1.button("Não veio: devolver à fila", use_container_width=True, on_click=acao,
                  args=(fila.devolver, t.id, BOX), key="box_devolver",
                  help="Volta para a fila no mesmo lugar (a hora de chegada não muda).")
        b2.button("Foi embora", use_container_width=True, on_click=acao,
                  args=(fila.encerrar, t.id, "desistiu", BOX), key="box_desistiu")
    else:
        ui.titulo_cartao("rota", "Atendimento", f"Começou às {t.inicio_em:%H:%M}")
        if st.button("Abrir a ficha de atendimento", type="primary", icon=":material/stethoscope:",
                     use_container_width=True, key="box_ficha",
                     help="Informações clínicas, procedimentos, complicação, conduta e retorno."):
            if t.atendimento_codigo:
                for k in [k for k in st.session_state if str(k).startswith("at_")]:
                    del st.session_state[k]
                st.session_state.at_codigo = t.atendimento_codigo
            else:
                st.session_state.atendimento_origem = fila.origem_atendimento(t, con)
            st.switch_page("telas/atendimento.py")
        if t.atendimento_codigo:
            st.caption(f"Ficha {t.atendimento_codigo} ligada a este paciente.")
        desfecho = st.radio("Como terminou", list(fila.FINAIS), format_func=fila.FINAIS.get, horizontal=True,
                            key=f"box_desfecho_{t.id}")
        st.button("Encerrar e liberar o box", icon=":material/logout:", use_container_width=True,
                  on_click=acao, args=(fila.encerrar, t.id, desfecho, BOX), key="box_encerrar")
        if t.caso_codigo:
            st.caption(f"Caso {t.caso_codigo} registrado na base com a cor do box (estagiário). Só treina depois "
                       "que a professora confirmar a cor na Administração.")

ui.rodape("A CamIA decide a fila; no box, quem decide é você. Na dúvida, peça ajuda à professora.")
