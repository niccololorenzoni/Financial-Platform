"""Comparison section shared by the pages (equity, commodities).

Two parts:
    (a) the selected security vs a benchmark chosen from a drop-down:
        key numbers (both returns, excess return, correlation, beta, tracking error)
        and a chart of both prices rebased to 100;
    (b) several securities chosen from a multi-select drop-down:
        chart rebased to 100, summary table and correlation heatmap of daily returns.

The menus list all the instruments of the same asset class as the page
(indices first). Data are read ONLY from the database through the DataService
(auto_update=False). All the calculations are in src/analytics/compare.py.

Usage in a module:
    layout:     compare_layout(prefix, service, exchange)
    callbacks:  register_compare_callbacks(app, service, prefix)
Both parts are built by default (equity). Pass benchmark_only=True to BOTH functions
to build and register only part (a) (commodities: its overview already shows the
base-100 chart and the heatmap of all the commodities).
It reads the selected security from "<prefix>-instrument" and the period from
the date picker "<prefix>-dates" (start and end date), which every page using
this section has (equity, commodities).
"""
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome go, per i grafici base 100 e la mappa delle correlazioni.
from dash import html, dcc, Input, Output  # >> Importa da Dash html e dcc per i componenti e Input e Output per i callback.

from src.analytics import compare, returns  # >> Importa compare (allineare, ribasare a 100, correlazioni, beta, tracking error, tabella di riepilogo) e returns (scelta del prezzo e rendimento totale); come dice la docstring, tutti i calcoli stanno in analytics/compare.py.
from src.config import RISK_FREE  # >> Importa RISK_FREE, il tasso senza rischio del 2% per lo Sharpe della tabella di riepilogo.
from src.ui.components import fmt, grid_table, kpi_card, pct, tone_of  # >> Importa da components.py i formattatori, la tabella, i riquadri e il colore verde o rosso.

MIN_COMMON_DAYS = 20      # fewer common days than this: the numbers would mean little  # >> Crea MIN_COMMON_DAYS = 20: come dice il commento degli autori, con meno di 20 giorni in comune i numeri del confronto (correlazione, beta) vorrebbero dire poco.
MAX_DEFAULT_MULTI = 4     # securities pre-selected in the multi-select menu  # >> Crea MAX_DEFAULT_MULTI = 4: quanti titoli sono già selezionati nel menu a scelta multipla quando la pagina si apre.
WHOLE_MARKET = "ALL"      # value of "Whole market" in the security menu of equity.py  # >> Crea WHOLE_MARKET = "ALL", il valore della voce "Whole market" nel menu dei titoli di equity.py: quando è scelta, il confronto con l'indice non ha un singolo titolo.
# diverging colors of the heatmap: -1 orange, 0 white, +1 teal (colors of the theme)
HEATMAP_COLORS = [[0.0, "#c9852b"], [0.5, "#ffffff"], [1.0, "#0f766e"]]  # >> Crea HEATMAP_COLORS, la scala dei colori della mappa delle correlazioni: come dice il commento degli autori -1 arancione, 0 bianco, +1 verde petrolio; ogni coppia è [posizione tra 0 e 1, colore].


# --------------------------------------------------------------- menu options
def _is_index(instrument):  # >> FUNZIONE: dice se uno strumento è un indice di mercato, che va per primo nei menu; la usa compare_instruments; nella dashboard decide l'ordine dei menu del confronto. HOW TO SAY IT: "_is_index tells whether an instrument is a market index, so the indices can be listed first in the menus."
    """True for market indices (they go first in the menus)."""
    return instrument.get("instrument_type") == "index" or instrument.get("sector") == "Index"  # >> Il chiamante riceve True se il tipo è "index" oppure il settore è "Index" (per i titoli caricati dal CSV con quel settore).


