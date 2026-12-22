import pandas as pd
import panel as pn
from panel.viewable import Viewer


class SegmentsEditor(Viewer):
    """A table to edit the segments of the pulse: their names, starts and durations."""

    def __init__(self, segments, **params):
        super().__init__(**params)
        self.segments = segments
        self.tabulator = pn.widgets.Tabulator(
            editors={"delete": None},
            titles={
                "delete": "🗑️",
                "name": "Name",
                "start": "Start (s)",
                "duration": "Duration (s)",
            },
            layout="fit_data_stretch",
            sizing_mode="stretch_width",
            show_index=False,
        )
        self.tabulator.on_click(self._remove, column="delete")
        self.tabulator.on_edit(self._on_edit)
        segments.param.watch(self._update_table, ["start", "items"])
        self._update_table()
        add = pn.widgets.Button(
            name="Add segment", icon="plus", on_click=lambda event: segments.add()
        )
        self.panel = pn.Column(
            pn.widgets.StaticText(value="Segments", margin=(5, 10, 0, 10)),
            self.tabulator,
            add,
        )

    def _update_table(self, *events):
        """Show the segments, with their start times."""
        times = self.segments.times()
        rows = [("🗑️", name, start, end - start) for name, start, end in times]
        columns = ("delete", "name", "start", "duration")
        self.tabulator.value = pd.DataFrame(rows, columns=columns)

    def _on_edit(self, event):
        """Change the segment of the edited cell, or undo the edit if it is invalid."""
        try:
            if event.column == "name":
                self.segments.rename(event.row, event.value)
            elif event.column == "start":
                self.segments.set_start(event.row, event.value)
            else:
                self.segments.set_duration(event.row, event.value)
        except ValueError:
            self._update_table()  # undo the edit in the table
            raise

    def _remove(self, event):
        self.segments.remove(event.row)

    def __panel__(self):
        return self.panel
