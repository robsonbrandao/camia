"""
Geração do relatório final do atendimento em PDF (reportlab).
Paleta alinhada à interface: tinta escura + azul USP (#1094AB / #0B6F81).
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, HRFlowable
)

import datetime as dt


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle(name="CamiaTitle", parent=ss["Title"],
                          textColor=colors.HexColor("#13262C"), fontSize=20, spaceAfter=4,
                          alignment=0, fontName="Helvetica-Bold"))
    ss.add(ParagraphStyle(name="CamiaH", parent=ss["Heading2"],
                          textColor=colors.HexColor("#0B6F81"), fontSize=12.5, spaceBefore=10))
    ss.add(ParagraphStyle(name="Small", parent=ss["Normal"], fontSize=8.5,
                          textColor=colors.HexColor("#66787D")))
    ss.add(ParagraphStyle(name="Body", parent=ss["Normal"], fontSize=10, leading=14))
    ss.add(ParagraphStyle(name="Cond", parent=ss["Normal"], fontSize=10, leading=14,
                          leftIndent=10, textColor=colors.HexColor("#3D5258")))
    return ss


def _fmt_dt(iso: str) -> str:
    try:
        return dt.datetime.fromisoformat(iso).strftime("%d/%m/%Y %H:%M")
    except Exception:
        return iso or "—"


def gerar_pdf(dados: dict, caminho: str, avatar_path: str | None = None):
    doc = SimpleDocTemplate(
        caminho, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=16 * mm, bottomMargin=16 * mm,
    )
    ss = _styles()
    story = []

    # Cabeçalho com a logo da CamIA (assets/marca); sem ela, o avatar antigo
    import marca
    from pathlib import Path
    header_cells = []
    if Path(marca.ICONE).exists():
        header_cells.append(Image(marca.ICONE, width=18 * mm, height=18 * mm))
    elif avatar_path:
        try:
            header_cells.append(Image(avatar_path, width=16 * mm, height=20 * mm))
        except Exception:
            header_cells.append(Paragraph("", ss["Body"]))
    else:
        header_cells.append(Paragraph("", ss["Body"]))

    titulo_block = [
        Paragraph('Cam<font color="#D6246E">IA</font>', ss["CamiaTitle"]),
        Paragraph("Relatório educacional de atendimento — clínica-escola", ss["Small"]),
        Paragraph("Documento de apoio ao aprendizado. Não substitui prontuário "
                  "nem julgamento clínico do supervisor.", ss["Small"]),
    ]
    t = Table([[header_cells[0], titulo_block]], colWidths=[20 * mm, 152 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(t)
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", color=colors.HexColor("#1094AB"), thickness=1.6))
    story.append(Spacer(1, 8))

    # Identificação
    ident = [
        ["Cirurgião (aluno)", dados.get("cirurgiao", "—")],
        ["Período/semestre", dados.get("periodo", "—")],
        ["Paciente (ID)", dados.get("paciente", "—")],
        ["Início", _fmt_dt(dados.get("iniciado_em", ""))],
        ["Encerramento", _fmt_dt(dados.get("encerrado_em", ""))],
    ]
    ti = Table(ident, colWidths=[42 * mm, 130 * mm])
    ti.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EDF6F8")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#0B6F81")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D9E1E3")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    ti.hAlign = "LEFT"
    story.append(ti)

    # Documentação clínica redigida com apoio da IA (se houver)
    doc_clinica = dados.get("doc_clinica", "")
    if doc_clinica:
        story.append(Paragraph("Documentação clínica do caso", ss["CamiaH"]))
        for par in doc_clinica.split("\n"):
            if par.strip():
                story.append(Paragraph(par.strip(), ss["Body"]))
        story.append(Paragraph(
            "<i>Texto redigido com apoio da IA a partir das anotações do aluno.</i>",
            ss["Small"]))

    # Classificação de urgência por cores
    cu = dados.get("classificacao_urgencia")
    story.append(Paragraph("Classificação de urgência", ss["CamiaH"]))
    if cu:
        faixa = Table([[Paragraph(f'<font color="{cu["cor_texto"]}"><b>{cu["rotulo"].upper()}</b></font>', ss["Body"]),
                        Paragraph(f'<font color="{cu["cor_texto"]}">{cu["definicao"]}</font>', ss["Body"])]],
                      colWidths=[38 * mm, None])
        faixa.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(cu["cor_hex"])),
                                   ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6),
                                   ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story.append(faixa)
        if cu.get("tempo_curto"):
            story.append(Paragraph(f"<b>Tempo máximo de espera:</b> {cu['tempo_curto']}", ss["Body"]))
        story.append(Paragraph(f"Registrada às {cu.get('hora','')} · Fonte: {cu.get('fonte','')}", ss["Small"]))
    else:
        story.append(Paragraph("Não classificada neste atendimento.", ss["Body"]))

    # Anamnese
    a = dados.get("anamnese", {})
    story.append(Paragraph("Anamnese", ss["CamiaH"]))
    campos = [
        ("Queixa principal", a.get("queixa")),
        ("Histórico médico/odontológico", a.get("historico")),
        ("Sinais e sintomas", a.get("sinais")),
        ("Alergias", a.get("alergias")),
        ("Medicações em uso", a.get("medicacoes")),
        ("Comorbidades / gestação / hábitos", a.get("comorbidades")),
        ("Outras observações", a.get("outros")),
    ]
    for rotulo, valor in campos:
        story.append(Paragraph(f"<b>{rotulo}:</b> {valor or '—'}", ss["Body"]))

    # Passos executados
    story.append(Paragraph("Passos executados", ss["CamiaH"]))
    passos = dados.get("passos_feitos", {})
    # chaves podem vir como str (json) ou int
    chaves = sorted(passos.keys(), key=lambda k: int(k))
    if chaves:
        for k in chaves:
            p = passos[k]
            cola = " · consultou a cola" if p.get("cola") else ""
            story.append(Paragraph(f"<b>{int(k)+1}. {p.get('titulo','')}</b>{cola}", ss["Body"]))
            story.append(Paragraph(p.get("conduta") or "<i>(sem registro de conduta)</i>", ss["Cond"]))
    else:
        story.append(Paragraph("Nenhum passo registrado.", ss["Body"]))

    # Notas rápidas
    story.append(Paragraph("Notas rápidas do atendimento", ss["CamiaH"]))
    notas = dados.get("notas", [])
    if notas:
        for n in notas:
            story.append(Paragraph(f"<b>{n.get('hora','')}</b> — {n.get('texto','')}", ss["Body"]))
    else:
        story.append(Paragraph("Nenhuma nota registrada.", ss["Body"]))

    # Aprendizado
    story.append(Paragraph("O que o aluno leva deste caso (aprendizado)", ss["CamiaH"]))
    story.append(Paragraph(dados.get("aprendizado") or "—", ss["Body"]))

    # Rodapé / governança
    story.append(Spacer(1, 12))
    story.append(HRFlowable(width="100%", color=colors.HexColor("#D9E1E3"), thickness=0.6))
    story.append(Paragraph(
        "Registro compatível com ciência aberta: sessão arquivada em formato estruturado "
        "e auditável, com anonimização do paciente (LGPD). Toda conduta sugerida pela CamIA "
        "é rastreável à base curada da professora.", ss["Small"]))

    doc.build(story)
    return caminho
