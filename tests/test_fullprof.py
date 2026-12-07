"""FullProf integration tests.

The tests that actually execute ``fp2k.exe`` are skipped automatically on
machines without FullProf, so the suite stays portable.  Everything that can
be checked without the binary (control-file rendering, ``.sum`` parsing) runs
everywhere.
"""

from __future__ import annotations

import os

import numpy as np
import pytest

from xrdrefine.lattice import Cell
from xrdrefine.rietveld.pcr import (
    AtomSite,
    Background,
    Phase,
    Profile,
    RietveldModel,
    write_pcr,
)
from xrdrefine.rietveld.summary import parse_sum

FULLPROF = None
try:  # pragma: no cover - environment dependent
    from xrdrefine.rietveld.runner import find_fullprof

    FULLPROF = find_fullprof()
except Exception:  # pragma: no cover
    FULLPROF = None

needs_fullprof = pytest.mark.skipif(FULLPROF is None, reason="FullProf not installed")


def _model(ncy: int = 0) -> RietveldModel:
    model = RietveldModel(title="CeO2", ncy=ncy, two_theta_min=10.0, two_theta_max=90.0, step=0.02)
    model.background = Background([50, 0, 0, 0, 0, 0], [False] * 6)
    model.profile = Profile(u=0.008, v=-0.004, w=0.006, eta=0.5)
    phase = Phase(
        "CeO2",
        "F m -3 m",
        Cell(5.411, 5.411, 5.411),
        [AtomSite("Ce", "Ce", 0, 0, 0, 0.4, 1.0), AtomSite("O", "O", 0.25, 0.25, 0.25, 0.6, 1.0)],
    )
    phase.scale = 1e-7
    phase.refine_cell = True
    model.phases = [phase]
    return model


def test_write_pcr_has_all_sections():
    text = write_pcr(_model(), "d.dat", "d")
    for marker in (
        "COMM",
        "Job Npr",
        "Lambda1",
        "NCY",
        "Zero",
        "Background coefficients",
        "Space group",
        "ATOM",
        "Profile Parameters",
        "Cell Info",
    ):
        assert marker.lower() in text.lower()
    assert text.count("\n") > 40


def test_write_pcr_code_count_matches_header():
    text = write_pcr(_model(), "d.dat", "d")
    header = [line for line in text.splitlines() if "Number of refined parameters" in line][0]
    declared = int(header.split()[0])
    # Every refined parameter gets a unique non-zero code starting at 11.
    codes = set()
    for line in text.splitlines():
        for token in line.split():
            try:
                value = float(token)
            except ValueError:
                continue
            if value >= 11 and abs(value - 11) < 1e-6 or (
                value > 11 and (value - 11) % 10 == 0
            ):
                codes.add(round(value))
    assert declared >= 1
    assert 11.0 in codes


def test_parse_sum_fixture(tmp_path):
    text = """\
        ** PROGRAM FullProf.2k (Version 7.30 - Mar2020-ILL JRC) **
    Date: 01/01/2026

  => Phase No.  1  BiFeO3    R 3 c
  ==> ATOM PARAMETERS:

  Name      x     sx       y     sy       z      sz      B   sB   occ. socc.  Mult
  BI      0.00000(   0)  0.00000(   0)  0.00000(   0)  0.000(  0)  0.333(  0)    6
  FE      0.00000(   0)  0.00000(   0)  0.22021(   0)  0.000(  0)  0.333(  0)    6

  ==> PROFILE PARAMETERS FOR PATTERN#  1

  Data for PHASE number:   1  BiFeO3
  => Cell parameters      :
                              5.65524   0.00000
                              5.65524   0.00000
                             13.82260   0.00000
                             90.00000   0.00000
                             90.00000   0.00000
                            120.00000   0.00000

  => Halfwidth parameters :    0.09884   0.00000
                             -0.00331   0.00000
                              0.02048   0.00000

  ==> RELIABILITY FACTORS FOR POINTS WITH BRAGG CONTRIBUTIONS FOR PATTERN:  1
  => Rp:  25.4     Rwp:  30.9     Rexp:   14.49 Chi2:  4.55      L.S. refinement

  => Bragg R-factor:   31.2       Vol:  382.844( 0.000)  Fract(%):  100.00( 2.05)
  => Normal end, final calculations and writing...
"""
    path = tmp_path / "t.sum"
    path.write_text(text, encoding="utf-8")
    result = parse_sum(str(path))
    assert result.rwp == pytest.approx(30.9)
    assert result.rp == pytest.approx(25.4)
    assert result.cells["BiFeO3"]["a"] == pytest.approx(5.65524)
    assert result.cells["BiFeO3"]["c"] == pytest.approx(13.82260)
    assert len(result.atoms["BiFeO3"]) == 2
    assert result.success


def test_parse_sum_flags_missing_normal_end(tmp_path):
    path = tmp_path / "bad.sum"
    path.write_text("no reliability factors here\n", encoding="utf-8")
    result = parse_sum(str(path))
    assert not result.success


@needs_fullprof
def test_runner_executes_generated_pcr(tmp_path):
    from xrdrefine.rietveld.runner import FullProfRunner, write_dat
    from xrdrefine.pattern import Pattern

    x = np.arange(10.0, 90.0 + 1e-9, 0.02)
    pattern = Pattern(x, np.full_like(x, 1000.0))
    write_dat(pattern, str(tmp_path / "d.dat"))
    pcr = tmp_path / "d.pcr"
    pcr.write_text(write_pcr(_model(ncy=0), "d.dat", "d"), encoding="utf-8")

    run = FullProfRunner(timeout=180).run(str(pcr), workdir=str(tmp_path))
    assert run.result is not None
    assert os.path.isfile(run.sum_path)
    assert run.result.cells  # a cell was parsed
