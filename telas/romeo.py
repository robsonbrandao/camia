"""
Página Integração ROMEO: mostra ao vivo, lado a lado, a proposta de
integração com o ROMEO (o sistema da faculdade que cadastra os pacientes).

    ROMEO (dados identificados)  |  Fronteira (o que passou)  |  CamIA (só o código)

Embaixo, o prontuário consolidado no ROMEO: o paciente com nome e CPF + o que
a CamIA devolveu, juntados pelo código do caso.

É uma DEMONSTRAÇÃO: o ROMEO de verdade ainda não tem API. Os pacientes são
fictícios (romeo_simulado.py) e não entram na base de casos nem no treino.
"""

from __future__ import annotations

import html
import json
import re

import streamlit as st

import classificacao
import fila
import romeo
import romeo_simulado as rs
import servicos
import ui

ui.aplicar_estilo()
ui.titulo_pagina("rota", "Integração ROMEO",
                 "O ROMEO continua dono do paciente. A CamIA recebe só o código do caso e o relato sem "
                 "identificação, faz a triagem e o atendimento, e devolve o resultado para o prontuário.")

st.markdown("""
<style>
.rm-cab { display:flex; align-items:center; gap:8px; font-weight:700; font-size:.95rem; padding:8px 12px;
  border-radius:10px; margin-bottom:8px; }
.rm-cab small { display:block; font-weight:400; font-size:.78rem; opacity:.85; }
.rm-cab.romeo { background:#EEF1F3; color:#2E3B40; border:1px solid #C9D2D4; }
.rm-cab.front { background:#FFFFFF; color:#3D5258; border:1px dashed #9AA8AC; }
.rm-cab.camia { background:#FDF0F5; color:#8E1748; border:1px solid #F2B6CC; }
.rm-item { border:1px solid var(--linha); border-radius:10px; padding:8px 10px; margin-bottom:6px;
  background:#FFF; font-size:.86rem; line-height:1.4; }
.rm-item .l1 { display:flex; justify-content:space-between; gap:6px; align-items:center; }
.rm-item .cod { font-family:var(--mono); font-size:.8rem; background:#EEF1F3; border-radius:6px; padding:1px 6px; }
.rm-item .pii { color:#2E3B40; }
.rm-item .sub { color:var(--tinta-3); font-size:.78rem; }
.rm-est { font-size:.72rem; border-radius:999px; padding:1px 8px; border:1px solid #C9D2D4; white-space:nowrap; }
.rm-est.nova { background:#FFF7E4; border-color:#FCB421; }
.rm-est.entregue { background:#EDF6F8; border-color:#64C4D2; }
.rm-est.atendida { background:#E8F5EC; border-color:#3E9B5C; }
.rm-est.pend { background:#FBEEEC; border-color:#A3312B; color:#A3312B; }
.rm-msg { font-size:.82rem; border-left:4px solid #9AA8AC; padding:4px 8px; margin-bottom:4px; background:#FAFAF8; }
.rm-msg.ida { border-left-color:#1094AB; }
.rm-msg.volta { border-left-color:#D6246E; }
.rm-msg b { font-family:var(--mono); font-size:.78rem; }
.rm-texto { font-size:.9rem; line-height:1.55; border-radius:10px; padding:10px 12px; border:1px solid var(--linha); }
.rm-texto.id { background:#F4F6F7; }
.rm-texto.anon { background:#FFFFFF; }
.rm-tira { background:#FDF0F5; color:#B81D5E; border:1px solid #F2B6CC; border-radius:6px; padding:0 4px;
  font-family:var(--mono); font-size:.8rem; }
.rm-pront { border:1px solid #C9D2D4; border-radius:12px; padding:12px 14px; background:#FFF; }
.rm-pront h4 { margin:0 0 4px 0; font-size:1.1rem; }
.rm-pront .id { font-size:.85rem; color:#3D5258; }
.rm-seta { font-size:.9rem; }
</style>
""", unsafe_allow_html=True)

triador, _ = servicos.obter_triador()
con = fila.conectar(romeo.conectar())
rcon = rs.conectar()
SIM = fila.simulando(con)


