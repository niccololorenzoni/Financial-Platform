"""
Analysis periods: preset buttons (1 year, YTD...), validation of a date range,
horizons of the performance table, and slicing a price series by period.

The ONLY place of the project where periods and dates are worked out.
Pure functions: dates (and price series) in, dates (and slices) out.
"""
from typing import Any, Optional  # >> Importa Any e Optional, etichette di tipo.

import pandas as pd  # >> Importa pandas con il nome pd: le date sono oggetti pd.Timestamp, che si possono confrontare, sottrarre e normalizzare.

from src.config import PERIODS  # >> Importa PERIODS da config.py, il dizionario dei periodi preimpostati: etichetta -> giorni di calendario, per esempio "1 year" -> 365.

YTD = "YTD"  # >> Crea YTD = "YTD", il nome dell'orizzonte "da inizio anno" (year to date), scritto una volta sola e usato da tutti i file.
# order of the period buttons: the presets of config.PERIODS, then year-to-date
PRESETS = list(PERIODS) + [YTD]  # >> Crea PRESETS, l'ordine dei pulsanti di periodo: come dice il commento degli autori i periodi di config.PERIODS e poi YTD, cioè ["6 months", "1 year", "3 years", "5 years", "YTD"]; list(dizionario) dà la lista delle chiavi.

# horizons of the performance table: label -> calendar days back from the last date
# (the short horizons first, then the presets of config.PERIODS), then year-to-date
HORIZONS = {"1 day": 1, "1 week": 7, "1 month": 30, "3 months": 91, **PERIODS}  # >> Crea HORIZONS, gli orizzonti della tabella delle performance: come spiegano i commenti degli autori etichetta -> giorni di calendario all'indietro dall'ultima data, prima quelli brevi (1 giorno, 1 settimana, 1 mese, 3 mesi = 91 giorni) e poi, grazie a **PERIODS che "spacchetta" un dizionario dentro un altro, quelli di config.
PERFORMANCE_HORIZONS = list(HORIZONS) + [YTD]  # >> Crea PERFORMANCE_HORIZONS, la lista di tutti gli orizzonti più YTD in fondo; è il default di returns.period_performance.

DateRange = tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]]  # >> Crea DateRange, un "alias di tipo": un nome breve per tuple[Optional[pd.Timestamp], Optional[pd.Timestamp]], cioè una coppia (inizio, fine) dove ogni data può essere None; serve solo a rendere più leggibili le etichette delle funzioni.


# ------------------------------------------------------------------ date helpers
def _to_date(value: Any) -> Optional[pd.Timestamp]:  # >> FUNZIONE: trasforma un valore (testo, datetime, Timestamp) in una data di pandas a mezzanotte, oppure None se manca o non è valido; la usano tutte le funzioni di questo file; nella dashboard non si vede, ma permette di accettare le date in qualsiasi forma arrivino dal selettore. HOW TO SAY IT: "_to_date converts any date value into a pandas date at midnight, or None when it is missing or invalid, so the rest of the file can trust its dates."
    """Parse a date (string, datetime, Timestamp); None if missing or invalid."""
    if value is None or value == "":  # >> Se il valore è None o vuoto, ...
        return None  # >> ... il chiamante riceve None.
    try:  # >> Apre un blocco protetto.
        date = pd.Timestamp(str(value)[:10])  # >> Prende i primi 10 caratteri del testo, cioè AAAA-MM-GG, e li trasforma in data; così anche "2026-11-30 00:00:00" diventa il 30 novembre.
    except (ValueError, TypeError):  # >> Se il testo non è una data valida, ...
        return None  # >> ... il chiamante riceve None invece di un errore.
    return None if pd.isna(date) else date.normalize()  # >> Il chiamante riceve None se la data è "mancante" (NaT), altrimenti la data portata a mezzanotte con .normalize().


