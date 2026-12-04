"""CSV export of the data shown on screen. Pure functions, reused by web and desktop.

The CSV format is set for Excel with Italian settings; change the constants below
to get, for example, a standard international CSV (',' separator and '.' decimal).
Analytics returns decimals (0.05 = 5%); the CSV shows percentages in the columns
ending in "_pct": the conversion (* 100) is done HERE, at the moment of exporting.
"""
import re  # >> Importa re, il modulo delle "espressioni regolari", schemi per cercare o sostituire testo; qui serve a togliere dal nome del file i caratteri non permessi.
from typing import Any, Optional  # >> Importa Any ("qualsiasi tipo") e Optional ("valore oppure None"), etichette di tipo.

import pandas as pd  # >> Importa pandas con il nome pd: le tabelle da esportare sono DataFrame, e pandas sa scriverle come CSV.

from src.analytics.rates import change_from_start_bp, daily_change_bp  # >> Importa da rates.py le due funzioni dei rendimenti in punti base: la variazione dall'inizio del periodo e la variazione giornaliera.
from src.analytics.returns import log_returns, rebased_return  # >> Importa da returns.py i rendimenti logaritmici e il rendimento dall'inizio (rebased), da scrivere nelle colonne del CSV.

CSV_SEPARATOR = ";"  # >> Crea CSV_SEPARATOR = ";": come spiega la docstring il formato è pensato per Excel con impostazioni italiane, dove il separatore tra le colonne è il punto e virgola perché la virgola serve per i decimali; con "," invece Excel italiano metterebbe tutto in una colonna.
CSV_DECIMAL = ","  # >> Crea CSV_DECIMAL = ",": la virgola come separatore dei decimali, come si scrive in Italia (3,14).
CSV_ENCODING = "utf-8-sig"   # the BOM makes Excel read accents and symbols correctly  # >> Crea CSV_ENCODING = "utf-8-sig": UTF-8 con il BOM all'inizio del file; come dice il commento degli autori, il BOM fa leggere a Excel correttamente le lettere accentate e i simboli come €.
CSV_DATE_FORMAT = "%Y-%m-%d"  # >> Crea CSV_DATE_FORMAT, il formato delle date nel CSV: AAAA-MM-GG, che si ordina bene e non si confonde tra mese e giorno.


def _day(value: Any) -> str:  # >> FUNZIONE: trasforma una data in testo AAAA-MM-GG, oppure stringa vuota se manca; la usano quasi tutte le funzioni di questo file per le colonne del periodo e il nome del file; nella dashboard sono le date dentro i CSV scaricati. HOW TO SAY IT: "_day writes a date as year-month-day text, or an empty string when it is missing."
    """Date as YYYY-MM-DD text ('' if missing)."""
    return "" if value is None else pd.Timestamp(value).strftime(CSV_DATE_FORMAT)  # >> Il chiamante riceve "" se la data è None, altrimenti la data convertita con pd.Timestamp e scritta con il formato del CSV.


