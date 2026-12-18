"""
Página Atendimento: abre o atendimento depois da triagem e registra o que foi
feito (informações clínicas, procedimentos, complicação, conduta e retorno).
Exporta o resumo e os exemplos para e-SUS APS (LEDI) e RNDS (FHIR, estilo RAC).
Nada é enviado: os arquivos são exemplos não homologados.
"""

from __future__ import annotations

import datetime as dt

import streamlit as st

import atendimento as at
import classificacao
import exportar_sus
import triagem
import ui

ui.aplicar_estilo()
ui.titulo_pagina("rota", "Atendimento", "O que foi feito depois da triagem: clínica, procedimentos, "
                                         "complicação, conduta e retorno")

CAMPOS = [f for f in at.Atendimento.__dataclass_fields__]
CHAVE = "at_"


def _para_widgets(a: at.Atendimento):
    """Coloca o atendimento nos campos da tela."""
    for f in CAMPOS:
        st.session_state[CHAVE + f] = getattr(a, f)
    ini = a.data_inicio()
    st.session_state[CHAVE + "ini_data"], st.session_state[CHAVE + "ini_hora"] = ini.date(), ini.time()
    chg = a.data_chegada() or ini
    st.session_state[CHAVE + "chg_data"], st.session_state[CHAVE + "chg_hora"] = chg.date(), chg.time()
    fim = a.data_fim() if a.fim else dt.datetime.now()
    st.session_state[CHAVE + "fim_data"], st.session_state[CHAVE + "fim_hora"] = fim.date(), fim.time()
    st.session_state[CHAVE + "proc_sel"] = list(a.procedimentos)
    for s, q in a.procedimentos.items():
        st.session_state[f"{CHAVE}qtd_{s}"] = q
    st.session_state.at_codigo = a.codigo


def _dos_widgets() -> at.Atendimento:
    g = lambda f: st.session_state.get(CHAVE + f)  # noqa: E731
    a = at.carregar(st.session_state.at_codigo)
    for f in CAMPOS:
        if CHAVE + f in st.session_state and f not in ("codigo", "situacao", "demo", "caso_codigo"):
            setattr(a, f, g(f))
    a.inicio = dt.datetime.combine(g("ini_data"), g("ini_hora")).isoformat(timespec="minutes")
    if g("chg_data") and g("chg_hora"):
        a.chegada = dt.datetime.combine(g("chg_data"), g("chg_hora")).isoformat(timespec="minutes")
    a.fim = dt.datetime.combine(g("fim_data"), g("fim_hora")).isoformat(timespec="minutes")
    a.procedimentos = {s: int(st.session_state.get(f"{CHAVE}qtd_{s}", 1)) for s in (g("proc_sel") or [])}
    return a


def abrir_da_triagem(origem: dict):
    a = at.Atendimento(caso_codigo=origem.get("caso_codigo", ""), cor_triagem=origem.get("cor"),
                       demo=bool(origem.get("demo")), idade=origem.get("idade"), sexo=origem.get("sexo") or "",
                       palavras_chave=origem.get("palavras_chave", []),
                       destino_triagem=origem.get("destino", ""), hipoteses_triagem=origem.get("hipoteses", []),
                       chegada=origem.get("chegada", ""), perguntas_rapidas=origem.get("perguntas_rapidas", []),
                       papel=origem.get("papel") or "estagiario",
                       vigilancia=at.sugerir_vigilancia(origem.get("relato", "")))
    a = at.abrir(a)
    if origem.get("fila_ticket"):           # veio do box da fila: liga a ficha ao paciente da fila
        import fila
        fila.ligar_atendimento(origem["fila_ticket"], a.codigo)
    _para_widgets(a)
    st.session_state.pop("atendimento_origem", None)


# ------------------------------------------------------------------ escolher ou abrir
origem = st.session_state.get("atendimento_origem")
if origem and st.session_state.get("at_origem_usada") != origem.get("chave"):
    st.session_state.at_origem_usada = origem.get("chave")
    abrir_da_triagem(origem)

