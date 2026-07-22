"""Key-name tables and Windows virtual key codes (VK)."""

from __future__ import annotations

# Main table: key name -> Windows virtual key code.
VK_BY_NAME: dict[str, int] = {
    "backspace": 0x08,
    "tab": 0x09,
    "enter": 0x0D,
    "shift": 0x10,
    "ctrl": 0x11,
    "alt": 0x12,
    "pause": 0x13,
    "capslock": 0x14,
    "esc": 0x1B,
    "space": 0x20,
    "pageup": 0x21,
    "pagedown": 0x22,
    "end": 0x23,
    "home": 0x24,
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "printscreen": 0x2C,
    "insert": 0x2D,
    "delete": 0x2E,
    "win": 0x5B,
    "lwin": 0x5B,
    "rwin": 0x5C,
    "menu": 0x5D,
    "numpad*": 0x6A,
    "numpad+": 0x6B,
    "numpad-": 0x6D,
    "numpad.": 0x6E,
    "numpad/": 0x6F,
    "numlock": 0x90,
    "scrolllock": 0x91,
    # Media keys.
    "volumemute": 0xAD,
    "volumedown": 0xAE,
    "volumeup": 0xAF,
    "nexttrack": 0xB0,
    "prevtrack": 0xB1,
    "stopmedia": 0xB2,
    "playpause": 0xB3,
    "lshift": 0xA0,
    "rshift": 0xA1,
    "lctrl": 0xA2,
    "rctrl": 0xA3,
    "lalt": 0xA4,
    "ralt": 0xA5,
    ";": 0xBA,
    "=": 0xBB,
    ",": 0xBC,
    "-": 0xBD,
    ".": 0xBE,
    "/": 0xBF,
    "`": 0xC0,
    "[": 0xDB,
    "\\": 0xDC,
    "]": 0xDD,
    "'": 0xDE,
}

for _i in range(10):
    VK_BY_NAME[str(_i)] = 0x30 + _i
    VK_BY_NAME[f"numpad{_i}"] = 0x60 + _i
for _i in range(26):
    VK_BY_NAME[chr(ord("a") + _i)] = 0x41 + _i
for _i in range(1, 25):
    VK_BY_NAME[f"f{_i}"] = 0x70 + _i - 1

# Canonical display names (the first matching name wins).
_PREFERRED = (
    "ctrl", "shift", "alt", "win", "enter", "space", "esc", "tab", "backspace",
    "delete", "insert", "home", "end", "pageup", "pagedown",
    "left", "right", "up", "down",
)
NAME_BY_VK: dict[int, str] = {}
for _name in _PREFERRED:
    NAME_BY_VK[VK_BY_NAME[_name]] = _name
for _name, _vk in VK_BY_NAME.items():
    NAME_BY_VK.setdefault(_vk, _name)

# Keys that require KEYEVENTF_EXTENDEDKEY: their scan code has the E0 prefix.
# This is critical for media keys: without the flag, scan 0x20 for mute becomes "d".
EXTENDED_VK: frozenset[int] = frozenset(
    {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E,
     0x5B, 0x5C, 0x5D, 0x6F, 0x90, 0xA3, 0xA5,
     0xAD, 0xAE, 0xAF, 0xB0, 0xB1, 0xB2, 0xB3}
)

MODIFIERS: tuple[str, ...] = (
    "ctrl", "lctrl", "rctrl", "shift", "lshift", "rshift",
    "alt", "lalt", "ralt", "win", "lwin", "rwin",
)

# Special Tk keysyms where event.keycode is ambiguous.
KEYSYM_TO_NAME: dict[str, str] = {
    "Shift_L": "lshift", "Shift_R": "rshift",
    "Control_L": "lctrl", "Control_R": "rctrl",
    "Alt_L": "lalt", "Alt_R": "ralt",
    "Super_L": "lwin", "Super_R": "rwin",
    "Return": "enter", "KP_Enter": "enter",
    "space": "space", "Escape": "esc", "BackSpace": "backspace", "Tab": "tab",
}


def key_from_tk_event(keysym: str, keycode: int) -> str | None:
    """Resolve a key name from a Tk event (Windows: keycode == VK)."""
    if keysym in KEYSYM_TO_NAME:
        return KEYSYM_TO_NAME[keysym]
    name = NAME_BY_VK.get(keycode)
    if name:
        return name
    if len(keysym) == 1 and keysym.lower() in VK_BY_NAME:
        return keysym.lower()
    return None


def is_modifier(name: str) -> bool:
    return name in MODIFIERS


def format_combo(keys: list[str]) -> str:
    return " + ".join(keys) if keys else "-"


def parse_combo(text: str) -> list[str]:
    """Parse a string like 'ctrl + shift + a' into a list of key names."""
    keys = [part.strip().lower() for part in text.replace("+", " ").split()]
    return [k for k in keys if k in VK_BY_NAME]