"""Module Fixed Income: ONE page for all the fixed income markets (UST, EUGOV, CORP).

Two kinds of securities, told apart by ONE simple rule (analytics/rates.is_yield):
    - symbol starting with "^" -> a YIELD, a level in % (e.g. ^TNX = US 10-year).
      Key numbers: current yield, change in basis points (1 month and over the period),
      period low/high. Chart of the yield level. Changes are ALWAYS in basis points,
      never percentage returns of a yield level.
    - any other symbol         -> a BOND ETF, a price (e.g. TLT).
      Same price view as the commodities page (_price_view.py) plus its income:
      dividend yield and distributions, downloaded on demand through the DataService.

Period row at the top of the page, the same as equity (preset buttons + custom
dates): it drives the overview and the detail view.
OVERVIEW (before a security is chosen), it follows the selected period:
    - yield curve: latest yield of every maturity and the 10Y - 3M spread,
      shown only when at least 3 maturities have data;
    - table of the yields: current level and changes in basis points;
    - table of the bond ETFs: price, period return, volatility, dividend yield.
    - market statistics (section 2.4 of the brief), in TWO separate groups:
      bond ETFs with % returns (stats.market_stats, as equity) and yields with
      changes in basis points (rates.yield_stats).
CSV downloads (export.py): the yields table (changes in bp) and the bond ETF table
("Yields CSV" / "Bond ETFs CSV", next to the dates), and the detail data of the
selected security (a yield: level and bp changes per day; next to the security menu).

Prices and yields are read ONLY from the database (auto_update=False).
All the calculations are in src/analytics. Component ids start with "fi-".
"""
import pandas as pd  # >> Importa pandas con il nome pd, per le tabelle e le date.
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome go, per il grafico dei rendimenti e la curva.
from dash import html, dcc, Input, Output, State, no_update  # >> Importa da Dash html e dcc per i componenti, Input, Output e State per i callback e no_update per "non cambiare niente".

from src.analytics import dividends as dividend_analytics  # >> Importa dividends.py di analytics con il nome dividend_analytics, per non confonderlo con le variabili chiamate dividends di questo file.
from src.analytics import rates, returns  # >> Importa rates (rendimenti in punti base, curva, spread) e returns (rendimenti dei prezzi) da analytics.
from src.export import export_filename, overview_frame, to_csv_bytes, yields_frame  # >> Importa da export.py le funzioni dei CSV: nome del file, tabella della panoramica (per gli ETF), byte del file e tabella dei rendimenti.
from src.modules import Module  # >> Importa Module, il contratto della pagina, usato in fondo al file.
from src.modules._common import instrument_options, no_instruments  # >> Importa le voci del menu dei titoli e il messaggio per un mercato senza titoli.
from src.analytics import overview  # >> Importa overview.py, per i numeri della panoramica degli ETF e il riepilogo per orizzonte dei rendimenti.
from src.modules._price_view import (STATS_HORIZONS, best_first, distribution_chart,  # >> Importa da _price_view.py le parti condivise con commodities.py: STATS_HORIZONS, best_first, distribution_chart, ...
                                     download_button, horizons_table, market_instruments,  # >> ... download_button, horizons_table, market_instruments, ...
                                     markets_table,  # >> ... markets_table, ...
                                     money, no_prices_message, no_stats, other_markets,  # >> ... money, no_prices_message, no_stats, other_markets, ...
                                     price_view_blocks, price_view_content,  # >> ... i componenti e il contenuto della vista del singolo titolo, ...
                                     read_market_prices, read_prices,  # >> ... la lettura dei prezzi di mercato e di un titolo, ...
                                     register_detail_download, register_period_callbacks,  # >> ... i callback del CSV del titolo e della riga del periodo, ...
                                     register_price_stats_callbacks, security_label,  # >> ... i callback delle statistiche sui prezzi e il nome da mostrare, ...
                                     signed_pct, split_controls, stats_blocks,  # >> ... la percentuale colorata, le due barre di controllo, i componenti delle statistiche, ...
                                     stats_outputs)  # >> ... e la lista degli Output di un blocco di statistiche.
from src.ui.components import fmt, grid_table, key_value_table, kpi_card, pct  # >> Importa da components.py i formattatori, le tabelle e i riquadri.

PREFIX = "fi"  # >> Crea PREFIX = "fi", il prefisso di tutti gli id di questa pagina, per esempio "fi-dates".
HIDDEN = {"display": "none"}  # >> Lo stile CSS che nasconde un elemento.
SHOWN = {}  # >> Lo stile vuoto che lo mostra.
MIN_CURVE_POINTS = 3          # fewer maturities than this: no yield curve  # >> Crea MIN_CURVE_POINTS = 3: come dice il commento degli autori, con meno di 3 scadenze la curva dei rendimenti non viene mostrata, perché due punti non fanno una curva.
# maturity of the yield symbols: symbol -> (label, years). Yahoo Finance symbols.
YIELD_MATURITIES = {  # >> Crea YIELD_MATURITIES, il dizionario simbolo Yahoo -> (etichetta, anni alla scadenza), come dice il commento degli autori; serve per ordinare i rendimenti per scadenza e per disegnare la curva.
    "^IRX": ("3M", 0.25),     # 13-week Treasury bill  # >> ^IRX, il titolo del Tesoro a 13 settimane, cioè 3 mesi = 0,25 anni, come dice il commento degli autori.
    "^FVX": ("5Y", 5),  # >> ^FVX, il quinquennale.
    "^TNX": ("10Y", 10),  # >> ^TNX, il decennale.
    "^TYX": ("30Y", 30),  # >> ^TYX, il trentennale.
}


# ------------------------------------------------------------------ small helpers
def bp(value):  # >> FUNZIONE: scrive dei punti base con il segno, per esempio "+12.5 bp", oppure "n/a"; la usano le tabelle e i riquadri dei rendimenti di questo file; nella dashboard sono le variazioni in bp. HOW TO SAY IT: "bp writes a change in basis points with its sign, for example plus twelve point five bp."
    """Basis points with their sign, e.g. '+12.5 bp' ('n/a' if missing)."""
    if value is None or value != value:       # None or NaN  # >> Se il valore è None o NaN, come dice il commento degli autori, ...
        return "n/a"  # >> ... il chiamante riceve "n/a".
    return f"{value:+.1f} bp"  # >> Il chiamante riceve il valore con segno e un decimale, seguito da " bp".


def bp_size(value):  # >> FUNZIONE: scrive dei punti base senza segno, per le grandezze come la volatilità, per esempio "46.6 bp"; la usano le tabelle e le statistiche dei rendimenti; nella dashboard è la colonna della volatilità in bp. HOW TO SAY IT: "bp_size writes basis points without sign, for sizes such as a volatility."
    """Basis points without sign, for sizes such as a volatility, e.g. '46.6 bp'."""
    return fmt(value, 1, 1, " bp")  # >> Il chiamante riceve fmt con un decimale e il suffisso " bp".


