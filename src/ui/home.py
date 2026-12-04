"""Home page (shown after the login) and top navigation menu (Market / Portfolio / News).

Home: one section per asset class, with a tile for each benchmark of config.HOME_BENCHMARKS
(last price + change over the period chosen with the buttons 1D, 1M, 6M, YTD, 1Y).
All the data come from the database through the DataService (the provider is never called);
all the calculations come from src/analytics.
"""
from typing import Optional  # >> Importa Optional, l'etichetta "valore oppure None".

import pandas as pd  # >> Importa pandas con il nome pd, per le serie dei prezzi e le date.
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update  # >> Importa da Dash html e dcc per i componenti, Input, Output e State per i callback, ALL per ascoltare insieme tutti i pulsanti di periodo, ctx per sapere quale pulsante è stato cliccato, e no_update per "non cambiare niente".

from src.analytics import periods, returns  # >> Importa periods (tagliare una serie a un orizzonte come 1M o YTD) e returns (rendimento e variazione) da analytics: come dice la docstring, tutti i calcoli della home vengono da lì.
from src.config import ASSET_CLASSES, AUTO_REFRESH, HOME_BENCHMARKS, HOME_PERIODS  # >> Importa da config.py le impostazioni della home: le etichette delle classi, se l'aggiornamento automatico è attivo, l'elenco delle schede (HOME_BENCHMARKS) e i pulsanti di periodo (HOME_PERIODS).
from src.data import refresh  # >> Importa refresh.py, l'aggiornamento dei dati in background che la home fa partire dopo il login e di cui mostra l'avanzamento.

DEFAULT_PERIOD = "1D"  # >> Crea DEFAULT_PERIOD = "1D": il pulsante di periodo selezionato quando la home si apre, cioè la variazione dell'ultimo giorno.
ICONS = {"equity": "equity", "fixed_income": "fixed_income", "derivatives": "derivatives",  # >> Crea ICONS, il dizionario classe -> nome dell'icona; come dice il commento degli autori sono i file in assets/icons/, per esempio equity.svg, mostrati accanto al titolo di ogni sezione; ...
         "commodities": "commodities", "fx": "fx"}       # files in assets/icons/  # >> ... continua con commodities e fx.


# ------------------------------------------------------------------ navigation menu
def group_by_asset_class(exchanges):  # >> FUNZIONE: raggruppa i mercati per classe, nell'ordine di config.ASSET_CLASSES, e restituisce un dizionario etichetta -> lista dei mercati, per esempio {"Equity": [NYSE, NASDAQ, ...], ...}; la chiama navbar di questo file; nella dashboard sono le 5 colonne del menu Market. HOW TO SAY IT: "group_by_asset_class groups the markets by asset class, in the order of the settings, and skips the classes without markets. The Market menu has one column per group."
    """{asset class label: [exchanges]} in the order of config.ASSET_CLASSES."""
    groups = {}  # >> Dizionario vuoto dei gruppi.
    for code, label in ASSET_CLASSES.items():  # >> Ciclo sulle classi nell'ordine delle impostazioni: code è il codice, label l'etichetta.
        found = [e for e in exchanges if e["asset_class"] == code]  # >> I mercati di questa classe, con una list comprehension.
        if found:  # >> Se ce n'è almeno uno, ...
            groups[label] = found  # >> ... aggiunge il gruppo con l'etichetta come chiave; una classe senza mercati non compare nel menu.
    return groups  # >> navbar riceve il dizionario dei gruppi.


def market_link(exchange, class_name):  # >> FUNZIONE: costruisce il link di un mercato, che porta alla sua pagina /market/<codice>, con la classe CSS indicata; la chiama regional_items; nella dashboard sono le voci cliccabili del menu Market. HOW TO SAY IT: "market_link builds the link of a market to its page."
    return dcc.Link(exchange["name"], href=f"/market/{exchange['code']}", className=class_name)  # >> Il chiamante riceve un dcc.Link con il nome del mercato come testo e l'indirizzo, per esempio "/market/BIT"; cliccandolo cambia l'indirizzo e il callback show_page di app.py mostra la pagina.


