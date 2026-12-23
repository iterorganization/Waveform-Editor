import math

import holoviews as hv
import panel as pn
import param
from bokeh.models import Label, Node
from panel.viewable import Viewer

from waveform_editor.segments import Segments


def plot_segments(segments):
    """The segments of the pulse, visualized behind the waveforms.

    Args:
        segments: The Segments of the globals.
    """
    times = segments.times()

    def add_segment_name_to_plot(plot, _element):
        """Add segment name in label at the bottom of the plot."""

        figure = plot.state
        figure.center = [item for item in figure.center if "segment" not in item.tags]
        for name, start, _ in times:
            label = Label(
                x=start,
                x_offset=2,
                y=Node.frame.bottom,
                y_offset=4,
                angle=math.pi / 2,  # reading upwards
                text=name,
                text_baseline="top",  # right of the start
                text_color="gray",
                text_font_size="9pt",
                tags=["segment"],
            )
            figure.add_layout(label)

    spans = hv.VSpans(
        [
            (start, end, name, end - start, 0.1 if i % 2 == 0 else 0)
            for i, (name, start, end) in enumerate(times)
        ],
        kdims=["Time (s)", "End (s)"],
        vdims=["Segment", "Duration (s)", "alpha"],
    )
    return spans.opts(
        color="gray",
        alpha="alpha",
        line_alpha=0,
        tools=["hover"],
        hover_tooltips=["Segment", "Duration (s)"],
        hooks=[add_segment_name_to_plot],
    )


class PlotterView(Viewer):
    """Class to plot multiple waveforms in view mode."""

    plotted_waveforms = param.Dict(default={})
    segments = param.ClassSelector(class_=Segments)

    def __init__(self, **params):
        super().__init__(**params)
        self.pane = pn.pane.HoloViews(sizing_mode="stretch_both")
        self.update_plot()

    @param.depends("plotted_waveforms", "segments.param", watch=True)
    def update_plot(self):
        """
        Generate curves for each selected waveform and combine them into a Holoviews
        Overlay object, and update the plot pane.
        """
        curves = []
        for waveform in self.plotted_waveforms.values():
            curve = self.plot_waveform(waveform)
            curve = curve.opts(line_width=2, framewise=True, show_legend=True)
            curves.append(curve)

        if not curves:
            curves = [self.plot_waveform(None)]

        overlay = plot_segments(self.segments) * hv.Overlay(curves)
        self.pane.object = overlay.opts(title="", show_legend=True)

    def plot_waveform(self, waveform):
        """
        Store the tendencies of a waveform into a holoviews curve.

        Args:
            waveform: The waveform to convert to a holoviews curve.

        Returns:
            A Holoviews Curve object.
        """
        # TODO: The y axis should show the units of the plotted waveform
        xlabel = "Time (s)"
        ylabel = "Value"

        if waveform is None:
            return hv.Curve(([], []), xlabel, ylabel)
        times, values = waveform.get_value()

        return hv.Curve((times, values), xlabel, ylabel, label=waveform.name)

    def __panel__(self):
        # Wrap HoloViews pane in Column to avoid update conflicts during rendering
        return pn.Column(self.pane)
