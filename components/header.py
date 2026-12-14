"""Page header and small layout helpers."""
from __future__ import annotations

import html
from contextlib import contextmanager

import streamlit as st


# Signature motif: a delivery route from pickup pin to drop pin, with a parcel travelling along it.
# Decorative only (aria-hidden); CSS animates it and stops under prefers-reduced-motion.
_ROUTE = (
    '<svg class="cb-route" viewBox="0 0 260 64" aria-hidden="true" focusable="false">'
    '<path class="cb-route-base" d="M14 48 C 70 48, 70 14, 130 18 S 200 52, 246 16"/>'
    '<path class="cb-route-flow" pathLength="100" d="M14 48 C 70 48, 70 14, 130 18 S 200 52, 246 16"/>'
    '<circle class="cb-route-pin cb-route-from" cx="14" cy="48" r="5"/>'
    '<g class="cb-route-to"><circle class="cb-route-ping" cx="246" cy="16" r="6"/>'
    '<circle class="cb-route-pin" cx="246" cy="16" r="5"/></g>'
    '<rect class="cb-route-parcel" x="-6" y="-6" width="12" height="12" rx="3"/>'
    '</svg>')


def page_header(eyebrow: str, title: str, subtitle: str = "", chip: str = "") -> None:
    chip_html = f'<span class="cb-chip">{html.escape(chip)}</span>' if chip else ""
    st.markdown(
        f'<div class="cb-header"><div><div class="cb-eyebrow"><span class="cb-eyebrow-dot"></span>'
        f'{html.escape(eyebrow)}</div>'
        f'<h1 class="cb-title">{html.escape(title)}</h1>'
        f'<div class="cb-subtitle">{html.escape(subtitle)}</div></div>{chip_html or _ROUTE}</div>',
        unsafe_allow_html=True)


@contextmanager
def card(key: str, title: str = "", subtitle: str = ""):
    """A glass card. `key` must be unique on the page; it is prefixed with 'card'."""
    with st.container(key=f"card_{key}"):
        if title:
            st.markdown(f'<div class="cb-card-title">{html.escape(title)}</div>'
                        + (f'<div class="cb-card-sub">{html.escape(subtitle)}</div>' if subtitle else ""),
                        unsafe_allow_html=True)
        yield


def insight(text_md: str) -> None:
    """A highlighted interpretation line. Accepts **bold** markdown."""
    import re
    safe = html.escape(text_md)
    safe = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", safe)
    safe = re.sub(r"`(.+?)`", r"<code>\1</code>", safe)
    st.markdown(f'<div class="cb-insight">{safe}</div>', unsafe_allow_html=True)


def note(text: str) -> None:
    st.markdown(f'<div class="cb-note">{text}</div>', unsafe_allow_html=True)


def empty_state(message: str = "No orders match the current filters.") -> None:
    st.info(message, icon=":material/filter_alt_off:")


def findings(items: list[str], title: str = "Key findings") -> None:
    """A short list of plain-language conclusions for the current filter. Accepts **bold** markdown."""
    import re
    if not items:
        return
    lis = []
    for i, text_md in enumerate(items, 1):
        safe = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text_md))
        lis.append(f'<li style="--i:{i}"><span class="cb-find-n">{i}</span><span>{safe}</span></li>')
    st.markdown(f'<section class="cb-findings" aria-label="{html.escape(title)}">'
                f'<div class="cb-findings-title">{html.escape(title)}</div><ol>{"".join(lis)}</ol></section>',
                unsafe_allow_html=True)
