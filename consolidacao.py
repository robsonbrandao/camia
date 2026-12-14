"""
Do atendimento ao treino: consolidação, checkout da professora, alerta de
retreino e ZERAR (voltar ao marco zero).

Caminho de um paciente real:

  1. PDF cai na pasta de anamneses -> a IA classifica -> fila.
  2. No box o estagiário DECIDE a cor (confirma ou reclassifica com motivo) e
     atende. Na dúvida, chama a professora (conduta normal).
  3. Ao encerrar, `consolidar` junta TUDO num arquivo da pasta de treino:
     entrada (relato desidentificado), triagem da IA, ajuste no box com o
     motivo, atendimento com dados e medicamentos e os tempos. O mesmo fica no
     banco (tabela `consolidados`).
  4. Checkout da professora (Administração): ela vê os casos encerrados e
     marca Aprovar (vale a cor do estagiário) ou Corrigir cor. Só caso com
     checkout vira gabarito e entra no treino. Dá para aprovar vários de uma vez.
  5. A Administração avisa "N casos novos desde o último treino". O retreino
     continua com prévia antes x depois, carência e 20% de teste fixo.

Por que o checkout: a IA aprende o que recebe. Se uma cor errada virar
gabarito sem ninguém ver, a IA passa a errar junto. O checkout é o filtro,
sem travar o atendimento.

ZERAR: volta ao estado "versão 1 = os 50 casos da professora". Antes faz
backup do banco e guarda os arquivos da pasta de treino. Os 50 casos nunca
são apagados.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
from collections import Counter
from pathlib import Path

import base_casos
import pastas
import triagem
from triagem import CORES, GRAV, ROTULO

FORMATO = 1

ESQUEMA = """
CREATE TABLE IF NOT EXISTS consolidados (
    ticket_id INTEGER PRIMARY KEY,
    caso_codigo TEXT,
    atendimento_codigo TEXT,
    senha TEXT,
    desfecho TEXT,
    quando TEXT NOT NULL,             -- quando foi consolidado (encerrado)
    cor_ia TEXT,                      -- cor com que a IA pôs na fila
    cor_box TEXT,                     -- cor que o estagiário decidiu no box
    cor_professor TEXT,               -- cor do checkout (gabarito)
    checkout TEXT,                    -- aprovado | corrigido | descartado
    checkout_em TEXT,
    arquivo TEXT,                     -- arquivo na pasta de treino
    versao_usada INTEGER,             -- versão do modelo que usou o caso
    erro TEXT,                        -- se não deu para gravar o arquivo
    clinico TEXT                      -- quem atendeu no box
);
"""

REGRAS_TREINO = [
    "Só entra caso com **checkout da professora** (Aprovar ou Corrigir cor). A cor do estagiário sozinha "
    "não treina.",
    "O caso espera a **carência** (dias depois do atendimento, aba Ajustes) antes de entrar.",
    "Uma parte fixa dos casos novos (padrão 20%) fica no **teste**: nunca treina, serve para medir se a "
    "nova versão melhorou.",
    "Repetições suspeitas e casos descartados ficam de fora.",
    "Cada treino cria uma **versão** nova, com prévia antes × depois. Dá para voltar de versão.",
]


def conectar(con=None):
    import atendimento
    import fila
    con = fila.conectar(con)
    atendimento.conectar(con)
    con.executescript(ESQUEMA)
    if "clinico" not in {r[1] for r in con.execute("PRAGMA table_info(consolidados)")}:
        con.execute("ALTER TABLE consolidados ADD COLUMN clinico TEXT")
        con.commit()
    return con


def _agora() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _min(a, b) -> int | None:
    if not a or not b:
        return None
    return max(0, round((b - a).total_seconds() / 60))


# ------------------------------------------------------------------ consolidar
def registro(t, con) -> dict:
    """Tudo o que foi feito com o paciente, sem nome nem documentos."""
    import atendimento
    import fila
    d = t.dados
    sug = d.get("sugestao") or {}
    recl = [{"quando": r["quando"], "box": r["box"], "de": r["de"], "para": r["para"], "motivo": r["motivo"]}
            for r in con.execute("SELECT * FROM fila_reclassificacoes WHERE ticket_id=? ORDER BY id", (t.id,))]
    at = atendimento.carregar(t.atendimento_codigo, con) if t.atendimento_codigo else None
    caso = con.execute("SELECT * FROM casos WHERE codigo=?", (t.caso_codigo,)).fetchone() if t.caso_codigo else None
    status = ("", "")
    if caso is not None:
        ativos = base_casos.ids_da_versao(con, base_casos.versao_ativa(con))
        status = base_casos.status(caso, ativos, carencia=base_casos.carencia_dias(con))
    return {
        "tipo": "camia_atendimento_consolidado", "formato": FORMATO, "gerado_em": _agora(),
        "senha": t.senha, "caso_codigo": t.caso_codigo, "atendimento_codigo": t.atendimento_codigo,
        "desfecho": fila.FINAIS.get(t.estado, t.estado), "clinico": t.clinico, "origem": fila.ORIGENS.get(t.origem, t.origem),
        "tempos": {"chegada": t.chegada.isoformat() if t.chegada else None,
                   "chamado": t.chamado_em.isoformat() if t.chamado_em else None,
                   "inicio": t.inicio_em.isoformat() if t.inicio_em else None,
                   "fim": t.fim_em.isoformat() if t.fim_em else None, "box": t.box,
                   "espera_min": _min(t.chegada, t.chamado_em or t.inicio_em),
                   "atendimento_min": _min(t.inicio_em, t.fim_em)},
        "entrada": {"relato": d.get("relato", ""), "queixa": d.get("queixa", ""), "detalhes": d.get("detalhes", ""),
                    "itens": d.get("itens") or {}, "idade": d.get("idade"), "sexo": d.get("sexo", ""),
                    "perguntas_rapidas": d.get("perguntas_rapidas", [])},
        "triagem_ia": {"cor_na_fila": t.cor_ia, "cor_sugerida": d.get("cor_sugerida"),
                       "confianca": d.get("confianca"), "travas": d.get("travas", []),
                       "sinais_de_alerta": d.get("sinais", []), "justificativa": d.get("justificativa", ""),
                       "probabilidades": sug.get("probs"), "metodo": d.get("metodo")},
        "ajuste_box": {"cor_final": t.cor, "mudou": t.cor != t.cor_ia, "reclassificacoes": recl,
                       "pediu_ajuda": bool(t.ajuda_em)},
        "atendimento": at.para_dict() if at else None,
        "treino": {"situacao": status[1], "regra": "Só treina depois do checkout da professora."},
    }


def _nome_arquivo(t) -> str:
    dia = (t.fim_em or dt.datetime.now()).strftime("%Y-%m-%d")
    return f"{dia}_{t.senha}_{t.caso_codigo or 'sem-caso'}.json"


def consolidar(tid: int, con=None) -> dict:
    """Ao encerrar: garante o caso na base e grava o consolidado (arquivo + banco).
    Pode ser chamado de novo (ex.: atendimento finalizado depois): regrava."""
    import fila
    con = conectar(con)
    t = fila.carregar(tid, con)
    if t is None or t.so_demonstracao or t.estado not in fila.FINAIS:
        return {}
    if not t.caso_codigo:
        d = t.dados
        cod = base_casos.registrar_atendimento(
            queixa=d.get("queixa") or d.get("relato", ""), itens=d.get("itens") or None, idade=d.get("idade"),
            sexo=d.get("sexo", ""), detalhes=d.get("detalhes", ""), cor_sugerida=t.cor_ia, cor=t.cor,
            papel="estagiario", comentario=f"Fila {t.senha}", con=con)
        con.execute("UPDATE fila SET caso_codigo=? WHERE id=?", (cod, tid))
        con.commit()
        t = fila.carregar(tid, con)
    else:
        base_casos.rotular(t.caso_codigo, t.cor, "estagiario", con=con)   # não sobrescreve a da professora
    reg = registro(t, con)
    antigo = con.execute("SELECT arquivo, versao_usada FROM consolidados WHERE ticket_id=?", (tid,)).fetchone()
    pasta = pastas.obter("treino")
    arquivo, erro = "", None
    try:
        if antigo and antigo["arquivo"] and Path(antigo["arquivo"]).exists():
            alvo = Path(antigo["arquivo"])
        else:
            pasta.mkdir(parents=True, exist_ok=True)
            alvo = pasta / _nome_arquivo(t)
        alvo.write_text(json.dumps(reg, ensure_ascii=False, indent=2), encoding="utf-8")
        arquivo = str(alvo)
    except OSError as e:
        erro = f"Não consegui gravar em {pasta}: {e}"
    con.execute(
        "INSERT INTO consolidados (ticket_id, caso_codigo, atendimento_codigo, senha, desfecho, quando, cor_ia, "
        "cor_box, arquivo, erro, clinico) VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(ticket_id) DO UPDATE SET "
        "caso_codigo=excluded.caso_codigo, clinico=excluded.clinico, atendimento_codigo=excluded.atendimento_codigo, "
        "desfecho=excluded.desfecho, cor_box=excluded.cor_box, arquivo=excluded.arquivo, erro=excluded.erro",
        (tid, t.caso_codigo, t.atendimento_codigo, t.senha, t.estado, _agora(), t.cor_ia, t.cor, arquivo, erro, t.clinico or None))
    base_casos._evento(con, "consolidado", f"{t.senha} {t.caso_codigo}")
    con.commit()
    return reg


def reconsolidar_atendimento(codigo_atendimento: str, con=None):
    """Atendimento finalizado depois de encerrar o box: atualiza o consolidado."""
    con = conectar(con)
    r = con.execute("SELECT id FROM fila WHERE atendimento_codigo=? AND simulacao=0", (codigo_atendimento,)).fetchone()
    if r and con.execute("SELECT 1 FROM consolidados WHERE ticket_id=?", (r["id"],)).fetchone():
        consolidar(r["id"], con)


def regravar_com_erro(con=None) -> int:
    con = conectar(con)
    ids = [r[0] for r in con.execute("SELECT ticket_id FROM consolidados WHERE erro IS NOT NULL")]
    for i in ids:
        consolidar(i, con)
    return len(ids)


# ------------------------------------------------------------------ checkout
def lista_checkout(con=None, pendentes: bool = True) -> list[dict]:
    """Casos encerrados no box. pendentes=True: só os que esperam o checkout."""
    con = conectar(con)
    q = ("SELECT c.*, k.cor AS cor_caso, k.rotulo_papel, k.queixa, k.detalhes, k.idade, k.sexo, k.conjunto, "
         "k.situacao FROM consolidados c LEFT JOIN casos k ON k.codigo = c.caso_codigo ")
    if pendentes:
        q += "WHERE c.checkout IS NULL AND COALESCE(k.rotulo_papel,'') NOT IN ('professor','planilha') "
    q += "ORDER BY c.quando"
    out = []
    for r in con.execute(q):
        d = dict(r)
        d["motivos"] = [x[0] for x in con.execute(
            "SELECT motivo FROM fila_reclassificacoes WHERE ticket_id=? ORDER BY id", (r["ticket_id"],))]
        out.append(d)
    return out


def aprovar(ticket_ids: list[int], con=None) -> int:
    """Checkout em lote: a cor que o estagiário decidiu vira gabarito."""
    con = conectar(con)
    n = 0
    for tid in ticket_ids:
        r = con.execute("SELECT caso_codigo, cor_box FROM consolidados WHERE ticket_id=?", (tid,)).fetchone()
        if not r or not r["caso_codigo"] or r["cor_box"] not in CORES:
            continue
        base_casos.rotular(r["caso_codigo"], r["cor_box"], "professor", "checkout: aprovado", con=con)
        con.execute("UPDATE consolidados SET cor_professor=?, checkout='aprovado', checkout_em=? WHERE ticket_id=?",
                    (r["cor_box"], _agora(), tid))
        n += 1
    con.commit()
    return n


def corrigir(ticket_id: int, cor: str, comentario: str = "", con=None):
    con = conectar(con)
    cor = triagem.cor_de(cor)
    r = con.execute("SELECT caso_codigo, cor_box FROM consolidados WHERE ticket_id=?", (ticket_id,)).fetchone()
    if not r or not r["caso_codigo"] or not cor:
        raise ValueError("Caso não encontrado ou cor inválida.")
    base_casos.rotular(r["caso_codigo"], cor, "professor", comentario or "checkout: cor corrigida", con=con)
    con.execute("UPDATE consolidados SET cor_professor=?, checkout=?, checkout_em=? WHERE ticket_id=?",
                (cor, "aprovado" if cor == r["cor_box"] else "corrigido", _agora(), ticket_id))
    con.commit()


def descartar(ticket_id: int, con=None):
    con = conectar(con)
    r = con.execute("SELECT caso_codigo FROM consolidados WHERE ticket_id=?", (ticket_id,)).fetchone()
    if r and r["caso_codigo"]:
        base_casos.mudar_situacao(r["caso_codigo"], "descartado", "descartado no checkout", con=con)
    con.execute("UPDATE consolidados SET checkout='descartado', checkout_em=? WHERE ticket_id=?",
                (_agora(), ticket_id))
    con.commit()


def divergencias(con=None) -> dict:
    """Onde estagiários (e a IA) divergem da professora, nos casos com checkout."""
    con = conectar(con)
    rows = con.execute("SELECT cor_ia, cor_box, cor_professor FROM consolidados "
                       "WHERE cor_professor IS NOT NULL AND checkout != 'descartado'").fetchall()
    n = len(rows)

    def comparar(campo):
        iguais = sum(1 for r in rows if r[campo] == r["cor_professor"])
        abaixo = sum(1 for r in rows if r[campo] in GRAV and GRAV[r[campo]] > GRAV[r["cor_professor"]])
        return {"iguais": iguais, "abaixo": abaixo, "acima": n - iguais - abaixo,
                "taxa": iguais / n if n else None}

    pares = Counter((r["cor_box"], r["cor_professor"]) for r in rows if r["cor_box"] != r["cor_professor"])
    return {"n": n, "estagiario": comparar("cor_box"), "ia": comparar("cor_ia"),
            "trocas": [{"estagiario": ROTULO.get(a, a), "professora": ROTULO.get(b, b), "n": k}
                       for (a, b), k in pares.most_common()]}


def desempenho(con=None) -> list[dict]:
    """Por estagiário (nome dado no box): pacientes, concordância com o
    checkout da professora, subtriagem, reclassificações e tempo médio, e a
    evolução mês a mês. Só para a Administração (com senha)."""
    con = conectar(con)
    rows = con.execute(
        "SELECT c.clinico, c.cor_box, c.cor_professor, c.checkout, c.quando, f.inicio_em, f.fim_em, "
        "(SELECT COUNT(*) FROM fila_reclassificacoes r WHERE r.ticket_id = c.ticket_id) AS n_recl "
        "FROM consolidados c JOIN fila f ON f.id = c.ticket_id WHERE COALESCE(c.checkout,'') != 'descartado'").fetchall()
    por: dict[str, list] = {}
    for r in rows:
        por.setdefault(r["clinico"] or "(sem nome)", []).append(r)
    out = []
    for nome, rs in por.items():
        conf = [r for r in rs if r["cor_professor"]]
        iguais = sum(1 for r in conf if r["cor_box"] == r["cor_professor"])
        sub = sum(1 for r in conf if GRAV.get(r["cor_box"], 0) > GRAV[r["cor_professor"]])
        durs = [(dt.datetime.fromisoformat(r["fim_em"]) - dt.datetime.fromisoformat(r["inicio_em"])).total_seconds() / 60
                for r in rs if r["inicio_em"] and r["fim_em"]]
        meses: dict[str, list] = {}
        for r in conf:
            meses.setdefault(r["quando"][:7], []).append(r["cor_box"] == r["cor_professor"])
        out.append({"clinico": nome, "pacientes": len(rs), "com_checkout": len(conf),
                    "concordancia": iguais / len(conf) if conf else None,
                    "subtriagem": sub / len(conf) if conf else None,
                    "reclassificou": sum(1 for r in rs if r["n_recl"]),
                    "tempo_medio_min": round(sum(durs) / len(durs)) if durs else None,
                    "evolucao": [{"mes": m, "n": len(v), "concordancia": sum(v) / len(v)} for m, v in sorted(meses.items())]})
    return sorted(out, key=lambda x: (-x["pacientes"], x["clinico"]))


# ------------------------------------------------------------------ alerta de retreino
def alerta(con=None) -> dict:
    """Quantos atendimentos foram consolidados desde o último treino e quantos
    já podem entrar agora."""
    con = conectar(con)
    ult = con.execute("SELECT versao, criada_em FROM versoes ORDER BY versao DESC LIMIT 1").fetchone()
    desde = ult["criada_em"] if ult else ""
    # "novo" = consolidado que ainda vai entrar num treino (não usado, não é teste fixo, não descartado)
    est = {d["codigo"]: d["status"] for d in base_casos.listar(con)}
    novos = sum(1 for r in con.execute("SELECT caso_codigo FROM consolidados WHERE versao_usada IS NULL")
                if est.get(r[0]) not in ("teste", "descartado", "treinado", None))
    sem_checkout = len(lista_checkout(con))
    elegiveis = len(base_casos.plano_retreino(con)["novos"])
    return {"novos": novos, "sem_checkout": sem_checkout, "elegiveis": elegiveis,
            "ultima_versao": ult["versao"] if ult else None, "desde": desde}


def arquivar_usados(con, versao: int) -> int:
    """Depois do treino: os arquivos dos casos usados vão para treino/versao_N/."""
    con = conectar(con)
    ids = base_casos.ids_da_versao(con, versao)
    codigos = {r[0] for r in con.execute("SELECT codigo FROM casos WHERE id IN (%s)" % ",".join("?" * len(ids)),
                                         tuple(ids))} if ids else set()
    n = 0
    for r in con.execute("SELECT ticket_id, caso_codigo, arquivo FROM consolidados WHERE versao_usada IS NULL").fetchall():
        if r["caso_codigo"] not in codigos:
            continue
        novo = r["arquivo"]
        try:
            if r["arquivo"] and Path(r["arquivo"]).exists():
                destino = Path(r["arquivo"]).parent / f"versao_{versao}"
                destino.mkdir(parents=True, exist_ok=True)
                novo = str(destino / Path(r["arquivo"]).name)
                shutil.move(r["arquivo"], novo)
        except OSError:
            novo = r["arquivo"]
        con.execute("UPDATE consolidados SET versao_usada=?, arquivo=? WHERE ticket_id=?", (versao, novo, r["ticket_id"]))
        n += 1
    con.commit()
    return n


# ------------------------------------------------------------------ zerar
def o_que_zerar(con=None) -> dict:
    con = conectar(con)
    v1 = base_casos.ids_da_versao(con, 1)
    conta = lambda q, *a: con.execute(q, a).fetchone()[0]  # noqa: E731
    return {"casos_v1": len(v1),
            "casos_novos": conta("SELECT COUNT(*) FROM casos") - len(v1),
            "versoes": conta("SELECT COUNT(*) FROM versoes WHERE versao > 1"),
            "fila": conta("SELECT COUNT(*) FROM fila"),
            "atendimentos": conta("SELECT COUNT(*) FROM atendimentos"),
            "consolidados": conta("SELECT COUNT(*) FROM consolidados"),
            "arquivos_treino": sum(1 for _ in pastas.obter("treino").rglob("*.json")) if pastas.obter("treino").exists() else 0}


def zerar(con=None) -> dict:
    """Volta ao marco zero: versão 1 (os 50 casos) ativa e nada mais.
    1) backup do banco em <banco>/backups/;  2) arquivos da pasta de treino
    vão para <banco>/backups/treino_<data>/;  3) apaga fila, atendimentos,
    consolidados, casos novos e versões depois da 1. PDFs de anamneses não são
    tocados. Senha, carência e ajustes continuam."""
    con = conectar(con)
    antes = o_que_zerar(con)
    backup = base_casos.fazer_backup(con, "antes_de_zerar")
    carimbo = backup.stem.split("antes_de_zerar_")[-1]
    treino = pastas.obter("treino")
    guardados = 0
    if treino.exists():
        destino = backup.parent / f"treino_{carimbo}"
        for arq in sorted(treino.rglob("*.json")):
            alvo = destino / arq.relative_to(treino)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(arq), alvo)
            guardados += 1
    manter = base_casos.ids_da_versao(con, 1)
    marcas = ",".join("?" * len(manter)) or "NULL"
    con.execute("DELETE FROM fila_reclassificacoes")
    con.execute("DELETE FROM fila")
    con.execute("DELETE FROM atendimentos")
    con.execute("DELETE FROM consolidados")
    con.execute("DELETE FROM versao_casos WHERE versao > 1")
    con.execute("DELETE FROM versoes WHERE versao > 1")
    con.execute("DELETE FROM avaliacoes WHERE versao IS NULL OR versao > 1")
    con.execute(f"DELETE FROM casos WHERE id NOT IN ({marcas})", tuple(manter))
    con.execute("UPDATE versoes SET ativa = (versao = 1)")
    con.execute("DELETE FROM ajustes WHERE chave = 'fila_sim'")
    base_casos._evento(con, "zerar", f"backup {backup}")
    con.commit()
    if not manter:                     # sem versão 1 ainda: recria a partir da planilha
        base_casos.importar_planilhas(con, primeira_vez=True)
    return {"backup": str(backup), "arquivos_guardados": guardados, "antes": antes}
