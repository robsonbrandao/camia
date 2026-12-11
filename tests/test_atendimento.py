"""Testes do registro de atendimento e da exportação e-SUS/RNDS (só dados fictícios)."""

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import atendimento as at  # noqa: E402
import base_casos as bc  # noqa: E402
import exportar_sus as ex  # noqa: E402
import triagem  # noqa: E402


@pytest.fixture
def con(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    return bc.conectar()


def _exemplo(**kw) -> at.Atendimento:
    d = dict(caso_codigo="T-0001", cor_triagem="amarelo", inicio="2026-12-11T09:10", fim="2026-12-11T09:55",
             sexo="F", idade=34, problemas=["CID10:K040", "CIAP2:D19"], vigilancia=[3],
             procedimentos={"0307020010": 1}, dentes="36",
             informacoes_clinicas="Paciente Maria Souza, tel 11 98765-4321. Dor espontânea no 36.",
             retorno=True, retorno_dias=7, retorno_motivo="concluir endodontia",
             complicacao=True, complicacao_tipos=["Hemorragia / sangramento"],
             complicacao_descricao="sangramento leve", complicacao_conduta="compressão")
    d.update(kw)
    return at.Atendimento(**d)


def test_abrir_salvar_finalizar_e_listar(con):
    a = at.abrir(_exemplo(), con)
    assert a.codigo == "AT-0001"
    a.prescricao = "dipirona"
    at.salvar(a, con=con)
    assert at.carregar("AT-0001", con).prescricao == "dipirona"
    at.salvar(a, finalizar=True, con=con)
    l = at.listar(con)
    assert l[0]["situacao"] == "finalizado" and l[0]["retorno"] and l[0]["complicacao"]
    assert at.reabrir("AT-0001", con).situacao == "aberto"
    assert at.abrir(at.Atendimento(), con).codigo == "AT-0002"


def test_retorno_vira_conduta_16_e_sai_quando_desmarcado():
    a = _exemplo(conduta=[3])
    assert a.condutas_finais() == [16, 3]
    a.retorno = False
    a.conduta = [16, 17]
    assert a.condutas_finais() == [17]


def test_ficha_ledi_campos_e_codigos():
    f = ex.ficha_ledi(_exemplo())
    m = f["FichaAtendimentoOdontologicoMaster"]
    c = m["atendimentosOdontologicos"][0]
    assert m["tpCdsOrigem"] == 3 and 36 <= len(m["uuidFicha"]) <= 44
    assert c["tipoAtendimento"] == 6 and c["sexo"] == 1 and c["turno"] == 1
    assert c["tiposEncamOdonto"] == [16]
    assert c["procedimentosRealizados"] == [{"coMsProcedimento": "0307020010", "quantidade": 1}]
    assert {"cid10": "K040", "situacao": 0, "isAvaliado": True} in c["problemasCondicoes"]
    assert {"ciap": "D19", "situacao": 0, "isAvaliado": True} in c["problemasCondicoes"]
    assert c["dataHoraFinalAtendimento"] > c["dataHoraInicialAtendimento"]
    assert c["cpfCidadao"] == ex.PREENCHER and f["_pendencias"] == []


def test_ledi_masculino_sem_gestante_e_pendencias():
    f = ex.ficha_ledi(_exemplo(sexo="M", problemas=[], vigilancia=[], retorno=False, conduta=[]))
    c = f["FichaAtendimentoOdontologicoMaster"]["atendimentosOdontologicos"][0]
    assert "gestante" not in c and c["tiposVigilanciaSaudeBucal"] == [99]
    assert len(f["_pendencias"]) == 3


def test_bundle_fhir_documento_sem_identificacao():
    b = ex.bundle_fhir(_exemplo())
    assert b["type"] == "document" and b["entry"][0]["resource"]["resourceType"] == "Composition"
    tipos = [e["resource"]["resourceType"] for e in b["entry"]]
    assert {"Patient", "Encounter", "Condition", "Procedure", "CarePlan", "Observation"} <= set(tipos)
    titulos = [s["title"] for s in b["entry"][0]["resource"]["section"]]
    assert "Complicações" in titulos and "Plano de cuidado e seguimento" in titulos
    txt = json.dumps(b, ensure_ascii=False)
    assert "Maria Souza" not in txt and "98765" not in txt
    # todas as referências apontam para recursos do próprio pacote
    urls = {e["fullUrl"] for e in b["entry"]}
    import re
    assert set(re.findall(r'"reference": "(urn:uuid:[^"]+)"', txt)) <= urls


def test_resumo_mascara_identificacao():
    r = ex.resumo_texto(_exemplo())
    assert "Maria Souza" not in r and "98765" not in r
    assert "Retorno: em até 7 dias (até 18/12/2026)" in r


def test_sugerir_vigilancia():
    assert at.sugerir_vigilancia("dor forte e inchaço no rosto após queda") == [3, 1, 6]
    assert at.sugerir_vigilancia("dor latejante, sem inchaço e não teve trauma") == [3]
