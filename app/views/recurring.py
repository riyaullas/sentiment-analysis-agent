import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import ui
from common import clusters, tickets

ui.page_header("Recurring issues",
               "Groups of tickets with similar wording, which may point to the same underlying problem.",
               source="synthetic", display="Issue|intelligence")
df = tickets()
with st.expander("How the groups are made, and what they are not", icon=":material/help:"):
    st.markdown("Tickets are grouped by the similarity of their summary and description: TF-IDF word weights "
                "(spelling variants such as *Wi-Fi/wifi* or *log in/login* merged), then average-linkage clustering "
                "on cosine distance. **Auto** cuts where the number of groups stays the same over the widest range "
                "of similarity thresholds, so groups reflect real gaps in the wording rather than a fixed count. "
                "The result is deterministic: the same tickets always give the same numbered groups (largest = #1). "
                "A group is a **lead for investigation, not a verified root cause**: the keywords describe what the "
                "tickets have in common, and a problem manager must confirm the cause.  \n"
                "**Flags:** *High volume* means the group is in the top quarter by size. *High dissatisfaction* "
                "means a dissatisfied share at least 10 points above all tickets with a customer comment (shares count "
                "tickets with a comment only; the others have no customer sentiment). *Sharp peak* means at least 40% "
                "of the group's tickets arrived in a single week.")
    n = st.select_slider("Number of groups (advanced)", ["Auto"] + list(range(6, 31)), value="Auto",
                         help="Auto finds the most stable grouping. A fixed number gives narrower (more) or broader "
                              "(fewer) themes.")
summary, labels = clusters(None if n == "Auto" else int(n))
overall = float(df["is_dissatisfied"].mean())
s = summary.copy()
s["peak_share"] = s["peak_week_tickets"] / s["tickets"]
vol_cut = s["tickets"].quantile(0.75)


def flags(r) -> list[str]:
    out = []
    if r["tickets"] >= vol_cut:
        out.append(":violet-badge[High volume]")
    if r["dissatisfied_share"] >= overall + 0.10:
        out.append(":red-badge[High dissatisfaction]")
    if r["peak_share"] >= 0.40:
        out.append(":orange-badge[Sharp peak]")
    return out


s["flags"] = s.apply(flags, axis=1)
s["n_flags"] = s["flags"].map(len)
# Representative example: the ticket closest to the group's centre (computed with the grouping).
s["typical"] = s["example"] + " (" + s["example_number"] + ")"
largest = s.sort_values("tickets", ascending=False).iloc[0]
worst = s.sort_values("dissatisfied_share", ascending=False).iloc[0]
ui.kpi_row([
    {"label": "Issue groups", "value": f"{len(s)}", "context": f"from {len(df):,} tickets", "tone": "accent"},
    {"label": "Flagged groups", "value": f"{int((s['n_flags'] > 0).sum())}", "context": "at least one flag",
     "tone": "negative"},
    {"label": "Largest group", "value": f"{int(largest['tickets']):,}", "context": largest["top_terms"].split(",")[0],
     "tone": "accent", "help": f"Group #{int(largest['cluster'])}: {largest['top_terms']}"},
    {"label": "Most dissatisfied", "value": f"{worst['dissatisfied_share']:.0%}",
     "context": worst["top_terms"].split(",")[0], "tone": "highly",
     "help": f"Group #{int(worst['cluster'])}: {worst['top_terms']}"},
], key="recurring")

# ---------------------------------------------------------------- issue map + leads
GROUP_KEY = "rec_group"
PEAK_FLAG, DIS_FLAG = 0.40, overall + 0.10


def _on_map() -> None:
    cd = ui.selected_customdata(st.session_state.get("rec_map"))
    if cd:
        st.session_state[GROUP_KEY] = int(cd[0])


