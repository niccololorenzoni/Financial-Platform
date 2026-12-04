"""Home page (shown after the login) and top navigation menu (Market / Portfolio / News).

Home: one section per asset class, with a tile for each benchmark of config.HOME_BENCHMARKS
(last price + change over the period chosen with the buttons 1D, 1M, 6M, YTD, 1Y).
All the data come from the database through the DataService (the provider is never called);
all the calculations come from src/analytics.
"""
from typing import Optional

import pandas as pd
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

from src.analytics import periods, returns
from src.config import ASSET_CLASSES, AUTO_REFRESH, HOME_BENCHMARKS, HOME_PERIODS
from src.data import refresh

DEFAULT_PERIOD = "1D"
ICONS = {"equity": "equity", "fixed_income": "fixed_income", "derivatives": "derivatives",
         "commodities": "commodities", "fx": "fx"}       # files in assets/icons/


# ------------------------------------------------------------------ navigation menu
def group_by_asset_class(exchanges):
    """{asset class label: [exchanges]} in the order of config.ASSET_CLASSES."""
    groups = {}
    for code, label in ASSET_CLASSES.items():
        found = [e for e in exchanges if e["asset_class"] == code]
        if found:
            groups[label] = found
    return groups


def market_link(exchange, class_name):
    return dcc.Link(exchange["name"], href=f"/market/{exchange['code']}", className=class_name)


def regional_items(group, class_name):
    """Links of a group, with the region (USA, Europe, Asia...) as small headings."""
    items, region = [], None
    for exchange in group:
        if exchange["region"] != region:
            region = exchange["region"]
            items.append(html.Div(region, className="nav-region"))
        items.append(market_link(exchange, class_name))
    return items


def navbar(exchanges):
    """Top menu: Market (one big drop-down with every market, pure CSS), Portfolio, News."""
    columns = [html.Div([html.Div(label, className="mega-title"),
                         *regional_items(group, "nav-item")], className="mega-col")
               for label, group in group_by_asset_class(exchanges).items()]
    return html.Nav([
        html.Div([
            html.Button(["Market", html.Span(" ▾", className="nav-caret")],
                        className="nav-title", type="button"),
            html.Div(html.Div(columns, className="nav-mega-inner"), className="nav-mega"),
        ], className="nav-group"),
        dcc.Link("Portfolio", href="/portfolio", className="nav-link"),
        dcc.Link("News", href="/news", className="nav-link"),
    ], className="navbar")


# ------------------------------------------------------------------------- tiles
def _format_value(value: float, kind: str, symbol: str) -> str:
    if kind == "yield":
        return f"{value:.2f}%"                  # rates are stored in percent (4.21 = 4.21%)
    if symbol.endswith("=X"):
        return f"{value:,.4f}"                  # currency pairs: 4 decimals
    return f"{value:,.2f}"


def tile_data(prices: pd.Series, kind: str, horizon: str) -> Optional[dict]:
    """Numbers of one tile, or None without data. The calculations come from analytics."""
    if len(prices) < 2:
        return None
    window = periods.slice_period(prices, horizon)
    if kind == "yield":
        change = returns.absolute_change(window) * 100           # points -> basis points
        text = f"{change:+.0f} bp"
        good = change <= 0                                       # rates up = bond prices down
    else:
        change = returns.total_return(window)
        text = f"{change:+.2%}"
        good = change >= 0
    return {"value": prices.iloc[-1], "change": change, "text": text,
            "up": change >= 0, "good": good, "complete": periods.has_full_history(prices, horizon)}


def tile(label: str, symbol: str, kind: str, instrument: Optional[dict],
         prices: pd.Series, period: str) -> dcc.Link:
    market = instrument["exchange_name"] if instrument else "Not in the database"
    href = f"/market/{instrument['exchange_code']}" if instrument else "/"
    data = tile_data(prices, kind, HOME_PERIODS[period]) if instrument else None
    if data is None:
        return dcc.Link([
            html.Div([html.Div(market, className="tile-market"),
                      html.Div(label, className="tile-name"),
                      html.Div("n/a", className="tile-value"),
                      html.Div("No prices in the database", className="tile-change")],
                     className="tile-text"),
            html.Div("–", className="tile-arrow", **{"aria-hidden": "true"}),
        ], href=href, className="tile tile-na", title=f"{label} ({symbol}): no data")
    note = "" if data["complete"] else " (shorter history)"
    return dcc.Link([
        html.Div([
            html.Div(market, className="tile-market"),
            html.Div(label, className="tile-name"),
            html.Div(_format_value(data["value"], kind, symbol), className="tile-value"),
            html.Div([data["text"], html.Span(f" {period}{note}", className="tile-period")],
                     className="tile-change"),
        ], className="tile-text"),
        html.Div("↑" if data["up"] else "↓", className="tile-arrow",
                 **{"aria-hidden": "true"}),
    ], href=href, className="tile " + ("tile-good" if data["good"] else "tile-bad"),
       title=f"{label} ({symbol}): {data['text']} over {period}")


