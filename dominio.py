"""Regras locais e auditáveis. Não são uma conversão oficial de notas do CEFR."""

from collections import Counter, defaultdict
from datetime import datetime
import re
from json import loads as json_load
import unicodedata

from curso import METODOS, NIVEIS

ESCALA = ("Pré-A1", *NIVEIS)
FACETAS = {
    "compreensão oral": "compreensão oral",
    "expressão oral": "expressão oral",
    "interação espontânea": "expressão oral",
    "gramática": "gramática",
    "vocabulário ativo": "vocabulário",
    "vocabulário passivo": "vocabulário",
    "pronúncia": "pronúncia",
    "fluência": "fluência",
    "improvisação": "expressão oral",
    "argumentação": "expressão oral",
    "reformulação": "expressão oral",
    "autonomia comunicativa": "expressão oral",
    "leitura": "leitura",
    "escrita": "escrita",
}
PESOS = {
    "independente": 1,
    "hesitação": 0.85,
    "autocorreção": 0.8,
    "ajuda": 0.5,
    "explicação": 0.3,
    "parcial": 0.35,
    "erro": 0,
}
INCERTAS = ("insuficiente", "transcrição")
SEM_AJUDA = ("independente", "hesitação", "autocorreção")
FALHAS = ("erro", "parcial")
APOIO = ("ajuda", "explicação")
ALIAS = {
    "present perfect tense": "present perfect",
    "passado simples": "simple past",
    "th surdo": "θ",
    "voiceless th": "θ",
    "th sonoro": "ð",
    "voiced th": "ð",
    "since vs for": "since for",
    "for since": "since for",
    "do make": "make do",
    "much vs many": "much many",
    "make vs do": "make do",
    "r americano": "american r",
}


def chave(texto):
    nome = " ".join(
        re.findall(
            r"[\w’']+", unicodedata.normalize("NFC", texto.casefold()).replace("’", "'")
        )
    )
    return ALIAS.get(nome, nome) or texto.strip().casefold()


def taxa(a, b):
    return round(a / b, 3) if b else None


def seguinte(n):
    return ESCALA[min(6, ESCALA.index(n) + 1)] if n else "A1"


def observacoes(db, hoje):
    """Evidência legada não recebe retrospectivamente autonomia, retenção ou tarefa inédita."""
    registros = []
    vistos = defaultdict(set)
    estreia = {}
    for linha in db.execute("""SELECT d.*,c.nivel,c.independente,a.cenario,a.fim,o.dados
        FROM desempenho d JOIN aulas a ON a.id=d.aula
        LEFT JOIN competencias c USING(aula,habilidade,evento)
        LEFT JOIN observacoes o USING(aula,habilidade,evento)
        ORDER BY d.instante,d.rowid"""):
        r = dict(linha)
        detalhes = r.pop("dados")
        r.update(
            faceta=r["habilidade"],
            item=None,
            tarefa=r["evento"],
            pistas=0,
            confiabilidade=0.5,
            estrategia=None,
            gravidade=1,
            captura=None,
            cartao=None,
            modo="legado",
            transferencia=False,
            retencao=False,
            resultado="legado",
        )
        if detalhes:
            r.update(json_load(detalhes))
        t = datetime.fromisoformat(r["instante"])
        if t.tzinfo is None:
            t = t.replace(tzinfo=hoje.tzinfo)
        r["dias"] = max(0, (hoje - t).total_seconds() / 86400)
        if r["item"] and r["confiabilidade"] >= 0.75 and r["resultado"] in PESOS:
            k = r["faceta"], r["item"], r["nivel"]
            anteriores = vistos[k]
            r["transferencia"] = bool(
                r["transferencia"] and anteriores and r["cenario"] not in anteriores
            )
            r["retencao"] = (
                k in estreia
                and (t - estreia[k][0]).days >= 7
                and estreia[k][1] != r["aula"]
            )
            if r["retencao"]:
                r["estrategia_estudada"] = estreia.pop(k)[2]
            if r["resultado"] in SEM_AJUDA:
                estreia.setdefault(k, (t, r["aula"], r["estrategia"]))
            anteriores.add(r["cenario"])
        else:
            r["transferencia"] = False
        registros.append(r)
    return registros


