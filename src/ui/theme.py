"""Look of all the charts (Plotly): colors, font, grid, hover.

Importing this file is enough: it sets the template used by every figure of the
platform. To change the style of all the charts, change only this file.
"""
import plotly.graph_objects as go  # >> Importa plotly.graph_objects con il nome go, la parte di Plotly che costruisce figure e "template" (go.layout.Template).
import plotly.io as pio  # >> Importa plotly.io con il nome pio, dove Plotly tiene l'elenco dei template disponibili e quello usato di default.

FONT = "Poppins, Segoe UI, system-ui, sans-serif"   # same font as assets/style.css  # >> Crea FONT, l'elenco dei caratteri da usare nei grafici: Poppins e, se manca sul computer, i successivi; come dice il commento degli autori è lo stesso carattere di assets/style.css, così grafici e pagina hanno lo stesso aspetto.
INK = "#13222c"  # >> Crea INK, il colore del testo, un blu quasi nero in codice esadecimale (#rrggbb).
MUTED = "#64737f"  # >> Crea MUTED, un grigio per i numeri degli assi, meno evidente del testo principale.
GRID = "#e6eaed"  # >> Crea GRID, un grigio chiarissimo per le linee della griglia.

# colors of the series, in order: first line, second line, ...
COLORWAY = ["#0f766e", "#9fb3bf", "#c9852b", "#4a6fa5", "#8e5a8a", "#6b8f3c"]  # >> Crea COLORWAY, la lista dei colori delle serie: come dice il commento degli autori la prima linea di un grafico è verde petrolio, la seconda grigio-azzurra e così via; così tutti i grafici usano gli stessi colori nello stesso ordine.

# A "template" is a set of default layout options applied to every figure.
pio.templates["platform"] = go.layout.Template(  # >> Registra nel dizionario dei template di Plotly un nuovo template chiamato "platform"; come spiega il commento degli autori, un template è un insieme di opzioni di aspetto applicate automaticamente a ogni figura, così non vanno ripetute in ogni grafico.
    layout=dict(  # >> Le opzioni riguardano il layout della figura, scritte come dizionario sulle righe seguenti.
        font=dict(family=FONT, size=13, color=INK),  # >> Il carattere del testo: famiglia FONT, dimensione 13 e colore INK.
        colorway=COLORWAY,  # >> I colori delle serie, nell'ordine di COLORWAY.
        paper_bgcolor="rgba(0,0,0,0)",  # >> Lo sfondo esterno della figura trasparente (rgba con trasparenza 0), così prende il colore del pannello della pagina.
        plot_bgcolor="white",  # >> Lo sfondo dell'area del grafico bianco.
        margin=dict(l=56, r=20, t=56, b=40),  # >> I margini in pixel: sinistro 56 (spazio per i numeri dell'asse y), destro 20, alto 56 (per il titolo) e basso 40.
        title=dict(x=0, xanchor="left", font=dict(size=16)),  # >> Il titolo allineato a sinistra (x=0 e xanchor="left") con carattere di 16.
        hovermode="x unified",  # >> hovermode="x unified": passando il mouse compare un solo riquadro con i valori di TUTTE le linee in quella data, comodo per confrontare prezzo e medie mobili.
        hoverlabel=dict(font=dict(family=FONT)),  # >> Anche il riquadro del suggerimento usa il carattere FONT.
        xaxis=dict(showgrid=False, linecolor=GRID, zeroline=False,  # >> L'asse x senza griglia verticale, con la linea dell'asse grigia e senza la linea dello zero; ...
                   tickfont=dict(color=MUTED)),  # >> ... i numeri dell'asse x in grigio.
        yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)",  # >> L'asse y con la griglia orizzontale grigia, senza la linea dello zero e con la linea dell'asse invisibile; ...
                   tickfont=dict(color=MUTED), title=dict(font=dict(color=MUTED))),  # >> ... numeri e titolo dell'asse y in grigio.
        legend=dict(orientation="h", y=1.08, x=0),  # >> La legenda in orizzontale (orientation="h"), sopra il grafico (y=1.08, cioè poco sopra l'area del grafico) e allineata a sinistra.
    )
)
pio.templates.default = "plotly_white+platform"  # >> Imposta il template di default di tutte le figure: "plotly_white+platform" combina il template chiaro di Plotly con il nostro, che ha la precedenza; è questa riga che fa sì che, come dice la docstring, basti importare questo file (lo fa ui/app.py) perché tutti i grafici abbiano lo stesso stile.