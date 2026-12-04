"""
Interest rates (fixed income): yield changes in basis points and the yield curve.

A YIELD is a LEVEL in percent (e.g. 4.25 means 4.25%), not a price. So its
changes are differences measured in basis points (1 bp = 0.01 percentage point),
NEVER percentage returns: going from 4.00% to 4.50% is +50 bp, not "+12.5%".

PURE functions: series in, numbers / tables out (no database, no charts).
"""

import numpy as np  # >> Importa numpy con il nome np, per np.nan.
import pandas as pd  # >> Importa pandas con il nome pd, per le serie dei rendimenti e le tabelle.

from src.analytics import risk  # >> Importa risk.py, per riusare la volatilità annualizzata applicata alle variazioni in punti base.

BP_PER_POINT = 100   # 1 percentage point = 100 basis points  # >> Crea BP_PER_POINT = 100: come dice il commento degli autori, un punto percentuale vale 100 punti base; come spiega la docstring un rendimento è un LIVELLO in % e le sue variazioni si misurano in punti base, mai in % (da 4,00% a 4,50% è +50 bp, non +12,5%).
# horizons of the yield changes (same days as periods.HORIZONS) -> column of yield_table()
CHANGE_COLUMNS = {"1 month": ("change_1m_bp", 30), "3 months": ("change_3m_bp", 91),  # >> Crea CHANGE_COLUMNS, che collega ogni orizzonte delle variazioni al nome della colonna di yield_table e ai giorni, gli stessi di periods.HORIZONS come dice il commento degli autori: 1 mese = ("change_1m_bp", 30), 3 mesi = 91 giorni, ...
                  "6 months": ("change_6m_bp", 180), "1 year": ("change_1y_bp", 365)}  # >> ... 6 mesi = 180 giorni e 1 anno = 365 giorni.


def is_yield(symbol):  # >> FUNZIONE: applica la semplice regola della piattaforma: un simbolo che inizia con "^" è un rendimento (per esempio ^TNX, il decennale USA, livello in %), qualsiasi altro simbolo è un ETF obbligazionario, cioè un prezzo; restituisce True o False; la usano fixed_income.py e detail_frame in _price_view.py; nella dashboard decide se un titolo del reddito fisso viene mostrato in punti base o come prezzo. HOW TO SAY IT: "is_yield applies a simple rule: a symbol starting with a caret is a yield, measured as a level in percent; anything else is a bond ETF, analysed as a normal price."
    """
    Simple rule of the platform: a symbol starting with "^" is a yield
    (e.g. ^TNX = US 10-year yield, level in %); any other symbol is a bond ETF
    (a price, analysed like any other price).
    """
    return str(symbol or "").startswith("^")  # >> Il chiamante riceve True se il simbolo inizia con "^"; str(symbol or "") evita l'errore se il simbolo è None.


def yield_change_bp(series, days=None):  # >> FUNZIONE: calcola la variazione di un rendimento in punti base, (ultimo livello - livello precedente) × 100: con days=None dal primo all'ultimo valore della serie, con days=30 dall'ultimo valore di 30 giorni prima; restituisce None se non ci sono abbastanza valori o abbastanza storia; la usano fixed_income.py e yield_table di questo file; nella dashboard sono le variazioni in bp delle tabelle e dei riquadri dei Treasury. HOW TO SAY IT: "yield_change_bp is the change of a yield in basis points, over the whole series or over a number of days back from the last value. It returns None when the history is too short."
    """
    Change of a yield in basis points:  (last level - earlier level) * 100.

    days=None: change from the first to the last value of the series
               (e.g. over the selected period).
    days=30:   change from the last value on or before (last date - 30 days)
               up to the last value (e.g. "1 month").
    Returns None when there are not enough values (or not enough history).
    """
    values = series.dropna()  # >> I valori senza mancanti.
    if len(values) < 2:  # >> Se ce ne sono meno di 2, ...
        return None  # >> ... il chiamante riceve None: non c'è nessuna variazione da calcolare.
    if days is None:  # >> Se non è indicato un numero di giorni, ...
        earlier = values.iloc[0]  # >> ... il livello di partenza è il primo della serie.
    else:  # >> Altrimenti, ...
        target = values.index[-1] - pd.Timedelta(days=days)  # >> ... la data obiettivo è l'ultima data meno i giorni, per esempio 30 giorni prima.
        before = values[values.index <= target]  # >> I valori fino a quella data.
        if before.empty:              # history shorter than `days`  # >> Se non ce n'è nessuno, come dice il commento degli autori la storia è più corta dei giorni richiesti, ...
            return None  # >> ... e il chiamante riceve None, invece di una variazione su un periodo più corto che sarebbe fuorviante.
        earlier = before.iloc[-1]  # >> Il livello di partenza è l'ultimo valore prima o alla data obiettivo.
    return float((values.iloc[-1] - earlier) * BP_PER_POINT)  # >> Il chiamante riceve la differenza tra l'ultimo livello e quello di partenza, moltiplicata per 100: da 4.10 a 4.25 dà +15.0 punti base.


