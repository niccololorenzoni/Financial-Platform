"""
Returns: daily/weekly/monthly/annual, simple and log returns, cumulative returns.
Also: choice of the price series (adjusted or not) and change of frequency.

All functions are PURE: they receive prices or returns and give back results.
They work both with:
    - a Series    -> one security   (index = dates)
    - a DataFrame -> many securities (index = dates, one column per security)
All results are DECIMALS (0.05 = 5%): converting to % is a job of the interface.
Prices <= 0 or missing are treated as missing: no errors, no infinite values.
"""

import numpy as np  # >> Importa numpy con il nome np, per i calcoli numerici: qui np.log (logaritmo naturale) e np.nan (il valore "non è un numero", cioè mancante).
import pandas as pd  # >> Importa pandas con il nome pd: le funzioni ricevono una Series (un titolo, con le date come indice) oppure un DataFrame (una colonna per titolo), come dice la docstring.

from src.config import TRADING_DAYS  # >> Importa TRADING_DAYS da config.py, 252 giorni di borsa in un anno, usato per annualizzare i dati giornalieri.
from src.analytics._helpers import by_column  # >> Importa by_column da _helpers.py, che applica un calcolo a una Series o a ogni colonna di un DataFrame, così le funzioni funzionano con uno o molti titoli.
from src.analytics.periods import (  # >> Importa da periods.py tre strumenti, elencati sulla riga seguente: ...
    PERFORMANCE_HORIZONS, has_full_history, slice_period,  # >> ... PERFORMANCE_HORIZONS, la lista degli orizzonti standard (1 giorno, 1 settimana, ..., 5 anni, YTD), has_full_history, che controlla se ci sono abbastanza dati per un orizzonte, e slice_period, che taglia i dati all'orizzonte.
)

# How many periods there are in one year, for each data frequency
PERIODS_PER_YEAR = {"D": TRADING_DAYS, "W": 52, "M": 12, "Q": 4, "Y": 1}  # >> Crea PERIODS_PER_YEAR, il dizionario che dice, come spiega il commento degli autori, quanti periodi ci sono in un anno per ogni frequenza: "D" giornaliera 252, "W" settimanale 52, "M" mensile 12, "Q" trimestrale 4, "Y" annuale 1; serve per annualizzare rendimenti e volatilità.

# Our short frequency codes -> the codes pandas uses to group dates
_PANDAS_FREQ = {"W": "W-FRI", "M": "ME", "Q": "QE", "Y": "YE"}  # >> Crea _PANDAS_FREQ, che traduce i nostri codici di frequenza in quelli che pandas usa per raggruppare le date, come dice il commento degli autori: "W-FRI" settimane che finiscono il venerdì (l'ultimo giorno di borsa), "ME" fine mese, "QE" fine trimestre, "YE" fine anno.


# ----------------------------------------------------------------------
# Choice of the price series
# ----------------------------------------------------------------------

def pick_price(data):  # >> FUNZIONE: sceglie da una tabella di prezzi giornalieri la serie da usare nei calcoli: adj_close (la chiusura rettificata per dividendi e frazionamenti) se ha dei valori, altrimenti close; toglie i valori mancanti e restituisce una Series vuota se non c'è una colonna utilizzabile; la chiamano quasi tutte le pagine (equity.py, fixed_income.py, _price_view.py, commodities.py, home.py); nella dashboard decide quale prezzo viene disegnato e usato per i rendimenti. HOW TO SAY IT: "pick_price chooses the price series used by all the calculations: the adjusted close, which accounts for dividends and splits, when it is available, otherwise the normal close."
    """
    Price series used by the analytics, from a table of daily prices
    (columns open/high/low/close/adj_close/volume): adj_close when it has values,
    else close. adj_close is adjusted for dividends and splits.
    Missing values are dropped. Empty Series if there is no usable column.
    """
    if data is None or data.empty:  # >> Se non ci sono dati o la tabella è vuota, ...
        return pd.Series(dtype=float)  # >> ... il chiamante riceve una Series vuota di numeri decimali (dtype=float), così le funzioni successive non danno errore.
    if "adj_close" in data and data["adj_close"].notna().any():  # >> Se la colonna adj_close esiste e ha almeno un valore (.notna().any() è vero se almeno un valore non manca), ...
        return data["adj_close"].dropna().astype(float)  # >> ... il chiamante riceve adj_close senza valori mancanti e convertita in decimali; è la scelta migliore perché un dividendo non viene scambiato per un calo di prezzo.
    if "close" in data:  # >> Altrimenti, se c'è la colonna close, ...
        return data["close"].dropna().astype(float)  # >> ... il chiamante riceve la chiusura normale, pulita allo stesso modo.
    return pd.Series(dtype=float)  # >> Se non c'è nessuna delle due colonne, il chiamante riceve una Series vuota.


