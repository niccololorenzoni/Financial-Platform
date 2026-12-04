"""Data refresh after the login: brings the database up to the last closed day.

The first time a signed-in user opens the home page, maybe_start() launches the update
in a BACKGROUND thread: the pages open at once on the data of the database, which is
updated while the user works. The same code runs in the web and in the desktop app.

    phase 1, prices       all the instruments, ONE bulk download (DataService.refresh_prices):
                          incremental, with the check that re-downloads a whole series when
                          the source re-adjusted it (dividend or split);
    phase 2, income       dividends and fundamentals of stocks and bond ETFs, 4 at a time
                          (the slow requests of the source; it has no bulk version).

Update and cache (section 3 of the assignment):
    - only CLOSED days are saved (last_closed_day): never a candle still in progress;
    - cache: an instrument updated less than DATA_MAX_AGE_HOURS ago is skipped, and a new
      refresh starts at most every REFRESH_EVERY_MINUTES: opening the home again is free;
    - one refresh at a time (users who sign in together share it);
    - offline or blocked by the source: the phase stops, the app keeps the stored data;
    - never with the mock provider (simulated prices must not enter the real data).
"""
from __future__ import annotations  # >> Fa leggere a Python le annotazioni di tipo (come "-> Optional[threading.Thread]") come semplice testo, così le forme moderne funzionano anche su versioni vecchie; non cambia il comportamento e deve stare prima degli altri import.

import logging  # >> Importa logging, per scrivere nel terminale l'esito dell'aggiornamento o il suo errore, senza fermare l'app.
import threading  # >> Importa threading, il modulo dei "thread": un thread è un filo di esecuzione che lavora in parallelo al programma principale; qui serve a scaricare i dati in background mentre l'utente usa già la dashboard, e a creare il "lock" che protegge lo stato condiviso.
import time  # >> Importa time, di cui si usa time.monotonic(), un orologio che misura i secondi trascorsi e non torna mai indietro (nemmeno se si cambia l'ora del computer): serve per sapere quanto tempo è passato dall'ultimo aggiornamento.
from concurrent.futures import ThreadPoolExecutor  # >> Importa ThreadPoolExecutor, un "gruppo di lavoratori" che esegue più compiti in parallelo su un numero fisso di thread, per esempio 4 richieste di dividendi alla volta; serve perché la fonte non offre un download in blocco dei dividendi e farli uno alla volta sarebbe lento.
from datetime import datetime  # >> Importa datetime, per scrivere l'ora in cui l'aggiornamento è finito, per esempio "18:42", mostrata nella home.
from typing import Optional  # >> Importa Optional, un'etichetta di tipo che vuol dire "questo valore oppure None".

import pandas as pd  # >> Importa pandas con il nome breve pd; qui serve per le date con fuso orario, pd.Timestamp, usate da last_closed_day per sapere che ore sono in Italia.

log = logging.getLogger(__name__)  # >> Crea il logger di questo file; __name__ vale "src.data.refresh", così i messaggi nel terminale mostrano da dove arrivano.

PARALLEL_REQUESTS = 4         # dividends/fundamentals at the same time (more: risk of a block)  # >> Crea PARALLEL_REQUESTS = 4: quanti titoli alla volta chiedono dividendi e fondamentali nella fase 2; come dice il commento degli autori, di più si rischia che Yahoo blocchi le richieste perché sembrano troppe, di meno l'aggiornamento è più lento.
MAX_ERRORS_IN_A_ROW = 10      # then the source is probably blocking us: stop the phase  # >> Crea MAX_ERRORS_IN_A_ROW = 10: se 10 titoli di fila danno errore, probabilmente la fonte ci sta bloccando (come dicono gli autori), quindi la fase 2 smette di fare richieste invece di insistere e peggiorare il blocco.
REFRESH_EVERY_MINUTES = 30    # at most one refresh in this period  # >> Crea REFRESH_EVERY_MINUTES = 30: un nuovo aggiornamento può partire al massimo una volta ogni 30 minuti, così riaprire la home tante volte non fa ripartire ogni volta il download.

