"""Module Equity: ONE page for all the stock markets.

Selection bar: market (with its benchmark index) -> security, or "Whole market".
Period: preset buttons + date range picker (the picker is the single source of truth:
the buttons only set its dates). Charts: prices, cumulative return, log return.
Details of one security: performance over fixed horizons, financial indicators
(P/E, EPS, P/B...), dividends and the comparison with a benchmark.

The page reads ONLY from the database (auto_update=False): it never contacts the provider.
All the calculations are in src/analytics and src/export (shared with the desktop app).
Analytics returns DECIMALS (0.05 = 5%): this page shows them as % with pct() and with
the ".1%" axis format of Plotly.

Ids of the components start with "eq-" to avoid clashes with other modules.
"""
from typing import Any, Optional  # >> Importa Any e Optional, etichette di tipo.

import pandas as pd  # >> Importa pandas con il nome pd, per le tabelle e le date.
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome go, per i grafici del rendimento cumulato, del rendimento logaritmico e dell'istogramma.
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update  # >> Importa da Dash html e dcc per i componenti, Input, Output e State per i callback, ALL per i pulsanti di periodo, ctx per sapere cosa ha fatto scattare un callback e no_update.

from src.analytics import dividends as dividend_analytics   # "dividends" is also a callback name  # >> Importa dividends.py di analytics con il nome dividend_analytics: come dice il commento degli autori, "dividends" è anche il nome di un callback di questo file, e due nomi uguali si sovrascriverebbero.
from src.analytics import performance, periods, returns, risk  # >> Importa performance (Sharpe), periods (periodi), returns (rendimenti) e risk (volatilità, drawdown, beta) da analytics.
from src.analytics.periods import PRESETS, clamp_range, period_bounds  # >> Importa da periods.py la lista dei pulsanti di periodo, la correzione delle date e il calcolo di inizio e fine di un periodo.
from src.analytics.stats import market_stats, summary_stats  # >> Importa da stats.py le statistiche di tutto il mercato e quelle di un singolo titolo.
from src.config import FREQUENCIES, RISK_FREE  # >> Importa le frequenze del grafico e il tasso senza rischio del 2%.
from src.export import export_filename, market_frame, security_frame, to_csv_bytes  # >> Importa da export.py le funzioni dei CSV: nome del file, tabella del mercato, tabella del titolo e byte del file.
from src.modules import Module  # >> Importa Module, il contratto della pagina.
from src.modules._common import price_figure  # >> Importa price_figure, il grafico dei prezzi con i volumi.
from src.modules._compare import compare_layout, register_compare_callbacks  # >> Importa la sezione di confronto e i suoi callback.
from src.ui.components import fmt, grid_table, key_value_table, kpi_card, pct, tone_of  # >> Importa da components.py formattatori, tabelle, riquadri e colori.

WHOLE_MARKET = "ALL"            # value of the "Whole market" option of the security menu  # >> Crea WHOLE_MARKET = "ALL", come dice il commento degli autori il valore della voce "Whole market" nel menu dei titoli: quando è scelta, la pagina mostra le statistiche di tutto il mercato invece di un titolo.
DEFAULT_PRESET = "1 year"  # >> Crea DEFAULT_PRESET = "1 year", il periodo selezionato all'apertura della pagina.
CHARTS = {"price": "Prices", "cumulative": "Cumulative return %", "log": "Log return"}  # >> Crea CHARTS, il dizionario dei tre tipi di grafico che l'utente può scegliere: prezzi, rendimento cumulato in % e rendimento logaritmico.
HIDDEN = {"display": "none"}  # >> Lo stile CSS che nasconde un elemento.


# ------------------------------------------------------------ reading the database
def _instrument(service, value) -> Optional[dict]:  # >> FUNZIONE: restituisce il titolo scelto nel menu, oppure None se è scelto "Whole market" o niente; la usano i callback di questo file; nella dashboard decide se la pagina mostra un titolo o tutto il mercato. HOW TO SAY IT: "_instrument returns the selected security, or None when the user chose the whole market."
    """Selected security, or None for "Whole market" / empty selection."""
    if value in (None, WHOLE_MARKET):  # >> Se il valore è None o "ALL", ...
        return None  # >> ... il chiamante riceve None.
    return service.repo.get_instrument_by_id(int(value))  # >> Altrimenti legge il titolo dal suo id; int() serve perché il valore del menu può arrivare come testo.


def _prices(service, instrument: dict, start: Any = None, end: Any = None) -> pd.DataFrame:  # >> FUNZIONE: legge dal database i prezzi giornalieri di un titolo, facoltativamente tra due date, senza mai chiamare la fonte, come dice la docstring; la usano le funzioni e i callback di questo file; nella dashboard sono i dati dei grafici del titolo. HOW TO SAY IT: "_prices reads the daily prices of a security from the database only."
    """Daily prices of a security from the database (the provider is never called)."""
    return service.get_prices(instrument["symbol"], instrument["exchange_code"],  # >> Il chiamante riceve la tabella dei prezzi letta con get_prices del servizio, ...
                              start=start, end=end, auto_update=False)  # >> ... tra start ed end e con auto_update=False.


def _market_prices(service, market: str, start: Any = None, end: Any = None) -> pd.DataFrame:  # >> FUNZIONE: restituisce la tabella larga (data per simbolo) dei titoli di un mercato, senza l'indice di riferimento, usando la chiusura rettificata dove c'è; la usano i callback della vista "Whole market"; nella dashboard sono i dati delle statistiche di tutto il mercato. HOW TO SAY IT: "_market_prices reads the prices of all the securities of a market, preferring the adjusted close when it exists, so dividends do not look like price falls."
    """Wide table (date x symbol) of the securities of a market, benchmark excluded."""
    close = service.get_market_prices(market, start, end, "close")  # >> Le chiusure di tutti i titoli del mercato nel periodo.
    if close.empty:  # >> Se non ce ne sono, ...
        return close  # >> ... il chiamante riceve la tabella vuota.
    return returns.prefer_adjusted(service.get_market_prices(market, start, end, "adj_close"),  # >> Il chiamante riceve, per ogni simbolo, la chiusura rettificata se ha valori, altrimenti la chiusura normale, ...
                                   close)  # >> ... scelta da returns.prefer_adjusted.


def _benchmark(service, market: str, start: Any, end: Any) -> tuple[Optional[dict], pd.Series]:  # >> FUNZIONE: restituisce l'indice di riferimento del mercato e i suoi prezzi nel periodo, oppure (None, serie vuota); la usano i callback dei grafici e della performance; nella dashboard è la linea dell'indice nei grafici e il confronto nelle tabelle. HOW TO SAY IT: "_benchmark returns the benchmark index of the market and its prices in the period."
    """(benchmark index of the market or None, its prices in the period)."""
    bench = service.repo.get_benchmark(market) if market else None  # >> L'indice del mercato con repo.get_benchmark, oppure None se non c'è un mercato.
    if bench is None:  # >> Se il mercato non ha un indice, ...
        return None, pd.Series(dtype=float)  # >> ... il chiamante riceve None e una serie vuota.
    return bench, returns.pick_price(_prices(service, bench, start, end))  # >> Il chiamante riceve l'indice e i suoi prezzi, con la colonna scelta da pick_price.


