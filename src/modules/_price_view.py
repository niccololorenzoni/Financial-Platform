"""Price view shared by the Commodities and Fixed Income (bond ETF) pages.

It contains, written once:
    - the period selector, the same as the equity page: preset buttons (6 months ...
      5 years, YTD) + a date range picker "<prefix>-dates". The picker is the single
      source of truth: the buttons only set its dates (as in equity.py)
    - the CSV download of the detail data of the selected security
    - the key numbers (last price, return, volatility, max drawdown)
    - the price chart with moving averages
    - the risk section (drawdown + rolling volatility)
    - the MARKET STATISTICS block of section 2.4 of the brief (as "Whole market" in
      equity.py): key numbers across the securities, histogram of their returns
      (only for markets with more than 15 securities),
      performance over 1M / 3M / 6M / 1Y and comparison with the other markets.
      The layout and the tables work with % returns and with basis points (yields).

The page reads ONLY from the database (auto_update=False), like equity.py:
it never contacts the provider. All the calculations are in src/analytics.
Component ids are "<prefix>-..." (e.g. "cm-chart"), so two pages never clash.
"""
import pandas as pd  # >> Importa pandas con il nome breve pd, la libreria delle tabelle di dati (DataFrame) e delle serie (Series); qui serve soprattutto per le date (pd.Timestamp) e per tagliare le serie dei prezzi tra due giorni.
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome go, con cui si costruiscono i grafici: go.Figure() è una figura, go.Scatter una linea; Dash li mostra nei componenti dcc.Graph.
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update  # >> Importa da Dash: html e dcc per i componenti, Input, Output e State per i callback, ALL (un "jolly" che fa reagire un callback a tutti i componenti con un certo tipo di id, per esempio tutti i pulsanti di periodo), ctx (il "contesto" del callback, che dice quale input l'ha fatto scattare) e no_update ("non cambiare niente").
from plotly.subplots import make_subplots  # >> Importa make_subplots, che crea una figura con più grafici uno sopra l'altro che condividono l'asse delle date; serve per il grafico del rischio (drawdown sopra, volatilità sotto).

from src.analytics import overview, rates, returns, risk  # >> Importa quattro moduli di calcolo: overview (numeri della tabella di mercato), rates (calcoli per i rendimenti dei titoli di Stato, in punti base), returns (rendimenti e scelta del prezzo) e risk (volatilità e drawdown); questa pagina non contiene formule, come dice la docstring.
from src.analytics.stats import market_stats  # >> Importa market_stats, la funzione che calcola le statistiche di tutti i titoli di un mercato (media, mediana, dispersione, migliore e peggiore).
from src.analytics.periods import PRESETS, clamp_range, period_bounds  # >> Importa da periods.py: PRESETS, la lista dei periodi preimpostati (6 months, 1 year, ..., YTD), clamp_range, che tiene le date dentro i dati disponibili, e period_bounds, che calcola inizio e fine di un periodo preimpostato.
from src.export import export_filename, security_frame, to_csv_bytes, yield_frame  # >> Importa da export.py le funzioni dei CSV: il nome del file, la tabella del singolo titolo, la trasformazione in byte e la tabella dei rendimenti (yield_frame).
from src.modules._common import controls  # >> Importa controls da _common.py, che costruisce i menu del titolo e della frequenza.
from src.ui.components import fmt, grid_table, kpi_card, pct, tone_of  # >> Importa da components.py i mattoni grafici: fmt (numero formattato), grid_table (tabella), kpi_card (riquadro di un numero chiave), pct (percentuale) e tone_of (che restituisce "positive" o "negative" per colorare un numero in verde o rosso).

MA_SHORT = 20         # days of the short moving average (about 1 month)  # >> Crea MA_SHORT = 20: i giorni della media mobile corta, circa un mese di borsa; una media mobile è la media degli ultimi N prezzi, ricalcolata ogni giorno, che rende più leggibile la tendenza.
MA_LONG = 50          # days of the long moving average (about 1 quarter)  # >> Crea MA_LONG = 50: i giorni della media mobile lunga, circa un trimestre; quando la corta passa sopra la lunga, spesso è il segno di una tendenza al rialzo.
VOL_WINDOW = 21       # days of the rolling volatility window (about 1 month)  # >> Crea VOL_WINDOW = 21: i giorni della finestra della volatilità "mobile", circa un mese; si calcola la volatilità degli ultimi 21 giorni, giorno per giorno, per vedere quando il titolo è stato più agitato.
POSITIVE = "#17803d"  # same green / red as the CSS of the dashboard  # >> Crea POSITIVE, il verde usato per i valori positivi, in codice colore esadecimale; come dice il commento degli autori, è lo stesso verde del CSS della dashboard.
NEGATIVE = "#c0392b"  # >> Crea NEGATIVE, il rosso dei valori negativi.
DEFAULT_PRESET = "1 year"   # period selected when the page opens (same as equity)  # >> Crea DEFAULT_PRESET = "1 year": come dice il commento degli autori, è il periodo già selezionato quando la pagina si apre, lo stesso della pagina equity.


def read_prices(service, instrument_id, start, end):  # >> FUNZIONE: legge dal database il titolo scelto e i suoi prezzi giornalieri tra start ed end, e restituisce la coppia (titolo, prezzi), oppure (None, None) se il titolo non esiste; come spiega la docstring usa solo il DataService e non chiama mai la fonte (auto_update=False), così la pagina è veloce e mostra esattamente quello che c'è nel database; la chiamano register_detail_download e register_price_view_callbacks di questo file e fixed_income.py; nella dashboard sono i dati del grafico del singolo titolo. HOW TO SAY IT: "read_prices reads the selected security and its daily prices between two dates, only from the database. The data provider is never called here, so the page is fast and shows exactly what is stored."
    """(instrument, daily prices between `start` and `end`) read from the database.

    Only the DataService is used. The provider is never called (auto_update=False),
    so the page stays fast and shows exactly what is saved in the database.
    start / end missing (None) = from the first / up to the last price.
    """
    instrument = service.repo.get_instrument_by_id(int(instrument_id))  # >> Legge il titolo dal suo id, che arriva dal menu; int() lo converte in numero.
    if instrument is None:  # >> Se il titolo non esiste, ...
        return None, None  # >> ... il chiamante riceve (None, None) e mostrerà un messaggio.
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],  # >> Legge i prezzi dal database con get_prices del servizio, usando simbolo e mercato del titolo; ...
                              start=start, end=end, auto_update=False)  # >> ... tra start ed end, con auto_update=False, cioè senza mai scaricare.
    return instrument, data  # >> Il chiamante riceve il titolo e la tabella dei prezzi.


def between(prices, start, end):  # >> FUNZIONE: taglia una serie o una tabella di prezzi tra due date, dove None vuol dire "nessun limite", e la restituisce; la usano commodities.py, fixed_income.py e altre funzioni di questo file; nella dashboard serve a mostrare solo il periodo scelto. HOW TO SAY IT: "between returns the part of a price series between two dates; a missing date means no limit on that side."
    """Part of a price series (or table) between two dates (None = no limit)."""
    if len(prices) == 0:          # no prices at all (no date index): nothing to cut  # >> Se la serie è vuota, come dice il commento degli autori non ha nemmeno un indice di date e non c'è niente da tagliare: confrontarla con una data darebbe errore.
        return prices  # >> Il chiamante riceve la serie vuota così com'è.
    if start:  # >> Se c'è una data di inizio, ...
        prices = prices[prices.index >= pd.Timestamp(start)]  # >> ... tiene solo le righe con data maggiore o uguale: prices.index >= data dà una serie di True/False e prices[...] tiene le righe True; pd.Timestamp trasforma il testo "2025-11-30" in data.
    if end:  # >> Se c'è una data di fine, ...
        prices = prices[prices.index <= pd.Timestamp(end)]  # >> ... tiene solo le righe fino a quella data, compresa.
    return prices  # >> Il chiamante riceve la serie tagliata.


def _iso(day):  # >> FUNZIONE: trasforma una data in testo "AAAA-MM-GG", il formato che il selettore di date di Dash (DatePickerRange) si aspetta, oppure restituisce None; la usano register_period_callbacks di questo file ed equity.py; nella dashboard sono le date mostrate nel selettore. HOW TO SAY IT: "_iso writes a date as year-month-day text, the format the date picker needs."
    """Date as YYYY-MM-DD text for the date picker (None if missing)."""
    return None if day is None else pd.Timestamp(day).strftime("%Y-%m-%d")  # >> Il chiamante riceve None se la data manca, altrimenti la data come testo: pd.Timestamp la rende una data di pandas e .strftime("%Y-%m-%d") la scrive, per esempio "2026-11-30".