# State shared with the pages. A lock protects it: the refresh runs in another thread.
_lock = threading.Lock()  # >> Crea il "lock" (lucchetto), un oggetto che permette a un solo thread alla volta di entrare in un blocco di codice: come spiegano gli autori, lo stato è letto dalle pagine e scritto dal thread dell'aggiornamento, e senza lock due thread potrebbero modificarlo insieme e lasciarlo incoerente.
_status = {"state": "idle", "phase": "", "done": 0, "total": 0, "updated": 0, "rebuilt": 0,  # >> Crea _status, il dizionario dello stato dell'aggiornamento condiviso con la home: state (idle = fermo, running = in corso, done = finito, offline, off = spento), la fase (prezzi o dividendi), quanti titoli fatti su quanti in totale, e i contatori di aggiornati e ricostruiti; il trattino basso iniziale dice che si usa solo in questo file, da fuori si legge con status().
           "errors": 0, "finished_at": None, "message": ""}  # >> Gli ultimi campi dello stato: il numero di errori, l'ora di fine (None finché non finisce) e un messaggio da mostrare all'utente, per esempio quando si è offline.
_last_start = 0.0             # time.monotonic() of the last start  # >> Crea _last_start = 0.0, il momento (secondo time.monotonic(), come dice il commento degli autori) in cui è partito l'ultimo aggiornamento; 0.0 vuol dire "mai partito"; serve a maybe_start per rispettare i 30 minuti tra un aggiornamento e l'altro.


def status() -> dict:  # >> FUNZIONE: restituisce una copia dello stato attuale dell'aggiornamento, con il campo state che vale idle, running, done, offline oppure off; la chiamano show_refresh in home.py ogni 3 secondi e _refresh in questo file per il messaggio finale; nella dashboard diventa la riga di avanzamento sotto "Last close" nella home, per esempio "Updating prices... 37 / 230" (il testo è costruito da refresh_text in home.py). HOW TO SAY IT: "status returns a copy of the refresh state, protected by a lock because the refresh runs in another thread. The home page reads it every three seconds to show the progress line."
    """Copy of the current state: idle | running | done | offline | off."""
    with _lock:  # >> "with _lock:" prende il lucchetto e lo rilascia da solo alla fine del blocco, anche se ci fosse un errore; "with" è il modo Python di usare una risorsa che va sempre chiusa o rilasciata; qui garantisce che lo stato non venga letto mentre il thread lo sta scrivendo a metà.
        return dict(_status)  # >> home.py riceve dict(_status), una COPIA del dizionario e non l'originale: così la pagina può leggerla con calma dopo che il lucchetto è stato rilasciato, senza rischiare che cambi mentre la sta usando.


def _set(**values) -> None:  # >> FUNZIONE: aggiorna uno o più campi dello stato in modo sicuro; **values raccoglie tutti gli argomenti passati per nome in un dizionario, per esempio _set(phase="prices", done=0) dà values = {"phase": "prices", "done": 0}; la chiamano _prices, _income, _refresh e maybe_start in questo file; nella dashboard i valori scritti qui compaiono nella riga di avanzamento della home. HOW TO SAY IT: "_set updates some fields of the shared state while holding the lock, so the page never reads a half-written state."
    with _lock:  # >> Prende il lucchetto per tutta la durata della modifica.
        _status.update(values)  # >> .update(values) copia nel dizionario dello stato tutte le coppie ricevute, sovrascrivendo i campi con lo stesso nome e lasciando gli altri come erano.


