## [0.6.3] — 2026-12-13

### Fixed

- ietveld.summary.parse_sum assigned the **Bragg-contribution** R factors to
  `rwp` and the conventional full-pattern block to `rwp_bragg`.  The
  conventional block (first `Rp/Rwp/Chi2` line) is now the primary value and
  the Bragg subset is kept in `rwp_bragg`.  This inverted every runner Rwp
  reported so far (e.g. 30.1 vs the correct 30.4).
- 	ests/test_summary.py: regression test for the two-block layout.
# Changelog

All notable changes are documented here.  The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.6.1] 鈥?2026-12-13

### Added

- `docs/requirements-zh.md`: the twelve hard requirements for a publishable
  two-phase BF-BT analysis, each mapped to where it is enforced and how it is
  verified, plus a delivery self-check list.
- The repo skill (`skill/xrd-refinement/SKILL.md`) now carries the same rules
  and points at the requirements document.

### Fixed

- `skill/xrd-refinement/SKILL.md` was stored as GBK-mojibake; rewritten as
  UTF-8 and re-synced to the local skills directory.

## [0.6.0] 鈥?2026-12-13

### Added

- `xrdrefine.engines.jade_wpf`: a Jade-equivalent whole-pattern fit for when
  the Jade GUI cannot be driven.  SNIP background + peak search + pseudo-Voigt
  profile fits + peak table (`2theta`, `d`, `fwhm`, `eta`, `height`, `area`,
  `area_percent`, e.s.d.) with a provenance JSON (input SHA-256, parameters).
  The input pattern is never modified and repeated runs are bit-identical.
- `tests/test_jade_wpf.py`: determinism, non-destructiveness, provenance and
  report-file coverage.

### Notes

- The profile fit is explicitly **not** a Rietveld refinement; `area_percent`
  is a local peak-area fraction.  Phase fractions still come from the
  FullProf `.sum`.
- `strip_ka2=True` is available but degraded the residual on the test data
  (14.4 % 鈫?32.4 %); the default keeps the measured K-alpha2 satellites.

## [0.5.0] 鈥?2026-12-13

### Added

- `xrdrefine.report.deconvolve`: constrained Gaussian peak deconvolution with
  adjustable areas, for the semi-quantitative "鍒嗗嘲" figures.  Calculated
  reflection positions are kept within `center_tolerance`; a shared FWHM is
  refined with physical bounds; the result reports `area` and `area_percent`
  separately from any Rietveld phase fraction.
- `xrdrefine.report.region_residuals`: unweighted Rwp / max residual per
  2theta window, so single-phase and two-phase models can be compared inside
  the diagnostic regions (global weighted Rwp still comes from `.sum`).
- `xrdrefine.report.write_components`: CSV export of centre/FWHM/height/area.
- `xrdrefine.io.jade.write_jade_classic`: the classic ASCII layout
  (title + `start end step` + one intensity per line) that Jade 6.5 actually
  opens; `jade.write_input` now defaults to it (`style="classic"`).

### Fixed

- `jade.write_input` no longer emits the two-column layout by default: Jade
  reported "Unable to Read Scan ID" for it.
- `deconvolve` seeds free centres from the strongest local maxima; an evenly
  spaced guess drifted to the window edge when components were close.

## [0.4.0] 鈥?2026-12-10

### Added

- `xrdrefine.report.sum_summary`: reads the **weighted** Rp/Rwp/Rexp/Chi2 and
  the per-phase fractions from a FullProf ``.sum``.
- `xrdrefine.report.three_panel`: main fit (20-70 deg) with separate Bragg
  tick rows plus the 30.5-32.5 deg and 38-40 deg diagnostic zoom windows.
- `read_prf` no longer aborts on a malformed row; it skips it, so sparse or
  page-broken ``.prf`` files are parsed without artificial gaps.

### Fixed

- The unweighted ``sqrt(sum((o-c)^2)/sum(o^2))`` must not be used as Rwp: it
  disagrees with FullProf's weighted value and can invert the single-phase vs
  two-phase ranking.  Documentation and tests now pin this down.

