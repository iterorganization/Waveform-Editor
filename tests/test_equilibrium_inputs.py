import imas
import numpy as np

from waveform_editor.gui.shape_editor.plasma_properties import PlasmaProperties
from waveform_editor.gui.shape_editor.reference_shape import ReferenceShape
from waveform_editor.gui.shape_editor.shape_params import PlasmaShapeParams

# The equilibrium paths the plasma properties read, which must exist in DD3 and DD4
PLASMA_PROPERTIES_PATHS = [
    *(path for _, path in PlasmaProperties._IDS_SCALAR_PATHS),
    "time_slice(0)/profiles_1d/psi",
    "time_slice(0)/profiles_1d/dpressure_dpsi",
    "time_slice(0)/profiles_1d/f_df_dpsi",
]


def set_reference(equilibrium):
    """The reference shape set from an equilibrium, as from a NICE result."""
    reference = ReferenceShape(on_set=lambda: None, shape_params=PlasmaShapeParams())
    reference.param.update(last_result=equilibrium, source=ReferenceShape.SOURCE_RESULT)
    reference.set()
    return reference


def test_dd3_equilibrium():
    """Check that plasma properties and reference shape can read a DD3 equilibrium."""
    eq = imas.IDSFactory("3.39.0").equilibrium()
    eq.vacuum_toroidal_field.b0 = [5.3]
    eq.time_slice.resize(1)
    for path in PLASMA_PROPERTIES_PATHS:
        eq[path]

    boundary = eq.time_slice[0].boundary
    boundary.outline.r = [1.0, 2.0, 3.0]
    boundary.outline.z = [0.0, 1.0, 0.0]
    boundary.x_point.resize(2)
    boundary.x_point[0].r, boundary.x_point[0].z = 2.0, -1.0
    boundary.x_point[1].r, boundary.x_point[1].z = 0.0, 0.0
    shape = set_reference(eq).shape
    np.testing.assert_array_equal(shape.r, [1.0, 2.0, 3.0])
    np.testing.assert_array_equal(shape.x_points, [[2.0, -1.0]])

    separatrix = eq.time_slice[0].boundary_separatrix
    separatrix.outline.r = [4.0, 5.0, 6.0]
    separatrix.outline.z = [0.0, 1.0, 0.0]
    separatrix.x_point.resize(1)
    separatrix.x_point[0].r, separatrix.x_point[0].z = 6.0, -3.0
    shape = set_reference(eq).shape
    np.testing.assert_array_equal(shape.r, [4.0, 5.0, 6.0])
    np.testing.assert_array_equal(shape.x_points, [[6.0, -3.0]])


def test_dd4_equilibrium():
    """Check that plasma properties and reference shape can read a DD4 equilibrium."""
    eq = imas.IDSFactory("4.1.1").equilibrium()
    eq.vacuum_toroidal_field.b0 = [5.3]
    eq.time_slice.resize(1)
    for path in PLASMA_PROPERTIES_PATHS:
        eq[path]

    time_slice = eq.time_slice[0]
    nodes = time_slice.contour_tree.node
    nodes.resize(3)
    nodes[1].critical_type = nodes[2].critical_type = 1
    nodes[1].r, nodes[1].z = 6.0, -3.0
    nodes[2].r, nodes[2].z = 5.0, 4.5

    # A single null: only the primary x-point is on the boundary
    outline = time_slice.boundary.outline
    outline.r, outline.z = [6.0, 7.0, 8.0], [-3.0, 0.0, 1.0]
    np.testing.assert_array_equal(set_reference(eq).shape.x_points, [[6.0, -3.0]])

    # A double null: the other x-point is on the boundary too
    outline.r, outline.z = [6.0, 7.0, 5.0], [-3.0, 0.0, 4.5]
    np.testing.assert_array_equal(
        set_reference(eq).shape.x_points, [[6.0, -3.0], [5.0, 4.5]]
    )
