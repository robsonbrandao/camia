"""
Fluxo universal de atendimento (os 12 passos) + ponte para o conector da base.

A busca de conteudo ("cola") agora passa pelo conector plugavel em
kb_connector.py. Aqui ficam apenas a espinha dorsal do atendimento e a
funcao buscar_na_base, que o app ja consome.
"""

from kb_connector import connector, selo_de

FLUXO_UNIVERSAL = [
    {
        "chave": "recepcao",
        "icone": "doctor_child.png",
        "titulo": "Recepção e identificação",
        "nivel1": "Confirme o paciente, a queixa principal e o motivo da visita. "
                  "Cumprimente com calma e confirme os dados antes de seguir.",
    },
    {
        "chave": "anamnese",
        "icone": "doctor_clipboard.png",
        "titulo": "Anamnese",
        "nivel1": "Reveja histórico médico e odontológico, alergias, medicações, "
                  "comorbidades, gestação e hábitos. Confirme se algo mudou hoje.",
    },
    {
        "chave": "risco",
        "icone": "thermometer.png",
        "titulo": "Avaliação de risco / sinais vitais",
        "nivel1": "Identifique se há condição sistêmica que altere a conduta ou "
                  "contraindique o procedimento.",
        "alerta": "Em sinal de risco grave (via aérea, anafilaxia, hemorragia não "
                  "controlada): pare o fluxo e acione o supervisor e o protocolo de emergência.",
    },
    {
        "chave": "exame_clinico",
        "icone": "magnifier.png",
        "titulo": "Exame clínico",
        "nivel1": "Faça inspeção extra e intraoral: inspeção, palpação, percussão e mobilidade.",
    },
    {
        "chave": "exames_complementares",
        "icone": "line_graph.png",
        "titulo": "Exames complementares",
        "nivel1": "Solicite radiografias e testes (ex.: vitalidade pulpar) quando indicados.",
    },
    {
        "chave": "hipotese",
        "icone": "confused_tablet.png",
        "titulo": "Hipótese diagnóstica",
        "nivel1": "Organize os achados em hipóteses. Não feche diagnóstico de forma autônoma — "
                  "alinhe com o supervisor.",
    },
    {
        "chave": "plano",
        "icone": "woman_laptop.png",
        "titulo": "Plano de tratamento / conduta",
        "nivel1": "Defina a conduta da emergência conforme a base da professora.",
    },
    {
        "chave": "consentimento",
        "icone": "signing.png",
        "titulo": "Consentimento e comunicação",
        "nivel1": "Explique ao paciente, em linguagem simples, o que será feito e por quê.",
    },
    {
        "chave": "biosseguranca",
        "icone": "capsule.png",
        "titulo": "Preparo e biossegurança",
        "nivel1": "Paramentação, anti-sepsia, isolamento do campo e anestesia.",
    },
    {
        "chave": "execucao",
        "icone": "syringe.png",
        "titulo": "Execução do procedimento",
        "nivel1": "Siga a técnica passo a passo. Em dúvida, peça a cola ou chame o supervisor.",
    },
    {
        "chave": "pos_operatorio",
        "icone": "doctor_bed.png",
        "titulo": "Orientações pós-operatórias",
        "nivel1": "Oriente cuidados, prescrição (sob supervisão) e sinais de alerta.",
    },
    {
        "chave": "registro",
        "icone": "cork_notes.png",
        "titulo": "Registro e encaminhamento",
        "nivel1": "Documente em prontuário e defina retorno ou encaminhamento.",
    },
]


def buscar_na_base(chave: str):
    """
    Retorna {"detalhe","fonte",...} do conector, ou None se nao existir.
    Nunca fabrica conteudo: ausencia -> None -> app recomenda supervisor.
    """
    item = connector.buscar(chave)
    if item is None:
        return None
    return item.to_dict()


def buscar_todas_na_base(chave: str, contexto: str = ""):
    """
    Retorna TODAS as colas validadas do passo (varias fontes), cada uma
    com seu 'selo' de origem para a UI. Lista vazia se nao houver nada.
    Nunca inventa: o que nao esta na base nao aparece.
    """
    resultado = []
    try:
        itens = connector.buscar_todas(chave, contexto)
    except TypeError:  # conector antigo, sem contexto
        itens = connector.buscar_todas(chave)
    for item in itens:
        d = item.to_dict()
        d["selo"] = selo_de(item.tipo)
        resultado.append(d)
    return resultado
