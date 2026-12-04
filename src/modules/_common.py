"""Pieces shared by the modules: controls, key numbers and price chart."""

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output
from plotly.subplots import make_subplots

from src.analytics import performance, returns, risk
from src.config import PERIODS, FREQUENCIES, RISK_FREE
from src.ui.components import kpi_card, tone_of, fmt, pct


def instrument_options(service, exchange_code):
    """Options of the drop-down menu: the securities of the market.

    Dash drop-downs want a list of {"label": text shown, "value": what the callback
    receives}: here the value is the id of the security in the database.
    """
    return [{"label": f"{i['name'] or i['symbol']} ({i['symbol']})", "value": i["id"]}
            for i in service.repo.get_instruments(exchange_code)]


def no_instruments(exchange):
    """Message for a market without securities, with the instruction to add them."""
    return html.Div([
        html.H2(exchange["name"]),
        html.P("No securities have been loaded for this market yet. They can be "
               "added in seed/securities.csv.", className="hint"),
    ], className="panel")


def controls(prefix, options):
    """Security, period and frequency selectors."""
    return html.Div([
        html.Div([
            html.Label("Security", className="field-label"),
            dcc.Dropdown(id=f"{prefix}-instrument", options=options,
                         value=options[0]["value"], clearable=False,
                         placeholder="Search a security..."),
        ], className="control control-wide"),
        html.Div([
            html.Label("Period", className="field-label"),
            dcc.RadioItems(id=f"{prefix}-period", value=365, inline=True, className="choice",
                           options=[{"label": k, "value": v} for k, v in PERIODS.items()]),
        ], className="control"),
        html.Div([
            html.Label("Chart frequency", className="field-label"),
            dcc.RadioItems(id=f"{prefix}-freq", value="D", inline=True, className="choice",
                           options=[{"label": k, "value": v} for k, v in FREQUENCIES.items()]),
        ], className="control"),
    ], className="controls")


def load_prices(service, instrument_id, days):
    """(instrument, prices of the last 'days' days) read through the DataService."""
    instrument = service.repo.get_instrument_by_id(instrument_id)
    start = (date.today() - timedelta(days=days)).isoformat()
    data = service.get_prices(instrument["symbol"], instrument["exchange_code"], start=start)
    return instrument, data


def kpi_row(close):
    """The five key numbers of a price series (analytics gives decimals, pct() shows %)."""
    ret = returns.total_return(close)
    daily = returns.simple_returns(close)
    return [
        kpi_card("Last price", fmt(close.iloc[-1])),
        kpi_card("Return", pct(ret), tone_of(ret)),
        kpi_card("Volatility (ann.)", pct(risk.volatility(daily))),
        kpi_card("Max drawdown", pct(risk.max_drawdown(close)), "negative"),
        kpi_card("Sharpe", fmt(performance.sharpe_ratio(daily, RISK_FREE))),
    ]


VOLUME_COLOR = "rgba(15, 118, 110, 0.85)"  # accent green of the dashboard, almost solid
VOLUME_GRID = "#f2f4f5"                     # lighter than the bars and than the price grid


def volume_unit(max_volume):
    """(divisor, suffix) to show volumes in K, M or B so that the axis has a clear unit."""
    for divisor, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if max_volume >= divisor:
            return divisor, suffix
    return 1, ""


def price_figure(data, title, y_label, show_missing_volume=False):
    """Line chart of the close and, when available, bars of the volume below it.

    The two charts share the x axis (same dates, same zoom). If there are no volumes
    (missing or all 0) and show_missing_volume is True, "Volume: N/D" is written
    instead of drawing an empty chart.
    """
    volume = data["volume"].fillna(0) if "volume" in data else None
    has_volume = volume is not None and (volume > 0).any()
    figure = make_subplots(rows=2 if has_volume else 1, cols=1, shared_xaxes=True,
                           row_heights=[0.75, 0.25] if has_volume else [1.0],
                           vertical_spacing=0.03)
    figure.add_scatter(x=data.index, y=data["close"], name="Close", row=1, col=1,
                       hovertemplate="Close: %{y:,.2f}<extra></extra>")
    if has_volume:
        divisor, suffix = volume_unit(volume.max())
        # separate rectangles: every bar is 70% of the usual distance between two dates
        # (1 day for daily data, 7 for weekly...), so a small gap stays between bars
        gaps_ms = pd.Series(data.index).diff().dt.total_seconds().dropna() * 1000
        bar_width = 0.7 * (gaps_ms.median() if not gaps_ms.empty else 86_400_000)
        figure.add_bar(
            x=data.index, y=volume / divisor, name="Volume", row=2, col=1,
            width=bar_width,
            marker=dict(color=VOLUME_COLOR, line=dict(width=0)),  # no outline: full bars
            hovertemplate=f"Volume: %{{y:,.2f}}{suffix}<extra></extra>")
        figure.update_yaxes(title_text=f"Volume ({suffix})" if suffix else "Volume",
                            tickformat=",~r", nticks=4, gridcolor=VOLUME_GRID,
                            rangemode="tozero", row=2, col=1)
        # (bar width set above: bargap is not used)
    elif show_missing_volume:
        figure.add_annotation(text="Volume: N/D", xref="paper", yref="paper", x=1, y=1.06,
                              xanchor="right", yanchor="bottom", showarrow=False,
                              font=dict(color="#64737f"))
    figure.update_xaxes(hoverformat="%Y-%m-%d")   # date shown at the top of the hover
    figure.update_yaxes(title_text=y_label, row=1, col=1)
    figure.update_layout(title=title, showlegend=False)
    return figure


def register_price_callbacks(app, service, prefix, y_label="Price"):
    """Message, key numbers and chart of the selected security."""
    @app.callback(
        Output(f"{prefix}-message", "children"),
        Output(f"{prefix}-kpis", "children"),
        Output(f"{prefix}-chart", "figure"),
        Input(f"{prefix}-instrument", "value"),
        Input(f"{prefix}-period", "value"),
        Input(f"{prefix}-freq", "value"),
    )
    def update(instrument_id, days, frequency):
        instrument, data = load_prices(service, instrument_id, days)
        close = data["close"].dropna() if not data.empty else data
        if len(close) < 2:
            message = (f"No price data available for {instrument['name']} "
                       f"({instrument['symbol']}): the provider returned nothing "
                       f"and there is nothing saved in the database yet.")
            return message, [], go.Figure()
        figure = price_figure(returns.resample_ohlcv(data, frequency),
                              f"{instrument['name']} - {instrument['symbol']}", y_label)
        return "", kpi_row(close), figure


    #_common.py holds the shared building blocks of the market pages: the security drop-down, 
    # the selector bar, the five key number cards and the price chart with volumes, plus a ready-made callback. 
    # The generic page is built almost entirely from these pieces."