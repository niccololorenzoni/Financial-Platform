"""SQLite connection helpers. The DB path also works inside a PyInstaller build."""
from __future__ import annotations  # >> Fa leggere a Python le annotazioni di tipo come semplice testo, così forme moderne come Iterator[sqlite3.Connection] funzionano anche su versioni vecchie; deve stare prima degli altri import.

import logging  # >> Importa logging, per scrivere nel terminale avvisi come "Database upgraded" o "Cannot copy the bundled database".
import os  # >> Importa os, di cui si usa os.getenv per leggere le variabili d'ambiente DB_PATH e DATABASE_URL, cioè il percorso del database scelto nel file .env.
import shutil  # >> Importa shutil, il modulo standard per le operazioni sui file; qui serve shutil.copyfile per copiare il database incluso nell'.exe nella cartella dell'utente.
import sqlite3  # >> Importa sqlite3, il modulo standard di Python per usare SQLite, un database completo contenuto in un solo file (data/platform.db), senza bisogno di un server separato: è il motivo per cui la piattaforma funziona anche offline e come app desktop.
import sys  # >> Importa sys, per sapere se l'app gira come .exe (sys.frozen) e dove PyInstaller ha estratto i suoi file (sys._MEIPASS).
from contextlib import contextmanager  # >> Importa il decoratore contextmanager, che trasforma una funzione con "yield" in un oggetto utilizzabile con "with": il codice prima di yield viene eseguito all'apertura del blocco with, quello dopo alla chiusura; serve a get_connection per chiudere sempre la connessione.
from pathlib import Path  # >> Importa Path, la classe che rappresenta i percorsi di file come oggetti; con / si uniscono i pezzi, per esempio BASE_DIR / "data" / "platform.db".
from typing import Iterator, Optional  # >> Importa due etichette di tipo: Iterator (qualcosa che produce valori uno alla volta, come fa una funzione con yield) e Optional (un valore oppure None).

from src.config import BASE_DIR   # importing config also loads .env (DB_PATH, DATABASE_URL)  # >> Importa BASE_DIR da config.py, la cartella del progetto FARSIGHT_studio; come dice il commento degli autori, importare config carica anche il file .env, così DB_PATH e DATABASE_URL sono già disponibili quando get_db_path li legge.

from .models import MIGRATION_COLUMNS, SCHEMA_SQL  # >> Importa da models.py le due definizioni della struttura del database: SCHEMA_SQL, il testo SQL con tutti i CREATE TABLE IF NOT EXISTS delle tabelle, e MIGRATION_COLUMNS, la lista delle colonne aggiunte dopo la prima versione, da aggiungere ai database vecchi.

log = logging.getLogger(__name__)  # >> Crea il logger di questo file; __name__ vale "src.data.database".