def last_closed_day(now: Optional[pd.Timestamp] = None) -> str:  # >> FUNZIONE: restituisce l'ultimo giorno già chiuso su TUTTI i mercati della piattaforma, come testo "AAAA-MM-GG": come spiega la docstring, New York chiude alle 22:00 ora italiana e Tokyo apre all'01:00, quindi dopo le 22:30 il giorno di oggi è chiuso ovunque, prima no; now è facoltativo e serve ai test per simulare un orario; la chiama _prices in questo file, e il giorno viene passato a refresh_prices; nella dashboard decide fino a che giorno arrivano i prezzi, cioè la data "Last close" della home. HOW TO SAY IT: "last_closed_day returns the last day that is closed on every market. After half past ten in the evening, Italian time, today is closed everywhere; before that, it is yesterday. We never store a day that is still trading."
    """Last day closed on EVERY market of the platform (YYYY-MM-DD).

    New York, the last market to close, closes at 22:00 Italian time; Tokyo, the first
    to open, opens at 01:00. So after 22:30 today is closed everywhere, before it is not.
    """
    now = now if now is not None else pd.Timestamp.now(tz="Europe/Rome")  # >> Se il chiamante ha passato un orario lo usa, altrimenti prende l'ora attuale nel fuso di Roma con pd.Timestamp.now(tz="Europe/Rome"); il fuso è importante perché l'app potrebbe girare su un server in un altro paese, e gli orari delle borse sono ragionati in ora italiana.
    day = now.normalize()  # >> .normalize() porta l'orario alla mezzanotte dello stesso giorno, per esempio 30/11 alle 18:40 diventa 30/11 alle 00:00: ci interessa solo il giorno.
    if now.hour * 60 + now.minute < 22 * 60 + 30:  # >> Trasforma l'ora in minuti dalla mezzanotte (ore × 60 + minuti) e la confronta con 22:30, cioè 1350 minuti; per esempio alle 18:40 si ha 1120, minore di 1350, quindi oggi non è ancora chiuso ovunque.
        day -= pd.Timedelta(days=1)  # >> Se non sono ancora le 22:30 toglie un giorno con pd.Timedelta(days=1), una durata di un giorno, e "-=" sottrae e riassegna: l'ultimo giorno chiuso ovunque è ieri. La funzione non guarda weekend e festivi: se il giorno restituito è una domenica, semplicemente la fonte non avrà prezzi per quel giorno e non viene salvato nulla.
    return day.date().isoformat()  # >> _prices riceve la data come testo, per esempio "2026-11-29": .date() toglie l'orario e .isoformat() la scrive nel formato AAAA-MM-GG.


def _prices(service) -> bool:  # >> FUNZIONE: è la fase 1 dell'aggiornamento: scarica i prezzi di tutti i titoli, compresi gli indici, con un solo download in blocco tramite refresh_prices di service.py; restituisce False quando la fonte non si può raggiungere, cioè si è offline; la chiama _refresh in questo file; nella dashboard l'avanzamento compare nella home come "prices" con i titoli fatti su quelli totali. HOW TO SAY IT: "_prices is phase one: it updates the prices of all the instruments with one bulk download and reports the progress. If every attempt fails, it returns False, which means we are offline."
    """Phase 1. Returns False when the source cannot be reached (offline)."""
    instruments = service.repo.get_instruments(include_indices=True)  # >> Legge dal database tutti i titoli attivi, compresi gli indici di riferimento (include_indices=True), perché i loro prezzi servono alle schede della home e ai confronti.
    _set(phase="prices", done=0, total=len(instruments))  # >> Aggiorna lo stato: fase "prices", 0 fatti su un totale pari al numero dei titoli; len() dà la lunghezza di una lista.
    counts = service.refresh_prices(instruments, last_closed_day(),  # >> Chiama refresh_prices del servizio con i titoli e l'ultimo giorno chiuso, e salva in counts i contatori restituiti; l'argomento on_progress è sulla riga seguente.
                                    on_progress=lambda done, total: _set(done=done, total=total))  # >> on_progress è una lambda, una funzione anonima di una riga: per esempio lambda x: x + 1 aggiunge 1; questa riceve done e total da refresh_prices dopo ogni titolo e li scrive nello stato con _set, così la home vede l'avanzamento mentre il download procede.
    _set(updated=counts["updated"], rebuilt=counts["rebuilt"], errors=counts["errors"])  # >> Copia nello stato i tre contatori finali della fase dei prezzi: titoli aggiornati, ricostruiti ed errori.
    tried = counts["updated"] + counts["errors"]  # >> Calcola quanti titoli sono stati davvero tentati: quelli aggiornati più quelli in errore (i titoli già freschi non contano, perché sono stati saltati).
    return not (tried and counts["errors"] == tried)       # everything failed: offline  # >> _refresh riceve False solo se c'è stato almeno un tentativo e TUTTI sono falliti, cioè, come dice il commento degli autori, si è offline; se tried vale 0 (tutto già fresco) "tried and ..." vale 0, "not" lo trasforma in True e l'aggiornamento continua.


