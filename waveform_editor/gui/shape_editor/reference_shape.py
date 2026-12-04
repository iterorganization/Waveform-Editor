import imas
import panel as pn
import param
from imas.ids_toplevel import IDSToplevel
from panel.viewable import Viewer

from waveform_editor.gui.shape_editor.shape_params import (
    MACHINE_SHAPES,
    PlasmaShapeParams,
)
from waveform_editor.gui.util import EquilibriumInput, card
from waveform_editor.settings import DisplaySettings, NiceSettings, settings
from waveform_editor.shape_editor.shape import Shape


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
        doc="Where the reference shape being chosen is taken from.",
    )
    input_outline = param.ClassSelector(
        class_=EquilibriumInput,
        default=EquilibriumInput(),
        doc="The URI and time of the equilibrium IDS to take the shape from.",
    )
    last_result = param.ClassSelector(
        class_=IDSToplevel, doc="The converged equilibrium of the last run."
    )
    preview_shape = param.ClassSelector(
        class_=Shape, doc="The Shape of the chosen source."
    )
    shape = param.ClassSelector(class_=Shape, doc="The Shape set, None until one is.")
    is_default = param.Boolean(doc="Whether the shape set is the machine default.")
    shape_set = param.Event(doc="Triggered when a shape is set, also the same again.")
    display_settings = param.ClassSelector(
        class_=DisplaySettings, doc="Whether the reference shape is shown."
    )
    is_target = param.Boolean(doc="Whether the target shape is the reference itself.")
    origin = param.String(doc="Where the reference is from.")
    shape_params = param.ClassSelector(
        class_=PlasmaShapeParams,
        doc="The boundary points the machine default is computed with.",
    )
    nice_settings = param.ClassSelector(
        class_=NiceSettings, doc="The machine preset the default shape is of."
    )

    def __init__(self, **params):
        super().__init__(
            nice_settings=settings.nice, display_settings=settings.display, **params
        )
        self.input_outline.param.watch(self._load_preview, "load")
        self._source_select = pn.widgets.Select.from_param(
            self.param.source,
            name="",
            # SOURCE_NONE is only shown while no source is chosen
            stylesheets=["option:first-child { display: none; }"],
            margin=(0, 10, 8, 0),
        )
        self.nice_settings.param.watch(self._update_sources, "machine_preset")
        self.param.watch(self._on_last_result, "last_result")
        self._update_sources()

    @property
    def is_choosing(self):
        """Whether a source is being chosen, before its reference shape is set."""
        return self.source != self.SOURCE_NONE

    @property
    def outline(self):
        """The (r, z) drawn dashed, None if none is: the shape being chosen, else the
        one set, while it is shown and the target shape is not that shape itself."""
        shape = None
        if self.is_choosing:
            shape = self.preview_shape
        elif self.display_settings.show_reference_shape and not self.is_target:
            shape = self.shape
        if shape is None:
            return None
        return shape.r, shape.z

    def _machine_shape(self):
        """The default shape of the machine."""
        shape = MACHINE_SHAPES[self.nice_settings.machine_preset]
        return Shape.from_params(
            {
                **{name: value for name, (value, _) in shape.items()},
                # A single null, as the parameterisation starts from
                "rx_upper": None,
                "zx_upper": None,
                "n_desired_bnd_points": self.shape_params.n_desired_bnd_points,
            }
        )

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

    def _on_last_result(self, event):
        """A new result is the one previewed, while the NICE result is chosen."""
        self._update_sources()
        if self.source == self.SOURCE_RESULT:
            self.preview_shape = Shape.from_equilibrium(self.last_result)

    def set(self, event=None):
        """Set the shape of the chosen source, and stop choosing."""
        self.param.update(
            shape=self.preview_shape,
            is_default=self.source == self.SOURCE_DEFAULT,
            origin={
                self.SOURCE_DEFAULT: f"{self.nice_settings.machine_preset} default",
                self.SOURCE_RESULT: "NICE result",
                self.SOURCE_IDS: (
                    f"{self.input_outline.uri} at t = {self.input_outline.time:g} s"
                ),
            }[self.source],
            source=self.SOURCE_NONE,
        )
        self.param.trigger("shape_set")

    def clear(self):
        """Have no reference shape, for one to be chosen first."""
        self.param.update(
            shape=None, is_default=False, origin="", source=self.SOURCE_NONE
        )

    @param.depends("source", watch=True)
    def _on_source(self):
        """Take the shape of the chosen source, to see it on the plot before it is
        set."""
        if self.source == self.SOURCE_DEFAULT:
            self.preview_shape = self._machine_shape()
        elif self.source == self.SOURCE_RESULT:
            self.preview_shape = Shape.from_equilibrium(self.last_result)
        elif self.source == self.SOURCE_IDS and self.input_outline.times:
            # An IDS entered before, loaded again
            self._load_preview()
        else:
            self.preview_shape = None

    def _load_preview(self, event=None):
        """Load the entered equilibrium IDS, to see it on the plot before it is set."""
        try:
            with imas.DBEntry(self.input_outline.uri, "r") as entry:
                equilibrium = entry.get_slice(
                    "equilibrium",
                    self.input_outline.time,
                    imas.ids_defs.CLOSEST_INTERP,
                )
                self.preview_shape = Shape.from_equilibrium(equilibrium)
        except Exception as e:
            self.preview_shape = None
            pn.state.notifications.error(
                f"Could not load the equilibrium from {self.input_outline.uri}: {e}"
            )

    def show_input(self, **params):
        """The checkbox to show the reference shape."""
        # The target shape hides the reference when it is the reference itself
        return pn.widgets.Checkbox.from_param(
            self.display_settings.param.show_reference_shape,
            disabled=self.param.is_target,
            **params,
        )

    def __panel__(self):
        return card(
            self.param.origin.rx().rx.pipe(
                lambda origin: (
                    f"Reference shape: {origin}" if origin else "Reference shape"
                )
            ),
            pn.Row(
                self._source_select,
                self.show_input(align="center", margin=(0, 0, 8, 0)),
                margin=0,
            ),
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
                disabled=self.param.preview_shape.rx.is_(None),
                margin=0,
                on_click=self.set,
            ),
        )
