from dataclasses import dataclass

import param
from ruamel.yaml.comments import CommentedMap


@dataclass(frozen=True)
class Segment:
    """A segment of a pulse, such as the ramp-up or the flat-top.

    Attributes:
        name: The name of the segment, unique within the pulse.
        duration: The duration of the segment in seconds.
    """

    name: str
    duration: float


class Segments(param.Parameterized):
    """The a series of segments of a pulse, each starting when the previous one ends."""

    start = param.Number(default=0, doc="The start time of the first segment.")
    items = param.List(default=[], item_type=Segment, doc="The segments in time order.")

    def load(self, data):
        """Load the segments from a parsed YAML list.

        Args:
            data: A list of dictionaries with a name and a duration, and for the first
                segment an optional start.
        """
        if any("start" in segment for segment in data[1:]):
            raise ValueError("Only the first segment may have a start")
        for segment in data:
            if set(segment) - {"start"} != {"name", "duration"}:
                raise ValueError(f"A segment needs a name and a duration: {segment}")
        start = data[0].get("start", 0) if data else 0
        self._set(start, [Segment(s["name"], s["duration"]) for s in data])

    def dump(self):
        """Dump the segments as a list for the YAML.

        Returns:
            A list with a dictionary per segment with its name and duration.
        """
        data = []
        for segment in self.items:
            entry = CommentedMap(name=segment.name)
            if not data and self.start:
                entry["start"] = self.start
            entry["duration"] = segment.duration
            entry.fa.set_flow_style()
            data.append(entry)
        return data

    def times(self):
        """Computes the start and end times of the segments.

        Returns:
            A list with a (name, start, end) tuple per segment, in seconds.
        """
        start = self.start
        times = []
        for segment in self.items:
            end = start + segment.duration
            times.append((segment.name, start, end))
            start = end
        return times

    def rename(self, i, name):
        """Renames the segment at index i. Segment names must be unique.

        Args:
            i: The index of the segment.
            name: The new name.
        """
        self._replace(i, Segment(name, self.items[i].duration))

    def set_duration(self, i, duration):
        """Change the duration of the segment at index i. The segments after it
        shift to ensure there are no gaps in the segments.

        Args:
            i: The index of the segment.
            duration: The new duration in seconds.
        """
        self._replace(i, Segment(self.items[i].name, duration))

    def set_start(self, i, start):
        """Change the start of the segment at index i. Only the first segment has a
        start, so for a later one this shifts the end of the previous one.

        Args:
            i: The index of the segment.
            start: The new start time in seconds.
        """
        if i == 0:
            self._set(start, self.items)
        else:
            self.set_duration(i - 1, start - self.times()[i - 1][1])

    def add(self):
        """Add a segment of 1 s at the end, named "Segment N"."""
        names = {segment.name for segment in self.items}
        i = len(self.items) + 1
        while f"Segment {i}" in names:
            i += 1
        self._set(self.start, [*self.items, Segment(f"Segment {i}", 1.0)])

    def remove(self, i):
        """Remove the segment at index i. The segments after it shift to close the gap.

        Args:
            i: The index of the segment.
        """
        self._set(self.start, self.items[:i] + self.items[i + 1 :])

    def _replace(self, i, segment):
        """Replace the segment at index i.

        Args:
            i: The index of the segment.
            segment: The segment to put in its place.
        """
        items = list(self.items)
        items[i] = segment
        self._set(self.start, items)

    def _set(self, start, items):
        """Set the segments, once they have positive durations and unique names.

        Args:
            start: The start time of the first segment in seconds.
            items: The segments in time order.
        """
        for segment in items:
            if segment.duration <= 0:
                raise ValueError(f"Segment {segment.name} needs a duration > 0")
        names = [segment.name for segment in items]
        if len(set(names)) != len(names):
            raise ValueError(f"The segment names must be unique: {names}")
        self.param.update(start=start, items=items)
