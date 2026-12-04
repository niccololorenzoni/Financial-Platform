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
from typing import Any, Optional

import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

from src.analytics import dividends as dividend_analytics   # "dividends" is also a callback name
from src.analytics import performance, periods, returns, risk
from src.analytics.periods import PRESETS, clamp_range, period_bounds
from src.analytics.stats import market_stats, summary_stats
from src.config import FREQUENCIES, RISK_FREE
from src.export import export_filename, market_frame, security_frame, to_csv_bytes
from src.modules import Module
from src.modules._common import price_figure
from src.modules._compare import compare_layout, register_compare_callbacks
from src.ui.components import fmt, grid_table, key_value_table, kpi_card, pct, tone_of

WHOLE_MARKET = "ALL"            # value of the "Whole market" option of the security menu
DEFAULT_PRESET = "1 year"
CHARTS = {"price": "Prices", "cumulative": "Cumulative return %", "log": "Log return"}
HIDDEN = {"display": "none"}


# ------------------------------------------------------------ reading the database
def _instrument(service, value) -> Optional[dict]:
    """Selected security, or None for "Whole market" / empty selection."""
    if value in (None, WHOLE_MARKET):
        return None
    return service.repo.get_instrument_by_id(int(value))


def _prices(service, instrument: dict, start: Any = None, end: Any = None) -> pd.DataFrame:
    """Daily prices of a security from the database (the provider is never called)."""
    return service.get_prices(instrument["symbol"], instrument["exchange_code"],
                              start=start, end=end, auto_update=False)


def _market_prices(service, market: str, start: Any = None, end: Any = None) -> pd.DataFrame:
    """Wide table (date x symbol) of the securities of a market, benchmark excluded."""
    close = service.get_market_prices(market, start, end, "close")
    if close.empty:
        return close
    return returns.prefer_adjusted(service.get_market_prices(market, start, end, "adj_close"),
                                   close)


def _benchmark(service, market: str, start: Any, end: Any) -> tuple[Optional[dict], pd.Series]:
    """(benchmark index of the market or None, its prices in the period)."""
    bench = service.repo.get_benchmark(market) if market else None
    if bench is None:
        return None, pd.Series(dtype=float)
    return bench, returns.pick_price(_prices(service, bench, start, end))


def _date_range(service, market: str, value) -> tuple[Any, Any]:
    """(first, last) date with prices for the selection, or (None, None) without data."""
    instrument = _instrument(service, value)
    if instrument is not None:
        index = returns.pick_price(_prices(service, instrument)).index
    elif market:
        index = service.get_market_prices(market).index
    else:
        index = pd.DatetimeIndex([])
    return (index.min(), index.max()) if len(index) else (None, None)


def _iso(date: Any) -> Optional[str]:
    return None if date is None else pd.Timestamp(date).strftime("%Y-%m-%d")


def _money(value: Any, currency: Optional[str]) -> str:
    """Absolute value with its currency (London prices are in pence: 'GBp')."""
    text = fmt(value)
    return text if text == "n/a" or not currency else f"{text} {currency}"


# ----------------------------------------------------------------------- layout
def market_options(service) -> list[dict]:
    """Equity markets, with the benchmark index in the label when it exists."""
    options = []
    for exchange in service.repo.get_exchanges(asset_class="equity"):
        bench = service.repo.get_benchmark(exchange["code"])
        label = f"{exchange['name']} ({exchange['code']})"
        if bench:
            label += f" - benchmark: {bench['name']}"
        options.append({"label": label, "value": exchange["code"]})
    return options


def security_options(service, market: str) -> list[dict]:
    """'Whole market' first, then the securities of the market (benchmark excluded)."""
    return [{"label": "Whole market", "value": WHOLE_MARKET}] + [
        {"label": f"{i['name'] or i['symbol']} ({i['symbol']})", "value": i["id"]}
        for i in service.repo.get_instruments(exchange_code=market)]