def _date_range(service, market: str, value) -> tuple[Any, Any]:  # >> FUNZIONE: restituisce la prima e l'ultima data con prezzi per la selezione, un titolo o tutto il mercato, oppure (None, None); la usa il callback del periodo per i limiti del calendario; nella dashboard decide quali date si possono scegliere. HOW TO SAY IT: "_date_range returns the first and last date with prices for the current selection, which become the limits of the date picker."
    """(first, last) date with prices for the selection, or (None, None) without data."""
    instrument = _instrument(service, value)  # >> Il titolo scelto, oppure None.
    if instrument is not None:  # >> Se è scelto un titolo, ...
        index = returns.pick_price(_prices(service, instrument)).index  # >> ... le date dei suoi prezzi.
    elif market:  # >> Se invece è scelto "Whole market" e c'è un mercato, ...
        index = service.get_market_prices(market).index  # >> ... le date dei prezzi di tutto il mercato.
    else:  # >> Altrimenti, ...
        index = pd.DatetimeIndex([])  # >> ... un indice di date vuoto.
    return (index.min(), index.max()) if len(index) else (None, None)  # >> Il chiamante riceve la data minima e massima, oppure (None, None) se non ci sono date.


def _iso(date: Any) -> Optional[str]:  # >> FUNZIONE: scrive una data come testo AAAA-MM-GG per il selettore delle date, oppure None; la usano i callback di questo file; nella dashboard sono le date del calendario. HOW TO SAY IT: "_iso writes a date in the format of the date picker."
    return None if date is None else pd.Timestamp(date).strftime("%Y-%m-%d")  # >> Il chiamante riceve None se la data manca, altrimenti la data come testo.


def _money(value: Any, currency: Optional[str]) -> str:  # >> FUNZIONE: scrive un valore con la sua valuta, per esempio "14.20 EUR"; come dice la docstring i prezzi di Londra sono in pence ("GBp"); la usano i callback di questo file; nella dashboard sono i prezzi delle tabelle. HOW TO SAY IT: "_money writes a value with its currency; London prices are in pence."
    """Absolute value with its currency (London prices are in pence: 'GBp')."""
    text = fmt(value)  # >> Il numero formattato.
    return text if text == "n/a" or not currency else f"{text} {currency}"  # >> Il chiamante riceve il numero da solo se è "n/a" o non c'è la valuta, altrimenti numero e valuta.


# ----------------------------------------------------------------------- layout
def market_options(service) -> list[dict]:  # >> FUNZIONE: costruisce le voci del menu dei mercati azionari, con il nome dell'indice di riferimento nell'etichetta quando esiste, per esempio "Borsa Italiana (BIT) - benchmark: FTSE MIB"; la chiama layout; nella dashboard è il menu "Index / Market". HOW TO SAY IT: "market_options lists the equity markets for the market menu, showing each market's benchmark index in the label."
    """Equity markets, with the benchmark index in the label when it exists."""
    options = []  # >> Lista vuota delle voci.
    for exchange in service.repo.get_exchanges(asset_class="equity"):  # >> Ciclo sui mercati della classe "equity".
        bench = service.repo.get_benchmark(exchange["code"])  # >> L'indice di riferimento del mercato.
        label = f"{exchange['name']} ({exchange['code']})"  # >> L'etichetta: nome e codice del mercato.
        if bench:  # >> Se c'è un indice, ...
            label += f" - benchmark: {bench['name']}"  # >> ... aggiunge " - benchmark: " e il nome dell'indice.
        options.append({"label": label, "value": exchange["code"]})  # >> Aggiunge la voce con l'etichetta e il codice del mercato come valore.
    return options  # >> Il chiamante riceve la lista delle voci.


def security_options(service, market: str) -> list[dict]:  # >> FUNZIONE: costruisce le voci del menu dei titoli: prima "Whole market", poi i titoli del mercato, senza l'indice; la usano layout e il callback che cambia mercato; nella dashboard è il menu "Security". HOW TO SAY IT: "security_options lists Whole market first and then every security of the market."
    """'Whole market' first, then the securities of the market (benchmark excluded)."""
    return [{"label": "Whole market", "value": WHOLE_MARKET}] + [  # >> Il chiamante riceve una lista con la voce "Whole market" (valore "ALL") unita con + alla lista seguente: ...
        {"label": f"{i['name'] or i['symbol']} ({i['symbol']})", "value": i["id"]}  # >> ... una voce "nome (simbolo)" con l'id come valore per ogni titolo ...
        for i in service.repo.get_instruments(exchange_code=market)]  # >> ... del mercato letto dal database.


