"""
Reescrita assistida por IA — agora com LLM OPEN SOURCE LOCAL (llm_local.py).

A CamIA pega o texto cru que o aluno escreveu e produz uma DOCUMENTACAO
clinica bem redigida para o relatorio final — sem inventar fatos, apenas
organizando, corrigindo e dando forma profissional ao que o aluno relatou.

Princípios:
  • Não inventa condutas, dosagens nem achados. Só reescreve o que foi dado.
  • Se o LLM local não estiver rodando, devolve o texto original / resumo
    simples — o app nunca quebra por causa disso.
  • Nenhum dado sai da máquina (sem API de nuvem).

Config: ver config.py (CAMIA_LLM_MODEL, CAMIA_LLM_URL, CAMIA_LLM_BACKEND).
"""

from __future__ import annotations
import llm_local

MODELO = llm_local.descricao()


def ia_disponivel() -> bool:
    return llm_local.disponivel()


def _chamar(prompt_sistema: str, conteudo: str, max_tokens: int = 1200) -> str:
    return llm_local.chat(prompt_sistema, conteudo, max_tokens=max_tokens, temperatura=0.1)


# --------------------------------------------------------------------------
# Reescrita de um trecho (uma conduta de passo, uma anamnese, etc.)
# --------------------------------------------------------------------------
_SISTEMA_DOC = (
    "Voce e um assistente de redacao clinica em odontologia. Receba anotacoes "
    "cruas e informais de um estagiario e reescreva em portugues claro, conciso "
    "e profissional, em prontuario. REGRAS RIGIDAS: nao invente fatos, achados, "
    "dosagens ou condutas que nao estejam nas anotacoes; nao adicione diagnostico "
    "novo; preserve todos os dados objetivos (numeros, nomes de medicamentos). "
    "Apenas organize, corrija gramatica e de forma profissional. Se a anotacao "
    "estiver vazia, responda exatamente 'Sem registro.'"
)


def redigir_trecho(texto_cru: str) -> str:
    """Reescreve um trecho. Sem IA disponivel, devolve o texto original."""
    if not texto_cru or not texto_cru.strip():
        return ""
    if not ia_disponivel():
        return texto_cru.strip()
    try:
        return _chamar(_SISTEMA_DOC,
                       f"Anotacoes do estagiario:\n\n{texto_cru.strip()}",
                       max_tokens=600)
    except Exception:
        return texto_cru.strip()  # fallback: nunca quebra


# --------------------------------------------------------------------------
# Geração da documentação final do caso (resumo coeso)
# --------------------------------------------------------------------------
_SISTEMA_RELATORIO = (
    "Voce e um assistente de documentacao clinica em odontologia. A partir dos "
    "dados estruturados de um atendimento (anamnese, passos executados, notas e "
    "aprendizado do aluno), redija um RESUMO CLINICO coeso e profissional do "
    "caso, em portugues, com 2 a 4 paragrafos. REGRAS RIGIDAS: use somente as "
    "informacoes fornecidas; nao invente achados, condutas, dosagens ou "
    "diagnosticos; nao feche diagnostico definitivo (e material educacional sob "
    "supervisao). Escreva em terceira pessoa, tom de prontuario."
)


def redigir_resumo_caso(dados: dict) -> str:
    """Gera um resumo clinico coeso do caso. Fallback: monta um resumo simples local."""
    if not ia_disponivel():
        return _resumo_local(dados)
    try:
        a = dados.get("anamnese", {})
        passos = dados.get("passos_feitos", {})
        linhas_passos = []
        for k in sorted(passos.keys(), key=lambda x: int(x)):
            p = passos[k]
            linhas_passos.append(f"- {p.get('titulo','')}: {p.get('conduta','') or 'sem registro'}")
        notas = "; ".join(n.get("texto", "") for n in dados.get("notas", []))
        conteudo = (
            f"Paciente: {dados.get('paciente','')}\n"
            f"Queixa: {a.get('queixa','')}\n"
            f"Historico: {a.get('historico','')}\n"
            f"Sinais/sintomas: {a.get('sinais','')}\n"
            f"Alergias: {a.get('alergias','')}\n"
            f"Medicacoes: {a.get('medicacoes','')}\n"
            f"Comorbidades: {a.get('comorbidades','')}\n\n"
            f"Passos executados:\n" + "\n".join(linhas_passos) + "\n\n"
            f"Notas: {notas}\n"
            f"Aprendizado relatado: {dados.get('aprendizado','')}"
        )
        return _chamar(_SISTEMA_RELATORIO, conteudo, max_tokens=900)
    except Exception:
        return _resumo_local(dados)


def _resumo_local(dados: dict) -> str:
    """Resumo simples sem IA (concatena os dados de forma legivel)."""
    a = dados.get("anamnese", {})
    partes = []
    if a.get("queixa"):
        partes.append(f"Paciente apresentou queixa de {a['queixa'].lower()}.")
    if a.get("historico"):
        partes.append(f"Historico relevante: {a['historico']}.")
    if a.get("alergias"):
        partes.append(f"Alergias: {a['alergias']}.")
    n = len(dados.get("passos_feitos", {}))
    if n:
        partes.append(f"Foram conduzidos {n} passo(s) do fluxo de atendimento.")
    return " ".join(partes) or "Sem dados suficientes para resumo."
