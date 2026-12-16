"""
Ficha do caso: o resumo da triagem para o aluno levar (PDF ou texto).

Traz, nesta ordem: palavras-chave do paciente, a cor final com o tempo
máximo de espera, quem confirmou, a sugestão da CamIA e o porquê, o relato
DESIDENTIFICADO, os próximos passos da cor e um espaço para anotações.

Privacidade (a ficha sai do consultório na mão do aluno):
  - nome, documentos e prontuário do paciente nunca entram;
  - no relato, datas, números longos, telefones, endereços e nomes próprios
    são mascarados ([data], [número], [telefone], [endereço], [nome]);
  - as palavras-chave vêm de um vocabulário fixo (palavras_chave.py);
  - os casos parecidos da base NÃO entram (são de outros pacientes).
O nome de quem confirmou (estagiário ou professor) é opcional.
"""

from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass, field

import classificacao
import direcionamento
import encaminhamento
import hipoteses as hipoteses_mod
import triagem

_TELEFONE = re.compile(r"(\(?\b\d{2}\)?\s*)?\b9?\d{4}[-\s]\d{4}\b")
_NUM6 = re.compile(r"\b\d[\d.\-/]{4,}\d\b")
_ENDERECO = re.compile(r"\b(rua|r\.|avenida|av\.|travessa|alameda|estrada|rodovia|pra[çc]a)\s+[^,.;\n]{2,60}"
                       r"(,?\s*(n[ºo°.]?\s*)?\d{1,5})?", re.I)
_MAIUSC = r"[A-ZÁÉÍÓÚÂÊÔÃÕÇ][a-záéíóúâêôãõç]+"
_LIGA = r"(?:\s+(?:d[aeo]s?|e)\s+|\s+)"
# "paciente Maria", "Sra. Ana", "chamada Joana", "nome: Pedro"...
_NOME_APOS = re.compile(r"\b((?:[Pp]aciente|[Ss]r\.?|[Ss]ra\.?|[Ss]enhora?|[Cc]hamad[oa]|[Nn]ome(?:\s+[ée])?:?|"
                        r"[Ff]ilh[oa]|[Mm][ãa]e|[Pp]ai|[Ee]sposa|[Mm]arido|[Aa]companhante)\s+)"
                        rf"({_MAIUSC}(?:{_LIGA}{_MAIUSC})*)")
# Duas ou mais palavras com inicial maiúscula seguidas ("Maria Silva", "José da Costa")
_NOME_COMPOSTO = re.compile(rf"\b{_MAIUSC}(?:{_LIGA}{_MAIUSC})+\b")

QUEM = {"professor": "Professor(a)/supervisor(a)", "estagiario": "Estagiário(a)"}
AVISO_PRIVACIDADE = ("Ficha sem identificação do paciente: nome, documentos, datas, telefones e endereços "
                     "do relato foram mascarados. Não escreva dados do paciente nesta folha.")


def desidentificar(t: str) -> str:
    """Máscaras para o texto que sai do consultório (relato e comentário)."""
    import base_casos
    t = base_casos.desidentificar(t or "")           # datas e números longos
    t = _TELEFONE.sub("[telefone]", t)
    t = _NUM6.sub("[número]", t)
    t = _ENDERECO.sub("[endereço]", t)
    t = _NOME_APOS.sub(lambda m: m.group(1) + "[nome]", t)
    t = _NOME_COMPOSTO.sub("[nome]", t)
    return re.sub(r"(\[nome\]\s*){2,}", "[nome] ", t).strip()


