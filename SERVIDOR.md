# CamIA no servidor Linux (Docker), com domínio e HTTPS

Este guia leva a CamIA do MacBook para o computador Linux (64 GB de RAM e placa
NVIDIA de 32 GB) e deixa o site aberto na internet, com endereço próprio
(`https://camia.app.br`), cadeado de segurança (HTTPS) e senha de
acesso. Foi escrito para quem nunca usou Docker: siga na ordem, sem pular.

Tudo roda em "caixinhas" do Docker (contêineres), que ligam sozinhas quando o
computador liga:

| Caixinha | O que faz |
|---|---|
| `ollama` | Roda os modelos de IA (qwen3.5:27b e bge-m3) na placa NVIDIA |
| `modelos` | Baixa os modelos uma vez (uns 20 GB) e desliga |
| `camia` | O app da CamIA (o mesmo do Mac), com a voz (Whisper) |
| `caddy` | A porta de entrada: põe o HTTPS e pede a senha antes de abrir |
| `tunel` | (só no caminho B) Cloudflare Tunnel, para quando não há IP público |

Os **dados** (casos, banco, anamneses, persona real) ficam na pasta
`camia/dados/` do servidor, **fora** da imagem do Docker e **fora** do GitHub.

> O domínio da CamIA é `camia.app.br` (registrado em 16/12/2026). O guia já usa
> esse endereço.
> Comandos ficam dentro de caixas cinza: copie a linha inteira, cole no Terminal
> e aperte Enter.

---

> **Servidor na USP:** use o **caminho B** (Cloudflare Tunnel): passos 2, 3, 4,
> **5B**, 6, 7 e 8. Vale avisar a informática (STI) da unidade que o computador
> vai publicar um site de demonstração com senha, para não ser bloqueado no meio
> da apresentação.

## Passo 1. Escolher o caminho: A (IP público) ou B (Cloudflare Tunnel)

Para a internet chegar até o servidor, existem dois caminhos:

- **Caminho A, IP público:** o domínio aponta direto para o IP da sua internet, e o
  roteador repassa as portas 80 e 443 para o servidor. Serve em casa **se** a
  operadora der IP público (muitas não dão) e você conseguir entrar no roteador.
- **Caminho B, Cloudflare Tunnel (recomendado se tiver dúvida):** o servidor
  "liga para fora" e a Cloudflare (grátis) entrega o site. Não precisa de IP
  público, nem de IP fixo, nem mexer no roteador. É o único que funciona dentro
  da rede da USP, que normalmente bloqueia a entrada de conexões.

Como saber se você tem IP público (só interessa se pensa no caminho A):

1. No servidor, abra o Terminal e rode:
   ```
   curl -4 ifconfig.me
   ```
   Anote o número (ex.: `189.45.10.22`).
2. Entre na página do roteador (geralmente `http://192.168.0.1` ou
   `http://192.168.1.1`; usuário e senha costumam estar na etiqueta embaixo dele)
   e procure "IP WAN" ou "IP da internet".
3. Se os dois números forem **iguais**, você tem IP público: caminho A é possível.
   Se forem **diferentes**, ou o do roteador começar com `100.`, `10.` ou
   `192.168.`, a operadora não dá IP público: use o **caminho B**.

Mesmo com IP público, se ele **muda** de vez em quando (IP dinâmico, o normal em
internet de casa), o site sai do ar quando ele mudar. Para a demo do dia 20, o
caminho B evita esse risco.

---

## Passo 2. Registrar o domínio no registro.br

1. Abra https://registro.br no navegador.
2. Digite o nome que quer (ex.: `camia`) no campo de busca e veja se `.com.br`
   (ou outra terminação) está livre.
3. Clique para registrar. Se ainda não tem conta, ele pede para criar (com CPF).
4. Na tela de servidores DNS, **deixe a opção padrão** (usar os DNS do
   Registro.br). No caminho B, a gente troca isso no passo 5B.
5. Pague (Pix costuma liberar mais rápido que boleto). O domínio fica ativo
   depois que o pagamento é confirmado.

Já feito: o domínio registrado é `camia.app.br`, e o site vai abrir nele mesmo
(sem nada antes, nada de `www`).

---

## Passo 3. Baixar o código da CamIA no servidor

No servidor (Ubuntu), abra o **Terminal** (aperte as teclas `Ctrl` + `Alt` + `T`)
e rode, uma linha por vez:

