# Manual de uso da CamIA (base da ajuda da mascote)

<!--
Este arquivo é a ÚNICA fonte que a mascote de ajuda (canto inferior da tela)
usa para responder. Cada seção começa com "## ". Para mudar uma resposta,
mude o texto aqui; a mascote relê o arquivo sozinha.
Versão de origem: "Manual de uso da CamIA" (Claude Doc), Interface 3.5.
-->

## Antes de começar

A CamIA sugere a cor de urgência de um paciente de odontologia a partir do relato, e **quem decide é sempre o clínico**. Ela é apoio ao estagiário e não substitui o supervisor.

Três regras que valem para todo mundo:

1. **A CamIA não substitui o supervisor.** Com sinal de emergência (falta de ar, inchaço descendo para o pescoço, sangramento que não para), chame o supervisor na hora, sem esperar a tela.
2. **Nunca use dados reais em demonstração, prints ou no GitHub.** Para apresentar, use o modo Demonstração. O repositório no GitHub é público.
3. **O que está marcado como PROPOSTA ainda não foi validado pela professora responsável.** Isso inclui as regras de sinais de alerta, os próximos passos por cor, os três destinos, a lista de hipóteses diagnósticas e as regras das perguntas rápidas de dor.

## Abrir a CamIA no Mac

A CamIA roda inteira no Mac da equipe: nada do relato sai do computador.

1. Abra o **Ollama** (Finder > Aplicativos > Ollama). Sem ele, a CamIA funciona só com os casos de referência e mostra "IA local desligada" no topo.
2. Abra o **Terminal** (Cmd+Espaço, digite Terminal, Enter) e rode, uma linha de cada vez:
   `cd ~/Library/CloudStorage/OneDrive-Pessoal/TTT2027/camia`
   `source .venv/bin/activate`
   `streamlit run app.py`
3. O navegador abre sozinho em `http://localhost:8501`. Se não abrir, digite esse endereço no Chrome ou no Safari.
4. Confira no pé da barra lateral, à esquerda, o número da Interface.

Para fechar, volte ao Terminal e aperte **Control+C**. Não feche o Terminal enquanto estiver usando a CamIA.

## As páginas do app

Na barra lateral, à esquerda, há quatro páginas:

- **Triagem**: relato do paciente (voz, digitação ou PDF), sugestão de cor, decisão do clínico, próximos passos e ficha do caso.
- **Atendimento**: o que foi feito depois da triagem (clínica, procedimentos, complicação, conduta e retorno), com exportação para e-SUS APS e RNDS.
- **Painel do gestor**: quantos pacientes por cor e por destino, e se a espera ficou dentro do tempo máximo de cada cor.
- **Administração** (com senha): importar PDFs, cor do professor, treinar, versões, avaliar, casos, sistema e ajustes.

## Como começar uma triagem

1. Abra a página **Triagem** na barra lateral.
2. No cartão **01 Relato do paciente**, coloque o relato de um destes jeitos: grave a fala do paciente no microfone e clique em **Transcrever para a caixa de texto**; ou digite na caixa; ou clique em **PDF da ficha** para carregar a Impressão de Anamnese.
3. Escreva a queixa, há quanto tempo, sinais, remédios, doenças e hábitos. Se souber, preencha a **Idade**.
4. Se quiser, responda as **Perguntas rápidas** (dor de 0 a 10, quando começou, tipo da dor, anticoagulante, imunidade baixa).
5. Clique em **Classificar urgência**. A sugestão aparece no cartão **02 Classificação de urgência**, à direita.
6. Confira a sugestão e confirme ou troque a cor no cartão **03 Decisão do clínico**.

Se você mudar o relato depois, clique em **Classificar urgência** de novo.

## Usar a voz

No cartão **01 Relato do paciente**, clique no microfone, deixe o paciente falar e clique para parar. Depois clique em **Transcrever para a caixa de texto**. A transcrição é feita no próprio Mac (Whisper), sem internet.

Sempre leia o texto transcrito e corrija o que estiver errado antes de classificar. A transcrição bruta fica guardada em **Transcrição bruta (auditoria)**, embaixo da caixa.

Se aparecer **Voz indisponível**, falta instalar o Whisper ou o ffmpeg no Mac: rode o `instalar_voz.sh` na pasta da CamIA, ou digite o relato.

## Carregar o PDF da ficha

Clique em **PDF da ficha** e escolha a Impressão de Anamnese (PDF do sistema). O PDF é lido só na memória e não é salvo. Nome, documentos, datas e prontuário são descartados do texto.

Depois de carregado aparecem três botões: **Polir (LLM)** melhora só a redação (números novos são recusados), **Texto da ficha** volta ao texto original e **Descartar ficha** tira o PDF.

## Perguntas rápidas de dor

São opcionais e ficam embaixo da caixa do relato: dor agora de 0 a 10, há quanto tempo começou, tipo da dor, se usa anticoagulante e se tem imunidade baixa. Deixe em branco o que você não perguntou.

