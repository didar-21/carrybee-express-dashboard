/* CarryBee section expand (all pages, client side only). Injected with motion.js by components/motion.py.
 *
 * Every section (glass card) that holds a graph — a Plotly chart, a segmented outcome bar or progress
 * meters — gets an expand button in its top-right corner. A click lifts that very section out of the
 * page into a large, centred, near full-screen panel over a dimmed and blurred dashboard. It is the live
 * section, not a copy: title, description, charts, legends, meters, labels and any other content inside
 * it keep working exactly as on the page (tooltips, zoom, pan, click-to-filter, Streamlit's toolbars).
 *
 * How the charts grow: Streamlit sizes a chart from the width of the section's wrapper and from the
 * measured height of the chart element. The panel is that wrapper (so Streamlit redraws every chart at
 * the panel width itself), and each chart element is given a height that fills the panel (so Streamlit
 * redraws it at that height). On close both go back and Streamlit redraws the page size: nothing is
 * changed on the charts directly. A spacer keeps the section's place, so nothing behind it moves.
 * Nothing is sent to the server for opening or closing: no rerun.
 * Close: the × button, Esc, or a click on the dimmed background. Colours: --cb-* theme variables.
 */
(function () {
  "use strict";
  var W = window, D = document;
  if (!W.MutationObserver) return;
  var S = W.__cbSection || (W.__cbSection = { mo: null, raf: 0, cur: null });
  var CARD = '[class*="st-key-card_"]';
  var GRAPH = ".stPlotlyChart, .cb-seg, .cb-meter";
  var NS = "http://www.w3.org/2000/svg";
  var EASE = "cubic-bezier(.22,1,.36,1)";
  var reduced = function () { return !!(W.matchMedia && W.matchMedia("(prefers-reduced-motion: reduce)").matches); };

  function icon(paths) {
    var svg = D.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    paths.forEach(function (d) {
      var p = D.createElementNS(NS, "path");
      p.setAttribute("d", d);
      svg.appendChild(p);
    });
    return svg;
  }
  var EXPAND = ["M14 4h6v6", "M10 20H4v-6", "M20 4l-6.5 6.5", "M4 20l6.5-6.5"];
  var CLOSE = ["M6 6l12 12", "M18 6L6 18"];

  function own(card, cls) {                               // a direct child we added
    for (var i = 0; i < card.children.length; i++) {
      if (card.children[i].classList && card.children[i].classList.contains(cls)) return card.children[i];
    }
    return null;
  }
  function titleOf(card) {
    var t = card.querySelector(".cb-card-title");
    return t ? t.textContent.trim() : "section";
  }
  function button(cls, label, tip, paths) {
    var b = D.createElement("button");
    b.type = "button";
    b.className = cls;
    b.setAttribute("aria-label", label);
    b.title = tip;
    b.appendChild(icon(paths));
    return b;
  }

  /* ---------- expand buttons: one per graph section ---------- */
  function scan() {
    var cur = S.cur;
    if (cur && !cur.card.isConnected) cleanup(cur);         // the section left the page (e.g. page change)
    D.querySelectorAll(CARD).forEach(function (card) {
      if (card.parentElement && card.parentElement.closest(CARD)) return;   // outermost sections only
      var btn = own(card, "cb-sxbtn"), graph = !!card.querySelector(GRAPH);
      if (!graph) { if (btn) btn.remove(); return; }
      if (btn) return;
      btn = button("cb-sxbtn", "Expand section: " + titleOf(card), "Expand section", EXPAND);
      btn.setAttribute("aria-haspopup", "dialog");
      btn.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        try { open(card, btn); } catch (err) { try { cleanup(S.cur); } catch (e2) { /* ignore */ } }
      });
      card.appendChild(btn);                                // React ignores nodes it did not create
    });
    if (S.cur) fit(S.cur);                                  // a rerun may have changed the content
  }

  /* ---------- charts fill the panel ---------- */
  function charts(card) { return Array.prototype.slice.call(card.querySelectorAll(".stPlotlyChart")); }

  function boxOf(el) { return el.closest('[data-testid="stElementContainer"]') || el; }
  function naturalOf(el) {                                // the height Streamlit gives the chart on the page
    if (!el.__cbNatural) {
      var gd = el.querySelector(".js-plotly-plot");
      el.__cbNatural = (gd && gd.layout && gd.layout.height) || el.offsetHeight || 320;
    }
    return el.__cbNatural;
  }

  // Layout offsets (not screen rectangles), so the opening animation's scale does not skew the numbers.
  function fit(cur) {
    if (S.cur !== cur || cur.closing || !cur.fill) return;
    var card = cur.card, els = charts(card);
    if (!els.length) return;
    var bottom = 0, sum = 0, natural = 0;
    for (var i = 0; i < card.children.length; i++) {
      var ch = card.children[i];
      if (ch.classList.contains("cb-sxbtn") || ch.classList.contains("cb-sx-close")) continue;
      bottom = Math.max(bottom, ch.offsetTop + ch.offsetHeight);
    }
    els.forEach(function (el) { sum += boxOf(el).offsetHeight; natural += naturalOf(el); });
    var pad = parseFloat(W.getComputedStyle(card).paddingBottom) || 0;
    var room = card.clientHeight - pad - (bottom - sum);    // height left for all charts together
    var extra = Math.max(0, room - natural) / els.length;
    els.forEach(function (el) {
      var h = Math.floor(naturalOf(el) + extra) + "px";
      if (el.style.getPropertyValue("height") !== h) el.style.setProperty("height", h, "important");
    });
  }

  // A size-only update after a zoom or reset can leave Plotly's bars drawn at the previous size (the
  // axes move, the traces do not). Only then, one full redraw of the chart as it now is fixes that: it
  // changes no data, layout or state. Charts that came back right are left alone (a full redraw
  // recomputes Plotly's automatic margins, which can hide an edge tick label).
  function stale(gd) {                                    // Plotly's plot area no longer fits the chart
    var fl = gd._fullLayout, z = fl && fl._size;
    if (!z) return false;
    return z.l + z.w + z.r > fl.width + 2 || z.t + z.h + z.b > fl.height + 2;
  }
  function redraw(gd, delay) {
    W.setTimeout(function () {
      try {
        if (!S.noRedraw && gd && gd.isConnected && W.Plotly && W.Plotly.redraw && stale(gd)) W.Plotly.redraw(gd);
      } catch (e) { /* ignore */ }
    }, delay || 0);
  }

  // Back on the page: pin each chart to its page height until Streamlit has redrawn it at that height
  // (Streamlit measures the chart element), then hand the height back to Streamlit.
  function restoreCharts(card) {
    charts(card).forEach(function (el) {
      var h = naturalOf(el), gd = el.querySelector(".js-plotly-plot"), t0 = Date.now();
      if (gd) gd.__cbSxUntil = t0 + 3000;                 // see guardPlotly
      el.style.setProperty("height", h + "px", "important");
      (function wait() {
        var fl = gd && gd._fullLayout;
        if (!fl || Math.abs(fl.height - h) < 1.5 || Date.now() - t0 > 2000) {
          if (!(S.cur && S.cur.card === card)) { el.style.removeProperty("height"); redraw(gd, 80); }
          el.__cbNatural = 0;
          return;
        }
        W.setTimeout(wait, 60);
      })();
    });
  }

  function remeasure(cur) {
    if (S.cur !== cur || cur.closing) return;
    var els = charts(cur.card);
    if (!els.length) return;
    var h = cur.holder;
    h.style.setProperty("width", (h.offsetWidth - 1) + "px", "important");
    els.forEach(function (el) { el.style.setProperty("height", (el.offsetHeight - 1) + "px", "important"); });
    W.requestAnimationFrame(function () {
      W.requestAnimationFrame(function () {
        h.style.removeProperty("width");
        if (S.cur === cur && !cur.closing) {                // after a close, restoreCharts owns the heights
          els.forEach(function (el) { el.style.removeProperty("height"); });
          fit(cur);
        }
      });
    });
  }

  // The charts carry a layout transition (for data changes). When Streamlit redraws a chart only
  // because its size changed, that transition makes Plotly and Streamlit hand the figure back and forth
  // without end (a redraw every ~0.6 s, which also cancels every zoom or double-click in progress).
  // So, for a chart in an open section or settling back on the page, a redraw with the same data is
  // drawn without the transition: the layout object is only borrowed for the synchronous part of the
  // call, then left exactly as Streamlit had it.
  function guardPlotly() {
    var P = W.Plotly;
    if (!P || typeof P.react !== "function" || P.react.__cbSx) return;
    var orig = P.react;
    var react = function (gd, fig) {
      var lay = fig && fig.layout, keep, swap = false;
      try {
        swap = !!(lay && lay.transition && gd && gd.closest && fig.data === gd.data &&
                  (gd.closest('[data-cb-sx="open"]') || (gd.__cbSxUntil || 0) > Date.now()));
      } catch (e) { swap = false; }
      if (!swap) return orig.apply(this, arguments);
      keep = lay.transition;
      lay.transition = { duration: 0 };
      try { return orig.apply(this, arguments); }
      finally { lay.transition = keep; }
    };
    react.__cbSx = true;
    P.react = react;
  }

  /* ---------- open / close ---------- */
  function open(card, btn) {
    if (S.cur) return;
    guardPlotly();
    var holder = card.parentElement;                        // Streamlit measures chart widths on it
    var first = holder.getBoundingClientRect();
    var spacer = D.createElement("div");
    spacer.className = "cb-sx-spacer";
    spacer.style.height = first.height + "px";
    holder.parentElement.insertBefore(spacer, holder);      // the page keeps the section's place
    var cur = { card: card, btn: btn, holder: holder, spacer: spacer, closing: false, ro: null,
                fill: !!card.querySelector(".stPlotlyChart"), back: null, x: null };
    S.cur = cur;

    var back = D.createElement("div");
    back.className = "cb-sx-backdrop";
    back.addEventListener("click", function () { close(); });
    back.addEventListener("wheel", function (e) { e.preventDefault(); }, { passive: false });
    D.body.appendChild(back);
    cur.back = back;

    holder.setAttribute("data-cb-sx-holder", "");
    card.setAttribute("data-cb-sx", "open");
    if (cur.fill) card.setAttribute("data-cb-sx-fill", "");
    card.setAttribute("role", "dialog");
    card.setAttribute("aria-modal", "true");
    card.setAttribute("aria-label", titleOf(card));
    var x = button("cb-sx-close", "Close", "Close (Esc)", CLOSE);
    x.addEventListener("click", function (e) { e.stopPropagation(); close(); });
    card.appendChild(x);
    cur.x = x;
    D.documentElement.classList.add("cb-sx-on");
    D.addEventListener("keydown", onKey, true);

    var last = holder.getBoundingClientRect();
    if (!reduced() && holder.animate) {
      var anim = holder.animate([{ transformOrigin: "0 0", opacity: .4,
                        transform: "translate(" + (first.left - last.left) + "px," + (first.top - last.top) + "px) scale(" +
                                   (first.width / last.width) + "," + (first.height / last.height) + ")" },
                      { transformOrigin: "0 0", opacity: 1, transform: "none" }],
                     { duration: 420, easing: EASE });
      // Streamlit may have measured the charts while the panel was still scaled down by the animation;
      // a transform does not make it measure again, so give it a one-frame size change once it ends.
      anim.onfinish = function () { remeasure(cur); };
    }
    fit(cur);
    if (W.ResizeObserver) {
      cur.ro = new ResizeObserver(function () { fit(cur); });
      cur.ro.observe(card);
    }
    x.focus({ preventScroll: true });
  }

  function onKey(e) {
    var cur = S.cur;
    if (!cur) return;
    if (e.key === "Escape" || e.key === "Esc") {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (e.key === "Tab") {                           // keep focus inside the section
      var f = Array.prototype.slice.call(cur.card.querySelectorAll(
        "button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])"))
        .filter(function (n) { return !n.disabled && n.offsetParent !== null && !n.classList.contains("cb-sxbtn"); });
      if (!f.length) return;
      var a = D.activeElement, firstEl = f[0], lastEl = f[f.length - 1];
      if (!cur.card.contains(a)) { e.preventDefault(); firstEl.focus(); }
      else if (e.shiftKey && a === firstEl) { e.preventDefault(); lastEl.focus(); }
      else if (!e.shiftKey && a === lastEl) { e.preventDefault(); firstEl.focus(); }
    }
  }

  function close() {
    var cur = S.cur;
    if (!cur || cur.closing) return;
    cur.closing = true;
    D.removeEventListener("keydown", onKey, true);
    cur.back.setAttribute("data-closing", "");
    var holder = cur.holder;
    if (reduced() || !holder.animate) { cleanup(cur); return; }
    var from = holder.getBoundingClientRect(), to = cur.spacer.getBoundingClientRect();
    var anim = holder.animate([{ transformOrigin: "0 0", opacity: 1, transform: "none" },
                               { transformOrigin: "0 0", opacity: 0,
                                 transform: "translate(" + (to.left - from.left) + "px," + (to.top - from.top) + "px) scale(" +
                                            (to.width / from.width) + "," + (Math.max(to.height, 1) / from.height) + ")" }],
                              { duration: 300, easing: "cubic-bezier(.4,0,.2,1)", fill: "forwards" });
    anim.onfinish = function () {
      cleanup(cur);
      try { anim.cancel(); } catch (e) { /* ignore */ }
      holder.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 200, easing: "ease-out" });
    };
  }

  // Put everything back: the section in its place, charts at the size Streamlit gives them on the page.
  function cleanup(cur) {
    if (!cur) return;
    if (S.cur === cur) S.cur = null;
    D.removeEventListener("keydown", onKey, true);
    if (cur.ro) cur.ro.disconnect();
    var card = cur.card;
    restoreCharts(card);
    ["data-cb-sx", "data-cb-sx-fill", "role", "aria-modal", "aria-label"].forEach(function (a) { card.removeAttribute(a); });
    cur.holder.removeAttribute("data-cb-sx-holder");
    if (cur.x) cur.x.remove();
    if (cur.back) cur.back.remove();
    if (cur.spacer) cur.spacer.remove();
    D.documentElement.classList.remove("cb-sx-on");
    if (cur.btn && cur.btn.isConnected) cur.btn.focus({ preventScroll: true });
  }

  // For checks and other scripts.
  S.open = function (card) { var b = card && own(card, "cb-sxbtn"); if (b) open(card, b); };
  S.close = close;

  function schedule() {
    if (S.raf) return;
    S.raf = W.requestAnimationFrame(function () {
      S.raf = 0;
      try { scan(); } catch (e) { /* never break the page */ }
    });
  }
  if (!S.mo) {
    S.mo = new MutationObserver(schedule);
    S.mo.observe(D.body, { childList: true, subtree: true });
  }
  schedule();
})();