def esc(t) -> str:
    return html.escape(str(t if t is not None else ""))


def grifar_anon(texto: str) -> str:
    """Relato anônimo com as marcas ([nome], [número]...) em destaque."""
    return re.sub(r"\[(nome|número|data|telefone|endereço)\]", r'<span class="rm-tira">[\1]</span>', esc(texto))


def chip(cor: str | None) -> str:
    n = classificacao.nivel_por_cor(cor or "")
    return ui.chip_classificacao({**n, "rotulo": (cor or "").capitalize()} if n else None, cheio=True)


# ------------------------------------------------------------------ controles
ui.mini_aviso("escudo", "<b>Demonstração da proposta.</b> Hoje o ROMEO não tem API: aqui ele é simulado, com "
              "<b>pacientes fictícios</b>, que não entram na base de casos nem no treino. A CamIA usa as mesmas "
              "duas portas que o ROMEO de verdade teria.")

with st.container(key="card_romeo_ctrl"):
    c1, c2, c3, c4 = st.columns([0.95, 1.35, 1, 0.8])
    lig = c1.toggle("CamIA conectada", value=romeo.ligado(con), key="romeo_lig",
                    help="Ligado: a tela Fila busca anamneses novas no ROMEO a cada poucos segundos e devolve "
                         "cada atendimento encerrado.")
    if lig != romeo.ligado(con):
        romeo.ligar(lig, con)
    fora = c2.toggle("Simular queda do ROMEO", value=rs.fora_do_ar(rcon), key="romeo_fora",
                     help="Mostra o plano B: a CamIA continua atendendo (pasta de anamneses) e guarda as "
                          "devoluções como pendentes. Ao voltar, sincroniza sozinha.")
    if fora != rs.fora_do_ar(rcon):
        rs.definir_fora_do_ar(fora, rcon)
    if c3.button("Sincronizar agora", icon=":material/sync:", use_container_width=True, disabled=not lig):
        romeo._ULTIMA["t"] = 0.0
        r = romeo.sincronizar(triador, con, llm=servicos.llm_ok() or None) or {}
        if r.get("erro"):
            st.toast("ROMEO não respondeu: " + r["erro"])
        else:
            env = (r.get("reenvio") or {}).get("enviados", 0)
            st.toast(f"{len(r.get('novos', []))} anamnese(s) nova(s) na fila"
                     + (f"; {env} devolução(ões) pendente(s) enviada(s)" if env else "") + ".")
    if c4.button("Recomeçar", icon=":material/restart_alt:", use_container_width=True,
                 help="Apaga as anamneses e devoluções do ROMEO simulado e os pacientes fictícios dele na fila. "
                      "Pacientes reais não são tocados."):
        n = romeo.recomecar_demo(con)
        st.toast(f"Demonstração recomeçada ({n} paciente(s) fictício(s) saíram da fila).")
    s = romeo.status()
    if not lig:
        ui.mini_aviso("rota", "<b>CamIA desconectada do ROMEO.</b> A fila usa só a pasta de anamneses. Ligue "
                      "<b>CamIA conectada</b> para buscar as anamneses do ROMEO.")
    elif s["no_ar"]:
        ui.mini_aviso("rota", "<b>Conectada e funcionando.</b> A fila busca as anamneses novas do ROMEO sozinha e "
                      "devolve cada atendimento encerrado.")
    else:
        ui.atencao("<b>A CamIA está conectada, mas o ROMEO não responde</b> (queda simulada). A fila continua "
                   "pela pasta de anamneses e as devoluções ficam guardadas; quando o ROMEO voltar, a CamIA "
                   "reenvia sozinha.", rotulo="ROMEO fora do ar")
    st.caption(f"Conexão: {s['conector']}.")

