"""Interactive tables with search and CSV export of exactly what is shown."""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def csv_button(df: pd.DataFrame, filename: str, key: str, label: str = "Export CSV") -> None:
    st.download_button(label, df.to_csv(index=False).encode("utf-8"), file_name=f"{_slug(filename)}.csv",
                       mime="text/csv", key=key, icon=":material/download:")


def data_table(df: pd.DataFrame, key: str, column_config: dict | None = None, height: int | None = None,
               export_name: str | None = None, searchable: bool = False, selectable: bool = False,
               hide_index: bool = True):
    """Render a dataframe. Returns the selection event when selectable=True."""
    shown = df
    if searchable:
        q = st.text_input("Search table", key=f"{key}_q", placeholder="Type to filter rows…",
                          label_visibility="collapsed")
        if q:
            mask = df.astype(str).apply(lambda s: s.str.contains(q, case=False, regex=False)).any(axis=1)
            shown = df[mask]
    display, cfg = _one_decimal_percent(shown, column_config or {})
    kwargs = dict(hide_index=hide_index, width="stretch", column_config=cfg, key=key)
    if height:
        kwargs["height"] = height
    if selectable:
        kwargs.update(on_select="rerun", selection_mode="single-row")
    event = st.dataframe(display, **kwargs)
    if export_name:
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        c1.caption(f"{len(shown):,} rows")
        with c2:
            csv_button(shown, export_name, key=f"{key}_csv")
    return (event, shown) if selectable else None


_BAR_COLOURS = {  # data colours, same meaning as in the charts
    "success_rate": "delivered", "return_rate": "returned", "return_ratio": "returned",
    "sla_breach_rate": "breach", "breach_rate": "breach", "late_rate": "breach",
}


def _one_decimal_percent(df: pd.DataFrame, config: dict) -> tuple[pd.DataFrame, dict]:
    """Show every 0-1 ratio column as a percentage with one decimal (76.5%, not 76.47%).
    The values are scaled to 0-100 for display only; CSV export keeps the original frame."""
    from copy import deepcopy

    from utils.theme import tokens
    t = tokens()
    out, cfg = df, {}
    for col, c in config.items():
        tc = c.get("type_config", {}) if isinstance(c, dict) else {}
        if col in df.columns and tc.get("format") == "percent":
            if out is df:
                out = df.copy()
            out[col] = pd.to_numeric(out[col], errors="coerce") * 100
            c = deepcopy(c)
            c["type_config"]["format"] = "%.1f%%"
            if tc.get("type") == "progress":
                c["type_config"]["min_value"], c["type_config"]["max_value"] = 0, 100
                colour = _BAR_COLOURS.get(col)
                if colour and "color" in c["type_config"]:
                    c["type_config"]["color"] = t[colour]
        cfg[col] = c
    return out, cfg


def pct_col(label: str, help: str | None = None):
    """Ratio stored 0-1, displayed as a percentage."""
    return st.column_config.NumberColumn(label, format="percent", help=help)


def hours_col(label: str = "Aging (h)", help: str | None = None):
    return st.column_config.NumberColumn(label, format="%.1f", help=help)


def dt_col(label: str):
    return st.column_config.DatetimeColumn(label, format="DD MMM YYYY, HH:mm")
