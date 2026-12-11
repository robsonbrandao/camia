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
# Fontes detalhadas (definições da equipe x tempos do protocolo municipal).
FONTES: list[dict] = _DADOS.get("fontes", [])
FONTE_TEMPOS: str = next((f["citacao"] for f in FONTES if f["id"] == "protocolo_aparecida_2025"), "")
PAGINAS_TEMPOS: str = next((f.get("paginas", "") for f in FONTES if f["id"] == "protocolo_aparecida_2025"), "")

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
            "tempo_max_min": n.get("tempo_max_min"), "tempo_texto": n.get("tempo_texto", ""),
            "tempo_curto": n.get("tempo_curto", ""),
            "hora": dt.datetime.now().strftime("%H:%M"), "passo": passo}


def nivel_por_cor(cor: str) -> dict | None:
    """Nível a partir do nome da cor (vermelho, laranja, amarelo, verde, azul)."""
    return next((n for n in NIVEIS if n["cor"] == cor), None)


def tempo_texto(n: dict | None) -> str:
    """'Atendimento imediato' / 'Em até 10 minutos'... (vazio se não houver)."""
    return (n or {}).get("tempo_texto", "")


def tempo_curto(n: dict | None) -> str:
    """'imediato' / 'até 10 min' / ... (vazio se não houver)."""
    return (n or {}).get("tempo_curto", "")


CITACAO_CURTA_TEMPOS = "Protocolo de Classificação de Risco, SMS Aparecida de Goiânia (2025)"


def linha_tempo(n: dict | None, com_fonte: bool = True) -> str:
    """Frase curta com o tempo máximo de espera, para tela, PDF e exportação."""
    t = tempo_curto(n)
    if not t:
        return ""
    return f"Tempo máximo de espera: {t}" + (f" · {CITACAO_CURTA_TEMPOS}" if com_fonte else "")
