#!/usr/bin/env python3
"""
Extract every archive in the repo root and reassemble the exploded
Android APK (package: com.jarvis.assistant) into `extracted-app/`.

The archives at the repo root are fragments of ONE compiled APK that was
split up by hand. Each archive holds one top-level piece of the APK:

    archive              -> destination inside extracted-app/
    ------------------------------------------------------------------
    step 2.7z            -> ./                     (AndroidManifest.xml = binary AXML, classes.dex)
    step 1.7z            -> ./                     (classes2.dex .. classes17.dex, resources.arsc, DebugProbesKt.bin)
    res.zip              -> res/                   (compiled binary XML layouts/drawables + PNGs)
    step 6.7z + lib.7z   -> lib/<abi>/             (native .so libraries, ABIs are disjoint)
    step 3.7z            -> assets/                (orb.html, ghost-avatar-v2.html, three.min.js, *.onnx)
    step 7.7z            -> assets/                (overlay-toys/*.html, settings/settings.html, org/apache/commons/math3/...)
    step 9.7z            -> assets/                (model-spk/, openwakeword/hey_jarvis_v0.1.onnx)
    hud.zip              -> assets/hud/
    am.zip               -> assets/model-en-us/am/
    conf.zip             -> assets/model-en-us/conf/
    graph.zip            -> assets/model-en-us/graph/
    ivector.zip          -> assets/model-en-us/ivector/
    model-en-us.7z       -> assets/model-en-us/    (README, uuid)
    okhttp3.zip          -> okhttp3/               (classpath resource at APK root, NOT assets/)
    com.zip              -> META-INF/com/
    services.zip         -> META-INF/services/
    step 11.7z           -> META-INF/              (*.version files, AL2.0, LGPL2.1)

Placement evidence comes from strings inside the .dex files, e.g.
  file:///android_asset/hud/index.html
  file:///android_asset/orb.html?embedded=1
  https://appassets.androidplatform.net/assets/overlay-toys/gallery.html
  /assets/org/apache/commons/math3/random/new-joe-kuo-6.1000
  "Unable to load publicsuffixes.gz resource from the classpath." (okhttp3)

Requirements:  pip install --break-system-packages py7zr   (only for .7z files)
Usage:         python3 extract_and_organize.py [--clean]
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEST_ROOT = ROOT / "extracted-app"

# (archive filename, prefix inside archive to strip, destination prefix under extracted-app/)
MAPPING: list[tuple[str, str, str]] = [
    ("step 2.7z",   "",         "."),
    ("step 1.7z",   "",         "."),
    ("res.zip",     "res",      "res"),
    ("step 6.7z",   "",         "lib"),
    ("lib.7z",      "",         "lib"),
    ("step 3.7z",   "",         "assets"),
    ("step 7.7z",   "",         "assets"),
    ("step 9.7z",   "",         "assets"),
    ("hud.zip",     "hud",      "assets/hud"),
    ("am.zip",      "am",       "assets/model-en-us/am"),
    ("conf.zip",    "conf",     "assets/model-en-us/conf"),
    ("graph.zip",   "graph",    "assets/model-en-us/graph"),
    ("ivector.zip", "ivector",  "assets/model-en-us/ivector"),
    ("model-en-us.7z", "",      "assets/model-en-us"),
    ("okhttp3.zip", "okhttp3",  "okhttp3"),
    ("com.zip",     "com",      "META-INF/com"),
    ("services.zip", "services", "META-INF/services"),
    ("step 11.7z",  "",         "META-INF"),
]


def safe_join(base: Path, rel: str) -> Path:
    target = (base / rel).resolve()
    if not str(target).startswith(str(base.resolve()) + "/") and target != base.resolve():
        raise ValueError(f"Unsafe path escaping destination: {rel!r}")
    return target


def copy_entry(src: Path, dest_base: Path, rel: str, counter: dict, src_name: str) -> None:
    if not rel or rel.endswith("/"):
        return
    target = safe_join(dest_base, rel)
    if target.exists():
        same = target.stat().st_size == src.stat().st_size
        print(f"  ! CONFLICT {target.relative_to(ROOT)} already exists "
              f"(same size as {src_name}: {same}) - overwriting")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    counter["files"] += 1
    counter["bytes"] += src.stat().st_size


def extract_zip(archive: Path, strip_prefix: str, dest_base: Path, counter: dict) -> None:
    with zipfile.ZipFile(archive) as zf:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            zf.extractall(tmp_path)
            walk_and_copy(tmp_path, strip_prefix, dest_base, counter, archive.name)


def extract_7z(archive: Path, strip_prefix: str, dest_base: Path, counter: dict) -> None:
    try:
        import py7zr
    except ImportError:
        sys.exit("py7zr is required for .7z archives:  pip install --break-system-packages py7zr")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        with py7zr.SevenZipFile(archive, mode="r") as zf:
            zf.extractall(path=tmp_path)
        walk_and_copy(tmp_path, strip_prefix, dest_base, counter, archive.name)


def walk_and_copy(tmp_path: Path, strip_prefix: str, dest_base: Path, counter: dict, src_name: str) -> None:
    source_root = (tmp_path / strip_prefix) if strip_prefix else tmp_path
    if not source_root.exists():
        print(f"  ! prefix {strip_prefix!r} not found in {src_name}")
        return
    for src in sorted(source_root.rglob("*")):
        if src.is_file():
            rel = str(src.relative_to(source_root))
            copy_entry(src, dest_base, rel, counter, src_name)


def main() -> int:
    if "--clean" in sys.argv and DEST_ROOT.exists():
        print(f"Removing {DEST_ROOT} ...")
        shutil.rmtree(DEST_ROOT)
    DEST_ROOT.mkdir(parents=True, exist_ok=True)

    total_files = 0
    total_bytes = 0
    for archive_name, strip_prefix, dest_prefix in MAPPING:
        archive = ROOT / archive_name
        dest_base = DEST_ROOT if dest_prefix == "." else safe_join(DEST_ROOT, dest_prefix)
        if not archive.exists():
            print(f"MISSING  {archive_name}  (expected -> extracted-app/{dest_prefix})")
            continue
        counter = {"files": 0, "bytes": 0}
        if archive.suffix.lower() == ".zip":
            extract_zip(archive, strip_prefix, dest_base, counter)
        elif archive.suffix.lower() == ".7z":
            extract_7z(archive, strip_prefix, dest_base, counter)
        else:
            print(f"SKIP     {archive_name} (unknown type)")
            continue
        total_files += counter["files"]
        total_bytes += counter["bytes"]
        print(f"OK       {archive_name:<16} -> extracted-app/{dest_prefix:<28} "
              f"{counter['files']:>5} files, {counter['bytes']/1024/1024:7.2f} MB")

    print(f"\nTotal: {total_files} files, {total_bytes/1024/1024:.1f} MB  ->  {DEST_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
