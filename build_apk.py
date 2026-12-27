#!/usr/bin/env python3
"""
Build a signed, installable APK from extracted-app/ (the exploded JARVIS/Isha APK).

Why this exists: the repo holds a *compiled* APK split into archives. Rebuilding
is therefore (a) re-zipping all 1180 extracted files in APK layout, (b) aligning
stored entries (native .so must be page-aligned because extractNativeLibs=false,
resources.arsc must be 4-byte aligned), (c) JAR-signing (v1) and (d) v2-signing
(APK Signature Scheme v2, RSA-PSS/SHA-256). The v2 implementation follows the
AOSP apksig sources (chunked SHA-256: 0xa5+len chunks, 0x5a+count total).

The signing key is generated once (isha_signing_key.pem / isha_signing_cert.pem,
git-ignored) and reused on later builds so updates keep the same signature.
KEEP A BACKUP of the key: without it you cannot update this install.

Usage:  python3 build_apk.py
Output: IshaAI.apk (+ IshaAI.apk.sha256)
"""
from __future__ import annotations

import base64
import hashlib
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "extracted-app"
OUT = ROOT / "IshaAI.apk"
KEY_PATH = ROOT / "isha_signing_key.pem"
CERT_PATH = ROOT / "isha_signing_cert.pem"

SIG_NAME = "ISHA"
V2_BLOCK_ID = 0x7109871A
SIG_MAGIC = b"APK Sig Block 42"
ALG_RSA_PSS_SHA256 = 0x0101
CHUNK = 1024 * 1024
DOS_DATE = ((2024 - 1980) << 9) | (1 << 5) | 1  # 2024-01-01
DOS_TIME = 0


# --------------------------------------------------------------------------- #
# Key / certificate
# --------------------------------------------------------------------------- #
def load_or_create_key():
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    import datetime as dt

    if KEY_PATH.exists() and CERT_PATH.exists():
        key = serialization.load_pem_private_key(KEY_PATH.read_bytes(), password=None)
        cert = x509.load_pem_x509_certificate(CERT_PATH.read_bytes())
        print("Reusing existing signing key.")
        return key, cert

    print("Generating new RSA-2048 signing key (backup isha_signing_*.pem!)")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, "Isha AI"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Shu Vro"),
    ])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=9125))  # ~25 years
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False,
                crl_sign=False, encipher_only=None, decipher_only=None),
            critical=True)
        .sign(key, hashes.SHA256())
    )
    KEY_PATH.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.TraditionalOpenSSL, NoEncryption()))
    CERT_PATH.write_bytes(cert.public_bytes(Encoding.PEM))
    return key, cert


# --------------------------------------------------------------------------- #
# Custom zip writer with alignment for stored entries
# --------------------------------------------------------------------------- #
def deflate_raw(data: bytes) -> bytes:
    co = zlib.compressobj(9, zlib.DEFLATED, -15)
    return co.compress(data) + co.flush()


class ZipEntry:
    __slots__ = ("name", "data", "method", "crc", "csize", "usize", "offset", "extra_local")

    def __init__(self, name: str, data: bytes, method: int):
        self.name = name
        self.data = data if method == 0 else deflate_raw(data)
        self.method = method
        self.crc = zlib.crc32(data) & 0xFFFFFFFF
        self.csize = len(self.data)
        self.usize = len(data)
        self.offset = 0
        self.extra_local = b""


def alignment_for(name: str) -> int:
    if name.endswith(".so"):
        return 4096
    if name == "resources.arsc":
        return 4
    return 1


def write_entries(entries: list[ZipEntry]) -> tuple[bytes, bytes]:
    """Returns (entries_bytes, central_directory_bytes)."""
    out = bytearray()
    centrals = []
    for e in entries:
        e.offset = len(out)
        name_b = e.name.encode("utf-8")
        align = alignment_for(e.name)
        extra = b""
        if align > 1:
            header_len = 30 + len(name_b)
            need = (-(e.offset + header_len)) % align
            total = need
            if 0 < total < 4:
                total += align
            if total > 0:
                extra = struct.pack("<HH", 0xFFFF, total - 4) + b"\x00" * (total - 4)
        e.extra_local = extra
        version_needed = 45 if e.csize >= 0xFFFFFFFF else 20
        local = struct.pack(
            "<IHHHHHIIIHH",
            0x04034B50, version_needed, 0x0800, e.method, DOS_TIME, DOS_DATE,
            e.crc, e.csize, e.usize, len(name_b), len(extra),
        )
        out += local + name_b + extra + e.data
        centrals.append((e, name_b))

    cd_start = len(out)
    cd = bytearray()
    for e, name_b in centrals:
        cd += struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50, 20, 20, 0x0800, e.method, DOS_TIME, DOS_DATE,
            e.crc, e.csize, e.usize, len(name_b), 0, 0, 0, 0, 0, e.offset,
        )
        cd += name_b
    eocd = struct.pack(
        "<IHHHHIIH",
        0x06054B50, 0, 0, len(entries), len(entries), len(cd), cd_start, 0,
    )
    return bytes(out), bytes(cd) + eocd


