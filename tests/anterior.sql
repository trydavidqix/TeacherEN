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