def regional_items(group, class_name):  # >> FUNZIONE: restituisce i link di un gruppo di mercati, inserendo il nome della regione (USA, Europe, Asia...) come piccolo titolo ogni volta che cambia, come dice la docstring; la chiama navbar; nella dashboard sono i sottotitoli delle colonne del menu. HOW TO SAY IT: "regional_items lists the links of a group, adding the region as a small heading every time it changes; the markets are already sorted by region."
    """Links of a group, with the region (USA, Europe, Asia...) as small headings."""
    items, region = [], None  # >> Una lista vuota di elementi e la regione corrente, ancora nessuna.
    for exchange in group:  # >> Ciclo sui mercati del gruppo, già ordinati per regione da get_exchanges.
        if exchange["region"] != region:  # >> Se la regione di questo mercato è diversa dalla precedente, ...
            region = exchange["region"]  # >> ... la ricorda, ...
            items.append(html.Div(region, className="nav-region"))  # >> ... e aggiunge un Div con il nome della regione e la classe "nav-region", il piccolo titolo.
        items.append(market_link(exchange, class_name))  # >> Aggiunge il link del mercato.
    return items  # >> navbar riceve la lista di titoli e link.


def navbar(exchanges):  # >> FUNZIONE: costruisce il menu in alto: Market, un unico grande menu a tendina con tutti i mercati divisi per classe e regione che si apre solo con il CSS, senza callback, e i link Portfolio e News; la chiama create_app in ui/app.py; nella dashboard è la barra del menu al centro in alto. HOW TO SAY IT: "navbar builds the top menu: a large Market drop-down with every market grouped by asset class and region, opened with pure CSS, plus the Portfolio and News links."
    """Top menu: Market (one big drop-down with every market, pure CSS), Portfolio, News."""
    columns = [html.Div([html.Div(label, className="mega-title"),  # >> Costruisce le colonne del menu con una list comprehension: per ogni gruppo un Div con il titolo della classe (classe "mega-title") ...
                         *regional_items(group, "nav-item")], className="mega-col")  # >> ... seguito dai link del gruppo, spacchettati con l'asterisco, il tutto con la classe "mega-col" che lo dispone in colonna; ...
               for label, group in group_by_asset_class(exchanges).items()]  # >> ... una colonna per ogni coppia etichetta -> gruppo.
    return html.Nav([  # >> Il chiamante riceve un html.Nav, il tag <nav> della navigazione, con i figli seguenti.
        html.Div([  # >> Il gruppo del menu Market.
            html.Button(["Market", html.Span(" ▾", className="nav-caret")],  # >> Il pulsante "Market" con una piccola freccia ▾; ...
                        className="nav-title", type="button"),  # >> ... type="button" evita che il browser lo tratti come pulsante di invio di un modulo.
            html.Div(html.Div(columns, className="nav-mega-inner"), className="nav-mega"),  # >> Il pannello a tendina, "nav-mega", con dentro le colonne; il CSS lo mostra quando il mouse passa sul gruppo.
        ], className="nav-group"),  # >> Chiude il gruppo con la classe "nav-group".
        dcc.Link("Portfolio", href="/portfolio", className="nav-link"),  # >> Il link "Portfolio", che porta alla pagina in arrivo /portfolio.
        dcc.Link("News", href="/news", className="nav-link"),  # >> Il link "News", che porta a /news.
    ], className="navbar")  # >> Chiude il menu con la classe "navbar".


# ------------------------------------------------------------------------- tiles
def _format_value(value: float, kind: str, symbol: str) -> str:  # >> FUNZIONE: scrive il valore di una scheda nel formato giusto: i rendimenti con il simbolo %, le coppie di valute con 4 decimali, tutto il resto con 2 decimali e il separatore delle migliaia; la chiama tile; nella dashboard è il numero grande di ogni scheda della home. HOW TO SAY IT: "_format_value writes the value of a tile: yields with a percent sign, currency pairs with four decimals, everything else with two."
    if kind == "yield":  # >> Se la scheda è un rendimento, ...
        return f"{value:.2f}%"                  # rates are stored in percent (4.21 = 4.21%)  # >> ... il chiamante riceve il valore con due decimali e %: come dice il commento degli autori i tassi sono salvati già in percentuale, 4.21 vuol dire 4,21%.
    if symbol.endswith("=X"):  # >> Se il simbolo finisce con "=X", è una coppia di valute, ...
        return f"{value:,.4f}"                  # currency pairs: 4 decimals  # >> ... e il chiamante riceve 4 decimali, come dice il commento degli autori, per esempio 1.0832.
    return f"{value:,.2f}"  # >> Per tutti gli altri prezzi due decimali e il separatore delle migliaia, per esempio "6,032.38".