STALE_SIG_SUFFIXES = (".SF", ".RSA", ".DSA", ".EC")


def collect_source_files(only_abis: set[str] | None = None) -> list[tuple[str, Path]]:
    files = []
    skipped = 0
    for p in sorted(SRC.rglob("*")):
        if p.is_file():
            rel = str(p.relative_to(SRC)).replace("\\", "/")
            # Optional single-ABI build (e.g. arm64-v8a only): skip other ABIs' .so
            if only_abis is not None and rel.startswith("lib/"):
                abi = rel.split("/")[1]
                if abi not in only_abis:
                    continue
            upper = rel.upper()
            # Never carry over a previous signature: fresh v1 files are generated below.
            if upper == "META-INF/MANIFEST.MF" or (
                upper.startswith("META-INF/") and "/" not in upper[9:] and upper.endswith(STALE_SIG_SUFFIXES)
            ):
                skipped += 1
                continue
            files.append((rel, p))
    if skipped:
        print(f"  (skipped {skipped} stale META-INF signature file(s) from source)")
    # AndroidManifest first is conventional (not required, but tidy)
    files.sort(key=lambda x: (x[0] != "AndroidManifest.xml", x[0]))
    return files


# --------------------------------------------------------------------------- #
# JAR (v1) signing
# --------------------------------------------------------------------------- #
def wrap_line(line: bytes) -> bytes:
    """AOSP ManifestWriter style: max 70 bytes/line, continuations are CRLF+' '+69 bytes."""
    out = bytearray()
    first = True
    while line:
        limit = 70 if first else 69  # continuation lines get a leading space
        chunk, line = line[:limit], line[limit:]
        if not first:
            out += b" "
        out += chunk + b"\r\n"
        first = False
    return bytes(out)


def build_v1_signature_files(entries_data: dict[str, bytes], key, cert) -> dict[str, bytes]:
    # MANIFEST.MF
    main_section = wrap_line(b"Manifest-Version: 1.0") + wrap_line(b"Created-By: Isha AI by Shu Vro") + b"\r\n"
    manifest = bytearray(main_section)
    sections: dict[str, bytes] = {}
    for name in sorted(entries_data):
        digest = base64.b64encode(hashlib.sha256(entries_data[name]).digest())
        section = wrap_line(b"Name: " + name.encode("utf-8")) + wrap_line(b"SHA-256-Digest: " + digest) + b"\r\n"
        sections[name] = section
        manifest += section
    manifest_b = bytes(manifest)

    # .SF signature file
    sf = bytearray()
    sf += wrap_line(b"Signature-Version: 1.0")
    sf += wrap_line(b"Created-By: Isha AI by Shu Vro")
    sf += wrap_line(b"SHA-256-Digest-Manifest: " + base64.b64encode(hashlib.sha256(manifest_b).digest()))
    # v2-stripping protection (same attribute apksigner writes when v2 is present)
    sf += wrap_line(b"X-Android-APK-Signed: 2")
    sf += b"\r\n"
    for name in sorted(entries_data):
        sf += wrap_line(b"Name: " + name.encode("utf-8"))
        sf += wrap_line(b"SHA-256-Digest: " + base64.b64encode(hashlib.sha256(sections[name]).digest()))
        sf += b"\r\n"
    sf_b = bytes(sf)

    # .RSA PKCS7 detached signature over the .SF file
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.serialization import Encoding, pkcs7
    rsa_der = (
        pkcs7.PKCS7SignatureBuilder()
        .set_data(sf_b)
        .add_signer(cert, key, hashes.SHA256())
        .add_certificate(cert)
        .sign(Encoding.DER, [pkcs7.PKCS7Options.Binary])
    )
    return {
        f"META-INF/{SIG_NAME}.SF": sf_b,
        f"META-INF/{SIG_NAME}.RSA": rsa_der,
        "META-INF/MANIFEST.MF": manifest_b,
    }