def security_frame(symbol: str, prices: pd.Series, start: Any, end: Any,  # >> FUNZIONE: costruisce la tabella CSV di un titolo nel periodo scelto, una riga per giorno, con data, simbolo, inizio e fine del periodo, valuta, prezzo, rendimento cumulato in % e rendimento logaritmico, più, se c'è un indice, il suo simbolo, prezzo e rendimento cumulato; i prezzi devono essere già tagliati al periodo; la chiamano equity.py e detail_frame in _price_view.py; nella dashboard è il contenuto del CSV del singolo titolo. HOW TO SAY IT: "security_frame builds the CSV table of one security, one row per day, with the price, the cumulative return in percent and the log return, and optionally the same numbers for the benchmark, rebased on the same first day."
                   currency: Optional[str] = None,  # >> La valuta, facoltativa.
                   benchmark: Optional[pd.Series] = None,  # >> La serie dei prezzi dell'indice di riferimento, facoltativa.
                   benchmark_symbol: Optional[str] = None) -> pd.DataFrame:  # >> Il simbolo dell'indice, facoltativo; il risultato è un DataFrame.
    """Table of one security over the selected period (one row per day).

    Columns: date, symbol, period_start, period_end, currency, price,
    cumulative_return_pct, log_return and, if a benchmark is given, benchmark,
    benchmark_price, benchmark_cumulative_return_pct (rebased on the same first day).
    `prices` / `benchmark` must already be limited to the period.
    """
    frame = pd.DataFrame({  # >> Crea la tabella da un dizionario colonna -> valori; le colonne con un solo valore (come symbol) vengono ripetute su tutte le righe.
        "date": prices.index,  # >> La colonna date, le date dei prezzi.
        "symbol": symbol,  # >> La colonna symbol, ripetuta su ogni riga, così il file si capisce anche da solo.
        "period_start": _day(start),  # >> La data di inizio del periodo scelto, come testo.
        "period_end": _day(end),  # >> La data di fine del periodo.
        "currency": currency or "",  # >> La valuta, o stringa vuota se manca.
        "price": prices.to_numpy(dtype=float),  # >> Il prezzo di ogni giorno: .to_numpy(dtype=float) prende i valori come semplice array di numeri, senza l'indice delle date, così non ci sono problemi di allineamento.
        "cumulative_return_pct": (rebased_return(prices) * 100).to_numpy(dtype=float),  # >> Il rendimento cumulato dal primo giorno in percentuale: rebased_return dà decimali (0.05) e qui si moltiplica per 100 (5); come dice la docstring del file, la conversione in % si fa solo al momento di esportare.
        # log returns have no value on the first day: realigned on all the dates (NaN)
        "log_return": log_returns(prices).reindex(prices.index).to_numpy(dtype=float),  # >> Il rendimento logaritmico giornaliero; come dice il commento degli autori il primo giorno non ha valore, quindi con .reindex(prices.index) la serie viene riallineata su tutte le date e il primo giorno resta vuoto (NaN).
    })
    if benchmark is not None and not prices.empty:  # >> Se è stato dato un indice e ci sono prezzi, ...
        bench = benchmark[benchmark.index >= prices.index[0]]  # >> ... prende i prezzi dell'indice dal primo giorno del titolo in poi.
        aligned = bench.reindex(prices.index)  # >> Li allinea sulle date del titolo con .reindex: le date senza prezzo dell'indice restano vuote.
        frame["benchmark"] = benchmark_symbol or ""  # >> La colonna benchmark con il simbolo dell'indice.
        frame["benchmark_price"] = aligned.to_numpy(dtype=float)  # >> La colonna benchmark_price con i prezzi dell'indice allineati. La riga seguente finisce con "\", quindi l'istruzione della colonna benchmark_cumulative_return_pct continua sulla riga 55.
        frame["benchmark_cumulative_return_pct"] = \
            (rebased_return(bench) * 100).reindex(prices.index).to_numpy(dtype=float)  # >> Seguito della riga 54: il rendimento cumulato dell'indice in percentuale, ribasato sullo stesso primo giorno del titolo e allineato sulle sue date, così le due colonne si possono confrontare direttamente.
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime(CSV_DATE_FORMAT)  # >> Riscrive la colonna date come testo AAAA-MM-GG con .dt.strftime.
    return frame  # >> Il chiamante riceve la tabella pronta per to_csv_bytes.


