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
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update
from plotly.subplots import make_subplots

from src.analytics import overview, rates, returns, risk
from src.analytics.stats import market_stats
from src.analytics.periods import PRESETS, clamp_range, period_bounds
from src.export import export_filename, security_frame, to_csv_bytes, yield_frame
from src.modules._common import controls
from src.ui.components import fmt, grid_table, kpi_card, pct, tone_of

MA_SHORT = 20         # days of the short moving average (about 1 month)
MA_LONG = 50          # days of the long moving average (about 1 quarter)
VOL_WINDOW = 21       # days of the rolling volatility window (about 1 month)
POSITIVE = "#17803d"  # same green / red as the CSS of the dashboard
NEGATIVE = "#c0392b"
DEFAULT_PRESET = "1 year"   # period selected when the page opens (same as equity)


def read_prices(service, instrument_id, start, end):
    """(instrument, daily prices between `start` and `end`) read from the database.

    Only the DataService is used. The provider is never called (auto_update=False),
    so the page stays fast and shows exactly what is saved in the database.
    start / end missing (None) = from the first / up to the last price.
    """
    instrument = service.repo.get_instrument_by_id(int(instrument_id))
    if instrument is None:
        return None, None
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],
                              start=start, end=end, auto_update=False)
    return instrument, data


def between(prices, start, end):
    """Part of a price series (or table) between two dates (None = no limit)."""
    if len(prices) == 0:          # no prices at all (no date index): nothing to cut
        return prices
    if start:
        prices = prices[prices.index >= pd.Timestamp(start)]
    if end:
        prices = prices[prices.index <= pd.Timestamp(end)]
    return prices


def _iso(day):
    """Date as YYYY-MM-DD text for the date picker (None if missing)."""
    return None if day is None else pd.Timestamp(day).strftime("%Y-%m-%d")


def read_market_prices(service, exchange_code):
    """Prices of ALL the securities of a market, whole history (date x symbol).

    Read only from the database through the DataService (benchmark indices are
    left out by the service). Empty DataFrame when the market has no prices.
    A security without prices still gets a (empty) column, so the overview tables
    list it with 'n/a' instead of hiding it, like the equity "Whole market" table.
    """
    prices = service.get_market_prices(exchange_code, field="close")
    if prices.empty:
        return prices
    symbols = [i["symbol"] for i in service.repo.get_instruments(exchange_code=exchange_code)]
    return prices.reindex(columns=list(dict.fromkeys([*prices.columns, *symbols])))


def market_instruments(service, exchange_code):
    """{symbol: instrument} of the securities of a market (names and currencies)."""
    return {i["symbol"]: i for i in service.repo.get_instruments(exchange_code=exchange_code)}


def security_label(instrument, symbol):
    """'Gold (GC=F)', or just the symbol when the instrument is not known."""
    if instrument is None:
        return symbol
    return f"{instrument['name'] or symbol} ({symbol})"


def best_first(table, column="return_period"):
    """Rows sorted by `column`, best to worst; securities without a value go last."""
    return table.sort_values(column, ascending=False, na_position="last")


def signed_pct(value):
    """A return in % coloured green (gain) or red (loss), for the overview tables."""
    return html.Span(pct(value), className=tone_of(value))


def no_prices_message(instrument):
    """Short message shown when a security has no (or too few) prices in the database."""
    return (f"Not enough price data for {instrument['name'] or instrument['symbol']} "
            f"({instrument['symbol']}) in the selected period. Load the data with "
            f"'py manage.py update --asset-class {instrument['asset_class']}'.")


def money(value, currency):
    """Number with its currency, e.g. '3,654.00 USD' ('n/a' if missing)."""
    text = fmt(value)
    return text if text == "n/a" or not currency else f"{text} {currency}"


def price_kpis(close, currency):
    """The four key numbers of a price series (analytics gives decimals, pct() shows %)."""
    total = returns.total_return(close)
    daily = returns.simple_returns(close)
    return [
        kpi_card("Last price", money(close.iloc[-1], currency)),
        kpi_card("Return", pct(total), tone_of(total)),
        kpi_card("Volatility (ann.)", pct(risk.volatility(daily))),
        kpi_card("Max drawdown", pct(risk.max_drawdown(close)), "negative"),
    ]


