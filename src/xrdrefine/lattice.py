"""Lattice-parameter refinement from indexed reflections.

Given a set of ``(h, k, l, 2-theta)`` observations, the cell is refined by
non-linear least squares on the predicted 2-theta positions.  The symmetry
constraints of the crystal system are applied by construction, so a cubic
refinement can never silently drift to a non-cubic angle.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import least_squares

from .pattern import Pattern

CRYSTAL_SYSTEMS = (
    "cubic",
    "tetragonal",
    "hexagonal",
    "rhombohedral",
    "orthorhombic",
    "monoclinic",
    "triclinic",
)


@dataclass
class Cell:
    """Lattice parameters in Angstrom / degrees."""

    a: float
    b: float
    c: float
    alpha: float = 90.0
    beta: float = 90.0
    gamma: float = 90.0
    esd: Optional[Dict[str, float]] = None

    @property
    def volume(self) -> float:
        ca, cb, cg = (np.cos(np.deg2rad(v)) for v in (self.alpha, self.beta, self.gamma))
        return float(
            self.a
            * self.b
            * self.c
            * np.sqrt(max(1.0 - ca**2 - cb**2 - cg**2 + 2.0 * ca * cb * cg, 0.0))
        )

    def as_tuple(self) -> Tuple[float, float, float, float, float, float]:
        return (self.a, self.b, self.c, self.alpha, self.beta, self.gamma)

    def to_dict(self) -> Dict[str, float]:
        out = {
            "a": self.a,
            "b": self.b,
            "c": self.c,
            "alpha": self.alpha,
            "beta": self.beta,
            "gamma": self.gamma,
            "volume": self.volume,
        }
        if self.esd:
            out.update({f"esd_{k}": v for k, v in self.esd.items()})
        return out


def metric_tensor(cell: Cell) -> np.ndarray:
    """Direct-space metric tensor G (3x3), ``d^-2 = h G^-1 h^T``."""
    a, b, c = cell.a, cell.b, cell.c
    ca, cb, cg = (np.cos(np.deg2rad(v)) for v in (cell.alpha, cell.beta, cell.gamma))
    return np.array(
        [
            [a * a, a * b * cg, a * c * cb],
            [a * b * cg, b * b, b * c * ca],
            [a * c * cb, b * c * ca, c * c],
        ],
        dtype=float,
    )


def d_spacing(hkl: Sequence[int], cell: Cell) -> float:
    """Interplanar spacing for a reflection."""
    h = np.asarray(hkl, dtype=float)
    g_inv = np.linalg.inv(metric_tensor(cell))
    inv_d2 = float(h @ g_inv @ h)
    if inv_d2 <= 0:
        raise ValueError("non-positive reciprocal metric for this reflection")
    return float(1.0 / np.sqrt(inv_d2))


def two_theta_from_hkl(hkl: Sequence[int], cell: Cell, wavelength: float) -> float:
    d = d_spacing(hkl, cell)
    s = wavelength / (2.0 * d)
    if s > 1.0:
        raise ValueError(f"reflection {tuple(hkl)} is not accessible at lambda={wavelength}")
    return float(2.0 * np.rad2deg(np.arcsin(s)))


def _cell_from_params(system: str, p: np.ndarray) -> Cell:
    if system == "cubic":
        return Cell(p[0], p[0], p[0])
    if system == "tetragonal":
        return Cell(p[0], p[0], p[1])
    if system == "hexagonal":
        return Cell(p[0], p[0], p[1], 90.0, 90.0, 120.0)
    if system == "rhombohedral":
        return Cell(p[0], p[0], p[0], p[1], p[1], p[1])
    if system == "orthorhombic":
        return Cell(p[0], p[1], p[2])
    if system == "monoclinic":
        return Cell(p[0], p[1], p[2], 90.0, p[3], 90.0)
    if system == "triclinic":
        return Cell(p[0], p[1], p[2], p[3], p[4], p[5])
    raise ValueError(f"unknown crystal system {system!r}")


def _params_from_cell(system: str, cell: Cell) -> np.ndarray:
    if system == "cubic":
        return np.array([cell.a])
    if system == "tetragonal":
        return np.array([cell.a, cell.c])
    if system == "hexagonal":
        return np.array([cell.a, cell.c])
    if system == "rhombohedral":
        return np.array([cell.a, cell.alpha])
    if system == "orthorhombic":
        return np.array([cell.a, cell.b, cell.c])
    if system == "monoclinic":
        return np.array([cell.a, cell.b, cell.c, cell.beta])
    if system == "triclinic":
        return np.array([cell.a, cell.b, cell.c, cell.alpha, cell.beta, cell.gamma])
    raise ValueError(f"unknown crystal system {system!r}")


@dataclass
class CellRefinement:
    cell: Cell
    rms_two_theta: float
    max_abs_residual: float
    n_reflections: int
    system: str

    def to_dict(self) -> Dict[str, float]:
        out = self.cell.to_dict()
        out.update(
            {
                "rms_two_theta": self.rms_two_theta,
                "max_abs_residual": self.max_abs_residual,
                "n_reflections": self.n_reflections,
                "system": self.system,
            }
        )
        return out


def refine_cell(
    hkls: Sequence[Sequence[int]],
    two_thetas: Sequence[float],
    wavelength: float,
    *,
    system: str = "cubic",
    initial: Cell,
) -> CellRefinement:
    """Refine cell parameters to the observed 2-theta positions."""
    if system not in CRYSTAL_SYSTEMS:
        raise ValueError(f"system must be one of {CRYSTAL_SYSTEMS}")
    if len(hkls) != len(two_thetas):
        raise ValueError("hkls and two_thetas differ in length")
    if len(hkls) < len(_params_from_cell(system, initial)):
        raise ValueError("not enough reflections for the requested crystal system")

    obs = np.asarray(two_thetas, dtype=float)
    p0 = _params_from_cell(system, initial)
    lower = p0 * 0.5
    upper = p0 * 1.5
    if system == "rhombohedral":
        lower[1], upper[1] = 20.0, 160.0
    if system in ("monoclinic", "triclinic"):
        lower[:3] = p0[:3] * 0.5
        upper[:3] = p0[:3] * 1.5
        lower[3:] = 20.0
        upper[3:] = 160.0

    def residual(p: np.ndarray) -> np.ndarray:
        cell = _cell_from_params(system, p)
        try:
            pred = np.array(
                [two_theta_from_hkl(h, cell, wavelength) for h in hkls], dtype=float
            )
        except (ValueError, np.linalg.LinAlgError):
            return np.full_like(obs, 1e6)
        return pred - obs

    result = least_squares(
        residual,
        p0,
        bounds=(lower, upper),
        method="trf",
        x_scale="jac",
        max_nfev=5000,
    )
    cell = _cell_from_params(system, result.x)

    resid = residual(result.x)
    rms = float(np.sqrt(np.mean(resid**2)))
    max_abs = float(np.max(np.abs(resid)))

    dof = max(obs.size - p0.size, 1)
    s2 = 2.0 * float(result.cost) / dof
    try:
        cov = np.linalg.pinv(result.jac.T @ result.jac) * s2
        esd_vals = np.sqrt(np.clip(np.diag(cov), 0.0, None))
    except np.linalg.LinAlgError:  # pragma: no cover
        esd_vals = np.full(p0.size, np.nan)

    keys = {
        "cubic": ["a"],
        "tetragonal": ["a", "c"],
        "hexagonal": ["a", "c"],
        "rhombohedral": ["a", "alpha"],
        "orthorhombic": ["a", "b", "c"],
        "monoclinic": ["a", "b", "c", "beta"],
        "triclinic": ["a", "b", "c", "alpha", "beta", "gamma"],
    }[system]
    cell.esd = {k: float(v) for k, v in zip(keys, esd_vals)}

    return CellRefinement(cell, rms, max_abs, len(hkls), system)


def nelson_riley(
    two_theta_deg: Sequence[float],
    a_apparent: Sequence[float],
) -> Tuple[float, float, float]:
    """Nelson-Riley extrapolation for a cubic cell.

    Returns ``(a0, intercept_esd, r_squared)`` from a linear fit of the
    apparent ``a`` against ``0.5*(cos^2 t / sin t + cos^2 t / t)``.
    """
    theta = np.deg2rad(np.asarray(two_theta_deg, dtype=float) / 2.0)
    a = np.asarray(a_apparent, dtype=float)
    f = 0.5 * (np.cos(theta) ** 2 / np.sin(theta) + np.cos(theta) ** 2 / theta)
    design = np.vstack([f, np.ones_like(f)]).T
    slope, intercept = np.linalg.lstsq(design, a, rcond=None)[0]
    pred = design @ np.array([slope, intercept])
    ss_res = float(np.sum((a - pred) ** 2))
    ss_tot = float(np.sum((a - np.mean(a)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")
    dof = max(a.size - 2, 1)
    s2 = ss_res / dof
    try:
        cov = np.linalg.pinv(design.T @ design) * s2
        esd = float(np.sqrt(cov[1, 1]))
    except np.linalg.LinAlgError:  # pragma: no cover
        esd = float("nan")
    return float(intercept), esd, r2
