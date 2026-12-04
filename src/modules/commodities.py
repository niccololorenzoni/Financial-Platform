"""Module Commodities: ONE page for all the commodity markets (NYMEX, COMEX, LME, ...).

Sections, top to bottom:
    - period row (as equity: preset buttons + custom dates): it drives everything below;
    - OVERVIEW of the whole market: table of all the commodities, base-100 chart,
      correlation heatmap, market statistics (section 2.4); its CSV button is next
      to the dates;
    - single commodity: selectors (security / frequency, CSV download), key numbers,
      price chart with moving averages, risk (drawdown + rolling volatility);
    - seasonality (average return of each calendar month);
    - comparison with a benchmark (the comparison of several commodities is not
      repeated: the overview already has the base-100 chart and the heatmap).
No dividends and no fundamentals: commodities do not have them.

The page reads ONLY from the database (auto_update=False), like equity.py.
All the calculations are in src/analytics. Component ids start with "cm-".
"""
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome breve go, la parte di Plotly che costruisce i grafici "a mano": go.Figure() è un grafico vuoto, go.Bar un grafico a barre; Dash mostra queste figure nei componenti dcc.Graph; qui serve per il grafico della stagionalità e per i grafici vuoti di riserva.
from dash import html, dcc, Input, Output, State, no_update  # >> Importa da Dash i pezzi per costruire la pagina: html (componenti che diventano tag HTML, per esempio html.H2 un titolo), dcc (componenti interattivi come grafici e memorie invisibili), Input, Output e State per dichiarare i callback (State è un valore letto quando il callback scatta ma che da solo non lo fa scattare), e no_update, il valore speciale che dice a Dash "non cambiare niente".

from src.analytics import compare, overview, returns, seasonality  # >> Importa quattro moduli di calcolo da src/analytics: compare (allineare e correlare più serie), overview (i numeri della tabella del mercato), returns (scegliere il prezzo e calcolare i rendimenti) e seasonality (rendimento medio per mese); come dice la docstring, tutti i calcoli stanno lì e questa pagina si limita a mostrarli.
from src.export import export_filename, overview_frame, to_csv_bytes  # >> Importa da src/export.py le funzioni per il CSV: export_filename costruisce il nome del file, overview_frame prepara la tabella del mercato da esportare, to_csv_bytes la trasforma nei byte del file da scaricare.
from src.modules import Module  # >> Importa la classe Module, il "contratto" di ogni pagina (id, titolo, layout, callback), usata in fondo al file per creare MODULE.
from src.modules._common import instrument_options, no_instruments  # >> Importa da _common.py instrument_options, che costruisce le voci del menu dei titoli del mercato, e no_instruments, il messaggio mostrato quando un mercato non ha titoli.
from src.modules._compare import (MIN_COMMON_DAYS, _heatmap, _rebased_figure,  # >> Importa da _compare.py: MIN_COMMON_DAYS (20, il minimo di giorni in comune per confrontare due serie), _heatmap (la mappa a colori delle correlazioni), _rebased_figure (il grafico con tutte le serie che partono da 100); continua sulla riga seguente.
                                  compare_layout, register_compare_callbacks)  # >> ... compare_layout, i componenti della sezione di confronto con un indice, e register_compare_callbacks, che collega i suoi callback.
from src.modules._price_view import (NEGATIVE, POSITIVE, best_first, between,  # >> Importa da _price_view.py, la vista dei prezzi condivisa con equity.py: i colori verde (POSITIVE) e rosso (NEGATIVE), best_first per ordinare dal migliore rendimento, between per tagliare una serie tra due date, ...
                                     download_button, market_instruments, money,  # >> ... download_button, il pulsante "Download CSV", market_instruments, i titoli del mercato per simbolo, money, che scrive un prezzo con la valuta, ...
                                     price_view_blocks,  # >> ... price_view_blocks, i componenti della vista del singolo titolo (numeri chiave, grafico dei prezzi, rischio), ...
                                     read_market_prices, register_detail_download,  # >> ... read_market_prices, che legge dal database la tabella larga dei prezzi di tutto il mercato, e register_detail_download, il callback del CSV del singolo titolo, ...
                                     register_period_callbacks,  # >> ... register_period_callbacks, i callback della riga del periodo (pulsanti e date), ...
                                     register_price_stats_callbacks, stats_blocks,  # >> ... register_price_stats_callbacks e stats_blocks, i callback e i componenti delle statistiche di mercato, ...
                                     register_price_view_callbacks, security_label,  # >> ... register_price_view_callbacks, i callback della vista del singolo titolo, security_label, il nome da mostrare per un titolo, ...
                                     signed_pct, split_controls)  # >> ... signed_pct, che scrive una percentuale con il segno (+3.2%), e split_controls, che costruisce le due barre di controllo (periodo e titolo).
