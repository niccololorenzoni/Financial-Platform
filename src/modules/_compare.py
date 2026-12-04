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
import plotly.graph_objects as go
from dash import html, dcc, Input, Output

from src.analytics import compare, returns
from src.config import RISK_FREE
from src.ui.components import fmt, grid_table, kpi_card, pct, tone_of

MIN_COMMON_DAYS = 20      # fewer common days than this: the numbers would mean little
MAX_DEFAULT_MULTI = 4     # securities pre-selected in the multi-select menu
WHOLE_MARKET = "ALL"      # value of "Whole market" in the security menu of equity.py
# diverging colors of the heatmap: -1 orange, 0 white, +1 teal (colors of the theme)
HEATMAP_COLORS = [[0.0, "#c9852b"], [0.5, "#ffffff"], [1.0, "#0f766e"]]


# --------------------------------------------------------------- menu options
def _is_index(instrument):
    """True for market indices (they go first in the menus)."""
    return instrument.get("instrument_type") == "index" or instrument.get("sector") == "Index"


def _label(instrument):
    """Text shown in the menus, e.g. 'Gold (GC=F)'."""
    return f"{instrument['name'] or instrument['symbol']} ({instrument['symbol']})"


def compare_instruments(service, asset_class):
    """All the instruments of an asset class, indices first (benchmark indices included)."""
    instruments = service.repo.get_instruments(asset_class=asset_class, include_indices=True)
    indices = [i for i in instruments if _is_index(i)]
    others = [i for i in instruments if not _is_index(i)]
    return indices + others


def default_benchmark(instruments, exchange, page_default):
    """Benchmark selected when the page opens.

    FTSE MIB for Borsa Italiana, otherwise the S&P 500, otherwise the first instrument
    of the list that is not already the security shown by the page.
    """
    wanted = "FTSEMIB.MI" if exchange["code"] == "BIT" else "^GSPC"
    for instrument in instruments:
        if instrument["symbol"].upper() == wanted:
            return instrument["id"]
    for instrument in instruments:
        if instrument["id"] != page_default:
            return instrument["id"]
    return None


# ----------------------------------------------------------------------- layout
def compare_layout(prefix, service, exchange, benchmark_only=False):
    """Comparison section of a page (an html.Div to put in the layout of the module).

    benchmark_only=True builds only part (a) "Security vs benchmark"
    (the default False builds both parts, as before).
    """
    instruments = compare_instruments(service, exchange["asset_class"])
    if len(instruments) < 2:
        return html.Div([html.H3("Comparison"),
                         html.P("At least two securities are needed for a comparison.",
                                className="hint")])
    options = [{"label": _label(i), "value": i["id"]} for i in instruments]

    # securities of this market (no indices): the first one is the page default,
    # the first few are pre-selected in the multi-select menu
    local = [i["id"] for i in service.repo.get_instruments(exchange_code=exchange["code"])]
    page_default = local[0] if local else None

    section = [
        html.H3("Comparison"),

        # (a) security vs benchmark
        html.H4("Security vs benchmark"),
        html.Div([
            html.Div([
                html.Label("Benchmark", className="field-label"),
                dcc.Dropdown(id=f"{prefix}-cmp-benchmark", options=options, clearable=False,
                             value=default_benchmark(instruments, exchange, page_default),
                             placeholder="Choose a benchmark..."),
            ], className="control control-wide"),
        ], className="controls"),
        html.Div(id=f"{prefix}-cmp-message", className="error"),
        html.Div(id=f"{prefix}-cmp-kpis", className="kpi-row"),
        dcc.Graph(id=f"{prefix}-cmp-chart"),
    ]
    if benchmark_only:
        return html.Div(section)

    section += [
        # (b) several securities
        html.H4("Several securities"),
        html.Div([
            html.Div([
                html.Label("Securities", className="field-label"),
                dcc.Dropdown(id=f"{prefix}-cmp-multi", options=options, multi=True,
                             value=local[:MAX_DEFAULT_MULTI],
                             placeholder="Choose two or more securities..."),
            ], className="control control-wide"),
        ], className="controls"),
        html.Div(id=f"{prefix}-cmp-multi-message", className="error"),
        dcc.Graph(id=f"{prefix}-cmp-multi-chart"),
        html.Div(id=f"{prefix}-cmp-table"),
        dcc.Graph(id=f"{prefix}-cmp-heatmap"),
    ]
    return html.Div(section)


# ------------------------------------------------------------- reading the data
def _period_inputs(prefix):
    """Inputs that give the period of the page: the date picker "<prefix>-dates"."""
    return [Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date")]


def _start_end(period_values):
    """(start, end) dates from the values of the period inputs (see _period_inputs)."""
    return period_values[0], period_values[1]


def _prices(service, instrument_id, start, end):
    """(instrument, price Series) from the database; the Series is empty without data."""
    instrument = service.repo.get_instrument_by_id(int(instrument_id))
    if instrument is None:
        return None, None
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],
                              start=start, end=end, auto_update=False)
    return instrument, returns.pick_price(data)


def _rebased_figure(aligned, title):
    """Line chart of the prices rebased to 100 (one line per column)."""
    rebased = compare.rebase(aligned)
    figure = go.Figure()
    for column in rebased.columns:
        figure.add_scatter(x=rebased.index, y=rebased[column], name=column, mode="lines",
                           hovertemplate=f"{column}: %{{y:.1f}}<extra></extra>")
    figure.add_hline(y=100, line_dash="dot", line_color="#9fb3bf")
    figure.update_xaxes(hoverformat="%Y-%m-%d")
    figure.update_layout(title=title, yaxis_title="Base 100 = first common day",
                         showlegend=True)
    return figure


