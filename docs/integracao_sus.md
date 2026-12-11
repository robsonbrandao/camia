# Atendimento e integração com e-SUS APS e RNDS

> **Exemplo, não homologado.** A CamIA gera os arquivos para mostrar que os dados já
> saem no formato do SUS. Ela não envia nada a nenhum sistema.

## O que a página Atendimento faz

Depois de confirmar a cor na **Triagem**, o botão **Abrir atendimento** leva à página
**Atendimento** (também na barra lateral). Lá o aluno ou professor registra:

| Bloco | O que registra |
|---|---|
| Dados do atendimento | tipo (urgência, consulta no dia...), local, início e fim, sexo, gestante, necessidades especiais |
| Informações clínicas | texto livre, problema avaliado (CID-10 ou CIAP-2), vigilância em saúde bucal, procedimentos (SIGTAP) e quantidade, dentes, prescrição |
| Complicação | sim/não, qual (hemorragia, alveolite, síncope...), descrição e o que foi feito |
| Conduta e retorno | precisa de retorno (em até N dias, motivo), conduta/desfecho, encaminhamento, fornecimento de escova/creme/fio |

O atendimento fica no banco local `dados_triagem/base_casos.sqlite` (tabela
`atendimentos`), fora do git, e **não entra no treino da cor**. A CamIA não guarda
nome, CPF, CNS nem data de nascimento do paciente.

## Os três arquivos da exportação

1. **Resumo (texto)**: para colar no prontuário. Nomes, datas, telefones e números
   longos do texto livre são mascarados.
2. **e-SUS APS (JSON)**: espelha a *Ficha de Atendimento Odontológico* do
   **LEDI APS 8.7.5** (nov/2026), com os mesmos nomes de campo e códigos oficiais
   (`tipoAtendimento` 6 = urgência, `tiposVigilanciaSaudeBucal`, `tiposEncamOdonto`,
   `procedimentosRealizados` com código SIGTAP, `problemasCondicoes` com CID-10/CIAP-2).
   Campos de identificação saem como `PREENCHER_NO_PEC`. O item `_pendencias` lista as
   regras do LEDI que ainda não foram cumpridas.
3. **RNDS (JSON FHIR)**: um `Bundle` do tipo `document` no estilo do **RAC (Registro de
   Atendimento Clínico)**: Composition, Encounter, Observation (cor da triagem),
   Condition (problemas e complicação), Procedure e CarePlan (conduta e retorno).

## Caminho para virar envio real

```
CamIA  --(ficha LEDI .esus, Thrift ou XML)-->  PEC e-SUS APS do município  -->  RNDS
```

- **e-SUS APS/PEC**: o PEC recebe fichas de sistemas de terceiros pela API
  `POST [url_instalacao]/api/v1/recebimento/ficha`, com login gerado pelo
  administrador da instalação (*Integração > Credenciais de integração*). Falta:
  serializar o JSON em Thrift ou XML (exemplos oficiais em Java no repositório
  `laboratoriobridge/esusab-integracao`), preencher CNS/CPF, data de nascimento, CNES,
  INE, CNS do dentista e código IBGE, e homologar com o município.
- **RNDS**: o RAC foi instituído pela Portaria GM/MS 8.347/2025. O envio direto exige
  credenciamento no Portal de Serviços do DATASUS e certificado digital ICP-Brasil do
  estabelecimento/município. Na prática, o PEC habilitado já envia à RNDS, então
  integrar ao PEC resolve os dois.
- Estagiário não tem CBO: no e-SUS a ficha sai no nome do dentista responsável
  (ex.: CBO 223208, cirurgião-dentista clínico geral).
- A ficha odontológica do LEDI não tem campo de texto livre nem de complicação; esses
  dados vão no pacote FHIR (RAC) e no prontuário.

## Fontes oficiais consultadas (dez/2026)

- LEDI APS, Ficha de Atendimento Odontológico: https://integracao.esusaps.bridge.ufsc.tech/ledi/documentacao/estrutura_arquivos/dicionario-fao.html
- LEDI APS, dicionário de códigos: https://integracao.esusaps.bridge.ufsc.tech/ledi/documentacao/referencias/dicionario.html
- LEDI APS, API de transmissão ao PEC: https://integracao.esusaps.bridge.ufsc.tech/ledi/documentacao/api_transmissao/api_transmissao_registro_LEDI.html
- Portaria GM/MS 8.347/2025 (RAC): https://www.conass.org.br/conass-informa-n-191-2025-publicada-a-portaria-gm-n-8-347-que-institui-o-modelo-de-informacao-do-registro-de-atendimento-clinico-rac-no-ambito-da-rede-nacional-de-dados-em-saude/
- Habilitação do PEC na RNDS (certificado, Portal de Serviços): https://www.cosemssc.org.br/wp-content/uploads/2022/09/Integracao-PEC-e-SUS-a-RNDS.pdf
