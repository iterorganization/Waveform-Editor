from pathlib import Path

import pandas as pd
import panel as pn
import param

from waveform_editor.shape_editor.plasma_shape_calc import apply_point_weights

TABLE_CSS = (Path(__file__).parent.parent / "styles" / "points_table.css").read_text()
# The trash icon of Tabler, which the buttons use too
TRASH_ICON = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" '
    'stroke-linejoin="round"><title>Delete point</title><path d="M4 7h16M10 11v6'
    "M14 11v6M5 7l1 12a2 2 0 0 0 2 2h8a2 2 0 0 0 2 -2l1 -12"
    'M9 7v-3a1 1 0 0 1 1 -1h4a1 1 0 0 1 1 1v3"/></svg>'
)
SORT_ICON = (
    '<span class="sort"><span class="sort-up">▲</span>'
    '<span class="sort-down">▼</span></span>'
)


class WeightedPointsTable(param.Parameterized):
    """Widget for managing weighted points table for defining plasma shape."""

    COL_R = "R [m]"
    COL_Z = "Z [m]"
    COL_WEIGHT = "weight"
    MAX_WEIGHT = 5000
    COL_NUMBER = "#"
    COL_DELETE = "delete"

    points = param.DataFrame(default=pd.DataFrame(columns=[COL_R, COL_Z, COL_WEIGHT]))
    selection = param.List(default=[], doc="The rows selected in the table")

    def __init__(self):
        super().__init__()
        initial_df = pd.DataFrame(
            columns=(self.COL_NUMBER, self.COL_R, self.COL_Z, self.COL_WEIGHT)
        )
        coordinate = {
            "type": "money",  # a fixed number of decimals, and blank when empty
            "precision": 3,
            "thousand": False,
            "negativeSign": "−",
        }
        self._tabulator = pn.widgets.Tabulator(
            value=initial_df,
            editors={
                self.COL_NUMBER: None,
                self.COL_R: {"type": "number"},
                self.COL_Z: {"type": "number"},
                self.COL_WEIGHT: {"type": "number", "step": 1},
            },
            formatters={self.COL_R: coordinate, self.COL_Z: coordinate},
            titles={self.COL_WEIGHT: "Weight"},
            header_tooltips={
                self.COL_R: "Radial position of the point",
                self.COL_Z: "Height of the point",
                self.COL_WEIGHT: "How many times the point is repeated in the "
                "boundary: the higher, the closer the shape is pulled to it",
            },
            buttons={self.COL_DELETE: TRASH_ICON},
            # Selecting a row highlights its point on the plot
            selectable=True,
            sortable={self.COL_NUMBER: False},
            widths={self.COL_NUMBER: 50},
            row_height=36,
            configuration={
                "headerSortElement": SORT_ICON,
                # The empty row makes them mixed types, which are sorted as text,
                # and it stays at the bottom to add a point in
                "columns": [
                    {
                        "field": column,
                        "sorter": "number",
                        "sorterParams": {"alignEmptyValues": "bottom"},
                    }
                    for column in (self.COL_R, self.COL_Z, self.COL_WEIGHT)
                ],
            },
            stylesheets=[TABLE_CSS],
            layout="fit_columns",
            sizing_mode="stretch_width",
            max_width=600,
            # Scrolled within, rather than the panel, when there are many points
            max_height=400,
            show_index=False,
            margin=0,
            on_click=self._on_delete_click,
            on_edit=self._on_edit,
        )
        self._tabulator.param.watch(self._on_tabulator_selection, "selection")
        self._update_tabulator()

    def set_points(self, r, z, weights):
        """Replace the table contents, keeping the points in the order given.

        Args:
            r: Radial coordinates of the points.
            z: Height coordinates of the points.
            weights: How many times each point is repeated in the boundary.
        """
        rows = [
            {
                self.COL_R: round(float(rv), 3),
                self.COL_Z: round(float(zv), 3),
                self.COL_WEIGHT: self.as_weight(w),
            }
            for rv, zv, w in zip(r, z, weights, strict=True)
        ]
        self.points = pd.DataFrame(
            rows, columns=[self.COL_R, self.COL_Z, self.COL_WEIGHT]
        )
        self._update_tabulator()

    def _valid_rows(self):
        """The rows that have both coordinates filled in."""
        df = self.points.dropna(subset=[self.COL_R, self.COL_Z])
        return df[(df[self.COL_R] != "") & (df[self.COL_Z] != "")]

    def as_weight(self, value):
        """A weight as a whole number of repeats, within bounds. Points drawn on
        the plot arrive without a weight, and a weight below 1 would drop them."""
        try:
            return min(max(int(value), 1), self.MAX_WEIGHT)
        except (TypeError, ValueError):
            return 1

    def get_points(self):
        """The points entered, without weight duplication.

        Returns:
            tuple: (r, z, weights) lists, empty when no valid points are entered.
        """
        rows = self._valid_rows()
        return (
            list(rows[self.COL_R]),
            list(rows[self.COL_Z]),
            [int(w) for w in rows[self.COL_WEIGHT]],
        )

    def select(self, indices):
        """Highlight the rows of points, and scroll to them.

        Args:
            indices: The positions of the points in those of get_points.
        """
        rows = self._valid_rows().index
        self._tabulator.selection = [int(rows[i]) for i in indices if i < len(rows)]

    def selected_points(self):
        """The positions, in those of get_points, of the points of the selected
        rows."""
        rows = list(self._valid_rows().index)
        return [rows.index(i) for i in self.selection if i in rows]

    def _on_tabulator_selection(self, event):
        self.selection = event.new

    def _update_tabulator(self):
        """Update the Tabulator to reflect the current DataFrame."""
        points = self.points[[self.COL_R, self.COL_Z, self.COL_WEIGHT]]
        rows = [(n, *row) for n, row in enumerate(points.itertuples(index=False), 1)]
        # An empty row to add a point in, once the last one has its R and Z
        if not rows or "" not in rows[-1][1:3]:
            rows.append(("", "", "", 1))
        self._tabulator.value = pd.DataFrame(
            rows,
            columns=(self.COL_NUMBER, self.COL_R, self.COL_Z, self.COL_WEIGHT),
            dtype=object,  # allows mixed types
        )

    def _on_delete_click(self, event):
        if event.column == self.COL_DELETE:
            n_data_rows = len(self.points)
            if event.row < n_data_rows:
                df = self.points.copy()
                df = df.drop(index=event.row).reset_index(drop=True)
                # The rows after it move up, so the selection would be off by one
                self._tabulator.selection = []
                self.param.update(points=df)
                self._update_tabulator()

    def _on_edit(self, event):
        """Handle edits in the weighted points tabulator."""
        df = self.points.copy()
        is_empty_row = event.row >= len(df)

        # Convert columns to object dtype to allow mixed types
        for col in [self.COL_R, self.COL_Z, self.COL_WEIGHT]:
            if col in df.columns:
                df[col] = df[col].astype(object)

        value = event.value
        if event.column == self.COL_WEIGHT:
            rounded = round(value) if value is not None else None
            if rounded is None or rounded < 1 or rounded > self.MAX_WEIGHT:
                pn.state.notifications.error(
                    f"Weight must be a whole number between 1 and {self.MAX_WEIGHT}"
                )
                prev = (
                    self.points.iloc[event.row][self.COL_WEIGHT]
                    if not is_empty_row
                    else 1
                )
                self._tabulator.value.at[event.row, self.COL_WEIGHT] = prev
                self._tabulator.param.trigger("value")
                return
            if rounded != value:
                self._tabulator.value.at[event.row, self.COL_WEIGHT] = rounded
                self._tabulator.param.trigger("value")
            value = rounded

        if is_empty_row:
            new_row = {self.COL_R: "", self.COL_Z: "", self.COL_WEIGHT: 1}
            new_row[event.column] = value
            df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)
        else:
            df.at[event.row, event.column] = value

        self.points = df

        edited_row = df.iloc[event.row]
        is_last_row = event.row == len(df) - 1
        row_now_complete = edited_row[self.COL_R] != "" and edited_row[self.COL_Z] != ""
        if is_last_row and row_now_complete:
            self._update_tabulator()

    def get_outline_coordinates(self):
        """Generate outline coordinates from weighted points.

        Returns:
            tuple: (outline_r, outline_z) lists of coordinates, or (None, None) if
                no valid points have been entered yet
        """
        r, z, weights = self.get_points()
        if not r:
            return None, None
        return apply_point_weights(r, z, weights)

    def __panel__(self):
        return self._tabulator
