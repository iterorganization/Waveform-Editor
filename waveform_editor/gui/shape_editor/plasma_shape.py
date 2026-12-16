import numpy as np
import panel as pn
import param
from panel.viewable import Viewer

from waveform_editor.gui.selector.confirm_modal import ConfirmModal
from waveform_editor.gui.shape_editor.points_table import WeightedPointsTable
from waveform_editor.gui.shape_editor.reference_shape import ReferenceShape
from waveform_editor.gui.shape_editor.shape_params import PlasmaShapeParams
from waveform_editor.gui.util import (
    CARD_CSS,
    FormattedEditableFloatSlider,
    group,
    side_by_side,
    slider_row,
)
from waveform_editor.settings import DisplaySettings, NiceSettings, settings
from waveform_editor.shape_editor.gaps import MACHINE_GAPS
from waveform_editor.shape_editor.plasma_shape_calc import (
    apply_point_weights,
    compute_gaussian_weights,
    compute_outline_from_params,
    fit_params_to_outline,
    x_points_from_params,
)

# The switches and buttons of the target shape
BUTTON_STYLE = dict(button_type="primary", button_style="outline", height=32)
# The icon of a button is centered on its text
ICON_CSS = ".bk-btn { display: inline-flex; align-items: center; }"
# A dropdown menu is as wide as its items
MENU_CSS = """
.bk-Menu { width: max-content; min-width: 100%; white-space: nowrap; }
.bk-caret.bk-down {
    width: 7px; height: 7px; margin: 0 2px 4px 8px; transform: rotate(45deg);
    border: solid currentColor; border-width: 0 1.5px 1.5px 0;
}
"""
# The tabs are on a line as wide as the card
TABS_CSS = """
.bk-header { width: 100%; border-bottom: 1px solid #dee2e6; }
.bk-tab:not(.bk-active) { border-bottom-color: transparent !important; }
"""
DIVIDER = "<div style='height:24px;border-left:1px solid #dee2e6'></div>"
# Gaps are shown in their unit, converted from metres
GAP_SCALE = {"m": 1, "cm": 100}


