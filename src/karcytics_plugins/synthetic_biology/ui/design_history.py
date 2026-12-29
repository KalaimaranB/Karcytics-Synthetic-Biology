"""Undo and redo for the design strand, shared by the Design and Biological View tabs.

Each step is a snapshot of the strand and of the circuit compiled from it, so
undoing a deletion or a reset brings back exactly what was there. Nothing else
in the workspace is captured: undoing a part never takes a simulation result,
a plasmid or a CRISPR guide with it.

When the strand is replaced from outside (opening a workflow, loading the
demo), the history starts again from there, so an undo never reaches back past
a workspace that was swapped in whole.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from typing import Any

from karcytics_sdk.plugin.history import UndoHistory
from PySide6.QtCore import QObject, Signal

from ..analysis.state import SynBioState

Snapshot = dict[str, list[dict[str, Any]]]


class DesignHistory(QObject):
    """A linear undo/redo history of the design strand."""

    changed = Signal()

    def __init__(
        self,
        state: SynBioState,
        apply: Callable[[Snapshot], None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._state = state
        self._apply = apply
        self._history: UndoHistory[Snapshot] = UndoHistory()
        self._history.add_listener(self.changed.emit)
        self._history.reset(self.snapshot(), clean=False)

    def snapshot(self) -> Snapshot:
        """The strand and its compiled circuit as they are now."""
        data = self._state.data
        return copy.deepcopy(
            {
                "parts": data.parts,
                "circuit_nodes": data.circuit_nodes,
                "circuit_edges": data.circuit_edges,
            }
        )

    def in_step(self) -> bool:
        """Whether the live strand is the one the history last recorded."""
        current = self._history.current
        return current is not None and current.snapshot == self.snapshot()

    def sync(self) -> None:
        """Start again from the live strand if it was replaced from outside."""
        if not self.in_step():
            self._history.reset(self.snapshot(), clean=False)

    def record(self, label: str) -> None:
        """Remember the strand as it is after the action named ``label``."""
        self._history.record(label, self.snapshot())

    def can_undo(self) -> bool:
        return self.in_step() and self._history.can_undo()

    def can_redo(self) -> bool:
        return self.in_step() and self._history.can_redo()

    def undo_label(self) -> str:
        return self._history.undo_label() if self.can_undo() else ""

    def redo_label(self) -> str:
        return self._history.redo_label() if self.can_redo() else ""

    def undo(self) -> bool:
        return self._move(self._history.undo)

    def redo(self) -> bool:
        return self._move(self._history.redo)

    def _move(self, step: Callable[[], Snapshot | None]) -> bool:
        if not self.in_step():
            self.sync()
            return False
        snapshot = step()
        if snapshot is None:
            return False
        self._apply(copy.deepcopy(snapshot))
        return True
