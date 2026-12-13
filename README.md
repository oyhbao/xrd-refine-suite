# xrdrefine

**A reproducible conductor for the FullProf + Jade + Origin XRD workflow.**

Laboratory XRD refinement is a conversation between three programs: **Jade**
finds phases, **FullProf** performs the Rietveld calculation, **Origin** makes
the figure. The physics is already in the software — what is missing is a
controlled, auditable path between them.

`xrdrefine` provides exactly that path, under three hard rules:

1. **The raw measurement is never modified.** Every file is registered in a
   vault with its SHA-256, staged as a read-only copy, and re-hashed at the
   end. A workflow that would change the original raises instead of
   succeeding.
2. **Refinement is performed by the software, not by this package.** FullProf
   executes the Rietveld calculation; `xrdrefine` prepares the control file,
   invokes `fp2k.exe`, and parses the `.sum`. The Python analysis modules are
   independent *cross-checks*, clearly labelled as such.
3. **Every run is reproducible and the plugin can be updated.** A joint
   manifest records inputs, parameters, engine versions and output hashes; a
   version check and a documented update path keep the plugin current.

---

## The joint workflow

```
raw pattern (read-only, SHA-256 registered)
        │  vault.register + vault.stage  ->  read-only copy
        ▼
[1] Jade        write a Jade-safe two-column file; operator runs
                background / Find Peaks / Search-Match; export the peak table
        │  engines.jade
        ▼
[2] FullProf    stage an existing known-good .pcr, optionally edit the copy
                at exact columns, run fp2k.exe, parse .sum/.prf
        │  engines.fullprof
        ▼
[3] Origin      build observed / calculated / difference in Origin via COM,
                or export a self-describing ASCII + LabTalk script
        │  engines.origin
        ▼
vault.verify  ->  originals byte-identical; joint_manifest.json written
```

One call runs the whole chain:

```python
from xrdrefine import run_joint_workflow

result = run_joint_workflow(
    r"D:\xrd\BFO-H1\BFO_H1.dat.dat",
    r"D:\work\BFO-H1",
    template_pcr=r"D:\xrd\BFO-H1\BFO_H1.pcr",
    origin_image=r"D:\work\BFO-H1\rietveld.png",
    run_origin=True,          # COM if Origin is available
)
print(result.unchanged)                 # True == raw file untouched
print(result.fullprof["result"]["rwp"]) # from FullProf's own .sum
```

CLI:

```bash
xrdrefine joint BFO_H1.dat.dat work/ --template BFO_H1.pcr --origin --origin-image work/fig.png
xrdrefine update
```

---

### Figure theme

Colours are matched to the Rietveld figures in the target journal:
**observed = black open circles, calculated = red, difference = blue,
Bragg ticks = yellow (phase 1) / green (phase 2)**.  The palette lives in
`xrdrefine.themes` and is used by both the Origin automation and the
matplotlib fallback:

```python
from xrdrefine.engines import origin
origin.plot_rietveld(
    prf.two_theta, prf.y_obs, prf.y_calc, difference=prf.y_diff,
    bragg_positions={"Pm-3m": pos_a, "R3c": pos_b},   # per-phase colours
    theme="paper-small-2025",
    out_image="rietveld.png", out_project="rietveld.opju",
)
```

---

### Multi-phase refinement

A two-phase control file is a different animal: each phase needs its own
scale, cell and Bragg ticks, and a repeated refinement code silently couples
two parameters (FullProf treats it as a constraint).  `sanitise_multi_phase`
gives every phase its own code block and neutralises runaway preferred
orientation:

```python
from xrdrefine.multiphase import sanitise_multi_phase

res = run_joint_workflow(
    "BFO_H1.dat.dat", "work/two-phase",
    template_pcr="BFO_H1 - pbnm.pcr",
    edit_control=lambda doc: sanitise_multi_phase(doc, ncy=20),
    origin_image="rietveld.png", origin_project="rietveld.opju",
    run_origin=True,
)
for phase in res.results["phases"]:
    print(phase["name"], phase["fraction_percent"], phase["cell"]["a"], phase["bragg_r"])
```

The result is per phase: weight fraction, cell ± e.s.d., atoms, Bragg R and
the number of reflections.  `fraction_check` verifies that the fractions sum
to 100 %, and `rwp_gain` quantifies whether the second phase actually earns
its place.

Worked example on the two-phase BiFeO3 project (R3c + Pbnm), with the minor
phase's cell **fixed to the literature value** (ICSD 162895) instead of being
allowed to drift:

| phase | fraction | a (Å) | c (Å) | Bragg R | reflections |
|---|---:|---:|---:|---:|---:|
| R3c | 83.2 % | 5.65585 | 13.80735 | 31.3 | 30 |
| Pbnm | 16.9 % | 5.61328 (fixed) | 7.97114 (fixed) | 66.2 | 91 |

