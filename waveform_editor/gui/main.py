import asyncio
import logging

import imas
import panel as pn
import param

from waveform_editor.configuration import WaveformConfiguration
from waveform_editor.gui.dict_editor import DictEditor
from waveform_editor.gui.editor import WaveformEditor
from waveform_editor.gui.io.manager import IOManager
from waveform_editor.gui.plotter_edit import PlotterEdit
from waveform_editor.gui.plotter_view import PlotterView
from waveform_editor.gui.selector.confirm_modal import ConfirmModal
from waveform_editor.gui.selector.rename_modal import RenameModal
from waveform_editor.gui.selector.selector import WaveformSelector
from waveform_editor.gui.shape_editor.shape_editor import ShapeEditor
from waveform_editor.gui.util import STYLES
from waveform_editor.gui.waveform_content import (
    PLASMA_EDITOR_PAGE,
    WAVEFORM_EDITOR_PAGE,
    WaveformContent,
)
from waveform_editor.util import LATEST_DD_VERSION, State

logger = logging.getLogger(__name__)


def exception_handler(ex):
    logger.error("Error", exc_info=ex)
    pn.state.notifications.error(f"{ex}", duration=20000)


# Note: these extension() calls take a couple of seconds
# Please avoid importing this module unless actually starting the GUI
pn.extension(
    "modal",
    "codeeditor",
    "tabulator",
    "terminal",
    "katex",
    notifications=True,
    exception_handler=exception_handler,
)
# Without this, a stretching child silently widens its parent, which stretches the
# shape editor's plot
pn.config.respect_explicit_sizing = True
pn.config.design = pn.theme.Native


