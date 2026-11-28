#!/usr/bin/env python3
"""
Peglin Aim Mod patcher (for Peglin 2.0.17, 64-bit Android).

Applies the mod to YOUR OWN copy of Peglin (a SAI backup .apks) and writes a new .apks
you can install with SAI. No game files are included with this patcher.

Usage:
    python patch_peglin.py "Peglin_com.RedNexusGamesInc.Peglin_2.0.17.apks"
    (optional) python patch_peglin.py <input.apks> <output.apks>

Needs Python 3.8+ and the 'cryptography' package:  pip install cryptography
"""
import hashlib
import io
import json
import os
import struct
import sys
import zipfile

try:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
except ImportError:
    sys.exit("This patcher needs the 'cryptography' package. Install it with:\n    pip install cryptography")

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = os.path.join(HERE, "files")
LIB_PATH = "lib/arm64-v8a/libil2cpp.so"
MOD_LIB_PATH = "lib/arm64-v8a/libpgm.so"


def fail(msg):
    print("\nERROR: " + msg)
    sys.exit(1)


# ---------------------------------------------------------------- APK Signature Scheme v2 signing
SIG_RSA_PKCS1_SHA256 = 0x0103
V2_BLOCK_ID = 0x7109871A
APK_SIG_MAGIC = b"APK Sig Block 42"
CHUNK = 1024 * 1024


def lp(b):
    return struct.pack("<I", len(b)) + b


def find_eocd(data):
    i = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
    if i < 0:
        raise ValueError("not a zip file")
    return i


def chunk_digest(parts):
    digests = []
    for part in parts:
        for i in range(0, len(part), CHUNK):
            c = part[i:i + CHUNK]
            digests.append(hashlib.sha256(b"\xa5" + struct.pack("<I", len(c)) + c).digest())
    return hashlib.sha256(b"\x5a" + struct.pack("<I", len(digests)) + b"".join(digests)).digest()