from src.ui.components import grid_table, pct  # >> Importa da components.py grid_table, la funzione che costruisce una tabella HTML con suggerimenti sulle intestazioni, e pct, che scrive un numero come percentuale.

PREFIX = "cm"  # >> Crea PREFIX = "cm", il prefisso di tutti gli id dei componenti di questa pagina, per esempio "cm-dates" o "cm-ov-table"; come dice la docstring serve perché le funzioni condivise con equity.py costruiscono gli id partendo dal prefisso, e due pagine non devono avere id uguali.
MIN_MONTHS = 12   # fewer monthly returns than this: seasonality is not shown  # >> Crea MIN_MONTHS = 12: come dice il commento degli autori, se un titolo ha meno di 12 rendimenti mensili la stagionalità non viene mostrata, perché con meno di un anno non si può dire niente di affidabile sui mesi.
HIDDEN = {"display": "none"}  # >> Crea HIDDEN, uno stile CSS che nasconde un elemento (display: none), usato per nascondere i grafici del mercato quando non ci sono abbastanza dati.
SHOWN = {}  # >> Crea SHOWN, uno stile vuoto che quindi non nasconde niente: rimettendolo, i grafici tornano visibili.
# tooltips of the columns of the overview table
OVERVIEW_TITLES = {  # >> Crea OVERVIEW_TITLES, il dizionario dei suggerimenti delle colonne della tabella del mercato: passando il mouse sull'intestazione compare la spiegazione, come dice il commento degli autori.
    "1M": "Return over the last month (up to the end of the selected period)",  # >> La colonna "1M": rendimento dell'ultimo mese, fino alla fine del periodo scelto.
    "YTD": "Return since 1 January (year to date)",  # >> La colonna "YTD": rendimento dal primo gennaio (year to date).
    "Return (period)": "Return over the selected period",  # >> La colonna "Return (period)": rendimento nel periodo scelto con le date.
    "Volatility (ann.)": "Annualised standard deviation of daily returns in the period",  # >> La colonna "Volatility (ann.)": deviazione standard dei rendimenti giornalieri nel periodo, annualizzata, cioè quanto oscilla il prezzo in un anno tipico.
}


