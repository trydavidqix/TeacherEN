# TeacherEN 🇺🇸

Professor particular de inglês americano para David. O Codex conduz a conversa e explica em português do Brasil. O computador cuida da voz, da análise de áudio e das revisões. O histórico fica separado do TeacherFR-.

## Primeira aula no Windows

Use Windows 10 ou 11 x64, Git com acesso a este repositório privado e Codex local com sua conta conectada. Abra o PowerShell numa pasta onde costuma guardar projetos. A primeira instalação precisa de internet. Não é preciso instalar Python nem configurar uma chave de API.

```powershell
git clone https://github.com/trydavidqix/TeacherEN.git
cd TeacherEN
.\Instalar.cmd
```

1. Execute `.\Testar-voz.cmd`. Enter testa Jenny, Guy e Francisca via Edge. Digite **LOCAL** para usar só as vozes instaladas no Windows. Para testar o microfone, digite **S** e fale depois do sinal.
2. Abra a pasta **TeacherEN** no Codex local em modo nativo do Windows. Revise e confirme a confiança no projeto para carregar o servidor MCP. Se já estava aberto, reabra e crie uma nova conversa.
3. Envie **“Começar aula por voz com Jenny. Vamos pedir um café. Explique em português.”** Responda em inglês depois do sinal. A captura padrão dura oito segundos. Um pedido de voz permite novas capturas por turno nessa sessão. Para interromper, diga “só texto” ou pare a execução do Codex.

**Treino rápido sem Codex** — abra `Praticar.cmd`, escolha o tema pelo número, digite O para ouvir, D para ouvir devagar ou S para repetir ao microfone. Depois da instalação, esse treino funciona localmente com o Whisper e uma voz SAPI em inglês. Não grava histórico. A aula personalizada e as revisões ficam no Codex.

### Opções de instalação

| Comando | Resultado |
| --- | --- |
| `.\Instalar.cmd` | Instalação padrão com Whisper base multilíngue em CPU, pausas, tom e dicionário de pronúncia. O modelo ocupa cerca de 145 MB. |
| `.\Instalar.cmd --acustica` | Instala também PyTorch, torchaudio e wav2vec2. Reserve espaço para mais de 600 MB de downloads. Use para comparar repetições com uma frase de referência. |
| `.\Instalar.cmd --sem-modelo` | Pula o download dos modelos. Permite começar por texto. |
| `.\Atualizar.cmd` | Com a sessão fechada, atualiza por `git pull --ff-only` e reinstala. Mantém o modo acústico se presente. Para continuar sem baixar o Whisper, use `.\Atualizar.cmd --sem-modelo`. |

Pode ativar o wav2vec2 depois, rodando o instalador com `--acustica`. A instalação padrão remove os pacotes acústicos opcionais do ambiente. Os arquivos de modelos podem continuar no cache. Nenhuma das opções apaga as aulas.

## O que pedir ao professor

| Tema | Experimente escrever |
| --- | --- |
| Cotidiano | Faça uma aula de 10 minutos na cafeteria. |
| Viagem | Perdi a conexão em Miami. Fale como o atendente da companhia aérea. |
| Programação e IA | Quero explicar em inglês por que meu chatbot está usando dados antigos. |
| Entrevista | Faça uma entrevista americana em inglês. Use STAR e me dê 30 segundos por resposta. |
| Reunião | Vamos simular uma daily com um prazo apertado. |
| Patrocínio | Negocie comigo cachê, prazo e uso do vídeo em anúncios. |
| Review | Me ajude a comparar dois headsets sem ler um roteiro. |
| Vlog | Vamos gravar uma abertura curta e melhorar a segunda tomada. |
| CS2 | Simule a equipe com problemas de áudio no lobby. |
| Fortnite | Vamos combinar um ponto de encontro em inglês. |

Para continuar, use **“Pausar aula”**, **“Continuar aula”**, **“Encerrar e planejar a próxima”** e **“Meu progresso”**. Para praticar um som, peça **“Aula por voz local. Quero treinar ship e sheep e repetir uma frase.”**

### Como o professor trabalha

O [guia do professor](AGENTS.md) e os [cenários](curso.py) orientam uma aula de 30 minutos ajustável. Há conversa inicial, revisão de erros, três expressões em contexto, simulação com imprevisto, escuta e pronúncia, teste sem pistas e balanço. A1 é o ponto inicial provisório. O nível de trabalho pode chegar a C2 e não equivale a uma certificação.

