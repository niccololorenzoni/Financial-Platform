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
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, no_update

from src.analytics import compare, overview, returns, seasonality
from src.export import export_filename, overview_frame, to_csv_bytes
from src.modules import Module
from src.modules._common import instrument_options, no_instruments
from src.modules._compare import (MIN_COMMON_DAYS, _heatmap, _rebased_figure,
                                  compare_layout, register_compare_callbacks)
from src.modules._price_view import (NEGATIVE, POSITIVE, best_first, between,
                                     download_button, market_instruments, money,
                                     price_view_blocks,
                                     read_market_prices, register_detail_download,
                                     register_period_callbacks,
                                     register_price_stats_callbacks, stats_blocks,
                                     register_price_view_callbacks, security_label,
                                     signed_pct, split_controls)
from src.ui.components import grid_table, pct

PREFIX = "cm"
MIN_MONTHS = 12   # fewer monthly returns than this: seasonality is not shown
HIDDEN = {"display": "none"}
SHOWN = {}
# tooltips of the columns of the overview table
OVERVIEW_TITLES = {
    "1M": "Return over the last month (up to the end of the selected period)",
    "YTD": "Return since 1 January (year to date)",
    "Return (period)": "Return over the selected period",
    "Volatility (ann.)": "Annualised standard deviation of daily returns in the period",
}


def layout(exchange, service):
    """Page of one commodity market."""
    options = instrument_options(service, exchange["code"])
    if not options:
        return no_instruments(exchange)
    # the overview CSV goes next to the dates, as the equity download button
    period_bar, security_bar = split_controls(
        PREFIX, options, [download_button(f"{PREFIX}-ov-download")])
    return html.Div([
        html.H2(exchange["name"]),
        html.P("Overview of all the commodities of the market, then the price history of "
               "one commodity future, its risk, its seasonality and a comparison with the "
               "other commodities. Move the mouse over a name to read what it means.",
               className="hint"),
        period_bar,                 # drives the overview AND the detail view
        overview_blocks(exchange),

        html.H3("Single commodity"),
        security_bar,
        *price_view_blocks(PREFIX),

        html.H3("Seasonality"),
        html.P("Average return of each calendar month, over the WHOLE history saved in "
               "the database (not only the selected period). Few years = weak evidence.",
               className="hint"),
        html.Div(id=f"{PREFIX}-season-message", className="error"),
        dcc.Graph(id=f"{PREFIX}-season-chart"),

        # only "Security vs benchmark": the overview already compares all the commodities
        compare_layout(PREFIX, service, exchange, benchmark_only=True),
    ], className="panel")


def overview_blocks(exchange):
    """Components of the overview of the market (filled by update_overview)."""
    return html.Div([
        html.H3("Market overview"),
        html.P("All the commodities of the market over the period chosen in the "
               "\"Period\" selector above.", className="hint"),
        # the callbacks are shared by all the markets: the page tells them which one
        dcc.Store(id=f"{PREFIX}-exchange", data=exchange["code"]),
        html.Div(id=f"{PREFIX}-ov-message", className="error"),
        html.Div(id=f"{PREFIX}-ov-table"),
        html.Div([
            dcc.Graph(id=f"{PREFIX}-ov-chart"),
            dcc.Graph(id=f"{PREFIX}-ov-heatmap"),
        ], id=f"{PREFIX}-ov-charts", style=HIDDEN),
        stats_blocks(f"{PREFIX}-stats", "Market statistics",
                     "Returns of the commodities over the selected period: average, "
                     "median, dispersion, best and worst, their distribution, the "
                     "performance over several horizons and the other commodity markets."),
    ])


def overview_numbers(service, exchange_code, start, end):
    """(prices, numbers, instruments) of the market: used by the page AND the CSV,
    so the two always show the same numbers."""
    prices = read_market_prices(service, exchange_code)
    numbers = None
    if not prices.empty:     # best period return first (the CSV keeps the same order)
        numbers = best_first(overview.market_overview(prices, start, end))
    return prices, numbers, market_instruments(service, exchange_code)


