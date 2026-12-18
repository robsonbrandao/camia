"""
Camada visual da CamIA: estilos e pequenos componentes HTML.

Visual "saúde moderna" (Interface 3.0): fundo claro com degradês suaves em
azul USP, cartões brancos arredondados com sombra leve, ícones em círculos,
títulos em Open Sans forte. A cor continua carregando significado:
  • azul USP  → marca, ação principal, ícones, progresso, evidência citada
  • amarelo USP → só a faixa da marca no topo
  • vermelho, laranja, amarelo, verde e azul-marinho → RESERVADOS para a
    classificação de urgência (5 níveis); nada mais na interface usa essas cores
    (os degradês e sombras são só em azul/turquesa USP e cinza)
  • segurança clínica → tinta escura (contorno forte), sem cor de triagem
As cores e fontes base vêm de .streamlit/config.toml; aqui ficam os detalhes.
Ícones: SVG desenhados à mão no estilo de traço (sem dependência externa).
"""

from __future__ import annotations

import base64
import html
import io
import re
from functools import lru_cache
from pathlib import Path

import streamlit as st

# Paleta (USP: Guia de Identidade Visual 2025)
USP_AZUL = "#1094AB"        # Pantone 314U
USP_AZUL_CLARO = "#64C4D2"  # Pantone 310U
USP_AMARELO = "#FCB421"     # Pantone 123U
AZUL_TEXTO = "#0B6F81"      # azul primário escurecido p/ contraste AA
TINTA = "#13262C"

