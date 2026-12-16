"""Planos de aula. Os dados nos diálogos são fictícios."""

ETAPAS = [
    ("Conversa livre", 3),
    ("Recuperação de erros e cartões", 5),
    ("Vocabulário em contexto", 5),
    ("Simulação", 7),
    ("Escuta e pronúncia", 5),
    ("Teste sem pistas", 3),
    ("Balanço e próximo passo", 2),
]

# Meta, fala do interlocutor, imprevisto, áudio para ditado, vocabulário.
CENARIOS = {
    "cotidiano": (
        "Pedir café, escolher o tamanho e confirmar o preço.",
        "Hi there! What can I get started for you?",
        "We're out of oat milk. Would regular milk work?",
        "A small iced coffee to go is three dollars and fifty cents.",
        {
            "Could I get…?": "Pode me dar…?",
            "to go": "para viagem",
            "We're out of…": "Acabou…",
        },
        "Could I get a small coffee to go?",
        "small · comece com /s/ antes do /m/, sem adicionar um i.",
    ),
    "viagem": (
        "Resolver uma conexão perdida em Miami e localizar o portão.",
        "Where are you headed today?",
        "The next flight is full. Would you like to fly out tomorrow?",
        "Your flight to Boston leaves from gate fifteen at eight thirty.",
        {
            "connecting flight": "voo de conexão",
            "boarding pass": "cartão de embarque",
            "aisle seat": "assento no corredor",
        },
        "Does this flight leave at fifteen past six?",
        "fifTEEN × FIFty · destaque a sílaba forte e confira o número.",
    ),
    "software": (
        "Explicar a um colega por que o assistente de IA responde com dados antigos.",
        "What changed in the last release?",
        "The model works locally. How would you narrow down the problem?",
        "The cache still serves old results for up to five minutes.",
        {
            "stale data": "dados desatualizados",
            "rule out": "descartar uma hipótese",
            "roll back": "reverter uma mudança",
        },
        "We need to ship the fix this week.",
        "ship /ɪ/ × sheep /i/ · relaxe a língua em ship. Compare com week.",
    ),
    "entrevista": (
        "Apresentar uma decisão técnica pelo método STAR e explicar o resultado.",
        "Tell me about a time you had to make a difficult trade-off.",
        "What did you personally contribute, and how did you measure success?",
        "We cut load time from four seconds to just under two.",
        {
            "trade-off": "escolha com vantagens e perdas",
            "take ownership": "assumir a responsabilidade",
            "measurable impact": "impacto mensurável",
        },
        "I led a team of three developers.",
        "three × tree · para /θ/, aproxime a ponta da língua dos dentes e solte o ar.",
    ),
    "reuniao": (
        "Resumir o progresso na daily e negociar uma nova data.",
        "What did you finish yesterday, and what's blocking you?",
        "Our client needs a demo today. What can we show?",
        "Let's move the demo to Thursday at noon Eastern time.",
        {
            "on track": "dentro do previsto",
            "blocker": "impedimento",
            "follow up": "dar retorno",
        },
        "We finished the tests last night.",
        "finished · o final -ed aqui soa como /t/, sem outra sílaba.",
    ),
    "patrocinio": (
        "Negociar cachê, prazo e direitos de uso com uma marca fictícia.",
        "What would you charge for a sponsored video?",
        "Can we also use the clip in paid ads for six months?",
        "Our offer includes one video and two revisions, with no exclusivity.",
        {
            "flat fee": "valor fixo",
            "usage rights": "direitos de uso",
            "deliverables": "entregas combinadas",
        },
        "That rate covers one video per month.",
        "rate × late · em /ɹ/ não toque o céu da boca com a ponta da língua.",
    ),
    "review": (
        "Comparar dois fones, citar uma limitação e dar um veredito.",
        "Who would you recommend these headphones to?",
        "The cheaper pair has better battery life. Why pay more?",
        "The mic sounds clear indoors but picks up wind outside.",
        {
            "worth the price": "vale o preço",
            "drawback": "ponto negativo",
            "battery life": "autonomia da bateria",
        },
        "The sound is great for the price.",
        "price × prize · em price o /s/ final é surdo, em prize o /z/ vibra.",
    ),
    "vlog": (
        "Gravar abertura, transição e convite final para um vlog de viagem.",
        "What's the first thing you want your viewers to see?",
        "The market is closed. How will you introduce your backup plan?",
        "We're heading downtown before the rain starts this afternoon.",
        {
            "come along": "venha comigo",
            "behind the scenes": "nos bastidores",
            "wrap up": "encerrar",
        },
        "Come along for a walk downtown.",
        "walk × work · o l de walk é mudo. Em work, mantenha o r americano.",
    ),
    "cs2": (
        "Coordenar a comunicação da equipe no CS2 e confirmar o áudio.",
        "Can everyone hear me in voice chat?",
        "You're cutting out. Can you say that again?",
        "Let's take a short break and meet back in the lobby in two minutes.",
        {
            "you're muted": "seu microfone está no mudo",
            "cutting out": "falhando",
            "loud and clear": "alto e claro",
        },
        "Can you hear me now?",
        "hear × ear · deixe o ar sair de leve no /h/ de hear.",
    ),
    "fortnite": (
        "Combinar onde se encontrar no mapa do Fortnite e mudar o plano em equipe.",
        "Where should we meet up?",
        "I can't see your marker. Could you pick another spot?",
        "Let's meet by the blue bridge across the river.",
        {
            "mark the map": "marcar o mapa",
            "stick together": "ficar juntos",
            "on my way": "estou a caminho",
        },
        "Let's meet by the bridge.",
        "bridge · finalize em /dʒ/ sem acrescentar uma vogal.",
    ),
}


def roteiro(cenario, etapa):
    meta, abertura, imprevisto, ditado, termos, frase, foco = CENARIOS[cenario]
    return {
        "cenario": cenario,
        "objetivo": meta,
        "abertura": abertura,
        "imprevisto": imprevisto,
        "ditado": ditado,
        "termos": termos,
        "repeticao": frase,
        "articulacao": foco,
        "etapas": ETAPAS,
        "etapa_atual": etapa,
        "minutos_previstos": sum(m for _, m in ETAPAS[:etapa]),
    }
