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
import importlib
import pkgutil
from dataclasses import dataclass
from typing import Callable

# A dataclass is a simple container of values (like a record). Every page of the platform
# is described by one Module: it is the "plug" that every page must have.
@dataclass
class Module:
    id: str                        # asset class it draws (equity, fx, ...) or "generic"
    title: str
    layout: Callable               # layout(exchange, service) -> Dash component
    register_callbacks: Callable   # register_callbacks(app, service)


def discover_modules():
    """Returns {module id: Module} for all the modules found in this folder."""
    found = {}
    for info in pkgutil.iter_modules(__path__):
        file = importlib.import_module(f"{__name__}.{info.name}")
        if hasattr(file, "MODULE"):
            found[file.MODULE.id] = file.MODULE
    return found
