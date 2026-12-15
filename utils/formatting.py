"""Display formatting. Ratios are stored as 0-1 floats and shown as percentages."""
from __future__ import annotations

import math

import pandas as pd

DASH = "–"


def _missing(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or (not isinstance(v, str) and pd.isna(v))


def fmt_int(v) -> str:
    return DASH if _missing(v) else f"{int(round(float(v))):,}"


def fmt_pct(ratio, decimals: int = 1) -> str:
    """0.6757 -> '67.6%'. NaN (zero denominator) -> '–'."""
    return DASH if _missing(ratio) else f"{float(ratio) * 100:.{decimals}f}%"


def fmt_hours(v, decimals: int = 1) -> str:
    return DASH if _missing(v) else f"{float(v):,.{decimals}f} h"


def fmt_dt(v, with_time: bool = True) -> str:
    if _missing(v):
        return DASH
    ts = pd.Timestamp(v)
    return ts.strftime("%d %b %Y %H:%M" if with_time else "%d %b %Y")


def fmt_date_range(start, end) -> str:
    return f"{fmt_dt(start, False)} – {fmt_dt(end, False)}"


def pretty_reason(value) -> str:
    """City Change reasons as written in the logs, in sentence case; blank or 'unknown' becomes 'Not given'."""
    text = str(value or "").strip()
    if not text or text.lower() in {"unknown", "nan", "none"}:
        return "Not given"
    return text[0].upper() + text[1:].lower()
