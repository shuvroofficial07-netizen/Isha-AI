#!/usr/bin/env python3
"""
Clean-build the Isha AI final UI package.

What "clean" means here (the build REFUSES to produce a zip unless all pass):
  1. Structural audit of every HTML asset: no duplicate ids, every literal
     getElementById/querySelector target exists, no broken local references.
  2. JS syntax: every inline script passes `node --check` (skipped with a
     loud warning only if node is not installed).
  3. Branding/support sanity: Isha AI by Shu Vro + the 3 support links present.
Then it writes a deterministic IshaAI-Final-UI.zip (sorted entries, fixed
timestamps) containing extracted-app/assets/**.html + three.min.js +
FINAL-OUTPUT.md + NATIVE-PATCH.md + MANIFEST.json (per-file SHA-256), and
prints/writes SHA256SUMS.txt at the repo root.

Usage:  python3 build_clean_package.py
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "extracted-app" / "assets"
ZIP_PATH = ROOT / "IshaAI-Final-UI.zip"
FIXED_DATE = (2024, 1, 1, 0, 0, 0)  # deterministic zip entries

SUPPORT_URLS = [
    "https://t.me/Shuvrojr07",
    "https://www.facebook.com/shuvromridha77",
    "https://www.tiktok.com/@shuvromridha07",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def audit_html(files: list[Path]) -> list[str]:
    problems: list[str] = []
    for f in files:
        t = f.read_text(encoding="utf-8", errors="ignore")
        ids = re.findall(r'\bid="([^"]+)"', t)
        for dup, count in Counter(ids).items():
            if count > 1:
                problems.append(f"{f.relative_to(ROOT)}: duplicate id #{dup} x{count}")
        idset = set(ids)
        for ref in set(re.findall(r"getElementById\(['\"]([^'\"]+)['\"]\)", t)):
            if ref not in idset:
                problems.append(f"{f.relative_to(ROOT)}: JS references missing element #{ref}")
        for ref in set(re.findall(r"querySelector\(['\"]#([A-Za-z0-9_-]+)", t)):
            if ref not in idset:
                problems.append(f"{f.relative_to(ROOT)}: JS querySelector missing #{ref}")
        for ref in re.findall(r'(?:src|href)="([^"#]+)"', t):
            if ref.startswith(("http://", "https://", "data:", "mailto:")):
                continue
            if not (f.parent / ref).resolve().exists():
                problems.append(f"{f.relative_to(ROOT)}: broken local reference {ref}")
    return problems


def check_js_syntax(files: list[Path]) -> list[str]:
    node = shutil.which("node")
    if not node:
        print("WARNING: node not found — JS syntax check SKIPPED (build continues)")
        return []
    problems: list[str] = []
    checked = 0
    for f in files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        for attrs, code in re.findall(r"<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>", text, re.S | re.I):
            if not code.strip():
                continue
            suffix = ".mjs" if "module" in attrs else ".js"
            with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8") as tf:
                tf.write(code)
                name = tf.name
            try:
                r = subprocess.run([node, "--check", name], capture_output=True, text=True, timeout=60)
                checked += 1
                if r.returncode != 0:
                    problems.append(f"{f.relative_to(ROOT)}: JS syntax error\n{r.stderr[:600]}")
            finally:
                Path(name).unlink(missing_ok=True)
    print(f"JS syntax: {checked} inline scripts checked")
    return problems


def check_branding(files: list[Path]) -> list[str]:
    problems = []
    blob = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in files)
    if "Isha AI BY Sh" not in blob and "ISHA AI" not in blob:
        problems.append("Isha AI branding not found in assets")
    for url in SUPPORT_URLS:
        if url not in blob:
            problems.append(f"support link missing: {url}")
    for marker in ("Power System", "Social Media Autopilot", "Admin Voice Lock",
                   "setNotificationAlert", "setTaskProgress"):
        if marker not in blob:
            problems.append(f"feature marker missing: {marker}")
    return problems


def main() -> int:
    html_files = sorted(p for p in ASSETS.rglob("*.html"))
    extra_files = [ASSETS / "three.min.js", ROOT / "FINAL-OUTPUT.md", ROOT / "NATIVE-PATCH.md"]
    for p in extra_files:
        if not p.exists():
            print(f"ERROR: required file missing: {p.relative_to(ROOT)}")
            return 1

    print("== Clean-build audit ==")
    problems = audit_html(html_files) + check_js_syntax(html_files) + check_branding(html_files)
    if problems:
        print(f"\nBUILD ABORTED — {len(problems)} problem(s):")
        for p in problems:
            print("  -", p)
        return 1
    print("Audit passed: structure, JS syntax, branding/support links all clean.")

    hud_assets = sorted(
        p for p in (ASSETS / "hud").rglob("*")
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".woff2", ".woff", ".ttf"}
    )
    payload_files = html_files + [ASSETS / "three.min.js"] + hud_assets
    manifest_entries = []
    file_bytes: dict[str, bytes] = {}
    for p in payload_files:
        arc = str(p.relative_to(ROOT))
        data = p.read_bytes()
        file_bytes[arc] = data
        manifest_entries.append({"path": arc, "sha256": sha256(data), "size": len(data)})
    for doc in ("FINAL-OUTPUT.md", "NATIVE-PATCH.md"):
        data = (ROOT / doc).read_bytes()
        file_bytes[doc] = data
        manifest_entries.append({"path": doc, "sha256": sha256(data), "size": len(data)})

    manifest = {
        "name": "Isha AI by Shù Vrô — final UI assets",
        "package": "com.jarvis.assistant (extracted-app)",
        "files": manifest_entries,
    }
    manifest_bytes = json.dumps(manifest, indent=2, ensure_ascii=False).encode("utf-8")

    print("\n== Writing deterministic zip ==")
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for arc in sorted(file_bytes):
            info = zipfile.ZipInfo(arc, date_time=FIXED_DATE)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, file_bytes[arc])
        info = zipfile.ZipInfo("MANIFEST.json", date_time=FIXED_DATE)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        zf.writestr(info, manifest_bytes)

    zip_bytes = ZIP_PATH.read_bytes()
    sums = [f"{sha256(zip_bytes)}  {ZIP_PATH.name}"]
    sums += [f"{e['sha256']}  {e['path']}" for e in manifest_entries]
    (ROOT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")

    print(f"{ZIP_PATH.name}: {len(zip_bytes)/1024:.0f} KB, {len(file_bytes)+1} entries")
    print(f"zip sha256: {sha256(zip_bytes)}")
    print("SHA256SUMS.txt written.")
    print("\nCLEAN BUILD OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
