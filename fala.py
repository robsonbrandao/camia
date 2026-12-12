"""
Fala da CamIA: lê em voz alta as respostas (texto -> voz), com voz gerada
pela própria CamIA (Kokoro, open source), igual em qualquer computador e
independente do navegador ou do sistema de quem usa.

Onde aparece o botão "Ouvir":
  • Triagem: cor sugerida + tempo máximo de espera + próximos passos
  • Mascote de ajuda: a última resposta
  • Paciente simulado: a última fala do paciente (voz de mulher ou de homem,
    conforme o caso)

Nada toca sozinho por padrão: na barra lateral, "Voz da CamIA" tem a chave
"Ler as respostas sozinha", a velocidade e o botão de teste.

Motor: Kokoro-82M (pesos Apache-2.0) pelo pacote kokoro-onnx (MIT), que roda
com onnxruntime na CPU (Mac ou Linux) ou na placa NVIDIA (kokoro-onnx[gpu]).
Vozes pt-BR: pf_dora (feminina, a voz da CamIA), pm_alex e pm_santa (masculinas,
pacientes homens). O servidor gera o áudio frase a frase em segundo plano e o
grava em static/fala/<id>/; o navegador só toca os arquivos (a 1ª frase fica
pronta em menos de 1 s). Sem o Kokoro instalado, o botão Ouvir NÃO aparece:
não há voz do navegador de reserva (decisão do projeto).

Instalação (uma vez, na pasta camia):   bash instalar_fala.sh
  instala requirements-fala.txt e baixa o modelo para vozes/ (~350 MB).

Variáveis (opcionais):
  CAMIA_FALA=0                 desliga a fala
  CAMIA_KOKORO_DIR=...         pasta do modelo (padrão: vozes/)
  CAMIA_KOKORO_VOZ=pf_dora     voz da CamIA e das pacientes mulheres
  CAMIA_KOKORO_VOZ_M=pm_alex   voz dos pacientes homens
  ONNX_PROVIDER=CUDAExecutionProvider   força a placa NVIDIA
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ATIVA = os.environ.get("CAMIA_FALA", "1").strip().lower() not in ("0", "nao", "não", "false", "off")
PASTA_MODELO = Path(os.environ.get("CAMIA_KOKORO_DIR") or RAIZ / "vozes")
MODELO = PASTA_MODELO / "kokoro-v1.0.onnx"
VOZES_ARQ = PASTA_MODELO / "voices-v1.0.bin"
VOZ_CAMIA = os.environ.get("CAMIA_KOKORO_VOZ", "pf_dora")
VOZ_HOMEM = os.environ.get("CAMIA_KOKORO_VOZ_M", "pm_alex")
VOZ_HOMEM_IDOSO = "pm_santa"
SAIDA = RAIZ / "static" / "fala"          # servida pelo Streamlit em /app/static/fala/
MAX_TEXTOS_GUARDADOS = 300
FRASE_TESTE = "Olá! Eu sou a CamIA. Vou ler a cor, o tempo máximo de espera e os próximos passos."
log = logging.getLogger("camia.fala")


# ----------------------------------------------------------------- texto
def para_fala(texto: str) -> str:
    """Limpa o texto da tela para soar natural (sem markdown, ícones e abreviações)."""
    t = str(texto or "")
    t = re.sub(r"<[^>]+>", " ", t)                       # HTML
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"\*\*|__|\*", "", t)
    t = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", t)
    t = re.sub(r"^\s*#+\s*", "", t, flags=re.M)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    t = re.sub(r"[⏱⚠✓✔→←↑↓▶●○✱›]", " ", t)
    t = re.sub(r"[\U0001F300-\U0001FAFF☀-➿]", " ", t)  # emojis
    t = re.sub(r"\(a\)|\(as\)|\(o\)", "", t)              # doutor(a) -> doutor
    t = re.sub(r"(\w)/(\w)", r"\1 ou \2", t)              # professor/supervisor
    t = re.sub(r"\s*·\s*", ", ", t)
    t = re.sub(r"\b(\d+)\s*min\b", r"\1 minutos", t)
    t = re.sub(r"\((\d+)\s*h\)", "", t)
    t = re.sub(r"\b1\s*h\b", "1 hora", t)
    t = re.sub(r"\b(\d+)\s*h\b", r"\1 horas", t)
    t = re.sub(r"\bnº\s*", "número ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{2,}", "\n", t)
    return t.strip()


def frases(texto: str) -> list[str]:
    """Divide em frases: cada uma vira um arquivo de áudio (a 1ª toca logo)."""
    partes = re.split(r"(?<=[.!?;])\s+|\n+", texto or "")
    out: list[str] = []
    for p in (x.strip() for x in partes):
        if not p:
            continue
        if out and len(out[-1]) < 25:            # junta pedacinhos ("Próximos passos.")
            out[-1] = f"{out[-1]} {p}"
        else:
            out.append(p)
    return out


def texto_triagem(n: dict, enc: dict | None = None, emergencia: str = "", confianca: str = "") -> str:
    """O que a CamIA fala na Triagem: cor, tempo máximo e próximos passos."""
    partes = []
    if emergencia:
        partes.append(f"Atenção: sinal de emergência no relato. Chame o supervisor agora. {emergencia}")
    cor = (n.get("cor") or "").capitalize()
    partes.append(f"Sugestão da CamIA: {cor}, {n.get('rotulo', '').lower()}."
                  + (f" Confiança {confianca}." if confianca else ""))
    if n.get("tempo_texto"):
        partes.append(f"Tempo máximo de espera: {n['tempo_texto'].lower()}.")
    partes.extend(_passos(enc))
    partes.append("Quem decide a cor é o clínico.")
    return para_fala("\n".join(partes))


def texto_passos(n: dict, enc: dict) -> str:
    """Só os próximos passos de uma cor (quando o clínico escolheu outra cor)."""
    cor = (n.get("cor") or "").capitalize()
    partes = [f"Próximos passos para a cor {cor}."]
    if n.get("tempo_texto"):
        partes.append(f"Tempo máximo de espera: {n['tempo_texto'].lower()}.")
    partes.extend(_passos(enc, titulo=False))
    return para_fala("\n".join(partes))


_ORDINAIS = ["Primeiro", "Segundo", "Terceiro", "Quarto", "Quinto", "Sexto", "Sétimo", "Oitavo"]


def _passos(enc: dict | None, titulo: bool = True) -> list[str]:
    if not enc:
        return []
    out = []
    if enc.get("resumo"):
        out.append(enc["resumo"])
    if enc.get("passos"):
        if titulo:
            out.append("Próximos passos.")
        for i, p in enumerate(enc["passos"]):
            out.append(f"{_ORDINAIS[i] if i < len(_ORDINAIS) else str(i + 1)}: {p}")
    if enc.get("voltar_se"):
        out.append(f"Orientação ao paciente: {enc['voltar_se']}")
    return out


def voz_para(papel: str = "camia", sexo: str = "F", idade: int | None = None) -> str:
    if papel == "paciente" and str(sexo).upper().startswith("M"):
        return VOZ_HOMEM_IDOSO if (idade or 0) >= 65 else VOZ_HOMEM
    return VOZ_CAMIA


# ----------------------------------------------------------------- Kokoro
def kokoro_instalado() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
    except Exception:
        return False
    return True


def modelo_baixado() -> bool:
    return MODELO.exists() and VOZES_ARQ.exists()


def disponivel() -> bool:
    return ATIVA and kokoro_instalado() and modelo_baixado()


def diagnostico() -> list[dict]:
    """Para Administração > Sistema: o que existe da fala neste computador."""
    return [
        {"item": "Pacote kokoro-onnx", "ok": kokoro_instalado(), "detalhe": "requirements-fala.txt",
         "como_resolver": "Com a CamIA fechada, na pasta camia: bash instalar_fala.sh"},
        {"item": "Modelo de voz Kokoro (vozes/)", "ok": modelo_baixado(), "detalhe": str(PASTA_MODELO),
         "como_resolver": "Com a CamIA fechada, na pasta camia: bash instalar_fala.sh"},
    ]


_kokoro = None
_kokoro_trava = threading.Lock()


def _motor():
    global _kokoro
    with _kokoro_trava:
        if _kokoro is None:
            from kokoro_onnx import Kokoro
            logging.getLogger("phonemizer").setLevel(logging.ERROR)
            _kokoro = Kokoro(str(MODELO), str(VOZES_ARQ))
        return _kokoro


def sintetizar_wav(texto: str, voz: str = VOZ_CAMIA) -> bytes:
    """WAV mono 16 bits de uma frase (síncrono; usado pelo trabalhador e pelo teste)."""
    import numpy as np
    amostras, taxa = _motor().create(texto, voice=voz, speed=1.0, lang="pt-br")
    pcm = (np.clip(amostras, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(taxa)
        w.writeframes(pcm)
    return buf.getvalue()


def _ffmpeg() -> str | None:
    return shutil.which("ffmpeg") or next((f"{p}/ffmpeg" for p in ("/opt/homebrew/bin", "/usr/local/bin")
                                           if Path(f"{p}/ffmpeg").exists()), None)


def extensao() -> str:
    """mp3 (10x menor, bom pela internet) se houver ffmpeg; senão wav."""
    return "mp3" if _ffmpeg() else "wav"


def _gravar(wav: bytes, destino: Path):
    tmp = destino.with_name(destino.name + ".tmp")
    if destino.suffix == ".mp3":
        r = subprocess.run([_ffmpeg(), "-loglevel", "error", "-y", "-i", "pipe:0", "-ac", "1", "-b:a", "64k",
                            "-f", "mp3", str(tmp)], input=wav, capture_output=True, timeout=60)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode(errors="ignore")[:200])
    else:
        tmp.write_bytes(wav)
    tmp.replace(destino)                       # aparece inteiro, nunca pela metade


class _Fila:
    """Um trabalhador em segundo plano. O texto pedido por último tem prioridade
    (frase a frase), para que o Ouvir mais recente comece logo."""

    def __init__(self):
        self.pendentes: dict[str, dict] = {}
        self.cond = threading.Condition()
        self.thread: threading.Thread | None = None

    def pedir(self, tid: str, partes: list[str], voz: str, ext: str):
        with self.cond:
            if tid not in self.pendentes:
                self.pendentes[tid] = {"partes": partes, "voz": voz, "ext": ext, "i": 0, "quando": time.time()}
            else:
                self.pendentes[tid]["quando"] = time.time()
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._rodar, name="camia-fala", daemon=True)
                self.thread.start()
            self.cond.notify()

    def _rodar(self):
        while True:
            with self.cond:
                while not self.pendentes:
                    self.cond.wait(timeout=60)
                tid = max(self.pendentes, key=lambda k: self.pendentes[k]["quando"])
                job = self.pendentes[tid]
                i = job["i"]
                if i >= len(job["partes"]):
                    del self.pendentes[tid]
                    continue
                job["i"] += 1
            destino = SAIDA / tid / f"{i}.{job['ext']}"
            try:
                if not destino.exists():
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    _gravar(sintetizar_wav(job["partes"][i], job["voz"]), destino)
            except Exception as e:                # uma frase ruim não derruba as outras
                log.warning("fala: falhou a frase %s de %s: %s", i, tid, e)


_fila = _Fila()


def _limpar_antigos():
    try:
        pastas = sorted((p for p in SAIDA.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime)
        for p in pastas[:-MAX_TEXTOS_GUARDADOS]:
            shutil.rmtree(p, ignore_errors=True)
    except FileNotFoundError:
        pass


def preparar(texto: str, voz: str = VOZ_CAMIA) -> dict:
    """Agenda a síntese (se ainda não existe) e diz onde o navegador acha os áudios."""
    partes = frases(texto)
    ext = extensao()
    tid = hashlib.sha1(f"{voz}|{ext}|{texto}".encode("utf-8")).hexdigest()[:20]
    pasta = SAIDA / tid
    if not pasta.exists():
        pasta.mkdir(parents=True, exist_ok=True)
        _limpar_antigos()
    else:
        os.utime(pasta)
    if not all((pasta / f"{i}.{ext}").exists() for i in range(len(partes))):
        _fila.pedir(tid, partes, voz, ext)
    return {"id": tid, "n": len(partes), "ext": ext}


# ----------------------------------------------------------------- Streamlit
def _st():
    import streamlit as st
    return st


def auto() -> bool:
    return bool(_st().session_state.get("fala_auto", False))


def _url_base() -> str:
    base = (_st().get_option("server.baseUrlPath") or "").strip("/")
    return ("/" + base if base else "") + "/app/static/fala/"


_JS = r"""
<script>
(function () {
const D = __DADOS__;
let P = window;
try { if (window.parent && window.parent.document) P = window.parent; } catch (e) {}
const btn = document.getElementById('b'), info = document.getElementById('i');
P.__camiaFalados = P.__camiaFalados || new Set();
P.__camiaPlayer = P.__camiaPlayer || new P.Audio();
const A = P.__camiaPlayer;

function marcar(on) {
  if (!btn) return;
  btn.dataset.on = on ? '1' : '';
  btn.innerHTML = on ? '&#9632;&nbsp; Parar' : '&#128264;&nbsp; ' + D.rotulo;
}
function msg(t) { if (info) info.textContent = t || ''; }
function parar() { P.__camiaFalando = null; A.pause(); }
async function esperar(url) {           // o servidor ainda pode estar gerando esta frase
  for (let t = 0; t < 240; t++) {
    if (P.__camiaFalando !== D.id) return false;
    try { const r = await fetch(url, {method: 'HEAD', cache: 'no-store'});
          if (r.ok) return true; } catch (e) {}
    if (t === 4) msg('Preparando a voz...');
    await new Promise(r => setTimeout(r, 250));
  }
  msg('A voz demorou demais. Tente de novo.');
  return false;
}
async function falar() {
  parar(); P.__camiaFalando = D.id; marcar(true);
  const vel = parseFloat(P.localStorage.getItem('camia_vel') || '1') || 1;
  for (let i = 0; i < D.n; i++) {
    const url = D.base + D.id + '/' + i + '.' + D.ext;
    if (!(await esperar(url))) break;
    if (P.__camiaFalando !== D.id) break;
    msg('');
    A.src = url; A.playbackRate = vel; try { A.preservesPitch = true; } catch (e) {}
    try { await A.play(); } catch (e) { msg('Clique em ' + D.rotulo + ' para ouvir.'); break; }
    await new Promise(r => { A.onended = r; A.onpause = r; A.onerror = r; });
    if (P.__camiaFalando !== D.id) break;
  }
  if (P.__camiaFalando === D.id) P.__camiaFalando = null;
  marcar(false);
}
if (btn) btn.onclick = () => (btn.dataset.on ? (parar(), marcar(false)) : falar());
marcar(P.__camiaFalando === D.id);
const novo = !P.__camiaFalados.has(D.id);
P.__camiaFalados.add(D.id);
if (D.auto && novo) setTimeout(falar, 100);
})();
</script>"""

_CSS_BOTAO = """
<style>
html,body{margin:0;padding:0;background:transparent;font-family:"Open Sans",system-ui,-apple-system,"Segoe UI",sans-serif}
.l{display:flex;align-items:center;gap:10px;height:40px}
button{font:inherit;font-size:14px;font-weight:600;color:#0B6F81;background:#fff;border:1px solid #B9D9DF;
 border-radius:999px;padding:5px 14px;cursor:pointer;white-space:nowrap;transition:background .15s}
