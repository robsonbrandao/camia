"""
Exportação do atendimento para o SUS (EXEMPLO, NÃO HOMOLOGADO).

Dois formatos, ambos só gerados em arquivo; a CamIA não envia nada:

1. e-SUS APS / PEC (LEDI APS 8.7.5, Ficha de Atendimento Odontológico)
   JSON com os MESMOS nomes de campo e códigos do dicionário oficial
   (FichaAtendimentoOdontologicoMaster / Child). Para o envio real, este
   conteúdo precisa ser serializado em Thrift ou XML (arquivo .esus) e
   transmitido à API do PEC do município (POST /api/v1/recebimento/ficha),
   com credencial criada pelo administrador da instalação.
   https://integracao.esusaps.bridge.ufsc.tech/ledi/documentacao/estrutura_arquivos/dicionario-fao.html

2. RNDS (estilo do Registro de Atendimento Clínico, RAC)
   Bundle FHIR R4 do tipo "document" com Composition, Encounter, Condition,
   Procedure, Observation (cor da triagem) e CarePlan (retorno). O RAC foi
   instituído pela Portaria GM/MS 8.347/2025; o guia de implementação FHIR
   ainda está em construção, então perfis e sistemas de código aqui são
   referências para conferir no guia oficial, não uma implementação validada.
   O envio à RNDS exige credenciamento no Portal de Serviços do DATASUS e
   certificado digital ICP-Brasil; na prática quem envia é o PEC.

Identificação do paciente e do profissional (CPF/CNS, data de nascimento,
CNES, INE, município) NUNCA saem da CamIA: aparecem como "PREENCHER_NO_PEC".
O texto livre é mascarado com exportar_caso.desidentificar.
"""

from __future__ import annotations

import datetime as dt
import json
import uuid

import atendimento as at
import exportar_caso
import triagem

PREENCHER = "PREENCHER_NO_PEC"
VERSAO_LEDI = "LEDI APS 8.7.5 (e-SUS APS PEC 5.6.2+)"
AVISO = ("EXEMPLO NÃO HOMOLOGADO gerado pela CamIA. Não foi enviado a nenhum sistema. "
         "Dados de identificação marcados PREENCHER_NO_PEC devem ser completados no PEC da unidade.")

# Sistemas de código (conferir no guia da RNDS antes de qualquer envio real)
SIS_CID10 = "http://www.saude.gov.br/fhir/r4/CodeSystem/BRCID10"
SIS_CIAP2 = "http://www.saude.gov.br/fhir/r4/CodeSystem/BRCIAP2"
SIS_SIGTAP = "http://www.saude.gov.br/fhir/r4/CodeSystem/BRTabelaSUS"
SIS_CBO = "http://www.saude.gov.br/fhir/r4/CodeSystem/BRCBO"
SIS_CAMIA = "urn:camia:codigos"


def _ms(d: dt.datetime) -> int:
    return int(d.timestamp() * 1000)


def _turno(d: dt.datetime) -> int:
    return 1 if d.hour < 12 else 2 if d.hour < 18 else 3


def _uuid(a: at.Atendimento, sufixo: str = "") -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"camia:{a.codigo}:{a.inicio}:{sufixo}"))


def _problemas_ledi(a: at.Atendimento) -> list[dict]:
    out = []
    for p in a.problemas:
        sis, cod = p.split(":", 1)
        out.append({("cid10" if sis == "CID10" else "ciap"): cod, "situacao": 0, "isAvaliado": True})
    return out


# ------------------------------------------------------------------ conferência
def pendencias_ledi(a: at.Atendimento) -> list[str]:
    """Regras do dicionário LEDI que a CamIA consegue checar (as de identificação ficam para o PEC)."""
    p = []
    cond = a.condutas_finais()
    if not cond:
        p.append("Marque pelo menos uma conduta/desfecho (ex.: alta do episódio ou retorno).")
    if not a.vigilancia:
        p.append("Marque pelo menos um item de vigilância em saúde bucal (ou 'Não identificado').")
    if not a.problemas:
        p.append("Marque pelo menos um problema/condição avaliado (CID-10 ou CIAP-2).")
    if 15 in cond:
        p.append("'Tratamento concluído' só vale em primeira consulta programática ou retorno, não na urgência.")
    if 17 in cond and at.RETORNO in cond:
        p.append("Não marque 'Alta do episódio' junto com 'Retorno para consulta agendada'.")
    if a.gestante and a.sexo == "M":
        p.append("Gestante não pode ser marcado para sexo masculino.")
    for sig, q in a.procedimentos.items():
        por = at.PROCEDIMENTOS.get(sig, ("", "", ""))[2]
        if q < 1 or q > at.MAX_QTD.get(por, 1):
            p.append(f"Quantidade inválida para {at.PROCEDIMENTOS.get(sig, ('', sig))[1]}: {q}.")
    if a.fim and a.data_fim() < a.data_inicio():
        p.append("O fim do atendimento está antes do início.")
    return p