def maturity_years(symbol):  # >> FUNZIONE: restituisce gli anni alla scadenza di un simbolo di rendimento, 1000 per i simboli sconosciuti così vanno in fondo; la usano le tabelle dei rendimenti per ordinarli dal più breve al più lungo; nella dashboard decide l'ordine delle righe. HOW TO SAY IT: "maturity_years returns the years to maturity of a yield symbol, used to sort the yields from short to long."
    """Years to maturity of a yield symbol (unknown symbols: 1000, i.e. last)."""
    return YIELD_MATURITIES.get(symbol.upper(), ("", 1000))[1]  # >> Il chiamante riceve il secondo elemento ([1]) della coppia del simbolo, oppure di ("", 1000) se il simbolo non è nel dizionario.


def is_bond_etf(symbol):  # >> FUNZIONE: dice se un simbolo è un ETF obbligazionario, cioè non un rendimento con "^"; la usa il filtro keep delle statistiche sui prezzi; nella dashboard decide quali titoli entrano nelle statistiche degli ETF. HOW TO SAY IT: "is_bond_etf is true for any symbol that is not a yield."
    """True for a bond ETF (any symbol that is not a "^" yield)."""
    return not rates.is_yield(symbol)  # >> Il chiamante riceve il contrario di rates.is_yield.


def level(value):  # >> FUNZIONE: scrive il livello di un rendimento in percentuale con tre decimali, per esempio "4.250%"; la usano le tabelle e i riquadri dei rendimenti; nella dashboard è il livello attuale dei Treasury. HOW TO SAY IT: "level writes a yield level in percent with three decimals."
    """A yield level in percent, e.g. '4.250%' ('n/a' if missing)."""
    return fmt(value, 3, 1, "%")  # >> Il chiamante riceve fmt con tre decimali e il suffisso "%".


def market_yields(service, exchange_code):  # >> FUNZIONE: restituisce i titoli di rendimento (simboli con "^") di un mercato; la usano layout e i callback della panoramica; nella dashboard decide se compaiono le sezioni dei rendimenti. HOW TO SAY IT: "market_yields returns the yield instruments of a market."
    """Yield instruments ("^" symbols) of a market."""
    return [i for i in service.repo.get_instruments(exchange_code=exchange_code)  # >> Il chiamante riceve, con una list comprehension, i titoli del mercato ...
            if rates.is_yield(i["symbol"])]  # >> ... il cui simbolo è un rendimento.


def market_bond_etfs(service, exchange_code):  # >> FUNZIONE: restituisce gli ETF obbligazionari (simboli senza "^") di un mercato; la usano layout e i callback della panoramica; nella dashboard decide se compare la tabella degli ETF. HOW TO SAY IT: "market_bond_etfs returns the bond ETFs of a market."
    """Bond ETFs (any symbol not starting with "^") of a market."""
    return [i for i in service.repo.get_instruments(exchange_code=exchange_code)  # >> Il chiamante riceve i titoli del mercato ...
            if not rates.is_yield(i["symbol"])]  # >> ... che non sono rendimenti.


def no_market_prices(kind):  # >> FUNZIONE: costruisce il messaggio breve mostrato al posto di una tabella vuota della panoramica, con il comando per caricare i prezzi; la usano i callback della panoramica; nella dashboard è il testo rosso al posto della tabella. HOW TO SAY IT: "no_market_prices builds the short message shown instead of an empty overview table."
    """Short message shown instead of an empty overview table."""
    return html.P(f"No {kind} prices in the database for this market in the selected "  # >> Il chiamante riceve un paragrafo con il tipo di prezzi mancanti, per esempio "yield" o "bond ETF", ...
                  f"period. Load them with 'py manage.py update --asset-class fixed_income'.",  # >> ... e il comando py manage.py update --asset-class fixed_income, ...
                  className="error")  # >> ... con lo stile "error".


# ------------------------------------------------------------------------- layout
def layout(exchange, service):  # >> FUNZIONE: costruisce la pagina di un mercato del reddito fisso: titolo, spiegazione, riga del periodo con i due pulsanti CSV, panoramica, vista del singolo titolo e sezione dei dividendi degli ETF (nascosta finché non si sceglie un ETF); la chiama show_page in ui/app.py attraverso MODULE; nella dashboard è la pagina Fixed Income. HOW TO SAY IT: "layout builds the fixed income page. It distinguishes yields, which are levels in percent shown in basis points, from bond ETFs, which are prices, and places the overview, the single security view and the income section."
    """Page of one fixed income market."""
    options = instrument_options(service, exchange["code"])  # >> Le voci del menu dei titoli.
    if not options:  # >> Se il mercato non ha titoli, ...
        return no_instruments(exchange)  # >> ... show_page riceve il messaggio "nessun titolo".
    # CSV of the two market tables next to the dates, as the equity download button.
    # Two buttons, not one: yields (bp) and bond ETFs (%) have different units.
    buttons = []  # >> Lista vuota dei pulsanti CSV; come spiegano i commenti degli autori vanno accanto alle date, e sono due perché rendimenti (bp) ed ETF (%) hanno unità diverse.
    if market_yields(service, exchange["code"]):  # >> Se il mercato ha dei rendimenti, ...
        buttons.append(download_button(f"{PREFIX}-yields-download", "Yields CSV"))  # >> ... aggiunge il pulsante "Yields CSV".
    if market_bond_etfs(service, exchange["code"]):  # >> Se il mercato ha degli ETF, ...
        buttons.append(download_button(f"{PREFIX}-etfs-download", "Bond ETFs CSV"))  # >> ... aggiunge il pulsante "Bond ETFs CSV".
    period_bar, security_bar = split_controls(PREFIX, options, buttons)  # >> Costruisce la riga del periodo, con i pulsanti, e la barra del titolo.
    sections = [  # >> La lista dei componenti della pagina.
        html.H2(exchange["name"]),  # >> Il titolo con il nome del mercato, per esempio "US Treasury".
        html.P("Yields (symbols starting with ^) are levels in %: their changes are shown "  # >> La spiegazione: i rendimenti (simboli con ^) sono livelli in %, e le loro variazioni sono mostrate ...
               "in basis points (1 bp = 0.01%). Bond ETFs are prices, analysed like any "  # >> ... in punti base (1 bp = 0,01%); gli ETF sono prezzi, analizzati come tutti ...
               "other price. Move the mouse over a name to read what it means.",  # >> ... gli altri prezzi; e l'invito a passare il mouse sui nomi.
               className="hint"),  # >> Stile dei suggerimenti.
        period_bar,                 # drives the overview AND the detail view  # >> La riga del periodo: come dice il commento degli autori comanda sia la panoramica sia la vista del singolo titolo.
        overview_blocks(service, exchange),  # >> La panoramica del mercato.

        html.H3("Single security"),  # >> Il sottotitolo "Single security".
        security_bar,  # >> La barra del titolo e della frequenza, con il CSV del titolo.
        *price_view_blocks(PREFIX),  # >> I componenti della vista del titolo, condivisi con commodities, inseriti con l'asterisco.
        html.Div([  # >> La sezione dei dividendi: ...
            html.H3("Income"),  # >> ... il sottotitolo "Income", ...
            html.P("Distributions (dividends) of the bond ETF, saved in the database.",  # >> ... la spiegazione: le distribuzioni (dividendi) dell'ETF salvate nel database, ...
                   className="hint"),  # >> ... con lo stile dei suggerimenti, ...
            html.Div(id=f"{PREFIX}-income"),  # >> ... e il Div "fi-income", riempito dal callback con la tabella dei dividendi.
        ], id=f"{PREFIX}-income-section", style=HIDDEN),  # >> Chiude la sezione con id "fi-income-section", nascosta all'inizio: il callback la mostra solo quando è scelto un ETF, perché un rendimento non ha dividendi.
    ]
    return html.Div(sections, className="panel")  # >> show_page riceve il pannello con tutte le sezioni.


