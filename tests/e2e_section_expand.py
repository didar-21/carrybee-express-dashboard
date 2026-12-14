"""Browser check of the section expand panel (assets/section_expand.js) on every page, in both themes:

    PYTHONUTF8=1 python tests/e2e_section_expand.py http://localhost:8599 [screenshot dir]

For every section (card) that holds a graph (Plotly chart, segmented bar or progress meters): an expand
button sits in its top-right corner; a click opens that very section (title, description, charts,
legends, meters, notes: the same element, not a copy) as a large centred panel over a dimmed, blurred
page, with an opening animation and without sending anything to the server (no rerun). Charts are
redrawn larger with the same data and settle (no redraw loop); tooltips, box zoom, pan, reset and
double-click reset work. The ×, Esc and a click on the backdrop each close it with the exit animation;
afterwards every section is back in its place, charts at their page size, filters/KPIs/data unchanged.
Also: click-to-filter inside an open section, and a phone-size check. Uses the installed Edge, like the
other browser checks. Exit code 1 on any failure.
"""
import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "build"))
try:
    from pw_util import go, open_app          # build/ helpers (gitignored); minimal fallbacks below
except ImportError:                           # pragma: no cover
    def go(pg, url, tries=4):
        for _ in range(tries):
            try:
                pg.goto(url)
                return
            except Exception:
                time.sleep(3)

    def open_app(pg, base, theme="dark"):
        go(pg, f"{base}/?theme={theme}")
        pg.wait_for_selector('[data-testid="stMain"] .cb-header', timeout=90000)
        time.sleep(6)

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8599"
SHOTS = Path(sys.argv[2]) if len(sys.argv) > 2 else None
PAGES = ["", "city-performance", "delivery-men", "orders", "city-change", "sql-assessment", "data-quality"]
CLOSERS = ["x", "esc", "backdrop"]
GRAPH = ".stPlotlyChart, .cb-seg, .cb-meter"
# Counts every message the page sends to the Streamlit server (a rerun is one), and page errors.
INIT = """window.__cbWs = 0;
(function () { const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function () { window.__cbWs++; return send.apply(this, arguments); }; })();
window.__cbErrs = [];
window.addEventListener('error', e => window.__cbErrs.push(String(e.message)));
window.addEventListener('unhandledrejection', e => window.__cbErrs.push('rejection: ' + String(e.reason)));"""
STATE_JS = """() => JSON.stringify({
  inputs: [...document.querySelectorAll('[data-testid="stMain"] input')].map(i => i.value),
  charts: [...document.querySelectorAll('[data-testid="stMain"] .js-plotly-plot')].map(g => JSON.stringify(g.data)),
  kpis: [...document.querySelectorAll('.cb-kpi-value')].map(k => k.textContent)})"""
# Every section's place on the page (document coordinates), and every chart's drawn size.
LAYOUT_JS = """() => { const m = document.querySelector('[data-testid="stMain"]'), s = m.scrollTop;
  return JSON.stringify({cards: [...document.querySelectorAll('[class*="st-key-card_"]')].map(c => {
      const r = c.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y + s), Math.round(r.width), Math.round(r.height)]; }),
    charts: [...document.querySelectorAll('[data-testid="stMain"] .js-plotly-plot')].map(g =>
      [Math.round(g._fullLayout.width), Math.round(g._fullLayout.height)])}); }"""
SHOWING_JS = """() => (document.querySelector('[data-testid="stMain"]').innerText.match(/Showing [0-9,]+ of [0-9,]+ orders[^\\n]*/) || [''])[0]"""
# Section text without Plotly's axis tick labels (Plotly may show or hide an edge tick label after a
# redraw; that is not section content), and whether every chart is drawn inside its own area.
TEXT_JS = """c => { const ticks = new Set([...c.querySelectorAll('.xtick text, .ytick text')].map(t => t.textContent.trim()));
  return c.innerText.split('\\n').filter(l => !ticks.has(l.trim())).join('\\n'); }"""