```
sudo apt-get update && sudo apt-get install -y git
```
```
cd ~
```
```
git clone https://github.com/robsonbrandao/camia.git
```
```
cd camia
```

A partir daqui, **todos os comandos** são rodados dentro da pasta `camia`. Se
fechar o Terminal, abra de novo e rode `cd ~/camia` antes de continuar.

---

## Passo 4. Instalar Docker e o suporte à placa NVIDIA

```
bash servidor/instalar_ubuntu.sh
```

Ele pede a senha do Linux (ao digitar, nada aparece na tela; é normal) e faz:

O servidor é compartilhado com outros projetos, então o script **só instala o
que falta** e não mexe no que já funciona:

1. Confere o driver da NVIDIA. Se já funciona, deixa como está. Se não
   funcionar, para e não instala nada (mande a tela para o Claude).
2. Docker Engine: se já existe, deixa como está. Se só houver o Docker Desktop
   (que não usa a placa no Linux), instala o Docker Engine ao lado dele, sem
   desinstalar o Desktop.
3. Suporte do Docker à placa: se o Docker já usa a placa (outro projeto já
   configurou), não muda nada. Se faltar, ele **pergunta antes**, porque precisa
   reiniciar o Docker, e isso para por alguns segundos os contêineres dos outros
   projetos.
4. Testa: tem que aparecer o nome da placa e a frase
   `OK: o Docker usa a placa NVIDIA.`

No fim, se ele pedir, **saia da sua conta do Linux e entre de novo** (ou
reinicie). Isso deixa você usar o Docker sem digitar `sudo`.

---

### Convivência com os outros sistemas do servidor

- Tudo da CamIA fica nos contêineres e volumes com nome `camia-...`. Nada é
  instalado no sistema além do Docker (se faltar).
- No caminho B (túnel), a CamIA **não ocupa** as portas 80 e 443 do servidor.
- O modelo de IA ocupa uns 20 GB dos 32 GB da placa enquanto está carregado.
  Por padrão, ele sai da placa 10 minutos depois da última pergunta, liberando a
  memória para os outros sistemas. **No dia da demo**, para não ter espera na
  primeira pergunta, abra o `.env` com `nano .env`, troque
  `CAMIA_OLLAMA_KEEP_ALIVE='10m'` por `CAMIA_OLLAMA_KEEP_ALIVE='24h'`, salve
  (`Ctrl` + `O`, Enter, `Ctrl` + `X`) e rode `docker compose --profile tunel up -d`.
- Para tirar a CamIA por completo: `docker compose --profile tunel down -v`
  (apaga também os modelos baixados; a pasta `dados/` fica).

---

## Passo 5A. Caminho A: apontar o domínio para o IP e abrir as portas

Pule para o **5B** se escolheu o Cloudflare Tunnel.

**5A.1. Dar ao servidor um endereço fixo dentro de casa.** Na página do
roteador, procure "DHCP", "Reserva de IP" ou "IP estático" e reserve um endereço
para o servidor (ex.: `192.168.0.50`). Para ver o endereço atual do servidor:
```
hostname -I
```
(o primeiro número é o que importa).

**5A.2. Repassar as portas no roteador.** Na página do roteador, procure
"Encaminhamento de portas", "Port forwarding", "NAT" ou "Servidor virtual" e crie
duas regras, ambas para o IP do servidor (ex.: `192.168.0.50`):

| Porta externa | Porta interna | Protocolo |
|---|---|---|
| 80 | 80 | TCP |
| 443 | 443 | TCP e UDP |

**5A.3. Criar o registro A no registro.br.**

1. Entre em https://registro.br e clique no seu domínio.
2. Na parte de **DNS**, clique em **Editar zona** (se aparecer "modo avançado",
   ative).
3. Clique em **Nova entrada** e preencha:
   - Nome: deixe **em branco** (vale para o próprio `camia.app.br`)
   - Tipo: `A`
   - Dados / Endereço IPv4: o número que apareceu no `curl -4 ifconfig.me`
4. Salve. Pode levar de alguns minutos a algumas horas para valer. Para conferir,
   no Terminal:
   ```
   getent hosts camia.app.br
   ```
   Quando aparecer o seu IP, está pronto.

Siga para o **Passo 6** escolhendo a opção **1** do configurador.

---

## Passo 5B. Caminho B: Cloudflare Tunnel

**5B.1. Pôr o domínio na Cloudflare (grátis).**

