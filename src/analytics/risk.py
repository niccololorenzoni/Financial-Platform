"""
Risk measures: HOW MUCH risk there is.
    - total risk:      volatility, rolling volatility
    - downside risk:   downside deviation, drawdown
    - tail risk:       Value at Risk (VaR), Expected Shortfall (ES)
    - relative risk:   beta, tracking error vs a benchmark

Risk-ADJUSTED performance (Sharpe, Sortino, ...) is in performance.py.
Correlations (dependence, not risk) are in stats.py.

All functions are PURE and work both with:
    - a Series    -> one security
    - a DataFrame -> many securities (one column per security)
The benchmark is always a Series (one security, e.g. the market index).
Returns are expected to be SIMPLE returns (see returns.simple_returns).
"""

import numpy as np  # >> Importa numpy con il nome np, la libreria dei calcoli numerici; qui serve soprattutto np.sqrt, la radice quadrata, usata per annualizzare la volatilità.
import pandas as pd  # >> Importa pandas con il nome pd: i rendimenti arrivano come Series (una colonna, un titolo) o DataFrame (una colonna per titolo), e le funzioni di questo file funzionano con entrambi, come dice la docstring.
from scipy import stats as scipy_stats    # named like this to avoid confusion with our stats.py  # >> Importa il modulo stats della libreria scipy, che contiene le distribuzioni statistiche (normale, t di Student) con le loro funzioni; come dice il commento degli autori, viene rinominato scipy_stats per non confonderlo con il nostro stats.py.

from src.analytics.returns import PERIODS_PER_YEAR, annual_to_period_rate  # >> Importa da returns.py PERIODS_PER_YEAR, il dizionario frequenza -> periodi in un anno (per esempio "D" -> 252 giorni di borsa), e annual_to_period_rate, che trasforma un tasso annuo nel tasso di un singolo periodo.
from src.analytics._helpers import by_column, per_security  # >> Importa da _helpers.py due funzioni di supporto: by_column applica un calcolo a una Series o a ogni colonna di un DataFrame, per_security fa lo stesso confrontando ogni titolo con un indice.


# ----------------------------------------------------------------------
# Volatility
# ----------------------------------------------------------------------

def volatility(returns, freq="D"):  # >> FUNZIONE: calcola la volatilità annualizzata, cioè la deviazione standard dei rendimenti moltiplicata per la radice dei periodi in un anno; come dice l'esempio della docstring, una deviazione standard giornaliera dell'1% dà circa 1% × √252 = 15,9% all'anno; freq="D" dice che i rendimenti sono giornalieri; la chiamano price_kpis in _price_view.py, equity.py, fixed_income.py, export.py e tracking_error di questo file; nella dashboard è il numero "Volatility (ann.)". HOW TO SAY IT: "volatility is the standard deviation of the returns, annualised by multiplying by the square root of the number of periods in a year. It measures how much the price moves in a typical year."
    """
    Annualized volatility:  standard deviation of returns * sqrt(periods per year).

    Example: daily std of 1% -> about 1% * sqrt(252) = 15.9% per year.
    """
    return returns.std() * np.sqrt(PERIODS_PER_YEAR[freq])  # >> Il chiamante riceve la volatilità annua: returns.std() è la deviazione standard dei rendimenti (quanto si allontanano dalla loro media) e PERIODS_PER_YEAR[freq] è 252 per i dati giornalieri; si moltiplica per la radice e non per 252 perché la varianza cresce con il tempo, quindi la deviazione standard cresce con la sua radice.


def rolling_volatility(returns, window=21, freq="D"):  # >> FUNZIONE: calcola la volatilità annualizzata su una finestra mobile di window osservazioni (per default 21, circa un mese), cioè per ogni giorno la volatilità degli ultimi 21 giorni; come dice la docstring i primi 20 giorni non hanno un valore e vengono tolti; la chiama risk_chart in _price_view.py; nella dashboard è il grafico "Rolling volatility" della sezione Risk. HOW TO SAY IT: "rolling_volatility computes the annualised volatility over a moving window, for example the last twenty-one days, day by day. It shows when the security was calm and when it was nervous."
    """
    Annualized volatility computed on a moving window of `window` observations.

    Typical daily windows: 21 (~1 month), 63 (~3 months), 252 (~1 year).
    The first window-1 dates have no value (not enough data yet) and are dropped.
    """
    rolling = returns.rolling(window).std() * np.sqrt(PERIODS_PER_YEAR[freq])  # >> returns.rolling(window) crea una finestra mobile di 21 osservazioni, .std() ne calcola la deviazione standard giorno per giorno, e la moltiplicazione per √252 la annualizza.
    return rolling.iloc[window - 1:]  # >> Il chiamante riceve la serie senza i primi window - 1 giorni: .iloc[20:] prende gli elementi dal ventunesimo in poi, perché prima la finestra non è piena e il valore sarebbe NaN.