DRAWN_JS = """c => [...c.querySelectorAll('.js-plotly-plot')].every(g => { const f = g._fullLayout, z = f._size;
  return z.l + z.w + z.r <= f.width + 2 && z.t + z.h + z.b <= f.height + 2; })"""
RANGES_JS = """gd => ['xaxis','yaxis'].flatMap(a => ((gd._fullLayout[a] || {}).range || [])
    .map(v => typeof v === 'string' ? Date.parse(v.replace(' ', 'T')) : v))"""

fails, checks, tested = [], 0, []


def ok(cond, msg):
    global checks
    checks += 1
    if not cond:
        fails.append(msg)
        print("  FAIL", msg)
    return cond


def same(a, b, tol=1e-6):
    """Equal ranges within `tol` of each axis span (pairs: x0, x1, y0, y1)."""
    if len(a) != len(b):
        return False
    for i in range(0, len(a), 2):
        span = max(abs(a[i + 1] - a[i]), 1e-9)
        if abs(a[i] - b[i]) > tol * span or abs(a[i + 1] - b[i + 1]) > tol * span:
            return False
    return True


def wait_layout(pg, want, timeout=4.0):
    """Charts settle back to their page size a moment after the panel closes."""
    end = time.time() + timeout
    while time.time() < end:
        if pg.evaluate(LAYOUT_JS) == want:
            return True
        time.sleep(0.2)
    return pg.evaluate(LAYOUT_JS) == want


def hover_label(pg, gd_sel):
    """Hover data marks (then a grid over the plot) until Plotly shows a tooltip; returns its text."""
    pts = pg.evaluate(f"""() => {{ const g = document.querySelector('{gd_sel}');
        const els = [...g.querySelectorAll('.barlayer .point, .scatterlayer .point, .boxlayer .point')];
        const pick = els.filter((_, i) => i % Math.max(1, Math.floor(els.length / 6)) === 0).slice(0, 8);
        const r = g.querySelector('.nsewdrag').getBoundingClientRect();
        return pick.map(e => {{ const b = e.getBoundingClientRect(); return [b.x + b.width / 2, b.y + b.height / 2]; }})
          .filter(p => p[0] > 0 && p[1] > 0)
          .concat([.3, .5, .7].flatMap(fx => [.3, .5, .7].map(fy => [r.x + r.width * fx, r.y + r.height * fy]))); }}""")
    for x, y in pts:
        pg.mouse.move(x, y, steps=3)
        time.sleep(0.25)
        t = pg.evaluate(f"() => document.querySelector('{gd_sel} .hoverlayer')?.textContent || ''")
        if t.strip():
            return t.strip()
    return ""


def zoom_pan_reset(pg, sel, label):
    gd = pg.locator(sel)
    r = pg.evaluate(f"() => {{ const b = document.querySelector('{sel} .nsewdrag').getBoundingClientRect(); return {{x: b.x, y: b.y, w: b.width, h: b.height}}; }}")
    before = gd.evaluate(RANGES_JS)

    def drag(fx0, fy0, fx1, fy1):
        pg.mouse.move(r["x"] + r["w"] * fx0, r["y"] + r["h"] * fy0)
        pg.mouse.down()
        pg.mouse.move(r["x"] + r["w"] * fx1, r["y"] + r["h"] * fy1, steps=8)
        pg.mouse.up()
        time.sleep(0.6)

    drag(.35, .3, .65, .7)                                     # box zoom (default drag)
    zoomed = gd.evaluate(RANGES_JS)
    ok(not same(zoomed, before) and same(gd.evaluate(RANGES_JS), zoomed),
       f"{label}: box zoom did not change (or keep) the axes")
    # Plotly resets by re-running autorange; marker padding may move it a hair.
    pg.mouse.dblclick(r["x"] + r["w"] * .5, r["y"] + r["h"] * .5)
    time.sleep(0.8)
    ok(same(gd.evaluate(RANGES_JS), before, tol=0.02), f"{label}: double-click did not reset the view")
    drag(.35, .3, .65, .7)
    pg.locator(f'{sel} .modebar-btn[data-title="Reset axes"]').click()
    time.sleep(0.6)
    ok(same(gd.evaluate(RANGES_JS), before, tol=0.02), f"{label}: reset axes did not restore the view")
    pg.locator(f'{sel} .modebar-btn[data-title="Pan"]').click()
    drag(.5, .5, .3, .4)
    ok(not same(gd.evaluate(RANGES_JS), before), f"{label}: pan did not move the axes")
    pg.locator(f'{sel} .modebar-btn[data-title="Reset axes"]').click()
    pg.locator(f'{sel} .modebar-btn[data-title="Zoom"]').click()
    time.sleep(0.4)