# Veio do box: botão para voltar (para encerrar e liberar o box)
_box = st.session_state.get("box_atual")
if _box and st.session_state.get("at_codigo"):
    import fila as _fila
    _t = _fila.boxes().get(_box)
    if _t is not None and _t.atendimento_codigo == st.session_state.get("at_codigo"):
        c_v1, c_v2 = st.columns([3, 1])
        _rom = (f" Veio do <b>ROMEO</b> (caso {ui.esc(_t.romeo_codigo)}): ao encerrar no box, este atendimento "
                "volta ao prontuário dele." if _t.romeo_codigo else "")
        ui.mini_aviso("box", f"Paciente <b>{ui.esc(_t.senha)}</b> do <b>box {_box}</b>. Salve a ficha e volte ao "
                      "box para encerrar e liberar o box." + _rom, alvo=c_v1)
        if c_v2.button(f"Voltar ao box {_box}", icon=":material/desktop_windows:", use_container_width=True):
            try:
                st.switch_page("telas/box.py", query_params={"box": str(_box)})
            except TypeError:
                st.switch_page("telas/box.py")

lista = at.listar()
with st.container(key="card_at_lista"):
    ui.titulo_cartao("arquivo", "Atendimentos", "Continue um atendimento aberto ou abra um novo", "01")
    c1, c2 = st.columns([3, 1])
    opcoes = {r["codigo"]: (f"{r['codigo']} · {triagem.ROTULO.get(r['cor_triagem'], 'sem cor')} · "
                            f"{'aberto' if r['situacao'] == 'aberto' else 'finalizado'} · "
                            f"{r['aberto_em'][:16].replace('T', ' ')}"
                            + (" · retorno" if r["retorno"] else "") + (" · complicação" if r["complicacao"] else "")
                            + (" · demo" if r["demo"] else ""))
              for r in lista}
    atual = st.session_state.get("at_codigo")
    st.session_state.at_escolha = atual if atual in opcoes else None
    c1.selectbox("Atendimento", list(opcoes), format_func=opcoes.get, key="at_escolha",
                 on_change=lambda: st.session_state.at_escolha and _para_widgets(at.carregar(st.session_state.at_escolha)),
                 placeholder="Nenhum atendimento selecionado", label_visibility="collapsed")
    c2.button("Novo sem triagem", icon=":material/add:", use_container_width=True,
              on_click=lambda: _para_widgets(at.abrir(at.Atendimento())))
    if not lista:
        st.caption("Ainda não há atendimentos. O caminho normal é Fila → Box: no box, confira a cor e clique em "
                   "\"Abrir atendimento\". \"Novo sem triagem\" é só para casos fora da fila.")

if not st.session_state.get("at_codigo") or not at.carregar(st.session_state.at_codigo):
    ui.rodape("O atendimento fica só neste computador e não entra no treino da cor.")
    st.stop()

a0 = at.carregar(st.session_state.at_codigo)
fechado = a0.situacao == "finalizado"
if CHAVE + "tipo_atendimento" not in st.session_state:     # voltou à página: recarrega os campos
    _para_widgets(a0)

cor_txt = triagem.ROTULO.get(a0.cor_triagem, "sem cor da triagem")
st.markdown(f"**{a0.codigo}** · caso da triagem {a0.caso_codigo or ('demonstração' if a0.demo else 'sem caso')}"
            f" · cor **{cor_txt}**"
            + (" · *demonstração*" if a0.demo else "") + (" · **finalizado**" if fechado else ""))
if a0.palavras_chave:
    ui.palavras_chave([{"rotulo": p, "tipo": "dado"} for p in a0.palavras_chave])
if a0.perguntas_rapidas:
    ui.mini_aviso("pulso", "<b>Perguntas rápidas da triagem:</b> " + ui.esc(" · ".join(a0.perguntas_rapidas)) + ".")