def market_frame(table: pd.DataFrame, market: str, start: Any, end: Any,  # >> FUNZIONE: costruisce la tabella CSV delle statistiche di tutto un mercato (da stats.market_stats), aggiungendo il codice del mercato, il periodo e, se dati, i nomi dei titoli e la valuta dell'ultimo prezzo (per esempio "GBp" = pence); la chiama equity.py; nella dashboard è il CSV della vista "Whole market". HOW TO SAY IT: "market_frame prepares the CSV of the statistics of a whole market: it converts returns and volatility to percent and adds the market, the period, the names and the currencies."
                 names: Optional[dict[str, str]] = None,  # >> Il dizionario facoltativo simbolo -> nome.
                 currencies: Optional[dict[str, str]] = None) -> pd.DataFrame:  # >> Il dizionario facoltativo simbolo -> valuta; il risultato è un DataFrame.
    """Statistics table of a whole market (from analytics.stats.market_stats), with the
    market code, the period and, if given, the security names ({symbol: name}) and the
    currency of last_price ({symbol: currency}, e.g. 'GBp' = pence) added."""
    frame = table.copy()  # >> Copia la tabella, per non modificare quella della pagina.
    frame["total_return"] = frame["total_return"] * 100      # decimals -> %  # >> Converte il rendimento totale da decimale a percentuale, come dice il commento degli autori.
    frame["volatility"] = frame["volatility"] * 100  # >> Converte anche la volatilità in percentuale.
    frame.insert(0, "market", market)  # >> .insert(posizione, nome, valore) inserisce una colonna in una posizione precisa: qui "market" come prima colonna.
    frame.insert(1, "period_start", _day(start))  # >> "period_start" come seconda colonna.
    frame.insert(2, "period_end", _day(end))  # >> "period_end" come terza.
    if names is not None:  # >> Se sono stati dati i nomi, ...
        frame.insert(4, "name", frame["symbol"].map(names).fillna(""))  # >> ... inserisce la colonna "name" in quinta posizione: .map(names) sostituisce ogni simbolo con il suo nome dal dizionario e .fillna("") mette stringa vuota dove il nome manca.
    if currencies is not None and "last_price" in frame:  # >> Se sono state date le valute e c'è la colonna dell'ultimo prezzo, ...
        frame.insert(frame.columns.get_loc("last_price") + 1, "currency",  # >> ... inserisce la colonna "currency" subito dopo last_price (.get_loc dà la posizione di una colonna, +1 la successiva), ...
                     frame["symbol"].map(currencies).fillna(""))  # >> ... con la valuta di ogni simbolo.
    return frame.rename(columns={"total_return": "total_return_pct",  # >> Il chiamante riceve la tabella con le colonne rinominate, così nel file è chiaro che sono percentuali: "total_return_pct" ...
                                 "volatility": "volatility_ann_pct"})  # >> ... e "volatility_ann_pct", volatilità annualizzata in %.


# overview columns given as decimals by analytics -> their name in the CSV (in %)
_OVERVIEW_PCT = {"return_1m": "return_1m_pct", "return_3m": "return_3m_pct",  # >> Crea _OVERVIEW_PCT, il dizionario che, come dice il commento degli autori, collega le colonne della panoramica che analytics dà in decimale al loro nome nel CSV in percentuale: "return_1m" diventa "return_1m_pct", ...
                 "return_6m": "return_6m_pct", "return_1y": "return_1y_pct",  # >> ... 6 mesi e 1 anno, ...
                 "return_ytd": "return_ytd_pct", "return_period": "return_period_pct",  # >> ... da inizio anno e nel periodo, ...
                 "volatility": "volatility_ann_pct"}  # >> ... e la volatilità annualizzata.


def _with_period(frame: pd.DataFrame, market: str, start: Any, end: Any,  # >> FUNZIONE: aggiunge a una tabella indicizzata per simbolo le colonne mercato, inizio e fine del periodo, simbolo ed eventualmente nome, e restituisce una tabella con l'indice normale; la usano overview_frame e yields_frame; nella dashboard sono le prime colonne dei CSV dei mercati. HOW TO SAY IT: "_with_period adds the market, the period, the symbol and the name as the first columns of a table indexed by symbol."
                 names: Optional[dict[str, str]]) -> pd.DataFrame:  # >> Il dizionario facoltativo dei nomi; il risultato è un DataFrame.
    """Table indexed by symbol -> market, period_start, period_end, symbol, name, ..."""
    frame = frame.copy()  # >> Copia la tabella.
    frame.insert(0, "market", market)  # >> Inserisce la colonna del mercato all'inizio.
    frame.insert(1, "period_start", _day(start))  # >> L'inizio del periodo in seconda posizione.
    frame.insert(2, "period_end", _day(end))  # >> La fine del periodo in terza.
    frame.insert(3, "symbol", list(frame.index))  # >> Il simbolo in quarta: list(frame.index) prende i simboli dall'indice delle righe.
    if names is not None:  # >> Se ci sono i nomi, ...
        frame.insert(4, "name", frame["symbol"].map(names).fillna(""))  # >> ... inserisce la colonna "name" in quinta posizione.
    return frame.reset_index(drop=True)  # >> Il chiamante riceve la tabella con .reset_index(drop=True), che sostituisce i simboli dell'indice con numeri 0, 1, 2... (drop=True butta il vecchio indice, che ora è già una colonna).


