import pytest

from waveform_editor.gui.shape_editor.plasma_shape import PlasmaShape
from waveform_editor.gui.shape_editor.reference_shape import ReferenceShape
from waveform_editor.settings import NiceSettings, settings
from waveform_editor.shape_editor.gaps import MACHINE_GAPS
from waveform_editor.shape_editor.gaps.iter import GAP_POINTS


def iter_default_shape():
    settings.nice.machine_preset = NiceSettings.PRESET_ITER
    shape = PlasmaShape()
    shape.reference.source = ReferenceShape.SOURCE_DEFAULT
    shape.reference.set()
    return shape


def test_strike_points_defaults():
    p = iter_default_shape().shape_params
    assert (p.strike_inner_r, p.strike_inner_z) == GAP_POINTS["gap1"]
    assert (p.strike_outer_r, p.strike_outer_z) == GAP_POINTS["gap2"]
    assert not p.strike_inner_enabled and not p.strike_outer_enabled
    assert p.strike_weight == 10 and p.strike_points() == {}


def test_strike_points_in_target():
    shape = iter_default_shape()
    p = shape.shape_params
    n = len(shape.outline_r)
    p.param.update(strike_inner_enabled=True, strike_outer_enabled=True)
    assert len(shape.outline_r) == n + 20
    assert shape.outline_r[n:] == [4.2230] * 10 + [5.5650] * 10
    assert shape.outline_z[n:] == [-3.7920] * 10 + [-4.4040] * 10
    p.param.update(strike_weight=3, strike_inner_enabled=False)
    assert shape.outline_r[n:] == [5.5650] * 3
    shape.edit_by = shape.EDIT_SLIDERS
    assert shape.outline_r[n:] == [5.5650] * 3
    p.strike_outer_enabled = False
    assert len(shape.outline_r) == n


def test_strike_points_as_free_points_and_gaps():
    shape = iter_default_shape()
    p = shape.shape_params
    p.param.update(strike_inner_enabled=True, strike_inner_z=-3.692, strike_weight=5)
    gaps = MACHINE_GAPS[NiceSettings.PRESET_ITER]
    r, z = shape.param_r, shape.param_z
    target = gaps.compute_gaps(r, z, **shape.target_gap_inputs(gaps))
    assert target["gap1"] == pytest.approx(-0.1) and target["gap2"] is None
    n = len(r)
    shape._edit_as_points()
    r, z, w = shape.points_table.get_points()
    assert (r[-1], z[-1], w[-1]) == (4.223, -3.692, 5) and len(r) == n + 1
    assert shape.target_gap_inputs(gaps)["strike_points"] == {}


def test_strike_points_without_x_point():
    shape = iter_default_shape()
    p = shape.shape_params
    inputs = p.strike_point_inputs()
    gaps = MACHINE_GAPS[NiceSettings.PRESET_ITER]
    shape.edit_by = shape.EDIT_GAPS
    p.param.update(
        strike_inner_enabled=True,
        strike_outer_enabled=True,
        strike_inner_z=-3.692,
        strike_weight=3,
    )
    strike = {"gap1": (4.223, -3.692), "gap2": GAP_POINTS["gap2"]}
    assert inputs.visible and p.strike_points() == strike
    assert shape.outline_r[-6:] == [4.2230] * 3 + [5.5650] * 3

    p.first_x_point = False  # a limiter shape
    assert not inputs.visible and p.strike_points() == {}
    assert shape.target_gap_inputs(gaps)["strike_points"] == {}
    assert (shape.outline_r, shape.outline_z) == (shape.param_r, shape.param_z)
    assert min(shape.outline_z) > -3.692
    # Its stored strike points are kept
    assert p.strike_inner_enabled and p.strike_outer_enabled
    assert (p.strike_inner_z, p.strike_weight) == (-3.692, 3)

    p.first_x_point = True
    assert inputs.visible and p.strike_points() == strike
    assert shape.target_gap_inputs(gaps)["strike_points"] == strike
    assert shape.outline_r[-6:] == [4.2230] * 3 + [5.5650] * 3


def test_strike_points_without_x_point_as_free_points():
    shape = iter_default_shape()
    p = shape.shape_params
    shape.edit_by = shape.EDIT_SLIDERS
    p.param.update(strike_inner_enabled=True, first_x_point=False)
    n = len(shape.param_r)
    assert len(shape.outline_r) == n
    shape._edit_as_points()
    assert len(shape.points_table.get_points()[0]) == n


def test_target_gaps_of_west(monkeypatch):
    monkeypatch.setattr(settings.nice, "machine_preset", NiceSettings.PRESET_WEST)
    shape = PlasmaShape()
    shape.reference.source = ReferenceShape.SOURCE_DEFAULT
    shape.reference.set()
    shape.edit_by = shape.EDIT_SLIDERS
    gaps = MACHINE_GAPS[NiceSettings.PRESET_WEST]
    inputs = shape.target_gap_inputs(gaps)
    assert inputs == {"x_points": shape.target_x_points}
    target = gaps.compute_gaps(shape.param_r, shape.param_z, **inputs)
    assert target and None not in target.values()