def layout(exchange, service):
    market = exchange["code"]
    return html.Div([
        html.H2("Equity markets"),
        html.P("Choose a market (with its benchmark index) and a security, or the whole "
               "market. Move the mouse over a name to read what it means.", className="hint"),

        # selection bar: market -> security, download
        html.Div([
            html.Div([
                html.Label("Index / Market", className="field-label"),
                dcc.Dropdown(id="eq-market", options=market_options(service), value=market,
                             clearable=False),
            ], className="control control-wide"),
            html.Div([
                html.Label("Security", className="field-label"),
                dcc.Dropdown(id="eq-instrument", options=security_options(service, market),
                             value=WHOLE_MARKET, clearable=False,
                             placeholder="Search a security..."),
            ], className="control control-wide"),
            html.Div([
                html.Button("Download CSV", id="eq-download-btn", className="download-btn"),
                dcc.Download(id="eq-download"),
            ], className="control"),
        ], className="controls"),

        # period: preset buttons on the left, custom dates on the right
        html.Div([
            html.Div([
                html.Label("Period", className="field-label"),
                html.Div([html.Button(p, id={"type": "eq-preset", "index": p}, n_clicks=0,
                                      className="period-btn") for p in PRESETS],
                         className="period-buttons"),
            ], className="control"),
            html.Div([
                html.Label("Custom period", className="field-label"),
                dcc.DatePickerRange(id="eq-dates", display_format="YYYY-MM-DD",
                                    start_date_placeholder_text="From",
                                    end_date_placeholder_text="To",
                                    minimum_nights=0, updatemode="bothdates"),
            ], className="control"),
            dcc.Store(id="eq-preset", data=DEFAULT_PRESET),
        ], className="controls period-row"),

        # benchmark index of the market (only for "Whole market", hidden when the
        # market has no benchmark with prices): same key numbers and price chart as a
        # single security. It has its own frequency selector, because the one of the
        # security chart is hidden for "Whole market".
        html.Div([
            html.H3(id="eq-index-title"),
            html.Div(id="eq-index-kpis", className="kpi-row"),
            html.Div([
                html.Span("Prices chart frequency", className="field-label inline-label"),
                dcc.RadioItems(id="eq-index-freq", value="D", inline=True, className="choice",
                               options=[{"label": k, "value": v} for k, v in FREQUENCIES.items()]),
            ], className="inline-control"),
            dcc.Graph(id="eq-index-chart"),
        ], id="eq-index-section", style=HIDDEN),

        html.Div(id="eq-message", className="error"),
        html.Div(id="eq-kpis", className="kpi-row"),

        # chart selector (one chart at a time, same space)
        html.Div([
            dcc.RadioItems(id="eq-chart-type", value="price", inline=True, className="choice",
                           options=[{"label": v, "value": k} for k, v in CHARTS.items()]),
            dcc.Checklist(id="eq-benchmark", value=[], inline=True, className="choice",
                          options=[{"label": "Compare with the benchmark", "value": "on"}]),
            html.Div([
                html.Span("Prices chart frequency", className="field-label inline-label"),
                dcc.RadioItems(id="eq-freq", value="D", inline=True, className="choice",
                               options=[{"label": k, "value": v} for k, v in FREQUENCIES.items()]),
            ], className="inline-control"),
        ], id="eq-chart-controls", className="chart-controls"),
        dcc.Graph(id="eq-chart"),
        html.Div(id="eq-market-table"),

        # details of one security (hidden for "Whole market")
        html.Div([
            html.H3("Performance"),
            html.Div(id="eq-performance"),
            
            html.H3("Financial indicators"),
            html.Div(id="eq-indicators"),
            html.H3("Dividends"),
            html.Div(id="eq-dividends-summary"),
            dcc.Graph(id="eq-dividends-chart"),
            compare_layout("eq", service, exchange),
        ], id="eq-details"),
    ], className="panel")


# ------------------------------------------------------------------ page content
def _security_view(service, value, start, end, market: str) -> dict:
    """Everything shown for one security in the period (used by the page AND the CSV)."""
    instrument = _instrument(service, value)
    data = _prices(service, instrument, start, end) if instrument and start else pd.DataFrame()
    bench, bench_prices = _benchmark(service, market, start, end)
    return {"instrument": instrument, "data": data, "prices": returns.pick_price(data),
            "benchmark": bench, "benchmark_prices": bench_prices}


