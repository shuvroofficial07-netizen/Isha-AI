#!/usr/bin/env python3
"""Isha AI v17 — unified UI + adaptive performance layer for every WebView screen.

Injects, into hud/index.html, settings/settings.html, hud/help.html and orb.html:
  1. ui/isha-perf.js          — first thing in <head>: capability tier on <html>
                                before first paint + 1 s real frame-time probe
                                that downgrades automatically on weak GPUs.
  2. ui/isha-design-system.css — last <style> in <head>: one palette, one scale,
                                one component language + responsive rules for
                                short/narrow/landscape/tablet screens.
Then applies per-screen tidy-ups:
  * HUD: violet surfaces recoloured to the shared crimson/gold family, footer
    credit merged into ONE line, hero <img> given intrinsic size + async
    decode, JS glow budget follows the perf tier, version badge -> 2.2.0.
  * Help Center: purple/blue theme recoloured to the shared palette.
  * Settings / Help: version strings -> 2.2.0.
Finally re-encodes hud/isha-hero.jpg at the size it is actually displayed at
(1600x900) so the WebView decodes ~5.8 MB instead of ~16.6 MB.

No feature, hook, id or bridge call is touched: only colours, sizes, spacing
and decoration weight change. Sources are edited in extracted-app/assets and
mirrored into /tmp/dec17/assets for the rebuild.
"""
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "extracted-app" / "assets"
DST = Path("/tmp/dec17/assets")
UI = ROOT / "ui"

PERF_JS = (UI / "isha-perf.js").read_text(encoding="utf-8")
DESIGN_CSS = (UI / "isha-design-system.css").read_text(encoding="utf-8")

NOTES: list[tuple[bool, str]] = []


def note(ok: bool, msg: str) -> bool:
    NOTES.append((ok, msg))
    print(("OK   " if ok else "MISS ") + msg)
    return ok


def repl(text: str, old: str, new: str, label: str, count: int = 1) -> str:
    n = text.count(old)
    note(n == count, f"{label} ({n} match(es), expected {count})")
    return text.replace(old, new)


def repl_re(text: str, pattern: str, new: str, label: str, count: int | None = 1) -> str:
    text, n = re.subn(pattern, new, text)
    note(count is None or n == count, f"{label} ({n} match(es))")
    return text


def map_style_blocks(html: str, mapping: dict[str, str], label: str) -> str:
    """Apply a colour mapping ONLY inside <style> blocks."""

    def fix(m: re.Match) -> str:
        css = m.group(0)
        for old, new in mapping.items():
            css = css.replace(old, new)
        return css

    out, n = re.subn(r"<style\b[^>]*>.*?</style>", fix, html, flags=re.S)
    note(n >= 1, f"{label}: colour map applied to {n} style block(s)")
    return out


# The violet surfaces of the HUD become the shared crimson/rose/gold family so
# every screen speaks exactly one colour language. Applied to CSS only.
HUD_COLOR_MAP = {
    "rgba(88,28,135,": "rgba(122,0,13,",
    "rgba(30,10,50,": "rgba(26,8,14,",
    "rgba(76,29,149,": "rgba(96,0,16,",
    "rgba(20,5,35,": "rgba(18,4,10,",
    "rgba(168,85,247,": "rgba(255,23,68,",
    "rgba(192,132,252,": "rgba(255,95,162,",
    "rgba(232,121,249,": "rgba(255,45,141,",
    "rgba(216,180,254,": "rgba(255,143,184,",
    "rgba(59,7,100,": "rgba(122,0,48,",
    "rgba(217,70,239,": "rgba(255,23,68,",
    "rgba(240,171,252,": "rgba(255,210,122,",
    "#c084fc": "#ff5fa2",
    "#d8b4fe": "#e0b7c0",
    "#f0abfc": "#ff8fb8",
    "#e9d5ff": "#ffd7de",
    "#fbcfe8": "#ffd0dc",
    "#d946ef": "#ff1744",
    "#a855f7": "#ff2d8d",
    "#06b6d4": "#ffb300",
    "#93c5fd": "#ffd27a",
}

