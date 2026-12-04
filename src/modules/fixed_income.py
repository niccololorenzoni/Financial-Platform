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
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, no_update

from src.analytics import dividends as dividend_analytics
from src.analytics import rates, returns
from src.export import export_filename, overview_frame, to_csv_bytes, yields_frame
from src.modules import Module
from src.modules._common import instrument_options, no_instruments
from src.analytics import overview
from src.modules._price_view import (STATS_HORIZONS, best_first, distribution_chart,
                                     download_button, horizons_table, market_instruments,
                                     markets_table,
                                     money, no_prices_message, no_stats, other_markets,
                                     price_view_blocks, price_view_content,
                                     read_market_prices, read_prices,
                                     register_detail_download, register_period_callbacks,
                                     register_price_stats_callbacks, security_label,
                                     signed_pct, split_controls, stats_blocks,
                                     stats_outputs)
from src.ui.components import fmt, grid_table, key_value_table, kpi_card, pct

PREFIX = "fi"
HIDDEN = {"display": "none"}
SHOWN = {}
MIN_CURVE_POINTS = 3          # fewer maturities than this: no yield curve
# maturity of the yield symbols: symbol -> (label, years). Yahoo Finance symbols.
YIELD_MATURITIES = {
    "^IRX": ("3M", 0.25),     # 13-week Treasury bill
    "^FVX": ("5Y", 5),
    "^TNX": ("10Y", 10),
    "^TYX": ("30Y", 30),
}


# ------------------------------------------------------------------ small helpers
def bp(value):
    """Basis points with their sign, e.g. '+12.5 bp' ('n/a' if missing)."""
    if value is None or value != value:       # None or NaN
        return "n/a"
    return f"{value:+.1f} bp"


def bp_size(value):
    """Basis points without sign, for sizes such as a volatility, e.g. '46.6 bp'."""
    return fmt(value, 1, 1, " bp")


def maturity_years(symbol):
    """Years to maturity of a yield symbol (unknown symbols: 1000, i.e. last)."""
    return YIELD_MATURITIES.get(symbol.upper(), ("", 1000))[1]


def is_bond_etf(symbol):
    """True for a bond ETF (any symbol that is not a "^" yield)."""
    return not rates.is_yield(symbol)


def level(value):
    """A yield level in percent, e.g. '4.250%' ('n/a' if missing)."""
    return fmt(value, 3, 1, "%")


def market_yields(service, exchange_code):
    """Yield instruments ("^" symbols) of a market."""
    return [i for i in service.repo.get_instruments(exchange_code=exchange_code)
            if rates.is_yield(i["symbol"])]


def market_bond_etfs(service, exchange_code):
    """Bond ETFs (any symbol not starting with "^") of a market."""
    return [i for i in service.repo.get_instruments(exchange_code=exchange_code)
            if not rates.is_yield(i["symbol"])]


def no_market_prices(kind):
    """Short message shown instead of an empty overview table."""
    return html.P(f"No {kind} prices in the database for this market in the selected "
                  f"period. Load them with 'py manage.py update --asset-class fixed_income'.",
                  className="error")


# ------------------------------------------------------------------------- layout
def layout(exchange, service):
    """Page of one fixed income market."""
    options = instrument_options(service, exchange["code"])
    if not options:
        return no_instruments(exchange)
    # CSV of the two market tables next to the dates, as the equity download button.
    # Two buttons, not one: yields (bp) and bond ETFs (%) have different units.
    buttons = []
    if market_yields(service, exchange["code"]):
        buttons.append(download_button(f"{PREFIX}-yields-download", "Yields CSV"))
    if market_bond_etfs(service, exchange["code"]):
        buttons.append(download_button(f"{PREFIX}-etfs-download", "Bond ETFs CSV"))
    period_bar, security_bar = split_controls(PREFIX, options, buttons)
    sections = [
        html.H2(exchange["name"]),
        html.P("Yields (symbols starting with ^) are levels in %: their changes are shown "
               "in basis points (1 bp = 0.01%). Bond ETFs are prices, analysed like any "
               "other price. Move the mouse over a name to read what it means.",
               className="hint"),
        period_bar,                 # drives the overview AND the detail view
        overview_blocks(service, exchange),

        html.H3("Single security"),
        security_bar,
        *price_view_blocks(PREFIX),
        html.Div([
            html.H3("Income"),
            html.P("Distributions (dividends) of the bond ETF, saved in the database.",
                   className="hint"),
            html.Div(id=f"{PREFIX}-income"),
        ], id=f"{PREFIX}-income-section", style=HIDDEN),
    ]
    return html.Div(sections, className="panel")