def close_section(pg, card, how, label):
    if how == "x":
        card.locator(":scope > .cb-sx-close").click()
    elif how == "esc":
        pg.keyboard.press("Escape")
    else:
        box = card.bounding_box()
        vp = pg.viewport_size
        pg.mouse.click(max(4, box["x"] / 2), vp["height"] / 2) if box["x"] > 8 else \
            pg.mouse.click(vp["width"] / 2, max(4, box["y"] / 2))
    time.sleep(0.06)
    ok(pg.evaluate("() => !!document.querySelector('.cb-sx-backdrop[data-closing]')"), f"{label}: no closing animation ({how})")
    try:
        pg.wait_for_selector(".cb-sx-backdrop", state="detached", timeout=3000)
        gone = True
    except Exception:
        gone = False
    ok(gone and not card.evaluate("c => c.hasAttribute('data-cb-sx')"), f"{label}: section did not close ({how})")


def check_section(pg, theme, page, key, closer, shot=None, deep=True):
    label = f"[{theme}] {page}/{key.replace('st-key-card_', '')}"
    card = pg.locator(f".{key}")
    btn = card.locator(":scope > .cb-sxbtn")
    btn.scroll_into_view_if_needed()
    time.sleep(0.5)
    pos = card.evaluate("""c => { const b = c.querySelector(':scope > .cb-sxbtn').getBoundingClientRect(), r = c.getBoundingClientRect();
        return {dr: r.right - b.right, dt: b.top - r.top, w: b.width, title: c.querySelector('.cb-card-title')?.textContent || '',
                hit: !!document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2)?.closest('.cb-sxbtn')}; }""")
    ok(0 <= pos["dr"] <= 24 and 0 <= pos["dt"] <= 24 and pos["w"] >= 28 and pos["hit"],
       f"{label}: button not visible in the top-right corner {pos}")
    pg.mouse.move(2, 2)                                        # no Plotly hover label in the text
    time.sleep(0.3)
    page_box = card.bounding_box()
    page_text = card.evaluate(TEXT_JS)
    page_graphs = card.evaluate(f"c => c.querySelectorAll('{GRAPH}').length")
    page_charts = card.evaluate("c => [...c.querySelectorAll('.js-plotly-plot')].map(g => [g._fullLayout.width, g._fullLayout.height, JSON.stringify(g.data)])")
    state, layout = pg.evaluate(STATE_JS), pg.evaluate(LAYOUT_JS)
    ws = pg.evaluate("() => window.__cbWs")
    card.evaluate("c => { window.__cbDraws = 0; c.querySelectorAll('.js-plotly-plot').forEach(g => g.on('plotly_afterplot', () => window.__cbDraws++)); }")

    btn.click()
    time.sleep(0.05)
    anim = card.evaluate("c => c.parentElement.getAnimations().length > 0")
    ok(anim, f"{label}: no opening animation")
    time.sleep(1.5)                                            # opening, redraw at the panel size
    ok(pg.evaluate("() => window.__cbWs") == ws, f"{label}: opening sent messages to the server (rerun)")
    info = card.evaluate("""c => { const r = c.parentElement.getBoundingClientRect();
        const probe = document.createElement('div'); probe.style.color = 'var(--cb-surface-solid)'; document.body.appendChild(probe);
        const want = getComputedStyle(probe).color; probe.remove();
        const back = document.querySelector('.cb-sx-backdrop'), bs = back && getComputedStyle(back);
        return {l: r.left, r: innerWidth - r.right, t: r.top, b: innerHeight - r.bottom, w: r.width, h: r.height, vw: innerWidth, vh: innerHeight,
                bg: getComputedStyle(c).backgroundColor, want, role: c.getAttribute('role'), modal: c.getAttribute('aria-modal'),
                back: !!back, blur: bs ? bs.backdropFilter : '', focus: document.activeElement.className,
                top: document.elementFromPoint(innerWidth / 2, Math.min(innerHeight - 30, r.top + 40))?.closest('[data-cb-sx]') === c,
                text: c.innerText, graphs: c.querySelectorAll('""" + GRAPH + """').length,
                overflowX: c.scrollWidth > c.clientWidth + 1}; }""")
    ok(abs(info["l"] - info["r"]) <= 2 and abs(info["t"] - info["b"]) <= 2, f"{label}: panel not centred {info['l']:.0f},{info['r']:.0f},{info['t']:.0f},{info['b']:.0f}")
    ok(info["w"] >= min(1400, info["vw"] - 60), f"{label}: panel narrow ({info['w']:.0f} of {info['vw']})")
    ok(info["back"] and "blur" in info["blur"], f"{label}: no dimmed, blurred backdrop ({info['blur']!r})")
    ok(info["top"], f"{label}: the panel is not on top")
    ok(info["bg"] == info["want"], f"{label}: panel background {info['bg']} is not the theme surface {info['want']}")
    ok(info["role"] == "dialog" and info["modal"] == "true" and "cb-sx-close" in info["focus"],
       f"{label}: dialog semantics or focus wrong ({info['role']}, {info['modal']}, {info['focus']!r})")
    ok(info["graphs"] == page_graphs and pos["title"].strip() in info["text"] and not info["overflowX"],
       f"{label}: section content differs in the panel")
    charts = card.evaluate("c => [...c.querySelectorAll('.js-plotly-plot')].map(g => [g._fullLayout.width, g._fullLayout.height, JSON.stringify(g.data)])")
    for i, (pc, oc) in enumerate(zip(page_charts, charts)):
        ok(oc[2] == pc[2], f"{label}: chart {i} data differs in the panel")
        ok(oc[0] > pc[0] + 100 and oc[1] >= pc[1] - 1, f"{label}: chart {i} not larger ({oc[0]:.0f}x{oc[1]:.0f} vs {pc[0]:.0f}x{pc[1]:.0f})")
    if page_charts:
        n = pg.evaluate("() => window.__cbDraws")
        time.sleep(1.5)
        ok(pg.evaluate("() => window.__cbDraws") == n, f"{label}: charts keep redrawing while open")
    else:
        ok(info["w"] >= page_box["width"], f"{label}: section not as wide in the panel")
    tip = ""
    if page_charts and deep:
        sel = f".{key} .js-plotly-plot"
        tip = hover_label(pg, sel)
        ok(bool(tip), f"{label}: no tooltip on hover")
        if shot:
            pg.mouse.move(*[v for v in pg.evaluate(f"() => {{ const r = document.querySelector('{sel} .nsewdrag').getBoundingClientRect(); return [r.x + r.width * .55, r.y + r.height * .45]; }}")])
            time.sleep(0.4)
        zoom_pan_reset(pg, sel, label)
    if shot:
        pg.screenshot(path=str(shot))
    pg.mouse.move(2, 2)
    time.sleep(0.3)
    ws, state = pg.evaluate("() => window.__cbWs"), pg.evaluate(STATE_JS)   # after any in-panel interaction
    close_section(pg, card, closer, label)
    ok(wait_layout(pg, layout), f"{label}: page layout or chart sizes not restored after closing")
    ok(pg.evaluate("() => document.activeElement.classList.contains('cb-sxbtn')"), f"{label}: focus not back on the expand button")
    ok(not pg.evaluate("() => document.querySelector('.cb-sx-spacer, .cb-sx-close, [data-cb-sx-holder]')"), f"{label}: leftovers after closing")
    ok(pg.evaluate("() => window.__cbWs") == ws, f"{label}: closing sent messages to the server (rerun)")
    ok(pg.evaluate(STATE_JS) == state, f"{label}: filters, KPIs or page charts changed")
    pg.mouse.move(2, 2)
    time.sleep(0.3)
    ok(card.evaluate(DRAWN_JS), f"{label}: a chart is not drawn at its page size after closing")
    ok(card.evaluate(TEXT_JS) == page_text, f"{label}: section content changed after closing")
    what = f"{len(page_charts)} chart(s)" if page_charts else "bars/meters"
    tested.append(f"{label}: {what}, panel {info['w']:.0f}x{info['h']:.0f}, closed via {closer}"
                  + (f"; tooltip {tip[:36]!r}" if tip else ""))
    print(f"  {label}: ok ({what}, panel {info['w']:.0f}x{info['h']:.0f}, closed via {closer})")


