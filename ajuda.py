"""
Ajuda de uso da CamIA (a mascote do canto inferior).

Responde SÓ a dúvidas de como usar o app, com base em docs/manual_camia.md,
e sempre diz de qual seção do manual tirou a resposta.

  • Com a IA local ligada (Ollama), o modelo escreve a resposta usando apenas
    as seções do manual encontradas pela busca. Se a resposta não estiver lá,
    ou se o modelo citar uma seção que não existe, a CamIA cai na busca simples.
  • Sem IA local, devolve o trecho da seção mais parecida com a pergunta.
  • Pergunta clínica ("que cor é esse caso?", remédio, diagnóstico) é recusada
    ANTES de qualquer busca: a ajuda nunca decide a cor de um paciente.

Desligar o uso da IA local só na ajuda:  CAMIA_AJUDA_LLM=0
"""

from __future__ import annotations

import math
import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

MANUAL = Path(os.environ.get("CAMIA_MANUAL", Path(__file__).parent / "docs" / "manual_camia.md"))
USAR_LLM = os.environ.get("CAMIA_AJUDA_LLM", "1") != "0"

# Perguntas quebra-gelo mostradas ao abrir a conversa
QUEBRA_GELO = [
    "Como começo uma triagem?",
    "O que significa cada cor?",
    "Como o professor corrige a cor?",
    "Onde ficam os dados?",
    "Como uso a voz?",
    "Como apresento sem dados reais?",
]

SAUDACAO = ("Oi! Eu sou a CamIA. Tiro dúvidas sobre **como usar o app**, com base no manual. "
            "Não dou opinião clínica: a cor de cada paciente sai da Triagem e quem decide é o clínico.")

RECUSA_CLINICA = (
    "Essa é uma pergunta clínica, e eu só ajudo a **usar o app**. Para saber a cor de um paciente, "
    "coloque o relato na **Triagem** e clique em **Classificar urgência**. A sugestão é conferida e "
    "confirmada pelo clínico, com o supervisor. Com sinal de emergência (falta de ar, inchaço descendo "
    "para o pescoço, sangramento que não para), chame o supervisor agora.")

NAO_ACHEI = ("Não achei isso no manual. Tente com outras palavras, ou escolha uma das perguntas "
             "abaixo. Dúvida clínica, pergunte ao supervisor.")


@dataclass
class Secao:
    titulo: str
    texto: str
    termos: list[str] = field(default_factory=list)
    termos_titulo: list[str] = field(default_factory=list)


@dataclass
class Resposta:
    texto: str                          # markdown
    fontes: list[str]                   # títulos de seções do manual
    tipo: str                           # "manual" | "llm" | "clinica" | "nao_achei"


# ------------------------------------------------------------------ texto
_STOP = set("""
a o as os um uma uns umas de do da dos das no na nos nas em por para pra com sem e ou que se
eu voces ele ela isso esse essa este esta aqui ali la me te lhe meu minha seu sua como onde
quando qual quais quem porque pq ao aos à é eh ser ter tem sao foi vai faz fazer posso pode
consigo devo preciso quero gostaria saber sobre algum alguma mais muito ja so nao sim tudo
camia app aplicativo sistema tela usar uso ola oi bom dia boa tarde noite obrigado obrigada
""".split())

_SINONIMOS = {
    "microfone": "voz", "gravar": "voz", "gravacao": "voz", "falar": "voz", "audio": "voz",
    "whisper": "voz", "ditar": "voz", "transcrever": "voz",
    "apresentar": "demonstracao", "apresento": "demonstracao", "apresentacao": "demonstracao",
    "demo": "demonstracao", "ficticio": "demonstracao", "ficticios": "demonstracao",
    "hackathon": "demonstracao", "jurados": "demonstracao",
    "comeco": "comecar", "inicio": "comecar", "iniciar": "comecar", "classificar": "triagem",
    "troco": "trocar", "mudar": "trocar", "mudo": "trocar", "alterar": "trocar", "altero": "trocar",
    "aceitar": "confirmar", "aceito": "confirmar", "confirmo": "confirmar",
    "cores": "cor", "significa": "cor", "vermelho": "cor", "laranja": "cor", "amarelo": "cor",
    "verde": "cor", "azul": "cor", "prazo": "tempo", "espera": "tempo",
    "corrige": "professor", "corrigir": "professor", "supervisor": "professor", "professora": "professor",
    "dados": "dados", "guardado": "dados", "guardados": "dados", "salvo": "dados", "salvos": "dados",
    "privacidade": "dados", "lgpd": "dados", "armazenado": "dados", "ficam": "ficam",
    "esus": "sus", "rnds": "sus", "ledi": "sus", "fhir": "sus",
    "treino": "treinar", "treinamento": "treinar", "retreinar": "treinar", "modelo": "versao",
    "versoes": "versao", "ollama": "ia", "llm": "ia", "erro": "problemas", "travou": "problemas",
    "funciona": "problemas", "abrir": "abrir", "abro": "abrir", "rodar": "abrir", "terminal": "abrir",
    "baixar": "baixar", "imprimir": "baixar", "pdf": "pdf", "anamnese": "pdf",
    "mascote": "mascote", "ajuda": "mascote", "voce": "mascote",
    "subtriagem": "glossario", "sobretriagem": "glossario", "carencia": "glossario",
}


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("e-sus", "esus")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _raiz(p: str) -> str:
    """Radical bem simples (cobre plural e flexões comuns do português)."""
    return p[:6] if len(p) > 6 else p


