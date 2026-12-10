"""
Conector da base de conhecimento da CamIA.

Camada de abstração entre o app e a fonte de conhecimento real da professora.
Hoje implementa um backend LOCAL (arquivos JSON em base_conhecimento/), mas a
interface KnowledgeConnector está pronta para ser implementada sobre um banco
de dados, API institucional, vetor store, etc. — sem alterar o app.

PRINCÍPIOS (do prompt de sistema, inegociáveis):
  • A base é EXCLUSIVAMENTE o material curado da professora.
  • A CamIA NUNCA fabrica informação. Item ausente -> retorna None e o app
    responde explicitamente que não está no material de referência.
  • Toda resposta carrega 'fonte' rastreável (memorial, ficha nº X, paper, etc.).
  • Contribuições de aluno só entram na base ATIVA após validação, com autoria
    preservada (campo 'autor' + 'validado_por').
"""

from __future__ import annotations
import json
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional

BASE_DIR = Path(__file__).parent
KB_DIR = BASE_DIR / "base_conhecimento"
KB_DIR.mkdir(exist_ok=True)

ITENS_FILE = KB_DIR / "itens.json"            # condutas validadas (base ativa)
CONTRIB_FILE = KB_DIR / "contribuicoes.json"  # área de alimentação dos alunos


# Selo de origem por tipo de fonte (rótulo, cor de fundo, cor do marcador/texto).
# "emoji" fica vazio por compatibilidade: a interface é sóbria, sem emojis.
# Usado pela UI para etiquetar visualmente CADA cola.
SELOS = {
    "memorial":  {"rotulo": "Professora · memorial", "emoji": "", "bg": "#EDF6F8", "fg": "#0B6F81"},
    "ficha":     {"rotulo": "Professora · ficha",    "emoji": "", "bg": "#EDF6F8", "fg": "#0B6F81"},
    "professora":{"rotulo": "Professora",            "emoji": "", "bg": "#EDF6F8", "fg": "#0B6F81"},
    "diretriz":  {"rotulo": "Diretriz clínica",      "emoji": "", "bg": "#EEF1F2", "fg": "#2E4A52"},
    "livro":     {"rotulo": "Livro-texto",           "emoji": "", "bg": "#EEF1F2", "fg": "#2E4A52"},
    "paper":     {"rotulo": "Artigo científico",     "emoji": "", "bg": "#EEF1F2", "fg": "#4A5A78"},
    "anotacao":  {"rotulo": "Anotação validada",     "emoji": "", "bg": "#F2F1EE", "fg": "#5E5A52"},
    "ia":        {"rotulo": "IA · não validada",     "emoji": "", "bg": "#F3EEF1", "fg": "#6E4B63"},
    "rag":       {"rotulo": "Documentos internos · com citação", "emoji": "", "bg": "#EDF6F8", "fg": "#0B6F81"},
}


def selo_de(tipo: str) -> dict:
    return SELOS.get(tipo, {"rotulo": tipo, "emoji": "", "bg": "#EEF1F2", "fg": "#3D5258"})


@dataclass
class ItemBase:
    chave: str            # passo do fluxo (ex.: "anamnese")
    detalhe: str          # resumo curto da "cola"
    fonte: str            # rastreabilidade obrigatória
    tipo: str = "memorial"        # memorial | ficha | paper | anotacao
    autor: str = "Profa responsavel"
    validado: bool = True         # só itens validados entram na base ativa
    validado_por: str = ""
    passos: list = None           # checklist acionável (subpassos do "como fazer")
    secoes: list = None           # cola RICA: [{"titulo": str, "itens": [str|{"termo","texto"}]}]
    citacoes: list = None         # RAG: [{"n","citacao","doc","pagina","caso_id","trecho"}]

    def __post_init__(self):
        if self.citacoes is None:
            self.citacoes = []
        if self.passos is None:
            self.passos = []
        if self.secoes is None:
            self.secoes = []

    def to_dict(self):
        return asdict(self)


