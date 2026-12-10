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
app.py            UI Streamlit (abertura → atendimento → relatório + tela da base)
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
```

## Interface

Identidade sóbria e clínica, ancorada nas cores oficiais da USP (Guia de Identidade
Visual USP 2025): azul primário #1094AB (Pantone 314U) e amarelo #FCB421 (123U, só
na faixa do cabeçalho). Tema em `.streamlit/config.toml`; estilos e componentes em
`ui.py`. Fontes (Open Sans, alternativa oficial da USP; Source Serif 4; IBM Plex Mono;
licença OFL) ficam em `static/fonts`, então o app funciona offline.

Regra de cor: vermelho, laranja, amarelo, verde e azul-marinho são **reservados à
classificação de urgência** (`classificacao.py`). Nenhum outro elemento usa essas
cores; o alerta de segurança clínica usa tinta escura com contorno forte.

## Voz (Whisper)

Igual à PoC: `pip install openai-whisper` + `brew install ffmpeg`. Roda local.
Variáveis: `CAMIA_WHISPER_MODEL`, `CAMIA_WHISPER_PATH`, `CAMIA_WHISPER_DIR`.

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