# ------------------------------------------------------------------ e-SUS APS (LEDI)
def ficha_ledi(a: at.Atendimento) -> dict:
    ini, fim = a.data_inicio(), a.data_fim()
    child = {
        "dtNascimento": PREENCHER,
        "cpfCidadao": PREENCHER,
        "stCidadaoNaoPossuiCpf": False,
        "numProntuario": PREENCHER,
        "sexo": at.SEXO_LEDI.get(a.sexo, 4),
        "gestante": bool(a.gestante) if a.sexo != "M" else False,
        "necessidadesEspeciais": bool(a.necessidades_especiais),
        "localAtendimento": a.local,
        "tipoAtendimento": a.tipo_atendimento,
        "tiposConsultaOdonto": [],
        "tiposVigilanciaSaudeBucal": a.vigilancia or [99],
        "tiposEncamOdonto": a.condutas_finais(),
        "tiposFornecimOdonto": a.fornecimento,
        "procedimentosRealizados": [{"coMsProcedimento": s, "quantidade": int(q)} for s, q in a.procedimentos.items()],
        "problemasCondicoes": _problemas_ledi(a),
        "turno": _turno(ini),
        "dataHoraInicialAtendimento": _ms(ini),
        "dataHoraFinalAtendimento": _ms(fim),
    }
    if a.sexo == "M":
        child.pop("gestante")           # regra do LEDI: não preencher para sexo masculino
    return {
        "_aviso": AVISO,
        "_layout": VERSAO_LEDI,
        "_formato_envio": "Serializar em Thrift ou XML (arquivo <uuidFicha>.esus) e enviar à API do PEC: "
                          "POST [url_instalacao]/api/v1/recebimento/ficha",
        "_fora_da_ficha": {
            "observacao": "A ficha odontológica do LEDI não tem campo de texto livre nem de complicação. "
                          "Estes itens ficam no prontuário/PEC e seguem no pacote FHIR (RAC).",
            "cor_triagem": a.cor_triagem,
            "complicacao": _complicacao_txt(a),
            "retorno_em_dias": a.retorno_dias if a.retorno else None,
            "retorno_motivo": exportar_caso.desidentificar(a.retorno_motivo) if a.retorno else "",
        },
        "_pendencias": pendencias_ledi(a),
        "FichaAtendimentoOdontologicoMaster": {
            "uuidFicha": _uuid(a, "ledi"),          # o LEDI recomenda prefixar com o CNES (até 44 caracteres)
            "tpCdsOrigem": 3,
            "headerTransport": {
                "lotacaoFormPrincipal": {"profissionalCNS": PREENCHER, "cboCodigo_2002": a.cbo,
                                         "cnes": PREENCHER, "ine": PREENCHER},
                "dataAtendimento": _ms(ini),
                "codigoIbgeMunicipio": PREENCHER,
            },
            "atendimentosOdontologicos": [child],
        },
    }


def _complicacao_txt(a: at.Atendimento) -> str:
    if not a.complicacao:
        return "Sem complicação"
    partes = [", ".join(a.complicacao_tipos)] if a.complicacao_tipos else []
    if a.complicacao_descricao.strip():
        partes.append(exportar_caso.desidentificar(a.complicacao_descricao))
    if a.complicacao_conduta.strip():
        partes.append("Conduta: " + exportar_caso.desidentificar(a.complicacao_conduta))
    return " | ".join(partes) or "Complicação sem detalhe"


# ------------------------------------------------------------------ RNDS (FHIR, estilo RAC)
def _cc(sistema: str, codigo: str, texto: str) -> dict:
    return {"coding": [{"system": sistema, "code": codigo, "display": texto}], "text": texto}


def _entry(rid: str, recurso: dict) -> dict:
    recurso["id"] = rid
    return {"fullUrl": f"urn:uuid:{rid}", "resource": recurso}


