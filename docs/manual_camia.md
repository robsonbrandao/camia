<!--
Base da AJUDA DA MASCOTE (canto inferior da tela). A mascote responde só com
o que está aqui e cita a seção ("## " ou "### ").
Origem: Claude Doc "Manual de uso da CamIA"
https://claude.ai/artifact/MSfd8URBX33cytG7sGjxNR  (exportado em markdown em 2026-12-11)
Para atualizar: exporte o doc de novo em Markdown e cole aqui, mantendo a
seção final "Sobre a mascote de ajuda". As figuras ficam de fora (só no doc).
-->

# Manual de uso da CamIA

## Antes de começar

A CamIA sugere a cor de urgência de um paciente de odontologia a partir do relato, e **quem decide é sempre o clínico**. Este manual mostra como abrir o app no Mac, o que cada tela faz e sete casos práticos do começo ao fim. Ele vale para a **Interface 4.3** (o número aparece no pé da barra lateral).

**Para quem é cada parte**

| Quem | Leia primeiro | Casos práticos |
| --- | --- | --- |
| Aluno ou estagiário | Abrir a CamIA, Triagem, Ficha do caso | Casos 1, 2 e 3 |
| Professor ou supervisor | Triagem (confirmar como professor), Administração | Casos 4 e 5 |
| Quem cuida do sistema e do treino | Tudo, com atenção a Administração e Onde ficam os dados | Casos 5 e 6 |

**Três regras que valem para todo mundo**

1. **A CamIA não substitui o supervisor.** Ela é apoio ao estagiário. Com sinal de emergência (falta de ar, inchaço descendo para o pescoço, sangramento que não para), chame o supervisor na hora, sem esperar a tela.
2. **Nunca use dados reais em demonstração, prints ou no GitHub.** Todos os exemplos deste manual são fictícios e saíram do **modo demonstração**. O repositório no GitHub é público.
3. **O que está marcado como PROPOSTA ainda não foi validado pela professora responsável.** Isso inclui: as regras de sinais de alerta, os próximos passos por cor, os três destinos (urgência odontológica, avaliação médica, agendamento eletivo), a lista de hipóteses diagnósticas e as regras das perguntas rápidas de dor. Na tela elas aparecem com o selo "proposta: a validar pela professora responsável". Os tempos máximos de espera por cor já foram confirmados: Vermelho imediato, Laranja 10 min, Amarelo 60 min, Verde 120 min e Azul 240 min.

**Sobre os prints.** Foram tirados num computador de teste com a base de exemplo (15 casos fictícios) e sem a IA local e sem a voz ligadas. Por isso aparecem os avisos "Base de exemplo", "IA local desligada" e "Voz indisponível". No Mac da equipe, com a planilha dos 50 casos e o Ollama aberto, esses avisos não aparecem.

**Interface 4.3.** A CamIA ganhou **logo** própria: os dois balões de conversa aparecem no topo da barra lateral, na aba do navegador e na Ficha do caso em PDF. As cores da logo (azul-petróleo e magenta) são só da marca e **não** têm relação com as cores de urgência.

**Interface 4.2.** Nova página **Integração ROMEO** (em Outras ferramentas). Ela mostra, ao vivo e lado a lado, a proposta de ligar a CamIA ao ROMEO, o sistema da faculdade que cadastra os pacientes: o ROMEO manda só o **código do caso** e o relato **sem identificação**, a CamIA põe na fila, e ao encerrar no box devolve a cor, o ajuste, os procedimentos e os medicamentos pelo código. O ROMEO junta tudo no prontuário. Hoje o ROMEO não tem API: na página ele é **simulado**, com **pacientes fictícios**. Veja "Integração com o ROMEO".

**Interface 4.1.** Duas novidades para mostrar a IA **aprendendo** e **pedindo ajuda**. A **Curva de aprendizado** (Administração > Painel, e no Painel do gestor) mostra o acerto da triagem a cada versão da base de casos, sempre medido do mesmo jeito. E, quando a CamIA está **insegura** (confiança baixa), o box mostra um aviso em magenta e o botão **Pedir ajuda à professora** fica em destaque, antes do Confirmar. Veja "Curva de aprendizado" e "No box".

**Interface 4.0.** Só **3 lugares** no computador: a pasta de **anamneses** (o PDF que cai lá entra na fila sozinho), a pasta de **treino** (ao encerrar cada paciente, vai para lá tudo o que foi feito) e o **banco**. No box, o estagiário escolhe o nome na lista da equipe e **decide a cor**; depois a professora faz o **checkout** na Administração, e só caso com checkout treina a CamIA. A Administração avisa quando há casos novos para **retreinar**, mostra quem entra e quem fica de fora do próximo treino e por quê, o desempenho de cada estagiário e tem o botão **Zerar**. A mascote passou a responder **números do sistema** (quantos atendimentos, box mais usado, cores, tempo médio), contando no banco na hora. Na página Atendimento, os **medicamentos** são escolhidos numa lista. Veja "Os 3 lugares da CamIA", "Checkout da professora" e "Sobre a mascote de ajuda".

**Interface 3.9.** O caminho do paciente é **Fila → Box → Atendimento**. A Fila é a tela inicial: a CamIA classifica cada paciente que chega e ordena a fila. Quando o paciente é chamado, o **Box** mostra a mesma ficha da Triagem (cor, o que pesou, casos parecidos, hipóteses, destino e próximos passos); o atendente confere a cor e só então abre o atendimento. O **box 1 é de emergência**: fica fechado e só abre para um Vermelho quando os boxes 2 a 5 estão ocupados. A Triagem virou **Triagem avulsa**, para casos fora da fila. Veja "Fila e boxes".

**Interface 3.7.** Esta versão traz a mascote de ajuda no canto inferior direito de todas as páginas (ela tira dúvidas de uso com base neste manual e não responde perguntas clínicas) e três novidades: o Paciente simulado, a caixa "O que mudaria a cor?" e o grau de confiança. Veja "Novidades da Interface 3.7" e o Caso 7.

## Abrir a CamIA no Mac

A CamIA roda inteira no Mac da equipe: nada do relato sai do computador. São três etapas: abrir o Ollama, rodar um comando no Terminal e abrir o endereço no navegador.

**Etapa 1. Abrir o Ollama (a IA local)**

1. Abra o **Finder** > **Aplicativos** > **Ollama** (ícone de lhama). Aparece um ícone na barra de menus, no alto da tela.
2. Se o Ollama estiver fechado, a CamIA funciona só com os casos de referência e mostra "IA local desligada" no topo. A cor continua sendo sugerida, mas sem a revisão da IA.

**Etapa 2. Rodar a CamIA no Terminal**

1. Abra o **Terminal** (Cmd+Espaço, digite Terminal, Enter).
2. Copie e cole estas três linhas, uma de cada vez, apertando Enter depois de cada uma:

```
cd ~/Library/CloudStorage/OneDrive-Pessoal/TTT2027/camia
source .venv/bin/activate
CAMIA_LLM_MODEL=qwen3.5:27b streamlit run app.py --server.port 8501
```

3. Depois da segunda linha, o começo da linha do Terminal passa a mostrar `(.venv)`. Isso indica que o ambiente da CamIA está ativo.
4. Depois da terceira linha, aparece `Local URL: http://localhost:8501`. **Não feche essa janela do Terminal** enquanto estiver usando a CamIA.

**Etapa 3. Abrir no navegador**

1. O navegador costuma abrir sozinho. Se não abrir, digite `http://localhost:8501` na barra de endereço do Chrome ou do Safari.
2. Confira no pé da barra lateral, à esquerda: tem que estar escrito **CamIA · Interface 4.3**. Se estiver outro número, veja "Problemas comuns".

**Para fechar.** Volte ao Terminal e aperte **Control+C**. Depois feche o navegador. O Ollama pode continuar aberto.

