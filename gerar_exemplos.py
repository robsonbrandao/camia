"""
Gera uma base de EXEMPLO (2 PDFs + 1 CSV + manifesto) só para testar o
pipeline. O conteúdo é ILUSTRATIVO, não validado clinicamente e sem doses:
substitua pelos documentos reais da professora antes de qualquer uso.

    python gerar_exemplos.py && python ingest.py
"""

from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak

BASE = Path(__file__).parent
AVISO = "DOCUMENTO DE EXEMPLO — conteúdo ilustrativo, não validado clinicamente."

DOCS = {
    "exemplo_protocolo_urgencia.pdf": [
        ("Protocolo de urgência — dor de origem pulpar",
         ["Na pulpite reversível a dor é provocada por estímulo (frio, doce) e cessa "
          "logo após a remoção do estímulo. Não há dor espontânea nem dor à percussão.",
          "Na pulpite irreversível sintomática a dor é espontânea, intensa, pode ser "
          "pulsátil e piora à noite ou ao deitar; o estímulo térmico provoca dor que "
          "persiste após a remoção do estímulo.",
          "Conduta de urgência na pulpite irreversível: anestesia, isolamento absoluto, "
          "acesso coronário e pulpotomia ou pulpectomia conforme o tempo disponível, "
          "seguida de curativo de demora e selamento provisório. Agendar retorno para "
          "continuidade do tratamento endodôntico."]),
        ("Abscesso periapical agudo",
         ["Sinais: dor intensa à percussão e à palpação apical, sensação de dente "
          "crescido, possível edema localizado e mobilidade. Teste de vitalidade negativo.",
          "Conduta: drenagem via canal quando possível, ou incisão e drenagem se houver "
          "flutuação. Avaliar sinais sistêmicos (febre, linfadenopatia, trismo, edema "
          "que se espalha). Sinais sistêmicos ou edema em espaço fascial exigem "
          "avaliação imediata do supervisor e possível encaminhamento hospitalar.",
          "A prescrição de antibiótico não substitui a drenagem e só é indicada na "
          "presença de envolvimento sistêmico, sempre definida com o supervisor."]),
    ],
    "exemplo_biosseguranca_e_risco.pdf": [
        ("Avaliação de risco antes do atendimento",
         ["Aferir pressão arterial em todo paciente com histórico cardiovascular. "
          "Classificar o estado físico pela escala ASA (I a VI).",
          "Pacientes em uso de anticoagulantes: perguntar qual medicamento e a data do "
          "último exame de coagulação; não suspender a medicação por conta própria; "
          "discutir com o supervisor antes de procedimentos cruentos.",
          "Gestantes: o segundo trimestre é o período mais seguro para procedimentos "
          "eletivos; urgências devem ser atendidas em qualquer trimestre."]),
        ("Biossegurança",
         ["Higienização das mãos, uso de EPI completo (luvas, máscara, óculos, gorro, "
          "avental), antissepsia intra e extraoral e isolamento absoluto quando indicado.",
          "Conferir com o supervisor o anestésico escolhido antes de aplicar."]),
    ],
}

CASOS = """id_caso,idade,sexo,queixa,diagnostico_final,conduta,desfecho
C-0001,34,F,dor espontânea noturna no 36,pulpite irreversível sintomática,pulpectomia + curativo de demora,retorno sem dor em 7 dias
C-0002,52,M,dor ao mastigar e dente crescido no 46,abscesso periapical agudo,drenagem via canal,melhora em 48h
C-0003,27,F,sensibilidade ao frio que passa rápido no 14,pulpite reversível,remoção de cárie + restauração provisória,sem dor no retorno
C-0004,61,M,edema em face e febre,abscesso com envolvimento sistêmico,encaminhado ao hospital após avaliação do supervisor,internado 2 dias
"""

MANIFESTO_DOCS = """arquivo,titulo,tipo,ano,validado_por,ativo
exemplo_protocolo_urgencia.pdf,Protocolo de urgência (EXEMPLO),protocolo,2026,Profa responsável,1
exemplo_biosseguranca_e_risco.pdf,Biossegurança e risco (EXEMPLO),protocolo,2026,Profa responsável,1
"""

MANIFESTO_CASOS = """arquivo,titulo,tipo,ano,validado_por,ativo
casos_exemplo.csv,Casos clínica-escola (EXEMPLO),casos,2026,Profa responsável,1
"""


def main():
    st = getSampleStyleSheet()
    (BASE / "documentos").mkdir(exist_ok=True)
    (BASE / "casos").mkdir(exist_ok=True)
    for nome, paginas in DOCS.items():
        el = []
        for i, (titulo, pars) in enumerate(paginas):
            if i:
                el.append(PageBreak())
            el += [Paragraph(AVISO, st["Italic"]), Spacer(1, 8),
                   Paragraph(titulo, st["Heading1"])]
            el += [Paragraph(p, st["BodyText"]) for p in pars]
        SimpleDocTemplate(str(BASE / "documentos" / nome), pagesize=A4).build(el)
    (BASE / "casos" / "casos_exemplo.csv").write_text(CASOS, encoding="utf-8")
    (BASE / "documentos" / "fontes.csv").write_text(MANIFESTO_DOCS, encoding="utf-8")
    (BASE / "casos" / "fontes.csv").write_text(MANIFESTO_CASOS, encoding="utf-8")
    print("Exemplos criados em documentos/ e casos/. Agora rode: python ingest.py")


if __name__ == "__main__":
    main()
