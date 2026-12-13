"""Testes da fila virtual com 5 boxes (só dados fictícios)."""

import datetime as dt
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import base_casos as bc  # noqa: E402
import fila  # noqa: E402
import triagem  # noqa: E402


@pytest.fixture
def con(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    import pastas
    monkeypatch.setattr(pastas, "ARQUIVO", tmp_path / "camia_pastas.json")
    return fila.conectar(bc.conectar())


def _sug(cor="verde", confianca="alta", probs=None, alerta=False, escalado_de=None, antes=None):
    probs = probs or {c: (0.8 if c == cor else 0.05) for c in triagem.CORES}
    return triagem.Sugestao(cor=cor, probs=probs, confianca=confianca,
                            sinais=[{"descricao": "dificuldade para respirar", "nivel": "vermelho"}] if alerta else [],
                            alerta_vermelho=alerta, similares=[], justificativa="teste", metodo="teste",
                            escalado_de=escalado_de, cor_modelo=escalado_de or cor, cor_antes_regras=antes or cor)


def _por(con, cor, minutos_atras=0, **kw):
    t = fila.adicionar(_sug(cor, **kw), relato=f"Paciente fictício {cor}", origem="recepcao", con=con)
    if minutos_atras:
        chegada = (dt.datetime.now() - dt.timedelta(minutes=minutos_atras)).replace(microsecond=0).isoformat()
        con.execute("UPDATE fila SET chegada=? WHERE id=?", (chegada, t.id))
        con.commit()
    return fila.carregar(t.id, con)


def test_vermelho_fura_e_ordem_por_tempo_restante(con):
    verde_antigo = _por(con, "verde", minutos_atras=115)     # faltam 5 min
    amarelo = _por(con, "amarelo", minutos_atras=10)         # faltam 50 min
    laranja = _por(con, "laranja")                           # faltam 10 min
    vermelho = _por(con, "vermelho", alerta=True)
    ordem = [t.id for t in fila.fila_ordenada(con)]
    assert ordem == [vermelho.id, verde_antigo.id, laranja.id, amarelo.id]


def test_confianca_baixa_entra_com_a_mais_grave_e_selo(con):
    probs = {"vermelho": .02, "laranja": .05, "amarelo": .30, "verde": .33, "azul": .30}
    t = fila.adicionar(_sug("verde", "baixa", probs), relato="dor leve", origem="recepcao", con=con)
    assert t.cor == "amarelo" and t.cor_ia == "amarelo" and t.conferir
    assert any("Confiança baixa" in x for x in t.dados["travas"])


def test_sinal_de_alerta_registrado(con):
    t = fila.adicionar(_sug("vermelho", alerta=True), relato="falta de ar", origem="recepcao", con=con)
    assert t.cor == "vermelho" and t.conferir and "regra fixa" in t.dados["travas"][0]


def test_dois_boxes_nao_chamam_o_mesmo(con):
    a = _por(con, "amarelo")
    t1 = fila.chamar_proximo(2, con)
    assert t1.id == a.id and t1.box == 2 and t1.estado == "chamado"
    assert fila.chamar_proximo(3, con) is None          # não há mais ninguém
    with pytest.raises(fila.FilaErro):
        fila.chamar(a.id, 3, con)                       # já foi chamado pelo box 2
    _por(con, "verde")
    with pytest.raises(fila.FilaErro):
        fila.chamar_proximo(2, con)                     # box 2 ocupado


def test_box_1_so_abre_para_vermelho_com_os_outros_ocupados(con):
    for _ in range(4):
        _por(con, "amarelo")
    with pytest.raises(fila.FilaErro):
        fila.chamar_proximo(1, con)                     # fechado: não há emergência
    for b in (2, 3, 4):
        fila.chamar_proximo(b, con)
    v = _por(con, "vermelho", alerta=True)
    assert not fila.box_emergencia_aberto(con)          # o box 5 está livre
    with pytest.raises(fila.FilaErro):
        fila.chamar(v.id, 1, con)
    assert fila.chamar_proximo(5, con).id == v.id       # Vermelho fura a fila no box comum
    v2 = _por(con, "vermelho", alerta=True)
    assert fila.box_emergencia_aberto(con)              # Vermelho esperando e 2 a 5 ocupados
    t = fila.chamar_proximo(1, con)
    assert t.id == v2.id and t.box == 1
    fila.encerrar(t.id, "finalizado", 1, con)
    _por(con, "laranja")
    with pytest.raises(fila.FilaErro):
        fila.chamar_proximo(1, con)                     # Laranja não abre o box 1


def test_reclassificar_exige_motivo_e_registra(con):
    _por(con, "verde")
    t = fila.chamar_proximo(3, con)
    with pytest.raises(fila.FilaErro):
        fila.reclassificar(t.id, "amarelo", "", box=3, con=con)
    t = fila.reclassificar(t.id, "amarelo", "dor 7 ao exame", box=3, con=con)
    assert t.cor == "amarelo" and t.cor_ia == "verde"
    r = fila.reclassificacoes(con)
    assert r[0]["de"] == "verde" and r[0]["para"] == "amarelo" and r[0]["box"] == 3


def test_iniciar_registra_caso_do_estagiario(con):
    _por(con, "laranja")
    t = fila.chamar_proximo(4, con)
    t = fila.iniciar(t.id, 4, con)
    assert t.estado == "em_atendimento" and t.caso_codigo
    row = con.execute("SELECT cor, rotulo_papel, cor_sugerida FROM casos WHERE codigo=?", (t.caso_codigo,)).fetchone()
    assert row["cor"] == "laranja" and row["rotulo_papel"] == "estagiario"   # não treina sem o professor
    fila.pedir_ajuda(t.id, 4, con)
    assert fila.carregar(t.id, con).ajuda
    t = fila.encerrar(t.id, "encaminhado", 4, con)
    assert t.estado == "encaminhado" and fila.boxes(con)[4] is None
    assert fila.concordancia(con)["iguais"] == 1


def test_devolver_mantem_a_chegada(con):
    a = _por(con, "amarelo", minutos_atras=30)
    t = fila.chamar_proximo(2, con)
    t = fila.devolver(t.id, 2, con)
    assert t.estado == "aguardando" and t.box is None and t.chegada == a.chegada


def test_espera_estourada(con):
    t = _por(con, "laranja", minutos_atras=12)
    assert t.estourou(fila.agora(con)) and fila.texto_tempo(t, fila.agora(con)).startswith("estourou")


class _TriadorFalso:
    def sugerir(self, texto, **kw):
        cor = "vermelho" if "respirar" in texto else "amarelo"
        return _sug(cor, alerta=cor == "vermelho")


def test_simulacao_com_exemplo_e_boxes_automaticos(con):
    r = fila.iniciar_simulacao(_TriadorFalso(), intervalo_seg=5, fator=10, boxes_auto=4, con=con)
    assert r["n"] == 5 and fila.simulando(con)
    t0 = dt.datetime.now()
    fila.passo_simulacao(con, real=t0)
    assert len(fila.tickets(con, ("aguardando", "chamado", "em_atendimento"))) == 1
    fila.passo_simulacao(con, real=t0 + dt.timedelta(seconds=2))       # antes do intervalo: ninguém chega
    assert fila.restam_chegar(con) == 4
    # Os boxes automáticos (3 a 5) já chamaram quem chegou; o box 2 (apresentação) e o 1 (emergência) livres
    assert fila.boxes_automaticos(con) == [1, 3, 4, 5]
    assert fila.boxes(con)[1] is None and fila.boxes(con)[2] is None
    assert any(t is not None for b, t in fila.boxes(con).items() if b >= 2)
    # Fila real não se mistura com a simulação
    assert fila.tickets(con, fila.ATIVOS, simulacao=False) == []
    fila.limpar_simulacao(con)
    assert not fila.simulando(con) and con.execute("SELECT COUNT(*) FROM fila").fetchone()[0] == 0


def test_relogio_acelerado(con):
    fila.iniciar_simulacao(_TriadorFalso(), fator=10, con=con)
    c = fila.config_sim(con)
    ini = dt.datetime.fromisoformat(c["inicio_real"])
    assert fila.agora(con, real=ini + dt.timedelta(minutes=1)) == ini + dt.timedelta(minutes=10)


def test_pastas_escolhidas_na_administracao(tmp_path, monkeypatch):
    import pastas
    monkeypatch.setattr(pastas, "ARQUIVO", tmp_path / "camia_pastas.json")
    monkeypatch.setattr(triagem, "DADOS_DIR", tmp_path / "dados")
    assert set(pastas.PASTAS) == {"anamneses", "treino", "banco"}
    assert pastas.obter("anamneses") == tmp_path / "dados" / "anamneses"
    assert pastas.obter("banco") == tmp_path / "dados"
    alvo = tmp_path / "Minhas anamneses"
    with pytest.raises(ValueError):
        pastas.definir("anamneses", str(alvo))              # não existe e não pediu para criar
    with pytest.raises(ValueError):
        pastas.definir("anamneses", "pasta/relativa", criar=True)
    pastas.definir("anamneses", f'"{alvo}"', criar=True)    # aspas coladas do Finder
    assert pastas.obter("anamneses") == alvo and pastas.de_onde("anamneses").startswith("escolhida")
    assert fila.fontes_simulacao()["pasta"] == alvo
    pastas.voltar_ao_padrao("anamneses")
    assert pastas.obter("anamneses") == tmp_path / "dados" / "anamneses"


def test_pasta_de_chegadas_antiga_vira_anamneses(tmp_path, monkeypatch):
    import json
    import pastas
    monkeypatch.setattr(pastas, "ARQUIVO", tmp_path / "camia_pastas.json")
    monkeypatch.setattr(triagem, "DADOS_DIR", tmp_path / "dados")
    velha = tmp_path / "chegadas_do_robson"
    velha.mkdir()
    pastas.ARQUIVO.write_text(json.dumps({"chegadas": str(velha)}), encoding="utf-8")
    assert pastas.obter("anamneses") == velha
