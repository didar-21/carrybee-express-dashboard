/* CarryBee motion layer (all pages, no libraries). Injected once by components/motion.py.
 *
 * Principles
 * - The server HTML is always the final, correct state. This script only animates towards it:
 *   KPI numbers count up and end on the exact server text; bars animate to the server width.
 * - Animations run when something is new: a page visit (numbers from 0), or a value that changed
 *   after a filter (numbers and bars move from the previous value). Reruns that do not change a
 *   value replay nothing, because Streamlit keeps the same DOM nodes.
 * - Cards appear with a stagger; cards below the fold or inside a hidden tab appear when shown.
 *   Each chart's entrance runs once per chart element.
 * - prefers-reduced-motion, missing browser support or any error: nothing is animated.
 */
(function () {
  "use strict";
  var W = window, D = document;
  if (!W.matchMedia || W.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  if (!Element.prototype.animate || !W.IntersectionObserver || !W.MutationObserver) return;

  var S = W.__cbMotion || (W.__cbMotion = { vals: {}, mo: null, io: null, raf: 0, slot: 0, path: null });
  var EASE = "cubic-bezier(.22,1,.36,1)";
  var CARD = '[class*="st-key-card_"]';
  var has = function (o, k) { return Object.prototype.hasOwnProperty.call(o, k); };

  function active() { return !!D.querySelector(".cb-motion-marker"); }

  function newVisit() {                      // another page (or the first one): count from zero again
    var p = W.location.pathname;
    if (S.path !== p) { S.path = p; S.vals = {}; S.slot = 0; }
  }

  function schedule() {
    if (S.raf) return;
    S.raf = W.requestAnimationFrame(function () {
      S.raf = 0;
      try { scan(); } catch (e) { /* never break the page */ }
    });
  }

  function scan() {
    if (!active()) return;
    newVisit();
    counts();
    bars();
    cards();
    charts();
  }

  /* ---------- hero tiles: a soft spotlight that follows the cursor (CSS reads --mx/--my) ---------- */
  if (!S.spot) {
    S.spot = true;
    D.addEventListener("pointermove", function (e) {
      var el = e.target && e.target.closest ? e.target.closest(".cb-hero") : null;
      if (!el) return;
      var r = el.getBoundingClientRect();
      el.style.setProperty("--mx", (e.clientX - r.left) + "px");
      el.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });
  }

  /* ---------- KPI numbers ---------- */
  function counts() {
    D.querySelectorAll("[data-cb-count]").forEach(function (el) {
      var v = el.getAttribute("data-cb-count");
      if (el.__cbV === v) return;
      el.__cbV = v;
      var key = el.getAttribute("data-cb-key"), to = parseFloat(v);
      var from = has(S.vals, key) ? S.vals[key] : 0;
      S.vals[key] = to;
      var tn = el.firstChild;
      if (!tn || tn.nodeType !== 3 || !isFinite(to) || from === to) return;
      var finalText = tn.nodeValue;
      var dec = +(el.getAttribute("data-cb-dec") || 0), suffix = el.getAttribute("data-cb-suffix") || "";
      var delay = +(el.getAttribute("data-cb-delay") || 0), dur = 1100, t0 = W.performance.now(), last;
      var fmt = function (x) {
        return x.toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec }) + suffix;
      };
      var step = function (now) {
        if (last !== undefined && tn.nodeValue !== last) return;   // Streamlit wrote a newer value: stop
        var p = Math.min(1, Math.max(0, (now - t0 - delay) / dur));
        var e = 1 - Math.pow(1 - p, 4);
        last = p < 1 ? fmt(from + (to - from) * e) : finalText;    // always end on the server text
        tn.nodeValue = last;
        if (p < 1) W.requestAnimationFrame(step);
      };
      step(t0);
    });
  }

  /* ---------- progress bars (width %) and segmented bars (flex-grow share) ---------- */
  function bars() {
    D.querySelectorAll("[data-cb-w]").forEach(function (el) {
      var v = el.getAttribute("data-cb-w");
      if (el.__cbV === v) return;
      el.__cbV = v;
      var key = el.getAttribute("data-cb-key"), to = parseFloat(v);
      var from = has(S.vals, key) ? S.vals[key] : 0;
      S.vals[key] = to;
      if (!isFinite(to) || from === to) return;
      var a = {}, b = {};
      if (el.getAttribute("data-cb-prop") === "flexGrow") { a.flexGrow = from; b.flexGrow = to; }
      else { a.width = from + "%"; b.width = to + "%"; }
      el.animate([a, b], { duration: 1100, delay: +(el.getAttribute("data-cb-delay") || 0),
                           easing: EASE, fill: "backwards" });
    });
  }

  /* ---------- cards: staggered entrance; below the fold / hidden tab: when shown ---------- */
  function nextDelay() {
    var now = W.performance.now(), d = Math.max(0, S.slot - now);
    S.slot = now + d + 90;
    return d;
  }

  function reveal(card) {
    card.setAttribute("data-cb-reveal", "in");
    card.__cbDelay = nextDelay();
    card.__cbStart = W.performance.now();
    card.animate([{ opacity: 0, transform: "translateY(16px)" }, { opacity: 1, transform: "none" }],
                 { duration: 650, delay: card.__cbDelay, easing: EASE, fill: "backwards" });
    charts();
  }

  function io() {
    if (!S.io) {
      S.io = new IntersectionObserver(function (entries) {
        entries.forEach(function (e) {
          if (e.isIntersecting) { S.io.unobserve(e.target); reveal(e.target); }
        });
      }, { rootMargin: "0px 0px -4% 0px", threshold: 0.04 });
    }
    return S.io;
  }

  function cards() {
    var vh = W.innerHeight || D.documentElement.clientHeight;
    D.querySelectorAll(CARD).forEach(function (c) {
      if (c.__cbCard) return;
      c.__cbCard = true;
      var r = c.getBoundingClientRect(), hidden = r.width === 0 && r.height === 0;
      if (!hidden && r.top < vh * 0.96) reveal(c);
      else { c.setAttribute("data-cb-reveal", "pending"); io().observe(c); }
    });
  }

  /* ---------- charts: entrance once per chart element ---------- */
  function charts() {
    D.querySelectorAll(CARD + '[data-cb-reveal="in"] .js-plotly-plot').forEach(function (gd) {
      if (gd.__cbChart || !gd._fullLayout || !gd.querySelector(".main-svg .overplot, .main-svg .plot")) return;
      gd.__cbChart = true;
      var card = gd.closest(CARD);
      var remaining = card ? Math.max(0, (card.__cbDelay || 0) - (W.performance.now() - (card.__cbStart || 0))) : 0;
      gd.setAttribute("data-cb-prep", "");
      W.requestAnimationFrame(function () {
        W.requestAnimationFrame(function () {
          try { animateChart(gd, remaining + 120); }
          catch (e) { /* leave the chart as drawn */ }
          finally { gd.removeAttribute("data-cb-prep"); }
        });
      });
    });
  }

  function fade(nodes, delay, dur) {
    nodes.forEach(function (n) {
      n.animate([{ opacity: 0 }, { opacity: 1 }], { duration: dur, delay: delay, easing: "ease-out", fill: "backwards" });
    });
  }

  function byX(nodes) {                     // left-to-right order for marker-only traces
    return Array.prototype.slice.call(nodes).map(function (n) { return [n.getBoundingClientRect().left, n]; })
      .sort(function (a, b) { return a[0] - b[0]; }).map(function (p) { return p[1]; });
  }

  function animateChart(gd, delay) {
    var end = delay;
    // Bars grow from the baseline, one after another (horizontal: left to right).
    gd.querySelectorAll(".barlayer .trace").forEach(function (tr, ti) {
      var d0 = tr.__data__ && tr.__data__[0], horizontal = d0 && d0.trace && d0.trace.orientation === "h";
      var pts = Array.prototype.slice.call(tr.querySelectorAll("g.point > path"));
      if (horizontal) pts.reverse();                       // Plotly draws bottom-up; grow top-down
      var n = pts.length, step = n > 1 ? Math.min(110, 700 / n) : 0, t0 = delay + ti * 120;
      pts.forEach(function (p, k) {
        p.style.transformBox = "fill-box";
        p.style.transformOrigin = horizontal ? "0% 50%" : "50% 100%";
        p.animate([{ transform: horizontal ? "scaleX(0)" : "scaleY(0)" }, { transform: "none" }],
                  { duration: 800, delay: t0 + k * step, easing: EASE, fill: "backwards" });
      });
      end = Math.max(end, t0 + n * step + 500);
      fade(tr.querySelectorAll("text"), t0 + n * step + 450, 350);
    });
    // Lines draw left to right (chronological order); markers appear as the line reaches them.
    // Marker-only traces (scatter plots) sweep in from left to right.
    gd.querySelectorAll(".scatterlayer .trace").forEach(function (tr) {
      var DUR = 1300, line = tr.querySelector("path.js-line");
      if (line) {
        line.setAttribute("pathLength", "1000");
        line.animate([{ strokeDasharray: "1000 1000", strokeDashoffset: 1000 },
                      { strokeDasharray: "1000 1000", strokeDashoffset: 0 }],
                     { duration: DUR, delay: delay, easing: "cubic-bezier(.45,0,.25,1)", fill: "backwards" });
      }
      var pts = line ? Array.prototype.slice.call(tr.querySelectorAll(".points path.point"))
                     : byX(tr.querySelectorAll(".points path.point"));
      var n = pts.length, span = line ? DUR : Math.min(900, 40 * n);
      pts.forEach(function (p, k) {
        p.animate([{ opacity: 0 }, { opacity: 1 }],
                  { duration: 300, delay: delay + (n > 1 ? span * k / (n - 1) : 0), easing: "ease-out", fill: "backwards" });
      });
      fade(tr.querySelectorAll(".text text, .textpoint"), delay + span * 0.6, 400);
      end = Math.max(end, delay + span);
    });
    // Box plots: boxes rise from their median line, then the individual orders appear.
    gd.querySelectorAll(".boxlayer .trace").forEach(function (tr, ti) {
      tr.querySelectorAll("path.box").forEach(function (b) {
        b.style.transformBox = "fill-box"; b.style.transformOrigin = "50% 50%";
        b.animate([{ transform: "scaleY(0)", opacity: 0 }, { transform: "none", opacity: 1 }],
                  { duration: 700, delay: delay + ti * 140, easing: EASE, fill: "backwards" });
      });
      fade(tr.querySelectorAll(".points path"), delay + ti * 140 + 350, 500);
      end = Math.max(end, delay + ti * 140 + 700);
    });
    // Heatmap: cells sweep in from the top, then the numbers.
    gd.querySelectorAll(".heatmaplayer image, .hm image").forEach(function (img) {
      img.animate([{ opacity: 0, clipPath: "inset(0 0 100% 0)" }, { opacity: 1, clipPath: "inset(0 0 0% 0)" }],
                  { duration: 900, delay: delay, easing: EASE, fill: "backwards" });
      end = Math.max(end, delay + 600);
    });
    fade(gd.querySelectorAll(".heatmaplayer text, .hm text"), delay + 550, 400);
    // Reference lines, their labels and the colour bar follow the data.
    fade(gd.querySelectorAll(".shapelayer path, .annotation, .colorbar"), Math.min(end, delay + 900), 450);
  }

  // Numbers and bars react in the same microtask as Streamlit's DOM update, i.e. before the
  // browser paints the new value, so a changed KPI never flashes its final text first.
  function onMutation() {
    try {
      if (active() && S.path === W.location.pathname) { counts(); bars(); }
    } catch (e) { /* never break the page */ }
    schedule();
  }

  if (!S.mo) {
    S.mo = new MutationObserver(function () { onMutation(); });
    S.mo.observe(D.body, { childList: true, subtree: true, attributes: true,
                           attributeFilter: ["data-cb-count", "data-cb-w"] });
  }
  schedule();
})();
