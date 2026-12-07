"""Origin bridge: automate the figure in Origin itself.

Origin exposes a COM automation server, so the figure can be produced by the
same software the group already uses, while the data still comes from the
parsed FullProf output.  When Origin (or ``originpro``) is unavailable, the
bridge degrades to a self-describing ASCII file plus a LabTalk script, which
is deliberately *not* described as an automated figure.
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


def plot_rietveld(
    two_theta: Sequence[float],
    observed: Sequence[float],
    calculated: Sequence[float],
    *,
    difference: Optional[Sequence[float]] = None,
    out_image: str,
    out_project: Optional[str] = None,
    title: str = "Rietveld refinement",
    visible: bool = False,
) -> OriginFigure:
    """Create an observed/calculated/difference figure inside Origin.

    Requires a licensed Origin installation and the ``originpro`` package.
    The Origin instance is hidden by default so a batch run does not steal
    focus from the operator.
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
            "or use xrdrefine.export.write_rietveld_for_origin + origin_labtalk_script"
        ) from exc

    if not available():  # pragma: no cover
        raise RuntimeError("Origin automation is unavailable")

    op.set_show(visible)
    wks = op.new_sheet("w", "Rietveld")
    wks.from_list(0, x.tolist(), "2theta", "degree")
    wks.from_list(1, yo.tolist(), "observed", "counts")
    wks.from_list(2, yc.tolist(), "calculated", "counts")
    wks.from_list(3, yd.tolist(), "difference", "counts")

    graph = op.new_graph(title)
    layer = graph[0]
    layer.add_plot(wks, 1, 0)  # observed vs 2theta
    layer.add_plot(wks, 2, 0)  # calculated
    layer.add_plot(wks, 3, 0)  # difference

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
        note="figure created by Origin automation",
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
