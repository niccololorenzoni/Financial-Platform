"""Module used by the asset classes without a module of their own (today: derivatives
and FX): prices, key numbers and chart of the selected instrument.
A specialised module (a file with MODULE.id = "fx", say) would replace it for that class.
"""
from dash import html, dcc  # >> Importa da Dash html (componenti HTML come titoli e paragrafi) e dcc (componenti interattivi, qui il grafico).

from src.modules import Module  # >> Importa la classe Module, il "contratto" di ogni pagina, usata in fondo al file.
from src.modules._common import (controls, instrument_options, no_instruments,  # >> Importa da _common.py le parti già pronte di una pagina semplice: controls (i menu del titolo, del periodo e della frequenza), instrument_options (le voci del menu dei titoli), no_instruments (il messaggio per un mercato senza titoli), ...
                                 register_price_callbacks)  # >> ... e register_price_callbacks, che collega il callback dei numeri chiave e del grafico.


def layout(exchange, service):  # >> FUNZIONE: costruisce la pagina generica, usata, come dice la docstring, dalle classi che non hanno una pagina propria, oggi derivati e valute: titolo, menu, numeri chiave e grafico del prezzo (o del livello) dello strumento scelto; la chiama show_page in ui/app.py quando modules.get(classe) non trova un modulo dedicato; nella dashboard è la pagina dei mercati Derivatives e Foreign Exchange. HOW TO SAY IT: "The generic module draws the markets whose asset class has no page of its own, today derivatives and currencies. It shows a selector, the key numbers and the price chart of the chosen instrument."
    options = instrument_options(service, exchange["code"])  # >> Le voci del menu dei titoli del mercato.
    if not options:  # >> Se non ci sono titoli, ...
        return no_instruments(exchange)  # >> ... show_page riceve il messaggio "nessun titolo".
    return html.Div([  # >> show_page riceve il contenitore della pagina con i componenti seguenti.
        html.H2(exchange["name"]),  # >> Il titolo con il nome del mercato, per esempio "FX Major pairs".
        html.P("Price (or level / yield / rate) history of the selected instrument.",  # >> La spiegazione: la storia del prezzo, o del livello, rendimento o tasso, dello strumento scelto; ...
               className="hint"),  # >> ... con lo stile dei suggerimenti.
        controls("gen", options),  # >> I menu del titolo, del periodo e della frequenza, con prefisso "gen", quindi id come "gen-instrument".
        html.Div(id="gen-message", className="error"),  # >> Il Div del messaggio, "gen-message", riempito dal callback se mancano dati.
        html.Div(id="gen-kpis", className="kpi-row"),  # >> Il Div dei riquadri dei numeri chiave, "gen-kpis".
        dcc.Graph(id="gen-chart"),  # >> Il grafico del prezzo, "gen-chart".
    ], className="panel")  # >> Chiude il contenitore con la classe CSS "panel".


def register_callbacks(app, service):  # >> FUNZIONE: collega i callback della pagina generica; la chiama create_app in ui/app.py attraverso MODULE; nella dashboard rende interattivi menu e grafico. HOW TO SAY IT: "register_callbacks of the generic module reuses the shared price callback of _common, with the prefix gen."
    register_price_callbacks(app, service, "gen", y_label="Price / level")  # >> Registra il callback condiviso di _common.py con prefisso "gen" e titolo dell'asse y "Price / level", perché qui ci sono anche livelli come il VIX.


MODULE = Module(id="generic", title="Generic market", layout=layout,  # >> Crea MODULE con id "generic": show_page lo usa come riserva quando la classe del mercato non ha un modulo, e discover_modules lo trova cercando il nome MODULE.
                register_callbacks=register_callbacks)  # >> La funzione register_callbacks del modulo.
