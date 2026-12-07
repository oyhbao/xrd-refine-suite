"""The complete laboratory process: FullProf + Jade + Origin.

This module encodes the workflow the group actually uses, in order:

1. **Vault** the raw measurement (read-only, SHA-256, staged copy).
2. **Jade** receives a file it can open; its exported peak table and a
   cleaned two-column pattern can be imported.  Jade is the *fallback* when
   FullProf cannot reach a publication-grade fit.
3. **FullProf** refines the staged copy from an existing control file; the
   software performs every crystallographic calculation.
4. **Project bundle**: the ``.pcr``, ``.cif``, ``.sum`` and ``.hkl`` are
   collected into a portable folder, exactly the four files a collaborator
   needs.
5. **Multicolumn export**: ``2theta``, ``Yobs``, ``Ycalc``, ``Yobs-Ycalc``,
   background and the Bragg positions, i.e. the table WinPLOTR produces.
6. **Results**: ``results.json`` / ``results.csv`` with R factors, cell
   (with e.s.d.), atoms, phase fractions and Bragg R.
7. **Origin**: the graph is built inside Origin (COM) and saved as an
   ``.opju`` project, or exported as ASCII plus a LabTalk script.
8. **Vault verification** writes proof that the raw file never changed.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional

from . import jade_fallback as jade_fb
from . import project as project_mod
from .engines import fullprof as fp_engine
from .engines import jade as jade_engine
from .engines import origin as origin_engine
from .io import load_pattern
from .pattern import Pattern
from .vault import DataVault


@dataclass
class JointResult:
    """Everything one joint run produced."""

    workdir: str
    staged_raw: str
    jade_input: str
    jade_procedure: List[Dict[str, str]] = field(default_factory=list)
    jade_fallback: Optional[Dict[str, object]] = None
    fullprof: Optional[Dict[str, object]] = None
    project: Optional[Dict[str, object]] = None
    results: Optional[Dict[str, object]] = None
    multicolumns: Optional[str] = None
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
            "jade_fallback": self.jade_fallback,
            "fullprof": self.fullprof,
            "project": self.project,
            "results": self.results,
            "multicolumns": self.multicolumns,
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
    rwp_gate: float = 15.0,
    pattern: Optional[Pattern] = None,
) -> JointResult:
    """Execute the vault -> Jade -> FullProf -> project -> Origin pipeline."""
    workdir_path = Path(workdir).resolve()
    workdir_path.mkdir(parents=True, exist_ok=True)

    vault = DataVault(workdir_path)
    record = vault.register(raw_path)
    staged = vault.stage(record, name=f"source_{record.original.name}")

    if pattern is None:
        pattern = load_pattern(str(staged))

    result = JointResult(
        workdir=str(workdir_path),
        staged_raw=str(staged),
        jade_input="",
    )

    # -- Jade input (always prepared; executing it is the operator's step) --
    if write_jade:
        jade_path = jade_engine.write_input(pattern, workdir_path / "jade_input.txt")
        result.jade_input = str(jade_path)
        result.jade_procedure = jade_engine.procedure()
        if launch_jade:
            jade_engine.launch(jade_path, exe=jade_exe)

    # -- FullProf ---------------------------------------------------------
    if template_pcr is not None:
        import re

        # FullProf is happier without spaces in the control-file stem, and a
        # stable stem keeps the .pcr/.dat/.sum/.hkl family together.
        stem = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(template_pcr).stem)
        dat_source = workdir_path / f"{stem}_input.dat"
        if not dat_source.exists():
            if staged.suffix.lower() == ".dat":
                # Byte-identical copy: the refinement input *is* the original.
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
        result.fullprof = {
            "template": str(template_run.template),
            "pcr": str(template_run.staged_pcr),
            "dat": str(template_run.staged_dat),
            "success": run.success,
            "exit_code": run.exit_code,
            "duration_s": run.duration_s,
            "errors": run.errors,
            "result": run.result.to_dict() if run.result else None,
        }

        if run.result is not None and (workdir_path / f"{stem}.prf").is_file():
            prf, reflections = project_mod.load_project(workdir_path, stem)
            hkl_phases = project_mod.read_hkl_phases(workdir_path / f"{stem}.hkl")

            # Project bundle: .pcr .cif .sum .hkl (+ .dat .prf .out)
            result.project = project_mod.collect_artifacts(
                workdir_path, stem, workdir_path / "project"
            )

            # WinPLOTR-style multicolumn table with Bragg positions
            multicolumns = project_mod.write_multicolumns(
                workdir_path / "multicolumns.txt", prf, reflections
            )
            result.multicolumns = str(multicolumns)

            # Results table
            payload = project_mod.results_dict(run.result, reflections)
            result.results = payload
            (workdir_path / "results.json").write_text(
                json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            project_mod.write_results_csv(workdir_path / "results.csv", payload)

            # Jade fallback decision (FullProf first; Jade only if needed)
            decision = jade_fb.assess(run.result, rwp_threshold=rwp_gate)
            fallback = decision.to_dict()
            if decision.needed:
                fallback.update(jade_fb.prepare(pattern, workdir_path))
            result.jade_fallback = fallback

            # Origin figure + project
            if origin_image:
                if run_origin and origin_engine.available():
                    figure = origin_engine.plot_rietveld(
                        prf.two_theta,
                        prf.y_obs,
                        prf.y_calc,
                        difference=prf.y_diff,
                        bragg_positions={
                            name: [r.two_theta for r in group]
                            for name, group in hkl_phases.items()
                        }
                        or None,
                        rwp=run.result.rwp,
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
                    fallback_files = origin_engine.export_fallback(
                        prf.two_theta,
                        prf.y_obs,
                        prf.y_calc,
                        difference=prf.y_diff,
                        out_ascii=str(Path(origin_image).with_suffix(".txt")),
                        out_script=str(Path(origin_image).with_suffix(".ogs")),
                    )
                    result.origin = {
                        "automated": False,
                        "files": fallback_files,
                        "note": "exported for Origin; not an automated figure",
                        "rwp": run.result.rwp,
                    }

    # -- Vault verification ----------------------------------------------
    report = vault.verify()
    result.unchanged = report.unchanged
    result.vault = vault.manifest()

    manifest_payload = {
        "schema": "xrdrefine.joint/2",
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