def overview_blocks(service, exchange):  # >> FUNZIONE: costruisce i componenti della panoramica del mercato, riempiti dai callback: la curva dei rendimenti, la tabella e le statistiche dei rendimenti (solo se il mercato ha rendimenti) e la tabella e le statistiche degli ETF (solo se ha ETF); come dice la docstring, ogni blocco ha il suo callback, quindi un blocco mancante non è un problema; la chiama layout; nella dashboard è la sezione "Market overview" della pagina Fixed Income. HOW TO SAY IT: "overview_blocks builds the overview of a fixed income market: the yield curve, the yields table with changes in basis points, and the bond ETF table with percent returns, each with its own statistics."
    """Components of the overview of the market (filled by the overview callbacks).

    The yield blocks exist only when the market has yields, the bond ETF block only
    when it has bond ETFs (each block has its own callback, so a missing block is fine).
    """
    blocks = [  # >> La lista dei blocchi, che parte con: ...
        html.H3("Market overview"),  # >> ... il sottotitolo "Market overview", ...
        html.P("All the yields and bond ETFs of the market. The tables follow the period "  # >> ... la spiegazione che le tabelle seguono il periodo scelto ...
               "chosen in the \"Period\" selector above.", className="hint"),  # >> ... nel selettore "Period" sopra; \" scrive le virgolette dentro la stringa; ...
        # the callbacks are shared by all the markets: the page tells them which one
        dcc.Store(id=f"{PREFIX}-exchange", data=exchange["code"]),  # >> ... e lo Store invisibile con il codice del mercato: come dice il commento degli autori i callback sono gli stessi per tutti i mercati, e la pagina dice loro quale mostrare.
    ]
    if market_yields(service, exchange["code"]):  # >> Se il mercato ha rendimenti, ...
        blocks.append(html.Div([  # >> ... aggiunge un Div con: ...
            html.H4("Yield curve"),  # >> ... il sottotitolo "Yield curve", ...
            html.P("Latest yield of every maturity available in the database "  # >> ... la spiegazione che la curva usa l'ultimo rendimento di ogni scadenza nel database ...
                   "(it does not depend on the selected period).", className="hint"),  # >> ... e non dipende dal periodo scelto; stile dei suggerimenti.
            html.Div(id=f"{PREFIX}-curve-message", className="error"),  # >> Il messaggio della curva, "fi-curve-message", per esempio se mancano scadenze.
            html.Div(id=f"{PREFIX}-curve-kpis", className="kpi-row"),  # >> I riquadri della curva: lo spread 10 anni - 3 mesi e la forma della curva.
            html.Div(dcc.Graph(id=f"{PREFIX}-curve-chart"), id=f"{PREFIX}-curve-box",  # >> Il grafico della curva dentro un Div "fi-curve-box", ...
                     style=HIDDEN),  # >> ... nascosto all'inizio e mostrato dal callback quando ci sono almeno 3 scadenze.
            html.H4("Yields"),  # >> Il sottotitolo "Yields".
            html.Div(id=f"{PREFIX}-ov-yields"),  # >> Il Div "fi-ov-yields", dove il callback mette la tabella dei rendimenti.
            stats_blocks(f"{PREFIX}-yield-stats", "Yield statistics (basis points)",  # >> Il blocco delle statistiche dei rendimenti, con id che iniziano con "fi-yield-stats" e il titolo "Yield statistics (basis points)"; ...
                         "Changes of the yields over the selected period, ALWAYS in basis "  # >> ... la spiegazione: variazioni dei rendimenti nel periodo, SEMPRE in punti base ...
                         "points (1 bp = 0.01%): average, median, dispersion, largest rise "  # >> ... (1 bp = 0,01%): media, mediana, dispersione, rialzo ...
                         "and fall, their distribution, several horizons and the other "  # >> ... e ribasso maggiori, distribuzione, più orizzonti e gli altri ...
                         "markets with yields."),  # >> ... mercati con rendimenti.
        ]))
    if market_bond_etfs(service, exchange["code"]):  # >> Se il mercato ha ETF obbligazionari, ...
        blocks.append(html.Div([  # >> ... aggiunge un Div con: ...
            html.H4("Bond ETFs"),  # >> ... il sottotitolo "Bond ETFs", ...
            html.Div(id=f"{PREFIX}-ov-etfs"),  # >> ... il Div "fi-ov-etfs" per la tabella degli ETF, ...
            stats_blocks(f"{PREFIX}-etf-stats", "Bond ETF statistics (% returns)",  # >> ... e il blocco delle statistiche degli ETF, "fi-etf-stats", con titolo "Bond ETF statistics (% returns)"; ...
                         "Returns of the bond ETFs over the selected period: average, "  # >> ... la spiegazione: rendimenti degli ETF nel periodo, media, ...
                         "median, dispersion, best and worst, their distribution, several "  # >> ... mediana, dispersione, migliore e peggiore, distribuzione, più ...
                         "horizons and the bond ETFs of the other fixed income markets."),  # >> ... orizzonti e gli ETF degli altri mercati del reddito fisso.
        ]))
    return html.Div(blocks)  # >> layout riceve un Div con tutti i blocchi.


# ----------------------------------------------------------------- yield content
def yield_content(instrument, data, frequency):  # >> FUNZIONE: costruisce la vista di un RENDIMENTO: messaggio, riquadri (rendimento attuale, variazione a 1 mese e nel periodo in punti base, minimo e massimo del periodo) e grafico del livello in %; la chiama il callback del singolo titolo di questo file quando il simbolo inizia con "^"; nella dashboard è la vista di un Treasury. HOW TO SAY IT: "yield_content shows a single yield: its current level in percent, its changes in basis points, the period low and high, and a chart of the level."
    """(message, kpis, chart) of a yield: levels in %, changes in basis points."""
    levels = data["close"].dropna() if data is not None and not data.empty else None  # >> I livelli del rendimento, cioè le chiusure senza mancanti, oppure None se non ci sono dati.
    if levels is None or len(levels) < 2:  # >> Se mancano o sono meno di 2, ...
        return no_prices_message(instrument), [], go.Figure()  # >> ... il chiamante riceve il messaggio "dati insufficienti", nessun riquadro e una figura vuota.
    kpis = [  # >> La lista dei riquadri.
        kpi_card("Current yield", level(levels.iloc[-1])),  # >> "Current yield": l'ultimo livello, per esempio "4.250%".
        kpi_card("Change 1 month", bp(rates.yield_change_bp(levels, days=30))),  # >> "Change 1 month": la variazione dell'ultimo mese in punti base, per esempio "+12.5 bp".
        kpi_card("Change in the period", bp(rates.yield_change_bp(levels))),  # >> "Change in the period": la variazione dall'inizio del periodo in punti base.
        kpi_card("Period low", level(levels.min())),  # >> "Period low": il livello minimo del periodo.
        kpi_card("Period high", level(levels.max())),  # >> "Period high": il livello massimo del periodo.
    ]
    shown = returns.resample_prices(levels, frequency).dropna()  # >> I livelli riportati alla frequenza scelta, senza mancanti.
    figure = go.Figure(go.Scatter(x=shown.index, y=shown, name="Yield", mode="lines",  # >> Il grafico: una linea go.Scatter con le date e i livelli, ...
                                  hovertemplate="Yield: %{y:.3f}%<extra></extra>"))  # >> ... con il suggerimento del livello con tre decimali e il simbolo %.
    figure.update_xaxes(hoverformat="%Y-%m-%d")  # >> Nel suggerimento le date sono scritte come AAAA-MM-GG.
    figure.update_layout(title=f"{instrument['name'] or instrument['symbol']} - "  # >> Il titolo del grafico, nome ...
                               f"{instrument['symbol']}",  # >> ... e simbolo, per esempio "US Treasury 10-year yield - ^TNX", ...
                         yaxis_title="Yield (%)", showlegend=False)  # >> ... il titolo dell'asse y "Yield (%)" e nessuna legenda.
    return "", kpis, figure  # >> Il chiamante riceve nessun messaggio, i riquadri e il grafico.


