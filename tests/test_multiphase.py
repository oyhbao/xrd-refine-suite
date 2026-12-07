"""Multi-phase refinement: parsing, sanitising and reporting."""

from __future__ import annotations

from pathlib import Path

import pytest

from xrdrefine.multiphase import (
    fraction_check,
    rwp_gain,
    sanitise_multi_phase,
)
from xrdrefine.pcref import PcrDocument
from xrdrefine.rietveld.summary import parse_sum

BFO_SUM = Path(r"D:\xrd\BFO-H1\BFO_H1 - pbnm.sum")
BFO_PCR = Path(r"D:\xrd\BFO-H1\BFO_H1 - pbnm.pcr")
BFO_DAT = Path(r"D:\xrd\BFO-H1\BFO_H1.dat.dat")


def test_rwp_gain_decides_on_second_phase():
    supported = rwp_gain(28.0, 15.0)
    assert supported["gain_percent"] == pytest.approx(46.4, abs=0.2)
    assert "supported" in supported["decision"]
    unsupported = rwp_gain(15.00, 14.99)
    assert "not supported" in unsupported["decision"]


def test_fraction_check_flags_sum():
    class _R:
        phase_fractions = {"a": 60.0, "b": 40.0}

    assert fraction_check(_R())["ok"] is True

    class _Bad:
        phase_fractions = {"a": 60.0, "b": 30.0}

    assert fraction_check(_Bad())["ok"] is False


@pytest.mark.skipif(not BFO_SUM.is_file(), reason="two-phase BFO example not present")
def test_two_phase_sum_is_parsed_per_phase():
    result = parse_sum(str(BFO_SUM))
    assert result.phase_count == 2
    assert len(result.cells) == 2
    assert len(result.atoms) == 2
    assert len(result.phase_fractions) == 2
    assert abs(sum(result.phase_fractions.values()) - 100.0) < 1.0
    # R3c and Pbnm cells must not be confused with each other.
    cells = list(result.cells.values())
    assert cells[0]["c"] > 10.0  # R3c, c ~ 13.8 A
    assert cells[1]["c"] < 10.0  # Pbnm, c ~ 7.3 A


@pytest.mark.skipif(
    not (BFO_PCR.is_file() and BFO_DAT.is_file()),
    reason="two-phase BFO control file not present",
)
def test_sanitise_assigns_unique_codes(tmp_path):
    doc = PcrDocument.load(BFO_PCR)
    sanitise_multi_phase(doc, ncy=20)
    out = tmp_path / "sanitised.pcr"
    doc.write(out)
    text = out.read_text(encoding="utf-8", errors="replace")
    # The two phases must not share the same refinement code.
    assert " 11.00" in text
    assert " 21.00" in text
    # Preferred orientation is neutralised.
    assert "1.00000" in text


@pytest.mark.skipif(not BFO_PCR.is_file(), reason="two-phase BFO control file not present")
def test_constrain_phase_cell_uses_literature_values():
    from xrdrefine.multiphase import (
        cell_line_indices,
        constrain_phase_cell,
        profile_block_indices,
    )

    doc = PcrDocument.load(BFO_PCR)
    sanitise_multi_phase(doc, ncy=20)
    constrain_phase_cell(doc, 1, (5.61328, 5.64697, 7.97114, 90.0, 90.0, 90.0))
    blocks = profile_block_indices(doc)
    values_line, codes_line = cell_line_indices(doc, blocks[1])
    tokens = doc.token_values(doc.lines[values_line])
    assert float(tokens[0]) == pytest.approx(5.61328)
    assert float(tokens[2]) == pytest.approx(7.97114)
    assert doc.token_values(doc.lines[codes_line])[:6] == ["0.00"] * 6