def overview_blocks(service, exchange):
    """Components of the overview of the market (filled by the overview callbacks).

    The yield blocks exist only when the market has yields, the bond ETF block only
    when it has bond ETFs (each block has its own callback, so a missing block is fine).
    """
    blocks = [
        html.H3("Market overview"),
        html.P("All the yields and bond ETFs of the market. The tables follow the period "
               "chosen in the \"Period\" selector above.", className="hint"),
        # the callbacks are shared by all the markets: the page tells them which one
        dcc.Store(id=f"{PREFIX}-exchange", data=exchange["code"]),
    ]
    if market_yields(service, exchange["code"]):
        blocks.append(html.Div([
            html.H4("Yield curve"),
            html.P("Latest yield of every maturity available in the database "
                   "(it does not depend on the selected period).", className="hint"),
            html.Div(id=f"{PREFIX}-curve-message", className="error"),
            html.Div(id=f"{PREFIX}-curve-kpis", className="kpi-row"),
            html.Div(dcc.Graph(id=f"{PREFIX}-curve-chart"), id=f"{PREFIX}-curve-box",
                     style=HIDDEN),
            html.H4("Yields"),
            html.Div(id=f"{PREFIX}-ov-yields"),
            stats_blocks(f"{PREFIX}-yield-stats", "Yield statistics (basis points)",
                         "Changes of the yields over the selected period, ALWAYS in basis "
                         "points (1 bp = 0.01%): average, median, dispersion, largest rise "
                         "and fall, their distribution, several horizons and the other "
                         "markets with yields."),
        ]))
    if market_bond_etfs(service, exchange["code"]):
        blocks.append(html.Div([
            html.H4("Bond ETFs"),
            html.Div(id=f"{PREFIX}-ov-etfs"),
            stats_blocks(f"{PREFIX}-etf-stats", "Bond ETF statistics (% returns)",
                         "Returns of the bond ETFs over the selected period: average, "
                         "median, dispersion, best and worst, their distribution, several "
                         "horizons and the bond ETFs of the other fixed income markets."),
        ]))
    return html.Div(blocks)


# ----------------------------------------------------------------- yield content
def yield_content(instrument, data, frequency):
    """(message, kpis, chart) of a yield: levels in %, changes in basis points."""
    levels = data["close"].dropna() if data is not None and not data.empty else None
    if levels is None or len(levels) < 2:
        return no_prices_message(instrument), [], go.Figure()
    kpis = [
        kpi_card("Current yield", level(levels.iloc[-1])),
        kpi_card("Change 1 month", bp(rates.yield_change_bp(levels, days=30))),
        kpi_card("Change in the period", bp(rates.yield_change_bp(levels))),
        kpi_card("Period low", level(levels.min())),
        kpi_card("Period high", level(levels.max())),
    ]
    shown = returns.resample_prices(levels, frequency).dropna()
    figure = go.Figure(go.Scatter(x=shown.index, y=shown, name="Yield", mode="lines",
                                  hovertemplate="Yield: %{y:.3f}%<extra></extra>"))
    figure.update_xaxes(hoverformat="%Y-%m-%d")
    figure.update_layout(title=f"{instrument['name'] or instrument['symbol']} - "
                               f"{instrument['symbol']}",
                         yaxis_title="Yield (%)", showlegend=False)
    return "", kpis, figure


