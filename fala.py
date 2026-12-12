"""
Fala da CamIA: lê em voz alta as respostas (texto -> voz).

Onde aparece o botão "Ouvir":
  • Triagem: cor sugerida + tempo máximo de espera + próximos passos
  • Mascote de ajuda: a última resposta
  • Paciente simulado: a última fala do paciente (voz de mulher ou de homem,
    conforme o caso; voz mais aguda para criança e de idoso quando houver)

Nada toca sozinho por padrão. Na barra lateral, "Voz da CamIA" tem a chave
"Ler as respostas sozinha", a escolha da voz e o botão de teste.

Dois motores, os dois locais e gratuitos:
  1. Voz do navegador (padrão, nada a instalar): usa as vozes do próprio
     computador pela Web Speech API. A CamIA escolhe uma voz FEMININA em
     português do Brasil (no Mac: Luciana; no Windows: Maria ou Francisca).
     Como quem fala é o navegador de quem usa, funciona igual com a CamIA
     rodando no Mac ou no servidor Linux (Docker): o servidor não precisa de
     placa de som nem de pacote nenhum.
  2. Piper (opcional, mesma voz em qualquer computador): o servidor gera o
     áudio com o Piper (open source, GPL-3.0) e o navegador só toca.
     Instalação: bash instalar_fala.sh  (baixa a voz feminina "Dii" para a
     pasta vozes/). Ligue com  CAMIA_FALA_MOTOR=piper  ou na barra lateral.
     Licença da voz Dii: CC BY-NC-ND 4.0 (TigreGotico): só uso NÃO comercial,
     com atribuição, sem modificar. As vozes pt_BR oficiais do Piper (faber,
     cadu, jeff, edresson) são masculinas; a faber serve para os pacientes
     homens.

Variáveis (opcionais):
  CAMIA_FALA=0              esconde tudo da fala
  CAMIA_FALA_MOTOR=piper    começa com o Piper, se estiver instalado
  CAMIA_PIPER_VOZ=...       caminho do .onnx da voz feminina (padrão: vozes/dii_pt-BR.onnx)
  CAMIA_PIPER_VOZ_M=...     caminho do .onnx da voz masculina (padrão: vozes/pt_BR-faber-medium.onnx)
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PASTA_VOZES = RAIZ / "vozes"
ATIVA = os.environ.get("CAMIA_FALA", "1").strip().lower() not in ("0", "nao", "não", "false", "off")
PIPER_F = Path(os.environ.get("CAMIA_PIPER_VOZ") or PASTA_VOZES / "dii_pt-BR.onnx")
PIPER_M = Path(os.environ.get("CAMIA_PIPER_VOZ_M") or PASTA_VOZES / "pt_BR-faber-medium.onnx")
MOTOR_NAVEGADOR = "Voz do navegador"
MOTOR_PIPER = "Piper (local)"

# Ordem de preferência das vozes do navegador (nome contém a palavra).
# Femininas: Mac (Luciana e as vozes "Eloquence"), Windows/Edge, Android/Chrome.
VOZES_FEM = ["Luciana", "Francisca", "Thalita", "Maria", "Fernanda", "Vitoria", "Vitória", "Raquel", "Leila",
             "Yara", "Manuela", "Brenda", "Giovanna", "Leticia", "Letícia", "Elza", "Camila", "Flo", "Sandy",
             "Shelley", "Joana", "Catarina", "Google português do Brasil"]
VOZES_MASC = ["Felipe", "Daniel", "Antonio", "Antônio", "Donato", "Fabio", "Fábio", "Humberto", "Julio", "Júlio",
              "Nicolau", "Valerio", "Valério", "Eddy", "Reed", "Rocko", "Grandpa", "Duarte", "Cristiano"]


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
    t = re.sub(r"[⏱⚠✓✔→←↑↓▶●○✱]", " ", t)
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


# ----------------------------------------------------------------- Piper
def piper_instalado() -> bool:
    try:
        import piper_tts  # noqa: F401
    except Exception:
        try:
            import piper  # noqa: F401  (nome antigo do pacote)
        except Exception:
            return False
    return True


def vozes_piper() -> dict[str, Path]:
    """{'F': caminho, 'M': caminho} das vozes Piper que existem no disco."""
    return {k: p for k, p in (("F", PIPER_F), ("M", PIPER_M)) if p.exists() and Path(f"{p}.json").exists()}


def piper_disponivel() -> bool:
    return piper_instalado() and "F" in vozes_piper()


def diagnostico() -> list[dict]:
    """Para Administração > Sistema: o que existe da fala neste computador."""
    vz = vozes_piper()
    return [
        {"item": "Voz do navegador (padrão)", "ok": True,
         "detalhe": "Usa as vozes do computador de quem abre a CamIA. No Mac: Luciana.",
         "como_resolver": ""},
        {"item": "Piper (opcional)", "ok": piper_instalado(),
         "detalhe": "Pacote piper-tts no .venv", "como_resolver": "No Terminal, na pasta camia: bash instalar_fala.sh"},
        {"item": "Voz feminina do Piper (Dii)", "ok": "F" in vz, "detalhe": str(PIPER_F.relative_to(RAIZ))
         if PIPER_F.is_relative_to(RAIZ) else str(PIPER_F), "como_resolver": "bash instalar_fala.sh"},
        {"item": "Voz masculina do Piper (Faber, pacientes homens)", "ok": "M" in vz,
         "detalhe": str(PIPER_M.name), "como_resolver": "bash instalar_fala.sh"},
    ]


@lru_cache(maxsize=2)
def _carregar_piper(caminho: str):
    try:
        from piper_tts import PiperVoice
    except Exception:
        from piper import PiperVoice
    return PiperVoice.load(caminho)


@lru_cache(maxsize=96)
def piper_wav(texto: str, sexo: str = "F", velocidade: float = 1.0) -> bytes:
    """Áudio WAV do texto com a voz Piper do sexo pedido (cai na feminina)."""
    vz = vozes_piper()
    caminho = vz.get(sexo) or vz["F"]
    voz = _carregar_piper(str(caminho))
    cfg = None
    try:
        from piper_tts import SynthesisConfig
        cfg = SynthesisConfig(length_scale=1.0 / max(0.5, min(2.0, velocidade)))
    except Exception:
        pass
    logging.getLogger("piper").setLevel(logging.ERROR)
    logging.getLogger("piper_tts").setLevel(logging.ERROR)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        voz.synthesize_wav(texto, w, syn_config=cfg)
    return buf.getvalue()


def _comprimir(wav: bytes) -> tuple[bytes, str]:
    """WAV -> MP3 com o ffmpeg (já instalado para o Whisper): ~10x menor na página.
    Sem ffmpeg, fica o WAV."""
    ff = shutil.which("ffmpeg") or next((f"{p}/ffmpeg" for p in ("/opt/homebrew/bin", "/usr/local/bin")
                                         if Path(f"{p}/ffmpeg").exists()), None)
    if ff:
        try:
            r = subprocess.run([ff, "-loglevel", "error", "-i", "pipe:0", "-ac", "1", "-b:a", "64k", "-f", "mp3",
                                "pipe:1"], input=wav, capture_output=True, timeout=30)
            if r.returncode == 0 and r.stdout:
                return r.stdout, "audio/mpeg"
        except Exception:
            pass
    return wav, "audio/wav"


@lru_cache(maxsize=96)
def piper_data_url(texto: str, sexo: str = "F") -> str:
    dados, tipo = _comprimir(piper_wav(texto, sexo))
    return f"data:{tipo};base64," + base64.b64encode(dados).decode()


# ----------------------------------------------------------------- Streamlit
def _st():
    import streamlit as st
    return st


def motor() -> str:
    st = _st()
    padrao = MOTOR_PIPER if os.environ.get("CAMIA_FALA_MOTOR", "").lower() == "piper" else MOTOR_NAVEGADOR
    m = st.session_state.get("fala_motor", padrao)
    return MOTOR_PIPER if m == MOTOR_PIPER and piper_disponivel() else MOTOR_NAVEGADOR


def auto() -> bool:
    return bool(_st().session_state.get("fala_auto", False))


def id_texto(texto: str, perfil: dict) -> str:
    return hashlib.sha1((json.dumps(perfil, sort_keys=True) + texto).encode("utf-8")).hexdigest()[:16]


_JS = r"""
<script>
(function () {
const D = __DADOS__;
let P = window;
try { if (window.parent && window.parent.document) P = window.parent; } catch (e) {}
const S = P.speechSynthesis;
const FEM = __FEM__, MASC = __MASC__;
const btn = document.getElementById('b'), info = document.getElementById('i');
P.__camiaFalados = P.__camiaFalados || new Set();

function tem(v, lista) {
  const n = v.name.toLowerCase();
  return lista.some(x => new RegExp('(^|[^a-zà-ú])' + x.toLowerCase() + '([^a-zà-ú]|$)').test(n));
}
function vozesPt() { return S ? S.getVoices().filter(v => /^pt/i.test(v.lang)) : []; }
function escolher(pf) {
  const vs = vozesPt(); if (!vs.length) return null;
  const br = vs.filter(v => /pt[-_]br/i.test(v.lang)); const base = (br.length ? br : vs).slice()
    .sort((a, b) => (b.localService === true) - (a.localService === true));
  if (pf.papel === 'camia') {
    const salva = P.localStorage.getItem('camia_voz');
    const v = salva && vs.find(x => x.name === salva); if (v) return v;
  }
  let lista = pf.sexo === 'M' ? MASC : FEM;
  if (pf.idade >= 60) lista = (pf.sexo === 'M' ? ['Grandpa'] : ['Grandma']).concat(lista);
  for (const n of lista) { const v = base.find(x => tem(x, [n])); if (v) return v; }
  return base.find(v => !tem(v, pf.sexo === 'M' ? FEM : MASC)) || base[0];
}
function frases(t) { return t.split(/(?<=[.!?;])\s+|\n+/).map(s => s.trim()).filter(Boolean); }
function marcar(falando) {
  if (!btn) return;
  btn.dataset.on = falando ? '1' : '';
  btn.innerHTML = falando ? '&#9632;&nbsp; Parar' : '&#128264;&nbsp; ' + D.rotulo;
}
function parar() {
  if (S) S.cancel();
  if (P.__camiaAudio) { P.__camiaAudio.pause(); P.__camiaAudio = null; }
  P.__camiaFalando = null;
}
function falar() {
  parar();
  P.__camiaFalando = D.id; marcar(true);
  const vel = parseFloat(P.localStorage.getItem('camia_vel') || '1') || 1;
  if (D.audio) {
    const a = new P.Audio(D.audio); P.__camiaAudio = a;
    a.onended = () => { if (P.__camiaFalando === D.id) P.__camiaFalando = null; marcar(false); };
    a.play().catch(() => { marcar(false); if (info) info.textContent = 'Clique em Ouvir para tocar.'; });
    if (info) info.textContent = 'Voz Piper (local)';
    return;
  }
  if (!S) { marcar(false); if (info) info.textContent = 'Este navegador não fala. Use Chrome, Edge ou Safari.'; return; }
  const v = escolher(D.perfil);
  let pitch = 1;
  if (D.perfil.idade && D.perfil.idade < 13) pitch = 1.35;
  else if (D.perfil.idade >= 60 && v && !/grand/i.test(v.name)) pitch = 0.9;
  if (D.perfil.sexo === 'M' && v && tem(v, FEM)) pitch = Math.min(pitch, 0.7);
  const fs = frases(D.texto);
  fs.forEach((f, i) => {
    const u = new P.SpeechSynthesisUtterance(f);
    u.lang = (v && v.lang) || 'pt-BR'; if (v) u.voice = v; u.pitch = pitch;
    u.rate = D.perfil.papel === 'camia' ? vel : Math.min(vel, 1.05);
    if (i === fs.length - 1) u.onend = () => { if (P.__camiaFalando === D.id) P.__camiaFalando = null; marcar(false); };
    u.onerror = () => marcar(false);
    S.speak(u);
  });
  if (info) info.textContent = v ? 'Voz: ' + v.name : 'Voz padrão do navegador';
}
if (btn) btn.onclick = () => (btn.dataset.on ? (parar(), marcar(false)) : falar());
marcar(P.__camiaFalando === D.id);
const novo = !P.__camiaFalados.has(D.id);
P.__camiaFalados.add(D.id);
if (D.auto && novo) {
  if (D.audio || (S && S.getVoices().length)) setTimeout(falar, 150);
  else if (S) { let feito = false; S.onvoiceschanged = () => { if (!feito) { feito = true; falar(); } };
                setTimeout(() => { if (!feito) { feito = true; falar(); } }, 1200); }
}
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


def _js(dados: dict) -> str:
    return (_JS.replace("__DADOS__", json.dumps(dados, ensure_ascii=False))
            .replace("__FEM__", json.dumps(VOZES_FEM, ensure_ascii=False))
            .replace("__MASC__", json.dumps(VOZES_MASC, ensure_ascii=False)))


def botao(texto: str, *, papel: str = "camia", sexo: str = "F", idade: int | None = None,
          rotulo: str = "Ouvir", ajuda: str = "Ler em voz alta", chave_auto: bool = True):
    """Botão "Ouvir" que lê `texto`. Com "Ler as respostas sozinha" ligado,
    fala sozinho uma vez quando o texto é novo (chave_auto=False impede)."""
    if not ATIVA:
        return
    texto = para_fala(texto)
    if not texto:
        return
    st = _st()
    perfil = {"papel": papel, "sexo": "M" if str(sexo).upper().startswith("M") else "F",
              "idade": int(idade) if idade else 0}
    audio = None
    if motor() == MOTOR_PIPER:
        try:
            audio = piper_data_url(texto, perfil["sexo"] if papel == "paciente" else "F")
        except Exception:
            audio = None                  # cai na voz do navegador
    dados = {"id": id_texto(texto, perfil), "texto": texto, "perfil": perfil, "audio": audio,
             "auto": auto() and chave_auto, "rotulo": rotulo}
    html = (f'{_CSS_BOTAO}<div class="l"><button id="b" type="button" title="{ajuda}" '
            f'aria-label="{ajuda}"></button><span id="i"></span></div>{_js(dados)}')
    st.components.v1.html(html, height=44)


_JS_PAINEL = r"""
<style>
html,body{margin:0;background:transparent;font-family:"Open Sans",system-ui,-apple-system,sans-serif;font-size:13px;color:#13262C}
label{display:block;font-size:12px;color:#3D5258;margin:2px 0 3px}
select{width:100%;font:inherit;padding:5px 6px;border:1px solid #D9E1E3;border-radius:4px;background:#fff}
.r{display:flex;gap:8px;align-items:center;margin-top:8px}
input[type=range]{flex:1;accent-color:#0B6F81}
button{font:inherit;font-weight:600;color:#0B6F81;background:#fff;border:1px solid #B9D9DF;border-radius:999px;padding:4px 12px;cursor:pointer}
button:hover{background:#EDF6F8}
#m{font-size:11.5px;color:#66787D;margin-top:6px;line-height:1.35}
</style>
<div id="selv"><label for="v">Voz da CamIA (deste computador)</label><select id="v"></select></div>
<div class="r"><label for="vel" style="margin:0">Velocidade</label><input id="vel" type="range" min="0.7" max="1.4" step="0.05"><span id="velt"></span></div>
<div class="r"><button id="t" type="button">&#128264;&nbsp; Testar a voz</button></div>
<div id="m"></div>
<script>
(function () {
const PIPER = __PIPER__, AUDIO = __AUDIO__;
let P = window; try { if (window.parent && window.parent.document) P = window.parent; } catch (e) {}
const S = P.speechSynthesis, FEM = __FEM__;
const sel = document.getElementById('v'), vel = document.getElementById('vel'), velt = document.getElementById('velt');
const m = document.getElementById('m');
vel.value = P.localStorage.getItem('camia_vel') || '1'; velt.textContent = vel.value + 'x';
vel.oninput = () => { P.localStorage.setItem('camia_vel', vel.value); velt.textContent = vel.value + 'x'; };
function tem(v) { const n = v.name.toLowerCase(); return FEM.some(x => n.includes(x.toLowerCase())); }
function encher() {
  if (PIPER) { document.getElementById('selv').style.display = 'none';
    m.textContent = 'Piper ligado: a voz é a feminina Dii, gerada no servidor, igual em qualquer computador.'; return; }
  if (!S) { m.textContent = 'Este navegador não tem voz. Use Chrome, Edge ou Safari.'; return; }
  const vs = S.getVoices().filter(v => /^pt/i.test(v.lang))
    .sort((a, b) => (/pt[-_]br/i.test(b.lang) - /pt[-_]br/i.test(a.lang)) || (tem(b) - tem(a)) || a.name.localeCompare(b.name));
  if (!vs.length) { m.textContent = 'Nenhuma voz em português neste computador. No Mac: Ajustes do Sistema > Acessibilidade > Conteúdo Falado > Voz do Sistema > Gerenciar Vozes > Português (Brasil) > Luciana.'; return; }
  const salva = P.localStorage.getItem('camia_voz') || '';
  sel.innerHTML = '<option value="">Automática (feminina pt-BR)</option>' + vs.map(v =>
    '<option value="' + v.name.replace(/"/g, '&quot;') + '"' + (v.name === salva ? ' selected' : '') + '>' +
    v.name + ' · ' + v.lang + (tem(v) ? ' · feminina' : '') + (v.localService ? '' : ' · online') + '</option>').join('');
  m.textContent = vs.length + ' voz(es) em português. Vozes "online" mandam o texto para a internet; prefira as outras.';
}
sel.onchange = () => sel.value ? P.localStorage.setItem('camia_voz', sel.value) : P.localStorage.removeItem('camia_voz');
encher(); if (S) S.onvoiceschanged = encher;
document.getElementById('t').onclick = () => {
  const txt = 'Olá! Eu sou a CamIA. Vou ler a cor, o tempo máximo de espera e os próximos passos.';
  if (S) S.cancel(); if (P.__camiaAudio) P.__camiaAudio.pause();
  if (PIPER && AUDIO) { const a = new P.Audio(AUDIO); P.__camiaAudio = a; a.play(); return; }
  if (!S) return;
  const u = new P.SpeechSynthesisUtterance(txt); u.lang = 'pt-BR'; u.rate = parseFloat(vel.value) || 1;
  const vs = S.getVoices().filter(v => /^pt/i.test(v.lang));
  let v = vs.find(x => x.name === sel.value);
  if (!v) { const br = vs.filter(x => /pt[-_]br/i.test(x.lang)); const b = br.length ? br : vs;
            for (const n of FEM) { v = b.find(x => x.name.toLowerCase().includes(n.toLowerCase())); if (v) break; } v = v || b[0]; }
  if (v) { u.voice = v; u.lang = v.lang; m.textContent = 'Testando: ' + v.name; }
  S.speak(u);
};
})();
</script>"""


def painel_lateral():
    """Bloco "Voz da CamIA" na barra lateral (app.py chama em todas as páginas)."""
    if not ATIVA:
        return
    st = _st()
    with st.sidebar.expander("Voz da CamIA", icon=":material/volume_up:"):
        st.toggle("Ler as respostas sozinha", key="fala_auto",
                  help="Desligado: a CamIA só fala quando você clica em Ouvir. Ligado: ela lê sozinha cada "
                       "classificação nova, cada resposta da mascote e cada fala do paciente simulado.")
        opcoes = [MOTOR_NAVEGADOR] + ([MOTOR_PIPER] if piper_disponivel() else [])
        if len(opcoes) > 1:
            if "fala_motor" not in st.session_state:
                st.session_state.fala_motor = motor()
            st.radio("Motor da voz", opcoes, key="fala_motor",
                     help="Voz do navegador: vozes do computador de quem usa (no Mac, Luciana). "
                          "Piper: voz feminina Dii gerada pela CamIA, igual em qualquer computador.")
        piper = motor() == MOTOR_PIPER
        audio = ""
        if piper:
            try:
                audio = piper_data_url(
                    "Olá! Eu sou a CamIA. Vou ler a cor, o tempo máximo de espera e os próximos passos.")
            except Exception:
                piper = False
        html = (_JS_PAINEL.replace("__PIPER__", "true" if piper else "false")
                .replace("__AUDIO__", json.dumps(audio))
                .replace("__FEM__", json.dumps(VOZES_FEM, ensure_ascii=False)))
        st.components.v1.html(html, height=178 if not piper else 110)
        if piper:
            st.caption("Voz Dii: CC BY-NC-ND 4.0, TigreGotico (uso não comercial).")