class KnowledgeConnector:
    """Contrato que qualquer backend de conhecimento deve cumprir."""

    def buscar(self, chave: str) -> Optional[ItemBase]:
        raise NotImplementedError

    def listar_fontes(self) -> list[dict]:
        raise NotImplementedError

    def adicionar_contribuicao(self, item: ItemBase) -> None:
        raise NotImplementedError

    def listar_contribuicoes(self) -> list[dict]:
        raise NotImplementedError

    def validar_contribuicao(self, indice: int, validado_por: str) -> None:
        raise NotImplementedError


class LocalJSONConnector(KnowledgeConnector):
    def __init__(self):
        self._seed_se_vazio()

    def _load(self, path: Path) -> list[dict]:
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _save(self, path: Path, data: list[dict]) -> None:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def buscar(self, chave: str) -> Optional[ItemBase]:
        for d in self._load(ITENS_FILE):
            if d.get("chave") == chave and d.get("validado", False):
                return ItemBase(**d)
        return None

    def buscar_todas(self, chave: str) -> list[ItemBase]:
        """Retorna TODAS as colas validadas para o passo (várias fontes).
        Ordena por prioridade de origem: professora > diretriz/livro > paper > anotacao.
        """
        prioridade = {"professora": 0, "memorial": 0, "ficha": 1, "diretriz": 2,
                      "livro": 3, "paper": 4, "anotacao": 5}
        itens = [ItemBase(**d) for d in self._load(ITENS_FILE)
                 if d.get("chave") == chave and d.get("validado", False)]
        itens.sort(key=lambda it: prioridade.get(it.tipo, 9))
        return itens

    def listar_fontes(self) -> list[dict]:
        vistos, fontes = set(), []
        for d in self._load(ITENS_FILE):
            chave = (d.get("tipo"), d.get("fonte"))
            if chave not in vistos:
                vistos.add(chave)
                fontes.append({"tipo": d.get("tipo"), "fonte": d.get("fonte"),
                               "autor": d.get("autor")})
        return fontes

    def adicionar_contribuicao(self, item: ItemBase) -> None:
        item.validado = False
        data = self._load(CONTRIB_FILE)
        data.append(item.to_dict())
        self._save(CONTRIB_FILE, data)

    def listar_contribuicoes(self) -> list[dict]:
        return self._load(CONTRIB_FILE)

    def validar_contribuicao(self, indice: int, validado_por: str) -> None:
        contribs = self._load(CONTRIB_FILE)
        if 0 <= indice < len(contribs):
            item = contribs.pop(indice)
            item["validado"] = True
            item["validado_por"] = validado_por
            ativos = self._load(ITENS_FILE)
            ativos.append(item)
            self._save(ITENS_FILE, ativos)
            self._save(CONTRIB_FILE, contribs)

    def _seed_se_vazio(self):
        if self._load(ITENS_FILE):
            return
        seed = [
            ItemBase("recepcao",
                     "Confirme nome completo, idade e responsavel (se menor). "
                     "Registre o motivo nas palavras do paciente. Cheque se eh a primeira visita.",
                     "Memorial - Secao 'Acolhimento em emergencia'", "memorial",
                     passos=[
                         "Cumprimente e confirme nome completo e idade",
                         "Se menor, confirme presenca do responsavel",
                         "Pergunte e anote a queixa nas palavras do paciente",
                         "Verifique se eh primeira visita ou retorno",
                     ]),
            ItemBase("anamnese",
                     "Use perguntas fechadas para alergias e medicacoes de uso continuo; "
                     "pergunte explicitamente sobre anticoagulantes, bifosfonatos e gestacao.",
                     "Ficha de atendimento no 14", "ficha",
                     passos=[
                         "Pergunte sobre alergias (principalmente a anestesicos e penicilina)",
                         "Liste medicacoes de uso continuo",
                         "Pergunte sobre anticoagulantes e bifosfonatos",
                         "Confirme possibilidade de gestacao",
                         "Registre comorbidades e habitos (fumo, alcool)",
                     ]),
            ItemBase("risco",
                     "Afira PA quando houver historico cardiovascular; classifique ASA. "
                     "Diante de risco sistemico, suspenda e acione supervisao.",
                     "Memorial - 'Avaliacao de risco ASA'", "memorial",
                     passos=[
                         "Afira a pressao arterial se houver historico cardiovascular",
                         "Classifique o paciente em ASA I a IV",
                         "Avalie se ha contraindicacao ao procedimento",
                         "Em risco sistemico, pare e acione o supervisor",
                     ]),
            ItemBase("exame_clinico",
                     "Percussao vertical/horizontal para diferenciar origem pulpar x periodontal; "
                     "teste mobilidade em graus.",
                     "Anotacao validada (aluno A.)", "anotacao",
                     autor="Aluno A.", validado_por="Profa responsavel",
                     passos=[
                         "Inspecao extraoral (assimetria, edema, linfonodos)",
                         "Inspecao intraoral (mucosa, gengiva, dente afetado)",
                         "Palpacao da regiao",
                         "Percussao vertical e horizontal",
                         "Teste de mobilidade dental em graus",
                     ]),
            ItemBase("biosseguranca",
                     "Sequencia de paramentacao e isolamento absoluto quando indicado; "
                     "confira anestesico e dose conforme orientacao do supervisor.",
                     "Ficha de atendimento no 22", "ficha",
                     passos=[
                         "Higienize as maos e paramente-se (EPI completo)",
                         "Faca anti-sepsia do campo",
                         "Instale isolamento absoluto quando indicado",
                         "Confira anestesico e dose com o supervisor antes de aplicar",
                     ]),
            # --- Fontes ADICIONAIS (curadas/validadas) para o mesmo passo ---
            ItemBase("anamnese",
                     "Diretriz recomenda registro estruturado de alergias e revisao "
                     "sistematica por aparelhos antes de qualquer procedimento de emergencia.",
                     "Diretriz de Atendimento de Urgencia em Odontologia (2023)", "diretriz",
                     autor="Sociedade de Odontologia",
                     passos=[
                         "Aplique revisao sistematica por aparelhos",
                         "Registre alergias em campo estruturado e destacado",
                     ]),
            ItemBase("risco",
                     "Livro-texto: classificacao ASA e ajustes de conduta conforme "
                     "comprometimento sistemico; pacientes ASA III+ exigem cautela redobrada.",
                     "Malamed, Emergencias Medicas no Consultorio Odontologico", "livro",
                     autor="Stanley F. Malamed",
                     passos=[
                         "Releia os criterios de cada classe ASA",
                         "Para ASA III ou IV, alinhe a conduta com o supervisor",
                     ]),
            # --- COLA RICA estruturada em secoes (modelo do video) ---
            ItemBase("hipotese",
                     "Para formular a hipotese diagnostica de uma dor dental, organize "
                     "historia, exame, hipoteses possiveis e pontos de atencao.",
                     "Memorial - 'Raciocinio diagnostico em emergencia'", "memorial",
                     secoes=[
                        {"titulo": "Historia Clinica", "itens": [
                            "Pergunte sobre a intensidade da dor (leve, moderada, intensa)",
                            "Pergunte quando a dor comecou e o que a aumenta ou diminui (mastigar, frio, calor)",
                        ]},
                        {"titulo": "Exame Clinico", "itens": [
                            "Avalie caries, fraturas ou alteracoes na gengiva ao redor do dente",
                            "Verifique sensibilidade a percussao e palpacao",
                        ]},
                        {"titulo": "Possiveis Hipoteses", "itens": [
                            {"termo": "Carie dentaria", "texto": "dor causada pela destruicao do esmalte"},
                            {"termo": "Pulpite", "texto": "inflamacao da polpa, pode causar dor intensa"},
                            {"termo": "Abscesso dentario", "texto": "infeccao com dor aguda e inchaco"},
                            {"termo": "Dente impactado", "texto": "casos raros de erupcao dificultada"},
                        ]},
                        {"titulo": "Checklist", "itens": [
                            "Verifique se ha caries visiveis",
                            "Confirme a integridade do dente (sem fraturas)",
                            "Veja se ha sinais de infeccao (inchaco, pus)",
                        ]},
                        {"titulo": "Pontos de Atencao", "itens": [
                            "A dor pode ser referida de outras areas",
                            "Considere o historico medico (alergias, tratamentos previos)",
                        ]},
                     ]),
        ]
        self._save(ITENS_FILE, [i.to_dict() for i in seed])
        if not CONTRIB_FILE.exists():
            self._save(CONTRIB_FILE, [])


