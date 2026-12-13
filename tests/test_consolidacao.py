"""Ciclo completo com dados fictícios: pasta de anamneses -> fila -> box ->
encerrar -> pasta de treino -> checkout -> retreino -> zerar; e o Dentinho
respondendo números do banco."""

import datetime as dt
import json
import shutil
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import ajuda  # noqa: E402
import atendimento as at  # noqa: E402
import base_casos as bc  # noqa: E402
import consolidacao as cons  # noqa: E402
import consultas  # noqa: E402
import fila  # noqa: E402
import pastas  # noqa: E402
import triagem  # noqa: E402

FIX = RAIZ / "tests" / "fixtures"


def _sug(cor="amarelo"):
    probs = {c: (0.8 if c == cor else 0.05) for c in triagem.CORES}
    return triagem.Sugestao(cor=cor, probs=probs, confianca="alta", sinais=[], alerta_vermelho=False, similares=[],
                            justificativa="teste", metodo="teste", escalado_de=None, cor_modelo=cor,
                            cor_antes_regras=cor)


class TriadorFalso:
    def sugerir(self, texto, **kw):
        return _sug("amarelo")


@pytest.fixture
def con(tmp_path, monkeypatch):
    dados = tmp_path / "dados_triagem"
    dados.mkdir()
    shutil.copy(RAIZ / "exemplos" / "casos_triagem_exemplo.csv", dados / "casos.csv")
    monkeypatch.setattr(triagem, "DADOS_DIR", dados)
    monkeypatch.setattr(triagem, "CONFIRMACOES", dados / "confirmacoes.csv")
    monkeypatch.setattr(bc, "DB", dados / "base_casos.sqlite")
    monkeypatch.setattr(bc, "_iniciado", set())
    monkeypatch.setattr(pastas, "ARQUIVO", tmp_path / "camia_pastas.json")
    c = cons.conectar(bc.conectar())
    bc.definir_ajuste(c, "carencia_dias", 0)
    bc.definir_ajuste(c, "fracao_teste", 0)
    return c


_N = [0]


def _atender(con, cor_box=None, motivo="ao exame, edema endurecido", meds=("Dipirona",), nome="Ana", box=2):
    _N[0] += 1
    q = f"Dor forte no dente de trás há {_N[0]} dias"      # casos diferentes (senão vira 'possível repetição')
    t = fila.adicionar(_sug("amarelo"), relato=q, origem="recepcao", queixa=q, idade=30, con=con)
    t = fila.chamar(t.id, box, con)
    fila.definir_clinico(t.id, nome, con)
    if cor_box:
        fila.reclassificar(t.id, cor_box, motivo, box, con)
    else:
        fila.confirmar(t.id, box, con)
    t = fila.iniciar(t.id, box, con)
    a = at.abrir(at.Atendimento(caso_codigo=t.caso_codigo, cor_triagem=t.cor, medicamentos=list(meds)), con)
    fila.ligar_atendimento(t.id, a.codigo, con)
    at.salvar(a, finalizar=True, con=con)
    return fila.encerrar(t.id, "finalizado", box, con)


def test_pasta_de_anamneses_entra_na_fila_sozinha_e_repetido_nao_duplica(con):
    pasta = pastas.obter("anamneses")
    pasta.mkdir(parents=True)
    shutil.copy(FIX / "anamnese_sintetica.pdf", pasta / "a.pdf")
    shutil.copy(FIX / "anamnese_sintetica.pdf", pasta / "mesmo_pdf_outro_nome.pdf")
    (pasta / "quebrado.pdf").write_bytes(b"isto nao e um pdf")
    r = fila.ler_pasta_anamneses(TriadorFalso(), con=con)
    assert len(r["novos"]) == 1 and len(r["repetidos"]) == 1 and len(r["problemas"]) == 1
    assert len(fila.fila_ordenada(con)) == 1
    assert not pastas.pdfs(pasta)
    assert len(pastas.pdfs(pasta / "lidos")) == 1
    nomes = {p.name for p in pastas.pdfs(pasta / "com_problema")}
    assert "quebrado.pdf" in nomes and any(n.startswith("REPETIDO") for n in nomes)
    # a simulação lê os PDFs da mesma pasta, sem mover
    assert len(fila.fontes_simulacao()["pdfs"]) == 1