def get_db_path() -> Path:  # >> FUNZIONE: restituisce il percorso del file del database: quello scritto in DB_PATH o DATABASE_URL nel file .env, oppure quello di default FARSIGHT_studio/data/platform.db; nell'.exe usa invece una cartella dell'utente, perché la cartella del programma è temporanea; crea anche la cartella se manca; la chiamano get_connection, init_db e finalize_db in questo file, auth/store.py e quality.py; nella dashboard non si vede. HOW TO SAY IT: "get_db_path decides where the database file is. It uses DB_PATH from the .env file if set, otherwise data/platform.db in the project; in the desktop executable it uses a folder in the user's home, because the program folder is temporary."
    """Return the DB file path (env DB_PATH / DATABASE_URL, else a default)."""
    frozen = getattr(sys, "frozen", False)  # >> Legge sys.frozen, che vale True solo dentro l'.exe di PyInstaller; getattr con False come riserva evita l'errore quando l'attributo non esiste, cioè con Python normale.
    # In the .exe the code folder is read-only/temporary: use a user folder.
    base = Path.home() / ".financial_platform" if frozen else BASE_DIR  # >> Sceglie la cartella di base: come spiega il commento degli autori, nell'.exe la cartella del codice è temporanea o di sola lettura, quindi si usa la cartella dell'utente, per esempio /Users/nome/.financial_platform (Path.home() è la cartella personale); altrimenti la cartella del progetto.

    raw = os.getenv("DB_PATH")  # >> Legge la variabile d'ambiente DB_PATH; os.getenv restituisce None se non esiste.
    if not raw:  # >> Se DB_PATH non è impostata, ...
        url = os.getenv("DATABASE_URL", "")  # >> ... prova DATABASE_URL, con la stringa vuota come riserva, il formato usato da molti servizi cloud, per esempio "sqlite:///data/platform.db".
        if url.startswith("sqlite:///"):  # >> Se l'indirizzo inizia con "sqlite:///" (l'unico tipo di database supportato), ...
            raw = url[len("sqlite:///"):]  # >> ... toglie quel prefisso e tiene solo il percorso del file: url[len("sqlite:///"):] prende la stringa dal decimo carattere in poi.

    if raw:  # >> Se è stato indicato un percorso, ...
        path = Path(raw).expanduser()  # >> ... lo trasforma in Path; .expanduser() sostituisce un eventuale "~" iniziale con la cartella personale dell'utente.
        if not path.is_absolute():  # >> Se il percorso è relativo, per esempio "data/test.db", ...
            path = base / path  # >> ... lo rende relativo alla cartella di base, così non dipende dalla cartella da cui si lancia l'app.
    else:  # >> Altrimenti, se non è stato indicato nessun percorso, ...
        path = base / "data" / "platform.db"  # >> ... usa quello di default: cartella di base / data / platform.db, cioè FARSIGHT_studio/data/platform.db.

    path.parent.mkdir(parents=True, exist_ok=True)  # >> Crea la cartella che conterrà il file se non esiste: parents=True crea anche le cartelle intermedie, exist_ok=True non dà errore se c'è già; senza questa riga SQLite non potrebbe creare il file in una cartella inesistente.
    return path  # >> Il chiamante riceve il percorso completo del file del database.


@contextmanager  # >> Il decoratore @contextmanager trasforma la funzione sotto in un oggetto da usare con "with get_connection() as conn:".
def get_connection(db_path: Optional[Path] = None) -> Iterator[sqlite3.Connection]:  # >> FUNZIONE: apre una connessione al database SQLite e la "presta" al blocco with; alla fine, come dice la docstring, conferma le modifiche (commit) se tutto va bene, le annulla (rollback) se c'è un errore e chiude sempre la connessione; riceve un percorso facoltativo; la chiamano _conn in repository.py (quindi tutti i metodi del database), init_db e auth/store.py; nella dashboard non si vede, ma ogni dato letto o scritto passa da qui. HOW TO SAY IT: "get_connection is a context manager that opens a SQLite connection for a with block. When the block ends it commits on success, rolls back on error and always closes the connection, so no method can forget to do it."
    """Open a connection; commit on success, rollback on error, always close."""
    path = Path(db_path) if db_path else get_db_path()  # >> Il percorso da usare: quello passato, trasformato in Path, oppure quello di get_db_path().
    conn = sqlite3.connect(str(path), timeout=30)  # >> Apre la connessione al file con sqlite3.connect (str() trasforma il Path in testo); timeout=30 fa aspettare fino a 30 secondi se il database è momentaneamente bloccato da un'altra scrittura, per esempio dal thread dell'aggiornamento, invece di dare subito errore.
    conn.row_factory = sqlite3.Row  # >> row_factory = sqlite3.Row fa sì che ogni riga letta si possa usare come un dizionario, per nome di colonna: row["close"] invece di row[4]; è quello che permette a repository.py di scrivere dict(row).
    conn.execute("PRAGMA foreign_keys = ON")  # >> Attiva in SQLite il controllo delle chiavi esterne (foreign keys), che di default è spento: così il database rifiuta per esempio un prezzo collegato a un titolo che non esiste, e i dati restano coerenti.
    try:  # >> Apre un blocco protetto attorno all'uso della connessione.
        yield conn  # >> "yield conn" consegna la connessione al blocco with del chiamante e mette in pausa questa funzione finché il blocco non finisce; è qui che repository.py esegue le sue query.
        conn.commit()  # >> Se il blocco with è finito senza errori, conferma tutte le modifiche con commit: solo da questo momento sono salvate davvero nel file.
    except Exception:  # >> Se nel blocco with c'è stato un errore, ...
        conn.rollback()  # >> ... annulla tutte le modifiche fatte nel blocco con rollback, così il database non resta a metà, per esempio con metà dei prezzi di un titolo salvati.
        raise  # >> ... e "raise" rilancia lo stesso errore al chiamante, che deve sapere che l'operazione è fallita.
    finally:  # >> "finally" contiene codice eseguito SEMPRE, sia con errore sia senza, ...
        conn.close()  # >> ... e chiude la connessione, liberando il file del database; senza, le connessioni aperte si accumulerebbero.


