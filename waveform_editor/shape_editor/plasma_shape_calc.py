"""Pure geometry calculations for the plasma shape, with no Panel dependency."""

import math

import numpy as np
from scipy.optimize import least_squares


def x_points_from_params(params):
    """The (r, z) of the x-points of a parameterized shape, the upper one last.

    Args:
        params: The arguments of compute_outline_from_params.
    """
    if params["rx_upper"] is not None:
        return [(params["rx"], params["zx"]), (params["rx_upper"], params["zx_upper"])]
    return [(params["rx"], params["zx"])] if params.get("lower_x_point", True) else []


def _divertor_leg(midplane, x_point, n_points, angle=None):
    """The points of a divertor leg, which runs from a point on the midplane to the
    x-point along the arc that leaves the midplane vertically, or along the parabola
    that also reaches the x-point in a given direction.

    Args:
        midplane: The (r, z) the leg starts at, on the inner or outer midplane.
        x_point: The (r, z) of the x-point the leg ends at.
        n_points: Number of points of the leg, excluding its two ends.
        angle: Direction [deg] the leg leaves the x-point in, counter-clockwise from
            the outward radial direction; None for the arc.

    Returns:
        List of (r, z) along the leg, from the midplane towards the x-point.
    """
    (r_start, z_start), (rx, zx) = midplane, x_point
    dr, dz = rx - r_start, zx - z_start
    fractions = [(i + 1) / (n_points + 1) for i in range(n_points)]
    if angle is not None:
        u_r, u_z = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        # The control point is where the line from the x-point in that direction
        # meets the vertical through the midplane point
        t = (r_start - rx) / u_r if abs(u_r) > 1e-9 else -1.0
        control = (r_start, zx + t * u_z)
        if t < 0 or not min(z_start, zx) <= control[1] <= max(z_start, zx):
            control = ((r_start + rx) / 2, (z_start + zx) / 2)  # a straight leg
        return [
            (
                (1 - f) ** 2 * r_start + 2 * (1 - f) * f * control[0] + f**2 * rx,
                (1 - f) ** 2 * z_start + 2 * (1 - f) * f * control[1] + f**2 * zx,
            )
            for f in fractions
        ]
    if abs(dr) < abs(dz) * 1e-6:  # the x-point is straight above or below
        return [(r_start + f * dr, z_start + f * dz) for f in fractions]

    # The centre is where the bisector of the two points meets the midplane
    r_centre = r_start + (dr**2 + dz**2) / (2 * dr)
    radius = abs(r_centre - r_start)
    angle_start = math.atan2(0.0, r_start - r_centre)
    angle_x = math.atan2(zx - z_start, rx - r_centre)
    # The short way around, so that the leg does not run around the plasma
    sweep = (angle_x - angle_start + math.pi) % (2 * math.pi) - math.pi
    return [
        (
            r_centre + radius * math.cos(angle_start + f * sweep),
            z_start + radius * math.sin(angle_start + f * sweep),
        )
        for f in fractions
    ]


