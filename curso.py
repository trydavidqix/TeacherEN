import json
from functools import lru_cache
from pathlib import Path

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
    "gta": (
        "Negociar uma corrida fictícia no GTA.",
        "Where are you headed?",
        "The main road is closed.",
        "The ride to the pier costs twelve dollars.",
        {"fare": "tarifa", "pier": "píer", "detour": "desvio"},
        "The fare is twelve dollars.",
        "R americano em fare sem bater a língua.",
    ),
    "academia": (
        "Revezar um aparelho na academia.",
        "Are you using this bench?",
        "Someone else is waiting too.",
        "I have two sets left before my break.",
        {"set": "série", "rep": "repetição", "bench": "banco"},
        "Can I work in with you?",
        "Ligue work e in sem vogal extra.",
    ),
    "apresentacao": (
        "Demonstrar um aplicativo para criadores.",
        "What problem does this app solve?",
        "Your screen froze.",
        "The free plan includes five exports per month.",
        {"demo": "demonstração", "export": "exportação", "feature": "recurso"},
        "Let me show you how it works.",
        "Reduza let me na fala informal.",
    ),
    "negociacao": (
        "Fechar um contrato internacional fictício.",
        "What's your hourly rate?",
        "We pay in euros.",
        "The second payment is due in June.",
        {"invoice": "fatura", "scope": "escopo", "deposit": "entrada"},
        "Does that include two revisions?",
        "TH sonoro de that e tonicidade de revisions.",
    ),
    "atendimento": (
        "Responder a um cliente por e-mail.",
        "How can I sign back in?",
        "The reset link expired.",
        "Your new link expires in twenty minutes.",
        {"refund": "reembolso", "issue": "problema", "receipt": "recibo"},
        "I'll send a new link.",
        "Contração I'll e consoante final de link.",
    ),
    "streaming": (
        "Moderar um chat durante uma live.",
        "Can you see my screen?",
        "The chat is moving too fast.",
        "We'll take questions after the next round.",
        {"chat": "chat", "delay": "atraso", "viewer": "espectador"},
        "Welcome back to the stream.",
        "Comece stream sem i antes do s.",
    ),
    "networking": (
        "Fazer amizade num encontro de tecnologia.",
        "What brings you here?",
        "I need to catch a train.",
        "The next meetup is on Friday at six.",
        {"meetup": "encontro", "hobby": "passatempo", "coffee break": "intervalo"},
        "What are you working on?",
        "Redução natural de are em conversa.",
    ),
    "inteligencia_artificial": (
        "Explicar limites de IA a um cliente.",
        "How do you check the output?",
        "The source doesn't exist.",
        "We checked the draft against two sources.",
        {"bias": "viés", "claim": "afirmação", "output": "saída"},
        "We need to check the source.",
        "Marque check e source, reduza to.",
    ),
    "criacao_de_conteudo": (
        "Gravar um unboxing com tutorial.",
        "What's in the box?",
        "The cable is missing.",
        "Hold the button for three seconds.",
        {
            "setup": "configuração inicial",
            "charger": "carregador",
            "footage": "material gravado",
        },
        "Press the button to pair it.",
        "Em button ouça o t glotal possível no inglês americano.",
    ),
    "trabalho_remoto": (
        "Coordenar a entrega entre Lisboa e os EUA.",
        "When are you online?",
        "Our time zones changed.",
        "The build is ready for review at nine Pacific.",
        {
            "handoff": "passagem de tarefa",
            "overlap": "horário em comum",
            "timezone": "fuso horário",
        },
        "I'll hand it off at noon.",
        "Ligue hand it off e observe o flap em it off.",
    ),
}

DURACOES = (5, 15, 30, 45, 60)
NIVEIS = ("A1", "A2", "B1", "B2", "C1", "C2")
METODOS = {
    "compreensão oral": "Ditado sem legenda e confirmação de um detalhe",
    "expressão oral": "Roleplay com imprevisto e reformulação",
    "pronúncia": "Pares mínimos e shadowing com uma segunda tentativa",
    "gramática": "Recuperação ativa de uma estrutura em duas frases novas",
    "vocabulário": "Active recall de cartões FSRS vencidos em contexto",
    "fluência": "Conversa livre com reconto sem roteiro",
    "leitura": "Localizar uma condição num aviso ou contrato",
    "escrita": "Redigir e revisar uma mensagem para o interlocutor",
}


