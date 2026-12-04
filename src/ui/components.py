"""Small visual components shared by all the pages: numbers, boxes and tables.

Written once and reused everywhere, so all the pages look the same.
"""

from dash import html  # >> Importa html da Dash, i componenti che diventano tag HTML (html.Div un riquadro, html.Table una tabella, html.Tr una riga, html.Td una cella).

# explanation of the indicators, shown when the mouse stays over the name
HELP = {  # >> Crea HELP, il dizionario delle spiegazioni degli indicatori: come dice il commento degli autori, il testo compare quando il mouse si ferma sul nome, grazie all'attributo title di HTML; kpi_card e key_value_table lo usano cercando l'etichetta.
    "Last price": "Last closing price available.",  # >> "Last price": l'ultimo prezzo di chiusura disponibile.
    "Return": "Percentage change of the price over the selected period.",  # >> "Return": la variazione percentuale del prezzo nel periodo scelto.
    "Volatility (ann.)": "How much the price moves: standard deviation of daily "  # >> "Volatility (ann.)": quanto si muove il prezzo, la deviazione standard dei rendimenti giornalieri riportata a un anno; ...
                         "returns scaled to one year. Higher means riskier.",  # >> ... più alta vuol dire più rischiosa; Python unisce le due stringhe vicine in una sola.
    "Max drawdown": "Largest fall from a previous peak to a later low in the period.",  # >> "Max drawdown": la discesa più grande da un massimo a un minimo successivo nel periodo.
    "Sharpe": "Return above the risk-free rate (2%) for each unit of risk. Higher is better.",  # >> "Sharpe": il rendimento oltre il tasso senza rischio (2%) per ogni unità di rischio; più alto è meglio.
    "Market cap (bn)": "Total value of the shares of the company, in billions.",  # >> "Market cap (bn)": il valore totale delle azioni della società, in miliardi.
    "P/E": "Price/Earnings: price paid for each unit of yearly profit.",  # >> "P/E": il prezzo pagato per ogni unità di utile annuo.
    "EPS": "Earnings per share: yearly profit for each share.",  # >> "EPS": l'utile annuo per azione.
    "Price / Book (P/B)": "Market price compared with the book value of equity.",  # >> "Price / Book (P/B)": il prezzo confrontato con il valore contabile del patrimonio.
    "Dividend yield": "Yearly dividend as a percentage of the price.",  # >> "Dividend yield": il dividendo annuo in percentuale del prezzo.
    "Beta": "Sensitivity to the market: above 1 the share moves more than the market.",  # >> "Beta": la sensibilità al mercato; sopra 1 l'azione si muove più del mercato.
}


def fmt(value, decimals=2, divisor=1, suffix=""):  # >> FUNZIONE: formatta un numero come testo con il separatore delle migliaia, i decimali scelti, un eventuale divisore e un suffisso, oppure restituisce "n/a" se il valore manca; per esempio fmt(213e9, 2, 1e9) dà "213.00" e fmt(5.3, 2, 1, "%") dà "5.30%"; come dice la docstring un dato mancante non fa mai crashare una pagina; la usano pct di questo file e quasi tutte le pagine; nella dashboard sono tutti i numeri scritti nelle tabelle e nei riquadri. HOW TO SAY IT: "fmt turns a number into text with thousands separators and the chosen decimals, or n/a when the value is missing, so missing data never break a page."
    """Formats a number, or returns 'n/a' if it is missing.

    Examples: fmt(213e9, 2, 1e9) -> "213.00";  fmt(5.3, 2, 1, "%") -> "5.30%".
    Missing data never crash a page: they are shown as "n/a".
    """
    # value != value is True only for NaN (the only number different from itself)
    if value is None or value != value:  # >> Se il valore è None oppure è NaN (come spiega il commento degli autori, value != value è vero solo per NaN, l'unico numero diverso da se stesso), ...
        return "n/a"  # >> ... il chiamante riceve "n/a".
    return f"{value / divisor:,.{decimals}f}{suffix}"  # >> Il chiamante riceve una f-string con formato: value / divisor divide il numero, ",.2f" (con i decimali scelti) mette la virgola delle migliaia e due decimali, per esempio 1234567.891 diventa "1,234,567.89", poi il suffisso.


def pct(value, decimals=2):  # >> FUNZIONE: scrive un DECIMALE come percentuale, per esempio pct(0.0532) dà "5.32%", oppure "n/a"; come dice la docstring le funzioni di analytics restituiscono decimali, ed è qui che diventano percentuali; la usano tutte le pagine; nella dashboard sono tutte le percentuali mostrate. HOW TO SAY IT: "pct writes a decimal as a percentage. The analytics always work with decimals, and this is the only place where they become percent."
    """Formats a DECIMAL as a percentage: pct(0.0532) -> "5.32%" ('n/a' if missing).
    The analytics functions return decimals; this is where they become %."""
    return fmt(value, decimals, 0.01, "%")  # >> Il chiamante riceve fmt con divisore 0.01, cioè il valore moltiplicato per 100, e il suffisso "%".


