"""Design system for the web app: tokens, theme, labels, chart style and shared components.

Presentation only. Nothing here changes data or analysis results; it only decides how they are shown.
All visual styling lives in app/assets/theme.css; pages compose the components below and add no CSS.
"""
from __future__ import annotations

import html
import json
import re
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
import streamlit as st

ASSETS = Path(__file__).resolve().parent / "assets"

SENTIMENT_ORDER = ["positive", "neutral", "negative", "highly_unsatisfied"]
LABEL_NAMES = {"positive": "Positive", "neutral": "Neutral", "negative": "Negative",
               "highly_unsatisfied": "Highly unsatisfied", "no_feedback": "No customer feedback",
               "unclear": "Unclear"}   # human annotation label only (excluded from gold)
SENTIMENT_LABEL_ORDER = [LABEL_NAMES[s] for s in SENTIMENT_ORDER]
# charts that show every ticket (not only those with feedback) append this last, in a muted colour
ALL_TICKETS_LABEL_ORDER = SENTIMENT_LABEL_ORDER + [LABEL_NAMES["no_feedback"]]

# Intelligence Lab palette (docs/design/intelligence_lab_proposal.md): orange means "needs attention", so it marks
# highly unsatisfied; the other sentiments differ in lightness. Values mirror app/lab/__init__.py and the
# --sa-* tokens in theme.css (tests/test_ui.py checks parity and contrast).
_PALETTE = {
    "light": {
        "sentiment": {"positive": "#2F6F55", "neutral": "#85827B", "negative": "#3A3733",
                      "highly_unsatisfied": "#F04A0C"},
        "accent": "#141414", "accent_2": "#85827B", "signal": "#F04A0C", "grid": "rgba(20,20,20,0.10)",
        "muted": "#6B6862", "sequential": ["#ECE9E2", "#C9C4BA", "#85827B", "#C2410C", "#F04A0C"],
    },
    "dark": {
        "sentiment": {"positive": "#5FBF94", "neutral": "#8E8B84", "negative": "#E9E4D9",
                      "highly_unsatisfied": "#FF6A2B"},
        "accent": "#F1EEE6", "accent_2": "#8E8B84", "signal": "#FF6A2B", "grid": "rgba(241,238,230,0.09)",
        "muted": "#A29E95", "sequential": ["#242220", "#3D3A36", "#8E8B84", "#E0581C", "#FF6A2B"],
    },
}

SIGNAL_NAMES = {
    "strong_negative": "Strong negativity", "escalation": "Escalation language",
    "repeated_contact": "Repeated contact", "profanity": "Profanity",
    "exclamations": "Repeated exclamation marks", "urgency": "Urgency", "shouting": "Shouting (capitals)",
    "threat_or_escalation": "Threat to leave or escalate", "intense_language": "Intense wording",
    "harsh_words": "Harsh words", "mild_profanity": "Mild profanity",
}
SIGNAL_HELP = {
    "Strong negativity": "The model's probability of negative is at least 0.85.",
    "Escalation language": "Words such as escalate, manager, complaint, unacceptable, fed up.",
    "Repeated contact": "Phrases such as 'still not', 'third time', 'several calls', 'for days' (Needs review also "
                        "counts 'again').",
    "Profanity": "Strong swear words.",
    "Threat to leave or escalate": "Switching provider, cancelling, legal action, 'never again', asking for a manager.",
    "Intense wording": "An intensifier with a strong feeling, such as 'extremely disappointed'.",
    "Harsh words": "Words such as worst, terrible, ridiculous, unacceptable, rude.",
    "Mild profanity": "Words such as sucks, crap, damn, WTF.",
    "Repeated exclamation marks": "Three or more '!' or '?!'.",
    "Urgency": "Words such as urgent, immediately, can't work, production down.",
    "Shouting (capitals)": "Several words written in capitals, or a run of angry emoji.",
}