if a0.destino_triagem or a0.hipoteses_triagem:
    ui.mini_aviso("rota", (f"<b>Da triagem:</b> direcionamento <b>{ui.esc(a0.destino_triagem or '—')}</b>"
                           + (" · hipóteses a conferir no exame: " + ui.esc("; ".join(a0.hipoteses_triagem))
                              if a0.hipoteses_triagem else "")
                           + ". O problema avaliado abaixo é o que o exame confirmar."))

esq, dir_ = st.columns(2, gap="large")
with esq:
    with st.container(key="card_at_dados"):
        ui.titulo_cartao("pulso", "Dados do atendimento", "Tipo, local e horário", "02")
        c1, c2 = st.columns([1.5, 1])
        c1.selectbox("Tipo de atendimento", list(at.TIPO_ATENDIMENTO), format_func=at.TIPO_ATENDIMENTO.get,
                     key=CHAVE + "tipo_atendimento", disabled=fechado)
        c2.selectbox("Local", list(at.LOCAL_ATENDIMENTO), format_func=at.LOCAL_ATENDIMENTO.get,
                     key=CHAVE + "local", disabled=fechado)
        c1, c2 = st.columns(2)
        c1.date_input("Data da chegada", key=CHAVE + "chg_data", format="DD/MM/YYYY", disabled=fechado,
                      help="Quando o paciente chegou. Vem preenchida com a hora da triagem; corrija se ele "
                           "chegou antes. Serve para o Painel do gestor medir a espera.")
        c2.time_input("Hora da chegada", key=CHAVE + "chg_hora", disabled=fechado, step=300)
        c1, c2 = st.columns(2)
        c1.date_input("Data do início", key=CHAVE + "ini_data", format="DD/MM/YYYY", disabled=fechado)
        c2.time_input("Hora do início", key=CHAVE + "ini_hora", disabled=fechado, step=300)
        _chg = dt.datetime.combine(st.session_state[CHAVE + "chg_data"], st.session_state[CHAVE + "chg_hora"])
        _ini = dt.datetime.combine(st.session_state[CHAVE + "ini_data"], st.session_state[CHAVE + "ini_hora"])
        _esp = round((_ini - _chg).total_seconds() / 60)
        _max = classificacao.nivel_por_cor(a0.cor_triagem or "") or {}
        if _esp < 0:
            st.warning("O início está antes da chegada. Confira as horas.")
        else:
            st.caption(f"Espera até o início: **{_esp} min**"
                       + (f" · tempo máximo pela cor {triagem.ROTULO[a0.cor_triagem]}: "
                          f"**{_max['tempo_max_min']} min**" if _max.get("tempo_max_min") is not None else ""))
        c1, c2 = st.columns(2)
        c1.date_input("Data do fim", key=CHAVE + "fim_data", format="DD/MM/YYYY", disabled=fechado)
        c2.time_input("Hora do fim", key=CHAVE + "fim_hora", disabled=fechado, step=300)
        c1, c2, c3 = st.columns([1.3, 0.9, 1.5])
        c1.selectbox("Sexo", ["", "F", "M"], format_func={"": "Não informado", "F": "Feminino",
                                                        "M": "Masculino"}.get, key=CHAVE + "sexo", disabled=fechado)
        c2.checkbox("Gestante", key=CHAVE + "gestante", disabled=fechado or st.session_state.get(CHAVE + "sexo") == "M")
        c3.checkbox("Necessidades especiais", key=CHAVE + "necessidades_especiais", disabled=fechado)

    with st.container(key="card_at_clinica"):
        ui.titulo_cartao("marca_texto", "Informações clínicas", "Exame, diagnóstico e o que foi feito", "03")
        st.text_area("Informações clínicas", key=CHAVE + "informacoes_clinicas", height=150, disabled=fechado,
                     placeholder="Ex.: dente 36 com dor espontânea, teste de frio positivo prolongado, sem edema...",
                     help="Não escreva nome, documento ou telefone do paciente. Na exportação, nomes, datas, "
                          "telefones e números longos são mascarados.")
        st.multiselect("Problema/condição avaliado (CID-10 ou CIAP-2)", list(at.PROBLEMAS),
                       format_func=at.PROBLEMAS.get, key=CHAVE + "problemas", disabled=fechado,
                       placeholder="Escolha um ou mais")
        st.multiselect("Vigilância em saúde bucal", list(at.VIGILANCIA), format_func=at.VIGILANCIA.get,
                       key=CHAVE + "vigilancia", disabled=fechado, placeholder="Escolha um ou mais",
                       help="Pré-marcado pelo relato da triagem. Confira.")
        st.multiselect("Procedimentos realizados (SIGTAP)", list(at.PROCEDIMENTOS),
                       format_func=lambda s: f"{at.PROCEDIMENTOS[s][1]} ({s})", key=CHAVE + "proc_sel",
                       disabled=fechado, placeholder="Escolha os procedimentos")
        sel = st.session_state.get(CHAVE + "proc_sel") or []
        if sel:
            cols = st.columns(min(3, len(sel)))
            for i, s in enumerate(sel):
                por = at.PROCEDIMENTOS[s][2]
                st.session_state.setdefault(f"{CHAVE}qtd_{s}", 1)
                cols[i % len(cols)].number_input(f"{at.PROCEDIMENTOS[s][1]}" + (f" (por {por})" if por else ""),
                                                 min_value=1, max_value=at.MAX_QTD.get(por, 1),
                                                 key=f"{CHAVE}qtd_{s}", disabled=fechado or not por)
            st.text_input("Dentes (opcional)", key=CHAVE + "dentes", placeholder="Ex.: 36", disabled=fechado)
        _meds = list(dict.fromkeys(at.MEDICAMENTOS + list(st.session_state.get(CHAVE + "medicamentos") or [])))
        st.multiselect("Medicamentos (escolha na lista)", _meds, key=CHAVE + "medicamentos", disabled=fechado,
                       accept_new_options=True, placeholder="Escolha um ou mais, ou digite outro nome",
                       help="Só o nome. Escolher na lista deixa a CamIA contar depois (ex.: analgésico mais usado). "
                            "Dose e posologia vão no campo de baixo.")
        st.text_area("Posologia e orientações (opcional)", key=CHAVE + "prescricao", height=80, disabled=fechado,
                     placeholder="Ex.: dipirona 500 mg 6/6 h por 3 dias; bochecho morno")