m, leads = st.columns([3, 2], gap="medium")
with m:
    with st.container(key="lab-panel-2-issuemap"):
        st.html('<div class="lab-label"><span><b>[MAP]</b>Issue map</span>'
                '<span class="lab-meta">click a group to inspect it</span></div>')
        pal = ui.palette()
        flagged = s["n_flags"] > 0
        fig = go.Figure()
        for is_flag, name, colour in ((False, "No flag", pal["accent_2"]), (True, "Flagged", pal["signal"])):
            part = s[flagged == is_flag]
            fig.add_scatter(
                x=part["peak_share"], y=part["dissatisfied_share"], mode="markers+text", name=name,
                # label only flagged groups: the unflagged ones crowd together (hover and the table name them all)
                text=part.apply(lambda r: f"#{int(r['cluster'])} {r['top_terms'].split(',')[0].strip()}"
                                if is_flag else "", axis=1),
                textposition="top center", textfont=dict(size=10),
                marker=dict(size=(part["tickets"] ** 0.5) * 2.6, color=colour, opacity=0.85, symbol="square",
                            line=dict(width=1, color=pal["accent"])),
                customdata=part[["cluster", "tickets"]].astype(int).values.tolist(),
                hovertext=part["top_terms"], hovertemplate="#%{customdata[0]} %{hovertext}<br>%{customdata[1]} tickets · "
                              "%{x:.0%} in its busiest week · %{y:.0%} dissatisfied<extra></extra>")
        fig.add_vline(x=PEAK_FLAG, line_dash="dot", line_color=pal["muted"])
        fig.add_hline(y=DIS_FLAG, line_dash="dot", line_color=pal["muted"])
        fig.add_annotation(x=1, y=1, xref="paper", yref="paper", text="INCIDENT-LIKE", showarrow=False,
                           font=dict(size=10, color=pal["signal"]), xanchor="right", yanchor="top")
        fig.add_annotation(x=0, y=1, xref="paper", yref="paper", text="CHRONIC", showarrow=False,
                           font=dict(size=10, color=pal["muted"]), xanchor="left", yanchor="top")
        ui.style(fig, x="Share of the group's tickets in its busiest week", y="Dissatisfied share", height=420)
        fig.update_xaxes(tickformat=".0%", range=[0, max(0.7, float(s["peak_share"].max()) + 0.08)])
        fig.update_yaxes(tickformat=".0%")
        fig.update_layout(dragmode=False)
        st.plotly_chart(fig, key="rec_map", on_select=_on_map, selection_mode="points", width="stretch",
                        config=ui.CHART_CONFIG)
        st.html(f'<p class="lab-note">Square size = tickets. Dotted lines are the flag thresholds: {PEAK_FLAG:.0%} '
                f'of a group in one week, and a dissatisfied share 10 points above all tickets with feedback ({DIS_FLAG:.0%}). '
                'Positions come from the TF-IDF groups; they suggest, not prove, a shared cause.</p>')
with leads:
    st.html('<div class="lab-label"><span><b>[LEADS]</b>Worth a look</span>'
            '<span class="lab-meta">most flags, then most tickets</span></div>')
    top = s.sort_values(["n_flags", "tickets"], ascending=[False, False]).head(3)
    for _, r in top.iterrows():
        with ui.card(f"lead-{int(r['cluster'])}", f"#{int(r['cluster'])} · {r['top_terms'].split(',')[0].strip()}",
                     r["top_terms"]):
            st.markdown(" ".join(r["flags"]) or ":gray-badge[No flags]")
            ui.detail_list([("Tickets", f"{int(r['tickets']):,}"), ("Dissatisfied", f"{r['dissatisfied_share']:.0%} of {int(r['with_feedback']):,} with feedback"
                             if r["with_feedback"] else "— (no customer comments)"),
                            ("Peak week", f"{pd.to_datetime(r['peak_week']):%d %b %Y} ({int(r['peak_week_tickets'])})"),
                            ("Most representative", r["typical"])])