def price_chart(close, frequency, title, y_label):
    """Line chart of the price with a 20-day and a 50-day moving average.

    The averages are computed on DAILY prices (so "20-day" always means 20 days)
    and only then the three lines are reduced to the chosen frequency.
    """
    lines = {
        "Price": close,
        f"{MA_SHORT}-day average": returns.moving_average(close, MA_SHORT),
        f"{MA_LONG}-day average": returns.moving_average(close, MA_LONG),
    }
    figure = go.Figure()
    for name, series in lines.items():
        series = returns.resample_prices(series, frequency).dropna()
        if series.empty:          # short history: the average has no value yet
            continue
        width = 2 if name == "Price" else 1.3
        figure.add_scatter(x=series.index, y=series, name=name, mode="lines",
                           line=dict(width=width),
                           hovertemplate=f"{name}: %{{y:,.2f}}<extra></extra>")
    figure.update_xaxes(hoverformat="%Y-%m-%d")
    figure.update_layout(title=title, yaxis_title=y_label, showlegend=True)
    return figure


def risk_chart(close):
    """Two charts, one above the other, with the same dates:
    drawdown (loss from the previous peak) and 21-day rolling volatility (annualised).
    """
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.08,
                           subplot_titles=("Drawdown from the previous peak",
                                           f"Rolling volatility ({VOL_WINDOW} days, annualised)"))
    falls = risk.drawdown(close)
    figure.add_scatter(x=falls.index, y=falls, name="Drawdown", mode="lines", fill="tozeroy",
                       line=dict(color=NEGATIVE, width=1), row=1, col=1,
                       hovertemplate="Drawdown: %{y:.1%}<extra></extra>")
    volatility = risk.rolling_volatility(returns.simple_returns(close), VOL_WINDOW).dropna()
    if volatility.empty:
        figure.add_annotation(text=f"Volatility: fewer than {VOL_WINDOW} days of data",
                              xref="x2 domain", yref="y2 domain", x=0.5, y=0.5,
                              showarrow=False)
    else:
        figure.add_scatter(x=volatility.index, y=volatility, name="Volatility", mode="lines",
                           row=2, col=1,
                           hovertemplate="Volatility: %{y:.1%}<extra></extra>")
    figure.update_yaxes(tickformat=".0%")
    figure.update_xaxes(hoverformat="%Y-%m-%d")
    figure.update_layout(title="Risk", showlegend=False, height=480)
    return figure


def download_button(name, label="Download CSV"):
    """CSV button with its dcc.Download (ids "<name>-btn" and "<name>"): the same
    button, CSS class and wrapper (a "control" div) as the equity page.
    The market CSV buttons go at the end of the period row, next to the dates; the
    security CSV button at the end of the security bar."""
    return html.Div([
        html.Button(label, id=f"{name}-btn", className="download-btn"),
        dcc.Download(id=name),
    ], className="control")


def period_selector(prefix, buttons=()):
    """Period row of the equity page: preset buttons on the left, custom dates on the
    right. Ids: {"type": "<prefix>-preset", "index": preset}, "<prefix>-dates" and
    the store "<prefix>-preset" (preset in use, None for custom dates).
    buttons: download buttons of the market tables, placed after the dates
    (as the equity download button, last item of its bar)."""
    return html.Div([
        html.Div([
            html.Label("Period", className="field-label"),
            html.Div([html.Button(p, id={"type": f"{prefix}-preset", "index": p}, n_clicks=0,
                                  className="period-btn") for p in PRESETS],
                     className="period-buttons"),
        ], className="control"),
        html.Div([
            html.Label("Custom period", className="field-label"),
            dcc.DatePickerRange(id=f"{prefix}-dates", display_format="YYYY-MM-DD",
                                start_date_placeholder_text="From",
                                end_date_placeholder_text="To",
                                minimum_nights=0, updatemode="bothdates"),
        ], className="control"),
        *buttons,
        dcc.Store(id=f"{prefix}-preset", data=DEFAULT_PRESET),
    ], className="controls period-row")