def tile_data(prices: pd.Series, kind: str, horizon: str) -> Optional[dict]:  # >> FUNZIONE: calcola i numeri di una scheda per l'orizzonte scelto: ultimo valore, variazione (in % per i prezzi, in punti base per i rendimenti), se è salita, se è "buona" e se lo storico copre tutto l'orizzonte; restituisce None senza dati; la chiama tile; nella dashboard sono la variazione e il colore di ogni scheda. HOW TO SAY IT: "tile_data computes the numbers of one tile: the last value and the change over the chosen horizon, in percent for prices and in basis points for yields. For yields, a rise is bad news for bond holders, so it is shown in red."
    """Numbers of one tile, or None without data. The calculations come from analytics."""
    if len(prices) < 2:  # >> Se ci sono meno di 2 prezzi, ...
        return None  # >> ... tile riceve None e mostrerà "n/a".
    window = periods.slice_period(prices, horizon)  # >> Taglia la serie all'orizzonte, per esempio l'ultimo mese, con periods.slice_period.
    if kind == "yield":  # >> Se la scheda è un rendimento, ...
        change = returns.absolute_change(window) * 100           # points -> basis points  # >> ... la variazione è la differenza di livello moltiplicata per 100: come dice il commento degli autori, i punti diventano punti base (da 4.10 a 4.25 sono 0.15 punti, cioè 15 punti base).
        text = f"{change:+.0f} bp"  # >> Il testo con il segno e senza decimali, per esempio "+15 bp".
        good = change <= 0                                       # rates up = bond prices down  # >> È "buona" se il rendimento è sceso o fermo: come dice il commento degli autori, quando i tassi salgono i prezzi delle obbligazioni scendono.
    else:  # >> Altrimenti, per un prezzo normale, ...
        change = returns.total_return(window)  # >> ... la variazione è il rendimento totale nell'orizzonte, in decimale.
        text = f"{change:+.2%}"  # >> Il testo come percentuale con segno e due decimali: il formato "+.2%" della f-string moltiplica da solo per 100, quindi 0.0123 diventa "+1.23%".
        good = change >= 0  # >> È "buona" se il prezzo è salito o fermo.
    return {"value": prices.iloc[-1], "change": change, "text": text,  # >> tile riceve un dizionario con l'ultimo valore, la variazione, il testo, ...
            "up": change >= 0, "good": good, "complete": periods.has_full_history(prices, horizon)}  # >> ... se è salita (per la freccia), se è buona (per il colore) e se lo storico copre tutto l'orizzonte, controllato con has_full_history.


