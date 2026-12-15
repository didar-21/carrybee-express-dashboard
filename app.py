"""CarryBee Express Ltd. - Logistics Operations Analytics Dashboard (entry point).

Run locally:   streamlit run app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st


def _reload_changed_code() -> None:
    """Streamlit re-reads this script and the page scripts on every run, but keeps imported
    modules in memory. When a deployment updates the files in place (Streamlit Community Cloud
    pulls new commits into the running app), drop the project's modules once so the next imports
    load the new code. The signature is the modification time of every project module and asset."""
    root = Path(__file__).resolve().parent
    files = [p for d in ("components", "config", "services", "utils", "assets", "sql") for p in (root / d).glob("*.*")]
    sig = tuple(sorted((str(p), p.stat().st_mtime_ns) for p in files))
    old = getattr(sys, "_carrybee_code_sig", None)
    if old is not None and old != sig:
        for name, mod in list(sys.modules.items()):
            if str(getattr(mod, "__file__", "") or "").startswith(str(root)) and name != "__main__":
                del sys.modules[name]
    sys._carrybee_code_sig = sig


_reload_changed_code()

from components.motion import inject_motion  # noqa: E402  (imports follow the reload check)
from config.settings import APP_TITLE, ASSETS_DIR  # noqa: E402
from components.sidebar import render_branding, render_toolbar  # noqa: E402
from utils.theme import apply_plotly_defaults, current_theme, inject_css, sync_native_theme  # noqa: E402

st.set_page_config(page_title=APP_TITLE, page_icon=str(ASSETS_DIR / "logo_mark.svg"), layout="wide",
                   initial_sidebar_state="collapsed")

current_theme()
inject_css()
apply_plotly_defaults()

PAGES = [
    st.Page("views/overview.py", title="Overview", icon=":material/dashboard:", url_path="overview", default=True),
    st.Page("views/actions.py", title="Action list", icon=":material/checklist:", url_path="actions"),
    st.Page("views/city_performance.py", title="Cities", icon=":material/location_city:",
            url_path="city-performance"),
    st.Page("views/delivery_man_performance.py", title="Riders", icon=":material/two_wheeler:",
            url_path="delivery-men"),
    st.Page("views/order_analysis.py", title="Order lookup", icon=":material/manage_search:", url_path="orders"),
    st.Page("views/city_change_analysis.py", title="City changes", icon=":material/alt_route:",
            url_path="city-change"),
    st.Page("views/sql_assessment.py", title="SQL answers", icon=":material/database:", url_path="sql-assessment"),
    st.Page("views/data_quality.py", title="Data checks", icon=":material/verified:", url_path="data-quality"),
]

render_branding()
page = st.navigation(PAGES, position="top")
render_toolbar()
sync_native_theme([p.url_path for p in PAGES], page.url_path)
inject_motion()
page.run()