def resumo_nivel(nivel, rows, habilidade=None):
    # Uma tarefa conta uma vez por sessão. A primeira tentativa impede inflar domínio com repetições.
    unicas = {}
    for r in rows:
        if r["nivel"] == nivel and r["dias"] <= 90 and r["resultado"] in PESOS:
            unicas.setdefault((r["aula"], r["tarefa"]), r)
    validas = list(unicas.values())
    if not validas:
        return None
    massa = credito = 0
    autonomas = []
    for r in validas:
        peso = 2 ** (-r["dias"] / 30) * r["confiabilidade"]
        massa += peso
        credito += peso * PESOS[r["resultado"]] / (1 + 0.25 * r["pistas"])
        if r["resultado"] in SEM_AJUDA and r["confiabilidade"] >= 0.75:
            autonomas.append(r)

    def contar(campo):
        return len({r[campo] for r in autonomas})

    sessoes, contextos, tarefas = map(contar, ("aula", "cenario", "tarefa"))
    score = credito / massa
    confianca = (
        min(1, massa / 6)
        * min(1, len({r["aula"] for r in validas}) / 3)
        * min(1, len({r["cenario"] for r in validas}) / 3)
    )
    requisitos = {
        "6 observações": len(validas) >= 6,
        "5 produções autônomas": len(autonomas) >= 5,
        "3 aulas": sessoes >= 3,
        "3 cenários": contextos >= 3,
        "5 tarefas diferentes": tarefas >= 5,
        "retenção após 7 dias": any(r["retencao"] for r in autonomas),
        "transferência inédita": any(r["transferencia"] for r in autonomas),
        "consistência mínima de 0,80": score >= 0.8,
        "confiança mínima de 0,60": confianca >= 0.6,
        "autonomia recente": any(r["dias"] <= 30 for r in autonomas),
    }
    facetas = {r["faceta"] for r in autonomas}
    if habilidade == "expressão oral":
        requisitos["produção e interação espontânea"] = (
            len(facetas) >= 2 and "interação espontânea" in facetas
        )
    elif habilidade == "vocabulário":
        requisitos["uso ativo e reconhecimento passivo"] = len(facetas) >= 2
    return dict(
        nivel=nivel,
        observacoes=len(validas),
        autonomas=len(autonomas),
        sessoes=sessoes,
        contextos=contextos,
        tarefas=tarefas,
        pontos=round(100 * score, 1),
        confianca=round(confianca, 3),
        faltam=[k for k, v in requisitos.items() if not v],
        evidencias=[[r["aula"], r["evento"]] for r in validas],
    )


def classificar(rows, anterior=None, habilidade=None):
    validas = [r for r in rows if r["resultado"] in PESOS]
    provas = [p for n in ESCALA if (p := resumo_nivel(n, validas, habilidade))]
    nivel = anterior
    candidatos = [p["nivel"] for p in provas if not p["faltam"]]
    if candidatos and (not nivel or ESCALA.index(candidatos[-1]) > ESCALA.index(nivel)):
        nivel = candidatos[-1]
    recentes = [r for r in validas if r["nivel"] == nivel and r["dias"] <= 30]
    verificar = bool(nivel and not recentes)
    # Regressão somente com reconfirmação deliberada e domínio recente da faixa imediatamente inferior.
    if nivel and nivel == anterior:
        exames = defaultdict(list)
        for r in recentes:
            if (
                r["modo"] == "reavaliacao"
                and r["confiabilidade"] >= 0.75
                and not r["pistas"]
            ):
                exames[r["aula"]].append(r)
        fracas = [
            s
            for s in exames.values()
            if len({r["tarefa"] for r in s}) >= 2
            and all(r["resultado"] in FALHAS for r in s)
        ]
        if len(fracas) >= 3 and len({s[0]["cenario"] for s in fracas}) >= 3:
            verificar = True
            i = ESCALA.index(nivel)
            if (
                i
                and ESCALA[i - 1] in candidatos
                and nivel not in candidatos
                and all(r["resultado"] not in SEM_AJUDA for r in recentes)
            ):
                nivel = ESCALA[i - 1]
    altas = [
        p for p in provas if not nivel or ESCALA.index(p["nivel"]) > ESCALA.index(nivel)
    ]
    desenvolvendo = next(
        (
            p["nivel"]
            for p in reversed(altas)
            if p["sessoes"] >= 2 and p["autonomas"] >= 2 and p["pontos"] >= 60
        ),
        None,
    )
    provisorio = next(
        (p["nivel"] for p in reversed(altas) if p["autonomas"] and p["pontos"] >= 50),
        None,
    )
    if not validas:
        legado = [
            r
            for r in rows
            if r["nivel"] in ESCALA
            and r["independente"]
            and r["acertos"] == r["total"] > 0
            and r["dias"] <= 90
            and r["resultado"] == "legado"
        ]
        if legado:
            provisorio = max((r["nivel"] for r in legado), key=ESCALA.index)
    if provisorio == desenvolvendo:
        provisorio = None
    alvo = (
        nivel
        or desenvolvendo
        or provisorio
        or (validas[-1]["nivel"] if validas and validas[-1]["dias"] <= 90 else None)
    )
    medicao = next((p for p in provas if p["nivel"] == alvo), {})
    consolidado = bool(nivel and nivel in candidatos and not verificar)
    objetivo = seguinte(nivel) if consolidado else alvo or "A1"
    falta = next(
        (p["faltam"] for p in provas if p["nivel"] == objetivo), ["sondar sem ajuda"]
    )
    return dict(
        nivel=nivel,
        consolidado=nivel,
        em_desenvolvimento=desenvolvendo,
        provisorio=provisorio,
        reavaliar=verificar,
        nivel_medido=alvo,
        pontos=medicao.get("pontos"),
        confianca=medicao.get("confianca"),
        evidencias=len(validas),
        registros_anteriores=sum(r["resultado"] == "legado" for r in rows),
        ultima_avaliacao=validas[-1]["instante"] if validas else None,
        sondagem=provas,
        objetivo=objetivo,
        faltam=falta,
        situacao="CINZA" if not validas else "VERDE" if consolidado else "AMARELO",
    )


