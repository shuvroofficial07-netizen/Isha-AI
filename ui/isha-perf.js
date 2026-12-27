/* ============================================================================
   ISHA AI — ADAPTIVE PERFORMANCE LAYER (v17)
   Injected first in <head> of every screen so the right quality tier is on
   <html> BEFORE the first paint (no flash of heavy effects, no re-layout).

   It never disables a feature: it only picks how expensive the *decoration*
   is, from the device's real capability, then verifies that choice by
   measuring actual frame times for the first second and downgrading if the
   phone is struggling (this is what keeps a Galaxy S8+ smooth).
   ========================================================================== */
(function () {
  'use strict';

  var root = document.documentElement;
  var win = window;
  var nav = win.navigator || {};
  var PAGE = '__PAGE__';
  var STORE_KEY = 'ishaPerfTier';
  var TIERS = { low: 0, mid: 1, high: 2 };
  var ORDER = ['low', 'mid', 'high'];
  var current = 'high';

  function num(v, fallback) {
    v = Number(v);
    return isFinite(v) ? v : fallback;
  }

  function stored() {
    try {
      var v = win.localStorage && win.localStorage.getItem(STORE_KEY);
      return TIERS[v] !== undefined ? v : null;
    } catch (e) { return null; }
  }

  /* ---------------------------------------------------- capability estimate */
  function detect() {
    var forced = stored();
    if (forced) return forced;

    var score = 0;
    var cores = num(nav.hardwareConcurrency, 4);
    var mem = num(nav.deviceMemory, 4); /* Chrome-only API; 4 means "unknown" */

    if (cores <= 2) score += 3; else if (cores <= 4) score += 2; else if (cores <= 6) score += 1;
    if (mem <= 2) score += 3; else if (mem <= 3) score += 2; else if (mem <= 4) score += 1;

    /* fill-rate: how many physical pixels the GPU pushes every frame */
    var dpr = num(win.devicePixelRatio, 1);
    var sw = num(win.screen && win.screen.width, 360) * dpr;
    var sh = num(win.screen && win.screen.height, 740) * dpr;
    var px = sw * sh;
    if (px > 3.6e6) score += 2; else if (px > 2.2e6) score += 1;

    /* WebView age — an old Android System WebView is the usual reason a page
       that is fine on a new phone stutters on an old one */
    var m = /(?:Chrome|CriOS)\/(\d+)/.exec(nav.userAgent || '');
    var chrome = m ? num(m[1], 120) : 120;
    if (chrome < 70) score += 3; else if (chrome < 90) score += 2; else if (chrome < 110) score += 1;

    var a = /Android (\d+)/.exec(nav.userAgent || '');
    if (a && num(a[1], 14) <= 8) score += 1;

    try {
      if (win.matchMedia && win.matchMedia('(prefers-reduced-motion: reduce)').matches) score += 4;
    } catch (e) { /* matchMedia is always there in a WebView, but stay safe */ }

    try {
      var c = nav.connection;
      if (c && (c.saveData || /(^|-)2g/.test(String(c.effectiveType || '')))) score += 1;
    } catch (e) { /* not exposed everywhere */ }

    return score >= 5 ? 'low' : (score >= 3 ? 'mid' : 'high');
  }

  function apply(tier, reason) {
    if (TIERS[tier] === undefined) tier = 'mid';
    current = tier;
    try { root.setAttribute('data-perf', tier); } catch (e) {}
    try { root.setAttribute('data-perf-reason', reason || 'detect'); } catch (e) {}
    try {
      if (win.localStorage && !stored()) win.localStorage.setItem(STORE_KEY + 'Auto', tier);
    } catch (e) {}
  }

  function downgrade(reason) {
    var i = TIERS[current];
    if (i > 0) apply(ORDER[i - 1], reason);
  }

  /* ------------------------------------------------- real frame-time probe */
  /* Measures ~1 s of real frames after the page settles. If the phone cannot
     hold a comfortable frame rate with the chosen tier, drop one tier. The
     probe then removes itself — it must not cost anything long term. */
  function probe() {
    if (current === 'low') return;
    var frames = [];
    var last = 0;
    var started = 0;
    var raf = win.requestAnimationFrame;
    if (typeof raf !== 'function') return;

    function step(ts) {
      if (!started) { started = ts; last = ts; raf.call(win, step); return; }
      var dt = ts - last;
      last = ts;
      if (dt > 0 && dt < 500) frames.push(dt);
      if (ts - started < 1100 && frames.length < 90) { raf.call(win, step); return; }
      if (!frames.length) return;
      frames.sort(function (x, y) { return x - y; });
      var median = frames[frames.length >> 1];
      if (median > 34) downgrade('frames:' + Math.round(median) + 'ms');
      else if (median > 23 && current === 'high') downgrade('frames:' + Math.round(median) + 'ms');
    }

    function begin() {
      try { raf.call(win, step); } catch (e) { /* never break the page */ }
    }
    if (document.readyState === 'complete') setTimeout(begin, 120);
    else win.addEventListener('load', function () { setTimeout(begin, 120); });
  }

  /* ------------------------------------- freeze everything while not shown */
  function syncVisibility() {
    try { root.setAttribute('data-paused', document.hidden ? '1' : '0'); } catch (e) {}
  }
  document.addEventListener('visibilitychange', syncVisibility);
  syncVisibility();

  /* ------------------------------------------------------------- public API */
  apply(detect(), 'detect');
  probe();

  /* Page identity: set on <html> right away (so the responsive rules are in
     effect from the first paint) and again on <body> once it exists. */
  function markPage() {
    if (!PAGE) return;
    try { root.setAttribute('data-isha-page', PAGE); } catch (e) {}
    try { if (document.body) document.body.setAttribute('data-isha-page', PAGE); } catch (e) {}
  }
  markPage();
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', markPage);
  }

  win.IshaPerf = {
    get tier() { return current; },
    get low() { return current === 'low'; },
    get mid() { return current !== 'high'; },
    /* multiplier for JS-driven glows/shadows (inline styles cannot use tiers) */
    get glowScale() { return current === 'high' ? 1 : (current === 'mid' ? .72 : .45); },
    get dprCap() { return current === 'high' ? 2 : (current === 'mid' ? 1.75 : 1.25); },
    set: function (t) { apply(t, 'manual'); },
    downgrade: downgrade,
    /* particle / layer budgets for canvas pages */
    budget: function (n) {
      n = num(n, 0);
      return current === 'high' ? n : (current === 'mid' ? Math.round(n * .6) : Math.round(n * .35));
    },
    shadow: function (a, b) { return current === 'low' ? a : (a + ', ' + b); }
  };
})();