CSS = f"""
<style>
:root {{
  --tinta:#13262C; --tinta-2:#2A3D43; --tinta-3:#3D5258;
  --papel:#FAFAF8; --superficie:#FFFFFF; --linha:#D9E1E3; --linha-2:#E9EEEF;
  --azul:{USP_AZUL}; --azul-texto:{AZUL_TEXTO}; --azul-claro:{USP_AZUL_CLARO};
  --azul-bg:#EDF6F8; --amarelo:{USP_AMARELO}; --amarelo-bg:#FFF7E4; --ambar:#7A4E00;
  --erro:#A3312B; --erro-bg:#FBEEEC;
  --serif:"Source Serif Text", Georgia, serif;
  --mono:"IBM Plex Mono", ui-monospace, Menlo, monospace;
}}

/* Estrutura */
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 2.2rem; padding-bottom: 4rem; max-width: 1120px; }}
h1, h2, h3, h4 {{ font-family: var(--serif) !important; color: var(--tinta); letter-spacing: -0.005em; }}
h2 {{ font-weight: 600 !important; }}
h3 {{ font-weight: 600 !important; font-size: 1.35rem !important; }}
p, li {{ line-height: 1.6; }}
[data-testid="stCaptionContainer"] {{ color: var(--tinta-3); }}
/* Contraste: dicas dentro das caixas (placeholder) e rótulos legíveis */
input::placeholder, textarea::placeholder {{ color: var(--tinta-3) !important; opacity: 1 !important; }}
[data-baseweb="select"] [class*="placeholder"] {{ color: var(--tinta-3) !important; }}
[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label {{ color: var(--tinta) !important; }}
[data-testid="stCaptionContainer"] {{ opacity: 1 !important; }}
[data-testid="stCaptionContainer"] p, [data-testid="stCaptionContainer"] strong {{ color: var(--tinta-3); }}
[data-testid="stSidebarNavLink"] span, [data-testid="stSidebarNavLink"] p, [data-testid="stSidebarNavItems"] header,
[data-testid="stSidebarNavSeparator"] p, [data-testid="stNavSectionHeader"] {{ color: var(--tinta) !important; }}
[data-testid="stSidebarNavLink"] [data-testid="stIconMaterial"] {{ color: var(--tinta-2) !important; }}
/* Botão desativado: continua legível (cinza escuro sobre fundo cinza), só não clica */
.stButton > button:disabled, [data-testid="stBaseButton-secondary"]:disabled {{ background:#EEF1F2 !important;
  border-color:#B9C7CA !important; }}
.stButton > button:disabled p, .stButton > button:disabled span,
[data-testid="stBaseButton-secondary"]:disabled p, [data-testid="stBaseButton-secondary"]:disabled span {{ color: var(--tinta-3) !important; }}
[data-testid="stFileUploaderDropzoneInstructions"] small, [data-testid="stFileUploaderDropzoneInstructions"] span {{ color: var(--tinta-3) !important; }}

/* Cabeçalho (masthead) */
.cm-mast {{ display:flex; align-items:center; gap:16px; padding-bottom:14px; }}
.cm-mast img {{ width:48px; height:48px; border-radius:50%; object-fit:cover;
  object-position: 50% 18%; border:1px solid var(--linha); }}
.cm-word {{ font-family:var(--serif); font-size:1.75rem; font-weight:600; color:var(--tinta);
  line-height:1; letter-spacing:-0.01em; }}
.cm-word b {{ color:var(--azul-texto); font-weight:600; }}
.cm-sub {{ font-size:.78rem; text-transform:uppercase; letter-spacing:.09em; color:var(--tinta-3);
  margin-top:6px; }}
.cm-status {{ margin-left:auto; display:flex; gap:18px; font-size:.8rem; color:var(--tinta-2); }}
.cm-status span {{ display:inline-flex; align-items:center; gap:7px; white-space:nowrap; }}
.cm-status code {{ font-family:var(--mono); font-size:.76rem; background:none; padding:0; color:var(--tinta-2); }}
.cm-dot {{ width:7px; height:7px; border-radius:50%; background:#B8C3C6; display:inline-block; }}
.cm-dot.ok {{ background:var(--azul); }}
.cm-dot.off {{ background:var(--amarelo); }}
.cm-faixa {{ height:3px; background:var(--azul); position:relative; margin-bottom:10px; }}
.cm-faixa::after {{ content:""; position:absolute; right:0; top:0; height:3px; width:56px; background:var(--amarelo); }}
.cm-aviso {{ font-size:.8rem; color:var(--tinta-3); margin-bottom:26px; }}

/* Etapas do atendimento */
.cm-etapas {{ display:flex; gap:0; list-style:none; padding:0; margin:0 0 30px 0;
  border-bottom:1px solid var(--linha); }}
.cm-etapas li {{ padding:0 22px 10px 0; margin:0 22px -1px 0; font-size:.86rem; color:var(--tinta-3);
  border-bottom:2px solid transparent; }}
.cm-etapas li span {{ font-family:var(--mono); font-size:.74rem; margin-right:8px; }}
.cm-etapas li.atual {{ color:var(--tinta); font-weight:600; border-bottom-color:var(--azul); }}
.cm-etapas li.feito {{ color:var(--tinta-2); }}

/* Título de seção numerado */
.cm-secao {{ display:flex; align-items:baseline; gap:12px; margin:30px 0 12px;
  padding-bottom:8px; border-bottom:1px solid var(--linha); }}
.cm-secao .n {{ font-family:var(--mono); font-size:.78rem; color:var(--azul-texto); }}
.cm-secao .t {{ font-family:var(--serif); font-size:1.3rem; font-weight:600; color:var(--tinta); }}
.cm-secao .d {{ margin-left:auto; font-size:.82rem; color:var(--tinta-3); }}

/* Fala da CamIA */
.cm-fala {{ display:flex; gap:14px; align-items:flex-start; padding:4px 0 4px 16px;
  border-left:2px solid var(--azul); margin:4px 0 18px; }}
.cm-fala img {{ width:34px; height:34px; border-radius:50%; object-fit:cover; object-position:50% 18%; margin-top:3px; }}
.cm-fala .quem {{ font-size:.72rem; text-transform:uppercase; letter-spacing:.09em; color:var(--azul-texto);
  font-weight:600; margin-bottom:2px; }}
.cm-fala .txt {{ font-size:1.08rem; line-height:1.6; color:var(--tinta); }}

/* Avisos */
.cm-aviso-box {{ padding:14px 18px; margin:6px 0 18px; border-left:3px solid; font-size:.98rem; line-height:1.55; }}
.cm-aviso-box .rot {{ display:block; font-size:.72rem; text-transform:uppercase; letter-spacing:.09em;
  font-weight:700; margin-bottom:3px; }}
.cm-atencao {{ background:var(--superficie); border:1px solid var(--tinta); border-left-width:4px; color:var(--tinta); }}
.cm-atencao .rot {{ color:var(--tinta); }}
.cm-neutro {{ background:#F1F3F3; border-color:#9AA8AC; color:var(--tinta-2); }}
.cm-neutro .rot {{ color:var(--tinta-2); }}
/* A CamIA está insegura: chama a professora (magenta da marca) */
.cm-ajuda {{ background:#FDF0F5; border:1px solid #D6246E; border-left-width:4px; color:var(--tinta); }}
.cm-ajuda .rot {{ color:#B81D5E; }}
.cm-ajuda ul {{ margin:6px 0 0 18px; padding:0; }}
.st-key-box_ajuda_destaque button {{ background:#D6246E !important; border-color:#D6246E !important;
  color:#fff !important; }}
.st-key-box_ajuda_destaque button:hover {{ background:#B81D5E !important; border-color:#B81D5E !important; }}

/* Trilha dos 12 passos (coluna esquerda) */
.cm-trilha {{ list-style:none; margin:0; padding:0; border-left:1px solid var(--linha); }}
.cm-trilha li {{ display:flex; gap:10px; padding:6px 0 6px 14px; margin-left:-1px; font-size:.86rem;
  color:var(--tinta-3); border-left:2px solid transparent; line-height:1.35; }}
.cm-trilha li .n {{ font-family:var(--mono); font-size:.74rem; min-width:18px; padding-top:1px; }}
.cm-trilha li.feito {{ color:var(--tinta-2); }}
.cm-trilha li.feito .n {{ color:var(--azul-texto); }}
.cm-trilha li.atual {{ color:var(--tinta); font-weight:600; border-left-color:var(--azul); background:var(--azul-bg); }}
.cm-trilha-rot {{ font-size:.72rem; text-transform:uppercase; letter-spacing:.09em; color:var(--tinta-3);
  margin:4px 0 10px; }}

/* Barra segmentada de progresso */
.cm-segs {{ display:flex; gap:3px; margin:2px 0 8px; }}
.cm-segs i {{ flex:1; height:4px; background:var(--linha-2); }}
.cm-segs i.feito {{ background:var(--azul); }}
.cm-segs i.atual {{ background:var(--tinta); }}
.cm-passo-n {{ font-family:var(--mono); font-size:.78rem; color:var(--azul-texto); margin-top:14px; }}
.cm-passo-t {{ font-family:var(--serif); font-size:2rem; font-weight:600; color:var(--tinta);
  line-height:1.2; margin:4px 0 12px; }}
.cm-lead {{ font-size:1.12rem; line-height:1.6; color:var(--tinta); margin-bottom:18px; max-width:62ch; }}

/* Fonte / selo de origem */
.cm-selo {{ display:inline-flex; align-items:center; gap:8px; font-size:.72rem; text-transform:uppercase;
  letter-spacing:.08em; font-weight:700; }}
.cm-selo i {{ width:8px; height:8px; display:inline-block; }}
.cm-fonte {{ font-size:.82rem; color:var(--tinta-3); margin-top:6px; }}
.cm-fonte b {{ font-weight:600; color:var(--tinta-2); }}
.cm-cit {{ font-family:var(--mono); font-size:.78rem; color:var(--azul-texto); }}
.cm-trecho {{ font-size:.9rem; color:var(--tinta-2); border-left:1px solid var(--linha); padding-left:12px;
  margin:4px 0 14px; }}

/* Cola rica (seções numeradas) */
.cola-rica h4 {{ font-family:var(--serif); font-size:1.08rem; margin:14px 0 6px; display:flex; gap:10px; align-items:baseline; }}
.cola-rica .sec-num {{ font-family:var(--mono); font-size:.76rem; color:var(--azul-texto); font-weight:500; }}
.cola-rica ul {{ margin:2px 0 8px; padding-left:20px; }}

/* Pergunta e resposta */
.cm-pergunta {{ font-size:.72rem; text-transform:uppercase; letter-spacing:.09em; color:var(--tinta-3); margin-top:10px; }}
.cm-pergunta + p, .cm-q {{ font-weight:600; color:var(--tinta); }}

/* Notas (sidebar) */
.cm-side-t {{ font-family:var(--serif); font-size:1.2rem; font-weight:600; color:var(--tinta); margin:0 0 2px; }}
.cm-side-t span {{ font-family:var(--mono); font-size:.78rem; color:var(--azul-texto); font-weight:500; margin-left:6px; }}
.cm-nota-h {{ font-family:var(--mono); font-size:.74rem; color:var(--azul-texto); }}
.cm-nota-t {{ font-size:.92rem; color:var(--tinta); line-height:1.45; }}

/* Relatório */
.cm-ficha {{ display:grid; grid-template-columns: repeat(5, 1fr); border-top:1px solid var(--linha);
  border-bottom:1px solid var(--linha); margin:6px 0 10px; }}
.cm-ficha > div {{ padding:10px 14px 10px 0; }}
.cm-ficha > div + div {{ border-left:1px solid var(--linha-2); padding-left:14px; }}
.cm-ficha .k {{ font-size:.7rem; text-transform:uppercase; letter-spacing:.09em; color:var(--tinta-3); }}
.cm-ficha .v {{ font-size:1rem; color:var(--tinta); font-weight:600; margin-top:2px; }}
.cm-ficha .v.mono {{ font-family:var(--mono); font-weight:500; font-size:.9rem; }}
.cm-dl {{ display:grid; grid-template-columns: 220px 1fr; gap:0; margin:0; }}
.cm-dl dt, .cm-dl dd {{ padding:9px 0; border-bottom:1px solid var(--linha-2); margin:0; }}
.cm-dl dt {{ font-size:.84rem; color:var(--tinta-3); }}
.cm-dl dd {{ color:var(--tinta); }}
.cm-linha-passo {{ display:grid; grid-template-columns: 44px 1fr; padding:10px 0; border-bottom:1px solid var(--linha-2); }}
.cm-linha-passo .n {{ font-family:var(--mono); font-size:.8rem; color:var(--azul-texto); padding-top:2px; }}
.cm-linha-passo .t {{ font-weight:600; color:var(--tinta); }}
.cm-linha-passo .tag {{ font-size:.72rem; text-transform:uppercase; letter-spacing:.08em; color:var(--azul-texto);
  margin-left:10px; font-weight:600; }}
.cm-linha-passo .c {{ color:var(--tinta-2); margin-top:3px; }}
.cm-vazio {{ color:var(--tinta-3); font-style:italic; }}
.cm-doc {{ background:var(--superficie); border:1px solid var(--linha); padding:18px 22px; line-height:1.65; }}

.cm-tri-chip {{ display:inline-flex; align-items:center; gap:8px; font-size:.8rem; font-weight:700;
  text-transform:uppercase; letter-spacing:.06em; color:var(--tinta); }}
.cm-tri-chip i {{ width:12px; height:12px; display:inline-block; background:var(--c); }}
.cm-tri-chip.cheio {{ background:var(--c); color:var(--t); padding:5px 10px; }}
.cm-tri-chip.cheio i {{ display:none; }}
.cm-tri-faixa {{ display:grid; grid-template-columns: 150px 1fr; background:var(--c); color:var(--t); margin:6px 0 14px; }}
.cm-tri-faixa .rot {{ display:flex; align-items:center; justify-content:center; text-align:center; padding:12px;
  font-weight:800; font-size:.8rem; letter-spacing:.08em; border-right:4px solid var(--papel); }}
.cm-tri-faixa .def {{ padding:12px 16px; font-size:1rem; line-height:1.5; }}
.cm-tri-faixa .def small {{ display:block; font-size:.76rem; margin-top:4px; }}
.cm-tri-vazio {{ border:1px dashed #9AA8AC; color:var(--tinta-3); padding:10px 14px; font-size:.9rem; }}

/* Mensagens do Streamlit em tons neutros (verde/amarelo/azul ficam para a triagem) */
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]),
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {{
  background:var(--azul-bg) !important; color:var(--tinta) !important; border-left:3px solid var(--azul-texto); border-radius:0; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {{
  background:#F1F3F3 !important; color:var(--tinta) !important; border-left:3px solid var(--tinta-2); border-radius:0; }}
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {{
  background:var(--erro-bg) !important; color:var(--erro) !important; border-left:3px solid var(--erro); border-radius:0; }}
[data-testid="stAlertContainer"] p {{ color:inherit !important; }}

/* Widgets */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {{ font-weight:600; }}
[data-testid="stExpander"] details {{ background: var(--superficie); }}
[data-testid="stExpander"] summary p {{ font-weight:600; font-size:.95rem; }}
.stTextArea textarea, .stTextInput input {{ background: var(--superficie); }}
[class*="st-key-cola_card"] {{ background: var(--superficie); }}
/* Sugestão de urgência (tela de triagem) */
.cm-sug {{ background:var(--c); color:var(--t); padding:22px 26px; margin:4px 0 12px; }}
.cm-sug .k {{ font-size:.74rem; text-transform:uppercase; letter-spacing:.1em; }}
.cm-sug .cor {{ font-family:var(--serif); font-size:2.3rem; font-weight:700; line-height:1.1; margin:4px 0 6px; }}
.cm-sug .def {{ font-size:.98rem; line-height:1.5; }}
.cm-sug .tempo {{ font-size:1.05rem; font-weight:700; margin-top:8px; }}
.cm-sug .meta {{ font-size:.82rem; margin-top:10px; }}
.cm-sug-vazio {{ border:2px dashed #9AA8AC; color:var(--tinta-3); padding:34px 26px; text-align:center; margin:4px 0 12px; }}
.cm-viz {{ display:grid; grid-template-columns: 120px 1fr 52px; gap:10px; padding:9px 0; border-bottom:1px solid var(--linha-2); align-items:start; }}
.cm-viz .s {{ font-family:var(--mono); font-size:.78rem; color:var(--tinta-3); text-align:right; }}
.cm-viz .r {{ font-size:.92rem; color:var(--tinta); }}
/* Relato grifado: o que pesou na cor (sem cores de triagem; alerta = tinta escura) */
.cm-grifo {{ background:var(--superficie); border:1px solid var(--linha); padding:14px 16px; line-height:1.75;
  font-size:.97rem; color:var(--tinta); }}
.cm-grifo mark {{ padding:1px 2px; color:var(--tinta); background:none; }}
.cm-grifo mark.g-alerta {{ font-weight:700; border-bottom:3px solid var(--tinta); background:#E9EEEF; }}
.cm-grifo mark.g-atencao {{ font-weight:600; border-bottom:2px solid var(--tinta-2); }}
.cm-grifo mark.g-anamnese {{ background:var(--azul-bg); border-bottom:1px solid var(--azul-claro); }}
.cm-grifo mark.g-palavra {{ border-bottom:2px dotted var(--azul-texto); }}
.cm-grifo mark.g-negado {{ color:var(--tinta-3); text-decoration:line-through; }}
.cm-legenda {{ font-size:.78rem; color:var(--tinta-3); margin:6px 0 14px; display:flex; flex-wrap:wrap; gap:4px 16px; }}
.cm-legenda mark {{ color:var(--tinta-2); background:none; padding:0 2px; }}
.cm-legenda mark.g-alerta {{ font-weight:700; border-bottom:3px solid var(--tinta); background:#E9EEEF; }}
.cm-legenda mark.g-atencao {{ font-weight:600; border-bottom:2px solid var(--tinta-2); }}
.cm-legenda mark.g-anamnese {{ background:var(--azul-bg); border-bottom:1px solid var(--azul-claro); }}
.cm-legenda mark.g-palavra {{ border-bottom:2px dotted var(--azul-texto); }}
.cm-legenda mark.g-negado {{ color:var(--tinta-3); text-decoration:line-through; }}
/* Encaminhamento por cor */
.cm-enc {{ border:1px solid var(--linha); border-left:8px solid var(--c); background:var(--superficie); padding:14px 18px; margin:6px 0 10px; }}
.cm-enc .res {{ font-weight:600; color:var(--tinta); margin-bottom:6px; }}
.cm-enc .tempo {{ font-size:.9rem; color:var(--tinta-2); margin-bottom:6px; }}
.cm-enc ol {{ margin:0 0 6px 18px; padding:0; }}
.cm-enc li {{ margin:3px 0; color:var(--tinta); font-size:.95rem; }}
.cm-enc .volta {{ font-size:.86rem; color:var(--tinta-2); margin-top:8px; }}
.cm-selo {{ display:inline-block; font-family:var(--mono); font-size:.74rem; color:var(--tinta-2);
  border:1px dashed var(--tinta-2); padding:2px 8px; margin-bottom:8px; }}
.cm-selo.ok {{ border-style:solid; border-color:var(--azul-texto); color:var(--azul-texto); }}
</style>
"""