def bundled_db_path() -> Optional[Path]:  # >> FUNZIONE: restituisce il percorso del database incluso dentro il pacchetto .exe (già pieno di dati), oppure None quando si lavora con Python normale; la chiama install_bundled_db in questo file; nella dashboard non si vede. HOW TO SAY IT: "bundled_db_path returns the path of the database shipped inside the executable, or None in development."
    """Path of the database shipped inside the PyInstaller package, or None in development."""
    bundle_dir = getattr(sys, "_MEIPASS", None)  # >> Legge la cartella in cui PyInstaller ha estratto i file del pacchetto, oppure None se non esiste.
    if not getattr(sys, "frozen", False) or bundle_dir is None:  # >> Se non siamo in un .exe oppure manca quella cartella, ...
        return None  # >> ... install_bundled_db riceve None: non c'è nessun database incluso da copiare.
    return Path(bundle_dir) / "data" / "platform.db"  # >> install_bundled_db riceve il percorso del database incluso: cartella del pacchetto / data / platform.db.


def install_bundled_db(path: Path) -> bool:  # >> FUNZIONE: solo nell'.exe, al primo avvio copia il database incluso nel pacchetto nella cartella dell'utente, così l'app desktop parte già con tutti i dati; restituisce True se invece si deve partire da un database VUOTO (e quindi va riempito con i dati di default), False negli altri casi, come spiega la docstring; la chiama init_db in questo file; nella dashboard fa sì che l'app desktop mostri subito i dati senza scaricarli. HOW TO SAY IT: "install_bundled_db runs only in the desktop executable: on the first start it copies the database shipped in the package to the user's folder. It returns True when the app must start from an empty database, so the caller can add the default markets."
    """Executable only: copy the bundled database to `path` if the user has no database yet.

    Returns True if the user must start from an EMPTY database (frozen, no user DB and no
    bundled DB, or copy failed), so the caller seeds the defaults. In development, or when
    the user database already exists, nothing happens and False is returned.
    """
    source = bundled_db_path()  # >> Il percorso del database incluso, oppure None.
    if source is None or path.exists():  # >> Se non c'è un database incluso (sviluppo) oppure l'utente ha già il suo database, ...
        return False  # >> ... init_db riceve False: non c'è niente da fare, e il database dell'utente non viene mai sovrascritto.
    if not source.is_file():  # >> Se il percorso esiste ma non è un file vero (.is_file() è False), ...
        log.warning("Bundled database not found (%s): starting from an empty one", source)  # >> ... scrive un avviso: il database incluso non c'è, si partirà da uno vuoto.
        return True  # >> ... e init_db riceve True, così riempirà il database vuoto con i dati di default.
    temp = path.with_name(path.name + ".tmp")  # >> Prepara un nome temporaneo accanto al file finale, per esempio platform.db.tmp, con .with_name che cambia solo il nome del file.
    try:  # >> Apre un blocco protetto, perché la copia può fallire (disco pieno, permessi).
        path.parent.mkdir(parents=True, exist_ok=True)  # >> Crea la cartella di destinazione se manca.
        shutil.copyfile(source, temp)  # >> Copia il database incluso nel file temporaneo.
        temp.replace(path)  # rename at the end: never leave a half-copied database  # >> Rinomina il file temporaneo con il nome definitivo: come dice il commento degli autori, rinominare alla fine fa sì che non resti mai un database copiato a metà, perché il file con il nome vero compare solo quando la copia è completa.
        log.info("Database installed from the package: %s", path)  # >> Scrive nel terminale che il database è stato installato dal pacchetto.
        return False  # >> init_db riceve False: il database c'è ed è già pieno, non serve il seed.
    except OSError as exc:  # >> Se la copia fallisce cattura OSError, la famiglia degli errori del sistema operativo e dei file.
        log.warning("Cannot copy the bundled database to %s: %s", path, exc)  # >> Scrive l'avviso con il percorso e l'errore.
        temp.unlink(missing_ok=True)  # >> Cancella il file temporaneo se esiste; missing_ok=True evita l'errore se non era stato creato.
        return True  # >> init_db riceve True: si parte da un database vuoto e lo si riempie con i dati di default.