def reveal_all(pg):
    for _ in range(12):
        pg.mouse.move(900, 500)
        pg.mouse.wheel(0, 700)
        time.sleep(0.3)
    time.sleep(1.5)


def check_page(pg, theme, path):
    page = path or "overview"
    go(pg, f"{BASE}/{path}?theme={theme}")
    pg.wait_for_selector('[data-testid="stMain"] .cb-header', timeout=90000)
    try:
        pg.wait_for_selector(".cb-sxbtn", timeout=60000)
    except Exception:
        pass
    time.sleep(3)
    reveal_all(pg)
    keys = pg.evaluate("""(G) => [...document.querySelectorAll('[class*="st-key-card_"]')]
        .filter(c => !c.parentElement.closest('[class*="st-key-card_"]') && c.querySelector(G) && c.offsetParent !== null)
        .map(c => [...c.classList].find(k => k.startsWith('st-key-card_')))""", GRAPH)
    n_btns = pg.evaluate("() => [...document.querySelectorAll('.cb-sxbtn')].filter(b => b.offsetParent !== null).length")
    stray = pg.evaluate("""(G) => [...document.querySelectorAll('.cb-sxbtn')].filter(b => !b.parentElement.querySelector(G)).length""", GRAPH)
    charts = pg.evaluate("""() => [...document.querySelectorAll('[data-testid="stMain"] .stPlotlyChart')]
        .filter(c => !c.closest('[class*="st-key-card_"]')).length""")
    print(f"[{theme}] {page}: {len(keys)} graph sections, {n_btns} expand buttons")
    ok(len(keys) > 0 and n_btns == len(keys) and stray == 0, f"[{theme}] {page}: {len(keys)} graph sections but {n_btns} buttons ({stray} stray)")
    ok(charts == 0, f"[{theme}] {page}: {charts} chart(s) outside any section")
    for i, k in enumerate(keys):
        shot = SHOTS / f"{theme}_{page}_{k.replace('st-key-card_', '')}.png" if SHOTS and i == 0 else None
        check_section(pg, theme, page, k, CLOSERS[i % len(CLOSERS)], shot)


