"""
Comparison between securities: same dates, base 100, correlation, beta,
tracking error and a summary table with one row per security.

All functions are PURE: they receive prices (or returns) and give back numbers
or tables. They never read the database and never draw charts.
The existing functions of returns.py, risk.py, performance.py and stats.py are
reused: nothing is computed twice.
"""

import pandas as pd  # >> Importa pandas con il nome pd, per costruire e allineare le tabelle dei prezzi di più titoli.

from src.analytics import performance, returns, risk, stats  # >> Importa quattro moduli di calcolo del pacchetto analytics: performance (Sharpe), returns (rendimenti), risk (volatilità, beta, tracking error) e stats (correlazioni); come dice la docstring, si riusano le funzioni esistenti e niente viene calcolato due volte.


def align_prices(prices_by_name):  # >> FUNZIONE: mette più serie di prezzi sulle STESSE date, così si possono confrontare; riceve un dizionario nome -> serie e restituisce una tabella con una colonna per nome, vuota se non ci sono date in comune; la chiamano commodities.py e _compare.py; nella dashboard è il primo passo di tutti i grafici e le tabelle di confronto. HOW TO SAY IT: "align_prices puts several price series on the same dates. A missing day, for example a holiday on one exchange, keeps the last known price, and the first days where one series has not started yet are dropped."
    """
    Put several price series on the SAME dates, so they can be compared.

    prices_by_name: {name: Series of prices indexed by date}.
    Steps: concat (one column per name) -> ffill (a missing day, e.g. a holiday
    on one exchange, keeps the last known price) -> dropna (drop the first days
    where at least one series has not started yet).
    Returns a DataFrame (empty if there are no common dates).
    """
    if not prices_by_name:  # >> Se il dizionario è vuoto, ...
        return pd.DataFrame()  # >> ... il chiamante riceve una tabella vuota.
    table = pd.concat(prices_by_name, axis=1).sort_index()  # >> pd.concat(dizionario, axis=1) affianca le serie come colonne di una sola tabella, con i nomi del dizionario come intestazioni e tutte le date di tutte le serie come righe; .sort_index() mette le date in ordine.
    return table.ffill().dropna()  # >> Il chiamante riceve la tabella dopo due passaggi, come spiega la docstring: .ffill() ("forward fill") riempie un giorno mancante con l'ultimo prezzo noto, per esempio una festività in una sola borsa, e .dropna() toglie i primi giorni in cui almeno una serie non è ancora iniziata.


def rebase(prices):  # >> FUNZIONE: riporta i prezzi a base 100 alla prima data, 100 × P(t) / P(0); come dice la docstring ogni linea parte da 100, così titoli con prezzi molto diversi (oro a 3000 e rame a 5) si possono disegnare sullo stesso grafico; la chiama _rebased_figure in _compare.py; nella dashboard sono i grafici "base 100". HOW TO SAY IT: "rebase sets every series to one hundred on the first date, so securities with very different prices can be compared on the same chart."
    """
    Rebase prices to 100 on the first date:  100 * P_t / P_0.

    Every line starts from 100, so securities with very different prices
    (e.g. gold at 3000 and copper at 5) can be drawn on the same chart.
    """
    if len(prices) == 0:  # >> Se non ci sono prezzi, ...
        return prices  # >> ... il chiamante riceve la serie vuota così com'è, perché .iloc[0] su una serie vuota darebbe errore.
    return prices / prices.iloc[0] * 100  # >> Il chiamante riceve ogni prezzo diviso il primo, moltiplicato per 100: se il valore arriva a 120 vuol dire +20% dall'inizio.


def correlation(prices):  # >> FUNZIONE: calcola la matrice di correlazione dei RENDIMENTI GIORNALIERI delle colonne, con valori tra -1 e 1; come spiega la docstring si usano i rendimenti e non i prezzi, perché due prezzi che salgono entrambi nel tempo sembrano sempre correlati anche quando i loro movimenti giornalieri non c'entrano niente; la chiamano commodities.py e _compare.py; nella dashboard è la mappa a colori delle correlazioni. HOW TO SAY IT: "correlation computes the correlation matrix of the daily returns, not of the prices. Two prices that both rise over time always look correlated, so only the returns tell whether they really move together."
    """
    Correlation matrix of the DAILY RETURNS of the columns (between -1 and 1).

    Returns, not prices, are used: two prices that both go up over time always
    look correlated, even when their daily moves are unrelated.
    """
    return stats.correlation_matrix(returns.simple_returns(prices))  # >> Il chiamante riceve la matrice: prima si calcolano i rendimenti semplici di ogni colonna, poi stats.correlation_matrix calcola la correlazione di ogni coppia; 1 vuol dire che si muovono insieme, -1 in direzioni opposte, 0 indipendenti.


