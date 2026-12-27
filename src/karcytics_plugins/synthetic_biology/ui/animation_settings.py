"""Whether this module plays its intro animations, and where that is remembered."""

from __future__ import annotations

import json
from typing import Any

from karcytics_sdk.plugin import get_logger
from karcytics_sdk.plugin.theme_fallback import Colors, Fonts, theme_manager
from PySide6.QtWidgets import QCheckBox, QLabel, QVBoxLayout, QWidget

from ..analysis.user_paths import ensure_user_data_dir, user_data_dir

logger = get_logger(__name__, "synthetic_biology")

SETTINGS_FILENAME = "ui_settings.json"
_KEY = "intro_animations"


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
    """Remember the choice. A failed write is logged, never raised."""
    data = _read()
    data[_KEY] = bool(enabled)
    try:
        path = ensure_user_data_dir() / SETTINGS_FILENAME
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError as ex:
        logger.warning(f"Could not save the animation setting: {ex}")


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
            "Shown when the module opens, when the demo is loaded, and the first time "
            "you open the Plasmid Assembly and CRISPR Design tabs. Click to skip one."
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