Rwp = 28.7 %, GoF = 3.96, raw file unchanged.  Single-phase R3c gives
Rwp = 30.6 %, so the second phase improves the fit by 6.2 % — statistically
supported, but with R_Bragg = 66 % it is **not structurally well determined**.
The defensible sentence is therefore "a minor Pbnm component is present and
improves the fit", *not* "the Pbnm fraction is 16.9 %".  Letting the Pbnm cell
float freely produced a 16 % fraction with R_Bragg ≈ 95 %, which is worse in
every sense: the code reports both, and `rwp_gain`/`fraction_check` keep the
decision explicit.

Professional recipe (implemented in `xrdrefine.multiphase`):

1. `sanitise_multi_phase` — one scale/cell code per phase, neutral Pref1;
2. `constrain_phase_cell` — fix the minor phase to its published cell;
3. refine scale + major-phase cell first, then atoms;
4. quote a fraction only when its Bragg R is acceptable, otherwise quote an
   upper limit.

---

### Publication figures (main panel + two zooms)

`xrdrefine.report` renders the layout used in the group's manuscript: one
main panel (20-70 deg) with Observed / Calculated / Difference and the Bragg
positions as separate tick rows, plus the two diagnostic windows at
30.5-32.5 deg (R3c splitting) and 38-40 deg (Pm-3m peak):

```python
from xrdrefine.report import sum_summary, three_panel

summary = sum_summary("R3C.sum")      # weighted Rwp from FullProf, not recomputed
three_panel(
    two_theta, observed, calculated,
    bragg={"R3C": r3c_positions, "PM3M": pm3m_positions},
    rwp=summary["Rwp"],
    title="(a) R3C + PM3M",
    out="figure2.png",
)
```

**Never recompute Rwp with the unweighted formula.**  FullProf uses Poisson
weights and the background-corrected Ynet, so an unweighted
`sqrt(sum((o-c)^2)/sum(o^2))` can be *lower* than the quoted Rwp and can even
reorder single-phase vs two-phase.  Always read the first ``Rwp:`` value from
the ``.sum``: for the BFO-BT example the two-phase fit is 30.4 %, the PM3M-only
fit 30.7 % and the R3c-only fit 37.3 % - i.e. the two-phase model is the best,
as it must be.

### Peak deconvolution (semi-quantitative 分峰)

FullProf cannot always resolve overlapping reflections of different phases.
For the publication figures the group deconvolutes the diagnostic window into
Gaussian components with adjustable areas.  This is **not** a Rietveld
refinement: report the areas as local peak-area fractions, never as phase
contents.

```python
from xrdrefine.report import deconvolve, write_components

result = deconvolve(
    two_theta, observed,
    n_peaks=2,
    window=(30.5, 32.5),
    centers=[31.585, 31.678],   # calculated reflections; +-0.05 deg
    width_bounds=(0.15, 0.6),
)
for c in result.components:
    print(c.center, c.fwhm, c.area_percent)
write_components("components.csv", result)
```

If the calculated reflections are closer than the instrumental FWHM, a
three-component fit collapses (one area goes to zero or a centre hits the
bound).  That is the honest answer: report only the components the resolution
supports.  Omitting `centers` frees the centres, which can over-fit; keep the
calculated positions for a defensible figure.

### Comparing models region by region

```python
from xrdrefine.report import region_residuals

stats = region_residuals(two_theta, observed, calculated,
                         regions={"main": (30.5, 32.5), "weak": (38.0, 40.0)})
# {"main": {"rwp_unweighted": 7.1, ...}, "weak": {"rwp_unweighted": 38.1, ...}}
```

These numbers are unweighted and only for **relative** model comparison; the
authoritative weighted Rwp stays the first ``Rwp:`` value in the ``.sum``.

### Jade without automation (whole-pattern fit substitute)

Jade 6 registers no COM server, so its "Fit Background → Find Peaks → Fit Peak
Profile" loop is reproduced numerically instead:

```python
from xrdrefine.engines.jade_wpf import whole_pattern_fit, write_wpf_report

result = whole_pattern_fit(pattern, wavelength=1.54056, source="sample.dat")
print(result.rwp, len(result.peaks))
write_wpf_report(result, "out/")      # peaks.csv + curves.csv + report.json
```

The fit is profile-only (pseudo-Voigt on a SNIP background); `area_percent` is a
local peak-area fraction, **not** a phase content.  The input file is hashed
before and after and never modified; two runs on the same input give identical
numbers.  Keep the Cu K-alpha2 satellite rows or model the doublet by Rietveld —
naive `strip_ka2=True` degrades the residual (14.4 % → 32.4 % on the test data).

---

## Requirements (验收标准)

The hard requirements for a publishable two-phase BF-BT analysis — FullProf-only
Rietveld, `.sum` weighted Rwp, Origin figures, the six-panel layout, the
deconvolution rules and the "simulate it if it cannot be driven" rule — are
written down in [`docs/requirements-zh.md`](docs/requirements-zh.md).  Every
delivery is checked against that list, item by item.