**Para atualizar o código** (quando alguém avisar que há versão nova no GitHub), com a CamIA fechada, no Terminal:

```
cd ~/Library/CloudStorage/OneDrive-Pessoal/TTT2027/camia
git pull
source .venv/bin/activate
pip install -r requirements.txt
```

Depois abra de novo pela Etapa 2 e, no navegador, aperte **Cmd+Shift+R** para limpar a página antiga.

## As páginas da CamIA

A barra lateral, à esquerda, tem dois grupos. **Atendimento do paciente**: 1 · Fila, 2 · Box e 3 · Atendimento, nessa ordem, que é o caminho de todo paciente. **Outras ferramentas**: a Triagem avulsa (para casos fora da fila), o Paciente simulado (treino), a Integração ROMEO (demonstração), o Painel do gestor e a Administração.

| Página | Quem usa | Para que serve | Pede senha? |
| --- | --- | --- | --- |
| 1 · Fila (tela inicial) | Recepção, professora, todos | Quem espera, em que ordem, o que cada box está fazendo; chegada de pacientes e modo simulação | Não |
| 2 · Box | Atendente de cada box | Chamar o próximo, ver a ficha com a classificação (a mesma da Triagem), confirmar ou reclassificar a cor, pedir ajuda, abrir o atendimento e encerrar | Não |
| 3 · Atendimento | Atendente do box | Registrar o que foi feito e exportar exemplos para e-SUS e RNDS | Não |
| Triagem avulsa | Aluno, estagiário, professor | Classificar um paciente fora da fila (relato, cor, destino, hipóteses, Ficha do caso); dá para mandá-lo para a fila | Só para confirmar como professor |
| Paciente simulado | Aluno | Treinar a anamnese com pacientes fictícios, escolher a cor e ver o que faltou perguntar | Não |
| Integração ROMEO | Quem apresenta, coordenação | Demonstrar a ligação com o ROMEO: paciente fictício cadastrado no ROMEO entra na fila só com o código e o resultado volta para o prontuário dele | Não |
| Painel do gestor | Coordenação | Quantos pacientes por cor e destino, e se a espera ficou dentro do tempo máximo | Não |
| Administração | Professor e quem cuida do treino | Checkout da professora, treinar, voltar versão, avaliar, desempenho dos estagiários, pastas, zerar | Sim |

**As cinco cores e o tempo máximo de espera**

| Cor | Nome | Tempo máximo de espera |
| --- | --- | --- |
| Vermelho | Emergência | Imediato |
| Laranja | Muito urgente | até 10 min |
| Amarelo | Urgente | até 60 min |
| Verde | Pouco urgente | até 120 min (2 h) |
| Azul | Não urgente | até 240 min (4 h) |

Fonte dos tempos: Protocolo de Classificação de Risco (base Manchester), SMS Aparecida de Goiânia-GO, 2025. Na tela, essas cinco cores aparecem **só** na classificação de urgência; nenhum outro botão ou aviso usa essas cores.

**Os três destinos** (proposta a validar pela professora): **urgência odontológica** (Vermelho, Laranja e Amarelo, atendimento no pronto-atendimento), **avaliação médica** (quando há sinal que pode envolver o corpo todo ou a respiração, por exemplo inchaço com febre ou dificuldade para engolir) e **agendamento eletivo** (Verde e Azul, orientar e agendar na clínica ou na UBS).

## Triagem, passo a passo

No dia a dia, a classificação aparece no **Box** (veja "Fila e boxes"). A **Triagem avulsa** é para casos fora da fila: um paciente que o clínico já tem na mão, um teste ou uma aula. Os cartões são os mesmos que o Box mostra.

A Triagem tem cinco cartões numerados: 01 Relato, 02 Classificação, 03 Decisão do clínico, 04 Próximos passos e 05 Ficha do caso. Os cartões de 02 em diante só aparecem depois de clicar em **Classificar urgência**.

### 1. Colocar o relato (cartão 01)

Há três jeitos de colocar o relato. Todos vão parar na mesma caixa de texto, que pode ser corrigida à mão antes de classificar.

- **Voz.** Clique no microfone, deixe o paciente falar, clique de novo para parar e depois em **Transcrever para a caixa de texto**. A transcrição roda no Mac (Whisper). A transcrição original fica guardada em "Transcrição bruta (auditoria)".
- **Digitado.** Escreva na caixa "Queixa, há quanto tempo, sinais, remédios, doenças e hábitos". Escreva como no prontuário: onde dói, desde quando, se tem inchaço ou febre, o que tomou, doenças e remédios de uso contínuo. **Nunca escreva o nome do paciente.**
- **PDF da ficha.** Clique em **PDF da ficha** e escolha a "Impressão de Anamnese" do sistema da FOUSP. A CamIA lê o PDF só na memória (não salva o arquivo), descarta nome, documentos e datas e monta um relato em quatro parágrafos. Aparecem três botões: **Polir (LLM)** melhora a redação, **Texto da ficha** volta ao texto original e **Descartar ficha** limpa tudo.

### 2. Responder as perguntas rápidas (opcional, mas recomendado)

Logo abaixo do relato fica "Perguntas rápidas": dor de 0 a 10, há quanto tempo começou, tipo da dor, uso de anticoagulante e imunidade baixa. Deixe em branco o que não perguntou.

- Dor 8 a 10 não deixa a cor ficar abaixo de **Laranja**. Dor 5 a 7 não deixa ficar abaixo de **Amarelo**. *Proposta a validar pela professora.*
- Anticoagulante com sangramento segura em Laranja. Imunidade baixa com inchaço, febre ou pus leva o destino para avaliação médica.

Preencha também a **Idade** (opcional) e clique em **Classificar urgência**.

### 3. Ler a classificação (cartão 02)

De cima para baixo, o cartão mostra:

1. **Dados do caso**: palavras-chave do paciente (idade, doenças, tipo e duração da dor, sinais). Vêm de um vocabulário fixo, então nome e endereço nunca viram palavra-chave.
2. **A cor sugerida**, com a confiança (alta, média ou baixa) e o **tempo máximo de espera**. Se aparecer "Subiu de ... para ...", a CamIA ficou na dúvida ou achou um sinal de alerta e escolheu a cor mais grave.
3. **Emergência** (só quando há sinal grave): um quadro escuro manda chamar o supervisor **agora**.
4. **Por quê**: os sinais, as respostas rápidas, a anamnese e os casos parecidos que levaram à cor.
5. **Direcionamento sugerido**: um dos três destinos, com o motivo e, quando houver, um alerta de "Atenção à saúde geral" (por exemplo, medir a pressão de um hipertenso).

### 4. Conferir o que pesou, os casos parecidos e as hipóteses

- **O que pesou no relato**: o texto aparece grifado. Passe o mouse sobre o grifo para ver o motivo. Sublinhado forte = sinal de emergência ou que segura em Laranja; fundo azul-claro = item da anamnese; pontilhado = palavra que o modelo associa à cor; riscado = sinal citado com negação ("sem febre"), que não pesou.
- **Casos parecidos**: os três casos da base mais parecidos e a cor que a professora deu a cada um. O número à direita (0 a 1) é o quanto se parecem.
- **Hipóteses diagnósticas**: até três condições de uma lista fixa de 15, cada uma com as palavras do relato que a apoiam e o que conferir no exame. **Hipótese não é diagnóstico.** Com o Ollama aberto aparece o botão **Revisar com a IA local**, que só pode escolher hipóteses da lista e precisa citar trechos do relato.

### 5. Decidir a cor e quem confirma (cartão 03)

