"""Look of all the charts (Plotly): colors, font, grid, hover.

Importing this file is enough: it sets the template used by every figure of the
platform. To change the style of all the charts, change only this file.
"""
import plotly.graph_objects as go
import plotly.io as pio

FONT = "Poppins, Segoe UI, system-ui, sans-serif"   # same font as assets/style.css
INK = "#13222c"
MUTED = "#64737f"
GRID = "#e6eaed"

# colors of the series, in order: first line, second line, ...
COLORWAY = ["#0f766e", "#9fb3bf", "#c9852b", "#4a6fa5", "#8e5a8a", "#6b8f3c"]

# A "template" is a set of default layout options applied to every figure.
pio.templates["platform"] = go.layout.Template(
    layout=dict(
        font=dict(family=FONT, size=13, color=INK),
        colorway=COLORWAY,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="white",
        margin=dict(l=56, r=20, t=56, b=40),
        title=dict(x=0, xanchor="left", font=dict(size=16)),
        hovermode="x unified",
        hoverlabel=dict(font=dict(family=FONT)),
        xaxis=dict(showgrid=False, linecolor=GRID, zeroline=False,
                   tickfont=dict(color=MUTED)),
        yaxis=dict(gridcolor=GRID, zeroline=False, linecolor="rgba(0,0,0,0)",
                   tickfont=dict(color=MUTED), title=dict(font=dict(color=MUTED))),
        legend=dict(orientation="h", y=1.08, x=0),
    )
)
pio.templates.default = "plotly_white+platform"