def _label(instrument):  # >> FUNZIONE: restituisce il testo mostrato nei menu, per esempio "Gold (GC=F)"; la usano compare_layout e i callback di questo file; nella dashboard sono le voci dei menu del confronto e i nomi delle linee. HOW TO SAY IT: "_label returns the name shown in the menus, with the symbol in brackets."
    """Text shown in the menus, e.g. 'Gold (GC=F)'."""
    return f"{instrument['name'] or instrument['symbol']} ({instrument['symbol']})"  # >> Il chiamante riceve una f-string con il nome (o il simbolo) e il simbolo tra parentesi.


def compare_instruments(service, asset_class):  # >> FUNZIONE: restituisce tutti gli strumenti di una classe di attività, con gli indici per primi e compresi gli indici di riferimento, come dice la docstring; la usa compare_layout; nella dashboard sono le voci dei menu "Benchmark" e "Securities". HOW TO SAY IT: "compare_instruments returns every instrument of the same asset class as the page, with the indices first, so the user can compare across markets."
    """All the instruments of an asset class, indices first (benchmark indices included)."""
    instruments = service.repo.get_instruments(asset_class=asset_class, include_indices=True)  # >> Legge dal database tutti gli strumenti della classe, compresi gli indici di riferimento (include_indices=True), di tutti i mercati di quella classe.
    indices = [i for i in instruments if _is_index(i)]  # >> Gli indici, con una list comprehension.
    others = [i for i in instruments if not _is_index(i)]  # >> Tutti gli altri.
    return indices + others  # >> Il chiamante riceve le due liste unite con +, prima gli indici.


def default_benchmark(instruments, exchange, page_default):  # >> FUNZIONE: sceglie l'indice selezionato quando la pagina si apre: il FTSE MIB per Borsa Italiana, altrimenti l'S&P 500, altrimenti il primo strumento della lista che non sia già il titolo mostrato dalla pagina, come dice la docstring; restituisce il suo id o None; la usa compare_layout; nella dashboard è la voce già scelta nel menu "Benchmark". HOW TO SAY IT: "default_benchmark chooses the benchmark selected when the page opens: the FTSE MIB for Borsa Italiana, otherwise the S&P 500."
    """Benchmark selected when the page opens.

    FTSE MIB for Borsa Italiana, otherwise the S&P 500, otherwise the first instrument
    of the list that is not already the security shown by the page.
    """
    wanted = "FTSEMIB.MI" if exchange["code"] == "BIT" else "^GSPC"  # >> Il simbolo cercato: "FTSEMIB.MI" se il mercato è Borsa Italiana, altrimenti "^GSPC".
    for instrument in instruments:  # >> Ciclo sugli strumenti, ...
        if instrument["symbol"].upper() == wanted:  # >> ... se il simbolo, in maiuscolo, è quello cercato, ...
            return instrument["id"]  # >> ... il chiamante riceve il suo id.
    for instrument in instruments:  # >> Se non è stato trovato, ciclo di nuovo, ...
        if instrument["id"] != page_default:  # >> ... e il primo strumento diverso dal titolo della pagina, ...
            return instrument["id"]  # >> ... è quello scelto: confrontare un titolo con se stesso non avrebbe senso.
    return None  # >> Se non ce n'è nessuno, il chiamante riceve None.