class PlasmaShape(Viewer):
    """The target shape of the plasma that NICE is given. It starts from a reference
    shape, and is changed with the parameterisation, with gaps, or as free points."""

    EDIT_REFERENCE = "Reference shape"
    EDIT_PARAMS = "Parameterisation"
    EDIT_POINTS = "Free points"
    edit_by = param.Selector(
        default=EDIT_REFERENCE, objects=[EDIT_REFERENCE, EDIT_PARAMS, EDIT_POINTS]
    )
    PARAM_SHAPE = "Shape parameters"
    PARAM_GAPS = "Target gaps"
    param_by = param.Selector(default=PARAM_SHAPE, objects=[PARAM_SHAPE, PARAM_GAPS])
    point_stride = param.Integer(
        default=2, bounds=(2, 50), doc="Reduce keeps 1 in every this many points."
    )
    # The free-form shape, and the points added on top of the parameterized one
    points_table = param.ClassSelector(
        class_=WeightedPointsTable, default=WeightedPointsTable()
    )
    extra_points_table = param.ClassSelector(
        class_=WeightedPointsTable, default=WeightedPointsTable()
    )
    shape_params = param.ClassSelector(
        class_=PlasmaShapeParams, default=PlasmaShapeParams()
    )
    has_shape = param.Boolean(doc="Whether a plasma shape is loaded.")
    shape_updated = param.Event(doc="Triggered whenever the plasma shape changes.")
    redraw = param.Event(doc="Triggered whenever what is drawn of the shape changes.")
    nice_settings = param.ClassSelector(class_=NiceSettings)
    display_settings = param.ClassSelector(class_=DisplaySettings, precedence=-1)

    # The shape parameters that are fitted to the gaps
    FIT_PARAMS = ("a", "center_r", "center_z", "kappa", "delta", "rx", "zx")
    # How far a fitted shape may miss what it is fitted to without a warning [m]
    FIT_TOLERANCE = 0.005

    @property
    def is_reference(self):
        """Whether the target shape is the reference shape itself."""
        return self.edit_by == self.EDIT_REFERENCE

    @property
    def is_points(self):
        """Whether the target shape is edited as free points."""
        return self.edit_by == self.EDIT_POINTS

    @property
    def gap_params(self):
        """The shape parameters fitted to the gaps. A double null takes its shape
        from its upper x-point instead of its elongation and triangularity."""
        if self.shape_params.second_x_point:
            return ("a", "center_r", "center_z", "rx", "zx", "rx_upper", "zx_upper")
        return self.FIT_PARAMS

    def __init__(self):
        super().__init__(nice_settings=settings.nice, display_settings=settings.display)
        self.outline_r = None
        self.outline_z = None
        # Unduplicated parameterized boundary points and their per-point weight,
        # kept alongside the (possibly duplicated) outline_r/outline_z so the
        # plot can colour the boundary by weight. None when weighting is off.
        self.param_r = None
        self.param_z = None
        self.param_weights = None
        self.reference = ReferenceShape(
            on_set=self._take_reference,
            shape_params=self.shape_params,
        )
        self.shape_params.extra_points_table = self.extra_points_table
        self.gap_sliders = pn.Column(sizing_mode="stretch_width", margin=0)
        edit_by = self.param.edit_by.rx()
        no_points = self.points_table.param.points.rx().rx.pipe(len) == 0
        param_by = self.param.param_by.rx()
        self._confirm_modal = ConfirmModal()
        stride_input = pn.Row(
            pn.pane.Markdown("Keep 1 in every", align="center"),
            pn.widgets.IntInput.from_param(
                self.param.point_stride, name="", description=None, width=70
            ),
            pn.pane.Markdown("points", align="center"),
            margin=0,
        )
        views = list(self.param.edit_by.objects)
        # Only the headers, as tabs are as high as their highest content
        tabs = pn.Tabs(
            *((view, pn.Spacer(height=0)) for view in views),
            stylesheets=[TABS_CSS],
            sizing_mode="stretch_width",
            margin=(0, 0, 14, 0),
        )
        tabs.param.watch(
            lambda event: setattr(self, "edit_by", views[event.new]), "active"
        )
        self.param.watch(
            lambda event: setattr(tabs, "active", views.index(event.new)), "edit_by"
        )
        # The inputs of every view, of which only those of the view are shown, as
        # building them again for each view is slow
        edit_views = pn.Column(
            pn.Column(
                pn.FlexBox(
                    pn.widgets.RadioButtonGroup.from_param(
                        self.param.param_by,
                        name="",
                        stylesheets=[CARD_CSS],
                        **BUTTON_STYLE,
                        margin=0,
                    ),
                    pn.pane.HTML(DIVIDER, margin=0),
                    self.shape_params.second_x_point_input(),
                    pn.widgets.MenuButton(
                        name="Fit from",
                        items=[self.EDIT_REFERENCE, self.EDIT_POINTS],
                        **BUTTON_STYLE,
                        stylesheets=[
                            ICON_CSS,
                            MENU_CSS,
                            # Bokeh sets left inline
                            ".bk-Menu { left: auto !important; right: 0; }",
                        ],
                        margin=0,
                        styles={"margin-left": "auto"},  # at the right
                        on_click=self._on_fit_from,
                    ),
                    align_items="center",
                    gap="8px 14px",
                    sizing_mode="stretch_width",
                    margin=(0, 0, 14, 0),
                ),
                pn.Column(
                    self.shape_params,
                    visible=param_by == self.PARAM_SHAPE,
                    sizing_mode="stretch_width",
                    margin=0,
                ),
                side_by_side(
                    [group("Gaps", self.gap_sliders)],
                    [self.shape_params.boundary_points()],
                    visible=param_by == self.PARAM_GAPS,
                ),
                visible=edit_by == self.EDIT_PARAMS,
                margin=0,
            ),
            pn.Column(
                pn.Row(
                    pn.widgets.MenuButton(
                        name="Load",
                        icon="download",
                        items=[self.EDIT_REFERENCE, self.EDIT_PARAMS],
                        **BUTTON_STYLE,
                        stylesheets=[ICON_CSS, MENU_CSS],
                        margin=(0, 10, 8, 0),
                        on_click=self._on_load,
                    ),
                    pn.widgets.Button(
                        name="Reduce",
                        description="Keep only 1 in every n free points",
                        disabled=no_points,
                        **BUTTON_STYLE,
                        icon="filter",
                        stylesheets=[ICON_CSS],
                        on_click=lambda event: self._confirm_modal.show(
                            "Are you sure you want to reduce the free points? Any "
                            "intermediate points will be lost.",
                            on_confirm=self._reduce_points,
                            inputs=[stride_input],
                        ),
                        margin=(0, 10, 8, 0),
                    ),
                    pn.widgets.Button(
                        name="Clear",
                        description="Remove all free points",
                        disabled=no_points,
                        **(BUTTON_STYLE | {"button_type": "danger"}),
                        icon="trash",
                        stylesheets=[ICON_CSS],
                        on_click=lambda event: self._confirm_modal.show(
                            "Are you sure you want to clear all points? This "
                            "discards any changes you made.",
                            on_confirm=lambda: self.points_table.set_points([], [], []),
                        ),
                        margin=(0, 0, 8, 0),
                    ),
                    margin=0,
                ),
                self.points_table,
                visible=edit_by == self.EDIT_POINTS,
                margin=0,
            ),
            pn.Column(
                self.shape_params.fine_tuning(),
                visible=edit_by != self.EDIT_POINTS,
                sizing_mode="stretch_width",
                margin=0,
            ),
            margin=0,
        )
        self.panel = pn.Column(
            self.reference,
            # A card with the tabs as its title
            pn.Column(
                tabs,
                edit_views,
                css_classes=["property-card"],
                stylesheets=[CARD_CSS],
                sizing_mode="stretch_width",
                margin=(0, 0, 12, 0),
                # Once a reference shape is set, and out of the way while another one
                # is chosen
                visible=pn.bind(
                    lambda origin, source: (
                        bool(origin) and source == ReferenceShape.SOURCE_NONE
                    ),
                    self.reference.param.origin,
                    self.reference.param.source,
                ),
            ),
            self._confirm_modal,
            margin=(15, 20, 12, 20),
        )
        # One event for the plot, so that it can be drawn once for several changes
        self._hold_redraw = False

        def redraw(*events):
            if not self._hold_redraw:
                self.param.trigger("redraw")

        self.param.watch(redraw, ["shape_updated", "edit_by"])
        self.reference.param.watch(redraw, ["preview", "source", "last_result"])
        self.display_settings.param.watch(redraw, "show_reference_shape")
        # Last, because clearing the shape fires the watchers above
        self.nice_settings.param.watch(self._clear_reference, "machine_preset")
        self._clear_reference()

    @pn.depends(
        "shape_params.param",
        "points_table.param",
        "extra_points_table.param",
        "edit_by",
        watch=True,
    )
    def _set_plasma_shape(self):
        """Update plasma boundary shape, triggering shape_updated only if it
        changed."""
        previous = (self.outline_r, self.outline_z, self.param_weights)
        self.param_r = self.param_z = self.param_weights = None
        if self.is_points:
            self.outline_r, self.outline_z = self.points_table.get_outline_coordinates()
        elif self.reference.r is None:  # no reference shape is set yet
            self.outline_r = self.outline_z = None
        elif self.is_reference:
            self._refine_shape(self.reference.r, self.reference.z)
        else:
            self._refine_shape(*compute_outline_from_params(**self._shape_arguments()))
        self.has_shape = bool(self.outline_r and self.outline_z)
        current = (self.outline_r, self.outline_z, self.param_weights)
        if not all(map(np.array_equal, previous, current)):
            self.param.trigger("shape_updated")

    @property
    def target_x_points(self):
        """The x-points of the target shape, which only a parameterized shape has."""
        if self.is_reference or self.is_points:
            return []
        return x_points_from_params(self._shape_arguments())

    @property
    def active_points_table(self):
        """The point table the plot edits, None when no points are in use."""
        if self.is_points:
            return self.points_table
        if self.shape_params.extra_points_enabled:
            return self.extra_points_table
        return None

    def _take_reference(self):
        """Give NICE the reference shape just set, as it is, and fit the
        parameterisation to it."""
        # The plot is drawn once, for all that changes
        self._hold_redraw = True
        try:
            self._fit_to_reference()
            # Out of the way until the reference is changed again
            self.reference.source = ReferenceShape.SOURCE_NONE
            self._start_editing()
        finally:
            self._hold_redraw = False
            self.param.trigger("redraw")

    def _clear_reference(self, event=None):
        """Start without a reference shape, for one to be chosen first."""
        self.shape_params.apply_machine_shape(values=False)
        self.reference.clear()
        self._start_editing()

    def _start_editing(self):
        """Give NICE the new reference as it is."""
        self.edit_by = self.EDIT_REFERENCE
        self.param.trigger("edit_by")  # also when it was, to take the new reference

    def _shape_arguments(self):
        """The arguments of compute_outline_from_params of the parameterized shape."""
        p = self.shape_params
        return dict(
            a=p.a,
            center_r=p.center_r,
            center_z=p.center_z,
            kappa=p.kappa,
            delta=p.delta,
            rx=p.rx,
            zx=p.zx,
            n_desired_bnd_points=p.n_desired_bnd_points,
            rx_upper=p.rx_upper if p.second_x_point else None,
            zx_upper=p.zx_upper if p.second_x_point else None,
        )

    def _refine_shape(self, r, z):
        """The outline NICE is given from a boundary: with its emphasized region and
        extra points."""
        p = self.shape_params
        self.param_r, self.param_z = r, z

        if p.weight_enabled:
            self.param_weights = compute_gaussian_weights(
                r, z, p.weight_position, p.weight_spread, p.weight_height
            )
            self.outline_r, self.outline_z = apply_point_weights(
                r, z, self.param_weights
            )
        else:
            self.outline_r, self.outline_z = r, z

        if p.extra_points_enabled:
            self._append_extra_points()

    def _append_extra_points(self):
        """Append the weighted points to the parameterized boundary. They go last
        because NICE measures every point against the first one, so repeats of the
        first point would cancel out."""
        extra_r, extra_z = self.extra_points_table.get_outline_coordinates()
        if not extra_r:
            return
        self.outline_r = self.outline_r + extra_r
        self.outline_z = self.outline_z + extra_z

    def _fit_to_reference(self):
        """Fit the parameterisation to the reference shape. The machine default is
        a parameterized shape already."""
        ref = self.reference
        if ref.of_equilibrium:
            self._fit_to(ref.r, ref.z, "the reference shape", ref.x_points)
        else:
            self.shape_params.apply_machine_shape()
        self.shape_params.reference_values = self._shape_arguments()

    def _on_fit_from(self, event):
        """Fit the parameterisation to the chosen shape, once confirmed."""
        source = event.new
        if source == self.EDIT_POINTS and len(self.points_table.get_points()[0]) < 3:
            pn.state.notifications.error("At least 3 points are needed to fit to")
            return
        self._confirm_modal.show(
            f"Are you sure you want to fit the parameterisation to the "
            f"{source.lower()}? This discards any changes you made to it.",
            on_confirm=lambda: self._fit_from(source),
        )

    def _on_load(self, event):
        """Load the free points from the chosen shape, once confirmed if there are
        points to lose."""
        source = event.new
        if self.points_table.points.empty:
            self._load_points(source)
            return
        self._confirm_modal.show(
            f"Are you sure you want to load the points of the {source.lower()}? "
            "This discards any changes you made.",
            on_confirm=lambda: self._load_points(source),
        )

    def _fit_from(self, source):
        """Fit the parameterisation to the reference shape or the free points."""
        if source == self.EDIT_REFERENCE:
            self._fit_to_reference()
        else:
            x_points = (
                x_points_from_params(self._shape_arguments())
                if self.shape_params.second_x_point
                else ()
            )
            r, z = self.points_table.get_points()[:2]
            self._fit_to(r, z, "the free points", x_points)
        self._on_view()  # the gap sliders start at the new shape

    def _reduce_points(self):
        """Keep every n-th free point, the first one included."""
        r, z, weights = self.points_table.get_points()
        n = self.point_stride
        self.points_table.set_points(r[::n], z[::n], weights[::n])

    def _load_points(self, source):
        """Replace the free points by the boundary points of a shape, with its
        weights and extra points."""
        p = self.shape_params
        if source == self.EDIT_REFERENCE:
            r, z = list(self.reference.r), list(self.reference.z)
        else:
            r, z = compute_outline_from_params(**self._shape_arguments())
        weights = [1] * len(r)
        if p.weight_enabled:
            weights = compute_gaussian_weights(
                r, z, p.weight_position, p.weight_spread, p.weight_height
            )
        if p.extra_points_enabled:
            extra_r, extra_z, extra_weights = self.extra_points_table.get_points()
            r, z, weights = r + extra_r, z + extra_z, weights + extra_weights
        self.points_table.set_points(r, z, weights)

    def _fit_to(self, r, z, fitted_to, x_points=()):
        """Fit the parameterisation to an outline, warning when it misses it.

        Args:
            r: Radial coordinates of the outline.
            z: Height coordinates of the outline.
            fitted_to: What the outline is, for the warning.
            x_points: The (r, z) of its x-points, if known.
        """
        p = self.shape_params
        x_points = sorted(x_points, key=lambda point: point[1])  # the lower one first
        fitted, distances = fit_params_to_outline(
            r, z, p.n_desired_bnd_points, x_points
        )
        if distances.max() > self.FIT_TOLERANCE:
            pn.state.notifications.warning(
                f"The shape parameterisation misses {fitted_to} by up to "
                f"{distances.max() * 100:.1f} cm"
            )
        top = np.argmax(z)
        # A single null is ready for a double null: the second x-point at the top
        rx_upper, zx_upper = x_points[1] if len(x_points) > 1 else (r[top], z[top])
        p.param.update(
            **{name: fitted[name] for name in self.FIT_PARAMS},
            second_x_point=len(x_points) > 1,
            rx_upper=float(rx_upper),
            zx_upper=float(zx_upper),
        )

    # A double null has other gaps to fit to
    @pn.depends("edit_by", "param_by", "shape_params.second_x_point", watch=True)
    def _on_view(self):
        """Start the gap sliders at the gaps of the current shape when shown."""
        self.reference.is_target = self.is_reference
        if self.edit_by != self.EDIT_PARAMS or self.param_by != self.PARAM_GAPS:
            return
        if self.nice_settings.machine_preset not in MACHINE_GAPS:
            pn.state.notifications.warning(
                "Gaps are only defined for the ITER and WEST presets"
            )
            self.param_by = self.PARAM_SHAPE
            return
        self._create_gap_sliders()

    def _shape_gaps(self, gaps, arguments):
        """The gaps of a parameterized shape, in metres by name."""
        r, z = compute_outline_from_params(**arguments)
        x_points = x_points_from_params(arguments)
        return gaps.compute_gaps(r, z, **gaps.shape_inputs(x_points))

    def _create_gap_sliders(self):
        """A slider for each gap the parameterized shape can be measured on, starting
        at the gap of the current shape."""
        gaps = MACHINE_GAPS[self.nice_settings.machine_preset]
        self._gap_sliders = {}
        rows = []
        references = self._shape_gaps(gaps, self.shape_params.reference_values)
        for key, value in self._shape_gaps(gaps, self._shape_arguments()).items():
            if value is None:
                continue
            symbol, unit, name = gaps.GAP_METADATA[key]
            start, end = (value - 1, value + 1) if unit == "m" else (-0.1, 1)
            scale = GAP_SCALE[unit]
            slider = FormattedEditableFloatSlider(
                value=value * scale,
                start=start * scale,
                end=end * scale,
                step=0.005 * scale,
            )
            slider.param.watch(self._fit_to_gaps, "value")
            # Only once let go, as it may miss on the way
            slider.param.watch(self._warn_missed_gaps, "value_throttled")
            self._gap_sliders[key] = slider
            reference = references.get(key)
            if reference is not None:
                reference *= scale
            rows.append(slider_row(slider, name, symbol, unit, reference))
        self.gap_sliders.objects = rows

    def _gap_targets(self, gaps):
        """The gaps of the gap sliders, in metres by name."""
        return {
            key: slider.value / GAP_SCALE[gaps.GAP_METADATA[key][1]]
            for key, slider in self._gap_sliders.items()
        }

    def _fit_to_gaps(self, event=None):
        """Set the shape parameters to those whose gaps come closest to the gap
        sliders."""
        gaps = MACHINE_GAPS[self.nice_settings.machine_preset]
        targets = self._gap_targets(gaps)
        ranges = {
            name: self.shape_params.param[name].softbounds for name in self.gap_params
        }
        fitted = gaps.fit_shape(self._shape_arguments(), targets, ranges)
        self.shape_params.param.update(
            **{name: fitted[name] for name in self.gap_params}
        )

    def _warn_missed_gaps(self, event=None):
        """Warn when the shape misses the gap sliders."""
        gaps = MACHINE_GAPS[self.nice_settings.machine_preset]
        targets = self._gap_targets(gaps)
        reached = self._shape_gaps(gaps, self._shape_arguments())
        missed = {
            key: np.inf if reached.get(key) is None else abs(reached[key] - target)
            for key, target in targets.items()
        }
        worst = max(missed, key=missed.get)
        if missed[worst] > self.FIT_TOLERANCE:
            symbol = gaps.GAP_METADATA[worst][0]
            by = "" if np.isinf(missed[worst]) else f" by {missed[worst] * 100:.1f} cm"
            pn.state.notifications.warning(f"The closest shape misses {symbol}{by}")

    def __panel__(self):
        return self.panel
