"""Origin bridge: automate the figure in Origin itself.

Origin exposes a COM automation server, so the figure can be produced by the
same software the group already uses, while the data still comes from the
parsed FullProf output.

The graph is built through Origin's own LabTalk ``plotxy`` command for the
first series (the command a user would type in the Script Window), then
``GLayer.add_plot`` appends the remaining series.  A single ``plotxy`` over
several columns produced a spurious connecting segment on this build, which is
why the two-step form is used.

Colours follow :mod:`xrdrefine.themes` (black open circles, red calculated,
blue difference, yellow/green Bragg ticks), matched to the group's target
journal figures.

When Origin (or ``originpro``) is unavailable, the bridge degrades to a
self-describing ASCII file plus a LabTalk script, which is deliberately *not*
described as an automated figure.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Sequence, Union

import numpy as np

from .. import themes as theme_mod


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


def _bragg_pairs(positions: Union[Sequence[float], Dict[str, Sequence[float]]]):
    if isinstance(positions, dict):
        return list(positions.items())
    return [("Bragg", list(positions))]


def plot_rietveld(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    *,
    difference: Optional[Sequence[float]] = None,
    bragg_positions: Optional[Union[Sequence[float], Dict[str, Sequence[float]]]] = None,
    rwp: Optional[float] = None,
    out_image: str,
    out_project: Optional[str] = None,
    title: str = "Rietveld refinement",
    visible: bool = False,
    theme: Optional[str] = None,
    y_min: Optional[float] = None,
    y_max: Optional[float] = None,
) -> OriginFigure:
    """Create an observed/calculated/difference figure inside Origin.

    ``bragg_positions`` may be a plain sequence (one phase) or a mapping
    ``{phase_name: positions}`` (several phases, each with its own colour).

    Requires a licensed Origin installation and the ``originpro`` package.
    """
    x = np.asarray(two_theta, dtype=float)
    yo = np.asarray(observed, dtype=float)
    yc = np.asarray(calculated, dtype=float)
    yd = np.asarray(difference, dtype=float) if difference is not None else yo - yc
    palette = theme_mod.get(theme)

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
    diff_plot = yd + base - 0.28 * span
    tick_base = base - 0.34 * span
    tick_top = tick_base + 0.08 * span

    op.set_show(visible)
    wks = op.new_sheet("w", "Rietveld")
    wks.from_list(0, x.tolist(), "2Theta", "degree")
    wks.from_list(1, yo.tolist(), "Obs", "counts")
    wks.from_list(2, yc.tolist(), "Calc", "counts")
    wks.from_list(3, diff_plot.tolist(), "Diff", "counts")
    wks.activate()

    op.lt_exec("plotxy iy:=(1,2) plot:=201;")  # 201: scatter for the observed
    op.wait()

    graphs = op.graph_list()
    if not graphs:
        raise RuntimeError("Origin did not create a graph")
    graph = graphs[-1]
    layer = graph[0]
    layer.add_plot(wks, 2, 0)
    layer.add_plot(wks, 3, 0)

    bragg_plots = []
    if bragg_positions:
        for index, (label, positions) in enumerate(_bragg_pairs(bragg_positions)):
            row_base = tick_base - index * 0.055 * span
            row_top = row_base + 0.055 * span
            bx: list = []
            by: list = []
            for pos in positions:
                bx.extend([float(pos), float(pos), float("nan"), float("nan")])
                by.extend([row_base, row_top, float("nan"), float("nan")])
            sheet = op.new_sheet("w", f"Bragg-{label}")
            sheet.from_list(0, bx, f"{label} 2theta", "degree")
            sheet.from_list(1, by, f"Bragg-{label}", "counts")
            bragg_plots.append(layer.add_plot(sheet, 1, 0))

    op.wait()
    plots = layer.plot_list()
    try:
        obs_plot = plots[0]
        obs_plot.color = palette.observed_color
        obs_plot.symbol_kind = palette.observed_symbol
        obs_plot.symbol_size = palette.observed_symbol_size
        if palette.observed_open:
            try:
                obs_plot.symbol_interior = False
            except Exception:  # pragma: no cover - cosmetic
                pass
        plots[1].color = palette.calculated_color
        plots[1].symbol_kind = 0
        plots[2].color = palette.difference_color
        plots[2].symbol_kind = 0
        for index, plot in enumerate(bragg_plots):
            plot.color = palette.bragg_color(index)
            plot.symbol_kind = 0
    except Exception:  # pragma: no cover - styling is cosmetic
        pass

    try:
        graph.activate()
        op.lt_exec('layer.x.label$="2\\g(q) (degree)";')
        op.lt_exec('layer.y.label$="Intensity (a.u.)";')
        op.lt_exec("layer.connect=0;")  # do not connect across missing values
        if y_min is not None:
            op.lt_exec(f"layer.y.from={y_min:g};")
        if y_max is not None:
            op.lt_exec(f"layer.y.to={y_max:g};")
    except Exception:  # pragma: no cover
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
        note=f"figure and .opju project created by Origin automation (theme={palette.name})",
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
