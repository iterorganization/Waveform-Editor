import pytest

from waveform_editor.segments import Segment, Segments


def segments():
    """A ramp-up from -5 s and a flat-top."""
    segments = Segments()
    segments.load(
        [
            {"name": "ramp-up", "start": -5, "duration": 5},
            {"name": "flat-top", "duration": 2},
        ]
    )
    return segments


def test_times():
    assert segments().times() == [("ramp-up", -5, 0), ("flat-top", 0, 2)]
    assert Segments().times() == []


def test_dump():
    assert segments().dump() == [
        {"name": "ramp-up", "start": -5, "duration": 5},
        {"name": "flat-top", "duration": 2},
    ]


def test_edit():
    s = segments()
    s.set_start(0, 0)
    assert s.times() == [("ramp-up", 0, 5), ("flat-top", 5, 7)]
    # A later start moves the end of the previous segment
    s.set_start(1, 6)
    assert s.times() == [("ramp-up", 0, 6), ("flat-top", 6, 8)]
    s.rename(1, "burn")
    assert s.items[1] == Segment("burn", 2)


@pytest.mark.parametrize(
    "method, value", [("set_start", -5), ("set_duration", 0), ("rename", "ramp-up")]
)
def test_edit_invalid(method, value):
    s = segments()
    with pytest.raises(ValueError):
        getattr(s, method)(1, value)
    assert s.times() == segments().times()  # unchanged


def test_add_and_remove():
    s = segments()
    s.add()
    assert s.items[-1] == Segment("Segment 3", 1.0)
    # The start stays when the first segment goes
    s.remove(0)
    assert s.times() == [("flat-top", -5, -3), ("Segment 3", -3, -2)]