# ---------------------------------------------------------------- utilidades
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF"
    "\U00002B00-\U00002BFF️‍]+")


def sem_emoji(texto: str) -> str:
    """Remove emojis (ex.: da saudação da persona) mantendo o texto."""
    return re.sub(r"\s{2,}", " ", _EMOJI.sub("", texto or "")).strip()


def esc(texto) -> str:
    return html.escape(str(texto or ""))


@lru_cache(maxsize=4)
def avatar_data_uri(caminho: str, lado: int = 128) -> str:
    """Miniatura do avatar em data URI (evita mandar a imagem cheia a cada rerun)."""
    p = Path(caminho)
    if not p.exists():
        return ""
    try:
        from PIL import Image
        img = Image.open(p).convert("RGB")
        w, h = img.size
        s = min(w, h)
        img = img.crop(((w - s) // 2, 0, (w - s) // 2 + s, s)).resize((lado, lado))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=88)
        dados = buf.getvalue()
        mime = "image/jpeg"
    except Exception:
        dados, mime = p.read_bytes(), "image/png"
    return f"data:{mime};base64,{base64.b64encode(dados).decode()}"


def md(html_str: str, alvo=None):
    (alvo or st).markdown(html_str, unsafe_allow_html=True)


# ---------------------------------------------------------------- componentes
def cabecalho(avatar: str, llm_ok: bool, modelo: str, n_trechos: int | None,
              rotulo_base: str = "trechos", vazio_base: str = "Base não indexada"):
    img = f'<img src="{avatar_data_uri(avatar)}" alt="">' if avatar_data_uri(avatar) else ""
    llm = (f'<span><i class="cm-dot {"ok" if llm_ok else "off"}"></i>LLM local '
           f'<code>{esc(modelo)}</code>{"" if llm_ok else " · desligado"}</span>')
    base = (f'<span><i class="cm-dot ok"></i>Base · {n_trechos} {esc(rotulo_base)}</span>' if n_trechos
            else f'<span><i class="cm-dot off"></i>{esc(vazio_base)}</span>')
    md(f"""
    <div class="cm-mast">{img}
      <div><div class="cm-word">Cam<b>IA</b></div>
      <div class="cm-sub">Apoio ao estagiário · Urgência odontológica</div></div>
      <div class="cm-status">{llm}{base}</div>
    </div>
    <div class="cm-faixa"></div>
    <div class="cm-aviso">Apoio à decisão e à memória de protocolo. Não substitui o julgamento
    clínico do aluno, do supervisor ou da professora.</div>
    """)


def etapas(atual: str):
    ordem = [("abertura", "Abertura e anamnese"), ("atendimento", "Atendimento"),
             ("relatorio", "Relatório"), ("base", "Base de conhecimento")]
    chaves = [k for k, _ in ordem]
    i_atual = chaves.index(atual) if atual in chaves else 0
    itens = []
    for i, (k, rot) in enumerate(ordem):
        if k == "base" and atual != "base":
            continue
        cls = "atual" if k == atual else ("feito" if i < i_atual and atual != "base" else "")
        num = f"{i+1:02d}" if k != "base" else "—"
        itens.append(f'<li class="{cls}"><span>{num}</span>{rot}</li>')
    md(f'<ol class="cm-etapas">{"".join(itens)}</ol>')


def secao(numero: str, titulo: str, detalhe: str = "", alvo=None):
    d = f'<span class="d">{esc(detalhe)}</span>' if detalhe else ""
    n = f'<span class="n">{esc(numero)}</span>' if numero else ""
    md(f'<div class="cm-secao">{n}'
       f'<span class="t">{esc(titulo)}</span>{d}</div>', alvo)


def fala(texto_html: str, avatar: str | None = None, alvo=None, quem: str = "CamIA"):
    """Fala da CamIA. texto_html já pode conter <b> (vem da persona/curadoria)."""
    img = f'<img src="{avatar_data_uri(avatar)}" alt="">' if avatar and avatar_data_uri(avatar) else ""
    md(f'<div class="cm-fala">{img}<div><div class="quem">{esc(quem)}</div>'
       f'<div class="txt">{sem_emoji(texto_html)}</div></div></div>', alvo)


def atencao(texto: str, rotulo: str = "Segurança clínica", alvo=None):
    md(f'<div class="cm-aviso-box cm-atencao"><span class="rot">{esc(rotulo)}</span>{texto}</div>', alvo)


def neutro(texto: str, rotulo: str = "Sem evidência na base", alvo=None):
    md(f'<div class="cm-aviso-box cm-neutro"><span class="rot">{esc(rotulo)}</span>{texto}</div>', alvo)


def ia_pede_ajuda(texto: str, motivos: list[str] | None = None, alvo=None):
    """Aviso da confiança baixa no box: a CamIA sugere chamar a professora."""
    lista = "".join(f"<li>{esc(m)}</li>" for m in (motivos or [])[:3])
    md(f'<div class="cm-aviso-box cm-ajuda"><span class="rot">A CamIA está insegura</span>{texto}'
       f'{f"<ul>{lista}</ul>" if lista else ""}</div>', alvo)


def trilha(passos: list[dict], atual: int, feitos: set, alvo=None):
    itens = []
    for i, p in enumerate(passos):
        cls = "atual" if i == atual else ("feito" if i in feitos else "")
        marca = "✓" if (i in feitos and i != atual) else f"{i+1:02d}"
        itens.append(f'<li class="{cls}"><span class="n">{marca}</span>{esc(p["titulo"])}</li>')
    md(f'<div class="cm-trilha-rot">Fluxo universal</div><ol class="cm-trilha">{"".join(itens)}</ol>', alvo)


def segmentos(total: int, atual: int, feitos: set, alvo=None):
    segs = "".join(
        f'<i class="{"atual" if i == atual else ("feito" if i in feitos else "")}"></i>'
        for i in range(total))
    md(f'<div class="cm-segs">{segs}</div>', alvo)


def selo(s: dict) -> str:
    return (f'<span class="cm-selo" style="color:{s.get("fg", TINTA)}">'
            f'<i style="background:{s.get("fg", TINTA)}"></i>{esc(s.get("rotulo", ""))}</span>')


def ficha(pares: list[tuple[str, str, bool]]):
    cels = "".join(f'<div><div class="k">{esc(k)}</div><div class="v{" mono" if mono else ""}">'
                   f'{esc(v) or "—"}</div></div>' for k, v, mono in pares)
    md(f'<div class="cm-ficha">{cels}</div>')


def lista_def(pares: list[tuple[str, str]]):
    linhas = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v) if v else '<span class=cm-vazio>—</span>'}</dd>"
                     for k, v in pares)
    md(f'<dl class="cm-dl">{linhas}</dl>')


# ------------------------------------------------- classificação de urgência
# As 5 cores clínicas vêm do módulo de classificação (cor_hex / cor_texto) e
# só aparecem aqui: chip, faixa e seletor.
def _vars(c: dict) -> str:
    return f'--c:{c.get("cor_hex", "#9AA8AC")};--t:{c.get("cor_texto", "#FFFFFF")}'


def chip_classificacao(c: dict | None, cheio: bool = False) -> str:
    if not c:
        return '<span class="cm-tri-chip" style="--c:#C9D2D4"><i></i>Não classificado</span>'
    return (f'<span class="cm-tri-chip{" cheio" if cheio else ""}" style="{_vars(c)}">'
            f'<i></i>{esc(c.get("rotulo", ""))}</span>')