def read_market_prices(service, exchange_code):  # >> FUNZIONE: legge dal database i prezzi di TUTTI i titoli di un mercato su tutta la storia, come tabella larga (una colonna per simbolo), aggiungendo anche una colonna vuota per i titoli senza prezzi, così, come dice la docstring, le tabelle della panoramica li mostrano con "n/a" invece di nasconderli; la chiamano overview_numbers in commodities.py, fixed_income.py e price_stats_content di questo file; nella dashboard è la base della panoramica di mercato. HOW TO SAY IT: "read_market_prices reads the prices of every security of a market as a wide table. Securities without prices still get an empty column, so the overview lists them as not available instead of hiding them."
    """Prices of ALL the securities of a market, whole history (date x symbol).

    Read only from the database through the DataService (benchmark indices are
    left out by the service). Empty DataFrame when the market has no prices.
    A security without prices still gets a (empty) column, so the overview tables
    list it with 'n/a' instead of hiding it, like the equity "Whole market" table.
    """
    prices = service.get_market_prices(exchange_code, field="close")  # >> Legge la tabella larga delle chiusure del mercato con get_market_prices del servizio (gli indici di riferimento sono già esclusi).
    if prices.empty:  # >> Se è vuota, il mercato non ha nessun prezzo, ...
        return prices  # >> ... e il chiamante riceve la tabella vuota.
    symbols = [i["symbol"] for i in service.repo.get_instruments(exchange_code=exchange_code)]  # >> La lista dei simboli di tutti i titoli del mercato, anche quelli senza prezzi, con una list comprehension.
    return prices.reindex(columns=list(dict.fromkeys([*prices.columns, *symbols])))  # >> Il chiamante riceve la tabella con le colonne riordinate con .reindex: [*prices.columns, *symbols] unisce le due liste, dict.fromkeys(...) toglie i doppioni mantenendo l'ordine, e le colonne nuove (titoli senza prezzi) vengono create piene di NaN.


def market_instruments(service, exchange_code):  # >> FUNZIONE: restituisce un dizionario simbolo -> titolo con tutti i titoli di un mercato, utile per trovare in fretta nomi e valute; la chiamano commodities.py e fixed_income.py; nella dashboard servono i nomi e le valute nelle tabelle della panoramica. HOW TO SAY IT: "market_instruments returns a dictionary from symbol to security for a market, so the tables can quickly show names and currencies."
    """{symbol: instrument} of the securities of a market (names and currencies)."""
    return {i["symbol"]: i for i in service.repo.get_instruments(exchange_code=exchange_code)}  # >> Il chiamante riceve il dizionario costruito con una dict comprehension dalla lista dei titoli del mercato.


def security_label(instrument, symbol):  # >> FUNZIONE: restituisce il nome da mostrare per un titolo, per esempio "Gold (GC=F)", oppure solo il simbolo se il titolo non è noto; la chiamano commodities.py e fixed_income.py; nella dashboard è la prima colonna delle tabelle della panoramica. HOW TO SAY IT: "security_label returns the display name of a security, with its symbol in brackets."
    """'Gold (GC=F)', or just the symbol when the instrument is not known."""
    if instrument is None:  # >> Se il titolo non è noto, ...
        return symbol  # >> ... il chiamante riceve solo il simbolo.
    return f"{instrument['name'] or symbol} ({symbol})"  # >> Il chiamante riceve una f-string con il nome (o il simbolo se il nome manca) e il simbolo tra parentesi.


def best_first(table, column="return_period"):  # >> FUNZIONE: ordina le righe di una tabella dalla migliore alla peggiore secondo una colonna, di default il rendimento nel periodo, mettendo in fondo i titoli senza valore; la chiamano overview_numbers in commodities.py e fixed_income.py; nella dashboard decide l'ordine delle righe della tabella della panoramica. HOW TO SAY IT: "best_first sorts the rows from the best to the worst value of a column, with the missing values at the end."
    """Rows sorted by `column`, best to worst; securities without a value go last."""
    return table.sort_values(column, ascending=False, na_position="last")  # >> Il chiamante riceve la tabella ordinata con .sort_values: ascending=False ordina dal più grande al più piccolo e na_position="last" mette in fondo i valori mancanti.


def signed_pct(value):  # >> FUNZIONE: restituisce un rendimento scritto come percentuale dentro un html.Span colorato di verde (guadagno) o rosso (perdita); la chiamano commodities.py e fixed_income.py; nella dashboard sono le celle colorate dei rendimenti nelle tabelle. HOW TO SAY IT: "signed_pct writes a return as a percentage, coloured green for a gain and red for a loss."
    """A return in % coloured green (gain) or red (loss), for the overview tables."""
    return html.Span(pct(value), className=tone_of(value))  # >> Il chiamante riceve un html.Span (un pezzo di testo in linea, il tag <span>) con la percentuale scritta da pct e la classe CSS scelta da tone_of, "positive" o "negative", che lo colora.


def no_prices_message(instrument):  # >> FUNZIONE: costruisce il messaggio breve mostrato quando un titolo non ha abbastanza prezzi nel periodo, suggerendo il comando per caricarli; la chiamano price_view_content di questo file e fixed_income.py; nella dashboard è il testo rosso al posto dei grafici. HOW TO SAY IT: "no_prices_message builds the short message shown when a security has too few prices, including the command to load them."
    """Short message shown when a security has no (or too few) prices in the database."""
    return (f"Not enough price data for {instrument['name'] or instrument['symbol']} "  # >> Il chiamante riceve un testo composto da tre f-string unite: "Not enough price data for" con il nome del titolo, ...
            f"({instrument['symbol']}) in the selected period. Load the data with "  # >> ... il simbolo tra parentesi e "in the selected period", ...
            f"'py manage.py update --asset-class {instrument['asset_class']}'.")  # >> ... e il comando da eseguire, con la classe del titolo, per esempio py manage.py update --asset-class commodities.


def money(value, currency):  # >> FUNZIONE: scrive un numero con la sua valuta, per esempio "3,654.00 USD", oppure "n/a" se manca; la chiamano commodities.py, fixed_income.py e price_kpis di questo file; nella dashboard è l'ultimo prezzo nelle tabelle e nei riquadri. HOW TO SAY IT: "money formats a number with its currency, or n/a when it is missing."
    """Number with its currency, e.g. '3,654.00 USD' ('n/a' if missing)."""
    text = fmt(value)  # >> Formatta il numero con fmt di components.py, per esempio con il separatore delle migliaia e due decimali.
    return text if text == "n/a" or not currency else f"{text} {currency}"  # >> Il chiamante riceve il testo da solo se è "n/a" o se non c'è una valuta, altrimenti il testo seguito dalla valuta.


def price_kpis(close, currency):  # >> FUNZIONE: costruisce i quattro riquadri dei numeri chiave di una serie di prezzi: ultimo prezzo, rendimento, volatilità annualizzata e massimo drawdown; come dice la docstring, i calcoli di analytics danno numeri decimali (0.12) e pct() li mostra come percentuali (12%); la chiama price_view_content di questo file; nella dashboard è la riga dei 4 riquadri sopra il grafico del titolo. HOW TO SAY IT: "price_kpis builds the four key number cards of a security: last price, total return, annualised volatility and maximum drawdown. The numbers come from the analytics modules."
    """The four key numbers of a price series (analytics gives decimals, pct() shows %)."""
    total = returns.total_return(close)  # >> Il rendimento totale nel periodo: ultimo prezzo diviso il primo, meno 1.
    daily = returns.simple_returns(close)  # >> I rendimenti giornalieri semplici, cioè la variazione percentuale da un giorno all'altro, necessari per la volatilità.
    return [  # >> Il chiamante riceve una lista di quattro riquadri.
        kpi_card("Last price", money(close.iloc[-1], currency)),  # >> Il riquadro "Last price" con l'ultimo prezzo (.iloc[-1] prende l'ultimo elemento per posizione) e la valuta.
        kpi_card("Return", pct(total), tone_of(total)),  # >> Il riquadro "Return" con il rendimento, colorato di verde o rosso da tone_of.
        kpi_card("Volatility (ann.)", pct(risk.volatility(daily))),  # >> Il riquadro "Volatility (ann.)" con la volatilità annualizzata dei rendimenti giornalieri.
        kpi_card("Max drawdown", pct(risk.max_drawdown(close)), "negative"),  # >> Il riquadro "Max drawdown", la perdita massima dal punto più alto al punto più basso successivo, sempre colorato di rosso ("negative") perché è una perdita.
    ]