## [0.3.4] 鈥?2026-12-07

### Changed

- Added the `paper-bfo` theme (green R3C / purple Pbnm) matching the group's
  BFO manuscript figures.
- Origin figure labels are now Obs / Calc / Diff and Bragg-<phase>, with
  `Intensity (a.u.)` and `2Theta (degree)` axis titles.
## [0.3.3] 鈥?2026-12-07

### Changed

- New MDI Jade 6.5 installation detected at
  `C:\Program Files (x86)\MDI Jade 6\jade6.exe` (version 6.05.0026); the
  bridge default now points there, still overridable with `JADE_EXE`.
  The new build registers no COM automation interface either, so Jade
  remains a file bridge (input + procedure + exported peak table).
## [0.3.2] 鈥?2026-12-07

### Changed

- The Jade path is now read from `JADE_EXE` (falling back to
  `D:\MDI Jade 6\jade6.exe`), so a reinstall to a different location needs
  no code edit.  The old Jade 6.5 installation was removed at the user's
  request; a full backup is kept at `D:\Downloads\Jade6_backup_20261207.zip`.
## [0.3.1] 閳?2026-12-07

### Added 閳?defensible minor-phase handling

- `multiphase.constrain_phase_cell`: fix a minor phase to its published cell
  instead of letting it drift and absorb background misfit.
- Worked two-phase BiFeO3 result with Pbnm fixed to ICSD 162895:
  Rwp 28.7 %, R3c 83.2 % (R_Bragg 31.3), Pbnm 16.9 % (R_Bragg 66.2);
  single-phase Rwp 30.6 % gives a 6.2 % gain, so the second phase is
  statistically supported but not structurally well determined.
- Test for the constrained-cell edit.

### Investigated

- Jade cannot be driven headlessly on this workstation: 32-bit VB6, no COM
  registration, and the 64-bit automation stack cannot see its menus.  Its
  only programmatic route is the Task Macro / Auto-Processing system, whose
  file format is not documented in the readable help.  A Jade-equivalent
  background + K-alpha2 clean was tested and did **not** improve the Pbnm
  constraint (Rwp 82.6 %); the limiting factor is model identifiability, not
  data cleanliness.  This is recorded rather than papered over.

## [0.3.0] 閳?2026-12-07

### Added 閳?multi-phase refinement

- `.sum` parsing is now genuinely per phase: every cell block, atom block,
  Bragg R and weight fraction is assigned to ``phase1``, ``phase2`` ...
  instead of only the first phase.
- `.hkl` parsing returns ``{phase: [reflections]}``, so the Origin figure can
  draw one Bragg tick colour per phase.
- `xrdrefine.multiphase`: `sanitise_multi_phase` (unique scale/cell code per
  phase, neutral Pref1), `phase_summaries`, `fraction_check` (fractions must
  sum to 100 %) and `rwp_gain` (does the second phase earn its place).
- `results.json` now contains a `phases` list with fraction, cell, atoms,
  Bragg R and reflection count.
- Worked two-phase BiFeO3 example (R3c + Pbnm, Rwp 28.5 %), including the
  honest caveat that a phase with R_Bragg 閳?95 % is not well constrained.
- Engine fix: a `PcrDocument` loaded from a template may be written to the
  staged copy (the guard still protects the original).
- `set_ncy` can widen the NCY field when a two-digit cycle count is needed.


## [0.2.2] 閳?2026-12-07

### Added 閳?figure palette matched to the journal style

- `xrdrefine.themes` with the ``paper-small-2025`` palette taken from the
  Rietveld figures in the group's target journal (observed black open
  circles, calculated red, difference blue, Bragg ticks yellow/green), plus
  a colour-blind-safe alternative.
- `engines.origin.plot_rietveld` now accepts a `theme` and a per-phase Bragg
  mapping (`{"Pm-3m": [...], "R3c": [...]}`), styles the plots through the
  Origin `Plot` object and saves the themed `.opju`.
- The matplotlib fallback uses the same palette, so both renderers agree.
- Test asserting the journal palette values.

## [0.2.1] 閳?2026-12-07