def prefer_adjusted(adj_close, close):  # >> FUNZIONE: fa la stessa scelta di pick_price ma su tabelle larghe (data per simbolo): per ogni simbolo usa adj_close se ha valori, altrimenti close; la chiama _market_prices in equity.py; nella dashboard serve per le statistiche di tutto il mercato. HOW TO SAY IT: "prefer_adjusted does the same choice as pick_price on wide tables: for every symbol it uses the adjusted close if available, otherwise the close."
    """Wide tables (date x symbol): for every symbol use adj_close if it has values, else close."""
    result = close.copy()  # >> Parte da una copia della tabella delle chiusure.
    for column in adj_close.columns:  # >> Ciclo su ogni colonna, cioè ogni simbolo, della tabella delle chiusure rettificate.
        if adj_close[column].notna().any():  # >> Se quel simbolo ha almeno una chiusura rettificata, ...
            result[column] = adj_close[column]  # >> ... sostituisce la sua colonna con quella rettificata.
    return result  # >> Il chiamante riceve la tabella con la colonna migliore per ogni simbolo.


def _valid(prices):  # >> FUNZIONE: interna, trasforma in valori mancanti (NaN) i prezzi minori o uguali a zero, che non hanno senso e darebbero rendimenti infiniti o errori; la usano tutte le funzioni dei rendimenti di questo file; nella dashboard non si vede. HOW TO SAY IT: "_valid turns prices that are zero or negative into missing values, so the returns never become infinite."
    """Internal: prices <= 0 become missing (NaN)."""
    return prices.where(prices > 0).astype(float)  # >> Il chiamante riceve i prezzi dove .where(prices > 0) tiene i valori positivi e mette NaN al posto degli altri, convertiti in decimali.


# ----------------------------------------------------------------------
# Returns
# ----------------------------------------------------------------------

def simple_returns(prices):  # >> FUNZIONE: calcola i rendimenti semplici, r = P(oggi) / P(ieri) - 1, per esempio da 100 a 103 il rendimento è 0.03, cioè +3%; la prima data viene tolta perché non ha un prezzo precedente; la chiamano _price_view.py, _common.py, equity.py, overview.py, stats.py e altre; nella dashboard è la base di volatilità, rendimenti medi e distribuzioni. HOW TO SAY IT: "simple_returns computes the daily return as today's price divided by yesterday's price minus one. It is the starting point of almost every statistic in the platform."
    """
    Simple returns:  r_t = P_t / P_(t-1) - 1

    The first date is dropped, because it has no previous price.
    """
    clean = _valid(prices)  # >> Pulisce i prezzi con _valid.
    return (clean / clean.shift(1) - 1).iloc[1:]  # >> Il chiamante riceve i rendimenti: clean.shift(1) sposta la serie di un giorno in avanti, così ogni riga contiene il prezzo del giorno prima, e la divisione dà il rapporto oggi/ieri; .iloc[1:] toglie la prima riga, che sarebbe NaN.


def log_returns(prices):  # >> FUNZIONE: calcola i rendimenti logaritmici, r = ln(P(oggi) / P(ieri)); come spiega la docstring sono utili per la statistica perché si sommano nel tempo: la loro somma su un periodo è uguale a ln(P finale / P iniziale); la chiamano equity.py ed export.py; nella dashboard sono la colonna "log return" della tabella e del CSV. HOW TO SAY IT: "log_returns computes the natural log of today's price over yesterday's. Unlike simple returns, log returns add up over time, which makes them convenient for statistics."
    """
    Log returns:  r_t = ln(P_t / P_(t-1))

    Useful for statistics: log returns add up over time
    (their sum over a period equals ln(P_end / P_start)). First date dropped.
    """
    clean = _valid(prices)  # >> Pulisce i prezzi.
    return np.log(clean / clean.shift(1)).iloc[1:]  # >> Il chiamante riceve np.log del rapporto oggi/ieri, senza la prima data; per piccole variazioni è quasi uguale al rendimento semplice (un +1% dà circa 0.00995).


