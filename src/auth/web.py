"""Login pages (plain Flask) and protection of the whole application.

init_auth(server) is called once, with the Flask server of the Dash app:
    /login   username + password
    /otp     one-time code
    /logout  closes the session on the server
    /setup   desktop application only, first start: creates the first account
Everything else (pages, callbacks, layout, data) needs a complete session.
"""
import hmac  # >> Importa hmac, di cui si usa hmac.compare_digest, un confronto tra due testi che impiega sempre lo stesso tempo: un confronto normale si ferma al primo carattere diverso, e misurando i tempi un attaccante potrebbe indovinare il token un carattere alla volta.
import logging  # >> Importa logging, per scrivere nel terminale l'avviso quando il login è spento.
import os  # >> Importa os, per leggere le variabili d'ambiente AUTH_ENABLED, SECRET_KEY e COOKIE_SECURE.
import secrets  # >> Importa secrets, il modulo per generare valori casuali sicuri per la crittografia (chiavi, token), a differenza di random che è prevedibile.
import sys  # >> Importa sys, per sapere se l'app gira come .exe (sys.frozen).
import time  # >> Importa time, per la scadenza di 10 minuti della configurazione del primo account.
from functools import wraps  # >> Importa wraps, un decoratore che, quando una funzione ne avvolge un'altra, le copia nome e documentazione; Flask ne ha bisogno per distinguere le pagine.
from typing import Callable  # >> Importa Callable, l'etichetta di tipo per "una funzione".

from flask import (Blueprint, Flask, Response, abort, g, redirect, render_template, request,  # >> Importa da Flask, il piccolo framework web su cui è costruito Dash: Blueprint (un gruppo di pagine da registrare insieme), Flask (la classe del server), Response (una risposta HTTP), abort (interrompe con un codice di errore come 403), g (un oggetto dove salvare dati della richiesta corrente, qui l'utente), redirect (manda il browser a un'altra pagina), render_template (riempie un modello HTML), request (la richiesta corrente, con il percorso e i dati del modulo); ...
                   session)  # >> ... e session, la sessione: un piccolo dizionario salvato in un cookie firmato del browser, che il server ritrova a ogni richiesta.

# imported as totp: this file also has a page function called otp() (the /otp page)
from src.auth import otp as totp, service, store  # >> Importa dal pacchetto auth tre moduli: otp (i codici a sei cifre), rinominato totp perché, come dice il commento degli autori, questo file ha una pagina chiamata otp(), service (la logica del login: password, codici, sessioni) e store (l'accesso al database degli utenti).
from src.config import APP_NAME  # >> Importa APP_NAME, "FARSIGHT", mostrato nelle pagine di login.

log = logging.getLogger(__name__)  # >> Crea il logger di questo file.
auth = Blueprint("auth", __name__, template_folder="templates", static_folder="static",  # >> Crea il Blueprint "auth", il gruppo delle pagine del login (/login, /otp, /logout, /setup); template_folder dice dove sono i modelli HTML delle pagine e static_folder dove sono i loro file statici (CSS); continua sotto.
                 static_url_path="/auth/static")  # >> static_url_path dice a quale indirizzo vengono serviti i file statici, /auth/static.

PUBLIC_PAGES = ("/login", "/otp", "/logout", "/setup")  # >> Crea PUBLIC_PAGES, la tupla delle pagine visibili SENZA login: login, codice, logout e configurazione del primo account.
PUBLIC_FILES = ("/assets/", "/auth/static/")    # style, logo: no data  # >> Crea PUBLIC_FILES, gli inizi degli indirizzi dei file pubblici: lo stile e il logo, che come dice il commento degli autori non contengono dati e servono alla pagina di login per avere il suo aspetto.
MIN_KEY_LENGTH = 32  # >> Crea MIN_KEY_LENGTH = 32, la lunghezza minima della chiave segreta che firma i cookie: una chiave più corta è troppo facile da indovinare.

