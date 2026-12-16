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

import dominio as dom
import pedagogia as ped
from curso import pedagogia, CENARIOS, DURACOES, METODOS, NIVEIS, roteiro

PASTA = Path(__file__).resolve().parent / "data"
NIVEL = Literal["Pré-A1", "A1", "A2", "B1", "B2", "C1", "C2"]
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
CREATE TABLE IF NOT EXISTS observacoes (
    aula INTEGER, habilidade TEXT, evento TEXT, dados TEXT NOT NULL,
    PRIMARY KEY (aula,habilidade,evento),
    FOREIGN KEY(aula,habilidade,evento) REFERENCES desempenho(aula,habilidade,evento)
);
CREATE TABLE IF NOT EXISTS relatorios (
    aula INTEGER PRIMARY KEY REFERENCES aulas, instante TEXT NOT NULL, interesse INTEGER,
    perfil TEXT NOT NULL, relatorio TEXT NOT NULL, planos TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ordem_desempenho ON desempenho(instante);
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
    if db.execute("PRAGMA user_version").fetchone()[0] > 3:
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
    if db.execute("PRAGMA user_version").fetchone()[0] == 3:
        for tabela, colunas in (
            ("observacoes", ("dados",)),
            ("relatorios", ("perfil", "planos", "relatorio")),
        ):
            if not set(colunas) <= {
                r[1] for r in db.execute(f"PRAGMA table_info({tabela})")
            }:
                raise ValueError(f"Tabela incompatível {tabela}")
            for coluna in colunas:
                if db.execute(
                    f"SELECT 1 FROM {tabela} WHERE NOT json_valid({coluna}) LIMIT 1"
                ).fetchone():
                    raise ValueError(f"JSON inválido em {tabela}")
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
    if db.execute("PRAGMA user_version").fetchone()[0] > 3:
        raise ValueError("Versão mais recente")
    with db:
        db.execute("BEGIN IMMEDIATE")
        for instrucao in ESQUEMA.split(";"):
            if instrucao.strip():
                db.execute(instrucao)
        db.executemany(
            "INSERT OR IGNORE INTO catalogo VALUES(?)", [(c,) for c in CENARIOS]
        )
        db.execute("PRAGMA user_version=3")
        conferir(db)


@contextmanager
def banco():
    PASTA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(PASTA / "teacheren.sqlite3", timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with FileLock(str(PASTA / "migracao.lock"), timeout=20):
            if db.execute("PRAGMA user_version").fetchone()[0] != 3:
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


def _validar_audio(db, aula, habilidade, captura):
    if habilidade == "fluência":
        from pronuncia import ritmo

        grupo = db.execute(
            "SELECT referencia FROM amostras WHERE aula=? AND captura=?",
            (aula, captura),
        ).fetchone()
        if (
            not grupo
            or ":" in grupo[0]
            or grupo[0].startswith("repeticao")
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
        _validar_audio(db, aula, habilidade, captura)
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
 SELECT aula, habilidade, acertos, total, evidencia, instante FROM desempenho WHERE total>0
 UNION ALL
 SELECT id, 'compreensão oral', acertos, perguntas, 'Escuta no resumo anterior', fim
 FROM aulas WHERE fim IS NOT NULL AND perguntas>0 AND acertos BETWEEN 0 AND perguntas
 AND NOT EXISTS (SELECT 1 FROM desempenho d WHERE d.aula=aulas.id AND d.habilidade='compreensão oral')
)
"""


def _historico(db):
    return [
        dict(aula=a, data=t, habilidades=json.loads(p))
        for a, t, p in db.execute(
            "SELECT aula,instante,perfil FROM relatorios ORDER BY aula"
        )
    ]


def _perfil(db):
    anterior = db.execute(
        "SELECT perfil FROM relatorios ORDER BY aula DESC LIMIT 1"
    ).fetchone()
    niveis = (
        {k: v["consolidado"] for k, v in json.loads(anterior[0]).items()}
        if anterior
        else {}
    )
    rows = dom.observacoes(db, agora())
    dados, grupos = dom.perfil(
        rows, niveis, dict(db.execute("SELECT id,vencimento FROM cartoes"))
    )
    for habilidade, d in dados.items():
        recentes = linhas(
            db,
            MEDIDAS
            + """SELECT aula,acertos,total,evidencia FROM medidas
            WHERE habilidade=? ORDER BY instante DESC LIMIT 10""",
            habilidade,
        )
        d.update(
            acertos=sum(r["acertos"] for r in recentes),
            total=sum(r["total"] for r in recentes),
            recentes=recentes[:3],
        )
    return dados, grupos, rows


def _habilidades(db):
    return _perfil(db)[0]


def _progressao(db, nivel, perfil=None):
    hab, _, rows = perfil or _perfil(db)
    elegiveis = [
        h for h, r in hab.items() if r["nivel"] == nivel and r["situacao"] == "VERDE"
    ]
    return dict(
        nivel_de_trabalho=nivel,
        contextos_com_acerto_integral=sorted(
            {
                r["cenario"]
                for r in rows
                if r["nivel"] == nivel
                and r["independente"]
                and r["total"]
                and r["total"] == r["acertos"]
            }
        ),
        sondar_nivel=dom.seguinte(nivel)
        if elegiveis and nivel != "C2" and nivel in dom.ESCALA
        else None,
        habilidades_para_sondar=elegiveis,
        criterio="Por competência, com tarefas autônomas, retenção e transferência em três aulas ou mais.",
    )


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


def _estrategia(db, perfil=None):
    habilidades, grupos, rows = perfil or _perfil(db)
    prioridades = [g["habilidade"] for g in grupos if g["prioridade"] > 0]
    prioridades.extend(
        r["habilidade"]
        for r in reversed(rows)
        if r["resultado"] in dom.APOIO and r["dias"] < 7
    )
    taxas = {
        k: v["acertos"] / v["total"]
        for k, v in habilidades.items()
        if v["total"] and v["acertos"] < v["total"]
    }
    if prioridades:
        foco = prioridades[0]
    elif taxas:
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
        perfil = _perfil(db)
        ultima = db.execute(
            "SELECT plano FROM sessoes ORDER BY aula DESC LIMIT 1"
        ).fetchone()
        duracao = json.loads(ultima[0]).get("duracao", 30) if ultima else 30
        return {
            "nivel": historico[0]["nivel"] if historico else "A1 provisório",
            "cenarios": list(CENARIOS),
            "habilidades": perfil[0],
            "semana": _semana(db),
            "preferencias": _prefs(db),
            "tempo_estudado_s": db.execute(
                "SELECT sum(segundos) FROM atividade"
            ).fetchone()[0],
            "planos": _planos(db, duracao, atual["cenario"] if atual else None, perfil),
            "pendentes_correcao": linhas(
                db,
                """SELECT e.* FROM erros e
                WHERE COALESCE((SELECT resultado FROM retornos WHERE erro=e.id ORDER BY rowid DESC LIMIT 1),'rever')!='independente'
                ORDER BY e.id DESC LIMIT 8""",
            ),
            "retornos": linhas(
                db, "SELECT * FROM retornos ORDER BY rowid DESC LIMIT 5"
            ),
            "sugestao": _estrategia(db, perfil),
            "progressao": _progressao(
                db, historico[0]["nivel"] if historico else "A1", perfil
            ),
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
    modo: Literal[
        "aula",
        "nivelamento",
        "micro",
        "semanal",
        "mensal",
        "trimestral",
        "retencao",
        "mudanca",
        "reavaliacao",
        "livre",
    ] = "aula",
    estilo: Literal[
        "imediata",
        "equilibrada",
        "final",
        "imersao",
        "livre",
        "intensiva",
        "revisao",
        "simulado",
        "entrevista",
        "profissional",
    ]
    | None = None,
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
            if cenario is None and estilo == "entrevista":
                cenario = "entrevista"
            if cenario is None and (
                _prefs(db).get("cenario_alvo")
                or db.execute("SELECT 1 FROM relatorios WHERE interesse>0").fetchone()
            ):
                cenario = _planos(db, minutos)["proximas"][0]["cenario"]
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
            perfil = _perfil(db)
            estrategia = _estrategia(db, perfil)
            hp = perfil[0][estrategia["foco"]]
            nivel_foco = hp["em_desenvolvimento"] or hp["nivel"] or hp["provisorio"]
            if nivel_foco:
                plano = roteiro(atual["cenario"], 1, minutos, rodada, nivel_foco)
            estilo = estilo or ("livre" if modo == "livre" else "equilibrada")
            planos = _planos(db, minutos, atual["cenario"], perfil)
            if modo == "aula" and "reavaliacao" in planos["avaliacoes"]:
                modo = "reavaliacao"
            plano.update(
                estrategia,
                modo=modo,
                estilo=estilo,
                politica=pedagogia()["modes"][estilo],
                planos=planos,
            )
            if modo in ped.AVALIACOES:
                plano["metodo"] = (
                    "Sondar com tarefas novas e avaliar só a resposta observada."
                )
                if modo in ped.JANELAS:
                    plano["balanco"] = _semana(db, ped.JANELAS[modo])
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
    interesse: Literal[-1, 0, 1] | None = None,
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
        salvo = db.execute(
            """SELECT r.relatorio FROM relatorios r JOIN aulas a ON a.id=r.aula
            WHERE r.aula=? AND a.resumo=? AND a.plano=? AND a.nivel=?
            AND a.acertos IS ? AND a.perguntas IS ? AND r.interesse IS ?""",
            (aula, resumo, plano, nivel, acertos, perguntas, interesse),
        ).fetchone()
        if salvo:
            return dict(
                aula=aula,
                encerrada=True,
                nivel=nivel,
                relatorio=json.loads(salvo[0]),
                repetido=True,
                aviso="Aula já salva. Consulte os backups existentes.",
            )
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
        rel = _fechar(db, aula, interesse)
    resultado = {"aula": aula, "encerrada": True, "nivel": nivel, "relatorio": rel}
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
    cenario_alvo: str | None = None,
) -> dict[str, Any]:
    """Consulte ou altere preferências. Não persiste consentimento de captura."""
    if cenario_alvo and cenario_alvo not in CENARIOS:
        raise ValueError("Objetivo desconhecido.")
    campos = locals().copy()
    with banco() as db:
        db.executemany(
            "INSERT OR REPLACE INTO preferencias VALUES(?,?)",
            [(k, json.dumps(v)) for k, v in campos.items() if v is not None],
        )
        return _prefs(db)


def _planos(db, minutos=30, cenario=None, perfil=None):
    perfil = perfil or _perfil(db)
    return ped.planos(
        db,
        agora(),
        *perfil,
        _prefs(db),
        _estrategia(db, perfil)["foco"],
        minutos,
        cenario,
        _acustica(db)[-2:],
    )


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
            "plano": _plano(db, aula).get("planos", {}).get("atual"),
            "prioridades": _estrategia(db)["foco"],
        }


def parecer(
    aula: int, token: Texto, orientacao: Texto, origem: Literal["teacher_en", "local"]
) -> dict[str, Any]:
    """Conclua exatamente uma reserva e indique a origem real, inclusive em falha."""
    with banco() as db:
        if db.execute(
            "SELECT 1 FROM reservas WHERE aula=? AND token=? AND origem=? AND parecer=?",
            (aula, token, origem, orientacao),
        ).fetchone():
            return {"origem": origem, "salvo": True}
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


def _plano(db, aula):
    row = db.execute("SELECT plano FROM sessoes WHERE aula=?", (aula,)).fetchone()
    if not row:
        raise ValueError("Retome a aula com iniciar antes da avaliação.")
    return dict(json.loads(row[0]), aula=aula)


def diagnostico_linguistico(aula: int, faceta: str | None = None) -> dict[str, Any]:
    """Obtenha apenas a próxima tarefa adaptativa. Para começar use iniciar(modo='nivelamento'). Não liga o microfone."""
    if faceta is not None and faceta not in dom.FACETAS:
        raise ValueError(", ".join(dom.FACETAS))
    with banco() as db:
        aberta(db, aula)
        skills, grupos, rows = _perfil(db)
        serie = [r for r in rows if r["aula"] == aula and r["resultado"] != "legado"]
        plano = _plano(db, aula)
        tarefa = ped.sondagem(plano, serie, faceta, skills, grupos)
        tempo = db.execute(
            "SELECT sum(segundos) FROM atividade WHERE aula=?", (aula,)
        ).fetchone()[0]
        tarefa.update(
            segundos_medidos=tempo,
            encerrar=bool(tempo and tempo >= plano["duracao"] * 60),
            facetas_disponiveis=list(dom.FACETAS),
        )
        return tarefa


def avaliar(
    aula: int,
    evento: Texto,
    faceta: Texto,
    nivel: NIVEL,
    tarefa: Texto,
    item: Texto,
    evidencia: Texto,
    resultado: Literal[
        "independente",
        "hesitação",
        "autocorreção",
        "ajuda",
        "explicação",
        "parcial",
        "erro",
        "insuficiente",
        "transcrição",
    ],
    modalidade: Literal["voz", "texto"],
    pistas: Annotated[int, Field(ge=0, le=20)] = 0,
    confiabilidade: Literal["direta", "parcial", "incerta"] = "direta",
    transferencia: bool = False,
    estrategia: Texto | None = None,
    gravidade: Literal[1, 2, 3] = 1,
    cartao: int | None = None,
    captura: str | None = None,
    inteligivel: bool | None = None,
    espontaneo: bool = False,
) -> dict[str, Any]:
    """Uma observação por competência e evento. Tarefa identifica o desafio real, item agrupa a estrutura ou som. Indique transferência só em uso inédito. Direta exige observação segura."""
    if faceta not in dom.FACETAS or nivel not in dom.ESCALA:
        raise ValueError(f"Verifique nível ou faceta. Opções {list(dom.FACETAS)}.")
    h = dom.FACETAS[faceta]
    if (h in ("leitura", "escrita") and modalidade != "texto") or (
        h not in ("leitura", "escrita", "gramática", "vocabulário")
        and modalidade != "voz"
    ):
        raise ValueError("A modalidade não demonstra esta habilidade.")
    if resultado in dom.SEM_AJUDA and pistas:
        raise ValueError("Registre o apoio recebido.")
    if resultado in dom.APOIO:
        pistas = max(1, pistas)
    if confiabilidade == "incerta" and resultado not in dom.INCERTAS:
        raise ValueError("Confira o áudio ou marque evidência insuficiente.")
    if resultado not in (*dom.PESOS, *dom.INCERTAS) or not 0 <= pistas <= 20:
        raise ValueError("Verifique resultado e pistas.")
    if espontaneo and resultado not in dom.SEM_AJUDA:
        raise ValueError("Produção espontânea exige autonomia.")
    with banco() as db:
        tipo = "avaliar:" + h
        if previo := _anterior(db, aula, tipo, evento):
            return previo
        aberta(db, aula)
        plano = _plano(db, aula)
        if (
            cartao is not None
            and not db.execute("SELECT 1 FROM cartoes WHERE id=?", (cartao,)).fetchone()
        ):
            raise ValueError("Cartão desconhecido.")
        utilizavel = resultado in dom.PESOS
        if captura:
            amostra = db.execute(
                "SELECT metricas FROM amostras WHERE captura=? AND aula=?",
                (captura, aula),
            ).fetchone()
            if not amostra or modalidade != "voz":
                raise ValueError("Captura incompatível.")
            metrica = json.loads(amostra[0])
            if utilizavel and (
                metrica.get("nivel") not in (nivel, None)
                or metrica.get("qualidade") in ("fraca", "saturada")
            ):
                raise ValueError("Verifique a dificuldade e a qualidade da amostra.")
            if db.execute(
                "SELECT 1 FROM observacoes WHERE aula=? AND habilidade=? AND json_extract(dados,'$.captura')=? AND json_extract(dados,'$.resultado') NOT IN ('insuficiente','transcrição')",
                (aula, h, captura),
            ).fetchone():
                raise ValueError("Amostra já avaliada nesta habilidade.")
        if utilizavel:
            _validar_audio(db, aula, h, captura)
            if h == "pronúncia" and inteligivel is None:
                raise ValueError(
                    "Confirme a inteligibilidade por escuta humana ou registre insuficiente."
                )
        if inteligivel is not None and (not utilizavel or not captura):
            raise ValueError(
                "Inteligibilidade requer escuta humana de uma amostra utilizável."
            )
        autonomia = resultado in dom.SEM_AJUDA
        dados = dict(
            faceta=faceta,
            tarefa=dom.chave(tarefa),
            item=dom.chave(item),
            modalidade=modalidade,
            pistas=pistas,
            confiabilidade={"direta": 1, "parcial": 0.5, "incerta": 0}[confiabilidade],
            transferencia=transferencia,
            estrategia=estrategia or METODOS[h],
            gravidade=gravidade,
            cartao=cartao,
            captura=captura,
            inteligivel=inteligivel,
            espontaneo=espontaneo,
            resultado=resultado,
            modo=plano["modo"],
        )
        if not db.execute(
            "INSERT OR IGNORE INTO desempenho VALUES(?,?,?,?,?,?,?)",
            (
                aula,
                h,
                evento,
                int(autonomia or resultado in dom.APOIO),
                int(utilizavel),
                evidencia,
                iso(agora()),
            ),
        ).rowcount:
            raise ValueError("Evento já associado a outra medida.")
        db.execute(
            "INSERT INTO competencias VALUES(?,?,?,?,?)",
            (aula, h, evento, nivel, int(autonomia)),
        )
        db.execute(
            "INSERT INTO observacoes VALUES(?,?,?,?)",
            (aula, h, evento, json.dumps(dados)),
        )
        rows = [
            r
            for r in dom.observacoes(db, agora())
            if r["aula"] == aula and r["resultado"] != "legado"
        ]
        r = next(r for r in rows if r["habilidade"] == h and r["evento"] == evento)
        return _salvar(
            db,
            aula,
            tipo,
            evento,
            dict(
                evento=evento,
                habilidade=h,
                resultado=resultado,
                transferencia=r["transferencia"],
                retencao=r["retencao"],
                adaptacao=ped.adaptar(rows, plano, faceta),
            ),
        )


def _acustica(db):
    import pronuncia

    return pronuncia.longitudinal(db)


def _fsrs(db):
    revisoes = linhas(
        db,
        "SELECT r.id,aula,cartao,ingles,nota,instante FROM revisoes r JOIN cartoes c ON c.id=r.cartao ORDER BY r.id",
    )
    anteriores = set()
    testes = []
    for r in revisoes:
        if r["cartao"] in anteriores:
            testes.append(r)
        anteriores.add(r["cartao"])
    return dict(
        retencao=dom.taxa(sum(r["nota"] >= 2 for r in testes), len(testes)),
        testes=len(testes),
        evidencias=testes,
    )


def _facetas(rows, db=None):
    anterior = (
        db.execute(
            "SELECT relatorio FROM relatorios ORDER BY aula DESC LIMIT 1"
        ).fetchone()
        if db
        else None
    )
    niveis = json.loads(anterior[0]).get("niveis_facetas", {}) if anterior else {}
    return {
        f: dom.classificar([r for r in rows if r["faceta"] == f], niveis.get(f))
        for f in dom.FACETAS
    }


def panorama(db):
    skills, grupos, rows = _perfil(db)
    vocab = {
        f: sorted(
            {
                r["item"]
                for r in rows
                if r["faceta"] == "vocabulário " + f
                and r["resultado"] in dom.SEM_AJUDA
                and r["confiabilidade"] >= 0.75
            }
        )
        for f in ("ativo", "passivo")
    }
    return dict(
        habilidades=skills,
        facetas=_facetas(rows, db),
        dificuldades=grupos,
        periodos=dom.periodos(rows),
        historico=_historico(db),
        vocabulario=vocab,
        fsrs=_fsrs(db),
        acustica=_acustica(db),
        pontos_fortes=[
            dict(
                item=r["item"],
                faceta=r["faceta"],
                aula=r["aula"],
                evento=r["evento"],
                evidencia=r["evidencia"],
            )
            for r in rows
            if r.get("espontaneo") and r["confiabilidade"] >= 0.75
        ],
        estrategias=ped.aprendizagem(rows),
        observacoes=rows,
    )


def evolucao(
    habilidade: str | None = None,
    alvo: NIVEL | None = None,
    limite: Annotated[int, Field(ge=1, le=100)] = 15,
) -> dict[str, Any]:
    """Consulte trajetória, lacunas para o nível alvo, evidências, taxas e comparações de períodos equivalentes."""
    if habilidade and habilidade not in METODOS:
        raise ValueError("Habilidade desconhecida.")
    with banco() as db:
        p = panorama(db)
        if habilidade:
            p["habilidades"] = {habilidade: p["habilidades"][habilidade]}
            for k in ("observacoes", "dificuldades"):
                p[k] = [r for r in p[k] if r["habilidade"] == habilidade]
            p["periodos"] = dom.periodos(p["observacoes"])
        if alvo:
            for d in p["habilidades"].values():
                d["para_" + alvo] = next(
                    (x["faltam"] for x in d["sondagem"] if x["nivel"] == alvo),
                    ["sondar sem ajuda"],
                )
        for k in ("observacoes", "historico", "pontos_fortes", "acustica"):
            p[k] = p[k][-limite:]
        return p


def _fechar(db, aula, interesse):
    plano = _plano(db, aula)
    skills, grupos, rows = _perfil(db)
    serie = [r for r in rows if r["aula"] == aula]
    niveis_facetas = {f: v["consolidado"] for f, v in _facetas(rows, db).items()}
    agora_utc = iso(agora())
    campos = (
        "consolidado",
        "em_desenvolvimento",
        "provisorio",
        "situacao",
        "pontos",
        "confianca",
        "nivel_medido",
        "reavaliar",
        "evidencias",
    )
    resumo = {h: {k: r[k] for k in campos} for h, r in skills.items()}
    db.execute(
        "INSERT INTO relatorios VALUES(?,?,?,?,?,?)",
        (aula, agora_utc, interesse, json.dumps(resumo), "{}", "{}"),
    )
    planos = _planos(db, plano["duracao"], perfil=(skills, grupos, rows))
    proxima = planos["proximas"][0]
    positivos = [
        r
        for r in serie
        if r["resultado"] in dom.SEM_AJUDA and r["confiabilidade"] >= 0.75
    ]
    taxas = dom.taxas(serie)
    c = taxas["resultados"]
    rel = dict(
        aula=aula,
        data=agora_utc,
        tema=plano["cenario"],
        modo=plano["modo"],
        perfil=resumo,
        niveis_facetas=niveis_facetas,
        segundos_ativos=db.execute(
            "SELECT sum(segundos) FROM atividade WHERE aula=?", (aula,)
        ).fetchone()[0],
        objetivos_alcancados=[r["evidencia"] for r in positivos],
        tentativas=taxas,
        independentes=c.get("independente", 0),
        com_ajuda=sum(c.get(k, 0) for k in dom.APOIO),
        autocorrecoes=c.get("autocorreção", 0),
        erros=[r["evidencia"] for r in serie if r["resultado"] in dom.FALHAS],
        correcoes=linhas(
            db, "SELECT padrao,tentativa,correcao FROM erros WHERE aula=?", aula
        ),
        novas_expressoes=[
            x[0]
            for x in db.execute("SELECT ingles FROM cartoes WHERE criado_na=?", (aula,))
        ],
        vocabulario_consolidado=skills["vocabulário"]["dominadas"],
        acustica=[x for x in _acustica(db) if x["aula"] == aula],
        pontos_fortes=sorted({x["item"] for x in positivos if x["espontaneo"]}),
        prioridades=[g["item"] for g in grupos if g["prioridade"]][:5],
        proxima_revisao=db.execute("SELECT min(vencimento) FROM cartoes").fetchone()[0],
        proxima_aula=proxima,
        para_casa=proxima["exercicios"][-1],
        facetas={k: v for k, v in _facetas(serie).items() if v["evidencias"]},
    )
    db.execute(
        "UPDATE relatorios SET relatorio=?,planos=? WHERE aula=?",
        (json.dumps(rel), json.dumps(planos), aula),
    )
    return rel


def relatorio(aula: int | None = None) -> dict[str, Any]:
    """Recupere o balanço e o planejamento preservados no encerramento da aula."""
    with banco() as db:
        r = db.execute(
            "SELECT relatorio,planos FROM relatorios WHERE ? IS NULL OR aula=? ORDER BY aula DESC LIMIT 1",
            (aula, aula),
        ).fetchone()
        return (
            dict(relatorio=json.loads(r[0]), planos=json.loads(r[1]))
            if r
            else dict(aviso="Sem relatório da versão 3 para essa consulta.")
        )
