<p align="center"><img src="assets/marca/camia_logo.svg" alt="CamIA" width="260"></p>

# CamIA — protótipo com RAG local e LLM open source

> **Este repositório não contém dados reais.** `documentos/` e `casos/` estão
> no `.gitignore`: os PDFs internos e os CSVs de casos ficam só na máquina.
> Os arquivos de exemplo são gerados por `python gerar_exemplos.py` e são
> fictícios.

Assistente de apoio a estagiários em **urgência odontológica**. Esta versão
reaproveita a PoC Streamlit (abertura + anamnese por voz → 12 passos com
"cola" → relatório PDF/JSON) e troca duas peças:

| Antes (PoC) | Agora |
|---|---|
| `kb_connector.py` lia um JSON curado à mão | `RAGConnector`: busca nos **PDFs internos** e nos **CSVs de casos anonimizados** |
| `ai_text.py` chamava a API da Anthropic | `llm_local.py`: **LLM open source rodando no próprio Mac** (Ollama). Nada sai da máquina |

**Regra de ouro:** a CamIA só responde com o que está nos documentos e casos
indexados. Toda resposta traz citação (`documento, p. X` ou `arquivo, caso ID`).
Sem evidência suficiente ela **recusa** e manda chamar o supervisor.

> Não substitui o julgamento clínico do aluno, do supervisor ou da professora.

## Instalar e rodar (MacBook M3, 64 GB)

```bash
brew install ollama          # ou baixe em https://ollama.com/download
bash instalar_mac.sh         # escolhe o modelo pela RAM, baixa, instala e indexa
source .venv/bin/activate
streamlit run app.py         # http://localhost:8501
```

Modelos padrão (troque por variável de ambiente, ver `config.py`):

| Mac | LLM (`CAMIA_LLM_MODEL`) | Embedding (`CAMIA_EMBED_MODEL`) |
|---|---|---|
| 32 GB+ (padrão, 64 GB) | `qwen3.5:27b` (~17-20 GB) | `bge-m3` (~1,2 GB) |
| 16 GB | `qwen3.5:9b` (~7 GB) | `bge-m3` |
| 8 GB | `qwen3.5:4b` (~3,5 GB) | `bge-m3` ou `embeddinggemma` |

## Rodar no servidor Linux com Docker (domínio e HTTPS)

Para tirar a CamIA do Mac e deixá-la num computador Linux com placa NVIDIA,
aberta na internet com domínio próprio, HTTPS e senha: siga o
[SERVIDOR.md](SERVIDOR.md). Arquivos: `Dockerfile`, `docker-compose.yml` e a
pasta `servidor/` (instalar o Ubuntu, configurar, copiar os dados do Mac).

## Triagem de urgência (tela principal)

`streamlit run app.py` abre a tela de triagem: o relato do paciente entra por
voz (Whisper, local) ou digitado, e a CamIA sugere a **cor de urgência** numa
caixa destacada, com os sinais que pesaram e os 3 casos mais parecidos (com a
cor que receberam). O clínico confirma ou troca a cor, e a decisão vira um
novo caso de referência. O fluxo antigo de 12 passos continua em
`streamlit run app_fluxo_completo.py`.

Como a CamIA aprende com os casos **sem fine-tuning** (`triagem.py`):

1. **Sinais de alerta por regra fixa** (`conhecimento/sinais_alerta.json`):
   via aérea, sangramento que não para, inchaço no pescoço/olho etc. forçam
   **Vermelho**; inchaço, febre, trismo, pus e disfagia não deixam a cor ficar
   abaixo de **Laranja**. *Regras propostas, a validar com a professora.*
2. **Casos parecidos** (TF-IDF local; + `bge-m3` se o Ollama estiver ligado)
   votam pela cor.
3. **Classificador simples** (regressão logística em numpy) sobre os itens
   Sim/Não da anamnese, faixa etária, sinais e palavras da queixa.
4. **LLM local few-shot** (se o Ollama estiver ligado): recebe as definições
   das cores e os casos parecidos com a cor dada pela professora.
5. **Na dúvida, a mais grave**: se a 2ª cor mais provável é mais grave e está
   perto da 1ª, a sugestão sobe.

Na tela, depois da sugestão:

