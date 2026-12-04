"""Data access layer: the only module that runs SQL."""
from __future__ import annotations  # >> Fa leggere a Python le annotazioni di tipo (come "Optional[str | Path]" o "-> list[dict]") come semplice testo invece di valutarle al caricamento, così le forme moderne funzionano anche su versioni vecchie; deve stare prima di ogni altro import.

import logging  # >> Importa logging, il sistema dei messaggi nel terminale; qui serve per gli avvisi del livello dati.
from datetime import date, datetime, timezone  # >> Importa tre strumenti per le date: date (un giorno senza ora), datetime (giorno più ora) e timezone, di cui si usa timezone.utc, il fuso universale, per scrivere nel database orari che non dipendono dal paese o dall'ora legale.
from pathlib import Path  # >> Importa Path, la classe che rappresenta un percorso di file come oggetto; serve per il percorso del file del database.
from typing import Any, Optional  # >> Importa due etichette di tipo: Any vuol dire "qualsiasi tipo" e Optional[X] "X oppure None"; documentano cosa ricevono e restituiscono i metodi, Python non le controlla.

import pandas as pd  # >> Importa pandas con il nome breve pd, la libreria delle tabelle: un DataFrame è una tabella con righe e colonne con nome, una Series una sola colonna; qui serve a pulire i dati delle fonti prima di salvarli e a restituire alle pagine i dati letti dal database come tabelle.

from .database import get_connection, init_db  # >> Importa da database.py le due funzioni di base: get_connection, che apre una connessione al file SQLite, e init_db, che crea le tabelle se mancano; come dice la docstring del file, questo è l'unico modulo che esegue SQL, mentre database.py si occupa solo di aprire il file.

log = logging.getLogger(__name__)  # >> Crea il logger di questo file; __name__ vale "src.data.repository".

PRICE_COLUMNS = ["open", "high", "low", "close", "adj_close", "volume"]  # >> Crea PRICE_COLUMNS, la lista delle colonne dei prezzi così come sono nel database, in minuscolo: apertura, massimo, minimo, chiusura, chiusura rettificata (adj_close) e volume; è diversa da quella delle fonti (che usano "Close" con la maiuscola), e service.py la usa per restituire una tabella vuota con le colonne giuste.
_TABLES = {"exchange", "instrument", "price", "dividend", "fundamental",  # >> Crea _TABLES, un set (un insieme senza doppioni, scritto tra graffe) con i nomi di tutte le tabelle del database; serve a count_rows come "lista bianca": prima di mettere un nome di tabella dentro una query SQL controlla che sia uno di questi, per evitare che un testo qualsiasi finisca nel codice SQL (la cosiddetta SQL injection).
           "term_structure", "update_log", "users"}  # >> Gli ultimi tre nomi del set: term_structure (curve dei tassi o dei future), update_log (il registro degli aggiornamenti) e users (una tabella utenti usata oggi solo dai test, perché il login vero tiene gli utenti in un database separato, users.db, gestito da auth/store.py).

# Accepts both our names and the yfinance "info" names.
_FUNDAMENTAL_FIELDS = {  # >> Crea _FUNDAMENTAL_FIELDS, un dizionario che, come dice il commento degli autori, accetta sia i nostri nomi sia quelli di yfinance: per ogni colonna del database elenca in una tupla i possibili nomi con cui un campo può arrivare; upsert_fundamentals lo usa per trovare il valore giusto qualunque sia la fonte.
    "market_cap": ("market_cap", "marketCap"),  # >> La capitalizzazione può arrivare come "market_cap" (il nostro nome) o "marketCap" (il nome di Yahoo).
    "pe": ("pe", "pe_ratio", "trailingPE"),  # >> Il rapporto prezzo/utili può arrivare come "pe", "pe_ratio" o "trailingPE"; si prende il primo che c'è.
    "eps": ("eps", "trailingEps"),  # >> L'utile per azione: "eps" oppure "trailingEps".
    "pb": ("pb", "priceToBook"),  # >> Il rapporto prezzo/valore contabile: "pb" oppure "priceToBook".
    "dividend_yield": ("dividend_yield", "dividendYield"),  # >> Il rendimento del dividendo: "dividend_yield" oppure "dividendYield".
    "beta": ("beta",),  # >> Il beta, che misura quanto il titolo si muove rispetto al mercato; la virgola in ("beta",) è necessaria perché una tupla di un solo elemento senza virgola sarebbe solo un testo tra parentesi.
}

# SQL condition that leaves out the benchmark indices: instruments of type 'index' whose
# symbol is the benchmark_symbol of at least one market. Other indices (e.g. ^VIX) stay.
_NOT_BENCHMARK = (  # >> Crea _NOT_BENCHMARK, un pezzo di condizione SQL riutilizzabile che, come spiegano gli autori, esclude gli indici di riferimento: i titoli di tipo "index" il cui simbolo è il benchmark di almeno un mercato (per esempio ^GSPC), mentre altri indici come ^VIX restano; le stringhe sulle righe seguenti vengono unite da Python in una sola; get_instruments e get_market_prices la aggiungono alle loro query, così gli indici non compaiono nelle tabelle dei titoli.
    "NOT (COALESCE(i.instrument_type, 'stock') = 'index' AND UPPER(i.symbol) IN "  # >> Prima metà della condizione: NOT(...) la nega; COALESCE(a, 'stock') in SQL restituisce il primo valore non NULL, quindi un titolo senza tipo è trattato come azione; UPPER rende il confronto indipendente da maiuscole e minuscole.
    "(SELECT UPPER(benchmark_symbol) FROM exchange WHERE benchmark_symbol IS NOT NULL))"  # >> Seconda metà: una sotto-query, cioè una SELECT dentro un'altra, che restituisce i simboli di riferimento di tutti i mercati che ne hanno uno; IN controlla se il simbolo del titolo è tra questi.
)

_INSTRUMENT_SELECT = (  # >> Crea _INSTRUMENT_SELECT, l'inizio comune delle query che leggono i titoli, riusato da più metodi per non ripeterlo.
    "SELECT i.*, e.code AS exchange_code, e.name AS exchange_name "  # >> SELECT i.* prende tutte le colonne del titolo (i è un alias, un nome breve, della tabella instrument) e aggiunge il codice e il nome del suo mercato, rinominati con AS in exchange_code ed exchange_name, così le pagine li hanno subito senza un'altra query.
    "FROM instrument i JOIN exchange e ON e.id = i.exchange_id"  # >> FROM instrument i JOIN exchange e ON e.id = i.exchange_id unisce le due tabelle: JOIN affianca a ogni titolo la riga del suo mercato, trovata confrontando l'id del mercato con la colonna exchange_id del titolo.
)


# ----------------------------------------------------------------- helpers
def _now() -> str:  # >> FUNZIONE: restituisce l'ora attuale in UTC come testo, per esempio "2026-11-30 17:45:12", il formato usato in tutte le colonne di data e ora del database; la usano i metodi di scrittura di questo file e _run in service.py; nella dashboard non si vede, è logica interna. HOW TO SAY IT: "_now returns the current UTC time as text in a fixed format. Every timestamp in the database uses it, so times from different machines can be compared."
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")  # >> Il chiamante riceve l'ora: datetime.now(timezone.utc) è l'istante attuale nel fuso universale, e .strftime("%Y-%m-%d %H:%M:%S") lo scrive come testo con anno, mese, giorno, ore, minuti e secondi; questo formato ha anche il vantaggio che l'ordine alfabetico coincide con l'ordine cronologico, quindi SQL può usare MAX() sui testi.


def _to_float(value: Any) -> Optional[float]:  # >> FUNZIONE: converte un valore qualsiasi in numero decimale, restituendo None per i valori non validi (NaN, infinito, testo non numerico), che nel database diventano NULL, cioè vuoti; la usano upsert_prices, upsert_dividends, upsert_fundamentals e upsert_term_structure di questo file; nella dashboard evita che nelle tabelle compaiano valori come "nan" o "inf". HOW TO SAY IT: "_to_float turns any value into a float, and returns None for anything that is not a real number, like NaN, infinity or text. This way the database only contains clean numbers or NULL."
    """Convert to float; NaN/inf/garbage become None (NULL in the DB)."""
    if value is None:  # >> Se il valore è già None, ...
        return None  # >> ... il chiamante riceve None, che nel database diventerà NULL.
    try:  # >> Apre un blocco protetto, perché la conversione può fallire.
        number = float(value)  # >> float(value) prova a trasformare il valore in numero decimale: float("3.5") dà 3.5, float(7) dà 7.0, ma float("abc") dà errore.
    except (TypeError, ValueError):  # >> Cattura i due errori possibili della conversione, scritti in una tupla: TypeError per un tipo che non si può convertire (per esempio una lista) e ValueError per un testo non numerico.
        return None  # >> In quel caso il chiamante riceve None invece di un errore.
    if number != number or number in (float("inf"), float("-inf")):  # >> Controlla i numeri "speciali": number != number è vero solo per NaN ("not a number", il valore mancante di pandas), perché NaN è l'unico valore diverso da se stesso; poi controlla se è infinito positivo o negativo.
        return None  # >> Per NaN e infinito il chiamante riceve None: SQLite salverebbe NaN in modo poco chiaro e i calcoli delle pagine darebbero risultati sbagliati.
    return number  # >> Il chiamante riceve il numero valido.


