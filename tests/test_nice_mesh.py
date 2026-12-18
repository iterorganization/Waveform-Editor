import imas
import numpy as np
import pytest

from tests.conftest import TEST_DD_VERSION
from waveform_editor.shape_editor.nice_mesh import NiceMesh, has_grid

# A unit square at r=1..2, split into two triangles, as NICE fills the GGD grid
NODES = [(1.0, 0.0), (2.0, 0.0), (2.0, 1.0), (1.0, 1.0)]
TRIANGLES = [(0, 1, 2), (0, 2, 3)]


@pytest.fixture
def equilibrium():
    """An equilibrium with the mesh above, and a flux equal to r on it."""
    eq = imas.IDSFactory(TEST_DD_VERSION).equilibrium()
    eq.grids_ggd.resize(1)
    eq.grids_ggd[0].grid.resize(1)
    eq.grids_ggd[0].grid[0].space.resize(1)
    objects = eq.grids_ggd[0].grid[0].space[0].objects_per_dimension
    objects.resize(3)
    objects[0].object.resize(len(NODES))
    for node, point in zip(objects[0].object, NODES, strict=True):
        node.geometry = point
    objects[2].object.resize(len(TRIANGLES))
    for triangle, nodes in zip(objects[2].object, TRIANGLES, strict=True):
        triangle.nodes = nodes
    eq.time_slice.resize(1)
    eq.time_slice[0].ggd.resize(1)
    eq.time_slice[0].ggd[0].psi.resize(1)
    eq.time_slice[0].ggd[0].psi[0].values = [r for r, _ in NODES]
    return eq


def test_has_grid(equilibrium):
    assert has_grid(equilibrium)
    assert not has_grid(imas.IDSFactory(TEST_DD_VERSION).equilibrium())
    equilibrium.grids_ggd[0].grid[0].space[0].objects_per_dimension[0].object.resize(0)
    assert not has_grid(equilibrium)


def test_mesh(equilibrium):
    mesh = NiceMesh(equilibrium.grids_ggd)
    assert np.array_equal(mesh.nodes, NODES)
    assert np.array_equal(mesh.triangles, TRIANGLES)
    assert len(mesh.segments) == 5


def test_psi_contour(equilibrium):
    mesh = NiceMesh(equilibrium.grids_ggd)
    pieces = mesh.psi_contour(equilibrium.time_slice[0], 1.5)
    assert len(pieces) == 1
    r, z = pieces[0].T
    assert np.allclose(r, 1.5)
    assert np.isclose(z.min(), 0.0) and np.isclose(z.max(), 1.0)