1. Se concorda, deixe a cor sugerida marcada. Se discorda, clique na cor certa: o botão muda para "Registrar como ...".
2. Escreva um **comentário** curto quando trocar a cor (sem nome do paciente). Ex.: "troquei porque há trismo importante".
3. Marque **quem está confirmando**:
   - **Estagiário(a)**: a cor fica registrada, mas **não treina** a CamIA. O professor confirma depois, na Administração.
   - **Professor(a)/supervisor(a)**: pede a **senha da Administração** a cada caso. Só essa cor vira gabarito de treino.
4. Clique em **Confirmar sugestão** (ou **Registrar como ...**). Aparece a mensagem verde com o código do caso (C00001, C00002...) e o botão **Abrir atendimento**.

No modo demonstração a senha não é pedida e nada é gravado.

### 6. Seguir os próximos passos (cartão 04)

O cartão mostra o que fazer para a cor escolhida: quem avisar, o que reavaliar enquanto o paciente espera e quando reclassificar. Ele acompanha a cor que você marcou, não só a sugerida. *Proposta da equipe, a validar pela professora; não é protocolo oficial.*

### O modo demonstração

A chave **Demonstração**, ao lado de "PDF da ficha", mostra cinco casos fictícios, um de cada cor. Um clique carrega o relato, as perguntas rápidas e a idade, e já classifica. Abaixo da cor aparece a cor em que o exemplo foi pensado e se a CamIA chegou nela. **Nada do modo demonstração é gravado na base de casos.** Use-o para treinar alunos novos e para apresentar.

**Dica: paciente novo, página nova.** Ao trocar de paciente digitando um relato novo, as perguntas rápidas e a idade do paciente anterior continuam marcadas. Antes de cada paciente novo, aperte **Cmd+R** (recarregar) ou zere as perguntas rápidas à mão.

## Ficha do caso e Atendimento

### Ficha do caso (cartão 05)

Depois de confirmar a cor, aparece o cartão **Ficha do caso**, para o aluno levar ao atendimento.

1. Em "Seu nome na ficha (opcional)", escreva o nome de **quem confirmou a cor**, nunca o do paciente. Esse nome vai só para a ficha baixada e não é gravado na base.
2. Clique em **Baixar ficha (PDF)** para imprimir, ou em **Baixar texto** para colar em outro sistema. "Ver o texto da ficha" mostra o texto para copiar.
3. A ficha traz: palavras-chave, cor final e tempo máximo, quem confirmou, a sugestão da CamIA e o porquê, o destino e as hipóteses, o relato **desidentificado** (nomes, datas, telefones, endereços e números longos viram marcas como \[nome\] e \[data\]), os próximos passos e espaço para anotações. Casos parecidos de outros pacientes não entram.
4. Confira a ficha antes de imprimir.

### Atendimento

A página **Atendimento** registra o que aconteceu depois da triagem. Ela fica só neste Mac, **não treina a cor** e não guarda nome, CPF, CNS nem data de nascimento.

**Como abrir.** Na Triagem, depois de confirmar a cor, clique em **Abrir atendimento**. A página abre com a cor, as palavras-chave, as perguntas rápidas, o destino e as hipóteses já preenchidos. Para um paciente que não passou pela triagem, use **Novo sem triagem**. Para continuar um atendimento aberto, escolha-o na lista do cartão 01 (cada um tem um código AT-0001, AT-0002...).

**O que preencher**

| Cartão | Campos | Dica |
| --- | --- | --- |
| 02 Dados do atendimento | Tipo, local, data e hora da chegada, do início e do fim, sexo, gestante, necessidades especiais | A chegada já vem com a hora da triagem. Corrija se o paciente chegou antes. A tela mostra a espera até o início contra o tempo máximo da cor |
| 03 Informações clínicas | Exame, problema avaliado (CID-10 ou CIAP-2), vigilância em saúde bucal, procedimentos (SIGTAP), dentes, prescrição | O problema é o que **o exame confirmou**, não a hipótese da triagem |
| 04 Complicação | Houve? Qual? O que foi feito |  |
| 05 Conduta e retorno | Precisa de retorno? Motivo, conduta/desfecho, fornecimento (escova, creme, fio), quem atendeu, CBO | Estagiário não tem CBO: a ficha sai no CBO do dentista responsável (223208) |
| 06 Salvar | **Salvar rascunho** ou **Finalizar atendimento** | O aviso amarelo lista o que falta para a ficha do e-SUS ficar completa. Finalizado pode ser reaberto com **Reabrir para corrigir** |

**Exportar (cartão 07).** Três botões: **Resumo** (texto), **e-SUS APS** (ficha odontológica no formato LEDI, em JSON) e **RNDS** (pacote FHIR no estilo do RAC). São **exemplos não homologados**: nada é enviado a lugar nenhum. CPF/CNS, data de nascimento, CNES e município aparecem como PREENCHER\_NO\_PEC. O envio real seria feito pelo PEC da unidade e, a partir dele, para a RNDS.

## Administração e Painel do gestor

### Como a CamIA aprende

No atendimento, **o estagiário decide** a cor no box, com a IA ajudando; na dúvida, chama a professora. Para o **treino**, há um filtro, porque a IA aprende o que recebe. Um caso só entra no treino quando estas coisas acontecem, nesta ordem:

1. **O paciente foi encerrado no box.** Tudo o que foi feito (triagem da IA, a decisão do estagiário com o motivo, o atendimento com os medicamentos) vai para a **pasta de treino**.
2. **A professora fez o checkout** na Administração, aba **2 · Checkout da professora**: **Aprovar** (a cor do estagiário vira gabarito) ou **Corrigir cor**. A cor do estagiário sozinha não treina.
3. **Passou a carência**: dias entre o atendimento e o treino (padrão 30, muda em Ajustes).
4. **Alguém clicou em retreinar.** Cada retreino cria uma **versão** nova do modelo, com prévia antes × depois, e dá para voltar a qualquer versão anterior.

Os 50 casos da planilha da professora são a **versão 1**, o marco zero. Cerca de 20% dos casos novos vão sozinhos para um **conjunto de teste** que nunca treina: é com ele que cada retreino mostra se a CamIA melhorou ou piorou. Fora do treino ficam também: possível repetição e descartado. A aba **3 · Treinar** mostra, caso a caso, quem entra no próximo treino e quem fica de fora e por quê.

Os números (quantos atendimentos, box mais usado, tempo médio) **não precisam de treino**: a mascote conta no banco na hora em que você pergunta.

### Curva de aprendizado

Fica em Administração > **Painel** (primeiro cartão) e no fim do **Painel do gestor**. É um gráfico com um ponto por **versão** da base de casos: a versão 1 são os 50 casos da professora, e cada retreino (só com casos que tiveram checkout) cria a próxima. A linha cheia é o **acerto** (mesma cor da professora) e a tracejada é a **subtriagem** (a CamIA deu cor menos grave: o erro perigoso, quanto menor melhor).

Para ser justo, toda versão é medida **do mesmo jeito**, sozinha, ao abrir a página: só o relato (como na voz), sem o LLM e sem embeddings. Por isso os números são mais baixos que os da aba 5 · Avaliar com o LLM ligado. São duas medidas:

- **Deixa um de fora** (sempre aparece): cada caso da versão é escondido e a CamIA tenta acertar a cor aprendendo só com os outros.
- **Casos que nenhuma versão viu** (o mais justo): aparece quando há 5 ou mais casos com cor da professora que ainda não treinaram (conjunto de teste, carência ou prontos para treinar). Todas as versões são testadas nesses mesmos casos.

Enquanto só existir a versão 1, a curva tem um ponto só. A chave **Exemplo fictício** mostra como o gráfico fica depois de alguns retreinos, com o selo **Exemplo**: só a versão 1 do exemplo é real. Na apresentação, diga isso em voz alta. Uma medida feita nos 50 casos, sem o LLM, mostrou que aprender com 10 a 45 casos dá acerto parecido (34% a 37%) e com 49 dá 42%: ainda não dá para afirmar que mais casos melhoram a CamIA; a curva real vai mostrar.