def sign_apk_v2(data, key, cert_der):
    eocd = find_eocd(data)
    cd_size, cd_off = struct.unpack("<II", data[eocd + 12:eocd + 20])
    contents_end = cd_off
    # drop any existing APK signing block
    if data[cd_off - 16:cd_off] == APK_SIG_MAGIC:
        blk_size = struct.unpack("<Q", data[cd_off - 24:cd_off - 16])[0]
        contents_end = cd_off - (blk_size + 8)
    contents = data[:contents_end]
    cd = data[cd_off:cd_off + cd_size]
    eocd_bytes = bytearray(data[eocd:])
    eocd_for_digest = bytearray(eocd_bytes)
    struct.pack_into("<I", eocd_for_digest, 16, contents_end)
    digest = chunk_digest([contents, cd, bytes(eocd_for_digest)])

    pub = key.public_key().public_bytes(serialization.Encoding.DER,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    digests = lp(lp(struct.pack("<I", SIG_RSA_PKCS1_SHA256) + lp(digest)))
    certs = lp(lp(cert_der))
    signed_data = digests + certs + lp(b"")
    sig = key.sign(signed_data, padding.PKCS1v15(), hashes.SHA256())
    signatures = lp(lp(struct.pack("<I", SIG_RSA_PKCS1_SHA256) + lp(sig)))
    signer = lp(signed_data) + signatures + lp(pub)
    v2_value = lp(lp(signer))

    pair = struct.pack("<Q", 4 + len(v2_value)) + struct.pack("<I", V2_BLOCK_ID) + v2_value
    block_size = len(pair) + 8 + 16
    block = struct.pack("<Q", block_size) + pair + struct.pack("<Q", block_size) + APK_SIG_MAGIC

    new_eocd = bytearray(eocd_bytes)
    struct.pack_into("<I", new_eocd, 16, contents_end + len(block))
    return contents + block + cd + bytes(new_eocd)


# ---------------------------------------------------------------- zip rebuild (4-byte aligned stored entries)
SIG_FILES = (".SF", ".RSA", ".DSA", ".EC")


def is_old_sig(name):
    return name.startswith("META-INF/") and "/" not in name[9:] and (
        name.endswith(SIG_FILES) or name == "META-INF/MANIFEST.MF")


def rebuild_zip(src_bytes, replace, add_after):
    """Rewrite an APK zip: replace entries, add new ones, drop old signature files, align stored data."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(src_bytes)) as zi, zipfile.ZipFile(out, "w") as zo:
        def write(name, data, compress, date_time, attr):
            info = zipfile.ZipInfo(name, date_time)
            info.compress_type = compress
            info.external_attr = attr
            if compress == zipfile.ZIP_STORED:
                align = 4096 if name.endswith(".so") else 4
                hdr_end = out.tell() + 30 + len(name.encode())
                pad = (-hdr_end) % align
                info.extra = b"\0" * pad
            zo.writestr(info, data, compress_type=compress)

        for info in zi.infolist():
            if is_old_sig(info.filename):
                continue
            data = replace.get(info.filename)
            if data is None:
                data = zi.read(info)
            write(info.filename, data, info.compress_type, info.date_time, info.external_attr)
            for name, extra in add_after.get(info.filename, []):
                write(name, extra, zipfile.ZIP_DEFLATED, info.date_time, info.external_attr)
    return out.getvalue()


# ---------------------------------------------------------------- main
def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(src)[0] + "_AimMod.apks"
    if not os.path.isfile(src):
        fail(f"can't find {src}")

    patch = json.load(open(os.path.join(FILES, "patch.json")))
    mod_lib = open(os.path.join(FILES, "libpgm.so"), "rb").read()
    key = serialization.load_pem_private_key(open(os.path.join(FILES, "mod_key.pem"), "rb").read(), None)
    cert = open(os.path.join(FILES, "mod_cert.der"), "rb").read()

    if src.lower().endswith(".apk"):
        fail("that's a single .apk. The patcher needs SAI's full backup (.apks file): "
             "SAI > Backup tab > Peglin > keep all parts ticked.")
    print(f"Reading {src} ...")
    try:
        bundle = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        fail("that file isn't a SAI .apks backup (not a zip).")
    names = bundle.namelist()
    apks = [n for n in names if n.endswith(".apk")]
    if not apks:
        fail("no .apk files inside. Make the backup with SAI's Backup tab (all parts ticked).")

    lib_apk = None
    for n in apks:
        with zipfile.ZipFile(io.BytesIO(bundle.read(n))) as z:
            if LIB_PATH in z.namelist():
                lib_apk = n
                break
    if lib_apk is None:
        if any("armeabi" in n for n in apks):
            fail("this backup is for a 32-bit phone. The mod only supports 64-bit (arm64) phones.")
        fail("couldn't find the game code (split_config.arm64_v8a.apk). Make sure every part was "
             "ticked when you made the SAI backup.")

    print(f"Patching game code in {lib_apk} ...")
    lib_apk_bytes = bundle.read(lib_apk)
    with zipfile.ZipFile(io.BytesIO(lib_apk_bytes)) as z:
        lib = bytearray(z.read(LIB_PATH))
    h = hashlib.sha256(lib).hexdigest()
    if h == patch["libil2cpp_sha256_patched"]:
        fail("this copy already has the mod applied. Use a backup of the normal Play Store version.")
    if h != patch["libil2cpp_sha256_original"]:
        fail(f"this isn't Peglin {patch['version']} (64-bit). The mod only works on that exact version; "
             "check the version in Play Store / app info and wait for a mod update if it's different.")
    for p in patch["patches"]:
        b = bytes.fromhex(p["data"])
        lib[p["offset"]:p["offset"] + len(b)] = b
    if hashlib.sha256(lib).hexdigest() != patch["libil2cpp_sha256_patched"]:
        fail("internal error: patched result doesn't match. Please report this.")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zo:
        for n in names:
            data = bundle.read(n)
            if n.endswith(".apk"):
                print(f"  re-signing {n} ...")
                if n == lib_apk:
                    data = rebuild_zip(data, {LIB_PATH: bytes(lib)}, {LIB_PATH: [(MOD_LIB_PATH, mod_lib)]})
                else:
                    data = rebuild_zip(data, {}, {})
                data = sign_apk_v2(data, key, cert)
            zo.writestr(zipfile.ZipInfo(n, (2026, 1, 1, 0, 0, 0)), data)
    with open(dst, "wb") as f:
        f.write(out.getvalue())
    print(f"\nDone! Wrote {dst}")
    print("Install it with SAI. If the normal Play Store Peglin is installed, uninstall it first "
          "(that deletes its save unless it's synced to the cloud).")


if __name__ == "__main__":
    main()