def compute_outline_from_params(
    a,
    center_r,
    center_z,
    kappa,
    delta,
    rx,
    zx,
    n_desired_bnd_points,
    rx_upper=None,
    zx_upper=None,
    lower_x_point=True,
    leg_angle_outer=None,
    leg_angle_inner=None,
):
    """Compute plasma boundary outline from parameterized shape inputs.

    Adapted from NICE, by Blaise Faugeras:
    https://gitlab.inria.fr/blfauger/nice

    Args:
        a: Minor radius.
        center_r: Plasma center major radius.
        center_z: Plasma center height.
        kappa: Elongation.
        delta: Triangularity.
        rx: X-point major radius.
        zx: X-point height.
        n_desired_bnd_points: Number of desired boundary points.
        rx_upper: Major radius of a second x-point, for a double null plasma.
        zx_upper: Height of that second x-point.
        lower_x_point: Whether the lower half runs to the x-point (rx, zx), or
            mirrors the upper half for a limiter plasma. A double null keeps both.
        leg_angle_outer: Direction [deg] the outer divertor leg leaves the lower
            x-point in, counter-clockwise from the outward radial direction (about
            20 for ITER); None for a circular arc. The legs of an upper x-point
            mirror it.
        leg_angle_inner: The same for the inner leg (about 120 for ITER).

    Returns:
        Tuple of (outline_r, outline_z) coordinate lists.
    """
    points = []
    r0, z0 = center_r, center_z
    nb_desired_point = n_desired_bnd_points

    # Calculate point distribution
    nb_point1 = (nb_desired_point - 1) // 2
    rem1 = (nb_desired_point - 1) % 2
    nb_point2 = (rem1 + nb_point1) // 2
    nb_point3 = nb_point2
    if (rem1 + nb_point1) % 2 == 1:
        nb_point1 += 1

    if rx_upper is not None:
        # A double null is four legs between the midplane and the two x-points
        x_points = [(rx, zx), (rx_upper, zx_upper)]
        n_leg = (nb_desired_point - len(x_points) - 2) // 4
        points += [(r0 - a, z0), (r0 + a, z0), *x_points]
        for x_point, sign in zip(x_points, (1, -1), strict=True):
            inner, outer = (
                None if angle is None else sign * angle
                for angle in (leg_angle_inner, leg_angle_outer)
            )
            points += _divertor_leg((r0 - a, z0), x_point, n_leg, inner)
            points += _divertor_leg((r0 + a, z0), x_point, n_leg, outer)
    else:
        # First segment: main plasma shape, all of it without an x-point
        if lower_x_point:
            theta1 = math.pi / (nb_point1 - 1)
        else:
            nb_point1, theta1 = nb_desired_point, 2 * math.pi / nb_desired_point
        asin_delta = math.asin(delta)
        for i in range(nb_point1):
            theta = i * theta1
            r = r0 + a * math.cos(theta + asin_delta * math.sin(theta))
            z = z0 + a * kappa * math.sin(theta)
            points.append((r, z))

        if lower_x_point:
            # Second and third arc: the divertor legs
            points += _divertor_leg((r0 - a, z0), (rx, zx), nb_point2, leg_angle_inner)
            points += _divertor_leg((r0 + a, z0), (rx, zx), nb_point3, leg_angle_outer)

            points.append((rx, zx))

    # Sort points by angle from centroid
    mean_r = sum(p[0] for p in points) / len(points)
    mean_z = sum(p[1] for p in points) / len(points)
    points.sort(key=lambda p: math.atan2(p[1] - mean_z, p[0] - mean_r))

    return [p[0] for p in points], [p[1] for p in points]


def compute_gaussian_weights(r, z, position, spread, height):
    """Compute an integer weight for each boundary point, following a circular
    Gaussian centred at `position` degrees around the boundary. Angles are measured
    at the boundary centroid, the same way the points are ordered.

    Args:
        r: Radial coordinates of the boundary points.
        z: Height coordinates of the boundary points.
        position: Centre of the emphasized region, in degrees.
        spread: Standard deviation of the Gaussian, in degrees.
        height: Weight at the centre of the emphasized region.

    Returns:
        List of integer weights, one per boundary point.
    """
    r = np.asarray(r)
    z = np.asarray(z)
    if r.size == 0:
        return []

    spread = max(spread, 1e-6)
    angle = np.degrees(np.arctan2(z - z.mean(), r - r.mean()))
    # The boundary is a closed curve, so the far side wraps around
    distance = np.abs((angle - position + 180) % 360 - 180)
    weights = 1 + (height - 1) * np.exp(-0.5 * (distance / spread) ** 2)
    return np.maximum(np.round(weights), 1).astype(int).tolist()


def apply_point_weights(r, z, weights):
    """Duplicate each boundary point according to its weight.

    Args:
        r: Radial coordinates of the boundary points.
        z: Height coordinates of the boundary points.
        weights: Integer weight for each point.

    Returns:
        Tuple of (weighted_r, weighted_z) with points duplicated per weight.
    """
    return np.repeat(r, weights).tolist(), np.repeat(z, weights).tolist()


def fit_shape_params(params, ranges, misfit):
    """The parameters that bring misfit closest to zero. Of the parameters that do,
    it is those closest to params, so that the shape changes no more than needed.

    Args:
        params: The arguments of compute_outline_from_params to start from.
        ranges: The (min, max) each parameter to fit stays within, by name.
        misfit: Function of the arguments of compute_outline_from_params, returning
            the misfits to bring to zero.

    Returns:
        The arguments of compute_outline_from_params of the fitted shape.
    """
    names = list(ranges)
    low, high = np.array(list(ranges.values()), dtype=float).T
    start = np.clip([params[name] for name in names], low, high)
    scale = high - low

    def residuals(x):
        fitted = {**params, **dict(zip(names, x, strict=True))}
        return np.concatenate([misfit(fitted), 1e-2 * (x - start) / scale])

    result = least_squares(residuals, start, bounds=(low, high), x_scale=scale)
    return {**params, **dict(zip(names, result.x, strict=True))}


