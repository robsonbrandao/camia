"""Testes do painel, modo demonstração, grifo, encaminhamento e exportação
(só dados fictícios).   python -m pytest tests -q
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import base_casos as bc  # noqa: E402
import encaminhamento  # noqa: E402
import exportar_caso  # noqa: E402
import triagem  # noqa: E402
from test_base_casos import base  # noqa: E402,F401  (fixture)


# ------------------------------------------------------------ grifo
def test_grifo_marca_sinais_no_texto_original_com_acentos():
    texto = "Rosto inchado, não consegue engolir a própria saliva. Hipertensa, toma losartana."
    tr = triagem.trechos_que_pesaram(texto)
    por_tipo = {t["tipo"]: t["trecho"] for t in tr}
    assert por_tipo["alerta"] == "não consegue engolir a própria saliva"
    assert por_tipo["atencao"] == "inchado"
    assert all(texto[t["ini"]:t["fim"]] == t["trecho"] for t in tr)
    assert {t["trecho"] for t in tr if t["tipo"] == "anamnese"} == {"Hipertensa", "losartana"}


def test_grifo_mostra_negacao_e_nao_grifa_palavra_negada():
    texto = "Dor no dente. Sem inchaço e sem febre."
    tr = triagem.trechos_que_pesaram(texto, palavras_modelo=["febre", "dor"])
    neg = {t["trecho"] for t in tr if t["tipo"] == "negado"}
    assert neg == {"inchaço", "febre"}
    assert not any(t["tipo"] in ("alerta", "atencao") for t in tr)
    assert [t["trecho"] for t in tr if t["tipo"] == "palavra"] == ["Dor"]


def test_palavras_que_pesaram_vem_do_vocabulario():
    casos, _ = triagem.carregar_casos(incluir_confirmacoes=False)
    t = triagem.Triador(casos, usar_embeddings=False, usar_llm=False)
    pal = t.palavras_que_pesaram("Rosto inchado e febre alta", "laranja")
    assert pal and all(p in t.Mq.idx for p in pal)


# ------------------------------------------------------------ demonstração
def test_casos_demo_um_por_cor_e_vermelho_por_regra():
    casos = json.loads((RAIZ / "exemplos" / "casos_demo.json").read_text(encoding="utf-8"))["casos"]
    assert sorted(c["cor_pensada"] for c in casos) == sorted(triagem.CORES)
    verm = next(c for c in casos if c["cor_pensada"] == "vermelho")
    assert any(s["nivel"] == "vermelho" for s in triagem.detectar_sinais(verm["relato"]))


# ------------------------------------------------------------ encaminhamento
def test_encaminhamento_tem_todas_as_cores_e_aviso_de_validacao():
    d = encaminhamento.carregar()
    assert set(d["cores"]) == set(triagem.CORES)
    assert all(d["cores"][c]["passos"] for c in triagem.CORES)
    assert not encaminhamento.validado(d)
    assert encaminhamento.selo("Profa. Teste", d) == "Proposta: a validar pela Profa. Teste"
    assert encaminhamento.selo("", {**d, "validado_por": "Profa. Teste", "validado_em": "01/02/2027"}) \
        == "Validado por Profa. Teste em 01/02/2027"


# ------------------------------------------------------------ exportação
def test_exportar_texto_e_pdf_sem_identificadores():
    c = exportar_caso.CasoExportado(cor_final="laranja", papel="professor", codigo="C00099",
                                    relato="Dor desde 03/12/2026. CPF 123.456.789-00, prontuário 4455667.",
                                    cor_sugerida="amarelo", confianca="média", sinais=["Febre"])
    t = exportar_caso.texto(c)
    assert "LARANJA" in t and "Professor(a)/supervisor(a)" in t and "o clínico alterou" in t
    assert "03/12/2026" not in t and "123.456.789" not in t and "4455667" not in t
    assert "a validar" in t
    assert exportar_caso.pdf(c)[:4] == b"%PDF"
    demo = exportar_caso.CasoExportado(cor_final="azul", papel="estagiario", relato="x", demo=True)
    assert "DEMONSTRAÇÃO" in exportar_caso.texto(demo)
    assert exportar_caso.nome_arquivo(demo, "pdf").startswith("DEMO_")


# ------------------------------------------------------------ painel
def test_avaliacoes_gravadas_e_retreino_entra_no_historico(base):
    assert bc.historico(base) == []      # exemplo tem 15 casos: a semente (50) não se aplica
    bc.registrar_avaliacao(base, {"n": 15, "acuracia": 0.5, "ate_1_nivel": 0.8, "subtriagem": 0.2,
                                  "sobretriagem": 0.3}, entrada="so_texto", base_mais_comum=0.3)
    h = bc.historico(base)
    assert len(h) == 1 and h[0]["versao"] == 1 and h[0]["acuracia"] == 0.5


def test_semente_so_entra_com_versao_de_mesmo_tamanho(base, tmp_path, monkeypatch):
    n = base.execute("SELECT n_casos FROM versoes WHERE versao=1").fetchone()[0]
    sem = json.loads(bc.SEMENTE.read_text(encoding="utf-8"))
    arq = tmp_path / "semente.json"
    arq.write_text(json.dumps({**sem, "n_casos": n}), encoding="utf-8")
    monkeypatch.setattr(bc, "SEMENTE", arq)
    assert bc.semear_historico(base) == len(sem["medicoes"])
    assert bc.semear_historico(base) == 0          # não repete
    melhor = max(bc.historico(base), key=lambda h: h["acuracia"])
    assert melhor["acuracia"] == 0.62 and melhor["origem"] == "semente"
