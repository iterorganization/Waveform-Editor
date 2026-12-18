import panel as pn
import param
from panel.viewable import Viewer

from waveform_editor.gui.shape_editor.points_table import WeightedPointsTable
from waveform_editor.gui.util import (
    INPUT_WIDTH,
    FixedWidthEditableIntSlider,
    FormattedEditableFloatSlider,
)
from waveform_editor.settings import NiceSettings, settings
from waveform_editor.shape_editor.gaps.iter import GAP_POINTS

# A shape to start from for each machine, taken from one of its discharges, as
# (value, slider range) per parameter
MACHINE_SHAPES = {
    NiceSettings.PRESET_ITER: {
        "a": (1.98, (1, 2.5)),
        "center_r": (6.21, (5, 7)),
        "center_z": (0.87, (0, 1.5)),
        "kappa": (1.58, (0, 3)),
        "delta": (0.41, (-1, 1)),
        "rx": (5.117, (4.5, 6)),
        "zx": (-3.414, (-4, -2)),
        "rx_upper": (5.089, (4.5, 6)),
        "zx_upper": (3.346, (2, 4)),
    },
    NiceSettings.PRESET_WEST: {
        "a": (0.46, (0.2, 0.8)),
        "center_r": (2.54, (2, 3)),
        "center_z": (-0.02, (-0.5, 0.5)),
        "kappa": (1.31, (0, 3)),
        "delta": (0.38, (-1, 1)),
        "rx": (2.23, (1.8, 3.2)),
        "zx": (-0.62, (-1.2, 0)),
        "rx_upper": (2.23, (1.8, 3.2)),
        "zx_upper": (0.62, (0, 1.2)),
    },
}


def _group(title, *children, visible=True):
    """A group of inputs under a divider and a title, without a box around it."""
    return pn.Column(
        pn.pane.HTML(
            f"<hr style='margin:4px 0 8px 0;border-color:#dee2e6;'><b>{title}</b>",
            sizing_mode="stretch_width",
            margin=0,
        ),
        pn.FlexBox(*children, margin=0),
        sizing_mode="stretch_width",
        margin=0,
        visible=visible,
    )


