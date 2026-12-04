"""Modules = the pages of the markets, one file for each asset class + the contract.

The module that draws a market is chosen from the ASSET CLASS of the market:
a file with MODULE.id == "equity" draws the equity markets, and so on. If an
asset class has no module of its own, the module "generic" is used.

To add a page: add a file here that defines a variable MODULE (see equity.py).
Nothing else has to change: discover_modules() finds it by itself.

RULE: a module only COMPOSES. It reads data through the DataService, gets the
numbers from src/analytics and builds the page with src/ui/components.py.
It never downloads data and never contains financial formulas.
"""
import importlib  # >> Importa importlib, il modulo standard che permette di importare un file Python partendo dal suo nome scritto come testo, per esempio importlib.import_module("src.modules.equity") fa la stessa cosa di "import src.modules.equity"; serve perché i nomi delle pagine non sono scritti nel codice ma vengono scoperti mentre il programma gira.
import pkgutil  # >> Importa pkgutil, il modulo standard che sa elencare i file Python contenuti in un pacchetto (una cartella con __init__.py come questa); discover_modules lo usa per sapere quali pagine esistono nella cartella src/modules.
from dataclasses import dataclass  # >> Importa il decoratore dataclass, che trasforma una classe semplice in un contenitore di dati: scrivendo solo i nomi dei campi con il loro tipo, Python crea da solo il costruttore, per esempio Module(id="equity", title="Equity markets", ...), senza dover scrivere un metodo __init__ a mano.
from typing import Callable  # >> Importa Callable, un'etichetta di tipo che significa "qualcosa che si può chiamare", cioè una funzione; serve solo a documentare che i campi layout e register_callbacks contengono funzioni e non valori.

# A dataclass is a simple container of values (like a record). Every page of the platform
# is described by one Module: it is the "plug" that every page must have.
@dataclass  # >> Il decoratore @dataclass, messo sopra la classe, la trasforma nel contenitore di dati descritto sopra: come spiegano gli autori un dataclass è come un record, e qui ogni pagina della piattaforma è descritta da un Module, la "spina" che ogni pagina deve avere per essere collegata.
class Module:  # >> CLASSE: descrive una pagina di mercato con quattro campi: l'id della classe di attività che disegna, il titolo, la funzione layout che costruisce la pagina e la funzione register_callbacks che collega i suoi callback; ogni file di pagina (equity.py, fixed_income.py, commodities.py, generic.py) crea in fondo una variabile MODULE = Module(...); discover_modules raccoglie questi oggetti e create_app in ui/app.py li usa per scegliere la pagina di ogni mercato; nella dashboard non si vede direttamente, ma decide quale pagina disegna ogni mercato. È un "contratto": app.py non conosce le pagine, sa solo che ognuna ha questi quattro campi. HOW TO SAY IT: "Module is the contract every market page must follow. It is a dataclass with the asset class it draws, a title, a layout function and a function that registers its callbacks. Thanks to it, the app can use any page without knowing its code."
    id: str                        # asset class it draws (equity, fx, ...) or "generic"  # >> Il campo id, un testo: come dice il commento degli autori è la classe di attività che il modulo disegna, per esempio "equity", oppure "generic" per il modulo di riserva; è la chiave con cui show_page cerca il modulo giusto confrontandola con la classe del mercato.
    title: str  # >> Il campo title, un testo con il nome leggibile della pagina, per esempio "Equity markets"; è una descrizione del modulo.
    layout: Callable               # layout(exchange, service) -> Dash component  # >> Il campo layout, una funzione: come dice il commento degli autori riceve il mercato e il servizio dati e restituisce il componente Dash della pagina; show_page la chiama ogni volta che l'utente apre un mercato di quella classe.
    register_callbacks: Callable   # register_callbacks(app, service)  # >> Il campo register_callbacks, una funzione che riceve l'app e il servizio dati e collega a Dash tutti i callback della pagina; create_app la chiama una volta all'avvio per ogni modulo.