def test_encerrar_consolida_tudo_na_pasta_de_treino(con):
    t = _atender(con, cor_box="laranja", meds=("Dipirona", "Amoxicilina"))
    arqs = list(pastas.obter("treino").glob("*.json"))
    assert len(arqs) == 1
    reg = json.loads(arqs[0].read_text(encoding="utf-8"))
    assert reg["triagem_ia"]["cor_na_fila"] == "amarelo"
    assert reg["ajuste_box"]["cor_final"] == "laranja" and reg["ajuste_box"]["reclassificacoes"][0]["motivo"]
    assert reg["atendimento"]["medicamentos"] == ["Dipirona", "Amoxicilina"]
    assert reg["clinico"] == "Ana" and reg["caso_codigo"] == t.caso_codigo
    # sem checkout, a cor do estagiário não treina
    caso = next(d for d in bc.listar(con) if d["codigo"] == t.caso_codigo)
    assert caso["status"] == "sem_rotulo" and caso["cor"] == "laranja"
    al = cons.alerta(con)
    assert al["novos"] == 1 and al["sem_checkout"] == 1 and al["elegiveis"] == 0


def test_simulacao_nao_vai_para_o_treino(con):
    t = fila.adicionar(_sug(), relato="fictício", origem="simulacao", simulacao=True, con=con)
    fila.chamar(t.id, 2, con)
    fila.iniciar(t.id, 2, con)
    fila.encerrar(t.id, "finalizado", 2, con)
    assert not pastas.obter("treino").exists() or not list(pastas.obter("treino").glob("*.json"))


def test_checkout_em_lote_e_corrigir_entram_no_treino(con):
    a = _atender(con)
    b = _atender(con, cor_box="verde", motivo="dor leve ao exame", nome="Bruno")
    pend = cons.lista_checkout(con)
    assert {d["ticket_id"] for d in pend} == {a.id, b.id}
    assert cons.aprovar([a.id], con) == 1
    cons.corrigir(b.id, "amarelo", con=con)
    assert cons.lista_checkout(con) == []
    plano = bc.plano_retreino(con)
    assert {d["codigo"]: d["cor"] for d in plano["novos"]} == {a.caso_codigo: "amarelo", b.caso_codigo: "amarelo"}
    div = cons.divergencias(con)
    assert div["n"] == 2 and div["estagiario"]["iguais"] == 1 and div["estagiario"]["abaixo"] == 1
    des = {x["clinico"]: x for x in cons.desempenho(con)}
    assert des["Ana"]["concordancia"] == 1 and des["Bruno"]["subtriagem"] == 1
    res = bc.retreinar(con)
    assert res["criada"] == 2
    assert not list(pastas.obter("treino").glob("*.json"))
    assert len(list((pastas.obter("treino") / "versao_2").glob("*.json"))) == 2
    assert cons.alerta(con)["novos"] == 0


def test_zerar_volta_a_versao_1_com_backup(con):
    n1 = len(bc.casos_do_modelo(con))
    a = _atender(con)
    cons.aprovar([a.id], con)
    bc.retreinar(con)
    assert bc.versao_ativa(con) == 2
    res = cons.zerar(con)
    assert Path(res["backup"]).exists() and res["arquivos_guardados"] == 1
    assert bc.versao_ativa(con) == 1 and len(bc.casos_do_modelo(con)) == n1
    assert bc.resumo(con)["total"] == n1
    for tabela in ("fila", "atendimentos", "consolidados", "fila_reclassificacoes"):
        assert con.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0] == 0
    assert not list(pastas.obter("treino").rglob("*.json"))


