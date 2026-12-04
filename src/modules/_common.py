"""Pieces shared by the modules: controls, key numbers and price chart."""

from datetime import date, timedelta  # >> Importa date (un giorno senza ora) e timedelta (una durata), per calcolare la data di inizio del periodo scelto.

import pandas as pd  # >> Importa pandas con il nome pd, per le date del grafico dei volumi.
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome go, per la figura vuota da mostrare quando mancano i dati.
from dash import html, dcc, Input, Output  # >> Importa da Dash html e dcc per i componenti e Input e Output per il callback.
from plotly.subplots import make_subplots  # >> Importa make_subplots, per mettere il grafico dei volumi sotto quello dei prezzi, sulle stesse date.

from src.analytics import performance, returns, risk  # >> Importa performance (Sharpe), returns (rendimenti e cambio di frequenza) e risk (volatilità e drawdown) da analytics.
from src.config import PERIODS, FREQUENCIES, RISK_FREE  # >> Importa da config.py i periodi del menu (6 mesi, 1 anno, ...), le frequenze del grafico (Daily, Weekly, Monthly) e il tasso senza rischio del 2% per lo Sharpe.
from src.ui.components import kpi_card, tone_of, fmt, pct  # >> Importa da components.py il riquadro dei numeri chiave, il colore verde o rosso e i formattatori di numeri e percentuali.


def instrument_options(service, exchange_code):  # >> FUNZIONE: costruisce le voci del menu a tendina dei titoli di un mercato; come spiega la docstring, un menu di Dash vuole una lista di dizionari {"label": testo mostrato, "value": valore ricevuto dal callback}, e qui il valore è l'id del titolo nel database; la usano tutte le pagine dei mercati; nella dashboard è l'elenco del menu "Security". HOW TO SAY IT: "instrument_options builds the options of the security drop-down: the label shown to the user and, as value, the id of the security in the database."
    """Options of the drop-down menu: the securities of the market.

    Dash drop-downs want a list of {"label": text shown, "value": what the callback
    receives}: here the value is the id of the security in the database.
    """
    return [{"label": f"{i['name'] or i['symbol']} ({i['symbol']})", "value": i["id"]}  # >> Il chiamante riceve una lista creata con una list comprehension: per ogni titolo il testo "nome (simbolo)", per esempio "Eni (ENI.MI)", e come valore il suo id; ...
            for i in service.repo.get_instruments(exchange_code)]  # >> ... per tutti i titoli del mercato letti dal database (gli indici di riferimento sono esclusi).


def no_instruments(exchange):  # >> FUNZIONE: costruisce il messaggio per un mercato senza titoli, con l'indicazione di aggiungerli in seed/securities.csv, come dice la docstring; la usano tutte le pagine dei mercati; nella dashboard compare al posto della pagina di un mercato vuoto. HOW TO SAY IT: "no_instruments builds the panel shown for a market without securities, explaining how to add them."
    """Message for a market without securities, with the instruction to add them."""
    return html.Div([  # >> Il chiamante riceve un pannello con: ...
        html.H2(exchange["name"]),  # >> ... il nome del mercato come titolo, ...
        html.P("No securities have been loaded for this market yet. They can be "  # >> ... e la spiegazione che i titoli non sono ancora stati caricati e si possono aggiungere ...
               "added in seed/securities.csv.", className="hint"),  # >> ... in seed/securities.csv, con lo stile dei suggerimenti.
    ], className="panel")  # >> Chiude il pannello con la classe CSS "panel".