HELP_COLOR_MAP = dict(HUD_COLOR_MAP)
HELP_COLOR_MAP.update({
    "#d8b4fe": "#ffd27a",          # section titles / hero sub: shared gold
    "--ink:#f5efff": "--ink:#ffffff",
    "--muted:#b9a8d9": "--muted:#b08a92",
    "--glass:rgba(255,255,255,.07)": "--glass:rgba(20,7,12,.72)",
})


def inject(html: str, page: str) -> str:
    perf = PERF_JS.replace("'__PAGE__'", f"'{page}'")
    anchor = '<meta charset="UTF-8">' if '<meta charset="UTF-8">' in html else '<meta charset="utf-8"/>'
    html = repl(html, anchor, anchor + '\n<script>\n' + perf + "</script>",
                f"{page}: perf layer right after charset", 1)
    html = repl(html, "</head>",
                '<style>\n/* Isha AI shared design system (v17) */\n' + DESIGN_CSS + "</style>\n</head>",
                f"{page}: design system last in head", 1)
    return html


def patch_hud(html: str) -> str:
    html = map_style_blocks(html, HUD_COLOR_MAP, "hud")
    html = repl(html, '<img class="v7-avatar" src="isha-hero.jpg" alt="Isha — your personal AI companion">',
                '<img class="v7-avatar" src="isha-hero.jpg" width="1600" height="900" '
                'decoding="async" alt="Isha — your personal AI companion">',
                "hud: hero img intrinsic size + async decode")
    html = repl(html, "v2.1.2 • Agent Modes 💜", "v2.2.0 • Agent Modes 💜", "hud: premium badge version")
    html = repl(html, """    <div class="v7-created">👑 Created by <strong>Shù Vrô</strong></div>
    <div class="v7-tagline">Dream • Create • Innovate</div>
    <div class="credit-line">Isha AI BY Shù Vrô</div>
    <button type="button" id="btn-support-open" class="support-open-btn" aria-label="Open support center">Support Center</button>
    <button type="button" id="btn-help-center-footer" class="support-open-btn" aria-label="Open Help Center">Help Center</button>""",
                """    <div class="isha-footer-actions">
      <button type="button" id="btn-support-open" class="support-open-btn" aria-label="Open support center">Support Center</button>
      <button type="button" id="btn-help-center-footer" class="support-open-btn" aria-label="Open Help Center">Help Center</button>
    </div>
    <div class="isha-credit"><strong>Isha AI BY Shù Vrô</strong><span class="isha-credit-dot">•</span>v2.2.0<span class="isha-credit-dot">•</span>Dream · Create · Innovate</div>""",
                "hud: footer merged into one tidy credit row")
    html = repl(html, "  let currentState = 'idle';",
                "  let currentState = 'idle';\n"
                "  // Glow budget follows the adaptive perf tier (Galaxy S8+ friendly).\n"
                "  const GLOW = () => (window.IshaPerf && window.IshaPerf.glowScale) || 1;",
                "hud: GLOW helper")
    html = repl(html, "const glow = Math.min(30 + level * 75, 95);",
                "const glow = Math.round(Math.min(30 + level * 75, 95) * GLOW());",
                "hud: mic pulse glow follows tier")
    html = repl(html, "const glow = Math.min(25 + level * 65, 85);",
                "const glow = Math.round(Math.min(25 + level * 65, 85) * GLOW());",
                "hud: speech pulse glow follows tier")
    html = repl(html, "setInterval(syncCards, 700);",
                "setInterval(function(){ if(!document.hidden) syncCards(); }, 1200);",
                "hud: status mirror slows down and sleeps when hidden")
    return html