1. Crie uma conta em https://dash.cloudflare.com/sign-up.
2. Clique em **Adicionar um domínio** (Add a domain), digite `camia.app.br`
   e escolha o plano **Free**.
3. A Cloudflare mostra **dois servidores de nomes** (algo como
   `ana.ns.cloudflare.com` e `bob.ns.cloudflare.com`). Deixe essa página aberta.
4. Em outra aba, entre em https://registro.br, clique no seu domínio, procure
   **Alterar servidores DNS** e troque pelos dois nomes que a Cloudflare mostrou.
   Salve.
5. Volte à Cloudflare e clique para conferir. Quando ela avisar que o domínio
   está **ativo** (pode levar de minutos a algumas horas, às vezes chega e-mail),
   siga.

**5B.2. Criar o túnel.**

1. Na Cloudflare, abra **Networking** > **Tunnels** (em algumas contas fica em
   **Zero Trust** > **Networks** > **Tunnels**) e clique em **Create Tunnel**.
2. Dê o nome `camia` e confirme.
3. Em "ambiente", escolha **Docker**. Aparece um comando com `--token` seguido de
   um texto bem longo. **Copie esse texto longo** (é o token) e guarde. Não
   precisa rodar o comando: o configurador faz isso.
4. Adicione a rota (pode ser em **Routes** > **Add route** > **Published
   application**, ou "Public hostname"):
   - Subdomínio: deixe **em branco**
   - Domínio: `camia.app.br`
   - Serviço / Service URL: `http://caddy:80`
   Salve.

Siga para o **Passo 6** escolhendo a opção **2** do configurador e cole o token.

---

## Passo 6. Configurar a CamIA (domínio e senhas)

```
bash servidor/configurar.sh
```

Ele pergunta:

1. O caminho (1 = domínio direto, 2 = Cloudflare Tunnel, 3 = só rede local).
2. O endereço do site (caminho A) ou o token do túnel (caminho B).
3. **Usuário e senha de acesso** ao site. O navegador pede isso antes de abrir a
   CamIA. Passe para o comitê e para quem for usar na demo.
4. **Senha da Administração** (a página de importar PDFs, treinar etc.).

As respostas ficam em `.env` e `servidor/senha.caddy`, que **não vão** para o
GitHub. Para trocar algo, rode o mesmo comando de novo.

---

## Passo 7. Dados: só casos fictícios ou a base do Mac?

- **Sem copiar nada:** a CamIA abre só com os **casos fictícios** de `exemplos/`
  (modo demonstração). É o mais seguro para um site aberto na internet.
- **Copiar a base do Mac** (planilha dos 50 casos, banco, anamneses, treino e a
  persona real da professora): a classificação fica igual à do Mac. Faça só se
  a equipe e as professoras concordarem em deixar esses dados num servidor
  acessível pela internet (mesmo com senha). **Nunca** coloque anamneses de
  pacientes reais identificáveis.

Para copiar, ligue o Mac na mesma rede do servidor e, **no Mac**, abra o Terminal:

```
cd ~/Library/CloudStorage/OneDrive-Pessoal/TTT2027/camia
```
```
git pull
```
```
bash servidor/enviar_do_mac.sh SEU-USUARIO-LINUX@IP-DO-SERVIDOR
```

Exemplo: `bash servidor/enviar_do_mac.sh robson@192.168.0.50`. Ele pede a senha
do Linux (se pedir para confirmar a "fingerprint", digite `yes`). Se der erro de
conexão, no servidor rode `sudo apt-get install -y openssh-server` e tente de novo.

Quando as novas anamneses chegarem, é só importar pela página
**Administração** do próprio site, como no Mac.

---

## Passo 8. Ligar

No servidor, dentro de `~/camia`:

- Caminho A ou rede local:
  ```
  docker compose up -d --build
  ```
- Caminho B (túnel):
  ```
  docker compose --profile tunel up -d --build
  ```

Na primeira vez demora (monta a imagem e baixa uns 20 GB de modelos). Para
acompanhar o download dos modelos:

```
docker compose logs -f modelos
```

Quando aparecer `MODELOS PRONTOS`, aperte `Ctrl` + `C` (só sai da tela de
acompanhamento; nada desliga).

Abra `https://camia.app.br` no navegador, digite o usuário e a senha
de acesso, e a CamIA aparece. No caminho A, o primeiro acesso pode levar uns
segundos a mais enquanto o certificado HTTPS é emitido.

---