def curve_snapshot(yields_by_maturity):  # >> FUNZIONE: restituisce l'ultimo punto della curva dei rendimenti: l'ultimo rendimento disponibile per ogni scadenza; riceve una lista di (etichetta, anni, serie), per esempio [("3M", 0.25, serie di ^IRX), ("10Y", 10, serie di ^TNX)], e restituisce una tabella con scadenza, anni, rendimento e data, ordinata dalla più breve alla più lunga; la chiama fixed_income.py; nella dashboard è il grafico della curva dei rendimenti. HOW TO SAY IT: "curve_snapshot builds the latest yield curve: the last yield of each maturity, sorted from the shortest to the longest maturity."
    """
    Latest point of the yield curve: the last available yield of each maturity.

    yields_by_maturity: list of (label, years, yield Series), e.g.
        [("3M", 0.25, s_irx), ("10Y", 10, s_tnx), ...]
    Returns a DataFrame with columns maturity, years, yield, date, sorted from the
    shortest to the longest maturity. Maturities without values are left out.
    """
    rows = []  # >> Lista vuota delle righe.
    for label, years, series in yields_by_maturity:  # >> Ciclo sulle scadenze, spacchettando etichetta, anni e serie.
        values = series.dropna()  # >> I valori senza mancanti.
        if values.empty:  # >> Se la scadenza non ha valori, ...
            continue  # >> ... la salta, come dice la docstring.
        rows.append({"maturity": label, "years": years,  # >> Aggiunge una riga con l'etichetta e gli anni, ...
                     "yield": float(values.iloc[-1]), "date": values.index[-1]})  # >> ... l'ultimo rendimento e la sua data.
    if not rows:  # >> Se non c'è nessuna riga, ...
        return pd.DataFrame(columns=["maturity", "years", "yield", "date"])  # >> ... il chiamante riceve una tabella vuota con le quattro colonne.
    return pd.DataFrame(rows).sort_values("years").reset_index(drop=True)  # >> Il chiamante riceve la tabella ordinata per anni alla scadenza, con le righe rinumerate.


def yield_table(levels, period_start, period_end=None):  # >> FUNZIONE: calcola i numeri chiave di ogni rendimento di un mercato, SEMPRE in punti base e mai in %: livello attuale e sua data, variazioni a 1, 3, 6 mesi, 1 anno e nel periodo, e "volatilità" in bp (deviazione standard annualizzata delle variazioni giornaliere in bp); riceve tutta la storia, così la variazione a 1 mese funziona anche se il periodo è corto; la chiamano fixed_income.py, export.py e yield_markets_summary; nella dashboard è la tabella dei rendimenti della pagina Fixed Income. HOW TO SAY IT: "yield_table computes, for every yield of a market, the current level and all its changes in basis points, plus a volatility measured in basis points. Yields are levels, so their changes are never shown as percent returns."
    """
    Key numbers of every yield of a market, ALWAYS in basis points (never % returns).

    levels:       wide DataFrame (date x symbol) of yield levels in %, whole history
                  (so the 1-month change works even when the period is short).
    period_start: first date of the selected period (None = from the first value).
    period_end:   last date of the selected period (None = up to the last value);
                  the current level and the 1-month change are measured up to it.
    Returns a DataFrame with one row per symbol and the columns
        current (level in %), date (of the current level),
        change_1m_bp, change_3m_bp, change_6m_bp, change_1y_bp, change_period_bp,
        volatility_bp (annualised standard deviation of the DAILY changes in bp in
        the period: the "volatility" of a yield, measured in bp, not in %)
    A missing value is None (no data, or not enough history).
    """
    if period_end is not None:          # nothing after the end of the period  # >> Se c'è una fine del periodo, come dice il commento degli autori non si considera niente dopo, ...
        levels = levels[levels.index <= pd.Timestamp(period_end)]  # >> ... e si tengono solo le date fino alla fine.
    rows = []  # >> Lista vuota delle righe.
    for symbol in levels.columns:  # >> Ciclo su ogni simbolo.
        values = levels[symbol].dropna()  # >> I livelli del simbolo senza mancanti. L'istruzione seguente continua sulla riga 98 per la barra finale della riga 97.
        in_period = values if period_start is None else \
            values[values.index >= pd.Timestamp(period_start)]  # >> Seguito della riga 97: in_period sono i valori dentro il periodo, cioè tutti se non c'è un inizio, altrimenti quelli dalla data di inizio in poi.
        daily = daily_change_bp(in_period).dropna()  # >> Le variazioni giornaliere in punti base nel periodo, senza il primo giorno che è NaN.
        row = {  # >> La riga del simbolo: ...
            "symbol": symbol,  # >> ... il simbolo, ...
            "current": float(values.iloc[-1]) if not values.empty else None,  # >> ... il livello attuale in %, oppure None se non ci sono valori, ...
            "date": values.index[-1] if not values.empty else None,  # >> ... la data del livello attuale, ...
            "change_period_bp": yield_change_bp(in_period),  # >> ... la variazione nel periodo scelto in bp, ...
            # risk.volatility = std * sqrt(252): here applied to daily changes in bp
            "volatility_bp": float(risk.volatility(daily)) if len(daily) >= 2 else None,  # >> ... e la volatilità in bp: come dice il commento degli autori, risk.volatility moltiplica la deviazione standard per √252, qui applicata alle variazioni giornaliere in bp; servono almeno 2 variazioni.
        }
        for column, days in CHANGE_COLUMNS.values():  # >> Ciclo sulle colonne delle variazioni per orizzonte, con i loro giorni, ...
            row[column] = yield_change_bp(values, days=days)  # >> ... e calcola ogni variazione su tutta la storia (values), non solo nel periodo.
        rows.append(row)  # >> Aggiunge la riga.
    columns = ["current", "date", *[c for c, _days in CHANGE_COLUMNS.values()],  # >> L'elenco delle colonne: livello, data, le quattro variazioni (prese da CHANGE_COLUMNS con una list comprehension spacchettata), ...
               "change_period_bp", "volatility_bp"]  # >> ... la variazione nel periodo e la volatilità.
    if not rows:  # >> Se non c'è nessuna riga, ...
        return pd.DataFrame(columns=columns)  # >> ... il chiamante riceve una tabella vuota con quelle colonne.
    return pd.DataFrame(rows).set_index("symbol")[columns]  # >> Il chiamante riceve la tabella con il simbolo come indice delle righe e le colonne nell'ordine voluto.