def init_db(db_path: Optional[Path] = None) -> Path:  # >> FUNZIONE: prepara il database: lo installa dal pacchetto nell'.exe se serve, attiva la modalità WAL, crea tutte le tabelle che mancano, aggiunge le colonne nuove ai database vecchi e, se il database è vuoto, lo riempie con i mercati di default; si può chiamare tante volte senza problemi; restituisce il percorso del database; la chiamano il costruttore di Repository, auth/store.py e manage.py; nella dashboard garantisce che le tabelle esistano sempre. HOW TO SAY IT: "init_db prepares the database and is safe to call many times. It creates the missing tables, upgrades old databases with the new columns and, when the database is new and empty, fills it with the default markets and securities."
    """Create all tables if missing (safe to call many times).

    In the executable the first run copies the bundled, already populated database.
    """
    path = Path(db_path) if db_path else get_db_path()  # >> Il percorso da usare: quello passato oppure quello di get_db_path().
    path.parent.mkdir(parents=True, exist_ok=True)  # also for explicit paths  # >> Crea la cartella del database se manca; come dice il commento degli autori serve anche per i percorsi passati esplicitamente, che non passano da get_db_path.
    needs_seed = install_bundled_db(path)  # >> Nell'.exe prova a installare il database incluso e salva in needs_seed se bisogna riempire un database vuoto.
    with get_connection(path) as conn:  # >> Apre una connessione con get_connection, che a fine blocco confermerà e chiuderà.
        try:  # >> Apre un blocco protetto per il comando seguente.
            conn.execute("PRAGMA journal_mode = WAL")  # >> Attiva la modalità WAL ("write-ahead log") di SQLite: le scritture vanno prima in un file a parte, così si può leggere mentre un altro thread scrive; serve perché le pagine leggono mentre l'aggiornamento in background scrive.
        except sqlite3.Error:  # >> Se SQLite non può attivare WAL, per esempio su alcune cartelle di rete, cattura l'errore, ...
            pass  # >> ... e lo ignora: il database funziona lo stesso in modalità normale.
        conn.executescript(SCHEMA_SQL)  # >> Esegue tutto lo script SQL di models.py con .executescript, che esegue più istruzioni in una volta: i CREATE TABLE IF NOT EXISTS creano solo le tabelle mancanti, quindi rieseguirlo è sicuro.
        _add_missing_columns(conn)  # >> Aggiunge ai database creati con una versione vecchia le colonne nuove, con _add_missing_columns.
    if needs_seed:  # >> Se il database era nuovo e vuoto, ...
        # imported here to avoid a circular import (seed -> repository -> database);
        # Repository() calls init_db() again, but the file now exists: no recursion.
        from .repository import Repository  # >> ... importa qui, dentro la funzione, Repository; come spiegano gli autori, importarlo in cima creerebbe un import circolare (seed importa repository, che importa database), e Repository() chiamerà di nuovo init_db, ma il file ora esiste, quindi non si ripete all'infinito.
        from .seed import seed_defaults  # >> Importa seed_defaults da seed.py, la funzione che salva mercati, titoli e indici di default.

        try:  # >> Apre un blocco protetto.
            seed_defaults(Repository(path))  # >> Riempie il database con i dati di default, creando un Repository sullo stesso percorso.
        except Exception as exc:  # noqa: BLE001  (an empty DB is still usable)  # >> Se il seed fallisce, come dice il commento degli autori un database vuoto è comunque utilizzabile, quindi si cattura l'errore senza fermare l'app.
            log.warning("Seeding the empty database failed: %s", exc)  # >> Scrive l'avviso nel terminale.
    return path  # >> Il chiamante riceve il percorso del database pronto.


