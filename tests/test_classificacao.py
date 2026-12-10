"""Tempos máximos por cor (Protocolo de Classificação de Risco, SMS Aparecida de Goiânia, 2025)."""
import classificacao
import encaminhamento


def test_tempos_do_protocolo():
    esperado = {"vermelho": 0, "laranja": 10, "amarelo": 60, "verde": 120, "azul": 240}
    assert {n["cor"]: n["tempo_max_min"] for n in classificacao.NIVEIS} == esperado


def test_fonte_citada():
    assert "Aparecida de Goiânia" in classificacao.FONTE
    assert "2025" in classificacao.FONTE_TEMPOS


def test_encaminhamento_traz_tempo():
    p = encaminhamento.para_cor("laranja")
    assert p["tempo_max_min"] == 10
    assert "até 10 min" in p["tempo_linha"]


def test_registro_traz_tempo():
    r = classificacao.registro("emergencia")
    assert r["tempo_max_min"] == 0 and r["tempo_curto"] == "imediato"
