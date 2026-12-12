"""Fala (texto -> voz): limpeza do texto e textos lidos.   python -m pytest tests -q"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import classificacao  # noqa: E402
import encaminhamento  # noqa: E402
import fala  # noqa: E402


def test_para_fala_limpa_markdown_e_abreviacoes():
    t = fala.para_fala("**Tempo:** ⏱ até 120 min (2 h) · chame o professor/supervisor, doutor(a).")
    assert "**" not in t and "⏱" not in t and "(2 h)" not in t
    assert "120 minutos" in t and "professor ou supervisor" in t and "doutor." in t


def test_texto_triagem_tem_cor_tempo_e_passos():
    n = classificacao.nivel_por_cor("laranja")
    t = fala.texto_triagem(n, encaminhamento.para_cor("laranja"), confianca="média")
    assert t.startswith("Sugestão da CamIA: Laranja, muito urgente.")
    assert "Tempo máximo de espera: em até 10 minutos." in t
    assert "Primeiro:" in t and "Orientação ao paciente" in t
    assert t.rstrip().endswith("Quem decide a cor é o clínico.")


def test_emergencia_vem_primeiro():
    n = classificacao.nivel_por_cor("vermelho")
    t = fala.texto_triagem(n, encaminhamento.para_cor("vermelho"), emergencia="dificuldade para respirar")
    assert t.startswith("Atenção: sinal de emergência") and "atendimento imediato" in t


def test_sem_piper_cai_na_voz_do_navegador(monkeypatch, tmp_path):
    monkeypatch.setattr(fala, "PIPER_F", tmp_path / "nao_existe.onnx")
    assert not fala.piper_disponivel()
    itens = {d["item"]: d for d in fala.diagnostico()}
    assert itens["Voz do navegador (padrão)"]["ok"]
    assert "instalar_fala.sh" in itens["Piper (opcional)"]["como_resolver"] or itens["Piper (opcional)"]["ok"]


def test_lista_de_vozes_femininas_comeca_pela_luciana():
    assert fala.VOZES_FEM[0] == "Luciana" and not set(fala.VOZES_FEM) & set(fala.VOZES_MASC)
