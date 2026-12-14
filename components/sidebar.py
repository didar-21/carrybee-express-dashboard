"""App chrome: branding (via st.logo, shown in the top bar), and the toolbar with the connection
status, theme selector and data refresh. Navigation is in the top bar (app.py)."""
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
    full = str(ASSETS_DIR / f"logo_{theme}.svg")
    st.logo(full, size="large", icon_image=full)   # top navigation shows icon_image: use the full wordmark


def render_toolbar() -> None:
    """A slim row above every page: connection status on the left, theme + refresh on the right."""
    with st.container(key="toolbar"):
        c_status, c_theme, c_refresh = st.columns([6, 1.5, 0.42], vertical_alignment="center", gap="small")
        with c_status:
            status = connection_status()
            if status.get("ok"):
                detail = html.escape(f'{status["database"]} · {status["version"]}', quote=True)
                st.markdown(
                    f'<div class="cb-status" title="{detail}"><span class="cb-dot ok"></span>'
                    f'<span>Live · {html.escape(status["provider"])}</span>'
                    f'<span class="cb-meta">· updated {fmt_dt(last_refresh())} · read-only, fictitious data</span></div>',
                    unsafe_allow_html=True)
            else:
                st.markdown(
                    '<div class="cb-status"><span class="cb-dot bad"></span>Database unavailable '
                    f'<span class="cb-meta">{html.escape(status.get("error", ""))}</span></div>',
                    unsafe_allow_html=True)
        with c_theme:
            st.session_state["_theme_choice"] = "Light" if current_theme() == "light" else "Dark"
            st.segmented_control("Theme", ["Dark", "Light"], key="_theme_choice", on_change=_on_theme_change,
                                 required=True, width="stretch", label_visibility="collapsed")
        with c_refresh:
            if st.button("", icon=":material/refresh:", key="tb_refresh", width="stretch",
                         help="Refresh data: clear cached results and reload from PostgreSQL"):
                clear_cache()
                st.toast("Data reloaded from PostgreSQL", icon=":material/check_circle:")