def _income(service) -> None:  # >> FUNZIONE: è la fase 2: scarica dividendi e fondamentali delle azioni e degli ETF obbligazionari, PARALLEL_REQUESTS (4) titoli alla volta, perché la fonte non offre un download in blocco per questi dati; si ferma da sola dopo 10 errori di fila; la chiama _refresh in questo file; nella dashboard l'avanzamento compare nella home come "Updating dividends and fundamentals... 12 / 95", e i dati finiscono nelle tabelle dei dividendi e dei fondamentali. HOW TO SAY IT: "_income is phase two: it downloads dividends and fundamentals for stocks and bond ETFs, four at a time with a thread pool. If ten securities in a row fail, it assumes the source is blocking us and skips the rest."
    """Phase 2: dividends and fundamentals, PARALLEL_REQUESTS at a time."""
    instruments = [i for i in service.repo.get_instruments() if service._has_income(i)]  # >> Crea con una list comprehension la lista dei soli titoli per cui _has_income di service.py è vero, cioè azioni ed ETF obbligazionari: per valute, tassi, future e indici sarebbe inutile chiedere dividendi.
    _set(phase="income", done=0, total=len(instruments))  # >> Aggiorna lo stato: fase "income", 0 fatti sul totale di questi titoli.
    errors_in_a_row = [0]                                  # a list: changed inside the threads  # >> Il contatore degli errori di fila, messo dentro una lista di un elemento, [0]: come dice il commento degli autori, i thread devono poterlo modificare, e una funzione interna può cambiare il contenuto di una lista esterna (errors_in_a_row[0] = ...) ma non riassegnare una variabile semplice esterna.

    def one(instrument):  # >> FUNZIONE: definita dentro _income, aggiorna dividendi e fondamentali di UN titolo e registra l'esito nello stato; non restituisce niente; la chiama pool.map più sotto, una volta per ogni titolo, in parallelo su 4 thread; nella dashboard fa avanzare il contatore della fase "income". HOW TO SAY IT: "one updates the dividends and fundamentals of a single security, then updates the shared counters under the lock. The thread pool runs it for every security, four at a time."
        if errors_in_a_row[0] >= MAX_ERRORS_IN_A_ROW:      # blocked by the source: skip the rest  # >> Se ci sono già stati MAX_ERRORS_IN_A_ROW (10) errori di fila, come dice il commento degli autori la fonte ci sta probabilmente bloccando, ...
            return  # >> ... quindi esce subito senza fare richieste per questo titolo: così si saltano velocemente tutti i titoli rimasti.
        _, dividend_error = service.update_dividends(instrument)  # >> Aggiorna i dividendi con update_dividends di service.py e tiene solo il secondo valore della coppia restituita, l'errore; il trattino basso "_" è il nome convenzionale per un valore che non interessa, qui il numero di righe.
        _, fundamental_error = service.update_fundamentals(instrument)  # >> Aggiorna i fondamentali allo stesso modo, tenendo solo l'indicatore di errore.
        with _lock:  # >> Prende il lucchetto, perché più thread arrivano qui insieme e modificano gli stessi contatori.
            failed = dividend_error or fundamental_error  # >> failed è vero se almeno una delle due richieste è fallita ("or").
            errors_in_a_row[0] = errors_in_a_row[0] + 1 if failed else 0  # >> Se c'è stato un errore aumenta di uno il contatore degli errori di fila, altrimenti lo riporta a 0: conta solo gli errori CONSECUTIVI, perché un errore isolato (un titolo senza dati) non vuol dire che la fonte ci blocca.
            _status["errors"] += int(failed)  # >> Aggiunge l'eventuale errore al totale degli errori mostrato nello stato (int(True) vale 1).
            _status["done"] += 1  # >> Un titolo in più completato: la home mostrerà per esempio "Updating dividends and fundamentals... 12 / 95".

    with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:  # >> Crea il gruppo di 4 thread lavoratori (max_workers=PARALLEL_REQUESTS); il "with" chiude il gruppo alla fine aspettando che tutti abbiano finito, così _income non termina prima che tutti i titoli siano stati trattati.
        list(pool.map(one, instruments))  # >> pool.map(one, instruments) esegue la funzione one su ogni titolo, distribuendo il lavoro sui 4 thread; list(...) serve a consumare tutti i risultati, il che obbliga ad aspettare la fine di ogni compito e fa emergere eventuali errori.


