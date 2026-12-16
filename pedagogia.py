"""Escolha de sondagens e planejamento a partir das evidências do aluno."""

from collections import Counter, defaultdict
from datetime import datetime
import json

from curso import CENARIOS, METODOS, pedagogia, roteiro
from dominio import ESCALA, FACETAS, PESOS, SEM_AJUDA, FALHAS, INCERTAS, taxa, seguinte

AVALIACOES = (
    "nivelamento",
    "micro",
    "semanal",
    "mensal",
    "trimestral",
    "retencao",
    "mudanca",
    "reavaliacao",
)
JANELAS = {"micro": 1, "semanal": 7, "mensal": 30, "trimestral": 90}


def agenda(db, agora, habilidades, grupos):
    datas = {}
    for fim, plano in db.execute(
        "SELECT fim,s.plano FROM aulas a LEFT JOIN sessoes s ON a.id=s.aula WHERE fim IS NOT NULL ORDER BY fim"
    ):
        t = datetime.fromisoformat(fim)
        t = t if t.tzinfo else t.replace(tzinfo=agora.tzinfo)
        dias = (agora - t).days
        datas.setdefault("primeira", dias)
        datas["ultima"] = dias
        datas[json.loads(plano or "{}").get("modo", "aula")] = dias
    if not datas:
        return ["nivelamento"]
    fila = []
    if datas["ultima"] >= 30 or any(h["reavaliar"] for h in habilidades.values()):
        fila.append("reavaliacao")
    fila.extend(
        k for k in reversed(JANELAS) if datas.get(k, datas["primeira"]) >= JANELAS[k]
    )
    if any(x["revisao"] and x["revisao"] <= agora.isoformat() for x in grupos):
        fila.append("retencao")
    if any(h["em_desenvolvimento"] for h in habilidades.values()):
        fila.append("mudanca")
    return fila


def adaptar(rows, plano, faceta):
    h = FACETAS[faceta]
    serie = [r for r in rows if r["habilidade"] == h]
    ult = serie[-1] if serie else None
    modo = plano.get("estilo", "equilibrada")
    politica = pedagogia()["modes"][modo]
    base = dict(competencia=h, correcao=politica, reservar=None, velocidade_delta=0)
    if not ult or ult["resultado"] in INCERTAS:
        return dict(
            **base,
            acao="Obter outra amostra sem atribuir erro.",
            nivel=ult["nivel"] if ult else "A1",
        )
    nivel = ult["nivel"]
    i = ESCALA.index(nivel)
    bom = ult["resultado"] in SEM_AJUDA and ult["confiabilidade"] >= 0.75
    if bom:
        subir = ult["resultado"] == "independente"
        base.update(
            acao="Retirar pistas, introduzir uma expressão e mudar o interlocutor."
            if subir
            else "Variar a pergunta no mesmo nível, sem pistas.",
            nivel=ESCALA[min(i + int(subir), 6)],
            velocidade_delta=5 if subir else 0,
            expressao=plano["expressoes"]["phrasal_verbs"][0],
        )
    else:
        seguidas = [r for r in serie if r["item"] == ult["item"]]
        bloqueio = len(seguidas) >= 2 and all(
            r["resultado"] in FALHAS and r["pistas"] for r in seguidas[-2:]
        )
        exame = modo == "simulado"
        base.update(
            nivel=ESCALA[max(i - 1, 0)],
            velocidade_delta=-10,
            acao="Registrar para o balanço e sondar sem pistas."
            if exame
            else ("Trocar de estratégia. " if bloqueio else "")
            + "Simplificar, modelar uma resposta, explicar "
            + ("em inglês simples" if modo == "imersao" else "em PT-BR")
            + " e pedir nova tentativa. Retomar no fim.",
            exemplo=None if exame else plano["dialogo"][1],
            retomar=ult["item"],
            reservar="dificuldade" if bloqueio and not exame else None,
        )
    return base