def _heatmap(correlations):
    """Heatmap of the correlation matrix, with the value written in each cell."""
    names = list(correlations.columns)
    figure = go.Figure(go.Heatmap(
        z=correlations.values, x=names, y=names, zmin=-1, zmax=1,
        colorscale=HEATMAP_COLORS, text=correlations.values, texttemplate="%{text:.2f}",
        hovertemplate="%{y} / %{x}: %{z:.2f}<extra></extra>"))
    figure.update_yaxes(autorange="reversed")    # first security in the top-left corner
    figure.update_layout(title="Correlation of daily returns", hovermode="closest",
                         height=max(320, 60 * len(names) + 140))
    return figure


def _summary_rows(aligned):
    """Rows of the summary table (one per security) with the numbers already formatted."""
    table = compare.summary_table(aligned, RISK_FREE)
    rows = []
    for name, row in table.iterrows():
        rows.append([name,
                     html.Span(pct(row["return"]), className=tone_of(row["return"])),
                     pct(row["volatility"]),
                     pct(row["max_drawdown"]),
                     fmt(row["sharpe"])])
    return rows


# --------------------------------------------------------------------- callbacks
def register_compare_callbacks(app, service, prefix, benchmark_only=False):
    """Callbacks of the comparison section: part (a) always, part (b) unless
    benchmark_only=True (use the same value as in compare_layout)."""
    # (a) security vs benchmark
    @app.callback(
        Output(f"{prefix}-cmp-message", "children"),
        Output(f"{prefix}-cmp-kpis", "children"),
        Output(f"{prefix}-cmp-chart", "figure"),
        Input(f"{prefix}-instrument", "value"),
        Input(f"{prefix}-cmp-benchmark", "value"),
        *_period_inputs(prefix),
    )
    def security_vs_benchmark(instrument_id, benchmark_id, *period_values):
        if instrument_id in (None, WHOLE_MARKET) or benchmark_id is None:
            return "Choose a security and a benchmark.", [], go.Figure()
        if int(instrument_id) == int(benchmark_id):
            return ("The security and the benchmark are the same: choose another "
                    "benchmark."), [], go.Figure()
        start, end = _start_end(period_values)
        security, security_prices = _prices(service, instrument_id, start, end)
        bench, bench_prices = _prices(service, benchmark_id, start, end)
        if security is None or bench is None:
            return "Security not found.", [], go.Figure()
        for instrument, prices in ((security, security_prices), (bench, bench_prices)):
            if prices.empty:
                return (f"No prices in the database for {_label(instrument)} in the "
                        f"selected period."), [], go.Figure()

        aligned = compare.align_prices({security["symbol"]: security_prices,
                                        bench["symbol"]: bench_prices})
        if len(aligned) < MIN_COMMON_DAYS:
            return (f"Only {len(aligned)} common days between {security['symbol']} and "
                    f"{bench['symbol']} (at least {MIN_COMMON_DAYS} are needed)."), [], \
                go.Figure()

        sec, ben = aligned.iloc[:, 0], aligned.iloc[:, 1]
        sec_return = returns.total_return(sec)
        bench_return = returns.total_return(ben)
        excess = sec_return - bench_return
        correlation = compare.correlation(aligned).iloc[0, 1]
        kpis = [
            kpi_card(f"Return {security['symbol']}", pct(sec_return), tone_of(sec_return)),
            kpi_card(f"Return {bench['symbol']}", pct(bench_return), tone_of(bench_return)),
            kpi_card("Excess return", pct(excess), tone_of(excess)),
            kpi_card("Correlation", fmt(correlation)),
            kpi_card("Beta", fmt(compare.beta(sec, ben))),
            kpi_card("Tracking error (ann.)", fmt(compare.tracking_error(sec, ben), 2, 1, "%")),
        ]
        title = f"{security['symbol']} vs {bench['symbol']} (base 100)"
        return "", kpis, _rebased_figure(aligned, title)

    if benchmark_only:          # part (b) is not on the page: no callback for it
        return

    # (b) several securities
    @app.callback(
        Output(f"{prefix}-cmp-multi-message", "children"),
        Output(f"{prefix}-cmp-multi-chart", "figure"),
        Output(f"{prefix}-cmp-table", "children"),
        Output(f"{prefix}-cmp-heatmap", "figure"),
        Input(f"{prefix}-cmp-multi", "value"),
        *_period_inputs(prefix),
    )
    def several_securities(values, *period_values):
        chosen = list(dict.fromkeys(values or []))      # remove repeated selections
        if len(chosen) < 2:
            return "Choose at least two different securities.", go.Figure(), None, go.Figure()
        start, end = _start_end(period_values)

        prices_by_name = {}
        missing = []
        for value in chosen:
            instrument, prices = _prices(service, value, start, end)
            if instrument is None or prices.empty:
                missing.append(_label(instrument) if instrument else str(value))
            else:
                prices_by_name[instrument["symbol"]] = prices
        message = f"No prices in the selected period for: {', '.join(missing)}." if missing \
            else ""
        if len(prices_by_name) < 2:
            return (message + " At least two securities with prices are needed.").strip(), \
                go.Figure(), None, go.Figure()

        aligned = compare.align_prices(prices_by_name)
        if len(aligned) < MIN_COMMON_DAYS:
            return (message + f" Only {len(aligned)} common days (at least "
                    f"{MIN_COMMON_DAYS} are needed).").strip(), go.Figure(), None, go.Figure()

        table = html.Div([
            html.H4("Summary over the common period"),
            grid_table(["Security", "Return", "Volatility (ann.)", "Max drawdown", "Sharpe"],
                       _summary_rows(aligned)),
        ])
        figure = _rebased_figure(aligned, "Selected securities (base 100)")
        return message, figure, table, _heatmap(compare.correlation(aligned))
