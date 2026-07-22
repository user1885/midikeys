"""Receive MIDI messages and translate them into keyboard presses."""

from __future__ import annotations

import threading
from collections.abc import Callable

import mido

from .config import Mapping, note_name
from .keysend import KeyController


def list_devices() -> list[str]:
    """List available MIDI inputs.

    Backend errors (missing rtmidi in a bundled exe, failed driver) must not
    crash the app; return an empty list.
    """
    try:
        return list(dict.fromkeys(mido.get_input_names()))
    except Exception:
        return []


def diagnostics() -> str:
    """Report for --devices: which backend loaded and what it can see.

    Unlike list_devices(), this does not hide errors, so it shows what is wrong
    in the bundled exe (for example, missing rtmidi).
    """
    try:
        backend = getattr(mido.backend, "name", "?")
        devices = mido.get_input_names()
    except Exception as exc:
        return f"MIDI backend error: {exc!r}"
    listing = "\n".join(f"  - {name}" for name in devices) if devices else "  (none)"
    return f"Backend: {backend}\nMIDI inputs:\n{listing}"


def describe(msg) -> str:
    """Short message description for the log."""
    channel = getattr(msg, "channel", None)
    prefix = f"[ch{channel + 1}] " if channel is not None else ""
    if msg.type in ("note_on", "note_off"):
        state = "on " if msg.type == "note_on" and msg.velocity else "off"
        return f"{prefix}Note {note_name(msg.note)} ({msg.note}) {state} vel={msg.velocity}"
    if msg.type == "control_change":
        return f"{prefix}CC {msg.control} = {msg.value}"
    if msg.type == "program_change":
        return f"{prefix}Program {msg.program}"
    if msg.type == "pitchwheel":
        return f"{prefix}Pitch wheel {msg.pitch}"
    return f"{prefix}{msg.type}"


class MidiEngine:
    """Keep a MIDI port open and apply mappings to incoming events."""

    def __init__(self, keys: KeyController, log: Callable[[str], None]) -> None:
        self._keys = keys
        self._log = log
        self._port = None
        self._lock = threading.RLock()
        self._mappings: list[Mapping] = []
        self._active: dict[int, list[str]] = {}   # id(mapping) -> held keys
        self._levels: dict[int, bool] = {}        # id(mapping) -> threshold state
        self._learn: Callable[[Mapping], None] | None = None
        self.armed = False                        # whether to send key presses
        self.min_velocity = 1
        self.on_event: Callable[[str], None] | None = None

    # --- connection ------------------------------------------------------
    @property
    def device(self) -> str | None:
        return self._port.name if self._port else None

    def connect(self, name: str) -> None:
        self.disconnect()
        self._port = mido.open_input(name, callback=self._on_message)
        self._log(f"Connected device: {name}")

    def disconnect(self) -> None:
        with self._lock:
            port, self._port = self._port, None
        if port is not None:
            try:
                port.close()
            except Exception:  # The port may already have failed with the device.
                pass
            self._log(f"Device disconnected: {port.name}")
        self.release_all()

    def release_all(self) -> None:
        with self._lock:
            self._active.clear()
            self._levels.clear()
        self._keys.release_all()

    # --- settings --------------------------------------------------------
    def set_mappings(self, mappings: list[Mapping]) -> None:
        with self._lock:
            self._mappings = list(mappings)
        self.release_all()

    def learn_next(self, callback: Callable[[Mapping], None] | None) -> None:
        """Capture the next MIDI event for learn mode."""
        with self._lock:
            self._learn = callback

    # --- processing ------------------------------------------------------
    def _on_message(self, msg) -> None:
        try:
            if self.on_event is not None:
                self.on_event(describe(msg))
            with self._lock:
                learn = self._learn
                if learn is not None:
                    template = self._as_template(msg)
                    if template is not None:
                        self._learn = None
                        learn(template)
                        return
                if not self.armed:
                    return
                mappings = self._mappings
            for mapping in mappings:
                if mapping.enabled and mapping.keys:
                    self._apply(mapping, msg)
        except Exception as exc:  # The rtmidi callback must not fail.
            self._log(f"MIDI processing error: {exc}")

    @staticmethod
    def _as_template(msg) -> Mapping | None:
        """Turn an incoming message into a mapping template."""
        channel = getattr(msg, "channel", 0)
        if msg.type == "note_on" and msg.velocity > 0:
            return Mapping(kind="note", value=msg.note, channel=channel)
        if msg.type == "control_change":
            return Mapping(kind="cc", value=msg.control, channel=channel)
        if msg.type == "program_change":
            return Mapping(kind="program", value=msg.program, channel=channel, mode="tap")
        if msg.type == "pitchwheel":
            return Mapping(kind="pitch", value=0, channel=channel)
        return None

    def _apply(self, mapping: Mapping, msg) -> None:
        channel = getattr(msg, "channel", None)
        if channel is not None and not mapping.matches_channel(channel):
            return

        if mapping.kind == "note":
            if msg.type not in ("note_on", "note_off") or msg.note != mapping.value:
                return
            on = msg.type == "note_on" and msg.velocity >= max(1, self.min_velocity)
            self._set_state(mapping, on)
        elif mapping.kind == "cc":
            if msg.type != "control_change" or msg.control != mapping.value:
                return
            self._set_state(mapping, msg.value >= mapping.threshold)
        elif mapping.kind == "pitch":
            if msg.type != "pitchwheel":
                return
            scaled = (msg.pitch + 8192) * 127 // 16383
            self._set_state(mapping, scaled >= mapping.threshold)
        elif mapping.kind == "program":
            if msg.type != "program_change" or msg.program != mapping.value:
                return
            self._keys.tap(mapping.keys)

    def _set_state(self, mapping: Mapping, on: bool) -> None:
        key = id(mapping)
        with self._lock:
            was_on = key in self._active if mapping.mode == "hold" else self._levels.get(key, False)
            if on == was_on:
                return
            if mapping.mode == "hold":
                if on:
                    self._active[key] = list(mapping.keys)
                else:
                    self._active.pop(key, None)
            else:
                self._levels[key] = on
        if mapping.mode == "hold":
            (self._keys.down if on else self._keys.up)(list(mapping.keys))
        elif on:
            self._keys.tap(list(mapping.keys))