# ---------------------------------------------------------------- bond ETF income
def income_content(service, instrument):  # >> FUNZIONE: costruisce la tabella dei dividendi di un ETF obbligazionario: rendimento da dividendo, ultima distribuzione, distribuzioni e pagamenti degli ultimi 12 mesi e rendimento degli ultimi 12 mesi; come dice la docstring legge solo dal database, dove i dati arrivano con manage.py update; la chiama il callback del singolo titolo per gli ETF; nella dashboard è la sezione "Income". HOW TO SAY IT: "income_content shows the distributions of a bond ETF: the dividend yield, the last payment, the total of the last twelve months and the payment frequency, measured at the last date with prices."
    """Dividend yield and distributions of a bond ETF.

    Read ONLY from the database (auto_update=False), like equity data: they are
    downloaded by `manage.py update --asset-class fixed_income`.
    """
    symbol, exchange_code = instrument["symbol"], instrument["exchange_code"]  # >> Simbolo e mercato dell'ETF.
    fundamentals = service.get_fundamentals(symbol, exchange_code, auto_update=False) or {}  # >> I fondamentali dal database, oppure un dizionario vuoto se non ci sono, così .get sotto non dà errore.
    paid = service.get_dividends(symbol, exchange_code, auto_update=False)  # >> I dividendi pagati, dal database.
    rows = [("Dividend yield", fmt(fundamentals.get("dividend_yield"), 2, 1, "%"))]  # >> La prima riga della tabella: il rendimento da dividendo dei fondamentali, già in percentuale.
    if paid.empty:  # >> Se non ci sono dividendi, ...
        return html.Div([key_value_table(rows),  # >> ... il chiamante riceve la tabella con la sola prima riga ...
                         html.P("No distributions in the database for this ETF.",  # >> ... e il messaggio che non ci sono distribuzioni nel database per questo ETF, ...
                                className="hint")])  # >> ... con lo stile dei suggerimenti.

    currency = instrument.get("currency")  # >> La valuta dell'ETF.
    prices = returns.pick_price(service.get_prices(symbol, exchange_code, auto_update=False))  # >> I prezzi dell'ETF dal database, con la colonna scelta da pick_price.
    # measured up to the last date with prices in the database (not today)
    summary = dividend_analytics.dividend_summary(  # >> Il riepilogo dei dividendi: come dice il commento degli autori, misurato fino all'ultima data con prezzi nel database e non fino a oggi; ...
        paid["amount"],  # >> ... gli importi pagati, ...
        price=prices.iloc[-1] if not prices.empty else None,  # >> ... l'ultimo prezzo, per il rendimento, ...
        as_of=prices.index[-1] if not prices.empty else None)  # >> ... e l'ultima data come data di riferimento.
    payments = (f"{summary['payments']} ({summary['frequency']})"  # >> Il testo dei pagamenti, per esempio "12 (monthly)", ...
                if summary["frequency"] else str(summary["payments"]))  # >> ... oppure solo il numero se la frequenza non ha un nome.
    rows += [  # >> Aggiunge le altre righe con +=: ...
        ("Last distribution",  # >> ... "Last distribution": ...
         f"{money(summary['last_amount'], currency)} ({summary['last_date'].date()})"),  # >> ... l'importo con la valuta e la data tra parentesi; .date() toglie l'ora.
        ("Distributions in the last 12 months", money(summary["trailing_total"], currency)),  # >> Il totale delle distribuzioni degli ultimi 12 mesi.
        ("Payments in the last 12 months", payments),  # >> Il numero di pagamenti negli ultimi 12 mesi.
        ("Trailing 12-month yield", pct(summary["trailing_yield"])),  # >> Il rendimento degli ultimi 12 mesi in percentuale.
    ]
    return key_value_table(rows)  # >> Il chiamante riceve la tabella a due colonne.


# -------------------------------------------------------------------- yield curve
def curve_content(service, exchange_code):  # >> FUNZIONE: costruisce la curva dei rendimenti di un mercato: messaggio, riquadri (spread 10 anni - 3 mesi e forma della curva, normale o invertita) e grafico rendimento-scadenza; la chiama il callback della curva; nella dashboard è il grafico "Yield curve" della panoramica. HOW TO SAY IT: "curve_content draws the latest yield curve, with the yield of each maturity, and computes the ten-year minus three-month spread: if it is negative, the curve is inverted."
    """(message, kpis, chart) of the yield curve of a market."""
    empty = go.Figure()  # >> Una figura vuota di riserva.
    points = []  # >> Lista vuota dei punti della curva.
    for instrument in market_yields(service, exchange_code):  # >> Ciclo sui rendimenti del mercato.
        maturity = YIELD_MATURITIES.get(instrument["symbol"].upper())  # >> Cerca la scadenza del simbolo, per esempio ("10Y", 10) per ^TNX.
        if maturity is None:          # unknown maturity: it cannot be placed on the curve  # >> Se la scadenza non è conosciuta, come dice il commento degli autori non si può mettere sulla curva, ...
            continue  # >> ... e passa al seguente.
        data = service.get_prices(instrument["symbol"], exchange_code, auto_update=False)  # >> I livelli del rendimento dal database.
        # an empty series is fine: curve_snapshot leaves it out
        points.append((maturity[0], maturity[1], data["close"]))  # >> Aggiunge il punto: etichetta, anni e serie delle chiusure; come dice il commento degli autori una serie vuota va bene, curve_snapshot la scarta.
    snapshot = rates.curve_snapshot(points)  # >> L'ultimo valore di ogni scadenza, ordinato dalla più breve alla più lunga.
    if len(snapshot) < MIN_CURVE_POINTS:  # >> Se le scadenze con dati sono meno di 3, ...
        return (f"The yield curve needs at least {MIN_CURVE_POINTS} maturities with data "  # >> ... il chiamante riceve il messaggio che servono almeno 3 scadenze ...
                f"in the database (found {len(snapshot)})."), [], empty  # >> ... e quante ne sono state trovate, nessun riquadro e una figura vuota.

    by_label = dict(zip(snapshot["maturity"], snapshot["yield"]))  # >> Un dizionario etichetta -> rendimento, per esempio {"3M": 4.40, "10Y": 4.25}, costruito con zip.
    spread = rates.spread_bp(by_label.get("10Y"), by_label.get("3M"))  # >> Lo spread tra 10 anni e 3 mesi in punti base.
    shape = "n/a" if spread is None else ("Inverted" if spread < 0 else "Normal (upward)")  # >> La forma della curva: "n/a" se manca lo spread, "Inverted" se è negativo, altrimenti "Normal (upward)".
    kpis = [kpi_card("Spread 10Y - 3M", bp(spread)), kpi_card("Curve shape", shape)]  # >> I due riquadri: lo spread e la forma della curva.

    figure = go.Figure(go.Scatter(  # >> Il grafico: una linea con i punti (mode="lines+markers"), ...
        x=snapshot["years"], y=snapshot["yield"], mode="lines+markers",  # >> ... con gli anni alla scadenza sull'asse x e i rendimenti sull'asse y, ...
        text=snapshot["maturity"], name="Yield",  # >> ... e l'etichetta della scadenza come testo di ogni punto, ...
        hovertemplate="%{text}: %{y:.3f}%<extra></extra>"))  # >> ... mostrata nel suggerimento con il rendimento.
    figure.update_xaxes(title_text="Maturity", tickvals=list(snapshot["years"]),  # >> L'asse x con il titolo "Maturity" e le tacche esattamente sulle scadenze, ...
                        ticktext=list(snapshot["maturity"]))  # >> ... con scritte le etichette (3M, 5Y, 10Y, 30Y) invece degli anni.
    figure.update_layout(title="Yield curve (latest values)", yaxis_title="Yield (%)",  # >> Il titolo del grafico e quello dell'asse y, ...
                         showlegend=False, hovermode="closest")  # >> ... nessuna legenda e il suggerimento del punto più vicino.
    return "", kpis, figure  # >> Il chiamante riceve nessun messaggio, i riquadri e il grafico.


