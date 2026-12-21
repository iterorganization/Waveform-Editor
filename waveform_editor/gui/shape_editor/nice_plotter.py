import logging
import math

import holoviews as hv
import numpy as np
import panel as pn
import param
from bokeh.models import (
    BoxZoomTool,
    CustomAction,
    CustomJS,
    HoverTool,
    PointDrawTool,
    ResetTool,
    WheelZoomTool,
)
from bokeh.palettes import Blues9
from imas.ids_toplevel import IDSToplevel
from panel.viewable import Viewer

from waveform_editor.gui.shape_editor.coil_currents import current_limit
from waveform_editor.gui.shape_editor.plasma_properties import PlasmaProperties
from waveform_editor.gui.shape_editor.plasma_shape import PlasmaShape
from waveform_editor.gui.util import STYLES
from waveform_editor.settings import DisplaySettings, NiceSettings, settings
from waveform_editor.shape_editor.gaps import MACHINE_GAPS
from waveform_editor.shape_editor.nice_integration import NiceIntegration

logger = logging.getLogger(__name__)


def _no_hover(element):
    """Exclude an element's renderer from every HoverTool in the shared figure."""

    def hook(plot, _):
        renderer = plot.handles.get("glyph_renderer")
        for tool in plot.state.toolbar.tools:
            if isinstance(tool, HoverTool) and renderer in (tool.renderers or []):
                tool.renderers = [r for r in tool.renderers if r is not renderer]

    return element.opts(hooks=[hook])


def _element_outline(geometry, name):
    """The corners of an element of a machine, whichever way it is described.

    Args:
        geometry: An ``outline_2d_geometry_static`` structure, such as
            ``pf_passive/loop/element/geometry`` or ``iron_core/segment/geometry``.
            Its outline, rectangle or oblique is drawn.
        name: The name of the element, for the warning when it cannot be outlined.

    Returns:
        Tuple of (r, z) of a closed outline, which is empty if it cannot be outlined.
    """
    if geometry.outline.has_value:
        return geometry.outline.r, geometry.outline.z
    rectangle = geometry.rectangle
    if rectangle.has_value:
        r, z = rectangle.r, rectangle.z
        dr, dz = rectangle.width / 2, rectangle.height / 2
        return (
            np.array([r - dr, r + dr, r + dr, r - dr, r - dr]),
            np.array([z - dz, z - dz, z + dz, z + dz, z - dz]),
        )
    oblique = geometry.oblique
    if oblique.has_value:
        # Two sides from a corner, each at its own angle
        dr_a = oblique.length_alpha * np.cos(oblique.alpha)
        dz_a = oblique.length_alpha * np.sin(oblique.alpha)
        dr_b = -oblique.length_beta * np.sin(oblique.beta)
        dz_b = oblique.length_beta * np.cos(oblique.beta)
        r, z = oblique.r, oblique.z
        return (
            np.array([r, r + dr_a, r + dr_a + dr_b, r + dr_b, r]),
            np.array([z, z + dz_a, z + dz_a + dz_b, z + dz_b, z]),
        )
    logger.warning(
        f"{str(name)!r} is skipped, as it has no outline, rectangle or oblique"
    )
    return [], []


def _geometry_paths(paths, color="black", line_width=2):
    """Paths of the outlines of parts of a machine, named on hover.

    Args:
        paths: List of (r, z, name) of each outline.
        color: Colour of the lines.
        line_width: Width of the lines.
    """
    return hv.Path(paths, vdims=["name"]).opts(
        color=color,
        line_width=line_width,
        show_legend=False,
        hover_tooltips=[("", "@name")],
    )


