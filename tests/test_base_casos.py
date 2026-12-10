"""Testes da base de casos (só dados fictícios, em pasta temporária).

    python -m pytest tests -q
"""

import datetime as dt
import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import base_casos as bc  # noqa: E402
import triagem  # noqa: E402

FIX = RAIZ / "tests" / "fixtures"


def _gerador():
    spec = importlib.util.spec_from_file_location("gerar_anamnese_sintetica", FIX / "gerar_anamnese_sintetica.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def pdf_variante(destino: Path, queixa: str | None = None, realizacao: str = "01/01/2026",
                 impressao: str = "02/01/2026") -> Path:
    g = _gerador()
    g.CABECALHO = [("Realização: " + realizacao) if l.startswith("Realização") else
                   ("Impressão: " + impressao) if l.startswith("Impressão:") else l for l in g.CABECALHO]
    if queixa:
        g.PERGUNTAS[1] = (None, queixa)
    return g.gerar(destino)


@pytest.fixture
def base(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    shutil.copy(RAIZ / "exemplos" / "casos_triagem_exemplo.csv", dados / "casos.csv")
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "ENTRADA", dados / "entrada")
    monkeypatch.setattr(bc, "_iniciado", set())
    monkeypatch.setattr(bc, "CARENCIA_DIAS", 30)
    return bc.conectar()


def test_planilha_vira_versao_1_ja_treinada(base):
    n = len(triagem.ler_planilha(triagem.DADOS_DIR / "casos.csv"))
    r = bc.resumo(base)
    assert r["versao_ativa"] == 1 and r["treinado"] == n == r["total"]
    assert len(bc.casos_do_modelo(base)) == n
    # abrir de novo não importa duas vezes
    bc._iniciado.clear()
    assert bc.resumo(bc.conectar())["total"] == n


def test_carregar_casos_usa_a_versao_ativa(base):
    casos, exemplo = triagem.carregar_casos()
    assert not exemplo and all(c.id.startswith("C") for c in casos)


def test_pdf_repetido_com_outro_nome_e_reimpressao(base):
    bc.ENTRADA.mkdir()
    shutil.copy(FIX / "anamnese_sintetica.pdf", bc.ENTRADA / "a.pdf")
    shutil.copy(FIX / "anamnese_sintetica.pdf", bc.ENTRADA / "outro_nome.pdf")
    pdf_variante(bc.ENTRADA / "reimpresso.pdf", impressao="20/02/2026")
    res = bc.ler_entrada(base)
    assert len(res.novos) == 1 and len(res.repetidos) == 2
    assert not list(bc.ENTRADA.glob("*.pdf"))
    assert len(list((bc.ENTRADA / "lidos").glob("*.pdf"))) == 1
    # de novo: continua repetido
    shutil.copy(FIX / "anamnese_sintetica.pdf", bc.ENTRADA / "x.pdf")
    assert len(bc.ler_entrada(base).repetidos) == 1


def test_texto_desidentificado_no_banco(base):
    bc.ENTRADA.mkdir()
    shutil.copy(FIX / "anamnese_sintetica.pdf", bc.ENTRADA / "a.pdf")
    bc.ler_entrada(base)
    tudo = " ".join(str(v) for r in base.execute("SELECT * FROM casos WHERE origem='pdf'") for v in tuple(r))
    for proibido in ("MARIA", "FICTICIA", "FULANA", "PA000000", "000000000000000", "10/01/2026"):
        assert proibido.lower() not in tudo.lower()


def test_so_cor_do_professor_e_carencia_liberam_treino(base, monkeypatch):
    bc.ENTRADA.mkdir()
    pdf_variante(bc.ENTRADA / "n1.pdf", "Dor forte no dente do siso há dois dias, sem inchaço.", "01/03/2026")
    cod = bc.ler_entrada(base).novos[0]
    base.execute("UPDATE casos SET conjunto='treino' WHERE codigo=?", (cod,))
    st = {d["codigo"]: d["status"] for d in bc.listar(base)}
    assert st[cod] == "sem_rotulo"
    bc.rotular(cod, "amarelo", "estagiario", con=base)
    assert {d["codigo"]: d["status"] for d in bc.listar(base)}[cod] == "sem_rotulo"
    bc.rotular(cod, "verde", "professor", con=base)
    # estagiário não sobrescreve o professor
    bc.rotular(cod, "azul", "estagiario", con=base)
    d = next(x for x in bc.listar(base) if x["codigo"] == cod)
    assert d["cor"] == "verde" and d["rotulo_papel"] == "professor"
    monkeypatch.setattr(bc, "hoje", lambda: dt.date(2026, 3, 15))
    assert next(x for x in bc.listar(base) if x["codigo"] == cod)["status"] == "carencia"
    assert bc.retreinar(base)["criada"] is None
    monkeypatch.setattr(bc, "hoje", lambda: dt.date(2026, 4, 1))
    assert next(x for x in bc.listar(base) if x["codigo"] == cod)["status"] == "elegivel"
    r = bc.retreinar(base)
    assert r["criada"] == 2 and bc.versao_ativa(base) == 2
    assert cod in {c.id for c in bc.casos_do_modelo(base)}
    # voltar atrás
    bc.ativar_versao(1, base)
    assert cod not in {c.id for c in bc.casos_do_modelo(base)}
    assert next(x for x in bc.listar(base) if x["codigo"] == cod)["status"] == "elegivel"


