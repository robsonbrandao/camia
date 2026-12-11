# CamIA online para avaliação (sem o Mac)

Esta é a versão da CamIA que fica num endereço da internet para o comitê
abrir no navegador. **É uma versão de avaliação, não de atendimento.**

## O que muda em relação ao Mac

| | No Mac (equipe) | Online (comitê) |
|---|---|---|
| Onde roda | MacBook, nada sai da máquina | Streamlit Community Cloud (grátis) |
| Modelo de linguagem | Qwen 27B no Ollama (open source) | Qwen 27B open source hospedado na Groq (grátis) |
| Voz | Whisper no Mac | Whisper large v3 turbo (open source) na Groq |
| Casos de referência | os 50 casos reais da professora | **só casos fictícios** (`exemplos/`) |
| PDF da ficha | pode enviar | desligado |
| Acesso | quem usa o Mac | quem tem a senha de acesso |

Os casos reais, a planilha dos 50 casos, a persona real e o PDF do protocolo
**não vão para a nuvem**: eles não estão no GitHub (ficam no `.gitignore`) e
a versão online é montada a partir do GitHub.

A tela mostra sempre um aviso: uso educacional, só casos fictícios, não
substitui o(a) supervisor(a), regras em validação.

**Privacidade:** o texto digitado e o áudio gravado vão para a Groq (empresa
dos EUA) para o modelo responder. A Groq diz que não guarda os pedidos, a não
ser registros de até 30 dias para segurança, e que dá para desligar até isso
(Zero Data Retention, passo A6). Mesmo assim, **não use dados reais de
pacientes** nesta versão.

**Custo:** zero. Nenhum dos dois serviços pede cartão de crédito no plano
grátis. O limite grátis da Groq (cerca de 30 classificações por minuto e
1.000 por dia para este modelo) sobra para um comitê.

---

## Passo a passo (uma vez só, cerca de 20 minutos)

Antes de começar: o Pull Request desta versão precisa estar **mergeado** no
GitHub (o site da versão online lê o ramo `main`).

### Parte A. Conta na Groq e chave da API

1. Abra **https://console.groq.com** no navegador.
2. Clique em **Sign up** (ou **Log in**) e entre com sua conta Google ou com
   um e-mail. Se pedir, confirme o e-mail clicando no link que chegar.
3. No menu da esquerda, clique em **API Keys**.
4. Clique no botão **Create API Key**.
5. Em nome, escreva `camia-comite` e confirme.
6. Aparece uma chave que começa com `gsk_`. Clique no botão de copiar e cole
   num lugar seguro (por exemplo, no app Notas do Mac). **Ela só aparece uma
   vez.** Se perder, apague e crie outra. Não mande essa chave para ninguém e
   não coloque no GitHub.
7. Recomendado: no menu da esquerda, abra **Settings** (configurações) e
   procure **Data Controls**. Ligue **Zero Data Retention** e salve.

### Parte B. Criar o app no Streamlit Community Cloud

1. Abra **https://share.streamlit.io** no navegador.
2. Clique em **Continue with GitHub** e entre com a sua conta do GitHub
   (`robsonbrandao`). Se o GitHub perguntar se autoriza o Streamlit, clique
   em **Authorize**.
3. Se pedir dados do perfil (nome, e-mail), preencha e continue.
4. No canto superior direito, clique em **Create app**.
5. Na pergunta sobre o app, escolha **Deploy a public app from GitHub**
   (algumas telas mostram "Yup, I have an app").
6. Preencha:
   - **Repository**: `robsonbrandao/camia`
   - **Branch**: `main`
   - **Main file path**: `app.py`
   - **App URL**: escolha um nome curto, por exemplo `camia-fousp`
     (o endereço vai ficar `https://camia-fousp.streamlit.app`).