def yield_stats(table):  # >> FUNZIONE: calcola le statistiche dei rendimenti di un mercato nel periodo, in PUNTI BASE: è la versione in bp di stats.market_stats, che lavora con rendimenti in %; restituisce un dizionario con numero di rendimenti, media, mediana e dispersione delle variazioni, il rialzo e il ribasso maggiori, la volatilità media e il livello medio; la chiamano fixed_income.py e yield_markets_summary; nella dashboard sono le statistiche di mercato dei rendimenti. HOW TO SAY IT: "yield_stats is the basis-point version of the market statistics: the average and median change of the yields, their dispersion, the largest rise and fall, and the average level."
    """
    Statistics of the yields of a market over the period, in BASIS POINTS
    (the bp version of stats.market_stats, which works with % returns).

    table: rates.yield_table(). Returns a dict (None when not computable):
        count, mean_change_bp, median_change_bp, std_change_bp (dispersion),
        largest_rise / largest_rise_bp, largest_fall / largest_fall_bp,
        mean_volatility_bp, mean_level (average current level in %).
    """
    changes = pd.to_numeric(table["change_period_bp"], errors="coerce").dropna()  # >> Le variazioni nel periodo, convertite in numeri e senza mancanti.
    result = {"count": int(len(changes)), "mean_change_bp": None, "median_change_bp": None,  # >> Il dizionario del risultato, con il numero di variazioni e tutto il resto a None: ...
              "std_change_bp": None, "largest_rise": None, "largest_rise_bp": None,  # >> ... dispersione, rialzo maggiore e suo valore, ...
              "largest_fall": None, "largest_fall_bp": None, "mean_volatility_bp": None,  # >> ... ribasso maggiore e suo valore, volatilità media, ...
              "mean_level": None}  # >> ... e livello medio.
    if changes.empty:  # >> Se non ci sono variazioni, ...
        return result  # >> ... il chiamante riceve il dizionario con i None.
    volatility = pd.to_numeric(table["volatility_bp"], errors="coerce").dropna()  # >> Le volatilità in bp, numeriche e senza mancanti.
    levels = pd.to_numeric(table["current"], errors="coerce").dropna()  # >> I livelli attuali, numerici e senza mancanti.
    result.update(  # >> Riempie il risultato con .update: ...
        mean_change_bp=float(changes.mean()), median_change_bp=float(changes.median()),  # >> ... media e mediana delle variazioni, ...
        std_change_bp=float(changes.std()) if len(changes) >= 2 else None,  # >> ... deviazione standard solo con almeno 2 valori, ...
        largest_rise=changes.idxmax(), largest_rise_bp=float(changes.max()),  # >> ... il simbolo con il rialzo maggiore (.idxmax() dà l'indice, cioè il simbolo) e il suo valore, ...
        largest_fall=changes.idxmin(), largest_fall_bp=float(changes.min()),  # >> ... il simbolo con il ribasso maggiore e il suo valore, ...
        mean_volatility_bp=float(volatility.mean()) if not volatility.empty else None,  # >> ... la volatilità media, ...
        mean_level=float(levels.mean()) if not levels.empty else None)  # >> ... e il livello medio.
    return result  # >> Il chiamante riceve il dizionario.


