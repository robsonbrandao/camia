"""
Os 3 lugares da CamIA, escolhidos na Administração (aba Pastas).

  anamneses  PDFs de anamneses dos pacientes que chegam. Caiu um PDF aqui, a
             CamIA lê, classifica e põe na fila sozinha (com a tela Fila aberta).
             Subpastas que ela cria:  lidos/  (já entraram na fila)  e
             com_problema/  (repetidos ou ilegíveis; não entram duas vezes).
             A simulação da Fila também lê daqui (sem mover nada).
  treino     Atendimentos consolidados para o treino. Ao encerrar um paciente no
             box, vai para cá um arquivo com TUDO: triagem da IA, ajuste no box
             (com motivo), atendimento com dados e medicamentos. Depois de cada
             retreino, os arquivos usados vão para a subpasta versao_N/.
  banco      Banco de dados dos atendimentos (arquivo base_casos.sqlite): fila,
             atendimentos, casos, versões do modelo. Backups em backups/.

Quem clona o repositório aponta aqui as pastas do PRÓPRIO computador, sem
editar código. A escolha fica em `camia_pastas.json`, na pasta do app, que
está no .gitignore (nunca vai para o GitHub).

Ordem: o que foi salvo na Administração > variável de ambiente > padrão
(dentro de dados_triagem/, também fora do git).

Versões antigas tinham 3 pastas de PDFs (chegadas, simulação e entrada da base).
Uma pasta de chegadas escolhida antes vira a pasta de anamneses sozinha; as
outras aparecem na aba Pastas com um botão para trazer os PDFs.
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
    "anamneses": ("Anamneses de atendimento",
                  "Solte aqui os PDFs dos pacientes que chegam. A CamIA lê, classifica e põe na fila sozinha "
                  "(a cada 10 segundos, com a tela Fila aberta). Os lidos vão para lidos/; repetidos ou "
                  "ilegíveis, para com_problema/. A simulação da Fila também usa estes PDFs.",
                  "CAMIA_ANAMNESES_DIR", "anamneses"),
    "treino": ("Atendimentos consolidados para treino",
               "Ao encerrar cada paciente no box, a CamIA grava aqui um arquivo com tudo o que foi feito: "
               "triagem da IA, ajuste no box com o motivo, atendimento com dados e medicamentos. É a fonte "
               "do próximo treino. Depois de treinar, os usados vão para versao_N/.",
               "CAMIA_TREINO_DIR", "treino"),
    "banco": ("Banco de dados dos atendimentos",
              "Onde fica o arquivo do banco (base_casos.sqlite): fila, atendimentos, casos e versões do "
              "modelo. Ao trocar de pasta, a CamIA leva o banco atual junto. Backups ficam em backups/.",
              "CAMIA_BANCO_DIR", ""),
}

# Pastas das versões anteriores (só para migrar). chave -> (nome, variável, subpasta padrão)
ANTIGAS = {
    "chegadas": ("Chegadas da fila (antiga)", "CAMIA_FILA_CHEGADAS_DIR", "chegadas"),
    "fila_simulacao": ("Anamneses da simulação (antiga)", "CAMIA_FILA_SIM_DIR", "fila_simulacao"),
    "entrada": ("Entrada da base de casos (antiga)", "CAMIA_ENTRADA_DIR", "entrada"),
}

LIDOS = "lidos"
COM_PROBLEMA = "com_problema"


def _salvas() -> dict:
    try:
        d = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    # Migração: a pasta de chegadas escolhida antes vira a pasta de anamneses.
    if "anamneses" not in d and d.get("chegadas"):
        d["anamneses"] = d["chegadas"]
    return d


def padrao(chave: str) -> Path:
    sub = PASTAS[chave][3] if chave in PASTAS else ANTIGAS[chave][2]
    return triagem.DADOS_DIR / sub if sub else triagem.DADOS_DIR


def obter(chave: str) -> Path:
    salvo = _salvas().get(chave)
    if salvo:
        return Path(salvo).expanduser()
    var = PASTAS[chave][2] if chave in PASTAS else ANTIGAS[chave][1]
    env = config._env(var, "")
    if not env and chave == "anamneses":       # variável antiga da pasta de chegadas
        env = config._env(ANTIGAS["chegadas"][1], "")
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


def validar(caminho: str, criar: bool = False) -> Path:
    p = normalizar(caminho)
    if not p.exists():
        if not criar:
            raise ValueError(f"A pasta {p} não existe. Marque 'Criar a pasta' ou confira o caminho.")
        p.mkdir(parents=True, exist_ok=True)
    if not p.is_dir():
        raise ValueError(f"{p} é um arquivo, não uma pasta.")
    return p


def _gravar(d: dict):
    d.pop("chegadas", None)                    # já migrada para "anamneses"
    ARQUIVO.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def definir(chave: str, caminho: str, criar: bool = False) -> Path:
    if chave not in PASTAS:
        raise ValueError("Pasta desconhecida.")
    p = validar(caminho, criar)
    d = _salvas()
    d[chave] = str(p)
    _gravar(d)
    return p


def voltar_ao_padrao(chave: str):
    d = _salvas()
    if d.pop(chave, None) is not None or "chegadas" in d:
        _gravar(d)


def pdfs(p: Path) -> list[Path]:
    try:
        return sorted(x for x in p.iterdir() if x.is_file() and x.suffix.lower() == ".pdf")
    except OSError:
        return []


def n_pdfs(p: Path) -> int | None:
    return len(pdfs(p)) if p.is_dir() else None


def n_arquivos(p: Path, sufixo: str = ".json") -> int | None:
    if not p.is_dir():
        return None
    return sum(1 for x in p.iterdir() if x.is_file() and x.suffix.lower() == sufixo)


def antigas_com_pdfs() -> list[dict]:
    """Pastas das versões anteriores que ainda têm PDFs soltos (fora as que já
    são a pasta de anamneses)."""
    atual = obter("anamneses").resolve() if obter("anamneses").exists() else obter("anamneses")
    d = _salvas()
    out = []
    for chave, (nome, var, _sub) in ANTIGAS.items():
        p = Path(d[chave]).expanduser() if d.get(chave) else (
            Path(config._env(var, "")).expanduser() if config._env(var, "") else padrao(chave))
        try:
            if not p.is_dir() or p.resolve() == atual:
                continue
        except OSError:
            continue
        lista = pdfs(p)
        if lista:
            out.append({"chave": chave, "nome": nome, "pasta": p, "pdfs": lista})
    return out


def trazer_antiga(pasta: Path) -> int:
    """Move os PDFs soltos de uma pasta antiga para anamneses/lidos/: ficam
    guardados e disponíveis para a simulação, mas NÃO entram na fila real."""
    import shutil
    destino = obter("anamneses") / LIDOS
    destino.mkdir(parents=True, exist_ok=True)
    n = 0
    for arq in pdfs(pasta):
        alvo = destino / arq.name
        i = 1
        while alvo.exists():
            alvo = destino / f"{arq.stem}_{i}{arq.suffix}"
            i += 1
        shutil.move(str(arq), alvo)
        n += 1
    return n