class RAGConnector(KnowledgeConnector):
    """
    Backend RAG LOCAL: responde a partir dos PDFs internos + CSVs de casos,
    com LLM open source rodando na própria máquina (ver rag_answer.py).

    • buscar_todas(chave, contexto) gera UMA cola ancorada por passo, com as
      citações (documento/página ou caso) no campo 'fonte'. Sem evidência
      → lista vazia → o app mostra "não está no material, chame o supervisor".
    • As contribuições de alunos continuam no fluxo de validação do JSON.
    """

    # Pergunta que a CamIA faz à base para cada passo do fluxo.
    CONSULTAS = {
        "recepcao": "Como acolher e identificar o paciente na urgência odontológica?",
        "anamnese": "O que perguntar na anamnese de urgência odontológica (alergias, medicações, anticoagulantes, gestação)?",
        "risco": "Como classificar a urgência do caso (classificação por cores) e avaliar risco sistêmico, sinais vitais e classificação ASA?",
        "exame_clinico": "Como fazer o exame clínico extra e intraoral na urgência odontológica?",
        "exames_complementares": "Quais exames complementares e testes de vitalidade pulpar são indicados?",
        "hipotese": "Quais hipóteses diagnósticas considerar e como diferenciá-las?",
        "plano": "Qual a conduta de urgência indicada?",
        "consentimento": "Como explicar o procedimento e obter consentimento do paciente?",
        "biosseguranca": "Quais cuidados de biossegurança, paramentação e anestesia?",
        "execucao": "Como executar o procedimento de urgência passo a passo?",
        "pos_operatorio": "Quais orientações pós-operatórias e sinais de alerta?",
        "registro": "Como registrar em prontuário e quando encaminhar?",
    }

    def __init__(self):
        self._json = LocalJSONConnector()
        self._cache: dict = {}

    def responder(self, pergunta: str, contexto: str = "") -> dict:
        from rag_answer import responder
        chave = (pergunta, contexto)
        if chave not in self._cache:
            self._cache[chave] = responder(pergunta, contexto_caso=contexto)
        return self._cache[chave]

    def buscar_todas(self, chave: str, contexto: str = "") -> list[ItemBase]:
        import config
        itens = self._json.buscar_todas(chave) if config.INCLUIR_JSON else []
        pergunta = self.CONSULTAS.get(chave, chave)
        r = self.responder(pergunta, contexto)
        if not r["recusou"]:
            fontes = "; ".join(f"[{c['n']}] {c['citacao']}" for c in r["citacoes"])
            itens.append(ItemBase(chave=chave, detalhe=r["resposta"], fonte=fontes,
                                  tipo="rag", autor=r["modelo"] if r["modo"] == "llm" else "trechos literais",
                                  validado=True, validado_por="base interna indexada",
                                  citacoes=r["citacoes"]))
        return itens

    def buscar(self, chave: str) -> Optional[ItemBase]:
        itens = self.buscar_todas(chave)
        return itens[0] if itens else None

    def listar_fontes(self) -> list[dict]:
        from rag_index import indice_global
        ind = indice_global()
        if ind is None:
            return []
        return [{"tipo": {"caso": "caso", "curado": "curado"}.get(f["tipo"], "documento"),
                 "fonte": f"{f['titulo']} ({f['trechos']} trechos)",
                 "autor": f["validado_por"] or "—"} for f in ind.fontes()]

    def adicionar_contribuicao(self, item: ItemBase) -> None:
        self._json.adicionar_contribuicao(item)

    def listar_contribuicoes(self) -> list[dict]:
        return self._json.listar_contribuicoes()

    def validar_contribuicao(self, indice: int, validado_por: str) -> None:
        self._json.validar_contribuicao(indice, validado_por)

    def limpar_cache(self):
        self._cache.clear()


# Troca de backend sem mexer no app: RAG local por padrão;
# CAMIA_KB=json volta ao comportamento antigo da PoC.
import os as _os
connector: KnowledgeConnector = (LocalJSONConnector() if _os.environ.get("CAMIA_KB") == "json"
                                 else RAGConnector())
