"""
Página Box: a tela do atendente de um dos 5 boxes.

A jornada do paciente na CamIA é  Fila -> Box -> Atendimento.

  Box livre        -> "Chamar próximo" (o paciente fica travado para este box)
  Paciente no box  -> a MESMA ficha da Triagem (cor, confiança, por quê, o que
                      mudaria a cor, destino, o que pesou no relato, casos
                      parecidos, hipóteses e próximos passos)
     passo 1  dizer quem está atendendo (nome lembrado no box) e conferir a
              cor: confirmar ou reclassificar (motivo obrigatório);
              pedir ajuda à professora a qualquer momento (a fila não para)
     passo 2  abrir o atendimento (só depois do passo 1)
     passo 3  encerrar e liberar o box

Cada computador pode abrir o seu box pelo endereço ...?box=3 (guarde nos
favoritos). A página se atualiza sozinha quando um paciente é chamado para o
box. Na simulação, os boxes automáticos mostram o caso só para leitura.
"""

from __future__ import annotations

import streamlit as st

import classificacao
import fila
import servicos
import triagem
import ui
from ficha_triagem import Ficha

ui.aplicar_estilo()
ui.css_fila()
st.markdown("""<style>
.st-key-box_urg { background:#FFFFFF; border-radius:var(--raio); box-shadow:var(--sombra);
  border:1px solid rgba(203,234,240,.9); padding:22px 24px 20px; }
.cm-passos { display:flex; gap:8px; flex-wrap:wrap; margin:2px 0 4px; }
.cm-passos span { border-radius:999px; padding:5px 14px; font-size:.86rem; font-weight:600; background:#FFFFFF;
  border:1px solid var(--linha); color:var(--tinta-3); }
.cm-passos span.feito { background:#E6F4F7; color:#0B6F81; border-color:#9FD3DD; }
.cm-passos span.atual { background:#0B6F81; color:#FFFFFF; border-color:#0B6F81; }
</style>""", unsafe_allow_html=True)

triador, _ = servicos.obter_triador()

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
                     "Chame o próximo, confira a classificação e abra o atendimento. A fila é da CamIA; "
                     "a decisão no box é sua.")
c2.segmented_control("Este computador é o box", list(range(1, fila.N_BOXES + 1)), key="box_sel",
                     on_change=trocar_box, format_func=lambda b: f"Box {b}")
BOX = st.session_state.box_atual

con = fila.conectar()
SIM = fila.simulando(con)
AUTO = BOX in fila.boxes_automaticos(con)


def erro(ex: Exception):
    st.session_state.box_erro = str(ex)


