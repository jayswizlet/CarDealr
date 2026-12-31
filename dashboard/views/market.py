import plotly.graph_objects as go
import streamlit as st

import data
import ui

st.title("Market explorer")
cars = ui.load("listings")
if cars.empty:
    st.info("No listings yet. They appear after the first daily job.")
    st.stop()

a, b, c, d, e = st.columns([1.4, 1.4, 1, 1, 1])
car = a.selectbox("Car", sorted(cars.car.unique()))
of_car = data.pick(cars, car=car)
trims = b.multiselect("Trim", sorted(of_car.trim.unique()), placeholder="Any")
years = c.multiselect("Year", sorted(of_car.year.unique()), placeholder="Any")
gearbox = d.multiselect("Transmission", sorted(of_car.transmission.unique()), placeholder="Any")
names = {"no": "None reported", "yes": "Reported", "unknown": "No history"}
accidents = e.multiselect("Accidents", list(names), format_func=names.get, placeholder="Any")

shown = data.pick(of_car, trim=trims, year=years, transmission=gearbox, accidents=accidents)
plotted = shown.dropna(subset=["miles", "fair_price"])
if plotted.empty:
    st.info("No cars match. Try removing a filter.")
    st.stop()

top = data.chart_top(plotted.price)
above = int((plotted.price > top).sum())
plotted = plotted[plotted.price <= top]

fig = go.Figure()
for group, (color, symbol) in ui.GROUP_STYLE.items():
    g = plotted[plotted.group == group].sort_values("local")  # local cars drawn last, on top
    if g.empty:
        continue
    fig.add_scatter(
        x=g.miles, y=g.price, mode="markers", name=f"{group} ({len(g)})", customdata=g[["vin", "year", "trim", "city", "state", "fair_price"]],
        unselected=dict(marker=dict(opacity=0.3)),
        marker=dict(color=color, symbol=symbol, size=[13 if x else 8 for x in g.local], opacity=[1 if x else 0.55 for x in g.local],
                    line=dict(color=[ui.INK if x else "white" for x in g.local], width=[2 if x else 0.5 for x in g.local])),
        hovertemplate="<b>%{customdata[1]} %{customdata[2]}</b><br>$%{y:,.0f}, fair price $%{customdata[5]:,.0f}"
                      "<br>%{x:,.0f} mi<br>%{customdata[3]}, %{customdata[4]}<extra></extra>")
fig.add_scatter(x=[None], y=[None], mode="markers", name=f"Bay Area ({plotted.local.sum()})", hoverinfo="skip",
                marker=dict(color="white", size=13, line=dict(color=ui.INK, width=2)))
fig.update_xaxes(title="Mileage", tickformat=",")
fig.update_yaxes(title="Asking price", tickprefix="$", tickformat=",")
event = ui.chart(fig, key="market", height=540, on_select="rerun", selection_mode="points")

hidden = len(shown) - len(plotted) - above
st.caption(f"{len(plotted):,} cars nationwide, seen in the last two weeks."
           + (f" {hidden} without a mileage or fair price not shown." if hidden else "") + ui.above_note(above, top))

points = event.selection.points if event else []
chosen = plotted[plotted.vin == points[0]["customdata"][0]] if points and points[0].get("customdata") else plotted.iloc[:0]
if chosen.empty:
    st.write("Click a car to see its details.")
else:
    row = chosen.iloc[0]
    with st.container(border=True):
        st.subheader(ui.label(row))
        w, x, y, z = st.columns(4)
        w.metric("Asking price", f"${row.price:,.0f}")
        x.metric("Fair price", f"${row.fair_price:,.0f}")
        y.metric("Difference", ui.gap_text(row).split(" (")[0])
        z.metric("Mileage", f"{row.miles:,.0f}")
        st.write(f"{row.verdict}. {row.transmission}, accidents: {names[row.accidents].lower()}. {row.dealer}, {row.city}, {row.state}.")
        ui.dealer_link(row.url)
