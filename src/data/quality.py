"""Data quality report on the price table (read-only, no data is changed)."""
from __future__ import annotations  # >> Fa leggere a Python le annotazioni di tipo come semplice testo, così funzionano anche su versioni vecchie.

import sqlite3  # >> Importa sqlite3, per aprire il database direttamente in sola lettura.
from pathlib import Path  # >> Importa Path, per il percorso del file del database.
from typing import Optional  # >> Importa Optional, "valore oppure None".

from .database import get_db_path  # >> Importa get_db_path da database.py, per trovare il database di default.

# active instruments with their market code and last price date (NULL = no prices)
_LAST_DATES_SQL = """
    SELECT i.symbol, e.code AS exchange, MAX(p.date) AS last_date
    FROM instrument i
    JOIN exchange e ON e.id = i.exchange_id
    LEFT JOIN price p ON p.instrument_id = i.id
    WHERE i.is_active = 1
    GROUP BY i.id
    ORDER BY e.code, i.symbol
"""  # >> Fine della query _LAST_DATES_SQL, che inizia alla riga 11 (le righe dentro la stringa non possono avere commenti): come dice il commento degli autori, per ogni titolo attivo restituisce il simbolo, il codice del mercato e l'ultima data con un prezzo; LEFT JOIN tiene anche i titoli senza nessun prezzo, per cui MAX(p.date) è NULL; GROUP BY i.id calcola il massimo per ogni titolo.

# NaN values are stored as NULL by the repository, so "close IS NULL" covers them
_BAD_CLOSE_SQL = """
    SELECT i.symbol, e.code AS exchange, COUNT(*) AS rows
    FROM price p
    JOIN instrument i ON i.id = p.instrument_id
    JOIN exchange e ON e.id = i.exchange_id
    WHERE i.is_active = 1 AND (p.close IS NULL OR p.close <= 0)
    GROUP BY i.id
    ORDER BY e.code, i.symbol
"""  # >> Fine della query _BAD_CLOSE_SQL, che inizia alla riga 22: conta per ogni titolo attivo le righe di prezzo con chiusura mancante o minore o uguale a zero, cioè impossibile; come dice il commento degli autori i NaN sono salvati come NULL dal repository, quindi "close IS NULL" copre anche loro.


def check_data_quality(db_path: Optional[Path] = None, stale_days: int = 7) -> dict:  # >> FUNZIONE: produce un rapporto sui problemi dei dati dei titoli attivi, senza modificare niente: titoli senza prezzi, titoli con l'ultimo prezzo troppo vecchio rispetto alla data più recente del database (più di stale_days giorni, 7 di default) e righe con chiusure impossibili; restituisce un dizionario e non solleva mai errori; la chiama manage.py con il comando check (py manage.py check --stale-days 7); nella dashboard non si vede, è un controllo da riga di comando. HOW TO SAY IT: "check_data_quality is a read-only report on the price data: it lists securities without prices, securities whose last price is stale compared with the rest of the database, and rows with an impossible closing price."
    """List data problems of the active instruments.

    Returns a dict with:
        path, max_date (latest price date in the whole database), stale_days,
        missing_prices: [{symbol, exchange}]             instruments without any price
        stale:          [{symbol, exchange, last_date}]  last price older than
                                                         max_date - stale_days
        bad_close:      [{symbol, exchange, rows}]       rows with close <= 0 or NULL/NaN
        error: message or None (missing/broken database; never raises)
    """
    path = Path(db_path) if db_path else get_db_path()  # >> Il percorso del database: quello passato oppure quello di default.
    result: dict = {"path": str(path), "max_date": None, "stale_days": stale_days,  # >> Il dizionario del risultato, con percorso, data massima, giorni di tolleranza, ...
                    "missing_prices": [], "stale": [], "bad_close": [], "error": None}  # >> ... le tre liste dei problemi, vuote, e l'errore, None.
    if not path.is_file():  # >> Se il file del database non esiste, ...
        result["error"] = "database file not found"  # >> ... scrive l'errore nel risultato, ...
        return result  # >> ... e manage.py riceve il risultato senza che nessun database venga creato.
    try:  # >> Apre un blocco protetto.
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)  # >> Apre il database in sola lettura: l'indirizzo "file:...?mode=ro" con uri=True dice a SQLite di non scrivere niente, così il controllo non può mai modificare o creare il file.
        conn.row_factory = sqlite3.Row  # >> Le righe si potranno leggere per nome di colonna, come row["symbol"].
        try:  # >> Un secondo try, per chiudere sempre la connessione.
            result["max_date"] = conn.execute("SELECT MAX(date) FROM price").fetchone()[0]  # >> La data di prezzo più recente di tutto il database, usata come riferimento.
            threshold = None  # >> La soglia sotto la quale un titolo è "fermo", per ora None.
            if result["max_date"]:  # >> Se c'è una data massima, ...
                threshold = conn.execute("SELECT date(?, ?)", (result["max_date"],  # >> ... calcola la soglia con la funzione date() di SQLite: date("2026-11-27", "-7 days") dà "2026-11-20"; ...
                                         f"-{int(stale_days)} days")).fetchone()[0]  # >> ... il secondo parametro è il testo "-7 days" costruito con una f-string; int() garantisce che sia un numero.
            for row in conn.execute(_LAST_DATES_SQL):  # >> Ciclo sulle righe della query delle ultime date.
                if row["last_date"] is None:  # >> Se il titolo non ha nessun prezzo, ...
                    result["missing_prices"].append(  # >> ... lo aggiunge alla lista dei titoli senza prezzi, ...
                        {"symbol": row["symbol"], "exchange": row["exchange"]})  # >> ... con simbolo e mercato.
                elif threshold and row["last_date"] < threshold:  # >> Altrimenti, se la sua ultima data è prima della soglia (il confronto tra testi AAAA-MM-GG funziona come tra date), ...
                    result["stale"].append(dict(row))  # >> ... lo aggiunge alla lista dei titoli fermi, con l'ultima data.
            result["bad_close"] = [dict(row) for row in conn.execute(_BAD_CLOSE_SQL)]  # >> La lista delle chiusure impossibili, con una list comprehension sulle righe della seconda query.
        finally:  # >> "finally": eseguito sempre, ...
            conn.close()  # >> ... chiude la connessione.
    except sqlite3.Error as exc:  # >> Se SQLite dà un errore, per esempio un file rovinato, ...
        result["error"] = str(exc)  # >> ... lo scrive nel risultato come testo invece di sollevarlo.
    return result  # >> manage.py riceve il rapporto e lo stampa in forma breve.
