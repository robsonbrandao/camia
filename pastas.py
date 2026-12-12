"""
Pastas locais de dados, escolhidas na Administração (aba Pastas).

Quem clona o repositório aponta aqui as pastas do PRÓPRIO computador onde
ficam as anamneses, sem editar código. A escolha fica em `camia_pastas.json`,
na pasta do app, que está no .gitignore (nunca vai para o GitHub).

Ordem: o que foi salvo na Administração > variável de ambiente > padrão
(subpastas de dados_triagem/, também fora do git).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import config
import triagem

ARQUIVO = Path(os.environ.get("CAMIA_PASTAS_ARQUIVO", Path(__file__).parent / "camia_pastas.json"))

# chave -> (nome na tela, para que serve, variável de ambiente, subpasta padrão em dados_triagem/)
PASTAS = {
    "chegadas": ("Chegadas da fila",
                 "PDFs de anamneses de pacientes que estão chegando. Em Fila > Chegada de pacientes > "
                 "Pasta de chegadas, cada PDF vira um paciente na fila (depois vai para lidos/).",
                 "CAMIA_FILA_CHEGADAS_DIR", "chegadas"),
    "fila_simulacao": ("Anamneses da simulação",
                       "PDFs de anamneses reais usados no Modo simulação da Fila (até 30, na ordem do nome do "
                       "arquivo). Os PDFs ficam onde estão: nada é movido nem apagado.",
                       "CAMIA_FILA_SIM_DIR", "fila_simulacao"),
    "entrada": ("Entrada da base de casos",
                "PDFs de anamneses para registrar na base de casos (Administração > Importar PDFs), que depois "
                "recebem a cor do professor e servem de treino.",
                "CAMIA_ENTRADA_DIR", "entrada"),
}


def _salvas() -> dict:
    try:
        return json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def padrao(chave: str) -> Path:
    return triagem.DADOS_DIR / PASTAS[chave][3]


def obter(chave: str) -> Path:
    salvo = _salvas().get(chave)
    if salvo:
        return Path(salvo).expanduser()
    env = config._env(PASTAS[chave][2], "")
    return Path(env).expanduser() if env else padrao(chave)


def de_onde(chave: str) -> str:
    if _salvas().get(chave):
        return "escolhida na Administração"
    if config._env(PASTAS[chave][2], ""):
        return f"variável {PASTAS[chave][2]}"
    return "padrão"


def normalizar(caminho: str) -> Path:
    """Aceita ~, aspas coladas do Finder e espaços nas pontas."""
    c = (caminho or "").strip().strip('"').strip("'").strip()
    if not c:
        raise ValueError("Escreva o caminho da pasta.")
    p = Path(c).expanduser()
    if not p.is_absolute():
        raise ValueError("Use o caminho completo, começando com / ou ~ (ex.: ~/Documents/anamneses).")
    return p


def definir(chave: str, caminho: str, criar: bool = False) -> Path:
    if chave not in PASTAS:
        raise ValueError("Pasta desconhecida.")
    p = normalizar(caminho)
    if not p.exists():
        if not criar:
            raise ValueError(f"A pasta {p} não existe. Marque 'Criar a pasta' ou confira o caminho.")
        p.mkdir(parents=True, exist_ok=True)
    if not p.is_dir():
        raise ValueError(f"{p} é um arquivo, não uma pasta.")
    d = _salvas()
    d[chave] = str(p)
    ARQUIVO.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def voltar_ao_padrao(chave: str):
    d = _salvas()
    if d.pop(chave, None) is not None:
        ARQUIVO.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def n_pdfs(p: Path) -> int | None:
    try:
        return sum(1 for x in p.iterdir() if x.is_file() and x.suffix.lower() == ".pdf")
    except OSError:
        return None
