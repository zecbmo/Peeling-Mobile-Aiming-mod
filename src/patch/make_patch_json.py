#!/usr/bin/env python3
"""Diff an original and a patched libil2cpp.so into patcher/files/patch.json.
The output holds only the bytes the mod writes (plus SHA-256 hashes for checking), no game code.
usage: make_patch_json.py <original libil2cpp.so> <patched libil2cpp.so> <out patch.json> [version]"""
import hashlib, json, sys

orig, patched, out = sys.argv[1:4]
version = sys.argv[4] if len(sys.argv) > 4 else "2.0.17"
a, b = open(orig, "rb").read(), open(patched, "rb").read()
assert len(a) == len(b), "patched file must be the same size"
ranges, i = [], 0
while i < len(a):
    if a[i] != b[i]:
        j = i
        while j < len(a) and (a[j] != b[j] or (j + 8 < len(a) and a[j:j + 8] != b[j:j + 8])):
            j += 1
        ranges.append({"offset": i, "data": b[i:j].hex()})
        i = j
    else:
        i += 1
json.dump({
    "game": "Peglin", "version": version, "abi": "arm64-v8a",
    "libil2cpp_sha256_original": hashlib.sha256(a).hexdigest(),
    "libil2cpp_sha256_patched": hashlib.sha256(b).hexdigest(),
    "patches": ranges,
}, open(out, "w"), indent=1)
print(f"{len(ranges)} patch ranges, {sum(len(r['data']) // 2 for r in ranges)} bytes -> {out}")