# ------------------------------------------------------------- overview tables
def yield_numbers(service, exchange_code, start, end):  # >> FUNZIONE: calcola la tabella dei rendimenti di un mercato (o None senza dati) e il dizionario dei titoli; come dice la docstring la usano sia la pagina sia il CSV, così mostrano sempre gli stessi numeri; la chiamano yields_overview, yield_stats_content e il callback del CSV dei rendimenti; nella dashboard è la base della tabella "Yields". HOW TO SAY IT: "yield_numbers computes the yields table of a market, sorted from the shortest to the longest maturity. The page and the CSV both use it, so they always match."
    """(yields table or None without data, instruments) of a market: used by the page
    AND the CSV, so the two always show the same numbers."""
    levels = read_market_prices(service, exchange_code)  # >> La tabella larga dei prezzi di tutto il mercato, tutta la storia.
    levels = levels[[c for c in levels.columns if rates.is_yield(c)]]  # >> Tiene solo le colonne dei rendimenti (simboli con "^").
    table = None  # >> La tabella parte da None.
    if not levels.empty:     # shortest maturity first: 3M, 5Y, 10Y, 30Y (CSV too)  # >> Se ci sono rendimenti, ...; come dice il commento degli autori, la scadenza più breve va prima, 3M, 5Y, 10Y, 30Y, anche nel CSV.
        table = rates.yield_table(levels, start, end)  # >> ... calcola la tabella dei rendimenti per il periodo scelto, ...
        table = table.loc[sorted(table.index, key=maturity_years)]  # >> ... e riordina le righe con sorted usando maturity_years come chiave di ordinamento (key=funzione dice a sorted su cosa confrontare).
    return table, market_instruments(service, exchange_code)  # >> Il chiamante riceve la tabella e il dizionario dei titoli del mercato.


def etf_numbers(service, exchange_code, start, end):  # >> FUNZIONE: calcola la tabella degli ETF obbligazionari di un mercato (o None senza dati) con i numeri della panoramica più il rendimento da dividendo in %, e il dizionario dei titoli; la usano bond_etfs_overview e il callback del CSV degli ETF; nella dashboard è la base della tabella "Bond ETFs". HOW TO SAY IT: "etf_numbers computes the table of the bond ETFs of a market: price, returns and volatility, plus the dividend yield read from the database."
    """(bond ETF table or None without data, instruments) of a market, for the page AND
    the CSV. Columns of market_overview plus dividend_yield_pct (already in %).

    The dividend yield is read from the database only (no download here: it is
    downloaded when the ETF is opened in the detail view below).
    """
    prices = read_market_prices(service, exchange_code)  # >> La tabella larga dei prezzi del mercato.
    prices = prices[[c for c in prices.columns if not rates.is_yield(c)]]  # >> Tiene solo gli ETF, cioè i simboli senza "^".
    instruments = market_instruments(service, exchange_code)  # >> Il dizionario dei titoli del mercato.
    if prices.empty:  # >> Se non ci sono prezzi di ETF, ...
        return None, instruments  # >> ... il chiamante riceve None e i titoli.
    # best period return first (the CSV keeps the same order)
    numbers = best_first(overview.market_overview(prices, start, end))  # >> Calcola i numeri della panoramica nel periodo e li ordina dal miglior rendimento, come dice il commento degli autori, con lo stesso ordine anche nel CSV.
    numbers["dividend_yield_pct"] = [  # >> Aggiunge la colonna del rendimento da dividendo, con una list comprehension: ...
        (service.get_fundamentals(symbol, exchange_code, auto_update=False) or {})  # >> ... per ogni simbolo legge i fondamentali dal database (oppure {} se non ci sono), ...
        .get("dividend_yield") for symbol in numbers.index]  # >> ... e ne prende il rendimento da dividendo, per tutti i simboli della tabella.
    return numbers, instruments  # >> Il chiamante riceve la tabella e i titoli.


def yields_overview(service, exchange_code, start, end):  # >> FUNZIONE: costruisce la tabella dei rendimenti di un mercato: livello in % e variazioni SOLO in punti base, come dice la docstring; la chiama il callback della panoramica dei rendimenti; nella dashboard è la tabella "Yields". HOW TO SAY IT: "yields_overview builds the yields table: name, maturity, current level in percent, its date, and the one-month and period changes in basis points."
    """Table of the yields of a market: level in % and changes in BASIS POINTS only."""
    table, instruments = yield_numbers(service, exchange_code, start, end)  # >> Calcola la tabella dei rendimenti.
    if table is None:  # >> Se non ci sono dati, ...
        return no_market_prices("yield")  # >> ... il chiamante riceve il messaggio dei prezzi mancanti.
    rows = []  # >> Lista vuota delle righe.
    for symbol, row in table.iterrows():  # >> Ciclo sulle righe della tabella: il simbolo e i suoi numeri.
        maturity = YIELD_MATURITIES.get(symbol.upper(), ("", None))[0]  # >> L'etichetta della scadenza del simbolo, per esempio "10Y", oppure vuota.
        date_text = "n/a" if pd.isna(row["date"]) else f"{row['date']:%Y-%m-%d}"  # >> La data del livello attuale come testo, oppure "n/a" se manca (pd.isna controlla un valore mancante).
        rows.append([security_label(instruments.get(symbol), symbol), maturity,  # >> Aggiunge la riga: il nome, la scadenza, ...
                     level(row["current"]), date_text,  # >> ... il livello attuale, la data, ...
                     bp(row["change_1m_bp"]), bp(row["change_period_bp"])])  # >> ... la variazione a un mese e quella nel periodo, in bp.
    titles = {"Current yield": "Last yield level of the selected period, in %",  # >> I suggerimenti delle intestazioni: il livello attuale ...
              "Change 1 month": "Change over the last month, in basis points (1 bp = 0.01%)",  # >> ... la variazione a un mese in punti base ...
              "Change in the period": "Change over the selected period, in basis points"}  # >> ... e la variazione nel periodo.
    return grid_table(["Yield", "Maturity", "Current yield", "Date", "Change 1 month",  # >> Il chiamante riceve la tabella con le sei intestazioni, ...
                       "Change in the period"], rows, titles)  # >> ... le righe e i suggerimenti.


