import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data
import ui

st.title("Model accuracy")
dev = data.development(ui.load("listings"))
if dev.empty:
    st.info("No priced cars yet. They appear after the first daily job.")
    st.stop()

scores = data.accuracy(dev)
a, b, c = st.columns(3)
a.metric("Median error", f"{scores['median error']:.1f}%")
b.metric("Within 5% of asking price", f"{scores['within 5%']:.0f}%")
c.metric("Cars checked", f"{len(dev):,}")
st.caption("Each car is priced by a model that never saw it or anything else from its dealer. "
           "Cars from the held-out test dealers and one salvage specialist are left out.")

left, right = st.columns(2)
with left:
    st.subheader("How far off is it?")
    signed = dev.gap_pct
    fig = go.Figure(go.Histogram(x=signed.clip(-25, 25), xbins=dict(start=-25, end=25.01, size=2.5), marker=dict(color=ui.BLUE),
                                 hovertemplate="%{x}%: %{y} cars<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=ui.INK, width=2))
    fig.update_xaxes(title="Asking price compared with fair price", ticksuffix="%", tickvals=[-20, -10, 0, 10, 20])
    fig.update_yaxes(title="Cars")
    ui.chart(fig, key="errors", height=400)
    beyond = int((signed.abs() > 25).sum())
    if beyond:
        st.caption(f"{beyond} cars more than 25% off are counted in the end bars.")
with right:
    st.subheader("Fair price against asking price")
    top = data.chart_top(dev.price)
    fig = go.Figure()
    # Told apart by hover and the chart below; one color keeps the diagonal easy to read.
    fig.add_scatter(x=dev.price, y=dev.fair_price, mode="markers", marker=dict(color=ui.BLUE, size=8, opacity=0.35),
                    customdata=dev[["year", "car", "trim"]], showlegend=False,
                    hovertemplate="<b>%{customdata[0]} %{customdata[1]} %{customdata[2]}</b><br>Asking $%{x:,.0f}<br>Fair $%{y:,.0f}<extra></extra>")
    ends = [min(dev.price.min(), dev.fair_price.min()), top]
    fig.add_scatter(x=ends, y=ends, mode="lines", line=dict(color=ui.INK, width=2), hoverinfo="skip", showlegend=False)
    fig.update_xaxes(title="Asking price", range=[0, top], tickprefix="$", tickformat="~s")
    fig.update_yaxes(title="Fair price", range=[0, top], tickprefix="$", tickformat="~s")
    ui.chart(fig, key="scatter", height=400)
    st.caption("On the line, the two match. Below it, the car is priced above fair." + ui.above_note(int((dev.price > top).sum()), top))

st.subheader("Median error by car and version")
trims = data.error_by_trim(dev)
trims = trims[[not c.endswith(t) for c, t in zip(trims.car, trims.trim)]]  # the Type R comes one way
bars = pd.concat([
    pd.DataFrame([(f"<b>{car}, all</b>", int((dev.car == car).sum()), scores[car]) for car in dev.car.unique()], columns=["name", "cars", "median_error"]),
    trims.assign(name=trims.car + " " + trims.trim)[["name", "cars", "median_error"]],
]).assign(car=lambda d: d.name.str.replace(r"</?b>", "", regex=True)).sort_values("car", ascending=False)
fig = go.Figure(go.Bar(
    x=bars.median_error, y=bars.name, orientation="h", customdata=bars.cars, text=[f"{e:.1f}%" for e in bars.median_error],
    textposition="outside", cliponaxis=False, marker=dict(color=[ui.INK if n.startswith("<b>") else ui.BLUE for n in bars.name], cornerradius=4),
    hovertemplate="%{y}: %{x:.1f}% across %{customdata} cars<extra></extra>"))
fig.update_xaxes(ticksuffix="%", rangemode="tozero")
fig.update_yaxes(showgrid=False)
ui.chart(fig, key="by_trim", height=60 + 34 * len(bars))
st.caption("Versions with fewer than 10 cars are left out.")

st.subheader("Final test")
st.write("The numbers above change daily. These don't: 372 listings from dealers the model had never seen, "
         "scored once in December 2026 after the model was chosen.")
# Copied from the README. Never recomputed: scoring the test set again would make it useless as a test.
st.table(pd.DataFrame(
    [("Loose comparison: similar year and mileage", "5.15%", "48%"),
     ("Close comparison: same trim and transmission too", "4.00%", "59%"),
     ("CarDealr's model", "3.73%", "58%")],
    columns=["Method", "Typical error", "Within 5%"]).set_index("Method"))
st.caption("The model's lead over the close comparison is small enough to be chance.")