def controls(prefix, options):  # >> FUNZIONE: costruisce la barra dei controlli con tre menu: il titolo, il periodo e la frequenza del grafico; gli id iniziano con il prefisso della pagina, per esempio "gen-instrument"; la usano generic.py, equity.py e split_controls in _price_view.py; nella dashboard è la barra dei menu sopra il grafico. HOW TO SAY IT: "controls builds the selector bar: a searchable security drop-down, the period and the chart frequency. The ids start with the page prefix, so two pages never share an id."
    """Security, period and frequency selectors."""
    return html.Div([  # >> Il chiamante riceve un Div con i tre blocchi seguenti.
        html.Div([  # >> Il blocco del titolo.
            html.Label("Security", className="field-label"),  # >> L'etichetta "Security".
            dcc.Dropdown(id=f"{prefix}-instrument", options=options,  # >> dcc.Dropdown, un menu a tendina con ricerca, con id "<prefix>-instrument" letto dai callback e le voci del menu; ...
                         value=options[0]["value"], clearable=False,  # >> ... il primo titolo già selezionato e clearable=False, che impedisce di svuotare la scelta (un menu vuoto lascerebbe la pagina senza titolo); ...
                         placeholder="Search a security..."),  # >> ... e il testo grigio "Search a security...".
        ], className="control control-wide"),  # >> Chiude il blocco con le classi "control control-wide", più largo degli altri.
        html.Div([  # >> Il blocco del periodo.
            html.Label("Period", className="field-label"),  # >> L'etichetta "Period".
            dcc.RadioItems(id=f"{prefix}-period", value=365, inline=True, className="choice",  # >> dcc.RadioItems, una serie di pulsanti di scelta, con id "<prefix>-period", 365 giorni già selezionato e le scelte in riga (inline=True); ...
                           options=[{"label": k, "value": v} for k, v in PERIODS.items()]),  # >> ... una scelta per ogni periodo di config.PERIODS, con l'etichetta come testo e i giorni come valore.
        ], className="control"),  # >> Chiude il blocco.
        html.Div([  # >> Il blocco della frequenza.
            html.Label("Chart frequency", className="field-label"),  # >> L'etichetta "Chart frequency".
            dcc.RadioItems(id=f"{prefix}-freq", value="D", inline=True, className="choice",  # >> Le scelte della frequenza, con id "<prefix>-freq" e "D" (giornaliera) già selezionata; ...
                           options=[{"label": k, "value": v} for k, v in FREQUENCIES.items()]),  # >> ... una scelta per ogni frequenza di config.FREQUENCIES.
        ], className="control"),  # >> Chiude il blocco.
    ], className="controls")  # >> Chiude la barra con la classe "controls".


def load_prices(service, instrument_id, days):  # >> FUNZIONE: legge dal database il titolo e i suoi prezzi degli ultimi days giorni, tramite il DataService, e restituisce la coppia (titolo, prezzi); la chiama il callback update di questo file; nella dashboard sono i dati del grafico della pagina generica. HOW TO SAY IT: "load_prices reads a security and its prices of the last N days through the data service."
    """(instrument, prices of the last 'days' days) read through the DataService."""
    instrument = service.repo.get_instrument_by_id(instrument_id)  # >> Legge il titolo dal suo id.
    start = (date.today() - timedelta(days=days)).isoformat()  # >> La data di inizio: oggi meno i giorni scelti, come testo AAAA-MM-GG.
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"], start=start)  # >> Legge i prezzi dal database dalla data di inizio in poi (auto_update è False di default, quindi non scarica niente).
    return instrument, data  # >> Il chiamante riceve il titolo e la tabella dei prezzi.


def kpi_row(close):  # >> FUNZIONE: costruisce i cinque riquadri dei numeri chiave di una serie di prezzi: ultimo prezzo, rendimento, volatilità annualizzata, massimo drawdown e Sharpe ratio; i calcoli di analytics danno decimali e pct() li mostra in %; la chiama il callback update di questo file; nella dashboard è la riga dei riquadri della pagina generica. HOW TO SAY IT: "kpi_row builds the five key number cards: last price, return, volatility, maximum drawdown and Sharpe ratio, all computed by the analytics modules."
    """The five key numbers of a price series (analytics gives decimals, pct() shows %)."""
    ret = returns.total_return(close)  # >> Il rendimento totale nel periodo.
    daily = returns.simple_returns(close)  # >> I rendimenti giornalieri.
    return [  # >> Il chiamante riceve la lista dei cinque riquadri.
        kpi_card("Last price", fmt(close.iloc[-1])),  # >> L'ultimo prezzo, formattato con due decimali.
        kpi_card("Return", pct(ret), tone_of(ret)),  # >> Il rendimento, colorato di verde o rosso.
        kpi_card("Volatility (ann.)", pct(risk.volatility(daily))),  # >> La volatilità annualizzata.
        kpi_card("Max drawdown", pct(risk.max_drawdown(close)), "negative"),  # >> Il massimo drawdown, sempre rosso.
        kpi_card("Sharpe", fmt(performance.sharpe_ratio(daily, RISK_FREE))),  # >> Lo Sharpe ratio con il tasso senza rischio del 2%, come numero semplice e non percentuale.
    ]


VOLUME_COLOR = "rgba(15, 118, 110, 0.85)"  # accent green of the dashboard, almost solid  # >> Crea VOLUME_COLOR, il colore delle barre dei volumi: come dice il commento degli autori il verde della dashboard, quasi pieno (trasparenza 0.85).
VOLUME_GRID = "#f2f4f5"                     # lighter than the bars and than the price grid  # >> Crea VOLUME_GRID, il grigio della griglia del grafico dei volumi, più chiaro delle barre e della griglia dei prezzi, come dice il commento degli autori.


