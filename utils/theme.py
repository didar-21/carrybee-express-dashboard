"""Design system: colour tokens, CSS injection, Plotly template and the theme switch.

How Dark/Light works (see docs/ASSUMPTIONS.md "Theme switching"):
* The selected theme lives in the URL (?theme=dark|light), so it survives reloads and
  page changes.
* Custom components (cards, KPI tiles, sidebar, page background) are themed by CSS
  variables injected below; Plotly charts use `plotly_template()`.
* Native Streamlit widgets and data grids are drawn by Streamlit's own theme. Both
  variants are defined in .streamlit/config.toml. The selector applies the matching
  native theme in place through Streamlit's theme menu.
"""
from __future__ import annotations

import json

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from config.settings import ASSETS_DIR

THEMES = ("dark", "light")

# Chart colours were validated with the dataviz palette validator (CVD + contrast) on
# the card surfaces below. Outcome colours are categorical slots 1-3 (blue/orange/aqua),
# NOT green/red, which fail colour-blind separation. Every chart also labels its series.
TOKENS = {
    "dark": {
        "bg": "#0b0f17", "bg_glow_1": "transparent", "bg_glow_2": "transparent",
        "surface": "#131925", "surface_solid": "#161b26", "surface_2": "rgba(255,255,255,0.03)",
        "sidebar": "rgba(14,19,29,0.92)", "border": "rgba(255,255,255,0.06)", "border_strong": "rgba(255,255,255,0.12)",
        "text": "#e8ecf3", "text_2": "#a3adbd", "text_3": "#8a94a6",
        "accent": "#f5a524", "accent_soft": "rgba(245,165,36,0.14)", "accent_text": "#ffc15e",
        "shadow": "0 1px 2px rgba(0,0,0,0.4), 0 8px 24px rgba(0,0,0,0.28)",
        "shadow_hover": "0 2px 4px rgba(0,0,0,0.45), 0 18px 40px -8px rgba(0,0,0,0.55)",
        "track": "rgba(255,255,255,0.07)", "shimmer": "rgba(255,255,255,0.06)",
        "scrim": "rgba(4,7,12,0.62)", "shadow_modal": "0 24px 70px -12px rgba(0,0,0,0.7), 0 0 0 1px rgba(255,255,255,0.06)",
        "grid": "#262d3b", "axis": "#3a4354",
        "series": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"],
        "delivered": "#338ced", "returned": "#e76624", "lost": "#00a888", "breach": "#e24d8b",
        "neutral_mark": "#4a5366", "highlight": "#338ced",
        "seq": ["#0e3d7e", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7"],
        "good_text": "#53c556", "bad_text": "#ff8a80", "warn_text": "#ffc15e",
    },
    "light": {
        "bg": "#f4f6fa", "bg_glow_1": "transparent", "bg_glow_2": "transparent",
        "surface": "#ffffff", "surface_solid": "#ffffff", "surface_2": "rgba(15,23,42,0.025)",
        "sidebar": "rgba(255,255,255,0.86)", "border": "rgba(15,23,42,0.08)", "border_strong": "rgba(15,23,42,0.16)",
        "text": "#0f172a", "text_2": "#4f5a6b", "text_3": "#687183",
        "accent": "#b87500", "accent_soft": "rgba(245,165,36,0.16)", "accent_text": "#8a5800",
        "shadow": "0 1px 2px rgba(15,23,42,0.06), 0 8px 24px rgba(15,23,42,0.06)",
        "shadow_hover": "0 2px 4px rgba(15,23,42,0.06), 0 18px 40px -10px rgba(15,23,42,0.18)",
        "track": "rgba(15,23,42,0.07)", "shimmer": "rgba(255,255,255,0.75)",
        "scrim": "rgba(15,23,42,0.34)", "shadow_modal": "0 24px 70px -12px rgba(15,23,42,0.35), 0 0 0 1px rgba(15,23,42,0.06)",
        "grid": "#e8ebf0", "axis": "#c5cbd6",
        "series": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"],
        "delivered": "#257de0", "returned": "#f47230", "lost": "#00b894", "breach": "#d6407e",
        "neutral_mark": "#c3c9d4", "highlight": "#257de0",
        "seq": ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#0f4a96"],
        "good_text": "#006c10", "bad_text": "#b42318", "warn_text": "#8a5800",
    },
}
FONT_STACK = "Inter, system-ui, -apple-system, 'Segoe UI', sans-serif"
MONO_STACK = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"


def current_design() -> str:
    """Optional design sample (?design=<name>), loaded from assets/designs/<name>.css after the base CSS.
    Only names of existing files are accepted; the choice is kept across page changes."""
    import re
    d = st.query_params.get("design", st.session_state.get("design", ""))
    d = d if re.fullmatch(r"[a-z0-9_-]{1,32}", d or "") and (ASSETS_DIR / "designs" / f"{d}.css").exists() else ""
    st.session_state["design"] = d
    if d and st.query_params.get("design") != d:
        st.query_params["design"] = d
    return d


def design_css() -> str:
    d = current_design()
    return "\n" + (ASSETS_DIR / "designs" / f"{d}.css").read_text(encoding="utf-8") if d else ""


def current_theme() -> str:
    t = st.query_params.get("theme", st.session_state.get("theme", "dark"))
    t = t if t in THEMES else "dark"
    st.session_state["theme"] = t
    if st.query_params.get("theme") != t:   # page changes clear query params: keep the URL in step
        st.query_params["theme"] = t
    return t


def set_theme(t: str) -> None:
    if t in THEMES:
        st.session_state["theme"] = t
        st.query_params["theme"] = t


def tokens() -> dict:
    return TOKENS[current_theme()]


def status_colors() -> dict:
    t = tokens()
    return {"Delivery": t["delivered"], "Return": t["returned"], "Lost": t["lost"]}


def inject_css() -> None:
    t = tokens()
    variables = "\n".join(f"  --cb-{k.replace('_', '-')}: {v};" for k, v in t.items() if isinstance(v, str))
    css = "\n".join((ASSETS_DIR / name).read_text(encoding="utf-8") for name in ("styles.css", "motion.css", "section_expand.css"))
    css += design_css()
    fonts = "@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&display=swap');"
    st.html(f"<style>{fonts}\n:root {{\n{variables}\n  --cb-font: {FONT_STACK};\n  --cb-mono: {MONO_STACK};\n}}\n{css}</style>")


def sync_native_theme() -> None:
    """Use Streamlit's own theme action to update native widgets without reloading."""
    want = "Light" if current_theme() == "light" else "Dark"
    st.html(f"""
<script>
(function() {{
  const want = {json.dumps(want)};
  const selectTheme = () => {{
    const menu = document.querySelector('[data-testid="stMainMenuButton"]');
    if (!menu) return;
    const state = window.carrybeeNativeTheme ??= {{}};
    state.wanted = want;
    if (state.pending || state.applied === want) return;
    state.pending = true;

    const openedHere = menu.getAttribute('aria-expanded') !== 'true';
    const focus = document.activeElement;
    const root = document.documentElement;
    const finish = () => {{
      observer.disconnect();
      clearTimeout(timeout);
      if (openedHere) {{
        if (menu.getAttribute('aria-expanded') === 'true') menu.click();
        requestAnimationFrame(() => {{
          if (!state.pending) root.removeAttribute('data-cb-theme-sync');
          if (focus instanceof HTMLElement) focus.focus({{preventScroll: true}});
        }});
      }}
      state.pending = false;
    }};
    const apply = () => {{
      const choice = document.querySelector(
        '[data-testid="stMainMenuItem-theme-' + state.wanted + '"]'
      );
      if (!choice) return;
      if (choice.getAttribute('aria-checked') !== 'true') choice.click();
      state.applied = state.wanted;
      finish();
    }};
    const observer = new MutationObserver(apply);
    const timeout = setTimeout(finish, 1500);
    observer.observe(document.body, {{childList: true, subtree: true}});
    if (openedHere) {{
      root.setAttribute('data-cb-theme-sync', '');
      menu.click();
    }}
    apply();
  }};
  if (document.querySelector('[data-testid="stMainMenuButton"]')) {{
    selectTheme();
  }} else {{
    const observer = new MutationObserver(() => {{
      if (!document.querySelector('[data-testid="stMainMenuButton"]')) return;
      observer.disconnect();
      selectTheme();
    }});
    observer.observe(document.body, {{childList: true, subtree: true}});
    setTimeout(() => observer.disconnect(), 1500);
  }}
}})();
</script>""", unsafe_allow_javascript=True)


# ------------------------------------------------------------------ Plotly
def plotly_template() -> go.layout.Template:
    t = tokens()
    tpl = go.layout.Template()
    tpl.layout = go.Layout(
        font=dict(family=FONT_STACK, size=12, color=t["text_2"]),
        title=dict(font=dict(size=14, color=t["text"]), x=0, xanchor="left"),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        colorway=t["series"],
        margin=dict(l=8, r=8, t=36, b=8),
        hoverlabel=dict(bgcolor=t["surface_solid"], bordercolor=t["border_strong"],
                        font=dict(family=FONT_STACK, color=t["text"], size=12)),
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                    font=dict(color=t["text_2"], size=11), bgcolor="rgba(0,0,0,0)", title_text=""),
        xaxis=dict(gridcolor=t["grid"], linecolor=t["axis"], zeroline=False, showgrid=False, automargin=True,
                   tickfont=dict(color=t["text_2"]), title_font=dict(color=t["text_2"], size=11)),
        yaxis=dict(gridcolor=t["grid"], linecolor=t["axis"], zeroline=False, showgrid=True, gridwidth=1, automargin=True,
                   tickfont=dict(color=t["text_2"]), title_font=dict(color=t["text_2"], size=11)),
        bargap=0.28, bargroupgap=0.08,
        hovermode="closest",
    )
    return tpl


def apply_plotly_defaults() -> None:
    """Register both templates. Figures get their template explicitly in components.charts.show,
    because pio.templates.default is process-wide and would leak between users' sessions."""
    pio.templates["carrybee"] = plotly_template()