def _add_missing_columns(conn: sqlite3.Connection) -> None:  # >> FUNZIONE: aggiorna un database vecchio aggiungendo le colonne di MIGRATION_COLUMNS che non ha ancora (oggi benchmark_symbol in exchange e instrument_type in instrument), senza perdere nessuna riga; un errore viene solo segnalato; la chiama init_db in questo file; nella dashboard evita errori con database creati da versioni precedenti. HOW TO SAY IT: "_add_missing_columns is a small migration: for each column added after the first release, it checks whether the table already has it and, if not, adds it with ALTER TABLE, keeping all the existing rows."
    """Upgrade an old database: add the columns of MIGRATION_COLUMNS that do not exist yet.

    ALTER TABLE ADD COLUMN keeps all existing rows (new column = its DEFAULT or NULL).
    A failure is logged and never stops the application.
    """
    for table, column, definition in MIGRATION_COLUMNS:  # >> Ciclo sulle colonne da aggiungere, spacchettando ogni tupla in tabella, colonna e definizione SQL, per esempio ("instrument", "instrument_type", "TEXT NOT NULL DEFAULT 'stock'").
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}  # >> Legge i nomi delle colonne già presenti: PRAGMA table_info(tabella) è un comando SQLite che restituisce una riga per colonna, e la "set comprehension" tra graffe raccoglie i nomi in un insieme.
        if column in existing:  # >> Se la colonna esiste già, ...
            continue  # >> ... passa alla seguente.
        try:  # >> Apre un blocco protetto.
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")  # >> Aggiunge la colonna con ALTER TABLE ... ADD COLUMN; la f-string mette nomi e definizione nel testo SQL, cosa sicura perché vengono dalla lista fissa di models.py e non da un utente; le righe esistenti ricevono il valore di DEFAULT o NULL.
            log.info("Database upgraded: added %s.%s", table, column)  # >> Scrive nel terminale quale colonna è stata aggiunta.
        except sqlite3.Error as exc:  # >> Se SQLite rifiuta la modifica cattura sqlite3.Error, la famiglia degli errori del database, ...
            log.warning("Cannot add column %s.%s: %s", table, column, exc)  # >> ... e scrive solo un avviso: come dice la docstring, l'app non si ferma mai per questo.

MAIN_TABLES = ("exchange", "instrument", "price", "dividend", "fundamental", "users")  # >> Crea MAIN_TABLES, la tupla delle tabelle principali di cui finalize_db conta le righe nel riepilogo.


