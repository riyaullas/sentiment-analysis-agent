"""Overview — Intelligence Lab prototype (Phase 4). Every number comes from the existing analytics functions."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lab
import ui
from common import tickets
from lab.charts import CONFIG, style
from lab.core3d import sentinel_core
from sentiment_agent.analytics import insights as I
from sentiment_agent.analytics import queries as Q


P = lab.pal()
df = tickets()
k = Q.kpis(df)
fb = df[df["has_feedback"]]                 # customer sentiment exists only where the customer commented
n = max(1, k["with_feedback"])
n_none = k["tickets"] - k["with_feedback"]
counts = fb["sentiment"].value_counts().reindex(lab.SENTIMENT_ORDER, fill_value=0)
shares = (counts / n).to_dict()
weekly = Q.weekly_trend(df)
anomalies = Q.anomalies(weekly)

# ---------------------------------------------------------------- boot sequence (first visit in this session)
if not st.session_state.get("lab_booted"):
    st.session_state["lab_booted"] = True
    st.html(
        '<div class="lab-boot" aria-hidden="true"><div class="lab-boot-inner">'
        '<div class="lab-boot-mark">Sentiment<br>analysis <span>agent</span></div>'
        f'<div class="lab-boot-line"><span>LOAD TICKET STORE</span><b>{k["tickets"]:,} RECORDS</b></div>'
        f'<div class="lab-boot-line"><span>ATTACH PREDICTIONS</span><b>ROBERTA · RULES V1.1</b></div>'
        f'<div class="lab-boot-line"><span>INDEX SIGNALS</span><b>{int(fb["dissatisfaction_score"].gt(0).sum()):,} FLAGGED</b></div>'
        f'<div class="lab-boot-line"><span>SCAN WEEKLY BASELINE</span><b>{len(anomalies)} ANOMALIES</b></div>'
        '<div class="lab-boot-line"><span>CALIBRATE CORE</span><b>READY</b></div>'
        '<div class="lab-boot-bar"><i></i></div></div></div>')

# ---------------------------------------------------------------- hero: title + readouts | Sentinel Core
left, right = st.columns([7, 5], gap="large", vertical_alignment="center")
with left:
    st.html(
        '<div class="lab-eyebrow"><span class="lab-live">LIVE</span><span><b>[SAA]</b> INTELLIGENCE LAB</span>'
        '<span>/ MONITOR / OVERVIEW</span></div>'
        '<h1 class="lab-title">Signal<br>command <span>/</span></h1>'
        '<p class="lab-sub">How customers feel about IT support, read from their follow-up comments '
        f'({k["with_feedback"]:,} of {k["tickets"]:,} tickets have one). Orange marks what needs a human.</p>'
        '<div class="lab-chips"><span class="lab-chip">Synthetic demo data · 1,000 tickets</span>'
        '<span class="lab-chip signal">Model predictions · not human labels</span></div>')
    open_hu = k["open_highly_unsatisfied"]
    st.html(
        '<div class="lab-readouts" style="margin-top:22px">'
        f'<div class="lab-readout"><div class="k">Tickets</div><div class="v">{k["tickets"]:,}</div>'
        f'<div class="c">{k["open"]:,} open</div></div>'
        f'<div class="lab-readout"><div class="k">Dissatisfied</div><div class="v">{k["dissatisfied_share"]:.0%}</div>'
        f'<div class="c">of {k["with_feedback"]:,} with feedback</div></div>'
        f'<div class="lab-readout"><div class="k">SLA breached</div><div class="v">{k["sla_breach_rate"]:.0%}</div>'
        f'<div class="c">{int(df["sla_breached"].sum()):,} of {k["tickets"]:,} tickets</div></div>'
        f'<div class="lab-readout alert"><div class="k">Needs attention</div><div class="v">{open_hu:,}</div>'
        '<div class="c">open · highly unsat.</div></div></div>')
with right:
    with st.container(key="lab-panel-1-core"):
        st.html('<div class="lab-label"><span><b>[01]</b>Sentinel core</span>'
                f'<span class="lab-meta">ring = mix of {n:,} comments</span></div>')
        sentinel_core(shares, height=400, key="overview_core")
        st.html('<div class="lab-legend">' + "".join(
            f'<div><i style="background:{P["sentiment"][s]}"></i>{lab.LABELS[s]}<b>{shares[s]:.0%}</b></div>'
            for s in lab.SENTIMENT_ORDER) + "</div>"
            f'<p class="lab-note">{n_none:,} tickets have no customer comment, so no customer sentiment; they are '
            'left out of every share on this page.</p>')

# ---------------------------------------------------------------- distribution (selectable) + drill-down
FOCUS_KEY = "lab_focus"
st.session_state.setdefault(FOCUS_KEY, "highly_unsatisfied")


def _on_select() -> None:
    cd = ui.selected_customdata(st.session_state.get("lab_dist"))
    if cd:
        st.session_state[FOCUS_KEY] = cd[0]


a, b = st.columns([3, 2], gap="medium")
with a:
    with st.container(key="lab-panel-2-dist"):
        st.html('<div class="lab-label"><span><b>[02]</b>Signal distribution</span>'
                f'<span class="lab-meta">{n:,} tickets with feedback · click a bar</span></div>')
        order = lab.SENTIMENT_ORDER[::-1]
        focus = st.session_state[FOCUS_KEY]
        fig = go.Figure(go.Bar(
            y=[lab.LABELS[s] for s in order], x=[counts[s] for s in order], orientation="h",
            marker=dict(color=[P["sentiment"][s] for s in order],
                        line=dict(color=[P["ink"] if s == focus else "rgba(0,0,0,0)" for s in order], width=2)),
            text=[f"{counts[s]:,}  ·  {shares[s]:.0%}" for s in order], textposition="outside", cliponaxis=False,
            customdata=[[s] for s in order], hovertemplate="%{y}: %{x:,} tickets<extra></extra>"))
        style(fig, height=250).update_xaxes(visible=False, range=[0, counts.max() * 1.35]).update_layout(dragmode=False)
        fig.update_yaxes(showgrid=False)
        st.plotly_chart(fig, key="lab_dist", on_select=_on_select, selection_mode="points", config=CONFIG,
                        width="stretch")
        st.segmented_control("Inspect", lab.SENTIMENT_ORDER, format_func=lambda s: lab.LABELS[s].upper(),
                             key=FOCUS_KEY, label_visibility="collapsed", width="stretch")
with b:
    focus = st.session_state[FOCUS_KEY] or "highly_unsatisfied"
    sub = df[df["sentiment"] == focus]
    with st.container(key="lab-panel-3-focus"):
        st.html(f'<div class="lab-label"><span><b>[03]</b>Inspect · {ui.esc(lab.LABELS[focus])}</span>'
                f'<span class="lab-meta">from {len(sub):,} tickets</span></div>')
        top_cat = sub["category"].value_counts()
        cat_share = (sub["category"].value_counts() / fb["category"].value_counts()).dropna().sort_values(ascending=False)
        reasons = sub["reasons"].fillna("").str.split(",").explode()
        reasons = reasons[reasons != ""].value_counts()
        pairs = [("Share with feedback", f"{len(sub) / n:.0%}"),
                 ("Still open", f"{int(sub['is_open'].sum()):,}"),
                 ("SLA breached", f"{sub['sla_breached'].mean():.0%}" if len(sub) else "—"),
                 ("Most tickets", f"{top_cat.index[0]} ({top_cat.iloc[0]})" if len(top_cat) else "—"),
                 ("Highest rate", f"{cat_share.index[0]} ({cat_share.iloc[0]:.0%} of its tickets with feedback)" if len(cat_share) else "—"),
                 ("Top signal", ui.SIGNAL_NAMES.get(reasons.index[0], reasons.index[0]) if len(reasons) else
                  "none (signals are checked on negative texts only)")]
        st.html(f'<div class="lab-big">{len(sub):,}<small>TICKETS</small></div>'
                '<dl class="lab-dl">' + "".join(f"<dt>{ui.esc(x)}</dt><dd>{ui.esc(y)}</dd>" for x, y in pairs) + "</dl>"
                '<p class="lab-note">Open and SLA figures describe synthetic tickets. The generator makes '
                'dissatisfied comments likelier after SLA breaches and reopens, so differences between sentiments '
                'in these figures are built into the demo data.</p>')

# ---------------------------------------------------------------- weekly volume with anomaly beacons + matrix
c, d = st.columns([3, 2], gap="medium")
with c:
    with st.container(key="lab-panel-4-weekly"):
        st.html('<div class="lab-label"><span><b>[04]</b>Weekly volume · anomaly beacons</span>'
                f'<span class="lab-meta">{len(anomalies)} unusual weeks (robust z &gt; 2)</span></div>')
        dis = weekly["negative"] + weekly["highly_unsatisfied"]
        fig = go.Figure()
        fig.add_bar(x=weekly["week"], y=weekly["all_tickets"], name="All tickets", marker_color=P["grid"],
                    hovertemplate="Week of %{x|%d %b}: %{y} tickets<extra></extra>")
        fig.add_bar(x=weekly["week"], y=dis, name="Dissatisfied", marker_color=P["sentiment"]["negative"],
                    hovertemplate="Week of %{x|%d %b}: %{y} dissatisfied<extra></extra>")
        if not anomalies.empty:
            fig.add_scatter(x=anomalies["week"], y=anomalies["all_tickets"] + weekly["all_tickets"].max() * 0.08, mode="markers",
                            name="Anomaly", marker=dict(symbol="triangle-down", size=13, color=P["signal"]),
                            hovertemplate="Anomalous week of %{x|%d %b %Y}<extra></extra>")
        style(fig, height=280, legend=True).update_layout(barmode="overlay", bargap=0.18)
        st.plotly_chart(fig, key="lab_weekly", config=CONFIG, width="stretch")
        st.html('<p class="lab-note">Grey: all tickets opened that week. Charcoal: those whose customer comment is '
                'negative or highly unsatisfied. Beacons mark weeks with unusually many dissatisfied comments; the three '
                'tallest weeks are the incident waves built into the demo data.</p>')
with d:
    with st.container(key="lab-panel-5-matrix"):
        st.html('<div class="lab-label"><span><b>[05]</b>Category × priority</span>'
                '<span class="lab-meta">dissatisfied share</span></div>')
        g = df.groupby(["category", "priority"]).agg(n=("is_dissatisfied", "count"), share=("is_dissatisfied", "mean"))
        mat = g["share"].where(g["n"] >= 10).unstack()
        nn = g["n"].unstack().reindex_like(mat).fillna(0).astype(int)
        mat = mat.loc[mat.mean(axis=1).sort_values(ascending=False).index]
        nn = nn.loc[mat.index]
        fig = go.Figure(go.Heatmap(
            z=mat.values, x=[f"P{c_.split(' - ')[0]}" for c_ in mat.columns], y=list(mat.index), customdata=nn.values,
            # starts at a visible grey so low values never look like the blank (n < 10) cells
            colorscale=[[0, P["grid"]], [0.5, P["sentiment"]["neutral"]], [1, P["signal"]]], zmin=0.3, zmax=0.8,
            xgap=2, ygap=2, colorbar=dict(thickness=8, tickformat=".0%", outlinewidth=0, len=0.9),
            hovertemplate="%{y} · %{x}: %{z:.0%} dissatisfied (n=%{customdata})<extra></extra>", hoverongaps=False))
        style(fig, height=300, x="PRIORITY (P1 = CRITICAL)").update_yaxes(autorange="reversed", showgrid=False)
        fig.update_xaxes(tickangle=0, side="bottom")
        st.plotly_chart(fig, key="lab_matrix", config=CONFIG, width="stretch")
        st.html('<p class="lab-note">Share of tickets with customer feedback. Blank cells have fewer than 10 such '
                'tickets, so no rate is shown. Higher shares on P1–P2 are built into the synthetic data. Teams are not shown separately: in this '
                'demo data each category is handled by exactly one team.</p>')

# ---------------------------------------------------------------- findings
with st.container(key="lab-panel-6-findings"):
    st.html('<div class="lab-label"><span><b>[06]</b>Findings</span>'
            '<span class="lab-meta">computed from the data · associations, not causes · synthetic data</span></div>')
    items = [ui._bold(i["text"]) for i in I.overview_insights(df)]
    st.html('<ol class="lab-findings">' + "".join(f"<li><span>{t}</span></li>" for t in items) + "</ol>")