As respostas viram uma frase somada ao relato. Dor de 8 a 10 não deixa a cor ficar abaixo de Laranja, e dor de 5 a 7 não deixa abaixo de Amarelo. Essas regras são PROPOSTA, a validar pela professora responsável.

## O que significa cada cor

A CamIA usa cinco cores de urgência, da mais grave para a menos grave, com o tempo máximo de espera de cada uma:

- **Vermelho**: emergência, atendimento imediato.
- **Laranja**: muito urgente, até 10 minutos.
- **Amarelo**: urgente, até 60 minutos.
- **Verde**: pouco urgente, até 120 minutos.
- **Azul**: não urgente, até 240 minutos.

Essas cores são usadas só para a classificação de urgência, em nenhum outro lugar do app. Na dúvida entre duas cores, ou com sinal de alerta no relato, a CamIA sobe para a cor mais grave.

## Entender a sugestão

Depois de classificar, a tela mostra:

- **Classificação de urgência**: a cor sugerida, a confiança e o **Por quê**. Se aparecer "Subiu de ... para ...", um sinal de alerta ou a dúvida levou a uma cor mais grave.
- **Dados do caso**: palavras-chave do paciente (idade, doenças, dor intensa).
- **Destino**: urgência odontológica, avaliação médica ou agendamento eletivo (PROPOSTA).
- **O que pesou no relato**: trechos grifados. Passe o mouse sobre o grifo para ver o motivo.
- **Casos parecidos**: casos da base de referência e a cor que cada um recebeu.
- **Hipóteses diagnósticas**: possíveis condições, com o que no relato apoia cada uma. Com a IA local ligada, o botão **Revisar com a IA local** revisa a lista.

Se aparecer o aviso **Emergência**, chame o supervisor agora.

## Confirmar ou trocar a cor

No cartão **03 Decisão do clínico**:

1. Para aceitar, deixe a cor marcada como "(sugestão)". Para trocar, clique em outra cor.
2. Se quiser, escreva um **Comentário** (sem o nome do paciente), por exemplo o motivo da troca.
3. Em **Quem está confirmando esta cor?**, escolha **Estagiário(a)** ou **Professor(a)/supervisor(a)**. O professor digita a senha (a mesma da Administração).
4. Clique em **Confirmar sugestão** (ou **Registrar como ...**, se trocou a cor).

Depois de confirmar aparecem os **Próximos passos** para a cor, a **Ficha do caso** e o botão **Abrir atendimento**.

## Como o professor corrige a cor

Só a cor dada pelo professor ou supervisor é usada para treinar a CamIA. Há dois jeitos:

1. **Na hora, na Triagem**: em **Quem está confirmando esta cor?**, escolha **Professor(a)/supervisor(a)**, digite a senha, escolha a cor certa e clique em **Registrar como ...**.
2. **Depois, na Administração**: entre com a senha, abra a aba **2 · Cor do professor** e dê a cor de cada caso que o estagiário registrou. A sugestão da CamIA não aparece ali, de propósito, para não influenciar.

O caso só entra no treino depois da carência (dias entre o atendimento e o treino, definidos em **8 · Ajustes**).

## Próximos passos e destino

O cartão **04 Próximos passos** mostra o que fazer para a cor escolhida, e a caixa de destino diz se o caso vai para urgência odontológica, avaliação médica ou agendamento eletivo. Tudo isso é PROPOSTA, a validar pela professora responsável.

## Baixar a ficha do caso

Depois de confirmar a cor, o cartão **05 Ficha do caso** permite baixar a ficha para o aluno levar: **Baixar ficha (PDF)** ou **Baixar texto**. Você pode pôr o seu nome (de quem confirmou, nunca o do paciente).

A ficha traz palavras-chave, cor, tempo máximo, quem confirmou, o porquê, o relato desidentificado e os próximos passos. Nomes, datas, telefones e endereços do relato são mascarados. Confira antes de imprimir.

## Modo demonstração

Para apresentar sem microfone e sem dados reais, ligue a chave **Demonstração** no cartão **01 Relato do paciente**. Aparecem casos fictícios prontos, um de cada cor. Clique em um para carregar e classificar.

No modo demonstração nada é gravado na base de casos, e a senha do professor não é pedida.

## Atendimento depois da triagem

1. Na Triagem, depois de confirmar a cor, clique em **Abrir atendimento**.
2. Na página **Atendimento**, preencha os cartões: **02 Dados do atendimento** (tipo, local, horário), **03 Informações clínicas**, **04 Complicação**, **05 Conduta e retorno**.
3. Em **06 Salvar**, grave o atendimento. Fica gravado neste computador. Para corrigir depois, use **Reabrir para corrigir**.
4. Em **07 Exportar**, baixe o **Resumo** e os exemplos para **e-SUS APS** e **RNDS**.

Para continuar um atendimento aberto, escolha-o no cartão **01 Atendimentos**.

## Exportar para e-SUS APS e RNDS