@dataclass
class CasoExportado:
    cor_final: str
    papel: str                          # professor | estagiario
    relato: str
    quando: dt.datetime = field(default_factory=dt.datetime.now)
    codigo: str = ""
    cor_sugerida: str | None = None
    confianca: str = ""
    metodo: str = ""
    comentario: str = ""
    idade: int | None = None
    sinais: list[str] = field(default_factory=list)
    versao_modelo: int | None = None
    nome_professora: str = ""
    demo: bool = False
    palavras_chave: list[str] = field(default_factory=list)
    justificativa: str = ""
    nome_confirmou: str = ""            # opcional: quem confirmou (não é o paciente)
    destino: dict = field(default_factory=dict)        # direcionamento.para(...)
    hipoteses: list[dict] = field(default_factory=list)  # Hipotese.como_dict()

    def relato_limpo(self) -> str:
        return desidentificar(self.relato)

    def comentario_limpo(self) -> str:
        return desidentificar(self.comentario)

    def nivel(self) -> dict:
        return classificacao.nivel_por_cor(self.cor_final)

    def passos(self) -> dict:
        return encaminhamento.para_cor(self.cor_final)

    def quem(self) -> str:
        q = QUEM.get(self.papel, self.papel)
        return f"{self.nome_confirmou.strip()} ({q})" if self.nome_confirmou.strip() else q

    def chaves(self) -> list[str]:
        if self.palavras_chave:
            return list(self.palavras_chave)
        return [f"{int(self.idade)} anos"] if self.idade else []


def _hip_linhas(c: CasoExportado) -> list[tuple[str, str]]:
    """(nome, detalhe) de cada hipótese, com os trechos do relato desidentificados."""
    out = []
    for h in c.hipoteses:
        apoio = ", ".join(f'"{desidentificar(a["trecho"])}"' for a in h.get("apoio", []))
        det = f"Apoio no relato: {apoio}." if apoio else ""
        if h.get("conferir"):
            det += f" Conferir no exame: {h['conferir']}"
        out.append((h["nome"], det.strip()))
    return out


def _linha_cor(cor: str | None) -> str:
    if not cor:
        return "—"
    n = classificacao.nivel_por_cor(cor)
    return f"{triagem.ROTULO[cor].upper()} ({n['rotulo']})"


def _tempo(n: dict) -> str:
    t = classificacao.tempo_texto(n) if hasattr(classificacao, "tempo_texto") else ""
    return t or "—"


def _sugestao(c: CasoExportado) -> str:
    sug = _linha_cor(c.cor_sugerida) + (f", confiança {c.confianca}" if c.confianca else "")
    return sug + (" (igual à final)" if c.cor_sugerida == c.cor_final else " (o clínico alterou)")


def texto(c: CasoExportado) -> str:
    n, p = c.nivel(), c.passos()
    L = []
    if c.demo:
        L += ["*** DEMONSTRAÇÃO: CASO FICTÍCIO, NÃO É PACIENTE REAL ***", ""]
    L += ["FICHA DO CASO · TRIAGEM DE URGÊNCIA ODONTOLÓGICA (apoio CamIA)",
          f"Data e hora: {c.quando.strftime('%d/%m/%Y %H:%M')}"]
    if c.codigo:
        L.append(f"Caso na base local: {c.codigo}")
    if c.chaves():
        L += ["", "PALAVRAS-CHAVE: " + " · ".join(c.chaves())]
    L += ["",
          f"CLASSIFICAÇÃO FINAL: {_linha_cor(c.cor_final)}",
          f"Tempo máximo de espera: {_tempo(n)}"]
    if getattr(classificacao, "CITACAO_CURTA_TEMPOS", "") and _tempo(n) != "—":
        L.append(f"  (fonte dos tempos: {classificacao.CITACAO_CURTA_TEMPOS})")
    L += [f"Confirmada por: {c.quem()}",
          f"Definição: {n['definicao']}"]
    if c.cor_sugerida:
        L.append(f"Sugestão da CamIA: {_sugestao(c)}")
    if c.comentario.strip():
        L.append(f"Comentário do clínico: {c.comentario_limpo()}")
    if c.justificativa.strip() or c.sinais:
        L += ["", "POR QUE ESSA COR"]
        if c.justificativa.strip():
            L.append(c.justificativa.strip())
        L += [f"- {s}" for s in c.sinais]
    if c.destino:
        L += ["", f"DIRECIONAMENTO: {c.destino['rotulo'].upper()} ({direcionamento.selo(c.nome_professora)})",
              c.destino["resumo"]]
        L += [f"- {m}" for m in c.destino.get("motivos", [])]
        if c.destino.get("observacao"):
            L.append(c.destino["observacao"])
        if c.destino.get("atencao"):
            L.append("Atenção à saúde geral: " + " ".join(c.destino["atencao"]))
    if c.hipoteses:
        L += ["", f"HIPÓTESES DIAGNÓSTICAS ({hipoteses_mod.selo(c.nome_professora)})",
              hipoteses_mod.dados()["aviso"]]
        L += [f"- {nome}. {det}" for nome, det in _hip_linhas(c)]
    L += ["", "RELATO (desidentificado)", c.relato_limpo()]
    L += ["", f"PRÓXIMOS PASSOS ({encaminhamento.selo(c.nome_professora)})", p["resumo"]]
    L += [f"{i}. {x}" for i, x in enumerate(p["passos"], 1)]
    if p["voltar_se"]:
        L += ["", f"Orientação ao paciente: {p['voltar_se']}"]
    L += ["", AVISO_PRIVACIDADE,
          "A cor é uma sugestão de apoio; a decisão é do clínico responsável."]
    if c.versao_modelo:
        L.append(f"Modelo da CamIA: versão {c.versao_modelo}. {c.metodo}".strip())
    return "\n".join(L) + "\n"