# one message for every reason: it must not reveal which usernames exist
LOGIN_ERROR = "Invalid credentials, or account temporarily locked."  # >> Crea LOGIN_ERROR, il messaggio mostrato quando il login fallisce: come dice il commento degli autori è lo stesso per ogni motivo (nome sbagliato, password sbagliata o account bloccato), così un attaccante non può scoprire quali nomi utente esistono.
OTP_ERROR = "Invalid code, or account temporarily locked. A code can be used only once."  # >> Crea OTP_ERROR, il messaggio quando il codice a sei cifre è sbagliato, ricordando che ogni codice si può usare una sola volta.
EXPIRED = "The page has expired. Please try again."  # >> Crea EXPIRED, il messaggio quando la pagina è scaduta, per esempio un modulo aperto da troppo tempo o con il token CSRF non valido.
SETUP_CODE_ERROR = "Wrong code: check the time of the phone and try again."  # >> Crea SETUP_CODE_ERROR, il messaggio quando il codice della configurazione iniziale è sbagliato, con il consiglio di controllare l'ora del telefono, perché i codici dipendono dall'orario.

# first start of the desktop app: accounts waiting for their first code, kept ONLY in the
# memory of this process (never in a cookie). Key = random token stored in the session.
_pending_setups: dict = {}  # >> Crea _pending_setups, un dizionario vuoto: come spiega il commento degli autori, durante il primo avvio dell'app desktop tiene gli account in attesa del primo codice SOLO nella memoria del programma, mai in un cookie, perché contengono la password; la chiave è un token casuale salvato nella sessione.


# --------------------------------------------------------------- settings
def auth_enabled() -> bool:  # >> FUNZIONE: dice se il login è attivo, restituendo True o False; come dice la docstring solo AUTH_ENABLED=false lo spegne, e mai nell'.exe; la chiama init_auth in questo file; nella dashboard decide se compare la pagina di login. HOW TO SAY IT: "auth_enabled tells whether the login is on. Only AUTH_ENABLED=false in the settings can switch it off, and never in the desktop executable."
    """Only AUTH_ENABLED=false switches the login off, and never in the executable."""
    value = os.environ.get("AUTH_ENABLED", "true").strip().lower()  # >> Legge AUTH_ENABLED, con "true" come riserva, senza spazi e in minuscolo.
    return value != "false" or getattr(sys, "frozen", False)  # >> init_auth riceve True se il valore non è "false" OPPURE se l'app è un .exe: così una persona che riceve l'app desktop non può spegnere il login cambiando una variabile.


def secret_key() -> str:  # >> FUNZIONE: restituisce la chiave segreta che firma i cookie della sessione: SECRET_KEY dal file .env se è lunga almeno 32 caratteri, altrimenti una chiave casuale salvata in un file locale secret.key creato al primo avvio; la chiama init_auth; nella dashboard non si vede, ma senza di lei chiunque potrebbe falsificare un cookie di sessione. HOW TO SAY IT: "secret_key returns the key that signs the session cookies: SECRET_KEY from the environment if it is long enough, otherwise a random key stored in a local file created on the first start."
    """Key that signs the cookies: SECRET_KEY, or a local file created at the first start."""
    key = os.environ.get("SECRET_KEY", "")  # >> Legge SECRET_KEY dalle variabili d'ambiente, stringa vuota se manca.
    if len(key) >= MIN_KEY_LENGTH:              # too short (e.g. "change-me"): ignored  # >> Se è lunga almeno 32 caratteri, ...; come dice il commento degli autori, una chiave troppo corta come "change-me" viene ignorata.
        return key  # >> ... init_auth riceve quella chiave.
    path = store.users_db_path().parent / "secret.key"  # >> Altrimenti il percorso del file secret.key, nella stessa cartella del database degli utenti.
    try:  # >> Apre un blocco protetto.
        with open(path, "x", encoding="utf-8") as file:  # >> Apre il file in modalità "x", che crea un file NUOVO e dà errore se esiste già: così la chiave viene creata una sola volta e non cambia mai, altrimenti tutti gli utenti verrebbero scollegati a ogni avvio.
            file.write(secrets.token_hex(32))  # >> Scrive nel file una chiave casuale di 64 caratteri esadecimali (32 byte) generata da secrets.token_hex.
    except FileExistsError:  # >> Se il file esiste già, ...
        pass  # >> ... non fa niente: si usa la chiave già salvata.
    return path.read_text(encoding="utf-8")  # >> init_auth riceve il contenuto del file, la chiave.


