"""Memória local de um aluno. As datas persistidas são UTC."""

import json
from uuid import uuid4
from filelock import FileLock
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal

from fsrs import Card, Rating, Scheduler
from pydantic import Field

from curso import CENARIOS, DURACOES, METODOS, NIVEIS, roteiro

PASTA = Path(__file__).resolve().parent / "data"
NIVEL = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
Texto = Annotated[str, Field(min_length=1, max_length=1200, pattern=r"\S")]
ESQUEMA = """
CREATE TABLE IF NOT EXISTS aulas (
    id INTEGER PRIMARY KEY, cenario TEXT NOT NULL, inicio TEXT NOT NULL,
    etapa INTEGER DEFAULT 1 CHECK(etapa BETWEEN 1 AND 7),
    ponto TEXT DEFAULT '', fim TEXT, resumo TEXT, plano TEXT, nivel TEXT,
    acertos INTEGER, perguntas INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS unica_aberta ON aulas((1)) WHERE fim IS NULL;
CREATE TABLE IF NOT EXISTS cartoes (
    id INTEGER PRIMARY KEY, chave TEXT UNIQUE, ingles TEXT, portugues TEXT,
    estado TEXT, vencimento TEXT, criado_na INTEGER REFERENCES aulas,
    ultima_nota INTEGER
);
CREATE TABLE IF NOT EXISTS revisoes (
    id INTEGER PRIMARY KEY, cartao INTEGER REFERENCES cartoes,
    aula INTEGER REFERENCES aulas, nota INTEGER, instante TEXT, log TEXT
);
CREATE TABLE IF NOT EXISTS erros (
    id INTEGER PRIMARY KEY, aula INTEGER REFERENCES aulas, categoria TEXT,
    padrao TEXT, tentativa TEXT, correcao TEXT
);
CREATE TABLE IF NOT EXISTS preferencias (chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS atividade (aula INTEGER REFERENCES aulas, evento TEXT, instante TEXT, segundos INTEGER, PRIMARY KEY(aula,evento));
CREATE TABLE IF NOT EXISTS competencias (aula INTEGER REFERENCES aulas, habilidade TEXT, evento TEXT, nivel TEXT, independente INTEGER, PRIMARY KEY(aula,habilidade,evento));
CREATE TABLE IF NOT EXISTS reservas (aula INTEGER REFERENCES aulas, motivo TEXT, token TEXT UNIQUE, inicio TEXT, origem TEXT, parecer TEXT, PRIMARY KEY(aula,motivo));
CREATE UNIQUE INDEX IF NOT EXISTS uma_reserva ON reservas((1)) WHERE origem IS NULL;
CREATE TABLE IF NOT EXISTS retornos (erro INTEGER REFERENCES erros, aula INTEGER REFERENCES aulas, evento TEXT, tentativa TEXT, transferencia TEXT, resultado TEXT, PRIMARY KEY(aula,evento));
CREATE TABLE IF NOT EXISTS catalogo (cenario TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS sessoes (
    aula INTEGER PRIMARY KEY REFERENCES aulas, plano TEXT NOT NULL, estado TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS eventos (
    aula INTEGER REFERENCES aulas, tipo TEXT NOT NULL, chave TEXT NOT NULL,
    resposta TEXT NOT NULL, PRIMARY KEY(aula,tipo,chave)
);
CREATE TABLE IF NOT EXISTS desempenho (
    aula INTEGER REFERENCES aulas, habilidade TEXT NOT NULL, evento TEXT NOT NULL,
    acertos INTEGER NOT NULL, total INTEGER NOT NULL, evidencia TEXT NOT NULL, instante TEXT NOT NULL,
    PRIMARY KEY (aula,habilidade,evento)
);
CREATE TABLE IF NOT EXISTS amostras (
    aula INTEGER REFERENCES aulas, captura TEXT PRIMARY KEY, referencia TEXT NOT NULL,
    metricas TEXT NOT NULL, instante TEXT NOT NULL
);
"""


def agora():
    return datetime.now(UTC)


def iso(data):
    return data.isoformat(timespec="microseconds")


