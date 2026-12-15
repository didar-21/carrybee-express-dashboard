"""Global filter bar. Values persist across pages in st.session_state ('gf_*' keys), so a
filter set on one page applies on every page that shows the bar."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from services.analytics_service import OrderFilter
from utils.calculations import ORDER_STATUSES

_KEYS = ("gf_dates", "gf_cities", "gf_statuses")


def _init(facts: pd.DataFrame) -> None:
    # Apply changes queued by chart clicks before any filter widget is created in this run.
    for name, values in st.session_state.pop("_gf_pending", {}).items():
        st.session_state[f"gf_{name}"] = values
        st.session_state[f"_w_gf_{name}"] = values
    lo, hi = facts["closure_date"].min().date(), facts["closure_date"].max().date()
    st.session_state.setdefault("gf_dates", (lo, hi))
    st.session_state.setdefault("gf_cities", [])
    st.session_state.setdefault("gf_statuses", [])


def _copy(src: str, dst: str) -> None:
    st.session_state[dst] = st.session_state[src]


def reset_filters() -> None:
    for k in _KEYS:
        st.session_state.pop(k, None)
        st.session_state.pop("_w_" + k, None)


def filter_bar(facts: pd.DataFrame, show_status: bool = True, show_city: bool = True,
               key: str = "fb") -> OrderFilter:
    """Render the filter row and return the active OrderFilter."""
    _init(facts)
    lo, hi = facts["closure_date"].min().date(), facts["closure_date"].max().date()
    cities = sorted(facts["delivery_city"].unique())
    spec = [1.25] + ([1.6] if show_city else []) + ([1.3] if show_status else []) + [0.45]
    n_fields = len(spec) - 1
    if len(spec) < 4:
        spec.append(4 - len(spec))           # spacer after Reset, so Reset sits next to the filters
    cols = st.columns(spec, gap="small", vertical_alignment="bottom")
    slot = iter(cols[1:n_fields])
    with cols[0]:
        wk = "_w_gf_dates"
        st.session_state.setdefault(wk, st.session_state["gf_dates"])
        st.date_input("Closure date", min_value=lo, max_value=hi, key=wk,
                      help="The day the final outcome happened (order_delivery_date).",
                      on_change=_copy, args=(wk, "gf_dates"), format="DD/MM/YYYY")
    if show_city:
        with next(slot):
            wk = "_w_gf_cities"
            st.session_state.setdefault(wk, st.session_state["gf_cities"])
            st.multiselect("Delivery city", cities, key=wk, placeholder="All cities",
                           on_change=_copy, args=(wk, "gf_cities"))
    if show_status:
        with next(slot):
            wk = "_w_gf_statuses"
            st.session_state.setdefault(wk, st.session_state["gf_statuses"])
            st.multiselect("Final status", ORDER_STATUSES, key=wk, placeholder="All statuses",
                           on_change=_copy, args=(wk, "gf_statuses"))
    with cols[n_fields]:
        st.button("Reset", key=f"{key}_reset", on_click=reset_filters, width="stretch",
                  help="Clear all filters")
    return current_filter(show_status=show_status, show_city=show_city)


def current_filter(show_status: bool = True, show_city: bool = True) -> OrderFilter:
    dates = st.session_state.get("gf_dates") or ()
    start = pd.Timestamp(dates[0]) if len(dates) >= 1 else None
    end = pd.Timestamp(dates[1]) if len(dates) == 2 else start   # range being picked: one day
    return OrderFilter(
        start=start, end=end,
        cities=tuple(st.session_state.get("gf_cities", [])) if show_city else (),
        statuses=tuple(st.session_state.get("gf_statuses", [])) if show_status else (),
    )


def set_filter(name: str, values: list) -> None:
    """Used by chart click handlers (cross-filtering). The widgets already exist in this run,
    so the change is queued and applied by the next run's filter_bar; call st.rerun() after."""
    st.session_state.setdefault("_gf_pending", {})[name] = values


def describe(flt: OrderFilter, facts: pd.DataFrame) -> str:
    parts = []
    lo, hi = facts["closure_date"].min(), facts["closure_date"].max()
    if flt.start is not None and (flt.start > lo or (flt.end is not None and flt.end < hi)):
        parts.append(f"{flt.start:%d %b} – {flt.end:%d %b %Y}")
    if flt.cities:
        parts.append(", ".join(flt.cities))
    if flt.statuses:
        parts.append(", ".join(flt.statuses))
    return " · ".join(parts) if parts else "All orders"
