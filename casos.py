"""
Gerenciar a base de casos da triagem pelo terminal.

    python casos.py situacao          quantos casos em cada estado + versão ativa
    python casos.py ler-entrada       registra os PDFs de dados_triagem/entrada/
    python casos.py listar [estado]   lista os casos (estado: sem_rotulo, carencia, elegivel,
                                      treinado, teste, suspeito, descartado)
    python casos.py rotular           o PROFESSOR dá a cor dos casos pendentes, um a um
    python casos.py retreinar         cria nova versão com os casos prontos para treino
    python casos.py versoes           histórico de versões e resultado no teste
    python casos.py voltar 2          volta a usar a versão 2
    python casos.py descartar C00012  tira o caso do treino para sempre
    python casos.py liberar C00012    confirma que um caso "suspeito" não é repetido
    python casos.py carencia 45       muda a carência para 45 dias
    python casos.py nova-senha        cria/troca a senha da Administração (esqueceu a senha)

O mais simples é usar a tela: streamlit run app.py -> "Administracao" na barra lateral.
"""

from __future__ import annotations

import argparse
import sys

import base_casos as bc
import triagem

ROT = triagem.ROTULO
ATALHOS = {"vm": "vermelho", "l": "laranja", "a": "amarelo", "vd": "verde", "az": "azul"}


def _pct(x):
    return "—" if x is None else f"{x:.0%}"


def cmd_situacao(a):
    r = bc.resumo()
    print(f"Base: {bc.DB}")
    import pastas
    print(f"Pasta de entrada: {pastas.obter('entrada')}")
    print(f"Modelo ativo: versão {r['versao_ativa'] or '— (nenhuma)'} · carência: {r['carencia_dias']} dias\n")
    linhas = [("Usados no modelo ativo", "treinado"), ("Prontos para o próximo treino", "elegivel"),
              ("Em carência (atendidos há pouco)", "carencia"), ("Aguardando cor do professor", "sem_rotulo"),
              ("Conjunto de teste (nunca treina)", "teste"), ("Possível repetição (conferir)", "suspeito"),
              ("Descartados", "descartado")]
    for nome, k in linhas:
        print(f"  {nome:<36}{r[k]:>5}")
    print(f"  {'Total':<36}{r['total']:>5}")
    if r["elegivel"]:
        print("\nHá casos prontos: rode  python casos.py retreinar")
    if r["sem_rotulo"]:
        print("Há casos sem a cor do professor: rode  python casos.py rotular")


def cmd_ler(a):
    res = bc.ler_entrada()
    print(f"Novos: {len(res.novos)}  ·  Já estavam na base: {len(res.repetidos)}  ·  "
          f"Possível repetição: {len(res.suspeitos)}  ·  Com problema: {len(res.problemas)}")
    for t, lista in (("Repetidos (movidos para entrada/repetidos)", res.repetidos),
                     ("Possível repetição (confira com: python casos.py listar suspeito)", res.suspeitos),
                     ("Com problema (movidos para entrada/com_problema)", res.problemas)):
        if lista:
            print(f"\n{t}:")
            for x in lista:
                print("  -", x)
    if res.novos:
        print("\nPróximo passo: o professor dá a cor com  python casos.py rotular")


def cmd_listar(a):
    for d in bc.listar():
        if a.estado and d["status"] != a.estado:
            continue
        cor = ROT.get(d["cor"], "—") if d["cor"] else "—"
        quem = bc.PAPEIS.get(d["rotulo_papel"] or "", "")
        print(f"{d['codigo']}  {d['status_desc']:<36} cor: {cor:<9} {quem:<28} "
              f"{(d['queixa'] or '')[:60]}")


def cmd_rotular(a):
    pend = [d for d in bc.listar() if d["status"] == "sem_rotulo"]
    if not pend:
        print("Nenhum caso aguardando a cor do professor.")
        return
    print(f"{len(pend)} caso(s) sem a cor do professor. Para cada um digite:\n"
          "  vm = Vermelho · l = Laranja · a = Amarelo · vd = Verde · az = Azul\n"
          "  Enter = pular · d = descartar (não serve para treino) · s = sair\n")
    for d in pend:
        print("=" * 70)
        print(f"Caso {d['codigo']}  ({d['status_desc']})")
        print(triagem.texto_entrada(d["queixa"] or "", d["detalhes"] or "", d["idade"], d["faixa"] or "",
                                    d["sexo"] or "", [k for k, v in d["itens"].items() if v]))
        if d["cor"]:
            print(f"(cor dada na tela por {bc.PAPEIS.get(d['rotulo_papel'], '?')}: {ROT[d['cor']]})")
        while True:
            r = input("Cor do professor: ").strip().lower()
            if r == "s":
                return
            if r == "":
                break
            if r == "d":
                bc.mudar_situacao(d["codigo"], "descartado", "descartado ao rotular")
                print("  descartado.")
                break
            cor = ATALHOS.get(r) or triagem.cor_de(r)
            if cor:
                bc.rotular(d["codigo"], cor, "professor")
                print(f"  gravado: {ROT[cor]}")
                break
            print("  não entendi; use vm, l, a, vd, az, Enter, d ou s")


