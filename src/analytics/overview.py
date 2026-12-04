"""
Market overview: one row of key numbers for EVERY security of a market, so the
pages can show the whole market before a single security is chosen, plus the
market statistics of section 2.4 of the brief that equity gets from stats.py:
performance over several horizons across the securities and the comparison
between the markets of the same asset class.

PURE functions: prices in, a table out (no database, no charts).
The existing functions of returns.py and risk.py are reused: nothing is computed twice.
"""

import numpy as np  # >> Importa numpy con il nome np; qui serve np.nan, il valore mancante, usato quando un numero non si può calcolare.
import pandas as pd  # >> Importa pandas con il nome pd, per le tabelle dei prezzi e dei risultati.

from src.analytics import returns, risk  # >> Importa returns e risk del pacchetto analytics, per riusare i calcoli di rendimenti e volatilità, come dice la docstring.
from src.analytics.periods import YTD  # >> Importa YTD da periods.py, la costante con il nome dell'orizzonte "da inizio anno", usata come chiave qui sotto.
from src.analytics.stats import market_stats  # >> Importa market_stats da stats.py, che calcola le statistiche di un mercato; markets_summary la usa per ogni mercato.

# horizons of periods.HORIZONS shown by the pages -> column of market_overview()
HORIZON_COLUMNS = {"1 month": "return_1m", "3 months": "return_3m",  # >> Crea HORIZON_COLUMNS, il dizionario che, come dice il commento degli autori, collega gli orizzonti mostrati dalle pagine alle colonne della tabella di market_overview: "1 month" -> "return_1m", "3 months" -> "return_3m", ...
                   "6 months": "return_6m", "1 year": "return_1y", YTD: "return_ytd"}  # >> ... "6 months" -> "return_6m", "1 year" -> "return_1y" e YTD -> "return_ytd"; usandolo in tutto il file, aggiungere un orizzonte vuol dire cambiare solo questa riga.


def market_overview(prices, period_start, period_end=None):  # >> FUNZIONE: calcola i numeri chiave di ogni titolo di un mercato: ultimo prezzo, rendimenti a 1, 3, 6 mesi, 1 anno, da inizio anno, rendimento nel periodo scelto e volatilità; riceve la tabella larga con TUTTA la storia, così 1 mese e YTD si possono misurare anche se il periodo scelto è corto, e le date di inizio e fine del periodo; un numero non calcolabile è NaN e la pagina mostra "n/a"; la chiamano commodities.py, fixed_income.py, _price_view.py ed export.py; nella dashboard è la tabella "Market overview". HOW TO SAY IT: "market_overview computes one row of key numbers for every security of a market: last price, returns over standard horizons, the return over the selected period and the volatility. It receives the whole history, so short horizons can be measured even when the selected period is short."
    """
    Key numbers of every security of a market.

    prices:       wide DataFrame (date x symbol) with the WHOLE price history, so that
                  1 month and YTD can be measured even when the period is short.
    period_start: first date of the selected period (None = from the first price).
    period_end:   last date of the selected period (None = up to the last price).
                  Last price, 1 month and YTD are measured up to this date.
    Returns a DataFrame with one row per symbol and the columns
        last_price, return_1m, return_3m, return_6m, return_1y, return_ytd,
        return_period, volatility
    (returns and volatility as DECIMALS). A number that cannot be computed
    (no prices, too short history) is NaN, so the page shows 'n/a'.
    """
    if period_end is not None:          # nothing after the end of the period  # >> Se c'è una data di fine del periodo, come dice il commento degli autori non si considera niente dopo, ...
        prices = prices[prices.index <= pd.Timestamp(period_end)]  # >> ... quindi tiene solo le righe con data fino alla fine del periodo: così ultimo prezzo, 1 mese e YTD sono misurati fino a quella data.
    rows = {}  # >> Dizionario vuoto simbolo -> riga dei numeri.
    for symbol in prices.columns:  # >> Ciclo su ogni simbolo, cioè ogni colonna della tabella.
        series = prices[symbol].dropna()  # >> I prezzi di questo simbolo, senza valori mancanti.
        row = {"last_price": np.nan, "return_period": np.nan, "volatility": np.nan}  # >> La riga di partenza con ultimo prezzo, rendimento nel periodo e volatilità a NaN, ...
        row.update({column: np.nan for column in HORIZON_COLUMNS.values()})  # >> ... a cui .update aggiunge tutte le colonne degli orizzonti, anch'esse a NaN, con una dict comprehension.
        if not series.empty:  # >> Se il titolo ha almeno un prezzo, ...
            # horizons (1 month ... 1 year, YTD): up to the last price of the period
            horizons = returns.period_performance(series, list(HORIZON_COLUMNS))  # >> ... calcola i rendimenti sugli orizzonti (1 mese, ..., YTD) fino all'ultimo prezzo del periodo con returns.period_performance, come dice il commento degli autori; list(HORIZON_COLUMNS) dà la lista delle chiavi, cioè i nomi degli orizzonti; l'istruzione seguente continua su due righe per la barra finale della riga 49.
            in_period = series if period_start is None else \
                series[series.index >= pd.Timestamp(period_start)]  # >> Seguito della riga 49: in_period sono i prezzi dentro il periodo, cioè tutta la serie se non c'è una data di inizio, altrimenti solo le date dall'inizio in poi (forma "A if condizione else B" spezzata su due righe).
            row["last_price"] = float(series.iloc[-1])  # >> L'ultimo prezzo del periodo, convertito in numero decimale.
            for horizon, column in HORIZON_COLUMNS.items():  # >> Ciclo sulle coppie orizzonte -> colonna, ...
                row[column] = horizons[horizon]  # >> ... e copia nella riga il rendimento di ogni orizzonte.
            if len(in_period) >= 2:  # >> Se nel periodo ci sono almeno 2 prezzi, ...
                row["return_period"] = returns.total_return(in_period)  # >> ... calcola il rendimento nel periodo, ...
                row["volatility"] = risk.volatility(returns.simple_returns(in_period))  # >> ... e la volatilità annualizzata dei rendimenti giornalieri nel periodo.
        rows[symbol] = row  # >> Salva la riga del titolo nel dizionario.
    columns = ["last_price", *HORIZON_COLUMNS.values(), "return_period", "volatility"]  # >> L'elenco delle colonne nell'ordine voluto: ultimo prezzo, gli orizzonti (spacchettati con l'asterisco), rendimento nel periodo e volatilità.
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns)  # >> Il chiamante riceve la tabella: pd.DataFrame.from_dict(..., orient="index") usa le chiavi del dizionario, i simboli, come righe.