- **O que pesou no relato**: o texto aparece grifado. Sinal de emergência em
  negrito sublinhado forte; sinal que segura em Laranja sublinhado; itens da
  anamnese (doenças, remédios, hábitos) com fundo azul-claro; palavras que o
  classificador associa à cor com sublinhado pontilhado; sinais citados com
  negação ("sem febre") riscados, porque não pesaram.
- **Próximos passos** por cor (`conhecimento/encaminhamento_por_cor.json`):
  *proposta da equipe, a validar pela professora responsável*. Não é protocolo
  oficial. Edite o arquivo para ajustar; quando a professora aprovar, preencha
  `validado_por` e `validado_em` e o aviso "a validar" some. O nome da
  professora mostrado no aviso é digitado em Administração > Ajustes e fica só
  no banco local.
- **Palavras-chave do caso** (acima da cor sugerida): o que importa do
  paciente em poucas palavras, por exemplo `41 anos · diabético · dor intensa ·
  há 3 dias`. Vêm de um vocabulário fixo (`palavras_chave.py`): o texto do
  relato nunca é copiado, então nome, endereço ou documento não viram
  palavra-chave. Os chips são neutros; as 5 cores ficam só para a triagem.
- **Ficha do caso** (depois de confirmar): PDF ou texto para o aluno levar,
  com palavras-chave, cor final e tempo máximo de espera, quem confirmou (o
  papel e, se quiser, o nome de quem confirmou), a sugestão da CamIA e o
  porquê, o relato desidentificado (nomes, datas, telefones, endereços e
  números longos mascarados), os próximos passos e espaço para anotações.
  Casos parecidos da base não entram, porque são de outros pacientes.
- **Modo demonstração** (chave no topo do relato): 5 casos fictícios, um de
  cada cor (`exemplos/casos_demo.json`), carregados e classificados com um
  clique, sem microfone. Nada do modo demonstração é gravado na base.

### Colocar os casos reais

```
dados_triagem/            ← fora do git (.gitignore)
  casos.xlsx              ← tabulação (aba "Casos") ou CSV no mesmo formato
  base_casos.sqlite       ← o BANCO (criado sozinho): fila, atendimentos, casos, versões
  anamneses/              ← solte aqui os PDFs dos pacientes: entram na fila sozinhos
    lidos/  com_problema/
  treino/                 ← um arquivo por paciente encerrado (tudo o que foi feito)
    versao_N/             ← os que já entraram no treino N
```

São só **3 lugares** (Administração > 9 · Pastas muda cada um para qualquer
pasta do seu computador, ex.: OneDrive): **anamneses** de atendimento,
**atendimentos consolidados para treino** e **banco de dados**. A escolha
fica em `camia_pastas.json` (fora do git). Variáveis opcionais:
`CAMIA_ANAMNESES_DIR`, `CAMIA_TREINO_DIR`, `CAMIA_BANCO_DIR`.

Na leitura são **descartados** data de nascimento, data de atendimento,
registro e o ID original; ficam idade/faixa, sexo, queixa, itens Sim/Não e
observações (com datas mascaradas). A coluna de risco é só o gabarito, nunca
entrada. Sem planilha, a tela usa `exemplos/casos_triagem_exemplo.csv`
(15 casos **fictícios**).

### Base de casos e retreino (passo a passo)

A CamIA guarda cada caso **uma vez só** num banco local
(`dados_triagem/base_casos.sqlite`, fora do git) e só aprende com um caso
quando três coisas acontecem:

1. **a professora fez o checkout** (gabarito). No box, quem decide a cor é o
   estagiário; ao encerrar, tudo vai para a pasta de treino; na Administração >
   **2 · Checkout da professora** ela aprova (em lote) ou corrige a cor. A cor
   do estagiário sozinha não treina (`consolidacao.py`);
2. **passou a carência**: 30 dias entre o atendimento e o treino (mude na
   Administração, aba Ajustes);
3. **alguém mandou retreinar**. Cada retreino cria uma **versão** nova, e dá
   para voltar para qualquer versão anterior.

Os 50 casos da planilha entram sozinhos como **versão 1, já treinados**, na
primeira vez que a tela ou o comando abre o banco. Cerca de 20% dos casos novos
vão para um **conjunto de teste** que nunca treina (`CAMIA_FRACAO_TESTE`): é com
ele que cada retreino mostra se o acerto melhorou ou piorou.

Estados de um caso: *aguardando cor do professor* → *em carência* → *pronto
para o próximo treino* → *usado no modelo ativo*. Fora do fluxo: *teste*,
*possível repetição* (mesmo texto, ou mesma queixa + idade + sexo de outro caso:
fica fora até alguém conferir) e *descartado*.

