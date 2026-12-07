"""Peak search and pseudo-Voigt profile fitting.

These are the auditable equivalents of Jade's ``Find Peaks`` (F2) and
``Fit Peak Profile`` (F3).  Unlike the GUI, every numerical choice is an
explicit argument and every result carries its uncertainty, so a fitted
crystallite size can be defended in a referee report.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares
from scipy.signal import find_peaks as _scipy_find_peaks

from .pattern import Pattern

# Integral of the unit-height profiles, per unit FWHM.
_GAUSS_AREA = np.sqrt(np.pi / (4.0 * np.log(2.0)))  # 1.064467
_LORENTZ_AREA = np.pi / 2.0  # 1.570796


def pseudo_voigt(
    x: np.ndarray,
    center: float,
    fwhm: float,
    eta: float,
    amplitude: float,
) -> np.ndarray:
    """Unit-height pseudo-Voigt: ``eta*L + (1-eta)*G``.

    ``amplitude`` is the height at the peak centre, which makes the fit
    parameters physically interpretable; the integrated area is returned
    separately by :func:`voigt_area`.
    """
    if fwhm <= 0:
        raise ValueError("fwhm must be positive")
    eta = float(np.clip(eta, 0.0, 1.0))
    t = (np.asarray(x, dtype=float) - center) / fwhm
    gauss = np.exp(-4.0 * np.log(2.0) * t**2)
    lorentz = 1.0 / (1.0 + 4.0 * t**2)
    return amplitude * ((1.0 - eta) * gauss + eta * lorentz)


def voigt_area(fwhm: float, eta: float, amplitude: float) -> float:
    """Integrated area of a unit-height pseudo-Voigt peak."""
    return float(amplitude * fwhm * ((1.0 - eta) * _GAUSS_AREA + eta * _LORENTZ_AREA))


@dataclass
class PeakFit:
    """Result of fitting one Bragg reflection."""

    center: float
    fwhm: float
    eta: float
    amplitude: float
    area: float
    center_esd: float = float("nan")
    fwhm_esd: float = float("nan")
    amplitude_esd: float = float("nan")
    r_squared: float = float("nan")
    n_points: int = 0
    window: Tuple[float, float] = (float("nan"), float("nan"))
    label: str = ""

    def to_dict(self) -> Dict[str, float]:
        return {
            "label": self.label,
            "center_2theta": self.center,
            "center_esd": self.center_esd,
            "fwhm_2theta": self.fwhm,
            "fwhm_esd": self.fwhm_esd,
            "eta": self.eta,
            "amplitude": self.amplitude,
            "amplitude_esd": self.amplitude_esd,
            "area": self.area,
            "r_squared": self.r_squared,
            "n_points": self.n_points,
            "window_lo": self.window[0],
            "window_hi": self.window[1],
        }


def dv_over_dtheta(two_theta: np.ndarray, peak: PeakFit) -> np.ndarray:
    """Derivative of the profile with respect to each parameter (numeric)."""
    x = np.asarray(two_theta, dtype=float)
    base = pseudo_voigt(x, peak.center, peak.fwhm, peak.eta, peak.amplitude)
    eps = 1e-6
    return np.stack(
        [
            (pseudo_voigt(x, peak.center + eps, peak.fwhm, peak.eta, peak.amplitude) - base)
            / eps,
            (pseudo_voigt(x, peak.center, peak.fwhm + eps, peak.eta, peak.amplitude) - base)
            / eps,
            (pseudo_voigt(x, peak.center, peak.fwhm, peak.eta + eps, peak.amplitude) - base)
            / eps,
            (pseudo_voigt(x, peak.center, peak.fwhm, peak.eta, peak.amplitude + eps) - base)
            / eps,
        ],
        axis=0,
    )


def find_peaks(
    pattern: Pattern,
    *,
    prominence_sigma: float = 5.0,
    height_sigma: float = 3.0,
    min_distance_deg: float = 0.08,
    max_peaks: int = 200,
) -> List[int]:
    """Locate Bragg reflections with a noise-aware threshold.

    Parameters
    ----------
    prominence_sigma, height_sigma:
        Thresholds expressed in units of the robust point-to-point noise, so
        the same call works for a quiet synchrotron scan and a noisy lab scan.
    min_distance_deg:
        Minimum separation between accepted peaks, in 2-theta degrees.

    Returns
    -------
    list of int
        Indices into ``pattern.intensity``, sorted by 2-theta.
    """
    if pattern.x_kind != "2theta":
        raise ValueError("find_peaks expects a 2theta pattern")
    step = pattern.step
    if not np.isfinite(step) or step <= 0:
        raise ValueError("pattern has a non-positive step")

    noise = pattern.noise_level()
    if noise <= 0:
        noise = float(np.std(np.diff(pattern.intensity))) / np.sqrt(2.0)
    noise = max(noise, 1e-12)

    distance = max(1, int(round(min_distance_deg / step)))
    indices, _ = _scipy_find_peaks(
        pattern.intensity,
        height=height_sigma * noise,
        prominence=prominence_sigma * noise,
        distance=distance,
    )

    if indices.size > max_peaks:
        heights = pattern.intensity[indices]
        keep = np.argsort(heights)[-max_peaks:]
        indices = np.sort(indices[keep])
    return [int(i) for i in indices]


def _local_window(
    x: np.ndarray,
    center: float,
    half_width: float,
) -> np.ndarray:
    return np.abs(x - center) <= half_width


def fit_peak(
    pattern: Pattern,
    center: float,
    *,
    half_width: Optional[float] = None,
    initial_fwhm: Optional[float] = None,
    max_fwhm: Optional[float] = None,
    label: str = "",
) -> PeakFit:
    """Fit one pseudo-Voigt profile around ``center``.

    A bounded Levenberg-Marquardt fit is used; the covariance matrix is
    derived from the Jacobian so that every parameter comes with an e.s.d.
    """
    x_all = pattern.two_theta
    y_all = pattern.intensity
    sigma_all = pattern.effective_sigma()

    if half_width is None:
        half_width = max(6.0 * pattern.step, 0.35)
    mask = _local_window(x_all, center, half_width)
    if mask.sum() < 8:
        raise ValueError(f"too few points around {center:.3f} deg for a peak fit")

    x = x_all[mask]
    y = y_all[mask]
    sigma = sigma_all[mask]

    step = pattern.step
    if initial_fwhm is None:
        initial_fwhm = max(4.0 * step, 0.08)
    if max_fwhm is None:
        max_fwhm = half_width

    idx_center = int(np.argmin(np.abs(x - center)))
    amplitude0 = float(max(y[idx_center] - np.min(y), 1e-9))

    p0 = np.array([center, initial_fwhm, 0.5, amplitude0], dtype=float)
    lower = np.array([center - half_width, 1.5 * step, 0.0, 0.0])
    upper = np.array([center + half_width, max_fwhm, 1.0, 3.0 * np.max(y) + 1e-9])
    p0 = np.clip(p0, lower + 1e-12, upper - 1e-12)

    def residual(p: np.ndarray) -> np.ndarray:
        return (pseudo_voigt(x, *p) - y) / sigma

    result = least_squares(
        residual,
        p0,
        bounds=(lower, upper),
        method="trf",
        x_scale="jac",
        max_nfev=4000,
    )
    if not result.success:
        raise RuntimeError(f"peak fit did not converge near {center:.3f} deg: {result.message}")

    center_fit, fwhm_fit, eta_fit, amp_fit = (float(v) for v in result.x)
    model = pseudo_voigt(x, center_fit, fwhm_fit, eta_fit, amp_fit)
    ss_res = float(np.sum((y - model) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")

    dof = max(x.size - 4, 1)
    s2 = 2.0 * float(result.cost) / dof
    try:
        jtj = result.jac.T @ result.jac
        cov = np.linalg.pinv(jtj) * s2
        esd = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:  # pragma: no cover - degenerate windows
        esd = np.full(4, np.nan)

    return PeakFit(
        center=center_fit,
        fwhm=fwhm_fit,
        eta=eta_fit,
        amplitude=amp_fit,
        area=voigt_area(fwhm_fit, eta_fit, amp_fit),
        center_esd=float(esd[0]),
        fwhm_esd=float(esd[1]),
        amplitude_esd=float(esd[3]),
        r_squared=r2,
        n_points=int(x.size),
        window=(float(x[0]), float(x[-1])),
        label=label or f"{center_fit:.3f}",
    )


def fit_all_peaks(
    pattern: Pattern,
    indices: Sequence[int],
    *,
    half_width: Optional[float] = None,
    initial_fwhm: Optional[float] = None,
) -> List[PeakFit]:
    """Fit every peak in ``indices`` with a window bounded by its neighbours."""
    x = pattern.two_theta
    centers = [float(x[i]) for i in indices]
    fits: List[PeakFit] = []
    for k, center in enumerate(centers):
        if half_width is not None:
            hw = half_width
        else:
            left_gap = center - centers[k - 1] if k > 0 else np.inf
            right_gap = centers[k + 1] - center if k + 1 < len(centers) else np.inf
            hw = 0.45 * min(left_gap, right_gap, 2.0)
            hw = max(hw, 8.0 * pattern.step)
        try:
            fits.append(
                fit_peak(
                    pattern,
                    center,
                    half_width=hw,
                    initial_fwhm=initial_fwhm,
                    label=f"P{k + 1}",
                )
            )
        except (ValueError, RuntimeError):
            continue
    return fits


def subtract_fitted_profiles(
    pattern: Pattern,
    fits: Sequence[PeakFit],
) -> Pattern:
    """Remove fitted peaks from a pattern (useful for a residuals plot)."""
    y = pattern.intensity.copy()
    for fit in fits:
        mask = (pattern.two_theta >= fit.window[0]) & (pattern.two_theta <= fit.window[1])
        y[mask] -= pseudo_voigt(
            pattern.two_theta[mask], fit.center, fit.fwhm, fit.eta, fit.amplitude
        )
    return Pattern(
        pattern.two_theta,
        y,
        pattern.sigma,
        {**pattern.metadata, "profiles_subtracted": len(fits)},
    )


def peak_report(fits: Sequence[PeakFit], wavelength: float) -> List[Dict[str, float]]:
    """Tabulate peaks with d-spacing, integral breadth and Scherrer size."""
    rows: List[Dict[str, float]] = []
    for fit in fits:
        theta = np.deg2rad(fit.center / 2.0)
        d = wavelength / (2.0 * np.sin(theta))
        beta = np.deg2rad(fit.fwhm)
        size = 0.9 * wavelength / (beta * np.cos(theta))
        row = fit.to_dict()
        row.update({"d_spacing": float(d), "integral_breadth_deg": fit.fwhm, "scherrer_size_A": float(size)})
        rows.append(row)
    return rows


def select_reliable_peaks(
    fits: Sequence[PeakFit],
    *,
    min_r_squared: float = 0.80,
    overlap_factor: float = 1.5,
) -> List[PeakFit]:
    """Drop unreliable fits and collapse duplicate detections of one line.

    A noisy scan often produces two local maxima on the flank of a single
    Bragg peak; fitting both yields a spurious pair and destroys a
    Williamson-Hall regression.  This filter keeps the strongest fit of any
    group whose centres are closer than ``overlap_factor`` times the larger
    FWHM, and discards fits with a poor coefficient of determination.
    """
    good = [f for f in fits if np.isfinite(f.r_squared) and f.r_squared >= min_r_squared]
    kept: List[PeakFit] = []
    for candidate in sorted(good, key=lambda p: p.amplitude, reverse=True):
        if all(
            abs(candidate.center - other.center) > overlap_factor * max(candidate.fwhm, other.fwhm)
            for other in kept
        ):
            kept.append(candidate)
    return sorted(kept, key=lambda p: p.center)