def faixa_classificacao(c: dict, rodape: str = "", alvo=None):
    rot = c.get("rotulo_faixa") or c.get("rotulo", "").upper()
    md(f'<div class="cm-tri-faixa" style="{_vars(c)}"><div class="rot">{esc(rot)}</div>'
       f'<div class="def">{esc(c.get("definicao", ""))}'
       f'{f"<small>{esc(rodape)}</small>" if rodape else ""}</div></div>', alvo)


def css_seletor_classificacao(niveis: list[dict], selecionado: str | None):
    """Pinta os botões do seletor (containers com key tri_<codigo>)."""
    regras = []
    for n in niveis:
        k = f'.st-key-tri_{n["codigo"]} button'
        regras.append(f'{k} {{ justify-content:flex-start; text-align:left; border-left:10px solid {n["cor_hex"]} !important;'
                      f' padding:10px 14px; min-height:0; background:var(--superficie); }}')
        regras.append(f'{k} p {{ text-align:left; font-weight:500; }}')
        regras.append(f'{k} > div, {k} [data-testid="stMarkdownContainer"] {{ justify-content:flex-start; text-align:left; width:100%; }}')
        regras.append(f'{k}:hover {{ border-color:{n["cor_hex"]} !important; color:var(--tinta); }}')
        if n["codigo"] == selecionado:
            regras.append(f'{k}, {k}:hover, {k}:focus {{ background:{n["cor_hex"]} !important; color:{n["cor_texto"]} !important;'
                          f' border-color:{n["cor_hex"]} !important; }}')
            regras.append(f'{k} p {{ font-weight:600; color:{n["cor_texto"]}; }}')
    md("<style>" + "\n".join(regras) + "</style>")


# ------------------------------------------------ sugestão de urgência (triagem)
def caso_parecido(n: dict, resumo: str, sim: float, alvo=None):
    md(f'<div class="cm-viz"><div>{chip_classificacao(n, cheio=True)}</div>'
       f'<div class="r">{esc(resumo)}</div><div class="s">{sim:.2f}</div></div>', alvo)


# ------------------------------------------------ grifo e encaminhamento
LEGENDA_GRIFO = {
    "alerta": "sinal de emergência (força Vermelho)",
    "atencao": "sinal que segura em Laranja ou acima",
    "anamnese": "item da anamnese",
    "palavra": "palavra que o modelo associa à cor",
    "negado": "citado com negação (não pesou)",
}


def relato_grifado(texto: str, trechos: list[dict], alvo=None):
    """Relato com os trechos que pesaram marcados (passe o mouse para ver o motivo)."""
    partes, pos = [], 0
    for t in sorted(trechos, key=lambda x: x["ini"]):
        if t["ini"] < pos:
            continue
        partes.append(esc(texto[pos:t["ini"]]))
        partes.append(f'<mark class="g-{t["tipo"]}" title="{esc(t["rotulo"])}">{esc(texto[t["ini"]:t["fim"]])}</mark>')
        pos = t["fim"]
    partes.append(esc(texto[pos:]))
    usados = [k for k in LEGENDA_GRIFO if any(t["tipo"] == k for t in trechos)]
    leg = "".join(f'<span><mark class="g-{k}">abc</mark> {LEGENDA_GRIFO[k]}</span>' for k in usados)
    corpo = "".join(partes).replace("\r", "").replace("\n", "<br>")
    md(f'<div class="cm-grifo">{corpo}</div>'
       + (f'<div class="cm-legenda">{leg}</div>' if leg else ""), alvo)


def caixa_encaminhamento(n: dict, enc: dict, selo: str, alvo=None):
    passos = "".join(f"<li>{esc(p)}</li>" for p in enc["passos"])
    md(f'<div class="cm-enc" style="{_vars(n)}">'
       f'<span class="cm-selo{" ok" if enc["validado"] else ""}">{esc(selo)}</span>'
       f'<div class="res">{esc(enc["resumo"])}</div>'
       + (f'<div class="tempo">⏱ {esc(enc["tempo_linha"])}</div>' if enc.get("tempo_linha") else "")
       + f'<ol>{passos}</ol>'
       + (f'<div class="volta"><b>Orientação ao paciente:</b> {esc(enc["voltar_se"])}</div>' if enc["voltar_se"] else "")
       + '</div>', alvo)


# =================================================================
# Interface 3.0: visual "saúde moderna" (cartões, ícones, degradês azuis)
# =================================================================
# Ícones de traço (24x24, stroke=currentColor), desenhados para a CamIA.
_ICONES = {
    "mic": '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><path d="M12 19v3"/>',
    "arquivo": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M16 13H8M16 17H8M10 9H8"/>',
    "escudo": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
    "base": '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/>',
    "chip": '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2M15 20v2M2 15h2M2 9h2M20 15h2M20 9h2M9 2v2M9 20v2"/>',
    "pulso": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "medidor": '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
    "lupa": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "marca_texto": '<path d="m9 11-6 6v3h9l3-3"/><path d="m22 12-4.6 4.6a2 2 0 0 1-2.8 0l-5.2-5.2a2 2 0 0 1 0-2.8L14 4"/>',
    "decisao": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m16 11 2 2 4-4"/>',
    "rota": '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
    "baixar": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    "cadeado": '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    "pessoas": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    "engrenagem": '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z"/>',
}


def icone(nome: str, tam: int = 20) -> str:
    return (f'<svg width="{tam}" height="{tam}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
            f'{_ICONES.get(nome, "")}</svg>')