def termos(texto: str, expandir: bool = False) -> list[str]:
    out = []
    for p in normalizar(texto).split():
        if p in _STOP or len(p) < 2:
            continue
        out.append(_raiz(p))
        if expandir and p in _SINONIMOS:
            out.append(_raiz(_SINONIMOS[p]))
    return out


# ------------------------------------------------------------------ manual
_cache: dict = {}


def carregar_manual(caminho: Path | None = None) -> list[Secao]:
    """Lê o manual e separa por seções '## '. Relê sozinho se o arquivo mudar."""
    caminho = Path(caminho or MANUAL)
    if not caminho.exists():
        return []
    chave = (str(caminho), caminho.stat().st_mtime)
    if _cache.get("chave") == chave:
        return _cache["secoes"]
    bruto = re.sub(r"<!--.*?-->", "", caminho.read_text(encoding="utf-8"), flags=re.S)
    secoes = []
    for bloco in re.split(r"^## +", bruto, flags=re.M)[1:]:
        titulo, _, corpo = bloco.partition("\n")
        titulo, corpo = titulo.strip(), corpo.strip()
        if titulo and corpo:
            secoes.append(Secao(titulo, corpo, termos(titulo + " " + corpo), termos(titulo)))
    _cache.update(chave=chave, secoes=secoes)
    return secoes


def buscar(pergunta: str, secoes: list[Secao] | None = None, k: int = 3) -> list[tuple[Secao, float]]:
    """Seções mais parecidas com a pergunta (TF-IDF simples, título pesa mais)."""
    secoes = carregar_manual() if secoes is None else secoes
    q = termos(pergunta, expandir=True)
    if not q or not secoes:
        return []
    n = len(secoes)
    df = {t: sum(1 for s in secoes if t in s.termos) for t in set(q)}
    res = []
    for s in secoes:
        nota = 0.0
        for t in set(q):
            if not df[t]:
                continue
            idf = math.log(1 + n / df[t])
            tf = s.termos.count(t)
            nota += idf * (math.log(1 + tf) + 2.5 * (t in s.termos_titulo))
        if nota > 0:
            res.append((s, nota))
    res.sort(key=lambda x: -x[1])
    return res[:k]


# ------------------------------------------------------------------ pergunta clínica
_USO = re.compile(r"\b(como|onde|botao|clic|tela|campo|pagina|aba|regra|significa|quer dizer|"
                  r"funciona|serve|aparece|mostra|tempo maximo|cada cor|mais grave|preencher|marcar)", re.I)
# Sempre clínica: remédio, conduta, diagnóstico
_CLINICA_FORTE = re.compile(
    r"(\b(antibiot|amoxicil|clindamic|dipirona|ibuprofen|nimesul|paracetamol|anti inflamat|analgesic|"
    r"posologia|dosagem|dose|receit|prescrev|medicar|medicamento|remedio)"
    r"|\bdevo\s+(extrair|drenar|tratar|medicar|encaminhar|liberar|operar)"
    r"|\bposso\s+(extrair|drenar|liberar|medicar)"
    r"|\bqual\s+(e\s+)?(o\s+)?(diagnostico|tratamento|conduta)\b"
    r"|\b(que|qual)\s+cor\s+(eu\s+)?(dou|daria|devo|seria)\b)", re.I)
