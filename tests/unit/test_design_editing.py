"""Undo, Delete Part and Reset on the Design and Biological View tabs.

Both tabs edit one strand, so every test checks the shared state, not one
widget, and the buttons on both ribbons have to agree.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from karcytics_plugins.synthetic_biology.analysis.parts.components import CDS, RBS, Promoter
from karcytics_plugins.synthetic_biology.ui.views.demo_showcase_view import build_demo_strand

pytestmark = pytest.mark.unit


@pytest.fixture
def panel(destroy_after, tmp_path, monkeypatch):
    from karcytics_plugins.synthetic_biology.ui.main_panel import SynBioPanel

    monkeypatch.setenv("KARCYTICS_SYNBIO_USER_DIR", str(tmp_path))
    built = destroy_after(SynBioPanel())
    built.resize(1400, 900)
    return built


def _names(panel) -> list[str]:
    return [p.name for p in panel.state.design_parts]


def _add(panel, *parts) -> None:
    for part in parts:
        panel._on_part_added(part)


def _buttons(panel):
    return panel._design_edit_buttons()


PARTS = (
    Promoter(id="p1", name="pTet", sequence="ATGC"),
    RBS(id="r1", name="B0034", sequence="AGGA"),
    CDS(id="c1", name="GFP", sequence="ATGAAA"),
)


def test_both_tabs_have_the_buttons(panel):
    design, bio = _buttons(panel)
    assert design is not bio
    for buttons in (design, bio):
        assert not buttons.undo_btn.isEnabled()
        assert not buttons.delete_btn.isEnabled()
        assert not buttons.reset_btn.isEnabled()


def test_adding_parts_can_be_undone_one_at_a_time(panel):
    _add(panel, *PARTS)
    assert all(b.undo_btn.isEnabled() for b in _buttons(panel))
    assert panel.undo_text() == "Undo Add GFP"

    assert panel.undo()
    assert _names(panel) == ["pTet", "B0034"]
    assert panel.undo() and panel.undo()
    assert _names(panel) == []
    assert not panel.can_undo()
    assert not panel.undo()

    assert panel.redo()
    assert _names(panel) == ["pTet"]


def test_a_clicked_part_is_selected_and_can_be_deleted(panel):
    _add(panel, *PARTS)
    canvas = panel._circuit_canvas
    left, right = canvas._cells[1]
    canvas.select_part(canvas.part_at(QPointF((left + right) / 2, 0)))
    assert canvas.selected_part.name == "B0034"
    assert all(b.delete_btn.isEnabled() for b in _buttons(panel))

    _buttons(panel)[1].delete_btn.click()  # from the Biological View ribbon
    assert _names(panel) == ["pTet", "GFP"]
    assert canvas.selected_part is None, "the selection must not jump to a neighbour"
    assert not any(b.delete_btn.isEnabled() for b in _buttons(panel))

    assert panel.undo_text() == "Undo Delete B0034"
    panel.undo()
    assert _names(panel) == ["pTet", "B0034", "GFP"]


def test_clicking_off_the_strand_clears_the_selection(panel):
    _add(panel, *PARTS)
    canvas = panel._circuit_canvas
    canvas.select_part(0)
    assert canvas.part_at(QPointF(0, 500)) == -1
    canvas.select_part(canvas.part_at(QPointF(0, 500)))
    assert canvas.selected_part is None


def test_the_delete_key_removes_the_selected_part(panel):
    _add(panel, *PARTS)
    canvas = panel._circuit_canvas
    panel.show()
    canvas.setFocus()
    canvas.select_part(2)
    QTest.keyClick(canvas, Qt.Key.Key_Delete)
    assert _names(panel) == ["pTet", "B0034"]

    QTest.keyClick(canvas, Qt.Key.Key_Delete)  # nothing selected now
    assert _names(panel) == ["pTet", "B0034"]


def test_reset_clears_the_design_and_undo_brings_it_back(panel):
    _add(panel, *PARTS)
    assert all(b.reset_btn.isEnabled() for b in _buttons(panel))

    _buttons(panel)[0].reset_btn.click()
    assert _names(panel) == []
    assert panel._circuit_canvas._parts == []
    assert not any(b.reset_btn.isEnabled() for b in _buttons(panel))

    assert panel.undo_text() == "Undo Reset Design"
    _buttons(panel)[0].undo_btn.click()
    assert _names(panel) == ["pTet", "B0034", "GFP"]


def test_reset_also_clears_the_demo_circuit_and_undo_restores_it(panel):
    from karcytics_plugins.synthetic_biology.analysis.simulation.topology import (
        circuit_from_parts,
    )

    strand = build_demo_strand()
    components, edges = circuit_from_parts(strand)
    panel.state.design_parts = strand
    panel.state.set_circuit_components(components)
    panel.state.set_circuit_edges(edges)
    panel._refresh_views_from_state()

    panel.reset_design()
    assert panel.state.circuit_components == []
    assert panel.state.circuit_edges == []

    panel.undo()
    assert len(panel.state.circuit_components) == len(components)
    assert len(panel.state.design_parts) == len(strand)


def test_deleting_from_the_demo_recompiles_its_circuit(panel):
    from karcytics_plugins.synthetic_biology.analysis.simulation.topology import (
        circuit_from_parts,
    )

    strand = build_demo_strand()
    components, edges = circuit_from_parts(strand)
    panel.state.design_parts = strand
    panel.state.set_circuit_components(components)
    panel.state.set_circuit_edges(edges)
    panel._refresh_views_from_state()

    first_cds = next(i for i, p in enumerate(strand) if isinstance(p, CDS))
    panel.delete_design_part(first_cds)
    expected, _ = circuit_from_parts(panel.state.design_parts)
    assert len(panel.state.circuit_components) == len(expected)


def test_undo_never_reaches_past_a_replaced_workspace(panel):
    _add(panel, *PARTS)
    # The demo, or an opened workflow, swaps in a whole new strand.
    panel.state.design_parts = build_demo_strand()
    panel._refresh_views_from_state()

    assert not panel.can_undo()
    assert not any(b.undo_btn.isEnabled() for b in _buttons(panel))
    assert not panel.undo()
    assert len(panel.state.design_parts) == len(build_demo_strand())


def test_undo_leaves_the_rest_of_the_workspace_alone(panel):
    _add(panel, *PARTS)
    panel.state.data.grna_candidates = [{"kept": True}]
    panel.undo()
    assert panel.state.data.grna_candidates == [{"kept": True}]


def test_a_new_edit_after_undo_drops_the_redo(panel):
    _add(panel, *PARTS)
    panel.undo()
    _add(panel, CDS(id="c2", name="mCherry", sequence="ATG"))
    assert not panel.can_redo()
    assert _names(panel) == ["pTet", "B0034", "mCherry"]


def test_a_real_click_on_a_part_selects_it(panel):
    _add(panel, *PARTS)
    panel.show()
    canvas = panel._circuit_canvas
    left, right = canvas._cells[2]
    point = canvas.mapFromScene(QPointF((left + right) / 2, 0))
    QTest.mouseClick(canvas.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert canvas.selected_part.name == "GFP"