CSS_MODERNO = """
<style>
:root {
  --sombra: 0 1px 2px rgba(16,58,68,.05), 0 8px 28px -10px rgba(16,94,112,.20);
  --sombra-forte: 0 2px 4px rgba(16,58,68,.06), 0 18px 40px -16px rgba(16,94,112,.32);
  --raio: 22px; --raio-p: 14px;
  --azul-suave:#E6F4F7; --azul-medio:#CBEAF0; --teal-escuro:#0A4D5A;
}

/* Fundo com degradês suaves em azul USP */
[data-testid="stAppViewContainer"], .stApp {
  background:
    radial-gradient(900px 420px at 92% -6%, rgba(100,196,210,.28), transparent 60%),
    radial-gradient(700px 380px at -8% 18%, rgba(16,148,171,.10), transparent 60%),
    linear-gradient(180deg, #F4FAFB 0%, #FAFBFB 55%, #F6FAFB 100%) !important;
}
.block-container { max-width: 1240px; padding-top: 1.6rem; }
h1, h2, h3, h4 { font-family: "Open Sans", system-ui, sans-serif !important; font-weight: 700 !important;
  letter-spacing: -0.02em; }

/* Barra lateral */
section[data-testid="stSidebar"] { background: linear-gradient(180deg, #EAF6F8 0%, #F6FAFB 100%) !important; }
[data-testid="stSidebarNav"] a { border-radius: 12px; }
[data-testid="stSidebarNav"] a[aria-current="page"] { background: #FFFFFF; box-shadow: var(--sombra); }

/* Botões em pílula */
.stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
  border-radius: 999px !important; padding-left: 1.1rem; padding-right: 1.1rem;
  transition: transform .12s ease, box-shadow .12s ease; }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background: linear-gradient(135deg, #0B6F81 0%, #1094AB 100%) !important; border: none !important;
  box-shadow: 0 8px 20px -8px rgba(11,111,129,.65); }
.stButton > button[kind="primary"]:hover { transform: translateY(-1px);
  box-shadow: 0 12px 24px -8px rgba(11,111,129,.75); }
.stButton > button[kind="primary"]:disabled { background: #B9C7CA !important; box-shadow: none; }

/* Campos arredondados */
.stTextArea textarea, .stTextInput input, .stNumberInput input { border-radius: 14px !important; }
[data-baseweb="textarea"], [data-baseweb="input"], [data-baseweb="base-input"] { border-radius: 14px !important; }
.stTextArea textarea { font-size: 1.02rem; line-height: 1.65; padding: 14px 16px; }
[data-testid="stExpander"] details { border-radius: var(--raio-p) !important; }
[data-testid="stAudioInput"] > div { border-radius: var(--raio-p); }
[data-testid="stFileUploaderDropzone"] { border-radius: var(--raio-p); }
[data-testid="stTabs"] [data-baseweb="tab-list"] { gap: 6px; flex-wrap: wrap; }
[data-testid="stTabs"] button[role="tab"] { border-radius: 999px; padding: 6px 14px; background: #FFFFFF;
  border: 1px solid var(--linha); }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] { background: var(--azul-texto); color: #fff; border-color: var(--azul-texto); }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] p { color: #fff; }
[data-testid="stTabs"] [data-baseweb="tab-highlight"], [data-testid="stTabs"] [data-baseweb="tab-border"] { display: none; }
[data-testid="stForm"] { background: #FFFFFF; border-radius: var(--raio) !important; box-shadow: var(--sombra);
  border: 1px solid rgba(203,234,240,.9) !important; padding: 22px 24px !important; }
[data-testid="stMetric"] { background: #FFFFFF; border-radius: var(--raio-p); padding: 14px 16px; box-shadow: var(--sombra); }
[data-testid="stAlertContainer"] { border-radius: var(--raio-p) !important; }

/* Cartões: containers com key começando por "card" */
[class*="st-key-card"] { background: #FFFFFF; border-radius: var(--raio); box-shadow: var(--sombra);
  border: 1px solid rgba(203,234,240,.9); padding: 22px 24px 20px; }
/* Espaçamento uniforme: 24px entre todos os blocos (linhas, colunas e cartões empilhados) */
.block-container > div > [data-testid="stVerticalBlock"],
.block-container > [data-testid="stVerticalBlock"] { gap: 24px; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] > [class*="st-key-card"]),
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [class*="st-key-card"]) { gap: 24px !important; }
/* O Streamlit puxa cada texto 16px para cima; nos blocos soltos isso encolhia o espaço */
[data-testid="stMarkdownContainer"]:has(> .cm-hero), [data-testid="stMarkdownContainer"]:has(> .cm-mini),
[data-testid="stMarkdownContainer"]:has(> .cm-rodape), [data-testid="stMarkdownContainer"]:has(> .cm-pag) { margin-bottom: 0 !important; }
.st-key-card_relato [data-testid="stMarkdownContainer"]:has(> .cm-mini) { margin-bottom: -16px !important; }
/* Cartões lado a lado com a mesma altura (sem buraco branco embaixo do mais curto) */
[data-testid="stColumn"]:has([class*="st-key-card"]) { align-self: stretch; }
[data-testid="stColumn"]:has([class*="st-key-card"]) > [data-testid="stVerticalBlock"] { height: 100%; gap: 24px; }
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-card"]):last-child { flex: 1 1 auto; }
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [class*="st-key-card"]):last-child > [class*="st-key-card"],
[data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [class*="st-key-card"]:last-child { height: 100%; }
/* A caixa de urgência acompanha a rolagem dentro do cartão enquanto o relato é longo */
.st-key-urg_fixo, [data-testid="stLayoutWrapper"]:has(> .st-key-urg_fixo) { position: sticky; top: 64px; z-index: 2; }
/* Interface 3.7: com confiança e "o que mudaria a cor?" o cartão pode passar da altura da tela; rola por dentro */
.st-key-urg_fixo { max-height: calc(100vh - 80px); overflow-y: auto; overflow-x: hidden; scrollbar-width: thin; }
/* Caixa do relato: mostra o texto inteiro, sem barra de rolagem interna */
.st-key-card_relato textarea { min-height: 220px; overflow-y: hidden; resize: none; }

/* Topo (hero compacto) */
.cm-hero { position: relative; overflow: hidden; display: grid; grid-template-columns: 1fr auto; gap: 28px;
  align-items: center; padding: 26px 32px; margin: 0; border-radius: 28px;
  background: linear-gradient(120deg, #FFFFFF 0%, #F1FAFB 45%, #DDF1F5 100%);
  border: 1px solid rgba(203,234,240,.9); box-shadow: var(--sombra-forte); }
.cm-hero::before { content:""; position:absolute; right:-80px; top:-120px; width:380px; height:380px;
  border-radius:50%; background: radial-gradient(circle at 40% 40%, rgba(100,196,210,.45), rgba(16,148,171,.12) 60%, transparent 70%); }
.cm-hero::after { content:""; position:absolute; left:0; top:0; height:4px; width:100%;
  background: linear-gradient(90deg, #1094AB 0%, #64C4D2 85%, #FCB421 85%, #FCB421 100%); }
.cm-hero > * { position: relative; }
.cm-pilula { display:inline-flex; align-items:center; gap:8px; padding:6px 14px 6px 10px; border-radius:999px;
  background:#FFFFFF; border:1px solid var(--azul-medio); color: var(--azul-texto); font-size:.8rem; font-weight:600;
  box-shadow: 0 2px 8px -4px rgba(16,94,112,.25); }
.cm-pilula svg { color: var(--azul); }
.cm-hero h1 { font-size: 2.35rem !important; line-height: 1.12 !important; margin: 12px 0 8px !important;
  padding: 0 !important; color: var(--tinta) !important; }
.cm-hero h1 em { font-style: normal; color: var(--azul-texto);
  background: linear-gradient(90deg, #0B6F81, #1094AB); -webkit-background-clip: text; background-clip: text;
  -webkit-text-fill-color: transparent; }
.cm-hero p.lead { font-size: 1rem; color: var(--tinta-2); margin: 0; max-width: 62ch; line-height: 1.55; }
.cm-hero-dir { display:flex; align-items:center; gap:18px; }
.cm-hero-foto { width: 128px; height: 128px; border-radius: 50%; padding: 6px;
  background: linear-gradient(135deg, #64C4D2, #1094AB); box-shadow: var(--sombra-forte); }
.cm-hero-foto img { width:100%; height:100%; border-radius:50%; object-fit:cover; object-position:50% 18%;
  border: 4px solid #FFFFFF; }
.cm-stats { display:flex; flex-direction:column; gap:10px; }
.cm-stat { display:flex; align-items:center; gap:10px; background:#FFFFFF; border-radius:16px; padding:9px 14px 9px 10px;
  box-shadow: var(--sombra); min-width: 210px; }
.cm-stat .ic { width:34px; height:34px; border-radius:50%; display:grid; place-items:center;
  background: var(--azul-suave); color: var(--azul-texto); flex: none; }
.cm-stat .ic.off { background:#F1F3F3; color: var(--tinta-3); }
.cm-stat b { display:block; font-size:.95rem; color: var(--tinta); line-height:1.2; }
.cm-stat span { display:block; font-size:.8rem; color: var(--tinta-3); line-height:1.25; }

/* Título de cartão: ícone em círculo + título + subtítulo */
.cm-ct { display:flex; align-items:center; gap:14px; margin: 0 0 14px; }
.cm-ct .ic { width:44px; height:44px; border-radius:14px; display:grid; place-items:center; flex:none;
  background: linear-gradient(135deg, #E6F4F7, #CBEAF0); color: var(--azul-texto); }
.cm-ct .t { font-size:1.18rem; font-weight:700; color: var(--tinta); line-height:1.2; letter-spacing:-.01em; }
.cm-ct .s { font-size:.9rem; color: var(--tinta-3); margin-top:2px; }
.cm-ct .n { margin-left:auto; font-family: var(--mono); font-size:.8rem; font-weight:500; color: var(--teal-escuro);
  background: var(--azul-suave); border-radius: 999px; padding: 3px 10px; }

/* Caixa de urgência (cores de triagem só aqui) */
.cm-sug { border-radius: 20px; padding: 24px 26px; box-shadow: 0 16px 36px -18px rgba(0,0,0,.45);
  position: relative; overflow: hidden; }
.cm-sug::after { content:""; position:absolute; right:-60px; top:-60px; width:200px; height:200px; border-radius:50%;
  background: rgba(255,255,255,.14); }
.cm-sug .cor { font-family: "Open Sans", system-ui, sans-serif; font-size: 2.5rem; font-weight: 800;
  letter-spacing: -.02em; }
.cm-sug-vazio { border-radius: 20px; border: 2px dashed var(--azul-medio); background:
  linear-gradient(135deg, #F7FCFD, #EEF8FA); color: var(--tinta-2); padding: 34px 24px; }
.cm-sug-vazio .ic { width:56px; height:56px; margin:0 auto 10px; border-radius:50%; display:grid; place-items:center;
  background:#FFFFFF; color: var(--azul-texto); box-shadow: var(--sombra); }
.cm-sug-vazio b { display:block; color: var(--tinta); font-size: 1.05rem; margin-bottom: 4px; }
.cm-escala { display:flex; gap:6px; margin-top: 16px; }
.cm-escala i { flex:1; height:8px; border-radius:999px; background: var(--c); opacity: .35; }
.cm-escala i.on { opacity: 1; outline: 2px solid #FFFFFF; box-shadow: 0 0 0 3px var(--c); }
.cm-escala-rot { display:flex; justify-content:space-between; font-size:.76rem; color: var(--tinta-3); margin-top:6px; }

/* Peças internas mais suaves */
.cm-grifo { border-radius: var(--raio-p); background: #FBFDFD; }
.cm-viz { border-bottom: 1px solid var(--linha-2); }
.cm-tri-chip.cheio { border-radius: 999px; }
.cm-enc { border-radius: var(--raio-p); }
.cm-aviso-box { border-radius: var(--raio-p); }
.cm-mini { display:flex; align-items:center; gap:10px; padding:10px 14px; border-radius: var(--raio-p);
  background:#F3F6F6; color: var(--tinta-2); font-size:.88rem; margin: 0; }
.cm-mini svg { flex:none; color: var(--tinta-3); }

/* Rodapé em faixa */
.cm-rodape { margin-top: 0; border-radius: 24px; padding: 22px 28px; display:flex; gap:20px; align-items:center;
  background: linear-gradient(120deg, #0A4D5A 0%, #0B6F81 60%, #1094AB 100%); color: #EAF7F9;
  box-shadow: var(--sombra-forte); }
.cm-rodape .ic { width:48px; height:48px; border-radius:50%; display:grid; place-items:center; flex:none;
  background: rgba(255,255,255,.14); color:#FFFFFF; }
.cm-rodape b { color:#FFFFFF; font-size:1.05rem; display:block; margin-bottom:2px; }
.cm-rodape span { font-size:.88rem; line-height:1.5; }
.cm-rodape code { color:#FFFFFF; background: rgba(255,255,255,.14); }

/* Cabeçalho de página (Administração) */
.cm-pag { display:flex; align-items:center; gap:16px; margin: 0; }
.cm-pag .ic { width:56px; height:56px; border-radius:18px; display:grid; place-items:center;
  background: linear-gradient(135deg, #0B6F81, #1094AB); color:#FFFFFF; box-shadow: 0 10px 24px -10px rgba(11,111,129,.7); }
.cm-pag h1 { margin:0 !important; padding:0 !important; font-size: 2rem !important; }
.cm-pag p { margin: 2px 0 0; color: var(--tinta-3); font-size: .92rem; }

/* Palavras-chave do caso: neutras (as 5 cores são só da triagem) */
.cm-chaves { margin: 2px 0 14px; }
.cm-chaves .k { font-size:.72rem; text-transform:uppercase; letter-spacing:.1em; color: var(--tinta-3);
  margin-bottom:6px; font-weight:600; }
.cm-chaves .lista { display:flex; flex-wrap:wrap; gap:6px; }
.cm-chave { display:inline-flex; align-items:center; padding:4px 11px; border-radius:999px; font-size:.86rem;
  background:#FFFFFF; color: var(--tinta); border:1px solid #CFD8DA; line-height:1.35; }
.cm-chave.perfil { background: var(--azul-suave); border-color: var(--azul-medio); font-weight:700; color: var(--teal-escuro); }
.cm-chave.alergia { border:1.5px solid var(--tinta); font-weight:700; }
.cm-chave small { color: var(--tinta-3); font-size:.7rem; margin-right:5px; text-transform:uppercase; letter-spacing:.06em; }

/* Direcionamento (3 destinos) e hipóteses: neutros, azul USP (as 5 cores são só da triagem) */
.cm-dest { border:1px solid var(--linha); border-radius:16px; background:#FFFFFF; padding:12px 14px; margin:12px 0 4px; }
.cm-dest .k { font-size:.72rem; text-transform:uppercase; letter-spacing:.1em; color: var(--tinta-3); font-weight:600; }
.cm-dest .trio { display:grid; grid-template-columns: repeat(3, 1fr); gap:6px; margin:8px 0; }
.cm-dest .trio span { text-align:center; font-size:.8rem; padding:7px 6px; border-radius:10px; color: var(--tinta-3);
  border:1px dashed #CFD8DA; line-height:1.25; }
.cm-dest .trio span.on { border:2px solid var(--azul-texto); background: var(--azul-bg); color: var(--tinta); font-weight:700; }
.cm-dest .res { font-size:.9rem; color: var(--tinta); }
.cm-dest ul { margin:6px 0 0 18px; padding:0; font-size:.86rem; color: var(--tinta-2); }
.cm-dest .obs { font-size:.84rem; color: var(--tinta-2); margin-top:6px; }
.cm-dest .aten { margin-top:8px; padding-top:8px; border-top:1px solid var(--linha-2); font-size:.84rem; color: var(--tinta-2); }
.cm-dest .aten b { color: var(--tinta); }
.cm-hip { border:1px solid var(--linha); border-radius:14px; background:#FFFFFF; padding:11px 14px; margin:8px 0; }
.cm-hip .t { display:flex; justify-content:space-between; gap:10px; align-items:baseline; }
.cm-hip .t b { font-size:.98rem; color: var(--tinta); }
.cm-hip .t small { font-size:.7rem; text-transform:uppercase; letter-spacing:.08em; color: var(--azul-texto); white-space:nowrap; font-weight:700; }
.cm-hip .apoio { margin:6px 0 0; display:flex; flex-wrap:wrap; gap:5px; }
.cm-hip .apoio span { font-size:.8rem; background: var(--azul-bg); border-radius:8px; padding:2px 8px; color: var(--tinta); }
.cm-hip .contra { font-size:.8rem; color: var(--tinta-3); margin-top:5px; }
.cm-hip .conf { font-size:.82rem; color: var(--tinta-2); margin-top:6px; }
.cm-hip-aviso { font-size:.8rem; color: var(--tinta-3); margin: 2px 0 6px; }
/* Grau de confiança e "o que mudaria a cor?" (Interface 3.7): neutros; só os chips levam a cor da triagem */
.cm-conf { border:1px solid var(--linha); border-radius:14px; background:#FFFFFF; padding:10px 14px; margin:10px 0 4px; }
.cm-conf.baixa { border:2px solid var(--tinta); background:#F4F6F7; }
.cm-conf .k { font-size:.72rem; text-transform:uppercase; letter-spacing:.1em; color: var(--tinta-3); font-weight:600; }
.cm-conf .msg { font-size:.95rem; color: var(--tinta); font-weight:700; margin-top:3px; }
.cm-conf.alta .msg { font-weight:600; font-size:.9rem; color: var(--tinta-2); }
.cm-conf ul { margin:5px 0 0 18px; padding:0; font-size:.84rem; color: var(--tinta-2); }
.cm-cf { border:1px solid var(--linha); border-radius:14px; background:#FFFFFF; padding:10px 14px; margin:10px 0 4px; }
.cm-cf .k { font-size:.72rem; text-transform:uppercase; letter-spacing:.1em; color: var(--tinta-3); font-weight:600; }
.cm-cf .g { margin-top:8px; }
.cm-cf .g .cab { font-size:.86rem; color: var(--tinta); font-weight:600; display:flex; gap:6px; align-items:center; flex-wrap:wrap; }
.cm-cf details.g summary { cursor:pointer; list-style:none; }
.cm-cf details.g summary::-webkit-details-marker { display:none; }
.cm-cf details.g[open] summary { margin-bottom:2px; }
.cm-cf .fat { display:flex; flex-wrap:wrap; gap:5px; margin-top:5px; }
.cm-cf .fat span { font-size:.8rem; border-radius:8px; padding:2px 8px; background: var(--azul-bg); color: var(--tinta); }
.cm-cf .fat span.negado { background:#F1F3F3; color: var(--tinta-3); text-decoration: line-through; }
.cm-cf .fat span.respondido { background:#F1F3F3; color: var(--tinta-2); }
.cm-cf .leg { font-size:.76rem; color: var(--tinta-3); margin-top:8px; }

@media (max-width: 900px) {
  .cm-hero { grid-template-columns: 1fr; padding: 22px; }
  .cm-hero-dir { display: none; }
  .st-key-urg_fixo, [data-testid="stLayoutWrapper"]:has(> .st-key-urg_fixo) { position: static; }
  .st-key-urg_fixo { max-height: none; overflow: visible; }
}
</style>
"""