def init_auth(server: Flask) -> None:  # >> FUNZIONE: protegge tutte le pagine del server Flask: imposta la chiave e le opzioni dei cookie, registra le pagine del login e aggiunge tre funzioni eseguite a ogni richiesta (controllo del login, pulsante di logout, intestazioni di sicurezza); la chiama create_app in ui/app.py, subito dopo aver creato l'app; nella dashboard è il motivo per cui prima di tutto compare la pagina di login. HOW TO SAY IT: "init_auth protects the whole Flask server behind the Dash app. It sets the signed session cookie, registers the login pages and adds a check that runs before every request, so nothing but the login is visible without a session."
    """Protect every page of the Flask server."""
    if not auth_enabled():  # >> Se il login è spento, ...
        log.warning("AUTH_ENABLED=false: the login is OFF. Use it only for development.")  # >> ... scrive un avviso nel terminale: va usato solo in sviluppo.
        return  # >> ... ed esce senza proteggere niente.
    server.secret_key = secret_key()  # >> Imposta la chiave che firma i cookie: Flask firma la sessione con questa chiave, e un cookie modificato dall'utente non viene accettato.
    server.config.update(  # >> Aggiorna la configurazione del server con le opzioni del cookie della sessione, sulle righe seguenti.
        SESSION_COOKIE_NAME="farsight_session",  # >> Il nome del cookie, "farsight_session".
        SESSION_COOKIE_HTTPONLY=True,  # >> HttpOnly: il cookie non è leggibile da JavaScript, quindi uno script malevolo inserito in una pagina non può rubarlo.
        SESSION_COOKIE_SAMESITE="Lax",  # >> SameSite="Lax": il browser non manda il cookie nelle richieste che partono da altri siti, una protezione in più contro gli attacchi CSRF.
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() == "true",  # HTTPS  # >> Secure: il cookie viaggia solo su HTTPS, ma solo se COOKIE_SECURE=true, come dice il commento degli autori, perché in locale su http://127.0.0.1 non c'è HTTPS e il login non funzionerebbe.
    )
    server.register_blueprint(auth)  # >> Registra il Blueprint, cioè aggiunge al server le pagine /login, /otp, /logout e /setup.
    server.before_request(require_login)  # >> before_request registra require_login come funzione eseguita PRIMA di ogni richiesta, comprese le pagine di Dash e i suoi callback.
    server.after_request(add_logout_button)  # >> after_request registra add_logout_button, eseguita DOPO ogni richiesta per aggiungere il pulsante di logout alle pagine.
    server.after_request(add_headers)  # >> Registra anche add_headers, che aggiunge le intestazioni di sicurezza a ogni risposta.


# ------------------------------------------------------------- protection
def _is_public() -> bool:  # >> FUNZIONE: dice se l'indirizzo richiesto è pubblico, cioè una pagina del login o un file di stile o logo; la usano require_login e add_logout_button; nella dashboard non si vede. HOW TO SAY IT: "_is_public tells whether the requested address can be opened without logging in: the login pages and the style files."
    return request.path in PUBLIC_PAGES or request.path.startswith(PUBLIC_FILES)  # >> Il chiamante riceve True se il percorso è una delle pagine pubbliche oppure inizia con uno dei percorsi dei file pubblici (startswith accetta una tupla di inizi possibili).


def setup_allowed() -> bool:  # >> FUNZIONE: dice se è permessa la configurazione del primo account: True solo nell'.exe e solo finché non esiste nessun utente; come dice la docstring mai sul web, perché lì il primo visitatore potrebbe prendersi il primo account; la chiamano require_login, login e setup; nella dashboard decide se al primo avvio dell'app desktop compare la pagina "setup". HOW TO SAY IT: "setup_allowed is true only in the desktop executable and only while there is no account yet. On the web the first account is created from the command line, otherwise the first visitor could take it."
    """True only in the executable and only while no account exists (first start).

    Never on the web: there the first visitor could take the first account.
    """
    return getattr(sys, "frozen", False) and store.count_users() == 0  # >> Il chiamante riceve True se l'app è un .exe e il numero di utenti nel database degli utenti è zero.