# ---------------------------------------------------------------- all groups
table = pd.DataFrame({
    "Group": s["cluster"].map(lambda c: f"#{c}"), "Keywords": s["top_terms"], "Tickets": s["tickets"],
    "Main category": s["main_category"], "Dissatisfied": (s["dissatisfied_share"] * 100).round(0),
    "Highly unsatisfied": s["highly_unsatisfied"], "Reopened": s["reopened"],
    "Peak week": pd.to_datetime(s["peak_week"]).dt.date,
    "Flags": s["flags"].map(lambda f: ", ".join(x.split("[")[1].rstrip("]") for x in f) or "—"),
})
with ui.card("all", "All groups", "Sorted by size. The bar shows the share of each group's tickets that are "
                                  f"dissatisfied (all tickets with feedback: {overall:.0%})."):
    st.dataframe(table, hide_index=True, width="stretch",
                 column_config={
                     "Group": st.column_config.TextColumn(width=70, pinned=True),
                     "Keywords": st.column_config.TextColumn(width=330),
                     "Tickets": st.column_config.NumberColumn(width=75),
                     "Dissatisfied": st.column_config.ProgressColumn(format="%d%%", min_value=0, max_value=100,
                                                                     width=120),
                     "Highly unsatisfied": st.column_config.NumberColumn(width=135),
                     "Reopened": st.column_config.NumberColumn(width=85, help="Tickets reopened at least once. "
                                                               "Reopens are synthetic and linked to dissatisfied "
                                                               "comments by the generator."),
                     "Peak week": st.column_config.DateColumn(format="DD MMM YYYY", width=110),
                     "Flags": st.column_config.TextColumn(width=240),
                 })

# ---------------------------------------------------------------- inspect one group
ui.section("Inspect a group")
options = s.sort_values("tickets", ascending=False)["cluster"].astype(int).tolist()
if st.session_state.get(GROUP_KEY) not in options:
    st.session_state[GROUP_KEY] = options[0]
pick = st.selectbox("Group", options, key=GROUP_KEY,
                    format_func=lambda c: f"#{c} — {s.set_index('cluster').loc[c, 'top_terms']}")
sub = df.assign(cluster=labels.values)
sub = sub[sub["cluster"] == pick]
colors = ui.sentiment_colors()
a, b = st.columns([3, 2], gap="medium")
wk = sub.groupby(["week", "sentiment"]).size().reset_index(name="tickets")
wk["Sentiment"] = wk["sentiment"].map(ui.pretty)
fig = px.bar(wk, x="week", y="tickets", color="Sentiment", color_discrete_map=colors,
             category_orders={"Sentiment": ui.ALL_TICKETS_LABEL_ORDER}, labels={"week": "Week", "tickets": "Tickets"})
ui.chart_card("group-weekly", f"Group #{pick}: tickets per week",
              f"{len(sub):,} tickets, {int(sub['has_feedback'].sum()):,} with a customer comment (coloured by its "
              "sentiment). A tall single week suggests an incident rather than a slow-burning problem.",
              ui.style(fig, y="Tickets", height=300).update_layout(barmode="stack"), container=a)
cat = sub["category"].value_counts().reset_index()
cat.columns = ["Category", "Tickets"]
fig = px.bar(cat, x="Tickets", y="Category", orientation="h", text="Tickets",
             color_discrete_sequence=[ui.palette()["accent"]])
ui.chart_card("group-category", "Category breakdown",
              "The ServiceNow category of the tickets in this group.",
              ui.style(fig, legend=False, height=300).update_traces(textposition="outside", cliponaxis=False)
              .update_yaxes(categoryorder="total ascending"), container=b)
with ui.card("group-tickets", "Tickets in this group", "Up to 50, newest first."):
    t = sub.sort_values("opened_at", ascending=False).head(50)
    st.dataframe(pd.DataFrame({"Ticket": t["number"], "Opened": t["opened_at"], "Summary": t["short_description"],
                               "Sentiment": t["sentiment"].map(ui.pretty),
                               "Customer comment": t["customer_comment"].fillna("—")}),
                 hide_index=True, width="stretch",
                 column_config={"Ticket": st.column_config.TextColumn(width=100, pinned=True),
                                "Opened": st.column_config.DatetimeColumn(format="DD MMM YYYY", width=105),
                                "Summary": st.column_config.TextColumn(width=230),
                                "Sentiment": st.column_config.TextColumn(width=135),
                                "Customer comment": st.column_config.TextColumn(width=520)})
