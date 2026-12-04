"""The login rules: password, one-time code, lock after errors, sessions.

Login:  check_credentials()  ->  check_otp()  ->  create_session()
Every function returns None when the answer is "no", without saying why: the reason
(wrong password, unknown or locked user...) must not reach the page.
"""
import hashlib  # >> Importa hashlib, il modulo delle funzioni di hash: qui sha256, che trasforma un testo in un'"impronta" di 64 caratteri da cui non si può risalire al testo; si usa per salvare nel database solo l'impronta dei token di sessione.
import secrets  # >> Importa secrets, per creare token e testi casuali sicuri.
import time  # >> Importa time, per l'ora attuale in secondi, usata per scadenze e blocchi.
from typing import Optional  # >> Importa Optional, l'etichetta di tipo "valore oppure None": come dice la docstring, ogni funzione restituisce None quando la risposta è "no".

from src.auth import otp, store  # >> Importa dal pacchetto auth: otp, la logica dei codici a sei cifre, e store, l'accesso al database degli utenti (users.db).
from src.auth.passwords import check_password, hash_password, validate_password  # >> Importa da passwords.py: check_password (controlla una password con il suo hash), hash_password (crea l'hash di una password) e validate_password (controlla che una password nuova sia abbastanza robusta).

ROLES = ("user", "admin")  # >> Crea ROLES, i ruoli permessi per un utente: "user" normale e "admin" amministratore.
MAX_ATTEMPTS = 5                  # wrong passwords or codes before the lock  # >> Crea MAX_ATTEMPTS = 5: come dice il commento degli autori, dopo 5 password o codici sbagliati l'account viene bloccato; protegge dai tentativi di indovinare la password a forza.
LOCK_SECONDS = 15 * 60  # >> Crea LOCK_SECONDS = 15 × 60 = 900 secondi: il blocco dura 15 minuti.
PENDING_SECONDS = 5 * 60          # time to type the code after the password  # >> Crea PENDING_SECONDS = 300: come dice il commento degli autori, dopo la password ci sono 5 minuti per inserire il codice.
SESSION_SECONDS = 8 * 60 * 60  # >> Crea SESSION_SECONDS = 8 × 60 × 60 = 28800 secondi: una sessione dura 8 ore, poi bisogna rifare il login.

# checked when the user does not exist, so that the answer takes the same time
_FAKE_HASH = hash_password(secrets.token_urlsafe(16))  # >> Crea _FAKE_HASH, l'hash di una password casuale: come dice il commento degli autori si controlla quando l'utente non esiste, così la risposta impiega lo stesso tempo; altrimenti un attaccante, misurando i tempi, capirebbe quali nomi utente esistono, perché il controllo di un hash è volutamente lento.


def now() -> int:  # >> FUNZIONE: restituisce l'ora attuale in secondi interi dal 1970 (il "tempo Unix"), il formato usato per tutte le scadenze del login; la usano tutte le funzioni di questo file e web.py; nella dashboard non si vede. HOW TO SAY IT: "now returns the current time as whole seconds, used for every expiry and lock of the login."
    return int(time.time())  # >> Il chiamante riceve time.time() trasformato in numero intero con int().


def _can_try(user: Optional[dict]) -> bool:  # >> FUNZIONE: dice se un utente può provare il login: esiste, è attivo e non è bloccato; la usano check_credentials e check_otp; nella dashboard non si vede. HOW TO SAY IT: "_can_try tells whether a user may try to log in: the user must exist, be active and not be locked."
    return bool(user) and bool(user["is_active"]) and user["locked_until"] <= now()  # >> Il chiamante riceve True solo se l'utente esiste (bool(None) è False), è attivo e la fine del suo blocco è già passata (locked_until minore o uguale all'ora attuale).


def _add_failure(user: dict) -> None:  # >> FUNZIONE: registra un tentativo sbagliato di un utente e, al quinto, lo blocca per 15 minuti; la usano check_credentials e check_otp; nella dashboard l'effetto è il messaggio di account temporaneamente bloccato. HOW TO SAY IT: "_add_failure records a wrong attempt; after five of them the account is locked for fifteen minutes."
    store.add_failure(user["id"], MAX_ATTEMPTS, now() + LOCK_SECONDS)  # >> Chiama store.add_failure con l'id dell'utente, il numero massimo di tentativi e l'ora di fine del blocco, cioè adesso più 15 minuti.


