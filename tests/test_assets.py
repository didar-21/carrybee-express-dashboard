"""Static checks on the injected front-end assets.

assets/*.css go into one <style> and motion.js + section_expand.js into one <script> via st.html.
Streamlit sanitises that HTML: a <style> whose text contains something that looks like a tag
(e.g. "<chart key>" in a comment) is dropped whole, and the app loses all of its styling.
"""
import re

from components import motion
from config.settings import ASSETS_DIR

TAG_LIKE = re.compile(r"<[A-Za-z/!?]")
CSS = ("styles.css", "motion.css", "section_expand.css")


def test_css_has_no_tag_like_text():
    for name in CSS:
        text = (ASSETS_DIR / name).read_text(encoding="utf-8")
        found = [m.group(0) for m in TAG_LIKE.finditer(text)]
        assert not found, f"{name} contains tag-like text {found[:3]}; it would drop the whole stylesheet"


def test_scripts_cannot_close_their_script_tag():
    for name in ("motion.js", "section_expand.js"):
        assert "</script" not in (ASSETS_DIR / name).read_text(encoding="utf-8").lower(), name


def test_section_expand_is_loaded_and_client_side():
    """The section expand module is injected with the motion script and styled by the global CSS; it
    never talks to the server (no rerun): it only moves the live section and resizes its charts."""
    motion._script.cache_clear()
    script = motion._script()
    assert "__cbSection" in script and "__cbMotion" in script
    theme_src = (ASSETS_DIR.parent / "utils" / "theme.py").read_text(encoding="utf-8")
    assert '"section_expand.css"' in theme_src
    js = (ASSETS_DIR / "section_expand.js").read_text(encoding="utf-8")
    for forbidden in ("fetch(", "XMLHttpRequest", "WebSocket", "sendMessage", "setComponentValue"):
        assert forbidden not in js, forbidden
    css = (ASSETS_DIR / "section_expand.css").read_text(encoding="utf-8")
    assert 'data-cb-sx="open"' in css and 'setAttribute("data-cb-sx", "open")' in js
