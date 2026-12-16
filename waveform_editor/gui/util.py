import asyncio
import xml.etree.ElementTree as ET
from pathlib import Path

import imas
import panel as pn
import param
from panel.custom import JSComponent
from panel.viewable import Viewer

STYLES = [(Path(__file__).parent / "styles" / "styles.css").read_text()]
CARD_CSS = (Path(__file__).parent / "styles" / "property_card.css").read_text()
SLIDER_CSS = (Path(__file__).parent / "styles" / "slider_row.css").read_text()


def set_xml_parameter(xml_params, name, value):
    """Set a NICE parameter, adding it if it is not in the parameter file."

    Args:
        xml_params: XML representing configuration parameters, updated in-place.
        name: Name of the parameter.
        value: Value to set it to.
    """
    parameter = xml_params.find(name)
    if parameter is None:
        parameter = ET.SubElement(xml_params, name)
    parameter.text = str(value)


# Pixels wide of a slider or number input, which are put side by side where there is
# room for them
INPUT_WIDTH = 320
# The line under or above a title
HR = "<hr style='margin:4px 0 8px 0;border-color:#dee2e6;'>"


def card(title, *children, beside_title=(), **params):
    """A box with a title above a line, holding one part of a panel.

    Args:
        title: The title, or a reactive expression of it.
        children: What the box holds.
        beside_title: What is shown right of the title.
        params: Parameters of the box.
    """
    params.setdefault("sizing_mode", "stretch_width")
    params.setdefault("margin", (0, 0, 12, 0))
    return pn.Column(
        pn.Row(
            pn.pane.HTML(
                pn.rx("<b>{}</b>").format(title), sizing_mode="stretch_width", margin=0
            ),
            *beside_title,
            sizing_mode="stretch_width",
            margin=0,
        ),
        pn.pane.HTML(
            HR,
            sizing_mode="stretch_width",
            margin=0,
        ),
        *children,
        css_classes=["property-card", *params.pop("css_classes", [])],
        stylesheets=[CARD_CSS],
        **params,
    )


def group(title, *children, visible=True):
    """A shaded box with a title, holding inputs that belong together."""
    return pn.Column(
        pn.pane.HTML(f"<b>{title}</b>", margin=(0, 0, 6, 0)),
        *children,
        css_classes=["input-group"],
        stylesheets=[CARD_CSS],
        sizing_mode="stretch_width",
        margin=0,
        visible=visible,
    )


def side_by_side(*columns, **params):
    """Columns of groups next to each other, or below each other when narrow."""
    return pn.FlexBox(
        *(
            pn.Column(
                *column,
                styles={"flex": "1 1 400px", "min-width": "0", "gap": "12px"},
                margin=0,
            )
            for column in columns
        ),
        gap="12px",
        sizing_mode="stretch_width",
        margin=0,
        **params,
    )


def slider_row(slider, label, symbol, unit, reference):
    """An editable slider on one line: its label, slider, number input and unit.

    Args:
        slider: The editable slider, of which the parts are laid out.
        label: What it sets.
        symbol: HTML of the symbol of what it sets.
        unit: The unit of the value.
        reference: The value to mark on the slider, or a reactive expression of it.
            None for no mark.
    """

    def mark(reference, start, end):
        if reference is None or not start <= reference <= end:
            return {}
        position = 100 * (reference - start) / (end - start)
        return {"--reference": f"{position:.2f}%", "--reference-opacity": "1"}

    track, number = slider._slider, slider._value_edit
    track.param.update(
        styles=pn.bind(mark, reference, track.param.start, track.param.end),
        stylesheets=[SLIDER_CSS],
        align="center",
        margin=(0, 10, 0, 6),
    )
    number.param.update(
        css_classes=[],
        stylesheets=[SLIDER_CSS],
        sizing_mode=None,
        width=84,
        align="center",
    )
    return pn.Row(
        pn.pane.HTML(f"{label} <i>{symbol}</i>", width=155, align="center", margin=0),
        track,
        number,
        pn.pane.HTML(unit, width=24, align="center", margin=(0, 0, 0, 8)),
        sizing_mode="stretch_width",
        margin=(0, 0, 8, 0),
    )


class FormattedEditableFloatSlider(pn.widgets.EditableFloatSlider):
    def __init__(self, format="1[.]000", **params):
        super().__init__(format=format, **params)