def bundle_fhir(a: at.Atendimento) -> dict:
    ini, fim = a.data_inicio(), a.data_fim()
    ref = lambda rid: {"reference": f"urn:uuid:{rid}"}  # noqa: E731
    pid, eid, cid, oid = (_uuid(a, x) for x in ("pac", "enc", "comp", "cor"))
    entries, secoes = [], []

    paciente = {"resourceType": "Patient",
                "identifier": [{"system": "http://rnds.saude.gov.br/fhir/r4/NamingSystem/cpf", "value": PREENCHER}],
                "gender": {"F": "female", "M": "male"}.get(a.sexo, "unknown")}
    entries.append(_entry(pid, paciente))

    encontro = {"resourceType": "Encounter", "status": "finished" if a.situacao == "finalizado" else "in-progress",
                "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB",
                          "display": "ambulatorial"},
                "type": [_cc(SIS_CAMIA, f"tipoAtendimento-{a.tipo_atendimento}",
                             at.TIPO_ATENDIMENTO.get(a.tipo_atendimento, ""))],
                "priority": _cc(SIS_CAMIA, f"cor-{a.cor_triagem or 'sem'}",
                                f"Classificação de risco: {triagem.ROTULO.get(a.cor_triagem, 'não informada')}"),
                "subject": ref(pid),
                "participant": [{"type": [{"text": at.PAPEIS.get(a.papel, a.papel)}],
                                 "individual": {"display": f"CBO {a.cbo} {at.CBO.get(a.cbo, '')}".strip()}}],
                "period": {"start": ini.isoformat(), "end": fim.isoformat()},
                "serviceProvider": {"identifier": {"system": "CNES", "value": PREENCHER}}}
    entries.append(_entry(eid, encontro))
    secoes.append({"title": "Contato assistencial", "entry": [ref(eid)]})

    cor = {"resourceType": "Observation", "status": "final", "code": {"text": "Classificação de risco (cor)"},
           "subject": ref(pid), "encounter": ref(eid), "effectiveDateTime": ini.isoformat(),
           "valueCodeableConcept": {"text": triagem.ROTULO.get(a.cor_triagem, "não informada")}}
    entries.append(_entry(oid, cor))
    secoes.append({"title": "Classificação de risco", "entry": [ref(oid)]})

    cond_refs = []
    for p in a.problemas:
        sis, cod = p.split(":", 1)
        rid = _uuid(a, f"cond:{p}")
        entries.append(_entry(rid, {
            "resourceType": "Condition",
            "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                           "code": "active"}]},
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-category",
                                      "code": "encounter-diagnosis"}]}],
            "code": _cc(SIS_CID10 if sis == "CID10" else SIS_CIAP2, cod, at.PROBLEMAS.get(p, cod)),
            "subject": ref(pid), "encounter": ref(eid)}))
        cond_refs.append(ref(rid))
    secoes.append({"title": "Problemas/diagnósticos avaliados", "entry": cond_refs} if cond_refs else
                  {"title": "Problemas/diagnósticos avaliados", "emptyReason": {"text": "não informado"}})

    proc_refs = []
    compl = _complicacao_txt(a) if a.complicacao else None
    for sig, q in a.procedimentos.items():
        ab, desc, _ = at.PROCEDIMENTOS.get(sig, ("", sig, ""))
        rid = _uuid(a, f"proc:{sig}")
        proc = {"resourceType": "Procedure", "status": "completed", "code": _cc(SIS_SIGTAP, sig, desc),
                "subject": ref(pid), "encounter": ref(eid), "performedDateTime": ini.isoformat(),
                "note": [{"text": f"quantidade: {q}" + (f"; dentes: {a.dentes}" if a.dentes.strip() else "")}]}
        if compl:
            proc["complication"] = [{"text": compl}]
        entries.append(_entry(rid, proc))
        proc_refs.append(ref(rid))
    if proc_refs:
        secoes.append({"title": "Procedimentos realizados", "entry": proc_refs})

    if compl:
        rid = _uuid(a, "complicacao")
        entries.append(_entry(rid, {
            "resourceType": "Condition",
            "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                           "code": "active"}]},
            "category": [{"text": "complicação do atendimento"}],
            "code": {"text": compl}, "subject": ref(pid), "encounter": ref(eid)}))
        secoes.append({"title": "Complicações", "entry": [ref(rid)]})

    plano = {"resourceType": "CarePlan", "status": "active", "intent": "plan", "subject": ref(pid),
             "encounter": ref(eid), "title": "Conduta e seguimento",
             "activity": [{"detail": {"status": "not-started", "code": {"text": at.CONDUTA[c]}}}
                          for c in a.condutas_finais()]}
    if a.retorno:
        d = a.data_retorno()
        plano["activity"].append({"detail": {
            "status": "scheduled", "code": {"text": "Retorno"},
            "scheduledString": f"em até {a.retorno_dias} dias (até {d.strftime('%d/%m/%Y')})",
            "description": exportar_caso.desidentificar(a.retorno_motivo)}})
    nota = ("Medicamentos: " + ", ".join(a.medicamentos) + ". ") if a.medicamentos else ""
    if a.prescricao.strip():
        nota += "Prescrição/orientações: " + exportar_caso.desidentificar(a.prescricao)
    if nota:
        plano["note"] = [{"text": nota.strip()}]
    pl_id = _uuid(a, "plano")
    entries.append(_entry(pl_id, plano))
    secoes.append({"title": "Plano de cuidado e seguimento", "entry": [ref(pl_id)]})

    if a.informacoes_clinicas.strip():
        secoes.append({"title": "Informações clínicas",
                       "text": {"status": "generated",
                                "div": '<div xmlns="http://www.w3.org/1999/xhtml">'
                                       + _html(exportar_caso.desidentificar(a.informacoes_clinicas)) + "</div>"}})

    comp = {"resourceType": "Composition", "status": "final" if a.situacao == "finalizado" else "preliminary",
            "type": {"coding": [{"system": SIS_CAMIA, "code": "RAC",
                                 "display": "Registro de Atendimento Clínico (estilo RNDS)"}],
                     "text": "Registro de Atendimento Clínico"},
            "subject": ref(pid), "encounter": ref(eid), "date": fim.isoformat(),
            "author": [{"identifier": {"system": "CNES", "value": PREENCHER}}],
            "title": f"Atendimento odontológico de urgência {a.codigo}",
            "section": secoes}
    entries.insert(0, _entry(cid, comp))
    return {"resourceType": "Bundle", "id": _uuid(a, "bundle"),
            "meta": {"tag": [{"system": SIS_CAMIA, "code": "nao-homologado", "display": AVISO}]},
            "identifier": {"system": "urn:camia:atendimento", "value": a.codigo},
            "type": "document", "timestamp": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "entry": entries}