def yield_stats_content(service, exchange_code, start, end):  # >> FUNZIONE: calcola le statistiche di mercato dei RENDIMENTI, in punti base e mai in %, e restituisce i 6 valori del blocco: messaggio, riquadri, istogramma, suo stile, tabella degli orizzonti, tabella dei mercati; la chiama il callback delle statistiche dei rendimenti; nella dashboard è il blocco "Yield statistics (basis points)". HOW TO SAY IT: "yield_stats_content computes the market statistics of the yields, always in basis points: the average and median change, the largest rise and fall, several horizons and a comparison with the other yield markets."
    """Market statistics of the YIELDS of a market, in basis points (never % returns):
    (message, kpis, distribution chart, chart style, horizons table, markets table)."""
    table, _instruments = yield_numbers(service, exchange_code, start, end)  # >> Calcola la tabella dei rendimenti; i titoli non servono, per questo _instruments.
    if table is None:  # >> Se non ci sono dati, ...
        return no_stats("No yields in the database for this market: no statistics.")  # >> ... il chiamante riceve il blocco vuoto con il messaggio.
    stats = rates.yield_stats(table)  # >> Le statistiche dei rendimenti con rates.yield_stats.
    if stats["count"] == 0:  # >> Se nessun rendimento ha valori nel periodo, ...
        return no_stats("No yield values in the selected period: no statistics.")  # >> ... il chiamante riceve il messaggio corrispondente.

    kpis = [  # >> La lista dei riquadri.
        kpi_card("Yields", str(stats["count"])),  # >> Quanti rendimenti.
        kpi_card("Mean change", bp(stats["mean_change_bp"])),  # >> La variazione media in bp.
        kpi_card("Median change", bp(stats["median_change_bp"])),  # >> La variazione mediana in bp.
        kpi_card("Std of changes", bp_size(stats["std_change_bp"])),  # >> La dispersione delle variazioni, senza segno.
        kpi_card(f"Largest rise: {stats['largest_rise']}", bp(stats["largest_rise_bp"])),  # >> Il rialzo maggiore, con il simbolo nell'etichetta.
        kpi_card(f"Largest fall: {stats['largest_fall']}", bp(stats["largest_fall_bp"])),  # >> Il ribasso maggiore.
        kpi_card("Mean volatility (bp, ann.)", bp_size(stats["mean_volatility_bp"])),  # >> La volatilità media annualizzata in bp.
        kpi_card("Mean level", level(stats["mean_level"])),  # >> Il livello medio dei rendimenti in %.
    ]
    # histogram of the changes in bp: shown only for markets with many yields
    figure, chart_style = distribution_chart(  # >> L'istogramma delle variazioni in bp: come dice il commento degli autori, compare solo per mercati con molti rendimenti; ...
        table["change_period_bp"].astype(float), stats["median_change_bp"],  # >> ... i valori della colonna delle variazioni e la mediana, ...
        "Distribution of the yield changes in the period", "Change in the period (bp)",  # >> ... il titolo del grafico e dell'asse x, ...
        percent=False)  # >> ... e percent=False, perché sono punti base e non percentuali.
    horizons = overview.horizon_summary(  # >> Il riepilogo per orizzonte delle variazioni, ...
        table, {h: rates.CHANGE_COLUMNS[h][0] for h in STATS_HORIZONS})  # >> ... per i quattro orizzonti, prendendo da rates.CHANGE_COLUMNS il nome della colonna di ognuno.

    names = other_markets(service, "fixed_income")  # >> I nomi di tutti i mercati del reddito fisso.
    by_market = {}  # >> Dizionario vuoto mercato -> livelli.
    for code in names:  # >> Ciclo sui mercati.
        levels = read_market_prices(service, code)  # >> I prezzi del mercato.
        levels = levels[[c for c in levels.columns if rates.is_yield(c)]]  # >> Solo i rendimenti.
        if not levels.empty:                     # markets without yields: left out  # >> Se ci sono rendimenti, ...; come dice il commento degli autori, i mercati senza rendimenti vengono esclusi.
            by_market[code] = levels  # >> ... li aggiunge al dizionario.
    markets = rates.yield_markets_summary(by_market, start, end)  # >> Il confronto tra mercati in punti base.
    markets = markets[markets["count"] > 0]  # >> Toglie i mercati senza valori.
    columns = [("Mean level", "mean_level", level, False),  # >> Le colonne della tabella dei mercati: il livello medio, non colorato, ...
               ("Mean change", "mean_change_bp", bp, True),  # >> ... la variazione media, colorata, ...
               ("Median change", "median_change_bp", bp, True),  # >> ... la variazione mediana, colorata, ...
               ("Mean volatility (bp, ann.)", "mean_volatility_bp", bp_size, False)]  # >> ... e la volatilità media, non colorata.
    return ("", kpis, figure, chart_style, horizons_table(horizons, bp),  # >> Il chiamante riceve nessun messaggio, i riquadri, l'istogramma, il suo stile, la tabella degli orizzonti in bp ...
            markets_table(markets, columns, exchange_code, names))  # >> ... e la tabella dei mercati.


def bond_etfs_overview(service, exchange_code, start, end):  # >> FUNZIONE: costruisce la tabella degli ETF obbligazionari di un mercato: prezzo, rendimento nel periodo, volatilità e rendimento da dividendo; la chiama il callback della panoramica degli ETF; nella dashboard è la tabella "Bond ETFs". HOW TO SAY IT: "bond_etfs_overview builds the table of the bond ETFs: last price, period return, volatility and dividend yield, best performer first."
    """Table of the bond ETFs of a market: price, period return, volatility, dividend yield."""
    numbers, instruments = etf_numbers(service, exchange_code, start, end)  # >> Calcola la tabella degli ETF.
    if numbers is None:  # >> Se non ci sono dati, ...
        return no_market_prices("bond ETF")  # >> ... il chiamante riceve il messaggio dei prezzi mancanti.
    rows = []  # >> Lista vuota delle righe.
    for symbol, row in numbers.iterrows():  # >> Ciclo sulle righe: simbolo e numeri.
        instrument = instruments.get(symbol)  # >> Il titolo corrispondente.
        currency = instrument.get("currency") if instrument else None  # >> La sua valuta, se il titolo è noto.
        rows.append([security_label(instrument, symbol),  # >> Aggiunge la riga: il nome, ...
                     money(row["last_price"], currency),  # >> ... l'ultimo prezzo con la valuta, ...
                     signed_pct(row["return_period"]),  # >> ... il rendimento nel periodo colorato, ...
                     pct(row["volatility"]),  # >> ... la volatilità, ...
                     fmt(row["dividend_yield_pct"], 2, 1, "%")])  # >> ... e il rendimento da dividendo, già in percentuale.
    titles = {"Return (period)": "Return of the price over the selected period",  # >> I suggerimenti delle intestazioni: il rendimento nel periodo, ...
              "Volatility (ann.)": "Annualised standard deviation of daily returns",  # >> ... la volatilità annualizzata, ...
              "Dividend yield": "Yearly distributions as a % of the price (n/a until the "  # >> ... e il rendimento da dividendo, con la nota degli autori ...
                                "ETF has been opened once in the detail view)"}  # >> ... che resta "n/a" finché i dividendi dell'ETF non sono nel database.
    return grid_table(["Bond ETF", "Last price", "Return (period)", "Volatility (ann.)",  # >> Il chiamante riceve la tabella con le cinque intestazioni, ...
                       "Dividend yield"], rows, titles)  # >> ... le righe e i suggerimenti.