# ------------------------------------------------------------------ login
def check_credentials(username: str, password: str) -> Optional[dict]:  # >> FUNZIONE: primo passo del login: restituisce l'utente se nome e password sono giusti, altrimenti None, senza dire perché; la chiama la pagina login in web.py; nella dashboard decide se dopo il modulo si passa alla pagina del codice. HOW TO SAY IT: "check_credentials is the first step of the login. It always checks a password hash, even for unknown users, so the time of the answer does not reveal which usernames exist, and it counts the wrong attempts."
    """First step: the user if username and password are right."""
    user = store.get_user(username.strip())  # >> Cerca l'utente nel database degli utenti, con il nome senza spazi ai lati.
    password_ok = check_password(password, user["password_hash"] if user else _FAKE_HASH)  # >> Controlla la password con l'hash dell'utente, oppure, se l'utente non esiste, con l'hash finto: così il controllo, lento di proposito, avviene sempre e i tempi sono uguali.
    if not _can_try(user):  # >> Se l'utente non può provare (non esiste, non è attivo o è bloccato), ...
        return None  # >> ... web.py riceve None; questo controllo viene DOPO quello della password proprio per non cambiare i tempi.
    if not password_ok:  # >> Se la password è sbagliata, ...
        _add_failure(user)  # >> ... registra il tentativo sbagliato, ...
        return None  # >> ... e web.py riceve None.
    return user        # the errors are reset only after the code, see check_otp()  # >> web.py riceve l'utente; come dice il commento degli autori, il contatore degli errori viene azzerato solo dopo il codice, in check_otp, così chi conosce la password ma non ha il telefono non può azzerarlo.


def check_otp(user_id: int, code: str) -> Optional[dict]:  # >> FUNZIONE: secondo passo del login: restituisce l'utente se il codice a sei cifre è giusto e non è mai stato usato, altrimenti None; la chiama la pagina otp in web.py; nella dashboard decide se dopo il codice si entra nella home. HOW TO SAY IT: "check_otp is the second step: it checks the six-digit code against the secret of the user, accepts each code only once, and records the login."
    """Second step: the user if the code is right and was never used."""
    user = store.get_user_by_id(user_id)  # >> Legge l'utente in attesa dal suo id.
    if not _can_try(user):  # >> Se l'utente non può provare, ...
        return None  # >> ... web.py riceve None.
    step = otp.matching_step(user["totp_secret"], code.replace(" ", ""), now())  # >> otp.matching_step controlla il codice, tolti gli spazi, rispetto al segreto dell'utente e all'ora attuale, e restituisce il "passo" di tempo di 30 secondi a cui il codice corrisponde, oppure None se è sbagliato.
    if step is None or not store.use_totp_step(user_id, step):  # >> Se il codice è sbagliato, oppure store.use_totp_step dice che quel passo era già stato usato (così lo stesso codice non vale due volte, nemmeno se qualcuno lo vede), ...
        _add_failure(user)  # >> ... registra il tentativo sbagliato, ...
        return None  # >> ... e web.py riceve None.
    store.record_login(user_id, now())  # >> Registra il login riuscito, che azzera il contatore degli errori e salva l'ora dell'accesso.
    return user  # >> web.py riceve l'utente, e creerà la sessione.


def pending_expired(password_ok_at: int) -> bool:  # >> FUNZIONE: dice se è passato troppo tempo, più di 5 minuti, tra la password e il codice; la chiama la pagina otp in web.py; nella dashboard l'effetto è il ritorno alla pagina di login. HOW TO SAY IT: "pending_expired is true when more than five minutes passed between the password and the code, so the login must start again."
    """True if too much time has passed between the password and the code."""
    return now() - password_ok_at > PENDING_SECONDS  # >> Il chiamante riceve True se l'ora attuale meno l'ora della password supera 300 secondi.


# --------------------------------------------------------------- sessions
def _hash_token(token: str) -> str:  # >> FUNZIONE: calcola l'impronta SHA-256 di un token di sessione; la usano create_session, session_user ed end_session; nella dashboard non si vede, ma così il database non contiene mai i token veri: chi lo rubasse non potrebbe usare le sessioni. HOW TO SAY IT: "_hash_token returns the SHA-256 hash of a session token: the database stores only this hash, never the token itself."
    return hashlib.sha256(token.encode()).hexdigest()  # >> Il chiamante riceve l'impronta in esadecimale: .encode() trasforma il testo in byte, sha256 calcola l'impronta e .hexdigest() la scrive come 64 caratteri.