COLUMN_NAMES = {
    "number": "Ticket", "opened_at": "Opened", "priority": "Priority", "state": "State", "category": "Category",
    "assignment_group": "Assignment group", "sentiment": "Sentiment", "signals": "Signals (n)",
    "reasons": "Signals", "customer_comment": "Customer comment", "short_description": "Summary",
    "confidence": "Model confidence", "cluster": "Group", "top_terms": "Top terms", "tickets": "Tickets",
    "main_category": "Main category", "dissatisfied_share": "Dissatisfied", "highly_unsatisfied": "Highly unsatisfied",
    "reopened": "Reopened", "peak_week": "Peak week", "peak_week_tickets": "Tickets in peak week",
    "example": "Example ticket", "week": "Week", "total": "Tickets", "dissatisfied": "Dissatisfied tickets",
    "robust_z": "Robust z-score",
}

CHART_CONFIG = {"displayModeBar": False, "displaylogo": False, "responsive": True}

# Streamlit keeps the visitor's theme choice in localStorage under this key (per first-loaded path, version 2).
# The in-app switcher writes the same value Streamlit's own Settings menu writes. tests/test_ui.py fails if a
# Streamlit upgrade changes the key.
THEME_STORAGE_KEY = "stActiveTheme-{path}-v2"
PAGE_PATHS = ["", "tracker", "recurring", "trends", "explorer", "analyse", "research", "evaluation", "about"]


# ---------------------------------------------------------------- theme
def theme_type() -> str:
    """'light' or 'dark', as reported by the browser session (light if unknown)."""
    try:
        kind = st.context.theme.type
    except Exception:  # noqa: BLE001 - not available outside a browser session (e.g. AppTest)
        kind = None
    return kind if kind in _PALETTE else "light"


def palette() -> dict:
    return _PALETTE[theme_type()]


def _stylesheet() -> str:
    return (ASSETS / "theme.css").read_text(encoding="utf-8")  # ~15 KB; read per run so edits apply live


_THEME_SYNC_JS = """
(function () {
  if (window.__saThemeSync) return;
  function lum(c) { var m = (c || '').match(/\\d+(\\.\\d+)?/g); if (!m) return 1;
    return (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255; }
  function sync() {
    var app = document.querySelector('[data-testid="stApp"]'); if (!app) return;
    // text colour, NOT background: the Lab stylesheet paints the background from this very attribute
    var t = lum(getComputedStyle(app).color) > 0.5 ? 'dark' : 'light';
    if (document.documentElement.dataset.saTheme !== t) document.documentElement.dataset.saTheme = t;
  }
  sync(); window.__saThemeSync = setInterval(sync, 400);
})();
"""


def inject_theme() -> None:
    """Load the design system once per run: stylesheet + a tiny script that publishes the active theme."""
    # st.html's sanitiser drops <style>; st.markdown with raw HTML is the supported way to ship a stylesheet.
    lab_css = (ASSETS / "lab.css").read_text(encoding="utf-8")      # Intelligence Lab layer, on every page
    st.markdown(f"<style>{_stylesheet()}\n{lab_css}</style>", unsafe_allow_html=True)
    st.html(f"<script>{_THEME_SYNC_JS}</script>", unsafe_allow_javascript=True)


def _apply_theme_js(choice: str) -> str:
    value = json.dumps(choice)  # "Light" | "Dark" | "System", exactly as Streamlit stores it
    slugs = json.dumps([p for p in PAGE_PATHS if p])
    return f"""
(function () {{
  var v = {value}, slugs = {slugs}, cur = window.location.pathname;
  var base = cur.replace(new RegExp('/(' + slugs.join('|') + ')/?$'), '').replace(/\\/$/, '');
  var paths = [cur, base + '/', base || '/'];
  slugs.forEach(function (s) {{ paths.push(base + '/' + s); }});
  paths.forEach(function (p) {{ try {{ localStorage.setItem('stActiveTheme-' + p + '-v2', JSON.stringify(v)); }} catch (e) {{}} }});
  window.location.reload();
}})();
"""


def _on_theme_change() -> None:
    st.session_state["sa_theme_pending"] = st.session_state.get("sa_theme_choice")


