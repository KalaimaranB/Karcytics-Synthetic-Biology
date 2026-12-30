"""The loading screen: that the SDK can drive it, and how it gets out of the way."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest

from karcytics_plugins.synthetic_biology.ui import animation_settings, colony, loading_screen
from karcytics_plugins.synthetic_biology.ui.loading_screen import ColonyLoader

pytestmark = pytest.mark.unit

UI_DAEMON = Path(loading_screen.__file__).parents[1] / "ui_daemon.py"


@pytest.fixture(autouse=True)
def _own_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("KARCYTICS_SYNBIO_USER_DIR", str(tmp_path))
    monkeypatch.setattr(loading_screen, "front", loading_screen.ColonyFront())


@pytest.fixture
def loader(destroy_after):
    built = destroy_after(ColonyLoader())
    built.resize(1400, 900)
    built._timer.stop()  # the tests move time themselves
    built.set_module("Synthetic Biology")
    return built


def _heard(signal) -> list[bool]:
    heard: list[bool] = []
    signal.connect(lambda: heard.append(True))
    return heard


def _picture(widget) -> QPixmap:
    picture = QPixmap(widget.size())
    picture.fill(Qt.GlobalColor.red)  # stands in for the workspace behind it
    widget.render(picture)
    return picture


def _run(loader, seconds: float) -> None:
    for _ in range(round(seconds / 0.05)):
        loader.advance(0.05)


def test_it_has_everything_the_sdk_calls_on_its_loader():
    """Compared with the real SDK class, which the rest of the suite mocks."""
    from tests.conftest import REAL_SDK_PLUGIN_DIR

    source = REAL_SDK_PLUGIN_DIR and REAL_SDK_PLUGIN_DIR / "galactic_loader.py"
    if not source or not source.is_file():
        pytest.skip("the real SDK is not installed")
    theirs = next(
        node
        for node in ast.parse(source.read_text(encoding="utf-8")).body
        if isinstance(node, ast.ClassDef) and node.name == "GalacticLoader"
    )
    names = {n.name for n in theirs.body if isinstance(n, ast.FunctionDef)}
    names |= {t.id for n in theirs.body if isinstance(n, ast.Assign) for t in n.targets}
    assert {name for name in names if not hasattr(ColonyLoader, name)} == set()


def test_it_takes_the_place_of_the_sdk_loader(monkeypatch):
    theirs = SimpleNamespace(GalacticLoader=object)
    monkeypatch.setitem(sys.modules, "karcytics_sdk.plugin.galactic_loader", theirs)
    monkeypatch.setattr(
        sys.modules["karcytics_sdk.plugin"], "galactic_loader", theirs, raising=False
    )
    assert loading_screen.use_colony_loader()
    assert theirs.GalacticLoader is ColonyLoader


def test_an_sdk_with_another_loader_is_left_alone(monkeypatch):
    theirs = SimpleNamespace()
    monkeypatch.setattr(
        sys.modules["karcytics_sdk.plugin"], "galactic_loader", theirs, raising=False
    )
    monkeypatch.setitem(sys.modules, "karcytics_sdk.plugin.galactic_loader", theirs)
    assert not loading_screen.use_colony_loader()
    assert vars(theirs) == {}


def test_the_worker_swaps_the_loader_before_it_starts():
    source = UI_DAEMON.read_text(encoding="utf-8")
    assert 0 < source.index("    use_colony_loader()") < source.index("    run_ui_daemon(\n")
    # And the front is up before the slow imports it is there to cover.
    assert 0 < source.index("    front.start(") < source.index("\nwarm_imports(")


def test_it_keeps_going_until_the_workspace_is_ready(loader):
    ended = _heard(loader.warp_out_finished)
    _run(loader, 60)
    assert ended == []
    assert loader.scene.leaving == 0

    loader.warp_out()
    _run(loader, colony.EXIT_S + 0.1)
    assert ended == [True]


def test_a_quick_load_still_shows_the_colony(loader):
    ended = _heard(loader.warp_out_finished)
    loader.warp_out()
    _run(loader, colony.SHORTEST_SHOW_S - 0.1)
    assert loader.scene.leaving == 0
    _run(loader, colony.EXIT_S + 0.2)
    assert ended == [True]


def test_the_cells_part_to_show_the_workspace(loader):
    _run(loader, 4)
    middle = (700, 400)
    assert _picture(loader).toImage().pixelColor(5, 5) != QColor(Qt.GlobalColor.red)
    loader.warp_out()
    _run(loader, 0.6)
    assert _picture(loader).toImage().pixelColor(*middle) == QColor(Qt.GlobalColor.red)
    _run(loader, 1)
    everything = _picture(loader).toImage()
    assert everything.pixelColor(5, 5) == QColor(Qt.GlobalColor.red)


class Front:
    """A front process that is up, and remembers what it was told."""

    showing = True

    def __init__(self):
        self.told: dict[str, object] = {}

    def tell(self, **order):
        self.told.update(order)


@pytest.fixture
def front(monkeypatch):
    up = Front()
    monkeypatch.setattr(loading_screen, "front", up)
    return up


def test_behind_the_front_it_uncovers_first_and_parts_second(front, qtbot):
    """The cells must part over the workspace, not over an empty window."""
    loader = ColonyLoader()  # deleted below, so not the fixture's
    ended = _heard(loader.warp_out_finished)
    loader.set_status_message("Drawing the workspace…")
    assert front.told["status"] == "Drawing the workspace"
    loader.warp_out()
    assert ended == [True]
    assert "part" not in front.told
    loader.deleteLater()  # as the SDK does straight away
    qtbot.waitUntil(lambda: "part" in front.told, timeout=2000)
    assert len(front.told["part"]) == 4


def test_it_draws_the_colony_itself_if_the_front_dies(front, loader):
    _run(loader, 1)
    assert loader.scene.now == 0, "two colonies would be growing at once"
    front.showing = False
    _run(loader, 1)
    assert loader.scene.now == pytest.approx(1)


def test_the_front_steps_away_from_a_question(front, loader, monkeypatch):
    monkeypatch.setattr(loading_screen.QApplication, "activeModalWidget", lambda: loader)
    loader.advance(0.05)
    assert front.told["part"] is None


@pytest.mark.parametrize(
    ("setting", "value"),
    [("KARCYTICS_CORE_SERVICES_PORT", None), ("QT_QPA_PLATFORM", "offscreen")],
)
def test_the_front_only_starts_for_the_hub_on_a_real_screen(monkeypatch, setting, value):
    monkeypatch.setenv("KARCYTICS_CORE_SERVICES_PORT", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "cocoa")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert loading_screen.ColonyFront._wanted()
    if value is None:
        monkeypatch.delenv(setting)
    else:
        monkeypatch.setenv(setting, value)
    assert not loading_screen.ColonyFront._wanted()


def test_the_front_does_not_start_with_animations_off(monkeypatch):
    monkeypatch.setenv("KARCYTICS_CORE_SERVICES_PORT", "1")
    monkeypatch.setenv("QT_QPA_PLATFORM", "cocoa")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    animation_settings.set_animations_enabled(False)
    assert not loading_screen.ColonyFront._wanted()


@pytest.mark.parametrize("order", ['{"part": null}\n', ""])
def test_the_front_process_ends_when_told_or_left_alone(order):
    """An empty input is what it sees when the module's process has died."""
    first = {
        "title": "Synthetic Biology",
        "status": "",
        "colours": ["#0d1117", "#c9d1d9", "#8b949e"],
        "app_pids": [1],
    }
    done = subprocess.run(
        [sys.executable, "-P", colony.__file__, json.dumps(first)],
        input=order,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert done.returncode == 0, done.stderr


def test_the_picture_imports_only_python_and_pyside():
    """It runs by path, outside the package, and has to be up at once."""
    tree = ast.parse(Path(colony.__file__).read_text(encoding="utf-8"))
    roots = {
        name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.Import | ast.ImportFrom)
        for name in (
            [node.module or "."]
            if isinstance(node, ast.ImportFrom)
            else [a.name for a in node.names]
        )
    }
    assert roots - set(sys.stdlib_module_names) == {"PySide6", "AppKit", "objc"}


