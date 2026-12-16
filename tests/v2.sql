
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

PRAGMA user_version=2;
