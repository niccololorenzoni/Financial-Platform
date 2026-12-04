"""
Dividends: dividends of the last 12 months, payment frequency, dividend yield,
yearly totals and their growth (section 2.3 C of the assignment).

Input: `dividends` = a Series of amounts per share, index = payment (ex) dates,
as in the "amount" column returned by data/service.py.
`as_of` = the date the measures refer to: pass the LAST DATE OF THE PRICES in the
database (not today), so that the numbers match the rest of the page.
Pure functions; results are decimals (0.04 = 4%).
"""

import numpy as np  # >> Importa numpy con il nome np, per np.nan, il valore mancante.
import pandas as pd  # >> Importa pandas con il nome pd, per le date e le serie dei dividendi.

# number of payments in 12 months -> name of the frequency
FREQUENCY_LABELS = {1: "annual", 2: "semi-annual", 4: "quarterly", 12: "monthly"}  # >> Crea FREQUENCY_LABELS, il dizionario che, come dice il commento degli autori, traduce il numero di pagamenti in 12 mesi nel nome della frequenza: 1 annuale, 2 semestrale, 4 trimestrale, 12 mensile.


def _last_12_months(dividends, as_of=None):  # >> FUNZIONE: interna, restituisce i dividendi pagati nei 12 mesi fino ad as_of (di default l'ultimo dividendo); la usano trailing_dividends e payment_frequency; nella dashboard non si vede direttamente. HOW TO SAY IT: "_last_12_months keeps only the dividends paid in the twelve months up to the reference date."
    """Internal: dividends paid in the 12 months up to `as_of` (default: last dividend)."""
    if dividends.empty:  # >> Se non ci sono dividendi, ...
        return dividends  # >> ... il chiamante riceve la serie vuota.
    as_of = pd.Timestamp(as_of) if as_of is not None else dividends.index[-1]  # >> La data di riferimento: quella passata, convertita in data, oppure la data dell'ultimo dividendo; come dice la docstring del file, le pagine passano l'ultima data dei prezzi, non oggi, così i numeri sono coerenti con il resto della pagina.
    window = (dividends.index > as_of - pd.Timedelta(days=365)) & (dividends.index <= as_of)  # >> Una maschera True/False: date dopo "riferimento meno 365 giorni" E (&) fino alla data di riferimento.
    return dividends[window]  # >> Il chiamante riceve i soli dividendi della finestra.


def trailing_dividends(dividends, as_of=None):  # >> FUNZIONE: restituisce il totale dei dividendi per azione pagati negli ultimi 12 mesi; la usano trailing_yield e dividend_summary; nella dashboard è la riga "dividendi ultimi 12 mesi" della tabella dei dividendi. HOW TO SAY IT: "trailing_dividends is the total dividend per share paid in the last twelve months."
    """Total dividend per share paid in the last 12 months."""
    return float(_last_12_months(dividends, as_of).sum())  # >> Il chiamante riceve la somma dei dividendi della finestra come float.


def payment_frequency(dividends, as_of=None):  # >> FUNZIONE: restituisce il numero di pagamenti negli ultimi 12 mesi e il nome della frequenza, per esempio (4, "quarterly"), oppure None se il numero non è tra quelli conosciuti; la usa dividend_summary; nella dashboard è la frequenza mostrata nella tabella dei dividendi. HOW TO SAY IT: "payment_frequency counts the payments of the last twelve months and gives the frequency a name, for example quarterly."
    """
    (number of payments in the last 12 months, name of the frequency or None).
    Example: (4, "quarterly").
    """
    count = int(len(_last_12_months(dividends, as_of)))  # >> Il numero di dividendi negli ultimi 12 mesi.
    return count, FREQUENCY_LABELS.get(count)  # >> Il chiamante riceve il numero e il nome della frequenza; .get restituisce None se il numero è insolito, per esempio 3.


def trailing_yield(dividends, price, as_of=None):  # >> FUNZIONE: calcola il rendimento da dividendo, dividendi degli ultimi 12 mesi diviso il prezzo, oppure NaN senza dati; la usano equity.py, fixed_income.py e dividend_summary; nella dashboard è il "Dividend yield" delle tabelle. HOW TO SAY IT: "trailing_yield is the dividend yield: the dividends of the last twelve months divided by the price."
    """Dividend yield: dividends of the last 12 months / price. NaN without data."""
    total = trailing_dividends(dividends, as_of)  # >> Il totale dei dividendi degli ultimi 12 mesi.
    if not price or price != price or total == 0:          # no price, NaN, or no dividends  # >> Se manca il prezzo, il prezzo è NaN (price != price è vero solo per NaN) oppure non ci sono dividendi, come dice il commento degli autori, ...
        return np.nan  # >> ... il chiamante riceve NaN, che la pagina mostra come "n/a".
    return total / price  # >> Il chiamante riceve il rendimento in decimale, per esempio 0.47 / 14.20 = 0.033, cioè 3,3%.


