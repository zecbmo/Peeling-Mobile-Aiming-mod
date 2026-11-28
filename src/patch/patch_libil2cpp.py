#!/usr/bin/env python3
"""Peglin 2.0.17 (arm64) aim mod: libil2cpp.so patches + hooks into libpgm.so.
usage: patch_libil2cpp.py <in.so> <out.so> <offsets.h out>"""
import sys, lief, capstone
from keystone import Ks, KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN

src, dst, hdr = sys.argv[1:4]
data = bytearray(open(src, "rb").read())
elf = lief.parse(src)
def off(va):
    for s in elf.segments:
        if s.type == lief.ELF.Segment.TYPE.LOAD and s.virtual_address <= va < s.virtual_address + s.physical_size:
            return va - s.virtual_address + s.file_offset
    raise ValueError(hex(va))
ks = Ks(KS_ARCH_ARM64, KS_MODE_LITTLE_ENDIAN)
cs = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
def asm(code, va):
    enc, _ = ks.asm(code, va)
    return bytes(enc)
def get(va, n): o = off(va); return bytes(data[o:o+n])
def put(va, blob, expect=None):
    o = off(va)
    if expect is not None:
        assert data[o:o+len(expect)] == expect, f"unexpected bytes at {va:#x}: {data[o:o+len(expect)].hex()}"
    data[o:o+len(blob)] = blob

# ---------- addresses ----------
R = dict(
    il2cpp_init=0x1A9C8CC,
    Screen_get_width=0x3BB2E94, Screen_get_height=0x3BB2EBC,
    Time_get_unscaledDeltaTime=0x3BF19DC, Time_get_realtimeSinceStartup=0x3BEE038,
    Object_op_Implicit=0x3BEB790, Object_DontDestroyOnLoad=0x3BEC708,
    GameObject_ctor_name=0x3BE7B74, GameObject_AddComponent=0x3BE7478,
    Behaviour_set_enabled=0x3BE35F4,
    PlayerPrefs_GetFloat=0x3BE1250, PlayerPrefs_SetFloat=0x3BE11B8,
    PlayerPrefs_GetInt=0x3BE1134, PlayerPrefs_SetInt=0x3BE10A4, PlayerPrefs_Save=0x3BE1454,
    SceneManager_GetActiveScene=0x3BFF178, Scene_GetNameInternal=0x3BFE5A0,
    GUI_Button=0x3C2A8E8, GUI_Label=0x3C28A5C, GUI_Box=0x3C2A4D8, GUI_get_skin=0x3C28704,
    GUISkin_get_button=0x3C2A9B8, GUISkin_get_label=0x3C28BE0, GUISkin_get_box=0x3C2A5A8,
    GUIStyle_set_fontSize=0x3C37FE8,
    EventSystem_get_current=0x3E35978, GameObject_Find=0x3BE7DDC,
    PointerEventData_get_position=0x3E34780, Component_get_gameObject=0x3BE4124,
    GameObject_SetActive=0x3BE7790,
    PachinkoBall_ApplyRotationToAimer=0x1DE41E0, PachinkoBall_FireButtonPressed=0x1DE559C,
)
GET_HANDLER, EXEC_HIER, GET_GO = 0x20CA024, 0x20C9D68, 0x3BE4124
SCREEN_W = R["Screen_get_width"]
STASH = 0x4576800                 # detector pointer (asm side)
SLOT_BASE = 0x4576808             # function pointers written by libpgm.so
CAVE, CAVE_LEN = 0x1D0C060, 1616  # editor-only OnDrawGizmos body

last = max((s for s in elf.segments if s.type == lief.ELF.Segment.TYPE.LOAD), key=lambda s: s.virtual_address)
seg_end = last.virtual_address + last.virtual_size
assert seg_end <= STASH and SLOT_BASE + 8 * 16 <= (seg_end + 0xFFF) & ~0xFFF

SLOTS = ["tick", "drag", "ball", "pdown", "pdrag", "pup", "firevis", "ongui", "csel_in", "csel_out", "enc_in", "enc_out"]
def slot(name): return SLOT_BASE + 8 * SLOTS.index(name)
pg = lambda a: a & ~0xFFF
lo = lambda a: a & 0xFFF

