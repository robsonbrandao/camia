"""
Gera um PDF SINTÉTICO no mesmo leiaute da "Impressão de Anamnese" da FOUSP,
para testar o conversor sem usar dados de paciente real.

Todos os nomes, números e datas abaixo são inventados. O conteúdo clínico
reproduz o exemplo de texto narrativo usado para desenhar o conversor.

    python tests/fixtures/gerar_anamnese_sintetica.py   # recria anamnese_sintetica.pdf
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SAIDA = Path(__file__).with_name("anamnese_sintetica.pdf")

CABECALHO = [
    "CNS: 000000000000000",
    "Registro: PA000000",
    "Impressão de Anamnese",
    "Anamnese: 00000",
    "Realização: 01/01/2026",
    "Impressão: 02/01/2026",
    "Cód. Unid.:",
    "Usuário: 0000000",
    "Nome: MARIA FICTICIA DE TESTE Sexo: Feminino",
    "RG: 000000000 Nasc.: 01/01/1990 Idade: 36 anos 0 meses 1 dias",
    "Disciplina: Pronto Atendimento Código: 36",
    "Operador: Profª Drª FULANA EXEMPLO Reg.: CROSP 00.000",
    "Responsável: Profª Drª FULANA EXEMPLO Reg.: CROSP 00.000",
    "CNS do Responsável: 000000000000000 CBO do Resp.: 223208",
    "Tipo: SETOR DE URGENCIA - Anamnese Validade: 180 dias",
]

PERGUNTAS = [
    ("Queixa principal odontológica :", None),
    (None, "Rosto inchado há mais ou menos uma semana, piora quando morde. Foi na AMA, "
           "passaram amoxicilina, tomou 4 dias."),
    ("Esta tomando algum remedio para dor de dente", "Sim"),
    ("Qual(is) os medicamentos utilizados para dor de dente?", "Dipirona"),
    ("Você está grávida?", "Não"),
    ("Quanto meses?", ""),
    ("Esta em tratamento medico atualmente?", "Não"),
    ("Alergia a medicamento", "Não"),
    ("Qual(is) medicamento(s) e qual foi a reacao?", ""),
    ("Alergia a anestesia", "Não"),
    ("Qual(is) anestésico(s) e qual foi a reação?", ""),
    ("Alergia a alimento", "Não"),
    ("Qual(is) os alimento(s) e qual foi a reacao?", ""),
    ("Alergia a algum outro produto?", "Não"),
    ("Qual(is) o(s) produto(s) e qual foi a reacao?", ""),
    ("Voce já foi submetido(a) a alguma cirurgia?", "Sim"),
    ("Qual(is) e quando", "laqueadura"),
    ("Já esteve hospitalizado?", "Sim"),
    ("Por que e quando?", "meningite quando criança"),
    ("Transfusao de sangue", "Não"),
    ("Por que e quando?", ""),
    ("Doou sangue", "Sim"),
    ("Por que e quando?", ""),
    ("#Qual(is) deste sintoma(s) tem ou ja teve", None),
    ("Hipertensão", "Não"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("cardiaca:", "Não"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Tosse", "Nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Tem alguma doença respiratória como: enfisema, bronquite, asma?", "Sim, rinite"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Disturbios renais", "Nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Diabetes", "Nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Desordem da tireoide:", "Não"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Desmaios", "Nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Tem alguma doença gástrica como: gastrite, úlcera?", "Não"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Epilepsia/Convulsão:", "Não"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Disturbio psicologico?", "nao"),
    ("Qual(is)?", ""),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Hemorragia", "Nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Hepatite ou disturbio hepatico", "Nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Tuberculose", "nao"),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("DST", "nao"),
    ("Qual(is)?", ""),
    ("Em caso positivo, qual medicamento utiliza?", ""),
    ("Voce apresenta perda ou ganho de peso mais de 5KG?", "Nao"),
    ("Voce tem ou teve algum outro sintoma?", "Nao"),
    ("Qual(is) sintoma(s) e qual(is) medicamento(s)?", ""),
    ("Tabagismo:", "nunca fumou"),
    ("Em caso afirmativo, utiliza mais que um tipo? Quantas vezes ao dia? Há quanto tempo?", ""),
    ("No caso de ex-fumante, há quanto tempo deixou de fumar?", ""),
    ("Etilismo", "socialmente"),
    ("Em caso de etilista cronico: Qual a quantidade e tipo de bebida consumida por dia, semana", None),
    (None, "ou mes?"),
    ("Em caso de ex etilista:ha quanto tempo parou de beber?", ""),
    ("Drogas Ilícitas:", "nunca usou drogas"),
    ("Em caso de usuário: Qual(is) o(s) tipo(s) de droga(s) que utiliza e qual a via de consumo?", ""),
    ("Em caso de ex-usuario de droga: Ha quanto tempo parou de usar", ""),
    ("Observacoes:", "Maria veio acompanhada, retorno marcado em 10/01/2026."),
]


def gerar(saida: Path = SAIDA) -> Path:
    c = canvas.Canvas(str(saida), pagesize=A4)
    larg, alt = A4
    y = alt - 40

    def linha(txt: str):
        nonlocal y
        if y < 50:
            c.showPage()
            y = alt - 40
        c.setFont("Helvetica", 8)
        c.drawString(36, y, txt)
        y -= 11

    for t in CABECALHO:
        linha(t)
    n = 0
    for pergunta, resposta in PERGUNTAS:
        if pergunta is None:
            linha(resposta)
            continue
        if pergunta.startswith("#"):
            linha(pergunta[1:])
            continue
        n += 1
        linha(f"{n}) {pergunta}" + (f" {resposta}" if resposta else ""))
    linha("Assinatura do Paciente/Responsável:")
    c.save()
    return saida


if __name__ == "__main__":
    print(gerar())
