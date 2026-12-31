"""Shared by every page: cached loading, colors and chart styling."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

import plotly.graph_objects as go
import streamlit as st

import data

INK, SOFT, RULE = "#111214", "#565b63", "#d5d8dc"
BLUE = "#257de0"
# Blue, orange and teal stay distinct for color-blind readers; shapes back them up.
GROUP_STYLE = {
    "Typical": ("#a9aeb6", "circle"),
    "Check title first": ("#f47230", "diamond"),
    "Good price, check history": ("#00b894", "square"),
    "Good price": (BLUE, "circle"),
}
TEN_MINUTES = 600  # the data changes once a day


def _url() -> str:
    url = os.getenv("DASHBOARD_DATABASE_URL")
    if not url:
        try:
            url = st.secrets.get("DASHBOARD_DATABASE_URL")
        except FileNotFoundError:
            pass
    if not url:
        st.error("Set DASHBOARD_DATABASE_URL in .streamlit/secrets.toml. The README explains how.")
        st.stop()
    return url


@st.cache_data(ttl=TEN_MINUTES, show_spinner="Loading…")
def _load(name: str, *args):
    conn = data.connect(_url())
    try:
        return getattr(data, name)(conn, *args)
    finally:
        conn.close()


def load(name: str, *args):
    """Run a data.py query, sharing the result between visitors for ten minutes."""
    try:
        return _load(name, *args)
    except data.psycopg2.Error:
        # Shown to visitors, so no details. Streamlit's own error page would print the address.
        st.error("Couldn't reach the database. It may be starting up, so try again in a few seconds.")
        st.stop()


def today():
    return datetime.now(ZoneInfo("America/Los_Angeles")).date()


def chart(fig: go.Figure, key: str, height: int = 420, **kwargs):
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=16, b=8), plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="Barlow, sans-serif", size=15, color=SOFT), hoverlabel=dict(bgcolor="white", font_color=INK),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None), bargap=0.15)
    fig.update_xaxes(gridcolor=RULE, zeroline=False, linecolor=RULE, automargin=True, fixedrange=not kwargs)
    fig.update_yaxes(gridcolor=RULE, zeroline=False, automargin=True, fixedrange=not kwargs)
    return st.plotly_chart(fig, key=key, theme=None, config={"displaylogo": False, "displayModeBar": False}, **kwargs)


def label(row) -> str:
    return f"{row.year} {data.name(row.car, row.trim)}"


def signed_dollars(amount: float) -> str:
    return "" if amount != amount else f"{'-' if amount < 0 else ''}${abs(amount):,.0f}"


def above_note(count: int, top: float) -> str:
    return f" {count} listed above ${top:,.0f}, probably a typo, not shown." if count else ""


def dealer_link(url: str):
    """Listing links come from an outside feed, so only ordinary web addresses are used."""
    if url and url.startswith(("https://", "http://")):
        st.link_button("See it at the dealer", url)


def gap_text(row) -> str:
    if row.gap != row.gap:  # NaN: the model couldn't price it
        return "Not priced"
    return f"${abs(row.gap):,.0f} {'under' if row.gap < 0 else 'over'} ({row.gap_pct:+.0f}%)"