**Pela tela, sem Terminal** (`streamlit run app.py`):

- na **Triagem**, ao confirmar a cor, marque **quem está confirmando**
  (Estagiário ou Professor/supervisor). "Professor" pede a senha da
  Administração a cada caso, para que só o professor dê o gabarito. O caso vai
  para o banco;
- na barra lateral, **Administração** (pede senha; no primeiro acesso você cria
  a senha e passa só para quem cuida do treino). Uma aba para cada tarefa:

| Aba | O que faz |
|---|---|
| 1 · Importar antigas | anamneses antigas (fora da fila) entram na base para a professora dar a cor |
| 2 · Checkout da professora | casos encerrados no box: **Aprovar** em lote ou **Corrigir cor**; onde estagiários e IA divergem |
| 3 · Treinar | regras, quem entra e quem fica de fora e por quê, **Ver prévia** (antes × depois no teste) → **Confirmar** |
| 4 · Versões | histórico; **Usar esta versão** volta atrás (ou para frente) |
| 5 · Avaliar | o teste "deixa um de fora" do `avaliar_triagem.py`, com ou sem LLM |
| 6 · Casos | todos os casos por estado; descartar ou liberar um caso |
| 7 · Sistema | Ollama ligado? modelos baixados? Whisper? quantos casos no modelo |
| 8 · Ajustes | dias de carência, % de casos para teste, trocar a senha |
| 9 · Pastas | os 3 lugares: anamneses, treino e banco |
| 10 · Equipe | cadastro da equipe (lista de nomes do box) e, por pessoa: concordância com a professora, subtriagem, tempo médio, evolução mês a mês |
| 11 · Zerar | volta à versão 1 (os 50 casos), com backup do banco e dos arquivos de treino |

No topo, o aviso **Retreinar** diz quantos atendimentos novos há desde o último
treino. A mascote responde números do sistema (atendimentos por período, box
mais usado, cores, tempo médio, reclassificações, medicamentos) contando no
banco na hora (`consultas.py`): só números agregados, nada de paciente.

Esqueceu a senha: `python casos.py nova-senha`. Para fixar a senha por
variável de ambiente: `export CAMIA_ADMIN_SENHA=...`.

**Pelo Terminal** (opcional; dentro da pasta `camia`, com `source .venv/bin/activate`):

```bash
python casos.py ler-entrada     # registra os PDFs; repetidos não entram de novo
python casos.py situacao        # quantos casos em cada estado
python casos.py rotular         # o PROFESSOR digita a cor de cada caso pendente
python casos.py retreinar       # nova versão com os casos prontos (pergunta antes)
python casos.py versoes         # histórico e acerto no conjunto de teste
python casos.py voltar 1        # se a versão nova piorou, volta para a 1
python casos.py carencia 45     # muda a carência
python casos.py descartar C00012   # tira um caso do treino para sempre
python casos.py liberar C00012     # "possível repetição" conferida: não é repetido
```

**Como o repetido é detectado.** Pelo **conteúdo** do PDF, não pelo nome do
arquivo nem pela data de impressão: o mesmo PDF salvo com outro nome, ou
reimpresso noutro dia, é reconhecido. Na pasta de anamneses, os PDFs lidos vão
para `lidos/`, e os repetidos e ilegíveis para `com_problema/`. Eles contêm dados do paciente: apague-os quando não
precisar mais (o banco não depende deles).

**O que fica no banco.** Só o texto **desidentificado** (sem nome, documentos,
prontuário; datas do texto viram `[data]`), idade, sexo, itens Sim/Não, a cor,
quem deu a cor e a data do atendimento (só para contar a carência). A tela
continua lendo o PDF só em memória.

### Avaliar

```bash
python avaliar_triagem.py                      # deixa-um-de-fora, sem LLM
python avaliar_triagem.py --entrada so_texto   # itens extraídos do texto (como na voz)
python avaliar_triagem.py --llm --embeddings   # com o LLM local e bge-m3 (Mac)
```

Mostra acurácia, acerto até 1 nível, F1 macro, **subtriagem** (cor menos grave
que a da professora, o erro perigoso), sobretriagem e a matriz de confusão.