def tile(label: str, symbol: str, kind: str, instrument: Optional[dict],  # >> FUNZIONE: costruisce una scheda della home: un link alla pagina del mercato dell'indice, con mercato, nome, valore, variazione, periodo e una freccia, colorata di verde o rosso; se il titolo non è nel database o non ha prezzi mostra "n/a"; la chiama sections; nella dashboard è ogni riquadro cliccabile della home. HOW TO SAY IT: "tile builds one clickable tile of the home page with the market, the name, the last value and the change over the chosen period, coloured green or red. A benchmark without data shows n/a instead of breaking the page."
         prices: pd.Series, period: str) -> dcc.Link:  # >> Gli ultimi parametri: i prezzi e il pulsante di periodo, per esempio "1M"; restituisce un dcc.Link.
    market = instrument["exchange_name"] if instrument else "Not in the database"  # >> Il nome del mercato dell'indice, oppure "Not in the database" se il titolo non è stato trovato.
    href = f"/market/{instrument['exchange_code']}" if instrument else "/"  # >> L'indirizzo della pagina del mercato, oppure la home se il titolo non c'è.
    data = tile_data(prices, kind, HOME_PERIODS[period]) if instrument else None  # >> I numeri della scheda, calcolati per l'orizzonte del pulsante (HOME_PERIODS["1M"] dà "1 month"), oppure None.
    if data is None:  # >> Se non ci sono numeri, ...
        return dcc.Link([  # >> ... sections riceve una scheda "vuota", un link con i componenti seguenti: ...
            html.Div([html.Div(market, className="tile-market"),  # >> ... il blocco del testo con il nome del mercato, ...
                      html.Div(label, className="tile-name"),  # >> ... il nome dell'indice, ...
                      html.Div("n/a", className="tile-value"),  # >> ... "n/a" al posto del valore, ...
                      html.Div("No prices in the database", className="tile-change")],  # >> ... e il messaggio "No prices in the database", ...
                     className="tile-text"),  # >> ... nel contenitore con la classe "tile-text".
            html.Div("–", className="tile-arrow", **{"aria-hidden": "true"}),  # >> Un trattino al posto della freccia; **{"aria-hidden": "true"} passa un attributo con il trattino nel nome, che Python non accetterebbe come argomento normale, e dice agli screen reader di ignorare il simbolo.
        ], href=href, className="tile tile-na", title=f"{label} ({symbol}): no data")  # >> Chiude la scheda vuota con il link, le classi "tile tile-na" (grigia) e un suggerimento con nome e simbolo.
    note = "" if data["complete"] else " (shorter history)"  # >> Una nota da aggiungere al periodo se lo storico è più corto dell'orizzonte: " (shorter history)", così l'utente sa che la variazione copre meno tempo.
    return dcc.Link([  # >> sections riceve la scheda completa, un link con i componenti seguenti.
        html.Div([  # >> Il blocco del testo, con: ...
            html.Div(market, className="tile-market"),  # >> ... il nome del mercato, in piccolo, ...
            html.Div(label, className="tile-name"),  # >> ... il nome dell'indice, ...
            html.Div(_format_value(data["value"], kind, symbol), className="tile-value"),  # >> ... il valore formattato da _format_value, ...
            html.Div([data["text"], html.Span(f" {period}{note}", className="tile-period")],  # >> ... e la variazione, con il periodo e la eventuale nota in un html.Span più piccolo, ...
                     className="tile-change"),  # >> ... con la classe "tile-change".
        ], className="tile-text"),  # >> Chiude il blocco del testo.
        html.Div("↑" if data["up"] else "↓", className="tile-arrow",  # >> La freccia: "↑" se è salita, "↓" se è scesa, ...
                 **{"aria-hidden": "true"}),  # >> ... nascosta agli screen reader.
    ], href=href, className="tile " + ("tile-good" if data["good"] else "tile-bad"),  # >> Chiude la scheda con il link alla pagina del mercato e le classi: "tile-good" (verde) se la variazione è buona, "tile-bad" (rosso) altrimenti; ...
       title=f"{label} ({symbol}): {data['text']} over {period}")  # >> ... e il suggerimento con nome, simbolo, variazione e periodo.


def _load(service, symbol: str) -> tuple[Optional[dict], pd.Series]:  # >> FUNZIONE: legge dal database un titolo dal suo simbolo e i suoi prezzi, restituendo la coppia (titolo, prezzi); come dice la docstring la fonte non viene mai chiamata; la chiama sections; nella dashboard sono i dati di ogni scheda. HOW TO SAY IT: "_load reads a benchmark and its prices from the database only, so the home page opens immediately even without internet."
    """(instrument, its prices) from the database; the provider is never called."""
    instrument = service.repo.get_instrument(symbol)  # >> Cerca il titolo per simbolo, per esempio "^GSPC".
    if instrument is None:  # >> Se non esiste, ...
        return None, pd.Series(dtype=float)  # >> ... sections riceve None e una serie vuota.
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],  # >> Legge i prezzi del titolo con il servizio dati, ...
                              auto_update=False)  # >> ... con auto_update=False, cioè solo dal database.
    return instrument, returns.pick_price(data)  # >> sections riceve il titolo e la serie di prezzi scelta da pick_price.