def clamp_range(start: Any, end: Any, first: Any, last: Any) -> DateRange:  # >> FUNZIONE: rende valido un intervallo di date per i dati disponibili tra first e last: le date mancanti diventano first o last, se inizio è dopo fine le scambia, e le date fuori dai dati vengono spostate al limite più vicino; restituisce (None, None) se non ci sono dati; la chiamano sync_period in _price_view.py, equity.py e period_bounds di questo file; nella dashboard corregge le date scelte a mano nel calendario. HOW TO SAY IT: "clamp_range makes a date range valid: missing dates become the first or last available date, swapped dates are put in order, and dates outside the data are moved to the nearest limit."
    """Make a date range valid for data available between `first` and `last`.

    - missing start/end -> first/last
    - start after end   -> the two dates are swapped
    - dates outside [first, last] -> moved to the nearest limit
    Returns (None, None) if first/last are not known (no data).
    """
    first, last = _to_date(first), _to_date(last)  # >> Converte prima e ultima data dei dati.
    if first is None or last is None:  # >> Se una delle due manca, non ci sono dati, ...
        return None, None  # >> ... e il chiamante riceve (None, None).
    start, end = _to_date(start) or first, _to_date(end) or last  # >> Converte inizio e fine; con "or" una data mancante diventa la prima o l'ultima disponibile.
    if start > end:  # >> Se l'inizio è dopo la fine, ...
        start, end = end, start  # >> ... le scambia in una sola riga, con l'assegnazione multipla di Python.
    start = min(max(start, first), last)  # >> Porta l'inizio dentro i limiti: max(start, first) non lo lascia prima dei dati, min(..., last) non lo lascia dopo.
    end = min(max(end, first), last)  # >> Lo stesso per la fine.
    return start, end  # >> Il chiamante riceve l'intervallo corretto.


def horizon_start(last_date: Any, horizon: str) -> pd.Timestamp:  # >> FUNZIONE: restituisce la data in cui inizia un orizzonte, contando all'indietro dall'ultima data DISPONIBILE: per esempio "1 year" sono 365 giorni prima, "YTD" è il primo gennaio dell'anno dell'ultima data, NON di oggi, come sottolinea la docstring; la usano period_bounds, has_full_history e slice_period; nella dashboard decide da dove partono i periodi. HOW TO SAY IT: "horizon_start returns where a horizon starts, counting back from the last available date. Year to date starts on the first of January of that date's year, not of today."
    """Date where a horizon starts, counting back from the last available date.

    horizon: a label of HORIZONS (e.g. "1 year" = 365 calendar days back) or "YTD"
    (1 January of the year of `last_date`, NOT of today).
    """
    last = _to_date(last_date)  # >> Converte l'ultima data.
    if horizon == YTD:  # >> Se l'orizzonte è YTD, ...
        return pd.Timestamp(year=last.year, month=1, day=1)  # >> ... il chiamante riceve il primo gennaio dello stesso anno dell'ultima data.
    if horizon not in HORIZONS:  # >> Se l'orizzonte non è conosciuto, ...
        raise ValueError(f"horizon must be one of {PERFORMANCE_HORIZONS}, not {horizon!r}")  # >> ... solleva un ValueError con l'elenco degli orizzonti validi.
    return last - pd.Timedelta(days=HORIZONS[horizon])  # >> Il chiamante riceve l'ultima data meno i giorni dell'orizzonte, per esempio 2026-11-27 meno 365 giorni dà 2025-11-27.


def period_bounds(preset: str, last_date: Any, first_date: Any = None) -> DateRange:  # >> FUNZIONE: restituisce inizio e fine di un periodo preimpostato che finisce sull'ultima data disponibile, senza mai iniziare prima della prima data (storia corta); (None, None) per un periodo sconosciuto o senza dati; la chiamano sync_period in _price_view.py ed equity.py quando si clicca un pulsante di periodo; nella dashboard sono le date che compaiono nel calendario dopo il clic. HOW TO SAY IT: "period_bounds returns the start and end of a preset period, ending on the last available date and never starting before the first one."
    """(start, end) of a preset period ending on the last available date.

    preset: a label of config.PERIODS or "YTD". The start is never before
    `first_date` (short history). Unknown preset or no data: (None, None).
    """
    last = _to_date(last_date)  # >> Converte l'ultima data.
    if last is None or preset not in PRESETS:  # >> Se non c'è o il periodo non è tra i pulsanti, ...
        return None, None  # >> ... il chiamante riceve (None, None).
    start = horizon_start(last, preset)  # >> Calcola l'inizio del periodo.
    return clamp_range(start, last, first_date if first_date is not None else start, last)  # >> Il chiamante riceve l'intervallo passato per clamp_range, che lo tiene dentro i dati: se la prima data non è nota si usa l'inizio stesso come limite.