def layout(exchange, service):  # >> FUNZIONE: costruisce la pagina di un mercato di materie prime (per esempio NYMEX o COMEX): titolo, riga del periodo, panoramica del mercato, singola materia prima, stagionalità e confronto con un indice; riceve il mercato e il servizio dati e restituisce i componenti Dash; la chiama show_page in ui/app.py, attraverso MODULE, quando l'utente apre un mercato della classe commodities; nella dashboard è l'intera pagina Commodities. HOW TO SAY IT: "layout builds the commodities page for one market. It reads the list of commodities, creates the period selector that drives the whole page, and places the market overview, the single commodity view, the seasonality chart and the benchmark comparison."
    """Page of one commodity market."""
    options = instrument_options(service, exchange["code"])  # >> Costruisce le voci del menu dei titoli di questo mercato, per esempio [{"label": "Gold", "value": 42}, ...], dove il valore è l'id del titolo.
    if not options:  # >> Se il mercato non ha titoli (lista vuota), ...
        return no_instruments(exchange)  # >> ... show_page riceve il pannello "nessun titolo" di _common.py invece di una pagina vuota con menu senza voci.
    # the overview CSV goes next to the dates, as the equity download button
    period_bar, security_bar = split_controls(  # >> split_controls costruisce le due barre di controllo e le restituisce come coppia, spacchettata in period_bar (pulsanti di periodo e date) e security_bar (menu del titolo e della frequenza); come dice il commento degli autori, il CSV della panoramica va accanto alle date, come in equity; la chiamata continua sotto.
        PREFIX, options, [download_button(f"{PREFIX}-ov-download")])  # >> Gli argomenti: il prefisso, le voci del menu e una lista con il pulsante del CSV della panoramica, il cui id è "cm-ov-download" (la f-string mette il prefisso davanti).
    return html.Div([  # >> show_page riceve un html.Div, il contenitore della pagina, con la lista dei componenti scritti sulle righe seguenti.
        html.H2(exchange["name"]),  # >> Il titolo della pagina, un html.H2 con il nome del mercato, per esempio "COMEX".
        html.P("Overview of all the commodities of the market, then the price history of "  # >> Un paragrafo di spiegazione per l'utente: cosa contiene la pagina; il testo è diviso su più righe e Python unisce le stringhe vicine.
               "one commodity future, its risk, its seasonality and a comparison with the "  # >> Seguito del testo: la storia dei prezzi di una materia prima, il suo rischio, la stagionalità e il confronto.
               "other commodities. Move the mouse over a name to read what it means.",  # >> Fine del testo: l'invito a passare il mouse sui nomi per leggerne la spiegazione.
               className="hint"),  # >> className="hint" applica lo stile CSS dei suggerimenti, testo piccolo e grigio.
        period_bar,                 # drives the overview AND the detail view  # >> La barra del periodo: come dice il commento degli autori comanda sia la panoramica sia la vista del singolo titolo, perché i loro callback leggono le stesse date "cm-dates".
        overview_blocks(exchange),  # >> La panoramica di tutto il mercato, costruita da overview_blocks qui sotto.

        html.H3("Single commodity"),  # >> Un sottotitolo html.H3 "Single commodity", l'inizio della parte sul singolo titolo.
        security_bar,  # >> La barra con il menu della materia prima e della frequenza (giornaliera, settimanale, mensile) e il CSV del singolo titolo.
        *price_view_blocks(PREFIX),  # >> I componenti della vista del singolo titolo (numeri chiave, grafico con medie mobili, rischio); price_view_blocks restituisce una lista e l'asterisco "*" la "spacchetta", cioè inserisce i suoi elementi uno per uno in questa lista invece di inserire una lista dentro la lista.

        html.H3("Seasonality"),  # >> Il sottotitolo "Seasonality".
        html.P("Average return of each calendar month, over the WHOLE history saved in "  # >> La spiegazione della stagionalità: il rendimento medio di ogni mese dell'anno, calcolato su TUTTA la storia del database e non solo sul periodo scelto; ...
               "the database (not only the selected period). Few years = weak evidence.",  # >> ... con l'avvertenza che pochi anni sono una prova debole.
               className="hint"),  # >> Stile CSS dei suggerimenti.
        html.Div(id=f"{PREFIX}-season-message", className="error"),  # >> Un Div con id "cm-season-message" e classe "error": è vuoto, e il callback update_seasonality ci scrive un messaggio quando la stagionalità non si può mostrare.
        dcc.Graph(id=f"{PREFIX}-season-chart"),  # >> Il grafico dcc.Graph con id "cm-season-chart": il callback update_seasonality ci mette il grafico a barre dei 12 mesi.

        # only "Security vs benchmark": the overview already compares all the commodities
        compare_layout(PREFIX, service, exchange, benchmark_only=True),  # >> La sezione di confronto di _compare.py; benchmark_only=True mostra solo il confronto "titolo contro indice", perché, come dice il commento degli autori, la panoramica confronta già tutte le materie prime tra loro.
    ], className="panel")  # >> Chiude la lista e dà al contenitore la classe CSS "panel", lo sfondo bianco con bordi arrotondati.