def overview_content(service, exchange_code, start, end):
    """(message, table, base-100 chart, heatmap, style of the charts) of the market.

    The table needs only one price per commodity; the two charts need at least
    two commodities with MIN_COMMON_DAYS common days in the period, otherwise a
    short message replaces them.
    """
    empty = go.Figure()
    prices, numbers, instruments = overview_numbers(service, exchange_code, start, end)
    if prices.empty:
        return ("No prices in the database for this market. Load them with "
                "'py manage.py update --asset-class commodities'."), None, empty, empty, HIDDEN

    rows = []
    for symbol, row in numbers.iterrows():
        instrument = instruments.get(symbol)
        rows.append([security_label(instrument, symbol),
                     money(row["last_price"], instrument.get("currency") if instrument else None),
                     signed_pct(row["return_1m"]),
                     signed_pct(row["return_ytd"]),
                     signed_pct(row["return_period"]),
                     pct(row["volatility"])])
    table = grid_table(["Commodity", "Last price", "1M", "YTD", "Return (period)",
                        "Volatility (ann.)"], rows, OVERVIEW_TITLES)

    # charts: only the commodities with prices in the period, on the same dates
    in_period = {symbol: between(prices[symbol], start, end).dropna()
                 for symbol in prices.columns}
    in_period = {symbol: series for symbol, series in in_period.items() if len(series) >= 2}
    aligned = compare.align_prices(in_period)
    if len(in_period) < 2 or len(aligned) < MIN_COMMON_DAYS:
        message = (f"The chart and the heatmap need at least two commodities with "
                   f"{MIN_COMMON_DAYS} common days of prices in the selected period.")
        return message, table, empty, empty, HIDDEN
    chart = _rebased_figure(aligned, "All the commodities of the market (base 100)")
    return "", table, chart, _heatmap(compare.correlation(aligned)), SHOWN


def seasonality_content(service, instrument_id):
    """(message, bar chart) of the average monthly return of the selected commodity."""
    instrument = service.repo.get_instrument_by_id(int(instrument_id))
    if instrument is None:
        return "Security not found.", go.Figure()
    # whole history: seasonality needs as many years as possible
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],
                              auto_update=False)
    prices = returns.pick_price(data)
    if len(seasonality.monthly_returns(prices)) < MIN_MONTHS:
        return (f"Seasonality needs at least {MIN_MONTHS} months of prices: "
                f"{instrument['symbol']} has less in the database."), go.Figure()

    average = seasonality.seasonality(prices)
    years = seasonality.years_per_month(prices)
    colors = [POSITIVE if value >= 0 else NEGATIVE for value in average.fillna(0)]
    figure = go.Figure(go.Bar(
        x=average.index, y=average, marker_color=colors, customdata=years,
        hovertemplate="%{x}: %{y:.2%} (average of %{customdata} years)<extra></extra>"))
    figure.update_layout(
        title=f"{instrument['name'] or instrument['symbol']} - average return by month "
              f"({prices.index[0]:%Y} to {prices.index[-1]:%Y})",
        yaxis_title="Average monthly return", yaxis_tickformat=".1%",
        showlegend=False, hovermode="closest")
    return "", figure


def register_callbacks(app, service):
    """Callbacks of the page: period, overview, price view, seasonality, comparison
    and the CSV downloads."""
    register_period_callbacks(app, service, PREFIX)
    register_price_view_callbacks(app, service, PREFIX)
    register_detail_download(app, service, PREFIX)
    register_compare_callbacks(app, service, PREFIX, benchmark_only=True)
    register_price_stats_callbacks(app, service, PREFIX, f"{PREFIX}-stats", "commodities")

    @app.callback(
        Output(f"{PREFIX}-ov-message", "children"),
        Output(f"{PREFIX}-ov-table", "children"),
        Output(f"{PREFIX}-ov-chart", "figure"),
        Output(f"{PREFIX}-ov-heatmap", "figure"),
        Output(f"{PREFIX}-ov-charts", "style"),
        Input(f"{PREFIX}-exchange", "data"),
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),
    )
    def update_overview(exchange_code, start, end):
        return overview_content(service, exchange_code, start, end)

    # CSV of the overview table: the same numbers as the page, for the selected period
    @app.callback(
        Output(f"{PREFIX}-ov-download", "data"),
        Input(f"{PREFIX}-ov-download-btn", "n_clicks"),
        State(f"{PREFIX}-exchange", "data"),
        State(f"{PREFIX}-dates", "start_date"), State(f"{PREFIX}-dates", "end_date"),
        prevent_initial_call=True,
    )
    def download_overview(_clicks, exchange_code, start, end):
        if not start or not end:
            return no_update
        prices, numbers, instruments = overview_numbers(service, exchange_code, start, end)
        if numbers is None or numbers.empty:
            return no_update
        names = {symbol: i["name"] or symbol for symbol, i in instruments.items()}
        currencies = {symbol: i["currency"] or "" for symbol, i in instruments.items()}
        frame = overview_frame(numbers, exchange_code, start, end, names, currencies)
        return dcc.send_bytes(to_csv_bytes(frame),
                              export_filename(f"{exchange_code}_overview", start, end))

    @app.callback(
        Output(f"{PREFIX}-season-message", "children"),
        Output(f"{PREFIX}-season-chart", "figure"),
        Input(f"{PREFIX}-instrument", "value"),
    )
    def update_seasonality(instrument_id):
        return seasonality_content(service, instrument_id)


MODULE = Module(id="commodities", title="Commodities", layout=layout,
                register_callbacks=register_callbacks)
