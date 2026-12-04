"""Provider registry: chooses WHICH provider to use (from config) and returns it.

The rest of the application asks this file for "the provider" and never imports
yahoo.py or mock.py directly. This is what makes the providers interchangeable.
"""
import importlib  # >> Importa importlib, il modulo standard che importa un file Python partendo dal suo nome scritto come testo: importlib.import_module("src.providers.yahoo") equivale a "import src.providers.yahoo"; serve perché il nome della fonte da usare si conosce solo mentre il programma gira, leggendolo dalle impostazioni.

from src.config import PROVIDER  # >> Importa PROVIDER da config.py, il nome della fonte dati attiva letto dal file .env o dal terminale, "yahoo" se non è impostato; è il valore usato quando chi chiama get_provider non indica una fonte.


def get_provider(name=None):  # >> FUNZIONE: crea e restituisce l'oggetto della fonte dati richiesta, per esempio un YahooProvider; name è facoltativo (= None) e se manca si usa PROVIDER delle impostazioni; carica il file src/providers/<name>.py partendo dal nome, quindi, come dice la docstring, per aggiungere una nuova fonte basta creare un nuovo file senza toccare questo; la chiamano main.py (service = DataService(repository, get_provider(), ...)) e manage.py; nella dashboard non si vede direttamente, ma decide da dove arrivano tutti i dati. HOW TO SAY IT: "get_provider is the registry of the data sources. It reads the provider name from the settings, imports the file with that name and returns an instance of its Provider class. This is what makes Yahoo and the mock source interchangeable without changing any other code."
    """Return an instance of the provider called `name` (default: config.PROVIDER).

    The file src/providers/<name>.py is imported from its name as text: this is why
    a new provider needs no change here, it is found by its file name.
    Every provider file exposes its class under the common name `Provider`.
    """
    name = name or PROVIDER  # >> Sceglie il nome della fonte: quello passato dal chiamante, oppure, grazie a "or", quello delle impostazioni, per esempio "yahoo"; manage.py lo usa per forzare una fonte diversa da riga di comando.
    module_name = f"{__name__}.{name}"  # >> Costruisce il nome completo del file da importare con una f-string (una stringa con f davanti, in cui le espressioni tra graffe vengono sostituite dal loro valore): __name__ vale "src.providers", quindi il risultato è per esempio "src.providers.yahoo".
    try:  # >> Apre un blocco protetto, perché l'import può fallire se la fonte richiesta non esiste.
        module = importlib.import_module(module_name)  # >> Importa il file della fonte, per esempio src/providers/yahoo.py, e lo salva in module; importarlo esegue il suo codice e quindi definisce la sua classe.
    except ModuleNotFoundError as error:  # >> Cattura solo ModuleNotFoundError, l'errore di Python quando un modulo non si trova; "as error" lo salva per guardarne i dettagli, in particolare error.name, il nome del modulo che mancava davvero.
        if error.name != module_name:   # the file exists, but a library it needs is missing  # >> Se il modulo mancante NON è il file della fonte, vuol dire che il file esiste ma manca una libreria che lui importa, per esempio yfinance non installata, come spiegano i commenti degli autori; questo controllo distingue i due casi, che altrimenti darebbero lo stesso errore.
            raise                       # (e.g. yfinance not installed): show the real cause  # >> "raise" da solo rilancia lo stesso errore originale, così chi avvia l'app vede la causa vera ("No module named yfinance") invece di un messaggio fuorviante che direbbe che la fonte non esiste.
        raise ValueError(f"Unknown data provider '{name}': there is no file "  # >> Se invece manca proprio il file della fonte, solleva un ValueError (l'errore per un valore non valido) con un messaggio chiaro, per esempio "Unknown data provider 'yahoo2': there is no file src/providers/yahoo2.py"; il testo continua sulla riga seguente.
                         f"src/providers/{name}.py") from error  # >> Seconda parte del messaggio con il percorso del file mancante; "from error" collega il nuovo errore a quello originale, così nel terminale si vedono entrambi e si capisce la catena delle cause.
    return module.Provider()  # >> main.py riceve un nuovo oggetto della fonte: ogni file di fonte espone la sua classe con il nome comune Provider (in yahoo.py c'è Provider = YahooProvider), quindi module.Provider() funziona per tutte le fonti senza conoscerne il nome vero; le parentesi creano l'oggetto.
