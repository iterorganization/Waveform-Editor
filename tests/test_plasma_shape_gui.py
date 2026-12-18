from waveform_editor.gui.shape_editor.plasma_shape import PlasmaShape
from waveform_editor.gui.shape_editor.reference_shape import ReferenceShape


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
