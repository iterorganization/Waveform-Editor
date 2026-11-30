"""The mesh NICE solves on, and the poloidal flux of a NICE result on it."""

from functools import cached_property

import numpy as np
from matplotlib.figure import Figure
from matplotlib.tri import LinearTriInterpolator, Triangulation


def has_grid(equilibrium):
    """Whether an equilibrium holds the mesh of NICE"""
    grids = equilibrium.grids_ggd
    return bool(len(grids) and len(grids[0].grid) and len(grids[0].grid[0].space))


def has_flux_map(time_slice, mesh):
    """Whether NICE filled the poloidal flux of a time slice on the nodes of a mesh."""
    return mesh is not None and len(time_slice.ggd[0].psi[0].values) == len(mesh.nodes)


class NiceMesh:
    """The triangular mesh NICE solves on, read from the GGD grid of a result."""

    def __init__(self, grids_ggd):
        self.grids_ggd = grids_ggd
        objects = grids_ggd[0].grid[0].space[0].objects_per_dimension
        self.nodes = np.array([node.geometry.value for node in objects[0].object])
        self.triangles = np.array([tri.nodes.value for tri in objects[2].object])

    @cached_property
    def triangulation(self):
        """The triangles of the mesh, for matplotlib."""
        return Triangulation(*self.nodes.T, self.triangles)

    @cached_property
    def segments(self):
        """The (r0, z0, r1, z1) of each edge of the triangles, to draw the mesh."""
        edges = self.triangulation.edges
        return np.hstack([self.nodes[edges[:, 0]], self.nodes[edges[:, 1]]])

    def flux_contours(self, time_slice, levels):
        """The contours of the poloidal flux on the GGD NICE fills.

        Args:
            time_slice: The equilibrium time slice.
            levels: The number of contours, or the fluxes to contour.

        Returns:
            The matplotlib TriContourSet.
        """
        psi = time_slice.ggd[0].psi[0].values
        return Figure().add_subplot().tricontour(self.triangulation, psi, levels)

    def psi_contour(self, time_slice, level):
        """The contour of the poloidal flux on the GGD NICE fills, at a level.

        Args:
            time_slice: The equilibrium time slice.
            level: The flux to contour.

        Returns:
            List of (N, 2) arrays of (r, z), one per piece of the contour.
        """
        contour = self.flux_contours(time_slice, [level])
        return [np.asarray(piece) for piece in contour.allsegs[0] if len(piece) > 1]

    def flux_grid(self, time_slice, resolution):
        """The poloidal flux on the GGD NICE fills, interpolated linearly on the
        triangles of the mesh onto a regular grid over it.

        Args:
            time_slice: The equilibrium time slice.
            resolution: The number of grid points along r and along z.

        Returns:
            Tuple of (grid_r, grid_z, psi_grid), with NaN outside the mesh.
        """
        r, z = self.nodes.T
        grid_r = np.linspace(r.min(), r.max(), resolution)
        grid_z = np.linspace(z.min(), z.max(), resolution)
        interpolator = LinearTriInterpolator(
            self.triangulation, time_slice.ggd[0].psi[0].values
        )
        psi_grid = interpolator(*np.meshgrid(grid_r, grid_z)).filled(np.nan)
        return grid_r, grid_z, psi_grid
