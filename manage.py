"""Administration commands, run from a terminal (never by the end users).

    py manage.py init-db                       create the database tables
    py manage.py seed                          load markets and securities (seed/*.csv)
    py manage.py update [--provider yahoo|mock] [--asset-class fx] [--force]
                                               download new data into the database
    py manage.py status                        number of rows of the main tables
    py manage.py check [--stale-days 7]        data quality report
    py manage.py finalize                      compact and check the DB before packaging
    py manage.py create-user --username NAME [--role admin]   new user + QR code
    py manage.py reset-otp   --username NAME   new OTP secret + QR code
    py manage.py unlock      --username NAME   end the lock after too many errors
    py manage.py create-demo                   demo user (password and secret in .env)

Each command only calls functions that live in src/: no logic here.
"""
import argparse  # >> Importa argparse, il modulo standard che legge gli argomenti scritti nel terminale, per esempio in "py manage.py update --asset-class fx" capisce il comando "update" e l'opzione --asset-class con valore "fx", e genera da solo l'aiuto e i messaggi di errore.
import logging  # >> Importa logging, per configurare i messaggi dei moduli di src, così durante l'aggiornamento si vedono nel terminale.
from typing import Optional  # >> Importa Optional, "valore oppure None".

from src.auth import commands as auth_commands  # >> Importa commands.py del pacchetto auth, con il nome breve auth_commands: i comandi per gli utenti (crea, reset del codice, sblocco, demo).
from src.data import (DataService, Repository, check_data_quality, finalize_db, init_db,  # >> Importa dal pacchetto src/data le funzioni usate dai comandi: il servizio dati, il repository, il controllo di qualità, la preparazione del database e la creazione delle tabelle, ...
                      seed_all)  # >> ... e seed_all, che carica mercati e titoli.
from src.providers import get_provider  # >> Importa get_provider, che crea la fonte dati dal suo nome.
from src.providers.base import DataProvider  # >> Importa DataProvider, usato solo come etichetta di tipo del risultato di build_provider.


USER_COMMANDS = ["create-user", "reset-otp", "unlock"]   # they need --username  # >> Crea USER_COMMANDS, i comandi sugli utenti che, come dice il commento degli autori, hanno bisogno dell'opzione --username.


def build_provider(name: str) -> Optional[DataProvider]:  # >> FUNZIONE: crea la fonte dati con il nome indicato tramite get_provider, oppure restituisce None stampando il motivo se non è disponibile (per esempio un nome sbagliato o yfinance non installata); la chiama main per il comando update; nella dashboard non si vede, è uno strumento da terminale. HOW TO SAY IT: "build_provider creates the requested data source through the registry, and prints a clear message instead of crashing when it is not available."
    """Return the provider called `name` via the providers registry, or None if unavailable."""
    try:  # >> Apre un blocco protetto.
        return get_provider(name)  # >> Il chiamante riceve la fonte dati, per esempio un YahooProvider.
    except Exception as exc:  # noqa: BLE001  (e.g. unknown name, yfinance not installed)  # >> Se c'è un errore, come dice il commento degli autori per esempio un nome sconosciuto o yfinance non installata, ...
        print(f"Provider '{name}' not available: {exc}")  # >> ... stampa il motivo nel terminale, ...
        return None  # >> ... e il chiamante riceve None.


def print_finalize(report: dict) -> None:  # >> FUNZIONE: stampa in modo leggibile il riepilogo di finalize_db: percorso e dimensione, integrità, righe di ogni tabella, intervallo delle date dei prezzi, titoli senza prezzi ed esito finale; la chiama main per il comando finalize; nella dashboard non si vede. HOW TO SAY IT: "print_finalize prints the summary of finalize_db in a readable form, ending with OK when the database is ready to be packaged."
    """Readable output of finalize_db()."""
    print(f"database    {report['path']} ({report['size_mb']} MB)")  # >> Stampa il percorso e la dimensione in MB del database.
    print(f"integrity   {report['integrity']}")  # >> Stampa il risultato del controllo di integrità, "ok" se va tutto bene.
    for table, count in report["counts"].items():  # >> Ciclo sulle tabelle e sul loro numero di righe.
        print(f"{table:12}{count}")  # >> Stampa nome e numero; {table:12} occupa sempre 12 caratteri, così i numeri sono allineati in colonna.
    print(f"prices      {report['price_min_date']} -> {report['price_max_date']}")  # >> Stampa la prima e l'ultima data dei prezzi.
    print(f"no prices   {report['instruments_without_prices']} instruments")  # >> Stampa quanti titoli non hanno prezzi.
    if report["error"]:  # >> Se c'è stato un errore, ...
        print(f"ERROR       {report['error']}")  # >> ... lo stampa.
    print("RESULT      " + ("OK: ready to be packaged" if report["ok"] else "FAILED"))  # >> Stampa l'esito: "OK: ready to be packaged" se ok è vero, altrimenti "FAILED".


