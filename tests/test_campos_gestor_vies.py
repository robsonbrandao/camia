"""Perguntas rápidas, relatório de viés e painel do gestor (só dados fictícios)."""

import datetime as dt
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import atendimento as at  # noqa: E402
import base_casos as bc  # noqa: E402
import campos_rapidos as cr  # noqa: E402
import direcionamento  # noqa: E402
import painel_gestor as pg  # noqa: E402
import triagem  # noqa: E402
import vies  # noqa: E402


@pytest.fixture(scope="module")
def triador():
    casos = triagem.ler_planilha(triagem.EXEMPLO, "exemplo")
    return triagem.Triador(casos, usar_embeddings=False, usar_llm=False), casos


# ------------------------------------------------------------ perguntas rápidas
def test_campos_em_branco_nao_mudam_nada(triador):
    t, casos = triador
    for c in casos:
        a = t.sugerir(c.texto(), idade=c.idade, faixa=c.faixa, itens=c.itens)
        b = t.sugerir(c.texto(), idade=c.idade, faixa=c.faixa, itens=c.itens, campos=cr.CamposRapidos())
        assert a.como_dict() == b.como_dict()


def test_dor_intensa_sobe_para_laranja(triador):
    t, _ = triador
    texto = "Dente do fundo quebrou ontem, receio de mastigar."
    s = t.sugerir(texto, campos=cr.CamposRapidos(dor=9))
    assert triagem.GRAV[s.cor] <= triagem.GRAV["laranja"]
    assert any(x["id"] == "dor_intensa" for x in s.sinais)
    assert "Perguntas rápidas" in s.justificativa


def test_dor_moderada_sobe_para_amarelo(triador):
    t, _ = triador
    s = t.sugerir("Mancha branca na língua há um ano, sem pressa.", campos=cr.CamposRapidos(dor=6))
    assert triagem.GRAV[s.cor] <= triagem.GRAV["amarelo"]


def test_frase_e_linhas():
    c = cr.CamposRapidos(dor=8, inicio="1 a 3 dias", tipo_dor=["Latejante", "Acorda à noite"],
                         anticoagulante="Sim", imunossupressao="Não")
    f = cr.frase(c)
    assert "Dor nota 8 de 10 (intensa)" in f and "anticoagulante" in f and "imunossupress" not in f
    assert "Imunossupressão: Não" in cr.linhas(c)
    assert cr.frase(cr.CamposRapidos()) == "" and cr.linhas(None) == []
    assert cr.CamposRapidos.de_dict({"dor": "—", "tipo_dor": ["inventado"]}).vazio()


def test_anticoagulante_com_sangramento_e_atencao(triador):
    t, _ = triador
    c = cr.CamposRapidos(anticoagulante="Sim")
    s = t.sugerir("Gengiva sangrando desde ontem perto do dente.", campos=c)
    assert any(x["id"] == "anticoagulante_sangramento" for x in s.sinais)
    assert triagem.GRAV[s.cor] <= triagem.GRAV["laranja"]
    d = direcionamento.para(s.cor, s.sinais, "Gengiva sangrando.\n" + cr.frase(c))
    assert any("anticoagulante" in a.lower() for a in d["atencao"])


def test_imunossupressao_com_inchaco_vai_para_avaliacao_medica(triador):
    t, _ = triador
    s = t.sugerir("Rosto inchado do lado do dente.", campos=cr.CamposRapidos(imunossupressao="Sim"))
    assert direcionamento.para(s.cor, s.sinais)["destino"] == "avaliacao_medica"
    s2 = t.sugerir("Rosto inchado do lado do dente.")
    assert direcionamento.para(s2.cor, s2.sinais)["destino"] != "avaliacao_medica"


# ------------------------------------------------------------ viés
def test_relatorio_vies(triador):
    _, casos = triador
    y = [triagem.GRAV[c.cor] for c in casos]
    pred = [min(4, v + (i % 2)) for i, v in enumerate(y)]    # metade sub-triada em 1 nível
    rel = vies.relatorio(casos, y, pred)
    assert rel["geral"]["n"] == len(casos)
    dims = {r["dimensao"] for r in rel["linhas"]}
    assert dims == {"Faixa etária", "Sexo", "Comorbidade"}
    for dim in dims:
        assert sum(r["n"] for r in rel["linhas"] if r["dimensao"] == dim) == len(casos)
    assert all(r["amostra_pequena"] == (r["n"] < vies.AMOSTRA_MINIMA) for r in rel["linhas"])
    assert any("Amostra pequena" in a for a in rel["alertas"])
    assert "Faixa etária" in vies.texto(rel)


def test_wilson():
    lo, hi = vies.wilson(5, 10)
    assert 0.2 < lo < 0.5 < hi < 0.8
    assert vies.wilson(0, 0) == (0.0, 0.0)


# ------------------------------------------------------------ painel do gestor
@pytest.fixture
def con(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    return bc.conectar()


def test_espera_e_painel(con):
    a = at.abrir(at.Atendimento(cor_triagem="laranja", chegada="2026-12-11T09:00", inicio="2026-12-11T09:25",
                                destino_triagem="Urgência odontológica"), con)
    at.abrir(at.Atendimento(cor_triagem="verde", chegada="2026-12-11T09:00", inicio="2026-12-11T10:00"), con)
    at.abrir(at.Atendimento(cor_triagem="azul", inicio="2026-12-11T10:00", demo=True), con)
    assert at.carregar(a.codigo, con).espera_min() == 25
    regs = pg.registros(at.todos(con))
    assert len(regs) == 2                               # demonstração fica de fora
    r = pg.resumo(regs)
    lar = next(c for c in r["por_cor"] if c["cor"] == "laranja")
    assert lar["mediana"] == 25 and lar["previsto"] == 10 and lar["fora_prazo"] == 1
    assert r["graves_fora"] == 1 and r["no_prazo"] == 0.5
    assert {d["destino"]: d["n"] for d in r["por_destino"]}["Agendamento eletivo"] == 1   # verde, destino padrão
    assert len(pg.registros(at.todos(con, incluir_demo=True))) == 3


def test_exemplo_ficticio_estavel():
    hoje = dt.date(2026, 12, 20)
    a = pg.exemplo_ficticio(hoje=hoje)
    assert a == pg.exemplo_ficticio(hoje=hoje)
    assert all(r["codigo"].startswith("FIC-") for r in a)
    r = pg.resumo(pg.filtrar_periodo(a, 7, hoje=hoje))
    assert r["total"] == len(a) and 0 < r["no_prazo"] < 1
