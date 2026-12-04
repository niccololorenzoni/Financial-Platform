"""
Statistics: key numbers of a security and of a whole market (section 2.4 of the
assignment), and how securities relate to each other (correlations).

Correlations measure DEPENDENCE between series, not risk, so they live here
and not in risk.py.

All functions are PURE and work with a Series (one security) or a DataFrame
(one column per security). The benchmark / second series is always a Series.

Mixed frequencies (e.g. daily prices vs monthly inflation): bring both to the
same frequency with returns.resample_prices() BEFORE computing correlations.
"""

import pandas as pd  # >> Importa pandas con il nome pd, per costruire la tabella del mercato.

from src.analytics._helpers import per_security  # >> Importa per_security da _helpers.py, che applica un calcolo a ogni titolo confrontandolo con una seconda serie.
from src.analytics.returns import simple_returns, total_return  # >> Importa da returns.py i rendimenti semplici e il rendimento totale.
from src.analytics.risk import volatility  # >> Importa la volatilità annualizzata da risk.py.


# ----------------------------------------------------------------------
# One security, one market
# ----------------------------------------------------------------------

def summary_stats(prices):  # >> FUNZIONE: calcola i numeri chiave di UNA serie di prezzi nel periodo e li restituisce come dizionario: primo e ultimo prezzo, rendimento totale, volatilità annualizzata, massimo e minimo con le loro date e numero di prezzi validi, con None per i valori non calcolabili; la chiamano equity.py e market_stats di questo file; nella dashboard sono i numeri della pagina del singolo titolo di equity e delle tabelle del mercato. HOW TO SAY IT: "summary_stats computes the key numbers of one price series over the period: first and last price, total return, volatility, and the highest and lowest price with their dates."
    """
    Key numbers of ONE price series (a Series) over the period, as a dict.
    Values that cannot be computed are None.

        first, last      first and last valid price
        total_return     last / first - 1 (decimal)
        volatility       annualized volatility of daily returns (decimal)
        high, high_date  highest price of the period and its date
        low, low_date    lowest price of the period and its date
        observations     number of valid prices
    """
    clean = prices.where(prices > 0).dropna()  # >> Tiene solo i prezzi positivi e senza valori mancanti: .where(prices > 0) mette NaN dove la condizione è falsa e .dropna() li toglie.
    result = {"first": None, "last": None, "total_return": None, "volatility": None,  # >> Il dizionario del risultato, con tutti i valori a None ...
              "high": None, "high_date": None, "low": None, "low_date": None,  # >> ... anche per massimo e minimo con le loro date, ...
              "observations": int(len(clean))}  # >> ... tranne il numero di prezzi validi.
    if clean.empty:  # >> Se non c'è nessun prezzo valido, ...
        return result  # >> ... il chiamante riceve il dizionario con i None.
    result.update(first=float(clean.iloc[0]), last=float(clean.iloc[-1]),  # >> .update con argomenti per nome riempie primo e ultimo prezzo, ...
                  high=float(clean.max()), high_date=clean.idxmax(),  # >> ... il prezzo massimo e la sua data (.idxmax() dà l'indice, cioè la data, del valore più alto), ...
                  low=float(clean.min()), low_date=clean.idxmin())  # >> ... e il minimo con la sua data.
    if len(clean) >= 2:  # >> Se ci sono almeno 2 prezzi, ...
        result["total_return"] = float(total_return(clean))  # >> ... calcola il rendimento totale.
    if len(clean) >= 3:                       # at least 2 returns for a standard deviation  # >> Se ci sono almeno 3 prezzi, come dice il commento degli autori almeno 2 rendimenti, il minimo per una deviazione standard, ...
        result["volatility"] = float(volatility(simple_returns(clean)))  # >> ... calcola la volatilità annualizzata dei rendimenti giornalieri.
    return result  # >> Il chiamante riceve il dizionario completo.


