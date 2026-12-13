"""Jade-equivalent whole-pattern fit: deterministic, non-destructive."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pytest

from xrdrefine.engines.jade_wpf import whole_pattern_fit, write_wpf_report
from xrdrefine.pattern import Pattern


def _synthetic():
    x = np.arange(20.0, 70.0, 0.02)
    y = (
        400 * np.exp(-4 * np.log(2) * ((x - 31.54) / 0.22) ** 2)
        + 120 * np.exp(-4 * np.log(2) * ((x - 22.10) / 0.21) ** 2)
        + 60 * np.exp(-4 * np.log(2) * ((x - 38.92) / 0.24) ** 2)
        + 5
    )
    return Pattern(two_theta=x, intensity=y)


def test_wpf_finds_main_peaks_and_is_deterministic():
    pattern = _synthetic()
    first = whole_pattern_fit(pattern)
    second = whole_pattern_fit(pattern)
    assert first.rwp == pytest.approx(second.rwp, abs=1e-9)
    assert len(first.peaks) == len(second.peaks)
    centres = [p.two_theta for p in first.peaks]
    assert any(abs(c - 31.54) < 0.05 for c in centres)
    assert any(abs(c - 22.10) < 0.05 for c in centres)
    assert first.rwp < 10.0


def test_wpf_does_not_modify_the_input():
    pattern = _synthetic()
    before = np.array(pattern.intensity, copy=True)
    whole_pattern_fit(pattern)
    assert np.array_equal(before, pattern.intensity)


def test_wpf_report_files_and_provenance(tmp_path):
    data = tmp_path / "sample.dat"
    x = np.arange(20.0, 70.0, 0.02)
    y = 300 * np.exp(-4 * np.log(2) * ((x - 31.5) / 0.22) ** 2) + 4
    data.write_text("\n".join(f"{a:.4f} {b:.1f}" for a, b in zip(x, y)), encoding="utf-8")
    digest_before = hashlib.sha256(data.read_bytes()).hexdigest()

    pattern = Pattern(two_theta=x, intensity=y, metadata={"source": str(data)})
    result = whole_pattern_fit(pattern, source=str(data))
    paths = write_wpf_report(result, str(tmp_path / "out"))
    for key in ("peaks", "curves", "report"):
        assert Path(paths[key]).is_file()

    import json

    payload = json.loads(Path(paths["report"]).read_text(encoding="utf-8"))
    assert payload["source_sha256"] == digest_before
    assert payload["n_peaks"] >= 1
    assert "not a phase content" in payload["note"]
    assert hashlib.sha256(data.read_bytes()).hexdigest() == digest_before


def test_wpf_rejects_short_pattern():
    with pytest.raises(ValueError):
        whole_pattern_fit(Pattern(two_theta=np.arange(5.0), intensity=np.arange(5.0)))
