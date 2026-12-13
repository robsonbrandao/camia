"""
Base local de casos da triagem, com controle do que já foi usado no treino.

Por que existe: a CamIA "aprende" com casos classificados pelo professor
(kNN + classificador em triagem.py). Para que isso seja confiável:

  * cada caso entra UMA vez (registro por hash do conteúdo, que pega o mesmo
    PDF mesmo com outro nome de arquivo);
  * só treina caso com a cor confirmada por professor/supervisor (gabarito);
  * há um período de carência entre o atendimento e a entrada no treino
    (padrão 30 dias, CAMIA_CARENCIA_DIAS);
  * uma parte dos casos novos (padrão 20%, CAMIA_FRACAO_TESTE) vai para um
    conjunto de TESTE que nunca treina, para medir se o modelo melhora;
  * cada retreino cria uma VERSÃO (lista de casos + data + métricas), e dá
    para voltar a uma versão anterior.

Onde fica (tudo fora do git): o banco base_casos.sqlite fica na pasta
"Banco de dados" (Administração > Pastas; padrão dados_triagem/). Os casos
chegam pela fila (pasta de anamneses -> box -> encerrar) ou, para anamneses
antigas que não passaram pela fila, pelo botão da Administração > Importar.

Privacidade: o banco guarda só o texto desidentificado (sem nome, documentos,
prontuário; datas do texto viram [data]), idade, sexo, itens Sim/Não e a data
do atendimento (só para calcular a carência). Os PDFs originais ficam na sua
pasta local e nunca vão para o git.

Uso pelo terminal: veja `python casos.py --help`.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import sqlite3
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import config
import triagem

_DB_PADRAO = triagem.DADOS_DIR / "base_casos.sqlite"
DB = Path(config._env("CAMIA_BASE_CASOS", str(_DB_PADRAO)))
ENTRADA = Path(config._env("CAMIA_ENTRADA_DIR", str(triagem.DADOS_DIR / "entrada")))
CARENCIA_DIAS = int(config._env("CAMIA_CARENCIA_DIAS", "30"))
FRACAO_TESTE = float(config._env("CAMIA_FRACAO_TESTE", "0.2"))

# Quem pode dar o gabarito. "planilha" = tabulação da professora (50 casos);
# "professor" = confirmado na tela por professor/supervisor.
PAPEIS_GABARITO = {"professor", "planilha"}
PAPEIS = {"professor": "Professor(a)/supervisor(a)", "planilha": "Planilha da professora",
          "estagiario": "Estagiário(a)", "clinico": "Clínico (confirmação antiga)"}

ESQUEMA = """
CREATE TABLE IF NOT EXISTS casos (
    id INTEGER PRIMARY KEY,
    codigo TEXT UNIQUE,
    origem TEXT NOT NULL,              -- planilha | pdf | tela
    hash_conteudo TEXT UNIQUE,         -- documento normalizado (PDF) ou linha da planilha
    hash_texto TEXT,                   -- texto desidentificado normalizado
    hash_queixa TEXT,                  -- queixa + idade + sexo (suspeita de repetição)
    queixa TEXT, detalhes TEXT, itens TEXT, idade INTEGER, faixa TEXT, sexo TEXT,
    data_atendimento TEXT,             -- AAAA-MM-DD, só para a carência
    registrado_em TEXT NOT NULL,
    cor_sugerida TEXT,                 -- sugestão da CamIA no atendimento (se houve)
    cor TEXT,                          -- gabarito
    rotulo_papel TEXT,                 -- professor | planilha | estagiario | clinico
    rotulado_em TEXT,
    comentario TEXT,
    conjunto TEXT NOT NULL DEFAULT 'treino',   -- treino | teste (teste nunca treina)
    situacao TEXT NOT NULL DEFAULT 'ok',       -- ok | suspeito | descartado
    nota TEXT
);
CREATE INDEX IF NOT EXISTS ix_hash_texto ON casos(hash_texto);
CREATE INDEX IF NOT EXISTS ix_hash_queixa ON casos(hash_queixa);
CREATE TABLE IF NOT EXISTS versoes (
    versao INTEGER PRIMARY KEY,
    criada_em TEXT NOT NULL,
    descricao TEXT,
    n_casos INTEGER,
    ativa INTEGER NOT NULL DEFAULT 0,
    metricas TEXT
);
CREATE TABLE IF NOT EXISTS versao_casos (
    versao INTEGER NOT NULL REFERENCES versoes(versao),
    caso_id INTEGER NOT NULL REFERENCES casos(id),
    PRIMARY KEY (versao, caso_id)
);
CREATE TABLE IF NOT EXISTS ajustes (
    chave TEXT PRIMARY KEY, valor TEXT
);
CREATE TABLE IF NOT EXISTS avaliacoes (
    id INTEGER PRIMARY KEY,
    quando TEXT NOT NULL,
    versao INTEGER,                    -- versão do modelo avaliada
    tipo TEXT NOT NULL,                -- loo (deixa um de fora) | teste_fixo
    entrada TEXT,                      -- so_texto | ficha
    llm INTEGER, embeddings INTEGER,
    n INTEGER, acuracia REAL, ate_1_nivel REAL, subtriagem REAL, sobretriagem REAL,
    base_mais_comum REAL,              -- acerto de "chutar sempre a cor mais comum"
    origem TEXT,                       -- tela | terminal | retreino | semente
    nota TEXT
);
CREATE TABLE IF NOT EXISTS eventos (
    quando TEXT NOT NULL, acao TEXT NOT NULL, detalhe TEXT
);
"""


# ------------------------------------------------------------------ utilidades
def hoje() -> dt.date:
    return dt.date.today()


def _sha(t: str) -> str:
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


def _limpo(t: str) -> str:
    return re.sub(r"\s+", " ", triagem.norm(t or "")).strip()


def desidentificar(t: str) -> str:
    """Datas -> [data]; números longos (CPF, RG, CNS, prontuário) -> [número]."""
    import anamnese_pdf
    return anamnese_pdf._limpar_pii(t or "", [])


def hash_documento(texto_pdf: str) -> str:
    """Hash do PDF pelo CONTEÚDO (não pelo nome nem pelos bytes): texto
    normalizado, sem a linha de data de impressão, que muda a cada reimpressão."""
    linhas = [_limpo(l) for l in texto_pdf.splitlines()]
    linhas = [l for l in linhas if l and not re.match(r"^(impressao|pagina)\b", l)]
    return _sha("\n".join(linhas))


def data_realizacao(texto_pdf: str) -> dt.date | None:
    m = re.search(r"realiza[cç][aã]o:\s*(\d{1,2})/(\d{1,2})/(\d{2,4})", texto_pdf, re.I)
    if not m:
        return None
    d, mth, a = (int(x) for x in m.groups())
    a += 2000 if a < 100 else 0
    try:
        return dt.date(a, mth, d)
    except ValueError:
        return None


def _vai_para_teste(h: str, fracao: float) -> bool:
    """Sorteio fixo pelo hash: o mesmo caso cai sempre no mesmo conjunto."""
    return int(h[:8], 16) % 1000 < fracao * 1000


def _caso_texto(queixa, detalhes, idade, faixa, sexo, itens: dict) -> str:
    return triagem.texto_entrada(queixa or "", detalhes or "", idade, faixa or "", sexo or "",
                                 [k for k, v in itens.items() if v])


def _hq(queixa: str, idade, sexo: str) -> str:
    return _sha(f"{_limpo(queixa)}|{'' if idade is None else int(idade)}|{sexo or ''}")


# ------------------------------------------------------------------ conexão
_iniciado: set[str] = set()


def arquivo_banco() -> Path:
    """Arquivo do banco: CAMIA_BASE_CASOS (ou DB trocado nos testes) vale; senão,
    a pasta "Banco de dados" escolhida na Administração."""
    if DB != _DB_PADRAO:
        return DB
    import pastas
    return pastas.obter("banco") / DB.name


def copiar_banco(con: sqlite3.Connection, destino: Path):
    """Cópia consistente do banco aberto (API de backup do SQLite)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    alvo = sqlite3.connect(destino)
    try:
        con.backup(alvo)
    finally:
        alvo.close()