# ---------------------------------------------------------------- bond ETF income
def income_content(service, instrument):
    """Dividend yield and distributions of a bond ETF.

    Read ONLY from the database (auto_update=False), like equity data: they are
    downloaded by `manage.py update --asset-class fixed_income`.
    """
    symbol, exchange_code = instrument["symbol"], instrument["exchange_code"]
    fundamentals = service.get_fundamentals(symbol, exchange_code, auto_update=False) or {}
    paid = service.get_dividends(symbol, exchange_code, auto_update=False)
    rows = [("Dividend yield", fmt(fundamentals.get("dividend_yield"), 2, 1, "%"))]
    if paid.empty:
        return html.Div([key_value_table(rows),
                         html.P("No distributions in the database for this ETF.",
                                className="hint")])

    currency = instrument.get("currency")
    prices = returns.pick_price(service.get_prices(symbol, exchange_code, auto_update=False))
    # measured up to the last date with prices in the database (not today)
    summary = dividend_analytics.dividend_summary(
        paid["amount"],
        price=prices.iloc[-1] if not prices.empty else None,
        as_of=prices.index[-1] if not prices.empty else None)
    payments = (f"{summary['payments']} ({summary['frequency']})"
                if summary["frequency"] else str(summary["payments"]))
    rows += [
        ("Last distribution",
         f"{money(summary['last_amount'], currency)} ({summary['last_date'].date()})"),
        ("Distributions in the last 12 months", money(summary["trailing_total"], currency)),
        ("Payments in the last 12 months", payments),
        ("Trailing 12-month yield", pct(summary["trailing_yield"])),
    ]
    return key_value_table(rows)


# -------------------------------------------------------------------- yield curve
def curve_content(service, exchange_code):
    """(message, kpis, chart) of the yield curve of a market."""
    empty = go.Figure()
    points = []
    for instrument in market_yields(service, exchange_code):
        maturity = YIELD_MATURITIES.get(instrument["symbol"].upper())
        if maturity is None:          # unknown maturity: it cannot be placed on the curve
            continue
        data = service.get_prices(instrument["symbol"], exchange_code, auto_update=False)
        # an empty series is fine: curve_snapshot leaves it out
        points.append((maturity[0], maturity[1], data["close"]))
    snapshot = rates.curve_snapshot(points)
    if len(snapshot) < MIN_CURVE_POINTS:
        return (f"The yield curve needs at least {MIN_CURVE_POINTS} maturities with data "
                f"in the database (found {len(snapshot)})."), [], empty

    by_label = dict(zip(snapshot["maturity"], snapshot["yield"]))
    spread = rates.spread_bp(by_label.get("10Y"), by_label.get("3M"))
    shape = "n/a" if spread is None else ("Inverted" if spread < 0 else "Normal (upward)")
    kpis = [kpi_card("Spread 10Y - 3M", bp(spread)), kpi_card("Curve shape", shape)]

    figure = go.Figure(go.Scatter(
        x=snapshot["years"], y=snapshot["yield"], mode="lines+markers",
        text=snapshot["maturity"], name="Yield",
        hovertemplate="%{text}: %{y:.3f}%<extra></extra>"))
    figure.update_xaxes(title_text="Maturity", tickvals=list(snapshot["years"]),
                        ticktext=list(snapshot["maturity"]))
    figure.update_layout(title="Yield curve (latest values)", yaxis_title="Yield (%)",
                         showlegend=False, hovermode="closest")
    return "", kpis, figure