def total_return(prices):  # >> FUNZIONE: calcola il rendimento totale di tutta la serie, ultimo prezzo valido / primo prezzo valido - 1, oppure NaN se ci sono meno di 2 prezzi; funziona con uno o molti titoli; la chiamano price_kpis in _price_view.py, home.py, equity.py, export.py, period_performance di questo file e altre; nella dashboard è il numero "Return" e le variazioni delle schede della home. HOW TO SAY IT: "total_return is the return over the whole series: the last price divided by the first one, minus one."
    """
    Total return over the whole series:  last valid price / first valid price - 1.
    NaN if there are fewer than 2 valid prices.
    """
    def one(p):  # >> FUNZIONE: definita dentro total_return, calcola il rendimento totale di una sola serie p; la chiama by_column; nella dashboard non si vede direttamente. HOW TO SAY IT: "one computes the total return of a single series, or returns NaN when there are fewer than two prices."
        return p.iloc[-1] / p.iloc[0] - 1 if len(p) >= 2 else np.nan  # >> Restituisce ultimo / primo - 1 (.iloc[-1] è l'ultimo elemento, .iloc[0] il primo) se ci sono almeno 2 prezzi, altrimenti np.nan; per esempio da 50 a 60 dà 0.2, cioè +20%.

    return by_column(_valid(prices), one)  # >> Il chiamante riceve il risultato di by_column, che applica one ai prezzi validi: un numero per un titolo, una Series per molti titoli.


def absolute_change(prices):  # >> FUNZIONE: calcola la variazione di LIVELLO su tutta la serie, ultimo - primo; come spiega la docstring serve per i tassi d'interesse, le cui variazioni si leggono in punti e non in %, per esempio un rendimento da 4,10 a 4,25 è +0,15 punti, cioè +15 punti base; la chiama home.py per le schede dei rendimenti; nella dashboard sono le variazioni in punti base delle schede Fixed Income. HOW TO SAY IT: "absolute_change is the change in level, last minus first. For interest rates we read the change in points or basis points, not in percent."
    """
    Change in LEVEL over the whole series:  last valid price - first valid price.
    Useful for interest rates, whose changes are read in points, not in %
    (e.g. a yield from 4.10 to 4.25 = +0.15 points = +15 basis points).
    NaN if there are fewer than 2 valid prices.
    """
    def one(p):  # >> FUNZIONE: definita dentro absolute_change, calcola ultimo - primo di una sola serie; la chiama by_column. HOW TO SAY IT: "one computes the change in level of a single series."
        return p.iloc[-1] - p.iloc[0] if len(p) >= 2 else np.nan  # >> Restituisce l'ultimo meno il primo se ci sono almeno 2 valori, altrimenti NaN.

    return by_column(_valid(prices), one)  # >> Il chiamante riceve la variazione per uno o molti titoli, tramite by_column.


def rebased_return(prices):  # >> FUNZIONE: calcola a ogni data il rendimento dal primo giorno, P(t) / P(0) - 1, con il primo valore uguale a 0; come dice la docstring si usa nei grafici del rendimento cumulato, dove più titoli partono dallo stesso punto, 0%; la chiamano equity.py, export.py e altre; nella dashboard sono le linee che partono da 0% nei grafici di confronto. HOW TO SAY IT: "rebased_return gives, at every date, the return since the first day. It lets us draw several securities on the same chart, all starting from zero percent."
    """
    Return since the first day, at every date:  P_t / P_0 - 1  (first value = 0).

    P_0 = first valid price. Used for the cumulative-return charts, where several
    securities start from the same point (0%).
    """
    clean = _valid(prices)  # >> Pulisce i prezzi.
    if len(clean) == 0:  # >> Se non ci sono prezzi, ...
        return clean  # >> ... il chiamante riceve la serie vuota.
    return clean / clean.bfill().iloc[0] - 1  # >> Il chiamante riceve ogni prezzo diviso il primo prezzo valido, meno 1: .bfill() riempie i valori mancanti iniziali con il primo valore successivo, così .iloc[0] è il primo prezzo valido anche se la serie inizia con NaN.