def aplicar_estilo():
    """Estilo base + Interface 3.0."""
    st.markdown(CSS + CSS_MODERNO, unsafe_allow_html=True)


def hero(avatar: str, llm_ok: bool, modelo: str, n_casos: int, voz_ok: bool):
    """Topo compacto: chamada + foto da CamIA + três indicadores de estado."""
    uri = avatar_data_uri(avatar, 256)
    foto = f'<div class="cm-hero-foto"><img src="{uri}" alt=""></div>' if uri else ""

    def stat(ic, titulo, sub, ok=True):
        return (f'<div class="cm-stat"><div class="ic{"" if ok else " off"}">{icone(ic, 18)}</div>'
                f'<div><b>{esc(titulo)}</b><span>{esc(sub)}</span></div></div>')

    stats = (stat("base", f"{n_casos} casos" if n_casos else "Sem casos", "de referência classificados", bool(n_casos))
             + stat("chip", "IA local ativa" if llm_ok else "IA local desligada", modelo if llm_ok else "funciona só com os casos", llm_ok)
             + stat("mic", "Voz pronta" if voz_ok else "Voz indisponível", "transcrição no próprio Mac" if voz_ok else "digite o relato", voz_ok))
    md(f"""
    <div class="cm-hero">
      <div>
        <span class="cm-pilula">{icone("pulso", 16)}Apoio ao estagiário · Urgência odontológica</span>
        <h1>Do relato à <em>cor de urgência</em>, com segurança.</h1>
        <p class="lead">Fale ou digite o relato do paciente. A CamIA sugere a classificação, mostra o que pesou
        e os casos parecidos. Quem decide é o clínico.</p>
      </div>
      <div class="cm-hero-dir">{foto}<div class="cm-stats">{stats}</div></div>
    </div>""")


def titulo_cartao(ic: str, titulo: str, sub: str = "", numero: str = "", alvo=None):
    n = f'<span class="n">{esc(numero)}</span>' if numero else ""
    s = f'<div class="s">{esc(sub)}</div>' if sub else ""
    md(f'<div class="cm-ct"><div class="ic">{icone(ic, 22)}</div>'
       f'<div><div class="t">{esc(titulo)}</div>{s}</div>{n}</div>', alvo)


def titulo_pagina(ic: str, titulo: str, sub: str = ""):
    md(f'<div class="cm-pag"><div class="ic">{icone(ic, 26)}</div><div><h1>{esc(titulo)}</h1>'
       f'{f"<p>{esc(sub)}</p>" if sub else ""}</div></div>')


def palavras_chave(chaves: list[dict], titulo: str = "Dados do caso", alvo=None):
    """Chips neutros com o que importa do paciente ('41 anos · diabético · dor
    intensa'). Nunca usam as cores da triagem."""
    if not chaves:
        return
    itens = "".join(f'<span class="cm-chave {esc(c["tipo"])}" title="{esc(c.get("nome_tipo", ""))}">'
                    f'{"<small>alergia</small>" if c["tipo"] == "alergia" else ""}'
                    f'{esc(re.sub(r"^alergia (a )?", "", c["rotulo"]) if c["tipo"] == "alergia" else c["rotulo"])}</span>'
                    for c in chaves)
    md(f'<div class="cm-chaves"><div class="k">{esc(titulo)}</div><div class="lista">{itens}</div></div>', alvo)


