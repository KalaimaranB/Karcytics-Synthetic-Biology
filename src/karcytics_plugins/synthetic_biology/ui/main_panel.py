"""Synthetic Biology workspace — the root panel injected by Karcytics.

This is the main entry point UI class.  It sets up the workspace
layout and exposes the Karcytics-required interface: signals, export_state,
load_state, cleanup, get_state, set_state.

This file is intentionally thin — all complex widgets will live in their
own modules under ``ui/widgets/``, ``ui/canvas/``, and ``ui/ribbons/``.
"""

from __future__ import annotations

import os
from typing import Any

from karcytics_sdk.plugin import PluginBase, get_logger
from karcytics_sdk.plugin.components import AcademyButton
from karcytics_sdk.plugin.theme_fallback import Colors, Fonts, theme_manager
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

# Relative imports — all within this plugin
from ..analysis.state import SynBioState
from ..tutorials import ALL_COURSES
from ..tutorials.context import PrimerDialogSnapshot, SynBioAcademyContext

logger = get_logger(__name__, "synthetic_biology")


class SynBioPanel(PluginBase):
    """Root widget for the Synthetic Biology workspace.

    Injected by Karcytics's ``ModuleManager`` as the central workspace
    widget.  Provides the full Karcytics plugin interface.

    Layout (future)::

        ┌────────────────────────────────────────────────────┐
        │  Tab Bar: Library | Designer | Checker | Simulate  │
        │  ┌──────────────────────────────────────────────┐  │
        │  │            Toolbar Ribbon (stacked)          │  │
        │  └──────────────────────────────────────────────┘  │
        ├───────────┬────────────────────────┬───────────────┤
        │ Parts     │                        │ Properties &  │
        │ Palette   │   Circuit Canvas       │ Parameters    │
        │───────────│   (drag-and-drop)      │               │
        │ Part      │                        │               │
        │ Search    │                        │               │
        └───────────┴────────────────────────┴───────────────┘

    Signals:
        state_changed:  Emitted on any structural edit (Karcytics hooks
                        this to ``HistoryManager`` for undo/redo).
        status_message: Piped to the core status bar.
        results_ready:  Emitted when simulation results are available.
    """

    # ── Karcytics-required signals ────────────────────────────────────
    # state_changed and status_message are provided by PluginBase
    results_ready = Signal(object)

    # Index of the "📚 Methods" tab, the last one in the bar.
    METHODS_TAB = 11
    PLASMID_TAB = SynBioAcademyContext.PLASMID_TAB
    CRISPR_TAB = 3
    DEMO_TAB = 10
    panel_ready = Signal()
    data_ready = Signal()

    def __init__(
        self,
        plugin_id: Any = "synthetic_biology",
        parent: QWidget | None = None,
        context: Any | None = None,
        **kwargs: Any,
    ) -> None:
        actual_parent: QWidget | None
        if isinstance(plugin_id, QWidget):
            actual_parent = plugin_id
            actual_plugin_id = "synthetic_biology"
        else:
            actual_plugin_id = str(plugin_id) if plugin_id else "synthetic_biology"
            actual_parent = parent

        raw_context = context or kwargs.get("context")

        if actual_parent is not None and isinstance(actual_parent, QWidget):
            qt_parent = actual_parent
        else:
            qt_parent = None
            if actual_parent is not None and raw_context is None:
                raw_context = actual_parent

        self.context = raw_context

        super().__init__(actual_plugin_id, qt_parent)
        self.logger = getattr(self, "logger", None) or logger

        # ── State ─────────────────────────────────────────────────────
        self.state = SynBioState()

        # ── Services ──────────────────────────────────────────────────
        self._setup_services()

        # ── Size policy ───────────────────────────────────────────────
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        # ── Build UI ──────────────────────────────────────────────────
        self.setStyleSheet(f"background: {Colors.BG_DARKEST};")
        self._setup_ui()
        self._setup_workspace_persistence()
        self._setup_design_editing()
        self._register_academy_courses()
        self._setup_intro_animations()

    def _setup_services(self) -> None:
        """Initialize and wire all core analysis and UI services."""
        from .composition_root import ServiceFactory

        self._factory = ServiceFactory(self.state, self)
        self._factory.build_all()

    # ── UI Construction ───────────────────────────────────────────────

    def _setup_ui(self) -> None:  # noqa: PLR0915
        """Build the workspace layout with ribbons and central canvas/view."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        from PySide6.QtWidgets import QStackedWidget, QTabBar

        from .canvas import CircuitCanvas
        from .controllers import (
            CircuitSimulationController,
            CRISPRDesignController,
            EmpiricalAnalyticsController,
            PlasmidAssemblyController,
        )
        from .ribbons import (
            BiologicalViewRibbon,
            CatalogueRibbon,
            DesignRibbon,
            PlaceholderRibbon,
            SimulateRibbon,
        )
        from .views.catalogue_view import CatalogueView
        from .views.circuit_simulation_view import CircuitSimulationView
        from .views.crispr_view import CRISPRDesignView
        from .views.demo_showcase_view import DemoShowcaseView
        from .views.empirical_analytics_view import EmpiricalAnalyticsView
        from .views.laboratory_execution_view import LaboratoryExecutionView
        from .views.plasmid_assembly_view import PlasmidAssemblyView
        from .views.properties_view import PropertiesView
        from .views.simulate_view import SimulateView
        from .wizards.demo_tour import DemoTourBar, build_demo_tour_steps
        from .wizards.methods_dialog import MethodsReferencesView

        # ── Controllers & Attached Views ──────────────────────────────
        self._plasmid_controller = PlasmidAssemblyController(self.state)
        self._crispr_controller = CRISPRDesignController(self.state)
        self._circuit_controller = CircuitSimulationController(self.state)
        self._empirical_controller = EmpiricalAnalyticsController(self.state, self)

        self.plasmid_view = PlasmidAssemblyView(
            self.state,
            self._plasmid_controller,
            catalogue=self._factory.get("parts_catalogue"),
        )
        self.crispr_view = CRISPRDesignView(self.state, self._crispr_controller)
        self.circuit_view = CircuitSimulationView(self.state, self._circuit_controller)
        self.empirical_analytics_view = EmpiricalAnalyticsView(
            self.state, self._empirical_controller
        )
        self.lab_execution_view = LaboratoryExecutionView()
        self.demo_showcase_view = DemoShowcaseView(self.state, main_panel=self)
        self.methods_view = MethodsReferencesView(self.state)
        self.plasmid_tab = self.plasmid_view
        self.crispr_tab = self.crispr_view
        self.circuit_tab = self.circuit_view
        self.empirical_analytics_tab = self.empirical_analytics_view
        self.lab_execution_tab = self.lab_execution_view
        self.demo_showcase_tab = self.demo_showcase_view
        self.methods_tab = self.methods_view

        # ── Top Tab Bar ───────────────────────────────────────────────
        self._tab_bar = QTabBar()
        self._tab_bar.setExpanding(False)
        self._tab_bar.setDocumentMode(True)
        # Twelve tabs laid end to end ask for ~1,750 px, and that preferred
        # width propagated all the way up to the window, which then opened wider
        # than the display. Ignored means the layout stops asking for that width:
        # the bar still takes whatever room is going (it holds the stretch slot
        # in the row below) and falls back to its scroll arrows when there is
        # not enough for every tab.
        self._tab_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._tab_bar.setUsesScrollButtons(True)
        self._tab_bar.addTab("🎨 Design")
        self._tab_bar.addTab("🔬 Biological View")
        self._tab_bar.addTab("🧬 Plasmid Assembly")
        self._tab_bar.addTab("✂️ CRISPR Design")
        self._tab_bar.addTab("⚡ Circuit Simulation")
        self._tab_bar.addTab("📊 Empirical Analytics")
        self._tab_bar.addTab("🧫 Laboratory Execution")
        self._tab_bar.addTab("📈 Simulate")
        self._tab_bar.addTab("🔢 Quantitative Data")
        self._tab_bar.addTab("📦 Parts Catalogue")
        self._tab_bar.addTab("🚀 Demo Showcase")
        # Methods is last on purpose: it writes up what the tabs before it ran.
        # It used to be a button beside the tab bar that opened a dialog.
        self._tab_bar.addTab("📚 Methods")
        self._tab_bar.currentChanged.connect(self._on_tab_changed)
        if hasattr(theme_manager, "apply_style"):
            theme_manager.apply_style(
                self._tab_bar,
                """
                QTabBar {
                    background: {BG_DARKEST};
                    border: none;
                    border-bottom: 1px solid {BORDER};
                }
                QTabBar::tab {
                    background: {BG_DARKEST};
                    color: {FG_SECONDARY};
                    padding: 10px 18px;
                    border: none;
                    border-bottom: 2px solid transparent;
                    font-size: 13px;
                    font-weight: 500;
                }
                QTabBar::tab:selected {
                    color: {ACCENT_PRIMARY};
                    border-bottom: 2px solid {ACCENT_PRIMARY};
                    background: {BG_DARKEST};
                    font-weight: 600;
                }
                QTabBar::tab:hover {
                    color: {FG_PRIMARY};
                    background: {BG_MEDIUM};
                }
                """,
            )
        # ── Workspace controls beside the tab bar ─────────────────────
        # Academy and Save sit on the tab row so they are reachable from every
        # tab. (Methods & References used to be here too; it is now the last
        # tab.) The Save button is the SDK's
        # WorkspaceSaveButton: it shows unsaved state and splits into
        # "update" vs "save as new" on its own.
        from karcytics_sdk.plugin.components import WorkspaceSaveButton
        from PySide6.QtWidgets import QHBoxLayout

        tab_row = QWidget(self)
        tab_row_layout = QHBoxLayout(tab_row)
        tab_row_layout.setContentsMargins(0, 0, 8, 0)
        tab_row_layout.setSpacing(6)
        tab_row_layout.addWidget(self._tab_bar, 1)

        # "📂 Open" used to sit here and has been removed: opening a saved
        # workflow is the Hub's job, which lists them under Recent Sessions on
        # the workspace home screen, so this was a second door to one place
        # competing for width with the tabs. `open_workspace()` is untouched
        # and still reachable programmatically.
        #
        # The save button stays. It is not a duplicate of anything the Hub
        # shows: it is the SDK's own plugin-hosted split button, it carries
        # this workspace's unsaved-changes state (`set_dirty`, wired below in
        # `_setup_workspace_persistence`), and its menu already folds "Save As
        # New Workflow" into the same control.
        self._save_button = WorkspaceSaveButton(tab_row)
        self._save_button.save_requested.connect(self.save_workspace_as)
        self._save_button.update_requested.connect(self.save_workspace)

        # Courses are useless if nobody can find them. The SDK's button opens
        # the same catalogue (cards, progress, badges) that the isolated
        # window's Help > Academy action does, so this is an extra door to one
        # place rather than a second entry point to maintain.
        self._btn_academy = AcademyButton(self, tab_row)
        self._btn_academy.setToolTip("Guided courses for this module")

        for control in (self._btn_academy, self._save_button):
            tab_row_layout.addWidget(control)
        layout.addWidget(tab_row)

        # ── Guided demo tour ──────────────────────────────────────────
        # Hidden until the Demo Showcase starts a tour. Sits under the tab bar
        # so the narration stays visible while the tour drives the tabs.
        self._demo_tour_bar = DemoTourBar(build_demo_tour_steps(), self)
        self._demo_tour_bar.setVisible(False)
        self._demo_tour_bar.step_changed.connect(self._on_demo_tour_step)
        layout.addWidget(self._demo_tour_bar)

        # ── Ribbon Stack ──────────────────────────────────────────────
        self._ribbon_stack = QStackedWidget()

        self._design_ribbon = DesignRibbon(self._factory)
        self._bio_ribbon = BiologicalViewRibbon(self._factory)
        self._plasmid_ribbon = PlaceholderRibbon("Plasmid Assembly Ribbon")
        self._crispr_ribbon = PlaceholderRibbon("CRISPR Design Ribbon")
        self._circuit_sim_ribbon = PlaceholderRibbon("Circuit Simulation Ribbon")
        self._empirical_ribbon = PlaceholderRibbon("Empirical Analytics Ribbon")
        self._lab_execution_ribbon = PlaceholderRibbon("Laboratory Execution Ribbon")
        self._sim_ribbon = SimulateRibbon(self._factory)
        self._data_ribbon = PlaceholderRibbon("Quantitative Data Ribbon")
        self._catalogue_ribbon = CatalogueRibbon(self._factory)
        self._demo_ribbon = PlaceholderRibbon("Demo Showcase Ribbon")
        self._methods_ribbon = PlaceholderRibbon("Methods & References")

        self._ribbon_stack.addWidget(self._design_ribbon)
        self._ribbon_stack.addWidget(self._bio_ribbon)
        self._ribbon_stack.addWidget(self._plasmid_ribbon)
        self._ribbon_stack.addWidget(self._crispr_ribbon)
        self._ribbon_stack.addWidget(self._circuit_sim_ribbon)
        self._ribbon_stack.addWidget(self._empirical_ribbon)
        self._ribbon_stack.addWidget(self._lab_execution_ribbon)
        self._ribbon_stack.addWidget(self._sim_ribbon)
        self._ribbon_stack.addWidget(self._data_ribbon)
        self._ribbon_stack.addWidget(self._catalogue_ribbon)
        self._ribbon_stack.addWidget(self._demo_ribbon)
        self._ribbon_stack.addWidget(self._methods_ribbon)
        layout.addWidget(self._ribbon_stack)

        # ── Central Views Stack ───────────────────────────────────────
        self._central_stack = QStackedWidget()

        self._circuit_canvas = CircuitCanvas(state=self.state)
        self._properties_view = PropertiesView(state=self.state)
        self._simulate_view = SimulateView(state=self.state, controller=self._circuit_controller)
        self._catalogue_view = CatalogueView(self._factory.get("parts_catalogue"))

        self._central_stack.addWidget(self._circuit_canvas)
        self._central_stack.addWidget(self._circuit_canvas)
        self._central_stack.addWidget(self.plasmid_view)
        self._central_stack.addWidget(self.crispr_view)
        self._central_stack.addWidget(self.circuit_view)
        self._central_stack.addWidget(self.empirical_analytics_view)
        self._central_stack.addWidget(self.lab_execution_view)
        self._central_stack.addWidget(self._simulate_view)
        self._central_stack.addWidget(self._properties_view)
        self._central_stack.addWidget(self._catalogue_view)
        self._central_stack.addWidget(self.demo_showcase_view)
        self._central_stack.addWidget(self.methods_view)

        layout.addWidget(self._central_stack, 1)

        # Connect design ribbon to local cache and views
        self._design_ribbon.part_fetched.connect(self._on_part_added)

        # Connect biological view ribbon toggles to circuit canvas
        self._bio_ribbon.toggle_seq.toggled.connect(self._circuit_canvas.set_show_sequences)
        self._bio_ribbon.toggle_stubs.toggled.connect(self._circuit_canvas.set_show_stubs)

        # Connect properties view state sync
        if hasattr(self, "state_changed"):
            self._properties_view.state_changed.connect(self.state_changed)

        # Connect simulate ribbon to simulation view
        self._sim_ribbon.run_simulation.connect(self._on_run_simulation)

        # ── Status bar ────────────────────────────────────────────────
        self._status_label = QLabel("Synthetic Biology Module ready.")
        layout.addWidget(self._status_label)

        # ── Theme Sync ────────────────────────────────────────────────
        self._apply_theme_styles()
        theme_manager.theme_changed.connect(self._apply_theme_styles)

    # ── Intro animations ──────────────────────────────────────────────

    def _setup_intro_animations(self) -> None:
        """Arrange the two animations that belong to tabs."""
        self._intro: Any = None
        self._clicked_tab: int | None = None
        self._tab_intros_due = {self.PLASMID_TAB, self.CRISPR_TAB}
        # Only a click plays a tab's animation. Courses and the demo tour also
        # switch tabs, and they point at widgets that have to be visible.
        self._tab_bar.tabBarClicked.connect(self._on_tab_clicked)

    def _on_tab_clicked(self, index: int) -> None:
        self._clicked_tab = index

    def _play_tab_intro(self, index: int) -> None:
        """Play a tab's animation the first time its tab is clicked."""
        clicked, self._clicked_tab = self._clicked_tab == index, None
        if not clicked or index not in self._tab_intros_due:
            return
        self._tab_intros_due.discard(index)

        from .widgets.intro_animations import CrisprIntro, PlasmidIntro

        if index == self.PLASMID_TAB:
            self._play_intro(PlasmidIntro, self.plasmid_view)
        else:
            sequence = self.crispr_view.target_seq_edit.toPlainText()
            self._play_intro(CrisprIntro, self.crispr_view, sequence)

    def play_demo_intro(self) -> None:
        """Assemble the demo's circuit over the demo tab, once it is loaded.

        The circuit it builds is the one now on the Design tab, so that is
        where it lands when it ends or is skipped: the tour moves on to its
        construct step rather than leaving the demo page showing again.
        """
        from .widgets.intro_animations import CircuitIntro

        self._play_intro(
            CircuitIntro,
            self.demo_showcase_view,
            self.state.design_parts,
            self.state.get_simulation_result(),
        )
        if self._intro is not None:
            self._intro.finished.connect(self._land_after_demo_intro)

    def _land_after_demo_intro(self) -> None:
        """Move the tour from the demo page to the construct it just built.

        Only from where the animation left it: a presenter who already moved
        on, or left the tour, keeps their place.
        """
        bar = self._demo_tour_bar
        if bar.isHidden() or bar.current_index != 0:
            return
        if self._tab_bar.currentIndex() != self.DEMO_TAB:
            return
        bar.next_step()

    def _play_intro(self, scene: Any, target: QWidget, *args: Any) -> None:
        from .animation_settings import animations_enabled

        self._stop_intro()
        if not target.isVisible() or not animations_enabled():
            return
        self._intro = scene(target, *args)
        self._intro.finished.connect(self._forget_intro)
        self._intro.play()

    def _stop_intro(self) -> None:
        if self._intro is not None:
            self._intro.finish()

    def _forget_intro(self) -> None:
        self._intro = None

    def populate_preferences(self, dialog: Any) -> None:
        """Add the Animations page to this window's Preferences dialog."""
        from .animation_settings import AnimationPreferencesPage

        inherited = getattr(super(), "populate_preferences", None)
        if callable(inherited):
            inherited(dialog)
        dialog.add_page("Animations", AnimationPreferencesPage(dialog))

    def begin_async_init(self) -> None:
        """Chain Phase 2 async initialization to satisfy the Hub's Ready Gate protocol."""
        self.logger.info("[phase2] begin_async_init: initializing SynBio panel")

        # Asynchronously verify module updates and surface standard notification toast
        if hasattr(self, "check_for_updates"):
            self.check_for_updates(
                repo_url="https://github.com/KalaimaranB/Karcytics-SyntheticBiology",
                display_name="Synthetic Biology",
            )

        def _complete_init() -> None:
            try:
                import shiboken6

                if not shiboken6.isValid(self):
                    return
            except Exception:
                pass
            self._load_deferred_workflow()
            self.logger.info("[phase2] SynBioPanel panel_ready and data_ready emitting")
            self.panel_ready.emit()
            self.data_ready.emit()

        QTimer.singleShot(50, _complete_init)

    def _load_deferred_workflow(self) -> None:
        """Open the workflow the Hub started this module with, if there is one.

        When a saved workflow is opened while the module is closed, the SDK
        leaves it on ``_deferred_workflow_*`` before ``begin_async_init()``
        and expects the panel to pick it up. The ready signals follow whatever
        happens here: the Hub keeps its loading screen up until they arrive.
        """
        payload = getattr(self, "_deferred_workflow_payload", None)
        if payload is None:
            return
        self._deferred_workflow_payload = None
        try:
            self.load_workflow(
                payload,
                filename=getattr(self, "_deferred_workflow_filename", None),
                metadata=getattr(self, "_deferred_workflow_metadata", None),
            )
        except Exception as ex:
            from karcytics_sdk.plugin.dialogs import show_error

            self.logger.exception("The workflow this module was opened with did not load")
            show_error(self, "Cannot open workflow", str(ex))

    def _on_part_added(self, part):
        """Handle a new part fetched from the ribbon.

        The part goes into the shared state first; every view then re-reads it
        from there, so the Design, Properties, Assembly and Simulate tabs all
        show the same construct.
        """
        history = getattr(self, "_design_history", None)
        if history is not None:
            history.sync()
        self.state.add_design_part(part)
        if history is not None:
            history.record(f"Add {part.name}")
        self._refresh_views_from_state()

        # Save to local catalogue and refresh view
        catalogue = self._factory.get("parts_catalogue")
        if catalogue:
            catalogue.add_part(part)
            self._catalogue_view.refresh_table()

        self.state.state_changed()
        if hasattr(self, "state_changed"):
            self.state_changed.emit()

    def _on_run_simulation(self, max_time: int, method: str) -> None:
        """Route simulation run request based on selected method."""
        self._simulate_view.plot_time_series(max_time=max_time, method=method)

    def _on_tab_changed(self, index: int) -> None:
        """Handle main tab changes to update ribbon and central view."""
        self._stop_intro()
        self._ribbon_stack.setCurrentIndex(index)

        # Switch central view based on tab index
        if index in {0, 1}:
            self._central_stack.setCurrentWidget(self._circuit_canvas)
        elif index == 2:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self.plasmid_view)
        elif index == 3:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self.crispr_view)
        elif index == 4:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self.circuit_view)
        elif index == 5:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self.empirical_analytics_view)
        elif index == 6:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self.lab_execution_view)
        elif index == 7:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self._simulate_view)
            if (
                not self._simulate_view.is_circuit_empty()
                and self._simulate_view._last_simulation_result is None
            ):
                self._simulate_view.plot_time_series(max_time=100, method="ode")
        elif index == 8:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self._properties_view)
        elif index == 9:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self._catalogue_view)
        elif index == 10:  # noqa: PLR2004
            self._central_stack.setCurrentWidget(self.demo_showcase_view)
        elif index == self.METHODS_TAB:
            # The log grows as other tabs run analyses, so re-read it each time.
            self.methods_view.refresh()
            self._central_stack.setCurrentWidget(self.methods_view)
        else:
            self._central_stack.setCurrentWidget(self._circuit_canvas)

        self._play_tab_intro(index)

    def _apply_theme_styles(self) -> None:
        """Dynamically refresh all UI colors based on the current theme."""
        global_qss = f"""
            SynBioPanel, QWidget#SynBioPanel {{
                background: {Colors.BG_DARKEST};
                color: {Colors.FG_PRIMARY};
            }}
            QComboBox {{
                background: {Colors.BG_DARK};
                color: {Colors.FG_PRIMARY};
                border: 1px solid {Colors.BORDER};
                border-radius: 4px;
                padding: 4px 8px;
            }}
            QComboBox::drop-down {{
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 20px;
                border-left: none;
            }}
            QComboBox::down-arrow {{
                width: 0;
                height: 0;
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid {Colors.FG_PRIMARY};
                margin-right: 6px;
            }}
            QComboBox::down-arrow:on {{
                border-top: none;
                border-bottom: 5px solid {Colors.FG_PRIMARY};
            }}
            QComboBox QAbstractItemView {{
                background: {Colors.BG_DARKEST};
                color: {Colors.FG_PRIMARY};
                selection-background-color: {Colors.ACCENT_PRIMARY};
                border: 1px solid {Colors.BORDER};
            }}
            QSplitter::handle {{
                background-color: {Colors.BORDER};
            }}
            QSplitter::handle:horizontal {{
                width: 2px;
            }}
            QSplitter::handle:vertical {{
                height: 2px;
            }}
            QSplitter::handle:hover {{
                background-color: {Colors.ACCENT_PRIMARY};
            }}
            QFrame[frameShape="4"], QFrame[frameShape="5"],
            QFrame#HorizontalSeparator, QFrame#VerticalSeparator {{
                background-color: {Colors.BORDER};
                border: none;
            }}
        """
        self.setStyleSheet(global_qss)

        if hasattr(self, "_ribbon_stack"):
            self._ribbon_stack.setStyleSheet(
                f"background: {Colors.BG_DARK}; border-bottom: 1px solid {Colors.BORDER};"
            )

        if hasattr(self, "_status_label"):
            self._status_label.setStyleSheet(
                f"color: {Colors.FG_SECONDARY}; font-size: {Fonts.SIZE_SMALL}px; "
                f"padding: 4px 12px; background: {Colors.BG_DARK}; "
                f"border-top: 1px solid {Colors.BORDER};"
            )

        # Deep recursion for sub-widgets
        for child in self.findChildren(QWidget):
            if hasattr(child, "_apply_theme_styles") and child is not self:
                child._apply_theme_styles()
            elif hasattr(child, "refresh_styles"):
                child.refresh_styles()
            child.update()

    # ── Academy ────────────────────────────────────────────────────────

    def show_tab(self, index: int) -> bool:
        """Switch the workspace to a tab by index. Returns whether it worked.

        Public because an Academy ``ActionStep`` needs it and must not reach
        into ``_tab_bar``. It exists at all because of a real failure: the
        plasmid course opened on whatever tab the learner happened to be on —
        tab 0, Design, by default — where every widget it wanted to spotlight
        belongs to a view that is not the one on screen. The driver resolves a
        target with ``findChildren(QWidget, name)`` and then drops anything
        whose ``isVisible()`` is False, and a widget on a tab that is not
        current is not visible. So the course dimmed the screen and
        highlighted nothing, every step, with no error anywhere.
        """
        if not 0 <= index < self._tab_bar.count():
            logger.warning("Academy asked for tab %s, which does not exist", index)
            return False
        self._tab_bar.setCurrentIndex(index)
        # setCurrentIndex only emits when the index actually changes, and the
        # central stack is switched by that signal — so a course starting on
        # the tab it wants would otherwise leave the stack pointing elsewhere.
        self._on_tab_changed(index)
        return True

    def show_plasmid_tab(self) -> bool:
        """Put the workspace on Plasmid Assembly, where the plasmid course runs."""
        return self.show_tab(SynBioAcademyContext.PLASMID_TAB)

    def academy_context(self) -> SynBioAcademyContext:
        """The read-only snapshot this module's Academy validators inspect.

        Rebuilt on every poll, from public reads only. ``PluginBase`` returns
        ``None`` here by default, which would leave every context-dependent
        validator permanently unsatisfied, so a course that teaches inside the
        primer dialog does not work until this exists.

        Every access is guarded. The driver polls this while a step is on
        screen, and a view part-way through a rebuild must not take the
        overlay down — an empty field only leaves a step unsatisfied, which
        the learner can recover from.
        """
        plasmid = None
        try:
            plasmid = self.state.get_active_plasmid()
        except Exception:
            logger.debug("Academy context: active plasmid unavailable", exc_info=True)

        primer_dialog = PrimerDialogSnapshot()
        reader = getattr(self.plasmid_view, "academy_primer_dialog", None)
        if callable(reader):
            try:
                primer_dialog = reader()
            except Exception:
                logger.debug("Academy context: primer dialog unavailable", exc_info=True)

        notice = ""
        label = getattr(self.plasmid_view, "import_notice", None)
        if label is not None and not label.isHidden():
            notice = label.text()

        viewer = getattr(self.plasmid_view, "seq_display", None)

        return SynBioAcademyContext(
            active_tab_index=self._tab_bar.currentIndex(),
            plasmid_name=getattr(plasmid, "name", "") if plasmid else "",
            plasmid_length_bp=len(getattr(plasmid, "sequence", "")) if plasmid else 0,
            plasmid_feature_count=len(getattr(plasmid, "features", ())) if plasmid else 0,
            plasmid_is_circular=bool(getattr(plasmid, "is_circular", False)),
            sequence_viewer_has_text=bool(viewer is not None and viewer.toPlainText().strip()),
            import_notice_text=notice,
            method_kinds=tuple(entry.get("kind", "") for entry in self.state.methods_log),
            primer_dialog=primer_dialog,
        )

    def _register_academy_courses(self) -> None:
        """Hand this module's courses to the plugin-process Academy manager.

        Registration is per plugin id, and `AcademyCatalogWindow` reads the
        same manager, so a course becomes visible in 🎓 Cyto Academy the
        moment it is registered. Failures are logged and swallowed: a plugin
        whose Academy cannot start must still open as an analysis tool.
        """
        try:
            from karcytics_sdk.plugin.runtime_services import tutorial_manager
        except Exception:
            logger.debug("Academy unavailable in this process; courses not registered")
            return

        plugin_id = os.environ.get("KARCYTICS_PLUGIN_ID", "synthetic_biology")
        registered = {c.id for c in tutorial_manager.get_courses_for_module(plugin_id)}
        for course in ALL_COURSES:
            # The panel can be rebuilt within one process (a workspace
            # reopened), and `register_storyboard` appends without checking,
            # so without this the catalogue grows a duplicate card per rebuild.
            if course.id in registered:
                continue
            try:
                tutorial_manager.register_storyboard(plugin_id, course)
            except Exception:
                logger.warning("Could not register Academy course %s", course.id, exc_info=True)

    # ── State Management (Karcytics interface) ─────────────────────────

    def get_state(self) -> SynBioState:
        """Package the workspace state for the SDK."""
        return self.state

    def set_state(self, state: SynBioState) -> None:  # type: ignore[override]
        """Restore the workspace from an SDK state object."""
        if not state:
            return
        self.state.copy_from(state)
        self._refresh_views_from_state()

    def export_state(self) -> dict:
        """Package the workspace state for serialization."""
        return {
            "synbio_state": self.state.to_dict(),
        }

    def load_state(self, state_dict: dict) -> None:
        """Restore the workspace from a serialized state dict."""
        if not state_dict:
            return
        synbio_data = state_dict.get("synbio_state", {})
        self.state.load_from_dict(synbio_data)
        self._refresh_views_from_state()

    # ── Workspace persistence (save / reopen through the Hub project) ──

    def _project_manager(self) -> Any:
        """The Hub's project manager, or ``None`` when no project is open.

        ``window().project_manager`` is the real ``ProjectManager`` in-process
        and the SDK's ``RemoteProjectManager`` when isolated; both are ``None``
        with no project open, which callers treat as a normal case.
        """
        window = self.window()
        if window is None or window is self:
            return None
        return getattr(window, "project_manager", None)

    def _setup_workspace_persistence(self) -> None:
        from .workspace_persistence import WorkspacePersistence

        self._persistence = WorkspacePersistence(
            self.state, self.plugin_id, self._project_manager, self
        )
        self._persistence.dirty_changed.connect(self._save_button.set_dirty)
        self._save_button.set_dirty(False)
        self._save_button.set_workflow_active(False)

        # Unsaved-changes tracking by content hash, so every way the state can
        # change is caught without each mutation site flagging itself.
        self._dirty_timer = QTimer(self)
        self._dirty_timer.setInterval(1000)
        self._dirty_timer.timeout.connect(self._persistence.check_dirty)
        self._dirty_timer.start()

        # The SDK's shared autosave loop. "Unsaved changes" is reported False
        # with no project open: there is nowhere to save to, so the loop should
        # neither try nor nag.
        self.setup_workflow_autosave(
            has_saved_once=lambda: self._persistence.filename is not None,
            save=self._persistence.quiet_save,
            has_unsaved_changes=lambda: (
                self._persistence.has_project() and self._persistence.is_dirty()
            ),
        )

    def prepare_for_replacement(self, action: str) -> bool:
        """Confirm, then unlink from the current workflow, before the whole
        workspace is replaced (e.g. by loading the demo).

        Returns False if the user declines. Unlinking matters as much as
        asking: a workspace opened from workflow X and then replaced must not
        have its next Save overwrite X with unrelated content.
        """
        from karcytics_sdk.plugin.dialogs import ask_yes_no

        self._persistence.check_dirty()
        if self._persistence.is_dirty() and not ask_yes_no(
            self,
            title="Replace the current workspace?",
            message=(
                f"{action} will replace the current workspace, which has unsaved changes. Continue?"
            ),
        ):
            return False
        self._persistence.filename = None
        self._persistence.metadata = {}
        self._save_button.set_workflow_active(False)
        return True

    def _notify_saved(self, filename: str) -> None:
        self._save_button.set_workflow_active(True)
        controller = getattr(self, "_workflow_autosave_controller", None)
        if controller is not None:
            controller.notify_saved()
        name = self._persistence.metadata.get("name") or filename
        if hasattr(self, "_status_label"):
            self._status_label.setText(f"💾 Saved workflow “{name}” ({filename}).")

    def save_workspace_as(self) -> str | None:
        """Ask for a name and save the workspace as a new workflow."""
        from karcytics_sdk.plugin.dialogs import SaveWorkflowDialog, show_error, show_warning
        from karcytics_sdk.plugin.toast import show_toast

        if not self._persistence.has_project():
            show_warning(
                self,
                title="No project open",
                message=(
                    "Open or create a project in the Karcytics Hub to save this "
                    "workspace as a workflow."
                ),
            )
            return None

        dialog = SaveWorkflowDialog(self)
        if not dialog.exec():
            return None
        try:
            filename = self._persistence.save(metadata=dialog.get_metadata(), filename=None)
        except Exception as ex:
            show_error(self, "Save failed", f"The workspace could not be saved:\n{ex}")
            return None
        self._notify_saved(filename)
        show_toast(f"Workspace saved as {filename}")
        return filename

    def save_workspace(self) -> str | None:
        """Save over the current workflow, or ask for a name if there isn't one."""
        from karcytics_sdk.plugin.dialogs import show_error
        from karcytics_sdk.plugin.toast import show_toast

        if self._persistence.filename is None:
            return self.save_workspace_as()
        try:
            filename = self._persistence.save()
        except Exception as ex:
            show_error(self, "Save failed", f"The workspace could not be saved:\n{ex}")
            return None
        self._notify_saved(filename)
        show_toast("Workspace saved")
        return filename

    def save_demo_workspace(self) -> str | None:
        """Save the demo under a fixed name, without dialogs, for the guided tour.

        A fixed filename means re-running the tour overwrites the demo workflow
        instead of piling up copies. Returns ``None`` (and says why) when there
        is no project to save into.
        """
        from karcytics_sdk.plugin.toast import show_toast

        if not self._persistence.has_project():
            show_toast(
                "No Karcytics project is open, so the demo was not saved. Open a "
                "project in the Hub to try save and reopen."
            )
            return None
        try:
            filename = self._persistence.save(
                metadata={
                    "name": "BIOL341 demo — repressilator",
                    "description": (
                        "Three-gene repressilator strand from the Demo Showcase, with its "
                        "simulations and methods log."
                    ),
                    "tags": ["demo", "biol341", "repressilator"],
                },
                filename="biol341_demo_repressilator.json",
            )
        except Exception as ex:
            show_toast(f"The demo could not be saved: {ex}")
            return None
        self._notify_saved(filename)
        show_toast(f"Saved to the project as {filename}")
        return filename

    def open_workspace(self) -> None:
        """Pick one of this module's saved workflows and open it."""
        from karcytics_sdk.plugin.dialogs import ask_yes_no, show_error, show_info, show_warning
        from PySide6.QtWidgets import QInputDialog

        if not self._persistence.has_project():
            show_warning(
                self,
                title="No project open",
                message="Open a project in the Karcytics Hub to see its saved workflows.",
            )
            return

        try:
            workflows = self._persistence.list_workflows()
        except Exception as ex:
            show_error(self, "Open failed", f"Could not list workflows:\n{ex}")
            return
        if not workflows:
            show_info(
                self, "No saved workflows", "This project has no Synthetic Biology workflows yet."
            )
            return

        labels = []
        for wf in workflows:
            stamp = str(wf.get("timestamp", ""))[:16].replace("T", " ")
            labels.append(f"{wf.get('name') or wf.get('filename')}  —  {stamp}")
        choice, ok = QInputDialog.getItem(
            self, "Open workflow", "Saved Synthetic Biology workflows:", labels, 0, False
        )
        if not ok:
            return
        chosen = workflows[labels.index(choice)]

        if self._persistence.is_dirty() and not ask_yes_no(
            self,
            title="Discard unsaved changes?",
            message="This workspace has unsaved changes. Open the workflow anyway?",
        ):
            return

        filename = str(chosen.get("filename"))
        try:
            payload = self._persistence.fetch_payload(filename)
        except Exception as ex:
            show_error(self, "Open failed", f"Could not read {filename}:\n{ex}")
            return
        self.load_workflow(payload, filename=filename, metadata=chosen)

    def load_workflow(
        self,
        payload: dict,
        filename: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Restore a saved workflow — the hook the Hub calls.

        The Hub's workflow dashboard delivers a saved workflow by calling
        ``panel.load_workflow(payload, filename=..., metadata=...)``, directly
        when in-process and through the SDK daemon's ``inject_workflow`` RPC
        when isolated. This panel had no such method, so opening a Synthetic
        Biology workflow from the Hub silently did nothing.
        """
        from karcytics_sdk.plugin.dialogs import show_error

        from .workspace_persistence import UnsupportedWorkflowError

        try:
            self._persistence.apply_payload(payload, filename=filename, metadata=metadata)
        except UnsupportedWorkflowError as ex:
            show_error(self, "Cannot open workflow", str(ex))
            return

        self._refresh_views_from_state()
        self._restore_results_from_state()
        self._save_button.set_workflow_active(filename is not None)
        self._save_button.set_dirty(False)

        name = (metadata or {}).get("name") or filename or "workflow"
        if hasattr(self, "_status_label"):
            self._status_label.setText(f"📂 Opened “{name}”.")

    def _restore_results_from_state(self) -> None:
        """Redraw saved results that the views do not re-read on their own.

        ``reload_from_state`` restores designs, but the Circuit Simulation plot
        and the CRISPR table are drawn from results the views were handed, not
        from the state — so without this a reopened workspace has its circuit
        back and its plots blank.
        """
        result = self.state.get_simulation_result()
        if result is not None and getattr(result, "time_points", None):
            try:
                self.circuit_view.render_simulation_results(result, announce=False)
            except Exception as ex:
                self.logger.warning(f"Could not redraw the saved simulation: {ex}")

        candidates = self.state.get_grna_candidates()
        if candidates:
            try:
                self.crispr_view.render_grna_results(candidates, announce=False)
            except Exception as ex:
                self.logger.warning(f"Could not redraw the saved guide RNAs: {ex}")

    # ── Methods & References ──────────────────────────────────────────

    def show_methods_tab(self) -> bool:
        """Switch to the Methods tab, freshly re-read from the methods log."""
        return self.show_tab(self.METHODS_TAB)

    # ── Guided demo tour ──────────────────────────────────────────────

    def start_demo_tour(self) -> None:
        """Show the tour bar at step one and navigate to that step."""
        self._demo_tour_bar.start()

    def _on_demo_tour_step(self, index: int) -> None:
        """Navigate to a tour step: switch the tab, then run its action.

        The action runs after the tab switch so whatever it triggers renders on
        a tab the audience is already looking at. Failures are logged and
        swallowed: a tour that stops dead mid-presentation is worse than one
        that skips a simulation.
        """
        step = self._demo_tour_bar.current_step
        if step is None:
            return

        if 0 <= step.tab_index < self._tab_bar.count():
            self._tab_bar.setCurrentIndex(step.tab_index)

        if step.action is not None:
            try:
                step.action(self)
            except Exception as ex:
                self.logger.warning(f"Demo tour step {index + 1} action failed: {ex}")

    def _refresh_views_from_state(self) -> None:
        """Re-read the shared state into every view after a session restore.

        ``self.state`` is mutated in place rather than rebound, so the
        controllers and views still point at the right object; they just need
        to be told the contents changed.
        """
        for view_attr in (
            "_circuit_canvas",
            "_properties_view",
            "_simulate_view",
            "plasmid_view",
            "crispr_view",
            "circuit_view",
        ):
            view = getattr(self, view_attr, None)
            if view is not None and hasattr(view, "reload_from_state"):
                try:
                    view.reload_from_state()
                except Exception as ex:
                    self.logger.warning(f"Error refreshing {view_attr} from state: {ex}")

        # A strand replaced from outside (a workflow, the demo) starts a new
        # history; the edits below record their own step before refreshing.
        history = getattr(self, "_design_history", None)
        if history is not None:
            history.sync()
            self._update_design_actions()

    # ── Design editing: undo, delete part, reset ─────────────────────

    def _setup_design_editing(self) -> None:
        """Undo, Delete Part and Reset on the Design and Biological View ribbons."""
        from .design_history import DesignHistory

        self._design_history = DesignHistory(self.state, self._apply_design_snapshot, self)
        self._design_history.changed.connect(self._on_design_history_changed)

        for buttons in self._design_edit_buttons():
            buttons.undo_clicked.connect(self.undo)
            buttons.delete_clicked.connect(self._delete_selected_part)
            buttons.reset_clicked.connect(self.reset_design)

        canvas = self._circuit_canvas
        canvas.selection_changed.connect(lambda _index: self._update_design_actions())
        canvas.delete_requested.connect(self.delete_design_part)
        self._update_design_actions()

    def _design_edit_buttons(self) -> list[Any]:
        return [self._design_ribbon.edit_buttons, self._bio_ribbon.edit_buttons]

    def _update_design_actions(self) -> None:
        history = self._design_history
        selected = self._circuit_canvas.selected_part
        for buttons in self._design_edit_buttons():
            buttons.update(
                can_undo=history.can_undo(),
                undo_label=history.undo_label(),
                selected_name=None if selected is None else selected.name,
                has_parts=bool(self.state.data.parts),
            )

    def _on_design_history_changed(self) -> None:
        self._update_design_actions()
        # Keeps Edit → Undo/Redo in the module window's menu in step.
        signal = getattr(getattr(self, "signals", None), "undo_state_changed", None)
        if signal is not None:
            signal.emit()

    def _delete_selected_part(self) -> None:
        index = self._circuit_canvas.selected_index
        if index >= 0:
            self.delete_design_part(index)

    def delete_design_part(self, index: int) -> bool:
        """Remove the part at ``index`` from the strand. Undo puts it back."""
        parts = self.state.design_parts
        if not 0 <= index < len(parts):
            return False
        self._design_history.sync()
        removed = parts.pop(index)
        self._replace_design(parts, f"Delete {removed.name}")
        self._set_status(f"🗑 Removed {removed.name} from the design.")
        return True

    def reset_design(self) -> bool:
        """Clear the whole strand and the circuit compiled from it. Undo restores it."""
        if not self.state.data.parts and not self.state.data.circuit_nodes:
            return False
        self._design_history.sync()
        self._replace_design([], "Reset Design")
        self._set_status("⟲ Design reset. Undo brings the parts back.")
        return True

    def _replace_design(self, parts: list[Any], label: str) -> None:
        """Put ``parts`` on the strand as one undoable step named ``label``."""
        from ..analysis.simulation.topology import circuit_from_parts

        self.state.design_parts = parts
        if not parts:
            self.state.set_circuit_components([])
            self.state.set_circuit_edges([])
        elif self.state.data.circuit_nodes:
            # A stored circuit (the demo's) would otherwise outrank the strand
            # in Circuit Simulation and keep simulating the deleted part.
            components, edges = circuit_from_parts(parts)
            self.state.set_circuit_components(components)
            self.state.set_circuit_edges(edges)
        self._design_history.record(label)
        self._after_design_change()

    def _apply_design_snapshot(self, snapshot: dict[str, Any]) -> None:
        """Restore the strand and compiled circuit an undo or redo stepped to."""
        data = self.state.data
        data.parts = snapshot["parts"]
        data.circuit_nodes = snapshot["circuit_nodes"]
        data.circuit_edges = snapshot["circuit_edges"]
        self._after_design_change()

    def _after_design_change(self) -> None:
        self._refresh_views_from_state()
        self.state.state_changed()
        if hasattr(self, "state_changed"):
            self.state_changed.emit()

    def _set_status(self, text: str) -> None:
        label = getattr(self, "_status_label", None)
        if label is not None:
            label.setText(text)

    # Edit → Undo/Redo in the module window, and Cmd+Z, act on the design.

    def undo(self) -> bool:
        """Step the design back one edit."""
        label = self._design_history.undo_label()
        if not self._design_history.undo():
            return False
        self._set_status(f"↶ Undid {label}.")
        return True

    def redo(self) -> bool:
        """Re-apply the design edit last undone."""
        label = self._design_history.redo_label()
        if not self._design_history.redo():
            return False
        self._set_status(f"↷ Redid {label}.")
        return True

    def can_undo(self) -> bool:
        return self._design_history.can_undo()

    def can_redo(self) -> bool:
        return self._design_history.can_redo()

    def undo_text(self) -> str:
        label = self._design_history.undo_label()
        return f"Undo {label}" if label else "Undo"

    def redo_text(self) -> str:
        label = self._design_history.redo_label()
        return f"Redo {label}" if label else "Redo"

    # ── Resource Lifecycle ────────────────────────────────────────────

    def cleanup(self) -> None:
        """Resource cleanup on plugin close."""
        self.logger.info("Cleaning up Synthetic Biology workspace...")
        self._stop_intro()

        # 1. Teardown views with background workers
        for view_attr in (
            "empirical_analytics_view",
            "lab_execution_view",
            "_simulate_view",
            "crispr_view",
            "plasmid_view",
            "circuit_view",
        ):
            view = getattr(self, view_attr, None)
            if view is not None and hasattr(view, "teardown"):
                try:
                    view.teardown()
                except Exception as ex:
                    self.logger.warning(f"Error during {view_attr} teardown: {ex}")

        # 2. Teardown controllers managing QThread instances
        for ctrl_attr in (
            "_crispr_controller",
            "_circuit_controller",
            "_plasmid_controller",
            "_empirical_controller",
        ):
            ctrl = getattr(self, ctrl_attr, None)
            if ctrl is not None and hasattr(ctrl, "teardown"):
                try:
                    ctrl.teardown()
                except Exception as ex:
                    self.logger.warning(f"Error during {ctrl_attr} teardown: {ex}")

        try:
            super().cleanup()
        except Exception as ex:
            self.logger.warning(f"Error during super().cleanup(): {ex}")

    def closeEvent(self, event) -> None:
        """Perform graceful resource teardown and allow Qt window destruction."""
        self.logger.info("SynBioPanel closeEvent triggered: shutting down background threads.")
        try:
            self.cleanup()
        except Exception as ex:
            self.logger.warning(f"Error during closeEvent cleanup: {ex}")

        event.accept()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.logger.info(f"SynBioPanel resized: {self.width()}x{self.height()}")
