"""App-wide motion layer: the scripts in assets/motion.js and assets/section_expand.js (open any graph
section as a large centred panel, client side only), injected once per run from app.py. (Their stylesheets,
assets/motion.css and assets/section_expand.css, are loaded with the global CSS by utils.theme.inject_css.)

The injected content is constant (no data, no user input), so Streamlit keeps the same element
across reruns and page changes and the script is not re-executed by unrelated interactions. It
runs in the page itself (st.html with JavaScript enabled), like the theme sync in utils/theme.py.
"""
from __future__ import annotations

from functools import lru_cache

import streamlit as st

from config.settings import ASSETS_DIR


@lru_cache(maxsize=1)
def _script() -> str:
    return "\n".join((ASSETS_DIR / name).read_text(encoding="utf-8") for name in ("motion.js", "section_expand.js"))


def inject_motion() -> None:
    st.html(f'<div class="cb-motion-marker" aria-hidden="true"></div><script>{_script()}</script>',
            unsafe_allow_javascript=True)


def kpi_skeleton() -> str:
    """Placeholder tiles for a cold data load. Fades in only after 350 ms, so a fast
    (cached) load never flashes it."""
    tiles = '<div class="cb-skel-tile"></div>' * 4
    return f'<div class="cb-skel-row" aria-hidden="true">{tiles}</div>' * 2