def create_session(user_id: int) -> str:  # >> FUNZIONE: crea una nuova sessione di 8 ore per un utente e restituisce il token da mettere nel cookie; come dice la docstring, il token va nel cookie e nel database solo la sua impronta; la chiamano otp e _setup_confirm in web.py; nella dashboard è il momento in cui si entra. HOW TO SAY IT: "create_session creates a random token for the user, stores only its hash with an expiry of eight hours, and returns the token for the cookie."
    """New session: the token goes in the cookie, only its hash in the database."""
    token = secrets.token_urlsafe(32)  # >> Un token casuale di 32 byte scritto come testo sicuro per i cookie.
    store.add_session(_hash_token(token), user_id, now(), now() + SESSION_SECONDS)  # >> Salva nel database degli utenti l'impronta del token, l'utente, l'ora di creazione e la scadenza, adesso più 8 ore.
    return token  # >> web.py riceve il token e lo salva nella sessione del browser.


def session_user(token: Optional[str]) -> Optional[dict]:  # >> FUNZIONE: restituisce l'utente di una sessione, oppure None se il token manca, la sessione è scaduta o chiusa; la chiama require_login in web.py prima di ogni richiesta; nella dashboard decide se l'utente è collegato. HOW TO SAY IT: "session_user returns the user of a session token, or None when the session is missing, expired or closed. It runs before every request."
    """User of a session, None if it is missing, expired or closed."""
    return store.get_session_user(_hash_token(token), now()) if token else None  # >> Il chiamante riceve l'utente trovato da store.get_session_user con l'impronta del token e l'ora attuale (che esclude le sessioni scadute), oppure None se non c'è un token.


def end_session(token: Optional[str]) -> None:  # >> FUNZIONE: chiude una sessione cancellandola dal database; la chiama logout in web.py; nella dashboard è il pulsante "Log out". HOW TO SAY IT: "end_session deletes the session from the database, so the token stops working immediately."
    if token:  # >> Se c'è un token, ...
        store.delete_session(_hash_token(token))  # >> ... cancella dal database la sessione con la sua impronta.


# ---------------------------------------------------- administration (manage.py)
def _existing_user(username: str) -> dict:  # >> FUNZIONE: restituisce un utente esistente oppure solleva un errore con un messaggio chiaro; la usano reset_otp e unlock, cioè i comandi di amministrazione di manage.py; nella dashboard non si vede. HOW TO SAY IT: "_existing_user returns a user or raises an error with a clear message, for the administration commands."
    user = store.get_user(username.strip())  # >> Cerca l'utente per nome.
    if user is None:  # >> Se non esiste, ...
        raise ValueError(f"User not found: {username}")  # >> ... solleva un ValueError "User not found", che manage.py stampa nel terminale.
    return user  # >> Il chiamante riceve l'utente.


def create_user(username: str, password: str, role: str = "user",  # >> FUNZIONE: crea un utente da riga di comando con nome, password, ruolo e segreto facoltativo, e restituisce il segreto OTP da mettere nel codice QR; la chiamano auth/commands.py (comando manage.py create-user) e create_first_user di questo file; nella dashboard l'utente creato è quello che può fare il login. HOW TO SAY IT: "create_user creates an account from the command line: it validates the name and the role, creates a new two-factor secret if none is given, stores the hashed password, and returns the secret for the QR code."
                secret: Optional[str] = None) -> str:  # >> Il segreto facoltativo; "-> str" dice che restituisce il segreto.
    """Create a user and return the OTP secret to put in the QR code."""
    username = username.strip()  # >> Toglie gli spazi dal nome.
    if not username:  # >> Se il nome è vuoto, ...
        raise ValueError("The username is empty.")  # >> ... solleva un errore con il messaggio "The username is empty."
    if role not in ROLES:  # >> Se il ruolo non è tra quelli permessi, ...
        raise ValueError(f"The role must be one of {ROLES}.")  # >> ... solleva un errore con l'elenco dei ruoli validi.
    secret = secret or otp.new_secret()  # >> Usa il segreto passato oppure, con "or", ne crea uno nuovo con otp.new_secret.
    otp.validate_secret(secret)  # >> Controlla che il segreto sia valido, altrimenti otp.validate_secret solleva un errore.
    if not store.add_user(username, hash_password(password), secret, role, now()):  # >> Prova ad aggiungere l'utente al database con la password trasformata in hash (mai la password vera); store.add_user restituisce False se il nome esiste già, ...
        raise ValueError(f"The user already exists: {username}")  # >> ... e in quel caso solleva l'errore "The user already exists".
    return secret  # >> Il chiamante riceve il segreto, che commands.py trasforma in un codice QR da inquadrare.


