"""Tests for the data vault, the exact-column PCR editor and the joint workflow."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from xrdrefine.pcref import PcrDocument, PcrFormatError
from xrdrefine.vault import DataVault, VaultViolation

SYNTHETIC_PCR = """\
COMM test
!NCY  Eps  R_at  R_an  R_pr  R_gl     Thmin       Step       Thmax    PSD    Sent0
  10  0.10  1.00  1.00  1.00  1.00     10.0000   0.020000    90.0000   0.000   0.000
!
!  Zero    Code    SyCos    Code   SySin    Code  Lambda     Code MORE ->Patt# 1
   0.00000   11.00   0.00000    0.00   0.00000    0.00 0.000000    0.00   0
!     a          b         c        alpha      beta       gamma      #Cell Info
   4.157954   4.157954   4.157954  90.000000  90.000000  90.000000   
    21.00000    21.00000    21.00000    0.00000    0.00000    0.00000
"""


# ----------------------------------------------------------------------
# Vault
# ----------------------------------------------------------------------
def test_vault_registers_and_stages(tmp_path):
    raw = tmp_path / "raw.dat"
    raw.write_text("10.0 90.0\n10.02 54\n", encoding="utf-8")
    vault = DataVault(tmp_path / "work")
    record = vault.register(raw)
    staged = vault.stage(record)
    assert staged.is_file()
    assert staged.read_bytes() == raw.read_bytes()
    assert vault.verify().unchanged


def test_vault_detects_change(tmp_path):
    raw = tmp_path / "raw.dat"
    raw.write_text("a\n", encoding="utf-8")
    vault = DataVault(tmp_path / "work")
    vault.register(raw)
    raw.write_text("b\n", encoding="utf-8")
    report = vault.verify()
    assert not report.unchanged
    assert "changed" in report.issues[0]
    with pytest.raises(VaultViolation):
        vault.assert_untouched()


def test_vault_guard_blocks_original(tmp_path):
    raw = tmp_path / "raw.dat"
    raw.write_text("a\n", encoding="utf-8")
    vault = DataVault(tmp_path / "work")
    vault.register(raw)
    with pytest.raises(VaultViolation):
        vault.guard(raw)


def test_vault_manifest_contains_hash(tmp_path):
    raw = tmp_path / "raw.dat"
    raw.write_text("a\n", encoding="utf-8")
    vault = DataVault(tmp_path / "work")
    vault.register(raw)
    payload = vault.manifest()
    assert payload["unchanged"] is True
    assert payload["records"][0]["sha256"]


# ----------------------------------------------------------------------
# PCR editor
# ----------------------------------------------------------------------
def test_pcr_reads_and_sets_cell(tmp_path):
    path = tmp_path / "template.pcr"
    path.write_text(SYNTHETIC_PCR, encoding="utf-8")
    doc = PcrDocument.load(path)
    assert doc.get_cell()["a"] == pytest.approx(4.157954)
    doc.set_cell(a=4.17, b=4.17, c=4.17)
    assert doc.get_cell()["a"] == pytest.approx(4.17)


def test_pcr_preserves_columns(tmp_path):
    path = tmp_path / "template.pcr"
    path.write_text(SYNTHETIC_PCR, encoding="utf-8")
    doc = PcrDocument.load(path)
    before = doc.lines[doc.cell_line_index() + 1]
    doc.set_cell(a=4.1)
    after = doc.lines[doc.cell_line_index() + 1]
    assert len(before) == len(after)


def test_pcr_refuses_template_overwrite(tmp_path):
    path = tmp_path / "template.pcr"
    path.write_text(SYNTHETIC_PCR, encoding="utf-8")
    doc = PcrDocument.load(path)
    with pytest.raises(PcrFormatError):
        doc.write(path)


def test_pcr_rejects_value_too_wide(tmp_path):
    path = tmp_path / "template.pcr"
    path.write_text(SYNTHETIC_PCR, encoding="utf-8")
    doc = PcrDocument.load(path)
    with pytest.raises(PcrFormatError):
        doc.set_cell(a=123456789.123456)


def test_pcr_writes_edited_copy(tmp_path):
    path = tmp_path / "template.pcr"
    path.write_text(SYNTHETIC_PCR, encoding="utf-8")
    doc = PcrDocument.load(path)
    doc.set_cell(c=4.2)
    out = tmp_path / "work" / "edited.pcr"
    doc.write(out)
    assert out.is_file()
    assert PcrDocument.load(out).get_cell()["c"] == pytest.approx(4.2)


# ----------------------------------------------------------------------
# Joint workflow (requires the real FullProf example)
# ----------------------------------------------------------------------
FULLPROF_EXAMPLE = Path(r"C:\FullProf_Suite\Examples\LaB6rx.pcr")
FULLPROF_DATA = Path(r"C:\FullProf_Suite\Examples\LaB6rx.dat")


@pytest.mark.skipif(
    not (FULLPROF_EXAMPLE.is_file() and FULLPROF_DATA.is_file()),
    reason="FullProf LaB6rx example not present",
)
def test_joint_workflow_keeps_raw_untouched(tmp_path):
    from xrdrefine.pipeline import run_joint_workflow

    result = run_joint_workflow(
        FULLPROF_DATA,
        tmp_path,
        template_pcr=FULLPROF_EXAMPLE,
        origin_image=str(tmp_path / "figure.png"),
        run_origin=False,
    )
    assert result.unchanged
    assert result.fullprof is not None
    assert result.fullprof["success"] is True
    assert result.fullprof["result"]["rwp"] > 0
    assert Path(result.jade_input).is_file()
    assert Path(result.manifest).is_file()
    # Complete process: project bundle, multicolumns, results, Jade decision
    assert result.project is not None
    assert "project_manifest.json" in [
        Path(p).name for p in Path(result.project["project_dir"]).iterdir()
    ]
    assert result.results is not None
    assert result.results["Rwp"] > 0
    assert Path(result.multicolumns).is_file()
    assert (Path(result.workdir) / "results.csv").is_file()
    assert result.jade_fallback is not None


def test_origin_fallback_writes_ascii_and_script(tmp_path):
    from xrdrefine.engines.origin import export_fallback

    files = export_fallback(
        [10.0, 11.0, 12.0],
        [1.0, 2.0, 3.0],
        [1.1, 1.9, 3.2],
        out_ascii=str(tmp_path / "figure.txt"),
        out_script=str(tmp_path / "figure.ogs"),
    )
    assert Path(files["ascii"]).is_file()
    assert Path(files["script"]).is_file()


def test_paper_theme_matches_journal_palette():
    from xrdrefine import themes

    palette = themes.get("paper-small-2025")
    assert palette.observed_color.lower() == "#000000"
    assert palette.calculated_color.lower() == "#e00000"
    assert palette.difference_color.lower() == "#1f4eba"
    assert len(palette.bragg_colors) >= 2
    assert themes.get().name == palette.name
