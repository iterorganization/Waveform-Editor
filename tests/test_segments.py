import pytest

from waveform_editor.segments import Segment, Segments


@pytest.fixture
def segments():
    """A Segments object containing a ramp-up and a flat-top segment."""
    segments = Segments()
    segments.load(
        [
            {"name": "ramp-up", "start": -5, "duration": 5},
            {"name": "flat-top", "duration": 2},
        ]
    )
    return segments


def test_times(segments):
    assert segments.times() == [("ramp-up", -5, 0), ("flat-top", 0, 2)]
    assert Segments().times() == []


def test_dump(segments):
    assert segments.dump() == [
        {"name": "ramp-up", "start": -5, "duration": 5},
        {"name": "flat-top", "duration": 2},
    ]


def test_edit(segments):
    segments.set_start(0, 0)
    assert segments.times() == [("ramp-up", 0, 5), ("flat-top", 5, 7)]
    segments.set_start(1, 6)  # A later start moves the end of the previous segment
    assert segments.times() == [("ramp-up", 0, 6), ("flat-top", 6, 8)]
    segments.rename(1, "burn")
    assert segments.items[1] == Segment("burn", 2)


def test_edit_invalid(segments):
    with pytest.raises(ValueError):
        segments.set_start(1, -5)
    with pytest.raises(ValueError):
        segments.set_duration(1, 0)
    with pytest.raises(ValueError):
        segments.rename(1, "ramp-up")
    assert segments.times() == [("ramp-up", -5, 0), ("flat-top", 0, 2)]  # unchanged


def test_add_and_remove(segments):
    segments.add()
    assert segments.items[-1] == Segment("Segment 3", 1.0)
    # The start stays when the first segment goes
    segments.remove(0)
    assert segments.times() == [("flat-top", -5, -3), ("Segment 3", -3, -2)]
