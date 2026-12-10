"""Testes do conversor de anamnese (só com PDF sintético).

    python -m pytest tests -q
"""

import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import anamnese_pdf as ap  # noqa: E402
import triagem  # noqa: E402

PDF = RAIZ / "tests" / "fixtures" / "anamnese_sintetica.pdf"


@pytest.fixture(scope="module")
def conv():
    return ap.converter(PDF)


def test_cabecalho_so_sexo_e_idade():
    an = ap.ler_pdf(PDF)
    assert an.sexo == "F" and an.idade == 36
    assert an.nao_reconhecidas == []


def test_descarta_identificadores(conv):
    tudo = conv.relato + conv.texto_triagem
    for proibido in ("MARIA", "Maria", "FICTICIA", "FULANA", "PA000000", "000000000",
                     "01/01/1990", "10/01/2026", "CROSP"):
        assert proibido not in tudo, proibido
    assert "[nome]" in conv.relato and "[data]" in conv.relato


def test_relato_no_estilo_do_prontuario(conv):
    r = conv.relato
    assert r.startswith("Paciente compareceu ao setor de urgência odontológica")
    assert "Refere uso de dipirona para controle da dor odontológica." in r
    assert ("Nega gestação, tratamento médico atual e alergias a medicamentos, anestésicos, "
            "alimentos ou outros produtos.") in r
    assert "laqueadura" in r and "meningite quando criança" in r
    assert "Nega transfusão sanguínea, porém relata já ter realizado doação de sangue." in r
    assert "refere histórico de doenças respiratórias (rinite)" in r
    assert "Nega perda ou ganho de peso superior a cinco quilogramas e outros sintomas associados." in r
    assert ("relata nunca ter fumado, consumir bebidas alcoólicas socialmente e nunca ter "
            "utilizado drogas ilícitas.") in r


def test_nao_inventa(conv):
    # Nada além do que está na ficha: sem diagnóstico nem cor de urgência.
    for palavra in ("abscesso", "celulite", "diagnóstico", "urgência vermelha", "laranja"):
        assert palavra not in conv.relato.lower()


def test_itens_da_triagem(conv):
    assert set(conv.itens) == set(triagem.ITENS)
    positivos = {k for k, v in conv.itens.items() if v}
    assert positivos == {"Toma remédio para dor de dente", "Cirurgia", "Doença respiratória", "Etilismo"}


def test_habitos_seguem_a_planilha():
    assert ap.habito("tabagismo", "ex-fumante, parou há 8 anos") == "ex"
    assert ap.habito("tabagismo", "nao: fumante passivo") == "passivo"
    assert ap.habito("tabagismo", "15 cigarros por dia") == "sim"
    assert ap.habito("etilismo", "bebe socialmente") == "social"
    assert ap.habito("etilismo", "nao bebe") == "nao"
    assert ap.habito("drogas", "nunca usou drogas") == "nunca"


def test_texto_da_triagem_no_formato_dos_casos(conv):
    t = conv.texto_triagem
    assert t.startswith("Paciente: Adulto, 36 anos, sexo feminino.")
    assert "Anamnese positiva para: Toma remédio para dor de dente, Cirurgia" in t


def test_relato_narrativo_nao_engana_a_triagem(conv):
    # As listas "Nega a, b, c" não podem virar itens positivos nem sinais.
    itens = {k for k, v in triagem.extrair_itens(conv.relato).items() if v}
    assert "Tosse" not in itens and "Hipertensão" not in itens and "Hemorragia" not in itens
    assert "inchaco_face" in {s["id"] for s in triagem.detectar_sinais(conv.relato)}


def test_negacao_em_lista():
    ids = {s["id"] for s in triagem.detectar_sinais("Nega febre, trismo e disfagia, porém relata pus.")}
    assert ids == {"pus"}


def test_sem_resposta_e_dito():
    an = ap.ler_anamnese("1) Queixa principal odontológica :\nDor\n7) Alergia a medicamento\n"
                         "9) Alergia a anestesia Não\n")
    r = ap.gerar_relato(an)
    assert "Sem resposta registrada na ficha para: alergia a medicamentos" in r


def test_polimento_recusa_numero_novo_e_aponta_palavra_nova(monkeypatch, conv):
    import llm_local

    monkeypatch.setattr(llm_local, "chat", lambda *a, **k: conv.relato + " Dor há 10 dias.")
    with pytest.raises(ValueError):
        ap.polir_com_llm(conv.relato)
    monkeypatch.setattr(llm_local, "chat", lambda *a, **k: conv.relato + " Suspeita de abscesso.")
    _, novas = ap.polir_com_llm(conv.relato)
    assert "abscesso" in novas and "suspeita" in novas
