"""
Grau de confiança da sugestão de cor (alta, média ou baixa), com os motivos.

Não é a "chance de acerto". É um aviso de quando a evidência é fraca ou
contraditória, para o estagiário chamar o professor:

  forte (qualquer um deixa a confiança BAIXA)
    - as partes da CamIA discordam em 2 níveis ou mais: o voto dos casos
      parecidos, o classificador e, se ligado, o LLM local
    - a cor mais provável tem pouca força (probabilidade menor que 35%)
    - o relato é muito curto (menos de 6 palavras de conteúdo)
  leve (deixa a confiança MÉDIA)
    - as partes discordam em 1 nível
    - probabilidade entre 35% e 50%
    - os 5 casos mais parecidos têm 4 ou 5 cores diferentes
    - relato curto (menos de 10 palavras)
    - a cor subiu por dúvida ("na dúvida, a mais grave")

O que os 50 casos mostram (validação cruzada, sem embeddings nem LLM): a
confiança baixa junta os erros GRANDES (só o relato: 38% erram por 2 níveis
ou mais, contra 5% na alta), mas não prevê o erro de 1 nível entre Verde e Amarelo.
python avaliar_triagem.py mostra a tabela por nível de confiança.

Os limiares ficam em conhecimento/confianca.json (PROPOSTA a validar pela
professora). Sinal de emergência continua mandando chamar o supervisor
agora, qualquer que seja a confiança.
"""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import config

ARQUIVO = config.CONHECIMENTO_DIR / "confianca.json"
CORES = ["vermelho", "laranja", "amarelo", "verde", "azul"]
GRAV = {c: i for i, c in enumerate(CORES)}
ROTULO = {c: c.capitalize() for c in CORES}


@lru_cache(maxsize=1)
def dados() -> dict:
    return json.loads(Path(ARQUIVO).read_text(encoding="utf-8"))


def selo(nome_professora: str = "") -> str:
    d = dados()
    if str(d.get("validado_por", "")).strip():
        return f"validado por {d['validado_por']}"
    return f"proposta a validar pela {nome_professora.strip() or 'professora responsável'}"


def _contagem(cores: list[str]) -> str:
    c = Counter(cores)
    return ", ".join(f"{n} {ROTULO[k]}" for k, n in sorted(c.items(), key=lambda x: GRAV[x[0]]))


def avaliar(s) -> dict:
    """s: triagem.Sugestao. Devolve {"nivel", "chamar_professor", "motivos":
    [{"texto", "peso"}], "mensagem"}."""
    d = dados()
    motivos: list[dict] = []

    def add(texto: str, peso: str):
        motivos.append({"texto": texto, "peso": peso})

    # 1. Casos parecidos: há referência? estão espalhados por muitas cores?
    viz = (s.vizinhos or [])[: int(d["casos_comparados"])]
    if not viz:
        add("Não há casos de referência na base.", "forte")
    elif len({v["cor"] for v in viz}) >= d["cores_diferentes_leve"]:
        add(f"Os {len(viz)} casos mais parecidos estão espalhados por muitas cores "
            f"({_contagem([v['cor'] for v in viz])}).", "leve")

    # 2. As partes da CamIA concordam?
    partes = {"casos parecidos": s.cor_casos, "classificador": s.cor_classificador, "IA local": s.cor_llm}
    partes = {k: v for k, v in partes.items() if v}
    if len(partes) >= 2:
        niveis = [GRAV[v] for v in partes.values()]
        dist = max(niveis) - min(niveis)
        desc = "; ".join(f"{k}: {ROTULO[v]}" for k, v in partes.items())
        if dist >= 2:
            add(f"As partes da CamIA discordam em 2 níveis ou mais ({desc}).", "forte")
        elif dist == 1:
            add(f"As partes da CamIA discordam em 1 nível ({desc}).", "leve")

    # 3. Força da cor mais provável
    top = max(s.probs.values()) if s.probs else 0
    if top < d["prob_forte"]:
        add(f"A cor mais provável tem pouca força ({top:.0%}).", "forte")
    elif top < d["prob_leve"]:
        add(f"A cor mais provável tem força média ({top:.0%}).", "leve")

    # 4. Relato curto
    n = s.palavras_relato
    if n < d["palavras_forte"]:
        add(f"O relato é muito curto ({n} palavras de conteúdo): faltam informações.", "forte")
    elif n < d["palavras_leve"]:
        add(f"O relato é curto ({n} palavras de conteúdo).", "leve")

    # 5. Subiu por dúvida
    if s.escalado_de and s.cor_antes_regras and s.cor_antes_regras != s.cor_modelo:
        add(f"Ficou entre {ROTULO[s.cor_modelo]} e {ROTULO[s.cor_antes_regras]}; "
            "subiu para a mais grave por segurança.", "leve")

    if any(m["peso"] == "forte" for m in motivos):
        nivel = "baixa"
    elif motivos:
        nivel = "média"
    else:
        nivel = "alta"
    chave = {"baixa": "baixa", "média": "media", "alta": "alta"}[nivel]
    return {"nivel": nivel, "chamar_professor": nivel == "baixa" or bool(s.alerta_vermelho),
            "motivos": sorted(motivos, key=lambda m: m["peso"] != "forte"),
            "mensagem": d["mensagens"][chave]}