def require_login():  # >> FUNZIONE: viene eseguita da Flask prima di OGNI richiesta: legge l'utente della sessione e, se non c'è e l'indirizzo non è pubblico, blocca la richiesta; come dice la docstring, senza sessione si vede solo il login; registrata da init_auth; nella dashboard è il motivo per cui senza login si viene mandati alla pagina di accesso. HOW TO SAY IT: "require_login runs before every request. It loads the user of the session; if there is none and the page is not public, it answers 401 to Dash callbacks and redirects normal pages to the login."
    """Runs before EVERY request: without a session, nothing but the login is visible."""
    g.user = service.session_user(session.get("token"))  # >> Cerca l'utente collegato al token della sessione con service.session_user e lo salva in g.user, dove resterà per tutta la richiesta; None se non c'è un token valido.
    if g.user or _is_public():  # >> Se c'è un utente oppure l'indirizzo è pubblico, ...
        return None  # >> ... restituisce None, che per Flask vuol dire "prosegui normalmente con la richiesta".
    if request.path.startswith("/_"):           # Dash callbacks and layout  # >> Se il percorso inizia con "/_", come dice il commento degli autori è una richiesta interna di Dash (callback o layout, per esempio /_dash-update-component), ...
        return Response("Login required", status=401)  # >> ... risponde con il codice 401 "Login required" invece di un reindirizzamento, perché un callback non può mostrare una pagina.
    return redirect("/setup" if setup_allowed() else "/login")  # >> Per le pagine normali reindirizza a /setup se si è al primo avvio dell'app desktop, altrimenti a /login.


def require_role(role: str) -> Callable:  # >> FUNZIONE: crea un decoratore per una pagina Flask che solo gli utenti con un certo ruolo possono aprire, per esempio @require_role("admin"); oggi nessuna pagina lo usa; nella dashboard non si vede. HOW TO SAY IT: "require_role builds a decorator that lets only users with a given role open a page. It is ready for an admin page but not used yet."
    """Decorator of a Flask page: only users with this role can open it."""
    def decorator(page: Callable) -> Callable:  # >> FUNZIONE: il decoratore vero e proprio, che riceve la pagina da proteggere e restituisce una versione avvolta; un decoratore è una funzione che riceve una funzione e ne restituisce un'altra; la usa require_role. HOW TO SAY IT: "decorator receives the page function and returns a wrapped version that checks the role first."
        @wraps(page)  # >> @wraps(page) copia nome e documentazione della pagina originale sulla funzione che la avvolge.
        def wrapper(*args, **kwargs):  # >> FUNZIONE: la funzione che prende il posto della pagina; *args e **kwargs raccolgono tutti gli argomenti, posizionali e per nome, così può avvolgere qualsiasi pagina; la esegue Flask quando si apre la pagina. HOW TO SAY IT: "wrapper checks the role of the current user and then calls the real page."
            if not g.user or g.user["role"] != role:  # >> Se non c'è un utente oppure il suo ruolo non è quello richiesto, ...
                abort(403)  # >> ... interrompe con il codice 403 "Forbidden", accesso negato.
            return page(*args, **kwargs)  # >> Altrimenti chiama la pagina vera passandole gli stessi argomenti e restituisce la sua risposta.
        return wrapper  # >> decorator restituisce la funzione avvolta.
    return decorator  # >> require_role restituisce il decoratore, pronto per essere usato con @.


def add_logout_button(response: Response) -> Response:  # >> FUNZIONE: dopo ogni richiesta aggiunge il pulsante di logout alle pagine HTML della dashboard, inserendolo prima della fine del documento; come dice la docstring così home.py non deve essere modificato; registrata da init_auth; nella dashboard è il pulsante "Log out" con il nome dell'utente. HOW TO SAY IT: "add_logout_button runs after every request and injects the logout button into the HTML pages of the dashboard, so the Dash code does not need to know about the login."
    """Add the logout button to the pages of the dashboard (home.py is not changed)."""
    user = g.get("user")  # >> Legge l'utente della richiesta da g; .get non dà errore se non c'è. La condizione seguente continua sulla riga 123 grazie alla barra finale della riga 122, e controlla: c'è un utente, la pagina non è pubblica, la risposta è HTML ...
    if user and not _is_public() and response.mimetype == "text/html" \
            and response.status_code == 200:  # >> ... e la risposta è andata bene (codice 200): solo in questo caso si aggiunge il pulsante, mai sui file CSS, sulle risposte dei callback o sugli errori.
        button = render_template("logout.html", username=user["username"], csrf=csrf_token())  # >> Riempie il modello logout.html con il nome dell'utente e il token CSRF, perché il logout è un modulo inviato con POST.
        response.set_data(response.get_data(as_text=True).replace("</body>", button + "</body>"))  # >> Sostituisce nel testo della pagina il tag di chiusura </body> con il pulsante seguito da </body>, cioè lo inserisce in fondo alla pagina.
    return response  # >> Flask riceve la risposta, modificata o no, e la manda al browser.