def print_quality(report: dict) -> None:  # >> FUNZIONE: stampa in forma breve il rapporto di check_data_quality: data più recente, titoli senza prezzi, titoli fermi e chiusure impossibili; la chiama main per il comando check; nella dashboard non si vede. HOW TO SAY IT: "print_quality prints the data quality report in a short form, one line for each kind of problem."
    """Short output of check_data_quality()."""
    if report["error"]:  # >> Se c'è stato un errore, ...
        print(f"ERROR {report['error']} ({report['path']})")  # >> ... lo stampa con il percorso del database, ...
        return  # >> ... ed esce dalla funzione.
    print(f"latest price date {report['max_date']} (stale = older than {report['stale_days']} days)")  # >> Stampa la data di prezzo più recente e la soglia dei giorni oltre la quale un titolo è considerato fermo.
    print(f"without prices ({len(report['missing_prices'])}): "  # >> Stampa quanti titoli non hanno prezzi, ...
          + ", ".join(f"{r['symbol']} [{r['exchange']}]" for r in report["missing_prices"]))  # >> ... e il loro elenco: ", ".join(...) unisce con una virgola i testi prodotti dal generatore, uno per titolo, con simbolo e mercato.
    print(f"stale ({len(report['stale'])}): "  # >> Stampa quanti titoli sono fermi, ...
          + ", ".join(f"{r['symbol']} [{r['exchange']}] {r['last_date']}" for r in report["stale"]))  # >> ... con simbolo, mercato e ultima data.
    print(f"close <= 0 or missing ({len(report['bad_close'])}): "  # >> Stampa quanti titoli hanno chiusure mancanti o non positive, ...
          + ", ".join(f"{r['symbol']} [{r['exchange']}] {r['rows']} rows" for r in report["bad_close"]))  # >> ... con il numero di righe sbagliate di ognuno.