def overview_frame(table: pd.DataFrame, market: str, start: Any, end: Any,  # >> FUNZIONE: costruisce il CSV della panoramica di un mercato (da overview.market_overview, una riga per simbolo), con mercato, periodo, nomi e valuta dell'ultimo prezzo, convertendo rendimenti e volatilità in percentuale nelle colonne "_pct"; le altre colonne restano come sono; la chiamano commodities.py e fixed_income.py; nella dashboard è il CSV della "Market overview". HOW TO SAY IT: "overview_frame prepares the CSV of the market overview: returns and volatility become percentages in columns ending in pct, and the market, the period, the names and the currencies are added."
                   names: Optional[dict[str, str]] = None,  # >> Il dizionario facoltativo dei nomi.
                   currencies: Optional[dict[str, str]] = None) -> pd.DataFrame:  # >> Il dizionario facoltativo delle valute; il risultato è un DataFrame.
    """Overview table of a market (from analytics.overview.market_overview, one row per
    symbol), with the market code, the period, the names and the currency of last_price.
    Returns and volatility become % ("_pct" columns). Other columns (e.g. a
    dividend_yield_pct added by the page) are kept as they are."""
    frame = table.copy()  # >> Copia la tabella.
    for column in _OVERVIEW_PCT:  # >> Ciclo sulle colonne da convertire, cioè le chiavi di _OVERVIEW_PCT.
        if column in frame:  # >> Se la colonna c'è, ...
            frame[column] = frame[column] * 100              # decimals -> %  # >> ... la moltiplica per 100, da decimale a percentuale, come dice il commento degli autori.
    frame = _with_period(frame.rename(columns=_OVERVIEW_PCT), market, start, end, names)  # >> Rinomina le colonne con i nomi "_pct" e aggiunge le colonne del mercato e del periodo con _with_period.
    if currencies is not None and "last_price" in frame:  # >> Se ci sono le valute e la colonna dell'ultimo prezzo, ...
        frame.insert(frame.columns.get_loc("last_price") + 1, "currency",  # >> ... inserisce la colonna "currency" subito dopo last_price, ...
                     frame["symbol"].map(currencies).fillna(""))  # >> ... con la valuta di ogni simbolo.
    return frame  # >> Il chiamante riceve la tabella pronta per il CSV.


def yields_frame(table: pd.DataFrame, market: str, start: Any, end: Any,  # >> FUNZIONE: costruisce il CSV della tabella dei rendimenti dei titoli di Stato di un mercato (da rates.yield_table), con livello del rendimento in %, data, variazioni a 1, 3, 6 mesi, 1 anno e nel periodo in punti base e volatilità in punti base; come dice la docstring mai rendimenti percentuali, perché un rendimento è un livello; la chiama fixed_income.py; nella dashboard è il CSV della tabella dei Treasury. HOW TO SAY IT: "yields_frame prepares the CSV of the yields table: the yield level in percent and all its changes in basis points, because the change of an interest rate is read in points, not as a percent return."
                 names: Optional[dict[str, str]] = None,  # >> Il dizionario facoltativo dei nomi.
                 maturities: Optional[dict[str, str]] = None) -> pd.DataFrame:  # >> Il dizionario facoltativo simbolo -> scadenza, per esempio "10Y"; il risultato è un DataFrame.
    """Yields table of a market (from analytics.rates.yield_table, one row per symbol).

    Columns: market, period_start, period_end, symbol, name, maturity, yield_pct
    (level in %), yield_date, change_1m_bp, change_3m_bp, change_6m_bp, change_1y_bp,
    change_period_bp, volatility_bp (annualised, in basis points): never % returns.
    """
    frame = table.rename(columns={"current": "yield_pct", "date": "yield_date"})  # >> Rinomina "current" in "yield_pct" (il livello del rendimento in %) e "date" in "yield_date" (la data di quel livello).
    frame["yield_date"] = [_day(d) if pd.notna(d) else "" for d in frame["yield_date"]]  # >> Riscrive le date come testo con una list comprehension, lasciando vuote quelle mancanti (pd.notna è vero per i valori presenti).
    frame = _with_period(frame, market, start, end, names)  # >> Aggiunge mercato, periodo, simbolo e nome con _with_period.
    if maturities is not None:  # >> Se ci sono le scadenze, ...
        frame.insert(frame.columns.get_loc("yield_pct"), "maturity",  # >> ... inserisce la colonna "maturity" subito prima di yield_pct, ...
                     frame["symbol"].map(maturities).fillna(""))  # >> ... con la scadenza di ogni simbolo.
    return frame  # >> Il chiamante riceve la tabella pronta per il CSV.