def theme_switcher() -> None:
    """Light / Dark / System switch. Uses Streamlit's own stored preference, then reloads to apply it."""
    current = theme_type().capitalize()
    st.segmented_control("Theme", ["Light", "Dark", "System"], default=current, key="sa_theme_choice",
                         format_func=lambda o: {"Light": ":material/light_mode: Light",
                                                "Dark": ":material/dark_mode: Dark",
                                                "System": ":material/contrast: Auto"}[o],
                         on_change=_on_theme_change, width="stretch",
                         help="Light, dark, or follow your device setting. The page reloads to apply it.")
    pending = st.session_state.pop("sa_theme_pending", None)
    if pending:
        st.html(f"<script>{_apply_theme_js(pending)}</script>", unsafe_allow_javascript=True)


# ---------------------------------------------------------------- labels
def pretty(cat: str) -> str:
    return LABEL_NAMES.get(cat, cat)


def sentiment_colors() -> dict:
    """Colour map keyed by display label (e.g. 'Highly unsatisfied'), plus a muted colour for tickets without
    customer feedback (no customer sentiment)."""
    p = palette()
    return {**{LABEL_NAMES[k]: v for k, v in p["sentiment"].items()}, LABEL_NAMES["no_feedback"]: p["sequential"][1]}


def signals_text(reasons) -> str:
    """'strong_negative,escalation' or ['escalation'] -> 'Strong negativity, Escalation language'."""
    if reasons is None or (isinstance(reasons, float) and pd.isna(reasons)):
        return ""
    items = reasons.split(",") if isinstance(reasons, str) else list(reasons)
    return ", ".join(SIGNAL_NAMES.get(r.strip(), r.strip()) for r in items if r and r.strip())


def signal_names(reasons) -> list[str]:
    text = signals_text(reasons)
    return [s for s in text.split(", ") if s]


def for_display(df: pd.DataFrame) -> pd.DataFrame:
    """A copy with readable values and column headers, for tables only."""
    out = df.copy()
    for col in ("sentiment", "model_label"):
        if col in out:
            out[col] = out[col].map(lambda v: pretty(v) if isinstance(v, str) else v)
    if "reasons" in out:
        out["reasons"] = out["reasons"].map(signals_text)
    return out.rename(columns=COLUMN_NAMES)


# ---------------------------------------------------------------- chart style
MONO = 'ui-monospace, "Cascadia Mono", "SF Mono", "Segoe UI Mono", Consolas, monospace'


def style(fig, *, x: str | None = None, y: str | None = None, legend: bool = True, height: int | None = None):
    """Shared Lab chart style: transparent, monospaced, thin dotted technical grid. Axis titles in plain words."""
    pal = palette()
    ink = "#141414" if theme_type() == "light" else "#F1EEE6"
    panel = "#FBFAF7" if theme_type() == "light" else "#1A1918"
    fig.update_layout(
        xaxis_title=x.upper() if x else None, yaxis_title=y.upper() if y else None, showlegend=legend,
        legend_title_text="",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(family=MONO, size=10)),
        margin=dict(l=4, r=10, t=32 if legend else 8, b=4),
        hoverlabel=dict(bgcolor=panel, bordercolor=ink, font=dict(family=MONO, size=11, color=ink)),
        hovermode="closest", bargap=0.3, font=dict(family=MONO, size=11, color=pal["muted"]),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=height or 320,
    )
    fig.update_xaxes(automargin=True, tickangle=0, showgrid=False, zeroline=False, linecolor=pal["grid"],
                     ticks="outside", ticklen=4, tickcolor=pal["grid"], title_font=dict(family=MONO, size=10))
    fig.update_yaxes(automargin=True, gridcolor=pal["grid"], griddash="dot", zeroline=False,
                     title_font=dict(family=MONO, size=10))
    return fig


def selected_customdata(state) -> list | None:
    """customdata of the first selected point of a Plotly selection event (st.session_state[chart_key]).

    The event may carry customdata as a list or as an index-keyed mapping, depending on how it was built."""
    pts = ((state or {}).get("selection") or {}).get("points") or []
    cd = pts[0].get("customdata") if pts else None
    if isinstance(cd, dict):
        cd = [cd[k] for k in sorted(cd, key=lambda k: int(k))]
    if cd is not None and not isinstance(cd, (list, tuple)):
        cd = [cd]
    return list(cd) if cd else None