def _security_figure(view: dict, chart: str, frequency: str, with_benchmark: bool) -> go.Figure:
    instrument, prices = view["instrument"], view["prices"]
    title = f"{instrument['name'] or instrument['symbol']} - {instrument['symbol']}"
    if chart == "cumulative":
        # C_t = P_t / P_0 - 1: change from the first day of the period (starts at 0)
        figure = go.Figure(go.Scatter(x=prices.index, y=returns.rebased_return(prices),
                                      name=instrument["symbol"]))
        if with_benchmark:
            bench, bench_prices = view["benchmark"], view["benchmark_prices"]
            bench_prices = bench_prices[bench_prices.index >= prices.index[0]]
            if bench is None or bench_prices.empty:
                title += "  (benchmark: n/a)"
            else:  # rebased on the same first day: both lines start at 0%
                figure.add_scatter(x=bench_prices.index,
                                   y=returns.rebased_return(bench_prices),
                                   name=f"{bench['name']} ({bench['symbol']})")
        figure.update_layout(title=f"{title} - cumulative return", yaxis_title="Return",
                             yaxis_tickformat=".1%", showlegend=True)
        return figure
    if chart == "log":
        # r_t = ln(P_t / P_{t-1}): daily log return (prices <= 0 or missing are skipped)
        log_r = returns.log_returns(prices)          # no value on the first day
        figure = go.Figure(go.Scatter(x=log_r.index, y=log_r, name="Log return", mode="lines"))
        figure.update_layout(title=f"{title} - daily log return",
                             yaxis_title="ln(P_t / P_t-1)", showlegend=False)
        return figure
    bars = view["data"].loc[prices.index].copy()
    bars["close"] = prices                       # adj_close when available, else close
    currency = instrument.get("currency")
    return price_figure(returns.resample_ohlcv(bars, frequency), title,
                        f"Price ({currency})" if currency else "Price",
                        show_missing_volume=True)


def _security_kpis(prices: pd.Series, currency: Optional[str]) -> list:
    stats = summary_stats(prices)
    daily = returns.simple_returns(prices)
    return [
        kpi_card("Last price", _money(stats["last"], currency)),
        kpi_card("Return", pct(stats["total_return"]), tone_of(stats["total_return"])),
        kpi_card("Volatility (ann.)", pct(stats["volatility"])),
        kpi_card("Period high", _money(stats["high"], currency)),
        kpi_card("Period low", _money(stats["low"], currency)),
        kpi_card("Max drawdown", pct(risk.max_drawdown(prices)), "negative"),
        kpi_card("Sharpe", fmt(performance.sharpe_ratio(daily, RISK_FREE))),
    ]


def _market_view(service, market: str, start, end) -> dict:
    """Statistics of the whole market in the period (used by the page AND the CSV)."""
    instruments = service.repo.get_instruments(exchange_code=market)
    names = {i["symbol"]: i["name"] or i["symbol"] for i in instruments}
    currencies = {i["symbol"]: i["currency"] or "" for i in instruments}
    wide = _market_prices(service, market, start, end) if start else pd.DataFrame()
    if not wide.empty:  # every security of the market, also those without prices (n/a)
        wide = wide.reindex(columns=list(dict.fromkeys([*wide.columns, *names])))
    table, summary = market_stats(wide)
    bench, bench_prices = _benchmark(service, market, start, end)
    return {"table": table, "summary": summary, "names": names, "currencies": currencies,
            "benchmark": bench, "benchmark_stats": summary_stats(bench_prices)}


