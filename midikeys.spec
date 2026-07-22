"""Build MidiKeys as an exe: pyinstaller --noconfirm --clean midikeys.spec

The MIDIKEYS_ONEFILE=0 environment variable builds a folder instead of one file
(starts faster, but the whole folder must be distributed). The default is a single exe.
"""

from __future__ import annotations

import os
from pathlib import Path

block_cipher = None
ROOT = Path.cwd()
ONEFILE = os.getenv("MIDIKEYS_ONEFILE", "1") != "0"
CONSOLE = os.getenv("MIDIKEYS_CONSOLE", "0") == "1"
NAME = "MidiKeys-debug" if CONSOLE else "MidiKeys"

# MIDIKEYS_CONSOLE=1 - debug build with a console: tracebacks and print output are visible.

hiddenimports = [
    # mido loads the backend through importlib, so static analysis cannot see it.
    "mido.backends.rtmidi",
    "rtmidi",
]


a = Analysis(
    ["main.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=[],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries if ONEFILE else [],
    a.zipfiles if ONEFILE else [],
    a.datas if ONEFILE else [],
    [],
    name=NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=CONSOLE,          # console-free window by default
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "build_assets" / "midikeys.ico"),
)

if not ONEFILE:
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name=NAME,
    )