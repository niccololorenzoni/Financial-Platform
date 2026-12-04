"""Small visual components shared by all the pages: numbers, boxes and tables.

Written once and reused everywhere, so all the pages look the same.
"""

from dash import html

# explanation of the indicators, shown when the mouse stays over the name
HELP = {
    "Last price": "Last closing price available.",
    "Return": "Percentage change of the price over the selected period.",
    "Volatility (ann.)": "How much the price moves: standard deviation of daily "
                         "returns scaled to one year. Higher means riskier.",
    "Max drawdown": "Largest fall from a previous peak to a later low in the period.",
    "Sharpe": "Return above the risk-free rate (2%) for each unit of risk. Higher is better.",
    "Market cap (bn)": "Total value of the shares of the company, in billions.",
    "P/E": "Price/Earnings: price paid for each unit of yearly profit.",
    "EPS": "Earnings per share: yearly profit for each share.",
    "Price / Book (P/B)": "Market price compared with the book value of equity.",
    "Dividend yield": "Yearly dividend as a percentage of the price.",
    "Beta": "Sensitivity to the market: above 1 the share moves more than the market.",
}


def fmt(value, decimals=2, divisor=1, suffix=""):
    """Formats a number, or returns 'n/a' if it is missing.

    Examples: fmt(213e9, 2, 1e9) -> "213.00";  fmt(5.3, 2, 1, "%") -> "5.30%".
    Missing data never crash a page: they are shown as "n/a".
    """
    # value != value is True only for NaN (the only number different from itself)
    if value is None or value != value:
        return "n/a"
    return f"{value / divisor:,.{decimals}f}{suffix}"


def pct(value, decimals=2):
    """Formats a DECIMAL as a percentage: pct(0.0532) -> "5.32%" ('n/a' if missing).
    The analytics functions return decimals; this is where they become %."""
    return fmt(value, decimals, 0.01, "%")


def tone_of(value):
    """Green for gains, red for losses (value is a number or None)."""
    if value is None or value != value:
        return ""
    return "positive" if value >= 0 else "negative"


def kpi_card(label, value, tone=""):
    """A box with a label and a big number (tone: positive, negative or empty)."""
    return html.Div([
        html.Div(label, className="kpi-label", title=HELP.get(label)),
        html.Div(value, className=f"kpi-value {tone}"),
    ], className="kpi-card")


def key_value_table(rows, signed=()):
    """Two-column table from a list of (label, value text) pairs."""
    table_rows = []
    for label, value in rows:
        tone = ""
        if label in signed and value != "n/a":
            tone = "negative" if value.startswith("-") else "positive"
        table_rows.append(html.Tr([
            html.Td(label, title=HELP.get(label), className="label-cell"),
            html.Td(value, className=tone),
        ]))
    return html.Table(table_rows)


def grid_table(header, rows, header_titles=None, row_titles=None, class_name=None):
    """Table with a header row and several columns.

    header_titles: {header: tooltip} shown when the mouse is over a column heading.
    row_titles:    list of tooltips, one per row (None = no tooltip).
    class_name:    CSS class of the table (e.g. "perf-table": equal numeric columns).
    """
    header_titles = header_titles or {}
    row_titles = row_titles or [None] * len(rows)
    return html.Table(className=class_name, children=[
        html.Thead(html.Tr([html.Th(h, title=header_titles.get(h)) for h in header])),
        html.Tbody([html.Tr([html.Td(cell) for cell in row], title=title)
                    for row, title in zip(rows, row_titles)]),
    ])