def _refresh(service) -> None:  # >> FUNZIONE: è il corpo del thread in background, come dice la docstring: esegue la fase 1 dei prezzi e, se non si è offline, la fase 2 dei dividendi, poi segna lo stato come finito; non solleva mai errori; la fa partire maybe_start in questo file, dentro un nuovo thread; nella dashboard il risultato è la riga sotto "Last close", per esempio "Data updated at 18:42." oppure il messaggio offline. HOW TO SAY IT: "_refresh is the body of the background thread. It runs phase one, the prices, and if the source is reachable, phase two, the dividends and fundamentals. Any error is caught, so the refresh can never break the app."
    """Body of the background thread."""
    try:  # >> Apre un blocco protetto su tutto l'aggiornamento: qualunque errore imprevisto viene catturato dall'except più sotto.
        if not _prices(service):  # >> Esegue la fase dei prezzi; se restituisce False (offline), ...
            _set(state="offline", message="No connection: showing the data in the database.")  # >> ... segna lo stato come "offline" con il messaggio "No connection: showing the data in the database.", che la home mostra all'utente: le pagine continuano a funzionare con i dati già salvati.
            return  # >> Esce senza fare la fase 2: se la fonte non risponde per i prezzi, chiedere i dividendi sarebbe solo tempo perso.
        _income(service)  # >> Esegue la fase 2, dividendi e fondamentali.
        _set(state="done", finished_at=datetime.now().strftime("%H:%M"))  # >> Segna lo stato come "done" e salva l'ora di fine: .strftime("%H:%M") scrive l'orario nel formato ore:minuti, per esempio "18:42".
    except Exception:  # noqa: BLE001  (a refresh must never break the app)  # >> Cattura qualsiasi errore imprevisto; come dice il commento degli autori un aggiornamento non deve mai rompere l'app, ed essendo in un thread separato un errore non catturato verrebbe perso in silenzio.
        log.exception("Data refresh failed")  # >> log.exception scrive nel terminale il messaggio "Data refresh failed" insieme al dettaglio completo dell'errore (il traceback), utile per capire cosa è successo.
        _set(state="offline", message="Update not completed: showing the data in the database.")  # >> Segna lo stato come "offline" con il messaggio che l'aggiornamento non è stato completato e che si vedono i dati del database.
    log.info("Data refresh finished: %s", status())  # >> In ogni caso scrive nel terminale, come informazione, lo stato finale completo, per esempio quanti titoli aggiornati ed errori.