def annual_dividends(dividends):  # >> FUNZIONE: restituisce il totale dei dividendi per azione di ogni anno di calendario, cioè l'andamento dei dividendi; come avverte la docstring l'anno in corso di solito è incompleto; la usa dividend_growth; oggi nessuna pagina la mostra. HOW TO SAY IT: "annual_dividends sums the dividends of each calendar year, to show the trend; the current year is usually incomplete."
    """Total dividend per share for every calendar year (the dividend trend).
    Careful: the current year is usually incomplete (not all payments made yet)."""
    if dividends.empty:  # >> Se non ci sono dividendi, ...
        return dividends  # >> ... il chiamante riceve la serie vuota.
    totals = dividends.groupby(dividends.index.year).sum()  # >> Raggruppa i dividendi per anno (index.year) e li somma.
    totals.index.name = "year"  # >> Dà il nome "year" all'indice.
    return totals  # >> Il chiamante riceve i totali per anno.


def dividend_growth(dividends):  # >> FUNZIONE: calcola la crescita del totale annuo rispetto all'anno prima, in decimale; come avverte la docstring l'ultimo valore confronta un anno incompleto; oggi la usano solo i test. HOW TO SAY IT: "dividend_growth is the yearly growth of the total dividend, compared with the previous year."
    """Growth of the yearly total vs the previous year (decimal), from annual_dividends().
    The last value compares an incomplete year if the current year is not finished."""
    return annual_dividends(dividends).pct_change().iloc[1:]  # >> Il chiamante riceve .pct_change(), la variazione percentuale tra ogni anno e il precedente, senza il primo anno, che non ha un precedente.

""" .iloc serve a prendere elementi di una Series o di un DataFrame in base alla loro posizione (0, 1, 2…), come faresti con una lista Python. 
Il nome viene da integer location, cioè posizione intera."""

def dividend_summary(dividends, price=None, as_of=None):  # >> FUNZIONE: restituisce tutti i numeri chiave dei dividendi di un titolo come dizionario: ultimo dividendo e sua data, totale degli ultimi 12 mesi, numero di pagamenti e frequenza, rendimento da dividendo; None quando mancano; la chiamano equity.py e fixed_income.py; nella dashboard è la tabella dei dividendi della pagina del titolo. HOW TO SAY IT: "dividend_summary returns every key number of the dividends of a security: the last payment, the total of the last twelve months, the frequency and the dividend yield."
    """
    All the key numbers of the dividends of a security, as a dict (None when missing):
        last_amount, last_date       last dividend per share and its date
        trailing_total               dividends of the last 12 months
        payments, frequency          number of payments in 12 months and its name
        trailing_yield               trailing_total / price (decimal)
    """
    if dividends.empty:  # >> Se non ci sono dividendi, ...
        return {"last_amount": None, "last_date": None, "trailing_total": None,  # >> ... il chiamante riceve un dizionario con tutti i valori vuoti, ...
                "payments": 0, "frequency": None, "trailing_yield": None}  # >> ... con 0 pagamenti.
    payments, frequency = payment_frequency(dividends, as_of)  # >> Calcola numero di pagamenti e frequenza.
    dividend_yield = trailing_yield(dividends, price, as_of)  # >> Calcola il rendimento da dividendo.
    return {  # >> Il chiamante riceve il dizionario con: ...
        "last_amount": float(dividends.iloc[-1]),  # >> ... l'importo dell'ultimo dividendo, ...
        "last_date": dividends.index[-1],  # >> ... la sua data, ...
        "trailing_total": trailing_dividends(dividends, as_of),  # >> ... il totale degli ultimi 12 mesi, ...
        "payments": payments,  # >> ... il numero di pagamenti, ...
        "frequency": frequency,  # >> ... il nome della frequenza, ...
        "trailing_yield": None if dividend_yield != dividend_yield else float(dividend_yield),  # >> ... e il rendimento da dividendo, None se è NaN (dividend_yield != dividend_yield è vero solo per NaN), altrimenti float.
    }







""" dividends.py calcola i numeri sui dividendi di un titolo (sezione 2.3 C del compito). Lo usano equity.py (azioni) e fixed_income.py (obbligazioni ed ETF), 
dove viene importato col nome dividend_analytics.

Gli input
dividends è una Series con gli importi per azione, indicizzata per data di pagamento (la colonna amount di data/service.py).
as_of è la data a cui si riferiscono i calcoli. Va passata l'ultima data dei prezzi nel database, non la data di oggi, così i numeri sono coerenti con il resto della pagina.
Come gli altri file di analytics, contiene solo funzioni pure e restituisce decimali (0.04 = 4%).


Funzione	Cosa calcola	Esempio
_last_12_months (interna)	Seleziona i dividendi degli ultimi 365 giorni fino ad as_of. Se as_of manca, usa la data dell'ultimo dividendo. Le funzioni sotto la usano tutte.

trailing_dividends	Somma dei dividendi degli ultimi 12 mesi	3.80 $

payment_frequency	Quante volte ha pagato in 12 mesi, con il nome della frequenza	(4, "quarterly")

trailing_yield	Dividend yield = dividendi 12 mesi / prezzo. È NaN se manca il prezzo o se non ci sono dividendi.	0.025 = 2,5%

annual_dividends	Totale per anno solare, cioè l'andamento nel tempo	2022: 3.5, 2023: 3.7

dividend_growth	Crescita % del totale annuo rispetto all'anno prima	2023: +0.057

dividend_summary	Raccoglie tutto in un dizionario per la pagina: ultimo dividendo e data, totale 12 mesi, numero di pagamenti, frequenza, yield. Usa None dove manca il dato.	—
"""