def fazer_backup(con: sqlite3.Connection, motivo: str = "backup") -> Path:
    """Cópia do banco em <pasta do banco>/backups/base_casos_<motivo>_<data-hora>.sqlite"""
    carimbo = dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    destino = arquivo_banco().parent / "backups" / f"base_casos_{motivo}_{carimbo}.sqlite"
    copiar_banco(con, destino)
    _evento(con, "backup", str(destino))
    con.commit()
    return destino


def levar_banco_para(pasta: Path) -> str:
    """Troca a pasta do banco. Se a nova pasta não tem banco, copia o atual para
    lá (o antigo fica onde estava, como cópia de segurança). Se já tem, passa a
    usar o que está lá. Devolve a frase para a tela."""
    import pastas
    novo = Path(pasta) / DB.name
    atual = arquivo_banco()
    if novo.exists():
        msg = f"A pasta já tinha um banco da CamIA ({novo}); a CamIA passa a usar esse."
    elif atual.exists():
        con = sqlite3.connect(atual)
        try:
            copiar_banco(con, novo)
        finally:
            con.close()
        msg = f"Banco copiado para {novo}. O arquivo antigo ficou em {atual} como cópia de segurança."
    else:
        msg = f"O banco será criado em {novo}."
    pastas.definir("banco", str(pasta))
    return msg