## Passo 9. Testar antes da demo

- [ ] Abrir o site no **celular, com o Wi-Fi desligado** (assim testa de fora).
- [ ] O navegador pede usuário e senha; com a senha errada, não entra.
- [ ] Aparece o cadeado ao lado do endereço.
- [ ] Classificar um caso fictício na Triagem avulsa (a primeira resposta pode
      demorar uns segundos, enquanto o modelo carrega na placa).
- [ ] Gravar uma frase pelo microfone (a voz só funciona com `https://`).
- [ ] Entrar na Administração com a senha dela.
- [ ] Reiniciar o servidor (`sudo reboot`) e ver que o site volta sozinho.

---

## Comandos do dia a dia

Sempre dentro de `~/camia` (`cd ~/camia`). No caminho B, acrescente
`--profile tunel` logo depois de `docker compose` nos comandos de ligar.

| Para | Comando |
|---|---|
| Ver se está tudo ligado | `docker compose ps` |
| Ligar | `docker compose up -d` |
| Desligar | `docker compose down` |
| Reiniciar só o app | `docker compose restart camia` |
| Ver mensagens do app | `docker compose logs -f camia` (sair: `Ctrl` + `C`) |
| Atualizar para a versão nova do GitHub | `git pull` e depois `docker compose up -d --build` |
| Ver o uso da placa | `nvidia-smi` |
| Backup dos dados | `tar czf ~/camia-dados-$(date +%F).tar.gz dados` |

Depois de ligado uma vez, tudo volta sozinho quando o computador reinicia.

---

## Problemas comuns

- **O navegador diz que o site não existe:** o DNS ainda não valeu. Espere e
  confira com `getent hosts camia.app.br` (caminho A) ou se o domínio
  está "ativo" na Cloudflare (caminho B).
- **Caminho A: erro de certificado ou o site não abre de fora:** as portas 80 e
  443 não chegam ao servidor. Confira as regras do roteador e o IP público
  (`curl -4 ifconfig.me`). Veja as mensagens com `docker compose logs caddy`.
- **Caminho B: erro 502 ou 1033 da Cloudflare:** o túnel não está ligado ou a rota
  está errada. Confira `docker compose --profile tunel ps` e se a rota aponta para
  `http://caddy:80`.
- **Caminho B: o túnel não fica "Healthy" na Cloudflare (comum em rede de
  universidade):** veja `docker compose --profile tunel logs tunel`. Se aparecer
  erro de conexão ou "timeout", a rede pode bloquear UDP. Abra o `.env` com
  `nano .env`, acrescente a linha `CAMIA_TUNEL_PROTOCOLO='http2'`, salve
  (`Ctrl` + `O`, Enter, `Ctrl` + `X`) e rode
  `docker compose --profile tunel up -d`. Se ainda assim não conectar, a rede
  bloqueia a porta 7844 de saída: peça à informática da unidade para liberar
  saída TCP 7844 para a Cloudflare, ou leve o servidor para uma rede comum.
- **A CamIA diz que o modelo não responde:** os modelos ainda estão baixando
  (`docker compose logs -f modelos`) ou o Ollama não achou a placa
  (`docker compose logs ollama`).
- **"Cannot connect to the Docker daemon at unix:///home/.../desktop/docker.sock":**
  o comando docker voltou a apontar para o Docker Desktop (acontece quando alguém
  abre o Docker Desktop). Rode `docker context use default` e repita o comando.
  A CamIA usa o Docker Engine, porque o Docker Desktop não usa a placa NVIDIA no
  Linux.
- **"permission denied" ao usar docker:** saia da conta do Linux e entre de novo
  (passo 4), ou ponha `sudo` na frente do comando.
- **Erro de permissão na pasta `dados`:** rode
  `sudo chown -R $(id -u):$(id -g) dados` e `docker compose restart camia`.

---

## Segurança (site aberto para a demo)

- O site inteiro pede **usuário e senha** (Caddy) e só funciona com **HTTPS**.
- A porta do app (8501) e a do Ollama (11434) **não** saem para a internet:
  só o Caddy (80 e 443) fica exposto.
- Os buscadores são avisados para não indexar (`noindex`).
- A CamIA é uma ferramenta educacional: a cor sugerida não substitui a decisão
  clínica. Vale dizer isso na apresentação.
- **Não** coloque dados reais de pacientes no servidor público. Depois do Demo
  Day, se não for mais usar, desligue com `docker compose down`.