# ------------------------------------------------------------------ ROMEO: registrar anamnese
with st.container(key="card_romeo_cad"):
    ui.titulo_cartao("pessoas", "Chega um paciente no ROMEO",
                     "A recepção cadastra a anamnese como hoje, com nome, CPF e datas", "01")
    pacs = rs.pacientes(rcon)
    c1, c2 = st.columns([3, 1])
    pid = c1.selectbox("Paciente fictício", [p["id"] for p in pacs], key="romeo_pac",
                       format_func=lambda i: next(f"{p['nome']} · {p['prontuario']}" for p in pacs if p["id"] == i),
                       label_visibility="collapsed")
    if c2.button("Registrar anamnese", type="primary", icon=":material/person_add:", use_container_width=True):
        a = rs.registrar_anamnese(pid, con=rcon)
        st.toast(f"Anamnese registrada no ROMEO para {a['nome']} (código {a['codigo']}).")
        if romeo.ligado(con):
            romeo._ULTIMA["t"] = 0.0
    p = rs.paciente(pid, rcon)
    with st.expander("Ver a anamnese como está no ROMEO (com identificação)"):
        st.markdown(f'<div class="rm-texto id">{esc(p["anamnese_modelo"])}</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ os três lados (atualiza sozinho)
@st.fragment(run_every=4)
def tres_lados():
    con = fila.conectar(romeo.conectar())
    rcon = rs.conectar()
    r = romeo.sincronizar(triador, con, limite=1 if servicos.llm_ok() else 5)
    if r and r.get("novos"):
        st.toast(f"CamIA recebeu do ROMEO: {', '.join(r['novos'])} na fila.")
    esq, meio, dir_ = st.columns([1, 1.05, 1], gap="small")

    with esq:
        st.markdown('<div class="rm-cab romeo">ROMEO<small>sistema da faculdade · dados identificados</small></div>',
                    unsafe_allow_html=True)
        ans = rs.anamneses(rcon)
        if not ans:
            st.caption("Nenhuma anamnese registrada. Use \"Registrar anamnese\" acima.")
        for a in ans[:8]:
            st.markdown(
                f'<div class="rm-item"><div class="l1"><b class="pii">{esc(a["nome"])}</b>'
                f'<span class="rm-est {a["estado"]}">{esc(rs.ESTADOS[a["estado"]])}</span></div>'
                f'<div class="sub">{esc(a["prontuario"])} · CPF {esc(a["cpf"])} · nasc. '
                f'{esc("/".join(reversed(a["nascimento"].split("-"))))}</div>'
                f'<div class="sub">código do caso <span class="cod">{esc(a["codigo"])}</span></div></div>',
                unsafe_allow_html=True)

    with meio:
        st.markdown('<div class="rm-cab front">Fronteira (API)<small>tudo o que atravessou, exatamente como '
                    'foi</small></div>', unsafe_allow_html=True)
        log = rs.registro_fronteira(rcon, 12)
        if not log:
            st.caption("Nada passou ainda.")
        for m in log:
            ida = m["direcao"] == "romeo->camia"
            if ida:
                txt = "ROMEO → CamIA: anamnese sem identificação"
            elif m["rota"].endswith("/recebida"):
                txt = "CamIA → ROMEO: recebi, está na fila"
            else:
                c = (m["corpo"] or {}).get("triagem", {})
                txt = (f"CamIA → ROMEO: atendimento ({(c.get('cor_ia') or '').capitalize()} → "
                       f"{(c.get('cor_final') or '').capitalize()})")
            st.markdown(f'<div class="rm-msg {"ida" if ida else "volta"}">{esc(m["quando"][11:16])} · '
                        f'<b>{esc(m["codigo"])}</b> · {esc(txt)}</div>', unsafe_allow_html=True)
            if ida or not m["rota"].endswith("/recebida"):
                with st.expander(f"ver o JSON · {m['rota'].split(' ')[0]} {m['codigo']}"):
                    st.json(m["corpo"], expanded=1)

    with dir_:
        st.markdown('<div class="rm-cab camia">CamIA<small>só o código do caso · sem nome nem CPF</small></div>',
                    unsafe_allow_html=True)
        ts = [t for t in fila.tickets(con, tuple(fila.ESTADOS)) if t.origem == "romeo"]
        ts.sort(key=lambda t: -t.id)
        pend = {p["ticket_id"] for p in romeo.pendentes(con)}
        if not ts:
            st.caption("Nenhum paciente do ROMEO na fila" + (" (a simulação está ligada: os pacientes do ROMEO "
                                                               "entram nela)" if fila.simulando(con) else "") + ".")
        for t in ts[:8]:
            est = fila.ESTADOS.get(t.estado, t.estado)
            ex = ""
            if t.estado in fila.FINAIS:
                ex = ('<span class="rm-est pend">devolução pendente</span>' if t.id in pend
                      else '<span class="rm-est atendida">devolvido ao ROMEO</span>')
            ajuste = ""
            if t.cor_ia != t.cor:
                ajuste = f'<div class="sub">IA: {esc(t.cor_ia.capitalize())} → box: {esc(t.cor.capitalize())}</div>'
            st.markdown(
                f'<div class="rm-item"><div class="l1"><span class="cod">{esc(t.romeo_codigo)}</span>'
                f'{chip(t.cor)}</div><div class="sub">senha {esc(t.senha)} · {esc(est.lower())}'
                f'{" · box " + str(t.box) if t.box else ""}</div>{ajuste}'
                f'<div class="sub">{esc(t.resumo(90))}</div>{ex}</div>', unsafe_allow_html=True)
        if pend:
            st.warning(f"{len(pend)} devolução(ões) esperando o ROMEO voltar. A CamIA reenvia sozinha.")


tres_lados()


# ------------------------------------------------------------------ prontuário consolidado
with st.container(key="card_romeo_pront"):
    ui.titulo_cartao("arquivo", "Prontuário consolidado no ROMEO",
                     "O ROMEO junta o código do caso com o paciente: um só cadastro, um só prontuário", "02")
    # Quem teve movimento mais recente primeiro (o paciente que acabou de voltar do box aparece já aberto)
    _ult = {r[0]: r[1] for r in rcon.execute(
        "SELECT paciente_id, MAX(COALESCE(atendida_em, entregue_em, registrada_em)) FROM anamneses GROUP BY paciente_id")}
    com_ep = sorted((p for p in rs.pacientes(rcon) if p["id"] in _ult), key=lambda p: _ult[p["id"]], reverse=True)
    if not com_ep:
        st.caption("Registre uma anamnese, atenda o paciente pela Fila → Box → Atendimento e encerre no box. "
                   "O resultado aparece aqui, com o nome do paciente, sem nunca ter saído do ROMEO.")
    else:
        pid = st.selectbox("Paciente", [p["id"] for p in com_ep], key="romeo_pront_pac",
                           format_func=lambda i: next(f"{p['nome']} · {p['prontuario']}" for p in com_ep
                                                      if p["id"] == i))
        pr = rs.prontuario(pid, rcon)
        p = pr["paciente"]
        st.markdown(f'<div class="rm-pront"><h4>{esc(p["nome"])}</h4><div class="id">Prontuário '
                    f'{esc(p["prontuario"])} · CPF {esc(p["cpf"])} · nascimento '
                    f'{esc("/".join(reversed(p["nascimento"].split("-"))))} · {esc(p["telefone"])}</div></div>',
                    unsafe_allow_html=True)
        for ep in pr["episodios"]:
            st.markdown(f"##### Caso {ep['codigo']} · anamnese de {ep['registrada_em'][:16].replace('T', ' ')} · "
                        f"{rs.ESTADOS[ep['estado']]}")
            c1, c2 = st.columns(2)
            c1.markdown("**No ROMEO (com identificação)**")
            c1.markdown(f'<div class="rm-texto id">{esc(ep["texto"])}</div>', unsafe_allow_html=True)
            c2.markdown("**O que a CamIA recebeu**")
            c2.markdown(f'<div class="rm-texto anon">{grifar_anon(rs.pacote_anonimo(ep)["relato"])}</div>',
                        unsafe_allow_html=True)
            dev = ep["devolvido"]
            if not dev:
                st.caption("A CamIA ainda não devolveu este atendimento (ele aparece aqui quando o box encerrar).")
                continue
            d = dev["payload"]
            tri, atd, fl = d.get("triagem", {}), d.get("atendimento") or {}, d.get("fila", {})
            linhas = [f"**Classificação:** CamIA sugeriu {chip(tri.get('cor_ia'))} → ficou "
                      f"{chip(tri.get('cor_final'))}"]
            for aj in tri.get("ajustes", []):
                linhas.append(f"**Ajuste no box {aj.get('box')}:** {aj['de'].capitalize()} → "
                              f"{aj['para'].capitalize()}. Motivo: <i>{esc(aj['motivo'])}</i>")
            if tri.get("pediu_ajuda_professora"):
                linhas.append("**Pediu ajuda à professora** durante o atendimento.")
            linhas.append(f"**Desfecho:** {esc(d.get('desfecho', ''))} · box {fl.get('box') or '-'}"
                          + (f" · atendido por {esc(fl['atendido_por'])}" if fl.get("atendido_por") else ""))
            if atd:
                if atd.get("problemas"):
                    linhas.append("**Problema avaliado:** " + "; ".join(esc(x["descricao"]) for x in atd["problemas"]))
                if atd.get("procedimentos"):
                    linhas.append("**Procedimentos (SIGTAP):** " + "; ".join(
                        f"{esc(x['descricao'])} ({x['sigtap']}) × {x['quantidade']}" for x in atd["procedimentos"])
                        + (f" · dentes {esc(atd['dentes'])}" if atd.get("dentes") else ""))
                if atd.get("medicamentos"):
                    linhas.append("**Medicamentos:** " + ", ".join(esc(m) for m in atd["medicamentos"])
                                  + (f" ({esc(atd['posologia'])})" if atd.get("posologia") else ""))
                if atd.get("complicacao"):
                    linhas.append(f"**Complicação:** {esc(atd['complicacao'])}")
                if atd.get("conduta"):
                    linhas.append("**Conduta:** " + ", ".join(esc(c) for c in atd["conduta"]))
                if atd.get("retorno"):
                    linhas.append(f"**Retorno:** em até {atd['retorno']['em_ate_dias']} dias"
                                  + (f" ({esc(atd['retorno']['motivo'])})" if atd["retorno"].get("motivo") else ""))
            else:
                linhas.append("<i>Encerrado sem ficha de atendimento aberta.</i>")
            st.markdown('<div class="rm-pront">' + "<br>".join(re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", x)
                                                         for x in linhas) + "</div>",
                        unsafe_allow_html=True)
            st.caption(f"Recebido da CamIA em {dev['recebido_em'][:16].replace('T', ' ')}. "
                       "Veio também o pacote FHIR (estilo RNDS) com o paciente identificado só pelo código.")
            with st.expander("Ver o pacote completo que a CamIA devolveu (JSON)"):
                st.json(d, expanded=1)

with st.expander("Como seria com o ROMEO de verdade"):
    st.markdown("""
O ROMEO precisaria abrir **duas portas** (uma API simples, JSON por HTTP):

| Porta | Quem chama | O que passa |
|---|---|---|
| `GET /camia/v1/anamneses-novas` | CamIA | código do caso, relato **sem** nome/CPF/datas/telefone/endereço, idade e sexo |
| `POST /camia/v1/anamneses/{código}/recebida` | CamIA | só a confirmação |
| `POST /camia/v1/atendimentos/{código}` | CamIA | cor da IA e cor final (com o motivo do ajuste), procedimentos, medicamentos, conduta, retorno e o pacote FHIR |

- A tabela que liga o **código ao paciente fica só no ROMEO**. A CamIA nunca vê o nome.
- A anonimização é feita **no ROMEO, antes de sair**. A CamIA ainda passa o texto pela máscara dela (dupla proteção).
- Se o ROMEO cair, a CamIA continua pela pasta de anamneses e **sincroniza depois** (veja a chave "Simular queda do ROMEO").
- Para testar por HTTP neste computador: `python romeo_api.py` em um Terminal e
  `CAMIA_ROMEO_URL=http://127.0.0.1:8600` antes do `streamlit run app.py`. Detalhes em `docs/integracao_romeo.md`.
""")

ui.rodape("Integração em demonstração: ROMEO simulado com pacientes fictícios. Nenhum paciente real passa por "
          "esta tela.")
