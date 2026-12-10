"""
Exporta o caso triado para colar ou anexar ao prontuário: texto simples e PDF.

Leva só o necessário: data e hora, cor final e quem a confirmou (o papel,
não o nome), a sugestão da CamIA, o relato DESIDENTIFICADO (datas e números
longos mascarados), os sinais que pesaram e os próximos passos da cor.
Nome, documentos e prontuário do paciente nunca entram: o sistema de
prontuário já identifica o paciente quando o texto for colado lá.
"""

from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass, field

import classificacao
import encaminhamento
import triagem

_TELEFONE = re.compile(r"(\(?\b\d{2}\)?\s*)?\b9?\d{4}[-\s]\d{4}\b")
_NUM6 = re.compile(r"\b\d[\d.\-/]{4,}\d\b")

QUEM = {"professor": "Professor(a)/supervisor(a)", "estagiario": "Estagiário(a)"}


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

    def relato_limpo(self) -> str:
        """Datas e números longos (CPF, RG, CNS, prontuário) mascarados, e
        também telefones e sequências de 6 dígitos ou mais."""
        import base_casos
        t = base_casos.desidentificar(self.relato)
        t = _TELEFONE.sub("[telefone]", t)
        return _NUM6.sub("[número]", t).strip()

    def nivel(self) -> dict:
        return classificacao.nivel_por_cor(self.cor_final)

    def passos(self) -> dict:
        return encaminhamento.para_cor(self.cor_final)


def _linha_cor(cor: str | None) -> str:
    if not cor:
        return "—"
    n = classificacao.nivel_por_cor(cor)
    return f"{triagem.ROTULO[cor].upper()} ({n['rotulo']})"


def texto(c: CasoExportado) -> str:
    n, p = c.nivel(), c.passos()
    L = []
    if c.demo:
        L += ["*** DEMONSTRAÇÃO: CASO FICTÍCIO, NÃO É PACIENTE REAL ***", ""]
    L += ["TRIAGEM DE URGÊNCIA ODONTOLÓGICA (apoio CamIA)",
          f"Data e hora: {c.quando.strftime('%d/%m/%Y %H:%M')}"]
    if c.codigo:
        L.append(f"Caso na base local: {c.codigo}")
    L += ["",
          f"CLASSIFICAÇÃO FINAL: {_linha_cor(c.cor_final)}",
          f"Confirmada por: {QUEM.get(c.papel, c.papel)}",
          f"Definição: {n['definicao']}"]
    if classificacao.linha_tempo(n):
        L.append(classificacao.linha_tempo(n))
    if c.cor_sugerida:
        extra = f", confiança {c.confianca}" if c.confianca else ""
        igual = " (igual à final)" if c.cor_sugerida == c.cor_final else " (o clínico alterou)"
        L.append(f"Sugestão da CamIA: {_linha_cor(c.cor_sugerida)}{extra}{igual}")
    if c.comentario.strip():
        L.append(f"Comentário do clínico: {c.comentario.strip()}")
    L += ["", "RELATO (desidentificado)"]
    if c.idade:
        L.append(f"Idade: {int(c.idade)} anos")
    L.append(c.relato_limpo())
    if c.sinais:
        L += ["", "SINAIS QUE PESARAM"] + [f"- {s}" for s in c.sinais]
    L += ["", f"PRÓXIMOS PASSOS ({encaminhamento.selo(c.nome_professora)})", p["resumo"]]
    L += [f"{i}. {x}" for i, x in enumerate(p["passos"], 1)]
    if p["voltar_se"]:
        L += ["", f"Orientação ao paciente: {p['voltar_se']}"]
    L += ["", "A cor é uma sugestão de apoio; a decisão é do clínico responsável."]
    if c.versao_modelo:
        L.append(f"Modelo da CamIA: versão {c.versao_modelo}. {c.metodo}".strip())
    return "\n".join(L) + "\n"