def discover_modules():  # >> FUNZIONE: trova da sola tutte le pagine dei mercati presenti nella cartella src/modules e restituisce un dizionario {id del modulo: Module}, per esempio {"equity": ..., "fixed_income": ..., "commodities": ..., "generic": ...}; la chiama create_app in ui/app.py all'avvio; nella dashboard non si vede direttamente, ma decide quali pagine esistono. Grazie a lei, come dice la docstring del file, per aggiungere una pagina basta creare un nuovo file con una variabile MODULE, senza modificare nient'altro. HOW TO SAY IT: "discover_modules finds the market pages automatically. It imports every file in the modules folder and keeps the ones that define a MODULE variable, returning them in a dictionary by asset class. So adding a new page only requires adding a new file."
    """Returns {module id: Module} for all the modules found in this folder."""
    found = {}  # >> Crea un dizionario vuoto, found, che il ciclo riempirà con i moduli trovati.
    for info in pkgutil.iter_modules(__path__):  # >> Ciclo su tutti i file Python della cartella: __path__ è una variabile che Python crea automaticamente in ogni pacchetto e contiene il percorso della sua cartella, cioè src/modules; pkgutil.iter_modules restituisce un oggetto info per ogni file, con il nome in info.name, per esempio "_common", "_compare", "_price_view", "commodities", "equity", "fixed_income", "generic".
        file = importlib.import_module(f"{__name__}.{info.name}")  # >> Importa il file a partire dal suo nome: __name__ qui vale "src.modules", quindi la f-string (una stringa con f davanti, dove le espressioni tra graffe vengono sostituite dal loro valore) costruisce per esempio "src.modules.equity", e importlib.import_module lo carica e restituisce il modulo, salvato in file.
        if hasattr(file, "MODULE"):  # >> hasattr(file, "MODULE") è vero solo se il file ha una variabile chiamata MODULE: le pagine vere (equity, fixed_income, commodities, generic) ce l'hanno, mentre i file di supporto che iniziano con il trattino basso, come _common.py o _price_view.py, no; senza questo controllo leggere file.MODULE su un file di supporto darebbe l'errore AttributeError.
            found[file.MODULE.id] = file.MODULE  # >> Aggiunge il modulo al dizionario usando come chiave il suo id, per esempio found["equity"] = MODULE di equity.py; se due file avessero lo stesso id, vincerebbe l'ultimo letto.
    return found  # >> create_app in ui/app.py riceve il dizionario completo dei moduli: lo usa in show_page per scegliere la pagina di ogni mercato in base alla classe e, alla fine, per far registrare a ogni modulo i suoi callback.


#Chi lo usa: create_app in app.py.

    #Nel routing (show_page) sceglie la pagina in base alla classe del mercato. Se la classe non ha una pagina sua, come derivati e valute, usa "generic".
    #Alla fine fa registrare a ogni pagina i suoi callback.

#Perché è fatto così: per aggiungere una pagina, per esempio una per le valute, basta creare un nuovo file in src/modules con MODULE = Module(id="fx", ...). discover_modules lo trova da solo e nient'altro va modificato, come dice la docstring del file.

# >> ESEMPIO PER IL PROFESSORE: come aggiungere una pagina nuova in the dash
# >> Basta creare il file src/modules/fx.py con questo contenuto. discover_modules() lo trova
# >> da solo all'avvio, e show_page in app.py lo usa per tutti i mercati con asset_class "fx"
# >> (FX_MAJOR, FX_MINOR, FX_EM) al posto della pagina generica. Nient'altro va modificato.
#
# """Module FX: page of the currency markets (FX_MAJOR, FX_MINOR, FX_EM)."""
# from dash import html, dcc
#
# from src.modules import Module
# from src.modules._common import (controls, instrument_options, no_instruments,
#                                  register_price_callbacks)
#
#
# def layout(exchange, service):
#     options = instrument_options(service, exchange["code"])
#     if not options:
#         return no_instruments(exchange)
#     return html.Div([
#         html.H2(exchange["name"]),
#         html.P("Exchange rate of the selected currency pair.", className="hint"),
#         controls("fx", options),                       # ids: fx-instrument, fx-period, fx-freq
#         html.Div(id="fx-message", className="error"),
#         html.Div(id="fx-kpis", className="kpi-row"),
#         dcc.Graph(id="fx-chart"),
#     ], className="panel")
#
#
# def register_callbacks(app, service):
#     register_price_callbacks(app, service, "fx", y_label="Exchange rate")
#
#
# MODULE = Module(id="fx", title="Foreign exchange", layout=layout,
#                 register_callbacks=register_callbacks)
#
# >> HOW TO SAY IT: "To add a page I only create a new file in the modules folder with a
# >> layout function, a register_callbacks function and a MODULE variable with id fx.
# >> discover_modules finds it automatically at startup, so nothing else has to change."