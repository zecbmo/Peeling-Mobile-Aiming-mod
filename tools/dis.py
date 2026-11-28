#!/usr/bin/env python3
"""Disassemble a function in libil2cpp.so with symbol annotations from script.json.
usage: dis.py <libil2cpp.so> <script.json> <hexVA|name> [maxInsns]"""
import sys, json, pickle, os, re
import capstone

so, sj, target = sys.argv[1], sys.argv[2], sys.argv[3]
maxn = int(sys.argv[4]) if len(sys.argv) > 4 else 600

cache = sj + ".pkl"
if os.path.exists(cache):
    names, data, starts = pickle.load(open(cache, "rb"))
else:
    j = json.load(open(sj))
    names = {}
    for m in j["ScriptMethod"]:
        names.setdefault(m["Address"], m["Name"])
    data = {}
    for k in ("ScriptMetadata", "ScriptMetadataMethod"):
        for m in j.get(k, []):
            data[m["Address"]] = m["Name"]
    for m in j.get("ScriptString", []):
        data[m["Address"]] = "str:" + repr(m["Value"])[:60]
    starts = sorted(names)
    pickle.dump((names, data, starts), open(cache, "wb"))

blob = open(so, "rb").read()
import lief
elf = lief.parse(so)
def va2off(va):
    for seg in elf.segments:
        if seg.type == lief.ELF.Segment.TYPE.LOAD and seg.virtual_address <= va < seg.virtual_address + seg.physical_size:
            return va - seg.virtual_address + seg.file_offset
    raise ValueError(hex(va))

if re.fullmatch(r"(0x)?[0-9a-fA-F]+", target):
    va = int(target, 16)
else:
    va = [a for a, n in names.items() if n == target][0]

import bisect
i = bisect.bisect_right(starts, va)
end = starts[i] if i < len(starts) else va + 4 * maxn
end = min(end, va + 4 * maxn)
print(f"; {names.get(va, '?')} @ {va:#x}..{end:#x}")
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
off = va2off(va)
pages = {}
for ins in md.disasm(blob[off:off + (end - va)], va):
    note = ""
    if ins.mnemonic in ("bl", "b") and ins.op_str.startswith("#"):
        t = int(ins.op_str[1:], 16)
        if t in names:
            note = names[t]
    if ins.mnemonic == "adrp":
        r, imm = ins.op_str.split(", ")
        pages[r] = int(imm[1:], 16)
    m = re.match(r"(ldr|add|str)\s", ins.mnemonic + " ")
    if ins.mnemonic in ("ldr", "add", "str"):
        mm = re.match(r"(\w+), \[(\w+), #(0x[0-9a-f]+|\d+)\]", ins.op_str) or re.match(r"(\w+), (\w+), #(0x[0-9a-f]+|\d+)", ins.op_str)
        if mm and mm.group(2) in pages:
            a = pages[mm.group(2)] + int(mm.group(3), 0)
            if a in data:
                note = data[a]
            elif a in names:
                note = "&" + names[a]
    print(f"{ins.address:8x}: {ins.mnemonic:6} {ins.op_str:40} {('; ' + note) if note else ''}")