class WaveformEditorGui(param.Parameterized):
    VIEW_WAVEFORMS_TAB = 0
    EDIT_WAVEFORMS_TAB = 1

    EXIT_MESSAGE = (
        "# **⚠️ Warning**  \nClosing the waveform editor will shut down its server. "
        "Any unsaved changes will be lost."
        "   \n\n**Are you sure you want to continue?**"
    )
    DISCARD_CHANGES_MESSAGE = (
        "# **⚠️ Warning**  \nYou did not create a valid waveform. "
        "Leaving now will discard any changes you made to this waveform."
        "   \n\n**Are you sure you want to continue?**"
    )
    # Browsers honour window.close() only for script-opened tabs or tabs with a single
    # history entry, so fall back to a message when the tab is still open.
    CLOSE_TAB_JS = """
    window.close();
    setTimeout(() => {
        document.body.innerHTML = "<p style='margin: 2em; font-family: sans-serif'>"
            + "The waveform editor has been closed. You can close this tab.</p>";
    }, 500);
    """

    def __init__(self):
        """Initialize the Waveform Editor Panel App"""
        super().__init__()
        self._skip_editor_change_check = State()

        self.config = WaveformConfiguration()

        # Side bar
        self.confirm_modal = ConfirmModal()
        self.rename_modal = RenameModal()
        self.io_manager = IOManager(self)
        self.selector = WaveformSelector(self)
        self.selector.param.watch(self.on_selection_change, "selection")

        # Main views: view and edit tabs
        self.editor = WaveformEditor(self.config)
        self.plotter_view = PlotterView()
        self.plotter_edit = PlotterEdit(self.editor)
        globals_editor = pn.Param(
            self.config.globals.param,
            show_name=False,
            widgets={
                "machine_description": {
                    "widget_type": DictEditor,
                    "key_options": imas.IDSFactory(LATEST_DD_VERSION).ids_names(),
                    "names": ("IDS", "URI"),
                }
            },
        )
        self.shape_editor = ShapeEditor(self)
        self.tabs = pn.Tabs(
            ("View Waveforms", self.plotter_view),
            ("Edit Waveforms", pn.Row(self.editor, self.plotter_edit)),
            ("Edit Global Properties", globals_editor),
            dynamic=True,
        )
        self.tabs.param.watch(self.on_tab_change, "active")

        # Page navigation buttons in the header
        self.nav = pn.widgets.RadioButtonGroup(
            name="Page",
            value=WAVEFORM_EDITOR_PAGE,
            options=[WAVEFORM_EDITOR_PAGE, PLASMA_EDITOR_PAGE],
            button_type="light",
            button_style="outline",
        )
        self.nav.param.watch(self._on_nav, "value")
        self.exit_button = pn.widgets.Button(
            name="Exit",
            icon="logout",
            button_type="danger",
            description="Close the application",
            margin=(0, 20, 2, 10),
            on_click=self.exit,
        )
        self.exit_button.jscallback(disabled=self.CLOSE_TAB_JS)

        # Set multiselect property of the selector based on the active tab:
        allow_multiselect = self.tabs.param.active.rx() == self.VIEW_WAVEFORMS_TAB
        self.selector.multiselect = allow_multiselect

        main_content = WaveformContent(
            self.nav,
            self.io_manager,
            self.selector,
            self.tabs,
            self.shape_editor,
        )

        self.main_column = pn.Column(
            self.confirm_modal,
            self.rename_modal,
            main_content,
            sizing_mode="stretch_both",
        )

        # Combined UI:
        self.template = pn.template.FastListTemplate(
            header=[self.nav, pn.HSpacer(), self.exit_button],
            main=[self.main_column],
            raw_css=STYLES,
            busy_indicator=None,
            theme_toggle=False,
        )

    async def _on_nav(self, event):
        """Run NICE inverse using the default shape when the shape editor tab is opened
        with no result."""
        editor = self.shape_editor
        if event.new == PLASMA_EDITOR_PAGE and editor.communicator.equilibrium is None:
            await editor.run_machine_default()

    def exit(self, event=None):
        """Close the editor, after asking the user to confirm."""
        self.confirm_modal.show(self.EXIT_MESSAGE, on_confirm=self._shutdown)

    def _shutdown(self):
        """Stop NICE and the Panel server, so the process running the GUI exits."""
        self.exit_button.disabled = True  # Runs CLOSE_TAB_JS in the browser
        pn.state.execute(self._stop_servers)

    async def _stop_servers(self):
        await self.shape_editor.stop_nice()
        await asyncio.sleep(0.5)  # Let the change reach the browser first
        if pn.state._servers:
            pn.state.kill_all_servers()
        else:  # `panel serve` registers no server: stop its loop instead
            asyncio.get_running_loop().stop()

    def _confirm_or_update(self, leaving_editor):
        """Show discard-changes confirmation if needed, otherwise update selection.

        leaving_editor: True when the user is navigating away from the waveform editor.
        """
        if leaving_editor and self.editor.has_changed:
            self.confirm_modal.show(
                self.DISCARD_CHANGES_MESSAGE,
                on_confirm=self.update_selection,
                on_cancel=self.revert_to_editor,
            )
        else:
            self.update_selection()

    def on_selection_change(self, _):
        """Respond to a changed waveform selection"""
        if self._skip_editor_change_check:
            return  # ignore this event when we revert to the editor
        # Check if current waveform is being removed. The user already confirmed
        # they want to remove the waveform, so we don't ask again:
        self._confirm_or_update(
            self.tabs.active == self.EDIT_WAVEFORMS_TAB
            and not self.selector.is_removing_waveform
        )

    def on_tab_change(self, event):
        """Respond to a tab change"""
        if self._skip_editor_change_check:
            return  # ignore this event when we revert to the editor
        self._confirm_or_update(event.old == self.EDIT_WAVEFORMS_TAB)

    def update_selection(self):
        """Reflect updated selection in other components"""
        selection = self.selector.selection
        if self.tabs.active == self.EDIT_WAVEFORMS_TAB:
            self.editor.set_waveform(None if not selection else selection[0])
            self.plotter_view.plotted_waveforms = {}
        elif self.tabs.active == self.VIEW_WAVEFORMS_TAB:
            self.editor.set_waveform(None)
            waveform_map = {name: self.config[name] for name in selection}
            self.plotter_view.plotted_waveforms = waveform_map

    def revert_to_editor(self):
        """Revert to the editor without changing its contents"""
        with self._skip_editor_change_check:  # Disable watchers for tab and selection
            self.tabs.active = self.EDIT_WAVEFORMS_TAB
            self.selector.set_selection([self.editor.waveform.name])

    def load_yaml_from_file(self, path):
        """Load waveform configuration from a YAML file.

        Args:
            path: Path object pointing to the YAML file.
        """
        with open(path) as file:
            yaml_content = file.read()

        self.load_yaml(yaml_content)
        self.io_manager.open_file = path

    def load_yaml(self, yaml_content):
        """Load waveform configuration from YAML string.

        Args:
            yaml_content: YAML string to load.
        """
        self.config.load_yaml(yaml_content)
        if self.config.load_error:
            raise RuntimeError(
                "YAML could not be loaded:<br>"
                + self.config.load_error.replace("\n", "<br>")
            )
        with self._skip_editor_change_check:
            self.tabs.active = self.VIEW_WAVEFORMS_TAB
        self.plotter_view.plotted_waveforms = {}
        self.selector.refresh()

    def __panel__(self):
        return self.template

    def serve(self):
        """Serve the Panel app"""
        return self.template.servable()


# Allow serving with `panel serve waveform_editor/gui/main.py`
if "bokeh" in __name__:
    WaveformEditorGui().serve()
