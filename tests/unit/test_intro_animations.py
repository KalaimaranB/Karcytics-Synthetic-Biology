"""The intro animations: when each plays, when none may, and what they show.

Every rule here protects someone who is trying to work: nothing plays out of
sight, over saved work, over a course or the demo tour, or after being turned
off, and nothing outstays a click.
"""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget

from karcytics_plugins.synthetic_biology.analysis.parts.components import Promoter
from karcytics_plugins.synthetic_biology.ui import animation_settings
from karcytics_plugins.synthetic_biology.ui.views.demo_showcase_view import build_demo_strand
from karcytics_plugins.synthetic_biology.ui.widgets import intro_animations as scenes
from karcytics_plugins.synthetic_biology.ui.widgets import intro_overlay

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _own_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("KARCYTICS_SYNBIO_USER_DIR", str(tmp_path))
    monkeypatch.delenv("KARCYTICS_PENDING_WORKFLOW", raising=False)
    monkeypatch.setattr(intro_overlay, "LOADER_EXIT_MS", 0)


@pytest.fixture
def panel(destroy_after):
    from karcytics_plugins.synthetic_biology.ui.main_panel import SynBioPanel

    built = destroy_after(SynBioPanel())
    built.resize(1400, 900)
    return built


def _click_tab(panel, index: int) -> None:
    bar = panel._tab_bar
    QTest.mouseClick(bar, Qt.MouseButton.LeftButton, pos=bar.tabRect(index).center())
    assert bar.currentIndex() == index


# ── Opening ───────────────────────────────────────────────────────────────


def test_the_helix_waits_until_the_window_is_really_on_screen(panel):
    panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    panel.show()
    panel.data_ready.emit()
    assert panel._intro is None, "played while the Hub's loader was still up"

    panel.hide()
    panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
    panel.show()
    assert isinstance(panel._intro, scenes.HelixIntro)
    assert panel._intro.isVisible()


def test_the_helix_plays_once(panel):
    panel.show()
    panel.data_ready.emit()
    panel._intro.finish()
    panel.hide()
    panel.show()
    panel.data_ready.emit()
    assert panel._intro is None


def test_the_helix_is_skipped_when_saved_work_is_opening(destroy_after, monkeypatch):
    from karcytics_plugins.synthetic_biology.ui.main_panel import SynBioPanel

    monkeypatch.setenv("KARCYTICS_PENDING_WORKFLOW", "1")
    built = destroy_after(SynBioPanel())
    built.show()
    built.data_ready.emit()
    assert built._intro is None


def test_the_helix_is_skipped_over_an_existing_design(panel):
    panel.state.design_parts = [Promoter(id="p1", name="pLac", sequence="ATGC")]
    panel.show()
    panel.data_ready.emit()
    assert panel._intro is None


def test_the_helix_ends_on_the_canvas_backbone(panel, qtbot):
    panel.show()
    canvas = panel._circuit_canvas
    left, right = scenes.HelixIntro(panel, canvas)._backbone()
    expected = canvas.viewport().mapTo(panel, canvas.mapFromScene(-500, 0))
    assert (left.x(), left.y()) == (expected.x(), expected.y())
    assert right.x() - left.x() == pytest.approx(1000, abs=1)


# ── Tabs ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("tab", "scene"), [("PLASMID_TAB", scenes.PlasmidIntro), ("CRISPR_TAB", scenes.CrisprIntro)]
)
def test_a_tab_animation_plays_on_the_first_click_only(panel, tab, scene):
    index = getattr(panel, tab)
    panel.show()
    _click_tab(panel, index)
    assert isinstance(panel._intro, scene)
    assert panel._intro.isVisible()

    _click_tab(panel, 0)
    assert panel._intro is None, "the animation has to end with its tab"
    _click_tab(panel, index)
    assert panel._intro is None


def test_the_tab_constants_match_the_tabs(panel):
    assert "Plasmid" in panel._tab_bar.tabText(panel.PLASMID_TAB)
    assert "CRISPR" in panel._tab_bar.tabText(panel.CRISPR_TAB)


def test_courses_and_the_tour_never_trigger_a_tab_animation(panel):
    """They highlight widgets on the tab, which a cover would hide."""
    panel.show()
    panel.show_plasmid_tab()
    assert panel._intro is None
    panel._tab_bar.setCurrentIndex(panel.CRISPR_TAB)
    assert panel._intro is None
    # And it is still there for the first real click.
    _click_tab(panel, panel.PLASMID_TAB)
    assert isinstance(panel._intro, scenes.PlasmidIntro)


# ── Demo ──────────────────────────────────────────────────────────────────