# ------------------------------------------------------------------ Dentinho com dados
def test_dentinho_conta_no_banco(con):
    _atender(con, box=2)
    _atender(con, box=3)
    _atender(con, box=3, cor_box="laranja", meds=("Ibuprofeno",))
    r = consultas.responder("Qual box está sendo mais usado?", usar_llm=False, con=con)
    assert "Box 3" in r.texto and "2 de 3" in r.texto and "fila" in r.fonte
    r = consultas.responder("Quantos atendimentos fizemos hoje?", usar_llm=False, con=con)
    assert "**3**" in r.texto and "hoje" in r.texto
    r = consultas.responder("Qual a classificação dos casos por cor?", usar_llm=False, con=con)
    assert "Amarelo: 2" in r.texto and "Laranja: 1" in r.texto
    r = consultas.responder("Qual o tempo médio de atendimento?", usar_llm=False, con=con)
    assert "Tempo médio de atendimento" in r.texto
    r = consultas.responder("Qual o medicamento mais usado?", usar_llm=False, con=con)
    assert "Dipirona" in r.texto and "2 de 3" in r.texto
    r = consultas.responder("Quantas reclassificações tivemos?", usar_llm=False, con=con)
    assert "**1**" in r.texto


def test_dentinho_periodos():
    hoje = dt.date(2026, 12, 13)   # domingo
    p = consultas.plano_por_palavras("quantos atendimentos na semana passada?", hoje)
    assert (p.inicio, p.fim) == (dt.date(2026, 11, 30), dt.date(2026, 12, 6))
    p = consultas.plano_por_palavras("atendimentos em novembro por box", hoje)
    assert (p.inicio, p.fim, p.agrupar) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30), "box")
    p = consultas.plano_por_palavras("espera média dos laranjas nos últimos 7 dias", hoje)
    assert p.metrica == "espera" and p.cor == "laranja" and p.inicio == dt.date(2026, 12, 7)
    p = consultas.plano_por_palavras("quantos pacientes de 01/12 a 10/12?", hoje)
    assert (p.inicio, p.fim) == (dt.date(2026, 12, 1), dt.date(2026, 12, 10))


def test_dentinho_plano_da_ia_e_conferido(con):
    def chat_bom(sistema, usuario, **kw):
        return '{"metrica": "atendimentos", "agrupar": "box", "inicio": null, "fim": null, "cor": null, "box": null}'

    def chat_ruim(sistema, usuario, **kw):
        return '{"metrica": "DROP TABLE fila", "agrupar": "nome_do_paciente"}'
    _atender(con, box=4)
    r = consultas.responder("me diz onde trabalhamos mais", usar_llm=True, chat=chat_bom, con=con)
    assert "Box 4" in r.texto and r.plano.por == "llm"
    r = consultas.responder("quantos atendimentos?", usar_llm=True, chat=chat_ruim, con=con)
    assert r.plano.por == "palavras" and "**1**" in r.texto


def test_dentinho_nao_fala_de_paciente_especifico():
    assert consultas.sobre_individuo("quanto tempo esperou o paciente P003?")
    r = consultas.responder("qual o tempo médio do paciente P003?", usar_llm=False)
    assert r.texto == consultas.RECUSA_INDIVIDUO


def test_ajuda_manda_pergunta_de_dados_para_o_banco(con):
    _atender(con)
    r = ajuda.responder("Quantos atendimentos fizemos esta semana?", usar_llm=False)
    assert r.tipo == "dados" and "**1**" in r.texto
    # pergunta de uso continua indo para o manual; remédio para um paciente continua recusado
    assert ajuda.responder("Como funciona a fila?", usar_llm=False).tipo == "manual"
    assert ajuda.responder("Qual antibiótico eu dou para esse paciente?", usar_llm=False).tipo == "clinica"


def test_equipe_cadastrada_sem_nome_repetido(con):
    fila.cadastrar("Ana  Souza", con=con)
    with pytest.raises(fila.FilaErro):
        fila.cadastrar("ana souza", con=con)          # mesma pessoa, outra grafia de maiúsculas
    fila.cadastrar("Profa. Teste", "professor", con=con)
    assert fila.clinicos(con) == ["Ana Souza", "Profa. Teste"]
    m = next(x for x in fila.equipe(con) if x["nome"] == "Ana Souza")
    fila.desativar(m["id"], con)
    assert fila.clinicos(con) == ["Profa. Teste"]
    fila.cadastrar("Ana Souza", con=con)               # volta para a lista
    assert "Ana Souza" in fila.clinicos(con)