Cada avaliação (pelo terminal ou pela aba Avaliar) fica gravada no banco local
e aparece no **Painel** da Administração: a evolução de acerto, subtriagem e
sobretriagem por versão do modelo e quanto cada parte (classificador, LLM)
acrescenta. As medições já feitas da versão 1 entram sozinhas na primeira vez
(`avaliacao/historico_semente.json`, só números agregados). Use
`--nao-gravar` para não gravar.

### Ficha de anamnese em PDF → texto clínico

Na tela de triagem, **"Ou carregue o PDF da ficha de anamnese"** aceita a
"Impressão de Anamnese" exportada pelo sistema da FOUSP. O conversor
(`anamnese_pdf.py`) é determinístico:

1. lê o texto do PDF (pypdf) e reconhece cada pergunta pelo enunciado, não pelo
   número (que muda entre versões da ficha); as perguntas de detalhe ("Qual(is)?",
   "Em caso positivo, qual medicamento utiliza?") ficam presas à pergunta anterior;
2. monta o relato em quatro parágrafos, como o clínico escreve no prontuário:
   queixa e remédio para dor; gestação, tratamento, alergias, cirurgia,
   hospitalização, transfusão e doação; antecedentes sistêmicos (o que relata e
   o que nega); hábitos de vida. Texto livre da ficha vai entre aspas, e item sem
   resposta aparece como "sem resposta registrada";
3. envia à triagem os itens Sim/Não **da própria ficha** (não do texto) e, se o
   relato não foi editado, o texto no mesmo formato dos casos de referência.

**Privacidade.** O PDF é lido só em memória e não é salvo. Nome, RG, CNS,
registro, datas e dados do operador são descartados; se o nome aparecer no texto
livre, vira `[nome]`, datas viram `[data]` e números longos `[número]`. Ficam só
sexo e idade em anos. Nunca coloque PDFs reais no repositório: os testes usam
`tests/fixtures/anamnese_sintetica.pdf`, gerado com dados inventados por
`tests/fixtures/gerar_anamnese_sintetica.py`.

**LLM opcional.** O botão "Polir (LLM)" pede ao LLM local só para melhorar a
redação. Se ele trouxer número que não estava no texto, o polimento é recusado;
palavras de conteúdo novas são mostradas para o clínico conferir. "Texto da
ficha" volta ao texto determinístico.

```bash
python anamnese_pdf.py ficha.pdf          # imprime o relato
python anamnese_pdf.py ficha.pdf --json   # campos extraídos, itens e texto da triagem
python anamnese_pdf.py ficha.pdf --llm    # relato polido pelo LLM local
python -m pytest tests -q                 # testes (PDF sintético)
```

## Atendimento (depois da triagem) e exportação para e-SUS APS e RNDS

Na Triagem, depois de confirmar a cor, clique em **Abrir atendimento**. A página
**Atendimento** registra informações clínicas, problema (CID-10/CIAP-2), procedimentos
(SIGTAP), complicação, conduta e retorno, e exporta um resumo em texto, uma ficha no
formato do e-SUS APS (LEDI) e um pacote FHIR no estilo do RAC da RNDS. São **exemplos
não homologados**: nada é enviado. Detalhes em [docs/integracao_sus.md](docs/integracao_sus.md).

## Hipóteses diagnósticas e direcionamento (3 destinos)

Depois de classificar, a Triagem mostra:

- **Direcionamento sugerido**: um dos 3 destinos do projeto, **urgência odontológica**,
  **avaliação médica** ou **agendamento eletivo**. A cor dá o destino de partida
  (Vermelho, Laranja e Amarelo: urgência odontológica; Verde e Azul: agendamento eletivo).
  Sinal de alerta sistêmico (respiração, inchaço no pescoço ou olho, consciência, alergia
  grave, trauma grave, dor no peito), inchaço com febre ou a hipótese de infecção se
  espalhando levam à **avaliação médica**, qualquer que seja a cor. Doenças e remédios
  (anticoagulante, diabetes, gestação...) não mudam o destino: aparecem como atenção.
  Regras em `conhecimento/direcionamento.json`.
- **Hipóteses diagnósticas**: até 3, escolhidas de uma **lista fechada** de 15 condições
  (`conhecimento/hipoteses_diagnosticas.json`), cada uma com os trechos do relato que a
  apoiam e o que conferir no exame. Com a IA local ligada, o botão **Revisar com a IA
  local** deixa o LLM sugerir, mas só da lista e citando trechos que existem no relato.
  É **hipótese, não diagnóstico**.

