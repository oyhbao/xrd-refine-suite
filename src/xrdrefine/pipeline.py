"""The joint FullProf + Jade + Origin workflow.

This is the module that encodes the actual laboratory pipeline:

1. **Vault** the raw measurement (read-only, SHA-256, staged copy).
2. **Jade** receives a file it can open, and its exported peak table can be
   ingested afterwards.  Jade's GUI step is documented, not simulated.
3. **FullProf** refines the staged copy from an existing control file; the
   software performs every crystallographic calculation.
4. **Origin** builds the figure from the parsed profile (COM when available).
5. **Vault verification** re-hashes the original and writes the proof.

Nothing in this module writes to the raw file, and nothing re-implements the
refinement physics.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import engines
from .engines import fullprof as fp_engine
from .engines import jade as jade_engine
from .engines import origin as origin_engine
from .io import load_pattern
from .pattern import Pattern
from .vault import DataVault


@dataclass
class JointResult:
    """Result of one joint workflow run."""

    workdir: str
    staged_raw: str
    jade_input: str
    jade_procedure: List[Dict[str, str]] = field(default_factory=list)
    fullprof: Optional[Dict[str, object]] = None
    origin: Optional[Dict[str, object]] = None
    vault: Dict[str, object] = field(default_factory=dict)
    unchanged: bool = False
    manifest: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        return {
            "workdir": self.workdir,
            "staged_raw": self.staged_raw,
            "jade_input": self.jade_input,
            "jade_procedure": self.jade_procedure,
            "fullprof": self.fullprof,
            "origin": self.origin,
            "vault": self.vault,
            "unchanged": self.unchanged,
            "manifest": self.manifest,
        }


def run_joint_workflow(
    raw_path: str | os.PathLike,
    workdir: str | os.PathLike,
    *,
    template_pcr: Optional[str | os.PathLike] = None,
    fullprof_executable: Optional[str] = None,
    fullprof_timeout: float = 300.0,
    edit_control: Optional[Callable] = None,
    write_jade: bool = True,
    launch_jade: bool = False,
    jade_exe: str = jade_engine.JADE_DEFAULT,
    origin_image: Optional[str] = None,
    origin_project: Optional[str] = None,
    run_origin: bool = False,
    pattern: Optional[Pattern] = None,
) -> JointResult:
    """Execute the vault -> Jade -> FullProf -> Origin pipeline.

    Parameters
    ----------
    raw_path:
        The untouched measurement.  It is registered and staged; it is never
        opened for writing.
    template_pcr:
        An existing, known-good FullProf control file for this measurement.
        The engine stages it, optionally edits the copy, and runs ``fp2k``.
    edit_control:
        Optional ``(PcrDocument) -> None`` used to perturb or release
        parameters on the staged copy.
    run_origin:
        When true and an image path is given, the figure is produced inside
        Origin through COM; otherwise the data are exported for Origin.
    """
    workdir_path = Path(workdir).resolve()
    workdir_path.mkdir(parents=True, exist_ok=True)

    vault = DataVault(workdir_path)
    record = vault.register(raw_path)
    # Stage under a distinct name so it can never collide with the FullProf
    # data file that the engine creates for the control-file stem.
    staged = vault.stage(record, name=f"source_{record.original.name}")

    if pattern is None:
        pattern = load_pattern(str(staged))

    result = JointResult(
        workdir=str(workdir_path),
        staged_raw=str(staged),
        jade_input="",
    )

    # -- Jade ---------------------------------------------------------
    if write_jade:
        jade_path = jade_engine.write_input(pattern, workdir_path / "jade_input.txt")
        result.jade_input = str(jade_path)
        result.jade_procedure = jade_engine.procedure()
        if launch_jade:
            jade_engine.launch(jade_path, exe=jade_exe)

    # -- FullProf -----------------------------------------------------
    if template_pcr is not None:
        stem = Path(template_pcr).stem
        dat_source = workdir_path / f"{stem}_input.dat"
        if not dat_source.exists():
            if staged.suffix.lower() == ".dat":
                # The measurement already is a FullProf data file: copy the
                # bytes verbatim so the refinement input is identical to the
                # original, not a re-serialised approximation.
                import shutil

                shutil.copy2(staged, dat_source)
            else:
                fp_engine.pattern_to_dat(pattern, workdir_path, stem=f"{stem}_input")
        template_run = fp_engine.run_template(
            template_pcr,
            dat_source,
            workdir_path,
            edit=edit_control,
            executable=fullprof_executable,
            timeout=fullprof_timeout,
            name=stem,
        )
        run = template_run.run
        summary = {
            "template": str(template_run.template),
            "pcr": str(template_run.staged_pcr),
            "dat": str(template_run.staged_dat),
            "success": run.success,
            "exit_code": run.exit_code,
            "duration_s": run.duration_s,
            "errors": run.errors,
            "result": run.result.to_dict() if run.result else None,
        }
        result.fullprof = summary

    # -- Origin -------------------------------------------------------
    if origin_image and result.fullprof and result.fullprof.get("result"):
        from .io.fullprof import read_prf

        prf_path = Path(str(result.fullprof["pcr"])).with_suffix(".prf")
        if prf_path.is_file():
            prf = read_prf(str(prf_path))
            rwp = result.fullprof["result"].get("rwp")
            if run_origin and origin_engine.available():
                figure = origin_engine.plot_rietveld(
                    prf.two_theta,
                    prf.y_obs,
                    prf.y_calc,
                    difference=prf.y_diff,
                    out_image=origin_image,
                    out_project=origin_project,
                    visible=False,
                )
                result.origin = {
                    "automated": figure.automated,
                    "image": figure.image,
                    "project": figure.project,
                    "note": figure.note,
                }
            else:
                fallback = origin_engine.export_fallback(
                    prf.two_theta,
                    prf.y_obs,
                    prf.y_calc,
                    difference=prf.y_diff,
                    out_ascii=str(Path(origin_image).with_suffix(".txt")),
                )
                result.origin = {
                    "automated": False,
                    "files": fallback,
                    "note": "exported for Origin; not an automated figure",
                    "rwp": rwp,
                }

    # -- Vault verification -------------------------------------------
    report = vault.verify()
    result.unchanged = report.unchanged
    result.vault = vault.manifest()

    manifest_payload = {
        "schema": "xrdrefine.joint/1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "raw": str(Path(raw_path).resolve()),
        "raw_sha256": record.sha256,
        "workflow": result.to_dict(),
    }
    manifest_path = vault.write_json("joint_manifest.json", manifest_payload)
    result.manifest = str(manifest_path)

    if not result.unchanged:
        raise RuntimeError(
            "the raw measurement changed during the workflow: "
            + "; ".join(report.issues)
        )
    return result


__all__ = ["JointResult", "run_joint_workflow"]