def conectar(caminho: Path | None = None) -> sqlite3.Connection:
    caminho = Path(caminho or arquivo_banco())
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    if str(caminho) not in _iniciado:
        _iniciado.add(str(caminho))
        if not con.execute("SELECT 1 FROM versoes LIMIT 1").fetchone():
            importar_planilhas(con, primeira_vez=True)
        importar_confirmacoes_antigas(con)
        semear_historico(con)
    return con


def _evento(con, acao: str, detalhe: str = ""):
    con.execute("INSERT INTO eventos VALUES (?,?,?)", (dt.datetime.now().isoformat(timespec="seconds"), acao, detalhe))


# ------------------------------------------------------------------ ajustes
def ajuste(con, chave: str, padrao=None):
    r = con.execute("SELECT valor FROM ajustes WHERE chave=?", (chave,)).fetchone()
    return r[0] if r else padrao


def definir_ajuste(con, chave: str, valor):
    con.execute("INSERT INTO ajustes VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor",
                (chave, str(valor)))
    _evento(con, "ajuste", chave if "senha" in chave else f"{chave}={valor}")
    con.commit()


def carencia_dias(con=None) -> int:
    """Carência em dias: a definida na Administração vale; sem ela, CAMIA_CARENCIA_DIAS."""
    con = con or conectar()
    return int(ajuste(con, "carencia_dias", CARENCIA_DIAS))


def fracao_teste(con=None) -> float:
    con = con or conectar()
    return float(ajuste(con, "fracao_teste", FRACAO_TESTE))


def _hash_senha(senha: str, sal: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, 200_000).hex()


def senha_definida(con) -> bool:
    return bool(config._env("CAMIA_ADMIN_SENHA", "")) or ajuste(con, "senha_admin") is not None


def definir_senha(con, senha: str):
    import os
    sal = os.urandom(16)
    definir_ajuste(con, "senha_admin", f"{sal.hex()}:{_hash_senha(senha, sal)}")


def conferir_senha(con, senha: str) -> bool:
    import hmac
    env = config._env("CAMIA_ADMIN_SENHA", "")
    if env:
        return hmac.compare_digest(senha, env)
    guardada = ajuste(con, "senha_admin")
    if not guardada:
        return False
    sal, h = guardada.split(":")
    return hmac.compare_digest(_hash_senha(senha, bytes.fromhex(sal)), h)


def _novo_codigo(con) -> str:
    n = con.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM casos").fetchone()[0]
    return f"C{n:05d}"


