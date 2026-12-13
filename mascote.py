"""
Mascote de ajuda da CamIA: um botão pequeno no canto inferior direito que,
só quando clicado, abre uma conversa sobre COMO USAR o app (ajuda.py).

A mascote é um desenho próprio (assets/mascote_camia.svg), sem fundo, nas
cores azuis da USP. Não usa as cores da classificação de urgência e não é
o retrato de nenhuma pessoa.
"""

from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

import streamlit as st

import ajuda
import ui

SVG = Path(__file__).parent / "assets" / "mascote_camia.svg"


@lru_cache(maxsize=1)
def svg_uri() -> str:
    if not SVG.exists():
        return ""
    return "data:image/svg+xml;base64," + base64.b64encode(SVG.read_bytes()).decode()


def _css() -> str:
    uri = svg_uri()
    return f"""
<style>
/* O botão fica fixo no canto; o espaço que ele ocuparia na página some */
[data-testid="stElementContainer"]:has(> .st-key-ajuda_mascote),
[data-testid="stLayoutWrapper"]:has(> .st-key-ajuda_mascote),
.st-key-ajuda_mascote {{ margin: 0 !important; height: 0 !important; min-height: 0 !important; }}
.st-key-ajuda_mascote {{
  position: fixed !important; right: 22px; bottom: 16px; z-index: 999990;
  width: auto !important; height: auto !important; gap: 0 !important;
}}
.st-key-ajuda_mascote [data-testid="stPopover"] > div > button,
.st-key-ajuda_mascote [data-testid="stPopoverButton"] {{
  width: 86px; height: 94px; padding: 0; border: 0 !important; box-shadow: none !important;
  background: url("{uri}") center bottom / contain no-repeat transparent !important;
  filter: drop-shadow(0 6px 10px rgba(11,111,129,.22));
  transition: transform .18s ease;
}}
.st-key-ajuda_mascote [data-testid="stPopover"] > div > button:hover,
.st-key-ajuda_mascote [data-testid="stPopoverButton"]:hover {{ transform: translateY(-3px) rotate(-3deg); }}
.st-key-ajuda_mascote [data-testid="stPopover"] button * {{
  opacity: 0 !important; width: 0; overflow: hidden;
}}
.st-key-ajuda_mascote [data-testid="stPopover"] button:focus-visible {{ outline: 3px solid #64C4D2 !important; border-radius: 16px; }}

.st-key-ajuda_corpo {{ width: min(380px, 86vw); gap: 10px; }}
.cm-aj-topo {{ display:flex; gap:12px; align-items:center; margin-bottom:10px; }}
.cm-aj-topo img {{ width:52px; height:56px; flex:none; }}
.cm-aj-topo > div > b {{ display:block; font-size:1.02rem; color: var(--tinta-1, #13262C); }}
.cm-aj-topo span {{ display:block; line-height:1.35; font-size:.8rem; color: var(--tinta-3, #5B6E73); }}
.st-key-ajuda_corpo [data-testid="stExpander"] .cm-aj-msg {{ font-size:.84rem; }}
.st-key-ajuda_corpo .stMarkdown {{ margin-bottom: 0 !important; }}
.cm-aj-eu + .cm-aj-ela {{ margin-top: 8px; }}
.cm-aj-msg {{ font-size:.9rem; line-height:1.45; padding:10px 12px; border-radius:14px; }}
.cm-aj-msg p {{ margin: 0 0 6px; }} .cm-aj-msg p:last-child {{ margin: 0; }}
.cm-aj-msg ol, .cm-aj-msg ul {{ margin: 4px 0 6px; padding-left: 20px; }}
.cm-aj-eu {{ background:#0B6F81; color:#fff; margin-left:40px; border-bottom-right-radius:4px; }}
.cm-aj-ela {{ background:#EEF3F4; color:#13262C; margin-right:16px; border-bottom-left-radius:4px; }}
.cm-aj-fonte {{ display:block; margin-top:6px; font-size:.75rem; color:#0B6F81; font-weight:600; }}
.st-key-ajuda_sugestoes button {{ font-size:.82rem; min-height: 0; padding: 4px 10px; }}
</style>"""