def pdf(c: CasoExportado) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape as e

    ss = getSampleStyleSheet()
    tinta, azul, cinza = colors.HexColor("#13262C"), colors.HexColor("#0B6F81"), colors.HexColor("#66787D")
    corpo = ParagraphStyle("c", parent=ss["Normal"], fontSize=10, leading=14, textColor=tinta)
    peq = ParagraphStyle("p", parent=corpo, fontSize=8.5, leading=11, textColor=cinza)
    tit = ParagraphStyle("t", parent=corpo, fontName="Helvetica-Bold", fontSize=16, leading=20)
    h = ParagraphStyle("h", parent=corpo, fontName="Helvetica-Bold", fontSize=11, textColor=azul,
                       spaceBefore=10, spaceAfter=3)
    n, p = c.nivel(), c.passos()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="Triagem CamIA")
    st = []
    if c.demo:
        st.append(Paragraph("<b>DEMONSTRAÇÃO: caso fictício, não é paciente real</b>", h))
    st.append(Paragraph('Triagem de urgência odontológica · Cam<font color="#0B6F81">IA</font>', tit))
    meta = f"{c.quando.strftime('%d/%m/%Y %H:%M')}"
    if c.codigo:
        meta += f" · caso {e(c.codigo)} na base local"
    st += [Paragraph(meta, peq), Spacer(1, 8)]
    faixa = Table([[Paragraph(f'<font color="{n["cor_texto"]}"><b>{e(triagem.ROTULO[c.cor_final].upper())}'
                              f' · {e(n["rotulo"])}</b></font>',
                              ParagraphStyle("f", parent=corpo, fontSize=14, leading=18)),
                    Paragraph(f'<font color="{n["cor_texto"]}">{e(n["definicao"])}</font>',
                              ParagraphStyle("fd", parent=corpo, fontSize=9, leading=12))]],
                  colWidths=[62 * mm, None])
    faixa.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(n["cor_hex"])),
                               ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 7),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    st.append(faixa)
    linhas = [["Confirmada por", QUEM.get(c.papel, c.papel)]]
    if classificacao.tempo_curto(n):
        linhas.append(["Tempo máximo de espera",
                       f"{classificacao.tempo_curto(n)} · {classificacao.CITACAO_CURTA_TEMPOS}"])
    if c.cor_sugerida:
        sug = _linha_cor(c.cor_sugerida) + (f", confiança {c.confianca}" if c.confianca else "")
        sug += " (igual à final)" if c.cor_sugerida == c.cor_final else " (o clínico alterou)"
        linhas.append(["Sugestão da CamIA", sug])
    if c.comentario.strip():
        linhas.append(["Comentário", c.comentario.strip()])
    if c.idade:
        linhas.append(["Idade", f"{int(c.idade)} anos"])
    tab = Table([[Paragraph(f"<b>{e(a)}</b>", corpo), Paragraph(e(b), corpo)] for a, b in linhas],
                colWidths=[42 * mm, None])
    tab.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#D9E1E3")),
                             ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    st += [Spacer(1, 8), tab]
    st.append(Paragraph("Relato (desidentificado)", h))
    for par in c.relato_limpo().split("\n"):
        if par.strip():
            st.append(Paragraph(e(par.strip()), corpo))
    if c.sinais:
        st.append(Paragraph("Sinais que pesaram", h))
        st += [Paragraph("• " + e(s), corpo) for s in c.sinais]
    st.append(Paragraph(f"Próximos passos · {e(encaminhamento.selo(c.nome_professora))}", h))
    st.append(Paragraph(f"<b>{e(p['resumo'])}</b>", corpo))
    st += [Paragraph(f"{i}. {e(x)}", corpo) for i, x in enumerate(p["passos"], 1)]
    if p["voltar_se"]:
        st += [Spacer(1, 4), Paragraph("<b>Orientação ao paciente:</b> " + e(p["voltar_se"]), corpo)]
    rod = "A cor é uma sugestão de apoio; a decisão é do clínico responsável."
    if c.versao_modelo:
        rod += f" Modelo da CamIA: versão {c.versao_modelo}."
    st += [Spacer(1, 14), Paragraph(e(rod), peq)]
    doc.build(st)
    return buf.getvalue()


def nome_arquivo(c: CasoExportado, ext: str) -> str:
    base = f"triagem_{c.quando.strftime('%Y%m%d_%H%M')}_{c.cor_final}"
    if c.codigo:
        base += f"_{c.codigo}"
    if c.demo:
        base = "DEMO_" + base
    return f"{base}.{ext}"