def overview_blocks(exchange):  # >> FUNZIONE: costruisce i componenti della panoramica del mercato, quasi tutti vuoti, che il callback update_overview riempirà: messaggio, tabella di tutte le materie prime, grafico base 100, mappa delle correlazioni e statistiche di mercato; la chiama layout in questo file (e il nome compare anche in fixed_income.py, che ne ha una sua); nella dashboard è la sezione "Market overview". HOW TO SAY IT: "overview_blocks creates the empty components of the market overview: the table, the base-100 chart, the correlation heatmap and the market statistics. The callbacks fill them when the period changes."
    """Components of the overview of the market (filled by update_overview)."""
    return html.Div([  # >> La funzione restituisce un Div con la lista dei componenti sotto.
        html.H3("Market overview"),  # >> Il sottotitolo "Market overview".
        html.P("All the commodities of the market over the period chosen in the "  # >> La spiegazione: tutte le materie prime del mercato nel periodo scelto ...
               "\"Period\" selector above.", className="hint"),  # >> ... nel selettore "Period" più sopra; \" scrive le virgolette dentro la stringa; classe CSS dei suggerimenti.
        # the callbacks are shared by all the markets: the page tells them which one
        dcc.Store(id=f"{PREFIX}-exchange", data=exchange["code"]),  # >> dcc.Store è una memoria invisibile nel browser: qui contiene il codice del mercato, per esempio "COMEX"; come dice il commento degli autori, i callback sono gli stessi per tutti i mercati di materie prime, quindi la pagina dice loro quale mercato stanno mostrando leggendo questo Store.
        html.Div(id=f"{PREFIX}-ov-message", className="error"),  # >> Il Div "cm-ov-message", vuoto, dove update_overview scrive un messaggio se mancano i dati.
        html.Div(id=f"{PREFIX}-ov-table"),  # >> Il Div "cm-ov-table", dove update_overview mette la tabella di tutte le materie prime con prezzo, rendimenti e volatilità.
        html.Div([  # >> Un Div che contiene i due grafici, così si possono nascondere o mostrare insieme.
            dcc.Graph(id=f"{PREFIX}-ov-chart"),  # >> Il grafico "cm-ov-chart": tutte le materie prime che partono da 100, per confrontare chi è salito di più.
            dcc.Graph(id=f"{PREFIX}-ov-heatmap"),  # >> Il grafico "cm-ov-heatmap": la mappa a colori delle correlazioni tra le materie prime, cioè quanto si muovono insieme.
        ], id=f"{PREFIX}-ov-charts", style=HIDDEN),  # >> Chiude il Div dei grafici con id "cm-ov-charts" e stile HIDDEN: all'inizio sono nascosti, e update_overview li mostra solo quando ci sono abbastanza dati.
        stats_blocks(f"{PREFIX}-stats", "Market statistics",  # >> I componenti delle statistiche di mercato, costruiti da stats_blocks con il nome "cm-stats" e il titolo "Market statistics"; ...
                     "Returns of the commodities over the selected period: average, "  # >> ... la spiegazione: rendimenti delle materie prime nel periodo scelto, media, ...
                     "median, dispersion, best and worst, their distribution, the "  # >> ... mediana, dispersione, migliore e peggiore, la loro distribuzione, la ...
                     "performance over several horizons and the other commodity markets."),  # >> ... performance su vari orizzonti e il confronto con gli altri mercati di materie prime.
    ])


def overview_numbers(service, exchange_code, start, end):  # >> FUNZIONE: calcola i dati della panoramica di un mercato e restituisce una tupla (prezzi, numeri, titoli): la tabella larga dei prezzi, la tabella dei numeri ordinata dal miglior rendimento e il dizionario dei titoli; come dice la docstring, la usano sia la pagina (overview_content) sia il CSV (download_overview), così mostrano sempre gli stessi numeri; nella dashboard è la base della tabella "Market overview". HOW TO SAY IT: "overview_numbers computes the numbers of the market overview, sorted by best return. Both the page and the CSV download use it, so the file always contains exactly what the user sees."
    """(prices, numbers, instruments) of the market: used by the page AND the CSV,
    so the two always show the same numbers."""
    prices = read_market_prices(service, exchange_code)  # >> Legge dal database la tabella larga dei prezzi di tutte le materie prime del mercato, una colonna per simbolo.
    numbers = None  # >> numbers parte da None, il valore restituito se non ci sono prezzi.
    if not prices.empty:     # best period return first (the CSV keeps the same order)  # >> Se ci sono prezzi, ...; come dice il commento degli autori, il miglior rendimento va per primo e il CSV mantiene lo stesso ordine.
        numbers = best_first(overview.market_overview(prices, start, end))  # >> ... calcola con overview.market_overview i numeri di ogni materia prima tra start ed end (ultimo prezzo, rendimento a 1 mese, da inizio anno, nel periodo, volatilità) e li ordina con best_first.
    return prices, numbers, market_instruments(service, exchange_code)  # >> Il chiamante riceve la tupla: prezzi, numeri e il dizionario simbolo -> titolo, che serve per nomi e valute.