# --------------------------------------------------------------------------- #
# APK Signature Scheme v2
# --------------------------------------------------------------------------- #
def lp(b: bytes) -> bytes:
    return struct.pack("<I", len(b)) + b


def seq_of(elements: list[bytes]) -> bytes:
    return b"".join(lp(e) for e in elements)


def pairs_of(pairs: list[tuple[int, bytes]]) -> bytes:
    out = bytearray()
    for alg_id, val in pairs:
        out += struct.pack("<I", 8 + len(val)) + struct.pack("<I", alg_id) + lp(val)
    return bytes(out)


def chunked_sha256(sections: list[bytes]) -> bytes:
    chunk_digests = []
    total_chunks = 0
    for section in sections:
        for off in range(0, len(section), CHUNK):
            chunk = section[off:off + CHUNK]
            h = hashlib.sha256()
            h.update(b"\xa5")
            h.update(struct.pack("<I", len(chunk)))
            h.update(chunk)
            chunk_digests.append(h.digest())
            total_chunks += 1
    h = hashlib.sha256()
    h.update(b"\x5a")
    h.update(struct.pack("<I", total_chunks))
    for d in chunk_digests:
        h.update(d)
    return h.digest()


def build_v2_block(entries_b: bytes, cd_b: bytes, eocd_b: bytearray, key, cert) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    # EOCD copy with CD offset pointing at where the signing block will start
    eocd_for_digest = bytearray(eocd_b)
    struct.pack_into("<I", eocd_for_digest, 16, len(entries_b))

    content_digest = chunked_sha256([entries_b, cd_b, bytes(eocd_for_digest)])

    cert_der = cert.public_bytes(Encoding.DER)
    pub_der = cert.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)

    digests_bytes = pairs_of([(ALG_RSA_PSS_SHA256, content_digest)])
    certs_bytes = seq_of([cert_der])
    signed_data = seq_of([digests_bytes, certs_bytes, b""])

    signature = key.sign(
        signed_data,
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),
        hashes.SHA256(),
    )
    sigs_bytes = pairs_of([(ALG_RSA_PSS_SHA256, signature)])
    signer_block = seq_of([signed_data, sigs_bytes, pub_der])
    v2_value = seq_of([seq_of([signer_block])])

    block_size = 8 + (8 + 4 + len(v2_value)) + 8 + 16
    block = bytearray()
    block += struct.pack("<Q", block_size - 8)
    block += struct.pack("<Q", 4 + len(v2_value))
    block += struct.pack("<I", V2_BLOCK_ID)
    block += v2_value
    block += struct.pack("<Q", block_size - 8)
    block += SIG_MAGIC
    return bytes(block), content_digest


def verify_v2(apk_bytes: bytes, expected_digest: bytes, cert) -> None:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    assert apk_bytes[-22:-18] == b"PK\x05\x06", "EOCD not found at end"
    cd_size, cd_offset = struct.unpack_from("<II", apk_bytes, len(apk_bytes) - 22 + 12)
    block_start = cd_offset
    # signing block ends right where the CD begins: [uint64 size][magic 16 bytes]
    assert apk_bytes[block_start - 16:block_start] == SIG_MAGIC, "signing block magic missing"
    (size_field,) = struct.unpack_from("<Q", apk_bytes, block_start - 24)
    signing_block_start = block_start - size_field - 8
    entries_b = apk_bytes[:signing_block_start]
    cd_b = apk_bytes[cd_offset:cd_offset + cd_size]
    eocd_b = bytearray(apk_bytes[cd_offset + cd_size:])
    assert len(bytes(eocd_b)) == 22
    struct.pack_into("<I", eocd_b, 16, signing_block_start)
    digest = chunked_sha256([entries_b, cd_b, bytes(eocd_b)])
    assert digest == expected_digest, "v2 content digest mismatch (verify)"

    # Parse: uint64 size, uint64 pairsize, uint32 id, value...
    pos = signing_block_start
    (total_minus8,) = struct.unpack_from("<Q", apk_bytes, pos); pos += 8
    (pair_size,) = struct.unpack_from("<Q", apk_bytes, pos); pos += 8
    (block_id,) = struct.unpack_from("<I", apk_bytes, pos); pos += 4
    assert block_id == V2_BLOCK_ID
    v2_value = apk_bytes[pos:pos + pair_size - 4]

    def read_lp(buf: bytes, offset: int):
        (ln,) = struct.unpack_from("<I", buf, offset)
        return buf[offset + 4:offset + 4 + ln], offset + 4 + ln

    inner, _ = read_lp(v2_value, 0)              # sequence of signers
    signer_block, _ = read_lp(inner, 0)
    signed_data, _off = read_lp(signer_block, 0)
    # verify PSS signature over signed_data
    # locate signatures element: after signed_data inside signer_block
    sigs_seq_start = 4 + len(struct.pack("<I", len(signed_data))) - 4  # not used; recompute below
    # simpler: re-derive offsets
    off = 0
    sd, off = read_lp(signer_block, off)
    sigs_seq, off = read_lp(signer_block, off)
    pub_der, off = read_lp(signer_block, off)
    assert sd == signed_data
    assert pub_der == cert.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    # sigs_seq = pairs: uint32(8+len) alg sig
    (pair_len,) = struct.unpack_from("<I", sigs_seq, 0)
    (alg_id,) = struct.unpack_from("<I", sigs_seq, 4)
    (sig_len,) = struct.unpack_from("<I", sigs_seq, 8)
    sig = sigs_seq[12:12 + sig_len]
    assert alg_id == ALG_RSA_PSS_SHA256
    try:
        cert.public_key().verify(
            sig, signed_data,
            padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=32),
            hashes.SHA256())
    except InvalidSignature as e:
        raise AssertionError("v2 PSS signature does not verify") from e
    print("v2 self-verify: PASS (digest + PSS signature + public key)")


