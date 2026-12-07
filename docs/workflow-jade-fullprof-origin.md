# The Jade → FullProf → Origin workflow

This document explains *why* the three tools are used together, what each one
is actually good at, and how `xrdrefine` replaces or records each step.

## 1. Division of labour

| Tool | Strength | Weakness |
|---|---|---|
| **MDI Jade** | Fast background, peak search, phase identification (PDF), profile fitting, quick size/strain | GUI-only, closed source, Plus modules licence-gated; no audit trail |
| **FullProf** | Full Rietveld: structure, occupancy, profile, quantitative phase analysis, standard R-factors | Control file (`*.pcr`) is fixed-format and unforgiving; results live in `*.sum` |
| **Origin** | Publication figures, error bars, insets | Manual; the figure can silently drift from the data |

`xrdrefine` does not try to replace the physics of FullProf.  It replaces the
*glue*: it reproduces the auditable calculations Jade performs, generates and
runs FullProf inputs, parses its output, and exports figures and tables whose
provenance is recorded.

## 2. Recommended pipeline

```
raw pattern
   │  xrdrefine.io.load_pattern
   ▼
[1] preprocess: background (SNIP / polynomial) + optional Kα2 strip
   │  xrdrefine.preprocess
   ▼
[2] peak search + pseudo-Voigt fit          (auditable Jade equivalent)
   │  xrdrefine.peaks
   ▼
[3] size / strain: Scherrer, Williamson-Hall, Caglioti
   │  xrdrefine.size_strain
   ▼
[4] Rietveld: .pcr + .dat → fp2k → .sum
   │  xrdrefine.rietveld
   ▼
[5] figure: observed / calculated / difference + Bragg ticks
   │  xrdrefine.plotting  →  Origin export
   ▼
[6] provenance manifest + reproduction script
      xrdrefine.provenance
```

## 3. Where each number comes from

* **d-spacing** — Bragg's law applied to the fitted 2θ, never to a manually
  typed number.
* **FWHM** — from a bounded pseudo-Voigt fit; the e.s.d. comes from the
  Jacobian, not from a repeated-fit heuristic.
* **Crystallite size** — Scherrer with an explicit `K` (0.9 by default) and
  explicitly *not* instrument-corrected unless you ask for it.
* **Strain** — the slope of the Williamson-Hall line divided by 4; the sign
  is meaningful.
* **Rwp / GoF** — parsed from FullProf's own `.sum`, preferring the
  Bragg-contribution set.

## 4. Common failure modes and what to do

| Symptom | Likely cause | Fix |
|---|---|---|
| W-H R² < 0.5 | overlapping peaks, Kα2 not stripped, or wrong instrument width | strip Kα2, increase `min_distance_deg`, or use Rietveld |
| Recovered size >> expected | instrumental broadening treated as sample broadening | supply Caglioti U/V/W from a LaB6 or Si standard |
| FullProf: `FindFMT: separator missing` | control file field widths are wrong | use `xrdrefine.rietveld.pcr.write_pcr` or start from a known-good `.pcr` |
| FullProf: `NO REFLECTIONS FOUND` | space-group symbol spelling or cell/range mismatch | use the spelling FullProf writes (`R 3 c`, `F m -3 m`), check Thmin/Thmax |
| Yobs is ~100× too small | variable-width `.dat` was mis-parsed by FullProf | write `.dat` with `write_dat` (fixed-width fields) |

## 5. When to stop using Jade

Use Jade for phase identification and as a sanity check.  Do not use it as
the primary source of a publication number when the same calculation can be
reproduced by `xrdrefine`, because the latter can be re-run by a referee.
