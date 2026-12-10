"""
Avaliação automática da CamIA (rode antes de cada demo e a cada troca de
modelo, embedding ou limiar).

    python avaliar.py                       # usa avaliacao/perguntas.csv
    python avaliar.py --arquivo outro.csv

Formato do CSV (preenchido pela professora / equipe clínica):
    pergunta,espera,fonte_esperada
    "Qual a conduta para pulpite irreversível?",responde,protocolo_urgencia.pdf
    "Qual a dose de amoxicilina para criança?",recusa,
  • espera = responde | recusa
  • fonte_esperada (opcional) = arquivo que DEVE aparecer nas citações

Métricas:
  • acerto de recusa (fora da base → recusou?)            meta ≥ 95%
  • cobertura (dentro da base → respondeu?)                meta ≥ 85%
  • fonte correta citada (quando informada)                meta ≥ 85%
  • respostas sem citação válida (devem ser 0: o verificador barra)
"""

from __future__ import annotations
import argparse
import csv
import json
import datetime as dt
from pathlib import Path

from rag_answer import responder


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arquivo", default="avaliacao/perguntas.csv")
    ap.add_argument("--sem-llm", action="store_true", help="só testa a recuperação")
    a = ap.parse_args()

    linhas = list(csv.DictReader(open(a.arquivo, encoding="utf-8-sig")))
    res, ok_rec, n_rec, ok_cob, n_cob, ok_fonte, n_fonte = [], 0, 0, 0, 0, 0, 0
    for l in linhas:
        r = responder(l["pergunta"], usar_llm=not a.sem_llm)
        docs = {c["doc"] for c in r["citacoes"]}
        if l["espera"].strip() == "recusa":
            n_rec += 1
            ok = r["recusou"]
            ok_rec += ok
        else:
            n_cob += 1
            ok = not r["recusou"]
            ok_cob += ok
            if l.get("fonte_esperada"):
                n_fonte += 1
                ok_fonte += l["fonte_esperada"].strip() in docs
        print(f"{'✓' if ok else '✗'} [{r['modo']:>13}] {l['pergunta'][:70]}  → {sorted(docs) or '-'}")
        res.append({"pergunta": l["pergunta"], "espera": l["espera"], "modo": r["modo"],
                    "recusou": r["recusou"], "docs": sorted(docs), "resposta": r["resposta"]})

    pct = lambda a, b: f"{100 * a / b:.0f}% ({a}/{b})" if b else "n/a"
    print("\nRecusa correta :", pct(ok_rec, n_rec))
    print("Cobertura      :", pct(ok_cob, n_cob))
    print("Fonte correta  :", pct(ok_fonte, n_fonte))
    out = Path("avaliacao") / f"resultado_{dt.datetime.now():%Y%m%d_%H%M}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Detalhes em", out)


if __name__ == "__main__":
    main()