def layout(exchange, service):  # >> FUNZIONE: costruisce la pagina Equity: titolo, barra con il menu del mercato, il menu del titolo e il CSV, riga del periodo, scelta del grafico, i blocchi del singolo titolo e del mercato intero, e la sezione di confronto; la chiama show_page in ui/app.py attraverso MODULE per tutti i mercati azionari; nella dashboard è la pagina Equity. HOW TO SAY IT: "layout builds the equity page: a market and security selector, the period row, the charts and, depending on the selection, the details of one security or the statistics of the whole market, plus the comparison section."
    market = exchange["code"]  # >> Il codice del mercato aperto, per esempio "BIT".
    return html.Div([  # >> show_page riceve un Div con tutti i componenti seguenti.
        html.H2("Equity markets"),  # >> Il titolo "Equity markets".
        html.P("Choose a market (with its benchmark index) and a security, or the whole "  # >> La spiegazione: scegliere un mercato con il suo indice e un titolo, o tutto il ...
               "market. Move the mouse over a name to read what it means.", className="hint"),  # >> ... mercato, e l'invito a passare il mouse sui nomi; stile dei suggerimenti.

        # selection bar: market -> security, download
        html.Div([  # >> Come dice il commento degli autori, la barra di selezione: mercato, titolo, download.
            html.Div([  # >> Il blocco del mercato.
                html.Label("Index / Market", className="field-label"),  # >> L'etichetta "Index / Market".
                dcc.Dropdown(id="eq-market", options=market_options(service), value=market,  # >> Il menu dei mercati con id "eq-market", le voci di market_options e il mercato della pagina già selezionato; ...
                             clearable=False),  # >> ... senza possibilità di svuotarlo.
            ], className="control control-wide"),  # >> Chiude il blocco, largo.
            html.Div([  # >> Il blocco del titolo.
                html.Label("Security", className="field-label"),  # >> L'etichetta "Security".
                dcc.Dropdown(id="eq-instrument", options=security_options(service, market),  # >> Il menu dei titoli con id "eq-instrument" e le voci del mercato; ...
                             value=WHOLE_MARKET, clearable=False,  # >> ... "Whole market" già selezionato, così la pagina si apre sulle statistiche del mercato; ...
                             placeholder="Search a security..."),  # >> ... con il testo grigio di ricerca.
            ], className="control control-wide"),  # >> Chiude il blocco.
            html.Div([  # >> Il blocco del download.
                html.Button("Download CSV", id="eq-download-btn", className="download-btn"),  # >> Il pulsante "Download CSV" con id "eq-download-btn".
                dcc.Download(id="eq-download"),  # >> Il componente invisibile di download "eq-download".
            ], className="control"),  # >> Chiude il blocco con la classe "control".
        ], className="controls"),  # >> Chiude la barra di selezione con la classe "controls".

        # period: preset buttons on the left, custom dates on the right
        html.Div([  # >> Come dice il commento degli autori, la riga del periodo: pulsanti preimpostati a sinistra, date personalizzate a destra.
            html.Div([  # >> Il blocco dei pulsanti.
                html.Label("Period", className="field-label"),  # >> L'etichetta "Period".
                html.Div([html.Button(p, id={"type": "eq-preset", "index": p}, n_clicks=0,  # >> Un pulsante per ogni periodo di PRESETS, creato con una list comprehension, con id a dizionario {"type": "eq-preset", "index": periodo} così un solo callback li ascolta tutti con ALL; ...
                                      className="period-btn") for p in PRESETS],  # >> ... con la classe "period-btn".
                         className="period-buttons"),  # >> I pulsanti in fila.
            ], className="control"),  # >> Chiude il blocco.
            html.Div([  # >> Il blocco delle date personalizzate.
                html.Label("Custom period", className="field-label"),  # >> L'etichetta "Custom period".
                dcc.DatePickerRange(id="eq-dates", display_format="YYYY-MM-DD",  # >> Il selettore di un intervallo di date con id "eq-dates": come dice la docstring del file è l'unica "fonte di verità" del periodo, e tutti i callback leggono le sue date; formato AAAA-MM-GG; ...
                                    start_date_placeholder_text="From",  # >> ... il testo grigio "From", ...
                                    end_date_placeholder_text="To",  # >> ... e "To"; ...
                                    minimum_nights=0, updatemode="bothdates"),  # >> ... inizio e fine possono coincidere, e il valore si aggiorna solo quando entrambe le date sono scelte.
            ], className="control"),  # >> Chiude il blocco.
            dcc.Store(id="eq-preset", data=DEFAULT_PRESET),  # >> La memoria invisibile del periodo preimpostato in uso, all'inizio "1 year".
        ], className="controls period-row"),  # >> Chiude la riga del periodo.

        # benchmark index of the market (only for "Whole market", hidden when the
        # market has no benchmark with prices): same key numbers and price chart as a
        # single security. It has its own frequency selector, because the one of the
        # security chart is hidden for "Whole market".
        html.Div([  # >> Come spiegano i commenti degli autori, la sezione dell'indice di riferimento del mercato, mostrata solo per "Whole market" e nascosta se il mercato non ha un indice con prezzi, con gli stessi numeri chiave e grafico di un titolo e un suo selettore della frequenza.
            html.H3(id="eq-index-title"),  # >> Il titolo della sezione, "eq-index-title", scritto dal callback con il nome dell'indice.
            html.Div(id="eq-index-kpis", className="kpi-row"),  # >> I riquadri dei numeri chiave dell'indice.
            html.Div([  # >> Il blocco del selettore della frequenza dell'indice: ...
                html.Span("Prices chart frequency", className="field-label inline-label"),  # >> ... l'etichetta "Prices chart frequency", ...
                dcc.RadioItems(id="eq-index-freq", value="D", inline=True, className="choice",  # >> ... e le scelte della frequenza con id "eq-index-freq", giornaliera di default, ...
                               options=[{"label": k, "value": v} for k, v in FREQUENCIES.items()]),  # >> ... una per ogni frequenza di config.
            ], className="inline-control"),  # >> Chiude il blocco, in linea.
            dcc.Graph(id="eq-index-chart"),  # >> Il grafico dei prezzi dell'indice, "eq-index-chart".
        ], id="eq-index-section", style=HIDDEN),  # >> Chiude la sezione con id "eq-index-section", nascosta all'inizio.

        html.Div(id="eq-message", className="error"),  # >> Il Div del messaggio, "eq-message".
        html.Div(id="eq-kpis", className="kpi-row"),  # >> I riquadri dei numeri chiave del titolo o del mercato, "eq-kpis".

        # chart selector (one chart at a time, same space)
        html.Div([  # >> Come dice il commento degli autori, la scelta del grafico: uno alla volta, nello stesso spazio.
            dcc.RadioItems(id="eq-chart-type", value="price", inline=True, className="choice",  # >> Le tre scelte del tipo di grafico, con id "eq-chart-type" e "price" di default, ...
                           options=[{"label": v, "value": k} for k, v in CHARTS.items()]),  # >> ... una per ogni voce di CHARTS, con il nome come etichetta e la chiave come valore.
            dcc.Checklist(id="eq-benchmark", value=[], inline=True, className="choice",  # >> dcc.Checklist, una casella da spuntare, con id "eq-benchmark": vuota di default (value=[]), ...
                          options=[{"label": "Compare with the benchmark", "value": "on"}]),  # >> ... con l'unica voce "Compare with the benchmark", che aggiunge l'indice al grafico del rendimento cumulato.
            html.Div([  # >> Il blocco della frequenza del grafico del titolo: ...
                html.Span("Prices chart frequency", className="field-label inline-label"),  # >> ... l'etichetta, ...
                dcc.RadioItems(id="eq-freq", value="D", inline=True, className="choice",  # >> ... e le scelte con id "eq-freq", ...
                               options=[{"label": k, "value": v} for k, v in FREQUENCIES.items()]),  # >> ... una per frequenza.
            ], className="inline-control"),  # >> Chiude il blocco.
        ], id="eq-chart-controls", className="chart-controls"),  # >> Chiude i controlli del grafico con id "eq-chart-controls", che il callback nasconde per "Whole market".
        dcc.Graph(id="eq-chart"),  # >> Il grafico principale, "eq-chart".
        html.Div(id="eq-market-table"),  # >> Il Div della tabella di tutto il mercato, "eq-market-table", riempito solo per "Whole market".

        # details of one security (hidden for "Whole market")
        html.Div([  # >> Come dice il commento degli autori, i dettagli del singolo titolo, nascosti per "Whole market": ...
            html.H3("Performance"),  # >> ... il titolo "Performance", ...
            html.Div(id="eq-performance"),  # >> ... e il Div della tabella dei rendimenti per orizzonte, "eq-performance".
            
            html.H3("Financial indicators"),  # >> Il titolo "Financial indicators", ...
            html.Div(id="eq-indicators"),  # >> ... e il Div della tabella dei fondamentali, "eq-indicators".
            html.H3("Dividends"),  # >> Il titolo "Dividends", ...
            html.Div(id="eq-dividends-summary"),  # >> ... il Div del riepilogo dei dividendi, ...
            dcc.Graph(id="eq-dividends-chart"),  # >> ... e il grafico dei dividendi.
            compare_layout("eq", service, exchange),  # >> La sezione di confronto completa, con prefisso "eq".
        ], id="eq-details"),  # >> Chiude i dettagli con id "eq-details".
    ], className="panel")  # >> Chiude la pagina con la classe "panel".


# ------------------------------------------------------------------ page content
def _security_view(service, value, start, end, market: str) -> dict:  # >> FUNZIONE: raccoglie tutto quello che serve per mostrare un titolo nel periodo: il titolo, i suoi prezzi, la serie di prezzo scelta, l'indice e i suoi prezzi; come dice la docstring la usano sia la pagina sia il CSV, così coincidono; la usano i callback di questo file; nella dashboard è la base della vista del singolo titolo. HOW TO SAY IT: "_security_view collects everything shown for one security in the period, so the page and the CSV always use the same data."
    """Everything shown for one security in the period (used by the page AND the CSV)."""
    instrument = _instrument(service, value)  # >> Il titolo scelto, oppure None.
    data = _prices(service, instrument, start, end) if instrument and start else pd.DataFrame()  # >> I prezzi del titolo nel periodo, oppure una tabella vuota se non c'è un titolo o una data di inizio.
    bench, bench_prices = _benchmark(service, market, start, end)  # >> L'indice di riferimento del mercato e i suoi prezzi.
    return {"instrument": instrument, "data": data, "prices": returns.pick_price(data),  # >> Il chiamante riceve un dizionario con titolo, prezzi completi, serie di prezzo scelta, ...
            "benchmark": bench, "benchmark_prices": bench_prices}  # >> ... indice e prezzi dell'indice.