def _md_para_html(texto: str) -> str:
    """Markdown curto da resposta -> HTML (negrito, itálico, código, listas)."""
    import re
    linhas = ui.esc(texto).split("\n")
    html, lista = [], None
    for ln in linhas:
        m_num, m_bul = re.match(r"^\s*(\d+)[.)]\s+(.*)", ln), re.match(r"^\s*[-•*]\s+(.*)", ln)
        tipo = "ol" if m_num else ("ul" if m_bul else None)
        if tipo != lista:
            if lista:
                html.append(f"</{lista}>")
            if tipo:
                html.append(f"<{tipo}>")
            lista = tipo
        if m_num:
            html.append(f'<li value="{m_num.group(1)}">{m_num.group(2)}</li>')
        elif m_bul:
            html.append(f"<li>{m_bul.group(1)}</li>")
        elif ln.strip():
            html.append(f"<p>{ln}</p>")
    if lista:
        html.append(f"</{lista}>")
    h = "".join(html)
    h = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", h)
    h = re.sub(r"(?<![\w*])_(.+?)_(?![\w*])", r"<i>\1</i>", h)
    return re.sub(r"`(.+?)`", r"<code>\1</code>", h)


def _bolhas(m: dict):
    rot = "De onde veio" if m.get("tipo") == "dados" else "Manual"
    fonte = "".join(f'<span class="cm-aj-fonte">{rot}: {ui.esc(f)}</span>' for f in m["fontes"])
    ui.md(f'<div class="cm-aj-msg cm-aj-eu">{ui.esc(m["eu"])}</div>'
          f'<div class="cm-aj-msg cm-aj-ela">{_md_para_html(m["ela"])}{fonte}</div>')


def _perguntar(q: str):
    st.session_state.ajuda_pendente = q


def _limpar():
    st.session_state.ajuda_conversa = []


def mostrar():
    """Desenha a mascote fixa no canto. Chame uma vez por página (app.py faz isso)."""
    st.session_state.setdefault("ajuda_conversa", [])
    ui.md(_css())
    with st.container(key="ajuda_mascote"):
        with st.popover("Ajuda da CamIA: como usar o app"):
            with st.container(key="ajuda_corpo"):
                ui.md(f'<div class="cm-aj-topo"><img src="{svg_uri()}" alt="">'
                      '<div><b>Oi! Eu sou a CamIA.</b><span>Tiro dúvidas de <b>como usar o app</b> e '
                      'respondo <b>números do sistema</b> (atendimentos, boxes, cores, tempos), contando '
                      'no banco na hora. Não dou opinião clínica.</span></div></div>')
                conversa = st.session_state.ajuda_conversa
                pend = st.session_state.pop("ajuda_pendente", None)
                if pend:
                    with st.spinner("Procurando..."):
                        r = ajuda.responder(pend)
                    conversa.append({"eu": pend, "ela": r.texto, "fontes": r.fontes, "tipo": r.tipo})
                if conversa:
                    # Sem rolagem dentro da janela: a última resposta aparece inteira e as
                    # anteriores ficam recolhidas.
                    if len(conversa) > 1:
                        with st.expander(f"Perguntas anteriores ({len(conversa) - 1})"):
                            for m in conversa[:-1]:
                                _bolhas(m)
                    with st.container(key="ajuda_conversa"):
                        _bolhas(conversa[-1])
                with st.container(key="ajuda_sugestoes", horizontal=True, gap="small"):
                    feitas = {m["eu"] for m in conversa}
                    todas = ajuda.QUEBRA_GELO_DADOS[:2] + ajuda.QUEBRA_GELO + ajuda.QUEBRA_GELO_DADOS[2:]
                    restantes = [(i, q) for i, q in enumerate(todas) if q not in feitas]
                    for i, q in restantes[:3 if conversa else None]:
                        st.button(q, key=f"ajuda_q{i}", on_click=_perguntar, args=(q,))
                st.chat_input("Pergunte como usar o app ou um número do sistema", key="ajuda_input", on_submit=lambda: _perguntar(
                    st.session_state.get("ajuda_input") or ""))
                if conversa:
                    st.button("Limpar conversa", key="ajuda_limpar", type="tertiary", on_click=_limpar,
                              icon=":material/refresh:")
