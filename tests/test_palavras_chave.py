"""Palavras-chave do caso e ficha do caso (só dados fictícios).
python -m pytest tests -q
"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import exportar_caso  # noqa: E402
import palavras_chave as pk  # noqa: E402


def rotulos(texto, **kw):
    return [x["rotulo"] for x in pk.extrair(texto, **kw)]


def test_exemplo_do_pedido():
    r = rotulos("Paciente de 41 anos, diabético, com dor intensa no dente há 3 dias. Tomou dipirona. Nega febre.")
    assert r[:3] == ["41 anos", "diabético", "dor intensa"]
    assert "há 3 dias" in r and "tomou dipirona" in r and "febre" not in r


def test_nunca_copia_nome_nem_endereco():
    t = "Maria Silva, 35 anos, mora na Rua das Flores 123, CPF 123.456.789-00. Dor leve ao frio."
    junto = " ".join(rotulos(t)).lower()
    assert "maria" not in junto and "silva" not in junto and "flores" not in junto and "123" not in junto
    assert rotulos(t)[0] == "35 anos"


def test_negacao_e_alergia():
    assert rotulos("Nega alergias. Sem dor. Nega febre e inchaço.") == []
    assert "alergia a penicilina" in rotulos("Alérgica a penicilina.")
    assert "alergia a látex" in rotulos("Relata alergia a látex, nega outras alergias.")


def test_genero_segue_o_relato_e_duracao_nao_confunde_com_idade():
    r = rotulos("Hipertensa, toma losartana. Dor latejante há 2 anos.")
    assert "hipertensa" in r and "há 2 anos" in r and "2 anos" not in r


def test_duracao_ignora_cirurgia_antiga():
    assert "há 26 anos" not in rotulos("Cesárea há 26 anos. Dor no dente desde ontem.")
    assert "desde ontem" in rotulos("Cesárea há 26 anos. Dor no dente desde ontem.")


def test_ficha_manda_nos_itens_e_febre_a_noite_nao_e_dor_noturna():
    r = rotulos("Criança só deixou beber água. Teve febre à noite. Dor no dente.", idade=4,
                itens={"Etilismo": False, "Doença respiratória": True})
    assert "consome álcool" not in r and "doença respiratória" in r and "dor noturna" not in r
    assert r[0] == "4 anos"


def test_sinais_de_alerta_viram_palavras_curtas():
    r = rotulos("Rosto inchado descendo para o pescoço, não consegue engolir a própria saliva.")
    assert "inchaço no pescoço/olho" in r and "não engole saliva" in r and "inchaço" not in r


def test_ficha_do_caso_completa_e_desidentificada():
    c = exportar_caso.CasoExportado(
        cor_final="amarelo", papel="estagiario", nome_confirmou="Fulano Estagiário",
        relato="Paciente Joana Pereira, tel (11) 98765-4321, Rua Augusta 500. Dor intensa há 3 dias.",
        cor_sugerida="amarelo", confianca="média", justificativa="Dor intensa sem sinais de alerta.",
        palavras_chave=["41 anos", "diabético", "dor intensa"], comentario="Falei com a Sra. Ana Souza")
    t = exportar_caso.texto(c)
    assert "PALAVRAS-CHAVE: 41 anos · diabético · dor intensa" in t
    assert "Tempo máximo de espera" in t and "Fulano Estagiário (Estagiário(a))" in t
    assert "POR QUE ESSA COR" in t and "PRÓXIMOS PASSOS" in t
    for proibido in ("Joana", "Pereira", "98765", "Augusta", "Ana Souza"):
        assert proibido not in t
    assert exportar_caso.pdf(c)[:4] == b"%PDF"
    assert exportar_caso.nome_arquivo(c, "pdf").startswith("ficha_caso_")