# ------------------------------------------------------------- overview tables
def yield_numbers(service, exchange_code, start, end):
    """(yields table or None without data, instruments) of a market: used by the page
    AND the CSV, so the two always show the same numbers."""
    levels = read_market_prices(service, exchange_code)
    levels = levels[[c for c in levels.columns if rates.is_yield(c)]]
    table = None
    if not levels.empty:     # shortest maturity first: 3M, 5Y, 10Y, 30Y (CSV too)
        table = rates.yield_table(levels, start, end)
        table = table.loc[sorted(table.index, key=maturity_years)]
    return table, market_instruments(service, exchange_code)


def etf_numbers(service, exchange_code, start, end):
    """(bond ETF table or None without data, instruments) of a market, for the page AND
    the CSV. Columns of market_overview plus dividend_yield_pct (already in %).

    The dividend yield is read from the database only (no download here: it is
    downloaded when the ETF is opened in the detail view below).
    """
    prices = read_market_prices(service, exchange_code)
    prices = prices[[c for c in prices.columns if not rates.is_yield(c)]]
    instruments = market_instruments(service, exchange_code)
    if prices.empty:
        return None, instruments
    # best period return first (the CSV keeps the same order)
    numbers = best_first(overview.market_overview(prices, start, end))
    numbers["dividend_yield_pct"] = [
        (service.get_fundamentals(symbol, exchange_code, auto_update=False) or {})
        .get("dividend_yield") for symbol in numbers.index]
    return numbers, instruments


def yields_overview(service, exchange_code, start, end):
    """Table of the yields of a market: level in % and changes in BASIS POINTS only."""
    table, instruments = yield_numbers(service, exchange_code, start, end)
    if table is None:
        return no_market_prices("yield")
    rows = []
    for symbol, row in table.iterrows():
        maturity = YIELD_MATURITIES.get(symbol.upper(), ("", None))[0]
        date_text = "n/a" if pd.isna(row["date"]) else f"{row['date']:%Y-%m-%d}"
        rows.append([security_label(instruments.get(symbol), symbol), maturity,
                     level(row["current"]), date_text,
                     bp(row["change_1m_bp"]), bp(row["change_period_bp"])])
    titles = {"Current yield": "Last yield level of the selected period, in %",
              "Change 1 month": "Change over the last month, in basis points (1 bp = 0.01%)",
              "Change in the period": "Change over the selected period, in basis points"}
    return grid_table(["Yield", "Maturity", "Current yield", "Date", "Change 1 month",
                       "Change in the period"], rows, titles)


def yield_stats_content(service, exchange_code, start, end):
    """Market statistics of the YIELDS of a market, in basis points (never % returns):
    (message, kpis, distribution chart, chart style, horizons table, markets table)."""
    table, _instruments = yield_numbers(service, exchange_code, start, end)
    if table is None:
        return no_stats("No yields in the database for this market: no statistics.")
    stats = rates.yield_stats(table)
    if stats["count"] == 0:
        return no_stats("No yield values in the selected period: no statistics.")

    kpis = [
        kpi_card("Yields", str(stats["count"])),
        kpi_card("Mean change", bp(stats["mean_change_bp"])),
        kpi_card("Median change", bp(stats["median_change_bp"])),
        kpi_card("Std of changes", bp_size(stats["std_change_bp"])),
        kpi_card(f"Largest rise: {stats['largest_rise']}", bp(stats["largest_rise_bp"])),
        kpi_card(f"Largest fall: {stats['largest_fall']}", bp(stats["largest_fall_bp"])),
        kpi_card("Mean volatility (bp, ann.)", bp_size(stats["mean_volatility_bp"])),
        kpi_card("Mean level", level(stats["mean_level"])),
    ]
    # histogram of the changes in bp: shown only for markets with many yields
    figure, chart_style = distribution_chart(
        table["change_period_bp"].astype(float), stats["median_change_bp"],
        "Distribution of the yield changes in the period", "Change in the period (bp)",
        percent=False)
    horizons = overview.horizon_summary(
        table, {h: rates.CHANGE_COLUMNS[h][0] for h in STATS_HORIZONS})

    names = other_markets(service, "fixed_income")
    by_market = {}
    for code in names:
        levels = read_market_prices(service, code)
        levels = levels[[c for c in levels.columns if rates.is_yield(c)]]
        if not levels.empty:                     # markets without yields: left out
            by_market[code] = levels
    markets = rates.yield_markets_summary(by_market, start, end)
    markets = markets[markets["count"] > 0]
    columns = [("Mean level", "mean_level", level, False),
               ("Mean change", "mean_change_bp", bp, True),
               ("Median change", "median_change_bp", bp, True),
               ("Mean volatility (bp, ann.)", "mean_volatility_bp", bp_size, False)]
    return ("", kpis, figure, chart_style, horizons_table(horizons, bp),
            markets_table(markets, columns, exchange_code, names))