def split_controls(prefix, options, market_buttons=()):
    """(period row, security bar) of a page.

    The period row (equity style, see period_selector) goes at the top of the page,
    because it drives both the market overview and the detail view. The security bar
    has the security and frequency selectors of _common.controls() (same ids) and the
    CSV download of the selected security ("<prefix>-download").
    market_buttons: CSV buttons of the market tables, shown next to the dates.
    """
    bar = controls(prefix, options)          # [security, period, frequency]
    security, _days, frequency = bar.children   # the "days" radio is replaced by the row
    return (period_selector(prefix, market_buttons),
            html.Div([security, frequency, download_button(f"{prefix}-download")],
                     className="controls"))


def price_view_blocks(prefix):
    """Components of the price view, to put in the layout of a page after its controls."""
    return [
        html.Div(id=f"{prefix}-message", className="error"),
        html.Div(id=f"{prefix}-kpis", className="kpi-row"),
        dcc.Graph(id=f"{prefix}-chart"),
        html.Div([
            html.H3("Risk"),
            html.P("How deep the falls were and how much the price moved over time.",
                   className="hint"),
            dcc.Graph(id=f"{prefix}-risk-chart"),
        ], id=f"{prefix}-risk-section"),
    ]


def price_view_content(instrument, data, frequency):
    """(message, kpis, price chart, risk chart) for one security and its prices.

    With fewer than 2 prices only a short message is returned (empty charts).
    """
    close = returns.pick_price(data)
    if len(close) < 2:
        return no_prices_message(instrument), [], go.Figure(), go.Figure()
    currency = instrument.get("currency")
    title = f"{instrument['name'] or instrument['symbol']} - {instrument['symbol']}"
    y_label = f"Price ({currency})" if currency else "Price"
    return ("", price_kpis(close, currency), price_chart(close, frequency, title, y_label),
            risk_chart(close))


def register_period_callbacks(app, service, prefix):
    """Period row: the buttons only SET the dates of the picker (same logic as equity).

    The limits of the picker are the first and last date with prices in the market of
    the page (store "<prefix>-exchange"); a preset ends on the last date with prices.
    """
    @app.callback(
        Output(f"{prefix}-dates", "start_date"), Output(f"{prefix}-dates", "end_date"),
        Output(f"{prefix}-dates", "min_date_allowed"),
        Output(f"{prefix}-dates", "max_date_allowed"),
        Output({"type": f"{prefix}-preset", "index": ALL}, "className"),
        Output(f"{prefix}-preset", "data"),
        Input({"type": f"{prefix}-preset", "index": ALL}, "n_clicks"),
        Input(f"{prefix}-exchange", "data"),
        Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date"),
        State(f"{prefix}-preset", "data"),
    )
    def sync_period(_clicks, exchange_code, start, end, preset):
        index = service.get_market_prices(exchange_code).index if exchange_code else []
        first, last = (index.min(), index.max()) if len(index) else (None, None)
        trigger = ctx.triggered_id
        if isinstance(trigger, dict):                 # a preset button
            preset = trigger["index"]
        elif trigger == f"{prefix}-dates":            # dates chosen by hand: custom period
            preset = None
        elif preset is None and start is None:
            preset = DEFAULT_PRESET
        if preset:                                    # a preset ends on the last price
            start, end = period_bounds(preset, last, first)
        else:                                         # custom dates: only corrected
            start, end = clamp_range(start, end, first, last)
        classes = ["period-btn active" if p == preset else "period-btn" for p in PRESETS]
        return _iso(start), _iso(end), _iso(first), _iso(last), classes, preset


def detail_frame(instrument, data, start, end):
    """CSV table of the selected security: the numbers of the detail view, one row per day.

    A yield ("^" symbol) gives its level in % and its changes in basis points
    (export.yield_frame); a price gives price, cumulative return % and log return
    (export.security_frame, as in equity). None with fewer than 2 values (as the page).
    """
    if rates.is_yield(instrument["symbol"]):
        levels = data["close"].dropna() if data is not None and not data.empty else None
        if levels is None or len(levels) < 2:
            return None
        return yield_frame(instrument["symbol"], levels, start, end)
    prices = returns.pick_price(data)
    if len(prices) < 2:
        return None
    return security_frame(instrument["symbol"], prices, start, end, instrument.get("currency"))


