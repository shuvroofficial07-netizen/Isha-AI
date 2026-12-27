#!/usr/bin/env python3
"""Re-package + sign an apktool-rebuilt APK with the project signing identity.

apktool's own output is neither page-aligned nor signed. This script:
  1. reads every entry of the rebuilt apk (keeping each entry's stored/deflated
     method exactly as apktool chose it),
  2. rewrites the zip with the same alignment rules as build_apk.py
     (.so -> 4096-byte page alignment so extractNativeLibs=false can mmap them,
     resources.arsc -> 4, everything else -> 4),
  3. adds v1 (JAR, signer name ISHA) + v2 (RSA-PSS-SHA256) signatures with the
     project key (isha_signing_key.pem) and self-verifies the v2 block.

Usage: python3 sign_rebuilt.py /tmp/rebuilt17.apk IshaAI-arm64.apk
"""
from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import build_apk  # noqa: E402  (project zip writer + signer)


def main() -> int:
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/rebuilt17.apk")
    out = ROOT / (sys.argv[2] if len(sys.argv) > 2 else "IshaAI-arm64.apk")

    key, cert = build_apk.load_or_create_key()

    print(f"Reading {src} ...")
    entries_data: dict[str, bytes] = {}
    methods: dict[str, int] = {}
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            if info.filename.endswith("/"):
                continue
            entries_data[info.filename] = z.read(info)
            methods[info.filename] = 0 if info.compress_type == zipfile.ZIP_STORED else 8
    print(f"  {len(entries_data)} entries")

    print("Building v1 (JAR) signature files ...")
    sig_files = build_apk.build_v1_signature_files(entries_data, key, cert)
    all_data = dict(entries_data)
    all_data.update(sig_files)
    for name in sig_files:
        methods[name] = 8

    print("Writing aligned zip ...")
    entries = [
        build_apk.ZipEntry(name, all_data[name], methods.get(name, 8))
        for name in sorted(all_data, key=lambda n: (n != "AndroidManifest.xml", n))
    ]
    entries_b, cd_and_eocd = build_apk.write_entries(entries)
    cd_b = cd_and_eocd[:-22]
    eocd_b = bytearray(cd_and_eocd[-22:])

    for e in entries:
        data_off = e.offset + 30 + len(e.name.encode()) + len(e.extra_local)
        if e.name.endswith(".so"):
            assert data_off % 4096 == 0, f".so not page-aligned: {e.name}"
        if e.name == "resources.arsc":
            assert data_off % 4 == 0, "arsc not 4-aligned"
    print("  alignment: PASS (.so 4096, resources.arsc 4)")

    print("Signing v2 ...")
    import struct as _struct
    block, digest = build_apk.build_v2_block(entries_b, cd_b, eocd_b, key, cert)
    _struct.pack_into("<I", eocd_b, 16, len(entries_b) + len(block))
    apk = entries_b + block + cd_b + bytes(eocd_b)
    out.write_bytes(apk)
    sha = hashlib.sha256(apk).hexdigest()
    (ROOT / f"{out.name}.sha256").write_text(f"{sha}  {out.name}\n", encoding="utf-8")
    print(f"Wrote {out.name}: {len(apk)/1024/1024:.1f} MB  sha256={sha}")

    print("Verifying v2 ...")
    build_apk.verify_v2(apk, digest, cert)
    print("  v2 signature: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