def sondagem(plano, serie, faceta, perfil, grupos):
    cfg = pedagogia()
    orais = list(FACETAS)[:12]
    modo = plano["modo"]
    if not faceta and serie and serie[-1]["resultado"] in INCERTAS:
        faceta = serie[-1]["faceta"]
    if not faceta:
        if modo in ("nivelamento", "trimestral", "mensal", "reavaliacao"):
            faceta = min(
                orais,
                key=lambda f: sum(
                    r["faceta"] == f and r["resultado"] in PESOS for r in serie
                ),
            )
        else:
            foco = plano["foco"]
            if modo == "retencao" and grupos:
                foco = min(grupos, key=lambda g: g["revisao"] or "z")["habilidade"]
            faceta = "vocabulário ativo" if foco == "vocabulário" else foco
    h = FACETAS[faceta]
    exemplos = [r for r in serie if r["habilidade"] == h]
    indicacao = adaptar(serie, plano, faceta)
    nivel = indicacao["nivel"]
    if not exemplos:
        hp = perfil[h]
        anterior = hp["consolidado"] or hp["em_desenvolvimento"] or hp["provisorio"]
        if modo == "mudanca":
            nivel = (
                seguinte(hp["consolidado"]) if hp["consolidado"] else anterior or "A1"
            )
        elif modo == "nivelamento" and h not in ("leitura", "escrita"):
            outras = [
                r for r in serie if r["resultado"] in PESOS and r["modalidade"] == "voz"
            ]
            if outras:
                nivel = adaptar(outras, plano, outras[-1]["faceta"])["nivel"]
        else:
            nivel = anterior or "A1"
    rodada = plano["aula"] - 1 + sum(r["resultado"] in PESOS for r in serie)
    r = roteiro(plano["cenario"], 1, rodada=rodada, nivel=nivel)
    pergunta, criterio = cfg["facets"][faceta]
    termo = list(r["termos"])[rodada % len(r["termos"])]
    estimulo = chave = None
    if faceta in ("compreensão oral", "leitura"):
        dia = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")[rodada % 5]
        hora = ("two", "three", "four", "five", "six", "seven", "eight")[
            (rodada // 5 + rodada) % 7
        ]
        estimulo, questao, chave = [
            x.format(day=dia, hour=hora) for x in cfg["listening"][nivel]
        ]
    elif faceta == "vocabulário passivo":
        chave = r["termos"][termo]
    pergunta = pergunta.format(
        question=questao if estimulo else "",
        opening=r["abertura"],
        twist=r["imprevisto"],
        term=termo,
        phrase=r["repeticao"],
    )
    if (
        nivel == "Pré-A1"
        and not estimulo
        and faceta not in ("pronúncia", "vocabulário passivo")
    ):
        pergunta = r["abertura"]
    desafio = r["desafio"]
    transferencia = cfg["constraints"][rodada % len(cfg["constraints"])]
    if (
        not estimulo
        and faceta not in ("pronúncia", "vocabulário passivo")
        and nivel not in ("A1", "Pré-A1")
    ):
        requisito = cfg["production"][nivel]
        pergunta = f"{requisito} {pergunta}"
    if (
        modo in ("trimestral", "mensal", "mudanca", "reavaliacao")
        and not estimulo
        and faceta not in ("pronúncia", "vocabulário passivo")
        and nivel not in ("A1", "Pré-A1")
    ):
        pergunta = transferencia + " " + pergunta
    if modo == "retencao":
        item = min(
            (g for g in grupos if g["habilidade"] == h),
            key=lambda g: g["revisao"] or "z",
            default=None,
        )
        if item:
            desafio = f"Recuperar {item['item']} em situação nova, sem mostrar o item."
    return dict(
        faceta=faceta,
        habilidade=h,
        nivel=nivel,
        descritor=cfg["descritores"][nivel],
        modalidade="texto" if h in ("leitura", "escrita") else "voz",
        estimulo=estimulo,
        pergunta=pergunta,
        gabarito_privado=chave,
        tarefa=desafio,
        criterio=criterio,
        imprevisto_posterior=transferencia,
        adaptacao=indicacao if exemplos else None,
        respondidas=sum(r["resultado"] in PESOS for r in serie),
        sem_evidencia=[
            f
            for f in orais
            if not any(r["faceta"] == f and r["resultado"] in PESOS for r in serie)
        ],
        tempo_alvo_min=plano["duracao"],
        orientacao="Use o desafio para contextualizar uma pergunta por vez. Oculte a chave. Na escuta toque somente o estímulo antes da pergunta. Avalie só a capacidade demonstrada.",
    )


def aprendizagem(rows):
    estrategias = defaultdict(list)
    for r in rows:
        if r["retencao"]:
            estrategias[r["habilidade"], r["estrategia_estudada"]].append(r)
    return [
        dict(
            habilidade=h,
            estrategia=e,
            testes=len(l),
            retencao=taxa(sum(r["resultado"] in SEM_AJUDA for r in l), len(l)),
            evidencias=[[r["aula"], r["evento"]] for r in l],
        )
        for (h, e), l in estrategias.items()
    ]


def planos(
    db, agora, skills, grupos, rows, prefs, foco, minutos, cenario=None, acustica=None
):
    cfg = pedagogia()
    ultimas = list(
        db.execute(
            "SELECT a.id,a.cenario,a.plano,s.estado FROM aulas a LEFT JOIN sessoes s ON a.id=s.aula WHERE fim IS NOT NULL ORDER BY id DESC"
        )
    )
    ultima = ultimas[0] if ultimas else None
    pos = list(CENARIOS).index(ultima[1]) + 1 if ultima else 0
    temas = Counter()
    for tema, interesse in db.execute(
        "SELECT cenario,interesse FROM aulas JOIN relatorios ON aulas.id=relatorios.aula WHERE interesse IS NOT NULL"
    ):
        temas[tema] += interesse
    ranking = [k for k, v in temas.most_common() if v > 0]
    objetivo = prefs.get("cenario_alvo")
    if objetivo:
        ranking.insert(0, objetivo)
    # Reserve um encontro em três para comunicação geral e respeite a preferência declarada.
    if ranking and len(ultimas) % 3 == 2:
        ranking.insert(
            0,
            ("cotidiano", "viagem", "networking", "academia")[(len(ultimas) // 3) % 4],
        )
    ordem = list(CENARIOS)[pos:] + list(CENARIOS)[:pos]
    if ranking:
        ordem = list(
            dict.fromkeys([ranking[0], ordem[0], *ranking[1:], "cotidiano", *ordem])
        )
    if cenario:
        ordem = list(dict.fromkeys([cenario, *ordem]))
    fila = [
        r[0]
        for r in db.execute(
            "SELECT ingles FROM cartoes WHERE vencimento<=? ORDER BY vencimento LIMIT 5",
            (agora.isoformat(),),
        )
    ]
    estrategias = aprendizagem(rows)
    erros = [g for g in grupos if g["prioridade"]]
    fortes = [g["item"] for g in grupos if g["estado"] in ("dominada", "consolidada")]
    recentes = [r["item"] for r in reversed(rows) if r["resultado"] in SEM_AJUDA][:4]
    alternativas = sorted(skills, key=lambda k: skills[k]["confianca"] or 0)
    prioridades = list(
        dict.fromkeys([foco, *[x["habilidade"] for x in erros], *alternativas])
    )

    def construir(i, etapa):
        tema = ordem[i % len(ordem)]
        h = prioridades[i % len(prioridades)] if i % 2 else foco
        hp = skills[h]
        alvo = hp["em_desenvolvimento"] or hp["consolidado"] or hp["provisorio"] or "A1"
        r = roteiro(tema, 1, minutos, len(ultimas) + i, alvo)
        treino = next((x for x in erros if x["habilidade"] == h), None)
        metodos = [x for x in estrategias if x["habilidade"] == h and x["testes"] >= 3]
        metodo = (
            max(metodos, key=lambda x: x["retencao"])["estrategia"]
            if metodos
            else METODOS[h]
        )
        ponto = treino["item"] if treino else (hp["faltam"] or ["transferência"])[0]
        exercicios = [metodo, r["desafio"], r["transferencia"]]
        if h == "compreensão oral":
            exercicios.insert(1, r["escuta"]["question"])
        if h == "pronúncia":
            exercicios.extend([r["repeticao"], r["articulacao"]])
            if treino:
                import fonetica

                alvo_som = treino["item"]
                chave = {
                    "θ": "th",
                    "ð": "th_sonoro",
                    "american r": "r",
                    "ɹ": "r",
                    "ɾ": "flap",
                    "ə": "schwa",
                    "s": "finais",
                    "z": "finais",
                    "ed": "ed",
                }.get(alvo_som, alvo_som)
                banco = fonetica.biblioteca()
                if chave in banco["exercicios"]:
                    exercicios.insert(0, banco["exercicios"][chave])
                else:
                    palavras = [
                        p
                        for p, ipa in banco["referencias"].items()
                        if alvo_som in ipa.split()
                    ]
                    if palavras:
                        exercicios.insert(
                            0,
                            "Shadowing e fala espontânea com "
                            + ", ".join(palavras[:3]),
                        )
        if acustica and h == "fluência":
            ultima = next(
                (
                    x
                    for x in reversed(acustica)
                    if x["tipo"] in ("conversa", "fluencia", "entrevista")
                ),
                None,
            )
            if ultima:
                exercicios.insert(
                    0,
                    f"Retomar {ultima['tipo']} no nível {ultima['nivel']} com fala espontânea de 15 a 30 s. Comparar pausas e articulação em condições iguais.",
                )
        if treino:
            exercicios.insert(
                0, f"Resolver {treino['item']} em {r['objetivo']} sem modelo."
            )
        return dict(
            etapa=etapa,
            cenario=tema,
            trilhas=cfg["trilhas"][tema],
            nivel=alvo,
            duracao=minutos,
            objetivo=f"{r['objetivo']} Foco em {h}.",
            competencias=[h],
            exercicios=exercicios,
            justificativa=f"{ponto} · {hp['evidencias']} evidências para {h}.",
            vocabulario=list(dict.fromkeys(fila[:2] + list(r["termos"]))),
            criterios=[*r["criterios"], f"Demonstrar {h} sem ajuda em outra tarefa."],
            se_dificil=f"Modelar {r['dialogo'][1]} e pedir outra versão com menos informação.",
            se_facil=f"{r['imprevisto']} {cfg['constraints'][(i + len(ultimas)) % 7]}",
        )

    inicio = 1 if cenario else 0
    proximas = [
        construir(inicio + i, n)
        for i, n in enumerate(("Recuperação", "Ampliação", "Transferência"))
    ]
    semana = dict(
        **proximas[0],
        meta_minutos=prefs.get("meta_minutos", 90),
        prioridade=foco,
        pratica=METODOS[foco],
        revisar=[h for h, r in skills.items() if r["total"] > r["acertos"]],
    )
    return dict(
        atual=construir(0, "Em curso") if cenario else None,
        proximas=proximas,
        semana=semana,
        mes=[
            construir(i, t)
            for i, t in enumerate(("Sondar", "Recuperar", "Transferir", "Reavaliar"))
        ],
        objetivos={
            h: dict(nivel=s["objetivo"], pendente=s["faltam"])
            for h, s in skills.items()
        },
        recuperacao=[
            f"Sem exemplo, usar {x['item']} em {proximas[0]['cenario']} e confirmar o sentido."
            for x in erros[:4]
        ],
        manutencao=[
            f"Reformular {i} em {proximas[-1]['cenario']}."
            for i in (fortes or recentes)[:4]
        ],
        avaliacoes=agenda(db, agora, skills, grupos),
        temas=dict(temas),
        estrategias=estrategias,
        continuidade=dict(ultima=ultima[2], estado=json.loads(ultima[3] or "{}"))
        if ultima
        else None,
        acustica=acustica,
        acertos_recentes=recentes,
        vencidos=fila,
    )