def market_stats(prices):  # >> FUNZIONE: calcola le statistiche di tutti i titoli di un mercato nel periodo e restituisce una coppia: una tabella con una riga per titolo (rendimento, volatilità, ultimo prezzo, numero di prezzi) ordinata dal miglior rendimento, e un riepilogo tra i titoli (quanti, media, mediana, dispersione, migliore e peggiore, quota di titoli positivi, volatilità media); tutto in decimali; la chiamano equity.py, _price_view.py, fixed_income.py, overview.markets_summary ed export.py; nella dashboard sono la vista "Whole market" e le statistiche di mercato. HOW TO SAY IT: "market_stats computes, for a whole market, one row per security and a summary across the securities: the mean and median return, their dispersion, the best and the worst, and the share of securities that went up."
    """
    Statistics of all the securities of a market over the period.

    prices: wide table (index = date, one column per symbol).
    Returns (table, summary):
      table    one row per symbol: symbol, total_return, volatility, last_price,
               observations; sorted by return (best first, missing values last)
      summary  across securities (dict): count, mean_return, median_return,
               std_return (dispersion), best / best_return, worst / worst_return,
               positive_share (share of securities with a positive return),
               mean_volatility. None when not computable.
    All returns and volatilities are decimals.
    """
    rows = []  # >> Lista vuota delle righe.
    for symbol in prices.columns:  # >> Ciclo su ogni simbolo, cioè ogni colonna dei prezzi.
        stats = summary_stats(prices[symbol])  # >> Calcola i numeri chiave del titolo con summary_stats.
        rows.append({"symbol": symbol, "total_return": stats["total_return"],  # >> Aggiunge una riga con simbolo e rendimento totale, ...
                     "volatility": stats["volatility"], "last_price": stats["last"],  # >> ... volatilità e ultimo prezzo, ...
                     "observations": stats["observations"]})  # >> ... e numero di prezzi.
    columns = ["symbol", "total_return", "volatility", "last_price", "observations"]  # >> L'elenco delle colonne della tabella, nell'ordine voluto.
    table = pd.DataFrame(rows, columns=columns)  # >> Crea la tabella dalla lista dei dizionari.
    numbers = ["total_return", "volatility", "last_price"]  # >> Le colonne numeriche, ...
    table[numbers] = table[numbers].astype(float)  # >> ... convertite in decimali, così i None diventano NaN e si possono ordinare e fare medie. L'istruzione seguente continua sulla riga 79 per la barra finale della riga 78.
    table = table.sort_values("total_return", ascending=False, na_position="last") \
                 .reset_index(drop=True)  # >> Seguito della riga 78: ordina la tabella dal miglior rendimento al peggiore con i mancanti in fondo, e .reset_index(drop=True) rinumera le righe da 0.

    valid = table.dropna(subset=["total_return"])  # >> Tiene solo i titoli con un rendimento, quelli che entrano nel riepilogo.
    summary = {"count": int(len(valid)), "mean_return": None, "median_return": None,  # >> Il dizionario del riepilogo: il numero di titoli validi e tutti gli altri valori a None, ...
               "std_return": None, "best": None, "best_return": None, "worst": None,  # >> ... dispersione, migliore e peggiore, ...
               "worst_return": None, "positive_share": None, "mean_volatility": None}  # >> ... quota dei positivi e volatilità media.
    if not valid.empty:  # >> Se c'è almeno un titolo valido, ...
        r = valid["total_return"]  # >> ... r sono i rendimenti dei titoli validi.
        summary.update(  # >> Riempie il riepilogo con .update: ...
            mean_return=float(r.mean()), median_return=float(r.median()),  # >> ... la media e la mediana dei rendimenti, ...
            std_return=float(r.std()) if len(r) >= 2 else None,  # >> ... la deviazione standard, cioè la dispersione, solo con almeno 2 titoli, ...
            best=valid.iloc[0]["symbol"], best_return=float(r.iloc[0]),  # >> ... il migliore, la prima riga perché la tabella è ordinata, con il suo rendimento, ...
            worst=valid.iloc[-1]["symbol"], worst_return=float(r.iloc[-1]),  # >> ... il peggiore, l'ultima riga, ...
            positive_share=float((r > 0).mean()),  # >> ... la quota di titoli con rendimento positivo: (r > 0) dà True/False e la media di valori True/False è la percentuale dei True, per esempio 0.6 = 60%, ...
            mean_volatility=float(valid["volatility"].mean())  # >> ... e la volatilità media, ...
            if valid["volatility"].notna().any() else None)  # >> ... ma solo se almeno un titolo ha una volatilità, altrimenti None.
    return table, summary  # >> Il chiamante riceve la tabella e il riepilogo.


