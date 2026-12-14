"""
Curva de aprendizado: o acerto da triagem a cada versão da base de casos.

A versão 1 são os 50 casos tabulados pela professora. Cada retreino (casos
com checkout da professora) cria uma nova versão. Aqui cada versão é medida
SEMPRE do mesmo jeito, para o gráfico ser honesto:

  "deixa um de fora" (sempre disponível)
      cada caso da versão é escondido e a CamIA tenta acertar a cor que a
      professora deu, aprendendo só com os outros casos daquela versão.

  "casos que nenhuma versão viu" (o mais justo, quando houver 5 ou mais)
      todas as versões são testadas no MESMO grupo de casos com cor da
      professora que ainda não entrou em nenhuma versão (conjunto de teste
      fixo, carência, prontos para o próximo treino).

As duas medidas usam a entrada "só o relato" (como na voz) e NÃO usam o
LLM nem embeddings: assim dá para medir todas as versões em segundos e
sempre da mesma forma. Os números com o LLM local (aba Avaliar) costumam
ser mais altos; não se misturam aqui.

Medida feita nos 50 casos em 13/12/2026 (só o relato, sem LLM): aprendendo
com 10 a 45 casos sorteados, o acerto ficou entre 34% e 37%; com os 49
outros casos, 42%. Diferença pequena, dentro da variação de uma base de 50
casos: ainda não dá para afirmar que mais casos melhoram a CamIA. A
curva real só vai subir (ou não) com os retreinos; por isso a tela nunca
mistura o EXEMPLO FICTÍCIO (exemplos/curva_demo.json) com medições reais.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

import base_casos as bc
import config
import triagem

DEMO = config.BASE_DIR / "exemplos" / "curva_demo.json"
ORIGEM = "curva"
ENTRADA = "so_texto"
MIN_NOVOS = 5
MEDIDAS = {"loo": "Deixa um de fora (cada versão nos próprios casos)",
           "novos": "Casos que nenhuma versão viu (o mais justo)"}


def _texto(c: triagem.Caso, entrada: str) -> tuple[str, dict | None]:
    if entrada == "ficha":
        return c.texto(), c.itens
    return triagem.texto_entrada(c.queixa, c.obs, c.idade, c.faixa, c.sexo), None


def _metricas(dif: list[int]) -> dict:
    d = np.array(dif)
    n = len(d)
    if not n:
        return {"n": 0}
    return {"n": n, "acuracia": round(float((d == 0).mean()), 3),
            "ate_1_nivel": round(float((np.abs(d) <= 1).mean()), 3),
            "subtriagem": round(float((d > 0).mean()), 3),      # sugeriu MENOS grave
            "sobretriagem": round(float((d < 0).mean()), 3)}


def _sugerir(t: triagem.Triador, c: triagem.Caso, entrada: str) -> int:
    texto, itens = _texto(c, entrada)
    s = t.sugerir(texto, idade=c.idade, faixa=c.faixa, itens=itens, llm=False)
    return triagem.GRAV[s.cor] - triagem.GRAV[c.cor]


def deixa_um_de_fora(casos: list[triagem.Caso], entrada: str = ENTRADA) -> dict:
    if len(casos) < 3:
        return {"n": 0}
    dif = []
    for i, c in enumerate(casos):
        t = triagem.Triador(casos[:i] + casos[i + 1:], usar_embeddings=False, usar_llm=False)
        dif.append(_sugerir(t, c, entrada))
    return _metricas(dif)


def em_casos(treino: list[triagem.Caso], teste: list[triagem.Caso], entrada: str = ENTRADA) -> dict:
    if len(treino) < 3 or not teste:
        return {"n": 0}
    t = triagem.Triador(treino, usar_embeddings=False, usar_llm=False)
    return _metricas([_sugerir(t, c, entrada) for c in teste])


def casos_nunca_vistos(con) -> list[triagem.Caso]:
    """Casos com cor da professora (checkout ou planilha), não descartados,
    que não entraram em nenhuma versão."""
    usados = {r[0] for r in con.execute("SELECT DISTINCT caso_id FROM versao_casos")}
    return [bc._caso(d) for d in bc.listar(con)
            if d["id"] not in usados and d["status"] in ("teste", "carencia", "elegivel")]


def _ja_medida(con, versao: int, tipo: str, n: int | None = None) -> bool:
    q = "SELECT n FROM avaliacoes WHERE origem=? AND versao=? AND tipo=? AND entrada=? ORDER BY id DESC LIMIT 1"
    r = con.execute(q, (ORIGEM, versao, tipo, ENTRADA)).fetchone()
    return bool(r) and (n is None or r["n"] == n)


def atualizar(con=None, refazer: bool = False) -> int:
    """Mede as versões que ainda não têm a medida da curva. A medida "deixa
    um de fora" de uma versão não muda (a versão não muda); a de "casos que
    nenhuma versão viu" é refeita quando esse grupo cresce. Devolve quantas
    medições novas foram gravadas."""
    con = con or bc.conectar()
    feitas = 0
    novos = casos_nunca_vistos(con)
    for v in bc.versoes(con):
        n = v["versao"]
        casos = bc.casos_do_modelo(con, n)
        if refazer or not _ja_medida(con, n, "loo"):
            m = deixa_um_de_fora(casos)
            if m["n"]:
                bc.registrar_avaliacao(con, m, tipo="loo", versao=n, entrada=ENTRADA, origem=ORIGEM,
                                       nota="curva de aprendizado: deixa um de fora, sem LLM")
                feitas += 1
        if len(novos) >= MIN_NOVOS and (refazer or not _ja_medida(con, n, "novos", len(novos))):
            m = em_casos(casos, novos)
            if m["n"]:
                bc.registrar_avaliacao(con, m, tipo="novos", versao=n, entrada=ENTRADA, origem=ORIGEM,
                                       nota="curva de aprendizado: casos que nenhuma versão viu, sem LLM")
                feitas += 1
    return feitas


def pontos(con=None, medida: str = "loo") -> list[dict]:
    """Um ponto por versão (a medição mais recente daquela medida)."""
    con = con or bc.conectar()
    ult = {}
    for r in con.execute("SELECT * FROM avaliacoes WHERE origem=? AND tipo=? AND entrada=? ORDER BY id",
                         (ORIGEM, medida, ENTRADA)):
        ult[r["versao"]] = dict(r)
    out = []
    for v in bc.versoes(con):
        m = ult.get(v["versao"])
        if m:
            out.append({"versao": v["versao"], "n_casos": v["n_casos"], "criada_em": v["criada_em"],
                        "descricao": v["descricao"] or "", "ativa": bool(v["ativa"]), "n_teste": m["n"],
                        **{k: m[k] for k in ("acuracia", "ate_1_nivel", "subtriagem", "sobretriagem")}})
    return out


def medidas_disponiveis(con=None) -> list[str]:
    con = con or bc.conectar()
    tem_novos = con.execute("SELECT 1 FROM avaliacoes WHERE origem=? AND tipo='novos' LIMIT 1",
                            (ORIGEM,)).fetchone()
    return (["novos"] if tem_novos else []) + ["loo"]


def exemplo() -> dict:
    """Curva FICTÍCIA para apresentar a ideia quando só existe a versão 1."""
    return json.loads(Path(DEMO).read_text(encoding="utf-8"))


def resumo_texto(ps: list[dict]) -> str:
    """Uma frase com o que a curva mostra (para a tela e para o Dentinho)."""
    if not ps:
        return "Ainda não há versões medidas."
    a, b = ps[0], ps[-1]
    if len(ps) == 1:
        return (f"Só a versão {a['versao']} ({a['n_casos']} casos) até agora: acerto {a['acuracia']:.0%}, "
                f"subtriagem {a['subtriagem']:.0%}. A curva ganha um ponto a cada retreino "
                "(Administração › 3 · Treinar).")
    da = (b["acuracia"] - a["acuracia"]) * 100
    ds = (b["subtriagem"] - a["subtriagem"]) * 100
    return (f"Da versão {a['versao']} ({a['n_casos']} casos) à versão {b['versao']} ({b['n_casos']} casos), "
            f"o acerto foi de {a['acuracia']:.0%} para {b['acuracia']:.0%} ({da:+.0f} pontos) e a subtriagem "
            f"de {a['subtriagem']:.0%} para {b['subtriagem']:.0%} ({ds:+.0f} pontos).")