def outline_distances(r, z, outline_r, outline_z):
    """The distance of each point to a closed outline.

    Args:
        r: Radial coordinates of the points.
        z: Height coordinates of the points.
        outline_r: Radial coordinates of the outline.
        outline_z: Height coordinates of the outline.
    """
    points = np.column_stack([r, z])
    start = np.column_stack([outline_r, outline_z])
    segment = np.roll(start, -1, axis=0) - start
    length2 = np.maximum((segment**2).sum(axis=1), 1e-30)
    along = ((points[:, None] - start[None]) * segment[None]).sum(axis=2) / length2
    closest = start[None] + np.clip(along, 0, 1)[..., None] * segment[None]
    return np.linalg.norm(points[:, None] - closest, axis=2).min(axis=1)


def fit_params_to_outline(
    outline_r, outline_z, n_points, x_points=(), leg_angles=False, lower_x_point=True
):
    """The parameters whose shape comes closest to an outline, with the x-points kept
    in place.

    Args:
        outline_r: Radial coordinates of the outline.
        outline_z: Height coordinates of the outline.
        n_points: The number of boundary points of the shape.
        x_points: The (r, z) of its x-points, the lower one first. Without, the
            lowest point of the outline is its x-point; with two, it is a double null.
        leg_angles: Whether to fit the directions the legs leave the x-point in too,
            instead of circular arcs.
        lower_x_point: Whether the shape has a lower x-point when none is given;
            without, it is a limiter shape.

    Returns:
        The fitted arguments of compute_outline_from_params, and the distances
        between the two outlines [m].
    """
    r, z = np.asarray(outline_r, dtype=float), np.asarray(outline_z, dtype=float)
    r_min, r_max, z_min, z_max = r.min(), r.max(), z.min(), z.max()
    a = (r_max - r_min) / 2
    center_r = (r_max + r_min) / 2
    center_z = z[r.argmax()]
    top = z.argmax()
    x_point = x_points[0] if x_points else (r[z.argmin()], z_min)
    upper = x_points[1] if len(x_points) > 1 else (None, None)
    lower_x_point = lower_x_point or bool(x_points)
    leg_angles = leg_angles and lower_x_point  # a limiter shape has no legs
    start = {
        "n_desired_bnd_points": n_points,
        "a": a,
        "center_r": center_r,
        "center_z": center_z,
        "kappa": max((z_max - center_z) / a, 0.1),
        "delta": float(np.clip((center_r - r[top]) / a, -0.9, 0.9)),
        "rx": x_point[0],
        "zx": x_point[1],
        "rx_upper": upper[0],
        "zx_upper": upper[1],
        "lower_x_point": lower_x_point,
        "leg_angle_outer": 20.0 if leg_angles else None,
        "leg_angle_inner": 120.0 if leg_angles else None,
    }
    ranges = {
        "a": (0.5 * a, 1.5 * a),
        "center_r": (r_min, r_max),
        "center_z": (z_min, z_max),
        "kappa": (0.1, 3),
        "delta": (-0.95, 0.95),
    }
    if upper[0] is not None:  # a double null takes its shape from its x-points instead
        del ranges["kappa"], ranges["delta"]
    if leg_angles:
        ranges |= {"leg_angle_outer": (0, 90), "leg_angle_inner": (90, 180)}

    def misfit(fitted):
        fit_r, fit_z = compute_outline_from_params(**fitted)
        return np.concatenate(
            [
                outline_distances(r, z, fit_r, fit_z),
                outline_distances(fit_r, fit_z, r, z),
            ]
        )

    fitted = fit_shape_params(start, ranges, misfit)
    return fitted, misfit(fitted)


def outline_metrics(r, z):
    """The shape of an outline, as the Data Dictionary defines it for a boundary.

    Args:
        r: Radial coordinates of the outline.
        z: Height coordinates of the outline.

    Returns:
        The elongation, triangularity (also upper and lower), geometric axis (r0,
        z0) and minor radius (a) by name.
    """
    r, z = np.asarray(r, dtype=float), np.asarray(z, dtype=float)
    a = (r.max() - r.min()) / 2
    r0 = (r.max() + r.min()) / 2
    upper = (r0 - r[z.argmax()]) / a
    lower = (r0 - r[z.argmin()]) / a
    return {
        "elongation": (z.max() - z.min()) / (2 * a),
        "triangularity": (upper + lower) / 2,
        "tri_upper": upper,
        "tri_lower": lower,
        "r0": r0,
        "z0": (z.max() + z.min()) / 2,
        "a": a,
    }
