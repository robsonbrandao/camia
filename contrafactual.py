"""
"O que mudaria a cor?": fatores que, se aparecessem (ou sumissem), mudariam
a sugestão. Vêm SÓ das regras que já existem, nunca de um palpite do modelo:

  - sinais de alerta fixos (conhecimento/sinais_alerta.json): um sinal
    vermelho leva a Vermelho; um sinal "piso_laranja" não deixa ficar abaixo
    de Laranja;
  - perguntas rápidas (conhecimento/campos_rapidos.json): dor 8 a 10 não
    deixa abaixo de Laranja, dor 5 a 7 não deixa abaixo de Amarelo,
    sangramento em quem usa anticoagulante não deixa abaixo de Laranja.

Como os pisos são regras fixas, "subiria para" é garantido: se o fator
aparecer, a cor fica pelo menos naquela. Para cada fator diz se o relato já
o NEGOU ("sem febre") ou se NÃO FOI CITADO (vale perguntar).

"Desceria para" só aparece quando a cor atual veio de um piso: sem o sinal,
fica a cor que os casos parecidos e o classificador deram antes das regras.

As regras são PROPOSTA até a professora validar, como no resto da CamIA.
"""

from __future__ import annotations

import re

import campos_rapidos as cr
import triagem
from triagem import GRAV, ROTULO

_NIVEL_COR = {"vermelho": "vermelho", "piso_laranja": "laranja", "piso_amarelo": "amarelo"}


def _aplicar_pisos(cor: str, sinais: list[dict]) -> str:
    for s in sinais:
        alvo = _NIVEL_COR.get(s["nivel"])
        if alvo and GRAV[alvo] < GRAV[cor]:
            cor = alvo
    return cor


def calcular(sug: triagem.Sugestao, texto: str, campos: cr.CamposRapidos | None = None) -> dict:
    """Devolve {"sobe": [{"cor", "fatores": [{"descricao", "situacao", "fonte"}]}],
    "desce": [{"descricao", "cor"}], "desce_todos": {"descricoes", "cor"} | None}.

    situacao: "negado" (o relato disse que não), "nao_citado" (vale perguntar)
              ou "respondido" (pergunta rápida respondida com valor menor)."""
    cor = sug.cor
    campos = campos or cr.CamposRapidos()
    ativos = {s["id"] for s in sug.sinais}
    negados = triagem.sinais_negados(texto)
    sobe: dict[str, list[dict]] = {}

    def add(alvo: str, descricao: str, situacao: str, fonte: str):
        if GRAV[alvo] < GRAV[cor]:
            sobe.setdefault(alvo, []).append({"descricao": descricao, "situacao": situacao, "fonte": fonte})

    for r in triagem.regras():
        alvo = _NIVEL_COR.get(r["nivel"])
        if not alvo or r["id"] in ativos:
            continue
        add(alvo, r["descricao"], "negado" if r["id"] in negados else "nao_citado", "sinal de alerta")

    dados_cr = cr.dados()
    for p in sorted(dados_cr["dor"]["pisos"], key=lambda p: -p["de"]):
        if p["id"] in ativos:
            break                                   # já vale um piso de dor igual ou maior
        alvo = _NIVEL_COR[p["nivel"]]
        if campos.dor is None:
            add(alvo, f"Dor nota {p['de']} ou mais de 10", "nao_citado", "pergunta rápida")
        elif campos.dor < p["de"]:
            add(alvo, f"Dor subir para {p['de']} ou mais (hoje: {campos.dor})", "respondido", "pergunta rápida")
    t = triagem.norm(texto)
    for cb in dados_cr.get("combinacoes", []):
        if cb["id"] in ativos or getattr(campos, cb["campo"], "") == "Sim":
            continue
        tem_sangue = any(not triagem._negado(t, m.start()) for rx in cb["padroes"] for m in re.finditer(rx, t))
        if tem_sangue and cb["campo"] == "anticoagulante":
            add(_NIVEL_COR[cb["nivel"]], "Usar anticoagulante (o relato fala de sangramento)",
                "negado" if campos.anticoagulante == "Não" else "nao_citado", "pergunta rápida")

    # Desce: a cor atual veio de um piso? Sem ele, qual seria?
    base = sug.cor_antes_regras or sug.cor_modelo or cor
    pisos = [s for s in sug.sinais if s["nivel"] in _NIVEL_COR]
    desce, desce_todos = [], None
    if pisos and _aplicar_pisos(base, pisos) == cor and GRAV[base] > GRAV[cor]:
        for s in pisos:
            outra = _aplicar_pisos(base, [x for x in pisos if x is not s])
            if outra != cor:
                desce.append({"descricao": s["descricao"], "cor": outra})
        decisivos = [s for s in pisos if GRAV[_NIVEL_COR[s["nivel"]]] <= GRAV[cor]]
        if not desce and len(decisivos) > 1:
            resto = [x for x in pisos if x not in decisivos]
            desce_todos = {"descricoes": [s["descricao"] for s in decisivos], "cor": _aplicar_pisos(base, resto)}

    ordem = sorted(sobe, key=lambda c: GRAV[c], reverse=True)     # a mais próxima primeiro
    return {"cor": cor,
            "sobe": [{"cor": c, "fatores": sorted(sobe[c], key=lambda f: f["situacao"] != "nao_citado")}
                     for c in ordem],
            "desce": desce, "desce_todos": desce_todos}


def linhas_texto(r: dict) -> list[str]:
    """Versão em texto simples (ficha do caso, testes, paciente simulado)."""
    out = []
    for g in r["sobe"]:
        fat = "; ".join(f["descricao"].lower() + (" (negado no relato)" if f["situacao"] == "negado" else "")
                        for f in g["fatores"])
        out.append(f"Sobe para {ROTULO[g['cor']]} se houver: {fat}.")
    for d in r["desce"]:
        out.append(f"Sem \"{d['descricao'].lower()}\", a sugestão seria {ROTULO[d['cor']]}.")
    if r["desce_todos"]:
        out.append(f"Só desce para {ROTULO[r['desce_todos']['cor']]} se nenhum destes estiver presente: "
                   + "; ".join(x.lower() for x in r["desce_todos"]["descricoes"]) + ".")
    return out
