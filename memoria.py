"""Memória local de um aluno. As datas persistidas são UTC."""

import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from fsrs import Card, Rating, Scheduler
from pydantic import Field

from curso import CENARIOS, roteiro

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
"""


def agora():
    return datetime.now(UTC)


def iso(data):
    return data.isoformat(timespec="microseconds")


@contextmanager
def banco():
    PASTA.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(PASTA / "teacheren.sqlite3", timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(ESQUEMA)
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


def iniciar(cenario: str | None = None) -> dict[str, Any]:
    """Abra ou retome a única aula ativa. Sem cenário, alterne a partir de cotidiano."""
    with banco() as db:
        atual = db.execute("SELECT * FROM aulas WHERE fim IS NULL").fetchone()
        if atual and cenario and cenario != atual["cenario"]:
            raise ValueError(
                "Há uma aula em andamento. Retome ou encerre antes de trocar."
            )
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
        return dict(
            aula=atual["id"],
            inicio=atual["inicio"],
            ponto=atual["ponto"],
            **roteiro(atual["cenario"], atual["etapa"]),
        )


def marcar_etapa(
    aula: int, etapa: Annotated[int, Field(ge=1, le=7)], ponto: Texto
) -> dict[str, Any]:
    """Salve a etapa que começa e uma nota curta para retomar depois."""
    with banco() as db:
        aberta(db, aula)
        db.execute(
            "UPDATE aulas SET etapa=?, ponto=? WHERE id=?", (etapa, ponto.strip(), aula)
        )
        return {"etapa": etapa, "agora_utc": iso(agora())}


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


def revisar(aula: int, cartao: int, nota: Literal[1, 2, 3, 4]) -> dict[str, Any]:
    """Registre uma tentativa vencida. 1 esqueceu, 2 difícil, 3 bom, 4 fácil."""
    with banco() as db:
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
        return {"cartao": cartao, "proxima_utc": iso(atualizado.due)}


def registrar_erro(
    aula: int,
    categoria: Literal[
        "gramática", "léxico", "escuta", "registro", "pronúncia", "fluência"
    ],
    padrao: Texto,
    tentativa: Texto,
    correcao: Texto,
) -> dict[str, Any]:
    """Guarde um erro confirmado, com rótulo estável para contar reincidências."""
    with banco() as db:
        aberta(db, aula)
        erro = db.execute(
            """INSERT INTO erros(aula,categoria,padrao,tentativa,correcao)
            VALUES(?,?,?,?,?)""",
            (aula, categoria, padrao.strip().casefold(), tentativa, correcao),
        )
        return {"erro": erro.lastrowid}


def backup() -> dict[str, Any]:
    """Faça uma cópia consistente do SQLite na pasta privada de backups."""
    destino = PASTA / "backups" / agora().strftime("%Y%m%dT%H%M%S%fZ.sqlite3")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with (
        closing(sqlite3.connect(PASTA / "teacheren.sqlite3")) as origem,
        closing(sqlite3.connect(destino)) as copia,
    ):
        origem.backup(copia)
    return {"arquivo": str(destino)}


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
        db.execute(
            """UPDATE aulas SET fim=?, resumo=?, plano=?, nivel=?, acertos=?, perguntas=?
            WHERE id=?""",
            (iso(agora()), resumo, plano, nivel, acertos, perguntas, aula),
        )
    resultado = {"aula": aula, "encerrada": True, "nivel": nivel}
    try:
        resultado.update(backup())
    except (OSError, sqlite3.Error) as exc:
        resultado["aviso"] = f"Aula salva. Repita o backup. {exc}"
    return resultado