def price_chart(close, frequency, title, y_label):  # >> FUNZIONE: disegna il grafico a linee del prezzo con la media mobile a 20 giorni e quella a 50 giorni, alla frequenza scelta (giornaliera, settimanale o mensile), e restituisce la figura; come spiega la docstring le medie sono calcolate sui prezzi GIORNALIERI, così "20 giorni" vuol dire sempre 20 giorni, e solo dopo le tre linee vengono ridotte alla frequenza scelta; la chiama price_view_content di questo file; nella dashboard è il grafico grande del singolo titolo. HOW TO SAY IT: "price_chart draws the price with a twenty-day and a fifty-day moving average. The averages are computed on daily prices first, and only then reduced to the chosen frequency, so twenty days always means twenty days."
    """Line chart of the price with a 20-day and a 50-day moving average.

    The averages are computed on DAILY prices (so "20-day" always means 20 days)
    and only then the three lines are reduced to the chosen frequency.
    """
    lines = {  # >> Crea un dizionario nome della linea -> serie, con le tre linee da disegnare.
        "Price": close,  # >> La linea del prezzo, cioè la serie delle chiusure così com'è.
        f"{MA_SHORT}-day average": returns.moving_average(close, MA_SHORT),  # >> La media mobile corta, calcolata con returns.moving_average sugli ultimi 20 prezzi giornalieri; la chiave è una f-string, "20-day average", il nome nella legenda.
        f"{MA_LONG}-day average": returns.moving_average(close, MA_LONG),  # >> La media mobile lunga sugli ultimi 50 prezzi, con nome "50-day average".
    }
    figure = go.Figure()  # >> Crea una figura vuota a cui aggiungere le linee.
    for name, series in lines.items():  # >> Ciclo sulle tre linee: .items() dà a ogni giro il nome e la serie.
        series = returns.resample_prices(series, frequency).dropna()  # >> Riduce la serie alla frequenza scelta con returns.resample_prices (per esempio un prezzo per settimana, l'ultimo della settimana) e toglie i valori mancanti; le medie mobili hanno valori mancanti all'inizio, perché servono 20 o 50 giorni prima di poterle calcolare.
        if series.empty:          # short history: the average has no value yet  # >> Se la serie è vuota, come dice il commento degli autori la storia è troppo corta e la media non ha ancora nessun valore, ...
            continue  # >> ... quindi salta questa linea invece di aggiungerne una vuota alla legenda.
        width = 2 if name == "Price" else 1.3  # >> Lo spessore della linea: 2 per il prezzo, più evidente, 1.3 per le medie.
        figure.add_scatter(x=series.index, y=series, name=name, mode="lines",  # >> Aggiunge la linea alla figura con add_scatter: x sono le date, y i valori, name il nome nella legenda e mode="lines" disegna una linea continua senza punti; continua sotto.
                           line=dict(width=width),  # >> Lo spessore scelto sopra, passato come dizionario di stile della linea.
                           hovertemplate=f"{name}: %{{y:,.2f}}<extra></extra>")  # >> Il testo del suggerimento al passaggio del mouse: il nome della linea e il valore con il separatore delle migliaia e due decimali; nella f-string le doppie graffe {{ }} scrivono graffe vere, quelle che Plotly legge come %{y:,.2f}.
    figure.update_xaxes(hoverformat="%Y-%m-%d")  # >> Nel suggerimento le date sono scritte come AAAA-MM-GG.
    figure.update_layout(title=title, yaxis_title=y_label, showlegend=True)  # >> Imposta il titolo del grafico, il titolo dell'asse y (per esempio "Price (USD)") e mostra la legenda con le tre linee.
    return figure  # >> price_view_content riceve la figura pronta.


def risk_chart(close):  # >> FUNZIONE: disegna la figura del rischio con due grafici uno sopra l'altro sulle stesse date: il drawdown, cioè quanto il prezzo è sotto il suo massimo precedente, e la volatilità mobile a 21 giorni annualizzata; restituisce la figura; la chiamano price_view_content di questo file e fixed_income.py; nella dashboard è il grafico della sezione "Risk". HOW TO SAY IT: "risk_chart draws two charts sharing the same dates: the drawdown, how far the price is below its previous peak, and the twenty-one-day rolling volatility. Together they show when the security lost the most and when it was most nervous."
    """Two charts, one above the other, with the same dates:
    drawdown (loss from the previous peak) and 21-day rolling volatility (annualised).
    """
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,  # >> Crea una figura con 2 righe e 1 colonna di grafici; shared_xaxes=True fa sì che i due grafici condividano l'asse delle date, così uno zoom su uno vale anche per l'altro; vertical_spacing è lo spazio tra i due; ...
                           subplot_titles=("Drawdown from the previous peak",  # >> ... e subplot_titles dà un titolo a ciascun grafico: il primo "Drawdown from the previous peak", ...
                                           f"Rolling volatility ({VOL_WINDOW} days, annualised)"))  # >> ... il secondo "Rolling volatility (21 days, annualised)", con il numero di giorni inserito dalla f-string.
    falls = risk.drawdown(close)  # >> Calcola il drawdown con risk.drawdown: per ogni giorno, prezzo diviso il massimo raggiunto fino a quel giorno, meno 1; è 0 sui nuovi massimi e negativo nelle discese, per esempio -0.25 vuol dire 25% sotto il massimo.
    figure.add_scatter(x=falls.index, y=falls, name="Drawdown", mode="lines", fill="tozeroy",  # >> Aggiunge la linea del drawdown; fill="tozeroy" colora l'area tra la linea e lo zero, così le discese si vedono come "buche"; continua sotto.
                       line=dict(color=NEGATIVE, width=1), row=1, col=1,  # >> Colore rosso e linea sottile; row=1, col=1 mette la linea nel grafico in alto.
                       hovertemplate="Drawdown: %{y:.1%}<extra></extra>")  # >> Il suggerimento al passaggio del mouse, con il drawdown come percentuale con un decimale.
    volatility = risk.rolling_volatility(returns.simple_returns(close), VOL_WINDOW).dropna()  # >> Calcola la volatilità mobile: prima i rendimenti giornalieri, poi la loro deviazione standard sugli ultimi 21 giorni, annualizzata con risk.rolling_volatility; .dropna() toglie i primi 20 giorni senza valore.
    if volatility.empty:  # >> Se non resta nessun valore, cioè ci sono meno di 21 giorni di dati, ...
        figure.add_annotation(text=f"Volatility: fewer than {VOL_WINDOW} days of data",  # >> ... scrive una nota al centro del grafico in basso invece della linea: add_annotation aggiunge un testo, qui "Volatility: fewer than 21 days of data"; ...
                              xref="x2 domain", yref="y2 domain", x=0.5, y=0.5,  # >> ... xref e yref "x2 domain" e "y2 domain" dicono di posizionarlo rispetto al secondo grafico, e x=0.5, y=0.5 vuol dire esattamente al centro; ...
                              showarrow=False)  # >> ... showarrow=False toglie la freccia che Plotly disegnerebbe.
    else:  # >> Altrimenti, se c'è la volatilità, ...
        figure.add_scatter(x=volatility.index, y=volatility, name="Volatility", mode="lines",  # >> ... aggiunge la sua linea, ...
                           row=2, col=1,  # >> ... nel secondo grafico, quello in basso (row=2), ...
                           hovertemplate="Volatility: %{y:.1%}<extra></extra>")  # >> ... con il suggerimento della volatilità in percentuale.
    figure.update_yaxes(tickformat=".0%")  # >> Scrive i numeri degli assi y di entrambi i grafici come percentuali senza decimali.
    figure.update_xaxes(hoverformat="%Y-%m-%d")  # >> Nel suggerimento le date sono scritte come AAAA-MM-GG.
    figure.update_layout(title="Risk", showlegend=False, height=480)  # >> Titolo "Risk", nessuna legenda (ogni grafico ha già il suo titolo) e altezza di 480 pixel, perché due grafici sovrapposti hanno bisogno di più spazio.
    return figure  # >> Il chiamante riceve la figura con i due grafici.