def add_headers(response: Response) -> Response:  # >> FUNZIONE: aggiunge a ogni risposta le intestazioni HTTP di sicurezza; registrata da init_auth; nella dashboard non si vede, ma protegge da alcuni attacchi del browser. HOW TO SAY IT: "add_headers adds security headers to every response: the pages cannot be put inside a frame of another site, the browser cannot guess file types, and pages are never cached."
    response.headers["X-Frame-Options"] = "DENY"  # >> X-Frame-Options: DENY vieta di mostrare le pagine dentro un riquadro (iframe) di un altro sito, che potrebbe ingannare l'utente facendolo cliccare su pulsanti nascosti (clickjacking).
    response.headers["X-Content-Type-Options"] = "nosniff"  # >> X-Content-Type-Options: nosniff dice al browser di non "indovinare" il tipo di un file, così un file non può essere eseguito come script se non lo è.
    if response.mimetype in ("text/html", "application/json"):  # >> Per le risposte HTML e JSON, cioè pagine e dati, ...
        response.headers["Cache-Control"] = "no-store"    # nothing visible after the logout  # >> ... Cache-Control: no-store vieta al browser di salvarle: come dice il commento degli autori, dopo il logout premendo "indietro" non si vede più niente.
    return response  # >> Flask riceve la risposta con le intestazioni aggiunte.


# ------------------------------------------------------------------- CSRF
def csrf_token() -> str:  # >> FUNZIONE: restituisce il token CSRF della sessione, creandolo la prima volta: è un testo casuale inserito in ogni modulo, che un altro sito non può conoscere, come dice la docstring; lo usano add_logout_button, _page e _setup_qr; nella dashboard è un campo nascosto dei moduli di login. HOW TO SAY IT: "csrf_token returns a random token stored in the session and placed in every form. Another website cannot know it, so it cannot send forms on behalf of the user."
    """Token of the forms: another website cannot know it."""
    if "csrf" not in session:  # >> Se la sessione non ha ancora un token, ...
        session["csrf"] = secrets.token_urlsafe(32)  # >> ... ne crea uno casuale con secrets.token_urlsafe(32), un testo sicuro da usare negli indirizzi.
    return session["csrf"]  # >> Il chiamante riceve il token della sessione.


def csrf_is_valid() -> bool:  # >> FUNZIONE: controlla che il token CSRF inviato dal modulo sia uguale a quello della sessione; la usano login, otp, logout e setup prima di accettare un modulo; nella dashboard non si vede. HOW TO SAY IT: "csrf_is_valid compares the token sent with the form with the one in the session, in constant time, and rejects the form if they differ."
    expected, received = session.get("csrf", ""), request.form.get("csrf", "")  # >> Legge il token atteso dalla sessione e quello ricevuto dal modulo, con la stringa vuota come riserva.
    return bool(expected) and hmac.compare_digest(expected.encode(), received.encode())  # >> Il chiamante riceve True solo se il token atteso non è vuoto e i due coincidono, confrontati con hmac.compare_digest in tempo costante; .encode() trasforma i testi in byte.


