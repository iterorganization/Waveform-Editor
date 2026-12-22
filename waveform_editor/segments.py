from dataclasses import dataclass

import param
from ruamel.yaml.comments import CommentedMap


@dataclass(frozen=True)
class Segment:
    """A segment of a pulse, such as the ramp-up or the flat-top."""

    name: str
    duration: float


class Segments(param.Parameterized):
    """The segments of a pulse, each starting when the previous one ends"""

    start = param.Number(default=0, doc="The start time of the first segment.")
    items = param.List(default=[], item_type=Segment, doc="The segments in time order.")

    def load(self, data):
        """Set the segments from the YAML.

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
        """The segments for the YAML, each on one line as the tendencies are."""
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
        """The (name, start, end) of each segment."""
        start = self.start
        times = []
        for segment in self.items:
            end = start + segment.duration
            times.append((segment.name, start, end))
            start = end
        return times

    def rename(self, i, name):
        """Rename segment i."""
        self._replace(i, Segment(name, self.items[i].duration))

    def set_duration(self, i, duration):
        """Change the duration of segment i. The segments after it move along."""
        self._replace(i, Segment(self.items[i].name, duration))

    def set_start(self, i, start):
        """Change the start of segment i. Only the first segment has a start, so for a
        later one this moves the end of the previous one."""
        if i == 0:
            self._set(start, self.items)
        else:
            self.set_duration(i - 1, start - self.times()[i - 1][1])

    def add(self):
        """Add a segment of 1 s at the end, with a name not used yet."""
        names = {segment.name for segment in self.items}
        i = len(self.items) + 1
        while f"Segment {i}" in names:
            i += 1
        self._set(self.start, [*self.items, Segment(f"Segment {i}", 1.0)])

    def remove(self, i):
        """Remove segment i. The segments after it move up to close the gap."""
        self._set(self.start, self.items[:i] + self.items[i + 1 :])

    def _replace(self, i, segment):
        """Replace segment i."""
        items = list(self.items)
        items[i] = segment
        self._set(self.start, items)

    def _set(self, start, items):
        """Set the segments, once they have positive durations and unique names."""
        for segment in items:
            if segment.duration <= 0:
                raise ValueError(f"Segment {segment.name} needs a duration > 0")
        names = [segment.name for segment in items]
        if len(set(names)) != len(names):
            raise ValueError(f"The segment names must be unique: {names}")
        self.param.update(start=start, items=items)