def tone_of(value):  # >> FUNZIONE: restituisce la classe CSS per colorare un numero: "positive" (verde) per i guadagni, "negative" (rosso) per le perdite, stringa vuota se manca; la usano tutte le pagine; nella dashboard è il colore dei rendimenti. HOW TO SAY IT: "tone_of returns the CSS class that colours a number green for a gain or red for a loss."
    """Green for gains, red for losses (value is a number or None)."""
    if value is None or value != value:  # >> Se il valore manca o è NaN, ...
        return ""  # >> ... il chiamante riceve la stringa vuota: nessun colore.
    return "positive" if value >= 0 else "negative"  # >> Il chiamante riceve "positive" se il valore è maggiore o uguale a zero, altrimenti "negative".


def kpi_card(label, value, tone=""):  # >> FUNZIONE: costruisce un riquadro con un'etichetta e un numero grande, colorato secondo tone; la usano tutte le pagine per i numeri chiave; nella dashboard sono i riquadri come "Last price", "Return", "Volatility (ann.)". HOW TO SAY IT: "kpi_card builds a box with a label and a big number; the label shows an explanation when the mouse is over it."
    """A box with a label and a big number (tone: positive, negative or empty)."""
    return html.Div([  # >> Il chiamante riceve un Div con due Div dentro: ...
        html.Div(label, className="kpi-label", title=HELP.get(label)),  # >> ... l'etichetta, con la classe "kpi-label" e title=HELP.get(label), la spiegazione che compare al passaggio del mouse (None se l'etichetta non è nel dizionario, e allora non compare niente), ...
        html.Div(value, className=f"kpi-value {tone}"),  # >> ... e il valore, con le classi "kpi-value" e quella del colore, per esempio "kpi-value positive".
    ], className="kpi-card")  # >> Chiude il riquadro con la classe CSS "kpi-card".


def key_value_table(rows, signed=()):  # >> FUNZIONE: costruisce una tabella a due colonne da una lista di coppie (etichetta, valore come testo), colorando in verde o rosso i valori delle etichette elencate in signed; la usano equity.py e fixed_income.py; nella dashboard sono le tabelle dei fondamentali e dei dividendi. HOW TO SAY IT: "key_value_table builds a two-column table from label and value pairs, colouring the signed values green or red."
    """Two-column table from a list of (label, value text) pairs."""
    table_rows = []  # >> Lista vuota delle righe della tabella.
    for label, value in rows:  # >> Ciclo sulle coppie, spacchettate in etichetta e valore.
        tone = ""  # >> Nessun colore di partenza.
        if label in signed and value != "n/a":  # >> Se l'etichetta è tra quelle da colorare e il valore non è "n/a", ...
            tone = "negative" if value.startswith("-") else "positive"  # >> ... rosso se il testo inizia con "-", altrimenti verde.
        table_rows.append(html.Tr([  # >> Aggiunge una riga html.Tr con due celle: ...
            html.Td(label, title=HELP.get(label), className="label-cell"),  # >> ... l'etichetta, con la spiegazione al passaggio del mouse e la classe "label-cell", ...
            html.Td(value, className=tone),  # >> ... e il valore, con la classe del colore.
        ]))
    return html.Table(table_rows)  # >> Il chiamante riceve la tabella html.Table con tutte le righe.


def grid_table(header, rows, header_titles=None, row_titles=None, class_name=None):  # >> FUNZIONE: costruisce una tabella con una riga di intestazione e più colonne; header_titles sono i suggerimenti delle intestazioni, row_titles quelli delle righe, class_name la classe CSS (per esempio "perf-table" per colonne numeriche uguali); la usano tutte le pagine per le tabelle grandi; nella dashboard sono le tabelle della panoramica, delle statistiche e del confronto. HOW TO SAY IT: "grid_table builds a table with a header row and many columns, with optional tooltips on the headings and on the rows."
    """Table with a header row and several columns.

    header_titles: {header: tooltip} shown when the mouse is over a column heading.
    row_titles:    list of tooltips, one per row (None = no tooltip).
    class_name:    CSS class of the table (e.g. "perf-table": equal numeric columns).
    """
    header_titles = header_titles or {}  # >> Se non ci sono suggerimenti delle intestazioni usa un dizionario vuoto, così .get non dà errore.
    row_titles = row_titles or [None] * len(rows)  # >> Se non ci sono suggerimenti delle righe usa una lista di None lunga quanto le righe: [None] * 3 dà [None, None, None].
    return html.Table(className=class_name, children=[  # >> Il chiamante riceve una html.Table con la classe scelta e due figli: ...
        html.Thead(html.Tr([html.Th(h, title=header_titles.get(h)) for h in header])),  # >> ... l'intestazione html.Thead, con una riga di celle html.Th, una per colonna, ognuna con il suo suggerimento, ...
        html.Tbody([html.Tr([html.Td(cell) for cell in row], title=title)  # >> ... e il corpo html.Tbody, con una riga html.Tr per ogni riga di dati, una cella html.Td per ogni valore e il suggerimento della riga; ...
                    for row, title in zip(rows, row_titles)]),  # >> ... zip(rows, row_titles) accoppia ogni riga con il suo suggerimento.
    ])