# ------------------------------------------------------------------ pages
def _page(template: str, error: str = "", status: int = 200):  # >> FUNZIONE: costruisce una pagina del login dal suo modello HTML, con il nome dell'app, il token CSRF e un eventuale messaggio di errore, e restituisce la coppia (pagina, codice HTTP); la usano login, otp e setup; nella dashboard sono le pagine di accesso. HOW TO SAY IT: "_page renders a login page template with the app name, the CSRF token and an optional error, together with the HTTP status code."
    return render_template(template, app_name=APP_NAME, csrf=csrf_token(), error=error), status  # >> Il chiamante riceve la pagina HTML riempita da render_template e il codice di stato, 200 se va tutto bene, 400 o 401 per gli errori.


@auth.route("/login", methods=["GET", "POST"])  # >> @auth.route registra la funzione sotto come pagina all'indirizzo /login, accettando sia GET (aprire la pagina) sia POST (inviare il modulo).
def login():  # >> FUNZIONE: la pagina /login, primo passo: mostra il modulo e, quando viene inviato, controlla nome e password; se sono giusti ricorda l'utente "in attesa" nella sessione e manda alla pagina del codice; la esegue Flask quando il browser apre /login; nella dashboard è la pagina con nome utente e password. HOW TO SAY IT: "login is the first step: it checks the username and password and, if they are correct, remembers the user as pending and sends the browser to the one-time code page. The same error message is shown for every failure."
    if g.user:  # >> Se l'utente è già collegato, ...
        return redirect("/")  # >> ... lo manda alla home.
    if setup_allowed():                         # first start of the desktop app  # >> Se si è al primo avvio dell'app desktop, come dice il commento degli autori, ...
        return redirect("/setup")  # >> ... manda alla configurazione del primo account.
    if request.method == "GET":  # >> Se il browser sta solo aprendo la pagina (GET), ...
        return _page("login.html")  # >> ... mostra il modulo vuoto.
    if not csrf_is_valid():  # >> Se il modulo è stato inviato senza un token CSRF valido, ...
        return _page("login.html", EXPIRED, 400)  # >> ... mostra il modulo con il messaggio "pagina scaduta" e il codice 400.
    user = service.check_credentials(request.form.get("username", ""),  # >> Controlla nome e password con service.check_credentials, che restituisce l'utente oppure None; request.form contiene i campi inviati dal modulo; ...
                                     request.form.get("password", ""))  # >> ... il secondo argomento è la password.
    if user is None:  # >> Se le credenziali sono sbagliate o l'account è bloccato, ...
        return _page("login.html", LOGIN_ERROR, 401)  # >> ... mostra il modulo con il messaggio unico di errore e il codice 401.
    session.clear()  # >> Svuota la sessione, per non tenere niente di una sessione precedente (protezione contro la "session fixation").
    session["pending_id"], session["password_ok_at"] = user["id"], service.now()  # >> Salva nella sessione l'id dell'utente in attesa e l'ora in cui la password è stata verificata, così la pagina del codice sa chi deve verificare e se è passato troppo tempo.
    return redirect("/otp")  # >> Manda alla pagina del codice a sei cifre.


@auth.route("/otp", methods=["GET", "POST"])  # >> Registra la pagina /otp, per GET e POST.
def otp():  # >> FUNZIONE: la pagina /otp, secondo passo: chiede il codice a sei cifre dell'app di autenticazione e, se è giusto, crea la sessione completa; la esegue Flask; nella dashboard è la pagina del codice dopo la password. HOW TO SAY IT: "otp is the second step of the login: it checks the six-digit code of the authenticator app for the pending user and, if it is correct, creates a full session and opens the dashboard."
    if g.user:  # >> Se l'utente è già collegato, ...
        return redirect("/")  # >> ... lo manda alla home.
    if "pending_id" not in session or service.pending_expired(session["password_ok_at"]):  # >> Se non c'è un utente in attesa oppure è passato troppo tempo dalla password (service.pending_expired), ...
        session.clear()  # >> ... svuota la sessione, ...
        return redirect("/login")  # >> ... e manda di nuovo al login: non si può arrivare al codice senza aver appena inserito la password.
    if request.method == "GET":  # >> Se il browser sta solo aprendo la pagina, ...
        return _page("otp.html")  # >> ... mostra il modulo del codice.
    if not csrf_is_valid():  # >> Se il token CSRF non è valido, ...
        return _page("otp.html", EXPIRED, 400)  # >> ... messaggio "pagina scaduta", codice 400.
    user = service.check_otp(session["pending_id"], request.form.get("code", ""))  # >> Controlla il codice con service.check_otp per l'utente in attesa; restituisce l'utente oppure None.
    if user is None:  # >> Se il codice è sbagliato, già usato o l'account è bloccato, ...
        return _page("otp.html", OTP_ERROR, 401)  # >> ... mostra il modulo con il messaggio di errore e il codice 401.
    session.clear()  # >> Svuota la sessione.
    session["token"] = service.create_session(user["id"])  # >> Crea una sessione nuova con service.create_session, che restituisce un token casuale, e lo salva nel cookie: da qui l'utente è collegato.
    return redirect("/")  # >> Manda alla home della dashboard.


