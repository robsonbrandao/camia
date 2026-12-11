"""Testes das hipóteses diagnósticas e do direcionamento (3 destinos).
Só relatos fictícios.   python -m pytest tests -q
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import atendimento as at  # noqa: E402
import direcionamento  # noqa: E402
import exportar_caso  # noqa: E402
import hipoteses  # noqa: E402
import triagem  # noqa: E402


def _ids(texto):
    return [h.id for h in hipoteses.sugerir(texto)]


# ------------------------------------------------------------ lista curada
def test_lista_curada_e_coerente():
    d = hipoteses.carregar()
    ids = [h["id"] for h in d["hipoteses"]]
    assert len(ids) == len(set(ids))
    for h in d["hipoteses"]:
        assert h["sinais"] and h["nome"] and h["conferir"]
        assert not h["cid"] or h["cid"] in at.PROBLEMAS, h["cid"]
        assert h.get("destino", "") in ("", "avaliacao_medica")
    assert not hipoteses.validado(d)                     # é proposta até a professora validar
    assert "a validar" in hipoteses.selo("", d)


def test_pulpite_irreversivel():
    assert _ids("Dor espontânea que lateja e acorda à noite, não passa com dipirona.")[0] == "pulpite_irreversivel"


def test_pulpite_reversivel_e_negacao():
    t = "Dói só quando bebe gelado e passa logo. Nega febre. Sem inchaço."
    assert _ids(t)[0] == "pulpite_reversivel"
    assert "abscesso_periapical" not in _ids(t)          # "sem inchaço" não conta


def test_abscesso_e_celulite():
    ids = _ids("Rosto inchado desde ontem, com febre e dificuldade para abrir a boca. Dente de baixo dói.")
    assert ids[:2] == ["celulite_facial", "abscesso_periapical"]


def test_alveolite_vence_pericoronarite():
    ids = _ids("Tirei o siso há 3 dias, agora dor muito forte, gosto ruim e mau cheiro, não tem coágulo.")
    assert ids[0] == "alveolite" and "pericoronarite" not in ids


def test_trauma_e_lesao():
    assert _ids("Criança caiu de bicicleta e o dente da frente quebrou, lábio cortado.")[0] == "trauma_dental"
    assert _ids("Mancha branca na língua há mais de um ano, sem dor.") == ["lesao_mucosa"]


def test_trecho_nao_atravessa_frase():
    hs = hipoteses.sugerir("Tem receio de mastigar desse lado. Dor leve só com gelado, que passa logo.")
    for h in hs:
        for a in h.apoio:
            assert "." not in a["trecho"]


def test_relato_vago_nao_inventa():
    assert _ids("Dor") == []
    assert _ids("Veio para consulta de rotina.") == []


# ------------------------------------------------------------ LLM restrito
def test_llm_so_aceita_lista_e_trecho_literal():
    relato = "Dor ao morder o dente de baixo, sensação de dente crescido."
    resp = json.dumps({"hipoteses": [
        {"id": "periodontite_apical", "trechos": ["dente crescido"]},
        {"id": "cancer_de_boca", "trechos": ["dente crescido"]},            # fora da lista
        {"id": "pulpite_irreversivel", "trechos": ["acorda de madrugada"]},  # trecho inventado
    ]})
    ok = hipoteses.validar_llm("Resposta: " + resp, relato)
    assert ok == [{"id": "periodontite_apical", "trechos": ["dente crescido"]}]
    assert hipoteses.validar_llm("não é json", relato) == []


def test_com_llm_mescla_e_sobrevive_sem_llm(monkeypatch):
    import llm_local
    relato = "Dor ao morder, dente crescido. Também sente o dente escurecido."
    monkeypatch.setattr(llm_local, "chat", lambda *a, **k: json.dumps(
        {"hipoteses": [{"id": "periodontite_apical", "trechos": ["dente crescido"]},
                       {"id": "fratura_sem_trauma", "trechos": ["Dor ao morder"]}]}))
    hs, msg = hipoteses.com_llm(relato)
    por_id = {h.id: h for h in hs}
    assert por_id["periodontite_apical"].pelo_llm and por_id["periodontite_apical"].pontos > 0
    assert por_id["fratura_sem_trauma"].pelo_llm and por_id["fratura_sem_trauma"].pontos == 0
    assert "acrescentou 1" in msg

    def falha(*a, **k):
        raise llm_local.LLMIndisponivel("desligado")
    monkeypatch.setattr(llm_local, "chat", falha)
    hs2, msg2 = hipoteses.com_llm(relato)
    assert [h.id for h in hs2] == [h.id for h in hipoteses.por_regras(relato)]
    assert "indisponível" in msg2


# ------------------------------------------------------------ direcionamento
def _dest(cor, texto):
    return direcionamento.para(cor, triagem.detectar_sinais(texto), texto, hipoteses=hipoteses.sugerir(texto))


def test_destino_pela_cor():
    assert _dest("amarelo", "Dor de dente há dois dias.")["destino"] == "urgencia_odontologica"
    assert _dest("laranja", "Dor forte.")["destino"] == "urgencia_odontologica"
    assert _dest("verde", "Dente quebrou.")["destino"] == "agendamento_eletivo"
    assert _dest("azul", "Mancha na língua há anos.")["destino"] == "agendamento_eletivo"


def test_sinal_sistemico_leva_a_avaliacao_medica():
    d = _dest("vermelho", "Inchaço descendo para o pescoço e dificuldade para respirar.")
    assert d["destino"] == "avaliacao_medica" and d["rotulo"] == "Avaliação médica"
    assert any("respirar" in m for m in d["motivos"])
    d2 = _dest("laranja", "Rosto inchado com febre.")
    assert d2["destino"] == "avaliacao_medica"
    assert any("febre" in m.lower() for m in d2["motivos"])


def test_cor_baixa_com_sinal_medico_avisa():
    d = _dest("verde", "Rosto inchado com febre.")
    assert d["destino"] == "avaliacao_medica" and "supervisor" in d["observacao"]


def test_atencao_saude_geral_nao_muda_destino():
    d = _dest("amarelo", "Dor de dente. Diabético, usa insulina. Toma Xarelto.")
    assert d["destino"] == "urgencia_odontologica"
    assert any("Diabetes" in a for a in d["atencao"])
    assert any("anticoagulante" in a.lower() for a in d["atencao"])


def test_negacao_nao_dispara_avaliacao_medica():
    assert _dest("amarelo", "Dor de dente. Nega febre e inchaço.")["destino"] == "urgencia_odontologica"


# ------------------------------------------------------------ ficha do caso e atendimento
def test_ficha_do_caso_traz_destino_e_hipoteses():
    relato = "Rosto inchado com febre, dente de baixo dói. Paciente Maria Silva."
    hs = hipoteses.sugerir(relato)
    c = exportar_caso.CasoExportado(cor_final="laranja", papel="estagiario", relato=relato,
                                    destino=_dest("laranja", relato), hipoteses=[h.como_dict() for h in hs])
    txt = exportar_caso.texto(c)
    assert "DIRECIONAMENTO: AVALIAÇÃO MÉDICA" in txt
    assert "HIPÓTESES DIAGNÓSTICAS" in txt and "Hipótese, não diagnóstico" in txt
    assert "Infecção que se espalha" in txt
    assert "Maria Silva" not in txt
    assert exportar_caso.pdf(c)[:4] == b"%PDF"


def test_atendimento_guarda_destino_e_hipoteses():
    a = at.Atendimento(destino_triagem="Avaliação médica", hipoteses_triagem=["Abscesso periapical agudo"])
    b = at.Atendimento.de_dict(a.para_dict())
    assert b.destino_triagem == "Avaliação médica" and b.hipoteses_triagem == ["Abscesso periapical agudo"]
    import exportar_sus
    r = exportar_sus.resumo_texto(b)
    assert "Direcionamento sugerido na triagem: Avaliação médica" in r
    assert "não são diagnóstico" in r