def sections(service, period: str) -> tuple[list, Optional[pd.Timestamp]]:  # >> FUNZIONE: costruisce le sezioni della home, una per classe di HOME_BENCHMARKS, ognuna con l'icona, il titolo e le schede, e restituisce anche l'ultima data con prezzi tra tutti gli indici; la chiama il callback update_home di questo file; nella dashboard sono tutte le sezioni della home. HOW TO SAY IT: "sections builds one section per asset class, with a tile for each benchmark of the settings, and returns the most recent date with prices, shown as Last close."
    """(one section per asset class, last date with prices among all the benchmarks)."""
    blocks, last_dates = [], []  # >> Due liste vuote: le sezioni e le ultime date di ogni indice.
    for code, items in HOME_BENCHMARKS.items():  # >> Ciclo sulle classi di HOME_BENCHMARKS e le loro liste di schede.
        tiles = []  # >> Lista vuota delle schede della classe.
        for label, symbol, kind in items:  # >> Ciclo sulle schede, spacchettando etichetta, simbolo e tipo.
            instrument, prices = _load(service, symbol)  # >> Legge titolo e prezzi.
            if len(prices):  # >> Se ci sono prezzi, ...
                last_dates.append(prices.index[-1])  # >> ... ricorda l'ultima data.
            tiles.append(tile(label, symbol, kind, instrument, prices, period))  # >> Aggiunge la scheda.
        blocks.append(html.Section([  # >> Aggiunge una html.Section, il tag <section>, con: ...
            html.Div([html.Img(src=f"/assets/icons/{ICONS.get(code, 'equity')}.svg", alt=""),  # >> ... un'intestazione con l'icona della classe (ICONS.get con "equity" come riserva; alt="" perché l'icona è decorativa) ...
                      html.H2(ASSET_CLASSES.get(code, code))], className="home-section-head"),  # >> ... e il titolo della classe, per esempio "Fixed Income", con la classe "home-section-head"; ...
            html.Div(tiles, className="tile-grid"),  # >> ... e la griglia delle schede, "tile-grid".
        ], className="home-section"))  # >> Chiude la sezione con la classe "home-section".
    return blocks, (max(last_dates) if last_dates else None)  # >> update_home riceve le sezioni e la data più recente tra tutti gli indici, oppure None se non ci sono prezzi.


# -------------------------------------------------------------------------- pages
def home_page():  # >> FUNZIONE: costruisce la parte fissa della home: titolo, spiegazione, riga "Last close", riga dell'aggiornamento, pulsanti di periodo, il contenitore delle sezioni (riempito dal callback update_home) e un timer invisibile; la chiama show_page in ui/app.py per l'indirizzo "/"; nella dashboard è la pagina iniziale dopo il login. HOW TO SAY IT: "home_page builds the fixed part of the home page: the title, the period buttons and empty containers. The tiles are filled by a callback, and a timer checks every three seconds the progress of the data refresh."
    """Fixed part of the home; the tiles are filled by the callback (register_home_callbacks)."""
    buttons = [html.Button(label, id={"type": "home-period", "index": label}, n_clicks=0,  # >> Crea i pulsanti di periodo con una list comprehension, uno per ogni etichetta di HOME_PERIODS (1D, 1M, 6M, YTD, 1Y); l'id è un dizionario {"type": "home-period", "index": etichetta}, così un solo callback con ALL li ascolta tutti; ...
                           className="period-btn") for label in HOME_PERIODS]  # >> ... con la classe CSS "period-btn".
    return html.Div([  # >> show_page riceve un Div con tutta la home.
        html.Div([  # >> L'intestazione della home.
            html.Div([  # >> Il blocco dei testi a sinistra.
                html.H2("Markets", className="home-title"),  # >> Il titolo "Markets".
                html.P("How the main markets have moved. Open a tile to explore prices, "  # >> La spiegazione: come si sono mossi i principali mercati, e l'invito ad aprire una scheda per esplorare prezzi, ...
                       "returns, risk and market statistics.", className="hint"),  # >> ... rendimenti, rischio e statistiche; Python unisce le due stringhe; stile dei suggerimenti.
                html.P(id="home-last-close", className="home-last-close"),  # >> Il paragrafo "home-last-close", vuoto: update_home ci scrive "Last close: <data>", la data dei dati mostrati.
                html.P(id="home-refresh", className="home-refresh"),  # >> Il paragrafo "home-refresh", vuoto: show_refresh ci scrive l'avanzamento dell'aggiornamento, per esempio "Updating prices... 37 / 230".
            ]),
            html.Div(buttons, className="period-buttons home-periods",  # >> Il gruppo dei pulsanti di periodo, a destra, con le classi "period-buttons home-periods"; ...
                     role="group", **{"aria-label": "Period of the change"}),  # >> ... role="group" e aria-label dicono agli screen reader che i pulsanti formano il gruppo "Period of the change"; l'aria-label è passato con ** perché contiene un trattino.
        ], className="home-head"),  # >> Chiude l'intestazione con la classe "home-head".
        dcc.Loading(html.Div(id="home-sections"), type="dot", color="#5EEAD4"),  # >> Il contenitore "home-sections", dove update_home mette le sezioni con le schede; dcc.Loading mostra un'animazione a puntini (type="dot") di colore verde acqua mentre il callback sta lavorando.
        # progress of the data refresh after the login (src/data/refresh.py), every 3 seconds
        dcc.Interval(id="home-refresh-timer", interval=3000),  # >> dcc.Interval è un timer invisibile: ogni 3000 millisecondi (3 secondi) aumenta il suo n_intervals e fa scattare show_refresh; come dice il commento degli autori, serve a seguire l'avanzamento dell'aggiornamento dopo il login.
        dcc.Store(id="home-refresh-done"),  # >> dcc.Store "home-refresh-done", una memoria invisibile con la fase dell'aggiornamento già mostrata: quando cambia, fa ridisegnare le schede con i dati nuovi.
    ], className="home")  # >> Chiude la home con la classe CSS "home".