def _mostrar_metricas(m: dict, rotulo: str):
    if not m or not m.get("n_teste"):
        print(f"  {rotulo}: sem casos de teste ainda")
    else:
        print(f"  {rotulo}: acerto {_pct(m.get('acuracia'))} · subtriagem {_pct(m.get('subtriagem'))} "
              f"(em {m['n_teste']} casos de teste)")


def cmd_retreinar(a):
    p = bc.plano_retreino()
    ag = p["aguardando"]
    print(f"Modelo ativo: versão {p['versao_ativa'] or '—'} com {len(p['base'])} casos.")
    print(f"Prontos para entrar: {len(p['novos'])}. Ficam de fora por enquanto: {ag['carencia']} em carência, "
          f"{ag['sem_rotulo']} sem cor do professor, {ag['suspeito']} possíveis repetições.")
    if not p["novos"]:
        print("\nNada para treinar agora.")
        return
    if not a.sim and input("\nCriar a nova versão? (s/n) ").strip().lower() != "s":
        print("Cancelado.")
        return
    r = bc.retreinar(descricao=a.descricao or "")
    print(f"\nVersão {r['criada']} criada e ativada ({len(r['base']) + len(r['novos'])} casos).")
    _mostrar_metricas(r["antes"], "Versão anterior")
    _mostrar_metricas(r["depois"], "Versão nova    ")
    if r["depois"].get("n_teste", 0) < 10:
        print("  (menos de 10 casos de teste: o número ainda varia muito, olhe com cautela)")
    print(f"\nSe piorou, volte com:  python casos.py voltar {r['versao_ativa'] or 1}")
    print("Reinicie a tela (streamlit) para usar a versão nova.")


def cmd_versoes(a):
    for v in bc.versoes():
        m = v["metricas"]
        marca = "  ← ATIVA" if v["ativa"] else ""
        print(f"v{v['versao']}  {v['criada_em'].replace('T', ' ')}  {v['n_casos']} casos  {v['descricao']}{marca}")
        if m.get("teste_depois"):
            _mostrar_metricas(m["teste_depois"], "    teste")


def cmd_voltar(a):
    bc.ativar_versao(a.versao)
    print(f"Versão {a.versao} ativada. Reinicie a tela (streamlit) para usá-la.")


def cmd_descartar(a):
    bc.mudar_situacao(a.codigo, "descartado", a.motivo or "")
    print(f"{a.codigo} descartado: não entra mais em nenhum treino novo.")


def cmd_liberar(a):
    bc.mudar_situacao(a.codigo, "ok", "conferido: não é repetição")
    print(f"{a.codigo} liberado.")


def cmd_carencia(a):
    bc.definir_ajuste(bc.conectar(), "carencia_dias", a.dias)
    print(f"Carência agora: {a.dias} dias.")


def cmd_senha(a):
    import getpass
    s1 = getpass.getpass("Nova senha da Administração: ")
    if len(s1) < 6 or s1 != getpass.getpass("Repita: "):
        print("Senhas diferentes ou com menos de 6 caracteres. Nada mudou.")
        sys.exit(1)
    bc.definir_senha(bc.conectar(), s1)
    print("Senha definida.")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("situacao").set_defaults(f=cmd_situacao)
    sub.add_parser("ler-entrada").set_defaults(f=cmd_ler)
    s = sub.add_parser("listar")
    s.add_argument("estado", nargs="?")
    s.set_defaults(f=cmd_listar)
    sub.add_parser("rotular").set_defaults(f=cmd_rotular)
    s = sub.add_parser("retreinar")
    s.add_argument("--sim", action="store_true", help="não pergunta antes de criar")
    s.add_argument("--descricao", default="")
    s.set_defaults(f=cmd_retreinar)
    sub.add_parser("versoes").set_defaults(f=cmd_versoes)
    s = sub.add_parser("voltar")
    s.add_argument("versao", type=int)
    s.set_defaults(f=cmd_voltar)
    s = sub.add_parser("descartar")
    s.add_argument("codigo")
    s.add_argument("--motivo", default="")
    s.set_defaults(f=cmd_descartar)
    s = sub.add_parser("liberar")
    s.add_argument("codigo")
    s.set_defaults(f=cmd_liberar)
    s = sub.add_parser("carencia")
    s.add_argument("dias", type=int)
    s.set_defaults(f=cmd_carencia)
    sub.add_parser("nova-senha").set_defaults(f=cmd_senha)
    a = ap.parse_args(argv)
    try:
        a.f(a)
    except (KeyError, ValueError) as e:
        print(f"Erro: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