def conferir(db):
    if (
        db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError(
            "Falha de integridade SQLite. Preserve o original e verifique um backup."
        )
    if db.execute("PRAGMA user_version").fetchone()[0] > 2:
        raise ValueError("Banco de versão mais recente.")
    for tabela, campos in {
        "aulas": {
            "id",
            "cenario",
            "inicio",
            "ponto",
            "fim",
            "etapa",
            "plano",
            "nivel",
            "perguntas",
            "acertos",
            "resumo",
        },
        "cartoes": {
            "id",
            "ingles",
            "portugues",
            "chave",
            "estado",
            "vencimento",
            "criado_na",
            "ultima_nota",
        },
        "revisoes": {"id", "cartao", "aula", "nota", "instante", "log"},
        "erros": {"id", "aula", "categoria", "padrao", "tentativa", "correcao"},
    }.items():
        if not campos <= {r[1] for r in db.execute(f"PRAGMA table_info({tabela})")}:
            raise ValueError("Esquema incompatível com TeacherEN.")
    for (card,) in db.execute("SELECT estado FROM cartoes"):
        Card.from_json(card)


def copiar(origem, destino):
    with closing(
        sqlite3.connect(origem.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        conferir(db)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.touch(exist_ok=False)
        try:
            with closing(sqlite3.connect(destino)) as copia:
                db.backup(copia)
                conferir(copia)
        except BaseException:
            destino.unlink(missing_ok=True)
            raise
    return destino


def restaurar(arquivo, destino):
    """Recupere em outro arquivo. Nunca substitua a memória existente."""
    return copiar(Path(arquivo), Path(destino))


def migrar(db):
    antiga = db.execute("SELECT 1 FROM sqlite_master WHERE type='table'").fetchone()
    if antiga:
        conferir(db)
        backup()
    if db.execute("PRAGMA user_version").fetchone()[0] > 2:
        raise ValueError("Versão mais recente")
    with db:
        db.execute("BEGIN IMMEDIATE")
        for instrucao in ESQUEMA.split(";"):
            if instrucao.strip():
                db.execute(instrucao)
        db.executemany(
            "INSERT OR IGNORE INTO catalogo VALUES(?)", [(c,) for c in CENARIOS]
        )
        conferir(db)
        db.execute("PRAGMA user_version=2")


@contextmanager
def banco():
    PASTA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(PASTA / "teacheren.sqlite3", timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with FileLock(str(PASTA / "migracao.lock"), timeout=20):
            if db.execute("PRAGMA user_version").fetchone()[0] != 2:
                migrar(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def aberta(db, aula):
    linha = db.execute(
        "SELECT * FROM aulas WHERE fim IS NULL AND id=?", (aula,)
    ).fetchone()
    if not linha:
        raise ValueError("Aula inexistente ou encerrada. Consulte o progresso.")
    return linha


def linhas(db, sql, *params):
    return [dict(row) for row in db.execute(sql, params)]


def _anterior(db, aula, tipo, chave):
    linha = db.execute(
        "SELECT resposta FROM eventos WHERE aula=? AND tipo=? AND chave=?",
        (aula, tipo, chave),
    ).fetchone()
    return json.loads(linha[0]) if linha else None


def _salvar(db, aula, tipo, chave, resultado):
    if chave:
        db.execute(
            "INSERT INTO eventos VALUES(?,?,?,?)",
            (aula, tipo, chave, json.dumps(resultado)),
        )
    return resultado


def desempenho(
    aula: int,
    habilidade: Literal[
        "compreensão oral",
        "expressão oral",
        "pronúncia",
        "gramática",
        "vocabulário",
        "fluência",
        "leitura",
        "escrita",
    ],
    evento: Texto,
    acertos: int,
    total: int,
    evidencia: Texto,
    captura: str | None = None,
    nivel: NIVEL | None = None,
    independente: bool = False,
) -> dict[str, Any]:
    """Guarde uma tarefa observada por chave estável. Para pronúncia, exija captura acústica salva. Não atribua notas de fonema."""
    if habilidade not in METODOS or total <= 0 or not 0 <= acertos <= total:
        raise ValueError("Habilidade ou contagem inválida.")
    with banco() as db:
        aberta(db, aula)
        if habilidade == "fluência":
            from pronuncia import ritmo

            grupo = db.execute(
                "SELECT referencia FROM amostras WHERE aula=? AND captura=?",
                (aula, captura),
            ).fetchone()
            if (
                not grupo
                or ":" in grupo[0]
                or "palavras_por_minuto_estimadas"
                not in ritmo(
                    [
                        json.loads(r[0])
                        for r in db.execute(
                            "SELECT metricas FROM amostras WHERE aula=? AND referencia=?",
                            (aula, grupo[0]),
                        )
                    ]
                )
            ):
                raise ValueError("Fluência sem amostra espontânea suficiente.")
        if habilidade == "pronúncia":
            dado = db.execute(
                "SELECT metricas FROM amostras WHERE aula=? AND captura=?",
                (aula, captura),
            ).fetchone()
            if not dado or not json.loads(dado[0]).get("fonemas"):
                raise ValueError("Sem alinhamento acústico utilizável.")
        cur = db.execute(
            """INSERT INTO desempenho VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(aula,habilidade,evento) DO NOTHING""",
            (aula, habilidade, evento, acertos, total, evidencia, iso(agora())),
        )
        if cur.rowcount and nivel:
            db.execute(
                "INSERT INTO competencias VALUES(?,?,?,?,?)",
                (aula, habilidade, evento, nivel, int(independente)),
            )
        return {"registrado": bool(cur.rowcount), "evento": evento}


# Incorpora escuta de versões antigas sem copiar nem alterar os registros originais.
MEDIDAS = """
WITH medidas AS (
 SELECT aula, habilidade, acertos, total, evidencia, instante FROM desempenho
 UNION ALL
 SELECT id, 'compreensão oral', acertos, perguntas, 'Escuta no resumo anterior', fim
 FROM aulas WHERE fim IS NOT NULL AND perguntas>0 AND acertos BETWEEN 0 AND perguntas
 AND NOT EXISTS (SELECT 1 FROM desempenho d WHERE d.aula=aulas.id AND d.habilidade='compreensão oral')
)
"""


def _progressao(db, nivel):
    # A promoção continua exigindo avaliação humana/pedagógica do contexto e da autonomia.
    registros = linhas(
        db,
        """SELECT DISTINCT a.cenario, c.habilidade FROM competencias c
        JOIN desempenho d USING(aula,habilidade,evento) JOIN aulas a ON a.id=c.aula
        WHERE c.independente AND d.acertos=d.total AND c.nivel=? AND a.fim IS NOT NULL""",
        nivel,
    )
    contextos = sorted({x["cenario"] for x in registros})
    elegiveis = [
        h
        for h in METODOS
        if len({r["cenario"] for r in registros if r["habilidade"] == h}) >= 2
    ]
    seguinte = NIVEIS[NIVEIS.index(nivel) + 1] if nivel in NIVEIS[:-1] else None
    return {
        "nivel_de_trabalho": nivel,
        "contextos_com_acerto_integral": contextos,
        "sondar_nivel": seguinte if elegiveis else None,
        "habilidades_para_sondar": elegiveis,
        "criterio": "Verificar autonomia em dois cenários. Um acerto com ajuda não demonstra domínio.",
    }


def _habilidades(db):
    dados = {}
    for habilidade in METODOS:
        recentes = linhas(
            db,
            MEDIDAS
            + """SELECT aula,acertos,total,evidencia FROM medidas
            WHERE habilidade=? ORDER BY instante DESC LIMIT 10""",
            habilidade,
        )
        provas = linhas(
            db,
            """SELECT c.nivel, count(DISTINCT a.cenario) contextos, max(d.instante) data
            FROM competencias c JOIN desempenho d USING(aula,habilidade,evento) JOIN aulas a ON a.id=c.aula
            WHERE c.habilidade=? AND c.independente AND d.acertos=d.total GROUP BY c.nivel ORDER BY data DESC""",
            habilidade,
        )
        dados[habilidade] = {
            "nivel": next((r["nivel"] for r in provas if r["contextos"] >= 2), None),
            "sondagem": provas,
            "acertos": sum(r["acertos"] for r in recentes),
            "total": sum(r["total"] for r in recentes),
            "recentes": recentes[:3],
        }
    return dados


def _semana(db, dias=7):
    limite = iso(agora() - timedelta(days=dias))
    return {
        "desde_utc": limite,
        "aulas": linhas(
            db,
            "SELECT cenario,nivel,plano FROM aulas WHERE fim>=? ORDER BY fim DESC",
            limite,
        ),
        "habilidades": linhas(
            db,
            MEDIDAS
            + "SELECT habilidade,sum(acertos) AS acertos,sum(total) AS total FROM medidas WHERE instante>=? GROUP BY habilidade",
            limite,
        ),
        "revisoes": linhas(
            db,
            "SELECT nota,count(*) AS quantidade FROM revisoes WHERE instante>=? GROUP BY nota",
            limite,
        ),
        "padroes": linhas(
            db,
            "SELECT padrao,count(*) AS vezes FROM erros JOIN aulas ON aulas.id=erros.aula WHERE fim>=? GROUP BY padrao ORDER BY vezes DESC LIMIT 5",
            limite,
        ),
    }


def _estrategia(db):
    habilidades = _habilidades(db)
    taxas = {
        k: v["acertos"] / v["total"]
        for k, v in habilidades.items()
        if v["total"] and v["acertos"] < v["total"]
    }
    if taxas:
        foco = min(taxas, key=taxas.get)
    elif db.execute(
        "SELECT 1 FROM cartoes WHERE vencimento<=?", (iso(agora()),)
    ).fetchone():
        foco = "vocabulário"
    else:
        erro = db.execute(
            "SELECT categoria FROM erros GROUP BY categoria ORDER BY count(*) DESC,max(id) DESC LIMIT 1"
        ).fetchone()
        foco = {
            "gramática": "gramática",
            "léxico": "vocabulário",
            "escuta": "compreensão oral",
        }.get(erro[0] if erro else None, "expressão oral")
    return {
        "foco": foco,
        "metodo": METODOS[foco],
        "evidencias": habilidades[foco]["recentes"],
    }


def progresso() -> dict[str, Any]:
    """Consulte nível, plano, aula aberta, evolução oral, erros e cartões para revisão."""
    with banco() as db:
        atual = db.execute("SELECT * FROM aulas WHERE fim IS NULL").fetchone()
        historico = linhas(
            db,
            """SELECT id, cenario, fim, nivel, resumo, plano, acertos, perguntas
            FROM aulas WHERE fim IS NOT NULL ORDER BY id DESC LIMIT 10""",
        )
        hoje = iso(agora())
        return {
            "nivel": historico[0]["nivel"] if historico else "A1 provisório",
            "cenarios": list(CENARIOS),
            "habilidades": _habilidades(db),
            "semana": _semana(db),
            "preferencias": _prefs(db),
            "tempo_estudado_s": db.execute(
                "SELECT sum(segundos) FROM atividade"
            ).fetchone()[0],
            "planos": _planos(db),
            "pendentes_correcao": linhas(
                db,
                """SELECT e.* FROM erros e
                WHERE COALESCE((SELECT resultado FROM retornos WHERE erro=e.id ORDER BY rowid DESC LIMIT 1),'rever')!='independente'
                ORDER BY e.id DESC LIMIT 8""",
            ),
            "retornos": linhas(
                db, "SELECT * FROM retornos ORDER BY rowid DESC LIMIT 5"
            ),
            "sugestao": _estrategia(db),
            "progressao": _progressao(db, historico[0]["nivel"] if historico else "A1"),
            "ultimas_analises": linhas(
                db,
                "SELECT referencia,captura,instante FROM amostras ORDER BY instante DESC LIMIT 5",
            ),
            "aula_atual": dict(atual) if atual else None,
            "ultimas_aulas": historico,
            "dificuldades": linhas(
                db,
                """SELECT categoria, padrao, count(*) AS ocorrencias,
                max(id) AS mais_recente FROM erros GROUP BY categoria, padrao
                ORDER BY ocorrencias DESC, mais_recente DESC LIMIT 10""",
            ),
            "exemplos_recentes": linhas(
                db, "SELECT * FROM erros ORDER BY id DESC LIMIT 5"
            ),
            "vocabulario": dict(
                db.execute(
                    """SELECT count(*) AS total,
                count(CASE WHEN ultima_nota>=3 THEN 1 END) AS acertados_na_ultima,
                count(CASE WHEN ultima_nota=1 THEN 1 END) AS esquecidos,
                count(CASE WHEN vencimento<=? THEN 1 END) AS pendentes,
                min(vencimento) AS primeira_revisao_utc FROM cartoes""",
                    (hoje,),
                ).fetchone()
            ),
            "esquecidos": linhas(
                db,
                """SELECT id, ingles, portugues, vencimento FROM cartoes
                WHERE ultima_nota=1 ORDER BY vencimento LIMIT 10""",
            ),
            "fila": linhas(
                db,
                """SELECT id, ingles, portugues, vencimento, ultima_nota
                FROM cartoes WHERE vencimento<=? ORDER BY vencimento, id LIMIT 15""",
                hoje,
            ),
        }


def iniciar(
    cenario: str | None = None,
    minutos: Literal[5, 15, 30, 45, 60] = 30,
    modo: Literal["aula", "nivelamento", "semanal", "mensal", "livre"] = "aula",
) -> dict[str, Any]:
    """Abra ou retome a única aula ativa. Sem cenário, alterne a partir de cotidiano."""
    with banco() as db:
        atual = db.execute("SELECT * FROM aulas WHERE fim IS NULL").fetchone()
        if atual and cenario and cenario != atual["cenario"]:
            raise ValueError(
                "Há uma aula em andamento. Retome ou encerre antes de trocar."
            )
        if minutos not in DURACOES:
            raise ValueError("Duração inválida.")
        if not atual:
            if cenario is None:
                ultima = db.execute(
                    "SELECT cenario FROM aulas ORDER BY id DESC LIMIT 1"
                ).fetchone()
                pos = list(CENARIOS).index(ultima[0]) + 1 if ultima else 0
                cenario = list(CENARIOS)[pos % len(CENARIOS)]
            if cenario not in CENARIOS:
                raise ValueError(f"Escolha entre {', '.join(CENARIOS)}.")
            aula = db.execute(
                "INSERT INTO aulas(cenario,inicio) VALUES(?,?)", (cenario, iso(agora()))
            ).lastrowid
            atual = aberta(db, aula)
        aula = atual["id"]
        sessao = db.execute(
            "SELECT plano,estado FROM sessoes WHERE aula=?", (aula,)
        ).fetchone()
        if not sessao:
            anterior = db.execute(
                "SELECT nivel FROM aulas WHERE fim IS NOT NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
            rodada = db.execute(
                "SELECT count(*) FROM aulas WHERE cenario=? AND fim IS NOT NULL",
                (atual["cenario"],),
            ).fetchone()[0]
            plano = roteiro(
                atual["cenario"], 1, minutos, rodada, anterior[0] if anterior else "A1"
            )
            estrategia = _estrategia(db)
            nivel_foco = _habilidades(db)[estrategia["foco"]]["nivel"]
            if nivel_foco:
                plano = roteiro(atual["cenario"], 1, minutos, rodada, nivel_foco)
            plano.update(estrategia, modo=modo, planos=_planos(db))
            if anterior:
                # Troque parte do tempo de aquecimento pelo foco prioritário, sem mudar a duração.
                destino = {
                    "compreensão oral": 4,
                    "expressão oral": 3,
                    "pronúncia": 4,
                    "gramática": 1,
                    "vocabulário": 2,
                    "fluência": 3,
                    "leitura": 5,
                    "escrita": 5,
                }[estrategia["foco"]]
                if estrategia["evidencias"]:
                    seg = plano["segundos_por_etapa"]
                    extra = min(seg[0] // 3, 60)
                    seg[0] -= extra
                    seg[destino] += extra
                    plano["etapas"] = [
                        (nome, s / 60) for (nome, _), s in zip(plano["etapas"], seg)
                    ]
            if modo == "mensal":
                plano.update(
                    balanco=_semana(db, 30),
                    metodo="Avaliar competências em situações inéditas sem pistas",
                )
            if modo == "semanal":
                plano.update(
                    balanco=_semana(db),
                    metodo="Recuperar erros e vocabulário da semana em outro contexto",
                )
            if modo == "nivelamento" or not anterior:
                plano["protocolo"] = METODOS
                plano.update(
                    metodo="Sondagem progressiva sem pistas",
                    sondagem={
                        nivel: roteiro(atual["cenario"], 1, nivel=nivel)["desafio"]
                        for nivel in NIVEIS
                    },
                )
            if modo == "livre":
                plano["metodo"] = "Conversação livre com reformulação ao final"
            db.execute(
                "INSERT INTO sessoes(aula,plano) VALUES(?,?)", (aula, json.dumps(plano))
            )
            estado = {}
        else:
            plano, estado = map(json.loads, sessao)
        plano.update(
            aula=aula,
            inicio=atual["inicio"],
            etapa_atual=atual["etapa"],
            ponto=atual["ponto"],
            estado=estado,
            preferencias=_prefs(db),
            pareceres=linhas(
                db, "SELECT motivo,origem,parecer FROM reservas WHERE aula=?", aula
            ),
        )
        plano["minutos_previstos"] = (
            sum(plano["segundos_por_etapa"][: atual["etapa"]]) / 60
        )
        return plano


def marcar_etapa(
    aula: int,
    etapa: Annotated[int, Field(ge=1, le=7)],
    ponto: Texto,
    pergunta: Texto | None = None,
    turno: int | None = None,
    placar: str | None = None,
    preferencias: str | None = None,
    orientacao: Texto | None = None,
    pausada: bool | None = None,
    exercicio: Texto | None = None,
    ultimo_turno: Texto | None = None,
    proxima: Texto | None = None,
    segundos_ativos: Annotated[int, Field(ge=1, le=3600)] | None = None,
    evento: Texto | None = None,
) -> dict[str, Any]:
    """Salve a etapa que começa e uma nota curta para retomar depois."""
    with banco() as db:
        aberta(db, aula)
        if evento and (feito := _anterior(db, aula, "etapa", evento)):
            return feito
        if segundos_ativos is not None:
            if not evento or not 1 <= segundos_ativos <= 3600:
                raise ValueError("Tempo medido exige evento único.")
            db.execute(
                "INSERT INTO atividade VALUES(?,?,?,?)",
                (aula, evento, iso(agora()), segundos_ativos),
            )
        row = db.execute("SELECT estado FROM sessoes WHERE aula=?", (aula,)).fetchone()
        if row:
            estado = json.loads(row[0])
            if pausada and (timer := estado.pop("relogio", None)):
                _salvar(
                    db,
                    aula,
                    "relogio",
                    timer["evento"],
                    {"registrado": False, "segundos": None},
                )
            if turno is not None and turno < estado.get("turno", 0):
                raise ValueError("Turno antigo.")
            campos = dict(
                pergunta=pergunta,
                exercicio=exercicio,
                ultimo_turno=ultimo_turno,
                proxima=proxima,
                turno=turno,
                placar=placar,
                preferencias=preferencias,
                orientacao=orientacao,
                pausada=pausada,
            )
            estado.update({k: v for k, v in campos.items() if v is not None})
            db.execute(
                "UPDATE sessoes SET estado=? WHERE aula=?", (json.dumps(estado), aula)
            )
        db.execute(
            "UPDATE aulas SET etapa=?, ponto=? WHERE id=?", (etapa, ponto.strip(), aula)
        )
        return _salvar(
            db, aula, "etapa", evento, {"etapa": etapa, "agora_utc": iso(agora())}
        )


def vocabulario(aula: int, ingles: Texto, portugues: Texto) -> dict[str, Any]:
    """Inclua uma expressão já ensinada. Repetir a expressão preserva o agendamento FSRS."""
    chave = " ".join(ingles.casefold().replace("’", "'").split())
    with banco() as db:
        aberta(db, aula)
        anterior = db.execute(
            "SELECT id, portugues FROM cartoes WHERE chave=?", (chave,)
        ).fetchone()
        if anterior:
            return {
                "cartao": anterior["id"],
                "novo": False,
                "portugues": anterior["portugues"],
            }
        agora_utc = agora()
        numero = db.execute(
            """INSERT INTO cartoes(chave, ingles, portugues, criado_na)
            VALUES(?,?,?,?)""",
            (chave, ingles.strip(), portugues.strip(), aula),
        ).lastrowid
        card = Card(card_id=numero, due=agora_utc)
        db.execute(
            "UPDATE cartoes SET estado=?, vencimento=? WHERE id=?",
            (card.to_json(), iso(card.due), numero),
        )
        return {"cartao": numero, "novo": True, "portugues": portugues}


def revisar(
    aula: int, cartao: int, nota: Literal[1, 2, 3, 4], evento: Texto | None = None
) -> dict[str, Any]:
    """Registre uma tentativa vencida. 1 esqueceu, 2 difícil, 3 bom, 4 fácil."""
    with banco() as db:
        if registrado := _anterior(db, aula, "revisar", evento):
            return registrado
        aberta(db, aula)
        linha = db.execute(
            "SELECT estado FROM cartoes WHERE id=?", (cartao,)
        ).fetchone()
        if not linha:
            raise ValueError("Cartão desconhecido.")
        card = Card.from_json(linha[0])
        instante = agora()
        if card.due > instante:
            raise ValueError(f"Já agendado para {iso(card.due)}.")
        atualizado, log = Scheduler().review_card(card, Rating(nota), instante)
        db.execute(
            """UPDATE cartoes SET estado=?, vencimento=?, ultima_nota=? WHERE id=?""",
            (atualizado.to_json(), iso(atualizado.due), nota, cartao),
        )
        db.execute(
            "INSERT INTO revisoes(cartao,aula,nota,instante,log) VALUES(?,?,?,?,?)",
            (cartao, aula, nota, iso(instante), log.to_json()),
        )
        return _salvar(
            db,
            aula,
            "revisar",
            evento,
            {"cartao": cartao, "proxima_utc": iso(atualizado.due)},
        )


def registrar_erro(
    aula: int,
    categoria: Literal[
        "gramática", "léxico", "escuta", "registro", "pronúncia", "fluência"
    ],
    padrao: Texto,
    tentativa: Texto,
    correcao: Texto,
    evento: Texto | None = None,
) -> dict[str, Any]:
    """Guarde um erro confirmado, com rótulo estável para contar reincidências."""
    with banco() as db:
        if registrado := _anterior(db, aula, "registrar_erro", evento):
            return registrado
        aberta(db, aula)
        erro = db.execute(
            """INSERT INTO erros(aula,categoria,padrao,tentativa,correcao)
            VALUES(?,?,?,?,?)""",
            (aula, categoria, padrao.strip().casefold(), tentativa, correcao),
        )
        return _salvar(db, aula, "registrar_erro", evento, {"erro": erro.lastrowid})


def backup() -> dict[str, Any]:
    """Faça uma cópia consistente do SQLite na pasta privada de backups."""
    origem = PASTA / "teacheren.sqlite3"
    if not origem.exists():
        return {"aviso": "Sem histórico para copiar"}
    destino = (
        PASTA
        / "backups"
        / (agora().strftime("%Y%m%dT%H%M%S%fZ-") + uuid4().hex[:8] + ".sqlite3")
    )
    return {"arquivo": str(copiar(origem, destino))}


def encerrar(
    aula: int,
    resumo: Texto,
    plano: Texto,
    nivel: NIVEL,
    acertos: int | None = None,
    perguntas: int | None = None,
) -> dict[str, Any]:
    """Feche com nível de trabalho, resumo e plano. Só conte perguntas de áudio ouvido."""
    if (acertos, perguntas) != (None, None) and (
        acertos is None
        or perguntas is None
        or not 0 <= acertos <= perguntas
        or perguntas < 1
    ):
        raise ValueError("Informe o par acertos e perguntas válido ou omita ambos.")
    with banco() as db:
        aberta(db, aula)
        if (
            perguntas is not None
            and not db.execute(
                "SELECT 1 FROM desempenho WHERE aula=? AND habilidade='compreensão oral'",
                (aula,),
            ).fetchone()
        ):
            db.execute(
                "INSERT INTO desempenho VALUES(?,?,?,?,?,?,?)",
                (
                    aula,
                    "compreensão oral",
                    "balanço",
                    acertos,
                    perguntas,
                    "Perguntas de áudio na aula",
                    iso(agora()),
                ),
            )
        db.execute(
            "UPDATE reservas SET origem='cancelada' WHERE aula=? AND origem IS NULL",
            (aula,),
        )
        db.execute(
            """UPDATE aulas SET fim=?, resumo=?, plano=?, nivel=?, acertos=?, perguntas=?
            WHERE id=?""",
            (iso(agora()), resumo, plano, nivel, acertos, perguntas, aula),
        )
    resultado = {"aula": aula, "encerrada": True, "nivel": nivel}
    try:
        resultado.update(backup())
    except (OSError, sqlite3.Error, ValueError) as exc:
        resultado["aviso"] = f"Aula salva. Repita o backup. {exc}"
    return resultado


def _prefs(db):
    return {
        k: json.loads(v) for k, v in db.execute("SELECT chave,valor FROM preferencias")
    }


def preferencias(
    voz: Literal["Jenny", "Guy", "Aria", "Andrew", "Ava"] | None = None,
    velocidade: Annotated[int, Field(ge=-40, le=40)] | None = None,
    motor: Literal["auto", "local", "Piper", "Windows"] | None = None,
    meta_minutos: Annotated[int, Field(ge=5, le=1000)] | None = None,
    legendas: bool | None = None,
) -> dict[str, Any]:
    """Consulte ou altere preferências. Não persiste consentimento de captura."""
    campos = locals().copy()
    with banco() as db:
        db.executemany(
            "INSERT OR REPLACE INTO preferencias VALUES(?,?)",
            [(k, json.dumps(v)) for k, v in campos.items() if v is not None],
        )
        return _prefs(db)


def _planos(db):
    foco = _estrategia(db)
    fracos = [h for h, r in _habilidades(db).items() if r["total"] > r["acertos"]]
    return {
        "semana": {
            "meta_minutos": _prefs(db).get("meta_minutos", 90),
            "prioridade": foco["foco"],
            "pratica": foco["metodo"],
            "revisar": fracos,
        },
        "mes": [
            f"Sondar {foco['foco']} num tema familiar",
            foco["metodo"],
            "Transferir para um novo interlocutor",
            "Comparar duas produções independentes em cenários diferentes",
        ],
    }


def planejar(
    aula: int, motivo: Literal["abertura", "dificuldade"] = "abertura"
) -> dict[str, Any]:
    """Reserve antes da delegação nativa. Abertura inclui análise, preparação, nivelamento e revisão. Nunca delegue se delegar=false."""
    with banco() as db:
        aberta(db, aula)
        agora_utc = agora()
        pendente = db.execute("SELECT * FROM reservas WHERE origem IS NULL").fetchone()
        if pendente:
            if agora_utc - datetime.fromisoformat(pendente["inicio"]) < timedelta(
                minutes=5
            ):
                return {
                    "delegar": False,
                    "estado": "ocupado",
                    "acao": "Aguarde a conclusão ou siga com o perfil local sem delegar.",
                }
            db.execute(
                "UPDATE reservas SET origem='local',parecer='Reserva expirada. Aplicar roteiro local.' WHERE origem IS NULL"
            )
        anterior = db.execute(
            "SELECT origem,parecer FROM reservas WHERE aula=? AND motivo=?",
            (aula, motivo),
        ).fetchone()
        if anterior:
            return dict(delegar=False, **dict(anterior))
        if motivo not in ("abertura", "dificuldade"):
            raise ValueError("Motivo inválido")
        token = uuid4().hex
        db.execute(
            "INSERT INTO reservas VALUES(?,?,?,?,NULL,NULL)",
            (aula, motivo, token, iso(agora_utc)),
        )
        return {
            "delegar": True,
            "agente": "teacher_en",
            "token": token,
            "motivo": motivo,
        }


def parecer(
    aula: int, token: Texto, orientacao: Texto, origem: Literal["teacher_en", "local"]
) -> dict[str, Any]:
    """Conclua exatamente uma reserva e indique a origem real, inclusive em falha."""
    with banco() as db:
        aberta(db, aula)
        if not db.execute(
            "UPDATE reservas SET origem=?,parecer=? WHERE aula=? AND token=? AND origem IS NULL",
            (origem, orientacao, aula, token),
        ).rowcount:
            raise ValueError("Reserva inválida ou já encerrada.")
        return {"origem": origem, "salvo": True}


def retorno(
    aula: int,
    erro: int,
    evento: Texto,
    tentativa: Texto,
    transferencia: Texto,
    resultado: Literal["independente", "com apoio", "rever"],
) -> dict[str, Any]:
    """Registre nova tentativa e uso em outro contexto de um erro real."""
    with banco() as db:
        aberta(db, aula)
        cur = db.execute(
            "INSERT INTO retornos VALUES(?,?,?,?,?,?) ON CONFLICT(aula,evento) DO NOTHING",
            (erro, aula, evento, tentativa, transferencia, resultado),
        )
        return {"registrado": bool(cur.rowcount)}


def cronometro(
    aula: int, acao: Literal["iniciar", "concluir", "descartar"], evento: Texto
) -> dict[str, Any]:
    """Cronometre um exercício com o mesmo evento em iniciar e concluir. Descarte pausas ou inatividade."""
    with banco() as db:
        aberta(db, aula)
        anterior = _anterior(db, aula, "relogio", evento)
        if anterior:
            return anterior
        estado = json.loads(
            db.execute("SELECT estado FROM sessoes WHERE aula=?", (aula,)).fetchone()[0]
        )
        inicio = estado.get("relogio")
        if acao == "iniciar":
            if inicio and inicio["evento"] != evento:
                raise ValueError("Já há exercício cronometrado.")
            estado["relogio"] = inicio or {"evento": evento, "inicio": iso(agora())}
            resposta = estado["relogio"]
        else:
            if not inicio or inicio["evento"] != evento:
                raise ValueError("Exercício não iniciado.")
            estado.pop("relogio")
            fim = agora()
            tempo = int(
                (fim - datetime.fromisoformat(inicio["inicio"])).total_seconds()
            )
            valido = acao == "concluir" and 0 < tempo <= 300
            if valido:
                db.execute(
                    "INSERT INTO atividade VALUES(?,?,?,?)",
                    (aula, evento, iso(fim), tempo),
                )
            resposta = _salvar(
                db,
                aula,
                "relogio",
                evento,
                {"registrado": valido, "segundos": tempo if valido else None},
            )
        db.execute(
            "UPDATE sessoes SET estado=? WHERE aula=?", (json.dumps(estado), aula)
        )
        return resposta