def _parse_dates(series: pd.Series) -> pd.Series:  # >> FUNZIONE: trasforma una colonna di date scritte in vari formati in vere date di pandas e toglie il fuso orario, tenendo il giorno di calendario locale, come dice la docstring; la chiama _prepare_frame di questo file; nella dashboard non si vede, ma garantisce che ogni prezzo sia salvato con il giorno giusto. HOW TO SAY IT: "_parse_dates converts a column of dates in any format into real dates and removes the time zone, so every price is stored on the right calendar day."
    """Parse dates and drop the timezone (keeps the local calendar day)."""
    try:  # >> Apre un blocco protetto, perché date con fusi orari misti fanno fallire la prima conversione.
        dates = pd.to_datetime(series, errors="coerce")  # >> pd.to_datetime converte i valori in date; errors="coerce" trasforma i valori non leggibili in NaT ("not a time", la data mancante) invece di dare errore.
        tz = dates.dt.tz  # >> Legge il fuso orario della colonna con l'accessore .dt, che dà accesso alle proprietà delle date di una Series; è None se le date non hanno fuso.
    except (ValueError, TypeError, AttributeError):  # >> Se la conversione fallisce, per esempio perché la colonna mescola fusi diversi, cattura uno di questi tre errori, ...
        dates = pd.to_datetime(series, errors="coerce", utc=True)  # >> ... e riprova con utc=True, che porta tutte le date al fuso universale e quindi funziona anche con fusi misti.
        tz = dates.dt.tz  # >> Legge il fuso, che ora è UTC.
    if tz is not None:  # >> Se le date hanno un fuso orario, ...
        dates = dates.dt.tz_localize(None)  # >> ... lo toglie con .dt.tz_localize(None), tenendo l'orario così com'è: si conserva il giorno di calendario locale, quello in cui la borsa era aperta.
    return dates  # >> _prepare_frame riceve la colonna di date pulite, senza fuso.


def _prepare_frame(data: Any, columns: list[str],  # >> FUNZIONE: "normalizza" qualsiasi tabella o serie ricevuta da una fonte nel formato che il database si aspetta: una colonna "date" come testo AAAA-MM-GG più le colonne richieste, con nomi in minuscolo e senza spazi; riceve i dati, la lista delle colonne volute e, sulla riga seguente, un dizionario facoltativo di nomi alternativi; la chiamano upsert_prices e upsert_dividends di questo file; nella dashboard non si vede, ma è il motivo per cui dati di fonti diverse finiscono tutti nello stesso formato. HOW TO SAY IT: "_prepare_frame normalises whatever a provider returns into one standard table: a date column as text plus the expected columns, with clean lower-case names. Missing columns are added as empty, so saving never fails."
                   aliases: Optional[dict[str, str]] = None) -> pd.DataFrame:  # >> aliases è un dizionario facoltativo di nomi da rinominare, per esempio {"dividends": "amount"}; "-> pd.DataFrame" dice che il risultato è una tabella pandas.
    """Normalise any provider DataFrame/Series to: 'date' (str) + columns."""
    empty = pd.DataFrame(columns=["date"] + columns)  # >> Prepara una tabella vuota con la colonna date e le colonne richieste, da restituire in tutti i casi in cui non ci sono dati utilizzabili.
    if data is None:  # >> Se non sono arrivati dati, ...
        return empty  # >> ... il chiamante riceve la tabella vuota, e salverà zero righe.
    if isinstance(data, pd.Series):  # >> Se i dati sono una Series, una colonna singola come i dividendi di Yahoo, ...
        data = data.to_frame(name=str(data.name or columns[0]))  # >> ... la trasforma in una tabella di una colonna con .to_frame, usando il nome della serie oppure, se non ha nome, la prima colonna richiesta.
    if not isinstance(data, pd.DataFrame) or data.empty:  # >> Se i dati non sono una tabella pandas oppure la tabella è vuota, ...
        return empty  # >> ... il chiamante riceve la tabella vuota.

    df = data.copy()  # >> Fa una copia della tabella con .copy(), così le modifiche seguenti non toccano l'originale della fonte, che chi chiama potrebbe ancora usare.
    index_name = str(df.index.name).lower() if df.index.name else ""  # >> Legge il nome dell'indice delle righe in minuscolo, per esempio "date"; se l'indice non ha nome usa la stringa vuota.
    if isinstance(df.index, pd.DatetimeIndex) or index_name in ("date", "datetime", "ex_date"):  # >> Se le righe sono indicizzate per data (un DatetimeIndex) oppure l'indice si chiama date, datetime o ex_date, ...
        df = df.reset_index()  # >> ... .reset_index() trasforma l'indice in una colonna normale, così le date diventano una colonna come le altre e si possono pulire e salvare.
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]  # >> Rinomina tutte le colonne con una list comprehension: testo, senza spazi ai lati, minuscolo e con "_" al posto degli spazi; per esempio "Adj Close" diventa "adj_close" e "Close" diventa "close", i nomi del database.

    renames = {"datetime": "date", "ex_date": "date", "timestamp": "date", "index": "date"}  # >> Un dizionario di rinomine standard: vari nomi possibili della colonna delle date diventano tutti "date"; "index" è il nome che reset_index dà a un indice senza nome.
    if aliases:  # >> Se il chiamante ha passato altre rinomine, ...
        renames.update(aliases)  # >> ... le aggiunge al dizionario con .update.
    df = df.rename(columns={k: v for k, v in renames.items()  # >> Applica le rinomine con .rename, ma solo quelle utili: la dict comprehension tiene una rinomina solo se la colonna di partenza esiste e quella di arrivo non c'è già; la condizione continua sulla riga seguente.
                            if k in df.columns and v not in df.columns})  # >> Seconda parte della condizione: k in df.columns e v not in df.columns; senza il secondo controllo si potrebbero creare due colonne con lo stesso nome.
    if "date" not in df.columns:  # >> Se dopo tutto questo non c'è una colonna date, i dati non si possono salvare, ...
        return empty  # >> ... e il chiamante riceve la tabella vuota.

    df["date"] = _parse_dates(df["date"]).dt.strftime("%Y-%m-%d")  # >> Converte la colonna delle date con _parse_dates e la riscrive come testo "AAAA-MM-GG" con .dt.strftime, il formato in cui le date sono salvate nel database.
    df = df.dropna(subset=["date"]).drop_duplicates(subset="date", keep="last")  # >> Toglie le righe senza data (.dropna sulla colonna date) e poi le date ripetute (.drop_duplicates), tenendo l'ultima; senza, salvare due righe con lo stesso giorno violerebbe la chiave unica della tabella.
    for col in columns:  # >> Ciclo su ogni colonna richiesta, ...
        if col not in df.columns:  # >> ... se manca nella tabella, ...
            df[col] = None  # >> ... la aggiunge piena di None: per esempio una fonte senza adj_close avrà quella colonna vuota, come prevede la docstring di service.py.
    return df[["date"] + columns]  # >> Il chiamante riceve una tabella con esattamente la colonna date e le colonne richieste, nell'ordine giusto per l'INSERT SQL; le colonne extra della fonte vengono scartate.