button:hover{background:#EDF6F8} button[data-on="1"]{background:#0B6F81;color:#fff;border-color:#0B6F81}
button:focus-visible{outline:3px solid #64C4D2;outline-offset:1px}
#i{font-size:12px;color:#66787D;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
</style>"""


def botao(texto: str, *, papel: str = "camia", sexo: str = "F", idade: int | None = None,
          rotulo: str = "Ouvir", ajuda: str = "Ler em voz alta", chave_auto: bool = True):
    """Botão "Ouvir" que lê `texto` com a voz da CamIA (ou a do paciente).
    Com "Ler as respostas sozinha" ligado, toca sozinho uma vez quando o texto
    é novo (chave_auto=False impede). Sem o Kokoro, não desenha nada."""
    if not disponivel():
        return
    texto = para_fala(texto)
    if not texto:
        return
    try:
        alvo = preparar(texto, voz_para(papel, sexo, idade))
    except Exception as e:
        log.warning("fala indisponível: %s", e)
        return
    dados = {**alvo, "base": _url_base(), "auto": auto() and chave_auto, "rotulo": rotulo}
    js = _JS.replace("__DADOS__", json.dumps(dados, ensure_ascii=False))
    _st().components.v1.html(f'{_CSS_BOTAO}<div class="l"><button id="b" type="button" title="{ajuda}" '
                             f'aria-label="{ajuda}"></button><span id="i"></span></div>{js}', height=44)


_CSS_PAINEL = """
<style>
html,body{margin:0;background:transparent;font-family:"Open Sans",system-ui,-apple-system,sans-serif;font-size:13px;color:#13262C}
.r{display:flex;gap:8px;align-items:center;margin-top:4px}
label{font-size:12px;color:#3D5258}
input[type=range]{flex:1;accent-color:#0B6F81}
</style>
<div class="r"><label for="vel">Velocidade</label><input id="vel" type="range" min="0.7" max="1.4" step="0.05"><span id="velt"></span></div>
<script>
(function () {
let P = window; try { if (window.parent && window.parent.document) P = window.parent; } catch (e) {}
const vel = document.getElementById('vel'), velt = document.getElementById('velt');
vel.value = P.localStorage.getItem('camia_vel') || '1'; velt.textContent = vel.value + 'x';
vel.oninput = () => { P.localStorage.setItem('camia_vel', vel.value); velt.textContent = vel.value + 'x';
  if (P.__camiaPlayer) P.__camiaPlayer.playbackRate = parseFloat(vel.value); };
})();
</script>"""


def painel_lateral():
    """Bloco "Voz da CamIA" na barra lateral (app.py chama em todas as páginas).
    Sem o Kokoro, mostra só como instalar."""
    if not ATIVA:
        return
    st = _st()
    with st.sidebar.expander("Voz da CamIA", icon=":material/volume_up:"):
        if not disponivel():
            st.caption("A voz da CamIA não está instalada neste computador, então o botão Ouvir não aparece. "
                       "Para instalar: feche a CamIA e, na pasta camia, rode `bash instalar_fala.sh`.")
            return
        st.toggle("Ler as respostas sozinha", key="fala_auto",
                  help="Desligado: a CamIA só fala quando você clica em Ouvir. Ligado: ela lê sozinha cada "
                       "classificação nova, cada resposta da mascote e cada fala do paciente simulado.")
        st.components.v1.html(_CSS_PAINEL, height=34)
        botao(FRASE_TESTE, rotulo="Testar a voz", ajuda="Ouvir um teste da voz da CamIA", chave_auto=False)
        st.caption("Voz Dora (Kokoro, open source, Apache-2.0), gerada pela própria CamIA: "
                   "é a mesma em qualquer computador.")