def test_conjunto_de_teste_nunca_treina(base, monkeypatch):
    monkeypatch.setattr(bc, "hoje", lambda: dt.date(2027, 1, 1))
    cods = [bc.registrar_atendimento(queixa=f"Dor de dente número {i} há {i} dias, sem inchaço",
                                     itens=None, idade=30, sexo="F", cor="verde", papel="professor", con=base)
            for i in range(40)]
    teste = {d["codigo"] for d in bc.listar(base) if d["conjunto"] == "teste"}
    assert 0 < len(teste) < 40
    monkeypatch.setattr(bc, "hoje", lambda: dt.date(2027, 3, 1))
    r = bc.retreinar(base)
    usados = {c.id for c in bc.casos_do_modelo(base)}
    assert not (usados & teste) and set(cods) - teste <= usados
    assert r["depois"]["n_teste"] == len(teste)


def test_tela_com_pdf_ja_lido_nao_duplica(base):
    import anamnese_pdf
    bc.ENTRADA.mkdir()
    shutil.copy(FIX / "anamnese_sintetica.pdf", bc.ENTRADA / "a.pdf")
    cod = bc.ler_entrada(base).novos[0]
    bruto = anamnese_pdf.texto_do_pdf((FIX / "anamnese_sintetica.pdf").read_bytes())
    conv = anamnese_pdf.converter(anamnese_pdf.ler_anamnese(bruto))
    sug = triagem.Triador(bc.casos_do_modelo(base), usar_embeddings=False, usar_llm=False).sugerir(
        conv.texto_triagem, itens=conv.itens, llm=False)
    cod2 = triagem.registrar_confirmacao(conv.queixa, sug, "laranja", itens=conv.itens, detalhes=conv.detalhes,
                                         idade=conv.idade, sexo=conv.sexo, papel="professor", texto_pdf=bruto)
    assert cod2 == cod
    assert base.execute("SELECT COUNT(*) FROM casos WHERE origem='pdf'").fetchone()[0] == 1


def test_suspeita_de_repeticao_fica_fora(base):
    q = triagem.ler_planilha(triagem.DADOS_DIR / "casos.csv")[0]
    cod = bc.registrar_atendimento(queixa=q.queixa, itens=q.itens, idade=q.idade, sexo=q.sexo,
                                   cor="verde", papel="professor", con=base)
    d = next(x for x in bc.listar(base) if x["codigo"] == cod)
    assert d["status"] == "suspeito"


def test_confirmacoes_antigas_precisam_do_professor(tmp_path, monkeypatch):
    dados = tmp_path / "d"
    dados.mkdir()
    shutil.copy(RAIZ / "exemplos" / "casos_triagem_exemplo.csv", dados / "confirmacoes.csv")
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "b.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    con = bc.conectar()
    r = bc.resumo(con)
    assert r["versao_ativa"] is None and r["treinado"] == 0 and r["sem_rotulo"] + r["teste"] == r["total"] > 0
    assert (dados / "confirmacoes_importadas.csv").exists()


def test_ajustes_senha_e_previa(base, monkeypatch):
    assert bc.carencia_dias(base) == 30
    bc.definir_ajuste(base, "carencia_dias", 0)
    assert bc.carencia_dias(base) == 0
    assert not bc.senha_definida(base)
    bc.definir_senha(base, "segredo123")
    assert bc.conferir_senha(base, "segredo123") and not bc.conferir_senha(base, "errada")
    assert "segredo123" not in str(list(base.execute("SELECT * FROM ajustes")))
    cod = bc.registrar_atendimento(queixa="Dente quebrado ao morder pão, sem dor", itens=None, idade=40,
                                   sexo="M", cor="azul", papel="professor", con=base)
    base.execute("UPDATE casos SET conjunto='treino' WHERE codigo=?", (cod,))
    prev = bc.simular_retreino(base)
    assert [d["codigo"] for d in prev["novos"]] == [cod] and bc.versao_ativa(base) == 1