def chart(fig, container=None, *, key: str | None = None) -> None:
    """Render a chart. A title set on the figure is shown as text above it (cards pass their own title)."""
    target = container or st
    title = fig.layout.title.text
    if title:
        target.markdown(f"**{title}**")
        fig.update_layout(title_text=None)
    target.plotly_chart(fig, width="stretch", config=CHART_CONFIG, theme="streamlit", key=key)


# ---------------------------------------------------------------- components
DATA_SOURCES = {
    "synthetic": (":violet-badge[:material/science: Synthetic demo data]",
                  "1,000 synthetic ServiceNow-style tickets generated for this proof of concept. They are not real "
                  "incidents. Sentiment is the model's prediction and is never used to claim real-world accuracy."),
    "real": (":blue-badge[:material/public: Real data · TWCS 2017]",
             "Customer Support on Twitter (Kaggle, CC BY-NC-SA 4.0). Aggregates only: no tweet text, IDs or "
             "authors are published."),
}
PREDICTION_BADGE = ":orange-badge[:material/psychology: Model predictions, not human labels]"
# Badge colour slots are remapped to the Lab palette in config.toml: blue = charcoal, red = signal orange.
BADGE_COLORS = {"positive": "green", "neutral": "gray", "negative": "blue", "highly_unsatisfied": "red"}


def esc(text) -> str:
    return html.escape("" if text is None else str(text))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:40] or "x"


CURRENT_SECTION: str | None = None  # set by the shell from the navigation group of the running page


PAGE_CODES = {"Overview": "01", "Dissatisfaction tracker": "02", "Recurring issues": "03", "Trends & anomalies": "04",
              "Ticket explorer": "05", "Analyse text": "06", "Real-data insights": "07", "Model evaluation": "08",
              "About": "09"}


def page_header(title: str, subtitle: str, *, section: str | None = None, source: str | None = None,
                badges: tuple[str, ...] = (), display: str | None = None) -> None:
    """Lab page header: indexed monospace eyebrow, oversized title, subtitle, data-source disclosure and badges.

    `display` optionally overrides the big title text (HTML-escaped; a "|" becomes a line break)."""
    section = section or CURRENT_SECTION
    code = PAGE_CODES.get(title, "--")
    big = esc(display or title).replace("|", "<br>")
    with st.container(key="sa-header"):
        st.html(f'<div class="lab-eyebrow"><span><b>[{code}]</b> INTELLIGENCE LAB</span>'
                f'<span>/ {esc((section or "").upper())} / {esc(title.upper())}</span></div>'
                f'<h1 class="lab-title lab-title-page">{big}<span> /</span></h1>'
                f'<p class="lab-sub">{esc(subtitle)}</p>'
                + (f'<div class="lab-disclosure">{esc(DATA_SOURCES[source][1])}</div>' if source else ""))
        if source or badges:
            st.markdown(" ".join(([DATA_SOURCES[source][0]] if source else []) + list(badges)))


@contextmanager
def card(key: str, title: str | None = None, description: str | None = None, *, accent: bool = False,
         container=None):
    """A surface card. Title and description are rendered inside; content goes in the `with` block."""
    parent = container or st
    with parent.container(key=f"sa-card{'-accent' if accent else ''}-{_slug(key)}"):
        if title or description:
            st.html((f'<p class="sa-card-title">{esc(title)}</p>' if title else "")
                    + (f'<p class="sa-card-desc">{esc(description)}</p>' if description else ""))
        yield


def chart_card(key: str, title: str, description: str, fig, *, container=None, on_select=None,
               chart_key: str | None = None) -> None:
    """A chart inside a card, with a plain-language description (also the text alternative of the chart).
    on_select (a callback) makes the chart selectable; the selection is in st.session_state[chart_key]."""
    with card(key, title, description, container=container):
        if on_select is None:
            chart(fig, key=chart_key or f"sa-chart-{_slug(key)}")
        else:
            st.plotly_chart(fig, width="stretch", config=CHART_CONFIG, theme="streamlit",
                            key=chart_key or f"sa-chart-{_slug(key)}", on_select=on_select,
                            selection_mode=("points", "box"))