def cumulative_returns(returns):  # >> FUNZIONE: calcola il rendimento cumulato dall'inizio fino a ogni data partendo dai RENDIMENTI: (1+r1)(1+r2)...(1+rt) - 1; come dice la docstring è la stessa idea di rebased_return ma partendo dai rendimenti invece che dai prezzi; oggi la usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "cumulative_returns compounds the returns from the start up to each date: one plus each return, multiplied together, minus one."
    """
    Cumulative return from the start up to each date:  (1+r1)(1+r2)...(1+rt) - 1

    Same idea as rebased_return(), but starting from RETURNS instead of prices.
    Expects SIMPLE returns.
    """
    return (1 + returns).cumprod() - 1  # >> Il chiamante riceve (1 + rendimenti) moltiplicati in modo cumulato con .cumprod(), che a ogni data dà il prodotto di tutti i valori fino a lì, meno 1; per esempio +10% e poi -10% danno 1.1 × 0.9 - 1 = -1%.


def annualized_return(returns, freq="D"):  # >> FUNZIONE: calcola il rendimento medio annuo composto, (crescita totale) ^ (1 / anni) - 1, cioè il tasso annuo costante che avrebbe dato la stessa crescita; freq dice la frequenza dei rendimenti; la chiamano le funzioni di performance.py (Sharpe, Sortino, Treynor, Information, Calmar); nella dashboard entra attraverso lo Sharpe ratio delle tabelle di equity e del confronto. HOW TO SAY IT: "annualized_return is the compounded yearly return: the constant annual rate that would give the same total growth over the same number of years."
    """
    Average yearly (compounded) return:  (total growth) ^ (1 / years) - 1

    freq tells how often the returns are observed ("D", "W", "M", ...).
    Expects SIMPLE returns.
    """
    periods_per_year = PERIODS_PER_YEAR[freq]  # >> Il numero di periodi in un anno per la frequenza data, per esempio 252.
    total_growth = (1 + returns).prod()  # >> La crescita totale: il prodotto di (1 + ogni rendimento) con .prod(); per esempio 1.5 vuol dire +50% in tutto.
    years = returns.count() / periods_per_year     # count() ignores missing values  # >> Il numero di anni: il numero di rendimenti diviso i periodi in un anno; come dice il commento degli autori, .count() ignora i valori mancanti.
    return total_growth ** (1 / years) - 1  # >> Il chiamante riceve la crescita elevata a 1/anni, meno 1; per esempio +50% in 3 anni dà 1.5^(1/3) - 1 = circa 14,5% all'anno.


def annual_to_period_rate(annual_rate, freq="D"):  # >> FUNZIONE: converte un tasso ANNUO nel tasso equivalente di un singolo periodo, in modo composto: (1 + tasso annuo) ^ (1 / periodi in un anno) - 1; come dice la docstring è l'unico punto del codice dove questa conversione è scritta; la chiamano downside_deviation in risk.py e performance.py, per trasformare il tasso senza rischio del 2% annuo in un tasso giornaliero; nella dashboard serve allo Sharpe e al Sortino. HOW TO SAY IT: "annual_to_period_rate converts an annual rate into the equivalent compounded rate for one period, for example one trading day. It is written only once in the whole project."
    """
    Convert an ANNUAL rate into the equivalent rate per period (compounded):
        (1 + annual_rate) ** (1 / periods per year) - 1
    The only place in the code where this conversion is written.
    """
    return (1 + annual_rate) ** (1 / PERIODS_PER_YEAR[freq]) - 1  # >> Il chiamante riceve il tasso per periodo; per esempio il 2% annuo diventa circa 0,0079% al giorno, perché 1.02^(1/252) - 1 ≈ 0.0000786.