### Checkout da professora

1. Entre em **Administração** > **2 · Checkout da professora**.
2. A tabela mostra os casos encerrados no box: senha, estagiário, a cor da IA, a cor que o estagiário decidiu, o motivo da mudança e a queixa.
3. Marque os que estão certos (ou **Marcar todos**) e clique em **Aprovar**. Vários de uma vez.
4. Para mudar a cor de um caso, use **Corrigir a cor de um caso**: escolha o caso, a cor e clique em **Gravar**. **Descartar** tira o caso do treino.
5. Embaixo, **Onde a cor diverge da professora** mostra quanto os estagiários e a IA batem com a professora e as trocas mais comuns. Bom para o ensino.

No topo da Administração aparece o aviso **Retreinar** quando há atendimentos novos desde o último treino, com quantos esperam o checkout e quantos já podem entrar.

### Equipe e desempenho dos estagiários (aba 10 · Equipe)

1. Em **Administração** > **10 · Equipe**, cadastre cada pessoa: **Nome completo**, **Papel** (estagiário ou professor) e **Cadastrar**. **Tirar da lista** tira o nome do box, mas o histórico fica.
2. No box, quem pega o paciente **escolhe o nome nessa lista** (não digita). Assim os relatórios não têm o mesmo nome escrito de jeitos diferentes. O nome fica lembrado naquele box.

Na mesma aba, embaixo, a CamIA mostra, por estagiário: pacientes atendidos, quantos tiveram checkout, **concordância** com a professora, **subtriagem** (deu cor menos grave que a professora), quantas vezes reclassificou e o tempo médio de atendimento, mais um gráfico da evolução mês a mês. Os nomes ficam só neste computador e a mascote não responde números por estagiário.

### Recomeçar do zero (aba 11 · Zerar)

Para terminar a fase de testes e começar de novo. Volta a CamIA à **versão 1 (os 50 casos da professora)** e apaga a fila, os atendimentos, os consolidados, os casos novos e as versões depois da 1.

1. Leia a lista do que será apagado e do que fica.
2. Digite a senha da Administração e escreva **ZERAR**.
3. Clique em **Zerar e voltar à versão 1**.

Antes de apagar, a CamIA faz **backup** do banco e guarda os arquivos da pasta de treino em `backups/`, dentro da pasta do banco. Os 50 casos, a equipe, a senha, os ajustes e os PDFs da pasta de anamneses não são tocados.

### Entrar na Administração

1. Clique em **Administração** na barra lateral.
2. **Primeiro acesso:** crie a senha (mínimo 6 caracteres) e repita. Passe a senha só para quem cuida do treino. Ela fica guardada neste Mac, cifrada, e é a mesma pedida na Triagem para confirmar como professor.
3. Nos outros acessos, digite a senha e clique em **Entrar**. Para sair, use **Sair da Administração** na barra lateral.
4. **Esqueceu a senha?** No Terminal, dentro da pasta camia e com o `.venv` ativo, rode `python casos.py nova-senha`.

No topo aparecem o aviso **Retreinar** (quando há casos novos) e seis números: no modelo ativo, prontos para treino, em carência, sem checkout, teste e possível repetição.

### As abas

| Aba | O que faz | Quando usar |
| --- | --- | --- |
| Painel | Evolução do acerto, da subtriagem e da sobretriagem a cada versão | Depois de cada avaliação |
| 1 · Importar antigas | Só para anamneses antigas que não passaram pela fila: escolha os PDFs e clique em **Registrar na base de casos**. Depois a professora dá a cor na aba 2 | Raramente |
| 2 · Checkout da professora | Casos encerrados no box: **Aprovar** (em lote) ou **Corrigir cor**. Mostra onde estagiários e IA divergem da professora | Toda semana |
| 3 · Treinar | As regras do treino, quem entra e quem fica de fora e por quê, **1. Ver prévia do treino** (acerto e subtriagem antes e depois, sem gravar) e **2. Confirmar** | Quando aparecer o aviso Retreinar |
| 4 · Versões | Histórico das versões. **Usar esta versão** volta atrás (ou para frente) | Se a versão nova piorou |
| 5 · Avaliar | Teste "deixa um de fora", com ou sem LLM, e o **relatório de viés** por faixa etária, sexo e comorbidade | Antes de apresentar e depois de retreinar |
| 6 · Casos | Todos os casos por estado. Descartar um caso ou liberar uma "possível repetição" conferida | Para conferir casos |
| 7 · Sistema | Bolinhas verdes ou vermelhas: Ollama, modelos baixados, voz, casos no modelo. Mostra onde ficam o banco e as pastas | Quando algo não funciona |
| 8 · Ajustes | Dias de carência, nome da professora responsável (aparece nos selos "a validar"), % de casos para teste, trocar a senha | Raramente |
| 9 · Pastas | Os 3 lugares: anamneses, treino e banco | Uma vez, ao instalar |
| 10 · Equipe | Cadastro da equipe (a lista de nomes do box) e o desempenho e a evolução de cada estagiário | Ao começar e todo mês |
| 11 · Zerar | Volta à versão 1 (50 casos), com backup | Ao terminar os testes |

**Como ler o relatório de viés.** O ponto é o acerto do grupo, a linha é o intervalo de 95% e o traço cinza é o acerto geral. Ponto claro = grupo com menos de 10 casos. Com só 50 casos, intervalos largos e sobrepostos querem dizer que não dá para afirmar diferença entre grupos: o relatório mostra onde olhar, não prova viés.

### Painel do gestor

A página **Painel do gestor** mostra, para os atendimentos registrados: número de atendimentos, quantos foram atendidos dentro do tempo máximo da cor, espera mediana, pacientes por cor, pacientes por destino, espera real contra o tempo máximo de cada cor e atendimentos por dia.

1. Em "Dados", escolha **Atendimentos registrados** (os reais deste Mac) ou **Exemplo fictício** (gerado na hora, para apresentar; nada é gravado).
2. Em "Período", escolha últimos 7 dias, 30 dias ou tudo.
3. A espera real é o início do atendimento menos a chegada, ambos preenchidos na página Atendimento. Sem esses horários o painel não tem o que medir.
4. No cartão "Cor da IA x cor do box" aparece também quantos **pedidos de ajuda** à professora houve e quantos vieram do aviso de confiança baixa da CamIA.
5. No fim da página fica o cartão **A CamIA aprendendo**, com a curva de aprendizado (veja "Curva de aprendizado").

## Fila e boxes

O caminho do paciente é **Fila → Box → Atendimento**. A Fila é a tela inicial. Cada paciente que chega vira uma **senha** (P001, P002...) e a CamIA classifica na hora, sem esperar ninguém. A fila se ordena sozinha e se atualiza a cada poucos segundos. O humano entra no **box**: é lá que o atendente, com o paciente na frente, confere a cor e abre o atendimento.

### Como a fila se ordena

1. **Vermelho fura a fila** e aparece um aviso de emergência no alto da Fila.
2. Os outros pacientes são ordenados pelo **tempo que falta** até estourar o tempo máximo da cor (Laranja 10, Amarelo 60, Verde 120, Azul 240 min). Por isso um Verde que já espera há quase 2 horas passa na frente de um Amarelo que acabou de chegar: ninguém fica esquecido.
3. Quem passa do tempo da cor fica com a linha marcada e entra no contador **Tempo estourado**. Reavalie esse paciente (a dor, o inchaço e a febre podem ter piorado) e reclassifique no box se mudou.

### O box 1 é de emergência

O **box 1** fica **fechado**, esperando uma emergência. Ele só abre quando chega um paciente **Vermelho** e os boxes 2 a 5 estão todos ocupados. Nessa hora o cartão do box 1 fica vermelho e piscando, aparece o aviso "Box 1 de emergência ABERTO" e o botão **Chamar agora**. Só o Vermelho abre o box 1. Se algum dos boxes 2 a 5 estiver livre, o Vermelho é chamado por ele (ele fura a fila).

