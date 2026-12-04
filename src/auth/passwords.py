"""Password hashing with bcrypt: the password itself is never stored."""
import bcrypt  # >> Importa bcrypt, una libreria di hash pensata apposta per le password: è volutamente lenta e aggiunge un "sale" casuale, così due password uguali danno hash diversi e indovinare le password con milioni di tentativi diventa troppo lento; come dice la docstring, la password vera non viene mai salvata.

MIN_LENGTH = 12   # characters  # >> Crea MIN_LENGTH = 12: una password deve avere almeno 12 caratteri, come dice il commento degli autori.
MAX_BYTES = 72    # bcrypt ignores what comes after: longer passwords are refused  # >> Crea MAX_BYTES = 72: come dice il commento degli autori bcrypt ignora tutto quello che viene dopo i 72 byte, quindi password più lunghe vengono rifiutate invece di essere accorciate di nascosto.
ROUNDS = 12       # cost of the hash: higher = slower to guess  # >> Crea ROUNDS = 12, il "costo" dell'hash: ogni +1 raddoppia il tempo di calcolo; come dice il commento degli autori più è alto, più è lento indovinare.


def validate_password(password: str) -> None:  # >> FUNZIONE: controlla che una password nuova si possa accettare e solleva un ValueError con il motivo se no; la chiamano hash_password di questo file e check_new_account in service.py; nella dashboard è il messaggio di errore della pagina di configurazione. HOW TO SAY IT: "validate_password refuses passwords shorter than twelve characters or longer than seventy-two bytes, the limit of bcrypt."
    """Raise ValueError if the password cannot be accepted."""
    if len(password) < MIN_LENGTH:  # >> Se la password ha meno di 12 caratteri, ...
        raise ValueError(f"The password must have at least {MIN_LENGTH} characters.")  # >> ... solleva un errore con il messaggio "The password must have at least 12 characters."
    if len(password.encode()) > MAX_BYTES:  # >> Se la password, trasformata in byte con .encode(), supera i 72 byte (una lettera accentata occupa 2 byte), ...
        raise ValueError(f"The password must not exceed {MAX_BYTES} bytes.")  # >> ... solleva un errore con il limite in byte.


def hash_password(password: str) -> str:  # >> FUNZIONE: restituisce l'hash bcrypt di una password valida, con il sale casuale incluso nel testo; la chiama create_user in service.py; nella dashboard non si vede, ma è ciò che viene salvato al posto della password. HOW TO SAY IT: "hash_password returns the bcrypt hash of a valid password, with a random salt inside, which is what we store instead of the password."
    """Hash of a valid password, with a random salt inside."""
    validate_password(password)  # >> Prima controlla che la password sia valida.
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(ROUNDS)).decode()  # >> Il chiamante riceve l'hash come testo: bcrypt.gensalt(12) crea il sale con il costo 12, bcrypt.hashpw calcola l'hash dei byte della password, e .decode() trasforma il risultato in testo, che inizia con "$2b$12$...".


def check_password(password: str, password_hash: str) -> bool:  # >> FUNZIONE: dice se una password corrisponde a un hash salvato, restituendo True o False; la chiama check_credentials in service.py a ogni login; nella dashboard decide se la password inserita è giusta. HOW TO SAY IT: "check_password tells whether a password matches a stored bcrypt hash. Too long passwords are refused before calling bcrypt."
    """True if the password matches the hash."""
    if len(password.encode()) > MAX_BYTES:  # >> Se la password supera i 72 byte, ...
        return False  # >> ... il chiamante riceve False senza nemmeno calcolare l'hash.
    return bcrypt.checkpw(password.encode(), password_hash.encode())  # >> bcrypt.checkpw ricalcola l'hash della password con lo stesso sale contenuto nell'hash salvato e confronta i due: il chiamante riceve True se coincidono.
