"""
Classificação de urgência por cores (5 níveis), base CURADA e citável.

Fonte única: conhecimento/classificacao_urgencia.json — o mesmo arquivo é
indexado pelo RAG (cada nível vira um trecho citável) e usado pela UI.
A CamIA NÃO classifica sozinha: o estagiário escolhe o nível com o
supervisor; a CamIA mostra as definições literais e registra a escolha.
"""

from __future__ import annotations
import json
import datetime as dt
from pathlib import Path

ARQUIVO = Path(__file__).parent / "conhecimento" / "classificacao_urgencia.json"
_DADOS = json.loads(ARQUIVO.read_text(encoding="utf-8"))

FONTE: str = _DADOS["fonte"]
TITULO: str = _DADOS["titulo"]

NIVEIS: list[dict] = sorted(
    [{**i, "codigo": i["id"], "fonte": FONTE} for i in _DADOS["itens"]],
    key=lambda n: n["ordem"])

# Níveis que exigem acionar o supervisor imediatamente.
GRAVES = {"emergencia", "muito_urgente"}


def nivel(codigo: str) -> dict | None:
    return next((n for n in NIVEIS if n["codigo"] == codigo), None)


def registro(codigo: str, passo: str = "") -> dict:
    """Dict salvo em st.session_state.classificacao e no relatório."""
    n = nivel(codigo)
    return {"codigo": n["codigo"], "rotulo": n["rotulo"], "cor": n["cor"],
            "cor_hex": n["cor_hex"], "cor_texto": n["cor_texto"],
            "definicao": n["definicao"], "fonte": FONTE,
            "hora": dt.datetime.now().strftime("%H:%M"), "passo": passo}


def nivel_por_cor(cor: str) -> dict | None:
    """Nível a partir do nome da cor (vermelho, laranja, amarelo, verde, azul)."""
    return next((n for n in NIVEIS if n["cor"] == cor), None)