### As travas automáticas

- **Sinal de alerta** (falta de ar, inchaço descendo para o pescoço, sangramento que não para...) sobe a cor por **regra fixa**, não pela IA.
- **Confiança baixa:** o paciente entra com a cor **mais grave** das duas que a CamIA ficou em dúvida e recebe o selo **conferir no box**.
- **Espera estourada:** aviso na Fila para reavaliar.

### Como o paciente entra na fila

Na Fila, cartão **Chegada de pacientes**:

- **Pasta de anamneses:** solte os PDFs "Impressão de Anamnese" na pasta de anamneses (pelo Finder). Com a Fila aberta, a CamIA **lê sozinha a cada 10 segundos**, classifica e põe na fila. Os lidos vão para `lidos/`; repetidos ou ilegíveis vão para `com_problema/` e não entram duas vezes. **Ler a pasta agora** não espera os 10 segundos.
- **Enviar PDFs:** escolha um ou vários PDFs e clique em **Classificar e pôr na fila**.
- **Digitar o relato:** escreva e clique em **Classificar e pôr na fila**.
- **Pela Triagem avulsa:** para usar a voz ou as perguntas rápidas, classifique lá e clique em **Pôr na fila**.

O mesmo PDF não entra duas vezes na fila.

### No box

1. Na Fila, clique em **Chamar p/ box N** embaixo do cartão do seu box (ele fica azul quando há gente esperando). O primeiro da fila é chamado e a página do box abre sozinha. Também dá para abrir a página **2 · Box**, escolher o número no alto e clicar em **Chamar próximo**. Cada computador pode guardar o endereço do seu box nos favoritos, por exemplo `http://localhost:8501/box?box=3`. O paciente fica **travado** para o seu box: nenhum outro box consegue chamá-lo.
2. O box mostra a **ficha do paciente**, igual à da Triagem: senha e cor no alto, o relato com o que pesou grifado, a classificação (confiança, por quê, o que mudaria a cor, destino), casos parecidos, hipóteses e próximos passos. Os três passos aparecem logo abaixo da senha.
3. **Passo 1: conferir a cor.** Em **Quem está atendendo**, escolha o seu nome na lista da equipe (cadastrada pela professora em Administração > 10 · Equipe). Ele fica lembrado neste box. Depois clique em **Confirmar** ou abra **Reclassificar**, escolha a nova cor e escreva o motivo (obrigatório, sem nome do paciente). A troca fica registrada e aparece no Painel do gestor. Na dúvida, **Pedir ajuda à professora**: o pedido aparece na Fila e a fila continua andando. Quando a CamIA está **insegura** (confiança baixa: as partes dela discordam muito, a cor mais provável tem pouca força ou o relato é curto demais), aparece um aviso magenta **"A CamIA está insegura"** com os motivos, e o botão **Pedir ajuda à professora** fica em destaque, acima do Confirmar. A decisão continua sendo sua; o pedido fica contado no Painel do gestor.
4. **Passo 2: Abrir atendimento.** O botão só funciona depois do passo 1. Ele leva à página **3 · Atendimento** já com a cor, o relato, as hipóteses, o destino e a hora de chegada da fila. Se o paciente não veio, use **Não veio: devolver à fila** (volta no mesmo lugar) ou **Foi embora**.
5. Preencha e salve o atendimento. No alto da página Atendimento, **Voltar ao box N** leva de volta.
6. **Passo 3: encerrar.** No box, escolha **Finalizado**, **Encaminhado** ou **Desistiu** e clique em **Encerrar e liberar o box**.

A decisão no box é do estagiário. Ao encerrar, tudo o que foi feito com o paciente (triagem da IA, a sua decisão com o motivo, o atendimento com os medicamentos) vai para a **pasta de treino**. O caso só treina a CamIA depois do **checkout da professora** na Administração.

### Modo simulação (para a apresentação)

No fim da Fila, cartão **Modo simulação**. Os pacientes chegam sozinhos, um a cada poucos segundos, e o relógio anda mais rápido (10 vezes, por padrão: um Laranja estoura os 10 minutos em 1 minuto real). Os boxes 3 a 5 atendem sozinhos, o **box 2** fica com quem apresenta e o **box 1** abre sozinho se chegar um Vermelho com os outros ocupados. Nos boxes automáticos, **Ver box** mostra a ficha do paciente, só para leitura.

1. A simulação usa os PDFs da **pasta de anamneses** (primeiro os de `lidos/`, depois os soltos; até 30, na ordem do nome). Nada é movido nem apagado. Durante a simulação, a leitura automática da pasta fica pausada.
2. Na Fila, ajuste o intervalo, a velocidade e quantos boxes são automáticos, e clique em **Iniciar simulação**.
3. Clique em **Chamar p/ box 2**, confira a cor na frente da plateia (reclassifique um paciente, por exemplo) e abra o atendimento.
4. Para terminar, **Parar e apagar a simulação**. A fila real fica guardada e volta.

Sem PDFs na pasta, a simulação usa os 5 casos fictícios do modo demonstração. Nada da simulação vai para a base de casos.

### Os 3 lugares da CamIA (Administração, aba 9 · Pastas)

| Lugar | O que tem |
| --- | --- |
| **Anamneses de atendimento** | Solte aqui os PDFs dos pacientes que chegam: entram na fila sozinhos. Subpastas `lidos/` e `com_problema/` |
| **Atendimentos consolidados para treino** | Um arquivo por paciente encerrado, com tudo o que foi feito. Depois de cada treino, os usados vão para `versao_N/` |
| **Banco de dados dos atendimentos** | O arquivo `base_casos.sqlite` (fila, atendimentos, casos, versões). Backups em `backups/` |

Para mudar um lugar, cole o caminho completo (no Finder: botão direito na pasta, segure Option, "Copiar ... como Nome do Caminho") e clique em **Salvar esta pasta**. Ao mudar o banco, a CamIA leva o banco atual junto. A escolha fica no arquivo `camia_pastas.json`, que nunca vai para o GitHub. A pasta de chegadas de versões antigas vira a pasta de anamneses sozinha; se alguma pasta antiga ainda tiver PDFs, a aba mostra um botão para trazê-los.

## Integração com o ROMEO

O **ROMEO** é o sistema da faculdade que cadastra os pacientes e guarda as anamneses, com nome, CPF e datas. A proposta da CamIA é **não duplicar** esse cadastro: o ROMEO ganha duas portas (uma API) e a CamIA vira uma camada de IA em cima dele.

1. **ROMEO → CamIA.** O ROMEO entrega a anamnese nova com um **código do caso** (ex.: `RC-3A7F91`) no lugar do paciente. Nome, CPF, datas, telefone e endereço saem do texto **antes de sair do ROMEO**; vai a idade em anos, não a data de nascimento.
2. **A CamIA trabalha como sempre.** Classifica, põe na fila, o box confere a cor e abre o atendimento.
3. **CamIA → ROMEO.** Ao **encerrar no box**, a CamIA devolve pelo código: a cor da IA e a cor final (com o motivo do ajuste), se pediu ajuda à professora, o problema avaliado, os procedimentos, os medicamentos, a conduta, o retorno e o pacote FHIR (estilo RNDS).
4. **O ROMEO junta.** A tabela que liga o código ao paciente fica **só no ROMEO**, que grava o resultado no prontuário certo.

**Hoje o ROMEO não tem API.** A página Integração ROMEO usa um **ROMEO simulado**, com 8 pacientes **fictícios**. Esses pacientes passam pela fila e pelo atendimento, mas **não entram na base de casos nem no treino** e não contam nos números do Painel do gestor.

### Como demonstrar a integração

