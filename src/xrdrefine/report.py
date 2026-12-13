"""Publication-figure report helpers.

The workflow that the group actually uses for a two-phase BFO-BT sample:

1. refine in FullProf and read the weighted statistics from ``.sum`` (never
   recompute Rwp with an unweighted formula - it disagrees with FullProf);
2. plot one main panel (20-70 deg) with Observed / Calculated / Difference and
   the Bragg positions as separate tick rows;
3. add the two diagnostic zoom windows (30.5-32.5 deg for the R3c splitting
   and 38-40 deg for the Pm-3m peak).

``three_panel`` renders that layout; ``sum_summary`` extracts the numbers that
must be quoted in the figure caption and the paper.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

import numpy as np


def sum_summary(path: str) -> Dict[str, object]:
    """Extract the weighted R factors and per-phase fractions from a ``.sum``.

    FullProf prints the conventional weighted Rwp first and a background
    corrected one afterwards; the first ``L.S. refinement`` line is the value
    reported in publications.
    """
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()

    rwp = rp = rexp = chi2 = None
    for line in text.splitlines():
        if "Rwp:" not in line:
            continue
        m = re.search(r"Rp:\s*([-\d.]+)\s+Rwp:\s*([-\d.]+)\s+Rexp:\s*([-\d.]+)\s+Chi2:\s*([-\d.]+)", line)
        if m:
            rp, rwp, rexp, chi2 = (float(v) for v in m.groups())
            break

    fractions: List[float] = []
    fraction_esd: List[float] = []
    bragg: List[float] = []
    bragg_esd: List[float] = []
    for line in text.splitlines():
        if "Fract(%):" in line:
            m = re.search(r"Fract\(%\):\s*([-\d.]+)\(\s*([-\d.]+)\)", line)
            if m:
                fractions.append(float(m.group(1)))
                fraction_esd.append(float(m.group(2)))
        if "Bragg R-factor:" in line and "Weighted" not in line:
            m = re.search(r"Bragg R-factor:\s*([-\d.]+)", line)
            if m:
                bragg.append(float(m.group(1)))
                m2 = re.search(r"Bragg R-factor:\s*[-\d.]+\s+Vol:\s*[-\d.]+\(\s*[-\d.]+\)", line)
                # R-factor e.s.d. is not printed; keep NaN so the column exists
                bragg_esd.append(float("nan"))

    return {
        "Rp": rp,
        "Rwp": rwp,
        "Rexp": rexp,
        "Chi2": chi2,
        "fractions": fractions,
        "fraction_esd": fraction_esd,
        "bragg_R": bragg,
        "bragg_R_esd": bragg_esd,
    }


def _ticks(ax, positions: Sequence[float], base: float, height: float, color: str, label: str) -> None:
    ax.vlines(positions, base, base + height, color=color, lw=1.0, label=label)


def three_panel(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    *,
    bragg: Optional[Dict[str, Sequence[float]]] = None,
    rwp: Optional[float] = None,
    out: str,
    title: str = "",
    zoom1: tuple = (30.5, 32.5),
    zoom2: tuple = (38.0, 40.0),
    dpi: int = 240,
) -> str:
    """Render the main fit plus two diagnostic zoom panels (figure 2 layout)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    x = np.asarray(two_theta, dtype=float)
    o = np.asarray(observed, dtype=float)
    c = np.asarray(calculated, dtype=float)
    ymax = float(np.nanmax(o))
    off = -0.10 * ymax
    residual = np.where(np.isfinite(o - c), o - c, 0.0)
    scale = 0.04 * ymax / max(1e-9, float(np.nanmax(np.abs(residual))))
    diff = residual * scale + off

    fig = plt.figure(figsize=(10, 3.6))
    gs = GridSpec(1, 3, figure=fig, width_ratios=[2.1, 1, 1], wspace=0.28)
    ax = fig.add_subplot(gs[0, 0])
    ax.plot(x, o, "o", ms=2.4, mfc="none", mec="k", mew=0.55, label="Observed")
    ax.plot(x, c, "-", color="#e00000", lw=1.2, label="Calculated")
    ax.plot(x, diff, "-", color="#1f4eba", lw=0.7, label="Difference")
    rows = list((bragg or {}).items())
    for index, (name, positions) in enumerate(rows):
        color = "#2e9e44" if "R3C" in name.upper() else "#7b2d8e"
        base = off - 0.20 * ymax - index * 0.075 * ymax
        _ticks(ax, positions, base, 0.035 * ymax, color, name)
    ax.set_xlim(20, 70)
    ax.set_ylim(off - 0.20 * ymax - len(rows) * 0.075 * ymax, ymax * 1.06)
    ax.set_xlabel("2Theta (degree)")
    ax.set_ylabel("Intensity (a.u.)")
    ax.legend(loc="upper right", fontsize=6.8, frameon=False)
    if title:
        ax.text(0.02, 0.96, title, transform=ax.transAxes, fontsize=12, va="top")
    if rwp is not None:
        ax.text(0.97, 0.52, f"$R_{{wp}}$={rwp:.1f}%", transform=ax.transAxes, ha="right", fontsize=8)

    for i, rng in enumerate((zoom1, zoom2)):
        panel = fig.add_subplot(gs[0, 1 + i])
        m = (x >= rng[0]) & (x <= rng[1])
        panel.plot(x[m], o[m], "o", ms=3, mfc="none", mec="k", mew=0.7)
        panel.plot(x[m], c[m], "-", color="#e00000", lw=1.1)
        panel.plot(x[m], (o[m] - c[m]) + off * 0.5, "-", color="#1f4eba", lw=0.7)
        panel.set_xlim(*rng)
        panel.set_xlabel("2Theta (degree)", fontsize=8)
        panel.set_ylabel("Intensity (a.u.)", fontsize=8)
        panel.tick_params(labelsize=7)
        panel.text(0.03, 0.95, f"({chr(ord('b') + i)}) {rng[0]:g}-{rng[1]:g}°", transform=panel.transAxes, fontsize=9, va="top")

    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    fig.savefig(out, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return out


def region_residuals(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    regions: Dict[str, tuple] = None,
) -> Dict[str, Dict[str, float]]:
    """Residual statistics per 2theta window.

    FullProf reports one weighted Rwp for the whole pattern; comparing *models*
    needs the same metric inside the diagnostic windows.  These values are
    unweighted and are meant for relative comparison only - quote the ``.sum``
    value as the authoritative Rwp.
    """
    x = np.asarray(two_theta, dtype=float)
    o = np.asarray(observed, dtype=float)
    c = np.asarray(calculated, dtype=float)
    windows = regions or {"full": (float(np.nanmin(x)), float(np.nanmax(x)))}
    out: Dict[str, Dict[str, float]] = {}
    for name, (lo, hi) in windows.items():
        mask = np.isfinite(o) & (x >= lo) & (x <= hi)
        if not np.any(mask):
            continue
        residual = o[mask] - c[mask]
        out[name] = {
            "rwp_unweighted": float(
                np.sqrt(np.sum(residual**2) / np.sum(o[mask] ** 2)) * 100.0
            ),
            "max_abs_residual": float(np.max(np.abs(residual))),
            "mean_residual": float(np.mean(residual)),
            "n_points": int(np.sum(mask)),
        }
    return out


@dataclass
class Component:
    """One Gaussian component of a deconvoluted peak group."""

    center: float
    fwhm: float
    height: float
    area: float
    area_percent: float


@dataclass
class Deconvolution:
    """Result of :func:`deconvolve`."""

    components: List[Component]
    background: tuple
    rwp: float
    x: np.ndarray
    observed: np.ndarray
    fit: np.ndarray


def _gauss(x: np.ndarray, height: float, center: float, fwhm: float) -> np.ndarray:
    return height * np.exp(-4.0 * np.log(2.0) * ((x - center) / fwhm) ** 2)


def deconvolve(
    two_theta: Sequence[float],
    observed: Sequence[float],
    *,
    n_peaks: int = 2,
    window: tuple = None,
    centers: Sequence[float] = None,
    center_tolerance: float = 0.05,
    width: float = None,
    width_bounds: tuple = (0.15, 0.6),
) -> Deconvolution:
    """Gaussian peak deconvolution of one peak group with adjustable areas.

    Used for the semi-quantitative "分峰" figures: the fit is *not* a Rietveld
    refinement and its areas must be reported as local peak-area fractions.

    Parameters
    ----------
    centers:
        Optional calculated reflection positions.  When given, each centre is
        constrained to ``center +- center_tolerance``; otherwise centres move
        freely inside the window.
    width:
        Optional common FWHM.  When omitted a single shared FWHM is refined.
    """
    from scipy.optimize import curve_fit

    x = np.asarray(two_theta, dtype=float)
    y = np.asarray(observed, dtype=float)
    if window is not None:
        lo, hi = window
        mask = (x >= lo) & (x <= hi)
        x, y = x[mask], y[mask]
    else:
        lo, hi = float(np.nanmin(x)), float(np.nanmax(x))
    if len(x) < 10:
        raise ValueError("deconvolve: window has too few points")

    n = int(n_peaks)
    if centers is None:
        # seed from the strongest local maxima; an evenly spaced guess drifts
        # to the window edge when the components are close together
        from scipy.signal import find_peaks

        peaks, _ = find_peaks(y, distance=max(1, len(x) // 50))
        if len(peaks) >= n:
            order = np.argsort(y[peaks])[::-1][:n]
            chosen = np.sort(peaks[order])
            guess = list(x[chosen])
        else:
            guess = list(np.linspace(lo + 0.2 * (hi - lo), hi - 0.2 * (hi - lo), n))
        lower_c = [lo] * n
        upper_c = [hi] * n
    else:
        if len(centers) != n:
            raise ValueError("deconvolve: len(centers) must equal n_peaks")
        guess = list(centers)
        lower_c = [c - center_tolerance for c in centers]
        upper_c = [c + center_tolerance for c in centers]

    def model(xx, *p):
        w = p[0]
        cs = p[1 : 1 + n]
        hs = p[1 + n : 1 + 2 * n]
        b0, b1 = p[-2], p[-1]
        out = b0 + b1 * (xx - 0.5 * (lo + hi))
        for c, h in zip(cs, hs):
            out = out + _gauss(xx, h, c, w)
        return out

    peak = float(np.nanmax(y))
    p0 = [width if width else 0.25] + list(guess) + [peak * 0.5] * n + [float(np.nanmin(y)), 0.0]
    lower = [width_bounds[0]] + lower_c + [0.0] * n + [-abs(peak), -abs(peak) / (hi - lo)]
    upper = [width_bounds[1]] + upper_c + [peak * 3.0] * n + [abs(peak), abs(peak) / (hi - lo)]
    if width is not None:
        lower[0] = upper[0] = width

    popt, _ = curve_fit(model, x, y, p0=p0, bounds=(lower, upper), maxfev=200000)
    fit = model(x, *popt)
    residual = y - fit
    rwp = float(np.sqrt(np.sum(residual**2) / np.sum(y**2)) * 100.0)

    w = float(popt[0])
    cs = popt[1 : 1 + n]
    hs = popt[1 + n : 1 + 2 * n]
    areas = [float(h * w * np.sqrt(np.pi / (4.0 * np.log(2.0)))) for h in hs]
    total = sum(areas) or 1.0
    components = [
        Component(
            center=float(c),
            fwhm=w,
            height=float(h),
            area=a,
            area_percent=100.0 * a / total,
        )
        for c, h, a in zip(cs, hs, areas)
    ]
    components.sort(key=lambda item: item.center)
    return Deconvolution(
        components=components,
        background=(float(popt[-2]), float(popt[-1])),
        rwp=rwp,
        x=x,
        observed=y,
        fit=fit,
    )


def write_components(path: str, result: Deconvolution) -> str:
    """Write the deconvolution table (center/FWHM/height/area/area%)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("center_deg\tfwhm_deg\theight\tarea\tarea_percent\n")
        for c in result.components:
            fh.write(
                f"{c.center:.4f}\t{c.fwhm:.4f}\t{c.height:.2f}\t"
                f"{c.area:.3f}\t{c.area_percent:.2f}\n"
            )
    return path


__all__ = [
    "Component",
    "Deconvolution",
    "deconvolve",
    "region_residuals",
    "sum_summary",
    "three_panel",
    "write_components",
]