# ----------------------------------------------------------------------- layout
def compare_layout(prefix, service, exchange, benchmark_only=False):  # >> FUNZIONE: costruisce la sezione "Comparison" di una pagina: la parte (a) "Security vs benchmark" con il menu dell'indice, il messaggio, i riquadri e il grafico base 100, e, se benchmark_only è False, la parte (b) "Several securities" con il menu a scelta multipla, il grafico base 100, la tabella di riepilogo e la mappa delle correlazioni; la chiamano equity.py (entrambe le parti) e commodities.py (solo la parte a); nella dashboard è la sezione di confronto in fondo alla pagina. HOW TO SAY IT: "compare_layout builds the comparison section: the selected security against a benchmark, and optionally several securities together with a base-100 chart, a summary table and a correlation heatmap."
    """Comparison section of a page (an html.Div to put in the layout of the module).

    benchmark_only=True builds only part (a) "Security vs benchmark"
    (the default False builds both parts, as before).
    """
    instruments = compare_instruments(service, exchange["asset_class"])  # >> Gli strumenti della stessa classe del mercato, indici per primi.
    if len(instruments) < 2:  # >> Se sono meno di 2, ...
        return html.Div([html.H3("Comparison"),  # >> ... il chiamante riceve solo un titolo "Comparison" ...
                         html.P("At least two securities are needed for a comparison.",  # >> ... e la spiegazione che servono almeno due titoli per un confronto, ...
                                className="hint")])  # >> ... con lo stile dei suggerimenti.
    options = [{"label": _label(i), "value": i["id"]} for i in instruments]  # >> Le voci dei menu: per ogni strumento il testo e l'id.

    # securities of this market (no indices): the first one is the page default,
    # the first few are pre-selected in the multi-select menu
    local = [i["id"] for i in service.repo.get_instruments(exchange_code=exchange["code"])]  # >> Gli id dei titoli di questo mercato, senza indici: come spiegano i commenti degli autori il primo è il titolo di default della pagina e i primi quattro vengono preselezionati nel menu multiplo.
    page_default = local[0] if local else None  # >> Il titolo di default della pagina, oppure None se il mercato non ha titoli.

    section = [  # >> La lista dei componenti della sezione.
        html.H3("Comparison"),  # >> Il titolo "Comparison".

        # (a) security vs benchmark
        html.H4("Security vs benchmark"),  # >> Come dice il commento degli autori, parte (a): il sottotitolo "Security vs benchmark".
        html.Div([  # >> La barra con il menu dell'indice.
            html.Div([  # >> Il blocco del menu.
                html.Label("Benchmark", className="field-label"),  # >> L'etichetta "Benchmark".
                dcc.Dropdown(id=f"{prefix}-cmp-benchmark", options=options, clearable=False,  # >> Il menu a tendina con id "<prefix>-cmp-benchmark", le voci di tutti gli strumenti e clearable=False; ...
                             value=default_benchmark(instruments, exchange, page_default),  # >> ... l'indice preselezionato scelto da default_benchmark, ...
                             placeholder="Choose a benchmark..."),  # >> ... e il testo grigio "Choose a benchmark...".
            ], className="control control-wide"),  # >> Chiude il blocco con le classi del controllo largo.
        ], className="controls"),  # >> Chiude la barra.
        html.Div(id=f"{prefix}-cmp-message", className="error"),  # >> Il Div del messaggio della parte (a), riempito dal callback se il confronto non è possibile.
        html.Div(id=f"{prefix}-cmp-kpis", className="kpi-row"),  # >> Il Div dei riquadri della parte (a): i due rendimenti, l'extra-rendimento, la correlazione, il beta e il tracking error.
        dcc.Graph(id=f"{prefix}-cmp-chart"),  # >> Il grafico base 100 del titolo e dell'indice.
    ]
    if benchmark_only:  # >> Se si vuole solo la parte (a), come in commodities.py, ...
        return html.Div(section)  # >> ... il chiamante riceve un Div con la sola parte (a).

    section += [  # >> Aggiunge alla lista la parte (b) con +=.
        # (b) several securities
        html.H4("Several securities"),  # >> Come dice il commento degli autori, parte (b): il sottotitolo "Several securities".
        html.Div([  # >> La barra con il menu a scelta multipla.
            html.Div([  # >> Il blocco del menu.
                html.Label("Securities", className="field-label"),  # >> L'etichetta "Securities".
                dcc.Dropdown(id=f"{prefix}-cmp-multi", options=options, multi=True,  # >> Il menu con id "<prefix>-cmp-multi"; multi=True permette di scegliere più voci, e il valore diventa una lista di id; ...
                             value=local[:MAX_DEFAULT_MULTI],  # >> ... preselezionati i primi 4 titoli del mercato con lo slicing [:4], ...
                             placeholder="Choose two or more securities..."),  # >> ... e il testo grigio "Choose two or more securities...".
            ], className="control control-wide"),  # >> Chiude il blocco.
        ], className="controls"),  # >> Chiude la barra.
        html.Div(id=f"{prefix}-cmp-multi-message", className="error"),  # >> Il Div del messaggio della parte (b).
        dcc.Graph(id=f"{prefix}-cmp-multi-chart"),  # >> Il grafico base 100 dei titoli scelti.
        html.Div(id=f"{prefix}-cmp-table"),  # >> Il Div della tabella di riepilogo: rendimento, volatilità, drawdown e Sharpe di ogni titolo.
        dcc.Graph(id=f"{prefix}-cmp-heatmap"),  # >> La mappa delle correlazioni dei rendimenti giornalieri.
    ]
    return html.Div(section)  # >> Il chiamante riceve un Div con entrambe le parti.


