"""KPI tiles: label + icon, one value, and an optional plain-text footnote."""
from __future__ import annotations

import html
import math
import re

import streamlit as st

_P = 'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
ICONS = {
    "box": f'<svg viewBox="0 0 24 24" {_P}><path d="M21 8 12 3 3 8v8l9 5 9-5z"/><path d="m3 8 9 5 9-5M12 13v8"/></svg>',
    "check": f'<svg viewBox="0 0 24 24" {_P}><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></svg>',
    "percent": f'<svg viewBox="0 0 24 24" {_P}><path d="M19 5 5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/></svg>',
    "undo": f'<svg viewBox="0 0 24 24" {_P}><path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/></svg>',
    "lost": f'<svg viewBox="0 0 24 24" {_P}><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3M8.5 8.5l5 5M13.5 8.5l-5 5"/></svg>',
    "alert": f'<svg viewBox="0 0 24 24" {_P}><path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17h.01"/></svg>',
    "clock": f'<svg viewBox="0 0 24 24" {_P}><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
    "city": f'<svg viewBox="0 0 24 24" {_P}><path d="M3 21h18M5 21V7l6-4v18M19 21V11l-8-4"/></svg>',
    "user": f'<svg viewBox="0 0 24 24" {_P}><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
    "swap": f'<svg viewBox="0 0 24 24" {_P}><path d="M7 4 3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7"/></svg>',
    "route": f'<svg viewBox="0 0 24 24" {_P}><circle cx="6" cy="19" r="2"/><circle cx="18" cy="5" r="2"/><path d="M8 19h7a4 4 0 0 0 0-8H9a4 4 0 0 1 0-8h7"/></svg>',
    "calendar": f'<svg viewBox="0 0 24 24" {_P}><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
}


_NUMBER = re.compile(r"^(-?[\d,]*\.?\d+)(%| h)?$")


def count_spec(value: str) -> tuple[float, int, str] | None:
    """Count-up target from the displayed text: '700', '1,234', '67.6%', '38.8 h'. Anything else
    (e.g. '–', '17/19 pass') is shown as is. The animation always ends on the original text."""
    m = _NUMBER.match(value.strip())
    if not m:
        return None
    num = m.group(1).replace(",", "")
    dec = len(num.split(".")[1]) if "." in num else 0
    return float(num), dec, m.group(2) or ""


def kpi_html(label: str, value: str, icon: str = "box", foot: str = "", swatch: str | None = None,
             meter: str = "", index: int | None = None, key: str | None = None, pad: bool = False,
             count: tuple[float, int, str] | None = None) -> str:
    """One tile.
    meter = progress-bar HTML shown under the value (components.progress.meter_html);
    index = position in the entrance stagger (None: a plain, static tile);
    key   = identity for the count-up (a tile keeps counting from its previous value on reruns);
    pad   = reserve the bar's space when another tile in the row has one, so tiles stay level."""
    sw = f'<span class="cb-swatch" style="background:{swatch}"></span>' if swatch else ""
    cls, attrs, val_attrs = "cb-kpi", "", ""
    if index is not None:
        cls += " cb-kpi--anim"
        attrs = f' style="--i:{index}"'
        if not meter and pad:
            meter = '<div class="cb-meter-gap" aria-hidden="true"></div>'
        spec = count if count is not None else count_spec(value)
        if spec is not None and math.isfinite(spec[0]):
            num, dec, suffix = spec
            k = key or "k_" + re.sub(r"\W+", "_", label.lower())
            val_attrs = (f' data-cb-count="{float(num):.6f}" data-cb-dec="{int(dec)}" '
                         f'data-cb-suffix="{html.escape(suffix)}" data-cb-key="{html.escape(k)}" '
                         f'data-cb-delay="{120 + 70 * index}"')
    return (f'<div class="{cls}"{attrs}><div class="cb-kpi-label"><span class="cb-kpi-icon">{ICONS.get(icon, "")}</span>'
            f'{sw}{html.escape(label)}</div><div class="cb-kpi-value"{val_attrs}>{html.escape(value)}</div>'
            f'{meter}<div class="cb-kpi-foot">{foot}</div></div>')


def kpi_row(items: list[dict], columns: int | None = None, animate_from: int | None = 0,
            key: str | None = None) -> None:
    """items: [{'label', 'value', 'icon', 'foot', 'swatch', 'meter'}]. Footnotes may contain <b> only.
    animate_from: stagger index of the first tile (None: static tiles).
    key: prefix that identifies the tiles across reruns when their labels change (e.g. a selected city)."""
    cols = st.columns(columns or len(items), gap="small")
    pad = any(item.get("meter") for item in items)
    for i, item in enumerate(items):
        with cols[i % len(cols)]:
            index = None if animate_from is None else animate_from + i
            st.markdown(kpi_html(**item, index=index, pad=pad, key=f"{key}_{i}" if key else None),
                        unsafe_allow_html=True)