def patch_help(html: str) -> str:
    html = repl(html, """    background:
      radial-gradient(60% 40% at 15% 0%, rgba(124,58,237,.45), transparent 70%),
      radial-gradient(55% 38% at 90% 12%, rgba(236,72,153,.30), transparent 70%),
      radial-gradient(70% 45% at 50% 105%, rgba(59,130,246,.28), transparent 70%),
      linear-gradient(180deg,#150826 0%, #1d0b38 55%, #12061f 100%);""",
                """    background:
      radial-gradient(60% 40% at 15% 0%, rgba(255,23,68,.20), transparent 70%),
      radial-gradient(55% 38% at 90% 12%, rgba(255,45,141,.16), transparent 70%),
      radial-gradient(70% 45% at 50% 105%, rgba(255,179,0,.10), transparent 70%),
      linear-gradient(180deg,#12040a 0%, #0a0206 55%, #060103 100%);""",
                "help: body background joins the shared dark crimson family")
    html = repl(html, "background:#7c3aed;",
                "background:radial-gradient(circle, rgba(255,45,141,.40), transparent 70%);",
                "help: top-left blob recoloured")
    html = repl(html, "background:#db2777;",
                "background:radial-gradient(circle, rgba(255,179,0,.26), transparent 70%);",
                "help: bottom-right blob recoloured")
    html = repl(html, "linear-gradient(120deg,#7c3aed,#db2777)",
                "linear-gradient(120deg,#ff1744,#ff2d8d)", "help: version pill gradient")
    html = repl(html, "linear-gradient(92deg,#e9d5ff,#f0abfc 45%,#93c5fd)",
                "linear-gradient(92deg,#ffffff,#ffb3c9 45%,#ffd27a)", "help: hero logo gradient")
    html = repl(html, "linear-gradient(92deg,#f0abfc,#93c5fd)",
                "linear-gradient(92deg,#ffb3c9,#ffd27a)", "help: signature gradient")
    html = map_style_blocks(html, HELP_COLOR_MAP, "help")
    html = html.replace("v2.1.2", "v2.2.0")
    note("v2.2.0" in html, "help: version strings -> 2.2.0")
    return html


def patch_settings(html: str) -> str:
    html = repl(html, "Isha AI BY Shù Vrô • Version 2.1.2",
                "Isha AI BY Shù Vrô • Version 2.2.0", "settings: footer version")
    return html


PAGES = [
    ("hud/index.html", "hud", patch_hud),
    ("settings/settings.html", "settings", patch_settings),
    ("hud/help.html", "help", patch_help),
    ("orb.html", "orb", None),
]


def main() -> int:
    if not SRC.exists():
        print("extracted-app/assets missing")
        return 1
    DST.mkdir(parents=True, exist_ok=True)

    for rel, page, fn in PAGES:
        src = SRC / rel
        html = src.read_text(encoding="utf-8")
        if fn:
            html = fn(html)
        html = inject(html, page)
        src.write_text(html, encoding="utf-8")
        (DST / rel).write_text(html, encoding="utf-8")
        print(f"  wrote {rel} ({len(html)} bytes) -> extracted-app + dec17")

    # Hero artwork: same picture, encoded at the size it is displayed at.
    try:
        from PIL import Image
        for base in (SRC, DST):
            p = base / "hud" / "isha-hero.jpg"
            im = Image.open(p)
            if im.size != (1600, 900):
                im = im.convert("RGB").resize((1600, 900), Image.LANCZOS)
                im.save(p, "JPEG", quality=82, optimize=True, progressive=False)
            print(f"  hero {p}: {p.stat().st_size} bytes {im.size}")
    except Exception as exc:  # Pillow missing => keep the original bytes
        note(False, f"hero re-encode skipped: {exc}")

    bad = [m for ok, m in NOTES if not ok]
    print(f"\n{len(NOTES) - len(bad)} applied, {len(bad)} missed")
    for m in bad:
        print("  MISSED:", m)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