def download_button(name, label="Download CSV"):  # >> FUNZIONE: costruisce un pulsante "Download CSV" insieme al suo componente dcc.Download, con id "<name>-btn" per il pulsante e "<name>" per il download; come dice la docstring ha lo stesso aspetto del pulsante della pagina equity; la chiamano commodities.py, fixed_income.py e split_controls di questo file; nella dashboard è il pulsante che scarica il CSV. HOW TO SAY IT: "download_button creates a Download CSV button together with an invisible dcc.Download component. A callback listens to the button and sends the file to the Download component."
    """CSV button with its dcc.Download (ids "<name>-btn" and "<name>"): the same
    button, CSS class and wrapper (a "control" div) as the equity page.
    The market CSV buttons go at the end of the period row, next to the dates; the
    security CSV button at the end of the security bar."""
    return html.Div([  # >> Il chiamante riceve un Div che contiene due componenti: ...
        html.Button(label, id=f"{name}-btn", className="download-btn"),  # >> ... il pulsante html.Button con il testo (di default "Download CSV"), l'id "<name>-btn" che il callback del download ascolta, e la classe CSS "download-btn"; ...
        dcc.Download(id=name),  # >> ... e dcc.Download, un componente invisibile: quando un callback gli manda un file, il browser lo scarica.
    ], className="control")  # >> Chiude il Div con la classe CSS "control", la stessa delle altre caselle della barra, così il pulsante è allineato con i menu.


def period_selector(prefix, buttons=()):  # >> FUNZIONE: costruisce la riga del periodo, uguale a quella della pagina equity: a sinistra i pulsanti dei periodi preimpostati (6 months, 1 year, ..., YTD), a destra il selettore delle date personalizzate, poi gli eventuali pulsanti CSV e una memoria invisibile con il periodo in uso; gli id dei pulsanti sono dizionari {"type": ..., "index": ...}, così un solo callback con ALL li può ascoltare tutti; la chiama split_controls di questo file; nella dashboard è la riga "Period" in cima alla pagina. HOW TO SAY IT: "period_selector builds the period row: preset buttons on the left and a custom date range on the right. The date picker is the single source of truth: the buttons only set its dates."
    """Period row of the equity page: preset buttons on the left, custom dates on the
    right. Ids: {"type": "<prefix>-preset", "index": preset}, "<prefix>-dates" and
    the store "<prefix>-preset" (preset in use, None for custom dates).
    buttons: download buttons of the market tables, placed after the dates
    (as the equity download button, last item of its bar)."""
    return html.Div([  # >> Il chiamante riceve un Div che contiene tutta la riga.
        html.Div([  # >> Il primo blocco: un Div per i pulsanti preimpostati.
            html.Label("Period", className="field-label"),  # >> L'etichetta "Period" sopra i pulsanti.
            html.Div([html.Button(p, id={"type": f"{prefix}-preset", "index": p}, n_clicks=0,  # >> Una list comprehension che crea un html.Button per ogni periodo di PRESETS: il testo è il nome del periodo, l'id è un dizionario con "type" uguale per tutti e "index" diverso per ognuno (un "pattern-matching id"), e n_clicks=0 parte da zero clic; ...
                                  className="period-btn") for p in PRESETS],  # >> ... con la classe CSS "period-btn"; "for p in PRESETS" è il ciclo della comprehension.
                     className="period-buttons"),  # >> La classe "period-buttons" mette i pulsanti in fila.
        ], className="control"),  # >> Chiude il primo blocco con la classe "control".
        html.Div([  # >> Il secondo blocco, per le date personalizzate.
            html.Label("Custom period", className="field-label"),  # >> L'etichetta "Custom period".
            dcc.DatePickerRange(id=f"{prefix}-dates", display_format="YYYY-MM-DD",  # >> dcc.DatePickerRange è il selettore di un intervallo di date con due caselle e un calendario; il suo id "<prefix>-dates" (per esempio "cm-dates") è letto da tutti i callback della pagina, ed è come dice la docstring del file l'unica "fonte di verità" del periodo; display_format scrive le date come AAAA-MM-GG; ...
                                start_date_placeholder_text="From",  # >> ... il testo grigio "From" nella casella vuota di inizio, ...
                                end_date_placeholder_text="To",  # >> ... e "To" in quella di fine; ...
                                minimum_nights=0, updatemode="bothdates"),  # >> ... minimum_nights=0 permette di scegliere inizio e fine nello stesso giorno, e updatemode="bothdates" aggiorna il valore solo quando sono state scelte tutte e due le date, così i callback non scattano a metà scelta.
        ], className="control"),  # >> Chiude il secondo blocco.
        *buttons,  # >> Inserisce uno per uno, grazie all'asterisco, gli eventuali pulsanti CSV del mercato, dopo le date.
        dcc.Store(id=f"{prefix}-preset", data=DEFAULT_PRESET),  # >> Una memoria invisibile dcc.Store con id "<prefix>-preset" che ricorda il periodo preimpostato in uso, all'inizio "1 year"; vale None quando l'utente sceglie date personalizzate.
    ], className="controls period-row")  # >> Chiude la riga con le classi "controls" e "period-row", che la dispongono in orizzontale.


def split_controls(prefix, options, market_buttons=()):  # >> FUNZIONE: costruisce le due barre di controllo di una pagina e le restituisce come coppia: la riga del periodo, in cima alla pagina perché comanda sia la panoramica sia il singolo titolo, e la barra del titolo, con il menu del titolo, il menu della frequenza e il CSV del titolo; la chiamano commodities.py e fixed_income.py; nella dashboard sono le due barre di menu della pagina. HOW TO SAY IT: "split_controls returns the two control bars of a page: the period row at the top, which drives the whole page, and the security bar with the security and frequency selectors and the CSV download."
    """(period row, security bar) of a page.

    The period row (equity style, see period_selector) goes at the top of the page,
    because it drives both the market overview and the detail view. The security bar
    has the security and frequency selectors of _common.controls() (same ids) and the
    CSV download of the selected security ("<prefix>-download").
    market_buttons: CSV buttons of the market tables, shown next to the dates.
    """
    bar = controls(prefix, options)          # [security, period, frequency]  # >> Costruisce la barra standard di _common.py, che come dice il commento degli autori contiene tre elementi: titolo, periodo e frequenza.
    security, _days, frequency = bar.children   # the "days" radio is replaced by the row  # >> Prende i tre elementi della barra (bar.children è la lista dei figli di un componente) e li spacchetta; il periodo a giorni non serve, per questo si chiama _days, perché come dice il commento degli autori è sostituito dalla riga del periodo.
    return (period_selector(prefix, market_buttons),  # >> Il chiamante riceve una coppia: per prima la riga del periodo con i pulsanti CSV del mercato, ...
            html.Div([security, frequency, download_button(f"{prefix}-download")],  # >> ... per seconda una nuova barra con il menu del titolo, il menu della frequenza e il pulsante del CSV del titolo, con id "<prefix>-download", ...
                     className="controls"))  # >> ... con la classe CSS "controls".


def price_view_blocks(prefix):  # >> FUNZIONE: restituisce la lista dei componenti della vista del singolo titolo, vuoti, da mettere nel layout dopo i controlli: messaggio, riquadri dei numeri chiave, grafico dei prezzi e sezione del rischio; li riempie il callback di register_price_view_callbacks o quello di fixed_income.py; la chiamano commodities.py e fixed_income.py; nella dashboard è la parte "Single commodity" o "Single ETF". HOW TO SAY IT: "price_view_blocks returns the empty components of the single security view: a message, the key number cards, the price chart and the risk chart. A callback fills them when the user picks a security."
    """Components of the price view, to put in the layout of a page after its controls."""
    return [  # >> Il chiamante riceve una lista, che inserirà con l'asterisco nel layout.
        html.Div(id=f"{prefix}-message", className="error"),  # >> Il Div del messaggio, con classe "error" (testo rosso), vuoto finché non manca qualche dato.
        html.Div(id=f"{prefix}-kpis", className="kpi-row"),  # >> Il Div dei quattro riquadri dei numeri chiave, con classe "kpi-row" che li mette in fila.
        dcc.Graph(id=f"{prefix}-chart"),  # >> Il grafico dei prezzi con le medie mobili, id "<prefix>-chart".
        html.Div([  # >> Il Div della sezione del rischio, ...
            html.H3("Risk"),  # >> ... con il sottotitolo "Risk", ...
            html.P("How deep the falls were and how much the price moved over time.",  # >> ... la spiegazione: quanto sono state profonde le discese e quanto si è mosso il prezzo nel tempo, ...
                   className="hint"),  # >> ... con lo stile dei suggerimenti, ...
            dcc.Graph(id=f"{prefix}-risk-chart"),  # >> ... e il grafico del rischio, id "<prefix>-risk-chart".
        ], id=f"{prefix}-risk-section"),  # >> Chiude il Div della sezione con l'id "<prefix>-risk-section", che fixed_income.py usa per nasconderla quando serve.
    ]


