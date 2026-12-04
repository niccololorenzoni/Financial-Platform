"""
Internal helpers shared by the analytics modules (the leading underscore in
the file name means: not meant to be used outside analytics/).

They let every function work the same way with:
    - a Series    -> one security
    - a DataFrame -> many securities (the function is applied to every column)
"""

import pandas as pd


def by_column(data, func):
    """Apply func(series) to one Series, or to every column of a DataFrame.
    Missing values are dropped before calling func."""
    if isinstance(data, pd.Series):
        return func(data.dropna())
    return data.apply(lambda column: func(column.dropna()))


def per_security(returns, benchmark, func):
    """Apply func(security_returns, benchmark) to one Series, or to every
    column of a DataFrame."""
    if isinstance(returns, pd.Series):
        return func(returns, benchmark)
    return returns.apply(lambda column: func(column, benchmark))
