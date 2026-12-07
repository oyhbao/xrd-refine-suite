"""Forward powder-diffraction model.

This module exists for one reason: to make validation possible.  If the
toolkit can generate a pattern from a *known* structure, size and strain,
then a refinement of that pattern has a ground truth to be compared against.
Without that loop, "the fit looks good" is an opinion rather than a test.

The implementation is deliberately independent of FullProf: it uses the
embedded Waasmaier-Kirfel form factors and spglib-derived symmetry
operators.  Agreement between this model and FullProf's calculated profile
is therefore a genuine cross-check of both.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import scattering, symmetry
from .lattice import Cell
from .pattern import CU_KA1, Pattern
from .peaks import pseudo_voigt


@dataclass
class Atom:
    """One crystallographic site in the asymmetric unit."""

    label: str
    element: str
    x: float
    y: float
    z: float
    occ: float = 1.0
    biso: float = 0.0  # isotropic displacement, Angstrom^2

    def position(self) -> np.ndarray:
        return np.array([self.x, self.y, self.z], dtype=float)


@dataclass
class Structure:
    """A crystal structure: lattice, space group and asymmetric unit."""

    space_group: str
    cell: Cell
    atoms: List[Atom]
    name: str = ""

    def expanded_positions(self) -> List[Tuple[Atom, np.ndarray]]:
        """Every atom position in the unit cell, with its parent site."""
        ops = symmetry.space_group_ops(self.space_group)
        out: List[Tuple[Atom, np.ndarray]] = []
        for atom in self.atoms:
            for pos in symmetry.orbit(ops, atom.position()):
                out.append((atom, pos))
        return out


@dataclass
class Reflection:
    h: int
    k: int
    l: int
    d: float
    two_theta: float
    intensity: float
    f2: float
    multiplicity: int


def lorentz_polarisation(two_theta_deg) -> np.ndarray:
    """Bragg-Brentano Lorentz-polarisation factor."""
    t = np.deg2rad(np.asarray(two_theta_deg, dtype=float) / 2.0)
    return (1.0 + np.cos(2.0 * t) ** 2) / (np.sin(t) ** 2 * np.cos(t))


def _hkl_grid(cell: Cell, d_min: float, d_max: float) -> np.ndarray:
    """All (h,k,l) inside the resolution sphere, excluding 000."""
    a, b, c = cell.a, cell.b, cell.c
    hmax = int(np.ceil(max(a, b, c) / d_min)) + 1
    rng = np.arange(-hmax, hmax + 1)
    h, k, l = np.meshgrid(rng, rng, rng, indexing="ij")
    hkl = np.stack([h.ravel(), k.ravel(), l.ravel()], axis=1).astype(float)
    hkl = hkl[~np.all(hkl == 0, axis=1)]
    return hkl


def d_spacing_grid(hkl: np.ndarray, cell: Cell) -> np.ndarray:
    """Vectorised d-spacing for an (n,3) array of reflections."""
    a, b, c = cell.a, cell.b, cell.c
    ca, cb, cg = (np.cos(np.deg2rad(v)) for v in (cell.alpha, cell.beta, cell.gamma))
    g = np.array(
        [
            [a * a, a * b * cg, a * c * cb],
            [a * b * cg, b * b, b * c * ca],
            [a * c * cb, b * c * ca, c * c],
        ],
        dtype=float,
    )
    g_inv = np.linalg.inv(g)
    inv_d2 = np.einsum("ni,ij,nj->n", hkl, g_inv, hkl)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 1.0 / np.sqrt(inv_d2)


def calculate_reflections(
    structure: Structure,
    wavelength: float = CU_KA1,
    *,
    d_min: float = 0.8,
    two_theta_range: Tuple[float, float] = (10.0, 90.0),
    chunk: int = 20000,
) -> List[Reflection]:
    """Compute the full reflection list with structure factors.

    Reflections are enumerated over the whole sphere and then merged by
    d-spacing, so the multiplicity of every powder line is counted
    implicitly and cannot be double-counted by hand.
    """
    cell = structure.cell
    hkl = _hkl_grid(cell, d_min, d_max=1e6)
    d_all = d_spacing_grid(hkl, cell)
    valid = np.isfinite(d_all) & (d_all >= d_min) & (d_all <= 1e4)
    hkl = hkl[valid]
    d_all = d_all[valid]

    s = 1.0 / (2.0 * d_all)
    arg = np.clip(wavelength / (2.0 * d_all), -1.0, 1.0)
    two_theta = 2.0 * np.rad2deg(np.arcsin(arg))
    keep = (two_theta >= two_theta_range[0]) & (two_theta <= two_theta_range[1])
    hkl = hkl[keep]
    d_all = d_all[keep]
    s = s[keep]
    two_theta = two_theta[keep]

    if hkl.shape[0] == 0:
        return []

    # Structure factor, chunked to keep memory bounded for large cells.
    f_complex = np.zeros(hkl.shape[0], dtype=complex)

    ops = symmetry.space_group_ops(structure.space_group)
    for atom in structure.atoms:
        positions = np.asarray(symmetry.orbit(ops, atom.position()))
        phase_sum = np.zeros(hkl.shape[0], dtype=complex)
        for start in range(0, hkl.shape[0], chunk):
            stop = min(start + chunk, hkl.shape[0])
            phases = np.exp(
                2j * np.pi * (hkl[start:stop] @ positions.T)
            )  # (n, m)
            phase_sum[start:stop] = phases.sum(axis=1)
        form = scattering.f0(atom.element, s) * atom.occ * np.exp(
            -atom.biso * s**2
        )
        f_complex += form * phase_sum

    f2 = np.abs(f_complex) ** 2
    lp = lorentz_polarisation(two_theta)
    intensity = f2 * lp

    # Merge symmetry-equivalent / accidentally degenerate reflections.
    order = np.argsort(d_all)
    d_sorted = d_all[order]
    merged: List[Reflection] = []
    i = 0
    n = d_sorted.size
    while i < n:
        j = i + 1
        while j < n and abs(d_sorted[j] - d_sorted[i]) < 1e-5 * max(d_sorted[i], 1.0):
            j += 1
        idx = order[i:j]
        best = idx[0]
        merged.append(
            Reflection(
                h=int(hkl[best, 0]),
                k=int(hkl[best, 1]),
                l=int(hkl[best, 2]),
                d=float(d_all[best]),
                two_theta=float(two_theta[best]),
                intensity=float(np.sum(intensity[idx])),
                f2=float(np.sum(f2[idx])),
                multiplicity=int(j - i),
            )
        )
        i = j
    return merged


@dataclass
class SimulationResult:
    pattern: Pattern
    reflections: List[Reflection]
    ground_truth: Dict[str, float] = field(default_factory=dict)


def powder_pattern(
    structure: Structure,
    wavelength: float = CU_KA1,
    *,
    two_theta: Optional[np.ndarray] = None,
    two_theta_range: Tuple[float, float] = (10.0, 90.0),
    step: float = 0.02,
    d_min: float = 0.8,
    u: float = 0.008,
    v: float = -0.004,
    w: float = 0.006,
    eta: float = 0.5,
    size_A: Optional[float] = None,
    strain: float = 0.0,
    K: float = 0.9,
    background: Optional[Sequence[float]] = None,
    scale: float = 1.0,
    poisson: bool = True,
    seed: int = 0,
) -> SimulationResult:
    """Synthesise a powder pattern from a known structure.

    Parameters
    ----------
    u, v, w:
        Caglioti coefficients (degrees^2) defining the instrumental FWHM.
    size_A, strain:
        Crystallite size in Angstrom and RMS micro-strain.  The extra
        broadening is combined with the instrumental width in quadrature,
        which is the same assumption the analysis side makes -- a deliberate
        choice so that a round-trip recovers the input within tolerance.
    background:
        Polynomial coefficients, highest power first.
    poisson:
        Draw Poisson counts with a fixed seed for a reproducible "observed"
        measurement.
    """
    if two_theta is None:
        two_theta = np.arange(
            two_theta_range[0], two_theta_range[1] + step / 2.0, step, dtype=float
        )
    x = np.asarray(two_theta, dtype=float)

    reflections = calculate_reflections(
        structure, wavelength, d_min=d_min, two_theta_range=two_theta_range
    )
    if not reflections:
        raise ValueError("no reflections fall inside the requested range")

    theta = np.deg2rad(x / 2.0)
    tan_t = np.tan(theta)

    y = np.zeros_like(x)
    for refl in reflections:
        t = np.deg2rad(refl.two_theta / 2.0)
        fwhm2_instr = u * np.tan(t) ** 2 + v * np.tan(t) + w
        # Size and strain broadening are Lorentzian and add linearly, which
        # is exactly the assumption behind Williamson-Hall analysis.  The
        # instrumental part is Gaussian, so it combines in quadrature with
        # the total sample broadening.
        beta_sample = 0.0
        if size_A is not None and size_A > 0:
            beta_sample += np.rad2deg(K * wavelength / (size_A * np.cos(t)))
        if strain > 0:
            beta_sample += np.rad2deg(4.0 * strain * np.tan(t))
        fwhm = float(np.sqrt(max(fwhm2_instr + beta_sample**2, 1e-12)))

        # Only touch the local window of the peak.
        half = 6.0 * fwhm
        mask = np.abs(x - refl.two_theta) <= half
        if not np.any(mask):
            continue
        y[mask] += scale * refl.intensity * pseudo_voigt(
            x[mask], refl.two_theta, fwhm, eta, 1.0
        )

    if background is not None and len(background) > 0:
        y = y + np.polyval(np.asarray(background, dtype=float), x)

    if poisson:
        rng = np.random.default_rng(seed)
        y = rng.poisson(np.clip(y, 0.0, None)).astype(float)

    meta: Dict[str, object] = {
        "source": "xrdrefine.simulate",
        "format": "synthetic",
        "x_kind": "2theta",
        "wavelength": float(wavelength),
        "structure": structure.name or structure.space_group,
        "space_group": structure.space_group,
        "cell": structure.cell.as_tuple(),
        "ground_truth": {
            "a": structure.cell.a,
            "b": structure.cell.b,
            "c": structure.cell.c,
            "alpha": structure.cell.alpha,
            "beta": structure.cell.beta,
            "gamma": structure.cell.gamma,
            "size_A": float(size_A) if size_A else None,
            "strain": float(strain),
            "u": float(u),
            "v": float(v),
            "w": float(w),
            "eta": float(eta),
            "K": float(K),
            "seed": int(seed),
            "n_reflections": len(reflections),
            "background": list(background) if background is not None else None,
        },
    }
    return SimulationResult(
        pattern=Pattern(x, y, None, meta),
        reflections=reflections,
        ground_truth=meta["ground_truth"],
    )


def ceria(a: float = 5.4110) -> Structure:
    """CeO2, fluorite structure (Fm-3m)."""
    return Structure(
        space_group="F m -3 m",
        cell=Cell(a, a, a),
        atoms=[
            Atom("Ce", "Ce", 0.0, 0.0, 0.0, occ=1.0, biso=0.4),
            Atom("O", "O", 0.25, 0.25, 0.25, occ=1.0, biso=0.6),
        ],
        name="CeO2",
    )


def lanthanum_hexaboride(a: float = 4.1568) -> Structure:
    """LaB6 (Pm-3m), a common instrumental-standard material."""
    return Structure(
        space_group="P m -3 m",
        cell=Cell(a, a, a),
        atoms=[
            Atom("La", "La", 0.0, 0.0, 0.0, occ=1.0, biso=0.5),
            Atom("B", "B", 0.1980, 0.5, 0.5, occ=1.0, biso=0.6),
        ],
        name="LaB6",
    )