# ------------------------------------------------------------------ Overview: hero tiles + stat strip
def sparkline_svg(values: list[float], color: str, title: str, width: int = 92, height: int = 34) -> str:
    """A tiny trend line (0-1 shares). Scaled to its own min/max so the shape is visible; the
    accessible name carries the real range. Returns "" when there are fewer than 2 points."""
    vals = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    pad = 4
    xs = [pad + i * (width - 2 * pad) / (len(vals) - 1) for i in range(len(vals))]
    ys = [height - pad - (v - lo) / span * (height - 2 * pad) for v in vals]
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"{xs[0]:.1f},{height} {pts} {xs[-1]:.1f},{height}"
    t = html.escape(title, quote=True)
    return (f'<svg class="cb-spark" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-label="{t}"><title>{t}</title>'
            f'<polygon class="cb-spark-area" points="{area}" fill="{color}"/>'
            f'<polyline class="cb-spark-line" pathLength="1" points="{pts}" fill="none" stroke="{color}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<circle class="cb-spark-ping" cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3" fill="{color}"/>'
            f'<circle class="cb-spark-end" cx="{xs[-1]:.1f}" cy="{ys[-1]:.1f}" r="3" fill="{color}"/></svg>')


def hero_kpi_html(label: str, color: str, detail: str, help_text: str, index: int, key: str,
                  frac: float | None = None, value: str | None = None, meter: str = "", spark: str = "",
                  tag: str = "") -> str:
    """A headline figure styled as a parcel waybill: code + label, a large value, an optional bar,
    a perforated tear line, then the detail line with a barcode mark.
    Give `frac` (0-1, shown as a percentage) or a ready `value` string ('282', '38.8 h', '17/19')."""
    if value is None:
        value = "–" if frac is None or not math.isfinite(frac) else f"{frac * 100:.1f}%"
    spec = count_spec(value)
    count = ""
    if spec is not None and math.isfinite(spec[0]):
        num, dec, suffix = spec
        count = (f' data-cb-count="{num:.6f}" data-cb-dec="{dec}" data-cb-suffix="{html.escape(suffix)}" '
                 f'data-cb-key="{html.escape(key)}" data-cb-delay="{120 + 70 * index}"')
    if not meter:   # keep the tear line level with tiles that have a bar
        meter = '<div class="cb-meter cb-meter-blank" aria-hidden="true"></div>'
    hint = html.escape(help_text, quote=True)
    spark_html = f'<div class="cb-hero-spark">{spark}<span>Weekly</span></div>' if spark else ""
    tag_html = f'<span class="cb-hero-tag">{html.escape(tag)}</span>' if tag else ""
    return (f'<div class="cb-hero" style="--i:{index};--tone:{color}">'
            f'<div class="cb-hero-top"><div><div class="cb-hero-code">CB-{index + 1:02d}{tag_html}</div>'
            f'<div class="cb-hero-label">{html.escape(label)}'
            f'<span class="cb-info" title="{hint}" aria-label="{hint}">i</span></div></div>{spark_html}</div>'
            f'<div class="cb-hero-value"{count}>{html.escape(value)}</div>{meter}'
            f'<div class="cb-hero-tear" aria-hidden="true"></div>'
            f'<div class="cb-hero-foot"><div class="cb-hero-detail">{detail}</div>'
            f'<span class="cb-barcode" aria-hidden="true"></span></div></div>')


def hero_row(items: list[dict]) -> None:
    """items: keyword dicts for hero_kpi_html (without index), shown side by side."""
    cols = st.columns(len(items), gap="small")
    for i, (col, item) in enumerate(zip(cols, items)):
        with col:
            st.markdown(hero_kpi_html(**item, index=i), unsafe_allow_html=True)


def stat_strip(items: list[dict], key: str = "s") -> None:
    """One band of plain numbers: items = [{'label', 'value', 'help', 'color'?}].
    Definitions live in the tooltip, not on screen."""
    cells = []
    for i, it in enumerate(items):
        dot = f'<span class="cb-strip-dot" style="background:{it["color"]}"></span>' if it.get("color") else ""
        hint = html.escape(it.get("help", ""), quote=True)
        spec = count_spec(it["value"])
        count = ""
        if spec is not None:
            num, dec, suffix = spec
            count = (f' data-cb-count="{num:.6f}" data-cb-dec="{dec}" data-cb-suffix="{html.escape(suffix)}" '
                     f'data-cb-key="strip_{key}_{i}" data-cb-delay="{340 + 50 * i}"')
        cells.append(f'<div class="cb-strip-cell" title="{hint}"><div class="cb-strip-label">{dot}'
                     f'{html.escape(it["label"])}</div><div class="cb-strip-value"{count}>'
                     f'{html.escape(it["value"])}</div></div>')
    st.markdown(f'<div class="cb-strip" role="list" style="--n:{len(items)}">{"".join(cells)}</div>',
                unsafe_allow_html=True)
