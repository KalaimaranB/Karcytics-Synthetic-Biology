"""Whether this module plays its intro animations, and where that is remembered."""

from __future__ import annotations

import json
import re
from typing import Any

from karcytics_sdk.plugin import get_logger
from karcytics_sdk.plugin.theme_fallback import Colors, Fonts, theme_manager
from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget

from ..analysis.user_paths import ensure_user_data_dir, user_data_dir

logger = get_logger(__name__, "synthetic_biology")

SETTINGS_FILENAME = "ui_settings.json"
_KEY = "intro_animations"
_COLOURS_KEY = "last_theme_colours"
_DEFAULT_COLOURS = ("#0d1117", "#c9d1d9", "#8b949e")
_HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{6}")


def _read() -> dict[str, Any]:
    try:
        data = json.loads((user_data_dir() / SETTINGS_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def animations_enabled() -> bool:
    """On unless the user turned them off."""
    return _read().get(_KEY, True) is not False


def set_animations_enabled(enabled: bool) -> None:
    """Remember the choice."""
    _write(_KEY, bool(enabled))


def last_colours() -> list[str]:
    """Background, text and quiet text of the theme last used here.

    The loading screen is up before the Hub has said which theme is on.
    """
    saved = _read().get(_COLOURS_KEY)
    if (
        isinstance(saved, list)
        and len(saved) == len(_DEFAULT_COLOURS)
        and all(isinstance(c, str) and _HEX_COLOUR.fullmatch(c) for c in saved)
    ):
        return saved
    return list(_DEFAULT_COLOURS)


def remember_colours(colours: list[str]) -> None:
    """Keep the theme's colours for the next start."""
    if _read().get(_COLOURS_KEY) != colours:
        _write(_COLOURS_KEY, colours)


def _write(key: str, value: Any) -> None:
    """Save one setting. A failed write is logged, never raised."""
    data = _read()
    data[key] = value
    try:
        path = ensure_user_data_dir() / SETTINGS_FILENAME
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as ex:
        logger.warning(f"Could not save an animation setting: {ex}")


class AnimationPreferencesPage(QWidget):
    """The "Animations" page in this window's Preferences dialog."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        self._title = QLabel("Animations")
        self._title.setFont(Fonts.H2)
        layout.addWidget(self._title)

        self.checkbox = QCheckBox("Play intro animations")
        self.checkbox.setObjectName("intro_animations_checkbox")
        self.checkbox.setChecked(animations_enabled())
        self.checkbox.toggled.connect(set_animations_enabled)
        layout.addWidget(self.checkbox)

        self._note = QLabel(
            "Shown while the module opens, when the demo is loaded, and the first time "
            "you open the Plasmid Assembly and CRISPR Design tabs. Click to skip one. "
            "When off, the module opens behind a still picture."
        )
        self._note.setWordWrap(True)
        layout.addWidget(self._note)
        layout.addStretch()

        self._apply_theme()
        theme_manager.theme_changed.connect(self._apply_theme)

    def _apply_theme(self) -> None:
        self._title.setStyleSheet(f"color: {Colors.FG_PRIMARY};")
        self.checkbox.setStyleSheet(f"color: {Colors.FG_PRIMARY};")
        self._note.setStyleSheet(f"color: {Colors.FG_SECONDARY};")