def placeholder_page(title: str, text: str):  # >> FUNZIONE: costruisce la pagina di una sezione non ancora pronta, come Portfolio e News, con titolo, testo e link per tornare ai mercati; la chiama show_page in ui/app.py; nella dashboard sono le pagine "Coming soon". HOW TO SAY IT: "placeholder_page builds the page of a section that is not ready yet, with a short text and a link back to the markets."
    """Page of a section that is not ready yet."""
    return html.Div([html.H2(title, className="home-title"), html.P(text, className="hint"),  # >> show_page riceve un Div con il titolo e il testo, ...
                     dcc.Link("Back to the markets", href="/")], className="home placeholder")  # >> ... e il link "Back to the markets" verso la home, con le classi "home placeholder".


def refresh_text(state: dict):  # >> FUNZIONE: costruisce il testo della riga sotto "Last close" che mostra l'avanzamento dell'aggiornamento dei dati, partendo dallo stato di refresh.py; la chiama show_refresh; nella dashboard è la riga piccola sotto la data, per esempio "Updating prices... 37 / 230" o "Data updated at 18:42.". HOW TO SAY IT: "refresh_text turns the state of the background refresh into the short line under Last close: the progress while it runs, the time when it is done, or the offline message."
    """Line under "Last close" that shows the progress of the data refresh."""
    if state["state"] == "running":  # >> Se l'aggiornamento è in corso, ...
        what = "prices" if state["phase"] == "prices" else "dividends and fundamentals"  # >> ... cosa sta aggiornando: "prices" nella fase dei prezzi, altrimenti "dividends and fundamentals".
        done, total = state["done"], state["total"]  # >> Quanti titoli fatti e quanti in totale.
        return f"Updating {what}... {done} / {total}" if total else f"Updating {what}..."  # >> show_refresh riceve per esempio "Updating prices... 37 / 230", oppure solo "Updating prices..." se il totale non è ancora noto.
    if state["state"] == "done":  # >> Se l'aggiornamento è finito, ...
        rebuilt = state["rebuilt"]   # series downloaded again after a dividend or a split  # >> ... il numero di serie ricostruite, cioè, come dice il commento degli autori, riscaricate dopo un dividendo o un frazionamento.
        extra = f" ({rebuilt} series re-adjusted by the source)" if rebuilt else ""  # >> Un testo in più solo se ce ne sono state, per esempio " (3 series re-adjusted by the source)".
        return f"Data updated at {state['finished_at']}.{extra}"  # >> show_refresh riceve "Data updated at 18:42." più l'eventuale testo in più.
    return state.get("message", "")              # offline, or nothing when it is off  # >> Negli altri casi show_refresh riceve il messaggio dello stato, che come dice il commento degli autori è quello offline, oppure niente se l'aggiornamento è spento.