def price_view_content(instrument, data, frequency):  # >> FUNZIONE: calcola tutto il contenuto della vista di un titolo e lo restituisce come tupla (messaggio, riquadri, grafico dei prezzi, grafico del rischio); con meno di 2 prezzi restituisce solo un messaggio e grafici vuoti, come dice la docstring; la chiamano register_price_view_callbacks di questo file e fixed_income.py; nella dashboard riempie la vista del singolo titolo. HOW TO SAY IT: "price_view_content computes everything shown for one security: the key numbers, the price chart and the risk chart. With fewer than two prices it returns only a message."
    """(message, kpis, price chart, risk chart) for one security and its prices.

    With fewer than 2 prices only a short message is returned (empty charts).
    """
    close = returns.pick_price(data)  # >> Sceglie la colonna di prezzo con returns.pick_price, la chiusura rettificata se c'è, altrimenti la chiusura.
    if len(close) < 2:  # >> Se ci sono meno di 2 prezzi, non si può calcolare nessun rendimento, ...
        return no_prices_message(instrument), [], go.Figure(), go.Figure()  # >> ... il chiamante riceve il messaggio di no_prices_message, nessun riquadro e due figure vuote.
    currency = instrument.get("currency")  # >> La valuta del titolo, oppure None.
    title = f"{instrument['name'] or instrument['symbol']} - {instrument['symbol']}"  # >> Il titolo del grafico, per esempio "Gold - GC=F".
    y_label = f"Price ({currency})" if currency else "Price"  # >> Il titolo dell'asse y, "Price (USD)" se la valuta è nota, altrimenti solo "Price".
    return ("", price_kpis(close, currency), price_chart(close, frequency, title, y_label),  # >> Il chiamante riceve la tupla: nessun messaggio, i quattro riquadri, il grafico dei prezzi con la frequenza scelta, ...
            risk_chart(close))  # >> ... e il grafico del rischio.


def register_period_callbacks(app, service, prefix):  # >> FUNZIONE: collega il callback della riga del periodo: come dice la docstring i pulsanti preimpostati si limitano a IMPOSTARE le date del selettore, con la stessa logica della pagina equity, e i limiti del calendario sono la prima e l'ultima data con prezzi nel mercato della pagina; la chiamano commodities.py e fixed_income.py dentro i loro register_callbacks; nella dashboard fa funzionare i pulsanti "6 months", "1 year", ... e il calendario. HOW TO SAY IT: "register_period_callbacks connects the period row. A preset button only sets the dates of the date picker, ending on the last day with prices, and the picker is then read by every other callback of the page."
    """Period row: the buttons only SET the dates of the picker (same logic as equity).

    The limits of the picker are the first and last date with prices in the market of
    the page (store "<prefix>-exchange"); a preset ends on the last date with prices.
    """
    @app.callback(  # >> Registra il callback con il decoratore; gli Output e gli Input sono sulle righe seguenti.
        Output(f"{prefix}-dates", "start_date"), Output(f"{prefix}-dates", "end_date"),  # >> Output: la data di inizio e la data di fine del selettore "<prefix>-dates", che il callback imposta.
        Output(f"{prefix}-dates", "min_date_allowed"),  # >> Output: la prima data che il calendario permette di scegliere.
        Output(f"{prefix}-dates", "max_date_allowed"),  # >> Output: l'ultima data che il calendario permette di scegliere.
        Output({"type": f"{prefix}-preset", "index": ALL}, "className"),  # >> Output: la classe CSS di TUTTI i pulsanti di periodo, grazie ad ALL: il callback restituirà una lista di classi, una per pulsante, per evidenziare quello attivo.
        Output(f"{prefix}-preset", "data"),  # >> Output: la memoria del periodo preimpostato in uso.
        Input({"type": f"{prefix}-preset", "index": ALL}, "n_clicks"),  # >> Input: i clic di tutti i pulsanti di periodo, sempre con ALL.
        Input(f"{prefix}-exchange", "data"),  # >> Input: il codice del mercato nello Store della pagina, che c'è all'apertura e quindi fa scattare il callback subito.
        Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date"),  # >> Input: le due date del selettore, così il callback scatta anche quando l'utente sceglie le date a mano.
        State(f"{prefix}-preset", "data"),  # >> State: il periodo preimpostato in uso, letto ma che non fa scattare il callback.
    )
    def sync_period(_clicks, exchange_code, start, end, preset):  # >> FUNZIONE: decide le date del periodo: capisce cosa ha fatto scattare il callback (un pulsante, le date a mano o l'apertura della pagina), calcola inizio e fine e restituisce i 6 valori degli Output; non la chiama nessun file direttamente, la esegue Dash; nella dashboard aggiorna il calendario e il pulsante evidenziato. HOW TO SAY IT: "sync_period looks at what triggered the callback: a preset button sets a period that ends on the last price, while dates chosen by hand become a custom period and are only corrected to stay within the data."
        index = service.get_market_prices(exchange_code).index if exchange_code else []  # >> Le date con prezzi nel mercato, prese dall'indice della tabella dei prezzi di tutto il mercato; se non c'è un mercato, una lista vuota.
        first, last = (index.min(), index.max()) if len(index) else (None, None)  # >> La prima e l'ultima data con prezzi, oppure (None, None) se non ci sono date.
        trigger = ctx.triggered_id  # >> ctx.triggered_id è l'id del componente che ha fatto scattare il callback: un dizionario per un pulsante di periodo, il testo "<prefix>-dates" per il calendario.
        if isinstance(trigger, dict):                 # a preset button  # >> Se l'id è un dizionario, come dice il commento degli autori è stato cliccato un pulsante preimpostato, ...
            preset = trigger["index"]  # >> ... e il periodo scelto è il suo "index", per esempio "6 months".
        elif trigger == f"{prefix}-dates":            # dates chosen by hand: custom period  # >> Se invece è stato il calendario, le date sono state scelte a mano, come dice il commento degli autori: periodo personalizzato, ...
            preset = None  # >> ... quindi nessun periodo preimpostato.
        elif preset is None and start is None:  # >> Se non c'è né un periodo né una data di inizio, è la prima apertura della pagina, ...
            preset = DEFAULT_PRESET  # >> ... e si usa il periodo di default, "1 year".
        if preset:                                    # a preset ends on the last price  # >> Se c'è un periodo preimpostato, come dice il commento degli autori finisce sull'ultimo prezzo, ...
            start, end = period_bounds(preset, last, first)  # >> ... e period_bounds ne calcola inizio e fine partendo dall'ultima data con prezzi, non da oggi: così "1 year" mostra sempre un anno pieno di dati anche se l'ultimo aggiornamento è di qualche giorno fa.
        else:                                         # custom dates: only corrected  # >> Altrimenti, con le date personalizzate, come dice il commento degli autori, ...
            start, end = clamp_range(start, end, first, last)  # >> ... vengono solo corrette da clamp_range per stare dentro le date con dati.
        classes = ["period-btn active" if p == preset else "period-btn" for p in PRESETS]  # >> Le classi di tutti i pulsanti: "period-btn active" per quello in uso, che il CSS evidenzia, "period-btn" per gli altri.
        return _iso(start), _iso(end), _iso(first), _iso(last), classes, preset  # >> Dash riceve i 6 valori nell'ordine degli Output: inizio e fine come testo AAAA-MM-GG, i limiti del calendario, le classi dei pulsanti e il periodo in uso.


def detail_frame(instrument, data, start, end):  # >> FUNZIONE: costruisce la tabella del CSV del titolo scelto, una riga per giorno con i numeri della vista di dettaglio; come spiega la docstring, per un rendimento (simbolo con "^") il livello in % e le variazioni in punti base, per un prezzo il prezzo, il rendimento cumulato e il rendimento logaritmico; restituisce None con meno di 2 valori, come la pagina; la chiama download di questo file; nella dashboard è il contenuto del CSV del singolo titolo. HOW TO SAY IT: "detail_frame builds the CSV table of the selected security, one row per day. Yields are exported as levels and basis-point changes, prices as price and returns, so the file matches what the page shows."
    """CSV table of the selected security: the numbers of the detail view, one row per day.

    A yield ("^" symbol) gives its level in % and its changes in basis points
    (export.yield_frame); a price gives price, cumulative return % and log return
    (export.security_frame, as in equity). None with fewer than 2 values (as the page).
    """
    if rates.is_yield(instrument["symbol"]):  # >> Se il simbolo è un rendimento (rates.is_yield controlla se inizia con "^"), ...
        levels = data["close"].dropna() if data is not None and not data.empty else None  # >> ... prende le chiusure senza valori mancanti, cioè i livelli del rendimento, oppure None se non ci sono dati.
        if levels is None or len(levels) < 2:  # >> Se mancano o sono meno di 2, ...
            return None  # >> ... download riceve None e non scarica niente.
        return yield_frame(instrument["symbol"], levels, start, end)  # >> download riceve la tabella dei rendimenti costruita da yield_frame di export.py.
    prices = returns.pick_price(data)  # >> Per un prezzo normale sceglie la colonna di prezzo con pick_price.
    if len(prices) < 2:  # >> Se ci sono meno di 2 prezzi, ...
        return None  # >> ... download riceve None.
    return security_frame(instrument["symbol"], prices, start, end, instrument.get("currency"))  # >> download riceve la tabella del titolo costruita da security_frame di export.py, la stessa usata dalla pagina equity, con simbolo, prezzi, date e valuta.