### Added 閳?the complete process, not just the refinement

- xrdrefine.project: collects the FullProf four-piece set (`.pcr`,
  `.cif`, `.sum`, `.hkl` plus `.dat/.prf/.out`) into a portable
  folder with a hash manifest, parses `.hkl` and reproduces the
  WinPLOTR-style multicolumn table (2theta, Yobs, Ycalc, Yobs-Ycalc,
  background, Bragg positions).
- xrdrefine.jade_fallback: decides when FullProf needs the Jade fallback
  (Rwp/GoF gate or hard error), writes a Jade-ready input and a checklist,
  and imports the cleaned two-column pattern Jade exports.
- esults.json / esults.csv now include cell parameters **with e.s.d.**
  parsed from the `.sum`, atoms, phase fractions and Bragg R.
- Origin figure is now a complete workflow: observed/calculated/difference
  plus a separate Bragg sheet, saved as a real `.opju` project.  The graph
  is created with LabTalk `plotxy` and `add_plot` because a single
  `plotxy` over several columns produced a spurious segment on this build.
- `DataVault.stage` no longer sets the Windows read-only attribute (the
  write guard remains); cleanup no longer fails with `WinError 5`.

## [0.2.0] 閳?2026-12-07

### Changed 闁?the architecture now follows the laboratory reality

Refinement is no longer re-implemented in Python.  The package is a
**conductor** for the three programs that already do the physics.

- Added `xrdrefine.vault`: SHA-256 registry, read-only staging, write guard
  and before/after verification.  A workflow that would touch a raw file now
  raises `VaultViolation`.
- Added `xrdrefine.pcref`: exact-column editing of FullProf `.pcr` files.
  Values that do not fit their original column span raise instead of shifting
  the file, and the template itself can never be overwritten.
- Added `xrdrefine.engines.fullprof`: stage a known-good control file, run
  `fp2k.exe`, parse `.sum`/`.prf`.
- Added `xrdrefine.engines.jade`: Jade-safe input writer, operator launch,
  peak-table import and the verified menu-by-menu procedure.  The missing
  COM interface is documented rather than worked around.
- Added `xrdrefine.engines.origin`: Origin COM automation for the
  observed/calculated/difference figure, with an explicit ASCII + LabTalk
  fallback that is never described as an automated figure.
- Added `xrdrefine.pipeline.run_joint_workflow`: vault 闁?Jade 闁?FullProf 闁?  Origin, with a joint manifest and a mandatory integrity check.
- Added `xrdrefine.update`: release check, documented update plan, optional
  execution.
- CLI: `xrdrefine joint`, `xrdrefine update`.
- FullProf success is now judged by parsed reliability factors plus the
  absence of hard errors; statistical warnings are reported separately.

### Validation

- Joint workflow exercised on FullProf's own LaB6 lab-X-ray example
  (Rwp 闁?21.4 %), with the vault proving the source file is byte-identical.
- 52 tests, including vault tampering, PCR column preservation and the joint
  pipeline.

## [0.1.0] 闁?2026-12-07

### Added

- Pattern container, tolerant readers (text, FullProf `.dat`/`.prf`,
  PANalytical `.xrdml`, Rigaku `.ras`), SNIP/polynomial backgrounds,
  Rackinger K-alpha2 stripping.
- Noise-aware peak search and pseudo-Voigt fitting with e.s.d.
- Scherrer, Williamson-Hall and Caglioti analyses.
- Cell refinement for all seven crystal systems.
- Embedded spglib-derived symmetry database (35 settings) with closure and
  Wyckoff checks; embedded Waasmaier-Kirfel form factors validated by
  `f0(0) = Z`.
- Forward diffraction model for validation.
- FullProf control-file writer, runner and `.sum` parser.
- Origin-ready export, publication figures, provenance manifests, CLI.
- 41 tests and a ground-truth self-check benchmark.

### Known limitations

- Bruker `.raw`/`.brml` are not parsed natively (deliberate).
- Line-broadening cross-checks are unreliable above ~1 绾板 or for heavily
  overlapping peaks; use Rietveld there.





