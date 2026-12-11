"""
Painel do gestor: quantos pacientes por cor e por destino, e se a espera
real ficou dentro do tempo máximo de cada cor.

Fonte dos dados: a tabela `atendimentos` (atendimento.py). Cada atendimento
tem a cor da triagem, o direcionamento, a hora de chegada e a hora do início.
Espera real = início - chegada. Tempo previsto = tempo máximo da cor
(conhecimento/classificacao_urgencia.json: Vermelho imediato, Laranja 10,
Amarelo 60, Verde 120, Azul 240 min).

Para a apresentação existe um conjunto FICTÍCIO (exemplo_ficticio), gerado
na hora, que nunca é gravado no banco.
"""

from __future__ import annotations

import datetime as dt
import random
import statistics

import classificacao
import direcionamento
from triagem import CORES, ROTULO

DESTINOS = ["Urgência odontológica", "Avaliação médica", "Agendamento eletivo"]


def previsto_min(cor: str | None) -> int | None:
    n = classificacao.nivel_por_cor(cor or "")
    return None if n is None else n.get("tempo_max_min")


def _destino_padrao(cor: str) -> str:
    d = direcionamento.dados()
    return d["destinos"][d["por_cor"].get(cor, {}).get("destino", "urgencia_odontologica")]["rotulo"]


def registros(atendimentos: list) -> list[dict]:
    """Atendimento -> linha do painel."""
    out = []
    for a in atendimentos:
        cor = a.cor_triagem if a.cor_triagem in CORES else None
        esp = a.espera_min()
        prev = previsto_min(cor)
        out.append({"codigo": a.codigo, "cor": cor, "destino": a.destino_triagem or (_destino_padrao(cor) if cor else ""),
                    "chegada": a.data_chegada() or a.data_inicio(), "espera": esp, "previsto": prev,
                    "no_prazo": None if esp is None or prev is None else esp <= prev,
                    "retorno": a.retorno, "complicacao": a.complicacao, "situacao": a.situacao})
    return out


def exemplo_ficticio(n: int = 84, dias: int = 7, semente: int = 2026, hoje: dt.date | None = None) -> list[dict]:
    """Dados FICTÍCIOS para a apresentação (nada é gravado)."""
    rnd = random.Random(semente)
    hoje = hoje or dt.date.today()
    pesos = {"vermelho": 2, "laranja": 16, "amarelo": 30, "verde": 36, "azul": 16}
    # espera típica (minutos): mediana e espalhamento, com alguns casos estourando o prazo
    tipica = {"vermelho": (0, 0.6), "laranja": (8, 0.5), "amarelo": (40, 0.45), "verde": (85, 0.4),
              "azul": (150, 0.4)}
    out = []
    for i in range(n):
        cor = rnd.choices(list(pesos), weights=list(pesos.values()))[0]
        dia = hoje - dt.timedelta(days=rnd.randrange(dias))
        chegada = dt.datetime.combine(dia, dt.time(8)) + dt.timedelta(minutes=rnd.randrange(0, 9 * 60))
        med, sd = tipica[cor]
        esp = max(0, round(rnd.lognormvariate(0, sd) * med))
        destino = _destino_padrao(cor)
        if cor in ("vermelho", "laranja") and rnd.random() < 0.3:
            destino = "Avaliação médica"
        prev = previsto_min(cor)
        out.append({"codigo": f"FIC-{i + 1:03d}", "cor": cor, "destino": destino, "chegada": chegada,
                    "espera": esp, "previsto": prev, "no_prazo": esp <= prev,
                    "retorno": rnd.random() < 0.35, "complicacao": rnd.random() < 0.05, "situacao": "finalizado"})
    return sorted(out, key=lambda r: r["chegada"])


def filtrar_periodo(regs: list[dict], dias: int | None, hoje: dt.date | None = None) -> list[dict]:
    if not dias:
        return regs
    inicio = (hoje or dt.date.today()) - dt.timedelta(days=dias - 1)
    return [r for r in regs if r["chegada"].date() >= inicio]


def _p90(v: list[int]) -> float:
    v = sorted(v)
    return v[min(len(v) - 1, int(round(0.9 * (len(v) - 1))))]


def resumo(regs: list[dict]) -> dict:
    """Totais, por cor e por destino."""
    com_espera = [r for r in regs if r["espera"] is not None and r["previsto"] is not None]
    por_cor = []
    for c in CORES:
        rs = [r for r in regs if r["cor"] == c]
        es = [r["espera"] for r in rs if r["espera"] is not None]
        por_cor.append({"cor": c, "rotulo": ROTULO[c], "n": len(rs), "previsto": previsto_min(c),
                        "com_espera": len(es),
                        "mediana": statistics.median(es) if es else None,
                        "p90": _p90(es) if es else None,
                        "no_prazo": (sum(1 for r in rs if r["no_prazo"]) / len(es)) if es else None,
                        "fora_prazo": sum(1 for r in rs if r["no_prazo"] is False)})
    por_destino = [{"destino": d, "n": sum(1 for r in regs if r["destino"] == d)} for d in DESTINOS]
    outros = sum(1 for r in regs if r["destino"] not in DESTINOS)
    if outros:
        por_destino.append({"destino": "Sem destino", "n": outros})
    por_dia: dict = {}
    for r in regs:
        por_dia[r["chegada"].date()] = por_dia.get(r["chegada"].date(), 0) + 1
    graves_fora = sum(1 for r in regs if r["cor"] in ("vermelho", "laranja") and r["no_prazo"] is False)
    return {"total": len(regs), "com_espera": len(com_espera),
            "no_prazo": (sum(1 for r in com_espera if r["no_prazo"]) / len(com_espera)) if com_espera else None,
            "mediana_espera": statistics.median([r["espera"] for r in com_espera]) if com_espera else None,
            "graves_fora": graves_fora, "retornos": sum(1 for r in regs if r["retorno"]),
            "por_cor": por_cor, "por_destino": por_destino,
            "por_dia": sorted(por_dia.items())}