def _market_content(view: dict, start, end) -> tuple[list, go.Figure, Any]:
    summary, table, bench = view["summary"], view["table"], view["benchmark"]
    bench_return = view["benchmark_stats"]["total_return"]
    kpis = [
        kpi_card("Securities", str(summary["count"])),
        kpi_card("Mean return", pct(summary["mean_return"]), tone_of(summary["mean_return"])),
        kpi_card("Median return", pct(summary["median_return"]),
                 tone_of(summary["median_return"])),
        kpi_card("Mean volatility (ann.)", pct(summary["mean_volatility"])),
        kpi_card(f"Benchmark {bench['symbol']}" if bench else "Benchmark",
                 pct(bench_return), tone_of(bench_return)),
    ]
    valid = table.dropna(subset=["total_return"])
    figure = go.Figure(go.Histogram(x=valid["total_return"], nbinsx=20, name="Securities"))
    if summary["median_return"] is not None:
        figure.add_vline(x=summary["median_return"], line_dash="dash",
                         annotation_text="median")
    if bench_return is not None:
        figure.add_vline(x=bench_return, line_dash="dot", annotation_text="benchmark",
                         annotation_position="bottom right")
    figure.update_layout(
        title=f"Distribution of the returns of the securities, {_iso(start)} - {_iso(end)}",
        xaxis_title="Return in the period", yaxis_title="Number of securities",
        xaxis_tickformat=".0%", showlegend=False, hovermode="closest")
    rows = [[f"{view['names'].get(r.symbol, r.symbol)} ({r.symbol})",
             html.Span(pct(r.total_return), className=tone_of(r.total_return)),
             pct(r.volatility),
             _money(r.last_price, view["currencies"].get(r.symbol))]
            for r in table.itertuples()]
    # number of observations: in the tooltip of the row, not in a column
    row_titles = [f"{r.observations} trading days in the selected period" if r.observations
                  else "No prices in the selected period" for r in table.itertuples()]
    header_titles = {
        "Return": "Total return over the selected period",
        "Volatility (ann.)": "Annualised standard deviation of daily returns",
        "Last price": "Last price of the period, in the currency of the security "
                      "(GBp = pence, not converted)",
    }
    details = html.Div([
        html.H3("Securities of the market"),
        grid_table(["Security", "Return", "Volatility (ann.)", "Last price"], rows,
                   header_titles, row_titles),
    ])
    return kpis, figure, details


