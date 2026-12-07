"""Publication-quality figures.

The defaults follow what most crystallography journals expect: compact
figure size, inward minor ticks, no top/right spines, a visible
observed/calculated/difference layout with Bragg-position tick marks, and
vector or 600 dpi raster output.
"""

from __future__ import annotations

import os
from typing import Iterable, Optional, Sequence

import numpy as np

import matplotlib

matplotlib.use("Agg")  # headless-safe; override with matplotlib.use() if needed
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402

from .pattern import Pattern  # noqa: E402
from . import themes as _themes  # noqa: E402

_T = _themes.PAPER

_PUBLICATION_RC = {
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.linewidth": 0.8,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.top": True,
    "ytick.right": False,
    "xtick.minor.visible": True,
    "ytick.minor.visible": True,
    "legend.frameon": False,
    "figure.dpi": 150,
    "savefig.dpi": 600,
    "savefig.bbox": "tight",
}


def apply_publication_style() -> None:
    """Apply the shared matplotlib style (idempotent)."""
    plt.rcParams.update(_PUBLICATION_RC)


def _prepare_axes(ax: Optional[Axes], figsize=(3.4, 2.6)) -> Axes:
    apply_publication_style()
    if ax is None:
        _, ax = plt.subplots(figsize=figsize)
    ax.tick_params(which="both", width=0.8)
    ax.minorticks_on()
    return ax


def plot_pattern(
    pattern: Pattern,
    *,
    ax: Optional[Axes] = None,
    color: str = "#1f1f1f",
    label: str = "observed",
    linewidth: float = 0.8,
    xlabel: str = r"$2\theta$ (degree)",
    ylabel: str = "Intensity (counts)",
) -> Axes:
    """Plot a raw or corrected pattern."""
    ax = _prepare_axes(ax)
    ax.plot(pattern.two_theta, pattern.intensity, color=color, lw=linewidth, label=label)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.margins(x=0.01)
    return ax


def plot_rietveld(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    *,
    difference: Optional[Sequence[float]] = None,
    bragg_positions: Optional[Sequence[float]] = None,
    bragg_color: Optional[str] = None,
    rwp: Optional[float] = None,
    ax: Optional[Axes] = None,
    title: Optional[str] = None,
    figsize=(5.0, 3.6),
) -> Axes:
    """Observed / calculated / difference plot with Bragg tick marks.

    The difference curve is drawn on its own displaced axis, which is the
    convention reviewers expect and which makes systematic errors visible
    instead of hiding them inside a thick line.
    """
    apply_publication_style()
    x = np.asarray(two_theta, dtype=float)
    yo = np.asarray(observed, dtype=float)
    yc = np.asarray(calculated, dtype=float)
    if difference is None:
        difference = yo - yc
    yd = np.asarray(difference, dtype=float)

    if ax is None:
        fig, ax = plt.subplots(figsize=figsize)
    ax.minorticks_on()
    ax.tick_params(which="both", width=0.8)

    ax.plot(x, yo, "o", ms=1.4, mfc="none", mec=_T.observed_color, mew=0.5, label="observed")
    ax.plot(x, yc, "-", color=_T.calculated_color, lw=1.0, label="calculated")

    span = float(np.max(yo) - np.min(yo))
    offset = -0.22 * span if span > 0 else -1.0
    ax.plot(x, yd + offset, "-", color=_T.difference_color, lw=0.8, label="difference")
    ax.axhline(offset, color="#868e96", lw=0.5, ls=":")

    if bragg_positions:
        tick_lo = offset - 0.06 * span
        tick_hi = offset - 0.02 * span
        for pos in bragg_positions:
            ax.plot([pos, pos], [tick_lo, tick_hi], color=bragg_color or _T.bragg_color(0), lw=0.8)

    ax.set_xlabel(r"$2\theta$ (degree)")
    ax.set_ylabel("Intensity (counts)")
    ax.set_xlim(float(x.min()), float(x.max()))
    ax.margins(y=0.05)

    if rwp is not None:
        ax.text(
            0.02,
            0.95,
            f"$R_{{wp}}$ = {rwp:.2f} %",
            transform=ax.transAxes,
            va="top",
            ha="left",
            fontsize=8.5,
        )
    if title:
        ax.set_title(title, fontsize=9)
    return ax


def save_figure(fig, path: str, *, dpi: int = 600) -> str:
    """Save a figure with a format that matches the extension."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=dpi)
    return path


def figure_from_pattern(
    pattern: Pattern,
    path: str,
    *,
    title: Optional[str] = None,
    dpi: int = 600,
) -> str:
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    plot_pattern(pattern, ax=ax)
    if title:
        ax.set_title(title, fontsize=9)
    return save_figure(fig, path, dpi=dpi)