def ciclos(rows, agenda):
    itens = defaultdict(list)
    for r in rows:
        if r["item"] and r["resultado"] in PESOS and r["confiabilidade"] >= 0.75:
            itens[r["habilidade"], r["item"]].append(r)
    saida = []
    for (h, item), serie in itens.items():
        erros = [r for r in serie if r["resultado"] in FALHAS]
        recuperadas = []
        acertos = []
        estado = "em aprendizagem"
        for r in serie:
            if r["resultado"] in FALHAS:
                estado = (
                    "reincidente"
                    if estado in ("consolidada", "dominada", "reincidente")
                    else ("identificada" if r == erros[0] else "em aprendizagem")
                )
                recuperadas = []
                acertos = []
            else:
                acertos.append(r)
                if r["resultado"] in SEM_AJUDA:
                    recuperadas.append(r)
                if len({x["aula"] for x in recuperadas}) >= 3 and any(
                    x["retencao"] for x in recuperadas
                ):
                    estado = (
                        "dominada"
                        if any(x["transferencia"] for x in recuperadas)
                        and len({x["cenario"] for x in recuperadas}) >= 3
                        else "consolidada"
                    )
                elif erros:
                    estado = "em recuperação" if recuperadas else "em aprendizagem"
        testes = [r for r in serie if r["retencao"]]
        cartao = next((r["cartao"] for r in reversed(serie) if r["cartao"]), None)
        gravidade = erros[-1]["gravidade"] if erros else 0
        prioridade = (
            0
            if estado in ("dominada", "consolidada")
            else (
                gravidade
                * sum(2 ** (-r["dias"] / 30) for r in erros)
                * (2 if estado == "reincidente" else 1)
                / (1 + len(recuperadas))
            )
        )
        saida.append(
            dict(
                habilidade=h,
                item=item,
                estado=estado,
                primeira=serie[0]["instante"],
                primeiro_erro=erros[0]["instante"] if erros else None,
                ultima=serie[-1]["instante"],
                ultimo_erro=erros[-1]["instante"] if erros else None,
                frequencia=len(erros),
                contextos=sorted({r["cenario"] for r in serie}),
                gravidade=gravidade,
                acertos_posteriores=len(acertos),
                recuperacoes_independentes=len(recuperadas),
                retencao=taxa(
                    sum(r["resultado"] in SEM_AJUDA for r in testes), len(testes)
                ),
                testes=len(testes),
                revisao=agenda.get(cartao),
                cartao=cartao,
                prioridade=round(prioridade, 3),
                evidencias=[[r["aula"], r["evento"]] for r in serie],
            )
        )
    return sorted(saida, key=lambda r: -r["prioridade"])


def perfil(rows, anteriores, agenda):
    grupos = ciclos(rows, agenda)
    dados = {}
    for h in METODOS:
        serie = [r for r in rows if r["habilidade"] == h]
        d = classificar(serie, anteriores.get(h), h)
        itens = [x for x in grupos if x["habilidade"] == h]
        d["dominadas"] = [
            x["item"] for x in itens if x["estado"] in ("dominada", "consolidada")
        ]
        d["aprendendo"] = [x["item"] for x in itens if x["item"] not in d["dominadas"]]
        d["prioridades"] = [x["item"] for x in itens if x["prioridade"] > 0]
        if d["prioridades"] and d["situacao"] != "VERDE":
            d["situacao"] = "VERMELHO"
        dados[h] = d
    return dados, grupos


def taxas(rows):
    c = Counter(r["resultado"] for r in rows if r["resultado"] in PESOS)
    n = c.total()
    return dict(
        total=n,
        resultados=dict(c),
        independentes=taxa(c["independente"], n),
        assistidas=taxa(sum(c[x] for x in APOIO), n),
        autocorrecoes=taxa(c["autocorreção"], n),
        evidencias=[
            [r["aula"], r["habilidade"], r["evento"]]
            for r in rows
            if r["resultado"] in PESOS
        ],
    )


def periodos(rows):
    resultado = {}
    for n in (7, 30, 90):
        pares = [
            [
                r
                for r in rows
                if i * n <= r["dias"] < (i + 1) * n and r["resultado"] in PESOS
            ]
            for i in (0, 1)
        ]

        def agrupar(lote):
            g = defaultdict(list)
            for r in lote:
                g[r["faceta"], r["nivel"], r["modalidade"], r["estrategia"]].append(r)
            return g

        a, b = map(agrupar, pares)
        resultado[str(n)] = dict(
            atual=taxas(pares[0]),
            anterior=taxas(pares[1]),
            comparaveis=[
                dict(grupo=k, atual=taxas(a[k]), anterior=taxas(b[k]))
                for k in sorted(a.keys() & b.keys())
            ],
        )
    return resultado