class EquilibriumInput(Viewer):
    """A URI of an equilibrium IDS and one of the times it holds a slice for."""

    uri = param.String(label="URI of the equilibrium IDS")
    occurrence = param.Integer(default=0, bounds=(0, None), label="Occurrence")
    time = param.Number(label="Time slice of the input equilibrium IDS")
    times = param.List(default=[], doc="The times the IDS holds a slice for")
    load = param.Event(label="Load")
    reading = param.Boolean(doc="Whether an IDS is being read, which spins this input")
    step = param.Number(default=0.01, doc="A step of about one slice for the input")
    typed_time = param.Number(
        default=0.0, allow_None=True, doc="A time typed in, snapped to a slice"
    )

    def __panel__(self):
        return pn.Column(
            pn.pane.HTML("<b>Equilibrium IDS source</b>", margin=(0, 0, 6, 0)),
            pn.Row(
                pn.widgets.TextInput.from_param(
                    self.param.uri,
                    name="IDS URI",
                    placeholder="imas:hdf5?path=...",
                    sizing_mode="stretch_width",
                ),
                pn.widgets.IntInput.from_param(self.param.occurrence, width=90),
                margin=0,
            ),
            pn.Row(
                pn.widgets.FloatInput.from_param(
                    self.param.typed_time,
                    name="Time [s]",
                    description="Select a specific time slice to load",
                    width=90,
                    step=self.param.step,
                    format="0[.]000",
                    margin=(0, 20, 10, 0),
                ),
                pn.widgets.DiscreteSlider.from_param(
                    self.param.time,
                    name="",
                    options=self.param.times.rx().rx.or_([0.0]),
                    show_value=False,
                    # Only once it is let go, as each time is loaded
                    throttled=True,
                    sizing_mode="stretch_width",
                    align="end",
                    margin=(0, 0, 14, 0),
                ),
                margin=0,
                visible=self.param.times.rx.bool(),
            ),
            css_classes=["property-card", "ids-source-card"],
            stylesheets=[CARD_CSS],
            sizing_mode="stretch_width",
            margin=(0, 10, 8, 0),
            loading=self.param.reading,
        )

    @param.depends("typed_time", watch=True)
    def _snap_typed_time(self):
        """Take the slice closest to a typed time, since only the times the IDS holds
        a slice for can be chosen."""
        if self.times and self.typed_time is not None:
            self.time = min(self.times, key=lambda time: abs(time - self.typed_time))
            # Show the snapped time, also when it leaves the typed time behind
            self.typed_time = self.time

    @param.depends("time", watch=True)
    async def _load_time(self):
        """Show the time of the slice in use, also when the slider set it, and load
        it for whoever is listening."""
        self.typed_time = self.time
        self.reading = True
        # The moment the browser needs to show the spinner before this session is busy
        await asyncio.sleep(0.05)
        self.param.trigger("load")
        self.reading = False

    @param.depends("uri", "occurrence", watch=True)
    async def _read_times(self):
        """Read the times the IDS holds a slice for, so that only those can be
        chosen."""
        if self.uri != self.uri.strip():
            self.uri = self.uri.strip()  # reads the times again, without the spaces
            return
        self.reading = True
        await asyncio.sleep(0.05)
        self.times = self._ids_times()
        if len(self.times) > 1:
            self.step = (self.times[-1] - self.times[0]) / (len(self.times) - 1)
        self.reading = False
        if self.times and self.time == self.times[0]:
            await self._load_time()  # the time is unchanged, so not loaded by itself
        elif self.times:
            self.time = self.times[0]

    def _ids_times(self):
        """The times of the equilibrium IDS at the URI, empty when it cannot be read.

        Returns:
            List of times.
        """
        if not self.uri:
            return []
        try:
            with imas.DBEntry(self.uri, "r") as entry:
                ids = entry.get("equilibrium", self.occurrence, lazy=True)
                return ids.time.tolist()
        except Exception as e:
            pn.state.notifications.error(f"Could not read {self.uri}: {e}")
            return []


class WarningIndicator(pn.widgets.StaticText):
    def __init__(self, tooltip="", **params):
        params.setdefault("margin", (40, 0, 0, 0))
        icon = (
            f'<span title="{tooltip}" style="cursor:help">⚠️</span>' if tooltip else "⚠️"
        )
        super().__init__(value=icon, **params)


class DragHandle(JSComponent):
    """A vertical bar to drag sideways, which reports how far it was dragged"""

    dx = param.Integer(default=0, doc="Pixels dragged to the right, 0 between drags")
    min_dx = param.Integer(default=0, doc="Furthest it can be dragged to the left")
    max_dx = param.Integer(default=0, doc="Furthest it can be dragged to the right")
    min_right = param.Integer(
        default=500, doc="Pixels to keep free right of the handle, for what is there"
    )
    room = param.List(
        default=[],
        doc="Pixels of width and height of the window, and left and top of the handle, "
        "which are None while it is hidden",
    )

    _esm = """
    export function render({ model, el }) {
      const bar = document.createElement("div")
      bar.className = "drag-handle"
      let start = null
      const moved = (e) => {
        const room = Math.max(0, window.innerWidth - model.min_right - start)
        const right = Math.min(model.max_dx, room)
        return Math.max(model.min_dx, Math.min(right, e.clientX - start))
      }
      bar.addEventListener("pointerdown", (e) => {
        start = e.clientX
        bar.setPointerCapture(e.pointerId)
        bar.classList.add("dragging")
      })
      bar.addEventListener("pointermove", (e) => {
        if (start !== null) bar.style.transform = `translateX(${moved(e)}px)`
      })
      bar.addEventListener("pointerup", (e) => {
        if (start === null) return
        model.dx = Math.round(moved(e))
        start = null
        bar.style.transform = ""
        bar.classList.remove("dragging")
      })
      el.appendChild(bar)
      // Report the room the window leaves, once laid out and after it is resized
      let timer = null
      const report = () => {
        const box = bar.getBoundingClientRect()
        const shown = box.width > 0
        model.room = [window.innerWidth, window.innerHeight,
                      shown ? box.left : null, shown ? box.top : null]
      }
      const later = () => { clearTimeout(timer); timer = setTimeout(report, 200) }
      window.addEventListener("resize", later)
      later()
      // Also once shown, which may be well after it is rendered
      new ResizeObserver(later).observe(bar)
    }
    """

    _stylesheets = [
        """
        .drag-handle {
          width: 100%;
          height: 100%;
          cursor: col-resize;
          border-left: 1px solid #dee2e6;
          border-right: 1px solid #dee2e6;
          background: #f8f9fa;
        }
        .drag-handle:hover, .drag-handle.dragging {
          background: #ced4da;
        }
        """
    ]
