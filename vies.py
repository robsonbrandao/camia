"""
Relatório de viés: a CamIA erra mais para algum grupo de pacientes?

Usa o resultado da avaliação "deixa um de fora" (avaliar_triagem.avaliar) e
separa o acerto por grupo:
  - faixa etária (Criança, Adolescente, Adulto, Idoso)
  - sexo (Feminino, Masculino)
  - com ou sem comorbidade (alguma doença marcada na anamnese)

Para cada grupo: quantos casos, acerto (com intervalo de confiança de 95%,
método de Wilson), acerto até 1 nível, SUBTRIAGEM (cor menos grave que a da
professora, o erro perigoso) e sobretriagem. Grupo com menos de 10 casos
recebe o aviso de amostra pequena: com 50 casos no total, diferenças entre
grupos podem ser só acaso. O relatório serve para mostrar onde olhar, não
para provar que há (ou não há) viés.
"""

from __future__ import annotations

import math

from triagem import CORES, GRAV, ROTULO, faixa_de_idade

AMOSTRA_MINIMA = 10

# Itens da anamnese que contam como comorbidade (doença, não hábito nem remédio para dor)
COMORBIDADES = [
    "Hipertensão", "Cardiopatia", "Doença respiratória", "Distúrbio renal", "Diabetes",
    "Desordem da tireoide", "Epilepsia ou convulsão", "Doença gástrica", "Distúrbio psicológico",
    "Hemorragia", "Hepatite ou distúrbio hepático", "Tuberculose", "DST", "Em tratamento médico",
]

DIMENSOES = [("faixa", "Faixa etária", ["Criança", "Adolescente", "Adulto", "Idoso"]),
             ("sexo", "Sexo", ["Feminino", "Masculino"]),
             ("comorbidade", "Comorbidade", ["Com comorbidade", "Sem comorbidade"])]


def wilson(acertos: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = acertos / n
    den = 1 + z * z / n
    centro = (p + z * z / (2 * n)) / den
    meia = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, centro - meia), min(1.0, centro + meia))


def grupos_do_caso(c) -> dict:
    faixa = c.faixa or faixa_de_idade(c.idade) or "Sem idade"
    sexo = {"F": "Feminino", "M": "Masculino"}.get(c.sexo, "Sem sexo")
    com = any(c.itens.get(k) for k in COMORBIDADES)
    return {"faixa": faixa, "sexo": sexo, "comorbidade": "Com comorbidade" if com else "Sem comorbidade"}


def _metricas(pares: list[tuple[int, int]]) -> dict:
    n = len(pares)
    if not n:
        return {"n": 0}
    ac = sum(1 for y, p in pares if y == p)
    lo, hi = wilson(ac, n)
    return {"n": n, "acertos": ac, "acuracia": ac / n, "ic_baixo": lo, "ic_alto": hi,
            "ate_1_nivel": sum(1 for y, p in pares if abs(y - p) <= 1) / n,
            "subtriagem": sum(1 for y, p in pares if p > y) / n,
            "sobretriagem": sum(1 for y, p in pares if p < y) / n,
            "cores": {ROTULO[c]: sum(1 for y, _ in pares if y == GRAV[c]) for c in CORES}}


def relatorio(casos: list, y: list[int], pred: list[int]) -> dict:
    """`casos` na mesma ordem de `y` e `pred` (saída de avaliar_triagem.avaliar,
    pred = preds["final"]). Devolve {'geral', 'linhas', 'alertas'}."""
    assert len(casos) == len(y) == len(pred)
    geral = _metricas(list(zip(y, pred)))
    gs = [grupos_do_caso(c) for c in casos]
    linhas, alertas = [], []
    for chave, nome, ordem in DIMENSOES:
        valores = ordem + sorted({g[chave] for g in gs} - set(ordem))
        for v in valores:
            pares = [(a, b) for a, b, g in zip(y, pred, gs) if g[chave] == v]
            if not pares:
                continue
            m = _metricas(pares)
            pequena = m["n"] < AMOSTRA_MINIMA
            linhas.append({"dimensao": nome, "grupo": v, **m, "amostra_pequena": pequena})
            if not pequena and m["subtriagem"] - geral["subtriagem"] >= 0.10:
                alertas.append(f"{nome} · {v}: subtriagem {m['subtriagem']:.0%} contra {geral['subtriagem']:.0%} "
                               f"no geral ({m['n']} casos). Vale olhar esses casos com a professora.")
    pequenos = [f"{r['grupo']} ({r['n']})" for r in linhas if r["amostra_pequena"]]
    if pequenos:
        alertas.append("Amostra pequena (menos de %d casos): %s. Nesses grupos, qualquer diferença pode ser "
                       "acaso." % (AMOSTRA_MINIMA, ", ".join(pequenos)))
    return {"geral": geral, "linhas": linhas, "alertas": alertas}


def texto(rel: dict) -> str:
    """Versão em texto (terminal e arquivo)."""
    g = rel["geral"]
    out = [f"Geral: {g['n']} casos · acerto {g['acuracia']:.0%} (IC95% {g['ic_baixo']:.0%} a {g['ic_alto']:.0%}) · "
           f"subtriagem {g['subtriagem']:.0%} · sobretriagem {g['sobretriagem']:.0%}", ""]
    out.append(f"{'grupo':<22}{'casos':>6}{'acerto':>8}{'IC 95%':>14}{'±1 nível':>10}{'subtri.':>9}{'sobretri.':>11}")
    dim = None
    for r in rel["linhas"]:
        if r["dimensao"] != dim:
            dim = r["dimensao"]
            out.append(f"-- {dim}")
        ic = f"{r['ic_baixo']:.0%}-{r['ic_alto']:.0%}"
        out.append(f"{r['grupo']:<22}{r['n']:>6}{r['acuracia']:>8.0%}{ic:>14}"
                   f"{r['ate_1_nivel']:>10.0%}{r['subtriagem']:>9.0%}{r['sobretriagem']:>11.0%}"
                   + ("  (amostra pequena)" if r["amostra_pequena"] else ""))
    if rel["alertas"]:
        out += ["", *rel["alertas"]]
    return "\n".join(out)