1. Abra **Integração ROMEO** e ligue a chave **CamIA conectada**.
2. Escolha um paciente fictício e clique em **Registrar anamnese**. Em poucos segundos ele aparece nas três colunas: **ROMEO** (com nome e CPF), **Fronteira** (o JSON exato que passou, sem identificação) e **CamIA** (só o código e a cor).
3. Vá em **1 · Fila**: o paciente está lá, com o selo "ROMEO". Chame para o box, confira ou reclassifique a cor (com motivo), abra o atendimento, marque procedimento e medicamento e finalize.
4. Volte ao box e clique em **Encerrar e liberar o box**.
5. Em **Integração ROMEO**, desça até **Prontuário consolidado no ROMEO**: aparece o paciente com nome e CPF, o texto como está no ROMEO ao lado do que a CamIA recebeu (as partes tiradas aparecem como `[nome]`, `[número]`, `[data]`) e tudo o que a CamIA devolveu.

Boa dica: o **Joaquim** (fictício) entra **Vermelho** e fura a fila; a **Marina** entra Laranja, e dá para mostrar o ajuste no box.

### Se o ROMEO cair (plano B)

Ligue a chave **Simular queda do ROMEO** (deixe **CamIA conectada** ligada) e encerre um paciente: o box libera normalmente e a devolução fica **pendente** (aviso na coluna CamIA). A fila continua recebendo pacientes pela pasta de anamneses. Desligue a chave: em poucos segundos a CamIA reenvia sozinha e o prontuário aparece. **Sincronizar agora** força na hora. **Recomeçar** apaga a demonstração dos dois lados (os pacientes reais não são tocados).

### Testar por HTTP (opcional)

Para mostrar que é uma API comum: num Terminal, na pasta camia, rode `python romeo_api.py` (fica ouvindo em `http://127.0.0.1:8600`). Em outro Terminal, abra a CamIA com `CAMIA_ROMEO_URL=http://127.0.0.1:8600` antes do `streamlit run app.py`. A página mostra "conexão: ROMEO por HTTP". As rotas estão em `docs/integracao_romeo.md`.

## Novidades da Interface 3.7

A Interface 3.7 traz três novidades. Os casos, os gabaritos e as regras delas são **proposta a validar pela professora**.

### Paciente simulado (treino de anamnese)

O aluno conversa com um paciente fictício, faz a anamnese, escolhe a cor e vê o que faltou perguntar. São 6 pacientes, um de cada cor e mais um Laranja por anticoagulante. Os casos reais nunca entram, e nada do treino é gravado na base de casos.

1. Na barra lateral, clique em **Paciente simulado**.
2. Escolha um paciente na lista, ou clique em **Sortear paciente**. Depois clique em **Começar com este**. Você vê só a idade, o sexo e o que o paciente diz ao chegar. A cor fica escondida.
3. Faça as perguntas. Digite na caixa **Sua pergunta ao paciente** e aperte Enter (ou clique em **Enviar**). Para perguntar por voz, grave no microfone e clique em **Enviar a pergunta falada**.
4. O paciente responde **só o que está escrito no caso**. Quando o caso não tem a informação, ele diz "Isso eu não sei dizer". Quando não entende, pede para perguntar de outro jeito. Com o Ollama aberto, a IA local só ajuda a entender a pergunta e nunca escreve a resposta.
5. O cartão **Anamnese que você levantou** mostra, como no prontuário, o que você já descobriu.
6. Quando terminar, escolha a cor em **Sua classificação** e clique em **Terminei: corrigir**.
7. A **Correção** mostra a sua cor e a do gabarito. Diz se foi subtriagem (cor menos grave, o erro mais perigoso) ou sobretriagem, explica por que o gabarito tem aquela cor e lista o que **faltou perguntar**, com o motivo de cada pergunta.
8. Ao lado, o cartão "O que a CamIA vê no que você levantou" mostra os sinais que mudariam a cor. Clique em **Baixar o resumo do treino** para guardar a conversa e a correção, ou em **Treinar outro paciente**.

O expansor **Dicas de perguntas** lista os assuntos que o paciente sabe responder: queixa, local, início, dor de 0 a 10, tipo da dor, inchaço, febre, abrir a boca, engolir, respiração, sangramento, pus, trauma, remédios, doenças, alergias, gravidez, hábitos e imunidade.

### O que mudaria a cor?

Na Triagem, logo abaixo da classificação (cartão 02), a caixa **O que mudaria a cor?** lista os sinais que fariam a cor subir. Por exemplo: "Sobe para Laranja se houver febre, trismo ou dor 8 ou mais".

- Um sinal **riscado** foi negado no relato ("sem febre"). Os outros não foram citados, então vale perguntar.
- Os sinais de emergência (Vermelho) ficam recolhidos. Clique na linha do Vermelho para ver.
- Quando a cor veio de uma regra fixa, a caixa também diz qual seria a cor sem aquele sinal.
- Tudo vem só das regras fixas e das perguntas rápidas, nunca de um palpite do modelo. A caixa não muda a cor sugerida.

### Grau de confiança

Abaixo da cor, a caixa **Confiança** diz alta, média ou baixa e mostra os motivos.

| Confiança | Quando aparece | O que fazer |
| --- | --- | --- |
| Baixa | As partes da CamIA (casos parecidos, classificador e IA local) discordam em 2 níveis ou mais, a cor mais provável tem pouca força ou o relato é muito curto | Chame o professor antes de confirmar. O aviso aparece também no cartão 03 |
| Média | As partes discordam em 1 nível, a força é média, o relato é curto ou a cor subiu por dúvida | Leia os motivos antes de confirmar |
| Alta | As partes concordam | Confirme ou troque como sempre: quem decide é o clínico |

Confiança não é chance de acerto. Nos 50 casos tabulados, a confiança baixa juntou os erros grandes, de 2 níveis ou mais (38% dos casos de confiança baixa, contra 5% dos de confiança alta). Ela não separa bem Verde de Amarelo. Sinal de emergência continua pedindo o supervisor **agora**, qualquer que seja a confiança.

## Casos práticos

Os sete casos abaixo são **fictícios** e podem ser refeitos na tela para treinar. Os casos 2 e 3 estão prontos no modo demonstração; os casos 1 e 4 são para digitar (copie o relato de cada um). A cor de cada exemplo serve para ensinar o uso da tela, não como conduta clínica.

### Caso 1. Aluno atende paciente Laranja por dor intensa

**Situação.** Paciente adulto, 35 anos, chega com dor de dente forte. O estagiário faz a triagem sozinho e o supervisor está em outra cadeira.

**Relato para digitar:** "Dor muito forte no dente de cima do lado direito há 2 dias. Dói sozinha, lateja e acordou à noite com dor. Tomou dipirona e não passou. Sem inchaço e sem febre. Não tem doenças."

1. Na Triagem, cole o relato na caixa de texto.
2. Em Perguntas rápidas, arraste **Dor agora** até **9**. Em Idade, digite **35**.
3. Clique em **Classificar urgência**.
4. Resultado esperado: **Laranja · Muito urgente**, tempo máximo **até 10 min**, destino **Urgência odontológica**. O "Por quê" cita a dor intensa (nota 8 a 10). Em "O que pesou", as palavras "inchaço" e "febre" aparecem riscadas porque o paciente negou. A hipótese mais apoiada é pulpite irreversível sintomática, com o teste a conferir no exame.
5. Leia **Próximos passos**: avisar o supervisor agora, o paciente passa à frente de Amarelo, Verde e Azul, e enquanto espera reavaliar sinais de alerta.
6. Em Decisão do clínico, deixe Laranja, marque **Estagiário(a)** e clique em **Confirmar sugestão**. A mensagem verde dá o código do caso (ex.: C00001) e lembra que o professor precisa confirmar a cor na Administração.
7. Baixe a **Ficha do caso (PDF)** e leve ao supervisor.
8. Depois do atendimento, clique em **Abrir atendimento** e preencha o que foi feito (veja "Ficha do caso e Atendimento").