def _security_figure(view: dict, chart: str, frequency: str, with_benchmark: bool) -> go.Figure:  # >> FUNZIONE: disegna il grafico del titolo scelto con la casella "chart": il rendimento cumulato (eventualmente con l'indice), il rendimento logaritmico giornaliero oppure i prezzi con i volumi; la usa il callback del grafico; nella dashboard è il grafico principale della pagina Equity. HOW TO SAY IT: "_security_figure draws the chart chosen by the user: the cumulative return, optionally against the benchmark rebased on the same day, the daily log return, or the price with the volumes."
    instrument, prices = view["instrument"], view["prices"]  # >> Il titolo e la sua serie di prezzo.
    title = f"{instrument['name'] or instrument['symbol']} - {instrument['symbol']}"  # >> Il titolo del grafico, "nome - simbolo".
    if chart == "cumulative":  # >> Se è scelto il rendimento cumulato, ...
        # C_t = P_t / P_0 - 1: change from the first day of the period (starts at 0)
        figure = go.Figure(go.Scatter(x=prices.index, y=returns.rebased_return(prices),  # >> ... come dice il commento degli autori C_t = P_t / P_0 - 1, la variazione dal primo giorno che parte da 0: crea il grafico con la linea del rendimento dal primo giorno, ...
                                      name=instrument["symbol"]))  # >> ... con il simbolo come nome.
        if with_benchmark:  # >> Se è spuntato il confronto con l'indice, ...
            bench, bench_prices = view["benchmark"], view["benchmark_prices"]  # >> ... prende l'indice e i suoi prezzi, ...
            bench_prices = bench_prices[bench_prices.index >= prices.index[0]]  # >> ... dal primo giorno del titolo in poi.
            if bench is None or bench_prices.empty:  # >> Se l'indice non c'è o non ha prezzi, ...
                title += "  (benchmark: n/a)"  # >> ... lo dice nel titolo del grafico.
            else:  # rebased on the same first day: both lines start at 0%  # >> Altrimenti, come dice il commento degli autori, l'indice è ribasato sullo stesso primo giorno e le due linee partono da 0%: ...
                figure.add_scatter(x=bench_prices.index,  # >> ... aggiunge la linea dell'indice, ...
                                   y=returns.rebased_return(bench_prices),  # >> ... con il suo rendimento dal primo giorno, ...
                                   name=f"{bench['name']} ({bench['symbol']})")  # >> ... e il suo nome.
        figure.update_layout(title=f"{title} - cumulative return", yaxis_title="Return",  # >> Il titolo con "cumulative return", l'asse y "Return" ...
                             yaxis_tickformat=".1%", showlegend=True)  # >> ... in percentuale con un decimale, e la legenda.
        return figure  # >> Il chiamante riceve il grafico.
    if chart == "log":  # >> Se è scelto il rendimento logaritmico, ...
        # r_t = ln(P_t / P_{t-1}): daily log return (prices <= 0 or missing are skipped)
        log_r = returns.log_returns(prices)          # no value on the first day  # >> ... come dice il commento degli autori r_t = ln(P_t / P_t-1), il rendimento logaritmico giornaliero, che non ha un valore il primo giorno.
        figure = go.Figure(go.Scatter(x=log_r.index, y=log_r, name="Log return", mode="lines"))  # >> Il grafico a linee dei rendimenti logaritmici.
        figure.update_layout(title=f"{title} - daily log return",  # >> Il titolo con "daily log return", ...
                             yaxis_title="ln(P_t / P_t-1)", showlegend=False)  # >> ... l'asse y con la formula e nessuna legenda.
        return figure  # >> Il chiamante riceve il grafico.
    bars = view["data"].loc[prices.index].copy()  # >> Altrimenti, il grafico dei prezzi: prende le righe della tabella completa nelle date della serie scelta e le copia.
    bars["close"] = prices                       # adj_close when available, else close  # >> Sostituisce la chiusura con la serie scelta, come dice il commento degli autori la chiusura rettificata se c'è, altrimenti quella normale.
    currency = instrument.get("currency")  # >> La valuta del titolo.
    return price_figure(returns.resample_ohlcv(bars, frequency), title,  # >> Il chiamante riceve il grafico dei prezzi con i volumi, con le barre riportate alla frequenza scelta, il titolo, ...
                        f"Price ({currency})" if currency else "Price",  # >> ... il titolo dell'asse y con la valuta, ...
                        show_missing_volume=True)  # >> ... e la scritta "Volume: N/D" se mancano i volumi.


def _security_kpis(prices: pd.Series, currency: Optional[str]) -> list:  # >> FUNZIONE: costruisce i sette riquadri dei numeri chiave di un titolo: ultimo prezzo, rendimento, volatilità, massimo e minimo del periodo, massimo drawdown e Sharpe; la usano i callback del titolo e dell'indice; nella dashboard è la riga dei riquadri sopra il grafico. HOW TO SAY IT: "_security_kpis builds the seven key number cards of a security, from the last price to the Sharpe ratio."
    stats = summary_stats(prices)  # >> I numeri chiave del titolo con summary_stats.
    daily = returns.simple_returns(prices)  # >> I rendimenti giornalieri.
    return [  # >> Il chiamante riceve la lista dei riquadri: ...
        kpi_card("Last price", _money(stats["last"], currency)),  # >> ... l'ultimo prezzo con la valuta, ...
        kpi_card("Return", pct(stats["total_return"]), tone_of(stats["total_return"])),  # >> ... il rendimento colorato, ...
        kpi_card("Volatility (ann.)", pct(stats["volatility"])),  # >> ... la volatilità annualizzata, ...
        kpi_card("Period high", _money(stats["high"], currency)),  # >> ... il massimo del periodo, ...
        kpi_card("Period low", _money(stats["low"], currency)),  # >> ... il minimo del periodo, ...
        kpi_card("Max drawdown", pct(risk.max_drawdown(prices)), "negative"),  # >> ... il massimo drawdown, rosso, ...
        kpi_card("Sharpe", fmt(performance.sharpe_ratio(daily, RISK_FREE))),  # >> ... e lo Sharpe ratio con il 2% di tasso senza rischio.
    ]


def _market_view(service, market: str, start, end) -> dict:  # >> FUNZIONE: calcola le statistiche di tutto il mercato nel periodo: la tabella per titolo, il riepilogo, i nomi, le valute, l'indice e le sue statistiche; come dice la docstring la usano sia la pagina sia il CSV; la usano il callback update e quello del download; nella dashboard è la base della vista "Whole market". HOW TO SAY IT: "_market_view computes the statistics of the whole market in the period, including the securities without prices, so the page and the CSV always match."
    """Statistics of the whole market in the period (used by the page AND the CSV)."""
    instruments = service.repo.get_instruments(exchange_code=market)  # >> I titoli del mercato, senza l'indice.
    names = {i["symbol"]: i["name"] or i["symbol"] for i in instruments}  # >> Il dizionario simbolo -> nome, con il simbolo come riserva.
    currencies = {i["symbol"]: i["currency"] or "" for i in instruments}  # >> Il dizionario simbolo -> valuta.
    wide = _market_prices(service, market, start, end) if start else pd.DataFrame()  # >> La tabella larga dei prezzi del mercato nel periodo, oppure vuota se non c'è una data di inizio.
    if not wide.empty:  # every security of the market, also those without prices (n/a)  # >> Se ci sono prezzi, come dice il commento degli autori aggiunge tutti i titoli del mercato, anche quelli senza prezzi, che compariranno con "n/a": ...
        wide = wide.reindex(columns=list(dict.fromkeys([*wide.columns, *names])))  # >> ... reindex con le colonne esistenti più i simboli di tutti i titoli, senza doppioni grazie a dict.fromkeys.
    table, summary = market_stats(wide)  # >> Calcola tabella e riepilogo con market_stats.
    bench, bench_prices = _benchmark(service, market, start, end)  # >> L'indice del mercato e i suoi prezzi.
    return {"table": table, "summary": summary, "names": names, "currencies": currencies,  # >> Il chiamante riceve un dizionario con tabella, riepilogo, nomi, valute, ...
            "benchmark": bench, "benchmark_stats": summary_stats(bench_prices)}  # >> ... l'indice e le statistiche dei suoi prezzi.


