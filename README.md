# Peglin Mobile Aiming Mod

An unofficial aiming mod for **Peglin 2.0.17 on Android (64-bit, Android 7+)**.

This repo contains **no game files**. The patcher applies the mod to your own copy of Peglin,
backed up from your phone.

## Features

- **Relative aiming:** putting your thumb down never snaps the aim to your finger. Dragging moves
  the aim from where it already is, so your thumb never hides the target. You can lift and
  re-place your thumb to keep adjusting. (This is relative to the direction of the aim, so if aiming at 3 o'clock swiping right / left wont really do anything but up and down will. Aiming at 6 o clock, swiping right and left will move the aim direction. I feel this works really well but its not initially as intuitive).
- **Swipe acceleration:** slow drags are precise, and fast flicks swing the aim much further.
- **Aim from the side panels:** a drag that starts on empty panel space, such as the "Upcoming"
  box, aims too. Real buttons (Fire, settings, speed, enemies) still work as normal.
- **Mod menu:** a **Mod** button in the bottom-right of the home screen. It hides while
  Options, character select, the Encirclepedia or the credits are open.
  - **Fine aim speed:** how fast slow drags move the aim (default 100%).
  - **Flick boost:** how much extra distance fast swipes get (default 100%).
  - **Tap to fire:** a quick tap on the right half of the screen fires, and the Fire button is
    removed while you aim. The End Shot button still appears.
    - **What counts as a tap:** released within 0.5 s, and your thumb moved less than 4% of the
      screen width. Any tiny aim change from thumb wobble during the tap is undone before firing.
    - **What doesn't:** taps on real buttons (Continue, shop items and so on) never fire. Taps
      also don't count until the shot has been ready to aim for a moment, so a tap carried over
      from a previous screen can't fire.

With the **Constricting Chains** relic (4-direction aiming), drags use the game's normal
follow-the-finger aiming.

## Installing

1. On your phone, install **Split APKs Installer (SAI)** by polychromaticfox. It's free and
   on F-Droid.
2. In SAI, go to the **Backup** tab, choose **Peglin**, then **Backup** with every part ticked.
   This saves a `.apks` file. Copy it to a computer.
3. On the computer, install Python 3 and run:
   ```
   pip install cryptography
   python patcher/patch_peglin.py "path/to/your Peglin backup.apks"
   ```
   This writes `<your backup>_AimMod.apks` next to the input file.
4. Copy that file back to the phone. Uninstall the Play Store Peglin, then install the
   `_AimMod.apks` with SAI.

Things to know:
- **Save:** uninstalling the Play Store version deletes its local save, so sync to the cloud
  first if you want to keep your progress.
- **Version check:** the patcher checks the game version and refuses anything other than
  2.0.17 (arm64).
- **Updates:** the Play Store won't update the modded copy. Updating Peglin from the store
  removes the mod.
- **Signing key:** every modded copy is signed with the same published mod key
  (`patcher/files/mod_key.pem`). That lets a later version of the mod install over the top
  without losing your save. It isn't a secret: its only use is to sign this mod.

## Repository layout

| Path | What it is |
|---|---|
| `patcher/patch_peglin.py` | The patcher. It checks the game's code against a SHA-256 hash, applies the byte patch, adds `libpgm.so`, and re-signs every split with APK Signature Scheme v2 in pure Python. |
| `patcher/files/patch.json` | The byte patch for `libil2cpp.so`. It holds only the bytes the mod writes. |
| `patcher/files/libpgm.so` | The prebuilt mod library, built from `src/native/pgm.c`. |
| `patcher/files/mod_key.pem`, `mod_cert.der` | The published mod signing key and certificate. |
| `src/native/pgm.c` | Mod runtime in freestanding C: the IMGUI settings menu, aim maths, tap to fire and settings saved in PlayerPrefs. |
| `src/patch/patch_libil2cpp.py` | Generates the `libil2cpp.so` patch: ARM64 hooks, trampolines and the code cave. It also writes `offsets.h` for the C code. |
| `src/patch/make_patch_json.py` | Diffs the original and patched library into `patch.json`. |
| `src/build.sh` | Rebuilds `libpgm.so` and `patch.json` from source. |
| `tools/` | Helper scripts used to reverse-engineer the game (disassembler with symbols, Unity scene and asset inspectors). |

## How it works

Peglin is a Unity **IL2CPP** build, so all of the game's C# is compiled into
`lib/arm64-v8a/libil2cpp.so`. The class and method names were recovered with
[Il2CppDumper](https://github.com/Perfare/Il2CppDumper).

**Patches inside `libil2cpp.so`:**
- **No snap on touch-down:** `PachinkoBall.MouseDownOnPlayfield` no longer flags an absolute aim.
- **Always relative:** `PachinkoBall.MouseDraggedOnPlayfield` always takes the game's built-in
  swipe branch, which normally sits behind the Fine Aim "Swipe" setting. The maths is replaced
  by a call into `libpgm.so`: rotation = `cross(aim, dragDelta) / screenWidth × speed × acceleration`.
- **Panels start an aim:** `RewiredStandaloneInputModule.ProcessTouchPress` passes a press on UI
  that has no press, click or drag handler to the `PlayfieldMouseDetector`, so it acts like a
  press on the board.
- **Hooks:** the input module's `Process`, `PachinkoBall.DoLateUpdate`, the playfield detector's
  pointer events, `ConditionalFireButton.UpdateFireButtonVisibility`, and four home-menu
  navigation methods jump through small trampolines into `libpgm.so`.
- **Menu host:** the editor-only test component `PixelCrushers.SaveSystemTestMenu` has its
  `OnGUI` redirected to draw the mod menu. Its `Awake` and `Update` are disabled. The mod
  creates one instance on a `DontDestroyOnLoad` GameObject.
- **Code cave:** trampolines and small assembly helpers live in
  `SpiritOfRadiaDebugDisplayPegBoundaries.OnDrawGizmos`, which only ever runs in the Unity editor.
- **Loading the library:** the dependency `liblog.so` in `libil2cpp.so` is renamed to
  `libpgm.so`, and `libpgm.so` depends on `liblog.so` itself. The Android linker then loads the
  mod with the game, and its constructor writes the hook addresses into spare memory at the end
  of `libil2cpp.so`'s `.bss` page.

**Rebuilding** needs the original `libil2cpp.so` from a 2.0.17 backup, which isn't included:
```
pip install lief capstone keystone-engine
src/build.sh path/to/original/libil2cpp.so
```

**Porting to a new game version** means re-dumping with Il2CppDumper and updating the addresses
in `src/patch/patch_libil2cpp.py`, since all of them are specific to 2.0.17.

## Disclaimer

This is a fan-made mod (claude made this), not affiliated with or endorsed by Red Nexus Games. Peglin is their
game, so please buy it. Use the mod at your own risk.
