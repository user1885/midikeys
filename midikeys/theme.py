"""Visual themes: dark, light, pink.

Palettes are defined explicitly instead of coming from Windows: the theme must
look the same regardless of system settings.
"""

from __future__ import annotations

from PyQt6.QtGui import QColor, QPalette

THEME_LABELS: dict[str, str] = {
    "dark": "Dark",
    "light": "Light",
    "pink": "Pink",
}
DEFAULT = "dark"

# Palette role colors for each theme.
THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "window": "#2b2f36", "text": "#e6e8ec",
        "base": "#23262c", "alternate": "#2f333b",
        "button": "#363b44", "border": "#454b56",
        "accent": "#4a7dff", "accent_text": "#ffffff",
        "muted": "#8a8f98", "disabled": "#6a7079",
        "tooltip": "#23262c", "link": "#6fa8ff",
    },
    "light": {
        "window": "#f3f4f6", "text": "#1e2229",
        "base": "#ffffff", "alternate": "#f0f1f4",
        "button": "#e8eaee", "border": "#c8ccd4",
        "accent": "#2f6fed", "accent_text": "#ffffff",
        "muted": "#6b7280", "disabled": "#a3a8b1",
        "tooltip": "#ffffff", "link": "#1a56c4",
    },
    "pink": {
        "window": "#ffe6f0", "text": "#43202f",
        "base": "#fffbfd", "alternate": "#ffdcea",
        "button": "#ffcfe3", "border": "#efa0c3",
        "accent": "#e2467f", "accent_text": "#ffffff",
        "muted": "#a05c7d", "disabled": "#c99ab0",
        "tooltip": "#fffbfd", "link": "#c9245f",
    },
}


def palette(name: str) -> QPalette:
    colors = THEMES.get(name, THEMES[DEFAULT])
    color = {key: QColor(value) for key, value in colors.items()}
    result = QPalette()
    role = QPalette.ColorRole
    group = QPalette.ColorGroup

    result.setColor(role.Window, color["window"])
    result.setColor(role.WindowText, color["text"])
    result.setColor(role.Base, color["base"])
    result.setColor(role.AlternateBase, color["alternate"])
    result.setColor(role.Text, color["text"])
    result.setColor(role.Button, color["button"])
    result.setColor(role.ButtonText, color["text"])
    result.setColor(role.BrightText, color["accent_text"])
    result.setColor(role.Highlight, color["accent"])
    result.setColor(role.HighlightedText, color["accent_text"])
    result.setColor(role.ToolTipBase, color["tooltip"])
    result.setColor(role.ToolTipText, color["text"])
    result.setColor(role.PlaceholderText, color["muted"])
    result.setColor(role.Link, color["link"])
    result.setColor(role.Mid, color["muted"])
    result.setColor(role.Light, color["base"])
    result.setColor(role.Dark, color["border"])

    for disabled_role in (role.Text, role.ButtonText, role.WindowText):
        result.setColor(group.Disabled, disabled_role, color["disabled"])
    return result


def stylesheet(name: str) -> str:
    c = THEMES.get(name, THEMES[DEFAULT])
    return f"""
        QGroupBox {{
            border: 1px solid {c['border']};
            border-radius: 6px;
            margin-top: 10px;
            padding-top: 6px;
        }}
        QGroupBox::title {{
            subcontrol-origin: margin;
            left: 8px;
            padding: 0 4px;
            color: {c['muted']};
        }}
        QPushButton {{
            border: 1px solid {c['border']};
            border-radius: 4px;
            padding: 4px 10px;
        }}
        QPushButton:hover {{ border-color: {c['accent']}; }}
        QPushButton:checked {{
            background: {c['accent']};
            color: {c['accent_text']};
            border-color: {c['accent']};
        }}
        QHeaderView::section {{
            background: {c['button']};
            border: 0;
            border-right: 1px solid {c['border']};
            border-bottom: 1px solid {c['border']};
            padding: 4px;
        }}
        QTableWidget {{ gridline-color: {c['border']}; }}
        QPlainTextEdit, QTableWidget, QLineEdit, QComboBox, QSpinBox {{
            border: 1px solid {c['border']};
            border-radius: 4px;
        }}
        QStatusBar {{ color: {c['muted']}; }}
    """


def apply(app, name: str) -> str:
    """Apply a theme to the running application. Return the applied name."""
    if name not in THEMES:
        name = DEFAULT
    app.setStyle("Fusion")  # The only style that reliably respects the palette.
    app.setPalette(palette(name))
    app.setStyleSheet(stylesheet(name))
    return name