# ------------------------------------------------------------- reading the data
def _period_inputs(prefix):  # >> FUNZIONE: restituisce gli Input che danno il periodo della pagina, cioè le due date del selettore "<prefix>-dates"; la usa register_compare_callbacks; nella dashboard collega il confronto al periodo scelto in cima alla pagina. HOW TO SAY IT: "_period_inputs returns the two inputs of the date picker of the page, so the comparison always uses the period chosen at the top."
    """Inputs that give the period of the page: the date picker "<prefix>-dates"."""
    return [Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date")]  # >> Il chiamante riceve una lista con due Input: la data di inizio e quella di fine.


def _start_end(period_values):  # >> FUNZIONE: estrae inizio e fine dai valori degli Input del periodo; la usano i callback di questo file; nella dashboard non si vede. HOW TO SAY IT: "_start_end returns the start and end dates from the values of the period inputs."
    """(start, end) dates from the values of the period inputs (see _period_inputs)."""
    return period_values[0], period_values[1]  # >> Il chiamante riceve il primo e il secondo valore.


def _prices(service, instrument_id, start, end):  # >> FUNZIONE: legge dal database uno strumento dal suo id e la sua serie di prezzi nel periodo, restituendo la coppia (strumento, prezzi), con una serie vuota se non ci sono dati; la usano i callback di questo file; nella dashboard sono i dati dei grafici del confronto. HOW TO SAY IT: "_prices reads an instrument and its prices between two dates, only from the database."
    """(instrument, price Series) from the database; the Series is empty without data."""
    instrument = service.repo.get_instrument_by_id(int(instrument_id))  # >> Legge lo strumento dal suo id.
    if instrument is None:  # >> Se non esiste, ...
        return None, None  # >> ... il chiamante riceve (None, None).
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],  # >> Legge i prezzi nel periodo, ...
                              start=start, end=end, auto_update=False)  # >> ... solo dal database (auto_update=False).
    return instrument, returns.pick_price(data)  # >> Il chiamante riceve lo strumento e la serie scelta da pick_price.


