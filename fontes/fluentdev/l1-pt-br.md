# L1 profile: Brazilian Portuguese (pt-BR)

Mistake categories for a Brazilian Portuguese speaker writing English to a coding agent. Each category has a stable ID used in the statistics; the ID must not change once mistakes are recorded against it. Examples are in a development context.

## Categories

### `false-friend`

A word that looks like a Portuguese cognate but means something else. Add a short pt-BR note.

- "actually the API returns 404" (meaning atualmente) → "currently the API returns 404" ("actually" is na verdade)
- "I pretend to refactor this" → "I intend to refactor this" ("pretend" is fingir)
- "push the file to the library" (meaning livraria/repository) → "push the file to the repository" ("library" is biblioteca)
- "I need to realize this test" → "I need to run this test" ("realize" is perceber)

### `doubt-question`

"Doubt" used for a question, calqued on "dúvida". Add a short pt-BR note.

- "I have a doubt" → "I have a question" (for "dúvida", use "question"; "doubt" is descrença)
- "a doubt about the endpoint" → "a question about the endpoint"

### `preposition`

A preposition calqued from Portuguese.

- "it depends of the env" → "it depends on the env"
- "listen the event" → "listen to the event"
- "married with the schema" → "consistent with the schema"
- "in the weekend I deploy" → "on the weekend I deploy"

### `missing-subject`

The dummy subject "it" or "there" omitted, as Portuguese drops it.

- "Is necessary to restart" → "It is necessary to restart"
- "Seems the cache is stale" → "It seems the cache is stale"

### `there-be`

"Have" used for existence, calqued on "tem".

- "Have a bug in this file" → "There is a bug in this file"
- "Have two tests failing" → "There are two tests failing"

### `uncountable-plural`

A plural on an uncountable noun.

- "more informations" → "more information"
- "two softwares" → "two programs"
- "the feedbacks" → "the feedback"

### `article`

An article added before a generic noun, or dropped before a profession or a singular count noun.

- "The Python is slow" → "Python is slow"
- "I am developer" → "I am a developer"
- "I opened pull request" → "I opened a pull request"

### `adjective-order`

An adjective placed after the noun, as in Portuguese.

- "the files importants" → "the important files"
- "a solution simple" → "a simple solution"

### `verb-pattern`

Verb complementation calqued from Portuguese.

- "explain me the error" → "explain the error to me"
- "I want that you fix this" → "I want you to fix this"
- "make me understand" → "help me understand"

### `tense-aspect`

The simple present used for a duration, where English needs the present perfect.

- "I work here since 2020" → "I have worked here since 2020"
- "I use this library since last year" → "I have used this library since last year"

### `question-form`

A question without the auxiliary or with the wrong word order.

- "You can check?" → "Can you check?"
- "What means this flag?" → "What does this flag mean?"
- "Why the build failed?" → "Why did the build fail?"

### `double-negative`

A double negative carried over from Portuguese.

- "it doesn't return nothing" → "it doesn't return anything"
- "I didn't change nothing" → "I didn't change anything"

### `pronoun-gender`

Grammatical gender applied to objects.

- "the function and his params" → "the function and its params"
- "the class and her methods" → "the class and its methods"

### `capitalization`

Missing capital on languages, days of the week, months, and "I".

- "english" → "English"
- "monday" → "Monday"
- "i think" → "I think"

### `spelling`

Spelling influenced by Portuguese.

- "sucess" → "success"
- "enviroment" → "environment"
- "responsability" → "responsibility"

### `code-switching`

A Portuguese word left inside an English sentence.

- "check the arquivo" → "check the file"
- "run the teste" → "run the test"

## Adding another profile

A different L1 profile (for example a `l1-ko.md` for the Korean patterns in the reference post) is a new file, with no code change. The category IDs are per profile.

## Extensão TeacherEN para conversa e transferência

Selecione apenas um contraste que ajude a explicar um erro observado. As frases abaixo ilustram sentidos específicos. Aceite outras soluções naturais. Depois da correção, peça uma nova tentativa, mude o contexto e registre o resultado.

| Padrão | Em contexto | Nova situação |
| --- | --- | --- |
| false-friend / actually | “Actually, I'm in Lisbon” corrige uma informação. “I'm currently in Lisbon” situa no tempo. | Localização atual do servidor |
| false-friend / intend | “I intend to apply” indica intenção. “I pretend to be a customer” descreve faz de conta. | Planos para uma live |
| collocation / make-do | “I made a mistake while doing research.” Use a combinação inteira. | Make a decision, do the work |
| verb-pattern / say-tell | “I told Sam about the bug.” “I said the build was ready.” | Relatar o feedback da marca |
| countability / much-many | “How much footage?” e “How many clips?” distinguem material e unidades. | Informação e arquivos |
| duration / since-for | “I've lived here since May” dá o marco. “For two years” dá a duração. | Trabalho remoto |
| tense-aspect / experience | “I've shipped three apps” resume experiência até agora. “I shipped one in May” situa um fato encerrado. | Experiência de viagem |
| preposition / time | “At noon on Monday in July.” | Marcar entrevista |
| article / profession | “I'm a developer.” | Apresentar um colega |
| adjective-order / noun | “A useful new tool.” | Descrever um headset |
| calque / sense | “That makes sense” em vez da tradução literal de “faz sentido” com do. | Avaliar uma proposta |
| question-form / auxiliary | “Where does it run?” Use o verbo base após does. | Perguntar o preço |
| agreement / third-person | “She works remotely.” | Explicar o que o app faz |
