"""Curva de aprendizado (uma medida por versão, sempre do mesmo jeito) e
confiança baixa chamando a professora no box. Só dados fictícios."""

import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import base_casos as bc  # noqa: E402
import consolidacao as cons  # noqa: E402
import curva_aprendizado as ca  # noqa: E402
import fila  # noqa: E402
import pastas  # noqa: E402
import triagem  # noqa: E402

from test_consolidacao import _atender, _sug  # noqa: E402


@pytest.fixture
def con(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    shutil.copy(RAIZ / "exemplos" / "casos_triagem_exemplo.csv", dados / "casos.csv")
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    monkeypatch.setattr(pastas, "ARQUIVO", tmp_path / "camia_pastas.json")
    c = cons.conectar(bc.conectar())
    bc.definir_ajuste(c, "carencia_dias", 0)
    bc.definir_ajuste(c, "fracao_teste", 0)
    return c


def test_versao_1_tem_ponto_e_medida_nao_se_repete(con):
    assert ca.atualizar(con) == 1
    ps = ca.pontos(con, "loo")
    assert [p["versao"] for p in ps] == [1]
    assert 0 <= ps[0]["acuracia"] <= 1 and ps[0]["n_teste"] == ps[0]["n_casos"]
    assert ca.atualizar(con) == 0            # a versão não muda: não mede de novo
    assert ca.medidas_disponiveis(con) == ["loo"]
    assert "versão 1" in ca.resumo_texto(ps)


def test_retreino_ganha_ponto_e_casos_novos_testam_todas_as_versoes(con):
    ca.atualizar(con)
    for i in range(2):
        cons.aprovar([_atender(con).id], con)
    assert bc.retreinar(con)["criada"] == 2
    # 5 casos com checkout que nenhuma versão viu (ainda não treinados)
    for _ in range(5):
        cons.aprovar([_atender(con).id], con)
    assert len(ca.casos_nunca_vistos(con)) == 5
    ca.atualizar(con)
    assert [p["versao"] for p in ca.pontos(con, "loo")] == [1, 2]
    novos = ca.pontos(con, "novos")
    assert [p["versao"] for p in novos] == [1, 2] and all(p["n_teste"] == 5 for p in novos)
    assert ca.medidas_disponiveis(con) == ["novos", "loo"]
    assert "versão 1" in ca.resumo_texto(novos) and "versão 2" in ca.resumo_texto(novos)


def test_exemplo_ficticio_e_marcado():
    ex = ca.exemplo()
    assert "FICTÍCIO" in ex["_aviso"]
    assert ex["pontos"][0]["versao"] == 1 and len(ex["pontos"]) >= 3


def test_pedido_de_ajuda_sugerido_pela_ia_e_contado(con):
    a = fila.adicionar(_sug(), relato="dor", origem="recepcao", con=con)
    b = fila.adicionar(_sug(), relato="dor de novo", origem="recepcao", con=con)
    fila.chamar(a.id, 2, con)
    fila.chamar(b.id, 3, con)
    fila.pedir_ajuda(a.id, 2, con, sugerido_pela_ia=True)
    fila.pedir_ajuda(b.id, 3, con)
    assert fila.pedidos_de_ajuda(con) == {"total": 2, "pela_ia": 1}
    fila.ajuda_atendida(a.id, con)
    assert fila.ja_pediu_ajuda(a.id, con)     # o aviso não volta depois que a professora veio
    c = fila.adicionar(_sug(), relato="outra dor", origem="recepcao", con=con)
    assert not fila.ja_pediu_ajuda(c.id, con)


def test_box_reconhece_confianca_baixa():
    import confianca
    s = _sug("amarelo")
    s.probs = {c: 0.2 for c in triagem.CORES}
    s.palavras_relato = 3
    det = confianca.avaliar(s)
    assert det["nivel"] == "baixa" and any(m["peso"] == "forte" for m in det["motivos"])