def _rebased_figure(aligned, title):  # >> FUNZIONE: disegna il grafico a linee dei prezzi riportati a base 100, una linea per colonna, con una linea tratteggiata a 100; la usano i callback di questo file e commodities.py; nella dashboard sono i grafici base 100. HOW TO SAY IT: "_rebased_figure draws the prices rebased to one hundred, one line per security, with a dotted line at one hundred as the starting point."
    """Line chart of the prices rebased to 100 (one line per column)."""
    rebased = compare.rebase(aligned)  # >> Ribasa i prezzi allineati a 100 con compare.rebase.
    figure = go.Figure()  # >> Crea una figura vuota.
    for column in rebased.columns:  # >> Ciclo su ogni colonna, cioè ogni strumento.
        figure.add_scatter(x=rebased.index, y=rebased[column], name=column, mode="lines",  # >> Aggiunge una linea con il nome dello strumento; ...
                           hovertemplate=f"{column}: %{{y:.1f}}<extra></extra>")  # >> ... il suggerimento con il nome e il valore con un decimale, per esempio "Gold (GC=F): 112.4".
    figure.add_hline(y=100, line_dash="dot", line_color="#9fb3bf")  # >> Aggiunge una linea orizzontale tratteggiata a 100, il punto di partenza: sopra vuol dire guadagno, sotto perdita.
    figure.update_xaxes(hoverformat="%Y-%m-%d")  # >> Nel suggerimento le date sono scritte come AAAA-MM-GG.
    figure.update_layout(title=title, yaxis_title="Base 100 = first common day",  # >> Il titolo del grafico e quello dell'asse y, "Base 100 = first common day", ...
                         showlegend=True)  # >> ... e la legenda con i nomi.
    return figure  # >> Il chiamante riceve la figura.


def _heatmap(correlations):  # >> FUNZIONE: disegna la mappa a colori della matrice delle correlazioni, con il valore scritto in ogni cella; la usano i callback di questo file e commodities.py; nella dashboard è la "heatmap" delle correlazioni. HOW TO SAY IT: "_heatmap draws the correlation matrix as a coloured grid, from orange for minus one to teal for plus one, with the value written in each cell."
    """Heatmap of the correlation matrix, with the value written in each cell."""
    names = list(correlations.columns)  # >> I nomi delle colonne, usati per entrambi gli assi.
    figure = go.Figure(go.Heatmap(  # >> Crea la figura con un go.Heatmap: ...
        z=correlations.values, x=names, y=names, zmin=-1, zmax=1,  # >> ... z sono i valori della matrice, x e y i nomi, con la scala fissata da -1 a 1 così i colori hanno sempre lo stesso significato, ...
        colorscale=HEATMAP_COLORS, text=correlations.values, texttemplate="%{text:.2f}",  # >> ... la scala dei colori definita in cima al file e il valore scritto in ogni cella con due decimali, ...
        hovertemplate="%{y} / %{x}: %{z:.2f}<extra></extra>"))  # >> ... e il suggerimento "riga / colonna: valore".
    figure.update_yaxes(autorange="reversed")    # first security in the top-left corner  # >> Inverte l'asse y, così, come dice il commento degli autori, il primo titolo è in alto a sinistra.
    figure.update_layout(title="Correlation of daily returns", hovermode="closest",  # >> Il titolo "Correlation of daily returns" e il suggerimento della cella più vicina, ...
                         height=max(320, 60 * len(names) + 140))  # >> ... con un'altezza che cresce con il numero di titoli, almeno 320 pixel.
    return figure  # >> Il chiamante riceve la figura.


def _summary_rows(aligned):  # >> FUNZIONE: costruisce le righe della tabella di riepilogo, una per titolo, con i numeri già formattati: rendimento colorato, volatilità, drawdown massimo e Sharpe; la usa il callback della parte (b); nella dashboard è la tabella di riepilogo del confronto. HOW TO SAY IT: "_summary_rows formats the summary table of the comparison: return, volatility, maximum drawdown and Sharpe ratio of each security."
    """Rows of the summary table (one per security) with the numbers already formatted."""
    table = compare.summary_table(aligned, RISK_FREE)  # >> Calcola la tabella con compare.summary_table, usando il tasso senza rischio del 2%.
    rows = []  # >> Lista vuota delle righe.
    for name, row in table.iterrows():  # >> Ciclo sulle righe: name è il titolo, row i suoi numeri.
        rows.append([name,  # >> Aggiunge una riga con il nome, ...
                     html.Span(pct(row["return"]), className=tone_of(row["return"])),  # >> ... il rendimento in un html.Span colorato, ...
                     pct(row["volatility"]),  # >> ... la volatilità, ...
                     pct(row["max_drawdown"]),  # >> ... il drawdown massimo, ...
                     fmt(row["sharpe"])])  # >> ... e lo Sharpe come numero.
    return rows  # >> Il chiamante riceve la lista delle righe.