def horizon_summary(table, columns):  # >> FUNZIONE: riassume la performance su più orizzonti ATTRAVERSO i titoli di un mercato: per ogni orizzonte quanti titoli hanno un valore, la media, la mediana, il massimo e il minimo; funziona sia con rendimenti in % sia con punti base; la chiamano _price_view.py e fixed_income.py; nella dashboard è la tabella "Performance over different periods". HOW TO SAY IT: "horizon_summary summarises, for each horizon, the returns of all the securities of a market: how many have a value, the mean, the median, the best and the worst."
    """
    Performance over several horizons ACROSS the securities of a market.

    table:   one row per security (e.g. market_overview() or rates.yield_table()).
    columns: {label shown: column of `table`}, e.g. {"1 month": "return_1m", ...}.
    Returns one row per label with: count (securities with a value), mean, median,
    max, min. Works with % returns (decimals) and with basis points alike.
    """
    rows = {}  # >> Dizionario vuoto etichetta -> riepilogo.
    for label, column in columns.items():  # >> Ciclo sulle coppie etichetta mostrata -> colonna della tabella, per esempio "1 month" -> "return_1m".
        values = pd.to_numeric(table[column], errors="coerce").dropna()  # >> I valori della colonna convertiti in numeri (pd.to_numeric con errors="coerce" mette NaN al posto dei valori non numerici) e senza mancanti.
        rows[label] = {"count": int(len(values)),  # >> Il riepilogo dell'orizzonte: il numero di titoli con un valore, ...
                       "mean": values.mean() if len(values) else np.nan,  # >> ... la media, ma NaN se non ci sono valori (la forma "A if condizione else B" evita la media di una lista vuota), ...
                       "median": values.median() if len(values) else np.nan,  # >> ... la mediana, ...
                       "max": values.max() if len(values) else np.nan,  # >> ... il valore massimo, il migliore, ...
                       "min": values.min() if len(values) else np.nan}  # >> ... e il minimo, il peggiore.
    return pd.DataFrame.from_dict(rows, orient="index",  # >> Il chiamante riceve la tabella, una riga per orizzonte, ...
                                  columns=["count", "mean", "median", "max", "min"])  # >> ... con le colonne nell'ordine count, mean, median, max, min.


def markets_summary(prices_by_market):  # >> FUNZIONE: confronta più mercati: per ognuno calcola il riepilogo di stats.market_stats e restituisce una tabella con una riga per mercato e i numeri principali (numero di titoli, rendimento medio, mediano, deviazione standard, migliore, peggiore, volatilità media); la chiama price_stats_content in _price_view.py; nella dashboard è la tabella "Comparison with the other markets". HOW TO SAY IT: "markets_summary compares the markets of the same asset class: for each market it computes the market statistics and returns one row with the average, median, best and worst return and the average volatility."
    """
    Comparison between markets: the summary of stats.market_stats() for each market.

    prices_by_market: {market code: wide price table (date x symbol) of the period}.
    Returns one row per market with: count, mean_return, median_return, std_return,
    best_return, worst_return, mean_volatility (decimals; NaN when not computable).
    """
    columns = ["count", "mean_return", "median_return", "std_return",  # >> L'elenco delle colonne del risultato, ...
               "best_return", "worst_return", "mean_volatility"]  # >> ... fino alla volatilità media.
    rows = {}  # >> Dizionario vuoto mercato -> riga.
    for market, prices in prices_by_market.items():  # >> Ciclo su ogni mercato e la sua tabella dei prezzi del periodo.
        _table, summary = market_stats(prices)  # >> Calcola le statistiche del mercato; la tabella per titolo non serve, per questo si chiama _table, e si tiene il riepilogo.
        rows[market] = {c: (np.nan if summary[c] is None else summary[c]) for c in columns}  # >> La riga del mercato: per ogni colonna il valore del riepilogo, oppure NaN se è None, con una dict comprehension; così la tabella contiene solo numeri.
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns)  # >> Il chiamante riceve la tabella, una riga per mercato.
