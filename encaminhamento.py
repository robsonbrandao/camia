"""
Encaminhamento por cor: o que fazer depois da classificação.

O conteúdo fica em conhecimento/encaminhamento_por_cor.json, para ser
editado sem mexer no código. É uma PROPOSTA até a professora responsável
validar: enquanto "validado_por" estiver vazio, a tela mostra o aviso
"a validar". O nome da professora que aparece no aviso é guardado só no
banco local (Administração > Ajustes), nunca no repositório.
"""

from __future__ import annotations

import json
from pathlib import Path

import classificacao
import config

ARQUIVO = config.CONHECIMENTO_DIR / "encaminhamento_por_cor.json"


def carregar(caminho: Path | None = None) -> dict:
    return json.loads(Path(caminho or ARQUIVO).read_text(encoding="utf-8"))


def validado(dados: dict | None = None) -> bool:
    d = dados or carregar()
    return bool(str(d.get("validado_por", "")).strip())


def para_cor(cor: str, dados: dict | None = None) -> dict:
    """{'resumo', 'passos', 'tempo_*', 'voltar_se', 'validado', 'situacao'} da cor.

    O tempo máximo vem do protocolo citado em classificacao_urgencia.json
    (não depende da validação da proposta de encaminhamento)."""
    d = dados or carregar()
    c = d["cores"].get(cor, {"resumo": "", "passos": []})
    n = classificacao.nivel_por_cor(cor) or {}
    return {"resumo": c.get("resumo", ""), "passos": list(c.get("passos", [])),
            "tempo_max_min": n.get("tempo_max_min"), "tempo_curto": n.get("tempo_curto", ""),
            "tempo_linha": classificacao.linha_tempo(n),
            "voltar_se": d.get("voltar_se", ""), "validado": validado(d),
            "validado_por": d.get("validado_por", ""), "validado_em": d.get("validado_em", ""),
            "situacao": d.get("situacao", "")}


def selo(nome_professora: str = "", dados: dict | None = None) -> str:
    """Texto curto do estado de validação, para a tela e o PDF."""
    d = dados or carregar()
    if validado(d):
        quando = f" em {d['validado_em']}" if d.get("validado_em") else ""
        return f"Validado por {d['validado_por']}{quando}"
    quem = nome_professora.strip() or "professora responsável"
    return f"Proposta: a validar pela {quem}"