def _market_content(view: dict, start, end) -> tuple[list, go.Figure, Any]:  # >> FUNZIONE: costruisce il contenuto della vista "Whole market": i riquadri (numero di titoli, rendimento medio e mediano, volatilità media, rendimento dell'indice), l'istogramma dei rendimenti con le linee della mediana e dell'indice, e la tabella di tutti i titoli; la usa il callback update; nella dashboard è la vista "Whole market" della pagina Equity. HOW TO SAY IT: "_market_content builds the whole market view: key numbers across the securities, a histogram of their returns with the median and the benchmark marked, and a table of every security."
    summary, table, bench = view["summary"], view["table"], view["benchmark"]  # >> Riepilogo, tabella e indice dalla vista.
    bench_return = view["benchmark_stats"]["total_return"]  # >> Il rendimento dell'indice nel periodo.
    kpis = [  # >> La lista dei riquadri: ...
        kpi_card("Securities", str(summary["count"])),  # >> ... il numero di titoli con un rendimento, ...
        kpi_card("Mean return", pct(summary["mean_return"]), tone_of(summary["mean_return"])),  # >> ... il rendimento medio, colorato, ...
        kpi_card("Median return", pct(summary["median_return"]),  # >> ... il rendimento mediano, ...
                 tone_of(summary["median_return"])),  # >> ... colorato, ...
        kpi_card("Mean volatility (ann.)", pct(summary["mean_volatility"])),  # >> ... la volatilità media, ...
        kpi_card(f"Benchmark {bench['symbol']}" if bench else "Benchmark",  # >> ... e il rendimento dell'indice, con il suo simbolo nell'etichetta se c'è, ...
                 pct(bench_return), tone_of(bench_return)),  # >> ... colorato.
    ]
    valid = table.dropna(subset=["total_return"])  # >> I titoli con un rendimento.
    figure = go.Figure(go.Histogram(x=valid["total_return"], nbinsx=20, name="Securities"))  # >> L'istogramma dei rendimenti dei titoli, in 20 intervalli.
    if summary["median_return"] is not None:  # >> Se la mediana è nota, ...
        figure.add_vline(x=summary["median_return"], line_dash="dash",  # >> ... una linea verticale tratteggiata sulla mediana, ...
                         annotation_text="median")  # >> ... con l'etichetta "median".
    if bench_return is not None:  # >> Se il rendimento dell'indice è noto, ...
        figure.add_vline(x=bench_return, line_dash="dot", annotation_text="benchmark",  # >> ... una linea a puntini sul rendimento dell'indice, con l'etichetta "benchmark" ...
                         annotation_position="bottom right")  # >> ... in basso a destra, così non si sovrappone a quella della mediana; si vede subito quanti titoli hanno fatto meglio dell'indice.
    figure.update_layout(  # >> L'aspetto del grafico: ...
        title=f"Distribution of the returns of the securities, {_iso(start)} - {_iso(end)}",  # >> ... il titolo con il periodo, ...
        xaxis_title="Return in the period", yaxis_title="Number of securities",  # >> ... i titoli degli assi, ...
        xaxis_tickformat=".0%", showlegend=False, hovermode="closest")  # >> ... l'asse x in percentuale, nessuna legenda e suggerimento della barra più vicina.
    rows = [[f"{view['names'].get(r.symbol, r.symbol)} ({r.symbol})",  # >> Le righe della tabella con una list comprehension: nome e simbolo, ...
             html.Span(pct(r.total_return), className=tone_of(r.total_return)),  # >> ... il rendimento colorato, ...
             pct(r.volatility),  # >> ... la volatilità, ...
             _money(r.last_price, view["currencies"].get(r.symbol))]  # >> ... e l'ultimo prezzo con la valuta, ...
            for r in table.itertuples()]  # >> ... per ogni riga della tabella, letta con itertuples.
    # number of observations: in the tooltip of the row, not in a column
    row_titles = [f"{r.observations} trading days in the selected period" if r.observations  # >> Come dice il commento degli autori, il numero di giorni di borsa va nel suggerimento della riga e non in una colonna: il testo dei suggerimenti, ...
                  else "No prices in the selected period" for r in table.itertuples()]  # >> ... oppure "No prices in the selected period".
    header_titles = {  # >> I suggerimenti delle intestazioni: ...
        "Return": "Total return over the selected period",  # >> ... il rendimento, ...
        "Volatility (ann.)": "Annualised standard deviation of daily returns",  # >> ... la volatilità, ...
        "Last price": "Last price of the period, in the currency of the security "  # >> ... e l'ultimo prezzo, nella valuta del titolo ...
                      "(GBp = pence, not converted)",  # >> ... con la nota che GBp sono pence, non convertiti.
    }
    details = html.Div([  # >> Il blocco della tabella: ...
        html.H3("Securities of the market"),  # >> ... il titolo "Securities of the market", ...
        grid_table(["Security", "Return", "Volatility (ann.)", "Last price"], rows,  # >> ... e la tabella con le quattro intestazioni e le righe, ...
                   header_titles, row_titles),  # >> ... con i suggerimenti delle intestazioni e delle righe.
    ])
    return kpis, figure, details  # >> Il chiamante riceve i riquadri, l'istogramma e la tabella.