# ----------------------------------------------------------------------
# Downside risk
# ----------------------------------------------------------------------

def downside_deviation(returns, mar=0.0, freq="D"):  # >> FUNZIONE: calcola la "downside deviation", la volatilità annualizzata dei SOLI rendimenti negativi, cioè sotto un rendimento minimo accettabile mar (annuo, per esempio 0.03 per il 3%); i rendimenti buoni contano zero; come dice la docstring la usa lo Sortino ratio in performance.py; nella dashboard oggi non si vede, perché sortino_ratio è usato solo dai test. HOW TO SAY IT: "downside_deviation measures only the bad volatility: the returns below a minimum acceptable return. Good surprises do not count, which is why the Sortino ratio uses it instead of the total volatility."
    """
    Annualized volatility of the BAD returns only: returns below a minimum
    acceptable return (mar, ANNUAL, e.g. 0.03 for 3%). Good returns count as 0.
    Used by the Sortino ratio (performance.py).
    """
    mar_per_period = annual_to_period_rate(mar, freq)        # annual -> per period  # >> Trasforma il rendimento minimo annuo nel rendimento di un singolo giorno, come dice il commento degli autori, perché va confrontato con rendimenti giornalieri.
    shortfall = (returns - mar_per_period).clip(upper=0)     # keep only the bad part  # >> Sottrae il minimo da ogni rendimento e con .clip(upper=0) tiene solo la parte negativa, mettendo a zero quelle positive: come dice il commento degli autori, si tiene solo la parte "cattiva".
    return np.sqrt((shortfall ** 2).mean()) * np.sqrt(PERIODS_PER_YEAR[freq])  # >> Il chiamante riceve la radice della media dei quadrati delle mancanze (come una deviazione standard calcolata rispetto a zero), annualizzata con √252; ** 2 è l'elevamento al quadrato.


# ----------------------------------------------------------------------
# Drawdown (works on PRICES, not returns)
# ----------------------------------------------------------------------

def drawdown(prices):  # >> FUNZIONE: calcola il drawdown a ogni data, cioè quanto il prezzo è sotto il massimo raggiunto fino a quel giorno; come dice la docstring 0 vuol dire un nuovo massimo e -0.20 vuol dire 20% sotto il massimo precedente; lavora sui PREZZI e non sui rendimenti; la chiamano risk_chart in _price_view.py, max_drawdown di questo file ed export.py; nella dashboard è il grafico rosso "Drawdown" della sezione Risk. HOW TO SAY IT: "drawdown shows, for every date, how far the price is below the highest price reached so far. It is zero at a new high and negative during a fall."
    """
    Drawdown at each date: loss from the highest price reached so far.

    0 = at a new high; -0.20 = 20% below the previous peak.
    """
    running_peak = prices.cummax()           # highest price up to each date  # >> .cummax() è il "massimo cumulato": per ogni data il prezzo più alto visto fino a quel giorno, come dice il commento degli autori; per esempio i prezzi 10, 12, 11, 13 danno 10, 12, 12, 13.
    return prices / running_peak - 1  # >> Il chiamante riceve, per ogni data, il prezzo diviso il massimo fino a quel giorno, meno 1; nell'esempio 11 / 12 - 1 = -0.083, cioè l'8,3% sotto il massimo.


def max_drawdown(prices):  # >> FUNZIONE: restituisce il peggior drawdown di tutto il periodo, un numero negativo come -0.35, la perdita massima subita da chi avesse comprato nel momento peggiore; la chiamano price_kpis in _price_view.py, _common.py, equity.py, _compare.py, performance.py e compare.py; nella dashboard è il riquadro "Max drawdown". HOW TO SAY IT: "max_drawdown is the worst drawdown of the period: the largest loss from a peak to a following low."
    """Worst drawdown over the whole period (a negative number, e.g. -0.35)."""
    return drawdown(prices).min()  # >> Il chiamante riceve il valore minimo, cioè il più negativo, della serie dei drawdown.


# ----------------------------------------------------------------------
# Tail risk: Value at Risk and Expected Shortfall
# ----------------------------------------------------------------------
# Both are reported as POSITIVE numbers = size of the loss over ONE period
# (one day for daily returns). Example: VaR 95% = 0.025 means
# "on 95% of days we lose less than 2.5%".
#
# Three methods:
#   "historical" -> uses the real past returns, no assumption on the distribution
#   "normal"     -> assumes returns are normally distributed
#   "t"          -> assumes a Student's t distribution: fatter tails than the
#                   normal, closer to real market returns

METHODS = ("historical", "normal", "t")  # >> Crea METHODS, la tupla dei tre metodi di calcolo di VaR ed Expected Shortfall spiegati nel commento degli autori sopra: storico, normale e t di Student; serve per i messaggi di errore.