with dir_:
    with st.container(key="card_at_complicacao"):
        ui.titulo_cartao("escudo", "Complicação", "Aconteceu alguma intercorrência?", "04")
        st.radio("Houve complicação?", [False, True], format_func=lambda x: "Sim" if x else "Não",
                 key=CHAVE + "complicacao", horizontal=True, disabled=fechado)
        if st.session_state.get(CHAVE + "complicacao"):
            st.multiselect("Qual?", at.COMPLICACOES, key=CHAVE + "complicacao_tipos", disabled=fechado,
                           placeholder="Escolha uma ou mais")
            st.text_area("Descreva", key=CHAVE + "complicacao_descricao", height=80, disabled=fechado)
            st.text_input("O que foi feito", key=CHAVE + "complicacao_conduta", disabled=fechado,
                          placeholder="Ex.: compressão com gaze e sutura; paciente estável na saída")

    with st.container(key="card_at_desfecho"):
        ui.titulo_cartao("rota", "Conduta e retorno", "Como o paciente sai", "05")
        st.radio("Precisa de retorno?", [False, True], format_func=lambda x: "Sim" if x else "Não",
                 key=CHAVE + "retorno", horizontal=True, disabled=fechado)
        if st.session_state.get(CHAVE + "retorno"):
            c1, c2 = st.columns([1, 2])
            c1.number_input("Em até quantos dias?", min_value=1, max_value=180, key=CHAVE + "retorno_dias",
                            disabled=fechado)
            ini = dt.datetime.combine(st.session_state[CHAVE + "ini_data"], st.session_state[CHAVE + "ini_hora"])
            c2.markdown(f"<br>Até **{(ini + dt.timedelta(days=int(st.session_state[CHAVE + 'retorno_dias']))):%d/%m/%Y}**",
                        unsafe_allow_html=True)
            st.text_input("Motivo do retorno", key=CHAVE + "retorno_motivo", disabled=fechado,
                          placeholder="Ex.: reavaliar e concluir tratamento endodôntico")
        st.multiselect("Conduta / desfecho", [c for c in at.CONDUTA if c != at.RETORNO],
                       format_func=at.CONDUTA.get, key=CHAVE + "conduta", disabled=fechado, placeholder="Escolha um ou mais",
                       help="\"Retorno para consulta agendada\" entra sozinho quando você marca retorno.")
        st.multiselect("Fornecimento", list(at.FORNECIMENTO), format_func=at.FORNECIMENTO.get,
                       key=CHAVE + "fornecimento", disabled=fechado,
                       placeholder="Escova, creme ou fio dental (se entregou)")
        c1, c2 = st.columns(2)
        c1.selectbox("Quem atendeu", list(at.PAPEIS), format_func=at.PAPEIS.get, key=CHAVE + "papel",
                     disabled=fechado)
        c2.selectbox("CBO do responsável", list(at.CBO), format_func=lambda c: f"{c} {at.CBO[c]}",
                     key=CHAVE + "cbo", disabled=fechado,
                     help="Estagiário não tem CBO: no e-SUS a ficha sai no nome do dentista responsável.")

    a = _dos_widgets() if not fechado else a0
    pend = exportar_sus.pendencias_ledi(a)

    with st.container(key="card_at_salvar"):
        ui.titulo_cartao("decisao", "Salvar", "Fica gravado neste computador", "06")
        if fechado:
            st.success("Atendimento finalizado. Para corrigir, reabra.")
            st.button("Reabrir para corrigir", icon=":material/edit:",
                      on_click=lambda: _para_widgets(at.reabrir(a0.codigo)))
        else:
            if pend:
                st.warning("Para a ficha do e-SUS ficar completa:\n\n" + "\n".join(f"- {p}" for p in pend))
            c1, c2 = st.columns(2)
            if c1.button("Salvar rascunho", icon=":material/save:", use_container_width=True):
                at.salvar(a)
                st.toast(f"{a.codigo} salvo.")
            c2.button("Finalizar atendimento", type="primary", icon=":material/task_alt:", use_container_width=True,
                      on_click=lambda: _para_widgets(at.salvar(_dos_widgets(), finalizar=True)))

    with st.container(key="card_at_exportar"):
        ui.titulo_cartao("baixar", "Exportar", "Resumo e exemplos para e-SUS APS e RNDS", "07")
        resumo = exportar_sus.resumo_texto(a)
        c1, c2, c3 = st.columns(3)
        c1.download_button("Resumo", resumo.encode("utf-8"), file_name=f"{a.codigo}_resumo.txt",
                           mime="text/plain", icon=":material/description:", use_container_width=True)
        c2.download_button("e-SUS APS", exportar_sus.json_bytes(exportar_sus.ficha_ledi(a)),
                           file_name=f"{a.codigo}_esus_ledi.json", mime="application/json",
                           icon=":material/data_object:", use_container_width=True)
        c3.download_button("RNDS", exportar_sus.json_bytes(exportar_sus.bundle_fhir(a)),
                           file_name=f"{a.codigo}_rnds_fhir.json", mime="application/fhir+json",
                           icon=":material/hub:", use_container_width=True)
        st.caption("Resumo em texto · e-SUS APS: ficha odontológica do LEDI (JSON) · RNDS: pacote FHIR no estilo do RAC")
        with st.expander("Ver o resumo"):
            st.code(resumo, language=None)
        st.caption("Exemplos NÃO homologados, nada é enviado. CPF/CNS, data de nascimento, CNES e município "
                   "aparecem como PREENCHER_NO_PEC. O envio real é feito pelo PEC da unidade (LEDI) e, a partir "
                   "dele, para a RNDS. Veja docs/integracao_sus.md.")

ui.rodape("O atendimento fica só neste computador, não entra no treino da cor e não guarda a identificação "
          "do paciente.")
