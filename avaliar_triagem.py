"""
Avalia a sugestão de urgência com validação cruzada "deixa um de fora"
(leave-one-out): para cada caso, a CamIA é montada com os OUTROS casos e
tenta acertar a cor dada pela professora ao caso que ficou de fora.

    python avaliar_triagem.py              # sem LLM (rápido)
    python avaliar_triagem.py --llm        # inclui o LLM local (Ollama ligado)
    python avaliar_triagem.py --entrada so_texto   # itens Sim/Não extraídos do texto

Entradas simuladas:
  ficha     → relato + itens Sim/Não da planilha (como se o clínico tivesse a ficha)
  so_texto  → só o relato; os itens são extraídos do texto (como na voz/digitação)

Métricas: acurácia, acerto até 1 nível de distância, F1 macro, SUBTRIAGEM
(cor menos grave que a da professora: o erro perigoso) e SOBRETRIAGEM, e a
matriz de confusão. Resultado detalhado em avaliacao/resultado_triagem.json
(fora do git, porque cita os casos).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

import triagem
from triagem import CORES, GRAV, ROTULO

SAIDA = Path(__file__).parent / "avaliacao" / "resultado_triagem.json"


def metricas(y, p) -> dict:
    y, p = np.array(y), np.array(p)
    presentes = sorted(set(y))
    f1s = []
    for c in presentes:
        tp = ((p == c) & (y == c)).sum()
        prec = tp / max((p == c).sum(), 1)
        rec = tp / max((y == c).sum(), 1)
        f1s.append(0 if tp == 0 else 2 * prec * rec / (prec + rec))
    return {"n": int(len(y)), "acuracia": float((y == p).mean()),
            "ate_1_nivel": float((np.abs(y - p) <= 1).mean()),
            "f1_macro": float(np.mean(f1s)),
            "subtriagem": float((p > y).mean()),     # previu MENOS grave
            "sobretriagem": float((p < y).mean())}


def matriz(y, p) -> list[list[int]]:
    m = np.zeros((len(CORES), len(CORES)), dtype=int)
    for a, b in zip(y, p):
        m[a, b] += 1
    return m.tolist()


def imprimir_matriz(m):
    usados = [i for i in range(len(CORES)) if sum(m[i]) or sum(r[i] for r in m)]
    print("  real \\ sugerida " + "".join(f"{ROTULO[CORES[j]]:>9}" for j in usados))
    for i in usados:
        print(f"  {ROTULO[CORES[i]]:<16}" + "".join(f"{m[i][j]:>9}" for j in usados))


def avaliar(casos, entrada="ficha", llm=False, embeddings=False, **kw):
    y, preds = [], {"sempre_mais_comum": [], "knn": [], "classificador": [], "combinado": [], "final": []}
    detalhes = []
    maj = Counter(c.cor for c in casos)
    for i, c in enumerate(casos):
        treino = casos[:i] + casos[i + 1:]
        t = triagem.Triador(treino, usar_embeddings=embeddings, usar_llm=llm, **kw)
        texto = c.texto() if entrada == "ficha" else triagem.texto_entrada(c.queixa, c.obs, c.idade, c.faixa, c.sexo)
        itens = c.itens if entrada == "ficha" else None
        s = t.sugerir(texto, idade=c.idade, faixa=c.faixa, itens=itens)
        sims = t.similaridades(texto)
        p_knn, _ = t.knn(sims)
        xs = triagem._feat_estrut(itens if itens is not None else triagem.extrair_itens(texto),
                                  c.idade, c.faixa, triagem.detectar_sinais(texto))
        p_log = t.log.proba(np.hstack([xs, t.Mq([texto])[0]])[None, :])[0]
        y.append(GRAV[c.cor])
        preds["sempre_mais_comum"].append(GRAV[maj.most_common(1)[0][0]])
        preds["knn"].append(int(np.argmax(p_knn)))
        preds["classificador"].append(int(np.argmax(p_log)))
        preds["combinado"].append(GRAV[s.cor_modelo])
        preds["final"].append(GRAV[s.cor])
        detalhes.append({"caso": c.id, "real": c.cor, "sugerida": s.cor, "modelo": s.cor_modelo,
                         "escalado_de": s.escalado_de, "probs": s.probs, "confianca": s.confianca,
                         "sinais": [x["id"] for x in s.sinais],
                         "vizinhos": [(v["id"], v["cor"], v["sim"]) for v in s.similares]})
    return y, preds, detalhes


def por_confianca(detalhes: list[dict]) -> dict:
    """Acerto por grau de confiança: a confiança baixa deve juntar os erros grandes."""
    out = {}
    for nivel in ("alta", "média", "baixa"):
        d = [x for x in detalhes if x.get("confianca") == nivel]
        if not d:
            continue
        dif = [GRAV[x["sugerida"]] - GRAV[x["real"]] for x in d]
        out[nivel] = {"n": len(d), "acuracia": sum(v == 0 for v in dif) / len(d),
                      "erro_2_niveis": sum(abs(v) >= 2 for v in dif) / len(d),
                      "subtriagem": sum(v > 0 for v in dif) / len(d)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="usa o LLM local (Ollama)")
    ap.add_argument("--embeddings", action="store_true", help="usa bge-m3 no Ollama")
    ap.add_argument("--entrada", choices=["ficha", "so_texto"], default="ficha")
    ap.add_argument("--k", type=int, default=7)
    ap.add_argument("--margem", type=float, default=0.10)
    ap.add_argument("--nao-gravar", action="store_true",
                    help="não grava o resultado no painel de desempenho (Administração)")
    a = ap.parse_args()

    casos, exemplo = triagem.carregar_casos(incluir_confirmacoes=False)
    print(f"{len(casos)} casos {'(EXEMPLO FICTÍCIO)' if exemplo else ''} · "
          + ", ".join(f"{ROTULO[c]} {n}" for c, n in sorted(Counter(x.cor for x in casos).items(),
                                                           key=lambda x: GRAV[x[0]])))
    print(f"entrada={a.entrada} llm={a.llm} embeddings={a.embeddings} k={a.k} margem={a.margem}\n")
    y, preds, det = avaliar(casos, a.entrada, a.llm, a.embeddings, k=a.k, margem=a.margem)
    res = {"config": vars(a), "n_casos": len(casos), "metodos": {}}
    print(f"{'método':<19}{'acurácia':>10}{'±1 nível':>10}{'F1 macro':>10}{'subtriagem':>12}{'sobretriagem':>14}")
    for nome, p in preds.items():
        m = metricas(y, p)
        res["metodos"][nome] = {**m, "matriz": matriz(y, p)}
        print(f"{nome:<19}{m['acuracia']:>10.0%}{m['ate_1_nivel']:>10.0%}{m['f1_macro']:>10.2f}"
              f"{m['subtriagem']:>12.0%}{m['sobretriagem']:>14.0%}")
    print("\nMatriz de confusão da sugestão final (linhas = professora):")
    imprimir_matriz(res["metodos"]["final"]["matriz"])
    conf = por_confianca(det)
    res["por_confianca"] = conf
    print("\nPor grau de confiança (a baixa deve juntar os erros grandes):")
    print(f"{'confiança':<12}{'casos':>7}{'acurácia':>10}{'erro de 2+ níveis':>19}{'subtriagem':>12}")
    for nivel, m in conf.items():
        print(f"{nivel:<12}{m['n']:>7}{m['acuracia']:>10.0%}{m['erro_2_niveis']:>19.0%}{m['subtriagem']:>12.0%}")
    import vies
    rel = vies.relatorio(casos, y, preds["final"])
    res["vies"] = rel
    print("\nRelatório de viés (sugestão final, por grupo):")
    print(vies.texto(rel))
    res["detalhes"] = det
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nDetalhes por caso: {SAIDA} (não versionado)")
    if not exemplo and not a.nao_gravar:
        gravar_no_painel(res["metodos"], a.entrada, a.llm, a.embeddings, origem="terminal")
        print("Resultado gravado no painel de desempenho (Administração > Painel).")


def gravar_no_painel(metodos: dict, entrada: str, llm: bool, embeddings: bool, origem: str = "tela"):
    """Guarda a sugestão final (e o acerto de 'chutar a cor mais comum') no histórico."""
    import base_casos
    con = base_casos.conectar()
    base_casos.registrar_avaliacao(con, metodos["final"], tipo="loo", entrada=entrada, llm=llm,
                                   embeddings=embeddings,
                                   base_mais_comum=metodos["sempre_mais_comum"]["acuracia"], origem=origem)


if __name__ == "__main__":
    main()
