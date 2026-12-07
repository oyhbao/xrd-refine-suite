"""Background subtraction, K-alpha2 stripping and smoothing.

Every routine returns a new :class:`~xrdrefine.pattern.Pattern` (or a plain
array) and never mutates its input, which keeps the raw counts intact for
the Rietveld stage and for provenance hashing.
"""

from __future__ import annotations

from typing import Optional, Tuple

import numpy as np
from scipy.signal import savgol_filter

from .pattern import CU_KA1, CU_KA2, Pattern


# ----------------------------------------------------------------------
# SNIP background
# ----------------------------------------------------------------------
def snip_background(
    intensity: np.ndarray,
    *,
    iterations: int = 40,
    decreasing: bool = True,
) -> np.ndarray:
    """Statistics-sensitive Non-linear Iterative Peak-clipping (SNIP).

    The classic Ryan et al. (1988) algorithm: the spectrum is transformed to
    a domain where Poisson noise becomes additive, then iteratively clipped
    with a shrinking window so that sharp Bragg peaks are removed while the
    slowly varying background survives.

    Parameters
    ----------
    intensity:
        Raw counts.  Negative values are clipped to a small positive floor.
    iterations:
        Largest clipping window in channels.  For a 0.02 deg step and a
        laboratory diffractometer, 30-60 is a sensible range.
    decreasing:
        Start from the widest window and shrink (standard SNIP).  ``False``
        reproduces the "increasing" variant.
    """
    y = np.asarray(intensity, dtype=float)
    if y.ndim != 1:
        raise ValueError("intensity must be 1-D")
    if y.size < 3:
        raise ValueError("SNIP needs at least three points")
    if iterations < 1:
        raise ValueError("iterations must be >= 1")

    y = np.maximum(y, 1e-6)
    z = np.log(np.log(np.sqrt(y + 1.0) + 1.0) + 1.0)

    max_window = min(iterations, (z.size - 1) // 2)
    windows = range(max_window, 0, -1) if decreasing else range(1, max_window + 1)

    for w in windows:
        left = np.empty_like(z)
        right = np.empty_like(z)
        left[w:] = z[:-w]
        left[:w] = z[:w]
        right[:-w] = z[w:]
        right[-w:] = z[-w:]
        z = np.minimum(z, 0.5 * (left + right))

    background = (np.expm1(np.expm1(z))) ** 2 - 1.0
    return np.maximum(background, 0.0)


# ----------------------------------------------------------------------
# Polynomial background (Jade's "Fit Background", F4)
# ----------------------------------------------------------------------
def polynomial_background(
    two_theta: np.ndarray,
    intensity: np.ndarray,
    *,
    order: int = 6,
    n_iter: int = 12,
    sigma_clip: float = 2.0,
) -> np.ndarray:
    """Iteratively clipped polynomial fitted to the lower envelope.

    This mirrors the workflow researchers use in Jade (``Analyze -> Fit
    Background`` with a 6-8 term polynomial): fit, discard points that sit
    well above the fit (Bragg peaks), refit until the mask stabilises.
    """
    x = np.asarray(two_theta, dtype=float)
    y = np.asarray(intensity, dtype=float)
    if x.size != y.size:
        raise ValueError("two_theta and intensity differ in length")
    if order < 0:
        raise ValueError("order must be >= 0")
    if x.size <= order + 1:
        raise ValueError("not enough points for the requested polynomial order")

    # Start from the lower half, which contains no strong Bragg peaks.
    mask = y <= np.percentile(y, 55.0)
    if mask.sum() < order + 2:
        mask = np.ones_like(y, dtype=bool)

    coef = np.polyfit(x[mask], y[mask], order)
    for _ in range(n_iter):
        fit = np.polyval(coef, x)
        resid = y - fit
        spread = 1.4826 * np.median(np.abs(resid - np.median(resid)))
        spread = max(spread, 1e-9)
        new_mask = resid < sigma_clip * spread
        if new_mask.sum() < order + 2:
            break
        if np.array_equal(new_mask, mask):
            break
        mask = new_mask
        coef = np.polyfit(x[mask], y[mask], order)

    return np.polyval(coef, x)


# ----------------------------------------------------------------------
# K-alpha2 stripping (Rachinger)
# ----------------------------------------------------------------------
def strip_ka2(
    pattern: Pattern,
    *,
    wavelength1: float = CU_KA1,
    wavelength2: float = CU_KA2,
    ratio: float = 0.5,
) -> Pattern:
    """Remove the K-alpha2 component with Rachinger's recursive method.

    At a given observed angle ``x`` the K-alpha2 contribution comes from the
    K-alpha1 intensity at the *smaller* angle ``x1`` satisfying
    ``sin(x1/2) = (lambda1/lambda2) * sin(x/2)``.  The corrected intensity is
    therefore built from low angle to high angle::

        I1(x) = I_obs(x) - ratio * I1(x1(x))

    The input pattern must be on a 2-theta axis.
    """
    if pattern.x_kind != "2theta":
        raise ValueError("K-alpha2 stripping requires a 2theta pattern")
    if not (wavelength2 > wavelength1 > 0):
        raise ValueError("wavelength2 must exceed wavelength1")
    if not (0.0 <= ratio < 1.0):
        raise ValueError("ratio must be in [0, 1)")

    x = pattern.two_theta
    y = pattern.intensity
    theta = np.deg2rad(x / 2.0)
    s1 = np.clip((wavelength1 / wavelength2) * np.sin(theta), -1.0, 1.0)
    x1 = 2.0 * np.rad2deg(np.arcsin(s1))

    corrected = y.astype(float).copy()
    x_min = float(x[0])
    for i in range(x.size):
        partner = x1[i]
        if partner >= x_min:
            corrected[i] = y[i] - ratio * float(np.interp(partner, x, corrected))
        else:
            corrected[i] = y[i]

    return Pattern(
        x,
        corrected,
        None,
        {
            **pattern.metadata,
            "ka2_stripped": True,
            "wavelength1": wavelength1,
            "wavelength2": wavelength2,
        },
    )


# ----------------------------------------------------------------------
# Smoothing
# ----------------------------------------------------------------------
def smooth(
    pattern: Pattern,
    *,
    window: int = 9,
    order: int = 3,
) -> Pattern:
    """Savitzky-Golay smoothing (preserves peak height and area)."""
    if window % 2 == 0:
        window += 1
    if window >= pattern.n_points:
        raise ValueError("window must be smaller than the number of points")
    y = savgol_filter(pattern.intensity, window_length=window, polyorder=order)
    return Pattern(
        pattern.two_theta,
        y,
        None,
        {**pattern.metadata, "smoothed": {"window": window, "order": order}},
    )


# ----------------------------------------------------------------------
# Convenience wrapper
# ----------------------------------------------------------------------
def remove_background(
    pattern: Pattern,
    *,
    method: str = "snip",
    **kwargs,
) -> Tuple[Pattern, np.ndarray]:
    """Subtract a background and return both the corrected pattern and it.

    Parameters
    ----------
    method:
        ``"snip"`` (default), ``"poly"`` or ``"none"``.
    """
    if method == "none":
        bg = np.zeros_like(pattern.intensity)
    elif method == "snip":
        bg = snip_background(pattern.intensity, **kwargs)
    elif method == "poly":
        order = kwargs.pop("order", 6)
        bg = polynomial_background(
            pattern.two_theta, pattern.intensity, order=order, **kwargs
        )
    else:
        raise ValueError(f"unknown background method {method!r}")

    corrected = Pattern(
        pattern.two_theta,
        pattern.intensity - bg,
        pattern.sigma,
        {
            **pattern.metadata,
            "background_method": method,
            "background_params": {k: v for k, v in kwargs.items()},
        },
    )
    return corrected, bg


def baseline_statistics(pattern: Pattern) -> dict:
    """Summary numbers used to sanity-check a background choice."""
    y = pattern.intensity
    return {
        "n": pattern.n_points,
        "min": float(np.min(y)),
        "max": float(np.max(y)),
        "median": float(np.median(y)),
        "noise": pattern.noise_level(),
    }