7. Clique em **Advanced settings**.
8. Em **Python version**, escolha **3.12**.
9. Na caixa **Secrets**, cole o texto abaixo **e troque os 3 valores
   marcados**:

   ```toml
   CAMIA_MODO = "nuvem"

   # (1) Senha que o comitê vai digitar. Invente uma, sem espaços.
   CAMIA_SENHA_ACESSO = "TROQUE-senha-do-comite"
   # (2) Senha da página Administração. Outra, só sua.
   CAMIA_ADMIN_SENHA = "TROQUE-senha-da-administracao"

   CAMIA_LLM_BACKEND = "openai"
   CAMIA_LLM_URL = "https://api.groq.com/openai/v1"
   # (3) Cole aqui a chave gsk_... da Parte A, passo 6.
   CAMIA_LLM_API_KEY = "TROQUE-gsk_sua_chave"
   CAMIA_LLM_MODEL = "qwen/qwen3.8-27b"
   CAMIA_LLM_REASONING_EFFORT = "none"
   CAMIA_LLM_TIMEOUT = "60"

   CAMIA_VOZ_BACKEND = "api"
   CAMIA_VOZ_MODELO = "whisper-large-v3-turbo"

   CAMIA_EMBED_BACKEND = "nenhum"
   ```

   Mantenha as aspas. O mesmo modelo está em `.streamlit/secrets.toml.exemplo`.
10. Clique em **Save** e depois em **Deploy**.
11. Espere de 3 a 5 minutos. A tela mostra o "forno" e depois abre a CamIA
    pedindo a senha de acesso.

### Parte C. Conferir antes de mandar para o comitê

1. Digite a senha de acesso (a de número 1).
2. No topo deve aparecer o aviso amarelo "Versão de avaliação online" e, no
   quadro da direita, **IA open source online ativa** e **Voz pronta**.
3. Ligue a chave **Demonstração** e clique num caso: a cor deve aparecer em
   alguns segundos.
4. Teste a voz: clique no microfone, permita o microfone no navegador, fale
   uma frase, pare, e clique em **Transcrever para a caixa de texto**.
5. Se algo estiver vermelho, abra **Administração** (senha número 2), aba
   **7 · Sistema**: cada item vermelho diz o que corrigir.

### Parte D. Mandar para o comitê

Mande por e-mail o endereço (ex.: `https://camia-fousp.streamlit.app`) e a
senha de acesso. Sugestão de texto:

> Segue o link da versão de avaliação da CamIA: (endereço). Senha: (senha).
> Esta versão usa apenas casos fictícios. Para testar, ligue a chave
> "Demonstração" e clique em um caso, ou digite/fale um relato inventado.
> Por favor, não use dados reais de pacientes.

Se o app ficar 12 horas sem visitas, ele "dorme". Quem abrir verá um botão
**Yes, get this app back up!**: basta clicar e esperar cerca de 1 minuto.
Avise isso ao comitê.

---

## Depois

- **Trocar a senha ou a chave:** em https://share.streamlit.io, nos três
  pontinhos do app, **Settings** > **Secrets**, edite e clique **Save**. O app
  reinicia sozinho.
- **Atualizar a CamIA:** cada PR mergeado no `main` atualiza o app online em
  1 ou 2 minutos.
- **Tirar do ar:** três pontinhos do app > **Delete**. Na Groq, apague a
  chave em **API Keys**.
- **Se o modelo `qwen/qwen3.8-27b` sair da Groq** (ele está como "preview"):
  troque `CAMIA_LLM_MODEL` por `openai/gpt-oss-120b` (open source, licença
  Apache 2.0) nos Secrets. A lista de modelos fica em
  https://console.groq.com/docs/models.
- **A base online é apagada quando o app reinicia** (casos confirmados na
  tela, ajustes). Isso é de propósito: a versão online não guarda nada.

## E se o comitê precisar testar com casos reais?

Aí esta versão **não serve**: dados de pacientes (mesmo sem nome) não podem
ir para servidores comerciais fora do país sem base legal na LGPD e aprovação
do Comitê de Ética. O caminho é rodar a CamIA num **servidor da USP** (por
exemplo, uma máquina da FOUSP ou do STI/USP), com o modelo open source
rodando dentro dela, do mesmo jeito que roda no Mac (Ollama + Qwen). O
código já está pronto para isso: é só instalar como no Mac.