def kpi_row(cards: list[dict], *, key: str = "main", tone: str | None = None) -> None:
    """KPI cards that wrap on narrow screens. Each card: label, value, optional context, help and tone
    ('positive' | 'neutral' | 'negative' | 'highly' | 'accent'), which colours the card's top edge."""
    with st.container(horizontal=True, gap="small", key=f"sa-kpirow{min(len(cards), 5)}-{_slug(key)}"):
        for i, c in enumerate(cards):
            t = c.get("tone") or tone or "plain"
            with st.container(key=f"sa-kpi-{t}-{_slug(key)}-{i}", width="stretch"):
                st.metric(c["label"], c["value"], delta=c.get("context"), delta_color="off", delta_arrow="off",
                          help=c.get("help"), border=True, width="stretch")


def sentiment_badge(cat: str) -> str:
    """Markdown for a coloured sentiment pill."""
    return f":{BADGE_COLORS.get(cat, 'gray')}-badge[{pretty(cat)}]"


def signal_chips(reasons) -> str:
    """Markdown for grey signal chips, or an em dash when no signal fired."""
    names = signal_names(reasons)
    return " ".join(f":gray-badge[{n}]" for n in names) if names else "—"


def _bold(text: str) -> str:
    """Escape text, then turn **x** into <b>x</b>."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(text))


def insights(items: list[str]) -> None:
    """A list of short findings. Text is escaped; **x** marks a figure to emphasise."""
    if items:
        st.html('<ul class="sa-insights">' + "".join(f'<li><span class="sa-ico">→</span><span>{_bold(i)}</span></li>'
                                                     for i in items) + "</ul>")


def detail_list(pairs: list[tuple[str, str]], *, stacked: bool = False) -> None:
    """Label/value pairs. Values are escaped. stacked=True puts each label above its value (narrow cards)."""
    st.html(f'<dl class="sa-dl{" stack" if stacked else ""}">'
            + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in pairs) + "</dl>")


def quote(text: str, meta: str | None = None) -> None:
    """A readable block for long free text (customer comments). Text is escaped, never rendered as markup."""
    st.html(f'<blockquote class="sa-quote">{esc(text)}</blockquote>'
            + (f'<div class="sa-meta" style="margin-top:6px">{esc(meta)}</div>' if meta else ""))


def steps(items: list[tuple[str, str, str]]) -> None:
    """Progress steps: (state 'done'|'current'|'todo', title, description)."""
    icon = {"done": "✓", "current": "•", "todo": ""}
    st.html('<ol class="sa-steps">' + "".join(
        f'<li class="{s}"><span class="sa-step-ico">{icon.get(s, "")}</span><div>'
        f'<div class="sa-step-title">{esc(t)}</div><div class="sa-step-desc">{esc(d)}</div></div></li>'
        for s, t, d in items) + "</ol>")


def prob_bar(p_negative: float, p_neutral: float, p_positive: float) -> None:
    """Stacked bar of the model's three class probabilities (the real model output)."""
    parts = [("neg", "Negative", p_negative), ("neu", "Neutral", p_neutral), ("pos", "Positive", p_positive)]
    bar = "".join(f'<span class="{c}" style="width:{max(0.0, p) * 100:.1f}%"></span>' for c, _, p in parts)
    legend = "".join(f'<span><i class="{c}" style="background:var(--sa-{ {"neg": "negative", "neu": "neutral", "pos": "positive"}[c] })"></i>'
                     f"{n} {p:.2f}</span>" for c, n, p in parts)
    st.html(f'<div class="sa-prob" role="img" aria-label="Negative {p_negative:.2f}, neutral {p_neutral:.2f}, '
            f'positive {p_positive:.2f}">{bar}</div><div class="sa-prob-legend">{legend}</div>')


def _fmt_time(v) -> str:
    t = pd.to_datetime(v, errors="coerce")
    return "—" if pd.isna(t) else f"{t:%d %b %Y, %H:%M}"


def _span(a, b) -> str:
    h = (b - a).total_seconds() / 3600
    return f"+{h:.0f} h" if h < 48 else f"+{h / 24:.1f} d"


