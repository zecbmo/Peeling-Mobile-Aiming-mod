#!/usr/bin/env bash
# Rebuild the mod from source.
#   src/build.sh <path to ORIGINAL libil2cpp.so from Peglin 2.0.17 arm64>
# Produces patcher/files/libpgm.so and patcher/files/patch.json.
# Needs: python3 with lief, capstone, keystone-engine; clang + ld.lld.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(dirname "$here")"
orig="${1:?usage: src/build.sh <original libil2cpp.so>}"
work="$root/build"
mkdir -p "$work"

# 1. patch libil2cpp.so and generate the offsets header used by the native library
python3 "$here/patch/patch_libil2cpp.py" "$orig" "$work/libil2cpp.so" "$work/offsets.h"

# 2. build libpgm.so (freestanding, no libc). It depends on liblog.so because the patch renames
#    libil2cpp.so's own liblog.so dependency to libpgm.so.
clang --target=aarch64-linux-android21 -nostdlib -shared -fuse-ld=lld -Wl,-soname,liblog.so \
      -o "$work/liblog.so" "$here/native/stublog.c"
clang --target=aarch64-linux-android21 -O2 -fPIC -ffreestanding -fno-stack-protector -nostdlib -shared \
      -fuse-ld=lld -Wl,-soname,libpgm.so -Wl,--hash-style=both -Wl,-z,max-page-size=16384 -Wl,-z,now \
      -Wl,--unresolved-symbols=ignore-all -I "$work" -Wall -Wno-unused-function \
      -o "$root/patcher/files/libpgm.so" "$here/native/pgm.c" -Wl,--no-as-needed "$work/liblog.so"

# 3. turn the patched library into a byte patch (no game code included)
python3 "$here/patch/make_patch_json.py" "$orig" "$work/libil2cpp.so" "$root/patcher/files/patch.json"
echo "Done."