def mini_aviso(ic: str, texto_html: str, alvo=None):
    md(f'<div class="cm-mini">{icone(ic, 18)}<div>{texto_html}</div></div>', alvo)


def rodape(texto_html: str):
    md(f'<div class="cm-rodape"><div class="ic">{icone("escudo", 24)}</div><div>'
       f'<b>A cor é uma sugestão. Quem decide é o clínico responsável.</b><span>{texto_html}</span></div></div>')


def caixa_sugestao(n: dict | None, confianca: str = "", meta: str = "", alvo=None,
                   niveis: list[dict] | None = None):
    """Caixa grande e colorida com a cor sugerida (ou o convite antes da análise).
    Com `niveis`, mostra embaixo a escala das 5 cores com a sugerida em destaque."""
    if not n:
        md(f'<div class="cm-sug-vazio" style="text-align:center"><div class="ic">{icone("medidor", 26)}</div>'
           '<b>A classificação aparece aqui</b>Escreva ou dite o relato e clique em '
           '<b style="display:inline">Classificar urgência</b>.</div>', alvo)
        return
    escala = ""
    if niveis:
        barras = "".join(f'<i class="{"on" if x["cor"] == n.get("cor") else ""}" style="--c:{x["cor_hex"]}" '
                         f'title="{esc(x["cor"].capitalize())}"></i>' for x in niveis)
        escala = (f'<div class="cm-escala">{barras}</div><div class="cm-escala-rot">'
                  f'<span>Mais grave</span><span>Menos grave</span></div>')
    md(f'<div class="cm-sug" style="{_vars(n)}"><div class="k">Sugestão da CamIA'
       f'{f" · confiança {esc(confianca)}" if confianca else ""}</div>'
       f'<div class="cor">{esc(n.get("cor", "").capitalize())} · {esc(n.get("rotulo", ""))}</div>'
       f'<div class="def">{esc(n.get("definicao", ""))}</div>'
       + (f'<div class="tempo">⏱ Tempo máximo de espera: {esc(n.get("tempo_curto", ""))}</div>'
          if n.get("tempo_curto") else "")
       + f'{f"<div class=meta>{esc(meta)}</div>" if meta else ""}</div>{escala}', alvo)


def caixa_destino(dd: dict, selo_txt: str = "", compacto: bool = False, alvo=None):
    """Direcionamento: os 3 destinos lado a lado, o sugerido em destaque (neutro,
    nunca nas cores da triagem), com o motivo e os cuidados de saúde geral."""
    ordem = ["Urgência odontológica", "Avaliação médica", "Agendamento eletivo"]
    trio = "".join(f'<span class="{"on" if r == dd["rotulo"] else ""}">{esc(r)}</span>' for r in ordem)
    motivos = "" if compacto else "".join(f"<li>{esc(m)}</li>" for m in dd["motivos"][:4])
    aten = ""
    if dd.get("atencao") and not compacto:
        aten = ('<div class="aten"><b>Atenção à saúde geral:</b> ' + " ".join(esc(a) for a in dd["atencao"]) + "</div>")
    md(f'<div class="cm-dest"><div class="k">Direcionamento sugerido'
       f'{f" · {esc(selo_txt)}" if selo_txt else ""}</div>'
       f'<div class="trio">{trio}</div>'
       + ("" if compacto else f'<div class="res">{esc(dd["resumo"])}</div>')
       + (f'<ul>{motivos}</ul>' if motivos else "")
       + (f'<div class="obs">{esc(dd["observacao"])}</div>' if dd.get("observacao") else "")
       + aten + '</div>', alvo)


def lista_hipoteses(hs: list, aviso: str, alvo=None):
    """Hipóteses (da lista curada) com os trechos do relato que apoiam cada uma."""
    md(f'<div class="cm-hip-aviso">{esc(aviso)}</div>', alvo)
    for h in hs:
        apoio = "".join(f'<span title="{esc(a["descricao"])}">{esc(a["trecho"])}</span>' for a in h.apoio)
        contra = ("; ".join(esc(c["descricao"].lower()) for c in h.contra))
        forca = "lida pelo LLM" if h.pelo_llm and not h.pontos else h.forca
        if h.pelo_llm and h.pontos:
            forca += " · LLM concorda"
        md(f'<div class="cm-hip"><div class="t"><b>{esc(h.nome)}</b><small>{esc(forca)}</small></div>'
           f'<div class="apoio">{apoio}</div>'
           + (f'<div class="contra">Pesou contra: {contra}.</div>' if contra else "")
           + (f'<div class="conf"><b>Conferir no exame:</b> {esc(h.conferir)}</div>' if h.conferir else "")
           + '</div>', alvo)


def caixa_confianca(det: dict, selo_txt: str = "", alvo=None):
    """Grau de confiança com os motivos. Baixa = caixa de tinta escura (alerta de
    segurança nunca usa as cores da triagem)."""
    if not det:
        return
    nivel = det["nivel"]
    cls = {"baixa": "baixa", "média": "media", "alta": "alta"}[nivel]
    mot = "".join(f"<li>{esc(m['texto'])}</li>" for m in det["motivos"][:4])
    md(f'<div class="cm-conf {cls}"><div class="k">Confiança {esc(nivel)}'
       f'{f" · {esc(selo_txt)}" if selo_txt else ""}</div>'
       f'<div class="msg">{esc(det["mensagem"])}</div>'
       + (f"<ul>{mot}</ul>" if mot else "") + "</div>", alvo)


def caixa_contrafactual(r: dict, niveis: list[dict], selo_txt: str = "", alvo=None):
    """'O que mudaria a cor?': fatores das regras fixas e das perguntas rápidas."""
    por_cor = {n["cor"]: n for n in niveis}

    def chip(cor):
        n = por_cor[cor]
        return chip_classificacao({**n, "rotulo": cor.capitalize()}, cheio=True)

    def curto(t):
        return re.sub(r"\s*\(.*?\)\s*$", "", t)

    grupos = []
    for g in r["sobe"]:
        fat = "".join(
            f'<span class="{esc(f["situacao"])}" title="{esc(f["descricao"])}'
            f'{" · negado no relato" if f["situacao"] == "negado" else (" · não citado: vale perguntar" if f["situacao"] == "nao_citado" else "")}">'
            f'{esc(curto(f["descricao"]))}</span>' for f in g["fatores"])
        if g["cor"] == "vermelho":
            # Os sinais de emergência são muitos: ficam recolhidos para a caixa não crescer demais
            grupos.append(f'<details class="g"><summary class="cab">Sobe para {chip("vermelho")} com qualquer '
                          f'sinal de emergência ({len(g["fatores"])}): ver</summary><div class="fat">{fat}</div></details>')
        else:
            grupos.append(f'<div class="g"><div class="cab">Sobe para {chip(g["cor"])} se houver:</div>'
                          f'<div class="fat">{fat}</div></div>')
    for d in r["desce"]:
        grupos.append(f'<div class="g"><div class="cab">Sem “{esc(curto(d["descricao"]).lower())}”, '
                      f'seria {chip(d["cor"])}</div></div>')
    if r.get("desce_todos"):
        dt = r["desce_todos"]
        grupos.append(f'<div class="g"><div class="cab">Só desce para {chip(dt["cor"])} se nenhum destes estiver '
                      'presente:</div><div class="fat">'
                      + "".join(f"<span>{esc(curto(x))}</span>" for x in dt["descricoes"]) + "</div></div>")
    if not grupos:
        grupos.append('<div class="g"><div class="cab">Nenhuma regra fixa mudaria esta cor.</div></div>')
    md(f'<div class="cm-cf"><div class="k">O que mudaria a cor?{f" · {esc(selo_txt)}" if selo_txt else ""}</div>'
       + "".join(grupos)
       + '<div class="leg">Só regras fixas e perguntas rápidas, nunca palpite do modelo. Riscado = o relato negou; '
         'os outros não foram citados: vale perguntar.</div></div>', alvo)