def acao(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except fila.FilaErro as ex:
        erro(ex)


def ficha_de(t: fila.Ticket) -> Ficha:
    """Uma ficha por paciente (e por cor), guardada na sessão para não recalcular a cada clique."""
    chave = (t.id, t.cor, BOX)
    f = st.session_state.get("_ficha_cache")
    if not f or f[0] != chave:
        st.session_state._ficha_cache = (chave, Ficha(t, triador))
    return st.session_state._ficha_cache[1]


def passos(t: fila.Ticket):
    etapas = [("1 · Conferir a cor", t.confirmado), ("2 · Atendimento", t.estado == "em_atendimento"),
              ("3 · Encerrar", False)]
    if t.romeo_codigo:
        etapas.append(("4 · Volta ao ROMEO", False))
    atual = 0 if not t.confirmado else (1 if t.estado == "chamado" else 2)
    html = "".join(f'<span class="{"atual" if i == atual else ("feito" if feito else "")}">{rot}</span>'
                   for i, (rot, feito) in enumerate(etapas))
    ui.md(f'<div class="cm-passos">{html}</div>')


def cabecalho_paciente(t: fila.Ticket, ag):
    d = t.dados
    extra = [f"{d['idade']} anos"] if d.get("idade") else []
    if d.get("sexo"):
        extra.append({"F": "feminino", "M": "masculino"}.get(d["sexo"], d["sexo"]))
    extra += [f"chegou às {t.chegada:%H:%M}", f"esperou {fila.texto_espera(t, ag)}",
              fila.ESTADOS[t.estado].lower(), classificacao.linha_tempo(classificacao.nivel_por_cor(t.cor), False)]
    if t.romeo_codigo:
        extra.append(f"caso ROMEO {t.romeo_codigo}" + (" (fictício)" if t.so_demonstracao else ""))
    ui.paciente_no_box(t.senha, t.cor, " · ".join(x for x in extra if x))


def ficha_completa(t: fila.Ticket, ag, so_leitura: bool = False):
    f = ficha_de(t)
    cabecalho_paciente(t, ag)
    if not so_leitura:
        passos(t)
    esq, dir_ = st.columns([1.12, 1], gap="medium")
    with esq:
        f.cartao_relato()
        if not so_leitura:
            decisao(t)
            acoes(t)
        f.cartao_passos()
    with dir_:
        f.cartao_classificacao()
        f.cartao_casos()
        f.cartao_hipoteses()


# ------------------------------------------------------------------ decisão e ações
def nome_clinico(t: fila.Ticket) -> str:
    """Quem pega o paciente escolhe o nome na lista da equipe (cadastrada na
    Administração, para os relatórios não terem o mesmo nome escrito de jeitos
    diferentes). O nome fica lembrado neste box."""
    if t.simulacao:
        return t.clinico or "simulação"
    chave = f"clinico_box_{BOX}"
    opcoes = fila.clinicos(con)
    lembrado = st.session_state.get(chave, "")
    if not t.clinico and lembrado in opcoes:
        t = fila.definir_clinico(t.id, lembrado, con)
    nome = t.clinico
    if not opcoes and not nome and t.so_demonstracao:
        # Paciente fictício (ex.: ROMEO simulado): a demo não pode parar por falta de equipe cadastrada.
        t = fila.definir_clinico(t.id, "Demonstração", con)
        return t.clinico
    if not opcoes and not nome:
        ui.mini_aviso("pessoas", "Ainda não há equipe cadastrada. Peça à professora para cadastrar os nomes em "
                                 "<b>Administração › 10 · Equipe</b>.")
        return ""
    if nome and nome not in opcoes:
        opcoes.insert(0, nome)

    def _mudou():
        novo = st.session_state.get(f"clinico_sel_{t.id}") or ""
        if novo:
            try:
                fila.definir_clinico(t.id, novo)
                st.session_state[chave] = novo
            except fila.FilaErro as ex:
                erro(ex)

    st.selectbox("Quem está atendendo", opcoes, index=opcoes.index(nome) if nome in opcoes else None,
                 placeholder="Escolha o seu nome", key=f"clinico_sel_{t.id}", on_change=_mudou,
                 help="A lista é a equipe cadastrada na Administração. Fica lembrado neste box. A professora "
                      "acompanha a evolução de cada um. Os nomes ficam só neste computador.")
    return nome


def ia_insegura(t: fila.Ticket) -> list[str]:
    """Motivos da confiança BAIXA (lista vazia se a confiança não é baixa).
    Sinal de emergência já tem o próprio aviso (chamar o supervisor agora)."""
    try:
        s = ficha_de(t).s
    except Exception:
        return []
    det = s.confianca_detalhe or {}
    if (det.get("nivel") or s.confianca) != "baixa":
        return []
    fortes = [m["texto"] for m in det.get("motivos", []) if m.get("peso") == "forte"]
    return fortes or ["A evidência para esta cor é fraca."]


def decisao(t: fila.Ticket):
    with st.container(key="card_box_decisao"):
        ui.titulo_cartao("decisao", "Sua decisão", "Passo 1: confirme a cor ou reclassifique com um motivo curto", "03")
        quem = nome_clinico(t)
        insegura = ia_insegura(t)
        destacar = bool(insegura) and not t.ajuda and not t.confirmado and not fila.ja_pediu_ajuda(t.id, con)
        if destacar:
            ui.ia_pede_ajuda("Antes de confirmar a cor, <b>peça ajuda à professora</b>. Motivos:", insegura)
            with st.container(key="box_ajuda_destaque"):
                st.button("Pedir ajuda à professora", icon=":material/support_agent:", use_container_width=True,
                          on_click=acao, args=(fila.pedir_ajuda, t.id, BOX), kwargs={"sugerido_pela_ia": True},
                          key="box_ajuda_ia", help="Avisa a professora pela tela da Fila. A fila continua andando.")
        if t.confirmado:
            st.success(f"Cor {triagem.ROTULO[t.cor]} conferida no box.")
        else:
            st.button(f"Confirmar {triagem.ROTULO[t.cor]}", type="secondary" if destacar else "primary", icon=":material/check:",
                      use_container_width=True, on_click=acao, args=(fila.confirmar, t.id, BOX), key="box_confirmar",
                      disabled=not quem)
            if not quem:
                st.caption("Escolha o seu nome para conferir a cor.")

        def _reclassificar():
            try:
                fila.reclassificar(t.id, st.session_state[f"recl_cor_{t.id}"], st.session_state[f"recl_mot_{t.id}"], BOX)
                st.session_state[f"recl_mot_{t.id}"] = ""
            except fila.FilaErro as ex:
                erro(ex)

        with st.expander("Reclassificar", expanded=not t.confirmado and t.conferir, icon=":material/swap_vert:"):
            st.radio("Nova cor", [c for c in triagem.CORES if c != t.cor], horizontal=True, key=f"recl_cor_{t.id}",
                     format_func=lambda c: triagem.ROTULO[c])
            st.text_input("Motivo (obrigatório, sem nome do paciente)", key=f"recl_mot_{t.id}",
                          placeholder="Ex.: ao exame, inchaço endurecido e trismo")
            st.button("Reclassificar", icon=":material/swap_vert:", key="box_recl", on_click=_reclassificar,
                      disabled=not quem)
            st.caption("Fica registrado (IA disse X, box mudou para Y porque...). A decisão é sua; para entrar no "
                       "treino da CamIA, a professora faz o checkout depois, na Administração.")
        if destacar:
            pass        # o botão já está em destaque lá em cima
        elif t.ajuda:
            ui.mini_aviso("ajuda", f"<b>Ajuda pedida</b> às {t.ajuda_em:%H:%M}. A professora vê o pedido na Fila.")
            st.button("A professora já veio", on_click=fila.ajuda_atendida, args=(t.id,), key="box_aj_ok")
        else:
            st.button("Pedir ajuda à professora", icon=":material/support_agent:", use_container_width=True,
                      on_click=acao, args=(fila.pedir_ajuda, t.id, BOX), key="box_ajuda",
                      help="Avisa a professora pela tela da Fila. A fila continua andando.")


def abrir_atendimento(t: fila.Ticket):
    f = ficha_de(t)
    try:
        t = fila.iniciar(t.id, BOX)
    except fila.FilaErro as ex:
        erro(ex)
        st.rerun()
    if t.atendimento_codigo:
        for k in [k for k in st.session_state if str(k).startswith("at_")]:
            del st.session_state[k]
        st.session_state.at_codigo = t.atendimento_codigo
    else:
        st.session_state.atendimento_origem = {**fila.origem_atendimento(t, con),
                                               "destino": f.destino()["rotulo"],
                                               "hipoteses": [h.nome for h in f.hipoteses],
                                               "palavras_chave": [x["rotulo"] for x in f.chaves]}
    st.switch_page("telas/atendimento.py")


def encerrar(tid: int, desfecho: str):
    """Encerra no box. Se o paciente veio do ROMEO, avisa se a devolução foi ou ficou pendente."""
    t = fila.carregar(tid)          # callback: sem o `con` da página (outra thread)
    try:
        fila.encerrar(tid, desfecho, BOX)
    except fila.FilaErro as ex:
        erro(ex)
        return
    if t and t.romeo_codigo:
        import romeo
        pend = any(p["ticket_id"] == tid for p in romeo.pendentes())
        st.session_state.box_romeo_msg = (t.senha, t.romeo_codigo, pend)


def acoes(t: fila.Ticket):
    with st.container(key="card_box_acoes"):
        if t.estado == "chamado":
            ui.titulo_cartao("rota", "Atendimento", "Passo 2: depois de conferir a cor, abra o atendimento", "04")
            if st.button("Abrir atendimento", type="primary", icon=":material/stethoscope:", use_container_width=True,
                         key="box_abrir_at", disabled=not t.confirmado,
                         help="Informações clínicas, procedimentos, complicação, conduta e retorno."):
                abrir_atendimento(t)
            if not t.confirmado:
                st.caption("Confirme ou reclassifique a cor primeiro (passo 1).")
            b1, b2 = st.columns(2)
            b1.button("Não veio: devolver à fila", use_container_width=True, on_click=acao,
                      args=(fila.devolver, t.id, BOX), key="box_devolver",
                      help="Volta para a fila no mesmo lugar (a hora de chegada não muda).")
            b2.button("Foi embora", use_container_width=True, on_click=encerrar,
                      args=(t.id, "desistiu"), key="box_desistiu")
        else:
            ui.titulo_cartao("rota", "Atendimento em andamento", f"Começou às {t.inicio_em:%H:%M}", "04")
            if st.button("Voltar à ficha de atendimento", type="primary", icon=":material/stethoscope:",
                         use_container_width=True, key="box_ficha"):
                abrir_atendimento(t)
            if t.atendimento_codigo:
                st.caption(f"Ficha {t.atendimento_codigo} ligada a este paciente.")
            ui.md("<p style='margin:14px 0 4px'><b>Passo 3: encerrar.</b> Quando terminar:</p>")
            desfecho = st.radio("Como terminou", list(fila.FINAIS), format_func=fila.FINAIS.get, horizontal=True,
                                key=f"box_desfecho_{t.id}")
            st.button("Encerrar e liberar o box", icon=":material/logout:", use_container_width=True,
                      on_click=encerrar, args=(t.id, desfecho), key="box_encerrar")
            if t.romeo_codigo:
                st.caption(f"Paciente do ROMEO (caso {t.romeo_codigo}). Ao encerrar, a cor, o seu ajuste com o "
                           "motivo, os procedimentos e os medicamentos voltam ao prontuário dele no ROMEO, pelo "
                           "código. Paciente fictício: não entra no treino." if t.so_demonstracao else
                           f"Paciente do ROMEO (caso {t.romeo_codigo}). Ao encerrar, o resultado volta ao "
                           "prontuário dele no ROMEO, pelo código, e vai para a pasta de treino.")
            else:
                st.caption("Ao encerrar, tudo o que foi feito (triagem da IA, sua decisão com o motivo, o atendimento "
                           "com os medicamentos) vai para a pasta de treino. Entra no treino depois do checkout da "
                           "professora.")


# ------------------------------------------------------------------ tela
if st.session_state.get("box_erro"):
    st.error(st.session_state.pop("box_erro"))
_rm = st.session_state.get("box_romeo_msg")
if _rm and fila.boxes(con).get(BOX) is not None:      # já chamou outro paciente: o aviso some
    st.session_state.pop("box_romeo_msg", None)
    _rm = None
if _rm:
    _senha, _cod, _pend = _rm
    _c1, _c2 = st.columns([3, 1])
    if _pend:
        ui.mini_aviso("rota", f"<b>{ui.esc(_senha)} encerrado.</b> O ROMEO não respondeu: a devolução do caso "
                      f"{ui.esc(_cod)} ficou guardada e será reenviada sozinha quando ele voltar.", alvo=_c1)
    else:
        ui.mini_aviso("rota", f"<b>{ui.esc(_senha)} encerrado e devolvido ao ROMEO</b> (caso {ui.esc(_cod)}): cor, "
                      "ajuste, procedimentos e medicamentos já estão no prontuário do paciente.", alvo=_c1)
    if _c2.button("Ver no prontuário", icon=":material/sync_alt:", use_container_width=True):
        st.session_state.pop("box_romeo_msg", None)
        st.switch_page("telas/romeo.py")

if AUTO:
    @st.fragment(run_every=4)
    def automatico():
        con = fila.conectar()
        fila.passo_simulacao(con)
        ag = fila.agora(con)
        ui.relogio_fila(ag.strftime("%H:%M"), True)
        ui.mini_aviso("box", f"Na simulação o box {BOX} é <b>automático</b>: atende sozinho. Você vê o caso, mas "
                      f"não mexe. Para apresentar, use o box {fila.box_apresentacao()}."
                      + (f" O box {BOX} é o de emergência: abre sozinho quando chega um Vermelho e os outros "
                         "estão ocupados." if BOX == fila.BOX_EMERGENCIA else ""))
        t = fila.boxes(con).get(BOX)
        if t is None:
            ui.mini_aviso("fila", "Box livre: chama o próximo em instantes.")
        else:
            ficha_completa(t, ag, so_leitura=True)

    automatico()
    st.stop()

ag = fila.agora(con)
if SIM:
    ui.relogio_fila(ag.strftime("%H:%M"), True)
t = fila.boxes(con).get(BOX)

if t is None:
    @st.fragment(run_every=4)
    def livre():
        con = fila.conectar()
        ag = fila.agora(con)
        # Alguém chamou um paciente para este box (na Fila ou em outra aba): mostra a ficha
        if fila.boxes(con).get(BOX):
            st.rerun()
        ordem = fila.fila_ordenada(con, ag)
        if BOX == fila.BOX_EMERGENCIA and not fila.box_emergencia_aberto(con, ordem=ordem):
            with st.container(key="card_box_livre"):
                ui.titulo_cartao("cadeado", f"Box {BOX}: reservado para emergência",
                                 "Fica fechado. Abre só quando chega um paciente Vermelho e todos os outros boxes "
                                 "estão ocupados. Esta tela se atualiza sozinha.")
                ui.mini_aviso("fila", f"Agora: {len(ordem)} paciente(s) na fila, "
                              f"{sum(1 for x in ordem if x.cor == 'vermelho')} Vermelho(s).")
            return
        with st.container(key="card_box_livre"):
            ui.titulo_cartao("fila", "Box livre", f"{len(ordem)} paciente(s) esperando. Chame o próximo para ver "
                                                  "a ficha com a classificação.")
            if BOX == fila.BOX_EMERGENCIA:
                ui.atencao("Todos os outros boxes estão ocupados e há paciente Vermelho esperando. Chame agora.",
                           rotulo="Box de emergência aberto")
            if ordem:
                prox = next(x for x in ordem if x.cor == "vermelho") if BOX == fila.BOX_EMERGENCIA else ordem[0]
                if st.button(f"Chamar próximo: {prox.senha} ({prox.cor.capitalize()})", type="primary",
                             icon=":material/campaign:", use_container_width=True, key="chamar_prox"):
                    acao(fila.chamar_proximo, BOX)
                    st.rerun()          # a página inteira: mostra a ficha do paciente chamado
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

    livre()
    ui.rodape("Ao chamar, o paciente fica travado para este box: nenhum outro box consegue chamá-lo.")
    st.stop()

ficha_completa(t, ag)
ui.rodape("A CamIA decide a fila; no box, quem decide é você. Na dúvida, peça ajuda à professora.")
