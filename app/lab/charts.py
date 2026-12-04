"""Plotly styling for the lab: technical, monospaced, transparent, one signal colour."""
from __future__ import annotations

from . import MONO, pal

CONFIG = {"displayModeBar": False, "displaylogo": False, "responsive": True}


def style(fig, *, height: int = 300, legend: bool = False, x: str | None = None, y: str | None = None):
    p = pal()
    fig.update_layout(
        height=height, margin=dict(l=4, r=10, t=8 if not legend else 30, b=4), showlegend=legend,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=MONO, size=11, color=p["ink3"]),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title_text="",
                    font=dict(family=MONO, size=10, color=p["ink2"])),
        hoverlabel=dict(bgcolor=p["panel"], bordercolor=p["ink"], font=dict(family=MONO, size=11, color=p["ink"])),
        xaxis_title=x, yaxis_title=y, bargap=0.32,
    )
    fig.update_xaxes(showgrid=False, zeroline=False, linecolor=p["grid"], tickcolor=p["grid"], ticks="outside",
                     ticklen=4, automargin=True, title_font=dict(family=MONO, size=10, color=p["ink3"]))
    fig.update_yaxes(gridcolor=p["grid"], griddash="dot", zeroline=False, linecolor=p["grid"], automargin=True,
                     title_font=dict(family=MONO, size=10, color=p["ink3"]))
    return fig