NOP = asm("nop", 0)
put(0x1DE52F4, NOP, asm("strb w8, [x19, #0xf8]", 0x1DE52F4))       # no snap on touch-down
put(0x1DE53FC, NOP, asm("tbz w8, #1, #0x1de5574", 0x1DE53FC))      # always swipe branch

pc = CAVE
blocks = []
def emit(code_or_bytes, va=None):
    global pc
    b = code_or_bytes if isinstance(code_or_bytes, bytes) else asm(code_or_bytes, pc)
    blocks.append((pc, b)); start = pc; pc += len(b); return start

def relocate_first(site, at):
    ins = next(cs.disasm(get(site, 4), site))
    m = ins.mnemonic
    if m in ("adrp", "adr", "b", "bl", "cbz", "cbnz", "tbz", "tbnz", "ldr") and "#0x" in ins.op_str and m != "ldr" or m.startswith("b."):
        return asm(f"{m} {ins.op_str}", at)  # absolute targets re-encoded at new pc
    assert not (m == "ldr" and "[" not in ins.op_str), ins
    return get(site, 4)

stubs, hooks = {}, {}
def hook(name, site, kind="pre"):
    """site's first insn -> b tramp; tramp jumps to slot fn or falls back to original."""
    tramp = pc
    stub = tramp + 16
    emit(f"""
        adrp x16, #{pg(slot(name)):#x}
        ldr x16, [x16, #{lo(slot(name)):#x}]
        cbz x16, #{stub:#x}
        br x16
    """)
    first = relocate_first(site, pc)
    emit(first + asm(f"b #{site + 4:#x}", pc + 4))
    put(site, asm(f"b #{tramp:#x}", site))
    stubs[name] = stub

# --- drag: MouseDraggedOnPlayfield swipe branch -> pgm_drag(ball, dx, dy) (tail call) ---
drag_tramp = pc
emit(f"""
    adrp x16, #{pg(slot('drag')):#x}
    ldr x16, [x16, #{lo(slot('drag')):#x}]
    cbz x16, #{pc + 16:#x}
    br x16
    ret
""")
put(0x1DE543C, asm(f"""
    mov x0, x19
    fmov s0, s9
    fmov s1, s8
    ldp x20, x19, [sp, #0x40]
    ldp x30, x21, [sp, #0x30]
    ldp d9, d8, [sp, #0x20]
    ldp d11, d10, [sp, #0x10]
    ldp d13, d12, [sp], #0x50
    b #{drag_tramp:#x}
""", 0x1DE543C), asm(f"bl #{SCREEN_W:#x}", 0x1DE543C))

# --- detector OnEnable / OnDisable: remember / forget active detector (asm) ---
onEn = emit(f"""
    adrp x9, #{pg(STASH):#x}
    str x0, [x9, #{lo(STASH):#x}]
    stp x30, x23, [sp, #-0x30]!
    b #{0x1E134F8:#x}
""")
onDis = emit(f"""
    adrp x9, #{pg(STASH):#x}
    str xzr, [x9, #{lo(STASH):#x}]
    stp x30, x23, [sp, #-0x30]!
    b #{0x1E137D8:#x}
""")
put(0x1E134F4, asm(f"b #{onEn:#x}", 0x1E134F4), asm("stp x30, x23, [sp, #-0x30]!", 0x1E134F4))
put(0x1E137D4, asm(f"b #{onDis:#x}", 0x1E137D4), asm("stp x30, x23, [sp, #-0x30]!", 0x1E137D4))

