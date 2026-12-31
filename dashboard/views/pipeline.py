import plotly.graph_objects as go
import streamlit as st

import ui

st.title("Pipeline health")
runs = ui.load("job_runs")
usage = ui.load("budget", ui.today())
SCOPES = {"bay_area": "Bay Area", "nationwide": "Nationwide"}

if runs.empty:
    st.info("The daily job hasn't run yet.")
else:
    last = runs.iloc[-1]
    failed = runs[runs.status == "failed"]
    a, b, c, d = st.columns(4)
    a.metric("Latest run", {"ok": "Succeeded", "failed": "Failed", "running": "Running"}[last.status])
    b.metric("Finished", last.finished_at.strftime("%b %-d, %-I:%M %p") if last.status != "running" else "Not yet")
    c.metric("Runs that failed", f"{len(failed)} of {len(runs)}")
    d.metric("API calls left this month", f"{usage['left']:,}")
    if len(failed):
        worst = failed.iloc[-1]
        st.error(f"Latest failure, {worst.started_at:%b %-d}, {SCOPES[worst.scope]}: {worst.error or 'no message recorded'}")

st.subheader("API calls this month")
fig = go.Figure(go.Bar(x=[usage["used"]], y=[""], orientation="h", marker=dict(color=ui.BLUE, cornerradius=4), width=0.5,
                       text=[f"{usage['used']:,} used"], textposition="outside", textfont_color=ui.INK, cliponaxis=False,
                       hovertemplate="%{x:,} calls used<extra></extra>"))
for at, text, side in ((usage["stop"], f"Job stops at {usage['stop']:,}", "right"), (usage["limit"], f"Plan limit {usage['limit']:,}", "left")):
    fig.add_vline(x=at, line=dict(color=ui.INK, width=2, dash="dot" if at == usage["stop"] else "solid"))
    fig.add_annotation(x=at, y=1, yref="paper", yanchor="bottom", text=text, showarrow=False, xanchor=side, font_color=ui.INK)
fig.update_xaxes(range=[0, max(usage["limit"], usage["used"]) * 1.12], tickformat=",")
fig.update_yaxes(showgrid=False)
fig.update_layout(showlegend=False)
ui.chart(fig, key="budget", height=170)

if not runs.empty:
    # The two pulls differ about 25-fold in size, so one pair of axes would flatten the small one.
    scope = st.segmented_control("Pull", list(SCOPES), format_func=SCOPES.get, default="bay_area", required=True)
    pulls = runs[runs.scope == scope]
    st.caption(f"{len(pulls)} runs." + (" Orange diamonds are failed runs." if (pulls.status == "failed").any() else ""))
    for column, (field, title) in zip(st.columns(3), {"cars": "Cars per pull", "calls": "API calls per pull", "seconds": "Duration (seconds)"}.items()):
        with column:
            st.subheader(title)
            done = pulls.dropna(subset=[field])
            bad = done.status == "failed"
            fig = go.Figure(go.Scatter(
                x=done.started_at, y=done[field], mode="lines+markers", line=dict(color=ui.BLUE, width=2),
                marker=dict(size=9, color=["#f47230" if x else ui.BLUE for x in bad], symbol=["diamond" if x else "circle" for x in bad]),
                hovertemplate="%{x|%b %-d, %-I:%M %p}: %{y:,.0f}<extra></extra>"))
            fig.update_yaxes(rangemode="tozero", tickformat=",")
            fig.update_xaxes(tickformat="%b %-d", nticks=5)
            ui.chart(fig, key=f"runs_{field}", height=280)

    st.subheader("Recent runs")
    st.dataframe(runs.iloc[::-1].head(15).assign(scope=lambda d: d.scope.map(SCOPES))[["started_at", "scope", "status", "cars", "calls", "seconds"] + ["error"] * bool(runs.error.notna().any())],
                 hide_index=True, column_config={
                     "started_at": st.column_config.DatetimeColumn("Started (Pacific)", format="MMM D, h:mm a"), "scope": "Pull", "status": "Status",
                     "cars": "Cars", "calls": "API calls", "seconds": st.column_config.NumberColumn("Seconds", format="%.0f"), "error": "Error"})
