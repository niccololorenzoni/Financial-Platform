"""
Seasonality: does a price tend to rise or fall in some months of the year?
Typical for commodities (e.g. natural gas in winter, crops around harvests).

PURE functions: prices in, numbers out (no database, no charts).
"""

import pandas as pd  # >> Importa pandas con il nome pd, per le serie dei prezzi e dei rendimenti mensili.

from src.analytics import returns  # >> Importa returns.py, per riusare il cambio di frequenza (da giornaliero a mensile) e i rendimenti semplici.

MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",  # >> Crea MONTH_NAMES, la lista delle abbreviazioni inglesi dei 12 mesi, usate come etichette dell'asse x del grafico della stagionalità; la lista continua sulla riga seguente.
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]  # >> Gli ultimi sei mesi, da luglio a dicembre.


def monthly_returns(prices):  # >> FUNZIONE: calcola il rendimento di ogni mese di calendario, ultimo prezzo del mese / ultimo prezzo del mese precedente - 1, togliendo il primo mese che non ha un precedente; con dati vuoti restituisce una Series vuota invece di un errore; la usano seasonality e years_per_month di questo file e commodities.py (per controllare che ci siano almeno 12 mesi); nella dashboard è la base del grafico della stagionalità. HOW TO SAY IT: "monthly_returns computes the return of each calendar month from the last price of each month. An empty input gives an empty series instead of an error."
    """
    Return of each calendar month: last price of the month / last price of
    the previous month - 1. The first month has no previous price and is dropped.
    Empty input (no prices, or no dates) gives an empty Series instead of an error.
    """
    if len(prices) == 0 or not isinstance(prices.index, pd.DatetimeIndex):  # >> Se non ci sono prezzi oppure l'indice non è fatto di date (un DatetimeIndex), ...
        # empty but with a date index, so seasonality() still gives 12 NaN months
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))  # >> ... il chiamante riceve una Series vuota ma con un indice di date vuoto; come dice il commento degli autori così seasonality() restituisce comunque 12 mesi NaN invece di andare in errore.
    month_end = returns.resample_prices(prices.dropna(), "M")  # >> Trasforma i prezzi giornalieri in prezzi di fine mese con resample_prices, frequenza "M".
    return returns.simple_returns(month_end).dropna()  # >> Il chiamante riceve i rendimenti mensili, calcolati con simple_returns sui prezzi di fine mese, senza valori mancanti.


def seasonality(prices):  # >> FUNZIONE: calcola il rendimento medio di ogni mese di calendario, in decimale (0.02 = 2%); per esempio il valore di "Jan" è la media dei rendimenti di gennaio di tutti gli anni nei dati; restituisce una Series con i 12 nomi dei mesi come indice, con NaN per un mese senza osservazioni; la chiama seasonality_content in commodities.py; nella dashboard è l'altezza delle barre del grafico "Seasonality". HOW TO SAY IT: "seasonality computes the average return of each calendar month over all the years in the data, for example the average of all the Januaries. It always returns twelve values, in calendar order."
    """
    Average return for each calendar month, as a DECIMAL (0.02 = 2%).

    Example: the value for "Jan" is the mean of the January returns of every
    year in the data. Returns a Series with the 12 month names as index;
    a month without any observation is NaN.
    """
    monthly = monthly_returns(prices)  # >> I rendimenti mensili.
    average = monthly.groupby(monthly.index.month).mean()  # >> Li raggruppa per numero del mese (monthly.index.month dà 1 per gennaio, 2 per febbraio...) con .groupby e calcola la media di ogni gruppo: per esempio tutti i gennaio insieme.
    # always 12 rows, in calendar order, even if some months are missing
    average = average.reindex(range(1, 13))  # >> Come dice il commento degli autori, con .reindex(range(1, 13)) ottiene sempre 12 righe in ordine da 1 a 12, anche se mancano dei mesi, che diventano NaN; range(1, 13) produce i numeri da 1 a 12.
    average.index = MONTH_NAMES  # >> Sostituisce i numeri dei mesi con i nomi, da "Jan" a "Dec".
    return average  # >> Il chiamante riceve le 12 medie mensili.


def years_per_month(prices):  # >> FUNZIONE: conta quante osservazioni, cioè quanti anni, ha ogni mese nella stagionalità; come dice la docstring serve ad avvisare l'utente quando le medie si basano su pochissimi anni; la chiama seasonality_content in commodities.py; nella dashboard è il numero di anni mostrato nel suggerimento delle barre. HOW TO SAY IT: "years_per_month counts how many years each monthly average is based on, so the chart can warn when the evidence is weak."
    """
    How many observations (years) each calendar month has in seasonality().
    Useful to warn the user when the averages rest on very few years.
    """
    monthly = monthly_returns(prices)  # >> I rendimenti mensili.
    counts = monthly.groupby(monthly.index.month).count().reindex(range(1, 13), fill_value=0)  # >> Raggruppa per mese, conta i rendimenti di ogni mese con .count() e porta il risultato a 12 righe, mettendo 0 (fill_value=0) per i mesi senza dati.
    counts.index = MONTH_NAMES  # >> Sostituisce i numeri dei mesi con i nomi.
    return counts  # >> Il chiamante riceve, per ogni mese, il numero di anni.
