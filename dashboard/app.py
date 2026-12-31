"""CarDealr analyst dashboard. Run from the repo root: streamlit run dashboard/app.py"""

import streamlit as st

st.set_page_config(page_title="CarDealr analyst dashboard", page_icon=":material/monitoring:", layout="wide")

# Auto.dev's terms don't allow passing on their data, so the tables' built-in CSV download is hidden.
st.html("""<style>
  [data-testid="stElementToolbar"] { display: none; }
  .stMainBlockContainer { max-width: 1200px; padding-top: 5rem; }
</style>""")

page = st.navigation([
    st.Page("views/market.py", title="Market", icon=":material/scatter_plot:", default=True),
    st.Page("views/deals.py", title="Deals", icon=":material/sell:"),
    st.Page("views/accuracy.py", title="Model accuracy", icon=":material/target:"),
    st.Page("views/pipeline.py", title="Pipeline", icon=":material/sync:"),
], position="top")
page.run()

# Their terms also ask for this badge on every page that shows the data.
st.html("""<div style="display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;
                       border-top:2px solid #111214;margin-top:32px;padding-top:16px">
  <a href="https://car-dealr.vercel.app" style="color:#111214">CarDealr site</a>
  <a href="https://auto.dev" target="_blank"><img src="https://auto.dev/badge/powered-by-light.svg"
     alt="Powered by Auto.dev" height="24"></a>
</div>""")