def check_filter_inside(pg, theme):
    """Overview: open the order status section and click a bar in it (click-to-filter)."""
    go(pg, f"{BASE}/?theme={theme}")
    pg.wait_for_selector(".st-key-card_status .js-plotly-plot .main-svg", timeout=90000)
    time.sleep(3)
    before = pg.evaluate(SHOWING_JS)
    card = pg.locator(".st-key-card_status")
    card.locator(":scope > .cb-sxbtn").scroll_into_view_if_needed()
    time.sleep(0.5)
    card.locator(":scope > .cb-sxbtn").click()
    time.sleep(1.6)
    data0 = card.evaluate("c => JSON.stringify(c.querySelector('.js-plotly-plot').data)")
    bb = card.locator(".barlayer .point path").first.bounding_box()
    pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    try:
        pg.wait_for_function(f"() => ({SHOWING_JS})() !== {json.dumps(before)}", timeout=30000)
    except Exception:
        pass
    time.sleep(4)
    shown = pg.evaluate(SHOWING_JS)
    ok(shown and shown != before, f"[{theme}] filter inside panel: click-to-filter did not apply ({before!r} -> {shown!r})")
    still = card.evaluate("c => c.hasAttribute('data-cb-sx') && !!document.querySelector('.cb-sx-backdrop')")
    ok(still, f"[{theme}] filter inside panel: the panel did not stay open through the rerun")
    # The status filter applies to every chart, this one included: it now draws the filtered orders only.
    redrawn = card.evaluate("c => JSON.stringify(c.querySelector('.js-plotly-plot').data)") != data0
    ok(redrawn, f"[{theme}] filter inside panel: the chart in the panel was not redrawn with the filtered data")
    if SHOTS:
        pg.screenshot(path=str(SHOTS / f"{theme}_overview_status_filtered.png"))
    pg.keyboard.press("Escape")
    time.sleep(1.5)
    ok(pg.evaluate(SHOWING_JS) == shown, f"[{theme}] filter inside panel: filter lost on closing")
    tested.append(f"[{theme}] overview/status: click-to-filter inside the panel ({shown!r}); panel stayed open; kept after closing")
    print(f"  filter inside panel: {shown!r}")
    pg.get_by_role("button", name="Reset").first.click()
    time.sleep(4)