def _html(t: str) -> str:
    import html
    return "<p>" + html.escape(t).replace("\n", "<br/>") + "</p>"


# ------------------------------------------------------------------ resumo legível
def resumo_texto(a: at.Atendimento) -> str:
    l = [f"CamIA · Atendimento {a.codigo}" + (" (DEMONSTRAÇÃO)" if a.demo else ""),
         f"Caso da triagem: {a.caso_codigo or ('demonstração' if a.demo else '-')}  ·  Cor: {triagem.ROTULO.get(a.cor_triagem, '-')}",
         f"Início: {a.data_inicio():%d/%m/%Y %H:%M}  ·  Fim: {a.data_fim():%d/%m/%Y %H:%M}  ·  "
         f"{at.TIPO_ATENDIMENTO.get(a.tipo_atendimento, '')}",
         f"Responsável: {at.PAPEIS.get(a.papel, a.papel)} (CBO {a.cbo})", ""]
    if a.espera_min() is not None:
        l.insert(3, f"Chegada: {a.data_chegada():%d/%m/%Y %H:%M}  ·  Espera até o início: {a.espera_min()} min")
    if a.palavras_chave:
        l.append("Dados do caso: " + " · ".join(a.palavras_chave))
    if a.perguntas_rapidas:
        l.append("Perguntas rápidas: " + " · ".join(a.perguntas_rapidas))
    if a.destino_triagem:
        l.append(f"Direcionamento sugerido na triagem: {a.destino_triagem}")
    if a.hipoteses_triagem:
        l.append("Hipóteses da triagem (não são diagnóstico): " + "; ".join(a.hipoteses_triagem))
    if a.informacoes_clinicas.strip():
        l += ["Informações clínicas:", exportar_caso.desidentificar(a.informacoes_clinicas)]
    l.append("Problemas avaliados: " + ("; ".join(at.PROBLEMAS.get(p, p) for p in a.problemas) or "-"))
    l.append("Vigilância em saúde bucal: " + (", ".join(at.VIGILANCIA[v] for v in a.vigilancia) or "-"))
    if a.procedimentos:
        l.append("Procedimentos (SIGTAP):")
        l += [f"  - {s} {at.PROCEDIMENTOS.get(s, ('', s))[1]} × {q}" for s, q in a.procedimentos.items()]
        if a.dentes.strip():
            l.append(f"  Dentes: {a.dentes}")
    if a.medicamentos:
        l.append("Medicamentos: " + ", ".join(a.medicamentos))
    if a.prescricao.strip():
        l.append("Prescrição/orientações: " + exportar_caso.desidentificar(a.prescricao))
    l.append("Complicação: " + _complicacao_txt(a))
    l.append("Conduta: " + (", ".join(at.CONDUTA[c] for c in a.condutas_finais()) or "-"))
    if a.retorno:
        l.append(f"Retorno: em até {a.retorno_dias} dias (até {a.data_retorno():%d/%m/%Y})"
                 + (f". Motivo: {exportar_caso.desidentificar(a.retorno_motivo)}" if a.retorno_motivo.strip() else ""))
    else:
        l.append("Retorno: não precisa")
    l += ["", "Sem identificação do paciente. " + AVISO]
    return "\n".join(l)


def json_bytes(d: dict) -> bytes:
    return json.dumps(d, ensure_ascii=False, indent=2).encode("utf-8")