class PlasmaShapeParams(Viewer):
    """Helper class containing parameters to parameterize the plasma shape."""

    a = param.Number(
        default=1.9,
        step=0.01,
        bounds=(0, None),
        inclusive_bounds=(False, True),
        softbounds=[1, 2],
        label="Minor radius",
    )
    center_r = param.Number(
        default=6.2,
        step=0.01,
        bounds=(0, None),
        inclusive_bounds=(False, True),
        softbounds=[5, 7],
        label="Plasma center radius",
    )
    center_z = param.Number(
        default=0.545, step=0.01, softbounds=[0, 1.5], label="Plasma center height"
    )
    kappa = param.Number(
        default=1.8,
        step=0.01,
        bounds=(0, None),
        inclusive_bounds=(False, True),
        softbounds=[0, 3],
        label="Elongation",
    )
    delta = param.Number(
        default=0.43,
        step=0.01,
        bounds=(-1, 1),
        softbounds=[-1, 1],
        label="Triangularity",
    )
    first_x_point = param.Boolean(default=True, label="First x-point")
    rx = param.Number(
        default=5.089,
        step=0.01,
        bounds=(0, None),
        inclusive_bounds=(False, True),
        softbounds=[4.5, 6],
        label="X-point radius",
    )
    zx = param.Number(
        default=-3.346, step=0.01, softbounds=[-4, -2], label="X-point height"
    )
    second_x_point = param.Boolean(default=False, label="Second x-point")
    rx_upper = param.Number(
        default=5.089,
        step=0.01,
        bounds=(0, None),
        inclusive_bounds=(False, True),
        softbounds=[4.5, 6],
        label="Second x-point radius",
    )
    zx_upper = param.Number(
        default=3.346, step=0.01, softbounds=[2, 4], label="Second x-point height"
    )
    leg_angles = param.Boolean(default=False, label="Leg angles at the x-point")
    leg_angle_outer = param.Number(
        default=20, step=0.5, bounds=(0, 90), label="Outer leg angle [deg]"
    )
    leg_angle_inner = param.Number(
        default=120, step=0.5, bounds=(90, 180), label="Inner leg angle [deg]"
    )
    n_desired_bnd_points = param.Integer(
        default=100,
        bounds=(3, 5000),
        softbounds=[3, 200],
        label="Number of boundary points",
    )
    weight_enabled = param.Boolean(default=False, label="Emphasize a region")
    weight_position = param.Number(
        default=0, step=1, bounds=[0, 360], label="Position [deg]"
    )
    weight_spread = param.Number(
        default=15, step=0.5, softbounds=[1, 90], label="Spread [deg]"
    )
    weight_height = param.Integer(default=10, softbounds=[1, 1000], label="Max weight")
    extra_points_enabled = param.Boolean(
        default=False, label="Add additional weighted points"
    )
    extra_points_table = param.ClassSelector(class_=WeightedPointsTable)
    # The strike points NICE is given as iso-flux points, ITER only, starting at the
    # reference points its gaps 1 and 2 are measured from
    strike_inner_enabled = param.Boolean(default=False, label="Inner strike point")
    strike_inner_r = param.Number(
        default=GAP_POINTS["gap1"][0], step=0.01, label="R [m]"
    )
    strike_inner_z = param.Number(
        default=GAP_POINTS["gap1"][1], step=0.01, label="Z [m]"
    )
    strike_outer_enabled = param.Boolean(default=False, label="Outer strike point")
    strike_outer_r = param.Number(
        default=GAP_POINTS["gap2"][0], step=0.01, label="R [m]"
    )
    strike_outer_z = param.Number(
        default=GAP_POINTS["gap2"][1], step=0.01, label="Z [m]"
    )
    strike_weight = param.Integer(
        default=10,
        bounds=(1, WeightedPointsTable.MAX_WEIGHT),
        label="Strike-point weight",
    )

    def __init__(self, **params):
        super().__init__(**params)
        # The float sliders shown, so that their range can follow the machine
        self._sliders = {}

    def apply_machine_shape(self, values=True):
        """Start from the shape of the machine of the selected preset.

        Args:
            values: Whether to take its values, or only the ranges of the sliders.
        """
        shape = MACHINE_SHAPES.get(settings.nice.machine_preset)
        if shape is None:  # a custom machine, whose shape we cannot know
            return
        for name, (_, slider_range) in shape.items():
            if name in self.param:
                self.param[name].softbounds = slider_range
            if name in self._sliders:
                self._sliders[name].start, self._sliders[name].end = slider_range
        if not values:
            return
        self.param.update(
            **{name: value for name, (value, _) in shape.items() if name in self.param},
            second_x_point=False,
            first_x_point=True,
            leg_angles=False,
        )

    @param.depends("first_x_point", watch=True)
    def _without_first_x_point(self):
        if not self.first_x_point:
            self.second_x_point = False

    def _slider(self, n):
        """The widget of a parameter. The float sliders are kept, so that their
        range can follow the machine."""
        p = getattr(self.param, n)
        if isinstance(self.param[n], param.Boolean):
            return pn.widgets.Checkbox.from_param(p, sizing_mode="stretch_width")
        if isinstance(self.param[n], param.Integer):
            return FixedWidthEditableIntSlider.from_param(p, width=INPUT_WIDTH)
        self._sliders[n] = FormattedEditableFloatSlider.from_param(p, width=INPUT_WIDTH)
        return self._sliders[n]

    def fine_tuning(self, boundary_points):
        """The inputs that refine the boundary NICE is given.

        Args:
            boundary_points: Whether to show the number of boundary points, which only
                a parameterized boundary has, or a reactive expression of it.
        """
        _slider = self._slider
        return pn.Column(
            _group(
                "Boundary points",
                _slider("n_desired_bnd_points"),
                visible=boundary_points,
            ),
            _group(
                "Emphasized region",
                _slider("weight_enabled"),
                pn.FlexBox(
                    _slider("weight_position"),
                    _slider("weight_spread"),
                    _slider("weight_height"),
                    visible=self.param.weight_enabled.rx(),
                    sizing_mode="stretch_width",
                    margin=0,
                ),
            ),
            _group(
                "Extra points",
                _slider("extra_points_enabled"),
                pn.Row(
                    self.extra_points_table,
                    visible=self.param.extra_points_enabled.rx(),
                    sizing_mode="stretch_width",
                ),
            ),
            margin=0,
        )

    def strike_points(self):
        """The (r, z) of the enabled strike points, by the gap measured from their
        reference point. Only ITER's gaps define them, and only the legs of the
        first x-point have them: a limiter shape keeps them for when it has one."""
        if settings.nice.machine_preset != NiceSettings.PRESET_ITER:
            return {}
        if not self.first_x_point:
            return {}
        points = {
            "gap1": (
                self.strike_inner_enabled,
                self.strike_inner_r,
                self.strike_inner_z,
            ),
            "gap2": (
                self.strike_outer_enabled,
                self.strike_outer_r,
                self.strike_outer_z,
            ),
        }
        return {gap: (r, z) for gap, (enabled, r, z) in points.items() if enabled}

    def strike_point_inputs(self):
        """The inputs of the strike points, which the gaps view has."""

        def row(side):
            return pn.Row(
                pn.widgets.Checkbox.from_param(
                    self.param[f"strike_{side}_enabled"], width=150, align="center"
                ),
                pn.widgets.FloatInput.from_param(
                    self.param[f"strike_{side}_r"], width=90
                ),
                pn.widgets.FloatInput.from_param(
                    self.param[f"strike_{side}_z"], width=90
                ),
                margin=0,
            )

        return _group(
            "Strike points",
            row("inner"),
            row("outer"),
            pn.widgets.IntInput.from_param(self.param.strike_weight, width=150),
            # A limiter shape has no strike points
            visible=(
                settings.nice.param.machine_preset.rx() == NiceSettings.PRESET_ITER
            )
            & self.param.first_x_point.rx(),
        )

    def _checkbox(self, n, help_text, **kwargs):
        return pn.Row(
            pn.widgets.Checkbox.from_param(self.param[n]),
            pn.widgets.TooltipIcon(
                value=help_text, align="center", margin=(0, 0, 0, -10)
            ),
            margin=(0, 0, 5, 0),
            **kwargs,
        )

    def x_point_inputs(self):
        """The checkboxes of the x-points, which the gaps view has too."""
        return pn.Row(
            self._checkbox(
                "first_x_point",
                "Without an x-point, the shape is that of a limiter plasma: its "
                "lower half mirrors its upper half.",
            ),
            self._checkbox(
                "second_x_point",
                "NICE inverse mode fits the target LCFS boundary points by "
                "penalizing flux differences, but does not impose X-point "
                "null constraints (∇ψ = 0). The resulting equilibrium is "
                "not guaranteed to form two X-points and may produce only "
                "1 or no X-points.",
                visible=self.param.first_x_point.rx(),
            ),
            margin=0,
        )

    def __panel__(self):
        _slider = self._slider
        return pn.Column(
            _group(
                "Size and position",
                _slider("a"),
                _slider("center_r"),
                _slider("center_z"),
            ),
            _group(
                "Elongation and triangularity",
                _slider("kappa"),
                _slider("delta"),
                # A double null takes its shape from its x-points instead
                visible=self.param.second_x_point.rx.not_(),
            ),
            _group(
                "X-point",
                self.x_point_inputs(),
                pn.FlexBox(
                    _slider("rx"),
                    _slider("zx"),
                    _slider("leg_angles"),
                    pn.FlexBox(
                        _slider("leg_angle_outer"),
                        _slider("leg_angle_inner"),
                        visible=self.param.leg_angles.rx(),
                        sizing_mode="stretch_width",
                        margin=0,
                    ),
                    visible=self.param.first_x_point.rx(),
                    sizing_mode="stretch_width",
                    margin=0,
                ),
                pn.FlexBox(
                    _slider("rx_upper"),
                    _slider("zx_upper"),
                    visible=self.param.second_x_point.rx(),
                    sizing_mode="stretch_width",
                    margin=0,
                ),
            ),
            margin=0,
        )