def beta(prices, benchmark_prices):  # >> FUNZIONE: calcola il beta di un titolo rispetto a un indice partendo dai loro prezzi, come dice la docstring; la chiama _compare.py; nella dashboard è il "Beta" della tabella di confronto con l'indice. HOW TO SAY IT: "beta computes the beta of a security against a benchmark, starting from the prices and reusing risk.beta."
    """Beta of a security vs a benchmark, from their prices (see risk.beta)."""
    return risk.beta(returns.simple_returns(prices), returns.simple_returns(benchmark_prices))  # >> Il chiamante riceve il beta calcolato da risk.beta sui rendimenti semplici del titolo e dell'indice.


def tracking_error(prices, benchmark_prices):  # >> FUNZIONE: calcola il tracking error annualizzato IN PERCENTUALE (4.2 vuol dire 4,2%), cioè la volatilità della differenza giornaliera tra i rendimenti del titolo e dell'indice; risk.tracking_error lo dà in decimale, qui viene moltiplicato per 100; la chiama _compare.py; nella dashboard è il "Tracking error" del confronto. HOW TO SAY IT: "tracking_error returns, in percent, how much the security deviates from its benchmark over a year."
    """
    Annualised tracking error, IN PERCENT (e.g. 4.2 means 4.2%).

    It is the volatility of the daily difference between the returns of the
    security and of the benchmark (see risk.tracking_error, which gives a decimal).
    """
    decimal = risk.tracking_error(returns.simple_returns(prices),  # >> Calcola il tracking error in decimale con risk.tracking_error sui rendimenti del titolo ...
                                  returns.simple_returns(benchmark_prices))  # >> ... e su quelli dell'indice.
    return decimal * 100  # >> Il chiamante riceve il valore in percentuale, moltiplicato per 100.


def summary_table(prices, rf=0.0):  # >> FUNZIONE: costruisce una tabella con una riga per titolo (colonna di prices) e quattro numeri: rendimento nel periodo, volatilità annualizzata, massimo drawdown e Sharpe ratio, tutti in decimale; rf è il tasso senza rischio annuo per lo Sharpe; la chiama _summary_rows in _compare.py; nella dashboard è la tabella di riepilogo della sezione di confronto. HOW TO SAY IT: "summary_table builds one row per security with its return, volatility, maximum drawdown and Sharpe ratio, reusing the functions of returns, risk and performance."
    """
    One row per security (column of `prices`) with: return over the period,
    annualised volatility, max drawdown and Sharpe ratio. All DECIMALS
    (Sharpe is a plain number). rf = annual risk-free rate for the Sharpe ratio.
    """
    daily = returns.simple_returns(prices)  # >> I rendimenti giornalieri di tutte le colonne, calcolati una volta sola e riusati sotto.
    return pd.DataFrame({  # >> Il chiamante riceve un DataFrame costruito da un dizionario colonna -> Series: ogni Series ha un valore per titolo, e pandas le allinea per nome del titolo.
        "return": returns.total_return(prices),  # >> La colonna "return", il rendimento totale di ogni titolo.
        "volatility": risk.volatility(daily),  # >> La colonna "volatility", la volatilità annualizzata.
        "max_drawdown": risk.max_drawdown(prices),  # >> La colonna "max_drawdown", la perdita massima dal picco.
        "sharpe": performance.sharpe_ratio(daily, rf),  # >> La colonna "sharpe", lo Sharpe ratio: rendimento in eccesso rispetto al tasso senza rischio, per unità di volatilità.
    })












"""Perché esiste, se c'è già risk.py
Le funzioni di risk.py e stats.py lavorano sui rendimenti. 
La sezione di confronto, invece, parte dai prezzi. compare.py fa da ponte: 
converte i prezzi in rendimenti (returns.simple_returns), chiama la funzione già esistente e, quando serve, adatta il risultato, come la percentuale del tracking error.

Una cosa da notare
Le unità non sono uniformi. 
tracking_error restituisce una percentuale (4.2 = 4,2%), 
mentre summary_table restituisce decimali (0.042 = 4,2%). 
Quando li mostri nella dashboard, formattali in modo diverso."""