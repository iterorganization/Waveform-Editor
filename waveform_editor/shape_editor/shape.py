"""The shape of a plasma boundary, from a parameterisation or an equilibrium."""

from typing import NamedTuple

import numpy as np

from waveform_editor.shape_editor.plasma_shape_calc import compute_outline_from_params


class Shape(NamedTuple):
    """A plasma boundary: its outline, and the (r, z) of its x-points if known."""

    r: list
    z: list
    x_points: list

    @classmethod
    def from_params(cls, params):
        """The shape of the parameterisation, with its x-points, the upper one last.

        Args:
            params: The arguments of compute_outline_from_params.
        """
        r, z = compute_outline_from_params(**params)
        x_points = [(params["rx"], params["zx"])]
        if params["rx_upper"] is not None:
            x_points.append((params["rx_upper"], params["zx_upper"]))
        return cls(r, z, x_points)

    @classmethod
    def from_equilibrium(cls, equilibrium):
        """The boundary of an equilibrium, with at most two of its x-points.

        Raises:
            ValueError: If the equilibrium has no boundary outline.
        """
        time_slice = equilibrium.time_slice[0]
        outline = time_slice.boundary.outline
        r, z = np.asarray(outline.r), np.asarray(outline.z)
        if r.size < 3:
            raise ValueError("The equilibrium has no boundary outline")
        # The primary x-point is node 1, see the Data Dictionary, and another one on
        # the boundary makes a double null
        x_points = [
            (float(node.r), float(node.z))
            for i, node in enumerate(time_slice.contour_tree.node)
            if node.critical_type == 1
            and (i == 1 or np.hypot(r - node.r, z - node.z).min() < 0.01)
        ][:2]
        return cls(list(r), list(z), x_points)
