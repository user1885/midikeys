"""Generate build_assets/midikeys.ico from the icon drawn by code.

Runs before the exe build: PyInstaller requires an .ico file.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

from PyQt6.QtGui import QGuiApplication

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from midikeys.icon import app_icon  # noqa: E402

SIZES = (16, 24, 32, 48, 64, 128, 256)


def png_bytes(size: int) -> bytes:
    pixmap = app_icon().pixmap(size, size)
    from PyQt6.QtCore import QBuffer, QByteArray, QIODevice

    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(data)


def write_ico(target: Path) -> None:
    """Build an ICO containing PNG frames (supported by Windows Vista+)."""
    images = [(size, png_bytes(size)) for size in SIZES]
    header = struct.pack("<HHH", 0, 1, len(images))
    directory = bytearray()
    offset = 6 + 16 * len(images)
    payload = bytearray()
    for size, data in images:
        directory += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,   # width (0 means 256)
            0 if size >= 256 else size,   # height
            0, 0, 1, 32,                  # palette, reserved, planes, bits per pixel
            len(data), offset,
        )
        payload += data
        offset += len(data)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(header + directory + payload)


def main() -> None:
    app = QGuiApplication(sys.argv)  # QPixmap requires an application instance.
    target = ROOT / "build_assets" / "midikeys.ico"
    write_ico(target)
    print(f"Icon built: {target} ({target.stat().st_size} bytes, sizes: {SIZES})")
    app.quit()


if __name__ == "__main__":
    main()