# Clínica quando não há palavra de uso do app ("esse paciente é urgente?")
_CLINICA_CASO = re.compile(
    r"(\b(esse|este|meu|minha|nosso)\s+(paciente|caso)\b"
    r"|\b(paciente|crianca|gestante|idoso|senhor|senhora)\s+(com|tem|esta|chegou|relata|apresenta)\b)", re.I)
_SINTOMA = re.compile(r"\b(dor|doendo|doi|inchad|inchac|sangr|febre|pus|abscess|trismo|fratur|avuls|trauma)", re.I)


def eh_clinica(pergunta: str) -> bool:
    """True para pedidos de opinião clínica sobre um paciente (cor, remédio, diagnóstico)."""
    t = normalizar(pergunta)
    if _CLINICA_FORTE.search(t):
        return True
    if _USO.search(t):
        return False
    # Caso concreto ou relato de sintomas sem nenhuma palavra de uso do app
    return bool(_CLINICA_CASO.search(t) or _SINTOMA.search(t))


# ------------------------------------------------------------------ respostas
def _trecho(texto: str, limite: int = 900) -> str:
    if len(texto) <= limite:
        return texto
    partes, total = [], 0
    for p in texto.split("\n\n"):
        if total and total + len(p) > limite:
            break
        partes.append(p)
        total += len(p) + 2
    return "\n\n".join(partes)


def responder_sem_llm(pergunta: str, achados: list[tuple[Secao, float]]) -> Resposta:
    s = achados[0][0]
    texto = _trecho(s.texto)
    if texto != s.texto:
        texto += "\n\n_(continua no manual)_"
    return Resposta(texto, [s.titulo], "manual")


_SISTEMA = """Você é a mascote de ajuda da CamIA, um app de triagem de urgência odontológica.
Regras:
1. Responda SOMENTE com o que está nas seções do manual abaixo. Não invente botões, telas nem passos.
2. Responda em português do Brasil, curto: no máximo 6 frases ou 6 passos numerados. Use os nomes dos botões em **negrito**, como no manual.
3. Na última linha escreva: Seção: <título exato da seção que você usou>.
4. Se a resposta não estiver nas seções, responda só: NAO_SEI
5. Nunca dê opinião clínica (cor de um paciente, diagnóstico, remédio, conduta). Se pedirem, responda só: CLINICO"""


def _montar_usuario(pergunta: str, achados: list[tuple[Secao, float]]) -> str:
    blocos = "\n\n".join(f"### Seção: {s.titulo}\n{s.texto}" for s, _ in achados)
    return f"Manual da CamIA (trechos):\n\n{blocos}\n\nPergunta do usuário: {pergunta.strip()}"


def responder_com_llm(pergunta: str, achados: list[tuple[Secao, float]], chat=None) -> Resposta | None:
    """Resposta escrita pela IA local, presa às seções encontradas. None = usar a busca simples."""
    if chat is None:
        import llm_local
        if not llm_local.disponivel():
            return None
        chat = llm_local.chat
    try:
        saida = chat(_SISTEMA, _montar_usuario(pergunta, achados), max_tokens=500).strip()
    except Exception:
        return None
    if not saida or "NAO_SEI" in saida:
        return None
    if saida.startswith("CLINICO"):
        return Resposta(RECUSA_CLINICA, ["Antes de começar"], "clinica")
    titulos = {s.titulo for s, _ in achados}
    m = re.search(r"^\s*\**\s*Se[cç][aã]o\s*:?\**\s*:?\s*(.+?)\s*\**\s*$", saida, flags=re.M | re.I)
    citada = m.group(1).strip().strip("*").strip() if m else ""
    if citada not in titulos:
        # Citou seção que não existe (ou não citou): não arrisca, usa o trecho do manual.
        return None
    corpo = (saida[:m.start()] + saida[m.end():]).strip()
    return Resposta(corpo, [citada], "llm") if corpo else None


def responder(pergunta: str, usar_llm: bool | None = None, chat=None) -> Resposta:
    pergunta = (pergunta or "").strip()
    if not pergunta:
        return Resposta(SAUDACAO, [], "manual")
    if eh_clinica(pergunta):
        return Resposta(RECUSA_CLINICA, ["Antes de começar"], "clinica")
    achados = buscar(pergunta)
    if not achados or achados[0][1] < 1.0:
        return Resposta(NAO_ACHEI, [], "nao_achei")
    usar_llm = USAR_LLM if usar_llm is None else usar_llm
    if usar_llm:
        r = responder_com_llm(pergunta, achados, chat=chat)
        if r:
            return r
    return responder_sem_llm(pergunta, achados)