def value_at_risk(returns, confidence=0.95, method="historical"):  # >> FUNZIONE: calcola il Value at Risk, la perdita che NON viene superata con la confidenza data, per esempio con il 95% il VaR 0.025 vuol dire "nel 95% dei giorni si perde meno del 2,5%"; method sceglie tra i tre metodi; funziona con un titolo o con molti; oggi lo usano solo i test, è pronto per una pagina del rischio; nella dashboard non si vede. HOW TO SAY IT: "value_at_risk is the loss that is not exceeded with a given confidence, for example ninety-five percent. It can be computed from the real past returns, or assuming a normal or a Student t distribution, which has fatter tails."
    """
    Value at Risk: the loss that is NOT exceeded with the given confidence.
    """
    alpha = 1 - confidence                                   # e.g. 5% worst cases  # >> alpha è la parte dei casi peggiori: con confidenza 0.95, alpha = 0.05, cioè il 5% dei giorni peggiori, come dice il commento degli autori.

    def one_var(r):  # >> FUNZIONE: definita dentro value_at_risk, calcola il VaR di UN solo titolo con il metodo scelto e restituisce un numero positivo; la chiama by_column, una volta per ogni titolo; nella dashboard non si vede. HOW TO SAY IT: "one_var computes the value at risk of a single series with the chosen method."
        if method == "historical":  # >> Metodo storico: ...
            return -r.quantile(alpha)  # >> ... il VaR è il quantile al 5% dei rendimenti veri, cioè il valore sotto cui sta il 5% dei giorni peggiori; .quantile(0.05) lo trova; il segno meno lo rende positivo, perché il VaR si esprime come dimensione della perdita.
        if method == "normal":  # >> Metodo normale: ...
            return -scipy_stats.norm.ppf(alpha, loc=r.mean(), scale=r.std())  # >> ... si suppone che i rendimenti seguano una curva normale con la loro media e deviazione standard, e norm.ppf(alpha, ...) dà il punto di quella curva sotto cui sta il 5% dei casi (ppf è l'inverso della funzione di ripartizione).
        if method == "t":  # >> Metodo t di Student: ...
            df, loc, scale = scipy_stats.t.fit(r)                  # estimate the t distribution  # >> ... t.fit stima dai dati i tre parametri della distribuzione t: i gradi di libertà df (più sono bassi, più le code sono "grasse", cioè gli eventi estremi più frequenti), la posizione e la scala; come dice il commento degli autori, si stima la distribuzione.
            return -scipy_stats.t.ppf(alpha, df, loc=loc, scale=scale)  # >> Il VaR è il punto al 5% di quella distribuzione t, con il segno cambiato.
        raise ValueError(f"method must be one of {METHODS}, not {method!r}")  # >> Se il metodo non è nessuno dei tre, solleva un ValueError con l'elenco dei metodi validi.

    return by_column(returns, one_var)  # >> Il chiamante riceve il VaR: by_column applica one_var alla Series, oppure a ogni colonna del DataFrame restituendo un valore per titolo.


def expected_shortfall(returns, confidence=0.95, method="historical"):  # >> FUNZIONE: calcola l'Expected Shortfall (detto anche CVaR), la perdita MEDIA nei casi peggiori, oltre il VaR: come dice la docstring è sempre maggiore o uguale al VaR e dice quanto sono brutti i giorni brutti; stessi tre metodi; oggi lo usano solo i test; nella dashboard non si vede. HOW TO SAY IT: "expected_shortfall is the average loss on the worst days, beyond the value at risk. It answers the question: when things go badly, how badly do they go on average?"
    """
    Expected Shortfall (also called CVaR): the AVERAGE loss in the worst cases,
    i.e. beyond the VaR. Always >= VaR: it tells how bad the bad days are.
    """
    alpha = 1 - confidence  # >> alpha = 1 - confidenza, per esempio 0.05.

    def one_es(r):  # >> FUNZIONE: definita dentro expected_shortfall, calcola l'ES di un solo titolo con il metodo scelto; la chiama by_column; nella dashboard non si vede. HOW TO SAY IT: "one_es computes the expected shortfall of a single series with the chosen method."
        if method == "historical":  # >> Metodo storico: ...
            worst = r[r <= r.quantile(alpha)]  # >> ... prende i rendimenti uguali o peggiori del quantile al 5%, cioè i giorni peggiori, filtrando la serie con una condizione.
            return -worst.mean()  # >> ... e restituisce la loro media con il segno cambiato.
        if method == "normal":  # >> Metodo normale: ...
            z = scipy_stats.norm.ppf(alpha)  # >> ... z è il punto della normale standard (media 0, deviazione 1) al 5%, circa -1,645.
            return -(r.mean() - r.std() * scipy_stats.norm.pdf(z) / alpha)  # >> Formula chiusa della perdita media nella coda di una normale: media meno deviazione standard per la densità in z (norm.pdf) divisa per alpha; il segno meno la rende positiva.
        if method == "t":  # >> Metodo t di Student: ...
            df, loc, scale = scipy_stats.t.fit(r)  # >> ... stima i parametri della t dai dati.
            q = scipy_stats.t.ppf(alpha, df)                       # quantile of the standard t  # >> q è il quantile al 5% della t "standard", senza posizione e scala, come dice il commento degli autori.
            tail_mean = -(df + q ** 2) / (df - 1) * scipy_stats.t.pdf(q, df) / alpha  # >> Formula chiusa della media della coda di una t standard, che usa i gradi di libertà, il quantile e la densità t.pdf.
            return -(loc + scale * tail_mean)  # >> Riporta la media della coda alla scala vera dei dati (posizione + scala × media della coda) e cambia il segno.
        raise ValueError(f"method must be one of {METHODS}, not {method!r}")  # >> Metodo sconosciuto: ValueError.

    return by_column(returns, one_es)  # >> Il chiamante riceve l'ES, un valore o uno per titolo, tramite by_column.