def mean_return(returns, freq="D", annualize=False):  # >> FUNZIONE: calcola la media aritmetica dei rendimenti, per periodo oppure, con annualize=True, moltiplicata per i periodi in un anno; come avverte la docstring è la media semplice, mentre annualized_return è quella composta; la chiamano equity.py, _price_view.py, overview.py e stats.py; nella dashboard è il "Mean return" delle statistiche. HOW TO SAY IT: "mean_return is the simple arithmetic average of the returns, optionally multiplied by the number of periods in a year."
    """
    Arithmetic average return: per period, or (annualize=True) * periods per year.
    Note: this is the simple average; annualized_return() is the compounded one.
    """
    average = returns.mean()  # >> La media dei rendimenti con .mean().
    return average * PERIODS_PER_YEAR[freq] if annualize else average  # >> Il chiamante riceve la media annualizzata (per esempio media giornaliera × 252) se annualize è vero, altrimenti la media per periodo.


def median_return(returns):  # >> FUNZIONE: restituisce la mediana dei rendimenti, il valore "di mezzo", che come dice la docstring è meno influenzata della media da pochi giorni estremi; la chiamano equity.py, _price_view.py e altre; nella dashboard è il "Median return". HOW TO SAY IT: "median_return returns the middle value of the returns, which is less affected than the mean by a few extreme days."
    """Median return: less sensitive than the mean to a few extreme days."""
    return returns.median()  # >> Il chiamante riceve .median(): con i rendimenti 1%, 2% e 30% la mediana è 2%, mentre la media sarebbe 11%.


# ----------------------------------------------------------------------
# Change of frequency
# ----------------------------------------------------------------------

def resample_prices(prices, freq):  # >> FUNZIONE: trasforma i prezzi giornalieri in settimanali, mensili, trimestrali o annuali, prendendo l'ULTIMO prezzo di ogni periodo; come dice la docstring, applicando poi simple_returns si ottengono i rendimenti settimanali o mensili; la chiamano price_chart in _price_view.py, fixed_income.py, stats.py e seasonality.py; nella dashboard è il menu della frequenza (Daily, Weekly, Monthly) del grafico. HOW TO SAY IT: "resample_prices turns daily prices into weekly, monthly, quarterly or yearly prices, keeping the last price of each period."
    """
    Daily prices -> "W" weekly, "M" monthly, "Q" quarterly, "Y" yearly: the LAST
    price of each period. Apply simple_returns() after it for weekly/monthly returns.
    """
    if freq == "D":  # >> Se la frequenza è giornaliera, ...
        return prices  # >> ... il chiamante riceve i prezzi così come sono, senza fare niente.
    if freq not in _PANDAS_FREQ:  # >> Se la frequenza non è tra quelle conosciute, ...
        raise ValueError(f"freq must be one of D, W, M, Q, Y, not {freq!r}")  # >> ... solleva un ValueError con le frequenze valide; {freq!r} scrive il valore ricevuto tra apici.
    return prices.resample(_PANDAS_FREQ[freq]).last()  # >> Il chiamante riceve i prezzi raggruppati con .resample(codice pandas), che crea un gruppo per ogni settimana o mese, e .last(), che di ogni gruppo tiene l'ultimo prezzo, cioè la chiusura di fine periodo.


def moving_average(prices, window):  # >> FUNZIONE: calcola la media mobile semplice, la media degli ultimi window prezzi a ogni data; come dice la docstring si usa nei grafici per mostrare la tendenza senza il rumore giornaliero, e i primi window-1 giorni restano NaN, quindi la linea comincia più tardi; la chiama price_chart in _price_view.py; nella dashboard sono le linee "20-day average" e "50-day average". HOW TO SAY IT: "moving_average is the average of the last N prices at each date. On a chart it smooths the daily noise and shows the trend."
    """
    Simple moving average: mean of the last `window` prices at each date.

    Used on price charts to show the trend without the daily noise. The first
    window-1 dates have no value (not enough prices yet): they stay NaN, so the
    line simply starts later.
    """
    return prices.rolling(window).mean()  # >> Il chiamante riceve .rolling(window).mean(): una finestra di window prezzi che scorre giorno per giorno, di cui si calcola la media.


