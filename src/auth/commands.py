"""User commands of manage.py. Passwords and OTP secrets are never printed."""
import getpass  # >> Importa getpass, che chiede una password nel terminale senza mostrarla mentre si scrive.
import os  # >> Importa os, per leggere le variabili d'ambiente del file .env.
import re  # >> Importa re, le espressioni regolari, per pulire il nome del file del QR.
import secrets  # >> Importa secrets, per creare la password casuale dell'utente demo.
from pathlib import Path  # >> Importa Path, l'etichetta di tipo del percorso restituito da _save_qr.

from dotenv import set_key  # >> Importa set_key da python-dotenv, che scrive o aggiorna una riga NOME=valore nel file .env.

from src.auth import otp, service, store  # >> Importa dal pacchetto auth otp (segreti e QR), service (creazione utenti, reset, sblocco) e store (database degli utenti).
from src.config import BASE_DIR  # >> Importa BASE_DIR, la cartella del progetto, per trovare il file .env.

ENV_FILE = BASE_DIR / ".env"  # >> Crea ENV_FILE, il percorso del file FARSIGHT_studio/.env.
DEMO_USERNAME = "demo"  # >> Crea DEMO_USERNAME = "demo", il nome dell'utente dimostrativo.


def _save_qr(username: str, secret: str) -> Path:  # >> FUNZIONE: salva il codice QR di un utente come PNG nella cartella del database degli utenti e restituisce il percorso del file; la usano create_user, reset_otp e create_demo di questo file; nella dashboard non si vede, è il file da inquadrare. HOW TO SAY IT: "_save_qr saves the QR code of a user as a PNG next to the users database and returns its path."
    safe_name = re.sub(r"[^A-Za-z0-9_-]", "_", username)  # >> Toglie dal nome i caratteri non sicuri per un nome di file, sostituendoli con "_".
    path = store.users_db_path().parent / f"qr_{safe_name}.png"  # >> Il percorso del file, per esempio .../data/qr_mario.png.
    otp.save_qr(username, secret, path)  # >> Salva il QR con otp.save_qr.
    return path  # >> Il chiamante riceve il percorso, che stampa nel terminale.


def create_user(username: str, role: str) -> None:  # >> FUNZIONE: comando "create-user" di manage.py: chiede due volte la password, nascosta, e crea l'utente con il ruolo indicato, poi salva il QR da inquadrare; come dice la docstring del file, password e segreti non vengono mai stampati; la chiama manage.py; nella dashboard l'utente creato potrà fare il login. HOW TO SAY IT: "create_user asks the password twice without showing it, creates the user and saves the QR code to scan with the authenticator app."
    """Ask the password twice (hidden) and create the user."""
    password = getpass.getpass("Password (at least 12 characters): ")  # >> Chiede la password senza mostrarla.
    if getpass.getpass("Repeat the password: ") != password:  # >> Chiede di ripeterla; se è diversa, ...
        raise ValueError("The two passwords are different.")  # >> ... solleva un errore, che manage.py stampa.
    secret = service.create_user(username, password, role)  # >> Crea l'utente con service.create_user, che restituisce il segreto OTP.
    print(f"User created: {username} ({role})")  # >> Stampa il nome e il ruolo dell'utente creato.
    print(f"Scan this QR code, then delete it: {_save_qr(username, secret)}")  # >> Salva il QR e stampa il percorso, ricordando di cancellare il file dopo averlo inquadrato, perché contiene il segreto.


def reset_otp(username: str) -> None:  # >> FUNZIONE: comando "reset-otp" di manage.py: dà all'utente un nuovo segreto, invalidando i vecchi codici, e salva il nuovo QR; la chiama manage.py; nella dashboard l'utente dovrà inquadrare il nuovo QR. HOW TO SAY IT: "reset_otp gives the user a new two-factor secret, for example after losing the phone, and saves the new QR code."
    secret = service.reset_otp(username)  # >> Crea il nuovo segreto con service.reset_otp, che chiude anche le sessioni aperte.
    print(f"New OTP for {username}: the old codes no longer work.")  # >> Stampa che i vecchi codici non funzionano più.
    print(f"Scan this QR code, then delete it: {_save_qr(username, secret)}")  # >> Salva e indica il nuovo QR.


def unlock(username: str) -> None:  # >> FUNZIONE: comando "unlock" di manage.py: sblocca un utente bloccato dopo troppi tentativi; la chiama manage.py. HOW TO SAY IT: "unlock removes the temporary lock of a user."
    service.unlock(username)  # >> Sblocca l'utente con service.unlock.
    print(f"User unlocked: {username}")  # >> Stampa la conferma.


def _value_from_env(key: str, new_value: str) -> str:  # >> FUNZIONE: restituisce il valore di una variabile del .env e, se manca, scrive nel .env il valore nuovo passato; la usa create_demo; nella dashboard non si vede. HOW TO SAY IT: "_value_from_env reads a value from the environment and, when it is missing, writes the given new value to the .env file, so it stays the same next time."
    """Value of .env; if it is missing, new_value is written there."""
    value = os.environ.get(key)  # >> Legge la variabile d'ambiente.
    if not value:  # >> Se non c'è, ...
        value = new_value  # >> ... usa il valore nuovo, ...
        set_key(str(ENV_FILE), key, value)  # >> ... e lo salva nel file .env con set_key, così la prossima volta si troverà lo stesso valore.
    return value  # >> Il chiamante riceve il valore.


def create_demo() -> None:  # >> FUNZIONE: comando "create-demo" di manage.py: crea l'utente "demo" con password e segreto salvati nel .env, così, come dice la docstring, ogni computer con lo stesso .env ha la stessa password e lo stesso codice; la chiama manage.py; nella dashboard è l'utente usato per le dimostrazioni. HOW TO SAY IT: "create_demo creates a demo user whose password and two-factor secret are stored in the .env file, so every computer with the same .env can log in with the same credentials."
    """Demo user: the same password and OTP on every PC that has the same .env."""
    if store.get_user(DEMO_USERNAME):  # >> Se l'utente demo esiste già, ...
        raise ValueError("The demo user already exists.")  # >> ... solleva un errore.
    password = _value_from_env("DEMO_PASSWORD", secrets.token_urlsafe(16))  # >> La password: quella di DEMO_PASSWORD nel .env, oppure una casuale nuova, che viene salvata lì.
    secret = _value_from_env("DEMO_OTP_SECRET", otp.new_secret())  # >> Il segreto: quello di DEMO_OTP_SECRET nel .env, oppure uno nuovo salvato lì.
    service.create_user(DEMO_USERNAME, password, "user", secret)  # >> Crea l'utente demo con ruolo "user" e quel segreto.
    print(f"User created: {DEMO_USERNAME}")  # >> Stampa il nome dell'utente creato.
    print(f"Password and OTP secret: {ENV_FILE}")  # >> Indica che password e segreto sono nel file .env, invece di stamparli.
    print(f"QR code: {_save_qr(DEMO_USERNAME, secret)}")  # >> Salva il QR e ne stampa il percorso.