# ----------------------------------------------------------------------
# Relative risk vs a benchmark
# ----------------------------------------------------------------------

def beta(returns, benchmark):  # >> FUNZIONE: calcola il beta di un titolo rispetto a un indice, cioè covarianza(titolo, indice) / varianza(indice); come dice la docstring 1 vuol dire che si muove come il mercato, 0.6 che è difensivo, 1.4 che è aggressivo; la chiamano equity.py e _compare.py; nella dashboard è il numero "Beta" nelle tabelle di confronto con l'indice. HOW TO SAY IT: "beta measures how much a security moves with its benchmark: the covariance with the benchmark divided by the benchmark's variance. A beta of one moves like the market, above one amplifies it, below one is defensive."
    """
    Beta vs the benchmark:  cov(security, benchmark) / var(benchmark)

    1 = moves like the market; 0.6 = defensive; 1.4 = aggressive.
    """
    def one_beta(r, b):  # >> FUNZIONE: definita dentro beta, calcola il beta di un solo titolo r rispetto all'indice b; la chiama per_security; nella dashboard non si vede direttamente. HOW TO SAY IT: "one_beta aligns the two series on their common dates and divides their covariance by the variance of the benchmark."
        both = pd.concat([r, b], axis=1).dropna()    # keep only dates where both exist  # >> pd.concat([r, b], axis=1) affianca le due serie come colonne di una tabella allineandole per data, e .dropna() toglie le date in cui manca uno dei due, come dice il commento degli autori; senza, borse con festività diverse darebbero valori mancanti.
        sec, bench = both.iloc[:, 0], both.iloc[:, 1]  # >> Separa di nuovo le due colonne: .iloc[:, 0] è la prima colonna (il titolo), .iloc[:, 1] la seconda (l'indice).
        return sec.cov(bench) / bench.var()  # >> per_security riceve la covarianza tra titolo e indice divisa per la varianza dell'indice: quanto il titolo si muove per ogni 1% dell'indice.

    return per_security(returns, benchmark, one_beta)  # >> Il chiamante riceve il beta, uno solo o uno per titolo, tramite per_security.


def tracking_error(returns, benchmark, freq="D"):  # >> FUNZIONE: calcola il tracking error, la volatilità annualizzata della differenza tra i rendimenti del titolo e quelli dell'indice; come dice la docstring 0 vuol dire identico all'indice; la chiamano _compare.py, performance.py e compare.py; nella dashboard è il numero "Tracking error" nel confronto con l'indice. HOW TO SAY IT: "tracking_error is the annualised volatility of the difference between the returns of the security and those of its benchmark. A fund that copies an index perfectly has a tracking error of zero."
    """
    Tracking error: annualized volatility of the difference between the
    security's returns and the benchmark's returns. 0 = identical to the benchmark.
    """
    if isinstance(returns, pd.Series):  # >> Se i rendimenti sono una sola Series, ...
        active = returns - benchmark  # >> ... la differenza giorno per giorno è una semplice sottrazione, chiamata rendimento "attivo".
    else:  # >> Altrimenti, con un DataFrame di più titoli, ...
        active = returns.sub(benchmark, axis=0)       # subtract benchmark from every column  # >> ... .sub(benchmark, axis=0) sottrae l'indice da ogni colonna, allineando per data (axis=0 vuol dire lungo le righe), come dice il commento degli autori.
    return volatility(active.dropna(), freq)  # >> Il chiamante riceve la volatilità annualizzata dei rendimenti attivi, senza i giorni mancanti.