def test_loading_the_demo_plays_its_own_circuit(panel, monkeypatch):
    monkeypatch.setattr(
        panel._simulate_view, "plot_time_series", lambda *a, **k: None, raising=False
    )
    panel.show()
    panel._tab_bar.setCurrentIndex(10)
    panel.demo_showcase_view._on_load_demo_clicked()

    intro = panel._intro
    assert isinstance(intro, scenes.CircuitIntro)
    assert not panel._demo_tour_bar.isHidden()
    # The published ring: TetR -| LacI -| cI -| TetR.
    drawn = {
        (intro._parts[source].product, intro._parts[target + 2].product)
        for source, target, _ in intro._links
    }
    assert drawn == {("TetR", "LacI"), ("LacI", "cI"), ("cI", "TetR")}
    assert len(intro._curves) == 3

    panel._demo_tour_bar.next_step()
    assert panel._intro is None, "moving on in the tour has to end the animation"


def test_the_circuit_draws_no_curves_when_the_solver_failed(destroy_after):
    host = destroy_after(QWidget())
    failed = SimpleNamespace(success=False, time_points=[], species_concentrations={})
    assert scenes.CircuitIntro(host, build_demo_strand(), failed)._curves == []


# ── CRISPR site ───────────────────────────────────────────────────────────


def test_the_cut_site_is_a_real_one_from_the_tabs_sequence(panel):
    sequence = panel.crispr_view.target_seq_edit.toPlainText()
    site = scenes.find_cut_site(sequence)
    assert site in "".join(sequence.split()).upper()
    assert len(site) == 40
    assert site[24:26] == "GG"  # NGG, three bases after the cut at 20


@pytest.mark.parametrize("sequence", ["", "ATATAT" * 20, "not a sequence"])
def test_a_sequence_without_a_site_uses_the_built_in_one(sequence):
    site = scenes.find_cut_site(sequence)
    assert site == scenes._FALLBACK_SITE
    assert len(site) == 40
    assert site[24:26] == "GG"


# ── The overlay itself ────────────────────────────────────────────────────


def _all_scenes(host, panel):
    return [
        scenes.HelixIntro(panel, panel._circuit_canvas),
        scenes.CircuitIntro(host, build_demo_strand()),
        scenes.PlasmidIntro(host),
        scenes.CrisprIntro(host),
    ]


def test_every_moment_of_every_scene_can_be_drawn(panel, destroy_after):
    host = destroy_after(QWidget())
    for size in ((1400, 740), (420, 260)):
        host.resize(*size)
        for scene in _all_scenes(host, panel):
            scene.setGeometry(0, 0, *size)
            for step in range(0, 21):
                scene.now = scene.DURATION_MS * step / 20
                picture = QPixmap(*size)
                picture.fill(Qt.GlobalColor.black)
                scene.render(picture)


def test_the_ring_is_exactly_as_long_as_the_line():
    circumference = 2 * math.pi * scenes.PlasmidIntro.RADIUS
    assert circumference == pytest.approx(2 * scenes.HALF_LINE)


def test_a_click_skips_and_does_not_reach_the_hidden_interface(destroy_after, qtbot):
    class Host(QWidget):
        pressed = Signal()

        def mousePressEvent(self, event):
            self.pressed.emit()

    host = destroy_after(Host())
    host.resize(600, 400)
    host.show()
    leaked: list[bool] = []
    host.pressed.connect(lambda: leaked.append(True))
    intro = scenes.PlasmidIntro(host)
    ended: list[bool] = []
    intro.finished.connect(lambda: ended.append(True))
    intro.play()

    QTest.mouseClick(intro, Qt.MouseButton.LeftButton, pos=QPoint(50, 50))
    assert ended == [True]
    assert leaked == []
    assert intro.isHidden()


def test_an_animation_ends_by_itself_and_follows_a_resize(destroy_after, qtbot, monkeypatch):
    monkeypatch.setattr(scenes.PlasmidIntro, "DURATION_MS", 120)
    host = destroy_after(QWidget())
    host.resize(600, 400)
    host.show()
    intro = scenes.PlasmidIntro(host)
    with qtbot.waitSignal(intro.finished, timeout=3000):
        intro.play()
        host.resize(700, 500)
        assert intro.size() == host.size()


# ── Off switch ────────────────────────────────────────────────────────────


def test_turning_animations_off_stops_all_of_them(panel):
    animation_settings.set_animations_enabled(False)
    panel.show()
    panel.data_ready.emit()
    assert panel._intro is None
    _click_tab(panel, panel.PLASMID_TAB)
    assert panel._intro is None
    panel.play_demo_intro()
    assert panel._intro is None


def test_the_preference_page_saves_the_choice(panel, destroy_after):
    pages: dict[str, QWidget] = {}

    class Dialog(QWidget):
        def add_page(self, title, widget):
            pages[title] = widget

    dialog = destroy_after(Dialog())
    panel.populate_preferences(dialog)
    assert animation_settings.animations_enabled()
    pages["Animations"].checkbox.setChecked(False)
    assert not animation_settings.animations_enabled()


def test_a_damaged_settings_file_leaves_animations_on(tmp_path):
    (tmp_path / animation_settings.SETTINGS_FILENAME).write_text("{oops", encoding="utf-8")
    assert animation_settings.animations_enabled()