def altura_relato(texto: str, minimo: int = 260):
    """Altura da caixa do relato: cresce com o texto, sem barra de rolagem.
    Streamlit 1.50+ ajusta sozinho ("content"); em versões antigas, estimamos."""
    try:
        from importlib.metadata import version
        maior, menor = (int(x) for x in version("streamlit").split(".")[:2])
        if (maior, menor) >= (1, 50):
            return "content"
    except Exception:
        pass
    linhas = sum(max(1, -(-len(l) // 62)) for l in (texto or "").split("\n"))
    return max(minimo, 40 + linhas * 27)


# =================================================================
# Fila virtual e boxes (Interface 3.8)
# =================================================================
_ICONES["fila"] = '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="3.5" cy="6" r="1.5"/><circle cx="3.5" cy="12" r="1.5"/><circle cx="3.5" cy="18" r="1.5"/>'
_ICONES["box"] = '<rect width="18" height="14" x="3" y="4" rx="2"/><path d="M8 21h8M12 18v3"/>'
_ICONES["relogio"] = '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'
_ICONES["ajuda"] = '<circle cx="12" cy="12" r="9"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>'

CSS_FILA = """
<style>
.cm-boxes { display:grid; grid-template-columns: repeat(5, minmax(0,1fr)); gap:12px; }
.cm-box { background:#FFFFFF; border-radius: var(--raio-p); box-shadow: var(--sombra); border:2px solid var(--linha-2);
  min-height:122px; overflow:hidden; }
.cm-box .n { font-size:.74rem; font-weight:800; letter-spacing:.06em; text-transform:uppercase; color:var(--tinta-3);
  display:flex; justify-content:space-between; gap:6px; padding:8px 12px; background:#EEF3F4; }
.cm-box .n small { font-weight:600; letter-spacing:0; text-transform:none; }
.cm-box .s { font-size:1.5rem; font-weight:700; color:var(--tinta); margin:6px 12px 0; font-family: var(--mono); }
.cm-box .e { font-size:.82rem; color:var(--tinta-2); margin:2px 12px 10px; }
.cm-box.ocupado { border-color: var(--c); background: color-mix(in srgb, var(--c) 12%, #FFFFFF); }
.cm-box.ocupado .n { background: var(--c); color: var(--t); }
.cm-box.livre { border-style:dashed; border-color:#9FD3DD; }
.cm-box.emerg { border-style:dashed; border-color:#B9C7CA; background:#F4F6F6; }
.cm-box.emerg .s { color:var(--tinta-3); font-family:"Open Sans", sans-serif; font-size:1.15rem; }
.cm-box.emerg.aberto { border:3px solid #ED1C24; background:#FDE8E9; animation: cm-pisca 1.2s ease-in-out infinite; }
.cm-box.emerg.aberto .n { background:#ED1C24; color:#FFFFFF; }
.cm-box.emerg.aberto .s { color:#B3121A; font-weight:800; }
@keyframes cm-pisca { 50% { box-shadow: 0 0 0 6px rgba(237,28,36,.25); } }
.cm-box.livre .s { color:#0B6F81; font-family:"Open Sans", sans-serif; font-size:1.15rem; }
.cm-box .aj { margin:0 12px 10px; display:inline-block; font-size:.74rem; font-weight:700; background:var(--tinta); color:#fff;
  border-radius:999px; padding:2px 9px; }
.cm-fila { display:flex; flex-direction:column; gap:10px; }
/* Cada paciente: bloco cheio na cor da classificação + linha tingida da mesma cor */
.cm-fl { display:grid; grid-template-columns: 168px 92px 1fr 150px; gap:0; align-items:stretch;
  background: color-mix(in srgb, var(--c) 12%, #FFFFFF); border:2px solid var(--c); border-radius: var(--raio-p);
  overflow:hidden; box-shadow: 0 6px 18px -10px var(--c); }
.cm-fl > div { padding:12px 14px; display:flex; flex-direction:column; justify-content:center; }
.cm-fl .blk { background: var(--c); color: var(--t); gap:2px; }
.cm-fl .blk b { font-size:1.3rem; font-weight:800; letter-spacing:.04em; line-height:1.1; }
.cm-fl .blk small { font-size:.8rem; font-weight:600; }
.cm-fl .id { border-right:1px solid color-mix(in srgb, var(--c) 35%, #FFFFFF); }
.cm-fl .pos { font-weight:700; color:var(--tinta-3); font-size:.8rem; }
.cm-fl .se { font-family: var(--mono); font-weight:700; font-size:1.25rem; color:var(--tinta); }
.cm-fl .q { font-size:.92rem; color:var(--tinta); line-height:1.4; }
.cm-fl .q .selos { margin-top:6px; display:flex; gap:6px; flex-wrap:wrap; }
.cm-fl .q .selos span { font-size:.72rem; font-weight:700; border-radius:999px; padding:1px 8px; background:#FFFFFF;
  color:var(--tinta-2); border:1px solid var(--linha); }
.cm-fl .q .selos span.forte { background:var(--tinta); color:#fff; border-color:var(--tinta); }
.cm-fl .t { text-align:right; font-size:.84rem; color:var(--tinta-2); align-items:flex-end; }
.cm-fl .t b { display:block; font-size:1.05rem; color:var(--tinta); }
.cm-fl.estourou { box-shadow: 0 0 0 3px var(--tinta); }
.cm-fl.estourou .t b { color: var(--erro); }
.cm-fl.estourou .t b::before { content:"⚠ "; }
.cm-fila-vazia { text-align:center; padding:26px; color:var(--tinta-3); background:#FFFFFF; border-radius:var(--raio-p);
  border:1px dashed var(--linha); }
.cm-relogio { display:flex; gap:10px; align-items:center; flex-wrap:wrap; font-size:.9rem; color:var(--tinta-2); }
.cm-relogio b { font-family: var(--mono); font-size:1.1rem; color:var(--tinta); }
.cm-relogio .sim { background:var(--tinta); color:#fff; border-radius:999px; padding:2px 10px; font-weight:700; font-size:.78rem; }
.cm-paciente-box { border-left:12px solid var(--c); background: color-mix(in srgb, var(--c) 12%, #FFFFFF); border-radius:var(--raio-p); padding:14px 18px;
  border:1px solid var(--linha-2); }
.cm-paciente-box .se { font-family: var(--mono); font-size:2rem; font-weight:700; }
.cm-paciente-box .linha { color:var(--tinta-2); font-size:.92rem; }
@media (max-width: 900px) {
  .cm-boxes { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .cm-fl { grid-template-columns: 120px 1fr; }
  .cm-fl .q, .cm-fl .t { grid-column: span 2; text-align:left; align-items:flex-start; }
}
</style>
"""


def css_fila():
    st.markdown(CSS_FILA, unsafe_allow_html=True)


def _nivel_cor(cor: str) -> dict:
    import classificacao
    return classificacao.nivel_por_cor(cor) or {}


def relogio_fila(hora: str, simulacao: bool = False, extra: str = "", alvo=None):
    sim = '<span class="sim">MODO SIMULAÇÃO · relógio acelerado</span>' if simulacao else ""
    md(f'<div class="cm-relogio">{icone("relogio", 18)}Hora da fila <b>{esc(hora)}</b>{sim}'
       f'{f"<span>{esc(extra)}</span>" if extra else ""}</div>', alvo)


def cartoes_boxes(itens: list[dict], alvo=None):
    """itens: [{"box", "senha", "cor", "estado", "detalhe", "ajuda", "auto"}]"""
    html_ = []
    for b in itens:
        auto = '<small>automático</small>' if b.get("auto") else ""
        if not b.get("senha"):
            if b.get("reservado") and b.get("aberto"):
                html_.append(f'<div class="cm-box emerg aberto"><div class="n">Box {b["box"]} · emergência{auto}</div>'
                             f'<div class="s">ABERTO</div><div class="e">chamar o Vermelho agora</div></div>')
            elif b.get("reservado"):
                html_.append(f'<div class="cm-box emerg"><div class="n">Box {b["box"]} · emergência{auto}</div>'
                             f'<div class="s">Fechado</div><div class="e">abre só para Vermelho com os outros '
                             f'ocupados</div></div>')
            else:
                html_.append(f'<div class="cm-box livre"><div class="n">Box {b["box"]}{auto}</div>'
                             f'<div class="s">Livre</div><div class="e">pode chamar o próximo</div></div>')
            continue
        n = _nivel_cor(b["cor"])
        aj = '<span class="aj">pediu ajuda</span>' if b.get("ajuda") else ""
        det = " · " + esc(b["detalhe"]) if b.get("detalhe") else ""
        html_.append(f'<div class="cm-box ocupado" style="{_vars(n)}">'
                     f'<div class="n">Box {b["box"]} · {esc(b["cor"])}{auto}</div><div class="s">{esc(b["senha"])}</div>'
                     f'<div class="e">{esc(b["estado"])}{det}</div>{aj}</div>')
    md(f'<div class="cm-boxes">{"".join(html_)}</div>', alvo)


def lista_fila(linhas: list[dict], alvo=None):
    """linhas: [{"pos", "senha", "cor", "resumo", "tempo", "espera", "estourou", "selos": [(texto, forte)]}]"""
    if not linhas:
        md('<div class="cm-fila-vazia"><b>Ninguém esperando.</b><br>Os pacientes aparecem aqui assim que a '
           'anamnese entra e a CamIA classifica.</div>', alvo)
        return
    out = []
    for l in linhas:
        n = _nivel_cor(l["cor"])
        selos = "".join(f'<span class="{"forte" if forte else ""}">{esc(tx)}</span>' for tx, forte in l.get("selos", []))
        tempo_cor = n.get("tempo_curto", "")
        out.append(f'<div class="cm-fl{" estourou" if l.get("estourou") else ""}" style="{_vars(n)}">'
                   f'<div class="blk"><b>{esc(l["cor"].upper())}</b><small>{esc(n.get("rotulo", ""))}'
                   f'{" · " + esc(tempo_cor) if tempo_cor else ""}</small></div>'
                   f'<div class="id"><span class="pos">{l["pos"]}º na fila</span><span class="se">{esc(l["senha"])}</span></div>'
                   f'<div class="q">{esc(l["resumo"])}{f"<div class=selos>{selos}</div>" if selos else ""}</div>'
                   f'<div class="t"><b>{esc(l["tempo"])}</b>esperando {esc(l["espera"])}</div></div>')
    md(f'<div class="cm-fila">{"".join(out)}</div>', alvo)


def paciente_no_box(senha: str, cor: str, linha: str, alvo=None):
    n = _nivel_cor(cor)
    rot = cor.capitalize() + " · " + n.get("rotulo", "")
    md(f'<div class="cm-paciente-box" style="--c:{n.get("cor_hex", "#C9D2D4")};border-left:12px solid {n.get("cor_hex", "#C9D2D4")}">'
       f'<div class="se">{esc(senha)}</div>'
       f'<div>{chip_classificacao({**n, "rotulo": rot}, cheio=True)}</div>'
       f'<div class="linha" style="margin-top:6px">{esc(linha)}</div></div>', alvo)
