"""Module used by the asset classes without a module of their own (today: derivatives
and FX): prices, key numbers and chart of the selected instrument.
A specialised module (a file with MODULE.id = "fx", say) would replace it for that class.
"""
from dash import html, dcc

from src.modules import Module
from src.modules._common import (controls, instrument_options, no_instruments,
                                 register_price_callbacks)


def layout(exchange, service):
    options = instrument_options(service, exchange["code"])
    if not options:
        return no_instruments(exchange)
    return html.Div([
        html.H2(exchange["name"]),
        html.P("Price (or level / yield / rate) history of the selected instrument.",
               className="hint"),
        controls("gen", options),
        html.Div(id="gen-message", className="error"),
        html.Div(id="gen-kpis", className="kpi-row"),
        dcc.Graph(id="gen-chart"),
    ], className="panel")


def register_callbacks(app, service):
    register_price_callbacks(app, service, "gen", y_label="Price / level")


MODULE = Module(id="generic", title="Generic market", layout=layout,
                register_callbacks=register_callbacks)
