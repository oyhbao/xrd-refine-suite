"""Crystallite size and micro-strain from line broadening.

The two workhorses for a lab diffractometer are implemented with explicit
conventions, because most reviewer complaints about "Scherrer size" come
from a mismatch of conventions rather than from the data:

* beta is always the FWHM expressed in radians on the 2-theta scale;
* the instrumental broadening must be removed *before* the analysis; the
  correction mode (quadrature for Gaussian, linear for Lorentzian) is a
  named argument, never an implicit choice;
* the Scherrer constant K is part of the result, not buried in the code.

Williamson-Hall analysis is a linear fit of ``beta*cos(theta)`` against
``sin(theta)``; its intercept gives the size and its slope the strain.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

import numpy as np

from .peaks import PeakFit


def fwhm_to_radians(fwhm_deg: float) -> float:
    return float(np.deg2rad(fwhm_deg))


def correct_instrumental(
    fwhm_obs_deg: float,
    fwhm_inst_deg: float,
    *,
    mode: str = "quadrature",
) -> float:
    """Remove instrumental broadening from an observed FWHM.

    ``mode="quadrature"`` assumes Gaussian profiles and is the standard
    choice when the instrument function is close to Gaussian; ``mode="linear"``
    is appropriate for purely Lorentzian broadening.  Both return degrees.
    """
    if fwhm_inst_deg < 0:
        raise ValueError("instrumental FWHM cannot be negative")
    if fwhm_inst_deg == 0:
        return float(fwhm_obs_deg)
    if mode == "quadrature":
        value = fwhm_obs_deg**2 - fwhm_inst_deg**2
        return float(np.sqrt(max(value, 0.0)))
    if mode == "linear":
        return float(max(fwhm_obs_deg - fwhm_inst_deg, 0.0))
    raise ValueError("mode must be 'quadrature' or 'linear'")


def scherrer_size(
    fwhm_deg: float,
    two_theta_deg: float,
    wavelength: float,
    *,
    K: float = 0.9,
) -> float:
    """Apparent crystallite size in Angstrom from the Scherrer equation.

    ``D = K * lambda / (beta * cos(theta))`` with ``beta`` in radians.

    K = 0.9 is the conventional value for spherical crystallites with
    cubic symmetry; report the value you used.
    """
    theta = np.deg2rad(two_theta_deg / 2.0)
    beta = np.deg2rad(fwhm_deg)
    if beta <= 0 or np.cos(theta) <= 0:
        return float("nan")
    return float(K * wavelength / (beta * np.cos(theta)))


@dataclass
class WilliamsonHallResult:
    """Linear Williamson-Hall fit."""

    size_A: float
    size_esd: float
    strain: float
    strain_esd: float
    r_squared: float
    n_points: int
    slope: float
    intercept: float
    x: np.ndarray
    y: np.ndarray
    fit_x: np.ndarray
    fit_y: np.ndarray
    K: float

    def to_dict(self) -> dict:
        return {
            "size_A": self.size_A,
            "size_esd": self.size_esd,
            "strain": self.strain,
            "strain_esd": self.strain_esd,
            "r_squared": self.r_squared,
            "n_points": self.n_points,
            "slope": self.slope,
            "intercept": self.intercept,
            "K": self.K,
        }


def williamson_hall(
    peaks: Sequence[PeakFit],
    wavelength: float,
    *,
    K: float = 0.9,
    min_points: int = 3,
) -> WilliamsonHallResult:
    """Williamson-Hall size/strain analysis.

    ``beta*cos(theta) = K*lambda/D + 4*epsilon*sin(theta)``

    The input peaks must already be corrected for instrumental broadening
    (see :func:`correct_instrumental`).
    """
    if len(peaks) < min_points:
        raise ValueError(f"Williamson-Hall needs at least {min_points} peaks")

    two_theta = np.array([p.center for p in peaks], dtype=float)
    fwhm_deg = np.array([p.fwhm for p in peaks], dtype=float)
    theta = np.deg2rad(two_theta / 2.0)
    beta = np.deg2rad(fwhm_deg)

    x = np.sin(theta)
    y = beta * np.cos(theta)

    design = np.vstack([x, np.ones_like(x)]).T
    slope, intercept = np.linalg.lstsq(design, y, rcond=None)[0]

    resid = y - (slope * x + intercept)
    ss_res = float(np.sum(resid**2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")

    dof = max(len(x) - 2, 1)
    s2 = ss_res / dof
    try:
        cov = np.linalg.pinv(design.T @ design) * s2
        slope_esd, intercept_esd = float(np.sqrt(cov[0, 0])), float(np.sqrt(cov[1, 1]))
    except np.linalg.LinAlgError:  # pragma: no cover
        slope_esd = intercept_esd = float("nan")

    if intercept <= 0:
        size = float("inf")
        size_esd = float("nan")
    else:
        size = float(K * wavelength / intercept)
        size_esd = float(size * intercept_esd / intercept) if np.isfinite(intercept_esd) else float("nan")

    strain = float(slope / 4.0)
    strain_esd = float(slope_esd / 4.0)

    order = np.argsort(x)
    return WilliamsonHallResult(
        size_A=size,
        size_esd=size_esd,
        strain=strain,
        strain_esd=strain_esd,
        r_squared=r2,
        n_points=int(len(x)),
        slope=float(slope),
        intercept=float(intercept),
        x=x,
        y=y,
        fit_x=x[order],
        fit_y=(slope * x + intercept)[order],
        K=K,
    )


@dataclass
class CagliotiResult:
    """Caglioti resolution function ``FWHM^2 = U*tan^2(t) + V*tan(t) + W``."""

    U: float
    V: float
    W: float
    r_squared: float
    n_points: int

    def fwhm(self, two_theta_deg: np.ndarray) -> np.ndarray:
        t = np.tan(np.deg2rad(np.asarray(two_theta_deg, dtype=float) / 2.0))
        return np.sqrt(np.clip(self.U * t**2 + self.V * t + self.W, 1e-12, None))


def caglioti_fit(peaks: Sequence[PeakFit]) -> CagliotiResult:
    """Fit the Caglioti U, V, W parameters to a standard's peak widths."""
    if len(peaks) < 3:
        raise ValueError("Caglioti fit needs at least three peaks")
    two_theta = np.array([p.center for p in peaks], dtype=float)
    fwhm = np.array([p.fwhm for p in peaks], dtype=float)
    t = np.tan(np.deg2rad(two_theta / 2.0))

    design = np.vstack([t**2, t, np.ones_like(t)]).T
    coef, *_ = np.linalg.lstsq(design, fwhm**2, rcond=None)
    model = design @ coef
    ss_res = float(np.sum((fwhm**2 - model) ** 2))
    ss_tot = float(np.sum((fwhm**2 - np.mean(fwhm**2)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    return CagliotiResult(float(coef[0]), float(coef[1]), float(coef[2]), r2, int(len(t)))


def instrument_corrected_peaks(
    peaks: Iterable[PeakFit],
    instrument_fwhm_deg: float,
    *,
    mode: str = "quadrature",
) -> List[PeakFit]:
    """Return copies of ``peaks`` with instrumental broadening removed."""
    from dataclasses import replace

    out: List[PeakFit] = []
    for peak in peaks:
        corrected = correct_instrumental(peak.fwhm, instrument_fwhm_deg, mode=mode)
        out.append(replace(peak, fwhm=corrected))
    return out


def size_strain_summary(
    peaks: Sequence[PeakFit],
    wavelength: float,
    *,
    K: float = 0.9,
) -> dict:
    """Compact dictionary combining Scherrer and Williamson-Hall results."""
    scherrer = [
        scherrer_size(p.fwhm, p.center, wavelength, K=K) for p in peaks
    ]
    wh = williamson_hall(peaks, wavelength, K=K)
    return {
        "scherrer_size_per_peak_A": scherrer,
        "scherrer_median_A": float(np.median(scherrer)) if scherrer else float("nan"),
        "williamson_hall": wh.to_dict(),
    }