def test_the_colony_never_becomes_the_active_app(monkeypatch):
    """If it did, it would take the keyboard, then hide from itself."""
    policies = []
    app = SimpleNamespace(setActivationPolicy_=policies.append)
    appkit = SimpleNamespace(NSApplication=SimpleNamespace(sharedApplication=lambda: app))
    monkeypatch.setitem(sys.modules, "AppKit", appkit)
    monkeypatch.setattr(colony.sys, "platform", "darwin")
    colony._never_take_over()
    assert policies == [2]  # NSApplicationActivationPolicyProhibited


def test_the_colony_comes_back_when_macos_drops_its_window(destroy_after, monkeypatch):
    window = destroy_after(colony.ColonyWindow({1}))
    window._frames.stop()
    window._front.stop()
    monkeypatch.setattr(colony, "_front_app_pid", lambda: 1)
    window._step_aside()
    assert window.isVisible()

    changes = []
    monkeypatch.setattr(window, "hide", lambda: changes.append("hide"))
    monkeypatch.setattr(window, "setVisible", lambda on: changes.append(on))
    window._step_aside()
    monkeypatch.setattr(colony, "_dropped_by_macos", lambda _window: True)
    window._step_aside()
    assert changes == [True, "hide", True]

    monkeypatch.setattr(colony, "_front_app_pid", lambda: 2)
    window._step_aside()
    assert changes[-1] is False


