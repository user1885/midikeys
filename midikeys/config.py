"""MIDI-to-keyboard mapping model and JSON settings persistence."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

NOTE_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")

KIND_LABELS = {
    "note": "Note",
    "cc": "Controller (CC)",
    "program": "Program Change",
    "pitch": "Pitch wheel",
}

MODE_LABELS = {
    "hold": "Hold",
    "tap": "Tap",
}


def note_name(number: int) -> str:
    """60 -> 'C4' (standard numbering where middle C is C4)."""
    return f"{NOTE_NAMES[number % 12]}{number // 12 - 1}"


def config_path() -> Path:
    base = os.getenv("APPDATA") or str(Path.home())
    return Path(base) / "midikeys" / "config.json"


@dataclass
class Mapping:
    """One mapping: MIDI event -> key combination."""

    kind: str = "note"          # note | cc | program | pitch
    value: int = 60             # note number / CC number / program number
    channel: int | None = None  # None = any channel
    keys: list[str] = field(default_factory=list)
    mode: str = "hold"          # hold | tap
    threshold: int = 64         # threshold for cc/pitch
    enabled: bool = True
    comment: str = ""

    @property
    def index_key(self) -> tuple[str, int]:
        return (self.kind, self.value if self.kind != "pitch" else 0)

    def matches_channel(self, channel: int) -> bool:
        return self.channel is None or self.channel == channel

    def trigger_text(self) -> str:
        if self.kind == "note":
            src = f"Note {note_name(self.value)} ({self.value})"
        elif self.kind == "cc":
            src = f"CC {self.value} >= {self.threshold}"
        elif self.kind == "program":
            src = f"Program {self.value}"
        else:
            src = f"Pitch wheel >= {self.threshold}"
        channel = "any" if self.channel is None else str(self.channel + 1)
        return f"{src}, channel {channel}"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Mapping":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class Profile:
    """Named mapping set. Profiles can be switched at runtime."""

    name: str = "Profile"
    mappings: list[Mapping] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "mappings": [m.to_dict() for m in self.mappings]}

    @classmethod
    def from_dict(cls, data: dict) -> "Profile":
        return cls(
            name=str(data.get("name", "Profile")),
            mappings=[Mapping.from_dict(m) for m in data.get("mappings", [])],
        )

    def copy(self, name: str) -> "Profile":
        return Profile(name=name, mappings=[Mapping.from_dict(m.to_dict()) for m in self.mappings])


def default_profiles() -> list[Profile]:
    """Starter profiles shown on first launch."""

    def note(name: str) -> int:  # 'C4' -> 60
        index = NOTE_NAMES.index(name[:-1])
        return (int(name[-1]) + 1) * 12 + index

    game = [
        Mapping(kind="note", value=note(n), keys=[k], mode="hold", comment=c)
        for n, k, c in (
            ("C4", "w", "forward"), ("D4", "a", "left"), ("E4", "s", "back"),
            ("F4", "d", "right"), ("G4", "space", "jump"),
            ("A4", "shift", "run"), ("B4", "e", "action"), ("C5", "r", "reload"),
        )
    ]
    media = [
        Mapping(kind="note", value=note(n), keys=[k], mode="tap", comment=c)
        for n, k, c in (
            ("C4", "prevtrack", "previous track"), ("D4", "playpause", "pause"),
            ("E4", "nexttrack", "next track"), ("F4", "volumedown", "volume down"),
            ("G4", "volumeup", "volume up"), ("A4", "volumemute", "mute toggle"),
        )
    ]
    slides = [
        Mapping(kind="note", value=note(n), keys=[k], mode="tap", comment=c)
        for n, k, c in (
            ("C4", "left", "previous slide"), ("D4", "right", "next slide"),
            ("E4", "f5", "start slideshow"), ("F4", "esc", "exit slideshow"),
        )
    ]
    return [
        Profile("Game (WASD)", game),
        Profile("Media", media),
        Profile("Presentation", slides),
    ]


@dataclass
class Settings:
    """Application-wide settings."""

    device: str = ""
    min_velocity: int = 1
    tap_duration: float = 0.04
    autostart: bool = False
    minimize_to_tray: bool = True
    start_minimized: bool = False
    theme: str = "dark"
    profiles: list[Profile] = field(default_factory=lambda: [Profile("Default")])
    active: int = 0

    # --- active profile --------------------------------------------------
    @property
    def profile(self) -> Profile:
        if not self.profiles:
            self.profiles = [Profile("Default")]
        self.active = max(0, min(self.active, len(self.profiles) - 1))
        return self.profiles[self.active]

    @property
    def mappings(self) -> list[Mapping]:
        """Mappings for the active profile; the engine only uses these."""
        return self.profile.mappings

    @mappings.setter
    def mappings(self, value: list[Mapping]) -> None:
        self.profile.mappings = list(value)

    def profile_names(self) -> list[str]:
        return [p.name for p in self.profiles]

    def unique_name(self, wanted: str) -> str:
        """'Game' -> 'Game (2)' if the name is already taken."""
        names = set(self.profile_names())
        if wanted not in names:
            return wanted
        index = 2
        while f"{wanted} ({index})" in names:
            index += 1
        return f"{wanted} ({index})"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["profiles"] = [p.to_dict() for p in self.profiles]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        settings = cls(
            device=data.get("device", ""),
            min_velocity=int(data.get("min_velocity", 1)),
            tap_duration=float(data.get("tap_duration", 0.04)),
            autostart=bool(data.get("autostart", False)),
            minimize_to_tray=bool(data.get("minimize_to_tray", True)),
            start_minimized=bool(data.get("start_minimized", False)),
            theme=str(data.get("theme", "dark")),
            active=int(data.get("active", 0)),
        )
        if data.get("profiles"):
            settings.profiles = [Profile.from_dict(p) for p in data["profiles"]]
        elif data.get("mappings"):
            # Legacy config format: mappings were stored as one root-level list.
            settings.profiles = [
                Profile("Default", [Mapping.from_dict(m) for m in data["mappings"]])
            ]
        else:
            settings.profiles = default_profiles()  # Empty config: show starter profiles.
        settings.active = max(0, min(settings.active, len(settings.profiles) - 1))
        return settings

    def save(self, path: Path | None = None) -> Path:
        path = path or config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return path

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or config_path()
        if not path.exists():
            return cls(profiles=default_profiles())  # First launch: use starter profiles.
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, TypeError, ValueError):
            return cls()