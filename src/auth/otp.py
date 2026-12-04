"""One-time codes (TOTP), as in Google / Microsoft Authenticator."""
import hmac  # >> Importa hmac, per confrontare il codice inserito con quello atteso in tempo costante, così i tempi di risposta non rivelano niente.
from pathlib import Path  # >> Importa Path, per il percorso del file PNG del codice QR.
from typing import Optional  # >> Importa Optional, l'etichetta "valore oppure None".

import pyotp  # >> Importa pyotp, la libreria che implementa i codici TOTP ("time-based one-time password"): da un segreto condiviso e dall'ora attuale calcola un codice a 6 cifre che cambia ogni 30 secondi, lo stesso che calcola l'app sul telefono.
import segno  # >> Importa segno, la libreria che crea i codici QR.

from src.config import APP_NAME  # >> Importa APP_NAME, "FARSIGHT", che compare nell'app di autenticazione come nome del servizio.

STEP_SECONDS = 30   # a code changes every 30 seconds  # >> Crea STEP_SECONDS = 30: come dice il commento degli autori un codice cambia ogni 30 secondi.
DIGITS = 6  # >> Crea DIGITS = 6, la lunghezza del codice.


def new_secret() -> str:  # >> FUNZIONE: crea un nuovo segreto casuale da condividere con l'app di autenticazione; la chiamano create_user e reset_otp in service.py, _setup_account in web.py e create_demo in commands.py; nella dashboard il segreto finisce nel codice QR. HOW TO SAY IT: "new_secret creates a random secret in base32, shared once with the authenticator app through the QR code."
    """Random secret shared with the authenticator app."""
    return pyotp.random_base32()  # >> Il chiamante riceve un segreto casuale scritto in base32 (lettere A-Z e cifre 2-7), il formato che le app di autenticazione accettano.


def validate_secret(secret: str) -> None:  # >> FUNZIONE: controlla che un segreto sia valido, cioè base32 e lungo almeno 16 caratteri, e solleva un ValueError se no; la chiama create_user in service.py; nella dashboard non si vede. HOW TO SAY IT: "validate_secret checks that a two-factor secret is at least sixteen characters of valid base32."
    """Raise ValueError if the secret is not valid (base32, at least 16 characters)."""
    if len(secret) < 16:  # >> Se il segreto ha meno di 16 caratteri, ...
        raise ValueError("The OTP secret is too short.")  # >> ... solleva l'errore "The OTP secret is too short."
    try:  # >> Apre un blocco protetto.
        pyotp.TOTP(secret).now()  # >> Prova a calcolare il codice attuale con quel segreto: se il segreto non è base32 valido, pyotp solleva un ValueError.
    except ValueError:  # >> Se succede, ...
        raise ValueError("The OTP secret is not valid base32.") from None  # >> ... solleva un errore con un messaggio chiaro; "from None" nasconde l'errore tecnico originale, che non aggiungerebbe informazioni.


def otp_uri(username: str, secret: str) -> str:  # >> FUNZIONE: costruisce l'indirizzo contenuto nel codice QR, del tipo otpauth://totp/FARSIGHT:nome?secret=...&issuer=FARSIGHT, che l'app di autenticazione legge per aggiungere l'account; la usano save_qr e qr_data_uri; nella dashboard è il contenuto del QR. HOW TO SAY IT: "otp_uri builds the otpauth address inside the QR code, with the username, the secret and the name of the app."
    """Address contained in the QR code."""
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=APP_NAME)  # >> Il chiamante riceve l'indirizzo costruito da provisioning_uri con il nome dell'utente e il nome dell'app.


def save_qr(username: str, secret: str, path: Path) -> None:  # >> FUNZIONE: salva il codice QR come immagine PNG; come avverte la docstring contiene il segreto, quindi va tenuto privato; la chiama _save_qr in commands.py, per i comandi di manage.py; nella dashboard non si vede, è un file da inquadrare con il telefono. HOW TO SAY IT: "save_qr writes the QR code to a PNG file for the command line tools; the file contains the secret and must be deleted after scanning."
    """Save the QR code as a PNG image (it contains the secret: keep it private)."""
    segno.make(otp_uri(username, secret)).save(str(path), scale=8)  # >> segno.make crea il QR dall'indirizzo e .save lo scrive nel file, con ogni quadratino grande 8 pixel (scale=8).


def qr_data_uri(username: str, secret: str) -> str:  # >> FUNZIONE: restituisce il codice QR come immagine SVG "inline", cioè scritta direttamente dentro la pagina come data URI, così, come dice la docstring, niente viene scritto su disco; la chiama _setup_qr in web.py; nella dashboard è il QR della pagina di configurazione dell'app desktop. HOW TO SAY IT: "qr_data_uri returns the QR code as an image embedded in the web page, so the secret is never written to disk."
    """QR code as an inline SVG image for a web page: nothing is written to disk."""
    return segno.make(otp_uri(username, secret)).svg_data_uri(scale=6, border=2)  # >> Il chiamante riceve il QR come data URI SVG, con quadratini di 6 pixel e un bordo bianco di 2 quadratini, che le fotocamere leggono meglio.


def matching_step(secret: str, code: str, now: int) -> Optional[int]:  # >> FUNZIONE: controlla un codice a 6 cifre e restituisce il "passo" di tempo a cui corrisponde (l'ora divisa per 30 secondi), oppure None se il codice è sbagliato; come dice la docstring accetta anche il codice precedente e quello successivo, per piccole differenze tra l'orologio del telefono e quello del computer; la chiamano check_otp e create_first_user in service.py; nella dashboard decide se il codice inserito è giusto. HOW TO SAY IT: "matching_step checks a six-digit code against the secret for the current thirty-second step and the steps just before and after, to tolerate small clock differences. It returns the step, so the caller can refuse a code that was already used."
    """Time step of a correct code, None if the code is wrong.

    The previous and the next code are accepted too, for small clock differences.
    """
    if len(code) != DIGITS or not code.isascii() or not code.isdigit():  # >> Se il codice non ha esattamente 6 caratteri, oppure contiene caratteri non ASCII, oppure non è fatto solo di cifre (isascii serve perché isdigit accetterebbe anche cifre di altri alfabeti), ...
        return None  # >> ... il chiamante riceve None subito.
    totp = pyotp.TOTP(secret)  # >> Crea l'oggetto TOTP con il segreto dell'utente.
    current = now // STEP_SECONDS  # >> Il passo attuale: l'ora in secondi divisa per 30 con la divisione intera "//", per esempio 1764500000 // 30 = 58816666.
    for step in (current - 1, current, current + 1):  # >> Ciclo sui tre passi: quello prima, quello attuale e quello dopo.
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), code):  # >> totp.at(secondi) calcola il codice valido in quel momento; se è uguale al codice inserito, confrontato in tempo costante, ...
            return step  # >> ... il chiamante riceve il passo, che userà per segnarlo come già usato.
    return None  # >> Nessuno dei tre codici coincide: il chiamante riceve None.