def resample_ohlcv(data, freq):  # >> FUNZIONE: trasforma le barre giornaliere (apertura, massimo, minimo, chiusura, volume) in barre settimanali, mensili, ...: apertura = la prima, massimo = il più alto, minimo = il più basso, chiusura = l'ultima, volume = la somma; con "D" restituisce i dati come sono; la chiamano equity.py e _common.py per i grafici a candele; nella dashboard sono le candele settimanali o mensili del grafico dei prezzi di equity. HOW TO SAY IT: "resample_ohlcv turns daily bars into weekly or monthly bars: the first open, the highest high, the lowest low, the last close and the total volume."
    """
    Daily bars (columns open/high/low/close/volume) -> weekly/monthly/... bars:
    open = first, high = max, low = min, close = last, volume = sum.
    Used for the price charts. "D" returns the data as is.
    """
    if freq == "D":  # >> Se la frequenza è giornaliera, ...
        return data  # >> ... il chiamante riceve i dati così come sono.
    if freq not in _PANDAS_FREQ:  # >> Se la frequenza non è conosciuta, ...
        raise ValueError(f"freq must be one of D, W, M, Q, Y, not {freq!r}")  # >> ... ValueError con le frequenze valide.
    rules = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}  # >> Il dizionario delle regole di aggregazione: per ogni colonna, come riassumere i giorni di un periodo.
    grouped = data.resample(_PANDAS_FREQ[freq])  # >> Raggruppa i dati per settimana o mese con .resample; l'istruzione seguente continua su due righe grazie alla barra "\" alla fine della prossima riga.
    return grouped.agg({c: r for c, r in rules.items() if c in data.columns}) \
                  .dropna(subset=["close"])  # >> Seguito dell'istruzione della riga sopra: grouped.agg({...}) applica a ogni colonna la sua regola (solo per le colonne presenti, grazie al filtro della dict comprehension), e .dropna(subset=["close"]) toglie i periodi senza chiusura, per esempio una settimana tutta festiva; il chiamante riceve la tabella delle barre.


# ----------------------------------------------------------------------
# Performance over standard horizons
# ----------------------------------------------------------------------

def period_performance(prices, horizons=PERFORMANCE_HORIZONS):  # >> FUNZIONE: calcola il rendimento su orizzonti standard fino all'ULTIMA data della serie, non fino a oggi: per default 1 giorno, 1 settimana, 1 mese, 3 mesi, 6 mesi, 1 anno, 3 anni, 5 anni e YTD; NaN quando la storia è troppo corta per un orizzonte; restituisce una Series per un titolo o un DataFrame per molti; la chiamano equity.py e overview.py; nella dashboard è la tabella "Performance" con i rendimenti 1M, 3M, 1Y, ... HOW TO SAY IT: "period_performance computes the return over standard horizons, from one day to five years and year to date, all ending on the last available date. When the history is too short for a horizon, the value is left empty instead of being misleading."
    """
    Return over standard horizons up to the LAST date of the series (not today):
    by default 1 day, 1 week, 1 month, 3 months, 6 months, 1 year, 3 years, 5 years, YTD
    (see analytics/periods.py). NaN when the history is too short for a horizon.

    Returns a Series (one security: one value per horizon) or a DataFrame
    (many securities: one row per security, one column per horizon).
    """
    is_series = isinstance(prices, pd.Series)  # >> Ricorda se si è ricevuta una sola serie, per restituire alla fine lo stesso tipo.
    data = prices.to_frame() if is_series else prices  # >> Trasforma una Series in una tabella di una colonna con .to_frame(), così il codice sotto funziona sempre con tabelle.

    results = {}  # >> Dizionario vuoto orizzonte -> rendimenti.
    for horizon in horizons:  # >> Ciclo sugli orizzonti richiesti.
        if has_full_history(data, horizon):  # >> Se i dati coprono tutto l'orizzonte, ...
            results[horizon] = total_return(slice_period(data, horizon))  # >> ... calcola il rendimento totale dei dati tagliati all'orizzonte con slice_period.
        else:  # >> Altrimenti, se la storia è troppo corta, ...
            results[horizon] = pd.Series(np.nan, index=data.columns)  # >> ... mette NaN per ogni titolo, invece di un rendimento calcolato su un periodo più corto che sarebbe fuorviante.

    table = pd.DataFrame(results)       # rows = securities, columns = horizons  # >> Costruisce la tabella dal dizionario: come dice il commento degli autori, le righe sono i titoli e le colonne gli orizzonti.
    return table.iloc[0] if is_series else table  # >> Il chiamante riceve la prima riga, una Series orizzonte -> rendimento, se si era passato un solo titolo, altrimenti tutta la tabella.