Os dois arquivos são **PROPOSTA** até a professora validar (preencha `validado_por` e
`validado_em`). Os 50 casos tabulados não têm diagnóstico, então ainda não há como medir
o acerto das hipóteses: para isso, a professora precisa anotar o diagnóstico dos casos.
Destino e hipóteses também saem na Ficha do caso e passam para o Atendimento.

## Perguntas rápidas, relatório de viés e painel do gestor (Interface 3.5)

- **Perguntas rápidas (Triagem, opcional):** dor de 0 a 10, início, tipo da dor, anticoagulante e
  imunidade baixa. Viram uma frase somada ao relato e "sinais" com piso de cor
  (`conhecimento/campos_rapidos.json`, PROPOSTA a validar): dor 8 a 10 não deixa a cor abaixo de
  Laranja, dor 5 a 7 não deixa abaixo de Amarelo, sangramento com anticoagulante não deixa abaixo de
  Laranja; imunidade baixa com inchaço, febre ou pus leva à avaliação médica. Em branco, a sugestão
  é idêntica à de antes (os 50 casos não têm estes campos).
- **Relatório de viés (Administração > 5 · Avaliar):** depois de "Avaliar agora", acerto e
  subtriagem por faixa etária, sexo e com/sem comorbidade, com intervalo de 95% e aviso de amostra
  pequena (menos de 10 casos). No terminal, `python avaliar_triagem.py` também imprime.
- **Painel do gestor (barra lateral):** atendimentos por cor e por destino, espera real (início do
  atendimento menos a chegada) contra o tempo máximo da cor. A hora de chegada fica na página
  Atendimento. Para apresentar, há um "Exemplo fictício" gerado na hora (nada é gravado).

## Colocar a base real

```
documentos/   ← os PDFs internos (subpastas valem)
  fontes.csv  ← opcional: arquivo,titulo,tipo,ano,validado_por,ativo
casos/        ← os CSVs de casos já anonimizados
  fontes.csv  ← opcional, mesmo formato
```

Depois: `python ingest.py` (ou o botão **Reindexar** na tela da Base). É
incremental: só reprocessa arquivos novos ou alterados.

- **PDF escaneado** (imagem, sem texto) gera aviso: precisa de OCR antes
  (ex.: `ocrmypdf entrada.pdf saida.pdf`).
- **CSV**: cada linha vira um "caso" citável pelo ID (`id_caso`, `id`, `caso`,
  `codigo`...). Colunas como `nome`, `cpf`, `cns`, `telefone`, `endereco`,
  `data_nascimento` são **descartadas na indexação** mesmo que apareçam, como
  segunda barreira além da anonimização.
- `ativo=0` no `fontes.csv` tira um documento da base sem apagá-lo.

### Protocolo de Classificação de Risco (tempos por cor)

Os tempos máximos de espera por cor (Vermelho imediato, Laranja até 10 min,
Amarelo até 60 min, Verde até 120 min, Azul até 240 min) vêm do *Protocolo de
Classificação de Risco (baseado no protocolo de Manchester)* da Secretaria
Municipal de Saúde de Aparecida de Goiânia-GO, 2025, p. 7-8, e estão em
`conhecimento/classificacao_urgencia.json` com a citação. O PDF do protocolo
não declara licença de reprodução, então **não vai para o GitHub**: guarde-o
em `documentos/` no seu computador e rode `python ingest.py` para que a CamIA
possa citá-lo nas respostas.

`python gerar_exemplos.py` cria 2 PDFs e 1 CSV **fictícios** só para testar.
Apague `documentos/exemplo_*` e `casos/casos_exemplo.csv` ao usar a base real.

## Como a resposta é protegida contra invenção

1. **Busca híbrida** (embeddings + BM25) com **portão de evidência**: se nenhum
   trecho passa do limiar `CAMIA_MIN_SIM`, recusa sem chamar o modelo.
2. **Prompt rígido**: só os trechos, citação `[n]` obrigatória, `SEM_EVIDENCIA`
   quando não há base, casos tratados como exemplos e não como protocolo.
3. **Verificador**: resposta sem citação válida é descartada e vira recusa;
   citações a trechos inexistentes são removidas.
4. **Sem LLM rodando**: mostra os trechos literais (modo extrativo).
5. **Auditoria**: cada consulta vai para o JSON da sessão (pergunta, resposta,
   modelo, fontes citadas).