# --------------------------------------------------------------------------- #
# Main build
# --------------------------------------------------------------------------- #
def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Build signed IshaAI.apk from extracted-app/")
    parser.add_argument("--abis", default=None,
                        help="comma-separated ABI list to keep, e.g. arm64-v8a (default: all ABIs)")
    parser.add_argument("--out", default="IshaAI.apk", help="output file name (default: IshaAI.apk)")
    args = parser.parse_args()
    only_abis = {a.strip() for a in args.abis.split(",")} if args.abis else None
    out_path = ROOT / args.out

    if not SRC.exists():
        print("extracted-app/ not found — run extract_and_organize.py first")
        return 1
    key, cert = load_or_create_key()

    print(f"Collecting files from extracted-app/ (ABIs: {sorted(only_abis) if only_abis else 'all'}) ...")
    source_files = collect_source_files(only_abis)
    entries_data: dict[str, bytes] = {}
    for name, path in source_files:
        entries_data[name] = path.read_bytes()
    print(f"  {len(entries_data)} files")

    print("Building v1 (JAR) signature files ...")
    sig_files = build_v1_signature_files(entries_data, key, cert)
    all_data = dict(entries_data)
    all_data.update(sig_files)

    print("Writing zip entries with alignment ...")
    entries: list[ZipEntry] = []
    for name in sorted(all_data, key=lambda n: (n != "AndroidManifest.xml", n)):
        method = 0 if (name.endswith(".so") or name == "resources.arsc") else 8
        entries.append(ZipEntry(name, all_data[name], method))
    entries_b, cd_and_eocd = write_entries(entries)
    cd_b = cd_and_eocd[:-22]
    eocd_b = bytearray(cd_and_eocd[-22:])
    print(f"  entries section: {len(entries_b)/1024/1024:.1f} MB, {len(entries)} entries")

    # Alignment self-check
    for e in entries:
        if e.name.endswith(".so"):
            data_off = e.offset + 30 + len(e.name.encode()) + len(e.extra_local)
            assert data_off % 4096 == 0, f".so not page-aligned: {e.name} @{data_off}"
        if e.name == "resources.arsc":
            data_off = e.offset + 30 + len(e.name.encode()) + len(e.extra_local)
            assert data_off % 4 == 0, f"arsc not 4-aligned @{data_off}"
    print("  alignment: PASS (.so 4096, resources.arsc 4)")

    print("Signing v2 ...")
    block, digest = build_v2_block(entries_b, cd_b, eocd_b, key, cert)
    struct.pack_into("<I", eocd_b, 16, len(entries_b) + len(block))

    apk = entries_b + block + cd_b + bytes(eocd_b)
    out_path.write_bytes(apk)
    sha = hashlib.sha256(apk).hexdigest()
    (ROOT / f"{out_path.name}.sha256").write_text(f"{sha}  {out_path.name}\n", encoding="utf-8")
    print(f"Wrote {out_path.name}: {len(apk)/1024/1024:.1f} MB  sha256={sha}")

    print("Verifying ...")
    verify_v2(apk, digest, cert)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