def overview_content(service, exchange_code, start, end):  # >> FUNZIONE: costruisce tutto il contenuto della panoramica per un mercato e un periodo e lo restituisce come tupla di 5 elementi: messaggio, tabella, grafico base 100, mappa delle correlazioni e stile dei grafici (nascosti o visibili); come dice la docstring, la tabella ha bisogno di un solo prezzo per materia prima, i grafici di almeno due materie prime con 20 giorni in comune; la chiama update_overview; nella dashboard è la sezione "Market overview". HOW TO SAY IT: "overview_content builds the market overview: a table with the last price, the returns and the volatility of every commodity, then a base-100 chart and a correlation heatmap. If there are not enough common days, the charts are hidden and a message explains why."
    """(message, table, base-100 chart, heatmap, style of the charts) of the market.

    The table needs only one price per commodity; the two charts need at least
    two commodities with MIN_COMMON_DAYS common days in the period, otherwise a
    short message replaces them.
    """
    empty = go.Figure()  # >> Un grafico vuoto, da restituire al posto dei grafici quando non si possono disegnare.
    prices, numbers, instruments = overview_numbers(service, exchange_code, start, end)  # >> Calcola prezzi, numeri e titoli con overview_numbers e li spacchetta in tre variabili.
    if prices.empty:  # >> Se non ci sono prezzi nel database per questo mercato, ...
        return ("No prices in the database for this market. Load them with "  # >> ... update_overview riceve un messaggio che spiega come caricarli con il comando manage.py update; ...
                "'py manage.py update --asset-class commodities'."), None, empty, empty, HIDDEN  # >> ... e poi nessuna tabella (None), due grafici vuoti e lo stile HIDDEN.

    rows = []  # >> Lista vuota delle righe della tabella.
    for symbol, row in numbers.iterrows():  # >> Ciclo sulle righe della tabella dei numeri: .iterrows() dà a ogni giro l'indice della riga, qui il simbolo, e la riga come Series.
        instrument = instruments.get(symbol)  # >> Cerca il titolo corrispondente al simbolo; .get dà None se non c'è.
        rows.append([security_label(instrument, symbol),  # >> Aggiunge una riga: il primo valore è il nome da mostrare, preso da security_label (il nome del titolo o il simbolo), ...
                     money(row["last_price"], instrument.get("currency") if instrument else None),  # >> ... l'ultimo prezzo scritto con la valuta, se il titolo è noto, ...
                     signed_pct(row["return_1m"]),  # >> ... il rendimento a un mese, con il segno, ...
                     signed_pct(row["return_ytd"]),  # >> ... il rendimento da inizio anno, ...
                     signed_pct(row["return_period"]),  # >> ... il rendimento nel periodo scelto, ...
                     pct(row["volatility"])])  # >> ... e la volatilità annualizzata, scritta come percentuale senza segno.
    table = grid_table(["Commodity", "Last price", "1M", "YTD", "Return (period)",  # >> Costruisce la tabella con grid_table, passando le intestazioni delle sei colonne, ...
                        "Volatility (ann.)"], rows, OVERVIEW_TITLES)  # >> ... le righe e i suggerimenti di OVERVIEW_TITLES.

    # charts: only the commodities with prices in the period, on the same dates
    in_period = {symbol: between(prices[symbol], start, end).dropna()  # >> Come dice il commento degli autori, i grafici usano solo le materie prime con prezzi nel periodo e sulle stesse date: questa dict comprehension taglia ogni colonna tra start ed end e toglie i valori mancanti; ...
                 for symbol in prices.columns}  # >> ... per ogni simbolo delle colonne dei prezzi.
    in_period = {symbol: series for symbol, series in in_period.items() if len(series) >= 2}  # >> Tiene solo le serie con almeno 2 prezzi, il minimo per avere un rendimento.
    aligned = compare.align_prices(in_period)  # >> compare.align_prices allinea le serie sulle sole date in comune a tutte, così il confronto è corretto.
    if len(in_period) < 2 or len(aligned) < MIN_COMMON_DAYS:  # >> Se ci sono meno di due materie prime oppure meno di 20 giorni in comune (MIN_COMMON_DAYS), il confronto non avrebbe senso, ...
        message = (f"The chart and the heatmap need at least two commodities with "  # >> ... prepara un messaggio che spiega cosa serve; è una f-string che inserisce il numero ...
                   f"{MIN_COMMON_DAYS} common days of prices in the selected period.")  # >> ... dei giorni minimi.
        return message, table, empty, empty, HIDDEN  # >> update_overview riceve il messaggio, la tabella (che si mostra comunque), due grafici vuoti e lo stile HIDDEN.
    chart = _rebased_figure(aligned, "All the commodities of the market (base 100)")  # >> Costruisce il grafico base 100: ogni serie è divisa per il suo primo valore e moltiplicata per 100, così si vede subito chi è salito di più.
    return "", table, chart, _heatmap(compare.correlation(aligned)), SHOWN  # >> update_overview riceve: nessun messaggio, la tabella, il grafico base 100, la mappa delle correlazioni calcolata da compare.correlation e disegnata da _heatmap, e lo stile SHOWN che rende visibili i grafici.


