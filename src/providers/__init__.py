"""Provider registry: chooses WHICH provider to use (from config) and returns it.

The rest of the application asks this file for "the provider" and never imports
yahoo.py or mock.py directly. This is what makes the providers interchangeable.
"""
import importlib

from src.config import PROVIDER


def get_provider(name=None):
    """Return an instance of the provider called `name` (default: config.PROVIDER).

    The file src/providers/<name>.py is imported from its name as text: this is why
    a new provider needs no change here, it is found by its file name.
    Every provider file exposes its class under the common name `Provider`.
    """
    name = name or PROVIDER
    module_name = f"{__name__}.{name}"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as error:
        if error.name != module_name:   # the file exists, but a library it needs is missing
            raise                       # (e.g. yfinance not installed): show the real cause
        raise ValueError(f"Unknown data provider '{name}': there is no file "
                         f"src/providers/{name}.py") from error
    return module.Provider()