def bond_etfs_overview(service, exchange_code, start, end):
    """Table of the bond ETFs of a market: price, period return, volatility, dividend yield."""
    numbers, instruments = etf_numbers(service, exchange_code, start, end)
    if numbers is None:
        return no_market_prices("bond ETF")
    rows = []
    for symbol, row in numbers.iterrows():
        instrument = instruments.get(symbol)
        currency = instrument.get("currency") if instrument else None
        rows.append([security_label(instrument, symbol),
                     money(row["last_price"], currency),
                     signed_pct(row["return_period"]),
                     pct(row["volatility"]),
                     fmt(row["dividend_yield_pct"], 2, 1, "%")])
    titles = {"Return (period)": "Return of the price over the selected period",
              "Volatility (ann.)": "Annualised standard deviation of daily returns",
              "Dividend yield": "Yearly distributions as a % of the price (n/a until the "
                                "ETF has been opened once in the detail view)"}
    return grid_table(["Bond ETF", "Last price", "Return (period)", "Volatility (ann.)",
                       "Dividend yield"], rows, titles)


# ---------------------------------------------------------------------- callbacks
def register_callbacks(app, service):
    """Callbacks of the page: period, overview (yield curve, yields, bond ETFs), main
    view (yield or bond ETF) and the CSV downloads (no comparison section)."""
    register_period_callbacks(app, service, PREFIX)
    register_detail_download(app, service, PREFIX)
    # market statistics: bond ETFs in % (shared code), yields in basis points (below)
    register_price_stats_callbacks(app, service, PREFIX, f"{PREFIX}-etf-stats",
                                   "fixed_income", keep=is_bond_etf)

    @app.callback(
        *stats_outputs(f"{PREFIX}-yield-stats"),
        Input(f"{PREFIX}-exchange", "data"),
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),
    )
    def update_yield_stats(exchange_code, start, end):
        return yield_stats_content(service, exchange_code, start, end)

    @app.callback(
        Output(f"{PREFIX}-message", "children"),
        Output(f"{PREFIX}-kpis", "children"),
        Output(f"{PREFIX}-chart", "figure"),
        Output(f"{PREFIX}-risk-chart", "figure"),
        Output(f"{PREFIX}-risk-section", "style"),
        Output(f"{PREFIX}-income", "children"),
        Output(f"{PREFIX}-income-section", "style"),
        Input(f"{PREFIX}-instrument", "value"),
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),
        Input(f"{PREFIX}-freq", "value"),
    )
    def update(instrument_id, start, end, frequency):
        instrument, data = read_prices(service, instrument_id, start, end)
        if instrument is None:
            return "Security not found.", [], go.Figure(), go.Figure(), HIDDEN, None, HIDDEN
        if rates.is_yield(instrument["symbol"]):
            # a yield has no drawdown / volatility of returns and no income: hidden
            message, kpis, chart = yield_content(instrument, data, frequency)
            return message, kpis, chart, go.Figure(), HIDDEN, None, HIDDEN
        message, kpis, chart, risk_chart = price_view_content(instrument, data, frequency)
        if message:   # no prices: show only the message
            return message, kpis, chart, risk_chart, HIDDEN, None, HIDDEN
        return message, kpis, chart, risk_chart, SHOWN, income_content(service, instrument), \
            SHOWN

    @app.callback(
        Output(f"{PREFIX}-curve-message", "children"),
        Output(f"{PREFIX}-curve-kpis", "children"),
        Output(f"{PREFIX}-curve-chart", "figure"),
        Output(f"{PREFIX}-curve-box", "style"),
        Input(f"{PREFIX}-exchange", "data"),
    )
    def update_curve(exchange_code):
        message, kpis, chart = curve_content(service, exchange_code)
        # no curve: only the message, not an empty chart
        return message, kpis, chart, HIDDEN if message else SHOWN

    @app.callback(
        Output(f"{PREFIX}-ov-yields", "children"),
        Input(f"{PREFIX}-exchange", "data"),
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),
    )
    def update_yields_overview(exchange_code, start, end):
        return yields_overview(service, exchange_code, start, end)

    @app.callback(
        Output(f"{PREFIX}-ov-etfs", "children"),
        Input(f"{PREFIX}-exchange", "data"),
        Input(f"{PREFIX}-dates", "start_date"), Input(f"{PREFIX}-dates", "end_date"),
    )
    def update_etfs_overview(exchange_code, start, end):
        return bond_etfs_overview(service, exchange_code, start, end)

    # CSV of the yields table: levels in % and changes in BASIS POINTS (as the page)
    @app.callback(
        Output(f"{PREFIX}-yields-download", "data"),
        Input(f"{PREFIX}-yields-download-btn", "n_clicks"),
        State(f"{PREFIX}-exchange", "data"),
        State(f"{PREFIX}-dates", "start_date"), State(f"{PREFIX}-dates", "end_date"),
        prevent_initial_call=True,
    )
    def download_yields(_clicks, exchange_code, start, end):
        if not start or not end:
            return no_update
        table, instruments = yield_numbers(service, exchange_code, start, end)
        if table is None or table.empty:
            return no_update
        names = {symbol: i["name"] or symbol for symbol, i in instruments.items()}
        maturities = {symbol: YIELD_MATURITIES.get(symbol.upper(), ("", None))[0]
                      for symbol in table.index}
        frame = yields_frame(table, exchange_code, start, end, names, maturities)
        return dcc.send_bytes(to_csv_bytes(frame),
                              export_filename(f"{exchange_code}_yields", start, end))

    # CSV of the bond ETF table: the columns shown on the page, for the selected period
    @app.callback(
        Output(f"{PREFIX}-etfs-download", "data"),
        Input(f"{PREFIX}-etfs-download-btn", "n_clicks"),
        State(f"{PREFIX}-exchange", "data"),
        State(f"{PREFIX}-dates", "start_date"), State(f"{PREFIX}-dates", "end_date"),
        prevent_initial_call=True,
    )
    def download_etfs(_clicks, exchange_code, start, end):
        if not start or not end:
            return no_update
        numbers, instruments = etf_numbers(service, exchange_code, start, end)
        if numbers is None or numbers.empty:
            return no_update
        # the columns of the table plus the horizons used by the statistics block
        shown = numbers[["last_price", "return_1m", "return_3m", "return_6m", "return_1y",
                         "return_period", "volatility", "dividend_yield_pct"]]
        names = {symbol: i["name"] or symbol for symbol, i in instruments.items()}
        currencies = {symbol: i["currency"] or "" for symbol, i in instruments.items()}
        frame = overview_frame(shown, exchange_code, start, end, names, currencies)
        return dcc.send_bytes(to_csv_bytes(frame),
                              export_filename(f"{exchange_code}_bond_etfs", start, end))


MODULE = Module(id="fixed_income", title="Fixed income", layout=layout,
                register_callbacks=register_callbacks)
