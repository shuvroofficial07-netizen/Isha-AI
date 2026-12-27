#!/usr/bin/env python3
"""Rebrand the compiled Android binaries to Isha AI BY Shuvro.

Run AFTER extract_and_organize.py (which restores the original binaries).
Safe same-length byte replacements only — string-pool offsets/lengths never
change, so the APK stays valid:

1. AndroidManifest.xml (UTF-16 pool): launcher label
   "ISHA Social Media" (17 chars) -> "Isha AI BY Shuvro" (17 chars).
2. res/**/*.xml + resources.arsc (UTF-8 pools): standalone visible words
   Roshan -> Shuvro, Jarvis -> "Isha  ", JARVIS -> "ISHA  ", Yaadein -> "Memory ",
   "Virus Hacker Team" -> "Shuvro AI Studios".
   Word-boundary regex protects identifiers (boxJarvisMessage,
   Theme.JarvisAssistant.*, com.jarvis.assistant, class names) — lowercase
   "jarvis" is never touched (package/authority names).
3. Launcher icons: rebuild mipmap PNGs from isha_app_icon_512.png
   (legacy full-bleed, round = circular mask, adaptive foreground = 78%).

Idempotent: re-running reports "already branded" and changes nothing.
Requires Pillow for the icon step (pip install pillow).
"""
import glob
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT / "extracted-app"
fails = []

# ---------------------------------------------------------------- manifest
man = APP / "AndroidManifest.xml"
data = bytearray(man.read_bytes())
OLD = "ISHA Social Media".encode("utf-16-le")
NEW = "Isha AI BY Shuvro".encode("utf-16-le")
assert len(OLD) == len(NEW) == 34, "label lengths must match (17 UTF-16 units)"
n16 = data.count(OLD)
n_new = data.count(NEW)
if n16 == 1 and n_new == 0:
    off = data.find(OLD)
    if bytes(data[off - 2:off]) != (17).to_bytes(2, "little"):
        fails.append(f"manifest: unexpected length prefix before label at {off}")
    else:
        data[off:off + len(OLD)] = NEW
        man.write_bytes(bytes(data))
        print(f"OK manifest label -> 'Isha AI BY Shuvro' @ {off}")
elif n16 == 0 and n_new == 1:
    print("OK manifest label already branded")
else:
    fails.append(f"manifest: old={n16} new={n_new} (expected 1/0 or 0/1)")

# ---------------------------------------------------------------- res pools
REPLACEMENTS = [
    (rb"(?<![A-Za-z.])Virus Hacker Team(?![A-Za-z])", b"Shuvro AI Studios", "team"),
    (rb"(?<![A-Za-z.])Roshan(?![A-Za-z])", b"Shuvro", "roshan"),
    (rb"(?<![A-Za-z.])Jarvis(?![A-Za-z])", b"Isha  ", "jarvis"),
    (rb"(?<![A-Za-z.])JARVIS(?![A-Za-z])", b"ISHA  ", "JARVIS"),
    (rb"(?<![A-Za-z.])Yaadein(?![A-Za-z])", b"Memory ", "yaadein"),
]
targets = sorted(glob.glob(str(APP / "res/**/*.xml"), recursive=True)) + [str(APP / "resources.arsc")]
total = {}
for f in targets:
    raw = Path(f).read_bytes()
    new = raw
    counts = {}
    for pat, sub, name in REPLACEMENTS:
        new, c = re.subn(pat, sub, new)
        if c:
            counts[name] = c
    if counts:
        # every replacement must be byte-length preserving
        if len(new) != len(raw):
            fails.append(f"{f}: length changed {len(raw)} -> {len(new)}")
            continue
        Path(f).write_bytes(new)
        rel = f.replace(str(ROOT) + "/", "")
        print(f"OK {rel}: {counts}")
        for k, v in counts.items():
            total[k] = total.get(k, 0) + v

# app_name polish: the standalone "ISHA  " entry (UTF-8 pool: len prefixes
# 0x06 0x06 + bytes + NUL) is the launcher @string/app_name -> "Isha  ".
arsc_p = APP / "resources.arsc"
raw = arsc_p.read_bytes()
old_entry, new_entry = b"\x06\x06ISHA  \x00", b"\x06\x06Isha  \x00"
if raw.count(old_entry) == 1 and raw.count(new_entry) == 0:
    arsc_p.write_bytes(raw.replace(old_entry, new_entry))
    print("OK arsc app_name -> 'Isha  '")
elif raw.count(new_entry) == 1:
    print("OK arsc app_name already 'Isha  '")

# verification pass: no standalone old-brand words remain; lowercase untouched
for f in targets:
    raw = Path(f).read_bytes()
    for pat, _sub, name in REPLACEMENTS:
        if name == "team":
            continue
        if re.search(pat, raw):
            fails.append(f"{f}: standalone '{name}' still present")

print("replacement totals:", total or "none (already branded)")

# ---------------------------------------------------------------- icons
icon_src = ROOT / "isha_app_icon_512.png"
gen_src = ROOT / "isha_icon_source.png"
try:
    from PIL import Image, ImageDraw
except ImportError:
    print("WARN pillow missing — skipping icon step (pip install pillow)")
    Image = None

if Image is not None:
    src_path = icon_src if icon_src.exists() else gen_src
    if not src_path.exists():
        print("WARN no icon source found — skipping icon step")
    else:
        art = Image.open(src_path).convert("RGBA")
        if not icon_src.exists():
            art.resize((512, 512), Image.LANCZOS).save(icon_src)
            print("OK saved isha_app_icon_512.png (tracked source)")
        big = art.resize((432, 432), Image.LANCZOS)
        for png in sorted(glob.glob(str(APP / "res/mipmap-*/ic_launcher*.png"))):
            cur = Image.open(png)
            w, h = cur.size
            name = Path(png).name
            if verb := name:
                pass
            if "foreground" in name:
                canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                inner = int(w * 0.78)
                canvas.alpha_composite(big.resize((inner, inner), Image.LANCZOS),
                                       ((w - inner) // 2, (w - inner) // 2))
                canvas.save(png, optimize=True)
            elif "round" in name:
                img = big.resize((w, h), Image.LANCZOS)
                mask = Image.new("L", (w, h), 0)
                ImageDraw.Draw(mask).ellipse((0, 0, w, h), fill=255)
                img.putalpha(mask)
                img.save(png, optimize=True)
            else:
                big.resize((w, h), Image.LANCZOS).save(png, optimize=True)
        print("OK launcher icons rebuilt (legacy + round + adaptive foreground)")

if fails:
    print("\nFAILURES:")
    for f in fails:
        print(" -", f)
    sys.exit(1)
print("\nBINARY BRANDING OK")
