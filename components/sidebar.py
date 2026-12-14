"""Sidebar: branding (via st.logo), theme selector, data refresh and connection status."""
from __future__ import annotations

import html

import streamlit as st

from config.settings import ASSETS_DIR
from services.analytics_service import clear_cache, connection_status, last_refresh
from utils.formatting import fmt_dt
from utils.theme import current_theme, set_theme


def _on_theme_change() -> None:
    choice = st.session_state.get("_theme_choice")
    set_theme("light" if choice == "Light" else "dark")


def render_branding() -> None:
    theme = current_theme()
    st.logo(str(ASSETS_DIR / f"logo_{theme}.svg"), size="large",
            icon_image=str(ASSETS_DIR / "logo_mark.svg"))


def render_sidebar_controls() -> None:
    with st.sidebar:
        st.markdown('<div style="height:4px"></div>', unsafe_allow_html=True)
        st.session_state["_theme_choice"] = "Light" if current_theme() == "light" else "Dark"
        st.segmented_control("Theme", ["Dark", "Light"], key="_theme_choice", on_change=_on_theme_change,
                             required=True, width="stretch")
        if st.button("Refresh data", icon=":material/refresh:", width="stretch",
                     help="Clear cached query results and reload from PostgreSQL"):
            clear_cache()
            st.toast("Data reloaded from PostgreSQL", icon=":material/check_circle:")

        status = connection_status()
        if status.get("ok"):
            detail = html.escape(f'{status["database"]} · {status["version"]}', quote=True)
            st.markdown(
                f'<div class="cb-status" title="{detail}"><span class="cb-dot ok"></span>'
                f'Connected · {html.escape(status["provider"])}</div>'
                f'<div class="cb-meta">Updated {fmt_dt(last_refresh())} · read-only, fictitious data</div>',
                unsafe_allow_html=True)
        else:
            st.markdown(
                '<div class="cb-status"><span class="cb-dot bad"></span>Database unavailable</div>'
                f'<div class="cb-meta">{html.escape(status.get("error", ""))}</div>', unsafe_allow_html=True)