# --------------------------------------- first start of the desktop application (setup)
def check_new_account(username: str, password: str, repeated: str) -> None:  # >> FUNZIONE: controlla che il nuovo account della configurazione iniziale si possa creare: nome non vuoto, password uguale alla ripetizione e abbastanza robusta; se no solleva un ValueError con un messaggio per l'utente, come dice la docstring; la chiama _setup_account in web.py; nella dashboard sono i messaggi di errore della pagina setup. HOW TO SAY IT: "check_new_account checks the account chosen on the first start: a non-empty name, the same password typed twice and a strong enough password."
    """Raise ValueError (with a message for the user) if the account cannot be created."""
    if not username.strip():  # >> Se il nome, senza spazi, è vuoto, ...
        raise ValueError("The username is empty.")  # >> ... solleva l'errore "The username is empty."
    if password != repeated:  # >> Se le due password scritte sono diverse, ...
        raise ValueError("The two passwords are different.")  # >> ... solleva l'errore "The two passwords are different."
    validate_password(password)  # >> Controlla la robustezza della password con validate_password, che solleva un errore se è troppo debole.


def create_first_user(username: str, password: str, secret: str, code: str) -> Optional[dict]:  # >> FUNZIONE: crea il primo utente, con ruolo admin, SOLO se il codice dimostra che l'app di autenticazione è stata configurata; come spiega la docstring, l'account viene creato dopo un codice giusto, così chi chiude la finestra prima di inquadrare il QR non resta mai chiuso fuori da un account senza codici funzionanti; restituisce l'utente oppure None; la chiama _setup_confirm in web.py; nella dashboard è la fine della configurazione iniziale. HOW TO SAY IT: "create_first_user creates the first administrator only after a correct code, which proves that the authenticator app was set up. That code is marked as used and the login is recorded."
    """Create the first user (admin) ONLY if the code proves that the app was set up.

    The account is created after a correct code: a user who closes the window before
    scanning the QR code is never locked out of an account without a working OTP.
    """
    step = otp.matching_step(secret, code.replace(" ", ""), now())  # >> Controlla il codice, senza spazi, rispetto al segreto del QR.
    if step is None:  # >> Se il codice è sbagliato, ...
        return None  # >> ... web.py riceve None e mostra di nuovo il QR.
    create_user(username, password, "admin", secret)  # >> Crea l'utente con ruolo "admin" e il segreto già mostrato nel QR.
    user = store.get_user(username.strip())  # >> Rilegge l'utente appena creato.
    store.use_totp_step(user["id"], step)       # this code cannot be used again  # >> Segna il passo di tempo del codice come usato: come dice il commento degli autori, questo codice non si potrà usare di nuovo.
    store.record_login(user["id"], now())  # >> Registra il primo login.
    return user  # >> web.py riceve l'utente e crea la sessione.


def reset_otp(username: str) -> str:  # >> FUNZIONE: crea un nuovo segreto OTP per un utente, per esempio se ha perso il telefono, e chiude tutte le sue sessioni aperte, come dice la docstring; restituisce il nuovo segreto; la chiamano auth/commands.py (comando manage.py reset-otp); nella dashboard non si vede. HOW TO SAY IT: "reset_otp gives a user a new two-factor secret, for example after losing the phone, and closes all the open sessions of that user."
    """New OTP secret; the open sessions of the user are closed."""
    user = _existing_user(username)  # >> Legge l'utente, o solleva un errore se non esiste.
    secret = otp.new_secret()  # >> Crea un nuovo segreto.
    store.set_totp_secret(user["id"], secret)  # >> Lo salva nel database al posto di quello vecchio.
    store.delete_user_sessions(user["id"])  # >> Cancella tutte le sessioni dell'utente: chi era collegato con il vecchio telefono viene scollegato.
    return secret  # >> Il chiamante riceve il nuovo segreto, da trasformare in QR.


def unlock(username: str) -> None:  # >> FUNZIONE: sblocca un utente bloccato dopo troppi tentativi sbagliati; la chiama auth/commands.py (comando manage.py unlock); nella dashboard l'utente può di nuovo fare il login. HOW TO SAY IT: "unlock removes the temporary lock of a user, from the command line."
    store.unlock(_existing_user(username)["id"])  # >> Trova l'utente (o solleva un errore) e chiama store.unlock con il suo id, che azzera i tentativi e il blocco.
