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


SAUDACAO = ("Oi! Eu sou a CamIA. Tiro dúvidas sobre **como usar o app**, com base no manual, e respondo "
            "**números do sistema** (atendimentos, boxes, cores, tempos), contando no banco na hora. "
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
    tipo: str                           # "manual" | "llm" | "clinica" | "nao_achei" | "dados"


# ------------------------------------------------------------------ texto
_STOP = set("""
a o as os um uma uns umas de do da dos das no na nos nas em por para pra com sem e ou que se
eu voces ele ela isso esse essa este esta aqui ali la me te lhe meu minha seu sua como onde
quando qual quais quem porque pq ao aos à é eh ser ter tem sao foi vai faz fazer posso pode
consigo devo preciso quero gostaria saber sobre algum alguma mais muito ja so nao sim tudo
camia app aplicativo sistema tela usar uso ola oi bom dia boa tarde noite obrigado obrigada
""".split())

# palavra da pergunta -> palavras do manual que também valem
_SINONIMOS = {
    "voz": "microfone transcrever whisper", "microfone": "voz", "gravar": "voz microfone",
    "falar": "voz microfone", "fala": "voz microfone", "gravo": "voz microfone", "audio": "voz microfone", "ditar": "voz microfone",
    "apresentar": "demonstracao", "apresento": "demonstracao", "apresentacao": "demonstracao",
    "demo": "demonstracao", "ficticio": "demonstracao", "ficticios": "demonstracao",
    "comeco": "relato classificar", "comecar": "relato classificar", "iniciar": "relato classificar",
    "significa": "nome tempo", "cores": "cor", "prazo": "tempo", "espera": "tempo",
    "corrige": "professor", "corrigir": "professor", "supervisor": "professor",
    "troco": "trocar decidir", "mudar": "trocar decidir", "mudo": "trocar decidir",
    "alterar": "trocar decidir", "sugerida": "decidir",
    "guardado": "dados", "guardados": "dados", "salvo": "dados", "salvos": "dados",
    "privacidade": "dados", "lgpd": "dados", "armazenado": "dados",
    "esus": "sus atendimento exportar", "rnds": "atendimento exportar", "ledi": "esus",
    "treino": "treinar retreinar", "treinar": "retreinar", "retreino": "retreinar",
    "versoes": "versao", "volto": "voltar", "ollama": "ia", "llm": "ia",
    "erro": "problemas", "travou": "problemas", "porta": "8501 problemas",
    "imprimir": "baixar ficha", "imprimo": "baixar ficha", "pdf": "ficha",
    "senha": "administracao", "esqueci": "senha problemas",
    "mascote": "mascote", "ajuda": "mascote", "voce": "mascote",
    "subtriagem": "glossario", "sobretriagem": "glossario", "carencia": "glossario",
    "urgente": "cor tempo", "artigos": "documentos", "protocolos": "documentos",
    "faltou": "paciente simulado", "virtual": "paciente simulado", "treinar": "paciente simulado",
    "novo": "novidades interface", "novidade": "novidades interface", "novidades": "novidades interface",
    "romeo": "romeo integracao", "integracao": "romeo", "prontuario": "romeo prontuario",
    "anonimo": "romeo identificacao", "anonimizar": "romeo identificacao", "api": "romeo porta",
    "riscado": "o que mudaria a cor", "riscada": "o que mudaria a cor", "contrafactual": "o que mudaria a cor",
}

# Perguntas quebra-gelo mostradas ao abrir a conversa, cada uma com a seção
# do manual que a responde (assim a resposta não depende da busca): pergunta -> início do título da seção
SECAO_QUEBRA_GELO = {
    # pergunta: (início do título da seção, trecho onde começa a resposta sem IA)
    "Como começo uma triagem?": ("Triagem, passo a passo › 1.", ""),
    "O que significa cada cor?": ("As páginas da CamIA", "**As cinco cores"),
    "Como o professor corrige a cor?": ("Triagem, passo a passo › 5.", ""),
    "Onde ficam os dados?": ("Artigos, dados e problemas comuns › Onde ficam os dados", ""),
    "Como uso a voz?": ("Triagem, passo a passo › 1.", "- **Voz.**"),
    "Como apresento sem dados reais?": ("Triagem, passo a passo › O modo demonstração", ""),
    "Como treino com o paciente simulado?": ("Novidades da Interface 3.7 › Paciente simulado", ""),
    "Como funciona a fila?": ("Fila e boxes › Como a fila se ordena", ""),
    "Quando o box 1 abre?": ("Fila e boxes › O box 1 é de emergência", ""),
    "Como funciona a integração com o ROMEO?": ("Integração com o ROMEO", ""),
}
QUEBRA_GELO = list(SECAO_QUEBRA_GELO)
# Exemplos de perguntas sobre os dados (respondidas contando no banco, na hora;
# qualquer outra pergunta parecida também funciona).
QUEBRA_GELO_DADOS = ["Quantos atendimentos fizemos esta semana?", "Qual box está sendo mais usado?",
                     "Como ficou a classificação dos casos por cor?", "Qual o tempo médio de atendimento?"]


def normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.replace("e-sus", "esus")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


_SUFIXOS = ("acoes", "icoes", "mente", "ando", "endo", "indo", "aram", "eram", "acao", "icao",
            "oes", "aes", "ais", "ar", "er", "ir", "ou", "ei", "am", "em", "es", "os", "as", "a", "e", "o", "s")


def _raiz(p: str) -> str:
    """Radical simples do português: tira uma terminação comum e corta em 6 letras."""
    if not p.isalpha():
        return p
    for suf in _SUFIXOS:
        if p.endswith(suf) and len(p) - len(suf) >= 3:
            p = p[:-len(suf)]
            break
    return p[:6]


def termos(texto: str, expandir: bool = False) -> list[str]:
    out = []
    for p in normalizar(texto).split():
        if p in _STOP or len(p) < 2:
            continue
        out.append(_raiz(p))
        if expandir and p in _SINONIMOS:
            out += [_raiz(x) for x in _SINONIMOS[p].split()]
    return out


# ------------------------------------------------------------------ manual
_cache: dict = {}


def _tabela_para_lista(linhas: list[str]) -> list[str]:
    """Tabela markdown -> lista ('- **Coluna 1**: col 2 · col 3'), que cabe na janela da ajuda."""
    def celulas(ln):
        ln = ln.strip().strip("|").replace("\\|", "\x00")
        return [c.strip().replace("\x00", "|") for c in ln.split("|")]
    linhas = [ln for ln in linhas if not re.match(r"^\s*\|?\s*:?-{3,}", ln)]
    if len(linhas) < 2:
        return linhas
    out = []
    for ln in linhas[1:]:                       # a 1ª linha é o cabeçalho
        c = celulas(ln)
        out.append(f"- **{c[0]}**: " + " · ".join(x for x in c[1:] if x))
    return out


def limpar_markdown(texto: str) -> str:
    """Tira figuras e legendas, achata tabelas e blocos de código do manual exportado."""
    out, tabela, codigo = [], [], False
    for ln in texto.split("\n"):
        if ln.strip().startswith("```"):
            codigo = not codigo
            continue
        if codigo:
            if ln.strip():
                out.append(f"`{ln.strip()}`")
            continue
        if ln.lstrip().startswith("|"):
            tabela.append(ln)
            continue
        if tabela:
            out += _tabela_para_lista(tabela)
            tabela = []
        if re.match(r"^\s*\[image:.*\]\s*$", ln) or re.match(r"^\s*\*Figura \d+\..*\*\s*$", ln):
            continue
        out.append(re.sub(r"^>\s?", "", ln))
    if tabela:
        out += _tabela_para_lista(tabela)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def carregar_manual(caminho: Path | None = None) -> list[Secao]:
    """Lê o manual e separa por seções '## ' e subseções '### '.
    Relê sozinho se o arquivo mudar."""
    caminho = Path(caminho or MANUAL)
    if not caminho.exists():
        return []
    chave = (str(caminho), caminho.stat().st_mtime)
    if _cache.get("chave") == chave:
        return _cache["secoes"]
    bruto = re.sub(r"<!--.*?-->", "", caminho.read_text(encoding="utf-8"), flags=re.S)
    secoes, pai = [], ""
    for m in re.finditer(r"^(#{2,3}) +([^\n]+)\n(.*?)(?=^#{2,3} |\Z)", bruto, flags=re.M | re.S):
        nivel, titulo, corpo = m.group(1), m.group(2).strip(), limpar_markdown(m.group(3))
        if nivel == "##":
            pai = titulo
        else:
            titulo = f"{pai} › {titulo}" if pai else titulo
        if corpo:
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
        if s.titulo.startswith("Casos práticos"):
            nota *= 0.85            # passo a passo das telas vem antes dos exemplos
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
_ITEM = re.compile(r"^\s*[-•*]\s+")       # só itens com marcador; passos numerados ficam juntos


def _unidades(texto: str) -> list[str]:
    """Pedaços da seção: cada parágrafo, e cada item de lista separado.
    Um título solto em negrito ('**As cinco cores**') vai junto do pedaço seguinte."""
    out, pend = [], ""
    for p in texto.split("\n\n"):
        linhas = p.split("\n")
        if re.fullmatch(r"\*\*[^*]+\*\*:?", linhas[0].strip()) and len(linhas) == 1:
            pend = p.strip()
            continue
        if all(_ITEM.match(ln) for ln in linhas if ln.strip()) and len(linhas) > 1:
            pedacos = linhas
        elif len(linhas) > 1 and _ITEM.match(linhas[1]) and not _ITEM.match(linhas[0]):
            pedacos = [linhas[0] + "\n" + linhas[1]] + linhas[2:]   # título + 1º item juntos
        else:
            pedacos = [p]
        if pend:
            pedacos[0] = pend + "\n\n" + pedacos[0]
            pend = ""
        out += [x for x in pedacos if x.strip()]
    if pend:
        out.append(pend)
    return out


def _ate_limite(texto: str, limite: int = 800) -> str:
    """Começo do texto, cortado no fim de um parágrafo."""
    partes, total = [], 0
    for p in texto.split("\n\n"):
        if partes and total > 300 and total + len(p) > limite:
            break
        partes.append(p)
        total += len(p) + 2
    return "\n\n".join(partes)


def _trecho(texto: str, pergunta: str = "", limite: int = 800) -> str:
    """Seção longa: mostra só os pedaços que combinam com a pergunta, na ordem do manual."""
    if len(texto) <= limite:
        return texto
    us = _unidades(texto)
    q = set(termos(pergunta, expandir=True))
    nota = [len(q & set(termos(u))) for u in us]
    if q and max(nota) > 0:
        ordem = [i for i in sorted(range(len(us)), key=lambda i: (-nota[i], i)) if nota[i] > 0]
    else:
        ordem = list(range(len(us)))        # nada combina: começo da seção
    escolhidos, total = [], 0
    for i in ordem:
        if escolhidos and total + len(us[i]) > limite:
            continue
        escolhidos.append(i)
        total += len(us[i]) + 2
    escolhidos.sort()
    partes = []
    for k, i in enumerate(escolhidos):
        junta = k and i == escolhidos[k - 1] + 1 and _ITEM.match(us[i])
        partes.append(("\n" if junta else "\n\n") + us[i] if k else us[i])
    return "".join(partes)


def responder_sem_llm(pergunta: str, achados: list[tuple[Secao, float]],
                      ancora: str | None = None) -> Resposta:
    s = achados[0][0]
    if ancora is not None:                  # pergunta quebra-gelo: trecho fixo da seção
        texto = _ate_limite(s.texto[s.texto.index(ancora):] if ancora in s.texto else s.texto)
    else:
        texto = _trecho(s.texto, pergunta)
    if len(texto) < len(s.texto) - 5:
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
    usar_llm = USAR_LLM if usar_llm is None else usar_llm
    # Pergunta sobre os números do sistema: conta no banco na hora (consultas.py)
    import consultas
    if consultas.eh_pergunta_de_dados(pergunta):
        try:
            r = consultas.responder(pergunta, usar_llm=usar_llm, chat=chat)
            return Resposta(r.texto, [r.fonte], "dados")
        except Exception:
            pass
    if eh_clinica(pergunta):
        return Resposta(RECUSA_CLINICA, ["Antes de começar"], "clinica")
    achados = buscar(pergunta)
    fixa = SECAO_QUEBRA_GELO.get(pergunta)
    ancora = None
    if fixa:
        sec = next((x for x in carregar_manual() if x.titulo.startswith(fixa[0])), None)
        if sec:
            achados = [(sec, 99.0)] + [(x, n) for x, n in achados if x is not sec][:2]
            ancora = fixa[1]
    if not achados or achados[0][1] < 1.0:
        return Resposta(NAO_ACHEI, [], "nao_achei")
    if usar_llm:
        r = responder_com_llm(pergunta, achados, chat=chat)
        if r:
            return r
    return responder_sem_llm(pergunta, achados, ancora)
