import imas
import numpy as np
import panel as pn
import param
from panel.viewable import Viewer

from waveform_editor.gui.shape_editor.shape_params import (
    MACHINE_SHAPES,
    PlasmaShapeParams,
)
from waveform_editor.gui.util import CARD_CSS, HR, EquilibriumInput
from waveform_editor.settings import DisplaySettings, NiceSettings, settings
from waveform_editor.shape_editor.plasma_shape_calc import compute_outline_from_params

# The title of the card, which opens and closes it
TITLE_CSS = """
:host .bk-btn {
    display: flex; align-items: center; gap: 4px; width: 100%; padding: 0;
    font-weight: bold; text-align: left; overflow-wrap: anywhere;
    background: none !important; border: none; box-shadow: none;
}
"""


class ReferenceShape(Viewer):
    """The shape the target shape starts from, chosen from a source and previewed on
    the plot before it is set."""

    SOURCE_NONE = "Choose a reference…"
    SOURCE_DEFAULT = "Machine default"
    SOURCE_IDS = "Equilibrium IDS"
    SOURCE_RESULT = "NICE result"
    source = param.Selector(
        default=SOURCE_NONE,
        objects=[SOURCE_NONE, SOURCE_DEFAULT, SOURCE_IDS, SOURCE_RESULT],
    )
    input_outline = param.ClassSelector(
        class_=EquilibriumInput, default=EquilibriumInput()
    )
    last_result = param.Parameter(
        default=None, precedence=-1, doc="The converged equilibrium of the last run."
    )
    preview = param.Parameter(
        default=None, precedence=-1, doc="The equilibrium IDS loaded, before it is set."
    )
    display_settings = param.ClassSelector(class_=DisplaySettings, precedence=-1)
    is_target = param.Boolean(
        precedence=-1, doc="Whether the target shape is the reference itself."
    )
    is_open = param.Boolean(
        default=True, precedence=-1, doc="Whether the inputs to set one are shown."
    )
    origin = param.String(precedence=-1, doc="Where the reference is from.")
    shape_params = param.ClassSelector(class_=PlasmaShapeParams)
    nice_settings = param.ClassSelector(class_=NiceSettings)

    def __init__(self, on_set, **params):
        """
        Args:
            on_set: Called when the reference shape of the chosen source is set.
        """
        super().__init__(
            nice_settings=settings.nice, display_settings=settings.display, **params
        )
        self._on_set = on_set
        # The outline set, its x-points if known, and whether it is of an equilibrium
        self.r = self.z = None
        self.x_points = []
        self.of_equilibrium = False
        self.input_outline.param.watch(self._load_preview, "load")
        self._source_select = pn.widgets.Select.from_param(
            self.param.source,
            name="",
            # SOURCE_NONE is only shown while no source is chosen
            stylesheets=["option:first-child { display: none; }"],
            margin=(0, 10, 8, 0),
        )
        self.nice_settings.param.watch(self._update_sources, "machine_preset")
        self.param.watch(self._update_sources, "last_result")
        self._update_sources()

    @property
    def is_choosing(self):
        """Whether a source is being chosen, before its reference shape is set."""
        return self.source != self.SOURCE_NONE

    @property
    def candidate_outline(self):
        """The (r, z) of the reference shape of the chosen source, None if no source
        is chosen or it has no shape yet, such as an equilibrium IDS not loaded."""
        if self.source == self.SOURCE_DEFAULT:
            shape = MACHINE_SHAPES[self.nice_settings.machine_preset]
            return compute_outline_from_params(
                **{
                    **{name: value for name, (value, _) in shape.items()},
                    # A single null, as the parameterisation starts from
                    "rx_upper": None,
                    "zx_upper": None,
                    "n_desired_bnd_points": self.shape_params.n_desired_bnd_points,
                }
            )
        if (equilibrium := self._source_equilibrium) is None:
            return None
        outline = equilibrium.time_slice[0].boundary.outline
        return outline.r, outline.z

    @property
    def _source_equilibrium(self):
        """The equilibrium IDS of the chosen source, None if it has none (yet)."""
        sources = {self.SOURCE_RESULT: self.last_result, self.SOURCE_IDS: self.preview}
        return sources.get(self.source)

    def _update_sources(self, event=None):
        """Disable the sources there is nothing to take the reference from."""
        unavailable = []
        if self.nice_settings.machine_preset not in MACHINE_SHAPES:
            unavailable.append(self.SOURCE_DEFAULT)
        if self.last_result is None:
            unavailable.append(self.SOURCE_RESULT)
        if self.source in unavailable:
            self.source = self.SOURCE_NONE
        self._source_select.disabled_options = unavailable

    def set(self, event=None):
        """Set the reference shape of the chosen source."""
        r, z = self.candidate_outline
        if len(r) < 3:
            pn.state.notifications.error("The equilibrium has no boundary outline")
            return
        equilibrium = self._source_equilibrium
        self.x_points = []
        if equilibrium is not None:
            nodes = equilibrium.time_slice[0].contour_tree.node
            # The primary x-point is node 1, see the Data Dictionary, and another one
            # on the boundary makes a double null
            self.x_points = [
                (float(node.r), float(node.z))
                for i, node in enumerate(nodes)
                if node.critical_type == 1
                and (i == 1 or np.hypot(r - node.r, z - node.z).min() < 0.01)
            ][:2]
        self.r, self.z = list(r), list(z)
        self.of_equilibrium = equilibrium is not None
        self.origin = {
            self.SOURCE_DEFAULT: f"{self.nice_settings.machine_preset} default",
            self.SOURCE_RESULT: "NICE result",
            self.SOURCE_IDS: (
                f"{self.input_outline.uri} (occurrence {self.input_outline.occurrence})"
                f" at t = {self.input_outline.time:g} s"
            ),
        }[self.source]
        self._on_set()
        self.is_open = False

    def clear(self):
        """Have no reference shape, for one to be chosen first."""
        self.r = self.z = None
        self.x_points = []
        self.param.update(origin="", source=self.SOURCE_NONE, is_open=True)

    @param.depends("is_open", watch=True)
    def _on_close(self):
        """Closing cancels the choice of another reference shape."""
        if not self.is_open:
            self.source = self.SOURCE_NONE

    @param.depends("source", watch=True)
    def _on_source(self):
        """The loaded equilibrium IDS is only drawn, as the reference, while it can be
        set."""
        if self.source == self.SOURCE_IDS:
            self.display_settings.show_reference_shape = True
            if self.input_outline.times:  # an IDS entered before, loaded again
                self._load_preview()
        else:
            self.preview = None

    def _load_preview(self, event=None):
        """Load the entered equilibrium IDS, to see it on the plot before it is set."""
        try:
            with imas.DBEntry(self.input_outline.uri, "r") as entry:
                self.preview = entry.get_slice(
                    "equilibrium",
                    self.input_outline.time,
                    imas.ids_defs.CLOSEST_INTERP,
                    self.input_outline.occurrence,
                )
        except Exception as e:
            self.preview = None
            pn.state.notifications.error(
                f"Could not load the equilibrium from {self.input_outline.uri}: {e}"
            )

    def show_input(self, **params):
        """The checkbox to show the reference shape."""
        # A loaded equilibrium IDS is always shown, and the target shape hides the
        # reference when it is the reference itself
        is_ids = self.param.source.rx() == self.SOURCE_IDS
        return pn.widgets.Checkbox.from_param(
            self.display_settings.param.show_reference_shape,
            disabled=self.param.is_target.rx() | is_ids,
            **params,
        )

    def __panel__(self):
        is_open = self.param.is_open.rx()
        return pn.Column(
            pn.Row(
                pn.widgets.Button(
                    name=self.param.origin.rx().rx.pipe(
                        lambda origin: (
                            f"Reference shape: {origin}"
                            if origin
                            else "Reference shape"
                        )
                    ),
                    icon=is_open.rx.where("chevron-down", "chevron-right"),
                    button_type="light",
                    stylesheets=[TITLE_CSS],
                    on_click=lambda event: self.param.update(is_open=not self.is_open),
                    sizing_mode="stretch_width",
                    align="center",
                    margin=0,
                ),
                self.show_input(align="center", margin=(0, 0, 0, 10)),
                sizing_mode="stretch_width",
                margin=0,
            ),
            pn.Column(
                pn.pane.HTML(
                    HR,
                    sizing_mode="stretch_width",
                    margin=0,
                ),
                self._source_select,
                pn.Column(
                    self.input_outline,
                    visible=self.param.source.rx() == self.SOURCE_IDS,
                    sizing_mode="stretch_width",
                    margin=0,
                ),
                pn.widgets.Button(
                    name="Set reference shape",
                    button_type="primary",
                    # Until there is a reference shape to set
                    disabled=pn.bind(
                        lambda source, preview: (
                            source == self.SOURCE_NONE
                            or (source == self.SOURCE_IDS and preview is None)
                        ),
                        self.param.source,
                        self.param.preview,
                    ),
                    margin=0,
                    on_click=self.set,
                ),
                visible=is_open,
                sizing_mode="stretch_width",
                margin=0,
            ),
            css_classes=["property-card"],
            stylesheets=[CARD_CSS],
            sizing_mode="stretch_width",
            margin=(0, 0, 12, 0),
        )
