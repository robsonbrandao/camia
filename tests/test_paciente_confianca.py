"""Paciente simulado, "o que mudaria a cor?" e grau de confiança (Interface 3.7)."""

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("CAMIA_EMBED_BACKEND", "hash")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import campos_rapidos as cr  # noqa: E402
import contrafactual  # noqa: E402
import paciente_simulado as ps  # noqa: E402
import triagem  # noqa: E402
from triagem import GRAV  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
EXEMPLO = triagem.ler_planilha(triagem.EXEMPLO, origem="exemplo")
TRIADOR = triagem.Triador(EXEMPLO, usar_embeddings=False, usar_llm=False)


# ------------------------------------------------------------ paciente simulado
def test_casos_bem_formados():
    assert len(ps.casos()) >= 5
    assert {c["cor_gabarito"] for c in ps.casos()} >= {"vermelho", "laranja", "amarelo", "verde", "azul"}
    for c in ps.casos():
        assert c["cor_gabarito"] in triagem.CORES
        assert set(c["topicos"]) <= set(ps.TOPICOS), c["id"]
        assert any(t.get("importancia") == "essencial" for t in c["topicos"].values()), c["id"]
        for t in c["topicos"].values():
            assert t["fala"] and t["registro"]
            assert t.get("importancia", "extra") in ps.IMPORTANCIA
            if t.get("campos"):
                cr.CamposRapidos.de_dict(t["campos"])          # campos válidos


def test_paciente_so_revela_o_que_esta_no_caso():
    falas_do_caso = {c["id"]: {t["fala"] for t in c["topicos"].values()} for c in ps.casos()}
    perguntas = ["O que trouxe o senhor aqui?", "Desde quando está doendo?", "De 0 a 10, quanto dói?",
                 "O rosto inchou?", "Teve febre?", "Consegue abrir a boca?", "Consegue engolir?",
                 "Está respirando bem?", "Está sangrando?", "Tomou algum remédio?", "Tem alguma doença?",
                 "Toma algum remédio todo dia?", "Tem alergia?", "Está grávida?", "Fuma?", "Onde dói?",
                 "Qual a cor do seu carro?", "Tem imunidade baixa?"]
    extras = {ps.dados()["nao_sabe"], ps.dados()["nao_entendeu"], "Não, doutor(a), sou homem."}
    for c in ps.casos():
        for q in perguntas:
            r = ps.responder(q, c, usar_llm=False)
            pedacos = set(falas_do_caso[c["id"]]) | extras
            # A resposta é só a junção de falas escritas no caso (ou as frases padrão)
            resto = r.texto
            for f in sorted(pedacos, key=len, reverse=True):
                resto = resto.replace(f, "")
            assert not resto.strip(), (c["id"], q, r.texto)
            assert set(r.revelados) <= set(c["topicos"])


def test_roteamento_das_perguntas():
    esperado = {"Teve febre?": ["febre"], "De 0 a 10, quanto dói?": ["intensidade"],
                "Tem alergia a algum medicamento?": ["alergia"], "Toma algum remédio todo dia?": ["medicamentos"],
                "Consegue abrir a boca?": ["abrir_boca"], "Há quanto tempo começou?": ["inicio"],
                "Qual a cor do seu carro?": []}
    for q, tops in esperado.items():
        assert ps.topicos_da_pergunta(q) == tops, q
    c = ps.caso_por_id("sim_laranja_siso")
    assert ps.responder("Está grávida?", c, usar_llm=False).texto == "Não, doutor(a), sou homem."
    assert ps.responder("Qual a cor do seu carro?", c, usar_llm=False).texto == ps.dados()["nao_entendeu"]
    sem = ps.caso_por_id("sim_laranja_siso")
    assert "gravidez" not in sem["topicos"]


def test_caso_completo_bate_com_os_pisos_do_gabarito():
    """Com a anamnese completa, as regras fixas levam exatamente ao gabarito nos
    casos em que a cor vem de regra, e nunca passam do gabarito nos outros."""
    for c in ps.casos():
        todos = list(c["topicos"])
        texto = ps.relato(c, todos)
        campos = ps.campos(c, todos)
        extra = cr.frase(campos)
        sinais = triagem.detectar_sinais(f"{texto}\n{extra}") + cr.sinais(campos, f"{texto}\n{extra}")
        piso = contrafactual._aplicar_pisos("azul", sinais)
        assert GRAV[piso] >= GRAV[c["cor_gabarito"]], (c["id"], piso)
        if c["cor_gabarito"] in ("vermelho", "laranja", "amarelo"):
            assert piso == c["cor_gabarito"], (c["id"], piso)


