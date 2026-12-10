"""
Indexa os PDFs internos e os CSVs de casos.

    python ingest.py                 # usa ./documentos e ./casos
    python ingest.py --docs X --casos Y

Incremental: arquivos que não mudaram (mesmo hash) não são reprocessados.
Trocar o modelo de embedding (CAMIA_EMBED_MODEL) força reindexação completa.
"""

from __future__ import annotations
import argparse
import time

from rag_index import Indice


def main():
    ap = argparse.ArgumentParser(description="Indexa a base da CamIA")
    ap.add_argument("--docs", help="pasta dos PDFs internos")
    ap.add_argument("--casos", help="pasta dos CSVs de casos anonimizados")
    a = ap.parse_args()
    t0 = time.time()
    r = Indice().construir(a.docs, a.casos)
    print(f"\nOK em {time.time() - t0:.1f}s — {r['n_trechos']} trechos de "
          f"{r['n_arquivos']} arquivos (embedder {r['embedder']}, "
          f"{r['reaproveitados']} arquivo(s) reaproveitado(s)).")
    for av in r["avisos"]:
        print("  aviso:", av)


if __name__ == "__main__":
    main()