# --------------------------------------------------------------------- callbacks
def register_callbacks(app, service):
    register_compare_callbacks(app, service, "eq")
    # another market: open its page (menu, breadcrumb and address stay consistent,
    # the security menu is rebuilt and reset to "Whole market")
    @app.callback(Output("url", "pathname"), Input("eq-market", "value"),
                  prevent_initial_call=True)
    def change_market(market):
        return f"/market/{market}" if market else no_update

    # period: the buttons and the selected security only SET the dates of the picker
    @app.callback(
        Output("eq-dates", "start_date"), Output("eq-dates", "end_date"),
        Output("eq-dates", "min_date_allowed"), Output("eq-dates", "max_date_allowed"),
        Output({"type": "eq-preset", "index": ALL}, "className"),
        Output("eq-preset", "data"),
        Input({"type": "eq-preset", "index": ALL}, "n_clicks"),
        Input("eq-instrument", "value"),
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),
        State("eq-preset", "data"), State("eq-market", "value"),
    )
    def sync_period(_clicks, value, start, end, preset, market):
        first, last = _date_range(service, market, value)
        trigger = ctx.triggered_id
        if isinstance(trigger, dict):        # a preset button
            preset = trigger["index"]
        elif trigger == "eq-dates":          # dates chosen by hand: custom period
            preset = None
        elif preset is None and start is None:
            preset = DEFAULT_PRESET
        if preset:                           # a preset follows the data of the new selection
            start, end = period_bounds(preset, last, first)
        else:                                # custom dates: only corrected (order, limits)
            start, end = clamp_range(start, end, first, last)
        classes = ["period-btn active" if p == preset else "period-btn" for p in PRESETS]
        return _iso(start), _iso(end), _iso(first), _iso(last), classes, preset

    # message, key numbers, chart and tables of the selection
    @app.callback(
        Output("eq-message", "children"), Output("eq-kpis", "children"),
        Output("eq-chart", "figure"), Output("eq-market-table", "children"),
        Output("eq-details", "style"), Output("eq-chart-controls", "style"),
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),
        Input("eq-chart-type", "value"), Input("eq-benchmark", "value"),
        Input("eq-freq", "value"), Input("eq-instrument", "value"),
        State("eq-market", "value"),
    )
    def update(start, end, chart, benchmark, frequency, value, market):
        if value in (None, WHOLE_MARKET):
            if not service.repo.get_instruments(exchange_code=market):
                return ("No securities have been loaded for this market yet. They can be "
                        "added in seed/securities.csv."), [], go.Figure(), None, HIDDEN, HIDDEN
            view = _market_view(service, market, start, end)
            if view["summary"]["count"] == 0:
                return ("No prices available for the securities of this market in the "
                        "selected period."), [], go.Figure(), None, HIDDEN, HIDDEN
            kpis, figure, table = _market_content(view, start, end)
            return "", kpis, figure, table, HIDDEN, HIDDEN

        view = _security_view(service, value, start, end, market)
        instrument, prices = view["instrument"], view["prices"]
        if instrument is None:
            return "Security not found.", [], go.Figure(), None, HIDDEN, {}
        if len(prices) < 2:
            return (f"No price data for {instrument['name']} ({instrument['symbol']}) in the "
                    f"selected period."), [], go.Figure(), None, {}, {}
        figure = _security_figure(view, chart, frequency, "on" in (benchmark or []))
        return "", _security_kpis(prices, instrument.get("currency")), figure, None, {}, {}

    # "Whole market": trend of the benchmark index of the market, drawn with the SAME
    # helpers as a single security (_security_kpis and _security_figure -> price_figure)
    @app.callback(
        Output("eq-index-section", "style"), Output("eq-index-title", "children"),
        Output("eq-index-kpis", "children"), Output("eq-index-chart", "figure"),
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),
        Input("eq-index-freq", "value"), Input("eq-instrument", "value"),
        State("eq-market", "value"),
    )
    def update_index(start, end, frequency, value, market):
        bench = service.repo.get_benchmark(market) if market else None
        # a single security, no benchmark, or dates not set yet: section hidden
        if value not in (None, WHOLE_MARKET) or bench is None or not start:
            return HIDDEN, None, [], go.Figure()
        data = _prices(service, bench, start, end)
        prices = returns.pick_price(data)
        if len(prices) < 2:              # benchmark without prices: current behaviour
            return HIDDEN, None, [], go.Figure()
        view = {"instrument": bench, "data": data, "prices": prices}
        title = f"Benchmark index: {bench['name'] or bench['symbol']} ({bench['symbol']})"
        return ({}, title, _security_kpis(prices, bench.get("currency")),
                _security_figure(view, "price", frequency, with_benchmark=False))

    # CSV of exactly what is shown (security + period, or the market statistics table)
    @app.callback(
        Output("eq-download", "data"), Input("eq-download-btn", "n_clicks"),
        State("eq-instrument", "value"), State("eq-market", "value"),
        State("eq-dates", "start_date"), State("eq-dates", "end_date"),
        State("eq-benchmark", "value"), prevent_initial_call=True,
    )
    def download(_clicks, value, market, start, end, benchmark):
        if not start or not end:
            return no_update
        if value in (None, WHOLE_MARKET):
            view = _market_view(service, market, start, end)
            if view["table"].empty:
                return no_update
            frame = market_frame(view["table"], market, start, end, view["names"],
                                 view["currencies"])
            name = market
        else:
            view = _security_view(service, value, start, end, market)
            instrument, prices = view["instrument"], view["prices"]
            if instrument is None or len(prices) < 2:   # same rule as the page
                return no_update
            with_benchmark = "on" in (benchmark or []) and view["benchmark"] is not None
            frame = security_frame(
                instrument["symbol"], prices, start, end, instrument.get("currency"),
                view["benchmark_prices"] if with_benchmark else None,
                view["benchmark"]["symbol"] if with_benchmark else None)
            name = instrument["symbol"]
        return dcc.send_bytes(to_csv_bytes(frame), export_filename(name, start, end))

    # performance over fixed horizons (up to the LAST DATE IN THE DATABASE, not today)
    # + the period selected with the buttons / date picker
    @app.callback(
        Output("eq-performance", "children"),
        Input("eq-instrument", "value"),
        Input("eq-dates", "start_date"), Input("eq-dates", "end_date"),
    )
    def performance(value, start, end):
        instrument = _instrument(service, value)
        prices = returns.pick_price(_prices(service, instrument)) if instrument else None
        if prices is None or len(prices) < 2:
            return html.P("n/a")
        values = returns.period_performance(prices)        # Series: horizon -> decimal
        # selected period: from the base price (last price on or before the start date)
        selected = periods.slice_dates(prices, start, end)
        values["Selected period"] = (returns.total_return(selected)
                                     if len(selected) >= 2 else None)
        dates = (f"{_iso(selected.index[0])} → {_iso(selected.index[-1])}"
                 if len(selected) else "no prices in the period")
        last = _iso(prices.index[-1])
        titles = {label: f"Change up to the last date in the database ({last})"
                  for label in periods.PERFORMANCE_HORIZONS}
        titles["Selected period"] = f"Return from the base price to the last price: {dates}"
        row = [html.Span(pct(v), className=tone_of(v)) for v in values.values]
        return html.Div([
            grid_table(list(values.index), [row], titles, class_name="perf-table"),
            html.P(f"Selected period: {dates}. Other columns: up to {last}.",
                   className="table-note"),
        ])

    # financial indicators saved in the database (missing values: n/a)
    @app.callback(Output("eq-indicators", "children"), Input("eq-instrument", "value"))
    def indicators(value):
        instrument = _instrument(service, value)
        if instrument is None:
            return None
        f = service.get_fundamentals(instrument["symbol"], instrument["exchange_code"],
                                     auto_update=False) or {}
        return key_value_table([
            ("Market cap (bn)", fmt(f.get("market_cap"), 2, 1e9)),
            ("P/E", fmt(f.get("pe"), 1)),
            ("EPS", fmt(f.get("eps"), 2)),
            ("Price / Book (P/B)", fmt(f.get("pb"), 2)),
            ("Dividend yield", fmt(f.get("dividend_yield"), 2, 1, "%")),
            ("Beta", fmt(f.get("beta"), 2)),
        ])

    # dividend history, yield and payment frequency
    @app.callback(
        Output("eq-dividends-summary", "children"),
        Output("eq-dividends-chart", "figure"),
        Input("eq-instrument", "value"),
    )
    def dividends(value):
        instrument = _instrument(service, value)
        if instrument is None:
            return None, go.Figure()
        dividends_ = service.get_dividends(instrument["symbol"], instrument["exchange_code"],
                                           auto_update=False)
        if dividends_.empty:
            return html.P("No dividends available for this security."), go.Figure()

        currency = instrument.get("currency")
        amounts = dividends_["amount"]
        prices = returns.pick_price(_prices(service, instrument))
        # measured up to the last date with prices in the database (not today)
        summary = dividend_analytics.dividend_summary(
            amounts,
            price=prices.iloc[-1] if not prices.empty else None,
            as_of=prices.index[-1] if not prices.empty else None)
        payments = (f"{summary['payments']} ({summary['frequency']})"
                    if summary["frequency"] else str(summary["payments"]))
        rows = [
            ("Last dividend per share",
             f"{_money(summary['last_amount'], currency)} ({summary['last_date'].date()})"),
            ("Dividends in the last 12 months", _money(summary["trailing_total"], currency)),
            ("Payments in the last 12 months", payments),
            ("Trailing dividend yield", pct(summary["trailing_yield"])),
        ]
        figure = go.Figure(go.Bar(x=amounts.index, y=amounts, name="Dividend"))
        figure.update_layout(title="Dividend per share",
                             yaxis_title=f"Dividend ({currency})" if currency else "Dividend",
                             showlegend=False)
        return key_value_table(rows), figure


MODULE = Module(id="equity", title="Equity markets", layout=layout,
                register_callbacks=register_callbacks)
