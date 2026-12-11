"""
Direcionamento assistencial: para onde vai o paciente depois da triagem.

Três destinos, como no projeto CamIA:
  - Urgência odontológica   (atendimento no pronto-atendimento)
  - Avaliação médica        (sinal que pode envolver o corpo todo ou a respiração)
  - Agendamento eletivo     (não precisa de urgência: agendar na clínica ou na UBS)

Regra (em conhecimento/direcionamento.json, editável sem mexer no código):
  1. A cor dá o destino de partida (Vermelho/Laranja/Amarelo -> urgência
     odontológica; Verde/Azul -> agendamento eletivo).
  2. Um sinal de alerta sistêmico (via aérea, inchaço no pescoço/olho,
     consciência, alergia grave, trauma grave, dor no peito), uma combinação
     como inchaço + febre, ou a hipótese de infecção se espalhando levam à
     avaliação médica, qualquer que seja a cor.
  3. Condições de saúde (anticoagulante, diabetes, gestação...) não mudam o
     destino: aparecem como "atenção" para o clínico.

É PROPOSTA até a professora validar (mesmo padrão do encaminhamento por cor).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import config
import triagem

ARQUIVO = config.CONHECIMENTO_DIR / "direcionamento.json"
ORDEM = ["urgencia_odontologica", "avaliacao_medica", "agendamento_eletivo"]


def carregar(caminho: Path | None = None) -> dict:
    return json.loads(Path(caminho or ARQUIVO).read_text(encoding="utf-8"))


_DADOS: dict | None = None


def dados() -> dict:
    global _DADOS
    if _DADOS is None:
        _DADOS = carregar()
    return _DADOS


def validado(d: dict | None = None) -> bool:
    return bool(str((d or dados()).get("validado_por", "")).strip())


def selo(nome_professora: str = "", d: dict | None = None) -> str:
    d = d or dados()
    if validado(d):
        quando = f" em {d['validado_em']}" if d.get("validado_em") else ""
        return f"Validado por {d['validado_por']}{quando}"
    return f"Proposta: a validar pela {nome_professora.strip() or 'professora responsável'}"


def _atencao(texto: str, itens: dict | None, d: dict) -> list[str]:
    cfg = d.get("atencao_saude_geral", {})
    out = []
    itens = itens if itens is not None else triagem.extrair_itens(texto)
    for item, frase in cfg.get("por_item_anamnese", {}).items():
        if itens.get(item):
            out.append(frase)
    t = triagem.norm(texto)
    for p in cfg.get("padroes", []):
        if any(not triagem._negado(t, m.start()) for rx in p["padroes"] for m in re.finditer(rx, t)):
            if p["descricao"] not in out and not (p["descricao"].startswith("Usa anticoagulante")
                                                  and itens.get("Hemorragia")):
                out.append(p["descricao"])
    return out


def para(cor: str, sinais: list[dict] | None = None, texto: str = "", itens: dict | None = None,
         hipoteses: list | None = None, d: dict | None = None) -> dict:
    """Destino para a cor (a confirmada, ou a sugerida antes da confirmação).

    Devolve {'destino', 'rotulo', 'resumo', 'motivos', 'observacao', 'atencao',
    'validado', 'situacao'}."""
    d = d or dados()
    cfg_cor = d["por_cor"].get(cor, {"destino": "urgencia_odontologica", "observacao": ""})
    destino = cfg_cor["destino"]
    motivos = [f"Cor {triagem.ROTULO.get(cor, cor)}"]
    sinais = sinais or []
    ids = {s["id"] for s in sinais}
    med_ids = set(d.get("sinais_avaliacao_medica", {}).get("ids", []))
    medicos = [s for s in sinais if s["id"] in med_ids]
    combos = [c for c in d.get("combinacoes_avaliacao_medica", []) if set(c["todos"]) <= ids]
    hip_med = [h for h in (hipoteses or []) if getattr(h, "destino", "") == "avaliacao_medica"]
    if medicos or combos or hip_med:
        destino = "avaliacao_medica"
        motivos = ([s["descricao"] for s in medicos] + [c["descricao"] for c in combos]
                   + [f"Hipótese: {h.nome.lower()}" for h in hip_med])
        motivos = list(dict.fromkeys(motivos))
    info = d["destinos"][destino]
    obs = cfg_cor.get("observacao", "") if destino == cfg_cor["destino"] else ""
    if destino == "avaliacao_medica" and cor in ("verde", "azul"):
        obs = ("Atenção: a cor ficou baixa, mas há sinal que pede avaliação médica. "
               "Discuta com o supervisor se a cor deve subir.")
    return {"destino": destino, "rotulo": info["rotulo"], "resumo": info["resumo"], "motivos": motivos,
            "observacao": obs, "atencao": _atencao(texto, itens, d), "validado": validado(d),
            "situacao": d.get("situacao", ""), "outros": [d["destinos"][x]["rotulo"] for x in ORDEM if x != destino]}