def seasonality_content(service, instrument_id):  # >> FUNZIONE: costruisce il grafico della stagionalità di una materia prima, cioè il rendimento medio di ogni mese dell'anno, e restituisce la coppia (messaggio, grafico); riceve il servizio e l'id del titolo scelto nel menu; la chiama update_seasonality; nella dashboard è il grafico a barre della sezione "Seasonality", verde per i mesi positivi e rosso per quelli negativi. HOW TO SAY IT: "seasonality_content draws the average return of each calendar month for the selected commodity, over its whole history. It needs at least twelve monthly returns, and the hover shows how many years each average is based on."
    """(message, bar chart) of the average monthly return of the selected commodity."""
    instrument = service.repo.get_instrument_by_id(int(instrument_id))  # >> Legge il titolo dal database partendo dall'id scelto nel menu; int() serve perché il valore del menu potrebbe arrivare come testo.
    if instrument is None:  # >> Se il titolo non esiste, ...
        return "Security not found.", go.Figure()  # >> ... update_seasonality riceve un messaggio di errore e un grafico vuoto.
    # whole history: seasonality needs as many years as possible
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],  # >> Legge dal database tutti i prezzi del titolo, senza date di inizio e fine; ...
                              auto_update=False)  # >> ... auto_update=False: come tutta la pagina, legge solo dal database e non scarica niente.
    prices = returns.pick_price(data)  # >> returns.pick_price sceglie la colonna di prezzo migliore, la chiusura rettificata se c'è, altrimenti la chiusura.
    if len(seasonality.monthly_returns(prices)) < MIN_MONTHS:  # >> Se i rendimenti mensili sono meno di MIN_MONTHS (12), ...
        return (f"Seasonality needs at least {MIN_MONTHS} months of prices: "  # >> ... update_seasonality riceve un messaggio che dice quanti mesi servono ...
                f"{instrument['symbol']} has less in the database."), go.Figure()  # >> ... e che quel simbolo ne ha meno nel database, più un grafico vuoto.

    average = seasonality.seasonality(prices)  # >> Calcola il rendimento medio di ogni mese con seasonality.seasonality: una Series con i mesi come indice (Jan, Feb, ...).
    years = seasonality.years_per_month(prices)  # >> Conta su quanti anni è calcolata ogni media, da mostrare nel suggerimento.
    colors = [POSITIVE if value >= 0 else NEGATIVE for value in average.fillna(0)]  # >> Sceglie il colore di ogni barra con una list comprehension: verde se la media è positiva o zero, rosso se è negativa; .fillna(0) tratta come zero i mesi senza dati.
    figure = go.Figure(go.Bar(  # >> Crea il grafico con una sola serie di barre, go.Bar; ...
        x=average.index, y=average, marker_color=colors, customdata=years,  # >> ... sull'asse x i mesi, sull'asse y le medie, i colori appena scelti e in customdata il numero di anni, ...
        hovertemplate="%{x}: %{y:.2%} (average of %{customdata} years)<extra></extra>"))  # >> ... e hovertemplate, il testo del suggerimento al passaggio del mouse: %{y:.2%} scrive il valore come percentuale con due decimali, %{customdata} il numero di anni, e <extra></extra> toglie il riquadro extra con il nome della serie.
    figure.update_layout(  # >> Imposta l'aspetto del grafico con update_layout: ...
        title=f"{instrument['name'] or instrument['symbol']} - average return by month "  # >> ... il titolo con il nome del titolo (o il simbolo se il nome manca) e "average return by month", ...
              f"({prices.index[0]:%Y} to {prices.index[-1]:%Y})",  # >> ... e tra parentesi il primo e l'ultimo anno dei dati: {prices.index[0]:%Y} scrive solo l'anno della prima data.
        yaxis_title="Average monthly return", yaxis_tickformat=".1%",  # >> Il titolo dell'asse y e il formato dei suoi numeri come percentuale con un decimale.
        showlegend=False, hovermode="closest")  # >> Nessuna legenda (c'è una sola serie) e hovermode="closest", che mostra il suggerimento della barra più vicina al mouse.
    return "", figure  # >> update_seasonality riceve nessun messaggio e il grafico pronto.