def register_detail_download(app, service, prefix):  # >> FUNZIONE: collega il callback del CSV del titolo scelto nel periodo scelto; la chiamano commodities.py e fixed_income.py; nella dashboard è il pulsante "Download CSV" della barra del titolo. HOW TO SAY IT: "register_detail_download connects the CSV button of the security bar: on click, it reads the prices of the selected period and sends the file to the browser."
    """CSV of the selected security over the selected period ("<prefix>-download")."""
    @app.callback(  # >> Registra il callback con il decoratore.
        Output(f"{prefix}-download", "data"), Input(f"{prefix}-download-btn", "n_clicks"),  # >> Output: il componente dcc.Download "<prefix>-download"; Input: i clic del pulsante "<prefix>-download-btn".
        State(f"{prefix}-instrument", "value"),  # >> State: il titolo scelto nel menu.
        State(f"{prefix}-dates", "start_date"), State(f"{prefix}-dates", "end_date"),  # >> State: le due date del periodo.
        prevent_initial_call=True,  # >> prevent_initial_call=True: il callback non parte all'apertura della pagina, solo al clic.
    )
    def download(_clicks, instrument_id, start, end):  # >> FUNZIONE: prepara il CSV del titolo quando l'utente clicca il pulsante; riceve i clic (non usati), il titolo e le date; restituisce il file oppure no_update; la esegue Dash; nella dashboard fa scaricare il file. HOW TO SAY IT: "download creates the CSV file of the selected security for the selected period, or does nothing if there is nothing to export."
        if not start or not end or instrument_id is None:  # >> Se manca una data o il titolo, ...
            return no_update  # >> ... non succede niente.
        instrument, data = read_prices(service, instrument_id, start, end)  # >> Legge titolo e prezzi del periodo dal database.
        frame = detail_frame(instrument, data, start, end) if instrument else None  # >> Costruisce la tabella del CSV con detail_frame, solo se il titolo esiste.
        if frame is None:                   # nothing shown on the page: nothing to save  # >> Se la tabella è None, come dice il commento degli autori la pagina non mostra niente e quindi non c'è niente da salvare, ...
            return no_update  # >> ... e non succede niente.
        return dcc.send_bytes(to_csv_bytes(frame),  # >> Dash riceve il file da scaricare, impacchettato da dcc.send_bytes con i byte del CSV, ...
                              export_filename(instrument["symbol"], start, end))  # >> ... e il nome del file, per esempio "GC=F_2025-11-30_2026-11-30.csv".


def register_price_view_callbacks(app, service, prefix):  # >> FUNZIONE: collega il callback della vista del singolo titolo, che come dice la docstring scatta quando cambiano il titolo, il periodo o la frequenza; la chiama commodities.py (fixed_income.py ha una sua versione); nella dashboard aggiorna riquadri, grafico dei prezzi e grafico del rischio. HOW TO SAY IT: "register_price_view_callbacks connects the callback of the single security view: whenever the security, the period or the frequency change, it redraws the key numbers and the two charts."
    """Callback of the price view: it runs when the security, period or frequency change."""
    @app.callback(  # >> Registra il callback con il decoratore.
        Output(f"{prefix}-message", "children"),  # >> Output: il messaggio.
        Output(f"{prefix}-kpis", "children"),  # >> Output: i riquadri dei numeri chiave.
        Output(f"{prefix}-chart", "figure"),  # >> Output: il grafico dei prezzi.
        Output(f"{prefix}-risk-chart", "figure"),  # >> Output: il grafico del rischio.
        Input(f"{prefix}-instrument", "value"),  # >> Input: il titolo scelto nel menu "<prefix>-instrument".
        Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date"),  # >> Input: le due date del periodo.
        Input(f"{prefix}-freq", "value"),  # >> Input: la frequenza scelta nel menu "<prefix>-freq" (Daily, Weekly, Monthly).
    )
    def update(instrument_id, start, end, frequency):  # >> FUNZIONE: legge i prezzi del titolo nel periodo e restituisce i 4 valori della vista; la esegue Dash; nella dashboard è la vista del singolo titolo. HOW TO SAY IT: "update reads the prices of the selected security in the selected period and returns the message, the key numbers and the two charts."
        instrument, data = read_prices(service, instrument_id, start, end)  # >> Legge titolo e prezzi dal database.
        if instrument is None:  # >> Se il titolo non esiste, ...
            return "Security not found.", [], go.Figure(), go.Figure()  # >> ... Dash riceve il messaggio "Security not found.", nessun riquadro e due figure vuote.
        return price_view_content(instrument, data, frequency)  # >> Dash riceve i 4 valori calcolati da price_view_content.


# ------------------------------------------------------------- market statistics
STATS_HORIZONS = ["1 month", "3 months", "6 months", "1 year"]   # rows of the table  # >> Crea STATS_HORIZONS, la lista degli orizzonti della tabella delle performance delle statistiche di mercato: 1 mese, 3 mesi, 6 mesi, 1 anno; come dice il commento degli autori sono le righe della tabella.
MIN_HISTOGRAM = 15   # the histogram needs MORE securities than this, else it is hidden  # >> Crea MIN_HISTOGRAM = 15: come dice il commento degli autori l'istogramma della distribuzione dei rendimenti viene mostrato solo se il mercato ha PIÙ di 15 titoli, perché con pochi titoli un istogramma non dice niente.


def signed(value, formatter=pct):  # >> FUNZIONE: scrive un valore con il formattatore scelto (pct per le percentuali, bp per i punti base dei rendimenti) dentro un testo colorato di verde o rosso; la usano horizons_table e markets_table di questo file; nella dashboard sono le celle colorate delle tabelle delle statistiche. HOW TO SAY IT: "signed writes a value with the chosen formatter, percent or basis points, coloured green or red."
    """A value written with `formatter` (pct, or bp for yields), green or red."""
    return html.Span(formatter(value), className=tone_of(value))  # >> Il chiamante riceve un html.Span con il testo formattato e la classe CSS "positive" o "negative".


def stats_blocks(name, title, hint):  # >> FUNZIONE: costruisce i componenti vuoti di un blocco di statistiche di mercato: titolo, spiegazione, messaggio, riquadri, istogramma (nascosto all'inizio), tabella degli orizzonti e tabella degli altri mercati; tutti gli id iniziano con name, per esempio "cm-stats"; la chiamano commodities.py e fixed_income.py; nella dashboard è il blocco "Market statistics". HOW TO SAY IT: "stats_blocks creates the empty components of a market statistics block, all with ids that start with the given name, so a page can have more than one block."
    """Components of a market statistics block; ids start with `name`
    (e.g. "cm-stats"). Filled by a callback that returns stats_content()-like values."""
    return html.Div([  # >> Il chiamante riceve un Div con i componenti sotto.
        html.H4(title),  # >> Un titolo di quarto livello, html.H4, per esempio "Market statistics".
        html.P(hint, className="hint"),  # >> Il paragrafo di spiegazione, con lo stile dei suggerimenti.
        html.Div(id=f"{name}-message", className="error"),  # >> Il Div del messaggio, "<name>-message".
        html.Div(id=f"{name}-kpis", className="kpi-row"),  # >> Il Div dei riquadri, "<name>-kpis", in fila.
        html.Div(dcc.Graph(id=f"{name}-chart"), id=f"{name}-box", style={"display": "none"}),  # >> Il grafico dell'istogramma, dentro un Div "<name>-box" nascosto con display: none, che il callback mostrerà solo con più di 15 titoli.
        html.Div(id=f"{name}-horizons"),  # >> Il Div della tabella delle performance su vari orizzonti.
        html.Div(id=f"{name}-markets"),  # >> Il Div della tabella di confronto con gli altri mercati.
    ])