def register_home_callbacks(app, service):  # >> FUNZIONE: registra i due callback della home: show_refresh, che segue l'aggiornamento dei dati, e update_home, che disegna le schede; la chiama create_app in ui/app.py; nella dashboard rende viva la home. HOW TO SAY IT: "register_home_callbacks registers the two callbacks of the home: one follows the background refresh every three seconds, the other draws the tiles for the selected period and redraws them when new data arrive."
    @app.callback(  # >> Registra il callback show_refresh.
        Output("home-refresh", "children"),  # >> Output: il testo della riga dell'aggiornamento.
        Output("home-refresh-timer", "disabled"),  # >> Output: "disabled" del timer: quando è True il timer si ferma, così non si fanno richieste inutili ogni 3 secondi.
        Output("home-refresh-done", "data"),  # >> Output: la memoria della fase mostrata.
        Input("home-refresh-timer", "n_intervals"),  # >> Input: n_intervals del timer, che aumenta ogni 3 secondi.
        State("home-refresh-done", "data"),  # >> State: la fase già mostrata, letta ma che non fa scattare il callback.
    )
    def show_refresh(ticks, shown):  # >> FUNZIONE: callback eseguito ogni 3 secondi dal timer: la prima volta fa partire l'aggiornamento dei dati, poi legge lo stato, aggiorna la riga di avanzamento, ferma il timer quando l'aggiornamento non è più in corso e cambia la memoria quando i dati nuovi sono pronti, così le schede vengono ridisegnate; la esegue Dash; nella dashboard è la riga di avanzamento della home. HOW TO SAY IT: "show_refresh runs every three seconds: the first time it starts the background refresh, then it shows the progress and, when new prices are ready, changes a store that makes the tiles redraw once."
        if ticks is None:                        # the home has just been opened (after the login)  # >> Se ticks è None, come dice il commento degli autori la home è appena stata aperta dopo il login, ...
            refresh.maybe_start(service, AUTO_REFRESH)  # >> ... e fa partire l'aggiornamento in background con refresh.maybe_start, se non è spento, non usa la fonte mock e non ne è partito uno negli ultimi 30 minuti.
        state = refresh.status()  # >> Legge una copia dello stato dell'aggiornamento.
        running = state["state"] == "running"  # >> È vero se l'aggiornamento è in corso.
        # the store changes when the prices are ready and when the refresh ends, while the
        # page is open: each change redraws the tiles ONCE with the new data
        if state["state"] == "done":  # >> Se l'aggiornamento è finito, ...
            stage = f"done {state['finished_at']}"  # >> ... la fase da segnare è "done" con l'ora di fine, così ogni nuovo aggiornamento finito è diverso dal precedente.
        elif running and state["phase"] == "income":  # >> Se invece è in corso nella fase dei dividendi, vuol dire che i prezzi sono già pronti, ...
            stage = "prices"  # >> ... e la fase da segnare è "prices".
        else:  # >> Altrimenti, ...
            stage = None  # >> ... nessuna fase da segnare.
        changed = ticks is not None and stage is not None and stage != shown  # >> È cambiato qualcosa se non è la prima chiamata, c'è una fase e questa è diversa da quella già mostrata; come spiega il commento degli autori sopra, così le schede vengono ridisegnate UNA volta per ogni novità.
        return refresh_text(state), not running, stage if changed else no_update  # >> Dash riceve il testo dell'avanzamento, "not running" per fermare il timer quando non serve più, e la nuova fase solo se è cambiata, altrimenti no_update, che non tocca la memoria e quindi non fa ridisegnare le schede.

    @app.callback(  # >> Registra il callback update_home.
        Output("home-sections", "children"),  # >> Output: il contenuto delle sezioni delle schede.
        Output("home-last-close", "children"),  # >> Output: il testo "Last close".
        Output({"type": "home-period", "index": ALL}, "className"),  # >> Output: le classi di tutti i pulsanti di periodo, per evidenziare quello attivo.
        Input({"type": "home-period", "index": ALL}, "n_clicks"),  # >> Input: i clic di tutti i pulsanti di periodo.
        Input("home-refresh-done", "data"),  # >> Input: la memoria della fase, che cambia quando arrivano dati nuovi.
        State({"type": "home-period", "index": ALL}, "className"),  # >> State: le classi attuali dei pulsanti, per sapere quale periodo è attivo.
    )
    def update_home(_clicks, _refreshed, classes):  # >> FUNZIONE: callback che disegna le sezioni della home per il periodo scelto; scatta all'apertura della home, quando si clicca un pulsante di periodo e quando arrivano dati nuovi; la esegue Dash; nella dashboard sono le schede e la data "Last close". HOW TO SAY IT: "update_home draws the tiles for the selected period. It runs when the home opens, when a period button is clicked and when new data arrive, keeping the period that was already selected."
        trigger = ctx.triggered_id  # >> L'id del componente che ha fatto scattare il callback.
        if isinstance(trigger, dict):            # a period button  # >> Se è un dizionario, come dice il commento degli autori è stato cliccato un pulsante di periodo, ...
            period = trigger["index"]  # >> ... e il periodo è il suo "index", per esempio "YTD".
        else:                                    # first drawing, or new data: keep the period  # >> Altrimenti, come dice il commento degli autori, è il primo disegno oppure sono arrivati dati nuovi: si mantiene il periodo già scelto.
            active = [p for p, c in zip(HOME_PERIODS, classes or []) if c and "active" in c]  # >> Cerca il pulsante attivo: zip accoppia ogni periodo con la sua classe, e si tengono quelli la cui classe contiene "active"; classes or [] evita l'errore quando le classi non ci sono ancora.
            period = active[0] if active else DEFAULT_PERIOD  # >> Il periodo attivo, oppure "1D" se nessuno è attivo, come all'apertura.
        blocks, last = sections(service, period)  # >> Costruisce le sezioni e trova l'ultima data con prezzi.
        last_text = (["Last close: ", html.B(pd.Timestamp(last).strftime("%d %b %Y"))]  # >> Il testo "Last close: " seguito dalla data in grassetto nel formato "27 Nov 2026", ...
                     if last is not None else "No prices in the database yet: run manage.py update.")  # >> ... oppure, se non ci sono prezzi, l'invito a eseguire manage.py update.
        classes = ["period-btn active" if p == period else "period-btn" for p in HOME_PERIODS]  # >> Le classi dei pulsanti: "period-btn active" per quello scelto, che il CSS evidenzia.
        return blocks, last_text, classes  # >> Dash riceve le sezioni, il testo della data e le classi dei pulsanti.