def case_timeline(t: pd.Series, *, vertical: bool = False) -> None:
    """Ticket lifecycle from its real timestamps; steps not reached yet are shown as pending, never invented."""
    steps = [("Opened", pd.to_datetime(t.get("opened_at"), errors="coerce")),
             ("Customer comment", pd.to_datetime(t.get("customer_comment_at"), errors="coerce")),
             ("Resolved", pd.to_datetime(t.get("resolved_at"), errors="coerce")),
             ("Closed", pd.to_datetime(t.get("closed_at"), errors="coerce"))]
    if not isinstance(t.get("customer_comment"), str):
        steps = [x for x in steps if x[0] != "Customer comment"]
    nodes, prev = [], None
    for name, when in sorted(steps, key=lambda x: (pd.isna(x[1]), x[1] if not pd.isna(x[1]) else pd.Timestamp.max)):
        done = not pd.isna(when)
        meta = (f"{when:%d %b %Y %H:%M}" + (f" · {_span(prev, when)}" if prev is not None else "")) if done else "pending"
        nodes.append(f'<li class="{"done" if done else "todo"}"><b>{esc(name.upper())}</b><span>{esc(meta)}</span></li>')
        if done:
            prev = when
    state = esc(str(t.get("state", "")).upper())
    st.html(f'<ol class="lab-timeline{" vertical" if vertical else ""}" aria-label="Ticket timeline">{"".join(nodes)}</ol>'
            f'<div class="lab-note">State now: {state}. Times are this ticket&#39;s own timestamps (synthetic demo data).</div>')


def ticket_detail(t: pd.Series, *, key: str = "ticket", stacked: bool = False) -> None:
    """Full, readable view of one ticket: summary, pills, description, customer comment, facts and signals.
    stacked=True puts the facts under the text, for narrow placements such as a side panel."""
    with card(f"detail-{key}", accent=True):
        st.markdown(f"#### {t['number']} · {t['short_description']}")
        has_fb = bool(t.get("has_feedback", isinstance(t.get("customer_comment"), str)))
        st.markdown(" ".join([sentiment_badge(t["sentiment"]), f":gray-badge[{t['priority']}]", f":gray-badge[{t['state']}]",
                              ":red-badge[SLA breached]" if t["sla_breached"] else ":green-badge[SLA met]",
                              f":gray-badge[Reopened ×{int(t['reopen_count'])}]" if t["reopen_count"] else ""]))
        case_timeline(t, vertical=stacked)
        left, right = (st.container(), st.container()) if stacked else st.columns([3, 2], gap="large")
        with left:
            st.caption("Description")
            st.html(f'<p class="sa-body">{esc(t["description"])}</p>')
            st.caption("Customer comment")
            if isinstance(t.get("customer_comment"), str):
                quote(t["customer_comment"], meta=f"Received {_fmt_time(t.get('customer_comment_at'))}")
            else:
                st.markdown("_No customer comment, so there is no customer sentiment for this ticket. The model's "
                            "reading of the problem description is shown as issue tone; it is not counted as "
                            "customer dissatisfaction._")
            review = str(t.get("review_signals") or "")
            if review:
                st.warning(f"**Needs review.** The model rated this comment {pretty(t['model_label']).lower()}, but "
                           f"{len(review.split(','))} dissatisfaction signals are present: {signals_text(review)}. "
                           "The label is unchanged; a person should read the comment.", icon=":material/rule:")
        with right:
            detail_list([
                ("Opened", _fmt_time(t["opened_at"])),
                ("Category", f"{t['category']} · {t.get('subcategory', '') or ''}".strip(" ·")),
                ("Team", t["assignment_group"]), ("Agent", t["assigned_to"]),
                *([("Model label", f"{pretty(t['model_label'])} (confidence {t['confidence']:.2f})"),
                   ("Scored text", "customer comment")] if has_fb else
                  [("Issue tone", f"{pretty(t.get('issue_tone') or t['model_label'])} (problem description, "
                                  "not customer sentiment)")]),
            ])
            st.caption("Dissatisfaction signals")
            st.markdown(signal_chips(t["reasons"]) if has_fb else "— (no customer comment)")


def empty_state(key: str, title: str, body: str, *, icon: str = ":material/hourglass_top:") -> None:
    with card(f"empty-{key}"):
        st.markdown(f"#### {icon} {title}")
        st.markdown(body)


def section(title: str, caption: str | None = None) -> None:
    st.subheader(title)
    if caption:
        st.caption(caption)