# -------------------------------------------------------------- repository
class Repository:  # >> CLASSE: è il "livello di accesso ai dati": l'unica classe della piattaforma che scrive ed esegue SQL sul database SQLite, con metodi per mercati, titoli, prezzi, dividendi, fondamentali, curve, registro degli aggiornamenti e utenti; la crea main.py (repository = Repository()) e la usano DataService in service.py, seed.py, il login in auth/service.py e manage.py; nella dashboard non si vede direttamente, ma ogni dato mostrato è stato letto da uno dei suoi metodi. HOW TO SAY IT: "Repository is the data access layer: it is the only place in the project that runs SQL. All the other parts read and write the database through its methods, so if we changed the database we would only change this class."
    """All reads/writes of the platform database."""

    def __init__(self, db_path: Optional[str | Path] = None) -> None:  # >> FUNZIONE: è il costruttore, eseguito quando si crea un Repository; riceve db_path, il percorso facoltativo del file del database (str | Path vuol dire testo oppure Path; se manca si usa quello di default, data/platform.db); salva il percorso e si assicura che le tabelle esistano; lo chiamano main.py, seed.py, service.py, database.py, auth e i test; nella dashboard non si vede niente. HOW TO SAY IT: "The constructor stores the path of the database file and calls init_db, which creates the tables if they are missing, so the app never crashes on a brand-new database."
        self.db_path = Path(db_path) if db_path else None  # >> Salva il percorso come Path se è stato passato, altrimenti None, che get_connection interpreterà come "usa il database di default".
        init_db(self.db_path)  # make sure tables exist: never crash on a fresh DB  # >> Chiama init_db di database.py per creare le tabelle mancanti; come dice il commento degli autori, così l'app non va mai in errore con un database nuovo e vuoto.

    def _conn(self):  # >> FUNZIONE: apre e restituisce una nuova connessione al database; il trattino basso iniziale dice che è interna alla classe; la usano tutti i metodi di questo file dentro un blocco "with self._conn() as conn:"; nella dashboard non si vede. HOW TO SAY IT: "_conn opens a new connection to the database file. Every method uses it in a with block, so the connection is always committed and closed at the end."
        return get_connection(self.db_path)  # >> Il chiamante riceve la connessione creata da get_connection di database.py con il percorso del database; viene aperta una connessione nuova per ogni operazione, il modo più sicuro con SQLite quando più thread (come quello dell'aggiornamento) lavorano insieme.

    # ---------------------------------------------------------- exchanges
    def upsert_exchange(self, code: str, name: str, asset_class: str,  # >> FUNZIONE: inserisce un mercato nella tabella exchange oppure, se il codice esiste già, lo aggiorna ("upsert" = update + insert), e restituisce il suo id; riceve codice, nome e classe e, sulle righe seguenti, regione, paese, valuta e indice di riferimento facoltativi; la chiamano _seed_exchange e seed_from_csv in seed.py; nella dashboard il risultato sono i mercati del menu Market. HOW TO SAY IT: "upsert_exchange inserts a market or updates it if its code already exists, using SQL INSERT ON CONFLICT DO UPDATE. Optional fields that are not given keep the value already stored, and it returns the id of the market."
                        region: Optional[str] = None, country: Optional[str] = None,  # >> Regione e paese, facoltativi (= None).
                        currency: Optional[str] = None,  # >> Valuta, facoltativa.
                        benchmark_symbol: Optional[str] = None) -> int:  # >> Simbolo dell'indice di riferimento, facoltativo; "-> int" dice che restituisce l'id del mercato, un numero intero.
        code = code.strip().upper()  # >> Normalizza il codice: toglie gli spazi e lo mette in maiuscolo, così "bit " e "BIT" sono lo stesso mercato e non si creano doppioni.
        with self._conn() as conn:  # >> "with self._conn() as conn:" apre una connessione e la usa nel blocco sotto; get_connection di database.py è un "context manager", cioè un oggetto pensato per il with: alla fine del blocco conferma le modifiche (commit) se tutto è andato bene, le annulla (rollback) se c'è stato un errore e chiude sempre la connessione; così nessun metodo può dimenticare di salvare o di chiudere.
            conn.execute(  # >> Esegue la query SQL scritta nella stringa tra triple virgolette delle righe seguenti: INSERT INTO exchange (...) VALUES (?, ...) inserisce una riga, dove ogni ? è un segnaposto riempito con i valori della riga 135; ON CONFLICT(code) DO UPDATE SET dice che se esiste già un mercato con lo stesso codice (il codice è unico) va aggiornato invece di dare errore; excluded indica i valori che si stava cercando di inserire; COALESCE(excluded.region, region) tiene il valore già salvato quando quello nuovo è NULL, così un seed senza regione non cancella una regione già nota.
                """INSERT INTO exchange
                       (code, name, asset_class, region, country, currency, benchmark_symbol)
                   VALUES (?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(code) DO UPDATE SET
                       name = excluded.name,
                       asset_class = excluded.asset_class,
                       region = COALESCE(excluded.region, region),
                       country = COALESCE(excluded.country, country),
                       currency = COALESCE(excluded.currency, currency),
                       benchmark_symbol = COALESCE(excluded.benchmark_symbol, benchmark_symbol)""",  # >> Ultima riga della query SQL: anche il simbolo di riferimento resta quello già salvato se il nuovo è NULL; le triple virgolette chiudono la stringa e la virgola la separa dall'argomento seguente di execute.
                (code, name, asset_class, region, country, currency, benchmark_symbol),  # >> La tupla dei valori che SQLite mette al posto dei sette ? della query, nello stesso ordine; usare i segnaposto invece di scrivere i valori dentro il testo SQL impedisce la SQL injection e gestisce da solo apici e caratteri speciali.
            )
            row = conn.execute("SELECT id FROM exchange WHERE code = ?", (code,)).fetchone()  # >> Rilegge l'id del mercato appena inserito o aggiornato con una SELECT sul codice; .fetchone() prende la prima (e unica) riga del risultato.
        return int(row["id"])  # >> seed.py riceve l'id del mercato come numero intero; row["id"] funziona perché la connessione restituisce righe a cui si accede per nome di colonna.

    def get_exchange(self, code_or_name: str) -> Optional[dict]:  # >> FUNZIONE: cerca un mercato per codice oppure per nome, senza badare a maiuscole e minuscole, e restituisce il suo dizionario (id, codice, nome, classe, regione, paese, valuta, indice) oppure None; la chiamano seed.py (_seed_exchange, _seed_instrument, seed_from_csv) e upsert_instrument di questo file; nella dashboard non si vede direttamente. HOW TO SAY IT: "get_exchange finds a market by its code or its name, ignoring the case, and returns it as a dictionary, or None if it does not exist."
        key = (code_or_name or "").strip()  # >> Pulisce il testo ricevuto: "code_or_name or """ usa la stringa vuota se è None, così .strip() non dà errore.
        if not key:  # >> Se il testo è vuoto non ha senso cercare, ...
            return None  # >> ... e il chiamante riceve None.
        with self._conn() as conn:  # >> Apre la connessione al database con il with, che alla fine la chiude da solo.
            row = conn.execute(  # >> Esegue una SELECT e salva in row il risultato; la query è sulla riga seguente.
                "SELECT * FROM exchange WHERE UPPER(code) = UPPER(?) OR UPPER(name) = UPPER(?)",  # >> La query: prende tutte le colonne (SELECT *) dalla tabella exchange dove il codice OPPURE il nome coincidono con il testo cercato, confrontati entrambi in maiuscolo con UPPER, così "bit", "BIT" e "Borsa Italiana" funzionano tutti; i due ? sono segnaposto.
                (key, key),  # >> I valori dei due segnaposto: lo stesso testo due volte, uno per il codice e uno per il nome.
            ).fetchone()  # >> .fetchone() prende la prima riga del risultato, oppure None se non c'è.
        return dict(row) if row else None  # >> Il chiamante riceve la riga trasformata in un normale dizionario con dict(row), più comodo da usare e da modificare, oppure None se il mercato non esiste.

    def get_exchanges(self, asset_class: Optional[str] = None) -> list[dict]:  # >> FUNZIONE: restituisce la lista di tutti i mercati, ognuno come dizionario, ordinati per classe, regione e nome, facoltativamente solo quelli di una classe; la chiamano create_app in ui/app.py (per il menu Market), equity.py e _price_view.py; nella dashboard sono le voci del menu Market e dei selettori di mercato. HOW TO SAY IT: "get_exchanges returns all the markets, optionally only one asset class, sorted by class, region and name. The top menu of the dashboard is built from this list."
        sql, params = "SELECT * FROM exchange", []  # >> Prepara la query di base e la lista vuota dei suoi parametri, assegnando due variabili in una riga.
        if asset_class:  # >> Se è stata chiesta una classe, ...
            sql += " WHERE asset_class = ?"  # >> ... aggiunge alla query la condizione WHERE con un segnaposto; "+=" su una stringa la allunga.
            params.append(asset_class)  # >> ... e aggiunge il valore della classe alla lista dei parametri, nello stesso ordine dei segnaposto.
        sql += " ORDER BY asset_class, region, name"  # >> Aggiunge l'ordinamento: ORDER BY asset_class, region, name; è grazie a questo che nel menu i mercati appaiono raggruppati per regione e in ordine alfabetico.
        with self._conn() as conn:  # >> Apre la connessione.
            return [dict(r) for r in conn.execute(sql, params).fetchall()]  # >> Il chiamante riceve la lista dei mercati: .fetchall() prende tutte le righe e la list comprehension le trasforma una per una in dizionari.

    # -------------------------------------------------------- instruments
    def upsert_instrument(self, symbol: str, exchange_code: str, name: Optional[str] = None,  # >> FUNZIONE: inserisce un titolo nella tabella instrument o lo aggiorna se esiste già lo stesso simbolo nello stesso mercato, e restituisce il suo id, oppure None se il mercato non esiste; riceve simbolo, codice del mercato e, facoltativi, nome, classe, valuta, settore, ISIN, simbolo per la fonte e tipo; la chiama _seed_instrument in seed.py; nella dashboard il risultato sono i titoli che si scelgono nelle pagine. HOW TO SAY IT: "upsert_instrument inserts a security or updates it when the same symbol already exists in the same market. Fields that are not given keep their stored value, and a new security without a type becomes a stock."
                          asset_class: Optional[str] = None, currency: Optional[str] = None,  # >> Parametri facoltativi: classe di attività e valuta.
                          sector: Optional[str] = None, isin: Optional[str] = None,  # >> Settore e ISIN, il codice internazionale del titolo.
                          provider_symbol: Optional[str] = None,  # >> Il simbolo da usare con la fonte dati, per esempio "ENI.MI".
                          instrument_type: Optional[str] = None) -> Optional[int]:  # >> Il tipo di titolo; "-> Optional[int]" vuol dire che restituisce l'id oppure None.
        """Insert or update a security. instrument_type: stock | etf | index | future | fx | rate
        (None = keep the current value, 'stock' for a new row)."""
        exchange = self.get_exchange(exchange_code)  # >> Cerca il mercato del titolo con get_exchange, che accetta codice o nome.
        if exchange is None:  # >> Se il mercato non esiste, il titolo non si può collegare a niente, ...
            log.warning("Unknown exchange %r for symbol %r: skipped", exchange_code, symbol)  # >> ... scrive un avviso nel terminale; %r scrive il valore tra apici, comodo per vedere spazi nascosti, per esempio "Unknown exchange 'XYZ' for symbol 'AAPL': skipped".
            return None  # >> ... e seed.py riceve None, che non conta come titolo salvato.
        symbol = symbol.strip()  # >> Toglie gli spazi ai lati del simbolo, così " AAPL" e "AAPL" non diventano due titoli diversi.
        with self._conn() as conn:  # >> Apre la connessione.
            conn.execute(  # >> Esegue la query SQL scritta nella stringa delle righe seguenti: INSERT INTO instrument inserisce il titolo con 9 segnaposto; per il tipo usa COALESCE(?, 'stock'), cioè "stock" se il tipo è NULL; ON CONFLICT(exchange_id, symbol) DO UPDATE dice che se nello stesso mercato c'è già quel simbolo (coppia unica) va aggiornato: ogni campo usa COALESCE(nuovo, vecchio), così i valori mancanti non cancellano quelli salvati, mentre la classe viene sempre aggiornata.
                """INSERT INTO instrument
                       (exchange_id, symbol, provider_symbol, isin, name, asset_class, currency,
                        sector, instrument_type)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, 'stock'))
                   ON CONFLICT(exchange_id, symbol) DO UPDATE SET
                       provider_symbol = COALESCE(excluded.provider_symbol, provider_symbol),
                       isin = COALESCE(excluded.isin, isin),
                       name = COALESCE(excluded.name, name),
                       asset_class = excluded.asset_class,
                       currency = COALESCE(excluded.currency, currency),
                       sector = COALESCE(excluded.sector, sector),
                       instrument_type = COALESCE(?, instrument_type),
                       is_active = 1""",  # >> Ultima riga della query: is_active = 1 riattiva il titolo se era stato disattivato; le triple virgolette chiudono la stringa SQL.
                (exchange["id"], symbol, provider_symbol, isin, name,  # >> La tupla dei valori dei segnaposto, nello stesso ordine della query: id del mercato, simbolo, simbolo per la fonte, ISIN, nome, ...
                 asset_class or exchange["asset_class"], currency, sector,  # >> ... la classe (quella passata oppure, grazie a "or", quella del mercato: per esempio un titolo di Borsa Italiana senza classe diventa "equity"), la valuta, il settore, ...
                 instrument_type, instrument_type),  # >> ... e il tipo, scritto DUE volte perché la query ha due segnaposto per il tipo: uno nell'INSERT e uno nell'UPDATE.
            )
            row = conn.execute(  # >> Rilegge l'id del titolo appena inserito o aggiornato; la query è sulla riga seguente.
                "SELECT id FROM instrument WHERE exchange_id = ? AND symbol = ?",  # >> La SELECT cerca il titolo per id del mercato e simbolo, la stessa coppia unica usata dall'ON CONFLICT.
                (exchange["id"], symbol),  # >> I due valori dei segnaposto.
            ).fetchone()  # >> Prende la prima riga del risultato.
        return int(row["id"])  # >> _seed_instrument in seed.py riceve l'id del titolo come numero intero e lo usa per contare i titoli salvati.

    def get_instrument(self, symbol: str, exchange_code: Optional[str] = None) -> Optional[dict]:  # >> FUNZIONE: cerca un titolo per simbolo e, facoltativo, per codice del mercato, e restituisce il suo dizionario con in più il codice e il nome del mercato, oppure None; la chiamano _resolve in service.py, home.py, seed.py e get_benchmark; nella dashboard serve a trovare il titolo scelto dall'utente prima di leggerne i prezzi. HOW TO SAY IT: "get_instrument finds a security by its symbol, and optionally by market, because the same symbol could exist on two markets. It returns the row with the market code and name, or None."
        sql, params = _INSTRUMENT_SELECT + " WHERE UPPER(i.symbol) = UPPER(?)", [symbol]  # >> Costruisce la query partendo da _INSTRUMENT_SELECT (titolo più codice e nome del mercato) con la condizione sul simbolo, confrontato in maiuscolo; i parametri partono con il solo simbolo.
        if exchange_code:  # >> Se è stato indicato anche il mercato, ...
            sql += " AND UPPER(e.code) = UPPER(?)"  # >> ... aggiunge la condizione sul codice del mercato, collegata con AND alla precedente.
            params.append(exchange_code)  # >> ... e il valore del mercato ai parametri.
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute(sql + " LIMIT 1", params).fetchone()  # >> Esegue la query con LIMIT 1, che chiede al massimo una riga: se lo stesso simbolo fosse in due mercati e il mercato non è indicato, prende la prima.
        return dict(row) if row else None  # >> Il chiamante riceve il titolo come dizionario, oppure None se non esiste.

    def get_instrument_by_id(self, instrument_id: int) -> Optional[dict]:  # >> FUNZIONE: legge un titolo dal suo id numerico e restituisce il suo dizionario, oppure None; la chiamano le pagine equity.py, _common.py, commodities.py, _price_view.py e _compare.py, perché nei menu delle pagine il valore scelto è l'id del titolo; nella dashboard serve per il titolo selezionato nel menu a tendina. HOW TO SAY IT: "get_instrument_by_id reads a security from its numeric id. The dropdown menus of the pages store the id, so the callbacks use this method to get the full security back."
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute(_INSTRUMENT_SELECT + " WHERE i.id = ?", (instrument_id,)).fetchone()  # >> Esegue _INSTRUMENT_SELECT con la condizione sull'id; (instrument_id,) è una tupla di un solo valore, la virgola è obbligatoria.
        return dict(row) if row else None  # >> La pagina riceve il titolo come dizionario, oppure None se l'id non esiste.

    def get_instruments(self, exchange_code: Optional[str] = None,  # >> FUNZIONE: restituisce la lista dei titoli di un mercato o di una classe, ordinata per mercato e simbolo; come spiega la docstring esclude gli indici di riferimento, che non devono contare come titoli nelle statistiche, a meno che include_indices sia True; la chiamano tutte le pagine dei mercati (per riempire i menu dei titoli), refresh.py e update_all in service.py; nella dashboard sono le voci dei menu a tendina dei titoli. HOW TO SAY IT: "get_instruments returns the securities of a market or an asset class, building the WHERE clause only from the filters that are given. Benchmark indices are excluded by default, so they never count as securities in market statistics."
                        asset_class: Optional[str] = None, active_only: bool = True,  # >> Parametri facoltativi: la classe di attività e active_only, che di default tiene solo i titoli attivi.
                        include_indices: bool = False) -> list[dict]:  # >> include_indices, di default False, decide se includere gli indici di riferimento; "-> list[dict]" dice che restituisce una lista di dizionari.
        """Securities of a market/asset class.

        Benchmark indices (type 'index' used as benchmark_symbol by at least one market) are
        excluded unless include_indices=True, so they never count as securities in market
        statistics. Other indices (e.g. ^VIX on CBOE_OPT) are always returned."""
        where, params = [], []  # >> Due liste vuote: le condizioni da mettere nel WHERE e i valori dei loro segnaposto.
        if exchange_code:  # >> Se è stato indicato un mercato, ...
            where.append("UPPER(e.code) = UPPER(?)")  # >> ... aggiunge la condizione sul codice del mercato, in maiuscolo.
            params.append(exchange_code)  # >> ... e il suo valore ai parametri.
        if asset_class:  # >> Se è stata indicata una classe, ...
            where.append("i.asset_class = ?")  # >> ... aggiunge la condizione sulla classe del titolo.
            params.append(asset_class)  # >> ... e il suo valore.
        if active_only:  # >> Se si vogliono solo i titoli attivi, ...
            where.append("i.is_active = 1")  # >> ... aggiunge la condizione is_active = 1, che non ha bisogno di parametri.
        if not include_indices:  # >> Se gli indici di riferimento non vanno inclusi, ...
            where.append(_NOT_BENCHMARK)  # >> ... aggiunge la condizione _NOT_BENCHMARK definita in cima al file.
        sql = _INSTRUMENT_SELECT + (" WHERE " + " AND ".join(where) if where else "")  # >> Costruisce la query: se ci sono condizioni le unisce con " AND " (" AND ".join(lista) mette AND tra gli elementi) dopo WHERE, altrimenti non aggiunge niente; costruire il WHERE solo con i filtri richiesti evita di scrivere una query diversa per ogni combinazione.
        sql += " ORDER BY e.code, i.symbol"  # >> Aggiunge l'ordinamento per codice del mercato e simbolo, l'ordine dei titoli nei menu.
        with self._conn() as conn:  # >> Apre la connessione.
            return [dict(r) for r in conn.execute(sql, params).fetchall()]  # >> Il chiamante riceve la lista dei titoli come dizionari.

    def get_benchmark(self, exchange_code: str) -> Optional[dict]:  # >> FUNZIONE: restituisce l'indice di riferimento di un mercato, per esempio il FTSE MIB per Borsa Italiana, come dizionario del titolo, oppure None; come dice la docstring l'indice può stare in un altro mercato (ARCA usa ^GSPC, salvato sotto NYSE); la chiama equity.py; nella dashboard è la linea di confronto con l'indice nei grafici e nelle statistiche della pagina Equity. HOW TO SAY IT: "get_benchmark returns the benchmark index of a market, by joining the market's benchmark symbol with the instrument table. The index can be stored under another market, for example ARCA uses the S&P 500 stored under NYSE."
        """The benchmark index of a market (instrument dict, like get_instrument), or None.

        The index can belong to another market (e.g. ARCA uses ^GSPC, stored under NYSE).
        """
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute(  # >> Esegue la query della stringa sulle righe seguenti: parte dal mercato richiesto (alias x), con un primo JOIN trova il titolo il cui simbolo è il benchmark_symbol del mercato, con un secondo JOIN aggiunge il codice e il nome del mercato in cui l'indice è salvato; ORDER BY (i.instrument_type = 'index') DESC mette per primi i titoli di tipo index, nel caso lo stesso simbolo esistesse anche come altro tipo, e LIMIT 1 ne tiene uno solo.
                """SELECT i.*, e.code AS exchange_code, e.name AS exchange_name
                   FROM exchange x
                   JOIN instrument i ON UPPER(i.symbol) = UPPER(x.benchmark_symbol)
                   JOIN exchange e ON e.id = i.exchange_id
                   WHERE UPPER(x.code) = UPPER(?)
                   ORDER BY (i.instrument_type = 'index') DESC
                   LIMIT 1""", (exchange_code or "",)).fetchone()  # >> Fine della query e valore del segnaposto: il codice del mercato, o la stringa vuota se è None; .fetchone() prende la riga.
        return dict(row) if row else None  # >> equity.py riceve l'indice come dizionario, oppure None se il mercato non ha un indice di riferimento.

    # ------------------------------------------------------------- prices
    def upsert_prices(self, instrument_id: int, data: Any, source: str = "") -> int:  # >> FUNZIONE: salva nella tabella price i prezzi giornalieri di un titolo ricevuti da una fonte, accettando tabelle nel formato di yfinance, e restituisce il numero di righe scritte; ogni riga è sostituita se esiste già lo stesso giorno; la chiamano update_prices e refresh_prices in service.py; nella dashboard sono i prezzi di tutti i grafici. HOW TO SAY IT: "upsert_prices saves the daily prices of one security. It normalises the table, converts every value to a clean number, drops the days without a closing price, and writes all the rows at once with INSERT OR REPLACE."
        """Save OHLCV rows. Accepts yfinance-style DataFrames. Returns rows written."""
        df = _prepare_frame(data, PRICE_COLUMNS)  # >> Normalizza i dati ricevuti con _prepare_frame: colonna date come testo più le sei colonne del database.
        if df.empty:  # >> Se non c'è niente da salvare, ...
            return 0  # >> ... il servizio riceve 0 righe, che _run registra come "empty".
        for col in PRICE_COLUMNS:  # >> Ciclo sulle sei colonne dei prezzi, ...
            df[col] = pd.to_numeric(df[col], errors="coerce")  # >> ... e converte ognuna in numeri con pd.to_numeric; errors="coerce" trasforma in NaN ciò che non è un numero invece di dare errore.
        df["close"] = df["close"].fillna(df["adj_close"])  # >> Se manca la chiusura la riempie con la chiusura rettificata: .fillna(altra_colonna) sostituisce i valori mancanti con quelli dell'altra colonna nella stessa riga.
        df = df.dropna(subset=["close"])  # >> Toglie le righe che anche così non hanno una chiusura: un giorno senza prezzo di chiusura non serve a nessun grafico o calcolo.
        if df.empty:  # >> Se dopo la pulizia non resta niente, ...
            return 0  # >> ... il servizio riceve 0.
        now = _now()  # >> L'ora attuale, uguale per tutte le righe, da salvare nella colonna updated_at.
        rows = [  # >> Costruisce la lista rows, una tupla per ogni giorno, con una list comprehension scritta sulle righe seguenti.
            (instrument_id, r.date, *(_to_float(getattr(r, c)) for c in PRICE_COLUMNS), source, now)  # >> Ogni tupla contiene l'id del titolo, la data, i sei prezzi convertiti con _to_float (getattr(r, c) legge la colonna c della riga) e, grazie all'asterisco "*" che "spacchetta" i valori dentro la tupla, poi la fonte e l'ora di aggiornamento.
            for r in df.itertuples(index=False)  # >> df.itertuples(index=False) scorre la tabella riga per riga, dando ogni riga come un piccolo oggetto con le colonne come attributi (r.date, r.close...), più veloce di altri modi di scorrere una tabella.
        ]
        with self._conn() as conn:  # >> Apre la connessione.
            conn.executemany(  # >> .executemany esegue la stessa query una volta per ogni tupla di rows, in un'unica operazione, molto più veloce che chiamare execute migliaia di volte; la query è sulle righe seguenti.
                """INSERT OR REPLACE INTO price
                   (instrument_id, date, open, high, low, close, adj_close, volume, source, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)  # >> Fine della query: INSERT OR REPLACE INTO price inserisce la riga oppure, se esiste già lo stesso titolo e giorno, la sostituisce interamente; è così che una serie ricostruita sovrascrive i prezzi vecchi; i 10 ? corrispondono ai 10 valori di ogni tupla e rows è la lista di tutte le tuple.
        return len(rows)  # >> Il servizio riceve il numero di righe scritte, len(rows), che _run usa per registrare "ok" e refresh_prices per contare i titoli aggiornati.

    def get_prices(self, instrument_id: int, start: Any = None, end: Any = None) -> pd.DataFrame:  # >> FUNZIONE: legge dal database i prezzi giornalieri di un titolo, facoltativamente tra start ed end, e li restituisce come DataFrame con le date come indice e le colonne open, high, low, close, adj_close, volume (vuoto se non ci sono dati); la chiama get_prices di service.py, che è usato da home.py e da tutte le pagine dei mercati; nella dashboard sono le linee dei grafici dei prezzi e la base di tutte le statistiche. HOW TO SAY IT: "get_prices reads the daily prices of one security from the database, optionally between two dates, and returns them as a pandas DataFrame indexed by date. All the charts and statistics start from this table."
        """Return prices as DataFrame indexed by date (empty frame if no data)."""
        sql = "SELECT date, open, high, low, close, adj_close, volume FROM price WHERE instrument_id = ?"  # >> La query di base: le sette colonne della tabella price per il titolo indicato dal segnaposto ?.
        params: list = [instrument_id]  # >> La lista dei parametri, che parte con l'id del titolo; ": list" è solo un'etichetta di tipo.
        if start:  # >> Se è stata indicata una data di inizio, ...
            sql += " AND date >= ?"  # >> ... aggiunge la condizione date >= ?; il confronto tra testi funziona perché le date sono salvate come "AAAA-MM-GG", e in questo formato l'ordine alfabetico è anche quello cronologico.
            params.append(str(start)[:10])  # >> ... e aggiunge la data: str(start)[:10] la trasforma in testo e tiene i primi 10 caratteri, così sia "2024-01-31" sia una data pandas con l'ora come "2024-01-31 00:00:00" diventano "2024-01-31".
        if end:  # >> Se è stata indicata una data di fine, ...
            sql += " AND date <= ?"  # >> ... aggiunge la condizione date <= ?, che include il giorno finale.
            params.append(str(end)[:10])  # >> ... e la data finale tagliata a 10 caratteri.
        sql += " ORDER BY date"  # >> Ordina per data, dal più vecchio al più recente, l'ordine che serve a grafici e calcoli dei rendimenti.
        with self._conn() as conn:  # >> Apre la connessione.
            rows = conn.execute(sql, params).fetchall()  # >> Esegue la query e prende tutte le righe con .fetchall().
        df = pd.DataFrame([tuple(r) for r in rows], columns=["date"] + PRICE_COLUMNS)  # >> Crea il DataFrame: ogni riga del database diventa una tupla con tuple(r), e columns dà i nomi delle colonne; se non ci sono righe si ottiene una tabella vuota ma con le colonne giuste.
        df["date"] = pd.to_datetime(df["date"])  # >> Converte la colonna date da testo a vere date di pandas con pd.to_datetime, necessarie per i grafici con l'asse del tempo e per i raggruppamenti per settimana o mese.
        return df.set_index("date")  # >> Il chiamante riceve la tabella con la colonna date trasformata in indice delle righe con .set_index("date"), il formato standard per le serie temporali in pandas.

    def get_market_prices(self, exchange_code: str, start: Any = None, end: Any = None,  # >> FUNZIONE: legge con UNA sola query i prezzi di tutti i titoli di un mercato, esclusi gli indici di riferimento, e restituisce una tabella "larga": una riga per data e una colonna per simbolo, con il valore del campo scelto; la chiama get_market_prices di service.py, usato da equity.py e _price_view.py; nella dashboard serve per la vista "Whole market" e per le date disponibili. HOW TO SAY IT: "get_market_prices reads the prices of every security of a market in a single query and pivots them into a wide table, with one column per symbol. The join order is forced with a cross join, which makes the query about fifteen times faster."
                          field: str = "close") -> pd.DataFrame:  # >> field sceglie la colonna dei prezzi da leggere, "close" di default; il risultato è un DataFrame.
        """Prices of all the securities of a market in ONE query (benchmark indices excluded).

        Returns a wide DataFrame: index = date (DatetimeIndex), one column per symbol,
        values = `field` (one of PRICE_COLUMNS). Missing values are NaN.
        Empty DataFrame if the market does not exist or has no data.
        """
        if field not in PRICE_COLUMNS:  # column names cannot be SQL parameters: whitelist  # >> Controlla che il campo richiesto sia una delle colonne dei prezzi: come dice il commento degli autori, i nomi delle colonne non possono essere passati come parametri SQL (?), quindi il campo andrà scritto direttamente nel testo della query, e questa "lista bianca" impedisce che un testo arbitrario finisca nel codice SQL.
            raise ValueError(f"Unknown price field: {field!r} (use one of {PRICE_COLUMNS})")  # >> Se il campo non è valido solleva un ValueError con un messaggio chiaro; {field!r} nella f-string scrive il valore tra apici.
        # Join order matters for speed: market -> its securities -> their prices.
        # CROSS JOIN tells SQLite to keep this order, so the prices are read through
        # the primary key (instrument_id, date) instead of scanning the whole table
        # (about 15x faster on the full database).
        sql = (f"SELECT p.date, i.symbol, p.{field} AS value "  # >> Costruisce la query con stringhe unite da Python: la prima è una f-string che mette il nome della colonna scelta, per esempio p.close, rinominata value; per ogni prezzo prende data, simbolo e valore.
               "FROM exchange e "  # >> Parte dalla tabella dei mercati, con alias e.
               "JOIN instrument i ON i.exchange_id = e.id "  # >> Unisce i titoli di quel mercato con JOIN, confrontando il loro exchange_id con l'id del mercato.
               "CROSS JOIN price p ON p.instrument_id = i.id "  # >> Unisce i prezzi di quei titoli; come spiegano gli autori nei commenti sopra, CROSS JOIN in SQLite obbliga a mantenere quest'ordine (mercato, titoli, prezzi), così i prezzi vengono letti attraverso la chiave primaria (instrument_id, date) invece di scorrere tutta la tabella: circa 15 volte più veloce.
               f"WHERE UPPER(e.code) = UPPER(?) AND i.is_active = 1 AND {_NOT_BENCHMARK}")  # >> La condizione: il mercato richiesto (in maiuscolo), solo titoli attivi e senza indici di riferimento, inserendo con la f-string la condizione _NOT_BENCHMARK definita in cima al file.
        params: list = [exchange_code or ""]  # >> La lista dei parametri con il codice del mercato, o la stringa vuota se è None.
        if start:  # >> Se c'è una data di inizio, ...
            sql += " AND p.date >= ?"  # >> ... aggiunge la condizione sulla data del prezzo, ...
            params.append(str(start)[:10])  # >> ... e la data tagliata a 10 caratteri.
        if end:  # >> Se c'è una data di fine, ...
            sql += " AND p.date <= ?"  # >> ... aggiunge la condizione corrispondente, ...
            params.append(str(end)[:10])  # >> ... e la data.
        with self._conn() as conn:  # >> Apre la connessione.
            rows = conn.execute(sql, params).fetchall()  # >> Esegue la query e prende tutte le righe, una per ogni coppia titolo-giorno: per un mercato con 30 titoli e 10 anni sono decine di migliaia di righe.
        if not rows:  # >> Se non c'è nessuna riga, per esempio un mercato inesistente o senza prezzi, ...
            return pd.DataFrame()  # >> ... il chiamante riceve un DataFrame completamente vuoto, e la pagina mostra che non ci sono dati.
        long = pd.DataFrame([tuple(r) for r in rows], columns=["date", "symbol", "value"])  # >> Crea una tabella "lunga", con tre colonne: data, simbolo e valore, una riga per ogni prezzo.
        wide = long.pivot(index="date", columns="symbol", values="value")  # >> .pivot la trasforma in tabella "larga": le date diventano le righe, i simboli diventano le colonne e ogni cella contiene il valore; per esempio la riga 2026-11-27 ha una colonna ENI.MI con 14.2, una ISP.MI con 3.6 e così via; le celle senza prezzo diventano NaN.
        wide.index = pd.to_datetime(wide.index)  # >> Trasforma l'indice delle righe in vere date.
        wide.columns.name = None  # >> Toglie il nome "symbol" che pivot lascia sopra le colonne, così la tabella è pulita.
        return wide.sort_index().astype(float)  # >> Il chiamante riceve la tabella ordinata per data con .sort_index(), con tutti i valori convertiti in numeri decimali con .astype(float), pronti per i calcoli dei rendimenti.

    def first_price_date(self, instrument_id: int) -> Optional[str]:  # >> FUNZIONE: restituisce la prima data per cui il database ha prezzi di un titolo, come testo "AAAA-MM-GG", oppure None se non ne ha; la chiama refresh_prices in service.py, per sapere da dove ricostruire una serie; nella dashboard non si vede. HOW TO SAY IT: "first_price_date returns the oldest date stored for a security, using SQL MIN. It tells the refresh from which day to download again a series that must be rebuilt."
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute("SELECT MIN(date) AS d FROM price WHERE instrument_id = ?",  # >> Esegue una query con la funzione SQL MIN(date), che restituisce la data più piccola, cioè la più vecchia, rinominata d con AS; la tupla dei parametri è sulla riga seguente.
                               (instrument_id,)).fetchone()  # >> La tupla con l'id del titolo e .fetchone(), perché MIN restituisce sempre una sola riga.
        return row["d"] if row and row["d"] else None  # >> Il chiamante riceve la data, oppure None se la riga non c'è o la data è NULL, cioè il titolo non ha prezzi; MIN su zero righe restituisce comunque una riga con NULL, per questo serve controllare row["d"].

    def last_price_date(self, instrument_id: int) -> Optional[str]:  # >> FUNZIONE: restituisce l'ultima data per cui il database ha prezzi di un titolo, oppure None; la chiamano update_prices e refresh_prices in service.py, per l'aggiornamento incrementale che scarica solo i giorni nuovi; nella dashboard non si vede, ma è ciò che rende veloce l'aggiornamento. HOW TO SAY IT: "last_price_date returns the most recent date stored for a security, using SQL MAX. The service uses it to download only the new days, which is the incremental update."
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute("SELECT MAX(date) AS d FROM price WHERE instrument_id = ?",  # >> Query con MAX(date), la data più recente.
                               (instrument_id,)).fetchone()  # >> L'id del titolo e la prima riga del risultato.
        return row["d"] if row and row["d"] else None  # >> Il chiamante riceve l'ultima data, per esempio "2026-11-27", oppure None.

    # ---------------------------------------------------------- dividends
    def upsert_dividends(self, instrument_id: int, data: Any, source: str = "") -> int:  # >> FUNZIONE: salva nella tabella dividend i dividendi di un titolo ricevuti dalla fonte, sostituendo quelli della stessa data, e restituisce il numero di righe scritte; la chiama update_dividends di service.py; nella dashboard sono le righe della tabella dei dividendi. HOW TO SAY IT: "upsert_dividends saves the dividends of a security. It accepts different column names for the amount, keeps only valid numbers and writes them with INSERT OR REPLACE, one row per ex-dividend date."
        df = _prepare_frame(data, ["amount"],  # >> Normalizza i dati con _prepare_frame chiedendo una sola colonna, amount (l'importo); la riga seguente indica i nomi alternativi.
                            aliases={"dividends": "amount", "dividend": "amount", "value": "amount"})  # >> Le colonne "dividends", "dividend" o "value" vengono rinominate in "amount": Yahoo per esempio chiama la colonna "Dividend", che diventa "dividend" e poi "amount".
        if df.empty:  # >> Se non c'è niente da salvare, ...
            return 0  # >> ... il servizio riceve 0.
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")  # >> Converte gli importi in numeri, con NaN per i valori non validi.
        df = df.dropna(subset=["amount"])  # >> Toglie le righe senza importo.
        now = _now()  # >> L'ora attuale per la colonna updated_at.
        rows = [(instrument_id, r.date, _to_float(r.amount), source, now)  # >> Costruisce la lista delle tuple da salvare: id del titolo, data, importo pulito con _to_float, fonte e ora; la comprehension continua sulla riga seguente.
                for r in df.itertuples(index=False)]  # >> ... scorrendo la tabella riga per riga con itertuples.
        if not rows:  # >> Se la lista è vuota, ...
            return 0  # >> ... il servizio riceve 0.
        with self._conn() as conn:  # >> Apre la connessione.
            conn.executemany(  # >> Esegue la stessa query per tutte le tuple con executemany; la query è nella stringa sotto.
                """INSERT OR REPLACE INTO dividend
                   (instrument_id, ex_date, amount, source, updated_at)
                   VALUES (?, ?, ?, ?, ?)""", rows)  # >> Fine della query: INSERT OR REPLACE INTO dividend con le colonne id del titolo, ex_date (la data "ex dividendo", dal giorno in cui chi compra l'azione non ha più diritto al dividendo), importo, fonte e ora; rows dà i valori.
        return len(rows)  # >> Il servizio riceve il numero di dividendi scritti.

    def get_dividends(self, instrument_id: int, start: Any = None, end: Any = None) -> pd.DataFrame:  # >> FUNZIONE: legge dal database i dividendi di un titolo, facoltativamente tra due date, e li restituisce come DataFrame con ex_date come indice e la colonna amount; la chiama get_dividends di service.py, usato da equity.py e fixed_income.py; nella dashboard è la tabella dei dividendi e il calcolo del rendimento da dividendo. HOW TO SAY IT: "get_dividends reads the dividends of a security from the database and returns them as a table indexed by ex-dividend date, with the amount paid."
        sql = "SELECT ex_date, amount FROM dividend WHERE instrument_id = ?"  # >> La query di base: data ex dividendo e importo per il titolo indicato.
        params: list = [instrument_id]  # >> I parametri, con l'id del titolo.
        if start:  # >> Se c'è una data di inizio, ...
            sql += " AND ex_date >= ?"  # >> ... aggiunge la condizione sulla data, ...
            params.append(str(start)[:10])  # >> ... e la data tagliata a 10 caratteri.
        if end:  # >> Se c'è una data di fine, ...
            sql += " AND ex_date <= ?"  # >> ... aggiunge la condizione corrispondente, ...
            params.append(str(end)[:10])  # >> ... e la data.
        sql += " ORDER BY ex_date"  # >> Ordina per data.
        with self._conn() as conn:  # >> Apre la connessione.
            rows = conn.execute(sql, params).fetchall()  # >> Esegue la query e prende tutte le righe.
        df = pd.DataFrame([tuple(r) for r in rows], columns=["ex_date", "amount"])  # >> Crea il DataFrame con le due colonne.
        df["ex_date"] = pd.to_datetime(df["ex_date"])  # >> Converte le date da testo a date vere.
        return df.set_index("ex_date")  # >> Il chiamante riceve la tabella con le date come indice.

    # ------------------------------------------------------- fundamentals
    def upsert_fundamentals(self, instrument_id: int, data: Optional[dict],  # >> FUNZIONE: salva nella tabella fundamental una "fotografia" dei dati fondamentali di un titolo in una certa data (capitalizzazione, P/E, EPS, P/B, rendimento del dividendo, beta), accettando sia i nostri nomi sia quelli di yfinance; restituisce 1 se ha scritto, 0 altrimenti; la chiama update_fundamentals di service.py; nella dashboard è la tabella dei fondamentali, dove i valori mancanti appaiono come "N/D". HOW TO SAY IT: "upsert_fundamentals saves a dated snapshot of the fundamental indicators of a security. For each field it takes the first valid value among our name and the Yahoo name, and if every value is missing it writes nothing."
                            source: str = "", as_of: Any = None) -> int:  # >> source è il nome della fonte, as_of la data della fotografia, facoltativa (oggi se manca).
        """Save a snapshot of indicators. Missing values stay NULL (shown as N/D in the UI)."""
        if not isinstance(data, dict):  # >> Se i dati non sono un dizionario, per esempio None, ...
            return 0  # >> ... il servizio riceve 0.
        values = {}  # >> Dizionario vuoto con i valori puliti da salvare.
        for field, names in _FUNDAMENTAL_FIELDS.items():  # >> Ciclo sul dizionario _FUNDAMENTAL_FIELDS: per ogni colonna del database, field, ci sono i nomi possibili, names.
            values[field] = next((_to_float(data[n]) for n in names  # >> next(generatore, None) restituisce il primo valore prodotto dal "generatore" (una comprehension tra parentesi tonde che produce i valori uno alla volta), oppure None se non ne produce nessuno: qui il primo valore valido tra i nomi possibili; la condizione è sulla riga seguente.
                                  if n in data and _to_float(data[n]) is not None), None)  # >> Si prende un nome solo se è presente nei dati e il suo valore è un numero valido; così se "pe" manca ma "trailingPE" c'è, si usa quest'ultimo.
        if all(v is None for v in values.values()):  # >> Se tutti i valori sono None, cioè la fonte non ha dato nessun numero, ...
            return 0  # >> ... il servizio riceve 0 e non si salva una fotografia vuota che sovrascriverebbe una precedente buona.
        as_of_date = str(as_of)[:10] if as_of else date.today().isoformat()  # >> La data della fotografia: quella passata tagliata a 10 caratteri, oppure la data di oggi in formato AAAA-MM-GG.
        with self._conn() as conn:  # >> Apre la connessione.
            conn.execute(  # >> Esegue la query della stringa sotto: INSERT OR REPLACE INTO fundamental con id del titolo, data, i sei indicatori, la fonte e l'ora; se c'è già una fotografia dello stesso titolo nello stesso giorno viene sostituita.
                """INSERT OR REPLACE INTO fundamental
                   (instrument_id, as_of_date, market_cap, pe, eps, pb, dividend_yield, beta,
                    source, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",  # >> Fine della query, con i 10 segnaposto.
                (instrument_id, as_of_date, values["market_cap"], values["pe"], values["eps"],  # >> I valori dei segnaposto, nello stesso ordine: id, data, capitalizzazione, P/E, EPS, ...
                 values["pb"], values["dividend_yield"], values["beta"], source, _now()))  # >> ... P/B, rendimento del dividendo, beta, fonte e ora attuale.
        return 1  # >> Il servizio riceve 1: è stata scritta una riga.

    def get_fundamentals(self, instrument_id: int) -> Optional[dict]:  # >> FUNZIONE: legge la fotografia più recente dei dati fondamentali di un titolo e la restituisce come dizionario, oppure None; la chiama get_fundamentals di service.py, usato da equity.py e fixed_income.py; nella dashboard è la tabella dei fondamentali. HOW TO SAY IT: "get_fundamentals returns the most recent snapshot of the fundamental data of a security, or None if it was never downloaded."
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute(  # >> Esegue la query sulla riga seguente e salva la riga trovata.
                "SELECT * FROM fundamental WHERE instrument_id = ? ORDER BY as_of_date DESC LIMIT 1",  # >> La query prende tutte le colonne delle fotografie del titolo, le ordina per data dalla più recente (DESC = decrescente) e con LIMIT 1 tiene solo la prima, cioè l'ultima fotografia.
                (instrument_id,)).fetchone()  # >> L'id del titolo e la prima riga del risultato.
        return dict(row) if row else None  # >> Il chiamante riceve la fotografia come dizionario, oppure None, e la pagina in quel caso mostra "N/D".

    # ----------------------------------------------------- term structure
    def upsert_term_structure(self, instrument_id: int, data: Any,  # >> FUNZIONE: salva nella tabella term_structure una curva, cioè i prezzi dei contratti con scadenze diverse (per esempio i future del petrolio per i prossimi mesi), osservata in una certa data; restituisce le righe scritte; oggi nessun file la chiama, è pronta per una futura pagina dei derivati; nella dashboard non si vede niente. HOW TO SAY IT: "upsert_term_structure saves a term structure, the prices of the same contract for different maturities, observed on a given date. It is ready for future use, but no page calls it yet."
                              obs_date: Any = None, source: str = "") -> int:  # >> Riceve anche obs_date, la data di osservazione della curva (oggi se manca), e il nome della fonte.
        """data: DataFrame with columns contract, expiry, price."""
        if not isinstance(data, pd.DataFrame) or data.empty:  # >> Se i dati non sono una tabella pandas oppure sono vuoti, ...
            return 0  # >> ... il chiamante riceve 0, nessuna riga scritta.
        obs = str(obs_date)[:10] if obs_date else date.today().isoformat()  # >> La data di osservazione: quella passata tagliata a 10 caratteri, oppure oggi.
        df = data.copy()  # >> Copia la tabella per non modificare l'originale.
        df.columns = [str(c).strip().lower() for c in df.columns]  # >> Rende i nomi delle colonne testi puliti e minuscoli, così "Contract" e "contract" valgono uguale.
        if "contract" not in df.columns or "price" not in df.columns:  # >> Se mancano le due colonne indispensabili, il nome del contratto e il prezzo, ...
            return 0  # >> ... il chiamante riceve 0.
        rows = []  # >> Lista vuota delle tuple da salvare.
        for r in df.to_dict("records"):  # >> Ciclo sulle righe della tabella: .to_dict("records") trasforma la tabella in una lista di dizionari, uno per riga, per esempio {"contract": "CLF7", "expiry": "2027-01-20", "price": 71.3}.
            price = _to_float(r.get("price"))  # >> Il prezzo pulito con _to_float; .get restituisce None se la chiave manca.
            if price is None:  # >> Se il prezzo non è un numero valido, ...
                continue  # >> ... "continue" salta questa riga e passa al contratto seguente.
            expiry = r.get("expiry")  # >> La data di scadenza del contratto, se c'è.
            expiry = None if expiry is None or pd.isna(expiry) else str(expiry)[:10]  # >> La normalizza: None se manca o è un valore mancante di pandas (pd.isna dà True per None, NaN e NaT), altrimenti testo di 10 caratteri.
            rows.append((instrument_id, obs, str(r["contract"]), expiry, price, source))  # >> Aggiunge alla lista la tupla con id del titolo, data di osservazione, nome del contratto, scadenza, prezzo e fonte; .append aggiunge un elemento in fondo a una lista.
        if not rows:  # >> Se nessuna riga era valida, ...
            return 0  # >> ... il chiamante riceve 0.
        with self._conn() as conn:  # >> Apre la connessione.
            conn.executemany(  # >> Esegue la query della stringa sotto per ogni tupla.
                """INSERT OR REPLACE INTO term_structure
                   (instrument_id, obs_date, contract, expiry, price, source)
                   VALUES (?, ?, ?, ?, ?, ?)""", rows)  # >> Fine della query INSERT OR REPLACE INTO term_structure, con i 6 segnaposto e la lista rows dei valori.
        return len(rows)  # >> Il chiamante riceve il numero di contratti salvati.

    def get_term_structure(self, instrument_id: int, obs_date: Any = None) -> pd.DataFrame:  # >> FUNZIONE: legge una curva delle scadenze di un titolo, per default la più recente, e la restituisce come DataFrame con contratto, scadenza e prezzo ordinati per scadenza; oggi nessun file la chiama; nella dashboard non si vede niente. HOW TO SAY IT: "get_term_structure reads a stored term structure, by default the most recent one, ordered by maturity. Like upsert_term_structure, it is ready for a future page."
        """Latest curve by default (ordered by expiry)."""
        with self._conn() as conn:  # >> Apre la connessione; tutto il resto avviene dentro questo blocco.
            if obs_date is None:  # >> Se non è stata indicata una data di osservazione, ...
                row = conn.execute("SELECT MAX(obs_date) AS d FROM term_structure "  # >> ... cerca con MAX(obs_date) la data più recente salvata per questo titolo; la query è divisa su due stringhe che Python unisce.
                                   "WHERE instrument_id = ?", (instrument_id,)).fetchone()  # >> La condizione sull'id del titolo e la prima riga del risultato.
                obs_date = row["d"] if row else None  # >> Usa quella data, oppure None se non c'è nessuna curva.
            rows = []  # >> Lista vuota di riserva, nel caso non ci sia una data.
            if obs_date:  # >> Se c'è una data di osservazione, ...
                rows = conn.execute(  # >> ... legge le righe della curva con la query sulle righe seguenti.
                    "SELECT contract, expiry, price FROM term_structure "  # >> Prende contratto, scadenza e prezzo ...
                    "WHERE instrument_id = ? AND obs_date = ? ORDER BY expiry, contract",  # >> ... del titolo e della data indicati, ordinati per scadenza e poi per nome del contratto.
                    (instrument_id, str(obs_date)[:10])).fetchall()  # >> I valori dei due segnaposto, con la data tagliata a 10 caratteri, e tutte le righe.
        return pd.DataFrame([tuple(r) for r in rows], columns=["contract", "expiry", "price"])  # >> Il chiamante riceve la curva come DataFrame con le tre colonne, vuoto se non c'è nessuna curva.

    # -------------------------------------------------------- update log
    def log_update(self, instrument_id: int, data_type: str, status: str, rows_written: int = 0,  # >> FUNZIONE: scrive una riga nel registro degli aggiornamenti, la tabella update_log: titolo, tipo di dato, esito ("ok", "empty" o "error"), righe scritte, messaggio, fonte, ora di inizio e di fine; non restituisce niente; la chiama _run in service.py dopo ogni tentativo di aggiornamento; nella dashboard non si vede, ma è grazie a questo registro che la cache sa cosa è fresco. HOW TO SAY IT: "log_update writes one row in the update log for every download attempt, with its status and the number of rows. The cache logic reads this log to decide whether the data is still fresh."
                   message: str = "", source: str = "", started_at: Optional[str] = None) -> None:  # >> Gli ultimi parametri facoltativi: il messaggio di errore, la fonte e l'ora di inizio; "-> None" dice che non restituisce niente.
        with self._conn() as conn:  # >> Apre la connessione.
            conn.execute(  # >> Esegue la query della stringa sotto: INSERT INTO update_log con 8 colonne; qui non serve OR REPLACE, perché ogni tentativo è una riga nuova e il registro conserva tutta la storia.
                """INSERT INTO update_log
                   (instrument_id, data_type, status, rows_written, message, source,
                    started_at, finished_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",  # >> Fine della query, con gli 8 segnaposto.
                (instrument_id, data_type, status, rows_written, message[:500], source,  # >> I valori: id, tipo di dato, esito, righe scritte, il messaggio tagliato ai primi 500 caratteri con [:500] (un errore lunghissimo non deve gonfiare il database), la fonte, ...
                 started_at or _now(), _now()))  # >> ... l'ora di inizio, oppure l'ora attuale se non è stata passata, e l'ora di fine, cioè adesso.

    def last_update(self, instrument_id: int, data_type: str) -> Optional[datetime]:  # >> FUNZIONE: restituisce l'orario dell'ultimo aggiornamento RIUSCITO di un tipo di dato di un titolo, come datetime in UTC, oppure None; la chiama is_fresh in service.py; nella dashboard non si vede, ma decide se un dato va riscaricato o no. HOW TO SAY IT: "last_update returns the time of the last successful update of a data type, reading the update log. Failed attempts are ignored, so data that failed to download is never considered fresh."
        """When the data was last refreshed successfully (UTC), or None."""
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute(  # >> Esegue la query della stringa sotto: MAX(finished_at) dà l'ora di fine più recente, considerando solo gli esiti 'ok' ed 'empty' grazie a IN; gli errori sono esclusi, così un dato che non si è riusciti a scaricare verrà ritentato.
                """SELECT MAX(finished_at) AS t FROM update_log
                   WHERE instrument_id = ? AND data_type = ? AND status IN ('ok', 'empty')""",  # >> Fine della query con le tre condizioni: stesso titolo, stesso tipo di dato, esito riuscito.
                (instrument_id, data_type)).fetchone()  # >> I valori dei due segnaposto e la prima riga del risultato.
        if not row or not row["t"]:  # >> Se non c'è una riga o l'orario è NULL (mai aggiornato), ...
            return None  # >> ... is_fresh riceve None e considera il dato da aggiornare.
        try:  # >> Apre un blocco protetto per la conversione dell'orario.
            return datetime.strptime(row["t"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)  # >> is_fresh riceve l'orario convertito: datetime.strptime legge il testo secondo il formato indicato (l'opposto di strftime) e .replace(tzinfo=timezone.utc) dice che l'orario è in UTC, così si può sottrarre dall'ora attuale in UTC senza errori.
        except ValueError:  # >> Se il testo non è nel formato atteso, ...
            return None  # >> ... is_fresh riceve None, e il dato verrà semplicemente riscaricato.

    # --------------------------------------------------------------- users
    def create_user(self, username: str, password_hash: str,  # >> FUNZIONE: crea un nuovo utente nella tabella users del database dei dati, con il nome, la password già trasformata in "hash" (una versione cifrata e irreversibile, mai la password vera), il segreto facoltativo per il codice a due fattori e il ruolo; restituisce True se l'ha creato, False se il nome esiste già; ATTENZIONE: il login vero della dashboard NON usa questo metodo, usa auth/store.py con un database separato, users.db; questo metodo oggi lo usano solo i test (tests/test_repository.py); nella dashboard non si vede. HOW TO SAY IT: "create_user inserts a user with a hashed password using INSERT OR IGNORE, so it returns False when the name already exists. The real login uses its own separate users database in the auth package, so this method is only used by the tests."
                    totp_secret: Optional[str] = None, role: str = "user") -> bool:  # >> Il segreto TOTP (per i codici a sei cifre delle app di autenticazione) è facoltativo e il ruolo è "user" di default; "-> bool" è il tipo del risultato.
        """Returns False if the username already exists."""
        with self._conn() as conn:  # >> Apre la connessione.
            cur = conn.execute(  # >> Esegue la query della stringa sotto e salva il "cursore" in cur, l'oggetto che dice anche quante righe sono state toccate; la query INSERT OR IGNORE INTO users inserisce l'utente, ma se il nome esiste già (il nome è unico) ignora l'inserimento senza dare errore.
                """INSERT OR IGNORE INTO users (username, password_hash, totp_secret, role, created_at)
                   VALUES (?, ?, ?, ?, ?)""",  # >> Fine della query, con i 5 segnaposto dei valori.
                (username.strip(), password_hash, totp_secret, role, _now()))  # >> I valori: il nome senza spazi ai lati, l'hash della password, il segreto, il ruolo e l'ora di creazione.
            return cur.rowcount > 0  # >> Il chiamante riceve True se cur.rowcount, il numero di righe inserite, è maggiore di zero, cioè l'utente è stato creato; False se il nome era già preso.

    def get_user(self, username: str) -> Optional[dict]:  # >> FUNZIONE: legge un utente dal suo nome nella tabella users del database dei dati e lo restituisce come dizionario, oppure None; come create_user, oggi la usano solo i test, perché il login della dashboard legge gli utenti da auth/store.py (database users.db); nella dashboard non si vede. HOW TO SAY IT: "get_user reads a user by name from the users table of this database. The login of the dashboard does not use it: it has its own store in the auth package."
        with self._conn() as conn:  # >> Apre la connessione.
            row = conn.execute("SELECT * FROM users WHERE username = ?",  # >> Cerca l'utente con quel nome nella tabella users; la tupla dei parametri è sulla riga seguente.
                               (username.strip(),)).fetchone()  # >> Il nome senza spazi ai lati, in una tupla di un elemento, e la prima riga del risultato.
        return dict(row) if row else None  # >> Il chiamante riceve l'utente come dizionario, oppure None se il nome non esiste.

    def set_totp_secret(self, username: str, secret: str) -> None:  # >> FUNZIONE: salva il segreto TOTP di un utente nella tabella users di questo database, cioè la chiave da cui un'app di autenticazione genera i codici a sei cifre; non restituisce niente; oggi nessun file la chiama: il login usa set_totp_secret di auth/store.py; nella dashboard non si vede. HOW TO SAY IT: "set_totp_secret stores the two-factor secret of a user in this database. It is not used by the login, which keeps its users in a separate database."
        with self._conn() as conn:  # >> Apre la connessione.
            conn.execute("UPDATE users SET totp_secret = ? WHERE username = ?",  # >> Esegue UPDATE users SET totp_secret = ? WHERE username = ?: cambia la colonna del segreto solo nella riga di quell'utente.
                         (secret, username.strip()))  # >> I valori dei due segnaposto: il segreto e il nome dell'utente senza spazi.

    # --------------------------------------------------------------- misc
    def count_rows(self, table: str) -> int:  # >> FUNZIONE: conta le righe di una tabella del database e restituisce il numero; la chiamano seed_all in seed.py e manage.py; nella dashboard non si vede, serve per i riepiloghi nel terminale. HOW TO SAY IT: "count_rows returns the number of rows of a table. The table name is checked against a whitelist first, because table names cannot be SQL parameters."
        if table not in _TABLES:  # >> Se il nome della tabella non è nel set _TABLES, ...
            raise ValueError(f"Unknown table: {table}")  # >> ... solleva un ValueError: il nome verrà scritto direttamente nel testo SQL (i nomi di tabella non possono essere segnaposto ?), quindi va controllato prima per evitare la SQL injection.
        with self._conn() as conn:  # >> Apre la connessione.
            return int(conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])  # >> Il chiamante riceve il numero di righe: la f-string mette il nome della tabella nella query SELECT COUNT(*) AS n, COUNT(*) conta tutte le righe, .fetchone()["n"] prende il risultato e int() lo rende un numero intero.