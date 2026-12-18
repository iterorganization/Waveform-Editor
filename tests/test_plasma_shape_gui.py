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


def test_edit_as_points_stride():
    shape = PlasmaShape()
    shape.reference.source = ReferenceShape.SOURCE_DEFAULT
    shape.reference.set()
    shape.shape_params.weight_enabled = True
    shape.shape_params.extra_points_enabled = True
    shape.extra_points_table.set_points([9.0], [0.0], [7])
    shape._edit_as_points()
    r, z, w = shape.points_table.get_points()
    n = shape.shape_params.n_desired_bnd_points
    assert shape.is_points and len(r) == n + 1 and max(w[:n]) > 1 and w[-1] == 7

    shape.point_stride = 3
    r3, z3, w3 = shape.points_table.get_points()
    assert (r3, z3, w3) == (r[:n:3] + [9.0], z[:n:3] + [0.0], w[:n:3] + [7])
    assert len(shape.outline_r) == sum(w3)

    shape.point_stride = 1
    assert shape.points_table.get_points() == (r, z, w)


def test_stride_before_edit_as_points():
    shape = PlasmaShape()
    shape.point_stride = 3  # nothing to thin yet
    assert shape.points_table.get_points() == ([], [], [])

    shape.reference.source = ReferenceShape.SOURCE_DEFAULT
    shape.reference.set()
    shape._edit_as_points()
    r, z, w = shape.points_table.get_points()
    n = shape.shape_params.n_desired_bnd_points
    assert shape.is_points and len(r) == len(range(0, n, 3))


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