def test_the_theme_is_remembered_for_the_next_start():
    assert animation_settings.last_colours()[0] == "#0d1117"
    light = ["#f6f8fa", "#24292e", "#57606a"]
    animation_settings.remember_colours(light)
    assert animation_settings.last_colours() == light
    animation_settings.remember_colours(["red", "blue", "green"])
    assert animation_settings.last_colours()[0] == "#0d1117"


def test_the_sdk_fade_ends_at_once(loader, qtbot):
    with qtbot.waitSignal(loader.fade_out_finished, timeout=1000):
        loader.fade_out(500)


def test_a_blocked_thread_does_not_make_the_colony_jump(loader, monkeypatch):
    moment = loader._last_tick
    monkeypatch.setattr(loading_screen.time, "monotonic", lambda: moment + 3)
    loader._tick()
    assert loader.scene.now == pytest.approx(colony.LONGEST_STEP_S)


def test_a_click_ends_the_exit_but_not_the_loading(loader):
    ended = _heard(loader.warp_out_finished)
    _run(loader, 2)
    QTest.mouseClick(loader, Qt.MouseButton.LeftButton)
    assert ended == []
    loader.warp_out()
    _run(loader, 0.2)
    QTest.mouseClick(loader, Qt.MouseButton.LeftButton)
    assert ended == [True]


def test_with_animations_off_it_is_a_still_that_leaves_at_once(destroy_after):
    animation_settings.set_animations_enabled(False)
    still = destroy_after(ColonyLoader())
    still.resize(700, 450)
    ended = _heard(still.warp_out_finished)
    assert not still._timer.isActive()
    assert still.scene.now == loading_screen.STILL_AT_S
    still.warp_out()
    assert ended == [True]


@pytest.mark.parametrize("size", [(1400, 900), (420, 260), (1, 1)])
def test_every_moment_can_be_drawn_at_any_size(loader, size):
    loader.resize(*size)
    for _ in range(20):
        loader.advance(0.05)
        _picture(loader)
    loader.warp_out()
    for _ in range(20):
        loader.advance(0.06)
        _picture(loader)