---

## What one run produces

```
run_dir/
├── project/                    # the four files FullProf leaves behind
│   ├── sample.pcr   sample.cif   sample.sum   sample.hkl
│   └── sample.dat   sample.prf   sample.out   project_manifest.json
├── multicolumns.txt            # 2theta, Yobs, Ycalc, Yobs-Ycalc, Backg + Bragg positions
├── results.json  results.csv   # R factors, cell ± e.s.d., atoms, phase fractions, Bragg R
├── rietveld.opju               # Origin project with the Rietveld graph
├── rietveld.png                # the rendered figure
├── jade_checklist.md           # only when the fit needs the Jade fallback
└── joint_manifest.json         # hashes, parameters, vault proof
```

`multicolumns.txt` is the table the WinPLOTR step produces: 2-theta, observed,
calculated, observed − calculated, background, and the Bragg positions
(2-theta, d, h, k, l, multiplicity) taken from `.hkl`.  It is what the Origin
figure is built from.

### Jade as the fallback

FullProf is always tried first.  If `Rwp` exceeds the gate, `GoF` is far from
1, or FullProf reports a hard error, the run writes `jade_checklist.md` and a
Jade-ready `jade_input.txt`, and does **not** pretend the fit is publishable.
The documented recovery is the one used in the lab:

1. Jade: fit the background, find the peaks, fit the profile, inspect the
   residual;
2. Jade: `File -> Save -> Primary pattern as *.txt` (the cleaned 2θ/intensity
   pair);
3. feed that cleaned txt back and re-run FullProf.

---

## What each bridge really does

| Program | Interface | What `xrdrefine` does | What it does **not** do |
|---|---|---|---|
| **FullProf** | `fp2k.exe` console | stage `.pcr`/`.dat`, exact-column edits, run, parse `.sum`/`.prf` | recompute Rwp, cell or structure factors |
| **Jade** | GUI only (no COM registered) | write Jade-safe input, launch for the operator, read exported peak tables, ship the exact procedure | pretend to drive the GUI or clone proprietary algorithms |
| **Origin** | COM (`originpro`) | create the workbook and the observed/calculated/difference graph, save figure/project | fake a figure when Origin is absent |

Verified on this workstation: Jade 6.5 registers **no** `Jade.*` ProgID or
TypeLib, so a file bridge plus a documented procedure is the honest
integration. Origin 2024 exposes COM and `originpro` is used when present.

---

## Data-integrity contract

```python
from xrdrefine.vault import DataVault

vault = DataVault("work")
record = vault.register("BFO_H1.dat.dat")
staged = vault.stage(record)          # read-only copy, hash verified
# ... run everything on `staged` ...
vault.assert_untouched()              # raises if the original changed
```

`vault.guard(path)` refuses to return a path that aliases a registered
original, so an accidental `open(path, "w")` fails loudly. The joint manifest
contains the before/after hashes and an explicit `unchanged` flag.

---

## Scientific self-check

* 52 automated tests (`python -m pytest tests -q`).
* Symmetry operators are checked for **group closure** and Wyckoff
  multiplicity for every registered space group.
* X-ray form factors are checked against `f0(0) = Z` for every element.
* The joint workflow is tested against FullProf's own **LaB6 lab-X-ray
  example**: the software refines it (Rwp ≈ 21.4 %) and the vault proves the
  source file is byte-identical afterwards.
* Line-broadening cross-checks are validated against synthetic ground truth;
  their validity limits are documented in `reports/selfcheck.md` instead of
  being hidden.

---

## Continuous updates

```bash
xrdrefine update            # compare installed version with the latest tag
xrdrefine update --apply    # execute the documented update commands
```

```python
from xrdrefine.update import check, plan_update, manifest
print(check().to_dict())
print(plan_update())
```

The plugin is a normal Python package: `pip install -e .` from a checkout, or
`pip install --upgrade git+https://github.com/oyhbao/xrd-refine-suite.git`.
Semantic versioning, a changelog, and CI on every push keep upgrades
predictable.

---

## Install

```bash
git clone https://github.com/oyhbao/xrd-refine-suite.git
cd xrd-refine-suite
python -m pip install -e ".[dev]"
```

FullProf is external: set `FULLPROF_EXE` or let the runner find
`C:\FullProf_Suite\fp2k.exe`. Origin automation needs `pip install originpro`
and a licensed Origin.

## Agent skill

`skill/xrd-refinement/SKILL.md` makes a DeepSeek Harness agent follow this
workflow automatically for any refinement request. Install with:

```bash
cp -r skill/xrd-refinement ~/.dsh/skills/
```

## Citing

Cite via [`CITATION.cff`](CITATION.cff). FullProf must be cited separately
(Rodríguez-Carvajal, *Physica B* **192**, 55, 1993).

## License

MIT. See [LICENSE](LICENSE).