# ---------------------------------------------------------- slicing price series
def slice_dates(prices, start: Any = None, end: Any = None):  # >> FUNZIONE: restituisce i prezzi di un periodo pronti per misurarne la performance: come spiega la docstring la fetta parte dall'ultima data PRIMA o UGUALE all'inizio, perché quel prezzo è la base del periodo; per esempio YTD inizia il primo gennaio, che è festivo, e la base è la chiusura del 31 dicembre, come fa il mercato; la usano slice_period di questo file ed equity.py; nella dashboard rende corretti i rendimenti dei periodi. HOW TO SAY IT: "slice_dates cuts a price series for a period, starting from the last price on or before the start date. That price is the base of the period, as the market convention requires."
    """Prices of a period, ready to measure its performance.

    The slice starts from the last date ON OR BEFORE `start`: that price is the base
    of the period. Example: YTD starts on 1 January, a holiday, so the base is the
    close of 31 December, which is the market convention.
    Works with a Series or a DataFrame (index = dates). Missing start/end: no limit.
    """
    data = prices  # >> Parte da tutti i prezzi.
    end, start = _to_date(end), _to_date(start)  # >> Converte fine e inizio.
    if end is not None:  # >> Se c'è una fine, ...
        data = data[data.index <= end]  # >> ... tiene solo le date fino alla fine.
    if start is not None and len(data):  # >> Se c'è un inizio e restano dei prezzi, ...
        first = data.index.searchsorted(start, side="right") - 1   # last date <= start  # >> ... trova la posizione dell'ultima data minore o uguale all'inizio: searchsorted dice in che posizione andrebbe inserito l'inizio in un elenco ordinato, con side="right" dopo eventuali date uguali, e -1 prende quella prima, come dice il commento degli autori.
        data = data.iloc[max(first, 0):]  # >> Tiene i prezzi da quella posizione in poi; max(first, 0) evita una posizione negativa quando tutti i prezzi sono dopo l'inizio.
    return data  # >> Il chiamante riceve la fetta.


def has_full_history(prices, horizon: str) -> bool:  # >> FUNZIONE: dice se la serie inizia prima o all'inizio dell'orizzonte, cioè se c'è abbastanza storia per misurarlo; la usano returns.period_performance e tile_data in home.py; nella dashboard decide se un rendimento viene mostrato o se compare "(shorter history)". HOW TO SAY IT: "has_full_history tells whether a series covers the whole horizon, so we never show a one-year return computed on three months."
    """True if the series starts on or before the start of the horizon."""
    if len(prices) == 0:  # >> Se la serie è vuota, ...
        return False  # >> ... il chiamante riceve False.
    return horizon_start(prices.index[-1], horizon) >= prices.index[0]  # >> Il chiamante riceve True se l'inizio dell'orizzonte, calcolato dall'ultima data, non è prima della prima data della serie.


def slice_period(prices, horizon: str):  # >> FUNZIONE: restituisce l'ultima parte di una serie per un orizzonte come "1 year" o "YTD", usando slice_dates; la usano returns.period_performance e tile_data in home.py; nella dashboard sono i rendimenti dei pulsanti della home e della tabella delle performance. HOW TO SAY IT: "slice_period returns the last part of a series for a horizon, from the right base price."
    """Last part of a series for a horizon ("1 year", "YTD", ...): see slice_dates()."""
    if len(prices) == 0:  # >> Se la serie è vuota, ...
        return prices  # >> ... il chiamante la riceve così com'è.
    return slice_dates(prices, horizon_start(prices.index[-1], horizon))  # >> Il chiamante riceve la fetta che parte dall'inizio dell'orizzonte calcolato dall'ultima data.
