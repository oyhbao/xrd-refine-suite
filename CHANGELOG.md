# Changelog

All notable changes are documented here.  The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.3.1] — 2026-12-07

### Added — defensible minor-phase handling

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

## [0.3.0] — 2026-12-07

### Added — multi-phase refinement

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
  honest caveat that a phase with R_Bragg ≈ 95 % is not well constrained.
- Engine fix: a `PcrDocument` loaded from a template may be written to the
  staged copy (the guard still protects the original).
- `set_ncy` can widen the NCY field when a two-digit cycle count is needed.


## [0.2.2] — 2026-12-07

### Added — figure palette matched to the journal style

- `xrdrefine.themes` with the ``paper-small-2025`` palette taken from the
  Rietveld figures in the group's target journal (observed black open
  circles, calculated red, difference blue, Bragg ticks yellow/green), plus
  a colour-blind-safe alternative.
- `engines.origin.plot_rietveld` now accepts a `theme` and a per-phase Bragg
  mapping (`{"Pm-3m": [...], "R3c": [...]}`), styles the plots through the
  Origin `Plot` object and saves the themed `.opju`.
- The matplotlib fallback uses the same palette, so both renderers agree.
- Test asserting the journal palette values.

## [0.2.1] — 2026-12-07

### Added — the complete process, not just the refinement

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

## [0.2.0] — 2026-12-07

### Changed 鈥?the architecture now follows the laboratory reality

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
- Added `xrdrefine.pipeline.run_joint_workflow`: vault 鈫?Jade 鈫?FullProf 鈫?  Origin, with a joint manifest and a mandatory integrity check.
- Added `xrdrefine.update`: release check, documented update plan, optional
  execution.
- CLI: `xrdrefine joint`, `xrdrefine update`.
- FullProf success is now judged by parsed reliability factors plus the
  absence of hard errors; statistical warnings are reported separately.

### Validation

- Joint workflow exercised on FullProf's own LaB6 lab-X-ray example
  (Rwp 鈮?21.4 %), with the vault proving the source file is byte-identical.
- 52 tests, including vault tampering, PCR column preservation and the joint
  pipeline.

## [0.1.0] 鈥?2026-12-07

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
- Line-broadening cross-checks are unreliable above ~1 碌m or for heavily
  overlapping peaks; use Rietveld there.