def stats_outputs(name):  # >> FUNZIONE: restituisce la lista dei 6 Output di un blocco di statistiche, nello stesso ordine dei valori calcolati da price_stats_content; la usano register_price_stats_callbacks di questo file e fixed_income.py; nella dashboard non si vede direttamente. HOW TO SAY IT: "stats_outputs returns the list of the six outputs of a statistics block, in the same order as the values computed for it, so the callbacks cannot mix them up."
    """Outputs of a statistics block, in the order of the values of stats_content()."""
    return [Output(f"{name}-message", "children"), Output(f"{name}-kpis", "children"),  # >> Il chiamante riceve la lista: il messaggio e i riquadri, ...
            Output(f"{name}-chart", "figure"), Output(f"{name}-box", "style"),  # >> ... la figura dell'istogramma e lo stile del suo Div, ...
            Output(f"{name}-horizons", "children"), Output(f"{name}-markets", "children")]  # >> ... e le due tabelle.


def no_stats(message):  # >> FUNZIONE: restituisce i 6 valori di un blocco di statistiche quando non ci sono dati: solo un messaggio, nessun riquadro, figura vuota, istogramma nascosto e nessuna tabella; la usano price_stats_content di questo file e fixed_income.py; nella dashboard è il messaggio al posto delle statistiche. HOW TO SAY IT: "no_stats returns the values of an empty statistics block: only a short message, with the chart hidden."
    """Values of a statistics block without data: only a short message."""
    return message, [], go.Figure(), {"display": "none"}, None, None  # >> Il chiamante riceve la tupla dei 6 valori, nell'ordine di stats_outputs.


def distribution_chart(values, median, title, value_label, percent=True):  # >> FUNZIONE: costruisce l'istogramma della distribuzione di un valore, per esempio il rendimento, tra i titoli di un mercato, e restituisce la coppia (figura, stile); come spiega la docstring lo disegna solo con PIÙ di 15 titoli, perché i mercati di materie prime e obbligazioni hanno pochi titoli e lì un istogramma direbbe poco; percent=True per le percentuali, False per i punti base; la chiamano price_stats_content di questo file e fixed_income.py; nella dashboard è l'istogramma delle statistiche di mercato. HOW TO SAY IT: "distribution_chart draws the histogram of a value across the securities of a market, with a line at the median. It is only shown when there are more than fifteen securities, because with a handful of commodities a histogram says very little."
    """(figure, style) of the distribution of a value across the securities of a market.

    values: Series, one value per security. The histogram (as in equity) is drawn ONLY
    when MORE than MIN_HISTOGRAM securities have a value: commodity and fixed income
    markets have few securities (2-6), where such a chart says little, so for them it is
    hidden and the KPIs and the tables give the numbers.
    percent=True: values are decimals shown as %; False: basis points.
    """
    values = values.dropna()  # >> Toglie i titoli senza valore.
    if len(values) <= MIN_HISTOGRAM:  # >> Se i titoli con un valore sono 15 o meno, ...
        return go.Figure(), {"display": "none"}  # >> ... il chiamante riceve una figura vuota e lo stile che nasconde il grafico.
    figure = go.Figure(go.Histogram(x=values, nbinsx=20, name="Securities"))  # >> Crea l'istogramma con go.Histogram: divide i valori in 20 intervalli (nbinsx=20) e disegna una barra alta quanto il numero di titoli in ogni intervallo.
    if median is not None:  # >> Se la mediana è nota, ...
        figure.add_vline(x=median, line_dash="dash", annotation_text="median")  # >> ... disegna una linea verticale tratteggiata in corrispondenza della mediana, con l'etichetta "median", così si vede dove sta il titolo "di mezzo".
    figure.update_layout(title=title, xaxis_title=value_label,  # >> Imposta il titolo del grafico e il titolo dell'asse x, ...
                         yaxis_title="Number of securities",  # >> ... il titolo dell'asse y, "Number of securities", ...
                         xaxis_tickformat=".0%" if percent else None,  # >> ... il formato dell'asse x come percentuale se percent è vero, altrimenti quello di default per i punti base, ...
                         showlegend=False, hovermode="closest")  # >> ... nessuna legenda e il suggerimento della barra più vicina al mouse.
    return figure, {}  # >> Il chiamante riceve la figura e uno stile vuoto, che rende visibile il Div dell'istogramma.


def horizons_table(summary, formatter=pct):  # >> FUNZIONE: costruisce la tabella "performance su diversi periodi": una riga per orizzonte (1 mese, 3 mesi, 6 mesi, 1 anno) con il numero di titoli e la media, la mediana, il migliore e il peggiore valore tra i titoli; la chiamano price_stats_content di questo file e fixed_income.py; nella dashboard è la prima tabella delle statistiche di mercato. HOW TO SAY IT: "horizons_table shows, for each horizon from one month to one year, the mean, median, best and worst return across the securities of the market."
    """Table "performance over different periods": one row per horizon with the mean,
    median, best and worst value across the securities (overview.horizon_summary)."""
    rows = [[label, str(int(row["count"])), signed(row["mean"], formatter),  # >> Costruisce le righe con una list comprehension: per ogni orizzonte l'etichetta, il numero di titoli come testo intero e la media colorata, ...
             signed(row["median"], formatter), signed(row["max"], formatter),  # >> ... la mediana, il migliore, ...
             signed(row["min"], formatter)] for label, row in summary.iterrows()]  # >> ... e il peggiore; summary.iterrows() scorre le righe del riepilogo, una per orizzonte.
    titles = {"Securities": "Securities with enough history for the horizon",  # >> Il dizionario dei suggerimenti delle intestazioni: "Securities" spiega che sono i titoli con abbastanza storia per quell'orizzonte, ...
              "Best": "Highest value among the securities", "Worst": "Lowest value"}  # >> ... "Best" il valore più alto tra i titoli, "Worst" il più basso.
    return html.Div([  # >> Il chiamante riceve un Div con ...
        html.H4("Performance over different periods (across the securities)"),  # >> ... il titolo della tabella, ...
        grid_table(["Horizon", "Securities", "Mean", "Median", "Best", "Worst"], rows, titles),  # >> ... e la tabella con le sei intestazioni, le righe e i suggerimenti.
    ])


def markets_table(table, columns, current, names):  # >> FUNZIONE: costruisce la tabella "confronto con gli altri mercati": una riga per mercato della stessa classe, con il numero di titoli e le colonne indicate, evidenziando in grassetto il mercato della pagina; columns è una lista di tuple (intestazione, colonna, formattatore, colorato?); la chiamano price_stats_content di questo file e fixed_income.py; nella dashboard è l'ultima tabella delle statistiche. HOW TO SAY IT: "markets_table compares the current market with the other markets of the same asset class over the same period, one row per market, with the current market in bold."
    """Table "comparison with the other markets": one row per market.

    columns: list of (heading, column of `table`, formatter, signed?) tuples.
    current: code of the market of the page (marked in the table).
    """
    rows = []  # >> Lista vuota delle righe.
    for market, row in table.iterrows():  # >> Ciclo sulle righe della tabella, una per mercato: market è il codice e row i suoi numeri.
        label = f"{names.get(market, market)} ({market})"  # >> L'etichetta: il nome del mercato (o il codice se il nome manca) e il codice tra parentesi.
        if market == current:  # >> Se è il mercato della pagina, ...
            label = html.B(label + " - this market")  # >> ... l'etichetta diventa grassetto con " - this market" in fondo.
        cells = [label, str(int(row["count"]))]  # >> Le prime due celle: l'etichetta e il numero di titoli.
        for _heading, column, formatter, with_tone in columns:  # >> Ciclo sulle colonne richieste, spacchettando ogni tupla; l'intestazione non serve qui, per questo si chiama _heading.
            cells.append(signed(row[column], formatter) if with_tone else formatter(row[column]))  # >> Aggiunge la cella: colorata con signed se la colonna lo richiede, altrimenti solo formattata.
        rows.append(cells)  # >> Aggiunge la riga completa alla lista.
    return html.Div([  # >> Il chiamante riceve un Div con ...
        html.H4("Comparison with the other markets (same period)"),  # >> ... il titolo "Comparison with the other markets (same period)", ...
        grid_table(["Market", "Securities", *[c[0] for c in columns]], rows),  # >> ... e la tabella: le intestazioni sono "Market", "Securities" e, spacchettate con l'asterisco, le intestazioni delle colonne richieste (c[0] è il primo elemento di ogni tupla).
    ])