# --------------------------------------------------------------------- callbacks
def register_callbacks(app, service):  # >> FUNZIONE: collega tutti i callback della pagina Equity: confronto, cambio di mercato, periodo, vista principale (titolo o mercato intero), sezione dell'indice, performance, indicatori, dividendi e CSV; la chiama create_app in ui/app.py attraverso MODULE; nella dashboard rende interattiva la pagina Equity. HOW TO SAY IT: "register_callbacks of the equity page connects all its callbacks: the market selector, the period row, the main view for one security or the whole market, the benchmark index section, performance, indicators, dividends and the CSV download."
    register_compare_callbacks(app, service, "eq")  # >> Collega i callback della sezione di confronto, entrambe le parti.
    # another market: open its page (menu, breadcrumb and address stay consistent,
    # the security menu is rebuilt and reset to "Whole market")
    @app.callback(Output("url", "pathname"), Input("eq-market", "value"),  # >> scegliere un altro mercato apre la sua pagina: il callback scrive nell'indirizzo del browser (Output su "url") quando cambia il menu del mercato, ...
                  prevent_initial_call=True)  # >> ... ma non all'apertura della pagina.
    def change_market(market):  # >> FUNZIONE: cambia pagina quando l'utente sceglie un altro mercato nel menu; la esegue Dash; nella dashboard cambia indirizzo, menu e percorso in alto restano coerenti e il menu dei titoli torna a "Whole market". HOW TO SAY IT: "change_market opens the page of the market chosen in the menu, by changing the address, so the routing callback rebuilds the whole page."
        return f"/market/{market}" if market else no_update  # >> Dash riceve il nuovo indirizzo "/market/<codice>", oppure no_update se il mercato è vuoto; show_page in app.py costruisce la nuova pagina.

    # period: the buttons and the selected security only SET the dates of the picker
    @app.callback(  # >> Registra il callback del periodo: come dice il commento degli autori, i pulsanti e il titolo scelto si limitano a IMPOSTARE le date del calendario.
        Output("eq-dates", "start_date"), Output("eq-dates", "end_date"),  # >> Output: la data di inizio e di fine del calendario.
        Output("eq-dates", "min_date_allowed"), Output("eq-dates", "max_date_allowed"),  # >> Output: i limiti del calendario.
        Output({"type": "eq-preset", "index": ALL}, "className"),  # >> Output: le classi di tutti i pulsanti di periodo.
        Output("eq-preset", "data"),  # >> Output: il periodo preimpostato in uso.
        Input({"type": "eq-preset", "index": ALL}, "n_clicks"),  # >> Input: i clic di tutti i pulsanti di periodo.
        Input("eq-instrument", "value"),  # >> Input: il titolo scelto, perché un titolo diverso ha date diverse.
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),  # >> Input: le date scelte a mano.
        State("eq-preset", "data"), State("eq-market", "value"),  # >> State: il periodo in uso e il mercato.
    )
    def sync_period(_clicks, value, start, end, preset, market):  # >> FUNZIONE: decide le date del periodo, con la stessa logica di sync_period in _price_view.py: un pulsante imposta un periodo che finisce sull'ultimo prezzo, le date a mano diventano un periodo personalizzato corretto dentro i dati; la esegue Dash; nella dashboard aggiorna il calendario e il pulsante evidenziato. HOW TO SAY IT: "sync_period sets the dates of the picker: a preset follows the data of the selected security, while custom dates are only corrected to stay within the data."
        first, last = _date_range(service, market, value)  # >> La prima e l'ultima data con prezzi per la selezione.
        trigger = ctx.triggered_id  # >> Che cosa ha fatto scattare il callback.
        if isinstance(trigger, dict):        # a preset button  # >> Se è un pulsante, come dice il commento degli autori, ...
            preset = trigger["index"]  # >> ... il periodo è il suo index.
        elif trigger == "eq-dates":          # dates chosen by hand: custom period  # >> Se sono le date a mano, periodo personalizzato, ...
            preset = None  # >> ... nessun periodo preimpostato.
        elif preset is None and start is None:  # >> Se non c'è né periodo né data, è la prima apertura, ...
            preset = DEFAULT_PRESET  # >> ... e si usa "1 year".
        if preset:                           # a preset follows the data of the new selection  # >> Se c'è un periodo, come dice il commento degli autori segue i dati della nuova selezione: ...
            start, end = period_bounds(preset, last, first)  # >> ... inizio e fine dall'ultima data con prezzi.
        else:                                # custom dates: only corrected (order, limits)  # >> Altrimenti le date personalizzate vengono solo corrette, come dice il commento degli autori, nell'ordine e nei limiti: ...
            start, end = clamp_range(start, end, first, last)  # >> ... con clamp_range.
        classes = ["period-btn active" if p == preset else "period-btn" for p in PRESETS]  # >> Le classi dei pulsanti, con quello attivo evidenziato.
        return _iso(start), _iso(end), _iso(first), _iso(last), classes, preset  # >> Dash riceve le date, i limiti, le classi e il periodo.

    # message, key numbers, chart and tables of the selection
    @app.callback(  # >> Registra il callback principale: come dice il commento degli autori messaggio, numeri chiave, grafico e tabelle della selezione.
        Output("eq-message", "children"), Output("eq-kpis", "children"),  # >> Output: il messaggio e i riquadri.
        Output("eq-chart", "figure"), Output("eq-market-table", "children"),  # >> Output: il grafico e la tabella del mercato.
        Output("eq-details", "style"), Output("eq-chart-controls", "style"),  # >> Output: lo stile dei dettagli del titolo e quello dei controlli del grafico, per nasconderli con "Whole market".
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),  # >> Input: le date.
        Input("eq-chart-type", "value"), Input("eq-benchmark", "value"),  # >> Input: il tipo di grafico e la casella del confronto con l'indice.
        Input("eq-freq", "value"), Input("eq-instrument", "value"),  # >> Input: la frequenza e il titolo scelto.
        State("eq-market", "value"),  # >> State: il mercato.
    )
    def update(start, end, chart, benchmark, frequency, value, market):  # >> FUNZIONE: callback principale della pagina Equity: con "Whole market" mostra le statistiche di tutto il mercato e nasconde i dettagli; con un titolo mostra i suoi riquadri e il grafico scelto; la esegue Dash; nella dashboard è la parte centrale della pagina. HOW TO SAY IT: "update is the main callback of the equity page: for the whole market it shows the market statistics and hides the security details, for one security it shows its key numbers and the chosen chart."
        if value in (None, WHOLE_MARKET):  # >> Se è scelto "Whole market", ...
            if not service.repo.get_instruments(exchange_code=market):  # >> ... e il mercato non ha titoli, ...
                return ("No securities have been loaded for this market yet. They can be "  # >> ... Dash riceve il messaggio che i titoli si possono aggiungere ...
                        "added in seed/securities.csv."), [], go.Figure(), None, HIDDEN, HIDDEN  # >> ... in seed/securities.csv, con dettagli e controlli nascosti.
            view = _market_view(service, market, start, end)  # >> Calcola la vista del mercato.
            if view["summary"]["count"] == 0:  # >> Se nessun titolo ha prezzi nel periodo, ...
                return ("No prices available for the securities of this market in the "  # >> ... Dash riceve il messaggio corrispondente ...
                        "selected period."), [], go.Figure(), None, HIDDEN, HIDDEN  # >> ... con le sezioni nascoste.
            kpis, figure, table = _market_content(view, start, end)  # >> Costruisce riquadri, istogramma e tabella.
            return "", kpis, figure, table, HIDDEN, HIDDEN  # >> Dash riceve il contenuto del mercato, con i dettagli del titolo e i controlli del grafico nascosti.

        view = _security_view(service, value, start, end, market)  # >> Per un titolo: la vista del titolo nel periodo.
        instrument, prices = view["instrument"], view["prices"]  # >> Il titolo e la sua serie di prezzo.
        if instrument is None:  # >> Se il titolo non esiste, ...
            return "Security not found.", [], go.Figure(), None, HIDDEN, {}  # >> ... Dash riceve il messaggio "Security not found.".
        if len(prices) < 2:  # >> Se ci sono meno di 2 prezzi, ...
            return (f"No price data for {instrument['name']} ({instrument['symbol']}) in the "  # >> ... Dash riceve il messaggio che non ci sono prezzi del titolo ...
                    f"selected period."), [], go.Figure(), None, {}, {}  # >> ... nel periodo, con le sezioni visibili (stile {}).
        figure = _security_figure(view, chart, frequency, "on" in (benchmark or []))  # >> Il grafico scelto, con l'indice se la casella "on" è spuntata (benchmark or [] evita l'errore se è None).
        return "", _security_kpis(prices, instrument.get("currency")), figure, None, {}, {}  # >> Dash riceve nessun messaggio, i sette riquadri, il grafico, nessuna tabella del mercato e le sezioni visibili.

    # "Whole market": trend of the benchmark index of the market, drawn with the SAME
    # helpers as a single security (_security_kpis and _security_figure -> price_figure)
    @app.callback(  # >> Registra il callback della sezione dell'indice: come spiegano i commenti degli autori, per "Whole market" mostra l'andamento dell'indice del mercato con le STESSE funzioni usate per un titolo.
        Output("eq-index-section", "style"), Output("eq-index-title", "children"),  # >> Output: lo stile della sezione e il suo titolo.
        Output("eq-index-kpis", "children"), Output("eq-index-chart", "figure"),  # >> Output: i riquadri e il grafico dell'indice.
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),  # >> Input: le date.
        Input("eq-index-freq", "value"), Input("eq-instrument", "value"),  # >> Input: la frequenza dell'indice e il titolo scelto.
        State("eq-market", "value"),  # >> State: il mercato.
    )
    def update_index(start, end, frequency, value, market):  # >> FUNZIONE: callback della sezione dell'indice: con "Whole market" mostra il titolo, i riquadri e il grafico dei prezzi dell'indice del mercato, altrimenti nasconde la sezione; la esegue Dash; nella dashboard è la sezione dell'indice sopra le statistiche del mercato. HOW TO SAY IT: "update_index shows, for the whole market, the key numbers and the price chart of the benchmark index, reusing exactly the functions used for a single security."
        bench = service.repo.get_benchmark(market) if market else None  # >> L'indice di riferimento del mercato, oppure None.
        # a single security, no benchmark, or dates not set yet: section hidden
        if value not in (None, WHOLE_MARKET) or bench is None or not start:  # >> Come dice il commento degli autori, se è scelto un titolo, oppure non c'è un indice, oppure le date non sono ancora impostate, ...
            return HIDDEN, None, [], go.Figure()  # >> ... Dash riceve la sezione nascosta, nessun titolo, nessun riquadro e una figura vuota.
        data = _prices(service, bench, start, end)  # >> I prezzi dell'indice nel periodo.
        prices = returns.pick_price(data)  # >> La serie di prezzo scelta.
        if len(prices) < 2:              # benchmark without prices: current behaviour  # >> Se ci sono meno di 2 prezzi, come dice il commento degli autori l'indice senza prezzi resta nascosto, ...
            return HIDDEN, None, [], go.Figure()  # >> ... come sopra.
        view = {"instrument": bench, "data": data, "prices": prices}  # >> Costruisce una "vista" con le stesse chiavi di _security_view, così si possono riusare le stesse funzioni del titolo.
        title = f"Benchmark index: {bench['name'] or bench['symbol']} ({bench['symbol']})"  # >> Il titolo della sezione, per esempio "Benchmark index: FTSE MIB (FTSEMIB.MI)".
        return ({}, title, _security_kpis(prices, bench.get("currency")),  # >> Dash riceve la sezione visibile (stile {}), il titolo, i riquadri dell'indice ...
                _security_figure(view, "price", frequency, with_benchmark=False))  # >> ... e il grafico dei prezzi dell'indice, senza un altro indice da confrontare.

    # CSV of exactly what is shown (security + period, or the market statistics table)
    @app.callback(  # >> Registra il callback del CSV: come dice il commento degli autori, contiene esattamente quello che è mostrato, cioè il titolo nel periodo oppure la tabella delle statistiche del mercato.
        Output("eq-download", "data"), Input("eq-download-btn", "n_clicks"),  # >> Output: il componente di download; Input: i clic del pulsante.
        State("eq-instrument", "value"), State("eq-market", "value"),  # >> State: il titolo e il mercato scelti.
        State("eq-dates", "start_date"), State("eq-dates", "end_date"),  # >> State: le date del periodo.
        State("eq-benchmark", "value"), prevent_initial_call=True,  # >> State: la casella del confronto con l'indice; il callback non parte all'apertura.
    )
    def download(_clicks, value, market, start, end, benchmark):  # >> FUNZIONE: prepara il CSV di quello che è mostrato: per "Whole market" la tabella delle statistiche, per un titolo i suoi prezzi e rendimenti, con l'indice se il confronto è spuntato; la esegue Dash; nella dashboard è il pulsante "Download CSV" della pagina Equity. HOW TO SAY IT: "download exports exactly what the page shows: the market statistics table for the whole market, or the prices and returns of the security, with the benchmark when the comparison box is ticked."
        if not start or not end:  # >> Se manca una data, ...
            return no_update  # >> ... non succede niente.
        if value in (None, WHOLE_MARKET):  # >> Se è scelto "Whole market", ...
            view = _market_view(service, market, start, end)  # >> ... calcola la vista del mercato.
            if view["table"].empty:  # >> Se la tabella è vuota, ...
                return no_update  # >> ... non succede niente.
            frame = market_frame(view["table"], market, start, end, view["names"],  # >> Prepara la tabella del CSV con market_frame, con mercato, date, ...
                                 view["currencies"])  # >> ... nomi e valute.
            name = market  # >> Il nome del file inizia con il codice del mercato.
        else:  # >> Altrimenti, per un titolo: ...
            view = _security_view(service, value, start, end, market)  # >> ... calcola la vista del titolo.
            instrument, prices = view["instrument"], view["prices"]  # >> Il titolo e la sua serie di prezzo.
            if instrument is None or len(prices) < 2:   # same rule as the page  # >> Se il titolo non c'è o ha meno di 2 prezzi, come dice il commento degli autori la stessa regola della pagina, ...
                return no_update  # >> ... non succede niente.
            with_benchmark = "on" in (benchmark or []) and view["benchmark"] is not None  # >> Include l'indice solo se la casella è spuntata e il mercato ha un indice.
            frame = security_frame(  # >> Prepara la tabella del CSV con security_frame: ...
                instrument["symbol"], prices, start, end, instrument.get("currency"),  # >> ... simbolo, prezzi, date e valuta, ...
                view["benchmark_prices"] if with_benchmark else None,  # >> ... i prezzi dell'indice se richiesti, altrimenti None, ...
                view["benchmark"]["symbol"] if with_benchmark else None)  # >> ... e il simbolo dell'indice, oppure None.
            name = instrument["symbol"]  # >> Il nome del file inizia con il simbolo del titolo.
        return dcc.send_bytes(to_csv_bytes(frame), export_filename(name, start, end))  # >> Dash riceve il file CSV con il nome costruito da export_filename.

    # performance over fixed horizons (up to the LAST DATE IN THE DATABASE, not today)
    # + the period selected with the buttons / date picker
    @app.callback(  # >> Registra il callback della tabella delle performance: come spiegano i commenti degli autori, rendimenti su orizzonti fissi fino all'ULTIMA DATA NEL DATABASE, non fino a oggi, più il periodo scelto con i pulsanti o il calendario.
        Output("eq-performance", "children"),  # >> Output: il contenuto del Div "eq-performance".
        Input("eq-instrument", "value"),  # >> Input: il titolo scelto.
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),  # >> Input: le date del periodo.
    )
    def performance(value, start, end):  # >> FUNZIONE: costruisce la tabella delle performance del titolo: rendimenti a 1 giorno, 1 settimana, 1 mese, 3 e 6 mesi, 1, 3 e 5 anni e da inizio anno, più il periodo scelto, con una nota sulle date; la esegue Dash; nella dashboard è la tabella "Performance". HOW TO SAY IT: "performance builds the performance table of the security over fixed horizons, all measured up to the last date in the database, plus the return of the selected period."
        instrument = _instrument(service, value)  # >> Il titolo scelto.
        prices = returns.pick_price(_prices(service, instrument)) if instrument else None  # >> Tutti i suoi prezzi, senza limiti di date, perché gli orizzonti arrivano fino a 5 anni; None con "Whole market".
        if prices is None or len(prices) < 2:  # >> Se non ci sono prezzi o sono meno di 2, ...
            return html.P("n/a")  # >> ... Dash riceve un paragrafo "n/a".
        values = returns.period_performance(prices)        # Series: horizon -> decimal  # >> I rendimenti sugli orizzonti standard: come dice il commento degli autori una Series orizzonte -> decimale.
        # selected period: from the base price (last price on or before the start date)
        selected = periods.slice_dates(prices, start, end)  # >> Il periodo scelto: come dice il commento degli autori parte dal prezzo base, l'ultimo prezzo prima o alla data di inizio, grazie a periods.slice_dates.
        values["Selected period"] = (returns.total_return(selected)  # >> Aggiunge la colonna "Selected period" con il rendimento del periodo, ...
                                     if len(selected) >= 2 else None)  # >> ... oppure None se ci sono meno di 2 prezzi.
        dates = (f"{_iso(selected.index[0])} → {_iso(selected.index[-1])}"  # >> Il testo delle date del periodo, per esempio "2025-11-28 → 2026-11-27", ...
                 if len(selected) else "no prices in the period")  # >> ... oppure "no prices in the period".
        last = _iso(prices.index[-1])  # >> L'ultima data dei prezzi.
        titles = {label: f"Change up to the last date in the database ({last})"  # >> I suggerimenti delle intestazioni: per ogni orizzonte "variazione fino all'ultima data nel database", ...
                  for label in periods.PERFORMANCE_HORIZONS}  # >> ... con una dict comprehension su tutti gli orizzonti.
        titles["Selected period"] = f"Return from the base price to the last price: {dates}"  # >> Il suggerimento della colonna del periodo scelto, con le sue date.
        row = [html.Span(pct(v), className=tone_of(v)) for v in values.values]  # >> L'unica riga della tabella: ogni rendimento in percentuale, colorato.
        return html.Div([  # >> Dash riceve un Div con: ...
            grid_table(list(values.index), [row], titles, class_name="perf-table"),  # >> ... la tabella con le colonne degli orizzonti, la riga, i suggerimenti e la classe "perf-table", che dà colonne della stessa larghezza, ...
            html.P(f"Selected period: {dates}. Other columns: up to {last}.",  # >> ... e una nota con le date del periodo e l'ultima data degli altri orizzonti, ...
                   className="table-note"),  # >> ... con la classe "table-note".
        ])

    # financial indicators saved in the database (missing values: n/a)
    @app.callback(Output("eq-indicators", "children"), Input("eq-instrument", "value"))  # >> Registra il callback degli indicatori finanziari: come dice il commento degli autori, quelli salvati nel database, con "n/a" per i mancanti; scatta quando cambia il titolo.
    def indicators(value):  # >> FUNZIONE: costruisce la tabella dei fondamentali del titolo: capitalizzazione in miliardi, P/E, EPS, P/B, rendimento del dividendo e beta; la esegue Dash; nella dashboard è la tabella "Financial indicators". HOW TO SAY IT: "indicators shows the financial indicators of the security stored in the database, like market cap, P/E and beta, with n/a for the missing ones."
        instrument = _instrument(service, value)  # >> Il titolo scelto.
        if instrument is None:  # >> Se è scelto "Whole market", ...
            return None  # >> ... Dash riceve None: nessuna tabella.
        f = service.get_fundamentals(instrument["symbol"], instrument["exchange_code"],  # >> I fondamentali dal database, ...
                                     auto_update=False) or {}  # >> ... oppure un dizionario vuoto se non ci sono.
        return key_value_table([  # >> Dash riceve la tabella a due colonne con: ...
            ("Market cap (bn)", fmt(f.get("market_cap"), 2, 1e9)),  # >> ... la capitalizzazione divisa per un miliardo, ...
            ("P/E", fmt(f.get("pe"), 1)),  # >> ... il P/E con un decimale, ...
            ("EPS", fmt(f.get("eps"), 2)),  # >> ... l'EPS, ...
            ("Price / Book (P/B)", fmt(f.get("pb"), 2)),  # >> ... il P/B, ...
            ("Dividend yield", fmt(f.get("dividend_yield"), 2, 1, "%")),  # >> ... il rendimento del dividendo con il simbolo %, ...
            ("Beta", fmt(f.get("beta"), 2)),  # >> ... e il beta.
        ])

    # dividend history, yield and payment frequency
    @app.callback(  # >> Registra il callback dei dividendi: come dice il commento degli autori, storia, rendimento e frequenza dei pagamenti.
        Output("eq-dividends-summary", "children"),  # >> Output: il riepilogo dei dividendi.
        Output("eq-dividends-chart", "figure"),  # >> Output: il grafico dei dividendi.
        Input("eq-instrument", "value"),  # >> Input: il titolo scelto.
    )
    def dividends(value):  # >> FUNZIONE: costruisce il riepilogo dei dividendi del titolo e il grafico a barre dei dividendi pagati; la esegue Dash; nella dashboard è la sezione "Dividends". HOW TO SAY IT: "dividends shows the last dividend, the total and the number of payments of the last twelve months, the trailing yield, and a bar chart of every dividend paid."
        instrument = _instrument(service, value)  # >> Il titolo scelto.
        if instrument is None:  # >> Se è scelto "Whole market", ...
            return None, go.Figure()  # >> ... Dash riceve nessun riepilogo e una figura vuota.
        dividends_ = service.get_dividends(instrument["symbol"], instrument["exchange_code"],  # >> I dividendi dal database; il nome dividends_ con il trattino basso finale evita di coprire il nome della funzione.
                                           auto_update=False)  # >> ... con auto_update=False.
        if dividends_.empty:  # >> Se non ci sono dividendi, ...
            return html.P("No dividends available for this security."), go.Figure()  # >> ... Dash riceve il messaggio "No dividends available for this security." e una figura vuota.

        currency = instrument.get("currency")  # >> La valuta del titolo.
        amounts = dividends_["amount"]  # >> Gli importi dei dividendi.
        prices = returns.pick_price(_prices(service, instrument))  # >> I prezzi del titolo.
        # measured up to the last date with prices in the database (not today)
        summary = dividend_analytics.dividend_summary(  # >> Il riepilogo dei dividendi: come dice il commento degli autori, misurato fino all'ultima data con prezzi nel database, non fino a oggi; ...
            amounts,  # >> ... gli importi, ...
            price=prices.iloc[-1] if not prices.empty else None,  # >> ... l'ultimo prezzo, per il rendimento, ...
            as_of=prices.index[-1] if not prices.empty else None)  # >> ... e l'ultima data dei prezzi come riferimento.
        payments = (f"{summary['payments']} ({summary['frequency']})"  # >> Il testo dei pagamenti, per esempio "4 (quarterly)", ...
                    if summary["frequency"] else str(summary["payments"]))  # >> ... oppure solo il numero.
        rows = [  # >> Le righe della tabella: ...
            ("Last dividend per share",  # >> ... l'ultimo dividendo per azione, ...
             f"{_money(summary['last_amount'], currency)} ({summary['last_date'].date()})"),  # >> ... con la valuta e la data.
            ("Dividends in the last 12 months", _money(summary["trailing_total"], currency)),  # >> I dividendi degli ultimi 12 mesi.
            ("Payments in the last 12 months", payments),  # >> I pagamenti degli ultimi 12 mesi.
            ("Trailing dividend yield", pct(summary["trailing_yield"])),  # >> Il rendimento da dividendo degli ultimi 12 mesi.
        ]
        figure = go.Figure(go.Bar(x=amounts.index, y=amounts, name="Dividend"))  # >> Il grafico a barre: una barra per ogni dividendo pagato, alla sua data.
        figure.update_layout(title="Dividend per share",  # >> Il titolo "Dividend per share", ...
                             yaxis_title=f"Dividend ({currency})" if currency else "Dividend",  # >> ... il titolo dell'asse y con la valuta, ...
                             showlegend=False)  # >> ... e nessuna legenda.
        return key_value_table(rows), figure  # >> Dash riceve la tabella e il grafico.


MODULE = Module(id="equity", title="Equity markets", layout=layout,  # >> Crea MODULE con id "equity": discover_modules lo trova e show_page lo usa per tutti i mercati azionari.
                register_callbacks=register_callbacks)  # >> La funzione register_callbacks.
