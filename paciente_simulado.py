"""
Paciente simulado para treino de anamnese (casos 100% FICTÍCIOS).

O aluno conversa (texto ou voz) com um paciente virtual, faz a anamnese e
escolhe a cor. No fim, a CamIA compara com o gabarito do caso e mostra o
que faltou perguntar.

Regra principal: o paciente SÓ revela o que está escrito no caso
(exemplos/pacientes_simulados.json). Cada pergunta é ligada a um ou mais
TÓPICOS (febre, inchaço, remédios...) e a resposta é a fala escrita no caso
para aquele tópico, palavra por palavra. O LLM local, quando ligado, só
ajuda a entender perguntas que as palavras-chave não pegaram: ele escolhe
tópicos da lista e nunca escreve a resposta. Tópico que o caso não tem ->
"Isso eu não sei dizer". Pergunta que não liga a nenhum tópico -> "Não
entendi, pode perguntar de outro jeito?".

Os casos e as cores (gabaritos) são PROPOSTA da equipe CamIA, a validar pela
professora. Nada do treino é gravado na base de casos. Os 50 casos reais
NUNCA entram aqui (têm datas e outros quase-identificadores).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import config
import campos_rapidos as cr
import triagem
from triagem import GRAV, ROTULO

ARQUIVO = config.BASE_DIR / "exemplos" / "pacientes_simulados.json"

# Tópicos da anamnese de urgência e as palavras que os ligam a uma pergunta
# (texto sem acento e em minúsculas).
TOPICOS: dict[str, dict] = {
    "queixa": {"rotulo": "Queixa principal",
               "rx": r"o que (aconteceu|houve|o senhor tem|a senhora tem|voce tem|esta sentindo|sente|traz|trouxe)"
                     r"|qual (e )?(a |sua )?queixa|como posso (te |lhe )?ajudar|em que posso|me (conte|conta|fala|diga)"
                     r"|o que (te |o |a )?(traz|trouxe)|motivo da (consulta|visita)|por que (veio|procurou)"},
    "local": {"rotulo": "Local (qual dente, que lado)",
              "rx": r"\bonde\b|qual dente|que dente|qual lado|que lado|\blado\b|\blocal|\bregiao|em cima|embaixo|\bfundo\b"},
    "inicio": {"rotulo": "Quando começou",
               "rx": r"desde quando|ha quanto tempo|quanto tempo|comec|faz quanto|quando (foi|apareceu|surgiu|inici)"},
    "intensidade": {"rotulo": "Intensidade da dor (0 a 10)",
                    "rx": r"0 a 10|zero a dez|de 0|de zero|\bnota\b|intensidade|quanto (doi|esta doendo|de dor)|muito forte|\bforte\b|escala|doi muito"},
    "tipo_dor": {"rotulo": "Tipo da dor",
                 "rx": r"latej|pulsa|espontan|sozinh|\bfrio|quente|gelad|mastig|\bnoite|acord|irradi|ouvido|cabeca"
                       r"|continu|tipo de dor|como (e|esta) (a|essa) dor|que tipo|piora|melhora com"},
    "inchaco": {"rotulo": "Inchaço",
                "rx": r"incha|edema|\brosto|\bface\b|caroco"},
    "febre": {"rotulo": "Febre",
              "rx": r"febre|febril|temperatura|calafrio"},
    "abrir_boca": {"rotulo": "Abrir a boca (trismo)",
                   "rx": r"abr\w* a boca|trismo"},
    "engolir": {"rotulo": "Engolir, falar, comer",
                "rx": r"engol|saliva|\bcomer|aliment|\bbaba"},
    "respirar": {"rotulo": "Respiração",
                 "rx": r"respir|falta de ar|\bfolego|sufoc"},
    "sangramento": {"rotulo": "Sangramento",
                    "rx": r"sangr|hemorrag"},
    "pus": {"rotulo": "Pus ou secreção",
            "rx": r"\bpus\b|secrec|gosto ruim|mau gosto|mau cheiro"},
    "trauma": {"rotulo": "Trauma (batida, queda)",
               "rx": r"bateu|batida|queda|\bcaiu|trauma|acidente|pancada|machuc"},
    "remedio_dor": {"rotulo": "Remédio que tomou para a dor",
                    "rx": r"tomou|tomando (algo|alguma coisa|remedio)|remedio (para|pra) (a )?dor|analges|se medicou|automedic"},
    "doencas": {"rotulo": "Doenças (pressão, diabetes, coração...)",
                "rx": r"doenca|problema de saude|diabet|acucar|pressao|hipertens|coracao|cardi|asma|tratamento medico"
                      r"|saude geral|\bcondicao"},
    "medicamentos": {"rotulo": "Remédios de uso contínuo (anticoagulante)",
                     "rx": r"remedios? de uso|uso continuo|(toma|usa) (algum |alguma |outro |outros )?(remedio|medica)"
                           r"|todo dia|anticoag|afinar o sangue|afina o sangue"},
    "alergia": {"rotulo": "Alergias",
                "rx": r"alergi"},
    "gravidez": {"rotulo": "Gravidez",
                 "rx": r"gravid|gestante|gestacao|gravida"},
    "habitos": {"rotulo": "Fumo, álcool e drogas",
                "rx": r"\bfum|cigarr|alcool|\bbeb(e|o|ida)|cerveja|droga"},
    "imunidade": {"rotulo": "Imunidade baixa",
                  "rx": r"imun|quimio|transplant|corticoide|\bhiv\b"},
}
_RX = {k: re.compile(v["rx"]) for k, v in TOPICOS.items()}
IMPORTANCIA = {"essencial": "Essencial para a cor", "recomendado": "Recomendado", "extra": "Extra"}


@lru_cache(maxsize=1)
def dados() -> dict:
    return json.loads(Path(ARQUIVO).read_text(encoding="utf-8"))


def casos() -> list[dict]:
    return dados()["casos"]


def caso_por_id(cid: str) -> dict | None:
    return next((c for c in casos() if c["id"] == cid), None)


def selo(nome_professora: str = "") -> str:
    d = dados()
    if str(d.get("validado_por", "")).strip():
        return f"validado por {d['validado_por']}"
    return f"proposta a validar pela {nome_professora.strip() or 'professora responsável'}"


# ------------------------------------------------------------ conversa
def topicos_da_pergunta(pergunta: str) -> list[str]:
    """Tópicos que a pergunta toca (pelas palavras), na ordem de TOPICOS."""
    t = triagem.norm(pergunta)
    return [k for k, rx in _RX.items() if rx.search(t)]


def _topicos_llm(pergunta: str, caso: dict) -> list[str]:
    """LLM local escolhe tópicos da lista (nunca escreve a resposta)."""
    try:
        import llm_local
        if not llm_local.disponivel():
            return []
        lista = "\n".join(f"- {k}: {v['rotulo']}" for k, v in TOPICOS.items())
        resp = llm_local.chat(
            "Você classifica perguntas de anamnese odontológica. Responda só com JSON "
            '{"topicos": ["id", ...]} usando SOMENTE ids da lista. Se a pergunta não for '
            'sobre nenhum tópico, responda {"topicos": []}.',
            f"Tópicos:\n{lista}\n\nPergunta do aluno: {pergunta}\n\nJSON:", max_tokens=80)
        m = re.search(r"\{.*\}", resp, re.S)
        ids = json.loads(m.group(0)).get("topicos", []) if m else []
        return [i for i in ids if i in TOPICOS][:3]
    except Exception:
        return []


@dataclass
class Resposta:
    texto: str
    topicos: list[str]            # tópicos que a pergunta tocou
    revelados: list[str]          # tópicos do caso revelados agora
    pelo_llm: bool = False


def responder(pergunta: str, caso: dict, usar_llm: bool = True) -> Resposta:
    tops = topicos_da_pergunta(pergunta)
    pelo_llm = False
    if not tops and usar_llm:
        tops = _topicos_llm(pergunta, caso)
        pelo_llm = bool(tops)
    if not tops:
        return Resposta(dados()["nao_entendeu"], [], [])
    falas, revelados = [], []
    for k in tops:
        item = caso["topicos"].get(k)
        if item:
            falas.append(item["fala"])
            revelados.append(k)
        elif k == "gravidez" and caso.get("sexo") == "M":
            falas.append("Não, doutor(a), sou homem.")
    if not falas:
        return Resposta(dados()["nao_sabe"], tops, [], pelo_llm)
    return Resposta(" ".join(dict.fromkeys(falas)), tops, revelados, pelo_llm)


# ------------------------------------------------------------ anamnese levantada
def _sexo(caso: dict) -> str:
    return {"F": "sexo feminino", "M": "sexo masculino"}.get(caso.get("sexo", ""), "")


def relato(caso: dict, revelados: list[str]) -> str:
    """Anamnese como o aluno registraria, só com o que foi revelado (a queixa
    da abertura sempre conta)."""
    ordem = ["queixa"] + [k for k in TOPICOS if k != "queixa" and k in revelados]
    partes = [caso["topicos"][k]["registro"] for k in ordem if k in caso["topicos"]]
    return " ".join(partes)


def campos(caso: dict, revelados: list[str]) -> cr.CamposRapidos:
    """Perguntas rápidas respondidas na conversa (dor 0-10, início, tipo...)."""
    d: dict = {}
    for k in revelados:
        d.update(caso["topicos"].get(k, {}).get("campos", {}))
    return cr.CamposRapidos.de_dict(d)


# ------------------------------------------------------------ correção
@dataclass
class Correcao:
    cor_aluno: str
    cor_gabarito: str
    diferenca: int                         # >0: aluno escolheu MENOS grave (subtriagem)
    essenciais_feitas: list[str]
    faltou_essencial: list[dict]           # [{"topico", "rotulo", "por_que"}]
    faltou_recomendado: list[dict]
    n_perguntas: int
    sugestao_com_o_que_levantou: object = None     # triagem.Sugestao
    sugestao_caso_completo: object = None
    relato_levantado: str = ""
    campos_levantados: object = None
    extras: dict = field(default_factory=dict)

    @property
    def resultado(self) -> str:
        if self.diferenca == 0:
            return "acertou"
        return "subtriagem" if self.diferenca > 0 else "sobretriagem"

    def mensagem(self) -> str:
        g, a = ROTULO[self.cor_gabarito], ROTULO[self.cor_aluno]
        if self.diferenca == 0:
            return f"Você escolheu {a}, a mesma cor do gabarito."
        n = abs(self.diferenca)
        niv = "1 nível" if n == 1 else f"{n} níveis"
        if self.diferenca > 0:
            return (f"Você escolheu {a}; o gabarito é {g}. Ficou {niv} MENOS grave (subtriagem): "
                    "é o erro mais perigoso, porque o paciente espera mais do que deveria.")
        return (f"Você escolheu {a}; o gabarito é {g}. Ficou {niv} mais grave (sobretriagem): "
                "seguro para o paciente, mas ocupa a vaga de quem é mais urgente.")


def corrigir(caso: dict, revelados: list[str], cor_aluno: str, n_perguntas: int,
             triador: triagem.Triador | None = None) -> Correcao:
    rev = set(revelados) | {"queixa"}
    faltou = {"essencial": [], "recomendado": []}
    feitas = []
    for k, item in caso["topicos"].items():
        imp = item.get("importancia", "extra")
        if k in rev:
            if imp == "essencial":
                feitas.append(TOPICOS[k]["rotulo"])
            continue
        if imp in faltou:
            faltou[imp].append({"topico": k, "rotulo": TOPICOS[k]["rotulo"], "por_que": item.get("por_que", "")})
    c = Correcao(cor_aluno=cor_aluno, cor_gabarito=caso["cor_gabarito"],
                 diferenca=GRAV[cor_aluno] - GRAV[caso["cor_gabarito"]],
                 essenciais_feitas=feitas, faltou_essencial=faltou["essencial"],
                 faltou_recomendado=faltou["recomendado"], n_perguntas=n_perguntas)
    c.relato_levantado = relato(caso, sorted(rev))
    c.campos_levantados = campos(caso, sorted(rev))
    if triador is not None:
        # A CamIA classifica o que o aluno levantou e o caso completo (sem LLM:
        # resposta rápida e igual a cada treino).
        c.sugestao_com_o_que_levantou = triador.sugerir(c.relato_levantado, idade=caso.get("idade"),
                                                        campos=c.campos_levantados, llm=False)
        todos = list(caso["topicos"])
        c.sugestao_caso_completo = triador.sugerir(relato(caso, todos), idade=caso.get("idade"),
                                                   campos=campos(caso, todos), llm=False)
    return c


def texto_resumo(caso: dict, conversa: list[dict], c: Correcao) -> str:
    """Resumo do treino para o aluno baixar (sem dado real: o caso é fictício)."""
    linhas = [f"CamIA · Treino com paciente simulado (caso fictício): {caso['titulo']}",
              f"Gabarito: {ROTULO[c.cor_gabarito]} ({selo()}). Sua cor: {ROTULO[c.cor_aluno]}.",
              c.mensagem(), "", f"Perguntas feitas: {c.n_perguntas}", "Conversa:"]
    for m in conversa:
        linhas.append(f"  {'Aluno' if m['quem'] == 'aluno' else 'Paciente'}: {m['texto']}")
    linhas += ["", "Anamnese levantada:", "  " + c.relato_levantado, ""]
    if c.faltou_essencial:
        linhas.append("Faltou perguntar (essencial para a cor):")
        linhas += [f"  - {f['rotulo']}: {f['por_que']}" for f in c.faltou_essencial]
    if c.faltou_recomendado:
        linhas.append("Também era bom perguntar:")
        linhas += [f"  - {f['rotulo']}" for f in c.faltou_recomendado]
    linhas += ["", f"Por que o gabarito é {ROTULO[c.cor_gabarito]}: {caso['por_que_gabarito']}"]
    return "\n".join(linhas)
