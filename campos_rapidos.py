"""
Perguntas rápidas da triagem (todas opcionais):

  - dor de 0 a 10
  - início (há quanto tempo)
  - tipo da dor (espontânea, provocada, latejante, contínua, noturna, irradiada)
  - usa anticoagulante?            Sim / Não / não perguntado
  - tem imunossupressão?           Sim / Não / não perguntado

Como entram na classificação, sem mudar nada quando estão em branco:
  1. viram uma frase curta somada ao relato ("Dor nota 8 de 10 (intensa).
     Começou há 1 a 3 dias. ..."), que alimenta os casos parecidos, as
     palavras-chave, as hipóteses e o direcionamento, com as mesmas palavras
     que o clínico escreveria;
  2. viram "sinais" com piso de cor (conhecimento/campos_rapidos.json):
     dor intensa não deixa a cor ficar abaixo de Laranja, dor moderada não
     deixa ficar abaixo de Amarelo, sangramento em quem usa anticoagulante
     não deixa ficar abaixo de Laranja. Imunossupressão com inchaço, febre
     ou pus leva à avaliação médica (conhecimento/direcionamento.json).

Os pisos são PROPOSTA até a professora validar. Os 50 casos tabulados não
têm estes campos: com os campos em branco, a sugestão é idêntica à de antes
(teste em tests/test_campos_rapidos.py).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import config

ARQUIVO = config.CONHECIMENTO_DIR / "campos_rapidos.json"
_DADOS: dict | None = None


def dados() -> dict:
    global _DADOS
    if _DADOS is None:
        _DADOS = json.loads(Path(ARQUIVO).read_text(encoding="utf-8"))
    return _DADOS


INICIOS: list[str] = dados()["inicio"]
TIPOS: list[str] = list(dados()["tipo_dor"])
SIM_NAO = ["Sim", "Não"]


@dataclass
class CamposRapidos:
    dor: int | None = None            # 0 a 10; None = não perguntado
    inicio: str = ""                  # um de INICIOS
    tipo_dor: list[str] = field(default_factory=list)   # itens de TIPOS
    anticoagulante: str = ""          # "Sim" | "Não" | ""
    imunossupressao: str = ""         # "Sim" | "Não" | ""

    def vazio(self) -> bool:
        return (self.dor is None and not self.inicio and not self.tipo_dor
                and not self.anticoagulante and not self.imunossupressao)

    def como_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, d: dict | None) -> "CamposRapidos":
        d = d or {}
        dor = d.get("dor")
        try:
            dor = None if dor in (None, "", "—") else max(0, min(10, int(dor)))
        except (TypeError, ValueError):
            dor = None
        return cls(dor=dor, inicio=d.get("inicio") or "",
                   tipo_dor=[t for t in (d.get("tipo_dor") or []) if t in TIPOS],
                   anticoagulante=d.get("anticoagulante") or "",
                   imunossupressao=d.get("imunossupressao") or "")


def selo(nome_professora: str = "") -> str:
    d = dados()
    if str(d.get("validado_por", "")).strip():
        return f"validado por {d['validado_por']}"
    return f"proposta a validar pela {nome_professora.strip() or 'professora responsável'}"


def faixa_dor(nota: int | None) -> str:
    if nota is None:
        return ""
    for f in dados()["dor"]["faixas"]:
        if f["de"] <= nota <= f["ate"]:
            return f["nome"]
    return ""


def frase(c: CamposRapidos | None) -> str:
    """Frase somada ao relato para a classificação (só o que foi respondido;
    os "Não" ficam fora para não pôr palavras de doença no texto)."""
    if c is None or c.vazio():
        return ""
    partes = []
    if c.dor is not None:
        partes.append("Sem dor (nota 0 de 10)." if c.dor == 0
                      else f"Dor nota {c.dor} de 10 ({faixa_dor(c.dor)}).")
    if c.inicio:
        partes.append(f"Começou: {c.inicio[0].lower() + c.inicio[1:]}.")
    if c.tipo_dor:
        tipos = [dados()["tipo_dor"][t] for t in c.tipo_dor]
        partes.append(tipos[0][0].upper() + "; ".join(tipos)[1:] + ".")
    if c.anticoagulante == "Sim":
        partes.append("Usa anticoagulante.")
    if c.imunossupressao == "Sim":
        partes.append("Tem imunossupressão (imunidade baixa).")
    return " ".join(partes)


def linhas(c: CamposRapidos | None) -> list[str]:
    """Para a ficha do caso, o atendimento e o resumo: tudo o que foi respondido, inclusive os Não."""
    if c is None or c.vazio():
        return []
    out = []
    if c.dor is not None:
        out.append(f"Dor: {c.dor} de 10" + (f" ({faixa_dor(c.dor)})" if c.dor else ""))
    if c.inicio:
        out.append(f"Início: {c.inicio}")
    if c.tipo_dor:
        out.append("Tipo da dor: " + ", ".join(t.split(" (")[0] for t in c.tipo_dor))
    if c.anticoagulante:
        out.append(f"Usa anticoagulante: {c.anticoagulante}")
    if c.imunossupressao:
        out.append(f"Imunossupressão: {c.imunossupressao}")
    return out


def sinais(c: CamposRapidos | None, texto: str = "") -> list[dict]:
    """Sinais vindos das respostas, no mesmo formato de triagem.detectar_sinais.
    nivel: piso_laranja | piso_amarelo | info (info não muda a cor; serve ao
    direcionamento e à justificativa)."""
    if c is None or c.vazio():
        return []
    import triagem
    out = []
    if c.dor is not None:
        for p in sorted(dados()["dor"]["pisos"], key=lambda p: -p["de"]):
            if c.dor >= p["de"]:
                out.append({"id": p["id"], "nivel": p["nivel"], "descricao": p["descricao"],
                            "origem": "pergunta rápida"})
                break
    t = triagem.norm(texto)
    for cb in dados().get("combinacoes", []):
        if getattr(c, cb["campo"], "") != "Sim":
            continue
        if any(not triagem._negado(t, m.start()) for rx in cb["padroes"] for m in re.finditer(rx, t)):
            out.append({"id": cb["id"], "nivel": cb["nivel"], "descricao": cb["descricao"],
                        "origem": "pergunta rápida"})
    if c.anticoagulante == "Sim":
        out.append({"id": "anticoagulante", "nivel": "info", "descricao": "Usa anticoagulante",
                    "origem": "pergunta rápida"})
    if c.imunossupressao == "Sim":
        out.append({"id": "imunossupressao", "nivel": "info", "descricao": "Imunossupressão (imunidade baixa)",
                    "origem": "pergunta rápida"})
    return out