def finalize_db(db_path: Optional[Path] = None) -> dict:  # >> FUNZIONE: prepara il file del database per essere distribuito, per esempio prima di costruire l'.exe: unisce il file WAL nel file principale, controlla l'integrità, lo compatta (VACUUM), aggiorna le statistiche (ANALYZE) e restituisce un riepilogo con dimensione, righe per tabella, prima e ultima data dei prezzi, titoli senza prezzi ed eventuali errori; non solleva mai errori e non crea mai il database; la chiama manage.py con il comando finalize; nella dashboard non si vede. HOW TO SAY IT: "finalize_db prepares the database file before we ship it inside the executable. It merges the WAL journal, checks integrity, compacts the file and returns a summary with the size, the row counts and the date range of the prices."
    """Prepare the database file for distribution (e.g. before building the .exe).

    Folds the WAL journal into the main file, checks integrity, compacts it (VACUUM),
    updates the query statistics (ANALYZE) and
    returns a summary: path, size_mb, integrity, counts (rows of MAIN_TABLES),
    price_min_date, price_max_date, instruments_without_prices, error, ok.
    Never raises: a missing or broken database is reported in "error" (ok = False).
    The database is never created here.
    """
    path = Path(db_path) if db_path else get_db_path()  # >> Il percorso: quello passato oppure quello di get_db_path().
    result: dict = {"path": str(path), "size_mb": None, "integrity": None, "counts": {},  # >> Crea il dizionario del riepilogo con tutti i campi a None o vuoti; ": dict" è un'etichetta di tipo; continua sulle righe seguenti.
                    "price_min_date": None, "price_max_date": None,  # >> Prima e ultima data dei prezzi, ancora vuote.
                    "instruments_without_prices": None, "error": None, "ok": False}  # >> Numero di titoli senza prezzi, errore e ok, che diventerà True solo se tutto va bene.
    if not path.is_file():  # >> Se il file del database non esiste, ...
        result["error"] = "database file not found"  # >> ... scrive l'errore nel riepilogo, ...
        return result  # >> ... e manage.py riceve il riepilogo con ok = False, senza creare un database nuovo.
    try:  # >> Apre un blocco protetto per tutte le operazioni sul database.
        # autocommit mode: VACUUM cannot run inside a transaction
        conn = sqlite3.connect(str(path), timeout=30, isolation_level=None)  # >> Apre la connessione con isolation_level=None, la modalità "autocommit" in cui ogni istruzione è confermata subito: come dice il commento degli autori, VACUUM non può girare dentro una transazione.
        try:  # >> Un secondo try, per chiudere sempre la connessione nel finally sotto.
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # >> PRAGMA wal_checkpoint(TRUNCATE) copia nel file principale tutte le modifiche rimaste nel file WAL e lo svuota, così il database è un solo file completo da distribuire.
            result["integrity"] = str(conn.execute("PRAGMA integrity_check").fetchone()[0])  # >> PRAGMA integrity_check verifica che il file non sia rovinato e restituisce "ok" se è tutto a posto; [0] prende il primo valore della riga.
            conn.execute("VACUUM")  # >> VACUUM ricostruisce il file eliminando lo spazio vuoto lasciato dalle righe cancellate o sostituite: il file diventa più piccolo.
            conn.execute("ANALYZE")      # statistics that help SQLite choose fast query plans  # >> ANALYZE raccoglie statistiche sulle tabelle che, come dice il commento degli autori, aiutano SQLite a scegliere il modo più veloce di eseguire le query.
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # VACUUM writes to the WAL too  # >> Un secondo checkpoint, perché come dicono gli autori anche VACUUM scrive nel WAL.
            for table in MAIN_TABLES:  # fixed names, not user input  # >> Ciclo sulle tabelle principali; il commento degli autori ricorda che i nomi sono fissi e non arrivano da un utente, quindi metterli nel testo SQL è sicuro.
                result["counts"][table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]  # >> Conta le righe di ogni tabella con SELECT COUNT(*) e le salva nel riepilogo, per esempio counts["price"] = 412000.
            result["price_min_date"], result["price_max_date"] = conn.execute(  # >> Legge prima e ultima data dei prezzi e le assegna insieme alle due chiavi del riepilogo; la query è sulla riga seguente.
                "SELECT MIN(date), MAX(date) FROM price").fetchone()  # >> La query SELECT MIN(date), MAX(date) FROM price, una sola riga con due valori.
            result["instruments_without_prices"] = conn.execute(  # >> Conta i titoli che non hanno nemmeno un prezzo, con la query della stringa sotto.
                """SELECT COUNT(*) FROM instrument i
                   WHERE NOT EXISTS (SELECT 1 FROM price p WHERE p.instrument_id = i.id)"""  # >> Fine della query: per ogni titolo, NOT EXISTS (SELECT 1 FROM price ...) è vero se non esiste nessun prezzo con il suo id; COUNT(*) li conta.
            ).fetchone()[0]  # >> .fetchone()[0] prende il numero dalla prima colonna della riga risultato.
        finally:  # >> "finally": eseguito sempre, ...
            conn.close()  # >> ... chiude la connessione.
    except sqlite3.Error as exc:  # e.g. empty file without tables, corrupted file  # >> Se SQLite dà un errore, per esempio un file vuoto senza tabelle o un file rovinato come dice il commento degli autori, ...
        result["error"] = str(exc)  # >> ... lo scrive nel riepilogo come testo invece di sollevarlo.
    result["size_mb"] = round(path.stat().st_size / 1_048_576, 2)  # >> Calcola la dimensione del file in megabyte: st_size è in byte e 1_048_576 è 1024 × 1024 (i trattini bassi nei numeri servono solo a leggerli meglio); round(..., 2) arrotonda a due decimali.
    result["ok"] = (result["error"] is None and result["integrity"] == "ok"  # >> ok è True solo se non ci sono errori, l'integrità è "ok", ...
                    and result["counts"].get("price", 0) > 0)  # >> ... e la tabella dei prezzi contiene almeno una riga: un database senza prezzi non va distribuito.
    return result  # >> manage.py riceve il riepilogo completo e lo stampa nel terminale.