# ---------------------------------------------------------------------- callbacks
def register_callbacks(app, service):  # >> FUNZIONE: collega tutti i callback della pagina Fixed Income: periodo, CSV del titolo, statistiche degli ETF (codice condiviso) e dei rendimenti, vista del singolo titolo (rendimento o ETF), curva, tabelle della panoramica e i due CSV del mercato; come dice la docstring, qui non c'è la sezione di confronto; la chiama create_app in ui/app.py attraverso MODULE; nella dashboard rende interattiva la pagina. HOW TO SAY IT: "register_callbacks of the fixed income page connects the period row, the market statistics, the single security view, which switches between a yield and a bond ETF, the yield curve, the overview tables and the CSV downloads."
    """Callbacks of the page: period, overview (yield curve, yields, bond ETFs), main
    view (yield or bond ETF) and the CSV downloads (no comparison section)."""
    register_period_callbacks(app, service, PREFIX)  # >> Collega i callback della riga del periodo.
    register_detail_download(app, service, PREFIX)  # >> Collega il callback del CSV del titolo scelto.
    # market statistics: bond ETFs in % (shared code), yields in basis points (below)
    register_price_stats_callbacks(app, service, PREFIX, f"{PREFIX}-etf-stats",  # >> Come dice il commento degli autori, le statistiche degli ETF in % usano il codice condiviso, con il nome "fi-etf-stats" e la classe "fixed_income", ...
                                   "fixed_income", keep=is_bond_etf)  # >> ... e keep=is_bond_etf, che tiene solo gli ETF ed esclude i rendimenti, altrimenti un livello come 4,25 verrebbe trattato come un prezzo.

    @app.callback(  # >> Registra il callback delle statistiche dei rendimenti in bp.
        *stats_outputs(f"{PREFIX}-yield-stats"),  # >> I 6 Output del blocco "fi-yield-stats".
        Input(f"{PREFIX}-exchange", "data"),  # >> Input: il codice del mercato.
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),  # >> Input: le due date del periodo.
    )
    def update_yield_stats(exchange_code, start, end):  # >> FUNZIONE: callback delle statistiche dei rendimenti; la esegue Dash quando cambiano mercato o date. HOW TO SAY IT: "update_yield_stats recomputes the yield statistics when the period changes."
        return yield_stats_content(service, exchange_code, start, end)  # >> Dash riceve i 6 valori di yield_stats_content.

    @app.callback(  # >> Registra il callback della vista del singolo titolo.
        Output(f"{PREFIX}-message", "children"),  # >> Output: il messaggio.
        Output(f"{PREFIX}-kpis", "children"),  # >> Output: i riquadri.
        Output(f"{PREFIX}-chart", "figure"),  # >> Output: il grafico principale.
        Output(f"{PREFIX}-risk-chart", "figure"),  # >> Output: il grafico del rischio.
        Output(f"{PREFIX}-risk-section", "style"),  # >> Output: lo stile della sezione del rischio, per nasconderla con i rendimenti.
        Output(f"{PREFIX}-income", "children"),  # >> Output: il contenuto della sezione dei dividendi.
        Output(f"{PREFIX}-income-section", "style"),  # >> Output: lo stile della sezione dei dividendi.
        Input(f"{PREFIX}-instrument", "value"),  # >> Input: il titolo scelto.
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),  # >> Input: le date del periodo.
        Input(f"{PREFIX}-freq", "value"),  # >> Input: la frequenza del grafico.
    )
    def update(instrument_id, start, end, frequency):  # >> FUNZIONE: callback della vista del singolo titolo: se il titolo è un rendimento mostra livello e variazioni in bp e nasconde rischio e dividendi; se è un ETF mostra la vista dei prezzi con il rischio e i dividendi; la esegue Dash; nella dashboard è la parte "Single security". HOW TO SAY IT: "update switches the single security view: a yield shows its level and basis-point changes, with no risk chart and no income, while a bond ETF shows the normal price view, the risk and its distributions."
        instrument, data = read_prices(service, instrument_id, start, end)  # >> Legge titolo e prezzi nel periodo.
        if instrument is None:  # >> Se il titolo non esiste, ...
            return "Security not found.", [], go.Figure(), go.Figure(), HIDDEN, None, HIDDEN  # >> ... Dash riceve il messaggio, figure vuote e sezioni nascoste.
        if rates.is_yield(instrument["symbol"]):  # >> Se il titolo è un rendimento, ...
            # a yield has no drawdown / volatility of returns and no income: hidden
            message, kpis, chart = yield_content(instrument, data, frequency)  # >> ... come dice il commento degli autori un rendimento non ha drawdown né volatilità dei rendimenti né dividendi: si calcolano solo messaggio, riquadri e grafico del livello, ...
            return message, kpis, chart, go.Figure(), HIDDEN, None, HIDDEN  # >> ... e Dash riceve questi valori con la sezione del rischio e quella dei dividendi nascoste.
        message, kpis, chart, risk_chart = price_view_content(instrument, data, frequency)  # >> Per un ETF, la vista dei prezzi condivisa con commodities.
        if message:   # no prices: show only the message  # >> Se c'è un messaggio, come dice il commento degli autori non ci sono prezzi e si mostra solo quello, ...
            return message, kpis, chart, risk_chart, HIDDEN, None, HIDDEN  # >> ... con le due sezioni nascoste. La riga seguente finisce con una barra e continua sulla 441: ...
        return message, kpis, chart, risk_chart, SHOWN, income_content(service, instrument), \
            SHOWN  # >> ... Dash riceve messaggio, riquadri, grafici, la sezione del rischio visibile, la tabella dei dividendi di income_content e la sua sezione visibile.

    @app.callback(  # >> Registra il callback della curva dei rendimenti.
        Output(f"{PREFIX}-curve-message", "children"),  # >> Output: il messaggio della curva.
        Output(f"{PREFIX}-curve-kpis", "children"),  # >> Output: i riquadri della curva.
        Output(f"{PREFIX}-curve-chart", "figure"),  # >> Output: il grafico della curva.
        Output(f"{PREFIX}-curve-box", "style"),  # >> Output: lo stile del Div del grafico.
        Input(f"{PREFIX}-exchange", "data"),  # >> Input: il codice del mercato; la curva non dipende dal periodo, quindi non ascolta le date.
    )
    def update_curve(exchange_code):  # >> FUNZIONE: callback della curva dei rendimenti, eseguito all'apertura della pagina; nella dashboard è il grafico "Yield curve". HOW TO SAY IT: "update_curve draws the yield curve of the market, or shows a message when there are fewer than three maturities."
        message, kpis, chart = curve_content(service, exchange_code)  # >> Calcola messaggio, riquadri e grafico.
        # no curve: only the message, not an empty chart
        return message, kpis, chart, HIDDEN if message else SHOWN  # >> Dash riceve i tre valori e lo stile: come dice il commento degli autori, senza curva si mostra solo il messaggio e il grafico vuoto resta nascosto.

    @app.callback(  # >> Registra il callback della tabella dei rendimenti.
        Output(f"{PREFIX}-ov-yields", "children"),  # >> Output: il contenuto del Div della tabella.
        Input(f"{PREFIX}-exchange", "data"),  # >> Input: il codice del mercato.
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),  # >> Input: le date del periodo.
    )
    def update_yields_overview(exchange_code, start, end):  # >> FUNZIONE: callback della tabella dei rendimenti, eseguito quando cambia il periodo. HOW TO SAY IT: "update_yields_overview rebuilds the yields table for the selected period."
        return yields_overview(service, exchange_code, start, end)  # >> Dash riceve la tabella costruita da yields_overview.

    @app.callback(  # >> Registra il callback della tabella degli ETF.
        Output(f"{PREFIX}-ov-etfs", "children"),  # >> Output: il contenuto del Div della tabella degli ETF.
        Input(f"{PREFIX}-exchange", "data"),  # >> Input: il codice del mercato.
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),  # >> Input: le date del periodo.
    )
    def update_etfs_overview(exchange_code, start, end):  # >> FUNZIONE: callback della tabella degli ETF, eseguito quando cambia il periodo. HOW TO SAY IT: "update_etfs_overview rebuilds the bond ETF table for the selected period."
        return bond_etfs_overview(service, exchange_code, start, end)  # >> Dash riceve la tabella costruita da bond_etfs_overview.

    # CSV of the yields table: levels in % and changes in BASIS POINTS (as the page)
    @app.callback(  # >> Registra il callback del CSV dei rendimenti: come dice il commento degli autori, livelli in % e variazioni in PUNTI BASE, come nella pagina.
        Output(f"{PREFIX}-yields-download", "data"),  # >> Output: il componente di download "fi-yields-download".
        Input(f"{PREFIX}-yields-download-btn", "n_clicks"),  # >> Input: i clic del pulsante "Yields CSV".
        State(f"{PREFIX}-exchange", "data"),  # >> State: il codice del mercato.
        State(f"{PREFIX}-dates", "start_date"), State(f"{PREFIX}-dates", "end_date"),  # >> State: le date del periodo.
        prevent_initial_call=True,  # >> Il callback non parte all'apertura della pagina, solo al clic.
    )
    def download_yields(_clicks, exchange_code, start, end):  # >> FUNZIONE: prepara il CSV dei rendimenti quando si clicca il pulsante; restituisce il file o no_update; la esegue Dash; nella dashboard è il pulsante "Yields CSV". HOW TO SAY IT: "download_yields creates the CSV of the yields table, with the same numbers as the page, in basis points."
        if not start or not end:  # >> Se manca una data, ...
            return no_update  # >> ... non succede niente.
        table, instruments = yield_numbers(service, exchange_code, start, end)  # >> Calcola la stessa tabella della pagina.
        if table is None or table.empty:  # >> Se non ci sono dati, ...
            return no_update  # >> ... non succede niente.
        names = {symbol: i["name"] or symbol for symbol, i in instruments.items()}  # >> Il dizionario simbolo -> nome.
        maturities = {symbol: YIELD_MATURITIES.get(symbol.upper(), ("", None))[0]  # >> Il dizionario simbolo -> etichetta della scadenza, ...
                      for symbol in table.index}  # >> ... per ogni simbolo della tabella.
        frame = yields_frame(table, exchange_code, start, end, names, maturities)  # >> Prepara la tabella del CSV con yields_frame di export.py.
        return dcc.send_bytes(to_csv_bytes(frame),  # >> Dash riceve il file, ...
                              export_filename(f"{exchange_code}_yields", start, end))  # >> ... con nome per esempio "UST_yields_2025-11-30_2026-11-30.csv".

    # CSV of the bond ETF table: the columns shown on the page, for the selected period
    @app.callback(  # >> Registra il callback del CSV degli ETF: come dice il commento degli autori, le colonne mostrate nella pagina per il periodo scelto.
        Output(f"{PREFIX}-etfs-download", "data"),  # >> Output: il componente di download "fi-etfs-download".
        Input(f"{PREFIX}-etfs-download-btn", "n_clicks"),  # >> Input: i clic del pulsante "Bond ETFs CSV".
        State(f"{PREFIX}-exchange", "data"),  # >> State: il codice del mercato.
        State(f"{PREFIX}-dates", "start_date"), State(f"{PREFIX}-dates", "end_date"),  # >> State: le date.
        prevent_initial_call=True,  # >> Non parte all'apertura della pagina.
    )
    def download_etfs(_clicks, exchange_code, start, end):  # >> FUNZIONE: prepara il CSV degli ETF quando si clicca il pulsante; la esegue Dash; nella dashboard è il pulsante "Bond ETFs CSV". HOW TO SAY IT: "download_etfs creates the CSV of the bond ETF table, with the returns over several horizons and the dividend yield."
        if not start or not end:  # >> Se manca una data, ...
            return no_update  # >> ... non succede niente.
        numbers, instruments = etf_numbers(service, exchange_code, start, end)  # >> Calcola la stessa tabella della pagina.
        if numbers is None or numbers.empty:  # >> Se non ci sono dati, ...
            return no_update  # >> ... non succede niente.
        # the columns of the table plus the horizons used by the statistics block
        shown = numbers[["last_price", "return_1m", "return_3m", "return_6m", "return_1y",  # >> Come dice il commento degli autori, le colonne della tabella più gli orizzonti usati dal blocco delle statistiche: ultimo prezzo, rendimenti a 1, 3, 6 mesi, 1 anno, ...
                         "return_period", "volatility", "dividend_yield_pct"]]  # >> ... nel periodo, volatilità e rendimento da dividendo.
        names = {symbol: i["name"] or symbol for symbol, i in instruments.items()}  # >> Il dizionario simbolo -> nome.
        currencies = {symbol: i["currency"] or "" for symbol, i in instruments.items()}  # >> Il dizionario simbolo -> valuta.
        frame = overview_frame(shown, exchange_code, start, end, names, currencies)  # >> Prepara la tabella del CSV con overview_frame, che converte i rendimenti in %.
        return dcc.send_bytes(to_csv_bytes(frame),  # >> Dash riceve il file, ...
                              export_filename(f"{exchange_code}_bond_etfs", start, end))  # >> ... con nome per esempio "UST_bond_etfs_...csv".


MODULE = Module(id="fixed_income", title="Fixed income", layout=layout,  # >> Crea MODULE con id "fixed_income": discover_modules lo trova e show_page lo usa per tutti i mercati del reddito fisso (UST, EUGOV, CORP).
                register_callbacks=register_callbacks)  # >> La funzione register_callbacks.
