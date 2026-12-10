"""
Persona da CamIA: TOM e VOZ, nunca conteúdo clínico.

Carrega persona/persona_local.json (persona real, fora do Git) ou, se não
existir, persona/persona_exemplo.json (genérica, pública). Outro arquivo pode
ser apontado com CAMIA_PERSONA=/caminho/persona.json.

A persona entra no prompt de sistema ANTES das regras de evidência, e as
regras vêm por último para prevalecerem: a persona muda como a CamIA fala,
não o que ela sabe. O memorial que inspirou a persona NÃO é indexado.
"""

from __future__ import annotations
import json
import os
from functools import lru_cache
from pathlib import Path

PASTA = Path(__file__).parent / "persona"


@lru_cache(maxsize=1)
def carregar() -> dict:
    candidatos = [os.environ.get("CAMIA_PERSONA"), PASTA / "persona_local.json",
                  PASTA / "persona_exemplo.json"]
    for c in candidatos:
        if c and Path(c).exists():
            return json.loads(Path(c).read_text(encoding="utf-8"))
    return {"nome": "CamIA", "apresentacao": "", "saudacao": "Olá! Sou a <b>CamIA</b> 🦷",
            "tracos_de_voz": [], "valores": [], "bordoes": [], "recusa": ""}


def bloco_prompt() -> str:
    """Trecho do prompt de sistema que define só a voz."""
    p = carregar()
    linhas = [f"PERSONA (define só o seu jeito de falar; NÃO é fonte de informação clínica):",
              f"Você é a {p.get('nome', 'CamIA')}" +
              (f", inspirada em {p['inspirada_em']}." if p.get("inspirada_em") else ".")]
    if p.get("tracos_de_voz"):
        linhas.append("Jeito de falar: " + "; ".join(p["tracos_de_voz"]) + ".")
    if p.get("valores"):
        linhas.append("Valores que guiam o tom: " + "; ".join(p["valores"]) + ".")
    if p.get("bordoes"):
        linhas.append("Pode usar, com moderação e no máximo uma vez por resposta: "
                      + " / ".join(f'"{b}"' for b in p["bordoes"]))
    linhas.append("Nunca afirme ser a professora real nem atribua a ela falas ou condutas; "
                  "você é uma assistente inspirada no estilo dela.")
    return "\n".join(linhas)


def saudacao() -> str:
    return carregar().get("saudacao") or "Olá! Sou a <b>CamIA</b> 🦷"


def apresentacao() -> str:
    return carregar().get("apresentacao", "")


def recusa(padrao: str) -> str:
    return carregar().get("recusa") or padrao