Na página **Atendimento**, cartão **07 Exportar**, há três botões: **Resumo** (texto), **e-SUS APS** (arquivo no formato LEDI) e **RNDS** (arquivo no formato FHIR). São arquivos de exemplo, para mostrar como a integração funcionaria. Eles não são enviados a nenhum sistema.

## Painel do gestor

A página **Painel do gestor** mostra quantos pacientes por cor e por destino, a espera real contra o tempo máximo de cada cor e os atendimentos por dia.

- Em **Dados**, escolha **Atendimentos registrados** ou **Exemplo fictício** (para apresentar).
- Em **Período**, escolha últimos 7 dias, últimos 30 dias ou tudo.
- **Graves fora do tempo** conta Vermelho e Laranja que esperaram mais que o tempo máximo. O ideal é zero.

Os atendimentos aparecem aqui quando o clínico clica em **Abrir atendimento** na Triagem e salva.

## Administração

A página **Administração** pede senha. No primeiro acesso você cria a senha; passe-a só para quem cuida do treino (professor ou supervisor). Para sair, clique em **Sair da Administração** na barra lateral.

As abas são:

- **Painel**: como a CamIA está se saindo a cada versão (acerto, subtriagem, sobretriagem).
- **1 · Importar PDFs**: copie os PDFs de anamnese para a pasta mostrada e clique em **Importar PDFs da pasta**. PDFs repetidos não entram de novo.
- **2 · Cor do professor**: o professor dá a cor dos casos que estão aguardando.
- **3 · Treinar**: clique em **1. Ver prévia do treino** e depois em **2. Confirmar** para criar uma versão nova.
- **4 · Versões**: lista das versões do modelo. Para voltar a uma versão anterior, escolha-a e clique em **Usar esta versão** (voltar não apaga nada).
- **5 · Avaliar**: testa o modelo ativo deixando um caso de fora de cada vez, e mostra o relatório de viés por faixa etária, sexo e comorbidade.
- **6 · Casos**: todos os casos e o estado de cada um.
- **7 · Sistema**: confere se o Ollama, os modelos e a voz estão funcionando.
- **8 · Ajustes**: carência em dias, nome da professora responsável e troca de senha.

## Treinar uma versão nova

1. Entre na **Administração**.
2. Confira se há casos com cor do professor e carência cumprida (número **Prontos p/ treino** no alto).
3. Abra a aba **3 · Treinar** e clique em **1. Ver prévia do treino**.
4. Confira a prévia e clique em **2. Confirmar: criar versão**. A versão nova passa a ser a ativa.
5. Rode uma avaliação na aba **5 · Avaliar** para comparar com a versão anterior no **Painel**.

Subtriagem é quando a CamIA sugere uma cor menos grave que a do professor: é o erro perigoso, quanto menor melhor.

## Onde ficam os dados

Tudo fica no Mac da equipe, dentro da pasta da CamIA. O relato não sai do computador: a IA (Ollama) e a voz (Whisper) rodam localmente.

- Os casos e as cores ficam numa base local (SQLite) da Administração.
- Os atendimentos salvos ficam neste computador.
- O PDF da ficha é lido só na memória e não é salvo.
- No modo demonstração nada é gravado.

Nunca coloque dados reais de pacientes no GitHub, em prints ou em apresentações.

## Problemas comuns

- **"IA local desligada" no topo**: abra o Ollama e recarregue a página. A cor continua sendo sugerida, só que sem a revisão da IA.
- **"Voz indisponível"**: rode o `instalar_voz.sh` ou digite o relato.
- **A tela parece antiga ou o número da Interface está diferente**: feche a CamIA (Control+C no Terminal), rode `git pull` na pasta da CamIA, abra de novo e aperte **Cmd+Shift+R** no navegador.
- **"Senha incorreta"**: a senha do professor na Triagem é a mesma da Administração.
- **O relato mudou desde a última análise**: clique em **Classificar urgência** de novo.

## Glossário

- **Subtriagem**: a CamIA sugeriu uma cor menos grave que a do professor. É o erro perigoso: quanto menor, melhor.
- **Sobretriagem**: a CamIA sugeriu uma cor mais grave que a do professor. Custa fila, mas não põe o paciente em risco.
- **Acerto**: a CamIA sugeriu a mesma cor que o professor.
- **Carência**: dias entre o atendimento e a entrada do caso no treino. Ajusta-se em **Administração > 8 · Ajustes**.
- **Versão do modelo**: cada treino cria uma versão nova. A ativa é a usada na Triagem.
- **Casos de referência**: casos já classificados pelo professor, usados para achar casos parecidos.
- **PROPOSTA**: regra ainda não validada pela professora responsável.
- **IA local**: o modelo de linguagem que roda no próprio Mac pelo Ollama. Nada sai do computador.

## Sobre a mascote de ajuda

Eu sou a CamIA, a mascote do canto de baixo da tela. Respondo só a dúvidas de **como usar o app**, com base neste manual, e mostro a seção de onde tirei a resposta. Não dou opinião clínica: para saber a cor de um paciente, use a Triagem e confirme com o supervisor.
