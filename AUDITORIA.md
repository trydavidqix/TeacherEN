# Auditoria do TeacherEN 3.0

A revisão parte da [versão 2.0](https://github.com/trydavidqix/TeacherEN/tree/75f991e8a38ff515477bba1d3816191ce787cf34). As alterações estão no TeacherEN. O TeacherFR- permaneceu intacto. A comparação histórica entre os projetos, as licenças de voz e os testes da versão anterior estão no fim deste arquivo.

## Arquitetura e fluxo

| Componente | Base 2.0 | Mudança na 3.0 |
| --- | --- | --- |
| Curso | 20 cenários, seis níveis, 120 desafios | Mantidos. Pré-A1 tem uma tarefa de entrada por cenário fora da matriz. O JSON adiciona trilhas, estímulos de escuta com chave privada, critérios por faceta e dez estilos |
| Avaliação | Dois cenários com acertos independentes e ordenação pelo registro mais recente | `dominio.py` separa dificuldades e conserva o último nível consolidado por habilidade. Uma tarefa básica não substitui a avaliação avançada |
| Aula | Roteiro, cronômetro e retomada | `pedagogia.py` escolhe sondagens, pistas, redução ou aumento de dificuldade e planos futuros com critérios e alternativas |
| Persistência | SQLite v2, FSRS e reservas | SQLite v3 acrescenta `observacoes` e `relatorios`. O encerramento grava os níveis, o relatório e o planejamento na mesma transação e depois verifica o backup |
| Voz | VAD, Whisper, wav2vec2, IPA, síntese e métricas por sessão | 139 referências IPA e comparação por tarefa, dificuldade e condições de gravação. Os modelos pesados continuam sob demanda |
| Painel | Resumo, calendário, tempo e revisões | Radar, fontes das medidas, quatro áreas de estudo, próximas três aulas, histórico e janelas equivalentes em HTML local |

Antes da primeira migração, a aplicação verifica SQLite, chaves estrangeiras e cartões FSRS, copia a base e verifica a cópia. Preserva as tabelas antigas. Uma falha de backup impede a migração. As versões futuras são recusadas. Registros antigos continuam visíveis, inclusive cartões, avaliações, erros, turnos e planos. Um acerto antigo com nível e autonomia explícitos pode orientar uma sondagem provisória por até 90 dias. Sem a nova rubrica, não atribuímos retroativamente pistas, tarefas inéditas ou retenção. Uma aula migrada conserva o seu plano original. Os relatórios detalhados começam com os encerramentos da versão 3. A restauração só aceita um arquivo de destino novo.

## Referências pedagógicas e alcance

- O [Companion Volume do Conselho da Europa](https://www.coe.int/en/web/common-european-framework-reference-languages/cefr-companion-volume-and-its-language-versions) e os [descritores CEFR](https://www.coe.int/en/web/common-european-framework-reference-languages/cefr-descriptors) orientam as tarefas de recepção, produção, interação, reformulação e argumentação. As formulações curtas no JSON são adaptações pedagógicas. A escala vai de reconhecer elementos familiares em Pré-A1 até modular nuance e intenção implícita em C2. Não há descritor oficial para toda combinação de faceta e faixa. Assinale evidência insuficiente quando a tarefa não demonstrar a habilidade.
- O [controle fonológico](https://www.coe.int/en/web/common-european-framework-reference-languages/phonological-competence) abrange inteligibilidade, articulação e prosódia. A referência americana orienta a prática. Variantes inteligíveis são aceitas.
- A [pesquisa de Cambridge sobre avaliação adaptativa](https://www.cambridgeenglish.org/Images/466192-linguaskill-computer-adaptive-testing-of-listening-and-reading-skills.pdf) inspirou a seleção de dificuldade. O TeacherEN usa regras de ramificação. Não possui banco de itens calibrado por teoria de resposta ao item ou validação psicométrica para a fala. O [manual sobre vinculação de exames ao CEFR](https://www.coe.int/en/web/common-european-framework-reference-languages/relating-examinations-to-the-cefr) explica a necessidade de validação empírica.
- [Roediger e Karpicke, 2006](https://pubmed.ncbi.nlm.nih.gov/16507066/) e [Cepeda et al., 2006](https://pubmed.ncbi.nlm.nih.gov/16719566/) embasam recuperação ativa e distribuição da prática. Os prazos, pesos e cortes seguintes são escolhas locais verificáveis, sem endosso do Conselho da Europa.

## Como a avaliação funciona

A conversa principal aplica uma tarefa por vez e julga o resultado pelo critério observável. A ferramenta `avaliar` recebe a evidência, a rubrica, a modalidade e a dificuldade efetivamente demonstrada. O código verifica compatibilidade, idempotência e suficiência acústica, calcula a adaptação e grava a observação. O software não avalia automaticamente a semântica de uma resposta a partir da transcrição isolada.

O diagnóstico aceita 5, 15, 30, 45 e 60 minutos. Começa em A1, permite recuar a Pré-A1 e varia estímulo, restrição e papel conforme desempenho. Uma resposta independente pode elevar a **próxima tarefa** em uma faixa. Hesitação e autocorreção mantêm a dificuldade. Apoio ou erro sugerem simplificação. Dois bloqueios com pistas no mesmo item podem solicitar outra estratégia pela reserva de dificuldade. Um simulado preserva o feedback para o final. O tempo efetivo vem dos registros do cronômetro ou de segundos medidos. Sessões curtas podem deixar várias facetas sem avaliação.

As oito habilidades são escuta, expressão oral, pronúncia, gramática, vocabulário, fluência, leitura e escrita. Há doze facetas orais. Expressão inclui interação espontânea, improvisação, argumentação, reformulação e autonomia comunicativa. Vocabulário distingue uso ativo de reconhecimento passivo. Leitura e escrita exigem tarefa textual. Evidência obtida na fala não é reaproveitada como prova de leitura ou escrita.

### Fórmulas reproduzíveis

A unidade de classificação é a primeira tentativa por aula e identificador de tarefa, na mesma habilidade e dificuldade. A janela tem 90 dias. Todos os eventos continuam no histórico. Use o mesmo nome de tarefa em uma repetição. `evento` identifica a tentativa e `item` identifica a estrutura, palavra, som ou estratégia observada.

| Resultado | Crédito antes das pistas |
| --- | ---: |
| Independente | 1,00 |
| Hesitação sem ajuda | 0,85 |
| Autocorreção sem ajuda | 0,80 |
| Com ajuda | 0,50 |
| Após explicação | 0,30 |
| Parcial | 0,35 |
| Erro | 0 |
| Insuficiente ou possível erro de transcrição | Excluído do cálculo e do ciclo de erros |

- Para cada tarefa, `peso = 2^(-dias/30) × confiabilidade`. Evidência direta vale 1. Parcial vale 0,5. Incerta requer uma das duas categorias excluídas. `crédito = valor da tabela / (1 + 0,25 × pistas)`. Apoio implica ao menos uma pista.
- `pontos = 100 × soma(peso × crédito) / soma(peso)`. A pontuação representa desempenho nas tarefas daquela faixa. Uma resposta perfeita pode dar 100 pontos com baixa confiança. Nunca interprete isso como porcentagem de fluência.
- `confiança = min(1, soma(peso)/6) × min(1, aulas/3) × min(1, cenários/3)`. Mede a cobertura da evidência de 0 a 1. Não é probabilidade de acerto. O radar usa pontos da faixa indicada. Sem medida, o eixo fica vazio. Sem denominador, a taxa fica ausente.
- As taxas de acerto independente, assistência e autocorreção usam as respectivas contagens sobre todas as tentativas válidas, inclusive novas tentativas. Assistência soma ajuda e explicação. Hesitação é categoria separada. Cada janela de 7, 30 e 90 dias tem uma janela anterior da mesma duração. Para comparar, filtre a mesma faceta, faixa, modalidade e estratégia. Diferenças nos totais agregados podem refletir a composição das tarefas.

### Classificação, manutenção e regressão

1. **Provisório.** Pelo menos um acerto autônomo confiável e 50 pontos na faixa permitem uma hipótese. **Em desenvolvimento.** Pelo menos duas produções autônomas em duas aulas e 60 pontos. Um acerto autônomo admite hesitação ou autocorreção sem pistas, com confiabilidade de pelo menos 0,75.
2. **Consolidado.** Exige pelo menos seis observações válidas, cinco autônomas, cinco tarefas autônomas distintas, três sessões e três cenários com autonomia, 80 pontos e confiança mínima de 0,60. É necessário acerto autônomo nos últimos 30 dias, retenção e transferência. A expressão oral requer pelo menos duas facetas incluindo interação espontânea. Vocabulário exige as duas facetas. A maior faixa que satisfaz todos os requisitos pode ser consolidada. A persistência ocorre no encerramento.
3. **Retenção.** Uma recuperação é testada pelo menos sete dias após produção autônoma da mesma faceta, item e nível em outra aula. Um teste consome a referência anterior. Um novo acerto autônomo inicia outra janela. **Transferência.** O professor declara novidade e o banco exige histórico anterior do mesmo alvo e um cenário ainda não usado para ele. O conteúdo efetivamente inédito depende da aplicação pelo professor.
4. **Manutenção.** O consolidado anterior continua mesmo após revisão simples, aula ruim ou ausência. Sem evidência recente na faixa, sinaliza reavaliação. O retorno após 30 dias sugere reavaliação. A agenda inclui diagnóstico inicial, microavaliação, revisão semanal, avaliação mensal, trimestral, retenção e mudança de nível. O nível de trabalho informado no fechamento continua separado do consolidado.
5. **Regressão.** Permite descer uma faixa após três sessões de reavaliação em três cenários nos últimos 30 dias. Cada sessão exige pelo menos duas tarefas distintas com falhas sem pistas e evidência direta. Não pode haver acertos autônomos recentes na faixa anterior. Ela precisa ter perdido os requisitos e a imediatamente inferior precisa satisfazer todos os critérios de domínio.
6. **Exemplo fictício.** Seis tarefas independentes B1, duas em cada um dos dias 0, 5 e 10, em três cenários, com transferência e retomada bem-sucedida no dia 10, dão 100 pontos e confiança aproximada de 0,895 em gramática. Duas tarefas em duas aulas dão no máximo 0,148 de confiança. A revisão A1 no dia seguinte não apaga o B1. Depois de uma longa ausência, B1 fica registrado com pedido de nova avaliação. Nenhum desses números representa David.

### Dificuldades, prática e motivação

O agrupamento usa habilidade e item normalizado com aliases explícitos como “since vs for” e “since/for”. A primeira falha identifica o item. Repetição ou apoio indicam aprendizagem. A recuperação autônoma inicia a recuperação. Após três aulas com acertos autônomos e retenção, a estrutura fica consolidada. Transferência e três cenários permitem marcar domínio. Falhar depois disso registra reincidência. Primeira e última observação, datas dos erros, frequência, gravidade, recuperações, retenção, contextos e referências aos eventos são calculados a partir da série original.

A prioridade é `gravidade do último erro × soma(2^(-dias do erro/30)) × fator de reincidência / (1 + recuperações autônomas desde a última falha)`. O fator vale 2 em reincidência e 1 nos demais estados. Consolidado e dominado têm prioridade zero. A cor da competência indica domínio recente (verde), aprendizagem (amarelo), prioridade de recuperação (vermelho) ou ausência de evidência classificável (cinza).

Vincule o cartão com `avaliar(cartao=...)`. O agendamento segue o FSRS. A retenção observada no painel é a proporção de notas 2 a 4 nas revisões posteriores à primeira de cada cartão. O cálculo por estratégia atribui o teste tardio ao método da produção anterior. O plano pode preferir a maior taxa observada após pelo menos três testes por método. A associação é descritiva. O tema considera a preferência explícita, a soma de avaliações voluntárias de interesse de −1 a +1 e a alternância com situações gerais. O professor pode adaptar os planos sem apagar os anteriores.

### Medição acústica

Preservamos os requisitos de 10 s de amostra, 8 s de voz e 12 palavras. `ppm = 60 × palavras / segundos totais` e `articulação = 60 × palavras / segundos de voz`. Contam-se pausas de pelo menos 0,8 s e hesitações transcritas por minuto. O ritmo usa a mediana dos intervalos positivos entre inícios de palavras e o desvio absoluto mediano quando há pelo menos cinco intervalos. A entonação usa a mediana de F0 e a variação final em semitons. Sinal fraco ou saturado impede medida de fluência. A qualidade usa desvio padrão abaixo de 0,002 ou mais de 3% de amostras com amplitude absoluta de pelo menos 0,99.

A comparação longitudinal exige o mesmo tipo, hash da frase quando guiada, nível, qualidade e identificador local da entrada. O identificador deriva de nome e taxa de amostragem. Dois dispositivos de mesmo nome e taxa podem ser indistinguíveis. Não há medição de ruído calibrada. O painel mostra contagens das hipóteses por som. A inteligibilidade depende de observação humana vinculada à captura. CTC, Whisper e IPA não dão nota de pronúncia. Os 139 exemplos amplos de en-US passaram na verificação de símbolos do modelo. Ainda falta revisão independente por foneticista e validação com falantes brasileiros.

## Auditoria das ferramentas MCP

| Responsabilidade da conversa principal | Ferramentas mantidas |
| --- | --- |
| Abrir, acompanhar e concluir | `progresso`, `iniciar`, `marcar_etapa`, `cronometro`, `encerrar` |
| Delegar sem concorrência | `planejar`, `parecer` |
| Memória e revisão | `desempenho`, `vocabulario`, `revisar`, `registrar_erro`, `retorno`, `preferencias`, `backup` |
| Voz e análise | `autorizar_voz`, `interromper`, `ouvir`, `falar`, `conversar`, `guardar_analise`, `sons` |

As quatro ferramentas novas são `diagnostico_linguistico` para a próxima tarefa, `avaliar` para a observação individual, `evolucao` para consultar níveis, dificuldades, pontos fortes e trajetória e `relatorio` para recuperar o balanço e os planos. O servidor usa stdio. A conversa controla áudio e persistência. O especialista `teacher_en` usa `gpt-6.3-astra` com esforço `high`, limitado ao parecer pedagógico. A reserva impede delegações concorrentes e permite uma intervenção adicional em bloqueio. Caso o especialista não esteja disponível, a conversa informa a limitação e registra o plano local.

## Verificação da versão 3

A [execução da implementação](https://github.com/trydavidqix/TeacherEN/actions/runs/49804801120) passou no [Windows](https://github.com/trydavidqix/TeacherEN/actions/runs/49804801120/job/153445971433) e no [Linux](https://github.com/trydavidqix/TeacherEN/actions/runs/49804801120/job/153445971819). Foram 78 testes de base e cinco de áudio por plataforma, além da verificação em processos separados. A instalação e a atualização do Windows repetem a mesma suíte. As seis vozes Edge geraram áudio decodificável nos dois sistemas. O SAPI em inglês gerou um WAV e o Whisper reconheceu a palavra esperada com alinhamento de oito palavras. O executor não tinha SAPI em português. Piper e Edge cobriram pt-BR.

A revisão seguinte adiciona três casos de regressão. Há 81 testes descobertos por `unittest` e cinco integrações locais de áudio. O teste de continuidade usa processos novos e uma base descartável. O fluxo [TeacherEN no Actions](https://github.com/trydavidqix/TeacherEN/actions/workflows/testes.yml) repete as verificações para cada push. Os comandos reproduzíveis estão no [README](README.md). Execute as suítes em sequência, pois a exclusão mútua do áudio também se aplica aos testes.

- `tests/test_inteligencia.py` simula 30, 60 e 90 dias com relógio controlado. Exercita perfis mistos, incerteza, apoio, retenção, mudança de estratégia, recaída, regressão, pausa longa, retomada, painel, modalidades, áudio e migração de uma base 2.0 criada com o esquema anterior. O teste antigo dos dois contextos agora exige que o nível permaneça provisório.
- `tests/test_mcp.py` abre o servidor real em stdio, confirma as 25 ferramentas, registra a mesma tentativa duas vezes e recupera uma observação. Em um ensaio adicional isolado, a reserva autorizou uma chamada nativa ao especialista. O parecer foi registrado via cliente MCP e recuperado depois de reiniciar o cliente. A repetição da reserva retornou `delegar=false`. A integração no aplicativo do Nitro depende da conta, da confiança no projeto e da disponibilidade do modelo.
- No Linux de desenvolvimento, a síntese Piper e o reconhecimento local funcionaram sem rede. Uma amostra sintética de 43 palavras teve 17,312 s de duração, 14,944 s de voz e duas pausas. O cálculo produziu 149 palavras por minuto e 173 em fala ativa. Os números variam com a síntese. A rede desse ambiente permitiu listar as vozes Edge, mas recusou a conexão de síntese. O teste de reprodução usou saída simulada. O painel foi conferido no Chromium a 380 e 1100 px com dados fictícios.
- A revisão final exige confirmação de inteligibilidade para registrar pronúncia individual válida. A consistência acústica apresenta a frequência da hipótese mais repetida por posição em pelo menos três capturas equivalentes da mesma frase. Essa repetibilidade do reconhecedor não prova correção. A categoria incerta permite repetir a sondagem sem contabilizar erro. Reenviar o mesmo parecer ou fechamento não duplica o relatório ou o backup.
- Nenhuma gravação ou base pessoal foi usada. Restam o microfone, os alto-falantes e o ambiente de live do Nitro, os julgamentos de inteligibilidade e a calibração com amostras humanas. Aprovação de testes não demonstra uma nota pedagógica de 95/100.

---

# Histórico da auditoria da versão 2.0

A base auditada foi [TeacherEN 0ae5c61](https://github.com/trydavidqix/TeacherEN/tree/0ae5c619fa6f8ddd106ed79af13600da82179d6e). A referência somente para leitura foi [TeacherFR- 695a6ea](https://github.com/trydavidqix/TeacherFR-/tree/695a6ea1cd93436c834ac157dedf4515caaeb4cf). A auditoria usa dados fictícios, frases sintéticas e verificações de código. Não houve acesso ao banco pessoal do Nitro.

## Resultado e critério

A estimativa inicial de 88/100 veio sem pesos, rubrica ou conjunto de gravações de referência. Os testes abaixo permitem verificar comportamentos individuais. Não há base para converter aprovação automatizada em nota pedagógica de 95/100 ou precisão clínica. Uma comparação reproduzível exigiria aplicar a mesma rubrica às duas revisões e conferir resultados com brasileiros em condições reais.

| Área | TeacherEN de partida | Referência francesa | TeacherEN atualizado |
| --- | --- | --- | --- |
| Orquestração | Especialista manual | Reserva por abertura e dificuldade | Política automática, reserva transacional, bloqueio entre motivos, token de conclusão, origem e expiração |
| Curso | Dez cenários e variações breves | Nove cenários, variações por nível, duração e modo | Vinte cenários, 120 tarefas diferentes, 40 ditados, diálogos e treinos por contexto |
| Persistência | SQLite, FSRS, etapa e ponto | Sessão, estado, eventos, semana e oito habilidades | Migração, dados anteriores, oito competências, planos, tempo medido, preferências e revisão do erro |
| Voz | Oito segundos fixos, Edge e SAPI | Exclusão mútua, cancelamento e Piper | VAD Silero, termos de sessão, confirmação por turno, corte de eco, Piper EN/PT e cancelamento externo |
| Acústica | Palavras alinhadas por CTC, tom e pausas | Modelo fonético específico de francês | Dois modelos independentes, um de palavras e outro fonético, IPA americano amplo, F0 e ritmo |
| Operação | Teste no Windows | Diagnóstico, extras e CI em duas plataformas | Painel HTTP local protegido por rota aleatória, diagnóstico, teste de atualização isolada e voz sintética bilíngue |

## Evidências e limites

- **Agente.** O TOML fixa gpt-6.3-astra e esforço high. A conversa principal segue [AGENTS.md](AGENTS.md). O servidor não cria processos de agentes. A ferramenta planejar reserva, o Codex delega nativamente e parecer registra a origem. A abertura agrega nivelamento, criação de exercícios, dificuldades, personalização e revisão. Há no máximo uma reformulação reservada por aula. Após cinco minutos, uma reserva inconclusa passa para plano local na próxima consulta. A base impede duas reservas ativas, mas não consegue encerrar por conta própria um agente externo travado. Uma chamada real ao especialista nessa configuração produziu material dos níveis. O cliente MCP real confirmou o protocolo em base temporária. A CLI isolada deste ambiente não renovou a autenticação e seu catálogo não listou o modelo. A delegação ponta a ponta no aplicativo do Nitro continua pendente.
- **Progressão.** A tarefa observada recebe nível por habilidade e indicação de autonomia. Duas situações distintas com êxito independente permitem sugerir sondagem. Não há promoção pelo número de aulas. O nível de trabalho é informado pelo professor. Ausência de áudio ou de evidência não deve virar zero. A adaptação usa dificuldades observadas, cartões vencidos, correções ainda sem transferência independente e desafios graduados. Os planos são sugestões de estudo, sem agendamento externo.
- **Integridade.** O [esquema anterior](tests/anterior.sql) foi extraído da revisão inicial. Os testes recriam aula encerrada e em curso, cartão FSRS, revisão e erro. Verificam a cópia anterior à migração, o retorno à etapa, integridade, chaves estrangeiras, leitura de cartões, recusa de banco estranho e bloqueio de sobrescrita. Erros, retornos, revisões, etapas e amostras têm chaves de evento. Repetir um evento exige reutilizar a mesma chave. Não há garantia de recuperar um turno que o cliente ainda não confirmou.
- **Fluência.** O defeito original combinava captura padrão de 8 s e medição mínima de 10 s. Agora há janelas de 10 a 60 s conforme a tarefa. Ritmo exige ao menos 10 s entre início e fim de fala, 8 s em segmentos de voz, 12 palavras e cobertura temporal suficiente da transcrição. A duração entre falas do professor não entra na soma. Cada amostra válida tem pelo menos duas palavras. O histórico agrupa apenas o mesmo tipo de tarefa espontânea na mesma aula. A comparação busca a aula anterior do mesmo tipo. Palavras por minuto usam toda a janela de fala. A articulação usa só os trechos de voz detectada, em palavras por minuto efetivo. Pausas de 0,8 s ou mais e preenchimentos transcritos são indícios. O Whisper pode omitir hesitações, sobretudo em trechos repetidos.
- **Pronúncia.** [fonetica.json](fonetica.json) contém 70 referências e 12 pares, com cobertura dos 40 exercícios, incluindo uma frase usada em dois cenários. O modelo multilíngue quantizado produz uma hipótese IPA livre. A trajetória CTC condicionada à referência aponta quadros de emissão e hipóteses por vogal ou consoante. Duração de emissão não equivale à duração articulatória real. A hipótese pode divergir por sotaque, redução, ruído ou erro do modelo. As referências são exemplos amplos de en-US. Um resultado ausente ou ambíguo exige repetição. Whisper, confiança de palavra e alinhamento forçado não produzem nota de pronúncia.
- **Áudio.** A captura usa blocos de aproximadamente 96 ms, pré-rolagem, detecção neural e fim adaptativo. Há uma tentativa de recuperação após falha do PortAudio. Reprodução e gravação são mutuamente exclusivas, com intervalo de segurança, rejeição de entradas de retorno conhecidas e confirmação quando uma resposta livre repete exatamente a última fala longa. Essa defesa não é cancelamento acústico de eco em full duplex. Use fones. Um pedido falado depende da transcrição. Parar-voz.cmd sinaliza uma interrupção sem precisar aguardar a transcrição. A síntese ou inferência em curso pode terminar internamente. A sessão de voz expira após 15 minutos sem nova verificação e não é salva no banco.
- **Recursos.** Execução em CPU com Whisper int8, limite de quatro threads para Whisper e PyTorch, três para o modelo IPA e duas por sessão de Piper. Não há alteração global nos dispositivos ou nos programas de live. O uso conjunto com OBS e TikTok LIVE Studio não foi medido. O painel usa apenas loopback e dados locais sem CDN. O histórico depende de cópias externas para sobreviver à perda do disco.

## Validação reproduzível

A base inicial passou em 21 testes. A versão ampliada tem 48 testes na descoberta e 5 testes separados de integração com modelos. Os testes de Edge e o fluxo SAPI são verificações adicionais. Execute os comandos do [README](README.md) ou consulte o [histórico das execuções](https://github.com/trydavidqix/TeacherEN/actions/workflows/testes.yml).

| Verificação | Evidência |
| --- | --- |
| Perfil, IDs, TOML e duração | [test_teacher_en_agent.py](tests/test_teacher_en_agent.py) e [test_aula.py](tests/test_aula.py) |
| Concorrência, restauração, calendário, autorização, cache e prevenção de eco | [test_evolucao.py](tests/test_evolucao.py) |
| Negociação MCP real por stdio com banco temporário | [test_mcp.py](tests/test_mcp.py) |
| Sinal sintético, tom e alinhamento | [test_pronuncia.py](tests/test_pronuncia.py) e [test_voz.py](tests/test_voz.py) |
| Piper, VAD, Whisper EN/PT/auto, IPA, wav2vec2 e saída simulada | [audio_real.py](tests/audio_real.py) com conexão de socket bloqueada |
| Vozes online e SAPI | [edge_online.py](tests/edge_online.py) e [verificar_modelos.py](verificar_modelos.py) |
| Instalar e atualizar no Windows | [testes.yml](.github/workflows/testes.yml) usa remoto Git de teste e confere a aula após atualização |

Na [primeira validação multiplataforma](https://github.com/trydavidqix/TeacherEN/actions/runs/49797819191), Windows e Linux passaram com 40 testes básicos e cinco integrações antes da rodada final de melhorias. Os seis nomes Edge produziram áudio decodificável. A rede local de desenvolvimento só permitiu listar as vozes. A execução local ampliada passou nos 48 testes e nas cinco integrações. Em um teste offline com três frases sintéticas houve 43 palavras, 17,024 s de amostra, 14,656 s de voz e duas pausas. O resultado de 152 palavras/min e 176 em fala ativa pertence à amostra de teste. A análise pode variar com a síntese. O painel foi aberto em Chromium com dados temporários nas larguras 380 e 1100 px.

## Fontes e licenças consultadas

- [CEFR e competência fonológica](https://www.coe.int/en/web/common-european-framework-reference-languages/phonological-competence) e [Companion Volume](https://www.coe.int/en/web/common-european-framework-reference-languages/cefr-companion-volume-and-its-language-versions) para interação, inteligibilidade e prosódia. [FSRS](https://github.com/open-spaced-repetition/py-fsrs) organiza a prática de recuperação espaçada.
- [FluentDev-BR](https://github.com/felipe-NR/FluentDev-BR/tree/690402b3202a0c825d9db5e80c69e53547a11e01) e [MCP Server Pronunciation](https://github.com/JuhongPark/mcp-server-pronunciation/tree/6a1a243b4dd0a8f45eec25c891ba691807006f5b) têm avisos MIT preservados em fontes. [English Speaking Coach](https://github.com/yomage-ai/english-speaking-coach) e [OutLoud](https://github.com/diogooliveiracodes/outloud) continuam referências de experiência, sem reempacotamento.
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) e [Silero VAD](https://github.com/snakers4/silero-vad), MIT, com [sounddevice](https://python-sounddevice.readthedocs.io/) em PortAudio. [Edge-TTS](https://github.com/rany2/edge-tts) depende da disponibilidade externa. [Galeria Microsoft](https://speech.microsoft.com/portal/voicegallery).
- [Piper](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/API_PYTHON.md), GPL-3.0-or-later, é instalado como extra. [Licenças das vozes](https://github.com/OHF-Voice/piper1-gpl/blob/main/docs/LICENSING.md). Os cartões de [LJSpeech](https://huggingface.co/rhasspy/piper-voices/blob/58a8b9408e89ae616f72cdef2df05ebce43aa58d/en/en_US/ljspeech/medium/MODEL_CARD) e [Faber](https://huggingface.co/rhasspy/piper-voices/blob/58a8b9408e89ae616f72cdef2df05ebce43aa58d/pt/pt_BR/faber/medium/MODEL_CARD) indicam respectivamente domínio público e CC0 para os conjuntos de dados. Isso não é uma autorização geral para redistribuição comercial de vozes.
- [Modelo fonético original](https://huggingface.co/facebook/wav2vec2-lv-60-espeak-cv-ft) e [exportação comunitária ONNX int8](https://huggingface.co/KXRM/wav2vec2-lv-60-espeak-cv-ft-onnx/tree/e778443e0e8b6326c3f3971fabf9105a563b0610) com licença declarada Apache-2.0. [ONNX Runtime](https://github.com/microsoft/onnxruntime) em CPU. [Torchaudio](https://docs.pytorch.org/audio/stable/pipelines.html) fornece o alinhador de palavras já usado no projeto. [Praat-Parselmouth](https://github.com/YannickJadoul/Parselmouth) fornece estimativas de F0. Os pesos não são publicados no Git.