def maybe_start(service, enabled: bool = True) -> Optional[threading.Thread]:  # >> FUNZIONE: fa partire l'aggiornamento in background, a meno che non serva, e restituisce subito senza aspettare; non parte se l'aggiornamento è spento (AUTO_REFRESH=false), se la fonte è mock (i prezzi simulati non devono finire nei dati veri), se ne sta già girando uno o se uno è partito meno di 30 minuti fa; restituisce il thread creato oppure None; la chiama show_refresh in home.py la prima volta che la home viene aperta dopo il login; nella dashboard fa comparire l'avanzamento sotto "Last close". HOW TO SAY IT: "maybe_start launches the data refresh in a background thread and returns immediately, so the pages open at once on the stored data. It does nothing if the refresh is disabled, if we use the mock provider, if one is already running, or if one started less than thirty minutes ago."
    """Start the refresh in the background, unless it is not needed. Returns at once.

    Not started when: disabled, mock provider, already running, or started less than
    REFRESH_EVERY_MINUTES ago (the cache of each instrument does the rest).
    """
    global _last_start  # >> "global" dice a Python che dentro questa funzione _last_start è la variabile del modulo definita in alto, e non una nuova variabile locale; senza, l'assegnazione più sotto creerebbe una variabile locale e quella del modulo non cambierebbe mai.
    provider = getattr(service, "provider", None)  # >> Legge la fonte dati dal servizio; getattr con None come riserva evita un errore se l'oggetto non avesse l'attributo provider.
    if not enabled or provider is None or getattr(provider, "name", "") == "mock":  # >> Se l'aggiornamento è disattivato, oppure non c'è una fonte, oppure la fonte si chiama "mock" (i dati simulati non devono finire nel database vero, come dice la docstring del file), ...
        _set(state="off")  # >> ... segna lo stato come "off", così la home non mostra nessuna riga di avanzamento, ...
        return None  # >> ... e home.py riceve None: nessun thread è stato avviato.
    with _lock:  # >> Prende il lucchetto: il controllo "sta già girando?" e l'avvio devono avvenire insieme, altrimenti due utenti che entrano nello stesso istante potrebbero far partire due aggiornamenti.
        recent = _last_start and time.monotonic() - _last_start < REFRESH_EVERY_MINUTES * 60  # >> recent è vero se c'è stato un avvio (_last_start diverso da 0) e sono passati meno di 30 minuti × 60 = 1800 secondi da allora, misurati con l'orologio monotonic.
        if _status["state"] == "running" or recent:  # >> Se un aggiornamento è già in corso oppure ne è partito uno di recente, ...
            return None  # >> ... home.py riceve None e non parte niente: come dice la docstring del file, gli utenti che entrano insieme condividono lo stesso aggiornamento.
        _last_start = time.monotonic()  # >> Segna l'orario di questo avvio, per i controlli delle prossime volte.
        _status.update(state="running", phase="prices", done=0, total=0, updated=0,  # >> Rimette lo stato a "running" con la fase dei prezzi e tutti i contatori a zero, ancora dentro il lucchetto, così da qui in poi ogni altro utente vede che un aggiornamento è in corso.
                       rebuilt=0, errors=0, message="")  # >> Gli ultimi campi azzerati: ricostruiti, errori e il messaggio.
    # daemon=True: closing the application never waits for the download to finish
    thread = threading.Thread(target=_refresh, args=(service,), name="data-refresh", daemon=True)  # >> Crea il thread: target=_refresh è la funzione che eseguirà, args=(service,) i suoi argomenti (la virgola rende (service,) una tupla di un elemento), name="data-refresh" un nome utile nei messaggi; daemon=True, come dice il commento degli autori, fa sì che chiudere l'applicazione non aspetti la fine del download.
    thread.start()  # >> .start() avvia il thread: da questo momento _refresh lavora in parallelo e questa funzione prosegue subito, senza aspettare.
    return thread  # >> home.py riceve il thread appena avviato (i test lo usano per aspettarne la fine con .join()); la pagina intanto si apre subito con i dati del database.
