"""Undo, Delete Part and Reset buttons, shown on the Design and Biological View ribbons.

Both tabs edit the same strand on the same canvas, so each ribbon gets its own
set of buttons and the panel keeps every set in step.
"""

from __future__ import annotations

from karcytics_sdk.plugin.components import DangerButton, SecondaryButton
from PySide6.QtCore import QObject, Signal

UNDO_TEXT = "↶ Undo"
DELETE_TEXT = "🗑 Delete Part"
RESET_TEXT = "⟲ Reset Design"


class DesignEditButtons(QObject):
    """One ribbon's set of design edit buttons."""

    undo_clicked = Signal()
    delete_clicked = Signal()
    reset_clicked = Signal()

    def __init__(self, ribbon) -> None:
        super().__init__(ribbon)
        self.undo_btn = SecondaryButton(UNDO_TEXT)
        self.delete_btn = SecondaryButton(DELETE_TEXT)
        self.reset_btn = DangerButton(RESET_TEXT)

        self.undo_btn.setObjectName("design_undo_button")
        self.delete_btn.setObjectName("design_delete_button")
        self.reset_btn.setObjectName("design_reset_button")
        self.reset_btn.setToolTip("Remove every part from the design. Undo brings them back.")

        self.undo_btn.clicked.connect(self.undo_clicked)
        self.delete_btn.clicked.connect(self.delete_clicked)
        self.reset_btn.clicked.connect(self.reset_clicked)

        ribbon.add_separator()
        for button in (self.undo_btn, self.delete_btn, self.reset_btn):
            ribbon.add_widget(button)
        self.update(can_undo=False, undo_label="", selected_name=None, has_parts=False)

    def update(
        self, *, can_undo: bool, undo_label: str, selected_name: str | None, has_parts: bool
    ) -> None:
        """Enable and label the buttons for what the design allows right now."""
        self.undo_btn.setEnabled(can_undo)
        self.undo_btn.setToolTip(f"Undo {undo_label}" if undo_label else "Nothing to undo")

        self.delete_btn.setEnabled(selected_name is not None)
        self.delete_btn.setToolTip(
            f"Remove {selected_name} from the design (Delete key)"
            if selected_name is not None
            else "Click a part on the canvas to select it"
        )

        self.reset_btn.setEnabled(has_parts)
