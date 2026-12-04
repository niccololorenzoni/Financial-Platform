"""users.db: users and sessions. The only file that runs SQL for the authentication.

A separate file, next to platform.db: a login never changes the market database,
and password hashes and OTP secrets never go on git (data/*.db* is ignored).

It uses get_connection() and not Repository / init_db(): in the executable init_db()
would copy the whole market database into users.db.
Times are seconds since 1970 (integers).
"""
from contextlib import contextmanager  # >> Importa il decoratore contextmanager, per trasformare la funzione connect in un oggetto da usare con "with".
from pathlib import Path  # >> Importa Path, per il percorso del file users.db.
from typing import Iterator, Optional  # >> Importa Iterator (qualcosa che produce valori, come una funzione con yield) e Optional, etichette di tipo.
import sqlite3  # >> Importa sqlite3, usato qui come etichetta del tipo della connessione.

from src.data.database import get_connection, get_db_path  # >> Importa da database.py get_connection, che apre una connessione con commit e chiusura automatici, e get_db_path, il percorso di platform.db; come spiega la docstring, si usa get_connection e non Repository o init_db, perché nell'.exe init_db copierebbe in users.db tutto il database dei mercati.

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                  INTEGER PRIMARY KEY,
    username            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash       TEXT NOT NULL,
    totp_secret         TEXT NOT NULL,
    totp_confirmed_at   INTEGER,                    -- first correct code
    role                TEXT NOT NULL DEFAULT 'user',
    is_active           INTEGER NOT NULL DEFAULT 1,
    failed_attempts     INTEGER NOT NULL DEFAULT 0,
    locked_until        INTEGER NOT NULL DEFAULT 0,
    last_totp_step      INTEGER NOT NULL DEFAULT 0, -- a code cannot be used twice
    created_at          INTEGER NOT NULL,
    last_login_at       INTEGER,
    password_changed_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,                    -- the token itself is only in the cookie
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
);
"""  # >> Fine della stringa SCHEMA, che inizia alla riga 17 (le righe dentro la stringa sono SQL e non possono avere commenti Python): crea, se mancano, le due tabelle del login; users ha nome unico senza differenza tra maiuscole e minuscole (COLLATE NOCASE), hash della password, segreto TOTP, ruolo, stato attivo, tentativi falliti, fine del blocco, ultimo passo di codice usato (così un codice non vale due volte) e date; sessions ha l'impronta del token come chiave (il token vero sta solo nel cookie), l'utente e le date di creazione e scadenza, e ON DELETE CASCADE cancella le sessioni di un utente cancellato.


def users_db_path() -> Path:  # >> FUNZIONE: restituisce il percorso di users.db, nella stessa cartella di platform.db; come spiega la docstring del file è un database separato, così un login non modifica mai il database dei mercati e hash e segreti non finiscono mai su git; la usano connect di questo file, secret_key in web.py e commands.py; nella dashboard non si vede. HOW TO SAY IT: "users_db_path returns the path of users.db, a separate database next to the market database, so the login data never mix with the market data."
    """users.db, in the folder of platform.db."""
    return get_db_path().parent / "users.db"  # >> Il chiamante riceve la cartella di platform.db (.parent) più "users.db", per esempio FARSIGHT_studio/data/users.db.


@contextmanager  # >> Il decoratore @contextmanager trasforma la funzione sotto in un oggetto da usare con "with connect() as conn:".
def connect() -> Iterator[sqlite3.Connection]:  # >> FUNZIONE: apre una connessione a users.db creando le tabelle se mancano, come dice la docstring, e la presta al blocco with; la usano tutte le funzioni di questo file; nella dashboard non si vede. HOW TO SAY IT: "connect opens a connection to users.db and creates the two tables if they are missing, so the login works even on a brand-new installation."
    """Connection to users.db, with the tables created if missing."""
    with get_connection(users_db_path()) as conn:  # >> Apre la connessione con get_connection sul percorso di users.db: alla fine del blocco farà commit o rollback e chiuderà.
        conn.executescript(SCHEMA)  # >> Esegue lo SCHEMA, cioè i due CREATE TABLE IF NOT EXISTS: se le tabelle esistono già non succede niente.
        yield conn  # >> "yield conn" consegna la connessione al blocco with del chiamante.


def _one(sql: str, params: tuple) -> Optional[dict]:  # >> FUNZIONE: esegue una query di lettura e restituisce la prima riga come dizionario, oppure None; la usano get_user, get_user_by_id e get_session_user; nella dashboard non si vede. HOW TO SAY IT: "_one runs a read query and returns the first row as a dictionary, or None."
    with connect() as conn:  # >> Apre la connessione.
        row = conn.execute(sql, params).fetchone()  # >> Esegue la query con i suoi parametri e prende la prima riga.
    return dict(row) if row else None  # >> Il chiamante riceve la riga come dizionario, oppure None se non c'è.


def _write(sql: str, params: tuple) -> int:  # >> FUNZIONE: esegue una scrittura (INSERT, UPDATE o DELETE) e restituisce il numero di righe modificate, come dice la docstring; la usano tutte le funzioni di scrittura di questo file; nella dashboard non si vede. HOW TO SAY IT: "_write runs one write query and returns how many rows it changed, which lets the callers know whether it worked."
    """Run one write and return the number of rows changed."""
    with connect() as conn:  # >> Apre la connessione.
        return conn.execute(sql, params).rowcount  # >> Il chiamante riceve .rowcount, il numero di righe toccate dalla query: per esempio 1 se un utente è stato inserito, 0 se è stato ignorato.


# ------------------------------------------------------------------ users
def count_users() -> int:  # >> FUNZIONE: restituisce il numero di utenti; la chiama setup_allowed in web.py, per sapere se si è al primo avvio dell'app desktop; nella dashboard decide se compare la pagina di configurazione. HOW TO SAY IT: "count_users returns the number of users; zero means the desktop app is starting for the first time."
    with connect() as conn:  # >> Apre la connessione.
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]  # >> Il chiamante riceve il risultato di SELECT COUNT(*), preso con .fetchone()[0].


def get_user(username: str) -> Optional[dict]:  # >> FUNZIONE: legge un utente dal nome; la usano check_credentials e altre funzioni di service.py e create_demo in commands.py; nella dashboard serve al login. HOW TO SAY IT: "get_user reads a user by username; thanks to COLLATE NOCASE the comparison ignores upper and lower case."
    return _one("SELECT * FROM users WHERE username = ?", (username,))  # >> Il chiamante riceve l'utente come dizionario, oppure None, grazie a _one con la query sul nome.


def get_user_by_id(user_id: int) -> Optional[dict]:  # >> FUNZIONE: legge un utente dal suo id; la usa check_otp in service.py, perché tra password e codice la sessione ricorda l'id dell'utente in attesa; nella dashboard serve al secondo passo del login. HOW TO SAY IT: "get_user_by_id reads a user by its id, used in the second step of the login."
    return _one("SELECT * FROM users WHERE id = ?", (user_id,))  # >> Il chiamante riceve l'utente come dizionario, oppure None.


def add_user(username: str, password_hash: str, totp_secret: str, role: str, now: int) -> bool:  # >> FUNZIONE: aggiunge un utente con nome, hash della password, segreto, ruolo e data; restituisce False se il nome esiste già, come dice la docstring; la chiama create_user in service.py; nella dashboard l'utente potrà fare il login. HOW TO SAY IT: "add_user inserts a user with INSERT OR IGNORE and returns False when the username already exists."
    """False if the username already exists."""
    return _write(  # >> Il chiamante riceve il confronto tra le righe scritte e 1; la query della stringa sotto è INSERT OR IGNORE INTO users, che ignora l'inserimento se il nome esiste già.
        """INSERT OR IGNORE INTO users
           (username, password_hash, totp_secret, role, created_at, password_changed_at)
           VALUES (?, ?, ?, ?, ?, ?)""",  # >> Fine della query, con i 6 segnaposto.
        (username, password_hash, totp_secret, role, now, now)) == 1  # >> I valori: nome, hash, segreto, ruolo e due volte now, per la data di creazione e quella del cambio password; "== 1" trasforma il numero di righe in True o False.


def add_failure(user_id: int, max_attempts: int, locked_until: int) -> None:  # >> FUNZIONE: registra una password o un codice sbagliato e, al quinto (max_attempts), blocca l'utente fino a locked_until e riparte da 0, come dice la docstring; la chiama _add_failure in service.py; nella dashboard l'effetto è il blocco temporaneo dell'account. HOW TO SAY IT: "add_failure counts a wrong attempt in a single SQL update: at the fifth one it sets the lock time and resets the counter."
    """Count a wrong password or code; at max_attempts lock the user and start again from 0."""
    _write(  # >> Esegue la query della stringa sotto: un UPDATE con due CASE WHEN, il "se allora altrimenti" di SQL: se i tentativi più questo raggiungono il massimo, imposta la fine del blocco e azzera i tentativi, altrimenti lascia il blocco com'è e aumenta i tentativi di uno; farlo in una sola query evita problemi se due tentativi arrivano insieme.
        """UPDATE users SET
               locked_until = CASE WHEN failed_attempts + 1 >= ? THEN ? ELSE locked_until END,
               failed_attempts = CASE WHEN failed_attempts + 1 >= ? THEN 0
                                      ELSE failed_attempts + 1 END
           WHERE id = ?""",  # >> Fine della query: si aggiorna solo la riga dell'utente con quell'id.
        (max_attempts, locked_until, max_attempts, user_id))  # >> I valori dei 4 segnaposto, nell'ordine in cui compaiono nella query.


def use_totp_step(user_id: int, step: int) -> bool:  # >> FUNZIONE: segna un codice come usato salvando il suo passo di tempo; restituisce False se quel codice, o uno successivo, era già stato usato, come dice la docstring; la usano check_otp e create_first_user in service.py; nella dashboard impedisce che lo stesso codice valga due volte. HOW TO SAY IT: "use_totp_step marks a code as used: the update only succeeds if the step is newer than the last one used, so the same code can never be used twice."
    """Mark a code as used. False if it (or a later one) was already used."""
    return _write("UPDATE users SET last_totp_step = ? WHERE id = ? AND last_totp_step < ?",  # >> Aggiorna last_totp_step solo se il passo salvato è PIÙ VECCHIO di quello nuovo (last_totp_step < ?): se il codice era già stato usato la condizione è falsa e nessuna riga cambia.
                  (step, user_id, step)) == 1  # >> I valori e "== 1": il chiamante riceve True se la riga è stata aggiornata, cioè il codice era nuovo.


def record_login(user_id: int, now: int) -> None:  # >> FUNZIONE: registra un login riuscito: azzera i tentativi falliti, salva l'ora dell'accesso e, la prima volta, l'ora della conferma del codice; la usano check_otp e create_first_user in service.py; nella dashboard non si vede. HOW TO SAY IT: "record_login resets the failed attempts, stores the time of the login and, the first time, the time the two-factor code was confirmed."
    _write(  # >> Esegue la query della stringa sotto: UPDATE users con tentativi a zero e ultima data di accesso; COALESCE(totp_confirmed_at, ?) scrive la data di conferma solo se era vuota.
        """UPDATE users SET failed_attempts = 0, last_login_at = ?,
               totp_confirmed_at = COALESCE(totp_confirmed_at, ?)
           WHERE id = ?""", (now, now, user_id))  # >> Fine della query, con i valori: due volte l'ora attuale e l'id dell'utente.


def set_totp_secret(user_id: int, secret: str) -> None:  # >> FUNZIONE: salva un nuovo segreto TOTP per un utente, azzerando la conferma e l'ultimo passo usato, perché i codici del nuovo segreto ripartono da capo; la chiama reset_otp in service.py; nella dashboard l'utente dovrà inquadrare un nuovo QR. HOW TO SAY IT: "set_totp_secret stores a new two-factor secret and resets the confirmation and the last used step."
    _write("""UPDATE users SET totp_secret = ?, totp_confirmed_at = NULL, last_totp_step = 0
              WHERE id = ?""", (secret, user_id))  # >> Fine della query UPDATE iniziata sulla riga sopra (che apre la stringa), con i valori: il segreto e l'id dell'utente.


def unlock(user_id: int) -> None:  # >> FUNZIONE: sblocca un utente azzerando i tentativi falliti e la fine del blocco; la chiama unlock in service.py; nella dashboard l'utente può di nuovo fare il login. HOW TO SAY IT: "unlock sets the failed attempts and the lock time back to zero."
    _write("UPDATE users SET failed_attempts = 0, locked_until = 0 WHERE id = ?", (user_id,))  # >> Esegue l'UPDATE che azzera tentativi e blocco per l'utente con quell'id.


# --------------------------------------------------------------- sessions
def add_session(token_hash: str, user_id: int, now: int, expires_at: int) -> None:  # >> FUNZIONE: salva una nuova sessione con l'impronta del token, l'utente, la creazione e la scadenza, dopo aver cancellato le sessioni scadute; la chiama create_session in service.py; nella dashboard è il momento in cui si entra. HOW TO SAY IT: "add_session first deletes the expired sessions, then stores the new one with only the hash of its token."
    _write("DELETE FROM sessions WHERE expires_at <= ?", (now,))  # >> Cancella le sessioni già scadute, così la tabella non cresce all'infinito.
    _write("INSERT INTO sessions VALUES (?, ?, ?, ?)", (token_hash, user_id, now, expires_at))  # >> Inserisce la nuova sessione; INSERT INTO sessions VALUES (...) riempie le colonne nell'ordine della tabella.


def get_session_user(token_hash: str, now: int) -> Optional[dict]:  # >> FUNZIONE: restituisce l'utente attivo di una sessione non scaduta, come dice la docstring, oppure None; la chiama session_user in service.py, quindi a ogni richiesta; nella dashboard decide se l'utente è collegato. HOW TO SAY IT: "get_session_user joins sessions and users to return the active user of a session that has not expired."
    """Active user of a session that has not expired."""
    return _one(  # >> Il chiamante riceve il risultato di _one con la query della stringa sotto.
        """SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
           WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1""",  # >> Fine della query: unisce con JOIN la sessione e il suo utente, e tiene la riga solo se l'impronta coincide, la scadenza è nel futuro e l'utente è attivo; SELECT u.* restituisce solo le colonne dell'utente.
        (token_hash, now))  # >> I valori dei due segnaposto: l'impronta del token e l'ora attuale.


def delete_session(token_hash: str) -> None:  # >> FUNZIONE: cancella una sessione dalla sua impronta; la chiama end_session in service.py, al logout; nella dashboard è il pulsante "Log out". HOW TO SAY IT: "delete_session removes one session, so its token stops working at once."
    _write("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))  # >> Esegue DELETE sulla sessione con quell'impronta.


def delete_user_sessions(user_id: int) -> None:  # >> FUNZIONE: cancella tutte le sessioni di un utente; la chiama reset_otp in service.py, per scollegare l'utente ovunque; nella dashboard l'utente dovrà rifare il login. HOW TO SAY IT: "delete_user_sessions closes every session of a user, for example after a new two-factor secret."
    _write("DELETE FROM sessions WHERE user_id = ?", (user_id,))  # >> Esegue DELETE su tutte le sessioni con quell'id utente.