- **Correção** — o Codex ajuda com gramática, vocabulário e registro. Ele pede confirmação de trechos ambíguos antes de registrar erros. Os cartões usam [FSRS](https://github.com/open-spaced-repetition/py-fsrs). Só uma tentativa recebe nota. O agendamento aparece ao consultar progresso ou iniciar outra aula.
- **Voz** — o [Whisper local](https://github.com/SYSTRAN/faster-whisper) reconhece a fala sem receber a frase esperada como pista. O detector de voz estima pausas internas a partir de 0,8 s. O ritmo aparece em trechos de pelo menos dez segundos. Praat estima a variação do tom final quando há sinal suficiente.
- **Pronúncia** — CMUdict traz os sons esperados em inglês americano. Nas repetições, o professor compara a transcrição com o texto proposto. Com wav2vec2 instalado, recebe também o alinhamento acústico por palavra. Confiança do modelo, transcrição e tom não comprovam que um fonema saiu certo ou errado. Use as pistas para comparar tentativas.

### Privacidade e recuperação

O microfone grava trechos em memória. O projeto não salva áudio. A transcrição e os dados consultados pelas ferramentas entram na conversa do Codex, sujeita aos limites e configurações da sua conta. A voz padrão envia o texto a ler ao serviço Edge. Peça **“voz local, sem Edge”** para usar apenas a síntese do Windows. O Codex continua precisando de conexão. Se o Edge falhar, o professor tenta o Windows e depois segue por texto.

A memória fica em `data/teacheren.sqlite3`, com cópias em `data/backups/` ao encerrar uma aula. As datas são UTC. A pasta é ignorada pelo Git e não é criptografada pelo projeto. Ao trocar de PC, feche o Codex e transfira a pasta `data` em segurança. Para restaurar, guarde uma cópia da pasta atual e copie o backup desejado para `data/teacheren.sqlite3`. O GitHub não recupera esses dados.

### Se algo falhar

| Sintoma | O que conferir |
| --- | --- |
| Não consigo clonar | Autentique o Git com a conta que acessa este repositório privado. |
| Microfone silencioso | Confira os dispositivos padrão em Sistema → Som e a permissão de microfone para aplicativos da área de trabalho. Rode `Testar-voz.cmd` fora do WSL. |
| Sem voz | Instale vozes em inglês dos EUA e português do Brasil compatíveis com SAPI. Rode o diagnóstico com LOCAL. |
| Whisper ou wav2vec2 pendente | Confira acesso a huggingface.co e download.pytorch.org. Repita a opção de instalação desejada. Em erro de DLL, verifique o Microsoft Visual C++ Redistributable x64. |
| MCP ausente | Reabra a pasta confiável que contém AGENTS.md. Se moveu o projeto, repita a instalação. Na CLI, confira `codex mcp get teacheren`. |
| Instalação interrompida | Use uma pasta curta como C:\Projetos, confira espaço em disco e acesso ao PyPI e GitHub. Repita o comando pelo PowerShell para ver os erros. |

## Especialista de inglês americano

O [agente teacher_en](.codex/agents/teacher_en.toml) usa `gpt-6.3-astra` com esforço `high`. O [perfil de prática](teacher_en.json) inclui uma variação para cada cenário do curso. O agente prepara exercícios e analisa exemplos. A conversa principal conduz a aula pelo MCP `teacheren`, mantendo a mesma memória FSRS.

Abra uma nova conversa no projeto confiável. Para usar o mesmo modelo na conversa principal, selecione GPT-6.3 Astra e High. Experimente “Use o subagente teacher_en para preparar uma simulação de patrocínio em A2, sem acessar meu histórico”. Para praticar, peça “Começar aula por voz com Jenny sobre patrocínios”.

## Desenvolvimento

O instalador baixa o uv para `.bootstrap` com SHA-256 verificado, prepara Python 3.12 e usa `uv.lock` na `.venv`. O arquivo gerado `.codex/config.toml` contém caminhos absolutos e vale só para este projeto. O servidor usa stdio, sem porta de rede. Para desenvolvimento com uv, use `uv sync --locked` e `uv run python preparar.py --sem-modelo`. Em Linux, a entrada e saída de áudio requerem PortAudio. O instalador e o modo acústico empacotado são para Windows x64.

```powershell
.\.venv\Scripts\python.exe aula.py progresso
.\.venv\Scripts\python.exe aula.py backup
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Os testes usam pastas temporárias, um cliente MCP real, áudio sintético e dispositivos simulados. Depois de instalar com `--acustica`, execute `.\.venv\Scripts\python.exe verificar_modelos.py` para testar a síntese do Windows com os dois modelos, sem microfone. A CLI de memória aceita funções de [memoria.py](memoria.py) com argumentos nome=valor.

### Origem dos componentes

- Base adaptada do TeacherFR- do mesmo proprietário, com nomes, configuração, aulas e banco próprios.
- [FluentDev-BR](https://github.com/felipe-NR/FluentDev-BR/tree/690402b3202a0c825d9db5e80c69e53547a11e01) — perfil de correções PT-BR em [fontes/fluentdev](fontes/fluentdev/), licença MIT. O projeto não instala hooks globais.
- [MCP Server Pronunciation](https://github.com/JuhongPark/mcp-server-pronunciation/tree/6a1a243b4dd0a8f45eec25c891ba691807006f5b) — alinhamento textual e acústico em [fontes/pronunciation](fontes/pronunciation/), licença MIT. A adaptação usa áudio em memória e ajusta o cálculo CTC para letras repetidas. O próprio MCP TeacherEN expõe as funções.
- [English Speaking Coach](https://github.com/yomage-ai/english-speaking-coach) e [OutLoud](https://github.com/diogooliveiracodes/outloud) inspiraram a conversa guiada e o treino de entrevistas. Os exercícios foram escritos para este projeto. Esses dois aplicativos não são instalados.