def register_detail_download(app, service, prefix):
    """CSV of the selected security over the selected period ("<prefix>-download")."""
    @app.callback(
        Output(f"{prefix}-download", "data"), Input(f"{prefix}-download-btn", "n_clicks"),
        State(f"{prefix}-instrument", "value"),
        State(f"{prefix}-dates", "start_date"), State(f"{prefix}-dates", "end_date"),
        prevent_initial_call=True,
    )
    def download(_clicks, instrument_id, start, end):
        if not start or not end or instrument_id is None:
            return no_update
        instrument, data = read_prices(service, instrument_id, start, end)
        frame = detail_frame(instrument, data, start, end) if instrument else None
        if frame is None:                   # nothing shown on the page: nothing to save
            return no_update
        return dcc.send_bytes(to_csv_bytes(frame),
                              export_filename(instrument["symbol"], start, end))


def register_price_view_callbacks(app, service, prefix):
    """Callback of the price view: it runs when the security, period or frequency change."""
    @app.callback(
        Output(f"{prefix}-message", "children"),
        Output(f"{prefix}-kpis", "children"),
        Output(f"{prefix}-chart", "figure"),
        Output(f"{prefix}-risk-chart", "figure"),
        Input(f"{prefix}-instrument", "value"),
        Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date"),
        Input(f"{prefix}-freq", "value"),
    )
    def update(instrument_id, start, end, frequency):
        instrument, data = read_prices(service, instrument_id, start, end)
        if instrument is None:
            return "Security not found.", [], go.Figure(), go.Figure()
        return price_view_content(instrument, data, frequency)


# ------------------------------------------------------------- market statistics
STATS_HORIZONS = ["1 month", "3 months", "6 months", "1 year"]   # rows of the table
MIN_HISTOGRAM = 15   # the histogram needs MORE securities than this, else it is hidden


def signed(value, formatter=pct):
    """A value written with `formatter` (pct, or bp for yields), green or red."""
    return html.Span(formatter(value), className=tone_of(value))


def stats_blocks(name, title, hint):
    """Components of a market statistics block; ids start with `name`
    (e.g. "cm-stats"). Filled by a callback that returns stats_content()-like values."""
    return html.Div([
        html.H4(title),
        html.P(hint, className="hint"),
        html.Div(id=f"{name}-message", className="error"),
        html.Div(id=f"{name}-kpis", className="kpi-row"),
        html.Div(dcc.Graph(id=f"{name}-chart"), id=f"{name}-box", style={"display": "none"}),
        html.Div(id=f"{name}-horizons"),
        html.Div(id=f"{name}-markets"),
    ])


def stats_outputs(name):
    """Outputs of a statistics block, in the order of the values of stats_content()."""
    return [Output(f"{name}-message", "children"), Output(f"{name}-kpis", "children"),
            Output(f"{name}-chart", "figure"), Output(f"{name}-box", "style"),
            Output(f"{name}-horizons", "children"), Output(f"{name}-markets", "children")]


def no_stats(message):
    """Values of a statistics block without data: only a short message."""
    return message, [], go.Figure(), {"display": "none"}, None, None


def distribution_chart(values, median, title, value_label, percent=True):
    """(figure, style) of the distribution of a value across the securities of a market.

    values: Series, one value per security. The histogram (as in equity) is drawn ONLY
    when MORE than MIN_HISTOGRAM securities have a value: commodity and fixed income
    markets have few securities (2-6), where such a chart says little, so for them it is
    hidden and the KPIs and the tables give the numbers.
    percent=True: values are decimals shown as %; False: basis points.
    """
    values = values.dropna()
    if len(values) <= MIN_HISTOGRAM:
        return go.Figure(), {"display": "none"}
    figure = go.Figure(go.Histogram(x=values, nbinsx=20, name="Securities"))
    if median is not None:
        figure.add_vline(x=median, line_dash="dash", annotation_text="median")
    figure.update_layout(title=title, xaxis_title=value_label,
                         yaxis_title="Number of securities",
                         xaxis_tickformat=".0%" if percent else None,
                         showlegend=False, hovermode="closest")
    return figure, {}


def horizons_table(summary, formatter=pct):
    """Table "performance over different periods": one row per horizon with the mean,
    median, best and worst value across the securities (overview.horizon_summary)."""
    rows = [[label, str(int(row["count"])), signed(row["mean"], formatter),
             signed(row["median"], formatter), signed(row["max"], formatter),
             signed(row["min"], formatter)] for label, row in summary.iterrows()]
    titles = {"Securities": "Securities with enough history for the horizon",
              "Best": "Highest value among the securities", "Worst": "Lowest value"}
    return html.Div([
        html.H4("Performance over different periods (across the securities)"),
        grid_table(["Horizon", "Securities", "Mean", "Median", "Best", "Worst"], rows, titles),
    ])