## Avaliar antes de cada demo

```bash
python avaliar.py             # usa avaliacao/perguntas.csv
```

Monte com a professora ~50 perguntas reais (`responde` com a fonte esperada,
e `recusa` para o que está fora da base). Metas: recusa correta ≥ 95%,
cobertura ≥ 85%. Ajuste `CAMIA_MIN_SIM` e `CAMIA_TOP_K` olhando os erros.

## Arquivos

```
app.py            menu da tela Streamlit (Triagem, Atendimento e Administração)
knowledge_base.py 12 passos + ponte para o conector
kb_connector.py   interface plugável; RAGConnector (padrão) ou LocalJSON (CAMIA_KB=json)
rag_index.py      leitura de PDFs/CSVs, fatiamento, índice numpy + BM25, busca híbrida
rag_answer.py     resposta ancorada com citação, recusa e verificação
llm_local.py      cliente do LLM local (Ollama ou servidor compatível OpenAI: MLX, llama.cpp, vLLM)
embeddings.py     embeddings via Ollama (ou "hash" só para teste)
ai_text.py        redação do relatório, agora com o LLM local
voice.py          anamnese por voz (Whisper local)
report.py         PDF do relatório
ingest.py         indexação por linha de comando
avaliar.py        avaliação automática
gerar_exemplos.py base fictícia para teste
config.py         todas as configurações
anamnese_pdf.py   PDF da ficha de anamnese → relato clínico + itens Sim/Não da triagem
base_casos.py     banco local de casos: repetidos, cor do professor, carência, versões, histórico de avaliações
consolidacao.py   encerrar -> pasta de treino, checkout da professora, alerta de retreino, desempenho, zerar
consultas.py      a mascote responde números do sistema contando no banco na hora (só agregados)
pastas.py         os 3 lugares: anamneses, treino e banco
encaminhamento.py próximos passos por cor (conteúdo em conhecimento/encaminhamento_por_cor.json)
direcionamento.py 3 destinos: urgência odontológica, avaliação médica, agendamento eletivo
hipoteses.py      hipóteses diagnósticas da lista curada (conhecimento/hipoteses_diagnosticas.json)
exportar_caso.py  ficha do caso (PDF e texto) para o aluno levar, desidentificada
palavras_chave.py palavras-chave do paciente (idade, doenças, dor, duração, sinais), vocabulário fixo
atendimento.py    registro do atendimento (clínica, procedimentos, complicação, retorno) no banco local
exportar_sus.py   exportação de exemplo: ficha e-SUS APS (LEDI) e pacote FHIR estilo RAC (RNDS)
casos.py          comandos da base de casos (ler-entrada, rotular, retreinar, voltar...)
telas/            páginas da tela: Triagem, Atendimento e Administração (app.py é o menu)
tests/            testes com PDF sintético (python -m pytest tests -q)
```

## Interface

Interface 3.0 (visual de "saúde moderna"): cartões brancos arredondados com sombra
leve, ícones em círculos, degradês suaves só em azul/turquesa USP e títulos em Open
Sans forte. Na Triagem, a caixa do relato cresce com o texto (sem barra de rolagem) e
a caixa da classificação acompanha a rolagem ao lado dela. A versão aparece no pé da
barra lateral. Cores ancoradas nas cores oficiais da USP (Guia de Identidade
Visual USP 2025): azul primário #1094AB (Pantone 314U) e amarelo #FCB421 (123U, só
na faixa do cabeçalho). Tema em `.streamlit/config.toml`; estilos e componentes em
`ui.py`. Fontes (Open Sans, alternativa oficial da USP; Source Serif 4; IBM Plex Mono;
licença OFL) ficam em `static/fonts`, então o app funciona offline.

Regra de cor: vermelho, laranja, amarelo, verde e azul-marinho são **reservados à
classificação de urgência** (`classificacao.py`). Nenhum outro elemento usa essas
cores; o alerta de segurança clínica usa tinta escura com contorno forte.

### Logo e ícone (Interface 4.3)

A logo fica em `assets/marca/` (lista e uso em `marca.py`): dois balões de conversa,
azul-petróleo `#128A9A` com linhas que convergem e magenta `#D6246E` com a estrela de
IA; "Cam" azul e "IA" magenta. O SVG é a versão editável, redesenhada em vetor a partir
do arquivo recebido (`camia_logo_original.png`, guardado sem mudanças); o nome está em
curvas (fonte Nunito, licença OFL), então não depende de fonte instalada.

