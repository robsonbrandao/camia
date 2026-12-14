"""Testes da integração CamIA <-> ROMEO simulado (só pacientes fictícios)."""

import json
import re
import sys
import threading
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import atendimento as at  # noqa: E402
import base_casos as bc  # noqa: E402
import fila  # noqa: E402
import romeo  # noqa: E402
import romeo_simulado as rs  # noqa: E402
import triagem  # noqa: E402


@pytest.fixture
def con(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    monkeypatch.setenv("CAMIA_ROMEO_DB", str(dados / "romeo_simulado.sqlite"))
    monkeypatch.delenv("CAMIA_ROMEO_URL", raising=False)
    import pastas
    monkeypatch.setattr(pastas, "ARQUIVO", tmp_path / "camia_pastas.json")
    c = fila.conectar(romeo.conectar(at.conectar(bc.conectar())))
    romeo._ULTIMA["t"] = 0.0
    return c


@pytest.fixture(scope="module")
def triador():
    casos, _ = triagem.carregar_casos()
    return triagem.Triador(casos)


def _paciente(nome_parte: str) -> dict:
    return next(p for p in rs.pacientes() if nome_parte in p["nome"])


def test_porta_1_nao_deixa_sair_identificacao(con):
    for p in rs.pacientes():
        rs.registrar_anamnese(p["id"])
    pacotes = rs.api_anamneses_novas(50)
    assert len(pacotes) == len(rs.pacientes())
    texto = json.dumps(pacotes, ensure_ascii=False)
    for p in rs.pacientes():
        assert p["cpf"] not in texto and p["telefone"] not in texto
        for parte in p["nome"].split():
            if len(parte) > 3:
                assert parte not in texto, parte
    assert not re.search(r"\d{1,2}/\d{1,2}/\d{2,4}", texto)        # nenhuma data
    assert set(pacotes[0]) == {"codigo", "relato", "idade", "sexo", "ficticio"}
    assert all(re.fullmatch(r"RC-[0-9A-F]{6}", x["codigo"]) for x in pacotes)
    assert all(isinstance(x["idade"], int) for x in pacotes)


def test_ida_e_volta_completa(con, triador):
    romeo.ligar(True, con)
    marina = _paciente("Marina")
    an = rs.registrar_anamnese(marina["id"])
    r = romeo.sincronizar(triador, con, llm=False)
    assert r and len(r["novos"]) == 1 and not r["erro"]
    t = fila.fila_ordenada(con)[0]
    assert t.origem == "romeo" and t.romeo_codigo == an["codigo"] and t.so_demonstracao
    assert "Marina" not in json.dumps(t.dados, ensure_ascii=False)
    assert rs.anamnese(an["id"])["estado"] == "entregue"

    # Box: chama, reclassifica com motivo, inicia (fictício não entra na base de casos)
    n_casos = con.execute("SELECT COUNT(*) FROM casos").fetchone()[0]
    t = fila.chamar_proximo(2, con)
    nova = "laranja" if t.cor != "laranja" else "amarelo"
    fila.reclassificar(t.id, nova, "inchaço aumentou na sala de espera", box=2, con=con)
    t = fila.iniciar(t.id, box=2, con=con)
    assert t.caso_codigo == ""
    # Atendimento (demonstração) com procedimento e medicamento
    o = fila.origem_atendimento(t, con)
    assert o["demo"] is True
    a = at.abrir(at.Atendimento(cor_triagem=t.cor, demo=True, procedimentos={"0307020010": 1},
                                medicamentos=["Dipirona", "Amoxicilina"], dentes="46", problemas=["CID10:K040"],
                                conduta=[17]), con)
    fila.ligar_atendimento(t.id, a.codigo, con)
    at.salvar(a, finalizar=True, con=con)
    fila.encerrar(t.id, "finalizado", box=2, con=con)

    assert romeo.pendentes(con) == []
    pr = rs.prontuario(marina["id"])
    ep = pr["episodios"][0]
    assert ep["estado"] == "atendida" and ep["devolvido"]
    p = ep["devolvido"]["payload"]
    assert p["codigo_caso"] == an["codigo"]
    assert p["triagem"]["cor_final"] == nova and p["triagem"]["ajustada_no_box"]
    assert p["triagem"]["ajustes"][0]["motivo"].startswith("inchaço")
    assert p["atendimento"]["medicamentos"] == ["Dipirona", "Amoxicilina"]
    assert p["atendimento"]["procedimentos"][0]["sigtap"] == "0307020010"
    pac = next(e["resource"] for e in p["fhir"]["entry"] if e["resource"]["resourceType"] == "Patient")
    assert pac["identifier"][0]["value"] == an["codigo"]
    # nada do paciente fictício foi para a base de casos / treino
    assert con.execute("SELECT COUNT(*) FROM casos").fetchone()[0] == n_casos
    assert not con.execute("SELECT name FROM sqlite_master WHERE name='consolidados'").fetchone() or \
        con.execute("SELECT COUNT(*) FROM consolidados").fetchone()[0] == 0
    assert fila.concordancia(con)["n"] == 0


def test_romeo_fora_do_ar_fica_pendente_e_sincroniza(con, triador):
    romeo.ligar(True, con)
    rs.registrar_anamnese(_paciente("Beatriz")["id"])
    romeo.sincronizar(triador, con, llm=False)
    t = fila.chamar_proximo(2, con)
    fila.confirmar(t.id, 2, con)
    fila.iniciar(t.id, 2, con)

    rs.definir_fora_do_ar(True)
    fila.encerrar(t.id, "finalizado", box=2, con=con)          # não trava o box
    assert fila.carregar(t.id, con).estado == "finalizado"
    assert len(romeo.pendentes(con)) == 1
    romeo._ULTIMA["t"] = 0.0
    r = romeo.sincronizar(triador, con, llm=False)
    assert r["erro"] and len(romeo.pendentes(con)) == 1          # continua fora

    rs.definir_fora_do_ar(False)
    romeo._ULTIMA["t"] = 0.0
    r = romeo.sincronizar(triador, con, llm=False)
    assert r["reenvio"]["enviados"] == 1 and romeo.pendentes(con) == []
    assert rs.anamneses()[0]["estado"] == "atendida"


def test_desligado_nao_busca(con, triador):
    rs.registrar_anamnese(_paciente("Ricardo")["id"])
    assert romeo.sincronizar(triador, con, llm=False) is None
    assert fila.fila_ordenada(con) == []


def test_mesma_anamnese_nao_entra_duas_vezes(con, triador):
    romeo.ligar(True, con)
    an = rs.registrar_anamnese(_paciente("Luiza")["id"])
    pacote = rs.pacote_anonimo(rs.anamnese(an["id"]))
    for _ in range(2):          # ROMEO entregou de novo (ex.: confirmação se perdeu)
        e = {"relato": pacote["relato"], "texto_triagem": pacote["relato"], "itens": None, "idade": 10,
             "sexo": "F", "queixa": pacote["relato"], "detalhes": "", "ref": f"romeo:{an['codigo']}"}
        fila.triar_e_adicionar(triador, e, "romeo", llm=False, con=con,
                               extra_dados={"romeo_codigo": an["codigo"], "ficticio": True})
    assert len(fila.fila_ordenada(con)) == 1


def test_recomecar_demo_limpa_os_dois_lados(con, triador):
    romeo.ligar(True, con)
    rs.registrar_anamnese(_paciente("Gustavo")["id"])
    romeo.sincronizar(triador, con, llm=False)
    fila.adicionar(triador.sugerir("dor leve no dente há uma semana", llm=False), relato="dor leve no dente",
                   origem="recepcao", con=con)
    assert romeo.recomecar_demo(con) == 1
    assert [t.origem for t in fila.fila_ordenada(con)] == ["recepcao"]
    assert rs.anamneses() == [] and rs.registro_fronteira() == []


def test_vermelho_do_romeo_fura_a_fila(con, triador):
    romeo.ligar(True, con)
    rs.registrar_anamnese(_paciente("Beatriz")["id"])
    rs.registrar_anamnese(_paciente("Joaquim")["id"])
    romeo.sincronizar(triador, con, llm=False)
    primeiro = fila.fila_ordenada(con)[0]
    assert primeiro.cor == "vermelho" and "respirar" in primeiro.relato()


def test_api_http(con, triador, monkeypatch):
    import romeo_api
    srv = romeo_api.servir(0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        monkeypatch.setenv("CAMIA_ROMEO_URL", f"http://127.0.0.1:{srv.server_address[1]}")
        monkeypatch.setenv("CAMIA_ROMEO_TOKEN", romeo_api.TOKEN)
        assert isinstance(romeo.conector(), romeo.ConectorHTTP)
        assert romeo.status()["no_ar"]
        romeo.ligar(True, con)
        rs.registrar_anamnese(_paciente("Fernanda")["id"])
        r = romeo.sincronizar(triador, con, llm=False)
        assert len(r["novos"]) == 1, r
        t = fila.chamar_proximo(2, con)
        fila.confirmar(t.id, 2, con)
        fila.iniciar(t.id, 2, con)
        fila.encerrar(t.id, "finalizado", box=2, con=con)
        assert romeo.pendentes(con) == [] and rs.anamneses()[0]["estado"] == "atendida"
        # token errado e ROMEO fora do ar viram erro tratável (fica pendente)
        monkeypatch.setenv("CAMIA_ROMEO_TOKEN", "errado")
        assert not romeo.status()["no_ar"]
        monkeypatch.setenv("CAMIA_ROMEO_TOKEN", romeo_api.TOKEN)
        rs.definir_fora_do_ar(True)
        assert "503" in romeo.status()["detalhe"]
    finally:
        srv.shutdown()
