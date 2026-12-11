"""
Hipóteses diagnósticas: quais condições o relato sugere.

A lista é FECHADA e curada em conhecimento/hipoteses_diagnosticas.json
(pulpite, abscesso, pericoronarite, alveolite, trauma...). Cada hipótese tem
sinais com peso; a CamIA soma o peso dos sinais que aparecem no relato (sinal
negado, como "sem febre", não conta), desconta os sinais contra e mostra só
as que chegam ao mínimo. Cada hipótese vem com os trechos do relato que a
apoiam, para o clínico conferir.

O LLM local é opcional e restrito: ele só pode escolher hipóteses da lista e
precisa citar trechos que existem no relato. Hipótese fora da lista ou trecho
que não está no relato é descartado.

É HIPÓTESE, não diagnóstico. É PROPOSTA até a professora validar. Os 50 casos
tabulados não têm diagnóstico, então ainda não há como medir acerto.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import config
import triagem

ARQUIVO = config.CONHECIMENTO_DIR / "hipoteses_diagnosticas.json"


@dataclass
class Hipotese:
    id: str
    nome: str
    pontos: int
    apoio: list[dict]                    # [{"descricao", "trecho"}]
    contra: list[dict] = field(default_factory=list)
    conferir: str = ""
    cid: str = ""
    destino: str = ""
    pelo_llm: bool = False

    @property
    def forca(self) -> str:
        return "mais apoiada" if self.pontos >= 5 else "apoio moderado" if self.pontos >= 4 else "possível"

    def como_dict(self) -> dict:
        return dict(self.__dict__, forca=self.forca)


def carregar(caminho: Path | None = None) -> dict:
    d = json.loads(Path(caminho or ARQUIVO).read_text(encoding="utf-8"))
    for h in d["hipoteses"]:
        for s in h.get("sinais", []) + h.get("contra", []):
            s["_re"] = [re.compile(p) for p in s["padroes"]]
    return d


_DADOS: dict | None = None


def dados() -> dict:
    global _DADOS
    if _DADOS is None:
        _DADOS = carregar()
    return _DADOS


def validado(d: dict | None = None) -> bool:
    return bool(str((d or dados()).get("validado_por", "")).strip())


def selo(nome_professora: str = "", d: dict | None = None) -> str:
    d = d or dados()
    if validado(d):
        quando = f" em {d['validado_em']}" if d.get("validado_em") else ""
        return f"Lista validada por {d['validado_por']}{quando}"
    return f"Proposta: a validar pela {nome_professora.strip() or 'professora responsável'}"


def _achar(rxs: list[re.Pattern], t: str, original: str) -> str | None:
    """Primeiro trecho (não negado) que casa com algum padrão, com a palavra inteira."""
    for rx in rxs:
        for m in rx.finditer(t):
            if triagem._negado(t, m.start()):
                continue
            ini, fim = m.start(), m.end()
            while ini > 0 and t[ini - 1].isalnum():
                ini -= 1
            while fim < len(t) and t[fim].isalnum():
                fim += 1
            fonte = original if len(original) == len(t) else t
            return fonte[ini:fim].strip()
    return None


def por_regras(texto: str, d: dict | None = None) -> list[Hipotese]:
    """Todas as hipóteses que chegam ao mínimo, das mais apoiadas para as menos."""
    d = d or dados()
    t = triagem.norm(texto)
    achadas = []
    for ordem, h in enumerate(d["hipoteses"]):
        apoio, contra, pontos = [], [], 0
        for s in h.get("sinais", []):
            trecho = _achar(s["_re"], t, texto)
            if trecho is not None:
                apoio.append({"descricao": s["descricao"], "trecho": trecho})
                pontos += int(s.get("peso", 1))
        for s in h.get("contra", []):
            trecho = _achar(s["_re"], t, texto)
            if trecho is not None:
                contra.append({"descricao": s["descricao"], "trecho": trecho})
                pontos -= int(s.get("peso", 1))
        if apoio and pontos >= int(h.get("minimo", 3)):
            achadas.append((pontos, -ordem, Hipotese(
                id=h["id"], nome=h["nome"], pontos=pontos, apoio=apoio, contra=contra,
                conferir=h.get("conferir", ""), cid=h.get("cid", ""), destino=h.get("destino", ""))))
    achadas.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [h for *_, h in achadas]


# ------------------------------------------------------------ LLM restrito
def _prompt(texto: str, d: dict) -> tuple[str, str]:
    lista = "\n".join(f"- {h['id']}: {h['nome']}. Sinais típicos: "
                      + "; ".join(s["descricao"].lower() for s in h.get("sinais", []))
                      for h in d["hipoteses"])
    sistema = (
        "Você ajuda estagiários de odontologia no pronto-atendimento. Diga quais hipóteses diagnósticas "
        "o relato sugere, escolhendo SOMENTE da lista fechada abaixo (use o id exato). Para cada hipótese, "
        "copie de 1 a 3 trechos CURTOS e LITERAIS do relato que a apoiam. Não invente sintomas que não "
        "estão no relato. Se nada da lista se aplica, devolva lista vazia. No máximo 3 hipóteses, da mais "
        'para a menos provável. Responda só com JSON: {"hipoteses": [{"id": "...", "trechos": ["..."]}]}')
    usuario = f"Lista fechada de hipóteses:\n{lista}\n\nRelato do paciente:\n{texto}\n\nJSON:"
    return sistema, usuario


def validar_llm(resposta: str, texto: str, d: dict | None = None) -> list[dict]:
    """Só fica o que é da lista e cita trechos que existem no relato."""
    d = d or dados()
    ids = {h["id"] for h in d["hipoteses"]}
    t = re.sub(r"\s+", " ", triagem.norm(texto))
    m = re.search(r"\{.*\}", resposta or "", re.S)
    try:
        bruto = json.loads(m.group(0)).get("hipoteses", []) if m else []
    except (json.JSONDecodeError, AttributeError):
        return []
    aceitas, vistos = [], set()
    for item in bruto if isinstance(bruto, list) else []:
        if not isinstance(item, dict):
            continue
        hid = str(item.get("id", "")).strip()
        if hid not in ids or hid in vistos:
            continue
        trechos = [str(x).strip() for x in item.get("trechos", []) if isinstance(x, str)]
        bons = [x for x in trechos if len(x) >= 4 and re.sub(r"\s+", " ", triagem.norm(x)) in t]
        if bons:
            vistos.add(hid)
            aceitas.append({"id": hid, "trechos": bons[:3]})
    return aceitas[:3]


def com_llm(texto: str, regras: list[Hipotese] | None = None, d: dict | None = None) -> tuple[list[Hipotese], str]:
    """Junta as hipóteses das regras com as que o LLM local escolheu (e comprovou
    com trechos do relato). Devolve (lista, situação em uma frase)."""
    import llm_local
    d = d or dados()
    regras = list(regras if regras is not None else por_regras(texto, d))
    try:
        resp = llm_local.chat(*_prompt(texto, d), max_tokens=400)
    except Exception as e:  # noqa: BLE001
        return regras, f"LLM local indisponível ({type(e).__name__}); ficam só as regras."
    aceitas = validar_llm(resp, texto, d)
    por_id = {h.id: h for h in regras}
    novas = 0
    for a in aceitas:
        if a["id"] in por_id:
            por_id[a["id"]].pelo_llm = True
            continue
        h = next(x for x in d["hipoteses"] if x["id"] == a["id"])
        regras.append(Hipotese(id=h["id"], nome=h["nome"], pontos=0, pelo_llm=True,
                               apoio=[{"descricao": "Trecho citado pelo LLM local", "trecho": x} for x in a["trechos"]],
                               conferir=h.get("conferir", ""), cid=h.get("cid", ""), destino=h.get("destino", "")))
        novas += 1
    if not aceitas:
        return regras, "O LLM local não acrescentou hipóteses comprovadas por trechos do relato."
    return regras, (f"O LLM local concordou com {len(aceitas) - novas} e acrescentou {novas} "
                    "hipótese(s) da lista, cada uma com trecho do relato.")


def sugerir(texto: str, n: int | None = None, d: dict | None = None) -> list[Hipotese]:
    d = d or dados()
    return por_regras(texto, d)[: n or int(d.get("max_mostrar", 3))]


def em_linha(hs: list[Hipotese]) -> str:
    return "; ".join(h.nome for h in hs)