- Aba do navegador: `camia_icone_64.png` (só balões e estrela, legível em 16 px).
  No Docker, também substitui o ícone padrão do Streamlit.
- Topo da barra lateral: `camia_logo_horizontal.png`; com a barra recolhida, `camia_icone_192.png`.
- Ficha do caso em PDF: logo horizontal no canto superior direito.
- Ícone de app com fundo branco: `camia_icone_app_180.png` / `_512.png`; `favicon.ico` com 16, 32 e 48 px.

As cores da logo são **só de marca** e propositalmente fogem das cores de saúde: nunca
são usadas na classificação de urgência.

## Voz (Whisper)

Roda local. Precisa de duas coisas: o pacote `openai-whisper` (já está no
`requirements.txt`) e o programa `ffmpeg` (Homebrew). Num Mac já instalado,
dentro da pasta camia:

```bash
bash instalar_voz.sh     # brew install ffmpeg + pip install + baixa o modelo de voz
```

Se algo faltar, a Triagem mostra o que é e como resolver, e Administração >
Sistema mostra cada item. O ffmpeg do Homebrew é achado mesmo fora do PATH.
Variáveis: `CAMIA_WHISPER_MODEL`, `CAMIA_WHISPER_PATH`, `CAMIA_WHISPER_DIR`.

## Mascote de ajuda (Interface 3.6)

Em todas as páginas há uma mascote no canto inferior direito (um dente de
jaleco e estetoscópio, desenho próprio em `assets/mascote_camia.svg`, sem
fundo, só em azuis USP). Ela fica fechada e só abre a conversa quando alguém
clica nela.

- Responde **só a dúvidas de como usar o app**, com base em
  `docs/manual_camia.md`, e mostra a seção do manual de onde tirou a resposta.
- Ao abrir, oferece perguntas quebra-gelo (lista `QUEBRA_GELO` em `ajuda.py`).
- **Não dá opinião clínica**: pergunta sobre a cor de um paciente, remédio ou
  diagnóstico é recusada e a pessoa é mandada para a Triagem e o supervisor.
- Com o Ollama ligado, a IA local escreve a resposta usando apenas as seções
  encontradas. Se ela não citar uma seção que existe, a mascote mostra o trecho
  do manual em vez da resposta da IA. Sem Ollama, mostra direto o trecho.
  Para não usar a IA na ajuda: `CAMIA_AJUDA_LLM=0`.
- Para mudar uma resposta, edite o manual (`docs/manual_camia.md`, uma seção
  por `## `). A mascote relê o arquivo sozinha.

## Paciente simulado, "o que mudaria a cor?" e confiança (Interface 3.7)

Tudo aqui é **proposta a validar pela professora** (casos, gabaritos e limiares).

- **Paciente simulado** (página `telas/paciente_simulado.py`, lógica em
  `paciente_simulado.py`, casos em `exemplos/pacientes_simulados.json`): o aluno
  conversa por texto ou voz com um paciente **fictício** (nunca os 50 casos
  reais), escolhe a cor e recebe a correção: subtriagem/sobretriagem, o que
  faltou perguntar (tópicos marcados como essenciais no caso) e o que mudaria a
  cor no que ele levantou. O paciente só revela o que está escrito no caso: cada
  pergunta é ligada a tópicos (febre, inchaço, remédios...) por palavras-chave e
  a resposta é a fala escrita no caso. O LLM local, se ligado, só escolhe o
  tópico quando as palavras-chave não pegam; nunca escreve a resposta. Nada do
  treino é gravado na base.
- **O que mudaria a cor?** (`contrafactual.py`): na Triagem, abaixo da cor, os
  fatores que fariam a cor subir (sinais de `sinais_alerta.json` e pisos de
  `campos_rapidos.json`), marcando o que o relato negou e o que não foi citado.
  Quando a cor veio de um piso, mostra qual seria sem ele. Só regras fixas,
  nunca palpite do modelo; a cor sugerida não muda.
- **Grau de confiança** (`confianca.py`, limiares em
  `conhecimento/confianca.json`): alta, média ou baixa, com os motivos (casos
  parecidos x classificador x LLM discordam, probabilidade fraca, relato curto).
  Baixa = "chame o professor antes de confirmar". Não é chance de acerto: na
  validação cruzada dos 50 casos (sem embeddings e sem LLM), 38% dos casos de
  confiança baixa erraram por 2 níveis ou mais, contra 5% dos de confiança alta;
  ela não prevê o erro de 1 nível entre Verde e Amarelo.
  `python avaliar_triagem.py` agora imprime a tabela por nível de confiança.