def test_correcao_mostra_o_que_faltou():
    c = ps.caso_por_id("sim_laranja_anticoagulante")
    r = ps.corrigir(c, [], "verde", 0, TRIADOR)
    faltou = {f["topico"] for f in r.faltou_essencial}
    assert {"medicamentos", "sangramento"} <= faltou
    assert r.resultado == "subtriagem" and r.diferenca == 2
    assert "MENOS grave" in r.mensagem()
    # Perguntando tudo o que é essencial, não falta nada essencial
    ess = [k for k, t in c["topicos"].items() if t["importancia"] == "essencial"]
    r2 = ps.corrigir(c, ess, "laranja", len(ess), TRIADOR)
    assert not r2.faltou_essencial and r2.resultado == "acertou"
    assert r2.campos_levantados.anticoagulante == "Sim"
    txt = ps.texto_resumo(c, [{"quem": "paciente", "texto": c["abertura"]}], r)
    assert "Faltou perguntar" in txt and "fictício" in txt


# ------------------------------------------------------------ o que mudaria a cor
def _demo(cid):
    d = json.loads((RAIZ / "exemplos" / "casos_demo.json").read_text(encoding="utf-8"))
    return next(c for c in d["casos"] if c["id"] == cid)


def test_contrafactual_sobe_com_negado_e_nao_citado():
    c = _demo("demo_amarelo")
    campos = cr.CamposRapidos.de_dict(c["perguntas_rapidas"])
    s = TRIADOR.sugerir(c["relato"], idade=c["idade"], campos=campos)
    texto = f"{c['relato']}\n{cr.frase(campos)}"
    r = contrafactual.calcular(s, texto, campos)
    if s.cor in ("amarelo", "verde", "azul"):
        lar = next(g for g in r["sobe"] if g["cor"] == "laranja")
        sit = {f["descricao"]: f["situacao"] for f in lar["fatores"]}
        assert sit["Febre associada ao quadro"] == "negado"           # "Sem inchaço e sem febre"
        assert sit["Dificuldade para abrir a boca (trismo)"] == "nao_citado"
        assert any(f["situacao"] == "respondido" for f in lar["fatores"])   # dor 6 -> "subir para 8"
    assert all(GRAV[g["cor"]] < GRAV[s.cor] for g in r["sobe"])     # só cores mais graves


def test_contrafactual_e_garantido_pelas_regras():
    """Se o fator aparecer no relato, a cor fica pelo menos naquela."""
    base = "Dente do fundo quebrou ontem comendo. Dor leve só com gelado."
    s = TRIADOR.sugerir(base)
    r = contrafactual.calcular(s, base)
    frases = {"Febre associada ao quadro": "Teve febre ontem.",
              "Dificuldade para abrir a boca (trismo)": "Não consegue abrir a boca.",
              "Dificuldade para respirar ou sinal de obstrução de via aérea": "Está com falta de ar."}
    for g in r["sobe"]:
        for f in g["fatores"]:
            if f["descricao"] in frases:
                s2 = TRIADOR.sugerir(f"{base} {frases[f['descricao']]}")
                assert GRAV[s2.cor] <= GRAV[g["cor"]], (f["descricao"], s2.cor)


def test_contrafactual_desce_quando_a_cor_vem_de_piso():
    texto = "Dente quebrou ontem comendo. Dor leve."
    campos = cr.CamposRapidos(dor=9)
    s = TRIADOR.sugerir(texto, campos=campos)
    assert s.cor == "laranja" or GRAV[s.cor] < GRAV["laranja"]
    r = contrafactual.calcular(s, f"{texto}\n{cr.frase(campos)}", campos)
    if s.cor == "laranja" and GRAV[s.cor_antes_regras] > GRAV["laranja"]:
        assert r["desce"] and r["desce"][0]["descricao"].startswith("Dor intensa")
    assert contrafactual.linhas_texto(r)


# ------------------------------------------------------------ confiança
def test_confianca_tem_nivel_e_motivos():
    s = TRIADOR.sugerir("dor")
    d = s.confianca_detalhe
    assert s.confianca == d["nivel"] == "baixa"
    assert d["chamar_professor"] and any("curto" in m["texto"] for m in d["motivos"])
    assert "chame o professor" in d["mensagem"]
    for c in EXEMPLO:
        s = TRIADOR.sugerir(c.texto())
        assert s.confianca in ("alta", "média", "baixa")
        assert (s.confianca == "alta") == (not s.confianca_detalhe["motivos"])


def test_cor_sugerida_nao_mudou():
    """A confiança e o contrafactual só explicam: a cor sugerida é a mesma de antes."""
    s = TRIADOR.sugerir(_demo("demo_vermelho")["relato"])
    assert s.cor == "vermelho" and s.alerta_vermelho and s.confianca_detalhe["chamar_professor"]
