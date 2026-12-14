# Integração CamIA ↔ ROMEO (proposta)

**Situação:** proposta. O ROMEO ainda não tem API. A CamIA traz um ROMEO
simulado (pacientes fictícios) para demonstrar o fluxo.

## Ideia

O ROMEO continua dono do paciente (cadastro, CPF, prontuário). A CamIA é uma
camada de IA: recebe o caso **sem identificação**, faz a triagem, a fila e o
apoio ao atendimento, e devolve o resultado **pelo código do caso**. A tabela
código ↔ paciente fica só no ROMEO.

```
ROMEO (identificado)            fronteira (API)                 CamIA (anônimo)
cadastro + anamnese  ── GET anamneses-novas ──▶  código + relato limpo  → fila, box, atendimento
prontuário  ◀── POST atendimentos/{código} ──  cor, ajuste, procedimentos, medicamentos, FHIR
```

## Rotas (JSON por HTTP)

Todas com `Authorization: Bearer <token>`.

| Método e rota | Corpo / resposta |
|---|---|
| `GET /camia/v1/status` | `{"sistema", "api", "anamneses_novas"}` |
| `GET /camia/v1/anamneses-novas?limite=10` | `[{"codigo": "RC-3A7F91", "relato": "...", "idade": 35, "sexo": "F"}]` |
| `POST /camia/v1/anamneses/{codigo}/recebida` | `{}` → `{"ok": true}` (a CamIA já pôs na fila) |
| `POST /camia/v1/atendimentos/{codigo}` | devolução (abaixo) → `{"ok": true, "prontuario_atualizado": true}` |

Erros: `401` token inválido, `404` código desconhecido, `503` ROMEO fora do ar
(a CamIA guarda e reenvia depois). Reenviar o mesmo código substitui a
devolução anterior (idempotente).

## O que o ROMEO tira antes de entregar

Nome do paciente (e partes do nome), outros nomes próprios (acompanhante),
CPF e números longos, datas, telefone e endereço. Vai a **idade em anos** no
lugar da data de nascimento. A CamIA aplica a própria máscara de novo ao
receber (dupla proteção).

## Devolução (resumo)

```json
{
  "codigo_caso": "RC-3A7F91",
  "desfecho": "Finalizado",
  "triagem": {"cor_ia": "laranja", "cor_final": "vermelho", "ajustada_no_box": true,
              "ajustes": [{"de": "laranja", "para": "vermelho", "motivo": "...", "box": 3}],
              "confianca_ia": "baixa", "pediu_ajuda_professora": false},
  "fila": {"senha": "P001", "box": 3, "atendido_por": "nome do estagiário", "chegada": "...", "fim_em": "..."},
  "atendimento": {"problemas": [...], "procedimentos": [{"sigtap": "0307020010", "quantidade": 1}],
                  "medicamentos": ["Amoxicilina"], "conduta": [...], "retorno": {"em_ate_dias": 3}},
  "fhir": {"resourceType": "Bundle", "...": "Patient identificado só por urn:romeo:codigo-caso"}
}
```

## Plano B

Se o ROMEO não responder, a fila segue pela pasta de anamneses e as
devoluções ficam pendentes (tabela `romeo_envios`), reenviadas sozinhas.

## Código

`romeo_simulado.py` (lado ROMEO, portas `api_*`), `romeo.py` (conector da
CamIA), `romeo_api.py` (servidor HTTP de demonstração), `telas/romeo.py`
(página), `tests/test_romeo.py`.
