"""Builds the Dash application: fixed layout, navigation, routing, login protection.

Routes:   /                   home: overview of the main benchmarks
          /market/<code>      page of a market, drawn by the module of its asset class
          /portfolio, /news   sections not ready yet

The modules (pages) are found automatically (src/modules/__init__.py).
"""
from dash import Dash, html, dcc, Input, Output

from src.auth import init_auth
from src.config import APP_NAME, ASSETS_DIR, ASSET_CLASSES
from src.modules import discover_modules
from src.ui import theme  # noqa: F401  (importing it sets the style of all the charts)
from src.ui.home import navbar, home_page, placeholder_page, register_home_callbacks


def not_found(text):
    return html.Div([html.H2("Page not available"), html.P(text),
                     dcc.Link("Back to the home", href="/")], className="panel")


def create_app(service):
    """service: the DataService used by all the pages."""
    app = Dash(__name__, title=APP_NAME, update_title=None,
               assets_folder=str(ASSETS_DIR), suppress_callback_exceptions=True)
    init_auth(app.server)          # login required for every page and callback (src/auth)
    modules = discover_modules()
    exchanges = service.repo.get_exchanges()
    exchanges_by_code = {e["code"]: e for e in exchanges}

    # Fixed layout: it never changes, only the "page" block is replaced.
    # dcc.Location tracks the address in the browser (needed for navigation).
    app.layout = html.Main([
        dcc.Location(id="url"),
        # top bar: logo on the left, menu in the centre (the empty spacer keeps it centred)
        html.Header(html.Div([
            html.Div([
                dcc.Link(html.H1(html.Img(src="/assets/farsight_logo_dark.svg", alt=APP_NAME,
                                          style={"height": "28px", "display": "block"})),
                         href="/", className="logo-link"),
            ], className="header"),
            navbar(exchanges),
            html.Div(className="topbar-spacer"),
        ], className="topbar-inner"), className="topbar"),
        html.Div(id="page", className="content"),
        html.P("Data: external providers. For educational purposes only, "
               "not investment advice.", className="disclaimer"),
    ])

    # ROUTING: runs every time the address changes.
    # Input = the path (e.g. /market/BIT), output = the content of the "page" block.
    @app.callback(Output("page", "children"), Input("url", "pathname"))
    def show_page(pathname):
        if pathname in (None, "", "/"):
            return home_page()
        if pathname == "/portfolio":
            return placeholder_page("Portfolio", "Build and analyse a portfolio of the securities "
                                    "of the platform. Coming soon.")
        if pathname == "/news":
            return placeholder_page("News", "Latest market news. Coming soon.")
        if pathname.startswith("/market/"):
            exchange = exchanges_by_code.get(pathname.removeprefix("/market/"))
            if exchange is None:
                return not_found("Unknown market.")
            # the module of the asset class, or the generic one
            module = modules.get(exchange["asset_class"]) or modules.get("generic")
            if module is None:
                return not_found("No module available for this market.")
            breadcrumb = html.Div([
                dcc.Link("Markets", href="/"),
                f"  \u203a  {ASSET_CLASSES.get(exchange['asset_class'], '')}  \u203a  ",
                html.B(exchange["name"]),
            ], className="breadcrumb")
            return html.Div([breadcrumb, module.layout(exchange, service)])
        return not_found("Unknown address.")

    # every module registers its own callbacks, the home too
    for module in modules.values():
        module.register_callbacks(app, service)
    register_home_callbacks(app, service)

    return app