**O que o aluno aprende:** a dor 9 sozinha já segura o paciente em Laranja, mesmo sem inchaço ou febre. A espera máxima é de 10 minutos, então o supervisor tem que ser avisado na hora.

### Caso 2. Caso que vai para avaliação médica

**Situação.** Dois pacientes com infecção: um com sinal de emergência, outro com inchaço e febre. Os dois estão no modo demonstração.

1. Ligue a chave **Demonstração** e clique em **1. Inchaço descendo para o pescoço**.
2. Resultado: **Vermelho · Emergência**, tempo **imediato**. Aparece o quadro escuro **Emergência**: "chame o supervisor agora", porque o relato tem dificuldade para respirar, inchaço que atinge o pescoço e não consegue engolir a própria saliva. O destino é **Avaliação médica**: o supervisor avalia junto e decide se aciona o médico, o pronto-socorro ou o SAMU (192). Como o paciente é diabético, aparece também "Atenção à saúde geral".
3. **Não espere a tela.** Num paciente real com esses sinais, o estagiário chama o supervisor no mesmo instante.
4. Agora clique em **2. Siso com rosto inchado e febre**.
5. Resultado: **Laranja · Muito urgente**, até 10 min, e também **Avaliação médica**, porque inchaço com febre indica que a infecção pode estar se espalhando. Entre as hipóteses aparece "Infecção que se espalha pelo rosto (celulite facial)".

**O que o aluno aprende:** cor e destino são coisas diferentes. Um Laranja pode ir para avaliação médica; o destino depende de sinais que envolvem o corpo todo, não só da cor. *As regras de destino são proposta a validar pela professora.*

### Caso 3. Caso Verde para agendamento eletivo

1. Com a Demonstração ligada, clique em **4. Dente do fundo quebrou**.
2. Resultado: **Verde · Pouco urgente**, até **120 min (2 h)**, destino **Agendamento eletivo**: não precisa de atendimento de urgência; orientar e agendar o tratamento na clínica da faculdade ou na UBS de referência.
3. As palavras-chave mostram "dor leve", "dor ao mastigar", "dor ao frio", "desde ontem" e "dente fraturado".
4. Confirme como Estagiário(a). No modo demonstração aparece "Nada foi gravado na base de casos".
5. Baixe a Ficha do caso para o paciente sair com a orientação registrada.

**O que o aluno aprende:** Verde não é "mandar embora". Se houver vaga no dia, pode ser atendido, mas sem passar à frente dos casos mais graves.

### Caso 4. Professor corrige a cor

Há dois jeitos de o professor dar a cor: na hora, na Triagem, ou depois, na Administração.

**A) Na hora, na Triagem**

**Relato para digitar:** "Dor no dente de baixo do lado esquerdo há 4 dias, piora com frio e ao mastigar e passa em poucos minutos. Restauração caiu semana passada. Sem inchaço, sem febre. Hipertensa, toma losartana." Idade: **47**. Deixe as perguntas rápidas em branco.

1. Clique em **Classificar urgência**. Neste exemplo a CamIA sugere **Verde**, com destino Agendamento eletivo e o alerta de medir a pressão antes do procedimento.
2. Suponha que a professora avalia o caso e prefere **Amarelo**. Ela clica em **Amarelo · Urgente**; o botão muda para **Registrar como Amarelo**.
3. Escreve o motivo no **Comentário** (sem nome do paciente).
4. Marca **Professor(a)/supervisor(a)**. Aparece o campo **Senha do professor/supervisor**: digita a senha da Administração e aperta **Enter**.
5. Clica em **Registrar como Amarelo**. A mensagem diz: "Caso C00002 registrado como Amarelo pelo professor. Entra no treino no próximo retreino, depois de 30 dias do atendimento".
6. A senha vale só para esse caso. No próximo, ela é pedida de novo.

**B) Depois, na Administração: o checkout** (para os casos encerrados no box)

1. Entre em **Administração** > **2 · Checkout da professora**.
2. Cada caso aparece com o estagiário, a cor da IA, a cor que o estagiário decidiu e o motivo.
3. Marque os certos e clique em **Aprovar**. Para mudar, use **Corrigir a cor de um caso**, escolha a cor e clique em **Gravar**. Se a ficha não servir, **Descartar**.

### Caso 5. Checkout e retreino

Para quem cuida do treino. Faça uma vez por semana ou quando aparecer o aviso **Retreinar** no topo da Administração.

1. **Checkout.** A professora vai em **2 · Checkout da professora**, aprova os casos certos (em lote) e corrige a cor dos outros.
2. **Conferir repetições.** Se houver "possível repetição", vá em **6 · Casos**, filtre por "Possível repetição", leia e clique em **Liberar** (não é repetido) ou **Descartar**.
3. **Esperar a carência.** Os casos ficam "em carência" até completar os dias do atendimento. A aba **3 · Treinar** mostra quem entra e quem fica de fora e por quê.
4. **Ver a prévia.** Em **3 · Treinar**, clique em **1. Ver prévia do treino**. Compare o acerto e a subtriagem do modelo atual com os da nova versão. **Subtriagem** (sugerir cor menos grave que a da professora) é o erro perigoso: ela não deve subir.
5. **Confirmar.** Se melhorou (ou ficou igual), escreva uma descrição (ex.: "casos de dezembro") e clique em **2. Confirmar**. A Fila e a Triagem passam a usar a versão nova na hora, e os arquivos usados vão para `versao_N/` na pasta de treino.
6. **Se piorou:** em **4 · Versões**, escolha a versão anterior e clique em **Usar esta versão**. Nada é apagado.
7. **Anamneses antigas** que não passaram pela fila: **1 · Importar antigas**, depois a professora dá a cor na aba 2.

### Caso 6. Preparar a demonstração do hackathon (20/12)

Na véspera:

- [ ] Atualizar o código (`git pull`) e conferir **Interface 4.3** no pé da barra lateral.
- [ ] Abrir o Ollama e, em Administração > **7 · Sistema**, conferir as bolinhas verdes (Ollama, modelo qwen3.5:27b, bge-m3, voz).
- [ ] Rodar `bash instalar_voz.sh` se a voz estiver vermelha, e testar o microfone uma vez.
- [ ] Rodar Administração > **5 · Avaliar** e anotar os números para os slides.
- [ ] Abrir Administração > **Painel** e conferir a **Curva de aprendizado**. Se só houver a versão 1, use a chave **Exemplo fictício** na apresentação e diga que é exemplo.

No dia:

- [ ] Abrir a CamIA pela Etapa 2 com 30 minutos de folga.
- [ ] Ligar a chave **Demonstração** e usar só os cinco casos fictícios. **Nunca mostrar casos reais nem a aba Casos.**
- [ ] Sequência sugerida (5 minutos): exemplo 1 da demonstração (Vermelho, quadro de Emergência e Avaliação médica), exemplo 2 (Laranja), exemplo 4 (Verde e Agendamento eletivo), confirmar uma cor e baixar a Ficha do caso, clicar em **Abrir atendimento** e mostrar o botão e-SUS APS, terminar no **Painel do gestor** com "Exemplo fictício".
- [ ] Falar em voz alta: "a CamIA sugere, quem decide é o clínico" e "as regras marcadas como proposta ainda vão ser validadas pela professora".

### Caso 7. Aluno treina a anamnese com o paciente simulado

**Situação.** Um aluno quer treinar antes do plantão. Ele escolhe o paciente "Sangramento depois de arrancar o dente" (68 anos, homem, fictício). O paciente chega dizendo: "Arranquei um dente ontem e ainda está saindo um pouco de sangue."