def _topo_com_logo(titulo, mm):
    """Título à esquerda e a logo horizontal da CamIA à direita (sem logo, só o título)."""
    from pathlib import Path
    from reportlab.platypus import Image, Table, TableStyle
    import marca
    if not Path(marca.LOGO_HORIZONTAL).exists():
        return titulo
    alt = 11 * mm
    logo = Image(marca.LOGO_HORIZONTAL, width=alt * marca.PROPORCAO_HORIZONTAL, height=alt)
    t = Table([[titulo, logo]], colWidths=[None, alt * marca.PROPORCAO_HORIZONTAL + 2 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                           ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    return t


def pdf(c: CasoExportado) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape as e

    ss = getSampleStyleSheet()
    tinta, azul, cinza = colors.HexColor("#13262C"), colors.HexColor("#0B6F81"), colors.HexColor("#66787D")
    linha, suave = colors.HexColor("#D9E1E3"), colors.HexColor("#E6F4F7")
    corpo = ParagraphStyle("c", parent=ss["Normal"], fontSize=10, leading=14, textColor=tinta)
    peq = ParagraphStyle("p", parent=corpo, fontSize=8.5, leading=11, textColor=cinza)
    tit = ParagraphStyle("t", parent=corpo, fontName="Helvetica-Bold", fontSize=16, leading=20)
    h = ParagraphStyle("h", parent=corpo, fontName="Helvetica-Bold", fontSize=11, textColor=azul,
                       spaceBefore=10, spaceAfter=3)
    n, p = c.nivel(), c.passos()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="Ficha do caso - CamIA")
    st = []
    if c.demo:
        st.append(Paragraph("<b>DEMONSTRAÇÃO: caso fictício, não é paciente real</b>", h))
    st.append(_topo_com_logo(Paragraph("Ficha do caso", tit), mm))
    meta = f"Triagem de urgência odontológica · {c.quando.strftime('%d/%m/%Y %H:%M')}"
    if c.codigo:
        meta += f" · caso {e(c.codigo)} na base local"
    st += [Paragraph(meta, peq), Spacer(1, 8)]

    # Palavras-chave: faixa neutra (as cores de urgência ficam só na faixa da cor)
    if c.chaves():
        ch = Table([[Paragraph('<font size="7.5" color="#66787D"><b>PALAVRAS-CHAVE</b></font><br/>'
                               + e("  ·  ".join(c.chaves())),
                               ParagraphStyle("k", parent=corpo, fontSize=11.5, leading=16))]])
        ch.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), suave),
                                ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                                ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        st += [ch, Spacer(1, 6)]

    tempo = _tempo(n)
    faixa = Table([[Paragraph(f'<font color="{n["cor_texto"]}"><b>{e(triagem.ROTULO[c.cor_final].upper())}'
                              f' · {e(n["rotulo"])}</b><br/><font size="10">Tempo máximo: {e(tempo)}</font></font>',
                              ParagraphStyle("f", parent=corpo, fontSize=14, leading=18)),
                    Paragraph(f'<font color="{n["cor_texto"]}">{e(n["definicao"])}</font>',
                              ParagraphStyle("fd", parent=corpo, fontSize=9, leading=12))]],
                  colWidths=[66 * mm, None])
    faixa.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(n["cor_hex"])),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    st.append(faixa)

    linhas = [["Confirmada por", c.quem()]]
    if tempo != "—":
        fonte = getattr(classificacao, "CITACAO_CURTA_TEMPOS", "")
        linhas.append(["Tempo máximo de espera", tempo + (f" · {fonte}" if fonte else "")])
    if c.cor_sugerida:
        linhas.append(["Sugestão da CamIA", _sugestao(c)])
    if c.comentario.strip():
        linhas.append(["Comentário", c.comentario_limpo()])
    tab = Table([[Paragraph(f"<b>{e(a)}</b>", corpo), Paragraph(e(b), corpo)] for a, b in linhas],
                colWidths=[42 * mm, None])
    tab.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, linha),
                             ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    st += [Spacer(1, 8), tab]

    if c.justificativa.strip() or c.sinais:
        st.append(Paragraph("Por que essa cor", h))
        if c.justificativa.strip():
            st.append(Paragraph(e(c.justificativa.strip()), corpo))
        st += [Paragraph("• " + e(s), corpo) for s in c.sinais]

    if c.destino:
        st.append(Paragraph(f"Direcionamento · {e(direcionamento.selo(c.nome_professora))}", h))
        trio = "   ".join((f"<b>[ {e(r)} ]</b>" if r == c.destino["rotulo"] else f'<font color="#66787D">{e(r)}</font>')
                           for r in ("Urgência odontológica", "Avaliação médica", "Agendamento eletivo"))
        st += [Paragraph(trio, corpo), Paragraph(e(c.destino["resumo"]), corpo)]
        st += [Paragraph("• " + e(m), corpo) for m in c.destino.get("motivos", [])]
        if c.destino.get("observacao"):
            st.append(Paragraph(e(c.destino["observacao"]), corpo))
        if c.destino.get("atencao"):
            st.append(Paragraph("<b>Atenção à saúde geral:</b> " + e(" ".join(c.destino["atencao"])), corpo))
    if c.hipoteses:
        st.append(Paragraph(f"Hipóteses diagnósticas · {e(hipoteses_mod.selo(c.nome_professora))}", h))
        st.append(Paragraph(e(hipoteses_mod.dados()["aviso"]), peq))
        for nome, det in _hip_linhas(c):
            st.append(Paragraph(f"<b>{e(nome)}.</b> {e(det)}", corpo))

    st.append(Paragraph("Relato (desidentificado)", h))
    for par in c.relato_limpo().split("\n"):
        if par.strip():
            st.append(Paragraph(e(par.strip()), corpo))

    st.append(Paragraph(f"Próximos passos · {e(encaminhamento.selo(c.nome_professora))}", h))
    st.append(Paragraph(f"<b>{e(p['resumo'])}</b>", corpo))
    st += [Paragraph(f"{i}. {e(x)}", corpo) for i, x in enumerate(p["passos"], 1)]
    if p["voltar_se"]:
        st += [Spacer(1, 4), Paragraph("<b>Orientação ao paciente:</b> " + e(p["voltar_se"]), corpo)]

    # Espaço para o aluno escrever (o que aprendeu, o que fez, dúvidas)
    pauta = Table([[""] for _ in range(6)], colWidths=[doc.width], rowHeights=[8 * mm] * 6)
    pauta.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, linha)]))
    st.append(KeepTogether([Paragraph("Anotações do aluno", h),
                            Paragraph("Conduta realizada, o que aprendi, dúvidas para o professor.", peq), pauta]))

    rod = AVISO_PRIVACIDADE + " A cor é uma sugestão de apoio; a decisão é do clínico responsável."
    if c.versao_modelo:
        rod += f" Modelo da CamIA: versão {c.versao_modelo}."
    st += [Spacer(1, 12), Paragraph(e(rod), peq)]
    doc.build(st)
    return buf.getvalue()


def nome_arquivo(c: CasoExportado, ext: str) -> str:
    base = f"ficha_caso_{c.quando.strftime('%Y%m%d_%H%M')}_{c.cor_final}"
    if c.codigo:
        base += f"_{c.codigo}"
    if c.demo:
        base = "DEMO_" + base
    return f"{base}.{ext}"
