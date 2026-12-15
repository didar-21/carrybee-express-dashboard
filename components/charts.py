"""Plotly chart builders. Rules applied everywhere (dataviz method):
* one y-axis per chart; thin marks; hairline grid; legends for >= 2 series;
* outcome colours: Delivered blue / Returned orange / Lost aqua (CVD-validated), always labelled;
* single-series charts use one colour; colour follows the entity, never its rank;
* every chart has hover tooltips; clickable charts return the clicked category.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.calculations import ORDER_STATUSES
from utils.theme import plotly_template, status_colors, tokens

CONFIG = {"displaylogo": False, "responsive": True,
          "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d", "toggleSpikelines"]}
STATUS_LABEL = {"Delivery": "Delivered", "Return": "Returned", "Lost": "Lost"}
# When Streamlit updates a figure in place (e.g. after a filter change), Plotly animates from the
# old to the new data. The first draw is animated by assets/motion.js instead.
TRANSITION = dict(duration=550, easing="cubic-in-out")


def show(fig: go.Figure, key: str, height: int = 320, clickable: bool = False):
    """Render a figure with the app template. Returns the clicked categories when clickable."""
    tpl = plotly_template()
    fig.update_layout(template=tpl, height=height, transition=TRANSITION)
    # Explicit layout values set by the builders win over the template; transparent backgrounds always.
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    if not clickable:
        st.plotly_chart(fig, key=key, theme=None, config=CONFIG)
        return []
    event = st.plotly_chart(fig, key=key, theme=None, config=CONFIG, on_select="rerun",
                            selection_mode="points")
    points = (event or {}).get("selection", {}).get("points", []) if event else []
    out = []
    for p in points:
        cd = p.get("customdata")
        out.append(cd[0] if isinstance(cd, (list, tuple)) else cd)
    return [v for v in out if v is not None]


def _pct_axis(fig: go.Figure, axis: str = "y", rng=None):
    upd = dict(tickformat=".0%", rangemode="tozero")
    if rng:
        upd["range"] = rng
    fig.update_layout(**{f"{axis}axis": upd})


# ------------------------------------------------------------------ generic
def hbar(df: pd.DataFrame, cat: str, val: str, text: list[str] | None = None, color: str | None = None,
         hover: str = "%{y}: %{x:,}", highlight: set | None = None, xfmt: str | None = None,
         smallest_on_top: bool = False) -> go.Figure:
    """Ranked horizontal bars (largest on top unless smallest_on_top). One colour; `highlight` greys the rest."""
    t = tokens()
    d = df.sort_values(val, ascending=not smallest_on_top)
    base = color or t["series"][0]
    colors = [base if not highlight or c in highlight else t["neutral_mark"] for c in d[cat]]
    fig = go.Figure(go.Bar(
        x=d[val], y=d[cat].astype(str), orientation="h", marker=dict(color=colors, cornerradius=4),
        text=text if text is None else list(pd.Series(text, index=df.index).loc[d.index]),
        textposition="outside", cliponaxis=False, textfont=dict(color=t["text_2"], size=11),
        customdata=d[[cat]].values, hovertemplate=hover + "<extra></extra>"))
    vmax = float(d[val].max()) if len(d) else 1.0
    fig.update_layout(showlegend=False, xaxis=dict(showgrid=True, gridcolor=t["grid"], range=[0, vmax * 1.3 or 1]),
                      yaxis=dict(showgrid=False, ticksuffix="  "), margin=dict(l=8, r=16, t=12, b=8))
    if xfmt:
        fig.update_xaxes(tickformat=xfmt)
    return fig


# ------------------------------------------------------------------ overview
def status_bars(facts: pd.DataFrame) -> go.Figure:
    """Order status distribution as labelled horizontal bars (count and share). Clickable."""
    t, sc = tokens(), status_colors()
    counts = facts["order_status"].value_counts().reindex(ORDER_STATUSES, fill_value=0)
    total = max(int(counts.sum()), 1)
    d = counts[::-1]
    fig = go.Figure(go.Bar(
        x=d.values, y=[STATUS_LABEL[s] for s in d.index], orientation="h",
        marker=dict(color=[sc[s] for s in d.index], cornerradius=4),
        text=[f"{v:,} · {v / total:.1%}" for v in d.values], textposition="outside", cliponaxis=False,
        textfont=dict(color=t["text_2"], size=12), customdata=np.array(d.index).reshape(-1, 1),
        hovertemplate="%{y}: %{x:,} orders<extra></extra>"))
    fig.update_layout(showlegend=False, margin=dict(l=8, r=16, t=8, b=8), yaxis=dict(ticksuffix="  "),
                      xaxis=dict(showgrid=True, gridcolor=t["grid"], range=[0, max(d.values.max(), 1) * 1.35]),
                      bargap=0.35)
    return fig


def daily_orders(daily: pd.DataFrame) -> go.Figure:
    t = tokens()
    fig = go.Figure(go.Bar(x=daily["closure_date"], y=daily["orders"], marker=dict(color=t["series"][0], cornerradius=3),
                           hovertemplate="%{x|%a %d %b %Y}<br>%{y} orders closed<extra></extra>"))
    avg = daily["orders"].mean()
    if len(daily):
        fig.add_hline(y=avg, line=dict(color=t["text_3"], width=1, dash="dash"))
    fig.update_layout(showlegend=False, yaxis_title="Orders", bargap=0.2)
    return fig


def daily_outcomes(daily: pd.DataFrame) -> go.Figure:
    """Delivered vs returned per day: two lines on one axis, legend + end labels."""
    t, sc = tokens(), status_colors()
    fig = go.Figure()
    for col, status in (("delivered", "Delivery"), ("returned", "Return")):
        fig.add_trace(go.Scatter(x=daily["closure_date"], y=daily[col], name=STATUS_LABEL[status], mode="lines",
                                 line=dict(color=sc[status], width=2, shape="spline", smoothing=0.4),
                                 hovertemplate="%{y}<extra>" + STATUS_LABEL[status] + "</extra>"))
    fig.update_layout(hovermode="x unified", yaxis_title="Orders")
    fig.update_xaxes(showspikes=True, spikecolor=t["axis"], spikethickness=1, spikemode="across", spikedash="solid")
    return fig


def daily_return_ratio(daily: pd.DataFrame, daily_avg: float, min_orders: int = 5) -> go.Figure:
    """Daily return ratio. Days with fewer than `min_orders` closures are drawn as grey points
    off the line: one return out of two orders would otherwise read as a 50% spike."""
    t, sc = tokens(), status_colors()
    fig = go.Figure()
    for part, name, color, mode in ((daily[daily["orders"] >= min_orders], "Return ratio", sc["Return"], "lines+markers"),
                                    (daily[daily["orders"] < min_orders], f"Under {min_orders} orders", t["neutral_mark"], "markers")):
        if part.empty:
            continue
        fig.add_trace(go.Scatter(
            x=part["closure_date"], y=part["return_ratio"], mode=mode, name=name,
            line=dict(color=color, width=2), marker=dict(size=6, color=color),
            customdata=np.stack([part["returned"], part["orders"]], axis=1),
            hovertemplate="%{x|%d %b %Y}<br>%{y:.1%} (%{customdata[0]} of %{customdata[1]})<extra>" + name + "</extra>"))
    if not np.isnan(daily_avg):
        fig.add_hline(y=daily_avg, line=dict(color=t["text_3"], width=1),
                      annotation_text=f"daily average {daily_avg:.1%}", annotation_position="top left",
                      annotation_font=dict(color=t["text_2"], size=11))
    _pct_axis(fig)
    fig.update_layout(showlegend=len(fig.data) > 1)
    return fig


def route_heatmap(matrix: pd.DataFrame) -> go.Figure:
    """Pickup city (rows) x delivery city (columns), sequential single hue."""
    t = tokens()
    seq = t["seq"]  # light->dark on light, dark->light on dark: magnitude always moves away from the surface
    # Zero cells take the surface colour so empty routes recede; non-zero cells use the ramp.
    scale = [[0, t["surface_solid"]]] + [[0.0001 + i * (0.9999 / (len(seq) - 1)), c] for i, c in enumerate(seq)]
    z = matrix.values
    nz = z[z > 0]
    zmax = float(np.percentile(nz, 95)) if nz.size else 1.0
    fig = go.Figure(go.Heatmap(
        z=z, x=list(matrix.columns), y=list(matrix.index), colorscale=scale, xgap=2, ygap=2, zmin=0, zmax=zmax,
        text=np.where(z > 0, z.astype(str), ""), texttemplate="%{text}", textfont=dict(size=10),
        colorbar=dict(thickness=10, outlinewidth=0, tickfont=dict(color=t["text_2"]), title=dict(text="Orders", font=dict(color=t["text_2"], size=11))),
        hovertemplate="Pickup %{y} → Delivery %{x}<br>%{z} orders<extra></extra>"))
    fig.update_layout(xaxis=dict(title="Delivery city", side="bottom", tickangle=-35),
                      yaxis=dict(title="Pickup city", autorange="reversed", showgrid=False))
    return fig


def weekly_performance(facts: pd.DataFrame, min_orders: int = 10) -> go.Figure:
    """Weekly success rate and SLA breach rate (both %, one axis). Weeks with fewer than
    `min_orders` orders (e.g. the partial last week) are left out: one order would read as 0 % or 100 %."""
    t = tokens()
    if facts.empty:
        return go.Figure()
    w = facts.assign(week=facts["closure_date"].dt.to_period("W-SUN").dt.start_time).groupby("week").agg(
        orders=("order_id", "size"),
        delivered=("order_status", lambda s: (s == "Delivery").sum()),
        breaches=("sla_breached", "sum")).reset_index()
    w["success_rate"] = w["delivered"] / w["orders"]
    w["breach_rate"] = w["breaches"] / w["orders"]
    w = w[w["orders"] >= min_orders]
    fig = go.Figure()
    for col, name, color in (("success_rate", "Delivery success rate", t["series"][0]),
                             ("breach_rate", "Late rate", t["breach"])):
        fig.add_trace(go.Scatter(x=w["week"], y=w[col], name=name, mode="lines+markers",
                                 line=dict(color=color, width=2), marker=dict(size=7),
                                 customdata=w[["orders"]].values,
                                 hovertemplate="Week of %{x|%d %b}: %{y:.1%} (n=%{customdata[0]})<extra>" + name + "</extra>"))
    _pct_axis(fig, rng=[0, 1])
    fig.update_layout(xaxis_title="Week starting (Monday)")
    return fig


# ------------------------------------------------------------------ grouped / stacked
def outcome_grouped(perf: pd.DataFrame, cat: str, horizontal: bool = False) -> go.Figure:
    """Delivered / Returned / Lost per category, grouped bars."""
    sc = status_colors()
    fig = go.Figure()
    order = perf.sort_values("orders", ascending=False)[cat].astype(str).tolist()
    for col, status in (("delivered", "Delivery"), ("returned", "Return"), ("lost", "Lost")):
        fig.add_trace(go.Bar(x=perf[cat].astype(str), y=perf[col], name=STATUS_LABEL[status],
                             marker=dict(color=sc[status], cornerradius=3), customdata=perf[[cat]].values,
                             hovertemplate="%{x}: %{y} " + STATUS_LABEL[status].lower() + "<extra></extra>"))
    fig.update_layout(barmode="group", xaxis=dict(categoryorder="array", categoryarray=order), yaxis_title="Orders",
                      bargap=0.22, bargroupgap=0.06)
    return fig


def rate_compare(perf: pd.DataFrame, cat: str, cols: list[tuple[str, str]], overall: dict | None = None) -> go.Figure:
    """Several rates per category as grouped bars on one % axis."""
    t = tokens()
    fig = go.Figure()
    order = perf.sort_values(cols[0][0], ascending=False)[cat].astype(str).tolist()
    for i, (col, name) in enumerate(cols):
        fig.add_trace(go.Bar(x=perf[cat].astype(str), y=perf[col], name=name,
                             marker=dict(color=t["series"][i], cornerradius=3), customdata=perf[[cat]].values,
                             hovertemplate="%{x}: %{y:.1%}<extra>" + name + "</extra>"))
    _pct_axis(fig)
    fig.update_layout(barmode="group", xaxis=dict(categoryorder="array", categoryarray=order), bargap=0.22)
    return fig


def rate_dots(perf: pd.DataFrame, cat: str, overall: dict) -> go.Figure:
    """Success, return and late rate per category on one % axis: one row per category, one dot per
    rate, a thin line joining them, and dashed lines at the overall rates. Rows sorted by success."""
    t = tokens()
    d = perf.sort_values(["success_rate", "orders"], ascending=[True, True])
    series = (("success_rate", "Success", t["delivered"]), ("return_rate", "Returned", t["returned"]),
              ("sla_breach_rate", "Late", t["breach"]))
    fig = go.Figure()
    lo = d[[c for c, _, _ in series]].min(axis=1)
    hi = d[[c for c, _, _ in series]].max(axis=1)
    fig.add_trace(go.Scatter(x=np.column_stack([lo, hi, np.full(len(d), np.nan)]).ravel(),
                             y=np.repeat(d[cat].astype(str).values, 3), mode="lines",
                             line=dict(color=t["grid"], width=2), hoverinfo="skip", showlegend=False))
    for col, name, color in series:
        fig.add_trace(go.Scatter(x=d[col], y=d[cat].astype(str), mode="markers", name=name,
                                 marker=dict(size=11, color=color, line=dict(color=t["surface_solid"], width=1.5)),
                                 customdata=d[["orders"]].values,
                                 hovertemplate="%{y}: %{x:.1%} " + name.lower() + " (n=%{customdata[0]})<extra></extra>"))
        key = {"success_rate": "success_rate", "return_rate": "return_rate", "sla_breach_rate": "sla_breach_rate"}[col]
        if overall and key in overall and np.isfinite(overall[key]):
            fig.add_vline(x=overall[key], line=dict(color=color, width=1, dash="dot"), opacity=0.7)
    _pct_axis(fig, "x", [0, 1])
    fig.update_layout(yaxis=dict(showgrid=False, ticksuffix="  "), xaxis=dict(showgrid=True, gridcolor=t["grid"]),
                      margin=dict(l=8, r=16, t=36, b=8))
    return fig


def scatter_riders(riders: pd.DataFrame, x: str, y: str, x_title: str, y_title: str,
                   flag_col: str | None = None, flag_name: str = "Flagged", y_threshold: float | None = None,
                   x_threshold: float | None = None) -> go.Figure:
    """Rider scatter. Flagged riders in series colour 2, others in colour 1 (two series, legend)."""
    t = tokens()
    d = riders.dropna(subset=[x, y])
    fig = go.Figure()
    groups = [(d[~d[flag_col]], "Other riders", t["neutral_mark"]), (d[d[flag_col]], flag_name, t["series"][6])] \
        if flag_col else [(d, "Riders", t["series"][0])]
    for g, name, color in groups:
        fig.add_trace(go.Scatter(
            x=g[x], y=g[y], mode="markers", name=name,
            marker=dict(size=10, color=color, line=dict(color=t["surface_solid"], width=2), opacity=0.92),
            customdata=g[["delivery_man_id", "delivery_man_name", "working_area", "orders", "returned"]].values,
            hovertemplate=("<b>%{customdata[1]}</b> (ID %{customdata[0]}) · %{customdata[2]}<br>"
                           f"{x_title}: %{{x}}<br>{y_title}: %{{y:.1%}}<br>"
                           "%{customdata[4]} returned of %{customdata[3]} orders<extra></extra>")))
    if y_threshold is not None:
        fig.add_hline(y=y_threshold, line=dict(color=t["text_3"], width=1),
                      annotation_text=f"{y_threshold:.0%} return ratio", annotation_position="bottom right",
                      annotation_font=dict(color=t["text_2"], size=11))
    if x_threshold is not None:
        fig.add_vline(x=x_threshold, line=dict(color=t["text_3"], width=1),
                      annotation_text=f"{x_threshold:g} days", annotation_position="top right",
                      annotation_font=dict(color=t["text_2"], size=11))
    _pct_axis(fig)
    fig.update_layout(xaxis=dict(title=x_title, showgrid=True, gridcolor=t["grid"]), yaxis_title=y_title)
    return fig


def aging_box(df: pd.DataFrame, by: str, order: list[str], colors: dict, labels: dict | None = None) -> go.Figure:
    t = tokens()
    fig = go.Figure()
    for k in order:
        g = df[df[by] == k]
        if g.empty:
            continue
        fig.add_trace(go.Box(y=g["aging_hours"], name=(labels or {}).get(k, k), marker=dict(color=colors[k], size=5),
                             line=dict(width=1.5), boxpoints="all", jitter=0.4, pointpos=0, fillcolor="rgba(0,0,0,0)",
                             customdata=g[["order_id"]].values,
                             hovertemplate="Order %{customdata[0]}: %{y:.1f} h<extra></extra>"))
    fig.add_hline(y=24, line=dict(color=t["text_3"], width=1), annotation_text="24 h SLA",
                  annotation_position="top left", annotation_font=dict(color=t["text_2"], size=11))
    fig.add_hline(y=48, line=dict(color=t["text_3"], width=1), annotation_text="48 h SLA",
                  annotation_position="top left", annotation_font=dict(color=t["text_2"], size=11))
    fig.update_layout(showlegend=False, yaxis_title="Aging hours (pickup → final outcome)")
    return fig