1. Na barra lateral, clique em **Paciente simulado**. Escolha "Sangramento depois de arrancar o dente" na lista e clique em **Começar com este**.
2. Primeira rodada, anamnese curta. Pergunte "O que trouxe o senhor aqui?", "Desde quando?" e "De 0 a 10, quanto dói?". O paciente responde "Uns 3".
3. Em **Sua classificação**, escolha **Verde** e clique em **Terminei: corrigir**.
4. A Correção mostra **subtriagem de 2 níveis**: o gabarito é Laranja. Em "Faltou perguntar" aparecem **Sangramento**, **Doenças** e **Remédios de uso contínuo (anticoagulante)**, cada um com o motivo.
5. Clique em **Treinar outro paciente**, volte a escolher o mesmo paciente e clique em **Começar com este**.
6. Segunda rodada, anamnese completa. Pergunte também "Está sangrando muito?", "Tem alguma doença?" e "Toma algum remédio todo dia?". O paciente conta que tem arritmia e que toma varfarina.
7. Escolha **Laranja** e clique em **Terminei: corrigir**. Agora a Correção diz que a cor bate com o gabarito e que não faltou nenhuma pergunta essencial.
8. Clique em **Baixar o resumo do treino** para levar a conversa e a correção.

**O que o aluno aprende:** a dor baixa engana. Sangramento em quem usa anticoagulante não deixa a cor ficar abaixo de Laranja, e isso só aparece quando se pergunta dos remédios de uso contínuo. Na Triagem real, a caixa "O que mudaria a cor?" lembra a mesma pergunta quando o relato fala de sangramento.

## Artigos, dados e problemas comuns

### Colocar artigos e protocolos

Os PDFs de referência (artigos, protocolos, apostilas) ficam na pasta `camia/documentos/`. Eles alimentam a "cola" com citação do fluxo completo de 12 passos (`streamlit run app_fluxo_completo.py`). **A cor da Triagem não usa esses artigos**: ela usa as regras de sinais de alerta e os casos com cor da professora.

1. Copie os PDFs para `camia/documentos/` pelo Finder (subpastas valem). PDF escaneado (só imagem) precisa de OCR antes.
2. Com a CamIA fechada e o Ollama aberto, no Terminal:

```
cd ~/Library/CloudStorage/OneDrive-Pessoal/TTT2027/camia
source .venv/bin/activate
CAMIA_LLM_MODEL=qwen3.5:27b python ingest.py
```

3. O `ingest.py` só reprocessa arquivos novos ou alterados. A pasta `documentos/` fica fora do GitHub, então PDFs sem licença de reprodução (como o Protocolo de Aparecida de Goiânia) ficam só no Mac.

### Onde ficam os dados

Nos 3 lugares da aba **9 · Pastas** (padrão: dentro de `camia/dados_triagem/`, que **não vai para o GitHub**).

| Arquivo ou pasta | O que tem |
| --- | --- |
| `base_casos.sqlite` (pasta do banco) | O banco da CamIA: fila, atendimentos, casos (texto desidentificado, idade, sexo, cor, quem deu a cor), versões do modelo, avaliações, ajustes e a senha cifrada |
| `backups/` (pasta do banco) | Cópias feitas antes de zerar |
| pasta de anamneses | PDFs esperando; `lidos/` e `com_problema/` |
| pasta de treino | Um arquivo por paciente encerrado (sem nome nem documentos) |
| `dados_triagem/casos.xlsx` | A planilha dos 50 casos da professora (versão 1) |

**Atenção ao OneDrive.** Se as pastas estão dentro do OneDrive, elas são copiadas para a nuvem.

- Os PDFs das anamneses têm **dados identificáveis** do paciente. Apague os de `lidos/` quando não precisar mais (o banco não depende deles).
- Use a CamIA em **um Mac só**. Abrir o mesmo `base_casos.sqlite` em dois computadores ao mesmo tempo pelo OneDrive pode estragar o banco.
- **Cópia de segurança:** com a CamIA fechada, copie `base_casos.sqlite` para outra pasta e ponha a data no nome (ex.: `base_casos_2026-12-19.sqlite`).

### Problemas comuns

| O que aparece | O que fazer |
| --- | --- |
| `Port 8501 is already in use` | Já há uma CamIA aberta. Ache a outra janela do Terminal e aperte Control+C. Se não achar, rode `lsof -ti :8501 \| xargs kill` e abra de novo |
| O pé da barra lateral não diz Interface 4.3, ou falta alguma página | Código antigo ou pasta errada. Feche, rode `git pull` na pasta camia (veja "Para atualizar o código"), abra de novo e aperte **Cmd+Shift+R** no navegador |
| A tela mudou mas parece "velha" ou quebrada | Aperte **Cmd+Shift+R** no navegador para limpar a página guardada |
| "IA local desligada" no topo | Abra o app Ollama. Se continuar, veja Administração > 7 · Sistema; se faltar o modelo, rode `ollama pull qwen3.5:27b` e `ollama pull bge-m3` |
| "Voz indisponível" | Com a CamIA fechada, na pasta camia, rode `bash instalar_voz.sh` e abra de novo |
| Erro de certificado ou SSL ao baixar o modelo de voz | Rode `pip install --upgrade certifi`. No Finder, abra Aplicativos > Python 3.x e dê dois cliques em **Install Certificates.command**. Depois rode `bash instalar_voz.sh` de novo |
| Aviso "Base de exemplo: usando casos fictícios" | A planilha dos 50 casos não está em `dados_triagem/`. Copie o `casos.xlsx` para lá e recarregue a página |
| `command not found: streamlit` ou falta `(.venv)` na linha | Faltou `source .venv/bin/activate`. Rode a Etapa 2 de novo, linha por linha |
| Erro vermelho logo depois de atualizar | Rode `pip install -r requirements.txt` com o `.venv` ativo e abra de novo |
| Esqueceu a senha da Administração | `python casos.py nova-senha`, com o `.venv` ativo |
| Botão "Registrar" cinza ao confirmar como professor | Falta a senha, ou ela está errada. Digite e aperte **Enter** |

### Glossário

- **Subtriagem**: a CamIA sugeriu cor *menos grave* que a da professora. É o erro perigoso; quanto menor, melhor.
- **Sobretriagem**: sugeriu cor *mais grave*. Custa fila, mas não põe o paciente em risco.
- **Acerto até 1 nível**: errou no máximo por uma cor vizinha.
- **Carência**: dias entre o atendimento e a entrada do caso no treino (padrão 30).
- **Versão**: cada retreino cria uma; dá para voltar a qualquer uma.
- **Conjunto de teste**: casos separados que nunca treinam, usados para medir cada versão.
- **Proposta a validar**: regra escrita pela equipe que ainda não foi aprovada pela professora responsável.

> A CamIA não substitui o julgamento clínico do aluno, do supervisor ou da professora.

## Sobre a mascote de ajuda

Eu sou a CamIA, a mascote do canto de baixo da tela, em todas as páginas. Clique em mim para abrir a conversa e clique de novo (ou fora) para fechar. Respondo a dúvidas de **como usar o app**, com base neste manual, e mostro a seção de onde tirei a resposta. Também respondo **números do sistema**, contando no banco na hora em que você pergunta: quantos atendimentos num período (hoje, esta semana, semana passada, em novembro, de 01/12 a 10/12...), qual box está sendo mais usado, a classificação dos casos por cor, tempo médio de atendimento e de espera, reclassificações, medicamentos e procedimentos mais registrados e a situação do treino. Embaixo da resposta aparece **De onde veio** e o que eu entendi da pergunta. Só dou números do conjunto, nunca sobre um paciente. Com a simulação ligada, conto os pacientes da simulação e aviso. Não dou opinião clínica: para saber a cor de um paciente, use a Triagem e confirme com o supervisor.

Com o Ollama aberto, a IA local escreve a resposta usando só as seções do manual. Sem o Ollama, mostro o trecho do manual que mais combina com a pergunta.