class NicePlotter(Viewer):
    # Input data, use negative precedence to hide from the UI
    communicator = param.ClassSelector(class_=NiceIntegration, precedence=-1)
    wall = param.ClassSelector(class_=IDSToplevel, precedence=-1)
    pf_active = param.ClassSelector(class_=IDSToplevel, precedence=-1)
    pf_passive = param.ClassSelector(class_=IDSToplevel, precedence=-1)
    iron_core = param.ClassSelector(class_=IDSToplevel, precedence=-1)
    plasma_shape = param.ClassSelector(class_=PlasmaShape, precedence=-1)
    plasma_properties = param.ClassSelector(class_=PlasmaProperties, precedence=-1)
    nice_settings = param.ClassSelector(class_=NiceSettings, precedence=-1)

    display_settings = param.ClassSelector(class_=DisplaySettings, precedence=-1)

    # Renderer of the editable points, set once the plot is first rendered
    _points_renderer = None
    _points_toolbar = None
    _points_color_mapper = None
    _syncing_points = False
    _drawn_table = None  # the table whose points the plot shows

    # Bokeh cannot hold the aspect of the machine while it resizes, so the plot has a
    # fixed size, which is changed by dragging the handle beside it
    frame_height = param.Integer(
        default=700, bounds=(100, 1600), precedence=-1, doc="Height of the plot"
    )
    frame_width = param.Integer(
        precedence=-1, doc="Width of the plot, following its height and machine"
    )
    # The r and z range to plot per machine, wide enough to hold its coils
    MACHINE_RANGES = {
        NiceSettings.PRESET_ITER: ((0, 13), (-10, 10)),
        NiceSettings.PRESET_WEST: ((0, 4.8), (-2.6, 2.6)),
    }
    R_RANGE, Z_RANGE = MACHINE_RANGES[NiceSettings.PRESET_ITER]
    HEATMAP_RESOLUTION = 250

    def __init__(self, **params):
        super().__init__(**params)
        self.nice_settings = settings.nice
        self.display_settings = settings.display
        self._figure = None
        self.nice_settings.param.watch(self._apply_machine_ranges, "machine_preset")
        self.param.watch(self._apply_machine_ranges, "wall")
        self._zoom_tool = CustomAction(
            icon="zoom_in",
            description="Zoom in on the limiter",
            # Bokeh only toggles a tool that has a callback
            callback=CustomJS(code=""),
            active_callback="auto",
            active=True,
        )
        self._zoom_tool.on_change("active", self._on_zoom_toggled)
        self._apply_machine_ranges()
        r_range, z_range = self._machine_ranges()
        self.DEFAULT_OPTS = hv.opts.Overlay(
            xlim=r_range,
            ylim=z_range,
            frame_width=self.frame_width,
            frame_height=self.frame_height,
            title="",
            labelled=[],
            fontsize={"ticks": 11},
            hooks=[self._capture_figure],
        )
        self.CONTOUR_OPTS = hv.opts.Contours(
            cmap="viridis",
            colorbar=True,
            tools=["hover"],
            colorbar_opts={"title": "Poloidal flux [Wb]"},
            # Set a hook rather than colorbar=show_colorbar, as HoloViews only
            # creates the colorbar when the plot is first drawn and ignores later
            # changes to it
            hooks=[self._show_colorbar],
            show_legend=False,
        )
        self.CONTOUR_ON_HEATMAP_OPTS = hv.opts.Contours(
            color="white",
            alpha=0.6,
            line_width=1,
            colorbar=False,
            tools=["hover"],
            show_legend=False,
        )
        self._heatmap_cache = (None, None)
        self.HEATMAP_OPTS = hv.opts.Image(
            cmap="viridis",
            colorbar=True,
            tools=["hover"],
            hover_tooltips=[
                ("r", "$x{0.00} m"),
                ("z", "$y{0.00} m"),
                ("psi", "@image{0.000} Wb"),
            ],
            colorbar_opts={"title": "Poloidal flux [Wb]"},
            hooks=[self._show_colorbar],
            show_legend=False,
        )
        self.TARGET_SHAPE_OPTS = hv.opts.Curve(
            color="blue", line_dash="solid", line_width=2
        )
        # Static on purpose. The draw tool binds to this element's renderer, and
        # redrawing it either breaks the binding or feeds edits back into redraws.
        self.editable_points = hv.Points([], kdims=["r", "z"], vdims=["weight"]).opts(
            color="weight",
            cmap=Blues9[3::-1],
            logz=True,
            clim=(2, 3),
            clipping_colors={"min": Blues9[5]},
            line_color=Blues9[0],
            line_width=1,
            size=8,
            marker="o",
            show_legend=False,
            hooks=[self._capture_points_renderer],
        )
        flux_map_elements = [
            hv.DynamicMap(self._plot_mesh),
            hv.DynamicMap(self._plot_result),
            hv.DynamicMap(self._plot_wall),
            hv.DynamicMap(self._plot_components),
            hv.DynamicMap(self._plot_vacuum_vessel),
            hv.DynamicMap(self._plot_passive_structures),
            hv.DynamicMap(self._plot_iron_core),
            hv.DynamicMap(self._plot_target),
            self.editable_points,
        ]
        # Lets the weighted points be added, dragged and deleted on the plot
        self.point_draw = hv.streams.PointDraw(
            source=self.editable_points, drag=True, add=True, empty_value=1
        )
        self.point_draw.add_subscriber(self._on_point_draw)

        flux_map_overlay = (
            hv.Overlay(flux_map_elements).collate().opts(self.DEFAULT_OPTS)
        )
        self.flux_map_pane = pn.pane.HoloViews(
            flux_map_overlay,
            loading=self.communicator.param.processing,
        )
        # Bokeh cannot draw a legend for this overlay, so it is HTML below the plot
        self.legend = pn.pane.HTML(
            self._legend_html, stylesheets=STYLES, margin=(5, 10, 0, 10)
        )

        # The table the points are drawn from depends on what the shape is edited by
        self.plasma_shape.param.watch(self._on_points_table_change, "edit_by")
        self.plasma_shape.shape_params.param.watch(
            self._on_points_table_change, "extra_points_enabled"
        )
        self.nice_settings.param.watch(self._update_points_visibility, "mode")
        for table in (
            self.plasma_shape.points_table,
            self.plasma_shape.extra_points_table,
        ):
            table.param.watch(self._push_points_to_plot, "points")
            # The Tabulator of the table
            table.__panel__().param.watch(self._on_rows_selected, "selection")

        self.panel_layout = pn.Param(
            self.display_settings.param,
            show_name=False,
            widgets={
                "show_target_shape": {
                    "visible": self.nice_settings.param.is_inverse_mode
                }
            },
        )

    def _uses_weighted_points(self):
        """Whether a point table is in use for the target shape."""
        return (
            not self.nice_settings.is_direct_mode
            and self.plasma_shape.active_points_table is not None
        )

    def _on_points_table_change(self, *events):
        """Show the points of the table now in use, if any."""
        self._update_points_visibility()
        self._push_points_to_plot()

    def _capture_points_renderer(self, plot, element):
        """Keep hold of the renderer and the toolbar, so the points can be hidden
        without redrawing them, which would break the draw tool."""
        self._points_renderer = plot.handles.get("glyph_renderer")
        self._points_color_mapper = plot.handles["color_color_mapper"]
        self._points_toolbar = plot.state.toolbar
        self._points_renderer.data_source.selected.on_change(
            "indices", self._on_points_selected
        )
        self._on_points_table_change()

    def _update_points_visibility(self, *events):
        """Only show the points, and offer the tool to draw them, while they are in
        use. The tool is selected right away, since drawing points is the only reason
        to turn them on."""
        if self._points_renderer is None:
            return
        in_use = self._uses_weighted_points()
        self._points_renderer.visible = in_use
        toolbar = self._points_toolbar
        for tool in toolbar.tools:
            if isinstance(tool, PointDrawTool):
                tool.visible = in_use
                toolbar.active_tap = tool if in_use else "auto"

    def _push_points_to_plot(self, *events):
        """Mirror the table onto the plot, for rows edited or deleted in the table.

        The points are written straight into the renderer rather than redrawn,
        because redrawing them would break the draw tool.
        """
        # The plot already shows the points it just handed us
        table = self.plasma_shape.active_points_table
        if self._points_renderer is None or self._syncing_points or table is None:
            return
        r, z, weights = table.get_points()
        data = {"r": r, "z": z, "weight": weights, "color": weights}

        def apply():
            self._syncing_points = True
            try:
                source = self._points_renderer.data_source
                # Another point may be at the place of the selected one
                if table is not self._drawn_table or len(r) != len(source.data["r"]):
                    source.selected.indices = []
                self._drawn_table = table
                self._points_color_mapper.high = max(3, *weights)
                source.data = data
            finally:
                self._syncing_points = False

        # Scheduled, so that the document lock is held while the model is changed
        pn.state.execute(apply, schedule=True)

    def _on_point_draw(self, data):
        """Write points added, dragged or deleted on the plot back to the table."""
        if not data or self._syncing_points or not self._uses_weighted_points():
            return
        r, z, weights = data["r"], data["z"], data["weight"]
        self._syncing_points = True
        try:
            self.plasma_shape.active_points_table.set_points(r, z, weights)
        finally:
            self._syncing_points = False

    def _on_points_selected(self, attr, old, new):
        """Highlight the points selected on the plot in their table."""
        shape = self.plasma_shape
        for table in (shape.points_table, shape.extra_points_table):
            table.select(new if table is shape.active_points_table else [])

    def _on_rows_selected(self, *events):
        """Highlight the points of the rows selected in the table on the plot."""
        table = self.plasma_shape.active_points_table
        if self._points_renderer is None or table is None:
            return
        indices = table.selected_points()

        def apply():
            selected = self._points_renderer.data_source.selected
            # The plot may have selected them itself
            if selected.indices != indices:
                selected.indices = indices

        pn.state.execute(apply, schedule=True)

    def _capture_figure(self, plot, element):
        """Keep hold of the figure, so its ranges can follow the machine preset."""
        if self._figure is plot.state:  # called on every redraw, set up once
            return
        self._figure = plot.state
        # Scrolling over an axis would zoom only that axis, stretching the machine
        for tool in plot.state.select(WheelZoomTool):
            tool.zoom_on_axis = False
        for tool in plot.state.select(BoxZoomTool):
            tool.match_aspect = True
        # The zoom button replaces it, as it would not keep the aspect ratio
        toolbar = plot.state.toolbar
        tools = [t for t in toolbar.tools if not isinstance(t, ResetTool)]
        toolbar.tools = [*tools, self._zoom_tool]
        plot.state.min_border = 5
        self._apply_machine_ranges()

    def _show_colorbar(self, plot, element):
        """Show or hide the colorbar of the plot"""
        if (colorbar := plot.handles.get("colorbar")) is not None:
            colorbar.visible = self.display_settings.show_colorbar

    def _machine_ranges(self):
        """The r and z range of the machine of the selected preset, or of its limiter
        when zoomed in."""
        limiter_ranges = self._limiter_ranges()
        if self._zoom_tool.active and limiter_ranges is not None:
            return limiter_ranges
        return self.MACHINE_RANGES.get(
            self.nice_settings.machine_preset, (self.R_RANGE, self.Z_RANGE)
        )

    def _limiter_ranges(self):
        """The r and z range of the limiter of the wall, with a small margin, or None
        without one."""
        if self.wall is None:
            return None
        outlines = [
            unit.outline
            for unit in self.wall.description_2d[0].limiter.unit
            if len(unit.outline.r)
        ]
        if not outlines:
            return None
        r = np.concatenate([outline.r for outline in outlines])
        z = np.concatenate([outline.z for outline in outlines])
        margin = 0.03 * max(np.ptp(r), np.ptp(z))
        return tuple((x.min() - margin, x.max() + margin) for x in (r, z))

    def _width_for(self, height):
        """The width of the plot at a height, for the aspect of the machine."""
        (r_min, r_max), (z_min, z_max) = self._machine_ranges()
        return round(height * (r_max - r_min) / (z_max - z_min))

    def resize(self, dx):
        """Widen the plot by a number of pixels, or narrow it if negative, within its
        bounds and keeping the aspect of the machine.

        Args:
            dx: Pixels to change the width of the plot by.
        """
        self.fit(self.frame_width + dx, math.inf)

    def fit(self, width, height):
        """Make the plot as large as fits in a width and height, keeping the aspect of
        the machine.

        Args:
            width: Pixels of width it can take.
            height: Pixels of height it can take.
        """
        low, high = self.param.frame_height.bounds
        height = min(height, round(width * self.frame_height / self.frame_width))
        self.frame_height = round(max(low, min(high, height)))

    def drag_range(self):
        """How far the plot can be narrowed and widened, in pixels of its width.

        Returns:
            Tuple of the most it can be narrowed, as a negative number, and the most
            it can be widened.
        """
        low, high = self.param.frame_height.bounds
        return self._width_for(low) - self.frame_width, self._width_for(
            high
        ) - self.frame_width

    def _on_zoom_toggled(self, attr, old, new):
        self._apply_machine_ranges()

    def _apply_machine_ranges(self, event=None):
        """Show the machine of the selected preset, coils and all, or its limiter when
        zoomed in."""
        can_zoom = self._limiter_ranges() is not None
        self._zoom_tool.visible = can_zoom
        if not can_zoom:
            self._zoom_tool.active = False
        elif event is not None:
            self._zoom_tool.active = True
        if self._figure is not None:
            r_range, z_range = self._machine_ranges()
            self._figure.x_range.start, self._figure.x_range.end = r_range
            self._figure.y_range.start, self._figure.y_range.end = z_range
        self._resize_figure()

    @param.depends("frame_height", watch=True)
    def _resize_figure(self):
        """Give the figure the size of the plot, without drawing it again, so that a
        zoom is kept."""
        self.frame_width = self._width_for(self.frame_height)
        if self._figure is not None:
            self._figure.frame_width = self.frame_width
            self._figure.frame_height = self.frame_height

    @pn.depends(
        "plasma_shape.redraw",
        "display_settings.show_target_shape",
        "nice_settings.mode",
        "communicator.equilibrium",
        "communicator.converged",
        "display_settings.show_target_gaps",
        "display_settings.show_result_gaps",
        "nice_settings.machine_preset",
    )
    def _plot_target(self):
        """The target shape and the gaps, in one DynamicMap so that a change redraws
        the plot once rather than once per layer."""
        return self._plot_plasma_shape() * self._plot_clearance_gaps()

    def _plot_plasma_shape(self):
        shape = self.plasma_shape
        empty = hv.Overlay([hv.Curve([]).opts(self.TARGET_SHAPE_OPTS)])
        if (
            self.nice_settings.is_direct_mode
            or not self.display_settings.show_target_shape
        ):
            return empty
        reference = hv.Curve([])
        if (outline := self._reference_outline()) is not None:
            r, z = outline
            reference = hv.Curve((np.append(r, r[0]), np.append(z, z[0]))).opts(
                color="gray", line_dash="dashed", line_width=1.5, show_legend=False
            )
        # Free points are drawn by the point draw tool
        if not self.has_target() or shape.is_points:
            return empty * reference
        if shape.param_weights is not None:
            return self._plot_weighted_boundary() * reference
        # The boundary points, so that extra points appended to the outline
        # are not drawn as part of the boundary curve
        return self._plot_outline_shape(shape.param_r, shape.param_z) * reference

    def has_target(self):
        """Whether there is a target shape to draw, which there is not in direct mode
        or while a reference shape is chosen."""
        shape = self.plasma_shape
        return (
            not self.nice_settings.is_direct_mode
            and shape.has_shape
            and not shape.reference.is_choosing
        )

    def _reference_outline(self):
        """The (r, z) of the reference shape drawn dashed, None if it is not drawn.
        While a reference shape is chosen, it is drawn in place of the current one."""
        shape = self.plasma_shape
        reference = shape.reference
        if reference.is_choosing:
            return reference.candidate_outline
        # In the reference shape view, the reference is the target shape itself
        if (
            self.display_settings.show_reference_shape
            and reference.r is not None
            and not shape.is_reference
        ):
            return reference.r, reference.z
        return None

    @pn.depends(
        "communicator.equilibrium",
        "communicator.converged",
        "display_settings.show_separatrix",
        "display_settings.show_target_shape",
        "display_settings.show_target_gaps",
        "display_settings.show_result_gaps",
        "nice_settings.mode",
        "nice_settings.machine_preset",
        "plasma_shape.redraw",
    )
    def _legend_html(self):
        """The legend of the lines in the plot."""
        shape = self.plasma_shape
        shapes = (
            not self.nice_settings.is_direct_mode
            and self.display_settings.show_target_shape
        )
        gaps = self.nice_settings.machine_preset in MACHINE_GAPS
        items = (
            (
                "Target shape",
                "2px solid blue",
                shapes
                and self.has_target()
                and not shape.is_points
                # A weighted boundary is coloured by its weights
                and shape.param_weights is None,
            ),
            (
                "Reference shape",
                "2px dashed gray",
                shapes and self._reference_outline() is not None,
            ),
            (
                "Separatrix",
                "3px solid red",
                self.display_settings.show_separatrix
                and self.communicator.equilibrium is not None,
            ),
            (
                "Target gaps",
                "2px dashed blue",
                gaps and self.display_settings.show_target_gaps and self.has_target(),
            ),
            (
                "Result gaps",
                "2px dashed red",
                gaps
                and self.display_settings.show_result_gaps
                and self.communicator.converged,
            ),
        )
        return "".join(
            f'<span class="lg-item"><span class="lg-line" style="border-top: {line}">'
            f"</span>{name}</span>"
            for name, line, shown in items
            if shown
        )

    def _plot_outline_shape(self, r, z):
        """Plots closed plasma outline curve.

        Args:
            r: Radial coordinates of the outline.
            z: Height coordinates of the outline.

        Returns:
            Holoviews overlay with the outline curve.
        """
        if r[0] != r[-1] or z[0] != z[-1]:
            r = np.append(r, r[0])
            z = np.append(z, z[0])

        return hv.Overlay([hv.Curve((r, z)).opts(self.TARGET_SHAPE_OPTS)])

    def _plot_weighted_boundary(self):
        """Plots the parameterized boundary as a curve coloured by each
        point's weight, so the emphasized region is visible at a glance.

        Returns:
            Holoviews overlay with the coloured boundary curve.
        """
        r = self.plasma_shape.param_r
        z = self.plasma_shape.param_z
        weights = self.plasma_shape.param_weights
        n = len(r)

        segments = []
        for i in range(n):
            j = (i + 1) % n
            avg_weight = (weights[i] + weights[j]) / 2
            segments.append((r[i], z[i], r[j], z[j], avg_weight))

        curve = hv.Segments(segments, vdims="weight").opts(
            color="weight",
            cmap="viridis",
            colorbar=True,
            line_width=3,
            # Round ends join the segments into one line, without gaps between them
            line_cap="round",
            show_legend=False,
            colorbar_opts={"title": "Weight"},
        )
        return hv.Overlay([curve])

    @pn.depends(
        "communicator.equilibrium",
        "communicator.pf_active",
        "display_settings.show_heatmap",
        "display_settings.heatmap_alpha",
        "display_settings.show_colorbar",
        "display_settings.show_contour",
        "display_settings.levels",
        "display_settings.show_separatrix",
        "display_settings.show_xo",
        "display_settings.show_strike_points",
        "pf_active",
        "display_settings.show_coils",
    )
    def _plot_result(self):
        """The layers that change with a NICE result, in one DynamicMap so that a
        result redraws the plot once rather than once per layer."""
        return (
            self._plot_heatmap()
            * self._plot_contours()
            * self._plot_separatrix()
            * self._plot_xo_points()
            * self._plot_strike_points()
            * self._plot_coil_rectangles()
        )

    def _plot_coil_rectangles(self):
        """Creates rectangular and path overlays for PF coils.

        Returns:
            Coil geometry overlay.
        """
        rectangles = []
        paths = []
        if self.display_settings.show_coils and self.pf_active is not None:
            for idx, coil in enumerate(self.pf_active.coil):
                name = str(coil.name)
                fill_alpha = 0  # Coil is in red when beyond its current limit
                limit = current_limit(coil)
                if self.communicator.pf_active and len(
                    self.communicator.pf_active.coil
                ) == len(self.pf_active.coil):
                    current = self.communicator.pf_active.coil[idx].current.data[0]
                    units = self.communicator.pf_active.coil[idx].current.metadata.units
                    name = f"{name} | {current:.0f} {units}"
                    if limit is not None and abs(current) > limit:
                        fill_alpha = 0.4
                if limit is not None:
                    name = f"{name} (limit {limit:.0f} A)"
                for element in coil.element:
                    rect = element.geometry.rectangle
                    outline = element.geometry.outline
                    annulus = element.geometry.annulus
                    if rect.has_value:
                        r0 = rect.r - rect.width / 2
                        r1 = rect.r + rect.width / 2
                        z0 = rect.z - rect.height / 2
                        z1 = rect.z + rect.height / 2
                        rectangles.append((r0, z0, r1, z1, name, fill_alpha))
                    elif outline.has_value:
                        paths.append((outline.r, outline.z, name, fill_alpha))
                    elif annulus.r.has_value:
                        # Just plot outer radius for now
                        phi = np.linspace(0, 2 * np.pi, 17)
                        paths.append(
                            (
                                (annulus.r + annulus.radius_outer * np.cos(phi)),
                                (annulus.z + annulus.radius_outer * np.sin(phi)),
                                name,
                                fill_alpha,
                            )
                        )
                    else:
                        logger.warning(
                            f"Coil {name} was skipped, as it does not have a filled "
                            "'rect' or 'outline' node"
                        )
                        continue
        vdims = ["name", "fill_alpha"]
        style = {
            "line_color": "black",
            "line_width": 2,
            "color": "red",
            "fill_alpha": "fill_alpha",
            "show_legend": False,
            "hover_tooltips": [("", "@name")],
        }
        rects = hv.Rectangles(rectangles, vdims=vdims).opts(**style)
        polygons = hv.Polygons(paths, vdims=vdims).opts(**style)
        return rects * polygons

    def _plot_heatmap(self):
        """Generates heatmap plot for poloidal flux.

        Returns:
            Holoviews Image containing the poloidal flux field.
        """
        equilibrium = self.communicator.equilibrium
        if not self.display_settings.show_heatmap or equilibrium is None:
            return self._empty_heatmap()

        if not self.communicator.has_flux_map:
            return self._empty_heatmap()

        if self._heatmap_cache[0] is not equilibrium:
            grid = self.communicator.mesh.flux_grid(
                equilibrium.time_slice[0], self.HEATMAP_RESOLUTION
            )
            self._heatmap_cache = (equilibrium, grid)
        return (
            hv.Image(self._heatmap_cache[1], kdims=["r", "z"], vdims=["psi"])
            .opts(self.HEATMAP_OPTS)
            .opts(alpha=self.display_settings.heatmap_alpha)
        )

    def _empty_heatmap(self):
        return (
            hv.Image([], kdims=["r", "z"], vdims=["psi"])
            .opts(self.HEATMAP_OPTS)
            .opts(alpha=0.0, colorbar=False)
        )

    def _plot_contours(self):
        """Generates contour plot for poloidal flux.

        Returns:
            Contour plot of psi.
        """
        equilibrium = self.communicator.equilibrium
        if not self.display_settings.show_contour or equilibrium is None:
            contours = hv.Contours(([0], [0], 0), vdims="psi")
        else:
            contours = self._calc_contours(equilibrium, self.display_settings.levels)

        return contours.opts(
            self.CONTOUR_ON_HEATMAP_OPTS
            if self.display_settings.show_heatmap
            else self.CONTOUR_OPTS
        )

    def _calc_contours(self, equilibrium, levels):
        """Calculates the contours of the psi grid of an equilibrium IDS.

        Args:
            equilibrium: The equilibrium IDS to load psi grid from.
            levels: Determines the number of contour lines. Either an integer for total
                number of contour lines, or a list of specified levels.

        Returns:
            Holoviews contours object
        """
        if not self.communicator.has_flux_map:
            return hv.Contours(([0], [0], 0), vdims="psi")

        trics = self.communicator.mesh.flux_contours(equilibrium.time_slice[0], levels)
        return hv.Contours(self._extract_contour_segments(trics), vdims="psi")

    def _extract_contour_segments(self, tricontour):
        """Extracts contour segments from matplotlib tricontour.

        Args:
            tricontour: Output from flux_contours.

        Returns:
            Segment dictionaries with 'x', 'y', and 'psi'.
        """
        segments = []
        for i, level in enumerate(tricontour.levels):
            for seg in tricontour.allsegs[i]:
                if len(seg) > 1:
                    segments.append({"x": seg[:, 0], "y": seg[:, 1], "psi": level})
        return segments

    def _plot_separatrix(self):
        """Plots the separatrix from the equilibrium boundary.

        Returns:
            Holoviews curve containing the separatrix.
        """
        equilibrium = self.communicator.equilibrium
        if not self.display_settings.show_separatrix or equilibrium is None:
            r = z = []
            contour = hv.Contours(([0], [0], 0), vdims="psi")
        else:
            r = equilibrium.time_slice[0].boundary.outline.r
            z = equilibrium.time_slice[0].boundary.outline.z

            boundary_psi = equilibrium.time_slice[0].boundary.psi
            contour = self._calc_contours(equilibrium, [boundary_psi])
        return hv.Curve((r, z)).opts(
            color="red",
            line_width=4,
            show_legend=False,
            hover_tooltips=[("", "Separatrix")],
        ) * contour.opts(self.CONTOUR_OPTS)

    @pn.depends("wall", "display_settings.show_vacuum_vessel")
    def _plot_vacuum_vessel(self):
        """Generates path for inner and outer vacuum vessel.

        Returns:
            Holoviews path containing the geometry.
        """
        paths = []
        if self.display_settings.show_vacuum_vessel and self.wall is not None:
            for unit in self.wall.description_2d[0].vessel.unit:
                name = str(unit.name)
                annular = unit.annular
                if len(annular.centreline.r):
                    paths.append((annular.centreline.r, annular.centreline.z, name))
                else:
                    paths.append(
                        (annular.outline_inner.r, annular.outline_inner.z, name)
                    )
                    paths.append(
                        (annular.outline_outer.r, annular.outline_outer.z, name)
                    )
        return _geometry_paths(paths)

    @pn.depends("communicator.mesh", "display_settings.show_mesh")
    def _plot_mesh(self):
        """The edges of the triangles of the mesh of NICE, below the other layers."""
        # Using hv.Segments rather than hv.TriMesh, as TriMesh is much heavier to load
        # for large meshes
        segments = np.empty((0, 4))
        mesh = self.communicator.mesh
        if self.display_settings.show_mesh and mesh is not None:
            segments = mesh.segments
        return hv.Segments(segments).opts(
            color="gray", line_width=0.5, alpha=0.5, show_legend=False
        )

    @pn.depends("wall", "display_settings.show_wall")
    def _plot_wall(self):
        """Generates path for limiter and divertor.

        Returns:
            Holoviews path containing the geometry.
        """
        paths = []
        if self.display_settings.show_wall and self.wall is not None:
            for unit in self.wall.description_2d[0].limiter.unit:
                name = str(unit.name)
                r_vals = unit.outline.r
                z_vals = unit.outline.z
                paths.append((r_vals, z_vals, name))
        return _geometry_paths(paths)

    @pn.depends("wall", "display_settings.show_plasma_facing_components")
    def _plot_components(self):
        """Generates paths for the plasma facing components, which a machine
        describes alongside the limiter it is computed with.

        Returns:
            Holoviews path containing the geometry.
        """
        paths = []
        if (
            self.display_settings.show_plasma_facing_components
            and self.wall is not None
        ):
            # The first description is the limiter the equilibrium is computed with
            for description in list(self.wall.description_2d)[1:]:
                for unit in description.limiter.unit:
                    outline = unit.outline
                    paths.append(
                        (outline.r, outline.z, str(unit.description or unit.name))
                    )
        return _geometry_paths(paths, color="gray", line_width=1)

    @pn.depends("pf_passive", "display_settings.show_passive_structures")
    def _plot_passive_structures(self):
        """Generates paths for the passive conducting structures.

        Returns:
            Holoviews path containing the geometry.
        """
        paths = []
        if (
            self.display_settings.show_passive_structures
            and self.pf_passive is not None
        ):
            paths = [
                (*_element_outline(element.geometry, loop.name), str(loop.name))
                for loop in self.pf_passive.loop
                for element in loop.element
            ]
        return _geometry_paths(paths, color="darkgray")

    @pn.depends("iron_core", "display_settings.show_iron_core")
    def _plot_iron_core(self):
        """Generates paths for the iron core segments.

        Returns:
            Holoviews path containing the geometry.
        """
        paths = []
        if self.display_settings.show_iron_core and self.iron_core is not None:
            paths = [
                (*_element_outline(segment.geometry, segment.name), str(segment.name))
                for segment in self.iron_core.segment
            ]
        return _geometry_paths(paths, color="saddlebrown")

    def _plot_xo_points(self):
        """Plots X-points and O-points from the equilibrium.

        Returns:
            Scatter plots of X and O points.
        """
        o_points = []
        x_points = []
        equilibrium = self.communicator.equilibrium
        if self.display_settings.show_xo and equilibrium is not None:
            for node in equilibrium.time_slice[0].contour_tree.node:
                point = (node.r, node.z)
                if node.critical_type == 1:
                    x_points.append(point)
                elif node.critical_type == 0 or node.critical_type == 2:
                    o_points.append(point)

        o_scatter = hv.Points(o_points, kdims=["r", "z"]).opts(
            marker="o",
            size=10,
            color="black",
            show_legend=False,
            hover_tooltips=[("O-point (R, Z)", "@r{0.000} m, @z{0.000} m")],
        )
        x_scatter = hv.Points(x_points, kdims=["r", "z"]).opts(
            marker="x",
            size=10,
            color="black",
            show_legend=False,
            hover_tooltips=[("X-point (R, Z)", "@r{0.000} m, @z{0.000} m")],
        )
        return o_scatter * x_scatter

    def _plot_strike_points(self):
        """Plots the strike points"""
        points = []
        equilibrium = self.communicator.equilibrium
        if self.display_settings.show_strike_points and equilibrium is not None:
            for node in equilibrium.time_slice[0].contour_tree.node:
                levelset = node.levelset
                if node.critical_type == 1 and len(levelset.r) > 1:
                    points += [
                        (levelset.r[0], levelset.z[0]),
                        (levelset.r[-1], levelset.z[-1]),
                    ]
        return hv.Points(points, kdims=["r", "z"]).opts(
            marker="square",
            size=10,
            color="red",
            show_legend=False,
            hover_tooltips=[("Strike point (R, Z)", "@r{0.000} m, @z{0.000} m")],
        )

    def _plot_clearance_gaps(self):
        """Plots the gaps of the target shape in blue and of the resulting shape in
        red, from the points they are measured from to the boundary."""
        gaps = MACHINE_GAPS.get(self.nice_settings.machine_preset)
        shape = self.plasma_shape
        equilibrium = self.communicator.equilibrium
        target, result = [], []
        if gaps is not None:
            if self.display_settings.show_target_gaps and self.has_target():
                inputs = gaps.shape_inputs(shape.target_x_points)
                target = gaps.measure(shape.outline_r, shape.outline_z, **inputs)
            if self.display_settings.show_result_gaps and self.communicator.converged:
                time_slice = equilibrium.time_slice[0]
                inputs = gaps.gap_inputs(time_slice, self.communicator.mesh.psi_contour)
                result = gaps.measure(**inputs)
        return self._plot_measured_gaps(gaps, target, "blue") * (
            self._plot_measured_gaps(gaps, result, "red")
        )

    def _plot_measured_gaps(self, gaps, measured, color):
        """Plots measured gaps as a dashed line from the point they are measured from,
        labelled with their symbol, to the point they are measured to.

        Args:
            gaps: The MachineGaps the gaps were measured with.
            measured: The MeasuredGap of each gap.
            color: The colour to plot them in.
        """
        rows = []
        for gap in measured:
            symbol, unit, name = gaps.GAP_METADATA[gap.key]
            if gap.distance is None:
                distance = "—"
            elif unit == "m":
                distance = f"{gap.distance:.4g} m"
            else:
                distance = f"{gap.distance * 100:.3g} cm"
            rows.append(
                {
                    "r": gap.orig[0],
                    "z": gap.orig[1],
                    "r_target": gap.target[0],
                    "z_target": gap.target[1],
                    "name": name,
                    "symbol": symbol,
                    "distance": distance,
                }
            )
        vdims = ["name", "symbol", "distance"]
        tooltips = [("Gap", "@name (@symbol)"), ("Distance", "@distance")]
        origins = hv.Points(rows, kdims=["r", "z"], vdims=vdims).opts(
            color=color,
            size=8,
            marker="diamond",
            hover_tooltips=[*tooltips, ("Location (R, Z)", "@r{0.000} m, @z{0.000} m")],
            show_legend=False,
        )
        targets = hv.Points(rows, kdims=["r_target", "z_target"], vdims=vdims).opts(
            color=color, size=5, hover_tooltips=tooltips, show_legend=False
        )
        lines = hv.Segments(
            rows, kdims=["r", "z", "r_target", "z_target"], vdims=vdims
        ).opts(
            color=color,
            line_dash="dashed",
            line_width=2,
            hover_tooltips=tooltips,
            show_legend=False,
        )
        labels = hv.Labels(rows, kdims=["r", "z"], vdims=["symbol"]).opts(
            text_font_size="10pt",
            text_color=color,
            text_baseline="bottom",
            text_font_style="bold",
        )
        return origins * targets * lines * _no_hover(labels)

    def __panel__(self):
        return self.panel_layout