def markets_table(table, columns, current, names):
    """Table "comparison with the other markets": one row per market.

    columns: list of (heading, column of `table`, formatter, signed?) tuples.
    current: code of the market of the page (marked in the table).
    """
    rows = []
    for market, row in table.iterrows():
        label = f"{names.get(market, market)} ({market})"
        if market == current:
            label = html.B(label + " - this market")
        cells = [label, str(int(row["count"]))]
        for _heading, column, formatter, with_tone in columns:
            cells.append(signed(row[column], formatter) if with_tone else formatter(row[column]))
        rows.append(cells)
    return html.Div([
        html.H4("Comparison with the other markets (same period)"),
        grid_table(["Market", "Securities", *[c[0] for c in columns]], rows),
    ])


def other_markets(service, asset_class):
    """{code: name} of all the markets of an asset class (for the comparison)."""
    return {e["code"]: e["name"] for e in service.repo.get_exchanges(asset_class=asset_class)}


def price_stats_content(service, exchange_code, asset_class, start, end, keep=None):
    """Market statistics of the PRICES of a market (% returns), as equity's "Whole market":
    (message, kpis, distribution chart, chart style, horizons table, markets table).

    stats.market_stats() gives the numbers across the securities; keep(symbol) chooses
    the columns (e.g. only the bond ETFs of a fixed income market; None = all).
    """
    def chosen(prices):
        if keep is None or prices.empty:
            return prices
        return prices[[c for c in prices.columns if keep(c)]]

    history = chosen(read_market_prices(service, exchange_code))
    if history.empty:
        return no_stats("No prices in the database for this market: no statistics.")
    table, summary = market_stats(between(history, start, end))
    if summary["count"] == 0:
        return no_stats("No prices in the selected period: no statistics.")

    kpis = [
        kpi_card("Securities", str(summary["count"])),
        kpi_card("Mean return", pct(summary["mean_return"]), tone_of(summary["mean_return"])),
        kpi_card("Median return", pct(summary["median_return"]),
                 tone_of(summary["median_return"])),
        kpi_card("Std of returns", pct(summary["std_return"])),
        kpi_card(f"Best: {summary['best']}", pct(summary["best_return"]),
                 tone_of(summary["best_return"])),
        kpi_card(f"Worst: {summary['worst']}", pct(summary["worst_return"]),
                 tone_of(summary["worst_return"])),
        kpi_card("Mean volatility (ann.)", pct(summary["mean_volatility"])),
    ]
    numbers = overview.market_overview(history, start, end)
    figure, chart_style = distribution_chart(
        table["total_return"], summary["median_return"],
        "Distribution of the returns of the securities in the period", "Return in the period")
    horizons = overview.horizon_summary(
        numbers, {h: overview.HORIZON_COLUMNS[h] for h in STATS_HORIZONS})

    names = other_markets(service, asset_class)
    by_market = {code: between(chosen(read_market_prices(service, code)), start, end)
                 for code in names}
    markets = overview.markets_summary(by_market)
    markets = markets[markets["count"] > 0]          # markets without prices: left out
    columns = [("Mean return", "mean_return", pct, True),
               ("Median return", "median_return", pct, True),
               ("Best", "best_return", pct, True), ("Worst", "worst_return", pct, True),
               ("Mean volatility (ann.)", "mean_volatility", pct, False)]
    return ("", kpis, figure, chart_style, horizons_table(horizons),
            markets_table(markets, columns, exchange_code, names))


def register_price_stats_callbacks(app, service, prefix, name, asset_class, keep=None):
    """Callback of a price statistics block (ids `name`-...), on market and period."""
    @app.callback(
        *stats_outputs(name),
        Input(f"{prefix}-exchange", "data"),
        Input(f"{prefix}-dates", "start_date"), Input(f"{prefix}-dates", "end_date"),
    )
    def update_stats(exchange_code, start, end):
        return price_stats_content(service, exchange_code, asset_class, start, end, keep)