# --- ProcessTouchPress: unhandled press on UI -> playfield detector (asm) ---
redir = pc
emit(f"""
    cbnz x22, out
    adrp x9, #{pg(STASH):#x}
    ldr x9, [x9, #{lo(STASH):#x}]
    cbz x9, out
    cbz x20, redirect
    mov x0, x20
    adrp x8, #0x4068000
    ldr x8, [x8, #0x298]
    ldr x1, [x8]
    bl #{GET_HANDLER:#x}
    cbnz x0, out
redirect:
    adrp x9, #{pg(STASH):#x}
    ldr x0, [x9, #{lo(STASH):#x}]
    mov x1, xzr
    bl #{GET_GO:#x}
    cbz x0, out
    mov x20, x0
    ldr x0, [x24]
    adrp x9, #0x4068000
    ldr x8, [x0, #0xb8]
    ldr x9, [x9, #0x270]
    mov x0, x20
    mov x1, x19
    ldr x2, [x8, #0x18]
    ldr x3, [x9]
    bl #{EXEC_HIER:#x}
    mov x22, x0
out:
    adrp x8, #0x4065000
    ldr x8, [x8, #0x368]
    b #{0x1D4380C:#x}
""")
put(0x1D43804, asm(f"b #{redir:#x}", 0x1D43804), asm("adrp x8, #0x4065000", 0x1D43804))

# --- C hooks ---
hook("tick", 0x1D42980)      # RewiredStandaloneInputModule.Process
hook("ball", 0x1DE28C8)      # PachinkoBall.DoLateUpdate
hook("pdown", 0x1E13A80)     # PlayfieldMouseDetector.OnPointerDown
hook("pdrag", 0x1E13B1C)     # PlayfieldMouseDetector.OnDrag
hook("pup", 0x1E13BC0)       # PlayfieldMouseDetector.OnPointerUp
hook("firevis", 0x1D086A4)   # ConditionalFireButton.UpdateFireButtonVisibility
hook("ongui", 0x1B9F1C0)     # PixelCrushers.SaveSystemTestMenu.OnGUI (mod menu host)
hook("csel_in", 0x1CEB718)   # PlayButton.MovetoCharacterSelect
hook("csel_out", 0x1CEBD7C)  # PlayButton.ReturnFromCharacterSelect
hook("enc_in", 0x1D045CC)    # EncirclepediaManager.ShowEncirclopedia
hook("enc_out", 0x1D04A64)   # EncirclepediaManager.HideEncirclopedia
RET = asm("ret", 0)
put(0x1B9F068, RET)          # SaveSystemTestMenu.Awake  -> no-op
put(0x1B9F0A0, RET)          # SaveSystemTestMenu.Update -> no-op

assert pc <= CAVE + CAVE_LEN, hex(pc - CAVE)
put(CAVE, b"\x00\x00\x20\xd4" * (CAVE_LEN // 4))
for va, b in blocks:
    put(va, b)

# --- load libpgm.so: rename DT_NEEDED liblog.so -> libpgm.so (libpgm.so needs liblog.so itself) ---
dynstr = elf.get_section(".dynstr")
needed = [e for e in elf.dynamic_entries if e.tag == lief.ELF.DynamicEntry.TAG.NEEDED and e.name == "liblog.so"]
assert needed
# find the string inside .dynstr via file bytes
ds_off = dynstr.file_offset
blob = bytes(data[ds_off:ds_off + dynstr.size])
i = blob.find(b"\0liblog.so\0")
assert i >= 0 and blob.count(b"\0liblog.so\0") == 1
data[ds_off + i + 1: ds_off + i + 10] = b"libpgm.so"

open(dst, "wb").write(data)

with open(hdr, "w") as h:
    h.write("// generated by patch_libil2cpp.py\n#pragma once\n")
    for k, v in R.items():
        h.write(f"#define RVA_{k} 0x{v:X}UL\n")
    h.write(f"#define SLOT_BASE 0x{SLOT_BASE:X}UL\n")
    for i, s in enumerate(SLOTS):
        h.write(f"#define SLOT_{s} {i}\n")
    names = dict(tick="Process", ball="DoLateUpdate", pdown="PointerDown", pdrag="Drag", pup="PointerUp", firevis="FireVis", ongui="OnGUI", csel_in="CselIn", csel_out="CselOut", enc_in="EncIn", enc_out="EncOut")
    for k, v in stubs.items():
        h.write(f"#define STUB_{names[k]} 0x{v:X}UL\n")
print(f"patched -> {dst}; cave {pc - CAVE}/{CAVE_LEN} bytes; stubs:", {k: hex(v) for k, v in stubs.items()})