#s rc/ui/home.py costruisce due cose: il menu in alto (Market, Portfolio, News) e la pagina home, con le schede degli indici divise per classe di attività. Come dice la docstring, prende i dati solo dal database e i calcoli solo da analytics. 
# 
# Il menu in alto (righe 23-61)
#group_by_asset_class raggruppa i mercati per classe, nell'ordine di config.py: Equity, Fixed Income, ...
#market_link crea il link di un mercato, che porta a /market/<codice>.
#regional_items mette in fila i link di un gruppo e aggiunge un piccolo titolo ogni volta che cambia la regione (USA, Europe, Asia).
#navbar costruisce il menu: il pulsante "Market" con il grande pannello a tendina (una colonna per classe), più i link Portfolio e News. La tendina si apre solo con il CSS (:hover in style.css), senza callback. La chiama create_app in app.py.

# 2. Le schede della home (righe 65-144)

#_format_value scrive il valore di una scheda: i rendimenti con %, i cambi con 4 decimali, il resto con 2.
#tile_data calcola i numeri di una scheda per il periodo scelto:
    #per un prezzo, la variazione in % (verde se sale);
    #per un rendimento dei titoli di Stato, la variazione in punti base. È verde se scende, perché quando i tassi salgono i prezzi delle obbligazioni scendono.
#tile costruisce la scheda vera e propria: un link alla pagina del mercato, con mercato, nome, valore, variazione e freccia ↑/↓, colorata in verde o rosso. Se non ci sono dati mostra "n/a".
#_load legge dal database un indice e i suoi prezzi, senza mai scaricare.
#sections costruisce una sezione per ogni classe di HOME_BENCHMARKS (in config.py), con icona, titolo e schede. Restituisce anche l'ultima data con prezzi, mostrata come "Last close".

#3. Le pagine (righe 148-187)

#home_page è la parte fissa della home: titolo "Markets", la riga "Last close", la riga dell'aggiornamento, i pulsanti di periodo (1D, 1M, 6M, YTD, 1Y) e il contenitore vuoto delle sezioni. Contiene anche due componenti invisibili: un timer ogni 3 secondi (dcc.Interval) e una memoria (dcc.Store).
#placeholder_page è la pagina "Coming soon" di Portfolio e News.
#refresh_text trasforma lo stato dell'aggiornamento dei dati in una frase, per esempio "Updating prices... 37 / 230" oppure "Data updated at 18:42.".

#4. I callback (righe 190-233)

#show_refresh, eseguito dal timer ogni 3 secondi:
    #la prima volta, appena dopo il login, fa partire l'aggiornamento dei dati in background (refresh.maybe_start);
    #poi mostra l'avanzamento;
    #ferma il timer quando l'aggiornamento è finito;
    #quando arrivano dati nuovi cambia la memoria, così le schede si ridisegnano una volta.
#update_home, eseguito all'apertura della home, a ogni clic su un pulsante di periodo e quando arrivano dati nuovi: ridisegna le sezioni per il periodo scelto, aggiorna "Last close" ed evidenzia il pulsante attivo.
#

