"""Database schema, written as plain SQL (SQLite)."""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS exchange (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    asset_class TEXT NOT NULL,      -- equity | fixed_income | derivatives | commodities | fx
    region      TEXT,
    country     TEXT,
    currency    TEXT,
    benchmark_symbol TEXT           -- symbol of the market index (e.g. ^GSPC), NULL if none
);

CREATE TABLE IF NOT EXISTS instrument (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    exchange_id     INTEGER NOT NULL REFERENCES exchange(id),
    symbol          TEXT NOT NULL,
    provider_symbol TEXT,           -- symbol used by the data provider (e.g. ENI.MI)
    isin            TEXT,
    name            TEXT,
    asset_class     TEXT NOT NULL,
    currency        TEXT,
    sector          TEXT,
    instrument_type TEXT NOT NULL DEFAULT 'stock',  -- stock | etf | index | future | fx | rate
    is_active       INTEGER NOT NULL DEFAULT 1,
    UNIQUE (exchange_id, symbol)
);

-- Prices of stocks, FX rates, yields (close = yield), futures...
CREATE TABLE IF NOT EXISTS price (
    instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    date          TEXT NOT NULL,    -- YYYY-MM-DD
    open          REAL,
    high          REAL,
    low           REAL,
    close         REAL,
    adj_close     REAL,
    volume        REAL,
    source        TEXT,
    updated_at    TEXT,
    PRIMARY KEY (instrument_id, date)
);

CREATE TABLE IF NOT EXISTS dividend (
    instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    ex_date       TEXT NOT NULL,
    amount        REAL,
    source        TEXT,
    updated_at    TEXT,
    PRIMARY KEY (instrument_id, ex_date)
);

CREATE TABLE IF NOT EXISTS fundamental (
    instrument_id  INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    as_of_date     TEXT NOT NULL,
    market_cap     REAL,
    pe             REAL,
    eps            REAL,
    pb             REAL,
    dividend_yield REAL,
    beta           REAL,
    source         TEXT,
    updated_at     TEXT,
    PRIMARY KEY (instrument_id, as_of_date)
);

-- Futures curve (commodities): one row per contract per observation date
CREATE TABLE IF NOT EXISTS term_structure (
    instrument_id INTEGER NOT NULL REFERENCES instrument(id) ON DELETE CASCADE,
    obs_date      TEXT NOT NULL,
    contract      TEXT NOT NULL,
    expiry        TEXT,
    price         REAL,
    source        TEXT,
    PRIMARY KEY (instrument_id, obs_date, contract)
);

CREATE TABLE IF NOT EXISTS update_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    instrument_id INTEGER REFERENCES instrument(id) ON DELETE CASCADE,
    data_type     TEXT NOT NULL,    -- prices | dividends | fundamentals
    status        TEXT NOT NULL,    -- ok | empty | error
    rows_written  INTEGER DEFAULT 0,
    message       TEXT,
    source        TEXT,
    started_at    TEXT,
    finished_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_update_log
    ON update_log (instrument_id, data_type, finished_at);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    totp_secret   TEXT,
    role          TEXT NOT NULL DEFAULT 'user',
    created_at    TEXT
);
"""  # >> Fine della stringa SCHEMA_SQL, che inizia alla riga 3: le righe in mezzo sono codice SQL dentro una stringa, quindi non possono avere commenti Python (finirebbero nella query). È lo schema del database scritto in SQL semplice, come dice la docstring: 8 istruzioni CREATE TABLE IF NOT EXISTS per le tabelle exchange (mercati), instrument (titoli), price (prezzi giornalieri, con chiave primaria titolo + data), dividend, fundamental, term_structure (curve), update_log (registro degli aggiornamenti) e users; IF NOT EXISTS fa sì che init_db in database.py possa eseguirlo a ogni avvio senza cancellare niente, creando solo le tabelle che mancano.

# Columns added after the first release. init_db() adds them to existing databases
# with ALTER TABLE ADD COLUMN (table, column, SQL definition).
MIGRATION_COLUMNS: list[tuple[str, str, str]] = [  # >> Crea MIGRATION_COLUMNS, la lista delle colonne aggiunte dopo la prima versione del database: come spiegano i commenti degli autori, init_db le aggiunge ai database già esistenti con ALTER TABLE ADD COLUMN; ogni tupla è (tabella, colonna, definizione SQL); l'etichetta list[tuple[str, str, str]] documenta proprio questa forma.
    ("exchange", "benchmark_symbol", "TEXT"),  # >> La colonna benchmark_symbol della tabella exchange, testo: il simbolo dell'indice di riferimento del mercato.
    ("instrument", "instrument_type", "TEXT NOT NULL DEFAULT 'stock'"),  # >> La colonna instrument_type della tabella instrument: testo obbligatorio (NOT NULL) che vale "stock" se non indicato (DEFAULT); così i titoli dei database vecchi diventano azioni, e seed.py poi corregge i tipi giusti.
]
