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
from typing import Dict, List, Optional, Sequence

import numpy as np

from .project import Reflection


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
    bragg: List[float] = []
    for line in text.splitlines():
        if "Fract(%):" in line:
            m = re.search(r"Fract\(%\):\s*([-\d.]+)", line)
            if m:
                fractions.append(float(m.group(1)))
        if "Bragg R-factor:" in line:
            m = re.search(r"Bragg R-factor:\s*([-\d.]+)", line)
            if m:
                bragg.append(float(m.group(1)))

    return {
        "Rp": rp,
        "Rwp": rwp,
        "Rexp": rexp,
        "Chi2": chi2,
        "fractions": fractions,
        "bragg_R": bragg,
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


__all__ = ["sum_summary", "three_panel"]