def validar(dados):
    def texto(x):
        return isinstance(x, str) and bool(x.strip())

    if (
        dados.get("agent"),
        dados.get("memory"),
        dados.get("target"),
        dados.get("native"),
    ) != ("teacher_en", "teacheren", "en-US", "pt-BR"):
        raise ValueError("Identidade do perfil")
    from dominio import ESCALA, FACETAS

    avaliacao = dados.get("assessment", {})
    if (
        set(dados.get("placement", {})) != set(ESCALA)
        or set(dados.get("profile", {}).get("tracks", {})) != set(CENARIOS)
        or set(avaliacao.get("facets", {})) != set(FACETAS)
        or len(avaliacao.get("modes", {})) != 10
        or set(avaliacao.get("listening", {})) != set(ESCALA)
        or set(avaliacao.get("production", {})) != set(NIVEIS[1:])
        or any(
            len(x) != 3 or not all(map(texto, x))
            for x in avaliacao["listening"].values()
        )
        or any(
            len(x) != 2 or not all(map(texto, x)) for x in avaliacao["facets"].values()
        )
    ):
        raise ValueError("Sondagem, trilhas ou competências incompletas.")
    cenas = dados.get("scenarios", [])
    ids = [c.get("id") for c in cenas]
    if ids != list(CENARIOS):
        raise ValueError("IDs ausentes, duplicados ou fora do rodízio")
    for c in cenas:
        k = c["id"]
        m, a, i, d, v, f, t = CENARIOS[k]
        if (
            not all(
                texto(c.get(x))
                for x in ("name", "goal", "description", "opening", "twist", "pre_a1")
            )
            or c.get("vocabulary") != v
            or c["description"] != m
        ):
            raise ValueError(k)
        lv = c.get("levels", {})
        if (
            set(lv) != set(NIVEIS)
            or not all(map(texto, lv.values()))
            or len(set(lv.values())) != 6
        ):
            raise ValueError(k + " níveis")
        for chave in (
            "american",
            "phrasal_verbs",
            "idioms",
            "transfer",
            "questions",
            "twists",
            "criteria",
            "dialogues",
            "listening",
            "pronunciation",
        ):
            r = c.get(chave)
            if not isinstance(r, list) or len(r) < (
                1 if chave in ("american", "phrasal_verbs", "idioms", "transfer") else 2
            ):
                raise ValueError(k + " " + chave)
            for x in r:
                if chave in ("listening", "pronunciation"):
                    campos = (
                        ("text", "question", "key")
                        if chave == "listening"
                        else ("text", "focus")
                    )
                    ok = isinstance(x, dict) and all(texto(x.get(z)) for z in campos)
                elif chave == "dialogues":
                    ok = isinstance(x, list) and len(x) >= 3 and all(map(texto, x))
                else:
                    ok = texto(x)
                if not ok:
                    raise ValueError(k + " " + chave)
        if (
            c["questions"] != [a, c["opening"]]
            or c["twists"] != [i, c["twist"]]
            or c["listening"][0]["text"] != d
            or c["pronunciation"][0] != {"text": f, "focus": t}
        ):
            raise ValueError(k + " roteiro divergente")
    return {x["id"]: x for x in cenas}


@lru_cache
def perfil():
    return validar(
        json.loads(
            Path(__file__).with_name("teacher_en.json").read_text(encoding="utf-8")
        )
    )


def roteiro(cenario, etapa, minutos=30, rodada=0, nivel="A1"):
    if minutos not in DURACOES or nivel not in ("Pré-A1", *NIVEIS):
        raise ValueError("Duração ou nível inválido")
    c = perfil()[cenario]

    def variante(k):
        return c[k][rodada % len(c[k])]

    pr = variante("pronunciation")
    seg = [m * minutos * 2 for _, m in ETAPAS]
    return dict(
        cenario=cenario,
        objetivo=c["description"],
        abertura=c["pre_a1"] if nivel == "Pré-A1" else variante("questions"),
        imprevisto=variante("twists"),
        ditado=variante("listening")["text"],
        termos=c["vocabulary"],
        repeticao=pr["text"],
        articulacao=pr["focus"],
        etapas=[(n, t / 60) for (n, _), t in zip(ETAPAS, seg)],
        etapa_atual=etapa,
        minutos_previstos=sum(seg[:etapa]) / 60,
        duracao=minutos,
        segundos_por_etapa=seg,
        variacao=rodada + 1,
        dialogo=variante("dialogues"),
        escuta=variante("listening"),
        nivel=nivel,
        desafio=c["pre_a1"] if nivel == "Pré-A1" else c["levels"][nivel],
        criterios=c["criteria"],
        transferencia=variante("transfer"),
        expressoes={k: c[k] for k in ("american", "phrasal_verbs", "idioms")},
    )


@lru_cache
def pedagogia():
    dados = json.loads(
        Path(__file__).with_name("teacher_en.json").read_text(encoding="utf-8")
    )
    return dict(
        **dados["assessment"],
        trilhas=dados["profile"]["tracks"],
        descritores=dados["placement"],
    )
