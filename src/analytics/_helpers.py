"""
Internal helpers shared by the analytics modules (the leading underscore in
the file name means: not meant to be used outside analytics/).

They let every function work the same way with:
    - a Series    -> one security
    - a DataFrame -> many securities (the function is applied to every column)
"""

import pandas as pd  # >> Importa pandas con il nome pd, per controllare se i dati sono una Series (un titolo) o un DataFrame (molti titoli).


def by_column(data, func):  # >> FUNZIONE: applica una funzione func a una Series, oppure a ogni colonna di un DataFrame, togliendo prima i valori mancanti; è il trucco che fa funzionare le funzioni di analytics sia con un titolo sia con molti; la usano risk.py (VaR, Expected Shortfall) e returns.py (total_return, absolute_change); nella dashboard non si vede. HOW TO SAY IT: "by_column applies a function to one series, or to every column of a table, after dropping the missing values. Thanks to it, every analytics function works with one security or with many."
    """Apply func(series) to one Series, or to every column of a DataFrame.
    Missing values are dropped before calling func."""
    if isinstance(data, pd.Series):  # >> isinstance(data, pd.Series) controlla se i dati sono una Series; ...
        return func(data.dropna())  # >> ... in quel caso il chiamante riceve direttamente il risultato di func sulla serie senza valori mancanti, per esempio un numero.
    return data.apply(lambda column: func(column.dropna()))  # >> Altrimenti, con un DataFrame, .apply chiama la funzione su ogni colonna; la lambda (una funzione anonima di una riga) toglie i mancanti di ogni colonna prima di chiamare func; il chiamante riceve una Series con un risultato per titolo.


def per_security(returns, benchmark, func):  # >> FUNZIONE: come by_column, ma per i calcoli che confrontano ogni titolo con un indice: applica func(rendimenti del titolo, indice) a una Series o a ogni colonna di un DataFrame; la usa beta in risk.py; nella dashboard non si vede. HOW TO SAY IT: "per_security applies a function that compares a security with a benchmark, to one series or to every column of a table."
    """Apply func(security_returns, benchmark) to one Series, or to every
    column of a DataFrame."""
    if isinstance(returns, pd.Series):  # >> Se i rendimenti sono una sola Series, ...
        return func(returns, benchmark)  # >> ... il chiamante riceve func applicata al titolo e all'indice.
    return returns.apply(lambda column: func(column, benchmark))  # >> Altrimenti la applica a ogni colonna, passando sempre lo stesso indice, e il chiamante riceve un risultato per titolo.




















# Modulo di supporto interno al pacchetto analytics/ (il trattino basso nel
# nome indica che non va usato fuori da quella cartella).
#
# Fa sì che ogni funzione di analytics accetti indifferentemente:
#   - una pd.Series    -> un solo titolo  -> restituisce un singolo risultato
#   - un pd.DataFrame  -> più titoli, uno per colonna -> restituisce una Series
#                         con un risultato per titolo
# Così la logica di var(), beta() ecc. si scrive una volta sola, per una
# serie, e il resto lo gestiscono questi helper.
#
# by_column(data, func)
#   - Series: toglie i valori mancanti (dropna) e chiama func.
#   - DataFrame: con .apply chiama func su ogni colonna, sempre dopo dropna.
#   - La usano risk.py (VaR, Expected Shortfall) e returns.py
#     (total_return, absolute_change).
#
# per_security(returns, benchmark, func)
#   - Come by_column, ma per i calcoli che confrontano ogni titolo con un
#     indice di riferimento (benchmark): chiama func(titolo, benchmark) sulla
#     Series, oppure su ogni colonna passando sempre lo stesso benchmark.
#   - La usa beta in risk.py. stats.py for correlation
#   - ATTENZIONE: a differenza di by_column, NON chiama dropna. I valori
#     mancanti e l'allineamento delle date tra titolo e benchmark li deve
#     gestire la func chiamata (beta), altrimenti i NaN finiscono nel calcolo.
#
# Esempio:
#   by_column(prezzi_df, lambda s: s.iloc[-1] / s.iloc[0] - 1)
#   -> Series: {"AAPL": 0.12, "MSFT": 0.08, ...}