def volume_unit(max_volume):  # >> FUNZIONE: sceglie l'unità per mostrare i volumi in migliaia (K), milioni (M) o miliardi (B), restituendo la coppia (divisore, suffisso), così l'asse ha numeri brevi e un'unità chiara; la chiama price_figure; nella dashboard è l'unità dell'asse dei volumi, per esempio "Volume (M)". HOW TO SAY IT: "volume_unit chooses whether the volumes are shown in thousands, millions or billions, so the axis stays readable."
    """(divisor, suffix) to show volumes in K, M or B so that the axis has a clear unit."""
    for divisor, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):  # >> Ciclo sulle tre unità, dalla più grande alla più piccola.
        if max_volume >= divisor:  # >> Se il volume massimo è almeno grande quanto il divisore, ...
            return divisor, suffix  # >> ... il chiamante riceve quel divisore e il suo suffisso, per esempio (1e6, "M").
    return 1, ""  # >> Per volumi piccoli il chiamante riceve (1, ""), nessuna unità.


def price_figure(data, title, y_label, show_missing_volume=False):  # >> FUNZIONE: disegna il grafico a linee della chiusura e, quando ci sono, le barre dei volumi sotto, sulle stesse date e con lo stesso zoom; se i volumi mancano e show_missing_volume è vero scrive "Volume: N/D" invece di un grafico vuoto, come spiega la docstring; la chiamano il callback update di questo file ed equity.py; nella dashboard è il grafico dei prezzi con i volumi. HOW TO SAY IT: "price_figure draws the closing price and, below it, the volume bars on the same dates. Volumes are shown in a readable unit, and when they are missing the chart says so instead of showing an empty panel."
    """Line chart of the close and, when available, bars of the volume below it.

    The two charts share the x axis (same dates, same zoom). If there are no volumes
    (missing or all 0) and show_missing_volume is True, "Volume: N/D" is written
    instead of drawing an empty chart.
    """
    volume = data["volume"].fillna(0) if "volume" in data else None  # >> I volumi con 0 al posto dei mancanti, oppure None se la colonna non c'è.
    has_volume = volume is not None and (volume > 0).any()  # >> È vero se ci sono volumi e almeno uno è maggiore di zero (per gli indici e i tassi i volumi sono spesso tutti 0).
    figure = make_subplots(rows=2 if has_volume else 1, cols=1, shared_xaxes=True,  # >> Crea la figura: 2 righe se ci sono volumi, altrimenti 1; shared_xaxes fa condividere l'asse delle date; ...
                           row_heights=[0.75, 0.25] if has_volume else [1.0],  # >> ... il grafico dei prezzi occupa il 75% dell'altezza e quello dei volumi il 25%; ...
                           vertical_spacing=0.03)  # >> ... con un piccolo spazio tra i due.
    figure.add_scatter(x=data.index, y=data["close"], name="Close", row=1, col=1,  # >> Aggiunge la linea della chiusura nel primo grafico, ...
                       hovertemplate="Close: %{y:,.2f}<extra></extra>")  # >> ... con il suggerimento del prezzo con due decimali.
    if has_volume:  # >> Se ci sono volumi, ...
        divisor, suffix = volume_unit(volume.max())  # >> ... sceglie l'unità in base al volume massimo.
        # separate rectangles: every bar is 70% of the usual distance between two dates
        # (1 day for daily data, 7 for weekly...), so a small gap stays between bars
        gaps_ms = pd.Series(data.index).diff().dt.total_seconds().dropna() * 1000  # >> Come spiegano i commenti degli autori, le barre devono essere rettangoli separati: calcola la distanza tra date consecutive (.diff()) in millisecondi, l'unità che Plotly usa per le larghezze sull'asse delle date.
        bar_width = 0.7 * (gaps_ms.median() if not gaps_ms.empty else 86_400_000)  # >> La larghezza di ogni barra è il 70% della distanza tipica (la mediana), oppure di un giorno (86.400.000 millisecondi) se non c'è distanza, così resta un piccolo spazio tra le barre.
        figure.add_bar(  # >> Aggiunge il grafico a barre dei volumi: ...
            x=data.index, y=volume / divisor, name="Volume", row=2, col=1,  # >> ... sulle date, con i volumi divisi per l'unità, nel secondo grafico, ...
            width=bar_width,  # >> ... con la larghezza calcolata, ...
            marker=dict(color=VOLUME_COLOR, line=dict(width=0)),  # no outline: full bars  # >> ... colorate di verde e senza contorno, come dice il commento degli autori, ...
            hovertemplate=f"Volume: %{{y:,.2f}}{suffix}<extra></extra>")  # >> ... con il suggerimento del volume e dell'unità; nella f-string le doppie graffe scrivono le graffe che Plotly legge.
        figure.update_yaxes(title_text=f"Volume ({suffix})" if suffix else "Volume",  # >> Imposta l'asse y dei volumi: il titolo con l'unità, per esempio "Volume (M)", ...
                            tickformat=",~r", nticks=4, gridcolor=VOLUME_GRID,  # >> ... numeri senza zeri inutili (",~r"), al massimo 4 tacche e la griglia chiara, ...
                            rangemode="tozero", row=2, col=1)  # >> ... con l'asse che parte da zero, solo per il secondo grafico.
        # (bar width set above: bargap is not used)
    elif show_missing_volume:  # >> Altrimenti, se non ci sono volumi e bisogna dirlo, ...
        figure.add_annotation(text="Volume: N/D", xref="paper", yref="paper", x=1, y=1.06,  # >> ... scrive "Volume: N/D" in alto a destra, sopra il grafico (posizione relativa a tutta la figura, "paper"), ...
                              xanchor="right", yanchor="bottom", showarrow=False,  # >> ... allineato a destra e in basso rispetto a quel punto, senza freccia, ...
                              font=dict(color="#64737f"))  # >> ... in grigio.
    figure.update_xaxes(hoverformat="%Y-%m-%d")   # date shown at the top of the hover  # >> Nel suggerimento la data è scritta come AAAA-MM-GG, come dice il commento degli autori.
    figure.update_yaxes(title_text=y_label, row=1, col=1)  # >> Il titolo dell'asse y dei prezzi.
    figure.update_layout(title=title, showlegend=False)  # >> Il titolo del grafico e nessuna legenda.
    return figure  # >> Il chiamante riceve la figura.