def yield_markets_summary(levels_by_market, period_start, period_end=None):  # >> FUNZIONE: confronta più mercati di rendimenti, in punti base: per ogni mercato calcola yield_table e yield_stats e restituisce una riga con numero, livello medio, variazione media e mediana e volatilità media; la chiama fixed_income.py; nella dashboard è la tabella del confronto con gli altri mercati del reddito fisso. HOW TO SAY IT: "yield_markets_summary compares the yield markets: one row per market with the average level, the average and median change in basis points and the average volatility."
    """
    Comparison between markets for their yields, in BASIS POINTS.

    levels_by_market: {market code: wide table (date x symbol) of yield levels,
    whole history}. Returns one row per market with: count, mean_level (%),
    mean_change_bp, median_change_bp, mean_volatility_bp (NaN when not computable).
    """
    columns = ["count", "mean_level", "mean_change_bp", "median_change_bp",  # >> L'elenco delle colonne del risultato, ...
               "mean_volatility_bp"]  # >> ... fino alla volatilità media.
    rows = {}  # >> Dizionario vuoto mercato -> riga.
    for market, levels in levels_by_market.items():  # >> Ciclo su ogni mercato e la sua tabella dei livelli.
        stats = yield_stats(yield_table(levels, period_start, period_end))  # >> Calcola la tabella dei rendimenti del mercato e poi le sue statistiche.
        rows[market] = {c: (np.nan if stats[c] is None else stats[c]) for c in columns}  # >> La riga del mercato, con NaN al posto dei None.
    return pd.DataFrame.from_dict(rows, orient="index", columns=columns)  # >> Il chiamante riceve la tabella, una riga per mercato.


def change_from_start_bp(levels):  # >> FUNZIONE: calcola giorno per giorno la variazione di un rendimento dal PRIMO valore della serie, in punti base, per esempio 0 il primo giorno e poi +12.5 se il rendimento è salito di 0,125 punti; la usa yield_frame in export.py; nella dashboard è una colonna del CSV dei rendimenti. HOW TO SAY IT: "change_from_start_bp gives, for every day, the change of the yield since the first day, in basis points."
    """
    Change of a yield from the FIRST value of the series, day by day, in basis points
    (e.g. the first day is 0, then +12.5 if the yield is 0.125 points higher).
    """
    values = levels.dropna()  # >> I valori senza mancanti.
    if values.empty:  # >> Se non ce ne sono, ...
        return values  # >> ... il chiamante riceve la serie vuota.
    return (values - values.iloc[0]) * BP_PER_POINT  # >> Il chiamante riceve ogni valore meno il primo, moltiplicato per 100.


def daily_change_bp(levels):  # >> FUNZIONE: calcola la variazione di un rendimento rispetto al giorno prima, in punti base, con il primo giorno NaN; la usano yield_table di questo file e yield_frame in export.py; nella dashboard è la base della volatilità in bp e una colonna del CSV. HOW TO SAY IT: "daily_change_bp is the change of a yield from the previous day, in basis points."
    """Change of a yield from the previous day, in basis points (first day: NaN)."""
    return levels.dropna().diff() * BP_PER_POINT  # >> Il chiamante riceve .diff(), la differenza tra ogni valore e il precedente, moltiplicata per 100.


def spread_bp(long_yield, short_yield):  # >> FUNZIONE: calcola lo spread tra due rendimenti in punti base, per esempio 10 anni meno 3 mesi; come spiega la docstring un valore negativo vuol dire curva invertita (tassi brevi sopra quelli lunghi), spesso letto come segnale di allarme per l'economia; None se manca uno dei due; la chiama fixed_income.py; nella dashboard è il riquadro dello spread della curva. HOW TO SAY IT: "spread_bp is the difference between a long and a short yield in basis points. A negative spread means an inverted curve, often read as a warning sign for the economy."
    """
    Spread between two yields in basis points, e.g. 10Y - 3M.
    Negative = inverted curve (short rates above long rates), often read as a
    warning sign for the economy. None if one of the two yields is missing.
    """
    if long_yield is None or short_yield is None:  # >> Se manca uno dei due rendimenti, ...
        return None  # >> ... il chiamante riceve None.
    return float((long_yield - short_yield) * BP_PER_POINT)  # >> Il chiamante riceve (lungo - breve) × 100, per esempio 4.25% - 4.40% dà -15 bp, una curva invertita.