# --------------------------------------------------------------------- callbacks
def register_compare_callbacks(app, service, prefix, benchmark_only=False):  # >> FUNZIONE: collega i callback della sezione di confronto: sempre quello della parte (a), titolo contro indice, e quello della parte (b), più titoli, solo se benchmark_only è False (va usato lo stesso valore di compare_layout, come dice la docstring); la chiamano equity.py e commodities.py; nella dashboard rende interattiva la sezione "Comparison". HOW TO SAY IT: "register_compare_callbacks connects the comparison callbacks: one for the security against its benchmark, and, unless the page only shows that part, one for several securities together."
    """Callbacks of the comparison section: part (a) always, part (b) unless
    benchmark_only=True (use the same value as in compare_layout)."""
    # (a) security vs benchmark
    @app.callback(  # >> Registra il callback della parte (a).
        Output(f"{prefix}-cmp-message", "children"),  # >> Output: il messaggio.
        Output(f"{prefix}-cmp-kpis", "children"),  # >> Output: i riquadri.
        Output(f"{prefix}-cmp-chart", "figure"),  # >> Output: il grafico base 100.
        Input(f"{prefix}-instrument", "value"),  # >> Input: il titolo scelto nel menu principale della pagina.
        Input(f"{prefix}-cmp-benchmark", "value"),  # >> Input: l'indice scelto nel menu "Benchmark".
        *_period_inputs(prefix),  # >> Input: le due date del periodo, inserite con l'asterisco dalla lista di _period_inputs.
    )
    def security_vs_benchmark(instrument_id, benchmark_id, *period_values):  # >> FUNZIONE: callback della parte (a): confronta il titolo scelto con l'indice nel periodo e restituisce messaggio, riquadri (rendimento del titolo e dell'indice, extra-rendimento, correlazione, beta, tracking error) e grafico base 100; *period_values raccoglie le due date in una tupla; la esegue Dash; nella dashboard è la parte "Security vs benchmark". HOW TO SAY IT: "security_vs_benchmark compares the selected security with the chosen benchmark over the selected period: both returns, the excess return, correlation, beta and tracking error, and a base-100 chart."
        if instrument_id in (None, WHOLE_MARKET) or benchmark_id is None:  # >> Se non è scelto un titolo, oppure è scelto "Whole market", oppure manca l'indice, ...
            return "Choose a security and a benchmark.", [], go.Figure()  # >> ... Dash riceve l'invito a scegliere titolo e indice, nessun riquadro e una figura vuota.
        if int(instrument_id) == int(benchmark_id):  # >> Se titolo e indice sono lo stesso strumento, ...
            return ("The security and the benchmark are the same: choose another "  # >> ... Dash riceve il messaggio che sono uguali e l'invito a scegliere un altro indice; ...
                    "benchmark."), [], go.Figure()  # >> ... nessun riquadro e una figura vuota.
        start, end = _start_end(period_values)  # >> Le date del periodo.
        security, security_prices = _prices(service, instrument_id, start, end)  # >> Il titolo e i suoi prezzi nel periodo.
        bench, bench_prices = _prices(service, benchmark_id, start, end)  # >> L'indice e i suoi prezzi nel periodo.
        if security is None or bench is None:  # >> Se uno dei due non esiste, ...
            return "Security not found.", [], go.Figure()  # >> ... messaggio "Security not found.".
        for instrument, prices in ((security, security_prices), (bench, bench_prices)):  # >> Ciclo sulle due coppie (strumento, prezzi), ...
            if prices.empty:  # >> ... se uno dei due non ha prezzi, ...
                return (f"No prices in the database for {_label(instrument)} in the "  # >> ... Dash riceve il messaggio che non ci sono prezzi nel database per quello strumento ...
                        f"selected period."), [], go.Figure()  # >> ... nel periodo scelto.

        aligned = compare.align_prices({security["symbol"]: security_prices,  # >> Allinea le due serie sulle date in comune, con il simbolo come nome della colonna; ...
                                        bench["symbol"]: bench_prices})  # >> ... la seconda colonna è l'indice.
        if len(aligned) < MIN_COMMON_DAYS:  # >> Se i giorni in comune sono meno di 20, ...
            return (f"Only {len(aligned)} common days between {security['symbol']} and "  # >> ... Dash riceve il messaggio con quanti giorni in comune ci sono e quanti ne servono; il return continua sulla riga 226 per la barra finale della riga 225.
                    f"{bench['symbol']} (at least {MIN_COMMON_DAYS} are needed)."), [], \
                go.Figure()  # >> Seguito del return delle righe 224-225: la figura vuota come terzo valore.

        sec, ben = aligned.iloc[:, 0], aligned.iloc[:, 1]  # >> Separa le due colonne allineate: sec il titolo, ben l'indice.
        sec_return = returns.total_return(sec)  # >> Il rendimento del titolo nel periodo comune.
        bench_return = returns.total_return(ben)  # >> Il rendimento dell'indice.
        excess = sec_return - bench_return  # >> L'extra-rendimento: quanto il titolo ha fatto meglio, o peggio, dell'indice.
        correlation = compare.correlation(aligned).iloc[0, 1]  # >> La correlazione dei rendimenti giornalieri: .iloc[0, 1] prende la cella riga 0, colonna 1 della matrice 2×2, cioè titolo con indice.
        kpis = [  # >> La lista dei riquadri.
            kpi_card(f"Return {security['symbol']}", pct(sec_return), tone_of(sec_return)),  # >> Il rendimento del titolo, con il simbolo nell'etichetta, colorato.
            kpi_card(f"Return {bench['symbol']}", pct(bench_return), tone_of(bench_return)),  # >> Il rendimento dell'indice, colorato.
            kpi_card("Excess return", pct(excess), tone_of(excess)),  # >> L'extra-rendimento, colorato.
            kpi_card("Correlation", fmt(correlation)),  # >> La correlazione, con due decimali.
            kpi_card("Beta", fmt(compare.beta(sec, ben))),  # >> Il beta del titolo rispetto all'indice.
            kpi_card("Tracking error (ann.)", fmt(compare.tracking_error(sec, ben), 2, 1, "%")),  # >> Il tracking error annualizzato, che compare.tracking_error dà già in percentuale, quindi scritto con fmt e il suffisso "%".
        ]
        title = f"{security['symbol']} vs {bench['symbol']} (base 100)"  # >> Il titolo del grafico, per esempio "ENI.MI vs FTSEMIB.MI (base 100)".
        return "", kpis, _rebased_figure(aligned, title)  # >> Dash riceve nessun messaggio, i riquadri e il grafico base 100.

    if benchmark_only:          # part (b) is not on the page: no callback for it  # >> Se la pagina mostra solo la parte (a), come dice il commento degli autori la parte (b) non c'è e non serve il suo callback, ...
        return  # >> ... quindi esce: registrare un callback per componenti che non esistono darebbe errori.

    # (b) several securities
    @app.callback(  # >> Registra il callback della parte (b).
        Output(f"{prefix}-cmp-multi-message", "children"),  # >> Output: il messaggio.
        Output(f"{prefix}-cmp-multi-chart", "figure"),  # >> Output: il grafico base 100.
        Output(f"{prefix}-cmp-table", "children"),  # >> Output: la tabella di riepilogo.
        Output(f"{prefix}-cmp-heatmap", "figure"),  # >> Output: la mappa delle correlazioni.
        Input(f"{prefix}-cmp-multi", "value"),  # >> Input: la lista dei titoli scelti nel menu multiplo.
        *_period_inputs(prefix),  # >> Input: le due date del periodo.
    )
    def several_securities(values, *period_values):  # >> FUNZIONE: callback della parte (b): confronta i titoli scelti nel periodo e restituisce messaggio, grafico base 100, tabella di riepilogo e mappa delle correlazioni; la esegue Dash; nella dashboard è la parte "Several securities". HOW TO SAY IT: "several_securities compares the chosen securities over the period: a base-100 chart, a summary table and a correlation heatmap. Securities without prices are listed in a message instead of breaking the comparison."
        chosen = list(dict.fromkeys(values or []))      # remove repeated selections  # >> Toglie le scelte ripetute mantenendo l'ordine, come dice il commento degli autori: dict.fromkeys usa i valori come chiavi di un dizionario, che non ammette doppioni; values or [] evita l'errore se non è scelto niente.
        if len(chosen) < 2:  # >> Se ci sono meno di 2 titoli diversi, ...
            return "Choose at least two different securities.", go.Figure(), None, go.Figure()  # >> ... Dash riceve l'invito a sceglierne almeno due, con grafici vuoti e nessuna tabella.
        start, end = _start_end(period_values)  # >> Le date del periodo.

        prices_by_name = {}  # >> Dizionario vuoto simbolo -> prezzi.
        missing = []  # >> Lista vuota dei titoli senza prezzi.
        for value in chosen:  # >> Ciclo sui titoli scelti.
            instrument, prices = _prices(service, value, start, end)  # >> Legge il titolo e i suoi prezzi nel periodo.
            if instrument is None or prices.empty:  # >> Se il titolo non esiste o non ha prezzi, ...
                missing.append(_label(instrument) if instrument else str(value))  # >> ... lo aggiunge alla lista dei mancanti, con il suo nome o con l'id.
            else:  # >> Altrimenti, ...
                prices_by_name[instrument["symbol"]] = prices  # >> ... aggiunge i suoi prezzi al dizionario. La riga seguente finisce con una barra e continua sulla riga 271.
        message = f"No prices in the selected period for: {', '.join(missing)}." if missing \
            else ""  # >> Seguito della riga 270: il messaggio elenca i titoli senza prezzi nel periodo, separati da virgole, oppure è vuoto se non ce ne sono (forma "A if condizione else B").
        if len(prices_by_name) < 2:  # >> Se restano meno di 2 titoli con prezzi, Dash riceve il messaggio più la spiegazione che ne servono almeno due (.strip() toglie gli spazi in più), e, sulla riga 274 dopo la barra finale della 273, ...
            return (message + " At least two securities with prices are needed.").strip(), \
                go.Figure(), None, go.Figure()  # >> ... grafici vuoti e nessuna tabella.

        aligned = compare.align_prices(prices_by_name)  # >> Allinea tutte le serie sulle date in comune.
        if len(aligned) < MIN_COMMON_DAYS:  # >> Se i giorni in comune sono meno di 20, ...
            return (message + f" Only {len(aligned)} common days (at least "  # >> ... Dash riceve il messaggio con quanti giorni ci sono ...
                    f"{MIN_COMMON_DAYS} are needed).").strip(), go.Figure(), None, go.Figure()  # >> ... e quanti ne servono, con grafici vuoti e nessuna tabella.

        table = html.Div([  # >> La tabella di riepilogo, dentro un Div con: ...
            html.H4("Summary over the common period"),  # >> ... il titolo "Summary over the common period", ...
            grid_table(["Security", "Return", "Volatility (ann.)", "Max drawdown", "Sharpe"],  # >> ... e la tabella con le cinque intestazioni, ...
                       _summary_rows(aligned)),  # >> ... e le righe formattate da _summary_rows.
        ])
        figure = _rebased_figure(aligned, "Selected securities (base 100)")  # >> Il grafico base 100 dei titoli scelti.
        return message, figure, table, _heatmap(compare.correlation(aligned))  # >> Dash riceve l'eventuale messaggio sui titoli mancanti, il grafico, la tabella e la mappa delle correlazioni.
