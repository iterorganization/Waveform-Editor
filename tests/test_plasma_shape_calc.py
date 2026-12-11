import numpy as np
import pytest

from waveform_editor.settings import NiceSettings
from waveform_editor.shape_editor.gaps import MACHINE_GAPS
from waveform_editor.shape_editor.plasma_shape_calc import (
    compute_outline_from_params,
    fit_params_to_outline,
    outline_distances,
)

# The ITER default shape
SHAPE = dict(
    a=1.98,
    center_r=6.21,
    center_z=0.87,
    kappa=1.58,
    delta=0.41,
    rx=5.117,
    zx=-3.414,
    n_desired_bnd_points=100,
    rx_upper=None,
    zx_upper=None,
)
FITTED = ("a", "center_r", "center_z", "kappa", "delta")


def test_fit_params_to_outline():
    r, z = compute_outline_from_params(**SHAPE)
    fitted, distances = fit_params_to_outline(r, z, 100, [(SHAPE["rx"], SHAPE["zx"])])
    assert distances.max() < 1e-3
    assert [fitted[name] for name in FITTED] == pytest.approx(
        [SHAPE[name] for name in FITTED], abs=1e-2
    )


def test_limiter_outline():
    r, z = compute_outline_from_params(**SHAPE, lower_x_point=False)
    assert len(r) == SHAPE["n_desired_bnd_points"]
    r, z = np.array(r), np.array(z)
    assert min(z) == pytest.approx(SHAPE["center_z"] - SHAPE["a"] * SHAPE["kappa"])
    assert outline_distances(r, 2 * SHAPE["center_z"] - z, r, z).max() < 1e-9
    steps = np.hypot(np.diff(r, append=r[0]), np.diff(z, append=z[0]))
    assert steps.max() < 2 * steps.mean()


def test_lower_x_point_default():
    assert compute_outline_from_params(**SHAPE) == compute_outline_from_params(
        **SHAPE, lower_x_point=True
    )


def test_fit_params_to_limiter_outline():
    r, z = compute_outline_from_params(**SHAPE, lower_x_point=False)
    fitted, distances = fit_params_to_outline(r, z, 100, lower_x_point=False)
    assert not fitted["lower_x_point"]
    assert distances.max() < 1e-3
    assert [fitted[name] for name in FITTED] == pytest.approx(
        [SHAPE[name] for name in FITTED], abs=1e-2
    )


def test_fit_shape_to_gap():
    gaps = MACHINE_GAPS[NiceSettings.PRESET_ITER]
    inputs = gaps.shape_inputs([(SHAPE["rx"], SHAPE["zx"])])
    gap4 = gaps.compute_gaps(*compute_outline_from_params(**SHAPE), **inputs)["gap4"]
    ranges = {
        "a": (1, 2.5),
        "center_r": (5, 7),
        "center_z": (0, 1.5),
        "kappa": (0, 3),
        "delta": (-1, 1),
    }
    fitted = gaps.fit_shape(SHAPE, {"gap4": gap4 + 0.03}, ranges)
    reached = gaps.compute_gaps(*compute_outline_from_params(**fitted), **inputs)
    assert reached["gap4"] == pytest.approx(gap4 + 0.03, abs=5e-3)
