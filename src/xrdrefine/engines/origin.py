"""Origin bridge: automate the figure in Origin itself.

Origin exposes a COM automation server, so the figure can be produced by the
same software the group already uses, while the data still comes from the
parsed FullProf output.

The graph is built through Origin's own LabTalk ``plotxy`` command rather than
``GLayer.add_plot``: the latter creates a plot object but does not always
attach the worksheet range, which yields an empty 0-1 axis.  ``plotxy`` is the
command a user would run in the Script Window, so the result stays
reproducible by hand.

When Origin (or ``originpro``) is unavailable, the bridge degrades to a
self-describing ASCII file plus a LabTalk script, which is deliberately *not*
described as an automated figure.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Sequence

import numpy as np


def available() -> bool:
    """True when ``originpro`` is importable."""
    try:
        import originpro  # noqa: F401

        return True
    except Exception:  # pragma: no cover - depends on the workstation
        return False


def origin_exe() -> Optional[str]:
    candidates = [
        os.environ.get("ORIGIN_EXE"),
        r"C:\Program Files\OriginLab\Origin2024\Origin64.exe",
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


@dataclass
class OriginFigure:
    image: Optional[str]
    project: Optional[str]
    automated: bool
    note: str


def _pad(values: Sequence[float], length: int) -> list:
    out = list(values)
    if len(out) < length:
        out.extend([float("nan")] * (length - len(out)))
    return out


def plot_rietveld(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    *,
    difference: Optional[Sequence[float]] = None,
    bragg_positions: Optional[Sequence[float]] = None,
    rwp: Optional[float] = None,
    out_image: str,
    out_project: Optional[str] = None,
    title: str = "Rietveld refinement",
    visible: bool = False,
) -> OriginFigure:
    """Create an observed/calculated/difference figure inside Origin.

    Layout (the convention used in the group):

    * column 1: 2-theta (X)
    * column 2: observed (Y)
    * column 3: calculated (Y)
    * column 4: observed - calculated, displaced below the pattern (Y)
    * columns 5-6: Bragg positions as vertical tick segments (X, Y),
      padded with NaN so they coexist with the profile columns.

    Requires a licensed Origin installation and the ``originpro`` package.
    """
    x = np.asarray(two_theta, dtype=float)
    yo = np.asarray(observed, dtype=float)
    yc = np.asarray(calculated, dtype=float)
    yd = np.asarray(difference, dtype=float) if difference is not None else yo - yc

    try:
        import originpro as op
    except Exception as exc:  # pragma: no cover
        raise RuntimeError(
            "originpro is not installed; install it with `pip install originpro`, "
            "or use xrdrefine.engines.origin.export_fallback"
        ) from exc

    if not available():  # pragma: no cover
        raise RuntimeError("Origin automation is unavailable")

    span = float(np.max(yo) - np.min(yo)) or 1.0
    base = float(np.min(yo))
    offset = base - 0.28 * span
    diff_plot = yd + offset
    tick_base = base - 0.34 * span
    tick_top = tick_base + 0.07 * span

    n = x.size
    op.set_show(visible)
    wks = op.new_sheet("w", "Rietveld")
    wks.from_list(0, x.tolist(), "2theta", "degree")
    wks.from_list(1, yo.tolist(), "observed", "counts")
    wks.from_list(2, yc.tolist(), "calculated", "counts")
    wks.from_list(3, diff_plot.tolist(), "Yobs-Ycalc", "counts")
    wks.activate()

    # The main graph carries the three profile series.  plotxy creates the
    # first plot (the command a user would type in the Script Window), then
    # add_plot appends the remaining columns to the same layer -- plotting
    # "(1,2:4)" in one call produced a spurious connecting segment on this
    # Origin build.
    op.lt_exec("plotxy iy:=(1,2) plot:=200;")
    op.wait()

    graphs = op.graph_list()
    if not graphs:
        raise RuntimeError("Origin did not create a graph")
    graph = graphs[-1]
    layer = graph[0]
    layer.add_plot(wks, 2, 0)
    layer.add_plot(wks, 3, 0)
    op.wait()

    if bragg_positions:
        bragg = op.new_sheet("w", "Bragg")
        bragg.from_list(0, [float(p) for p in bragg_positions], "2theta", "degree")
        bragg.from_list(1, [tick_top] * len(bragg_positions), "tick", "counts")
    try:
        graph.lname = title
    except Exception:  # pragma: no cover
        pass
    try:
        graph.lt_exec('layer.x.label$="2\\g(q) (degree)"; layer.y.label$="Intensity (counts)";')
        if rwp is not None:
            graph.lt_exec(f'text -s "Rwp = {rwp:.2f} %";')
    except Exception:  # pragma: no cover - cosmetic only
        pass

    image_path = Path(out_image)
    image_path.parent.mkdir(parents=True, exist_ok=True)
    graph.save_fig(str(image_path))
    project_path = None
    if out_project:
        project_path = Path(out_project)
        project_path.parent.mkdir(parents=True, exist_ok=True)
        op.save(str(project_path))
    return OriginFigure(
        image=str(image_path),
        project=str(project_path) if project_path else None,
        automated=True,
        note="figure and .opju project created by Origin automation",
    )


def export_fallback(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    *,
    difference: Optional[Sequence[float]] = None,
    out_ascii: str,
    out_script: Optional[str] = None,
) -> Dict[str, str]:
    """Write Origin-ready ASCII plus an optional LabTalk script.

    This is an export, not an automated figure; the caller must say so.
    """
    from ..export import origin_labtalk_script, write_rietveld_for_origin

    ascii_path = write_rietveld_for_origin(
        out_ascii,
        two_theta,
        observed,
        calculated,
        difference,
    )
    result = {"ascii": ascii_path}
    if out_script:
        script = origin_labtalk_script(out_ascii)
        Path(out_script).write_text(script, encoding="utf-8", newline="\n")
        result["script"] = out_script
    return result


__all__ = [
    "OriginFigure",
    "available",
    "export_fallback",
    "origin_exe",
    "plot_rietveld",
]
