"""Browser interaction checks against a running app (not collected by pytest).

    python tests/e2e_interactions.py http://localhost:8599

Prints PASS/FAIL per check and exits non-zero on any failure. Uses the installed
Microsoft Edge through Playwright."""
import re
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8599"
results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""), flush=True)


def settle(pg, extra=1.5):
    pg.wait_for_load_state("networkidle")
    time.sleep(1.0)
    for _ in range(80):
        if pg.locator('[data-testid="stStatusWidget"]').count() == 0:
            break
        time.sleep(0.4)
    time.sleep(extra)


def caption(pg):
    t = pg.get_by_text(re.compile(r"Showing [\d,]+ of 700 orders")).first.inner_text()
    return int(re.search(r"Showing ([\d,]+)", t).group(1).replace(",", ""))


def exceptions(pg):
    return pg.locator('[data-testid="stException"]').count()


with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    pg = b.new_page(viewport={"width": 1500, "height": 1100})

    pg.goto(f"{BASE}/?theme=dark")
    settle(pg, 3)
    check("overview loads with all 700 orders", caption(pg) == 700)

    # Global city filter
    pg.locator('[data-testid="stMultiSelect"]').first.click()
    pg.get_by_role("option", name="Dhaka", exact=True).click()
    pg.keyboard.press("Escape")
    settle(pg)
    n = caption(pg)
    check("city filter (Dhaka) updates KPIs", n == 114, f"{n} orders")

    # Filter persists on another page via the sidebar navigation
    pg.get_by_role("link", name="Delivery Man Performance").click()
    settle(pg, 2.5)
    n = caption(pg)
    check("filter persists across pages", n == 114, f"{n} orders")
    check("theme kept after page change", "theme=dark" in pg.url, pg.url)

    # Back to overview, reset, then cross-filter by clicking the 'Returned' bar
    pg.get_by_role("link", name="Overview").click()
    settle(pg, 2.5)
    pg.get_by_role("button", name="Reset").first.click()
    settle(pg)
    check("reset clears filters", caption(pg) == 700)
    bars = pg.locator('[class*="st-key-card_status"] g.point > path')
    if bars.count() >= 2:
        bb = bars.nth(1).bounding_box()  # bars are drawn bottom-up: Lost, Returned, Delivered
        x, y = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
        pg.mouse.move(x - 5, y, steps=3)
        pg.mouse.move(x, y, steps=5)      # Plotly resolves the clicked point from hover
        time.sleep(0.6)
        pg.mouse.down(); time.sleep(0.05); pg.mouse.up()
        settle(pg, 2)
        n = caption(pg)
        check("clicking a status bar cross-filters the page", n == 188 and exceptions(pg) == 0, f"{n} orders")
    else:
        check("status bars found for click test", False)
    pg.get_by_role("button", name="Reset").first.click()
    settle(pg, 2)
    check("reset after a chart click stays reset", caption(pg) == 700 and exceptions(pg) == 0)

    # Theme changes preserve the document, active filter and native widgets.
    pg.locator('[data-testid="stMultiSelect"]').first.click()
    pg.get_by_role("option", name="Dhaka", exact=True).click()
    pg.keyboard.press("Escape")
    settle(pg)
    pg.evaluate("window.themeSwitchProbe = true")
    for choice, color in (("Light", "244, 246, 250"), ("Dark", "11, 15, 23")):
        pg.locator('.st-key-toolbar').get_by_text(choice, exact=True).click()
        settle(pg)
        bg = pg.evaluate("getComputedStyle(document.querySelector('.stApp')).backgroundColor")
        check(f"theme switches to {choice} with the filter intact",
              f"theme={choice.lower()}" in pg.url and color in bg and caption(pg) == 114)
        check("theme switch keeps the same document", pg.evaluate("window.themeSwitchProbe") is True)
        pg.get_by_test_id("stMainMenuButton").click()
        native = pg.get_by_test_id(f"stMainMenuItem-theme-{choice}")
        check(f"native widgets use {choice}", native.get_attribute("aria-checked") == "true")
        pg.keyboard.press("Escape")
    pg.get_by_role("button", name="Reset").first.click()
    settle(pg)

    # Order analysis: empty state and order detail
    pg.goto(f"{BASE}/orders?theme=dark")
    settle(pg, 3)
    pg.get_by_placeholder("e.g. 4000123").fill("4000004")
    pg.keyboard.press("Enter")
    settle(pg, 2)
    check("order search finds order 4000004 and shows its logs",
          pg.get_by_text("Order logs").count() > 0 and pg.get_by_text("City Change processed").count() > 0)
    pg.get_by_placeholder("e.g. 4000123").fill("9999999")
    pg.keyboard.press("Enter")
    settle(pg, 2)
    check("no-match search shows the empty state", pg.get_by_text("No orders match these filters.").count() > 0)

    # SQL page re-run
    pg.goto(f"{BASE}/sql-assessment?theme=dark")
    settle(pg, 4)
    pg.get_by_text("Edit this query").first.click()
    time.sleep(0.5)
    pg.get_by_role("button", name="Run").first.click()
    settle(pg, 2)
    check("SQL Q1A re-executes without error", exceptions(pg) == 0 and pg.get_by_text("67.57").count() > 0)

    for path in ("overview", "city-performance", "delivery-men", "orders", "city-change", "sql-assessment",
                 "data-quality"):
        pg.goto(f"{BASE}/{path}?theme=dark")
        settle(pg, 2.5)
        check(f"{path}: no exceptions", exceptions(pg) == 0)

    # City Performance: clicking a city bar opens that city's detail
    pg.goto(f"{BASE}/city-performance?theme=dark")
    settle(pg, 3)
    cbars = pg.locator('[class*="st-key-card_orders"] g.point > path')
    bb = cbars.nth(0).bounding_box()   # bottom bar = smallest city (Feni)
    x, y = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
    pg.mouse.move(x - 3, y, steps=3); pg.mouse.move(x, y, steps=5); time.sleep(0.6)
    pg.mouse.down(); time.sleep(0.05); pg.mouse.up()
    settle(pg, 2.5)
    check("clicking a city bar opens its detail", pg.get_by_text("Feni · Orders").count() > 0 and exceptions(pg) == 0)

    # Mobile width
    m = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True)
    m.goto(f"{BASE}/?theme=dark")
    overflow = None
    for _ in range(3):
        settle(m, 4)
        try:
            overflow = m.evaluate("document.querySelector('[data-testid=\"stMain\"]').scrollWidth - window.innerWidth")
            break
        except Exception:
            time.sleep(3)
    m.screenshot(path="build/shots/mobile_overview.png", full_page=False)
    check("mobile (390 px): no horizontal overflow", overflow is not None and overflow <= 2, f"overflow={overflow}px")
    b.close()

print(f"\n{sum(results)}/{len(results)} interaction checks passed")
sys.exit(0 if all(results) else 1)
