# TeacherEN 3.0 🇺🇸

Inglês americano para David, brasileiro em Portugal. Pratique por voz ou texto no Codex. O professor conduz uma troca por vez e explica em PT-BR. A memória local de inglês fica separada do TeacherFR-.

[Auditoria, referências e limites](AUDITORIA.md) · [Testes no GitHub](https://github.com/trydavidqix/TeacherEN/actions/workflows/testes.yml) · [Guia do professor](AGENTS.md)

## Atualizar da 2.0 para a 3.0 no Nitro

Feche as aulas e o painel. Abra o PowerShell no clone que contém sua pasta `data`. A versão 2.0 já inclui o atualizador que faz backup antes de buscar mudanças.

```powershell
.\Atualizar.cmd --acustica --voz-local
.\Diagnostico.cmd
.\Testar-voz.cmd
```

O diagnóstico acima verifica a instalação. Para conferir também as vozes disponíveis no Edge, use `.\Diagnostico.cmd --online`. O teste de voz pede permissão. Para a primeira aula, reabra o projeto no Codex e diga

> Faz meu diagnóstico completo em 30 minutos por voz local. Uma pergunta por vez, sem legenda na escuta. Quero começar com uma apresentação de aplicativo.

Em uma aula interrompida, diga “Vamos continuar de onde paramos”. Para reativar a captura, peça explicitamente “Continuar por voz local”. Peça uma prova por escrito para avaliar leitura e escrita. Não é preciso repetir a instalação a cada aula.

### Acompanhamento individual

- “Qual é meu nível?” e “O que falta para chegar ao B1?” consultam cada competência. O nível de trabalho orienta a dificuldade. O consolidado depende de autonomia, tarefas variadas, retenção e transferência em várias aulas. Podem aparecer hipóteses provisórias ou em desenvolvimento.
- “Como está minha pronúncia?”, “Onde estou errando mais?” e “Quanto evoluí este mês?” recuperam observações locais. Uma conversa livre e uma repetição têm históricos acústicos separados. Respostas incertas ficam fora dos resultados. A pronúncia precisa de escuta confirmada e análise utilizável.
- “Quero revisar meus erros”, “Quero fazer uma prova”, “Quero conversar livremente” e “Me prepara para uma entrevista internacional” selecionam o treino. Outras opções incluem correção imediata, equilibrada ou ao final, imersão, aula intensiva e inglês profissional. Também pode pedir em inglês.
- “Qual é meu plano desta semana?” consulta os exercícios, a justificativa e o que fazer se estiver fácil ou difícil. Informe interesses explicitamente, por exemplo “Gostei do treino de patrocínio. Minha próxima meta é negociar uma campanha de UGC”. A cada encerramento o professor guarda o balanço e recalcula as próximas três aulas, a semana e o mês.
- Em `Dashboard.cmd`, expanda as competências e os períodos de 7, 30 e 90 dias. O radar usa pontos internos na dificuldade medida. Um eixo vazio significa que faltam dados. Consulte [critérios, fórmulas e exemplos fictícios](AUDITORIA.md). As estimativas pedagógicas não certificam proficiência.

## Instalar no Nitro

Windows 10 ou 11 x64, Git autenticado para este repositório, internet na instalação e Codex local com sua conta. Abra o PowerShell numa pasta curta, por exemplo C:\Projetos. O instalador prepara o uv com SHA-256 verificado, Python 3.12 e a pasta .venv do projeto. Dispensa GPU, instalação global de Python e chave de API adicional.

### Primeiro uso

```powershell
git clone https://github.com/trydavidqix/TeacherEN.git
cd TeacherEN
.\Instalar.cmd --acustica --voz-local
.\Diagnostico.cmd
.\Testar-voz.cmd
```

O diagnóstico não grava. O teste de voz pede permissão antes de gravar. Use fones e digite **LOCAL** para testar somente a síntese do computador. Enter envia frases de exemplo ao Edge. Selecione **S** para repetir uma frase depois do sinal.

### Se o clone for anterior à 2.0

**Mantenha o clone que contém sua pasta data.** Feche as sessões do projeto e guarde uma cópia externa dessa pasta. Na primeira passagem da versão antiga para a nova, use estes comandos dentro do clone para fazer backup antes de substituir o próprio atualizador.

```powershell
.\.venv\Scripts\python.exe aula.py backup
if ($LASTEXITCODE -ne 0) { throw "Verifique o backup antes de atualizar" }
git pull --ff-only
if ($LASTEXITCODE -ne 0) { throw "Confira a atualização do Git" }
.\Instalar.cmd --acustica --voz-local
.\Diagnostico.cmd
```

Nas atualizações seguintes, use `.\Atualizar.cmd` ou `.\Atualizar.cmd --acustica --voz-local`. O atualizador faz backup antes do pull, preserva os extras detectados e não força alterações divergentes. A migração aditiva na primeira abertura da memória também faz cópia verificada. Se faltar o ambiente Python do clone antigo, preserve a cópia externa antes de reinstalar.

## Começar a aula

Abra **TeacherEN** no Codex nativo do Windows e revise a confiança no projeto. Se estava aberto durante a instalação, reabra e crie uma nova conversa.

> Começar nivelamento de 30 minutos por voz local. Quero praticar inglês americano para tecnologia e viagens. Explique em português e faça uma pergunta por vez.

Aguarde o sinal para falar. Use “repete”, “mais devagar”, “mais rápido”, “traduz”, “explica em português”, “fala apenas em inglês”, “corrige minha pronúncia”, “sem legenda”, “me dá uma dica”, “quero tentar novamente”, “não entendi”, “pausar”, “continuar” e “encerrar aula”, ou os equivalentes em inglês. Depois de uma pausa, peça **“Continuar aula por voz”** para autorizar o microfone novamente.

- **Parar agora** — execute `Parar-voz.cmd` ou cancele a operação no Codex. O comando de voz só pode ser entendido durante a escuta e após a transcrição. O professor não escuta enquanto fala.
- **Praticar sem Codex** — `Praticar.cmd` oferece repetição local, sem gravar histórico. O ouve a frase, D reduz a velocidade, S usa silêncio automático e P inicia a captura manual até a tecla Espaço ou o limite. As teclas funcionam no console do treino.
- **Conversa contínua** — peça explicitamente o modo contínuo. A ferramenta combina uma pergunta com uma captura. O Codex analisa cada retorno antes de pedir a próxima troca. Não há escuta permanente.
- **Preferências** — diga “memorize Guy, velocidade menos 10%, voz local, sem legendas e meta de 120 minutos por semana”. O padrão da meta é 90 minutos até você mudar. A velocidade aceita de −40% a +40%. O ajuste depende do sintetizador.
- **Painel** — abra `Dashboard.cmd`. Atualize a página para consultar dados novos e feche a janela do terminal para encerrar o servidor. O painel usa endereço aleatório em 127.0.0.1 e não envia dados a serviços externos. As datas são UTC. Use “Meu progresso” no chat para consultar o plano e a fila FSRS.

### Escolher o tamanho da instalação

| Opção | Recursos |
| --- | --- |
| `Instalar.cmd --sem-modelo` | Prepara o ambiente e a memória sem baixar modelos. Serve para texto. |
| `Instalar.cmd` | Whisper base multilíngue, VAD, pausas, tom, fluência, CMUdict, Edge e Windows SAPI. |
| `Instalar.cmd --voz-local` | Adiciona Piper LJSpeech em inglês dos EUA e Faber em português brasileiro. |
| `Instalar.cmd --acustica` | Adiciona PyTorch/torchaudio em CPU, wav2vec2 de palavras e reconhecimento fonético ONNX int8. |
| `Instalar.cmd --acustica --voz-local` | Todos os recursos. Reserve vários GB para ambiente, caches e modelos. |

As opções são cumulativas. O Whisper ocupa aproximadamente 145 MB, o modelo de palavras 360 MiB e o fonético 355 MB, fora bibliotecas e vozes. Os downloads de modelos ficam nos caches do usuário. Os pesos são carregados sob demanda nas aulas. Para a primeira execução, aguarde o carregamento antes de falar.

### Voz, uso local e privacidade

No modo automático, o Edge recebe o texto a ler. Escolha Jenny, Guy, Aria, Andrew ou Ava para inglês e Francisca para português. As falhas acionam um intervalo de espera e a troca para Piper ou SAPI. **Voz local** dispensa o Edge. As vozes locais têm identidade própria e dependem dos modelos instalados. Não alteramos saídas padrão, drivers, OBS ou TikTok LIVE Studio. Para evitar eco, não use mixagem estéreo nem um cabo virtual com retorno como entrada.

A gravação fica em memória. A transcrição e as informações consultadas pelo MCP entram na conversa do Codex. O Codex ainda requer conexão e usa os limites da sua conta. Há bloqueio de áudio simultâneo, autorização temporária por sessão e duração limitada. O detector espera cerca de oito segundos pelo início da fala. O teto total é de 10 s para repetição, 22 s para conversa, 45 s para fluência e 60 s para entrevista. Pausas naturais encerram o turno antes desses limites. O alinhamento por fonema usa trechos curtos e uma das 139 referências IPA cadastradas. As hipóteses podem divergir por variação legítima, ruído ou erro do modelo.

### O que estudar

| IDs do curso | Exemplo de missão |
| --- | --- |
| cotidiano, viagem, academia, networking | Trocar um café errado, remarcar uma conexão, revezar um aparelho e fazer amizades. |
| software, inteligencia_artificial, apresentacao, trabalho_remoto | Investigar um bug, verificar fontes, demonstrar um app e coordenar Lisboa e Califórnia. |
| entrevista, reuniao, negociacao, atendimento | Apresentar um caso STAR, negociar um prazo, fechar um contrato e responder a um cliente. |
| patrocinio, review, vlog, streaming, criacao_de_conteudo | Negociar UGC, testar um headset, narrar uma viagem, moderar uma live e gravar um unboxing. |
| cs2, fortnite, gta | Resolver problemas de áudio, esclarecer a localização no mapa e interpretar uma corrida de táxi. |

As aulas podem durar 5, 15, 30, 45 ou 60 minutos. No plano-base de 30 minutos, são 3 de aquecimento, 5 de revisão, 5 de vocabulário, 7 de conversa, 5 de pronúncia e escuta, 3 de teste e 2 de balanço. O professor pode redistribuir tempo segundo evidências. Use “Revisão semanal”, “Avaliação mensal” ou “Conversa livre”. Não há lembretes externos.

## Memória e recuperação

O SQLite fica em `data/teacheren.sqlite3`, com cópias em `data/backups/` ao encerrar e antes de atualizações. O Git ignora banco, gravações, configuração local e backups. Os arquivos não são criptografados pelo projeto. Proteja o perfil do Windows e mantenha cópias fora do disco. O painel exibe somente tempo registrado e soma blocos medidos, sem converter minutos previstos em horas estudadas.

Para recuperar um backup, feche Codex e painel. Rode o comando a seguir com o nome real da cópia. O destino deve ser novo.

```powershell
.\.venv\Scripts\python.exe recuperar.py .\data\backups\NOME.sqlite3 .\data\recuperado.sqlite3
```

Após a verificação, guarde o banco atual e os eventuais arquivos auxiliares juntos em outro diretório. Só então renomeie a cópia recuperada para `teacheren.sqlite3`. Preserve o original até conferir o histórico. Em caso de corrupção, não faça novas gravações sobre o banco afetado.

## Diagnóstico e desenvolvimento

`Diagnostico.cmd` verifica o ambiente sem gravar ou reproduzir áudio. `Diagnostico.cmd --online` consulta o catálogo e envia frases curtas de exemplo para testar Jenny, Guy e Francisca. **OK** confirma a checagem indicada. **AVISO** aponta itens opcionais ou parcialmente disponíveis. **ERRO** exige correção. A autorização efetiva depende do Windows e do dispositivo.

| Sintoma | Como verificar |
| --- | --- |
| MCP ausente | Confirme confiança na pasta e reabra o projeto. Após mover o clone, repita a instalação. Na CLI, use `codex mcp get teacheren`. |
| Especialista indisponível | Confira o login e o acesso ao modelo. O professor informa a limitação e usa o roteiro local. |
| Sem sinal ou voz | Verifique privacidade do microfone para apps de desktop, som e fones. Teste LOCAL. Se necessário, instale vozes SAPI compatíveis. |
| Modelo pendente ou erro de DLL | Confira espaço, acesso a GitHub, PyPI, Hugging Face e download.pytorch.org e o Visual C++ Redistributable x64. Repita o instalador. |

Para desenvolvimento com uv, use Python 3.12. Em Linux, instale PortAudio para dispositivos físicos. A CLI de memória continua em `aula.py`. O MCP usa stdio. Os testes usam bases temporárias e não abrem o microfone.

```sh
uv sync --locked --all-extras
uv run --all-extras python preparar.py --acustica --voz-local
uv run --all-extras python -m unittest discover -s tests -v
uv run --all-extras python -m tests.continuidade
uv run --all-extras python -m tests.audio_real
uv run --all-extras python -m tests.edge_online
```

No Windows, `.\.venv\Scripts\python.exe verificar_modelos.py` verifica a síntese SAPI em arquivo temporário com Whisper e alinhamento acústico. O teste não depende dos alto-falantes.