def register_callbacks(app, service):  # >> FUNZIONE: collega a Dash tutti i callback della pagina Commodities: quelli condivisi (periodo, vista del titolo, CSV del titolo, confronto, statistiche di mercato) e i tre definiti qui (panoramica, CSV della panoramica, stagionalità); la chiama create_app in ui/app.py, attraverso MODULE, una volta all'avvio; nella dashboard rende interattiva tutta la pagina. HOW TO SAY IT: "register_callbacks connects all the callbacks of the commodities page. It reuses the shared callbacks of the price view, the period selector and the comparison, and adds three of its own: the market overview, its CSV download and the seasonality chart."
    """Callbacks of the page: period, overview, price view, seasonality, comparison
    and the CSV downloads."""
    register_period_callbacks(app, service, PREFIX)  # >> Collega i callback della riga del periodo: i pulsanti preimpostati e le date.
    register_price_view_callbacks(app, service, PREFIX)  # >> Collega i callback della vista del singolo titolo: numeri chiave, grafico dei prezzi e rischio.
    register_detail_download(app, service, PREFIX)  # >> Collega il callback del CSV del singolo titolo.
    register_compare_callbacks(app, service, PREFIX, benchmark_only=True)  # >> Collega i callback del confronto con un indice, nella versione solo indice.
    register_price_stats_callbacks(app, service, PREFIX, f"{PREFIX}-stats", "commodities")  # >> Collega i callback delle statistiche di mercato, con il nome "cm-stats" e la classe "commodities", usata per confrontare questo mercato con gli altri mercati di materie prime.

    @app.callback(  # >> Il decoratore @app.callback registra la funzione sotto come callback: gli Output sono i componenti che riceverà dal suo return, gli Input quelli che la fanno scattare.
        Output(f"{PREFIX}-ov-message", "children"),  # >> Primo output: il testo del messaggio della panoramica.
        Output(f"{PREFIX}-ov-table", "children"),  # >> Secondo output: il contenuto del Div della tabella.
        Output(f"{PREFIX}-ov-chart", "figure"),  # >> Terzo output: la figura del grafico base 100.
        Output(f"{PREFIX}-ov-heatmap", "figure"),  # >> Quarto output: la figura della mappa delle correlazioni.
        Output(f"{PREFIX}-ov-charts", "style"),  # >> Quinto output: lo stile del Div dei grafici, nascosto o visibile.
        Input(f"{PREFIX}-exchange", "data"),  # >> Primo input: il codice del mercato nello Store "cm-exchange", che c'è già quando la pagina si apre e quindi fa scattare subito il callback.
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),  # >> Gli altri due input: la data di inizio e di fine del selettore "cm-dates"; ogni volta che l'utente cambia periodo, la panoramica si ricalcola.
    )
    def update_overview(exchange_code, start, end):  # >> FUNZIONE: callback della panoramica, eseguito da Dash quando cambiano il mercato o le date; riceve il codice del mercato e le due date; restituisce i 5 valori degli Output nello stesso ordine; non la chiama nessun file direttamente; nella dashboard aggiorna la sezione "Market overview". HOW TO SAY IT: "update_overview is the callback of the market overview: when the dates change, it rebuilds the table and the two charts by calling overview_content."
        return overview_content(service, exchange_code, start, end)  # >> Dash riceve i 5 valori calcolati da overview_content e li mette nei 5 componenti degli Output.

    # CSV of the overview table: the same numbers as the page, for the selected period
    @app.callback(  # >> Registra il callback del CSV della panoramica; come dice il commento degli autori, contiene gli stessi numeri della pagina per il periodo scelto.
        Output(f"{PREFIX}-ov-download", "data"),  # >> Output: i dati del componente di download "cm-ov-download", che quando riceve un file lo fa scaricare al browser.
        Input(f"{PREFIX}-ov-download-btn", "n_clicks"),  # >> Input: il numero di clic del pulsante "Download CSV"; ogni clic fa scattare il callback.
        State(f"{PREFIX}-exchange", "data"),  # >> State: il codice del mercato, letto ma che da solo non fa scattare il callback.
        State(f"{PREFIX}-dates", "start_date"), State(f"{PREFIX}-dates", "end_date"),  # >> State: le due date del periodo scelto.
        prevent_initial_call=True,  # >> prevent_initial_call=True impedisce che il callback scatti all'apertura della pagina: senza, il browser scaricherebbe un file senza che l'utente abbia cliccato.
    )
    def download_overview(_clicks, exchange_code, start, end):  # >> FUNZIONE: prepara il file CSV della panoramica del mercato quando l'utente clicca il pulsante; riceve i clic (non usati, per questo il trattino basso), il mercato e le date; restituisce il file da scaricare oppure no_update; non la chiama nessun file direttamente, la esegue Dash; nella dashboard è il pulsante "Download CSV" accanto alle date. HOW TO SAY IT: "download_overview builds the CSV file of the market overview when the user clicks the button. It uses overview_numbers, so the file has exactly the numbers shown on the page."
        if not start or not end:  # >> Se manca una delle due date, ...
            return no_update  # >> ... Dash riceve no_update e non succede niente.
        prices, numbers, instruments = overview_numbers(service, exchange_code, start, end)  # >> Calcola gli stessi numeri della pagina con overview_numbers.
        if numbers is None or numbers.empty:  # >> Se non ci sono numeri, ...
            return no_update  # >> ... non scarica niente.
        names = {symbol: i["name"] or symbol for symbol, i in instruments.items()}  # >> Dizionario simbolo -> nome del titolo, con il simbolo come riserva se il nome manca.
        currencies = {symbol: i["currency"] or "" for symbol, i in instruments.items()}  # >> Dizionario simbolo -> valuta, con la stringa vuota come riserva.
        frame = overview_frame(numbers, exchange_code, start, end, names, currencies)  # >> Prepara la tabella da esportare con overview_frame di export.py, con mercato, date, nomi e valute.
        return dcc.send_bytes(to_csv_bytes(frame),  # >> Dash riceve il file: dcc.send_bytes impacchetta i byte del CSV, prodotti da to_csv_bytes, con il nome del file, e il browser lo scarica; ...
                              export_filename(f"{exchange_code}_overview", start, end))  # >> ... il nome è costruito da export_filename, per esempio "COMEX_overview_2025-11-30_2026-11-30.csv".

    @app.callback(  # >> Registra il callback della stagionalità.
        Output(f"{PREFIX}-season-message", "children"),  # >> Output: il messaggio della stagionalità.
        Output(f"{PREFIX}-season-chart", "figure"),  # >> Output: il grafico della stagionalità.
        Input(f"{PREFIX}-instrument", "value"),  # >> Input: il titolo scelto nel menu "cm-instrument"; ogni volta che l'utente cambia materia prima il grafico si aggiorna.
    )
    def update_seasonality(instrument_id):  # >> FUNZIONE: callback della stagionalità, eseguito da Dash quando cambia la materia prima scelta; riceve l'id del titolo e restituisce messaggio e grafico; nella dashboard aggiorna la sezione "Seasonality". HOW TO SAY IT: "update_seasonality is the callback that redraws the seasonality chart when the user picks another commodity."
        return seasonality_content(service, instrument_id)  # >> Dash riceve il messaggio e il grafico calcolati da seasonality_content.


MODULE = Module(id="commodities", title="Commodities", layout=layout,  # >> Crea MODULE, la "spina" della pagina: un oggetto Module con id "commodities" (la classe che disegna), il titolo e la funzione layout; discover_modules in modules/__init__.py lo trova cercando proprio il nome MODULE, e show_page lo usa per i mercati della classe commodities.
                register_callbacks=register_callbacks)  # >> La funzione register_callbacks, che create_app chiamerà all'avvio.
