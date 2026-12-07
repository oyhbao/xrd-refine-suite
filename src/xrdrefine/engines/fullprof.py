"""FullProf engine: stage a control file, run the real binary, parse its output."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..pcref import PcrDocument
from ..rietveld.runner import FullProfRun, FullProfRunner, write_dat
from ..rietveld.summary import RietveldResult, parse_sum


@dataclass
class TemplateRun:
    """One refinement executed from an existing, known-good control file."""

    run: FullProfRun
    staged_pcr: Path
    staged_dat: Path
    template: Path
    original_dat: Optional[Path] = None

    @property
    def result(self) -> Optional[RietveldResult]:
        return self.run.result


def prepare_control_file(
    template_pcr: str | os.PathLike,
    staged_dat: str | os.PathLike,
    workdir: str | os.PathLike,
    *,
    name: Optional[str] = None,
) -> tuple[PcrDocument, Path]:
    """Copy a template ``.pcr`` and its data into a workdir with matching stems.

    FullProf derives the data-file name from the control-file stem, so the two
    must share a basename inside the working directory.
    """
    workdir = Path(workdir).resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    template = Path(template_pcr).resolve()
    stem = name or template.stem
    target_pcr = workdir / f"{stem}.pcr"
    target_dat = workdir / f"{stem}.dat"
    if target_pcr.exists():
        raise FileExistsError(target_pcr)
    if target_dat.exists():
        raise FileExistsError(target_dat)

    shutil.copy2(template, target_pcr)
    shutil.copy2(Path(staged_dat).resolve(), target_dat)
    # Load from the *template* so the write guard protects the original; the
    # edited document is written to the staged copy, never back to the source.
    doc = PcrDocument.load(template)
    return doc, target_dat


def run_template(
    template_pcr: str | os.PathLike,
    staged_dat: str | os.PathLike,
    workdir: str | os.PathLike,
    *,
    edit=None,
    executable: Optional[str] = None,
    timeout: float = 300.0,
    name: Optional[str] = None,
) -> TemplateRun:
    """Run FullProf from a template control file.

    ``edit`` is an optional callable ``(PcrDocument) -> None`` applied to the
    staged copy before execution; use it for cell perturbations or to release
    parameters.  The template itself is never modified.
    """
    doc, target_dat = prepare_control_file(template_pcr, staged_dat, workdir, name=name)
    if edit is not None:
        edit(doc)
        doc.write(target_dat.with_suffix(".pcr"))

    runner = FullProfRunner(executable, timeout=timeout)
    run = runner.run(str(target_dat.with_suffix(".pcr")), workdir=str(workdir))
    return TemplateRun(
        run=run,
        staged_pcr=target_dat.with_suffix(".pcr"),
        staged_dat=target_dat,
        template=Path(template_pcr).resolve(),
        original_dat=Path(staged_dat).resolve(),
    )


def pattern_to_dat(pattern, workdir: str | os.PathLike, stem: str = "data") -> Path:
    """Convert a :class:`~xrdrefine.pattern.Pattern` to a FullProf ``.dat``."""
    target = Path(workdir) / f"{stem}.dat"
    write_dat(pattern, str(target))
    return target


__all__ = [
    "FullProfRun",
    "FullProfRunner",
    "RietveldResult",
    "TemplateRun",
    "parse_sum",
    "pattern_to_dat",
    "prepare_control_file",
    "run_template",
]
