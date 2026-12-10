"""
Camada visual da CamIA: estilos e pequenos componentes HTML.

Princípios: sóbria e clínica, sem emojis nem gradientes. Hierarquia por
tipografia (serifa nos títulos, Open Sans no texto, mono para citações e
horários), linhas finas em vez de cartões com sombra, e cor usada só onde
carrega significado:
  • azul USP  → marca, ação principal, progresso, evidência citada
  • amarelo USP → só a faixa da marca no cabeçalho
  • vermelho, laranja, amarelo, verde e azul-marinho → RESERVADOS para a
    classificação de urgência (5 níveis); nada mais na interface usa essas cores
  • segurança clínica → tinta escura (contorno forte), sem cor de triagem
As cores e fontes base vêm de .streamlit/config.toml; aqui ficam os detalhes.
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
  --tinta:#13262C; --tinta-2:#3D5258; --tinta-3:#66787D;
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
.cm-tri-faixa .def small {{ display:block; opacity:.85; font-size:.76rem; margin-top:4px; }}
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
.cm-sug .k {{ font-size:.74rem; text-transform:uppercase; letter-spacing:.1em; opacity:.9; }}
.cm-sug .cor {{ font-family:var(--serif); font-size:2.3rem; font-weight:700; line-height:1.1; margin:4px 0 6px; }}
.cm-sug .def {{ font-size:.98rem; line-height:1.5; }}
.cm-sug .tempo {{ font-size:1.05rem; font-weight:700; margin-top:8px; }}
.cm-sug .meta {{ font-size:.82rem; margin-top:10px; opacity:.92; }}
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


def aplicar_estilo():
    st.markdown(CSS, unsafe_allow_html=True)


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
def caixa_sugestao(n: dict | None, confianca: str = "", meta: str = "", alvo=None):
    """Caixa grande e colorida com a cor sugerida (ou o espaço vazio antes)."""
    if not n:
        md('<div class="cm-sug-vazio">A classificação sugerida aparece aqui depois que o '
           'relato for analisado.</div>', alvo)
        return
    md(f'<div class="cm-sug" style="{_vars(n)}"><div class="k">Sugestão da CamIA'
       f'{f" · confiança {esc(confianca)}" if confianca else ""}</div>'
       f'<div class="cor">{esc(n.get("cor", "").capitalize())} · {esc(n.get("rotulo", ""))}</div>'
       f'<div class="def">{esc(n.get("definicao", ""))}</div>'
       + (f'<div class="tempo">⏱ {esc(n.get("tempo_curto", "").capitalize())}</div>' if n.get("tempo_curto") else "")
       + f'{f"<div class=meta>{esc(meta)}</div>" if meta else ""}</div>', alvo)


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