## Curva de aprendizado e confiança baixa chamando a professora (Interface 4.1)

- **Curva de aprendizado** (`curva_aprendizado.py`, desenho em `curva_tela.py`):
  Administração > Painel e Painel do gestor. Um ponto por versão da base de
  casos (versão 1 = os 50 casos da professora; cada retreino com checkout cria
  a próxima). Toda versão é medida do mesmo jeito, ao abrir a página: só o
  relato, sem LLM e sem embeddings, por "deixa um de fora" e, quando há 5 ou
  mais casos com cor da professora que nenhuma versão usou, também nesses
  mesmos casos para todas as versões. As medidas ficam na tabela `avaliacoes`
  com `origem = 'curva'` (a medida de uma versão não é refeita; a dos casos
  nunca vistos é refeita quando esse grupo cresce).
- **Exemplo fictício** (`exemplos/curva_demo.json`): só aparece com a chave
  ligada e com o selo "Exemplo". Só a versão 1 dele é real.
- **Achado honesto** (50 casos, só o relato, sem LLM, 13/12/2026): aprendendo
  com 10 a 45 casos sorteados o acerto ficou entre 34% e 37%, e com 49 casos
  (deixa um de fora) 42%. Com uma base tão pequena ainda não dá para afirmar
  que mais casos melhoram a CamIA; a curva real dos retreinos vai mostrar.
- **Confiança baixa chama a professora** (`telas/box.py`): no box, com
  confiança baixa (`confianca.py`), aparece o aviso "A CamIA está insegura"
  com os motivos fortes e o botão **Pedir ajuda à professora** fica em
  destaque acima do Confirmar. O pedido é registrado como sugerido pela IA
  (`fila.pedir_ajuda(..., sugerido_pela_ia=True)`) e o Painel do gestor conta
  os pedidos (`fila.pedidos_de_ajuda`).

## Integração com o ROMEO (Interface 4.2, demonstração)

Proposta: o ROMEO (sistema da faculdade, com o cadastro identificado) ganha
duas portas; a CamIA recebe só o código do caso e o relato sem identificação e
devolve o atendimento pelo código. Sem dois sistemas duplicando dados.

- `romeo_simulado.py`: o "ROMEO de mentira", com pacientes fictícios
  (`exemplos/romeo_pacientes_ficticios.json`) num banco próprio
  (`romeo_simulado.sqlite`, ao lado do banco da CamIA, fora do git). A
  anonimização é feita do lado ROMEO, antes de sair. Registra em `api_log`
  tudo o que atravessa a fronteira.
- `romeo.py`: o conector do lado CamIA (direto ou por HTTP com
  `CAMIA_ROMEO_URL`/`CAMIA_ROMEO_TOKEN`). Busca anamneses novas para a fila
  (origem "ROMEO") e, em `fila.encerrar`, devolve cor da IA, cor final e
  ajustes, procedimentos, medicamentos, conduta, retorno e o Bundle FHIR com o
  paciente identificado só pelo código. ROMEO fora do ar: a devolução fica em
  `romeo_envios` e é reenviada sozinha.
- `romeo_api.py`: servidor HTTP de demonstração das mesmas portas (só
  biblioteca padrão). Contrato em `docs/integracao_romeo.md`.
- `telas/romeo.py`: página Integração ROMEO (ROMEO | Fronteira | CamIA e o
  prontuário consolidado).
- Pacientes fictícios (`dados["ficticio"]`) não entram na base de casos, no
  treino nem nos números do gestor (`Ticket.so_demonstracao`).

## Licença

Código sob Apache License 2.0 (ver `LICENSE`). A licença cobre só o código:
documentos internos e casos não fazem parte do repositório.

## Persona

A CamIA tem uma persona (tom e voz) definida em `persona/`. O app usa
`persona/persona_local.json` se existir (fica **fora do Git**, pois descreve
uma pessoa real) e, senão, a genérica `persona/persona_exemplo.json`.
A persona entra no prompt antes das regras de evidência, que prevalecem:
ela muda **como** a CamIA fala, nunca **o que** ela afirma. O memorial que
inspira a persona não é indexado como fonte.