@auth.route("/logout", methods=["GET", "POST"])  # >> Registra la pagina /logout, per GET e POST.
def logout():  # >> FUNZIONE: la pagina /logout: chiude la sessione sul server e svuota il cookie; accetta solo POST con un token CSRF valido; la esegue Flask quando si clicca il pulsante di logout; nella dashboard è il pulsante "Log out". HOW TO SAY IT: "logout ends the session on the server and clears the cookie. It only accepts a form with a valid CSRF token, so a simple link from another site cannot log the user out."
    if request.method == "GET":                 # a link cannot log out  # >> Se è una richiesta GET, come dice il commento degli autori un semplice link non può scollegare l'utente, ...
        return redirect("/")  # >> ... quindi manda alla home e non fa niente.
    if not csrf_is_valid():  # >> Se il token CSRF non è valido, ...
        abort(400)  # >> ... interrompe con il codice 400.
    service.end_session(session.get("token"))  # >> Cancella la sessione dal database degli utenti con service.end_session, così il token non vale più nemmeno se qualcuno l'avesse copiato.
    session.clear()  # >> Svuota il cookie della sessione.
    return redirect("/login")  # >> Manda alla pagina di login.


@auth.route("/setup", methods=["GET", "POST"])  # >> Registra la pagina /setup, per GET e POST.
def setup():  # >> FUNZIONE: la pagina /setup, solo al primo avvio dell'app desktop: passo 1 nome e password, passo 2 codice QR e primo codice, come dice la docstring; la esegue Flask; nella dashboard è la pagina di creazione del primo account. HOW TO SAY IT: "setup is used only on the first start of the desktop app. In step one the user chooses a username and a password, in step two they scan a QR code and type the first code, which creates the account."
    """First start of the desktop app: step 1 username + password, step 2 QR code + code."""
    if g.user:  # >> Se l'utente è già collegato, ...
        return redirect("/")  # >> ... lo manda alla home.
    if not setup_allowed():  # >> Se la configurazione non è permessa (non è l'.exe o esiste già un account), ...
        return redirect("/login")  # >> ... manda al login.
    if request.method == "GET":  # >> Se il browser sta solo aprendo la pagina, ...
        return _page("setup.html")  # >> ... mostra il passo 1.
    if not csrf_is_valid():  # >> Se il token CSRF non è valido, ...
        return _page("setup.html", EXPIRED, 400)  # >> ... messaggio "pagina scaduta".
    if "code" in request.form:  # >> Se il modulo contiene il campo "code", è il passo 2, ...
        return _setup_confirm()  # >> ... e lo gestisce _setup_confirm.
    return _setup_account()  # >> Altrimenti è il passo 1, gestito da _setup_account.