def other_markets(service, asset_class):  # >> FUNZIONE: restituisce un dizionario codice -> nome di tutti i mercati di una classe, per il confronto; la chiamano price_stats_content di questo file e fixed_income.py; nella dashboard sono i nomi della tabella del confronto. HOW TO SAY IT: "other_markets returns the code and name of every market of an asset class, used by the comparison table."
    """{code: name} of all the markets of an asset class (for the comparison)."""
    return {e["code"]: e["name"] for e in service.repo.get_exchanges(asset_class=asset_class)}  # >> Il chiamante riceve il dizionario costruito con una dict comprehension dai mercati della classe.


def price_stats_content(service, exchange_code, asset_class, start, end, keep=None):  # >> FUNZIONE: calcola le statistiche di mercato sui PREZZI, con rendimenti in %, come la vista "Whole market" di equity, e restituisce i 6 valori del blocco: messaggio, riquadri, istogramma, suo stile, tabella degli orizzonti, tabella dei mercati; keep è una funzione facoltativa che sceglie quali simboli tenere (per esempio solo gli ETF obbligazionari di un mercato fixed income); la chiama update_stats di questo file; nella dashboard è il blocco "Market statistics". HOW TO SAY IT: "price_stats_content computes the statistics of a whole market in the selected period: how many securities, mean and median return, dispersion, best and worst, a histogram, the performance over several horizons and a comparison with the other markets of the same asset class."
    """Market statistics of the PRICES of a market (% returns), as equity's "Whole market":
    (message, kpis, distribution chart, chart style, horizons table, markets table).

    stats.market_stats() gives the numbers across the securities; keep(symbol) chooses
    the columns (e.g. only the bond ETFs of a fixed income market; None = all).
    """
    def chosen(prices):  # >> FUNZIONE: definita dentro price_stats_content, tiene solo le colonne dei simboli scelti da keep, oppure tutte se keep è None o la tabella è vuota; la usano le righe seguenti; nella dashboard decide quali titoli entrano nelle statistiche. HOW TO SAY IT: "chosen keeps only the columns of the securities selected by the keep function, so for example a fixed income page can use only its bond ETFs."
        if keep is None or prices.empty:  # >> Se non c'è un filtro o non ci sono prezzi, ...
            return prices  # >> ... restituisce la tabella così com'è.
        return prices[[c for c in prices.columns if keep(c)]]  # >> Altrimenti restituisce la tabella con le sole colonne per cui keep(c) è vero.

    history = chosen(read_market_prices(service, exchange_code))  # >> Legge la tabella larga dei prezzi di tutto il mercato e tiene solo i titoli scelti.
    if history.empty:  # >> Se non ci sono prezzi, ...
        return no_stats("No prices in the database for this market: no statistics.")  # >> ... update_stats riceve il blocco vuoto con il messaggio "No prices in the database for this market: no statistics."
    table, summary = market_stats(between(history, start, end))  # >> Calcola le statistiche sul periodo scelto con market_stats: restituisce una tabella con i numeri di ogni titolo e un riepilogo (summary) con media, mediana, deviazione standard, migliore e peggiore.
    if summary["count"] == 0:  # >> Se nessun titolo ha prezzi nel periodo, ...
        return no_stats("No prices in the selected period: no statistics.")  # >> ... update_stats riceve il messaggio "No prices in the selected period: no statistics."

    kpis = [  # >> La lista dei riquadri dei numeri chiave del mercato.
        kpi_card("Securities", str(summary["count"])),  # >> Il numero di titoli considerati.
        kpi_card("Mean return", pct(summary["mean_return"]), tone_of(summary["mean_return"])),  # >> Il rendimento medio dei titoli nel periodo, colorato.
        kpi_card("Median return", pct(summary["median_return"]),  # >> Il rendimento mediano, cioè quello del titolo "di mezzo", meno influenzato dai valori estremi della media; ...
                 tone_of(summary["median_return"])),  # >> ... colorato verde o rosso.
        kpi_card("Std of returns", pct(summary["std_return"])),  # >> La deviazione standard dei rendimenti: quanto i titoli sono diversi tra loro nel periodo.
        kpi_card(f"Best: {summary['best']}", pct(summary["best_return"]),  # >> Il migliore titolo, con il suo nome nel titolo del riquadro e il suo rendimento, ...
                 tone_of(summary["best_return"])),  # >> ... colorato.
        kpi_card(f"Worst: {summary['worst']}", pct(summary["worst_return"]),  # >> Il peggiore titolo, con nome e rendimento, ...
                 tone_of(summary["worst_return"])),  # >> ... colorato.
        kpi_card("Mean volatility (ann.)", pct(summary["mean_volatility"])),  # >> La volatilità media annualizzata dei titoli.
    ]
    numbers = overview.market_overview(history, start, end)  # >> Calcola con overview.market_overview i rendimenti di ogni titolo sui vari orizzonti, che servono alla tabella degli orizzonti.
    figure, chart_style = distribution_chart(  # >> Costruisce l'istogramma e il suo stile con distribution_chart, ...
        table["total_return"], summary["median_return"],  # >> ... passando i rendimenti totali di ogni titolo e la mediana, ...
        "Distribution of the returns of the securities in the period", "Return in the period")  # >> ... il titolo del grafico e il titolo dell'asse x.
    horizons = overview.horizon_summary(  # >> Riassume i rendimenti per orizzonte con overview.horizon_summary, ...
        numbers, {h: overview.HORIZON_COLUMNS[h] for h in STATS_HORIZONS})  # >> ... per i quattro orizzonti di STATS_HORIZONS, prendendo per ciascuno la colonna giusta da HORIZON_COLUMNS con una dict comprehension.

    names = other_markets(service, asset_class)  # >> I nomi di tutti i mercati della stessa classe.
    by_market = {code: between(chosen(read_market_prices(service, code)), start, end)  # >> Per ogni mercato della classe legge i prezzi, tiene i titoli scelti e li taglia al periodo, ...
                 for code in names}  # >> ... con una dict comprehension codice -> tabella.
    markets = overview.markets_summary(by_market)  # >> Riassume ogni mercato con overview.markets_summary: numero di titoli, rendimento medio, mediano, migliore, peggiore e volatilità media.
    markets = markets[markets["count"] > 0]          # markets without prices: left out  # >> Come dice il commento degli autori, toglie i mercati senza prezzi, che sarebbero righe vuote.
    columns = [("Mean return", "mean_return", pct, True),  # >> Le colonne della tabella dei mercati, come tuple (intestazione, colonna, formattatore, colorata): il rendimento medio, ...
               ("Median return", "median_return", pct, True),  # >> ... il rendimento mediano, ...
               ("Best", "best_return", pct, True), ("Worst", "worst_return", pct, True),  # >> ... il migliore e il peggiore, ...
               ("Mean volatility (ann.)", "mean_volatility", pct, False)]  # >> ... e la volatilità media, non colorata perché non è né un guadagno né una perdita.
    return ("", kpis, figure, chart_style, horizons_table(horizons),  # >> update_stats riceve i 6 valori: nessun messaggio, i riquadri, l'istogramma, il suo stile, la tabella degli orizzonti ...
            markets_table(markets, columns, exchange_code, names))  # >> ... e la tabella dei mercati, con il mercato della pagina evidenziato.


def register_price_stats_callbacks(app, service, prefix, name, asset_class, keep=None):  # >> FUNZIONE: collega il callback di un blocco di statistiche sui prezzi (id che iniziano con name), che scatta quando cambiano il mercato o il periodo; la chiamano commodities.py e fixed_income.py; nella dashboard aggiorna il blocco "Market statistics". HOW TO SAY IT: "register_price_stats_callbacks connects the callback of a market statistics block: when the market or the period change, it recomputes all the statistics."
    """Callback of a price statistics block (ids `name`-...), on market and period."""
    @app.callback(  # >> Registra il callback con il decoratore.
        *stats_outputs(name),  # >> I 6 Output del blocco, presi da stats_outputs e inseriti uno per uno con l'asterisco.
        Input(f"{prefix}-exchange", "data"),  # >> Input: il codice del mercato nello Store della pagina.
        Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date"),  # >> Input: le due date del periodo.
    )
    def update_stats(exchange_code, start, end):  # >> FUNZIONE: callback del blocco di statistiche: riceve mercato e date e restituisce i 6 valori; la esegue Dash; nella dashboard aggiorna le statistiche di mercato. HOW TO SAY IT: "update_stats recomputes the market statistics whenever the market or the dates change."
        return price_stats_content(service, exchange_code, asset_class, start, end, keep)  # >> Dash riceve i 6 valori calcolati da price_stats_content, con la classe e il filtro keep passati alla registrazione.
