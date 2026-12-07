# Publication checklist for an XRD refinement

Use this before submitting a figure or a table that contains Rietveld or
line-broadening numbers.

## Data

- [ ] Raw file archived unchanged; its SHA-256 is in the manifest.
- [ ] Wavelength and Kα2 ratio stated.
- [ ] 2θ range, step and counting time stated.
- [ ] Any smoothing or trimming recorded as a parameter, not done "by eye".

## Background and profile

- [ ] Background model named (SNIP parameters, or polynomial order).
- [ ] Profile function named (pseudo-Voigt / TCH) and U, V, W reported.
- [ ] Zero-offset reported.
- [ ] Preferred orientation and asymmetry either refined or justified as fixed.

## Rietveld

- [ ] Space group and setting stated (e.g. `R 3 c`, hexagonal axes).
- [ ] Starting structure and its source cited (ICSD/COD/PDF number).
- [ ] Number of refined parameters and the release order described.
- [ ] Rwp, Rp, Rexp, χ² (GoF) reported **from FullProf's `.sum`**, not recomputed by hand.
- [ ] Difference curve shown, not just quoted Rwp.
- [ ] Occupancies and Biso constrained to physical ranges; free variables justified.
- [ ] Phase fractions, if multi-phase, with e.s.d.
- [ ] Bragg R-factor reported when discussing site occupancies.

## Line broadening (if used)

- [ ] Instrumental broadening measured on LaB6/Si and corrected.
- [ ] Kα2 stripped or modelled.
- [ ] Williamson-Hall R² reported.
- [ ] Scherrer constant K stated.
- [ ] The size is not claimed when D exceeds the reliable regime (~1 µm).

## Figures

- [ ] Observed / calculated / difference clearly distinguished.
- [ ] Bragg tick marks for each phase, in distinct colours.
- [ ] Axis labels include units.
- [ ] Resolution sufficient for print (vector or ≥ 600 dpi).
- [ ] The figure can be regenerated from the archived script.

## Reproducibility

- [ ] `manifest.json` archived alongside the data.
- [ ] `reproduce_*.py` runs and re-verifies every input hash.
- [ ] Package versions and FullProf binary hash recorded.
- [ ] FullProf cited separately (Rodríguez-Carvajal 1993).