def _load(service, symbol: str) -> tuple[Optional[dict], pd.Series]:
    """(instrument, its prices) from the database; the provider is never called."""
    instrument = service.repo.get_instrument(symbol)
    if instrument is None:
        return None, pd.Series(dtype=float)
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"],
                              auto_update=False)
    return instrument, returns.pick_price(data)


def sections(service, period: str) -> tuple[list, Optional[pd.Timestamp]]:
    """(one section per asset class, last date with prices among all the benchmarks)."""
    blocks, last_dates = [], []
    for code, items in HOME_BENCHMARKS.items():
        tiles = []
        for label, symbol, kind in items:
            instrument, prices = _load(service, symbol)
            if len(prices):
                last_dates.append(prices.index[-1])
            tiles.append(tile(label, symbol, kind, instrument, prices, period))
        blocks.append(html.Section([
            html.Div([html.Img(src=f"/assets/icons/{ICONS.get(code, 'equity')}.svg", alt=""),
                      html.H2(ASSET_CLASSES.get(code, code))], className="home-section-head"),
            html.Div(tiles, className="tile-grid"),
        ], className="home-section"))
    return blocks, (max(last_dates) if last_dates else None)


# -------------------------------------------------------------------------- pages
def home_page():
    """Fixed part of the home; the tiles are filled by the callback (register_home_callbacks)."""
    buttons = [html.Button(label, id={"type": "home-period", "index": label}, n_clicks=0,
                           className="period-btn") for label in HOME_PERIODS]
    return html.Div([
        html.Div([
            html.Div([
                html.H2("Markets", className="home-title"),
                html.P("How the main markets have moved. Open a tile to explore prices, "
                       "returns, risk and market statistics.", className="hint"),
                html.P(id="home-last-close", className="home-last-close"),
                html.P(id="home-refresh", className="home-refresh"),
            ]),
            html.Div(buttons, className="period-buttons home-periods",
                     role="group", **{"aria-label": "Period of the change"}),
        ], className="home-head"),
        dcc.Loading(html.Div(id="home-sections"), type="dot", color="#5EEAD4"),
        # progress of the data refresh after the login (src/data/refresh.py), every 3 seconds
        dcc.Interval(id="home-refresh-timer", interval=3000),
        dcc.Store(id="home-refresh-done"),
    ], className="home")


def placeholder_page(title: str, text: str):
    """Page of a section that is not ready yet."""
    return html.Div([html.H2(title, className="home-title"), html.P(text, className="hint"),
                     dcc.Link("Back to the markets", href="/")], className="home placeholder")


def refresh_text(state: dict):
    """Line under "Last close" that shows the progress of the data refresh."""
    if state["state"] == "running":
        what = "prices" if state["phase"] == "prices" else "dividends and fundamentals"
        done, total = state["done"], state["total"]
        return f"Updating {what}... {done} / {total}" if total else f"Updating {what}..."
    if state["state"] == "done":
        rebuilt = state["rebuilt"]   # series downloaded again after a dividend or a split
        extra = f" ({rebuilt} series re-adjusted by the source)" if rebuilt else ""
        return f"Data updated at {state['finished_at']}.{extra}"
    return state.get("message", "")              # offline, or nothing when it is off


def register_home_callbacks(app, service):
    @app.callback(
        Output("home-refresh", "children"),
        Output("home-refresh-timer", "disabled"),
        Output("home-refresh-done", "data"),
        Input("home-refresh-timer", "n_intervals"),
        State("home-refresh-done", "data"),
    )
    def show_refresh(ticks, shown):
        if ticks is None:                        # the home has just been opened (after the login)
            refresh.maybe_start(service, AUTO_REFRESH)
        state = refresh.status()
        running = state["state"] == "running"
        # the store changes when the prices are ready and when the refresh ends, while the
        # page is open: each change redraws the tiles ONCE with the new data
        if state["state"] == "done":
            stage = f"done {state['finished_at']}"
        elif running and state["phase"] == "income":
            stage = "prices"
        else:
            stage = None
        changed = ticks is not None and stage is not None and stage != shown
        return refresh_text(state), not running, stage if changed else no_update

    @app.callback(
        Output("home-sections", "children"),
        Output("home-last-close", "children"),
        Output({"type": "home-period", "index": ALL}, "className"),
        Input({"type": "home-period", "index": ALL}, "n_clicks"),
        Input("home-refresh-done", "data"),
        State({"type": "home-period", "index": ALL}, "className"),
    )
    def update_home(_clicks, _refreshed, classes):
        trigger = ctx.triggered_id
        if isinstance(trigger, dict):            # a period button
            period = trigger["index"]
        else:                                    # first drawing, or new data: keep the period
            active = [p for p, c in zip(HOME_PERIODS, classes or []) if c and "active" in c]
            period = active[0] if active else DEFAULT_PERIOD
        blocks, last = sections(service, period)
        last_text = (["Last close: ", html.B(pd.Timestamp(last).strftime("%d %b %Y"))]
                     if last is not None else "No prices in the database yet: run manage.py update.")
        classes = ["period-btn active" if p == period else "period-btn" for p in HOME_PERIODS]
        return blocks, last_text, classes