def distribution_summary(values, percentiles=(0.05, 0.25, 0.5, 0.75, 0.95)):  # >> FUNZIONE: restituisce i percentili di un insieme di valori, per esempio i rendimenti di tutti i titoli di un mercato: come dice la docstring è il riassunto numerico di un istogramma, mentre l'istogramma vero lo disegna Plotly; di default i percentili 5%, 25%, 50% (la mediana), 75% e 95%; oggi la usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "distribution_summary returns the percentiles of a set of values, the numeric summary of a histogram."
    """
    Percentiles of a set of values (e.g. the returns of all the securities of a
    market): the numeric summary of a histogram. The histogram itself is drawn
    by Plotly in the interface.
    """
    return pd.Series(values).dropna().quantile(list(percentiles))  # >> Il chiamante riceve i percentili calcolati con .quantile sulla serie senza valori mancanti.


# ----------------------------------------------------------------------
# Correlations
# ----------------------------------------------------------------------

def correlation(returns, benchmark):  # >> FUNZIONE: calcola la correlazione tra ogni titolo e una seconda serie, per esempio l'indice, tra -1 e 1, usando solo le date presenti in entrambe, come dice la docstring; oggi la usano solo i test (le pagine usano compare.correlation per la mappa delle correlazioni); nella dashboard non si vede direttamente. HOW TO SAY IT: "correlation measures how two series move together, from minus one to plus one, using only their common dates."
    """Correlation with a second series, e.g. the benchmark (between -1 and 1).
    Only dates present in both series are used."""
    return per_security(returns, benchmark, lambda r, b: r.corr(b))  # >> Il chiamante riceve, tramite per_security, la correlazione r.corr(b) per ogni titolo; .corr di pandas allinea da solo le due serie per data.


def rolling_correlation(returns, benchmark, window=63):  # >> FUNZIONE: calcola la correlazione su una finestra mobile di window osservazioni (63 ≈ 3 mesi di dati giornalieri), per vedere, come spiega la docstring, come la relazione CAMBIA nel tempo, per esempio petrolio e azioni correlati in certi periodi e non in altri; oggi la usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "rolling_correlation computes the correlation over a moving window, to show how the relationship between two series changes over time."
    """
    Correlation computed on a moving window of `window` observations
    (for daily data: 63 ~ 3 months, 252 ~ 1 year).

    Shows how the relationship CHANGES over time: e.g. oil and equities can be
    correlated in some periods and uncorrelated in others.
    The first window-1 dates have no value (not enough data) and are dropped.
    """
    rolling = returns.rolling(window).corr(benchmark)  # >> .rolling(window).corr(benchmark) calcola per ogni data la correlazione delle ultime 63 osservazioni con l'indice.
    return rolling.iloc[window - 1:]  # >> Il chiamante riceve la serie senza i primi window - 1 valori, che non hanno abbastanza dati.


def correlation_matrix(returns):  # >> FUNZIONE: calcola la matrice delle correlazioni tra tutti i titoli, una tabella quadrata con 1 sulla diagonale (ogni titolo con se stesso); la chiama compare.correlation; nella dashboard sono i colori della mappa delle correlazioni. HOW TO SAY IT: "correlation_matrix returns the correlations between every pair of securities, a square table with ones on the diagonal."
    """Correlations between all securities (a square table, 1 on the diagonal)."""
    return returns.corr()  # >> Il chiamante riceve returns.corr(), che calcola la correlazione di Pearson di ogni coppia di colonne.