def yield_frame(symbol: str, levels: pd.Series, start: Any, end: Any) -> pd.DataFrame:  # >> FUNZIONE: costruisce il CSV di UN rendimento nel periodo scelto, una riga per giorno, con il livello in %, la variazione dall'inizio e quella giornaliera in punti base; come dice la docstring un rendimento è un livello e qui non ci sono rendimenti percentuali; la chiama detail_frame in _price_view.py; nella dashboard è il CSV del singolo Treasury. HOW TO SAY IT: "yield_frame builds the CSV of one yield, one row per day, with its level in percent and its changes in basis points."
    """Table of one yield over the selected period (one row per day).

    Columns: date, symbol, period_start, period_end, yield_pct (level in %),
    change_from_start_bp, daily_change_bp. A yield is a level: its changes are in
    basis points, so there are no % returns here. `levels` must be limited to the period.
    """
    levels = levels.dropna()  # >> Toglie i giorni senza valore.
    frame = pd.DataFrame({  # >> Crea la tabella da un dizionario di colonne.
        "date": levels.index,  # >> La colonna date.
        "symbol": symbol,  # >> Il simbolo, per esempio "^TNX", ripetuto.
        "period_start": _day(start),  # >> L'inizio del periodo.
        "period_end": _day(end),  # >> La fine del periodo.
        "yield_pct": levels.to_numpy(dtype=float),  # >> Il livello del rendimento in %, per esempio 4.25.
        "change_from_start_bp": change_from_start_bp(levels).to_numpy(dtype=float),  # >> La variazione dal primo giorno del periodo in punti base, calcolata da change_from_start_bp: per esempio da 4.10 a 4.25 sono +15.
        "daily_change_bp": daily_change_bp(levels).to_numpy(dtype=float),  # >> La variazione rispetto al giorno prima in punti base.
    })
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime(CSV_DATE_FORMAT)  # >> Riscrive le date come testo AAAA-MM-GG.
    return frame  # >> Il chiamante riceve la tabella pronta per il CSV.


def to_csv_bytes(frame: pd.DataFrame) -> bytes:  # >> FUNZIONE: trasforma una tabella nel contenuto del file CSV, in byte, con separatore, decimali e codifica scelti in cima al file; la chiamano tutti i callback di download di equity.py, fixed_income.py, commodities.py e _price_view.py; nella dashboard è il file che il browser scarica. HOW TO SAY IT: "to_csv_bytes turns a table into the bytes of a CSV file, with the separator, the decimal mark and the encoding chosen for Excel with Italian settings."
    """CSV content with the separator, decimal mark and encoding set above."""
    text = frame.to_csv(index=False, sep=CSV_SEPARATOR, decimal=CSV_DECIMAL)  # >> Scrive la tabella come testo CSV con .to_csv: index=False non scrive l'indice delle righe, sep il separatore ";", decimal la virgola dei decimali.
    return text.encode(CSV_ENCODING)  # >> Il chiamante riceve il testo trasformato in byte con la codifica utf-8-sig; dcc.send_bytes li manderà al browser.


def export_filename(name: str, start: Any, end: Any) -> str:  # >> FUNZIONE: costruisce il nome del file da scaricare, per esempio ENI.MI_2025-01-01_2025-11-20.csv, sostituendo con "_" i caratteri non sicuri; la chiamano tutti i callback di download; nella dashboard è il nome del file salvato. HOW TO SAY IT: "export_filename builds the file name from the symbol and the period, replacing any unsafe character with an underscore."
    """File name like ENI.MI_2025-01-01_2025-11-20.csv (unsafe characters become '_')."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", name or "export")  # >> re.sub sostituisce con "_" ogni carattere che NON è (^ dentro le parentesi quadre vuol dire "non") una lettera, una cifra, un punto, un trattino basso o un trattino; la r davanti alla stringa la rende "raw", cioè le barre non hanno significati speciali; per esempio "^TNX" diventa "_TNX"; se il nome è vuoto si usa "export".
    return f"{safe}_{_day(start)}_{_day(end)}.csv"  # >> Il chiamante riceve il nome completo con una f-string: nome pulito, data di inizio, data di fine e l'estensione .csv.
