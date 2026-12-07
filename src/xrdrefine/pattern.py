"""Core container for a one-dimensional powder diffraction pattern.

A :class:`Pattern` is deliberately dumb: it stores the scan axis, the
observed counts, an optional standard-uncertainty column and a free-form
metadata dictionary.  Everything scientific (background models, profile
fitting, Rietveld) lives in dedicated modules so that the same data object
can travel through the whole pipeline without being mutated in place.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, Optional, Tuple

import numpy as np

CU_KA1 = 1.54056
CU_KA2 = 1.54439
"""Cu K-alpha1 / K-alpha2 wavelengths in Angstrom (the values used by
FullProf's default and by MDI Jade's Cu preset)."""


def _as_1d_float(name: str, values: Any) -> np.ndarray:
    arr = np.asarray(values, dtype=float)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be one-dimensional, got shape {arr.shape}")
    if arr.size == 0:
        raise ValueError(f"{name} is empty")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains NaN or infinite values")
    return arr


@dataclass
class Pattern:
    """A single powder pattern.

    Parameters
    ----------
    two_theta:
        Scan coordinate.  For constant-wavelength data this is 2-theta in
        degrees; ``metadata["x_kind"]`` records the actual physical axis
        (``"2theta"``, ``"d"``, ``"q"`` or ``"tof"``).
    intensity:
        Observed counts (or counts per second -- whatever the instrument
        exports).  Never rescaled implicitly.
    sigma:
        Optional point-to-point standard uncertainty.  When omitted,
        :meth:`effective_sigma` falls back to Poisson statistics.
    metadata:
        Free-form provenance such as ``source``, ``wavelength``,
        ``x_kind``, ``instrument``.  Values must be JSON serialisable.
    """

    two_theta: np.ndarray
    intensity: np.ndarray
    sigma: Optional[np.ndarray] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        x = _as_1d_float("two_theta", self.two_theta)
        y = _as_1d_float("intensity", self.intensity)
        if x.size != y.size:
            raise ValueError(
                f"two_theta and intensity differ in length: {x.size} vs {y.size}"
            )

        sigma: Optional[np.ndarray] = None
        if self.sigma is not None:
            sigma = _as_1d_float("sigma", self.sigma)
            if sigma.size != x.size:
                raise ValueError("sigma must have the same length as two_theta")
            if np.any(sigma <= 0):
                raise ValueError("sigma must be strictly positive")

        order = np.argsort(x, kind="mergesort")
        x = x[order]
        y = y[order]
        if sigma is not None:
            sigma = sigma[order]

        # Collapse exactly duplicated abscissae by averaging, which is what
        # an instrument export with overlapping steps should mean.
        unique_x, first, counts = np.unique(x, return_index=True, return_counts=True)
        if unique_x.size != x.size:
            y = np.add.reduceat(y, first) / counts
            if sigma is not None:
                sigma = np.sqrt(np.add.reduceat(sigma**2, first)) / counts
            x = unique_x

        self.two_theta = np.ascontiguousarray(x, dtype=float)
        self.intensity = np.ascontiguousarray(y, dtype=float)
        self.sigma = None if sigma is None else np.ascontiguousarray(sigma, dtype=float)
        self.metadata = dict(self.metadata)

    # ------------------------------------------------------------------
    # Basic properties
    # ------------------------------------------------------------------
    @property
    def x(self) -> np.ndarray:
        """Alias for :attr:`two_theta` used by generic code."""
        return self.two_theta

    @property
    def y(self) -> np.ndarray:
        """Alias for :attr:`intensity` used by generic code."""
        return self.intensity

    @property
    def x_kind(self) -> str:
        return str(self.metadata.get("x_kind", "2theta"))

    @property
    def wavelength(self) -> float:
        return float(self.metadata.get("wavelength", CU_KA1))

    @property
    def step(self) -> float:
        if self.two_theta.size < 2:
            return float("nan")
        return float(np.median(np.diff(self.two_theta)))

    @property
    def n_points(self) -> int:
        return int(self.two_theta.size)

    @property
    def two_theta_range(self) -> Tuple[float, float]:
        return float(self.two_theta[0]), float(self.two_theta[-1])

    def __len__(self) -> int:
        return int(self.two_theta.size)

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        lo, hi = self.two_theta_range
        return (
            f"Pattern(n={self.n_points}, range=({lo:.3f}, {hi:.3f}) deg, "
            f"step={self.step:.5f} deg, wavelength={self.wavelength:.5f} A)"
        )

    # ------------------------------------------------------------------
    # Derived quantities
    # ------------------------------------------------------------------
    def theta_rad(self) -> np.ndarray:
        """Bragg angle theta in radians (2-theta axis only)."""
        if self.x_kind != "2theta":
            raise ValueError(
                f"theta is undefined for x_kind={self.x_kind!r}; use .q() instead"
            )
        return np.deg2rad(self.two_theta / 2.0)

    def d_spacing(self) -> np.ndarray:
        """Interplanar spacing d in Angstrom from Bragg's law."""
        theta = self.theta_rad()
        with np.errstate(divide="ignore", invalid="ignore"):
            d = self.wavelength / (2.0 * np.sin(theta))
        return d

    def q(self) -> np.ndarray:
        """Scattering vector length Q = 4*pi*sin(theta)/lambda in 1/Angstrom."""
        return 4.0 * np.pi * np.sin(self.theta_rad()) / self.wavelength

    def effective_sigma(self, floor: float = 1.0) -> np.ndarray:
        """Standard uncertainty per point, in the same units as intensity.

        Falls back to Poisson counting statistics ``sqrt(max(y, floor))``
        when no explicit sigma column was supplied.
        """
        if self.sigma is not None:
            return self.sigma
        return np.sqrt(np.maximum(self.intensity, 0.0) + floor)

    def noise_level(self) -> float:
        """Robust point-to-point noise estimate.

        Uses the normalised median absolute deviation of the second
        difference, which is insensitive to smooth Bragg peaks and to a
        slowly varying background.
        """
        y = self.intensity
        if y.size < 5:
            return 0.0
        d2 = np.diff(y, n=2)
        mad = np.median(np.abs(d2 - np.median(d2)))
        # For white noise, std(d2) = sqrt(6)*sigma.
        return float(1.4826 * mad / np.sqrt(6.0))

    # ------------------------------------------------------------------
    # Transformations (all return new objects)
    # ------------------------------------------------------------------
    def copy(self) -> "Pattern":
        return Pattern(
            self.two_theta.copy(),
            self.intensity.copy(),
            None if self.sigma is None else self.sigma.copy(),
            dict(self.metadata),
        )

    def with_metadata(self, **kwargs: Any) -> "Pattern":
        meta = dict(self.metadata)
        meta.update(kwargs)
        return replace(self, metadata=meta)

    def subset(self, lo: float, hi: float) -> "Pattern":
        """Restrict to ``lo <= x <= hi`` (inclusive)."""
        if hi <= lo:
            raise ValueError("hi must be greater than lo")
        mask = (self.two_theta >= lo) & (self.two_theta <= hi)
        if not np.any(mask):
            raise ValueError(f"no points inside [{lo}, {hi}]")
        return Pattern(
            self.two_theta[mask],
            self.intensity[mask],
            None if self.sigma is None else self.sigma[mask],
            dict(self.metadata),
        )

    def normalized(self, mode: str = "max") -> "Pattern":
        """Return a copy scaled so that the intensity has unit magnitude."""
        if mode == "max":
            scale = float(np.max(np.abs(self.intensity)))
        elif mode == "sum":
            scale = float(np.sum(self.intensity))
        else:
            raise ValueError("mode must be 'max' or 'sum'")
        if scale == 0.0:
            raise ValueError("cannot normalise an all-zero pattern")
        return Pattern(
            self.two_theta,
            self.intensity / scale,
            None if self.sigma is None else self.sigma / scale,
            {**self.metadata, "normalised": mode, "normalisation_scale": scale},
        )

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------
    def save_xy(
        self,
        path: str,
        *,
        header: str = "",
        fmt: str = "{:.5f}\t{:.3f}",
        include_sigma: bool = True,
    ) -> str:
        """Write a two/three-column whitespace file (Jade, Origin, FullProf ready)."""
        import os

        cols = [self.two_theta, self.intensity]
        if include_sigma and self.sigma is not None:
            cols.append(self.sigma)
        f = fmt if len(cols) == 2 else fmt + "\t{:.3f}"
        lines = []
        if header:
            for line in header.splitlines():
                lines.append(f"# {line}")
        lines.append(f"# x_kind={self.x_kind} wavelength={self.wavelength:.5f}")
        for row in zip(*cols):
            lines.append(f.format(*row))
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(lines) + "\n")
        return path

    def to_csv(self, path: str, **kwargs: Any) -> str:
        import csv

        with open(path, "w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["two_theta_deg", "intensity", "sigma"])
            sigma = self.effective_sigma()
            for x, y, s in zip(self.two_theta, self.intensity, sigma):
                writer.writerow([f"{x:.6f}", f"{y:.6f}", f"{s:.6f}"])
        return path