def check_phone(b):
    ctx = b.new_context(viewport={"width": 390, "height": 844})
    ctx.add_init_script(INIT)
    pg = ctx.new_page()
    open_app(pg, BASE, "light")
    pg.wait_for_selector(".st-key-card_daily > .cb-sxbtn", timeout=60000)
    time.sleep(2)
    # On a phone Streamlit opens the sidebar over the page; a user closes it first (any tap outside does).
    if pg.evaluate("() => document.querySelector('[data-testid=\"stSidebar\"]')?.getAttribute('aria-expanded') === 'true'"):
        pg.mouse.click(370, 820)
        time.sleep(1)
    card = pg.locator(".st-key-card_daily")
    btn = card.locator(":scope > .cb-sxbtn")
    btn.scroll_into_view_if_needed()
    time.sleep(0.6)
    bb = btn.bounding_box()
    hit = pg.evaluate(f"() => !!document.elementFromPoint({bb['x'] + 16}, {bb['y'] + 16})?.closest('.cb-sxbtn')")
    ok(hit, "[phone] expand button is covered by another element")
    btn.click()
    time.sleep(1.8)
    fit = card.evaluate("""c => { const p = c.parentElement.getBoundingClientRect(), g = c.querySelector('.js-plotly-plot');
        return {pl: p.left, pr: p.right, pt: p.top, pb: p.bottom, gw: g._fullLayout.width, gh: g._fullLayout.height,
                vw: innerWidth, vh: innerHeight, ox: c.scrollWidth > c.clientWidth + 1}; }""")
    ok(fit["pl"] >= 0 and fit["pr"] <= fit["vw"] and fit["pt"] >= 0 and fit["pb"] <= fit["vh"] and fit["gh"] > 300 and not fit["ox"],
       f"[phone] panel does not fit the screen {fit}")
    if SHOTS:
        pg.screenshot(path=str(SHOTS / "phone_light_daily.png"))
    close_section(pg, card, "x", "[phone]")
    tested.append(f"[phone 390x844] overview/daily: panel {fit['pr'] - fit['pl']:.0f}x{fit['pb'] - fit['pt']:.0f}, "
                  f"chart {fit['gw']:.0f}x{fit['gh']:.0f}")
    print(f"[phone] {json.dumps(fit)}")
    ctx.close()


if SHOTS:
    SHOTS.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    for theme in ("dark", "light"):
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_init_script(INIT)
        pg = ctx.new_page()
        open_app(pg, BASE, theme)
        for path in PAGES:
            check_page(pg, theme, path)
            errs = pg.evaluate("() => window.__cbErrs.splice(0)")
            ok(not errs, f"[{theme}] {path or 'overview'}: page errors {errs[:3]}")
        check_filter_inside(pg, theme)
        ctx.close()
    check_phone(browser)
    browser.close()

print("\nSections tested:")
for t in tested:
    print("  " + t)
print(f"\n{checks - len(fails)}/{checks} checks passed")
for f in fails:
    print("FAIL", f)
sys.exit(1 if fails else 0)