def _inserir(con, *, origem, hash_conteudo, queixa, detalhes, itens, idade, sexo,
             data_atendimento=None, cor=None, rotulo_papel=None, cor_sugerida=None,
             comentario="", conjunto=None, situacao="ok", nota="") -> int:
    queixa, detalhes = desidentificar(queixa), desidentificar(detalhes)
    idade = None if idade is None else int(idade)
    faixa = triagem.faixa_de_idade(idade)
    texto = _caso_texto(queixa, detalhes, idade, faixa, sexo, itens)
    if conjunto is None:
        conjunto = "teste" if _vai_para_teste(hash_conteudo, fracao_teste(con)) else "treino"
    agora = hoje().isoformat()
    cur = con.execute(
        """INSERT INTO casos (codigo, origem, hash_conteudo, hash_texto, hash_queixa, queixa, detalhes,
           itens, idade, faixa, sexo, data_atendimento, registrado_em, cor_sugerida, cor, rotulo_papel,
           rotulado_em, comentario, conjunto, situacao, nota)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (_novo_codigo(con), origem, hash_conteudo, _sha(_limpo(texto)), _hq(queixa, idade, sexo),
         queixa, detalhes, json.dumps(itens, ensure_ascii=False), idade, faixa, sexo,
         data_atendimento.isoformat() if data_atendimento else None, agora, cor_sugerida, cor,
         rotulo_papel, agora if cor else None, comentario, conjunto, situacao, nota))
    return cur.lastrowid


def _suspeita(con, queixa, detalhes, itens, idade, sexo) -> str | None:
    """Mesmo texto (ou mesma queixa, idade e sexo) já na base -> provável repetição."""
    queixa, detalhes = desidentificar(queixa), desidentificar(detalhes)
    texto = _caso_texto(queixa, detalhes, idade, triagem.faixa_de_idade(idade), sexo, itens)
    r = con.execute("SELECT codigo FROM casos WHERE (hash_texto=? OR hash_queixa=?) AND situacao!='descartado'",
                    (_sha(_limpo(texto)), _hq(queixa, idade, sexo))).fetchone()
    return r["codigo"] if r else None


# ------------------------------------------------------------- importações
def importar_planilhas(con, primeira_vez: bool = False) -> int:
    """Planilhas em dados_triagem/ (os 50 casos da professora). Na primeira vez
    viram a versão 1 do modelo, marcados como JÁ TREINADOS. Linhas novas de
    planilhas posteriores entram rotuladas, prontas para o próximo retreino."""
    novos = []
    if triagem.DADOS_DIR.exists():
        for p in sorted(triagem.DADOS_DIR.glob("*")):
            if p.name.startswith(("~$", ".")) or p == triagem.CONFIRMACOES:
                continue
            if p.suffix.lower() not in (".xlsx", ".xlsm", ".csv"):
                continue
            for c in triagem.ler_planilha(p, origem=p.stem):
                h = _sha(f"planilha|{p.stem}|{c.id}|{_limpo(c.texto())}")
                if con.execute("SELECT 1 FROM casos WHERE hash_conteudo=?", (h,)).fetchone():
                    continue
                novos.append(_inserir(
                    con, origem="planilha", hash_conteudo=h, queixa=c.queixa, detalhes=c.obs,
                    itens=c.itens, idade=c.idade, sexo=c.sexo, cor=c.cor, rotulo_papel="planilha",
                    conjunto="treino" if primeira_vez else None, nota=f"{p.name}, linha {c.id.split('#')[-1]}"))
    if novos and primeira_vez:
        _criar_versao(con, novos, f"Versão inicial: {len(novos)} casos da planilha da professora", ativa=True)
    if novos:
        _evento(con, "importar_planilha", f"{len(novos)} casos")
    con.commit()
    return len(novos)


def importar_confirmacoes_antigas(con) -> int:
    """confirmacoes.csv (versão anterior da tela) entra como caso SEM gabarito
    do professor: precisa ser confirmado na aba Base de casos."""
    if not triagem.CONFIRMACOES.exists():
        return 0
    n = 0
    for c in triagem.ler_planilha(triagem.CONFIRMACOES, origem="confirmado"):
        h = _sha(f"confirmacao|{c.id}|{_limpo(c.texto())}")
        if con.execute("SELECT 1 FROM casos WHERE hash_conteudo=?", (h,)).fetchone():
            continue
        _inserir(con, origem="tela", hash_conteudo=h, queixa=c.queixa, detalhes=c.obs, itens=c.itens,
                 idade=c.idade, sexo=c.sexo, cor=c.cor, rotulo_papel="clinico",
                 nota="importado de confirmacoes.csv (versão antiga da tela)")
        n += 1
    if n:
        _evento(con, "importar_confirmacoes", f"{n} casos")
        con.commit()
    triagem.CONFIRMACOES.rename(triagem.CONFIRMACOES.with_name("confirmacoes_importadas.csv"))
    return n


@dataclass
class ResultadoEntrada:
    novos: list[str]
    repetidos: list[str]
    suspeitos: list[str]
    problemas: list[str]


def _registrar_bruto(con, bruto: str, res: ResultadoEntrada, nome: str) -> str:
    """Um PDF já lido (texto) -> caso na base. Devolve 'novo' | 'suspeito' | 'repetido' | 'problema'."""
    import anamnese_pdf
    try:
        conv = anamnese_pdf.converter(anamnese_pdf.ler_anamnese(bruto))
        if not conv.queixa.strip():
            raise ValueError("queixa principal não encontrada (é a 'Impressão de Anamnese'?)")
    except Exception as e:
        res.problemas.append(f"{nome}: {e}")
        return "problema"
    h = hash_documento(bruto)
    existe = con.execute("SELECT codigo FROM casos WHERE hash_conteudo=?", (h,)).fetchone()
    if existe:
        res.repetidos.append(f"{nome} = caso {existe['codigo']}")
        return "repetido"
    sus = _suspeita(con, conv.queixa, conv.detalhes, conv.itens, conv.idade, conv.sexo)
    rid = _inserir(con, origem="pdf", hash_conteudo=h, queixa=conv.queixa, detalhes=conv.detalhes,
                   itens=conv.itens, idade=conv.idade, sexo=conv.sexo,
                   data_atendimento=data_realizacao(bruto) or hoje(),
                   situacao="suspeito" if sus else "ok",
                   nota=f"parece repetir o caso {sus}" if sus else "")
    cod = con.execute("SELECT codigo FROM casos WHERE id=?", (rid,)).fetchone()[0]
    (res.suspeitos if sus else res.novos).append(cod + (f" (parece {sus})" if sus else ""))
    return "suspeito" if sus else "novo"


def registrar_pdfs(arquivos: list[tuple[str, bytes]], con=None) -> ResultadoEntrada:
    """Anamneses antigas (que não passaram pela fila) -> base de casos, lidas só
    em memória. Cada uma espera a cor do professor para treinar."""
    import anamnese_pdf
    con = con or conectar()
    res = ResultadoEntrada([], [], [], [])
    for nome, dados in arquivos:
        try:
            bruto = anamnese_pdf.texto_do_pdf(dados)
        except Exception as e:
            res.problemas.append(f"{nome}: {e}")
            continue
        _registrar_bruto(con, bruto, res, nome)
    if res.novos or res.suspeitos:
        _evento(con, "importar_pdfs", f"{len(res.novos)} novos, {len(res.suspeitos)} suspeitos")
    con.commit()
    return res


def ler_entrada(con=None, pasta: Path | None = None) -> ResultadoEntrada:
    """(Terminal: python casos.py ler) Registra os PDFs de uma pasta (um caso
    por PDF) e move cada um para lidos/, repetidos/ ou com_problema/."""
    import anamnese_pdf
    con = con or conectar()
    pasta = Path(pasta or ENTRADA)
    pasta.mkdir(parents=True, exist_ok=True)
    res = ResultadoEntrada([], [], [], [])
    destino = {"novo": "lidos", "suspeito": "lidos", "repetido": "repetidos", "problema": "com_problema"}
    for pdf in sorted(p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"):
        try:
            bruto = anamnese_pdf.texto_do_pdf(pdf.read_bytes())
        except Exception as e:
            res.problemas.append(f"{pdf.name}: {e}")
            _mover(pdf, pasta / "com_problema")
            continue
        _mover(pdf, pasta / destino[_registrar_bruto(con, bruto, res, pdf.name)])
    if res.novos or res.suspeitos:
        _evento(con, "ler_entrada", f"{len(res.novos)} novos, {len(res.suspeitos)} suspeitos")
    con.commit()
    return res


def _mover(arq: Path, destino: Path):
    destino.mkdir(parents=True, exist_ok=True)
    alvo = destino / arq.name
    i = 1
    while alvo.exists():
        alvo = destino / f"{arq.stem}_{i}{arq.suffix}"
        i += 1
    shutil.move(str(arq), alvo)


# ------------------------------------------------------- registro pela tela
def registrar_atendimento(*, queixa: str, itens: dict | None, idade, sexo: str = "", detalhes: str = "",
                          cor_sugerida: str | None = None, cor: str | None = None, papel: str = "estagiario",
                          comentario: str = "", texto_pdf: str | None = None, con=None) -> str:
    """Registra o caso atendido na tela. Se o mesmo PDF já está na base, só
    atualiza a cor (nunca cria duplicata). Devolve o código do caso."""
    con = con or conectar()
    itens = itens if itens is not None else triagem.extrair_itens(queixa)
    if idade is None:
        idade = triagem.extrair_idade(queixa)
    if texto_pdf:
        h = hash_documento(texto_pdf)
        data = data_realizacao(texto_pdf) or hoje()
    else:
        h = _sha(f"tela|{dt.datetime.now().isoformat()}|{_limpo(queixa)}")
        data = hoje()
    r = con.execute("SELECT id, codigo FROM casos WHERE hash_conteudo=?", (h,)).fetchone()
    if r:
        cod = r["codigo"]
        if cor:
            rotular(cod, cor, papel, comentario, con=con)
        if cor_sugerida:
            con.execute("UPDATE casos SET cor_sugerida=COALESCE(cor_sugerida, ?) WHERE id=?", (cor_sugerida, r["id"]))
        con.commit()
        return cod
    sus = _suspeita(con, queixa, detalhes, itens, idade, sexo)
    rid = _inserir(con, origem="pdf" if texto_pdf else "tela", hash_conteudo=h, queixa=queixa,
                   detalhes=detalhes, itens=itens, idade=idade, sexo=sexo, data_atendimento=data,
                   cor=cor, rotulo_papel=papel if cor else None, cor_sugerida=cor_sugerida,
                   comentario=comentario.strip(), situacao="suspeito" if sus else "ok",
                   nota=f"parece repetir o caso {sus}" if sus else "")
    con.commit()
    return con.execute("SELECT codigo FROM casos WHERE id=?", (rid,)).fetchone()[0]


def rotular(codigo: str, cor: str, papel: str = "professor", comentario: str = "", con=None):
    """Grava a cor do caso. Só papel professor/planilha conta como gabarito.
    Um rótulo de professor nunca é sobrescrito por um de estagiário."""
    con = con or conectar()
    cor = triagem.cor_de(cor)
    if not cor:
        raise ValueError("cor inválida")
    r = con.execute("SELECT id, rotulo_papel FROM casos WHERE codigo=?", (codigo,)).fetchone()
    if not r:
        raise KeyError(f"caso {codigo} não existe")
    if r["rotulo_papel"] in PAPEIS_GABARITO and papel not in PAPEIS_GABARITO:
        return
    con.execute("UPDATE casos SET cor=?, rotulo_papel=?, rotulado_em=?, comentario=COALESCE(NULLIF(?, ''), comentario) "
                "WHERE id=?", (cor, papel, hoje().isoformat(), comentario.strip(), r["id"]))
    _evento(con, "rotular", f"{codigo} {cor} ({papel})")
    con.commit()


def mudar_situacao(codigo: str, situacao: str, nota: str = "", con=None):
    """ok (liberar suspeito) | descartado (nunca treina)."""
    con = con or conectar()
    assert situacao in ("ok", "descartado", "suspeito")
    n = con.execute("UPDATE casos SET situacao=?, nota=? WHERE codigo=?", (situacao, nota, codigo)).rowcount
    if not n:
        raise KeyError(f"caso {codigo} não existe")
    _evento(con, situacao, codigo)
    con.commit()


# ------------------------------------------------------------- estado dos casos
def versao_ativa(con) -> int | None:
    r = con.execute("SELECT versao FROM versoes WHERE ativa=1").fetchone()
    return r["versao"] if r else None


def status(row, ativos: set[int], dia: dt.date | None = None, carencia: int | None = None) -> tuple[str, str]:
    """(código, descrição) do estado do caso."""
    dia = dia or hoje()
    carencia = CARENCIA_DIAS if carencia is None else carencia
    if row["situacao"] == "descartado":
        return "descartado", "Descartado (nunca treina)"
    if row["situacao"] == "suspeito":
        return "suspeito", "Possível repetição: conferir"
    tem_gab = row["cor"] and row["rotulo_papel"] in PAPEIS_GABARITO
    if row["conjunto"] == "teste":
        return ("teste", "Teste (nunca treina)") if tem_gab else ("sem_rotulo", "Aguardando checkout da professora (teste)")
    if row["id"] in ativos:
        return "treinado", "Usado no modelo ativo"
    if not tem_gab:
        return "sem_rotulo", "Aguardando checkout da professora"
    libera = liberacao(row, carencia)
    if libera and libera > dia:
        return "carencia", f"Em carência até {libera.strftime('%d/%m/%Y')}"
    return "elegivel", "Pronto para o próximo treino"


def liberacao(row, carencia: int | None = None) -> dt.date | None:
    base = row["data_atendimento"] or (None if row["origem"] == "planilha" else row["registrado_em"])
    dias = CARENCIA_DIAS if carencia is None else carencia
    return dt.date.fromisoformat(base) + dt.timedelta(days=dias) if base else None


def ids_da_versao(con, versao: int | None) -> set[int]:
    if versao is None:
        return set()
    return {r[0] for r in con.execute("SELECT caso_id FROM versao_casos WHERE versao=?", (versao,))}


def listar(con=None) -> list[dict]:
    con = con or conectar()
    ativos = ids_da_versao(con, versao_ativa(con))
    car = carencia_dias(con)
    uso = {}
    for r in con.execute("SELECT caso_id, MIN(versao) v FROM versao_casos GROUP BY caso_id"):
        uso[r["caso_id"]] = r["v"]
    out = []
    for r in con.execute("SELECT * FROM casos ORDER BY id"):
        cod, desc = status(r, ativos, carencia=car)
        d = dict(r)
        d.update(status=cod, status_desc=desc, primeira_versao=uso.get(r["id"]),
                 itens=json.loads(r["itens"] or "{}"))
        out.append(d)
    return out


def resumo(con=None) -> dict:
    con = con or conectar()
    c = Counter(x["status"] for x in listar(con))
    return {"total": sum(c.values()), **{k: c.get(k, 0) for k in
            ("treinado", "elegivel", "carencia", "sem_rotulo", "teste", "suspeito", "descartado")},
            "versao_ativa": versao_ativa(con), "carencia_dias": carencia_dias(con)}


def _caso(d: dict) -> triagem.Caso:
    return triagem.Caso(id=d["codigo"], cor=d["cor"], queixa=d["queixa"] or "", sexo=d["sexo"] or "",
                        idade=d["idade"], faixa=d["faixa"] or "",
                        itens=d["itens"] if isinstance(d["itens"], dict) else json.loads(d["itens"] or "{}"),
                        obs=d["detalhes"] or "", origem=d["origem"])


def casos_do_modelo(con=None, versao: int | None = None) -> list[triagem.Caso]:
    """Casos de referência da versão (padrão: a ativa) — é isso que a tela usa."""
    con = con or conectar()
    versao = versao if versao is not None else versao_ativa(con)
    ids = ids_da_versao(con, versao)
    return [_caso(d) for d in listar(con) if d["id"] in ids]


def casos_de_teste(con=None) -> list[triagem.Caso]:
    return [_caso(d) for d in listar(con) if d["status"] == "teste"]


# ------------------------------------------------------------- treino e versões
def _criar_versao(con, ids: list[int], descricao: str, ativa: bool, metricas: dict | None = None) -> int:
    v = con.execute("SELECT COALESCE(MAX(versao), 0) + 1 FROM versoes").fetchone()[0]
    if ativa:
        con.execute("UPDATE versoes SET ativa=0")
    con.execute("INSERT INTO versoes VALUES (?,?,?,?,?,?)",
                (v, dt.datetime.now().isoformat(timespec="minutes"), descricao, len(ids), int(ativa),
                 json.dumps(metricas or {}, ensure_ascii=False)))
    con.executemany("INSERT INTO versao_casos VALUES (?,?)", [(v, i) for i in ids])
    _evento(con, "versao", f"v{v}: {descricao}")
    return v


def avaliar_no_teste(casos_treino: list[triagem.Caso], teste: list[triagem.Caso]) -> dict:
    """Acurácia e subtriagem no conjunto de teste (sem LLM/embeddings: rápido e reprodutível)."""
    if not casos_treino or not teste:
        return {"n_teste": len(teste)}
    t = triagem.Triador(casos_treino, usar_embeddings=False, usar_llm=False)
    certos = sub = sobre = perto = 0
    for c in teste:
        s = t.sugerir(c.texto(), idade=c.idade, faixa=c.faixa, itens=c.itens, llm=False)
        dif = triagem.GRAV[s.cor] - triagem.GRAV[c.cor]
        certos += dif == 0
        sub += dif > 0          # sugeriu MENOS grave
        sobre += dif < 0
        perto += abs(dif) <= 1
    n = len(teste)
    return {"n_teste": n, "acuracia": round(certos / n, 3), "subtriagem": round(sub / n, 3),
            "sobretriagem": round(sobre / n, 3), "ate_1_nivel": round(perto / n, 3)}


def plano_retreino(con=None) -> dict:
    con = con or conectar()
    v = versao_ativa(con)
    lista = listar(con)
    base = [d for d in lista if d["status"] == "treinado"]
    novos = [d for d in lista if d["status"] == "elegivel"]
    return {"versao_ativa": v, "base": base, "novos": novos,
            "aguardando": {k: sum(1 for d in lista if d["status"] == k) for k in ("carencia", "sem_rotulo", "suspeito")}}


def simular_retreino(con=None) -> dict:
    """Prévia do retreino: mede no conjunto de teste o modelo ativo e o que
    seria a nova versão, SEM gravar nada."""
    con = con or conectar()
    p = plano_retreino(con)
    teste = casos_de_teste(con)
    antes = avaliar_no_teste([_caso(d) for d in p["base"]], teste)
    depois = avaliar_no_teste([_caso(d) for d in p["base"] + p["novos"]], teste) if p["novos"] else antes
    return {"antes": antes, "depois": depois, **p}


def retreinar(con=None, descricao: str = "") -> dict:
    """Nova versão = casos do modelo ativo + elegíveis (gabarito do professor,
    carência cumprida, fora do teste). Mede as duas versões no conjunto de teste."""
    con = con or conectar()
    p = plano_retreino(con)
    if not p["novos"]:
        return {"criada": None, **p}
    ids = [d["id"] for d in p["base"] + p["novos"]]
    teste = casos_de_teste(con)
    antes = avaliar_no_teste([_caso(d) for d in p["base"]], teste)
    depois = avaliar_no_teste([_caso(d) for d in p["base"] + p["novos"]], teste)
    v = _criar_versao(con, ids, descricao or f"+{len(p['novos'])} casos novos", ativa=True,
                      metricas={"teste_antes": antes, "teste_depois": depois,
                                "carencia_dias": carencia_dias(con),
                                "cores": dict(Counter(d["cor"] for d in p["base"] + p["novos"]))})
    if depois.get("acuracia") is not None:
        registrar_avaliacao(con, depois, tipo="teste_fixo", versao=v, entrada="ficha", origem="retreino",
                            nota="conjunto de teste fixo, sem LLM")
    con.commit()
    try:        # arquivos da pasta de treino usados nesta versão -> treino/versao_N/
        import consolidacao
        consolidacao.arquivar_usados(con, v)
    except Exception:
        pass
    return {"criada": v, "antes": antes, "depois": depois, **p}


def versoes(con=None) -> list[dict]:
    con = con or conectar()
    return [{**dict(r), "metricas": json.loads(r["metricas"] or "{}")}
            for r in con.execute("SELECT * FROM versoes ORDER BY versao")]


def ativar_versao(versao: int, con=None):
    """Voltar atrás (ou para frente): a tela passa a usar os casos dessa versão.
    Nada é apagado; casos que só estavam em versões posteriores voltam a ficar
    'prontos para o próximo treino' (descarte-os se foram o problema)."""
    con = con or conectar()
    if not con.execute("SELECT 1 FROM versoes WHERE versao=?", (versao,)).fetchone():
        raise KeyError(f"versão {versao} não existe")
    con.execute("UPDATE versoes SET ativa = (versao = ?)", (versao,))
    _evento(con, "ativar", f"v{versao}")
    con.commit()


# ------------------------------------------------- histórico de desempenho
SEMENTE = config.BASE_DIR / "avaliacao" / "historico_semente.json"


def registrar_avaliacao(con, metricas: dict, *, tipo: str = "loo", versao: int | None = None,
                        entrada: str = "so_texto", llm: bool = False, embeddings: bool = False,
                        base_mais_comum: float | None = None, origem: str = "tela", nota: str = "",
                        quando: str | None = None) -> int:
    """Grava o resultado de uma avaliação para o painel de desempenho.
    `metricas` no formato de avaliar_triagem.metricas (acuracia, ate_1_nivel,
    subtriagem, sobretriagem, n) ou de avaliar_no_teste (n_teste...)."""
    versao = versao_ativa(con) if versao is None else versao
    cur = con.execute(
        "INSERT INTO avaliacoes (quando, versao, tipo, entrada, llm, embeddings, n, acuracia, ate_1_nivel, "
        "subtriagem, sobretriagem, base_mais_comum, origem, nota) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (quando or dt.datetime.now().isoformat(timespec="minutes"), versao, tipo, entrada, int(bool(llm)),
         int(bool(embeddings)), metricas.get("n", metricas.get("n_teste")), metricas.get("acuracia"),
         metricas.get("ate_1_nivel"), metricas.get("subtriagem"), metricas.get("sobretriagem"),
         base_mais_comum, origem, nota))
    _evento(con, "avaliacao", f"v{versao} {tipo} {entrada} llm={int(bool(llm))}")
    con.commit()
    return cur.lastrowid


def semear_historico(con) -> int:
    """Primeira vez: grava as medições já feitas da versão 1 (os 50 casos da
    professora), que estão em avaliacao/historico_semente.json (só números
    agregados, nenhum caso). Só vale se a versão 1 tem o mesmo nº de casos."""
    if con.execute("SELECT 1 FROM avaliacoes LIMIT 1").fetchone() or not SEMENTE.exists():
        return 0
    sem = json.loads(SEMENTE.read_text(encoding="utf-8"))
    v = con.execute("SELECT n_casos FROM versoes WHERE versao=?", (sem["versao"],)).fetchone()
    if not v or v["n_casos"] != sem["n_casos"]:
        return 0
    for m in sem["medicoes"]:
        registrar_avaliacao(con, m, tipo="loo", versao=sem["versao"], entrada=m["entrada"], llm=m["llm"],
                            embeddings=m["embeddings"], base_mais_comum=sem.get("base_mais_comum"),
                            origem="semente", nota=sem.get("nota", ""), quando=sem.get("quando"))
    return len(sem["medicoes"])


def historico(con=None) -> list[dict]:
    """Todas as avaliações (mais antigas primeiro), incluindo as medições no
    conjunto de teste guardadas nas versões criadas antes deste painel."""
    con = con or conectar()
    linhas = [dict(r) for r in con.execute("SELECT * FROM avaliacoes ORDER BY quando, id")]
    com_teste = {r["versao"] for r in linhas if r["tipo"] == "teste_fixo"}
    for v in versoes(con):
        m = v["metricas"].get("teste_depois") or {}
        if v["versao"] not in com_teste and m.get("acuracia") is not None:
            linhas.append({"quando": v["criada_em"], "versao": v["versao"], "tipo": "teste_fixo",
                           "entrada": "ficha", "llm": 0, "embeddings": 0, "n": m.get("n_teste"),
                           "acuracia": m.get("acuracia"), "ate_1_nivel": m.get("ate_1_nivel"),
                           "subtriagem": m.get("subtriagem"), "sobretriagem": m.get("sobretriagem"),
                           "base_mais_comum": None, "origem": "retreino", "nota": ""})
    return sorted(linhas, key=lambda r: (r["quando"] or "", r.get("id") or 0))
