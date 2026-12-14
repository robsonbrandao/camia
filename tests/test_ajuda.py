"""Ajuda da mascote: só responde sobre uso do app, com base no manual."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ajuda  # noqa: E402

ESPERADO = {
    "Como começo uma triagem?": "Triagem, passo a passo › 1. Colocar o relato",
    "O que significa cada cor?": "As páginas da CamIA",
    "Como o professor corrige a cor?": "Triagem, passo a passo › 5. Decidir a cor",
    "Onde ficam os dados?": "Artigos, dados e problemas comuns › Onde ficam os dados",
    "Como uso a voz?": "Triagem, passo a passo › 1. Colocar o relato",
    "Como apresento sem dados reais?": "Triagem, passo a passo › O modo demonstração",
    "Como treino com o paciente simulado?": "Novidades da Interface 3.7 › Paciente simulado",
    "Como funciona a fila?": "Fila e boxes › Como a fila se ordena",
    "Quando o box 1 abre?": "Fila e boxes › O box 1 é de emergência",
    "Como funciona a integração com o ROMEO?": "Integração com o ROMEO",
}


def test_manual_tem_secoes():
    titulos = [s.titulo for s in ajuda.carregar_manual()]
    assert len(titulos) >= 15
    assert len(set(titulos)) == len(titulos)        # títulos únicos (a fonte citada é o título)


def test_quebra_gelo_acha_a_secao_certa():
    assert set(ajuda.QUEBRA_GELO) == set(ESPERADO)
    for q, sec in ESPERADO.items():
        r = ajuda.responder(q, usar_llm=False)
        assert r.tipo == "manual" and r.fontes[0].startswith(sec), (q, r.fontes)
    assert "Laranja" in ajuda.responder("O que significa cada cor?", usar_llm=False).texto
    assert "microfone" in ajuda.responder("Como uso a voz?", usar_llm=False).texto


def test_outras_perguntas_de_uso():
    casos = {
        "como exporto para o e-SUS?": "› Atendimento",
        "o que é subtriagem": "› Glossário",
        "como imprimo a ficha?": "› Ficha do caso",
        "Como troco a cor sugerida?": "› 5. Decidir a cor",
        "como funciona a pergunta de dor 0 a 10?": "› 2. Responder as perguntas rápidas",
        "esqueci a senha": "› Problemas comuns",
        "como coloco artigos?": "› Colocar artigos",
        "quem é você?": "Sobre a mascote",
        "o que é o painel do gestor": "› Painel do gestor",
    }
    for q, sec in casos.items():
        f = ajuda.responder(q, usar_llm=False).fontes
        assert f and sec in f[0], (q, f)


def test_recusa_pergunta_clinica():
    for q in ["Paciente com dor 9 e rosto inchado, que cor?", "que antibiótico eu passo?",
              "qual cor eu dou para abscesso?", "Esse paciente é urgente?", "dor de dente forte",
              "devo extrair o dente?", "qual a dose de dipirona?", "qual o diagnóstico?"]:
        r = ajuda.responder(q, usar_llm=False)
        assert r.tipo == "clinica", q
        assert "Triagem" in r.texto


def test_pergunta_de_uso_com_palavra_clinica_nao_e_recusada():
    for q in ["como funciona a pergunta de dor 0 a 10?", "Como registro o caso com outra cor?",
              "onde marco se usa anticoagulante?"]:
        assert not ajuda.eh_clinica(q), q


def test_fora_do_manual():
    assert ajuda.responder("qual a capital da França?", usar_llm=False).tipo == "nao_achei"


SEC_VOZ = "Triagem, passo a passo › 1. Colocar o relato (cartão 01)"


def test_llm_com_fonte_valida():
    def chat(sistema, usuario, max_tokens=0):
        assert f"Seção: {SEC_VOZ}" in usuario and "SOMENTE" in sistema
        return f"Clique no microfone e depois em **Transcrever para a caixa de texto**.\n**Seção:** {SEC_VOZ}"
    r = ajuda.responder("Como uso a voz?", usar_llm=True, chat=chat)
    assert r.tipo == "llm" and r.fontes == [SEC_VOZ]
    assert "Seção" not in r.texto


def test_llm_sem_fonte_ou_inventada_cai_no_manual():
    for saida in ["Clique no botão azul.", "Clique em Gravar.\nSeção: Tela secreta", "NAO_SEI", ""]:
        r = ajuda.responder("Como uso a voz?", usar_llm=True, chat=lambda *a, **k: saida)
        assert r.tipo == "manual" and r.fontes == [SEC_VOZ], saida


def test_llm_recusa_clinica():
    r = ajuda.responder("Como uso a voz?", usar_llm=True, chat=lambda *a, **k: "CLINICO")
    assert r.tipo == "clinica"


def test_llm_fora_do_ar_cai_no_manual():
    def chat(*a, **k):
        raise RuntimeError("sem Ollama")
    assert ajuda.responder("Como uso a voz?", usar_llm=True, chat=chat).tipo == "manual"


def test_novidades_da_interface_3_7():
    casos = {
        "como funciona o paciente simulado?": "Paciente simulado",
        "o que é o grau de confiança?": "Grau de confiança",
        "o que mudaria a cor?": "O que mudaria a cor",
        "o que faltou perguntar": "Paciente simulado",
        "por que a febre aparece riscada?": "O que mudaria a cor",
        "o que significa confiança baixa?": "Grau de confiança",
        "o que há de novo na versão 3.7?": "Novidades da Interface 3.7",
        "como baixo o resumo do treino?": "Paciente simulado",
    }
    for q, sec in casos.items():
        r = ajuda.responder(q, usar_llm=False)
        assert r.tipo == "manual" and r.fontes and sec in r.fontes[0], (q, r.tipo, r.fontes)


def test_perguntas_sobre_o_romeo():
    for q in ("como demonstro o romeo?", "e se o romeo cair?"):
        r = ajuda.responder(q, usar_llm=False)
        assert r.tipo == "manual" and r.fontes[0].startswith("Integração com o ROMEO"), (q, r.fontes)
