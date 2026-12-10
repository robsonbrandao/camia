"""
Resposta ANCORADA: o LLM local só pode usar os trechos recuperados.

Garantias (em camadas, porque nenhuma sozinha basta):
  1. Portão de evidência na busca: sem trecho acima do limiar → recusa,
     sem nem chamar o modelo.
  2. Prompt de sistema rígido: só os trechos, citação [n] obrigatória,
     palavra-código SEM_EVIDENCIA quando não houver base.
  3. Verificação pós-geração: resposta sem citação válida → recusa.
     Citações a trechos inexistentes são removidas e registradas.
  4. Modo sem LLM: se o modelo não estiver rodando, devolve os trechos
     literais (extrativo). Nunca quebra, nunca inventa.

Tudo que acontece fica num registro auditável (consulta, trechos, resposta).
"""

from __future__ import annotations
import re
import datetime as dt

import config
import llm_local
import persona
from rag_index import indice_global

RECUSA = persona.recusa(
    "Não encontrei isso nos documentos internos nem nos casos da base. "
    "Consulte o supervisor presencial antes de prosseguir. "
    "A CamIA não responde fora do material de referência.")

# Persona primeiro (tom), regras por último (prevalecem sobre a persona).
SISTEMA = persona.bloco_prompt() + """

Você é assistente de apoio a estagiários em atendimento de urgência odontológica.
REGRAS INEGOCIÁVEIS (valem acima da persona):
1. Use EXCLUSIVAMENTE as informações dos TRECHOS fornecidos. Não use conhecimento próprio, nem para completar.
2. Toda frase com conteúdo clínico termina com a citação do trecho entre colchetes, ex.: [2] ou [1][3].
3. Se os trechos não respondem à pergunta, responda exatamente: SEM_EVIDENCIA
4. Nunca invente doses, fármacos, condutas, números ou nomes que não estejam literalmente nos trechos.
5. Se os trechos divergirem entre si, diga que divergem e cite cada um.
6. Trechos de CASOS são exemplos do que já foi feito em pacientes reais anonimizados, não protocolo: deixe isso claro.
7. Não feche diagnóstico; o estagiário decide com o supervisor.
8. Responda em português do Brasil, de forma curta e prática (no máximo 8 linhas ou tópicos).
9. A persona nunca justifica uma informação: se não está nos TRECHOS, não entra na resposta."""


def _montar_contexto(trechos: list[dict]) -> str:
    blocos = []
    for n, t in enumerate(trechos, start=1):
        rotulo = "CASO" if t["tipo_fonte"] == "caso" else "DOCUMENTO"
        blocos.append(f"[{n}] ({rotulo} — {t['citacao']})\n{t['texto']}")
    return "\n\n".join(blocos)


_CIT = re.compile(r"\[(\d+)\]")


def _verificar(resposta: str, n_trechos: int) -> tuple[str, list[int], list[int]]:
    usadas = [int(x) for x in _CIT.findall(resposta)]
    validas = sorted({u for u in usadas if 1 <= u <= n_trechos})
    invalidas = sorted({u for u in usadas if not 1 <= u <= n_trechos})
    for u in invalidas:
        resposta = resposta.replace(f"[{u}]", "")
    return resposta.strip(), validas, invalidas


def responder(pergunta: str, contexto_caso: str = "", k: int | None = None,
              usar_llm: bool = True) -> dict:
    """
    Retorna {resposta, recusou, modo, citacoes:[...], trechos:[...], registro:{...}}
    modo ∈ {"llm", "extrativo", "sem_indice", "sem_evidencia"}
    """
    agora = dt.datetime.now().isoformat(timespec="seconds")
    base = {"pergunta": pergunta, "em": agora, "modelo": llm_local.descricao(),
            "embedder": config.EMBED_MODEL if config.EMBED_BACKEND != "hash" else "hash"}

    ind = indice_global()
    if ind is None or not ind.trechos:
        return {**base, "resposta": "A base ainda não foi indexada. Rode `python ingest.py`.",
                "recusou": True, "modo": "sem_indice", "citacoes": [], "trechos": []}

    consulta = pergunta if not contexto_caso else f"{pergunta}\nContexto: {contexto_caso}"
    trechos = ind.buscar(consulta, k=k)
    if not trechos:
        return {**base, "resposta": RECUSA, "recusou": True, "modo": "sem_evidencia",
                "citacoes": [], "trechos": []}

    if not (usar_llm and llm_local.disponivel()):
        linhas = [f"[{n}] {t['texto'][:500]}{'…' if len(t['texto']) > 500 else ''}"
                  for n, t in enumerate(trechos[:3], start=1)]
        return {**base, "resposta": "Trechos mais relevantes do material (modo sem LLM):\n\n"
                + "\n\n".join(linhas), "recusou": False, "modo": "extrativo",
                "citacoes": _citacoes(trechos[:3], [1, 2, 3]), "trechos": trechos}

    usuario = (f"TRECHOS:\n{_montar_contexto(trechos)}\n\n"
               + (f"CONTEXTO DO ATENDIMENTO (não é fonte, só orienta a busca): {contexto_caso}\n\n"
                  if contexto_caso else "")
               + f"PERGUNTA DO ESTAGIÁRIO: {pergunta}")
    try:
        bruta = llm_local.chat(SISTEMA, usuario, max_tokens=700)
    except llm_local.LLMIndisponivel as e:
        return {**base, "resposta": f"LLM local indisponível ({e}).", "recusou": True,
                "modo": "erro", "citacoes": [], "trechos": trechos}

    if "SEM_EVIDENCIA" in bruta.upper().replace(" ", "_"):
        return {**base, "resposta": RECUSA, "recusou": True, "modo": "sem_evidencia",
                "citacoes": [], "trechos": trechos, "bruta": bruta}

    resposta, validas, invalidas = _verificar(bruta, len(trechos))
    if not validas:
        return {**base, "resposta": RECUSA, "recusou": True, "modo": "sem_citacao",
                "citacoes": [], "trechos": trechos, "bruta": bruta}

    return {**base, "resposta": resposta, "recusou": False, "modo": "llm",
            "citacoes": _citacoes(trechos, validas), "citacoes_invalidas": invalidas,
            "trechos": trechos, "bruta": bruta}


def _citacoes(trechos: list[dict], numeros: list[int]) -> list[dict]:
    out = []
    for n in numeros:
        if 1 <= n <= len(trechos):
            t = trechos[n - 1]
            out.append({"n": n, "citacao": t["citacao"], "doc": t["doc"],
                        "pagina": t.get("pagina"), "caso_id": t.get("caso_id"),
                        "tipo": t["tipo_fonte"], "sim": round(t["sim"], 3),
                        "trecho": t["texto"]})
    return out
