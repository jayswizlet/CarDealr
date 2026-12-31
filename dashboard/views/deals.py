import plotly.graph_objects as go
import streamlit as st

import data
import ui

st.title("Deals and price history")
cars = data.deals(ui.load("listings"))
if cars.empty:
    st.info("No Bay Area cars yet. They appear after the first daily job.")
    st.stop()

models = st.pills("Car", sorted(cars.car.unique()), selection_mode="multi")
cars = data.pick(cars, car=models).reset_index(drop=True)

money = st.column_config.NumberColumn
picked = st.dataframe(
    cars[["year", "car", "trim", "miles", "price", "fair_price", "gap", "gap_pct", "verdict", "city"]]
    .style.format({"gap": ui.signed_dollars}),
    key="deals", hide_index=True, height=420, on_select="rerun", selection_mode="single-row",
    column_config={
        "year": money("Year", format="%d"), "car": "Car", "trim": "Trim", "miles": money("Miles", format="localized"),
        "price": money("Asking", format="$%,d"), "fair_price": money("Fair price", format="$%,d"),
        "gap": money("Gap", help="Asking price minus fair price. Negative is cheaper."),
        "gap_pct": money("Gap %", format="%+.1f%%"), "verdict": "Verdict", "city": "City"})
st.caption(f"{len(cars)} Bay Area cars for sale, furthest below fair price first. Select a row to see its price history.")

rows = [i for i in picked.selection.rows if i < len(cars)]  # a filter can leave an old selection behind
row = cars.iloc[rows[0] if rows else 0]
st.subheader(f"Price history: {ui.label(row)}" + (f", {row.miles:,.0f} mi" if row.miles == row.miles else ""))
history = ui.load("price_history", row.vin)
fig = go.Figure()
# Stepped, because a price holds until the day it changes.
fig.add_scatter(x=history.seen_on, y=history.price, mode="lines+markers", line=dict(color=ui.BLUE, width=2, shape="hv"),
                marker=dict(size=9), name="Asking price", hovertemplate="%{x|%b %-d}: $%{y:,.0f}<extra></extra>")
prices = list(history.price)
if row.fair_price == row.fair_price:
    prices.append(row.fair_price)
    fig.add_hline(y=row.fair_price, line=dict(color=ui.INK, width=2, dash="dot"),
                  annotation=dict(text=f"Fair price today: ${row.fair_price:,.0f}", font_color=ui.INK), annotation_position="top right")
pad = max((max(prices) - min(prices)) * 0.25, 500)
fig.update_yaxes(tickprefix="$", tickformat=",", range=[min(prices) - pad, max(prices) + pad])
fig.update_xaxes(tickformat="%b %-d", dtick="D1" if len(history) < 15 else None)
ui.chart(fig, key="history", height=320)
st.write(f"{row.dealer}, {row.city}. {ui.gap_text(row)}.")
ui.dealer_link(row.url)

st.subheader("Price drops in the last 7 days")
drops = data.pick(ui.load("price_drops", 7), car=models)
if drops.empty:
    st.write("None this week.")
else:
    st.dataframe(drops[["seen_on", "year", "car", "trim", "city", "old_price", "price", "dropped"]], hide_index=True, column_config={
        "seen_on": st.column_config.DateColumn("Date", format="MMM D"), "year": money("Year", format="%d"), "car": "Car",
        "trim": "Trim", "city": "City", "old_price": money("Was", format="$%,d"), "price": money("Now", format="$%,d"),
        "dropped": money("Drop", format="$%,d")})