def run_user_command(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:  # >> FUNZIONE: esegue i comandi sugli utenti, create-user, reset-otp, unlock e create-demo, chiamando le funzioni di src/auth/commands.py; riceve gli argomenti letti da argparse e il parser, per poter mostrare un errore di utilizzo; la chiama main; nella dashboard l'effetto è sugli utenti che possono fare il login. HOW TO SAY IT: "run_user_command runs the user commands, like create-user or unlock, by calling the functions of the auth package, and turns their errors into a clean message in the terminal."
    """create-user, reset-otp, unlock, create-demo: see src/auth/commands.py."""
    if args.command in USER_COMMANDS and not args.username:  # >> Se il comando ha bisogno di un nome utente e non è stato dato, ...
        parser.error("--username is required")  # >> ... parser.error stampa il messaggio "--username is required" con l'aiuto ed esce.
    try:  # >> Apre un blocco protetto.
        if args.command == "create-user":  # >> Se il comando è create-user, ...
            auth_commands.create_user(args.username, args.role)  # >> ... crea l'utente con il nome e il ruolo indicati.
        elif args.command == "reset-otp":  # >> Se è reset-otp, ...
            auth_commands.reset_otp(args.username)  # >> ... crea un nuovo segreto per l'utente.
        elif args.command == "unlock":  # >> Se è unlock, ...
            auth_commands.unlock(args.username)  # >> ... sblocca l'utente.
        else:  # >> Altrimenti, l'unico comando rimasto è create-demo, ...
            auth_commands.create_demo()  # >> ... che crea l'utente demo.
    except ValueError as exc:  # >> Se una funzione solleva un ValueError, per esempio "utente già esistente", ...
        raise SystemExit(f"ERROR: {exc}")  # >> ... esce dal programma con SystemExit e il messaggio "ERROR: ...", senza il lungo elenco tecnico di un errore non gestito.


def main() -> None:  # >> FUNZIONE: è il punto d'ingresso dei comandi di amministrazione: legge il comando e le opzioni dal terminale con argparse ed esegue la funzione giusta di src (creazione delle tabelle, seed, aggiornamento dei dati, stato, controllo, preparazione del database, utenti); come dice la docstring, qui non c'è logica, solo chiamate; la esegue l'if in fondo al file con "py manage.py <comando>"; nella dashboard non si vede, ma è così che si riempie e si controlla il database. HOW TO SAY IT: "manage.py is the command line tool for administrators. main reads the command with argparse and calls the right function of the src package, for example to download new data, check the data quality or create a user."
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")  # >> Configura i messaggi di logging: dal livello INFO in su, nel formato "LIVELLO messaggio", così durante i comandi si vedono gli avvisi dei moduli.
    parser = argparse.ArgumentParser()  # >> Crea il parser degli argomenti.
    parser.add_argument("command", choices=["init-db", "seed", "update", "status", "finalize", "check",  # >> Aggiunge l'argomento obbligatorio "command", che deve essere uno dei comandi elencati in choices; ...
                                            *USER_COMMANDS, "create-demo"])  # >> ... i comandi degli utenti sono inseriti con l'asterisco, più "create-demo"; un comando sbagliato fa stampare ad argparse l'elenco dei comandi validi.
    parser.add_argument("--provider", default="yahoo")  # >> L'opzione --provider, la fonte per il comando update, "yahoo" di default.
    parser.add_argument("--asset-class", default=None)  # >> L'opzione --asset-class, per aggiornare solo una classe, per esempio fx; argparse la rende disponibile come args.asset_class.
    parser.add_argument("--force", action="store_true")  # >> L'opzione --force: action="store_true" vuol dire che basta scriverla per renderla vera, e obbliga a scaricare anche i dati freschi.
    parser.add_argument("--stale-days", type=int, default=7)  # >> L'opzione --stale-days per il comando check, un numero intero, 7 di default.
    parser.add_argument("--username")  # >> L'opzione --username per i comandi sugli utenti.
    parser.add_argument("--role", choices=["user", "admin"], default="user")  # >> L'opzione --role, "user" o "admin", "user" di default.
    args = parser.parse_args()  # >> Legge davvero gli argomenti scritti nel terminale e li mette in args, per esempio args.command = "update".

    if args.command in USER_COMMANDS or args.command == "create-demo":  # >> Se è un comando sugli utenti, ...
        run_user_command(args, parser)  # >> ... lo esegue run_user_command.
    elif args.command == "init-db":  # >> Comando init-db: ...
        print("DB ready:", init_db())  # >> ... crea le tabelle con init_db e stampa il percorso del database pronto.
    elif args.command == "seed":  # >> Comando seed: ...
        print(seed_all())  # >> ... carica mercati e titoli con seed_all e stampa il riepilogo dei conteggi.
    elif args.command == "update":  # >> Comando update: ...
        provider = build_provider(args.provider)  # >> ... crea la fonte dati scelta, ...
        if provider is None:  # >> ... e se non è disponibile, ...
            raise SystemExit("No provider available: update aborted.")  # >> ... esce con il messaggio che l'aggiornamento è annullato.
        service = DataService(Repository(), provider)  # >> Crea il servizio dati con un nuovo Repository e la fonte.
        print(service.update_all(args.asset_class, force=args.force,  # >> Aggiorna tutti i titoli, eventualmente solo una classe, con update_all, e stampa i totali; ...
                                 progress=lambda i, n, s: print(f"[{i}/{n}] {s}")))  # >> ... progress è una lambda che, dopo ogni titolo, stampa l'avanzamento, per esempio "[12/230] ENI.MI".
    elif args.command == "finalize":  # >> Comando finalize: ...
        report = finalize_db()  # >> ... prepara il database per la distribuzione, ...
        print_finalize(report)  # >> ... stampa il riepilogo, ...
        raise SystemExit(0 if report["ok"] else 1)  # >> ... ed esce con codice 0 se tutto va bene, 1 altrimenti: un codice diverso da 0 segnala l'errore anche a uno script automatico.
    elif args.command == "check":  # >> Comando check: ...
        report = check_data_quality(stale_days=args.stale_days)  # >> ... esegue il controllo di qualità con la soglia di giorni scelta, ...
        print_quality(report)  # >> ... lo stampa, ...
        raise SystemExit(1 if report["error"] else 0)  # >> ... ed esce con codice 1 solo se il controllo non è riuscito a leggere il database.
    else:  # >> Altrimenti, l'ultimo comando rimasto è status: ...
        repo = Repository()  # >> ... apre il database, ...
        for table in ("exchange", "instrument", "price", "dividend", "fundamental", "users"):  # >> ... e per ognuna delle tabelle principali ...
            print(f"{table:12} {repo.count_rows(table)}")  # >> ... stampa nome e numero di righe, allineati in colonna.


if __name__ == "__main__":  # >> Questo if è vero solo quando il file viene lanciato direttamente con "py manage.py ...", non quando viene importato.
    main()  # >> Esegue il comando.