def register_price_callbacks(app, service, prefix, y_label="Price"):  # >> FUNZIONE: collega il callback che, quando cambiano titolo, periodo o frequenza, aggiorna il messaggio, i numeri chiave e il grafico; la chiama register_callbacks di generic.py; nella dashboard rende interattiva la pagina generica (derivati e valute). HOW TO SAY IT: "register_price_callbacks connects the callback that redraws the message, the key numbers and the price chart whenever the security, the period or the frequency change."
    """Message, key numbers and chart of the selected security."""
    @app.callback(  # >> Registra il callback.
        Output(f"{prefix}-message", "children"),  # >> Output: il messaggio.
        Output(f"{prefix}-kpis", "children"),  # >> Output: i riquadri dei numeri chiave.
        Output(f"{prefix}-chart", "figure"),  # >> Output: il grafico.
        Input(f"{prefix}-instrument", "value"),  # >> Input: il titolo scelto.
        Input(f"{prefix}-period", "value"),  # >> Input: il periodo scelto, in giorni.
        Input(f"{prefix}-freq", "value"),  # >> Input: la frequenza scelta.
    )
    def update(instrument_id, days, frequency):  # >> FUNZIONE: callback della pagina generica: legge i prezzi del titolo nel periodo e restituisce messaggio, riquadri e grafico; la esegue Dash; nella dashboard è la vista del titolo della pagina generica. HOW TO SAY IT: "update reads the prices of the selected security and returns the message, the key numbers and the chart, or an explanation when there are no prices."
        instrument, data = load_prices(service, instrument_id, days)  # >> Legge titolo e prezzi degli ultimi giorni scelti.
        close = data["close"].dropna() if not data.empty else data  # >> Le chiusure senza mancanti, oppure la tabella vuota così com'è.
        if len(close) < 2:  # >> Se ci sono meno di 2 prezzi, ...
            message = (f"No price data available for {instrument['name']} "  # >> ... prepara un messaggio con il nome del titolo, ...
                       f"({instrument['symbol']}): the provider returned nothing "  # >> ... il simbolo, e la spiegazione che la fonte non ha restituito niente ...
                       f"and there is nothing saved in the database yet.")  # >> ... e che nel database non c'è ancora niente.
            return message, [], go.Figure()  # >> Dash riceve il messaggio, nessun riquadro e una figura vuota.
        figure = price_figure(returns.resample_ohlcv(data, frequency),  # >> Costruisce il grafico con i prezzi riportati alla frequenza scelta da resample_ohlcv (barre settimanali o mensili), ...
                              f"{instrument['name']} - {instrument['symbol']}", y_label)  # >> ... con il titolo "nome - simbolo" e il titolo dell'asse y della pagina.
        return "", kpi_row(close), figure  # >> Dash riceve nessun messaggio, i cinque riquadri calcolati sulle chiusure e il grafico.


    #_common.py holds the shared building blocks of the market pages: the security drop-down, 
    # the selector bar, the five key number cards and the price chart with volumes, plus a ready-made callback. 
    # The generic page is built almost entirely from these pieces."