def _setup_account():  # >> FUNZIONE: passo 1 della configurazione: controlla nome e password scelti e mostra il codice QR di un nuovo segreto, tenendo l'account in attesa solo in memoria per 10 minuti; la chiama setup; nella dashboard è il passaggio dal modulo al codice QR. HOW TO SAY IT: "_setup_account checks the chosen username and password, creates a new two-factor secret and shows its QR code. The pending account is kept only in memory, for ten minutes."
    """Step 1: check username and password, then show the QR code of a new secret."""
    username = request.form.get("username", "").strip()  # >> Il nome scelto, senza spazi ai lati.
    password = request.form.get("password", "")  # >> La password scelta.
    try:  # >> Apre un blocco protetto.
        service.check_new_account(username, password, request.form.get("repeat", ""))  # >> service.check_new_account controlla che il nome sia valido, la password abbastanza robusta e uguale alla ripetizione; se qualcosa non va solleva un ValueError con il motivo.
    except ValueError as error:  # >> Se c'è un problema, ...
        return _page("setup.html", str(error), 400)  # >> ... mostra di nuovo il passo 1 con il messaggio dell'errore, per esempio che la password è troppo corta.
    token, secret = secrets.token_urlsafe(16), totp.new_secret()  # >> Crea un token casuale per ritrovare l'account in attesa e un nuovo segreto per i codici a sei cifre.
    _pending_setups.clear()                     # one account at a time  # >> Svuota gli account in attesa: come dice il commento degli autori, uno alla volta.
    _pending_setups[token] = {"username": username, "password": password, "secret": secret,  # >> Salva in memoria l'account in attesa: nome, password, segreto ...
                              "expires": time.time() + 10 * 60}  # >> ... e scadenza, l'ora attuale più 10 minuti (time.time() è l'ora in secondi).
    session["setup"] = token  # >> Salva il token nella sessione, così al passo 2 si ritrova l'account; la password invece non va mai nel cookie.
    return _setup_qr(_pending_setups[token])  # >> Mostra il passo 2 con il codice QR.


def _setup_qr(pending: dict, error: str = "", status: int = 200):  # >> FUNZIONE: costruisce la pagina del passo 2 con il codice QR da inquadrare con l'app di autenticazione, ed eventualmente un messaggio di errore; la chiamano _setup_account e _setup_confirm; nella dashboard è la pagina con il QR code. HOW TO SAY IT: "_setup_qr renders step two of the setup, with the QR code of the secret that the user scans with the authenticator app."
    return render_template("setup.html", app_name=APP_NAME, csrf=csrf_token(), error=error,  # >> Il chiamante riceve la pagina setup.html riempita con il nome dell'app, il token CSRF, l'errore, ...
                           step=2, username=pending["username"], secret=pending["secret"],  # >> ... il passo 2, il nome dell'utente e il segreto (scritto anche come testo, per chi non può inquadrare il QR), ...
                           qr=totp.qr_data_uri(pending["username"], pending["secret"])), status  # >> ... e l'immagine del QR code come "data URI", cioè un'immagine scritta direttamente dentro la pagina, creata da totp.qr_data_uri; poi il codice di stato.


def _setup_confirm():  # >> FUNZIONE: passo 2 della configurazione: il primo codice giusto crea l'account e apre la sessione, come dice la docstring; la chiama setup; nella dashboard è l'ultimo passaggio prima di entrare nella home. HOW TO SAY IT: "_setup_confirm checks the first code typed by the user. If it is correct, the account is created, the password is removed from memory and the session is opened."
    """Step 2: the first correct code creates the account and opens the session."""
    pending = _pending_setups.get(session.get("setup", ""))  # >> Ritrova l'account in attesa con il token della sessione; None se non c'è.
    if pending is None or pending["expires"] < time.time():  # >> Se non c'è oppure i 10 minuti sono scaduti, ...
        _pending_setups.clear()  # >> ... svuota gli account in attesa, ...
        return _page("setup.html", EXPIRED, 400)  # >> ... e mostra il passo 1 con il messaggio "pagina scaduta".
    user = service.create_first_user(pending["username"], pending["password"],  # >> Crea il primo utente con service.create_first_user, che prima verifica il codice: restituisce l'utente oppure None; ...
                                     pending["secret"], request.form.get("code", ""))  # >> ... gli argomenti sono password, segreto e il codice inserito nel modulo.
    if user is None:  # >> Se il codice è sbagliato, ...
        return _setup_qr(pending, SETUP_CODE_ERROR, 401)  # >> ... mostra di nuovo il QR con il messaggio di controllare l'ora del telefono.
    _pending_setups.clear()                     # the password leaves the memory  # >> Svuota gli account in attesa: come dice il commento degli autori, la password esce dalla memoria.
    session.clear()  # >> Svuota la sessione.
    session["token"] = service.create_session(user["id"])  # >> Crea la sessione del nuovo utente e salva il token nel cookie.
    return redirect("/")  # >> Manda alla home della dashboard.
