"""FullProf control-file (``.pcr``) generation.

Instead of template-patching a text file, the toolkit keeps a structured
:class:`RietveldModel` and renders a fresh, canonical ``.pcr`` for every
refinement stage.  That makes the parameter-release schedule explicit,
diff-able and reproducible: the model is the source of truth, the text file
is a build artefact.

FullProf reads ``.pcr`` files with fixed-column Fortran formats.  Rather than
guessing format strings, every numeric block below is rendered by *placing
tokens at the exact columns* that FullProf 7.x itself writes.  The column map
was recovered from a control file accepted by the real ``fp2k.exe`` and is
re-verified end to end in the test suite.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from ..lattice import Cell

_CODE_START = 11
_CODE_STEP = 10


@dataclass
class AtomSite:
    """One atom in the asymmetric unit, with its refinement switches."""

    label: str
    element: str
    x: float
    y: float
    z: float
    biso: float = 0.0
    occ: float = 1.0
    refine_x: bool = False
    refine_y: bool = False
    refine_z: bool = False
    refine_biso: bool = False
    refine_occ: bool = False

    def copy(self) -> "AtomSite":
        return AtomSite(
            self.label,
            self.element,
            self.x,
            self.y,
            self.z,
            self.biso,
            self.occ,
            self.refine_x,
            self.refine_y,
            self.refine_z,
            self.refine_biso,
            self.refine_occ,
        )


@dataclass
class Phase:
    """A crystalline phase and its profile/scale refinement switches."""

    name: str
    space_group: str
    cell: Cell
    atoms: List[AtomSite]
    scale: float = 1.0
    refine_scale: bool = True
    refine_cell: bool = False
    refine_atoms: bool = False

    def copy(self) -> "Phase":
        return Phase(
            name=self.name,
            space_group=self.space_group,
            cell=Cell(*self.cell.as_tuple(), esd=self.cell.esd),
            atoms=[a.copy() for a in self.atoms],
            scale=self.scale,
            refine_scale=self.refine_scale,
            refine_cell=self.refine_cell,
            refine_atoms=self.refine_atoms,
        )


@dataclass
class Background:
    """Polynomial background (FullProf stores six coefficients)."""

    coefficients: List[float] = field(default_factory=lambda: [0.0] * 6)
    refine: List[bool] = field(default_factory=lambda: [True] * 6)

    def copy(self) -> "Background":
        return Background(list(self.coefficients), list(self.refine))


@dataclass
class Profile:
    """Instrumental profile: Caglioti U, V, W, X, Y plus asymmetry."""

    u: float = 0.01
    v: float = -0.002
    w: float = 0.006
    x: float = 0.0
    y: float = 0.0
    eta: float = 0.5
    asym1: float = 0.0
    asym2: float = 0.0
    asym3: float = 0.0
    asym4: float = 0.0
    pref1: float = 0.0
    pref2: float = 0.0
    refine_u: bool = True
    refine_v: bool = True
    refine_w: bool = True
    refine_x: bool = False
    refine_y: bool = False
    refine_eta: bool = False
    refine_asym: bool = False
    refine_pref: bool = False

    def copy(self) -> "Profile":
        return Profile(**{k: getattr(self, k) for k in self.__dataclass_fields__})


@dataclass
class RietveldModel:
    """Everything FullProf needs, independent of the text format."""

    title: str = "xrdrefine refinement"
    wavelength1: float = 1.54056
    wavelength2: float = 1.54439
    ratio: float = 0.5
    two_theta_min: float = 10.0
    two_theta_max: float = 90.0
    step: float = 0.02
    ncy: int = 0
    eps: float = 0.1
    zero: float = 0.0
    refine_zero: bool = True
    background: Background = field(default_factory=Background)
    profile: Profile = field(default_factory=Profile)
    phases: List[Phase] = field(default_factory=list)

    def copy(self) -> "RietveldModel":
        return RietveldModel(
            title=self.title,
            wavelength1=self.wavelength1,
            wavelength2=self.wavelength2,
            ratio=self.ratio,
            two_theta_min=self.two_theta_min,
            two_theta_max=self.two_theta_max,
            step=self.step,
            ncy=self.ncy,
            eps=self.eps,
            zero=self.zero,
            refine_zero=self.refine_zero,
            background=self.background.copy(),
            profile=self.profile.copy(),
            phases=[p.copy() for p in self.phases],
        )


class _Codes:
    """Allocates sequential FullProf refinement tags (11, 21, 31, ...)."""

    def __init__(self) -> None:
        self._next = 0
        self.count = 0

    def code(self, refined: bool) -> float:
        if not refined:
            return 0.0
        value = _CODE_START + _CODE_STEP * self._next
        self._next += 1
        self.count += 1
        return float(value)


class _Line:
    """A character canvas that places tokens at fixed columns."""

    def __init__(self) -> None:
        self._chars: List[str] = []

    def put(self, column: int, text: str) -> "_Line":
        if column < 0:
            raise ValueError("column must be non-negative")
        while len(self._chars) < column + len(text):
            self._chars.append(" ")
        for offset, char in enumerate(text):
            self._chars[column + offset] = char
        return self

    def render(self) -> str:
        return "".join(self._chars)


def _f(value: float, decimals: int = 5) -> str:
    return f"{value:.{decimals}f}"


def _c(value: float) -> str:
    return f"{value:.2f}"


def _site_multiplicity(space_group: str, atom: AtomSite) -> int:
    from .. import symmetry

    try:
        return symmetry.multiplicity(space_group, (atom.x, atom.y, atom.z))
    except KeyError:
        return 1


def _crystal_system(cell: Cell) -> str:
    a, b, c = cell.a, cell.b, cell.c
    al, be, ga = cell.alpha, cell.beta, cell.gamma
    close = lambda x, y: abs(x - y) < 1e-3
    right = lambda x: close(x, 90.0)
    if close(a, b) and close(b, c) and right(al) and right(be) and right(ga):
        return "cubic"
    if close(a, b) and right(al) and right(be) and right(ga):
        return "tetragonal"
    if close(a, b) and right(al) and right(be) and close(ga, 120.0):
        return "hexagonal"
    if close(a, b) and close(b, c) and close(al, be) and close(be, ga):
        return "rhombohedral"
    if right(al) and right(be) and right(ga):
        return "orthorhombic"
    if right(al) and right(ga):
        return "monoclinic"
    return "triclinic"


def _cell_flags(phase: Phase) -> List[bool]:
    if not phase.refine_cell:
        return [False] * 6
    table = {
        "cubic": [True, False, False, False, False, False],
        "tetragonal": [True, False, True, False, False, False],
        "hexagonal": [True, False, True, False, False, False],
        "rhombohedral": [True, False, False, False, False, True],
        "orthorhombic": [True, True, True, False, False, False],
        "monoclinic": [True, True, True, False, True, False],
        "triclinic": [True] * 6,
    }
    return table[_crystal_system(phase.cell)]


def write_pcr(model: RietveldModel, dat_name: str, pcr_stem: str) -> str:
    """Render a canonical FullProf ``.pcr`` and return it as text."""
    if not model.phases:
        raise ValueError("a RietveldModel needs at least one phase")

    codes = _Codes()
    out: List[str] = []

    def add(line: "_Line | str") -> None:
        out.append(line.render() if isinstance(line, _Line) else line)

    nphase = len(model.phases)
    add(f"COMM {model.title}")
    add("! Current global Chi2 (Bragg contrib.) =      0.000    ")
    add(f"! Files => DAT-file: {dat_name},  PCR-file: {pcr_stem}")
    add("!Job Npr Nph Nba Nex Nsc Nor Dum Iwg Ilo Ias Res Ste Nre Cry Uni Cor Opt Aut")
    add("    0   5   1   0   0   0   0   0   0   0   0   0   0   0   0   0   0   0   1")
    add("!")
    add("!Ipr Ppl Ioc Mat Pcr Ls1 Ls2 Ls3 NLI Prf Ins Rpa Sym Hkl Fou Sho Ana")
    add("    0   0   1   0   1   0   4   0   0   3  10  -1   0   2   0   0   1")
    add("!")
    add("! Lambda1  Lambda2    Ratio    Bkpos    Wdt    Cthm     muR   AsyLim   Rpolarz  2nd-muR -> Patt# 1")
    line = (
        _Line()
        .put(0, f"{model.wavelength1:11.6f}")
        .put(11, f"{model.wavelength2:11.6f}")
        .put(22, f"{model.ratio:10.5f}")
        .put(32, f"{40.0:10.3f}")
        .put(42, f"{8.0:10.4f}")
        .put(52, f"{0.91:10.4f}")
        .put(62, f"{0.0:10.4f}")
        .put(72, f"{50.0:9.2f}")
        .put(81, f"{0.0:10.4f}")
        .put(91, f"{0.0:10.4f}")
    )
    add(line)
    add("!")
    add("!NCY  Eps  R_at  R_an  R_pr  R_gl     Thmin       Step       Thmax    PSD    Sent0")
    line = (
        _Line()
        .put(0, f"{model.ncy:5d}")
        .put(5, f"{model.eps:6.2f}")
        .put(11, f"{1.0:6.2f}")
        .put(17, f"{1.0:6.2f}")
        .put(23, f"{1.0:6.2f}")
        .put(29, f"{1.0:6.2f}")
        .put(35, f"{model.two_theta_min:13.4f}")
        .put(48, f"{model.step:12.6f}")
        .put(60, f"{model.two_theta_max:12.4f}")
        .put(72, f"{0.0:8.3f}")
        .put(80, f"{0.0:8.3f}")
    )
    add(line)
    add("!")
    add("!")

    nparam_index = len(out)
    out.append("        0    !Number of refined parameters")
    add("!")
    add("!  Zero    Code    SyCos    Code   SySin    Code  Lambda     Code MORE ->Patt# 1")
    add(
        _Line()
        .put(0, f"{model.zero:10.5f}")
        .put(13, _c(codes.code(model.refine_zero)))
        .put(18, f"{0.0:9.5f}")
        .put(29, _c(0.0))
        .put(34, f"{0.0:9.5f}")
        .put(45, _c(0.0))
        .put(49, f"{0.0:9.6f}")
        .put(61, _c(0.0))
        .put(68, "0")
    )

    bg = model.background
    if len(bg.coefficients) != 6:
        raise ValueError("FullProf background needs exactly six coefficients")
    bg_codes = [codes.code(flag) for flag in bg.refine]
    add("!   Background coefficients/codes  for Pattern#  1  (Polynomial of 6th degree)")
    add(
        _Line().put(0, "".join(f"{v:12.3f}" for v in bg.coefficients))
    )
    add(_Line().put(0, "".join(f"{v:12.2f}" for v in bg_codes)))

    for index, phase in enumerate(model.phases, start=1):
        add("!-------------------------------------------------------------------------------")
        add(
            f"!  Data for PHASE number: {index:3d}  ==> Current R_Bragg for Pattern#  1:  0.0000"
        )
        add("!-------------------------------------------------------------------------------")
        add(phase.name)
        add("!")
        add("!Nat Dis Ang Pr1 Pr2 Pr3 Jbt Irf Isy Str Furth       ATZ    Nvk Npr More")
        add(
            _Line()
            .put(0, f"{len(phase.atoms):4d}")
            .put(4, f"{0:4d}")
            .put(8, f"{0:4d}")
            .put(12, f"{0.0:4.1f}")
            .put(16, f"{1.0:4.1f}")
            .put(20, f"{2.0:4.1f}")
            .put(24, f"{0:4d}")
            .put(28, f"{0:4d}")
            .put(32, f"{0:4d}")
            .put(36, f"{0:4d}")
            .put(40, f"{0:4d}")
            .put(44, f"{100.0:15.3f}")
            .put(59, f"{0:4d}")
            .put(63, f"{5:4d}")
            .put(67, f"{0:4d}")
        )
        add("!")
        add("!")
        add(f"{phase.space_group:<24}<--Space group symbol")
        add("!Atom   Typ       X        Y        Z     Biso       Occ     In Fin N_t Spc /Codes")
        add("!    beta11   beta22   beta33   beta12   beta13   beta23  /Codes")

        for atom in phase.atoms:
            # FullProf 7.30 uses this slot as an isotropic-anisotropic switch:
            # 2 is accepted for isotropic atoms (it is what FullProf writes
            # itself), while other values make the beta block mandatory.
            n_t = 2
            add(
                _Line()
                .put(0, f"{atom.label:<7}")
                .put(7, f"{atom.element:<6}")
                .put(15, _f(atom.x))
                .put(24, _f(atom.y))
                .put(33, _f(atom.z))
                .put(42, _f(atom.biso))
                .put(52, _f(atom.occ))
                .put(62, "0")
                .put(66, "0")
                .put(70, f"{n_t:d}")
                .put(75, "0")
            )
            add(
                _Line()
                .put(18, _c(codes.code(atom.refine_x)))
                .put(27, _c(codes.code(atom.refine_y)))
                .put(36, _c(codes.code(atom.refine_z)))
                .put(45, _c(codes.code(atom.refine_biso)))
                .put(55, _c(codes.code(atom.refine_occ)))
            )
            add(
                _Line()
                .put(6, _f(0.0))
                .put(15, _f(0.0))
                .put(24, _f(0.0))
                .put(33, _f(0.0))
                .put(42, _f(0.0))
                .put(52, _f(0.0))
            )
            add(
                _Line()
                .put(9, _c(0.0))
                .put(18, _c(0.0))
                .put(27, _c(0.0))
                .put(36, _c(0.0))
                .put(45, _c(0.0))
                .put(55, _c(0.0))
            )

        prof = model.profile
        add("!-------> Profile Parameters for Pattern #  1")
        add("!  Scale        Shape1      Bov      Str1      Str2      Str3   Strain-Model")
        add(
            _Line()
            .put(1, f"{phase.scale:11.5E}")
            .put(15, _f(prof.eta, 5))
            .put(25, _f(0.0))
            .put(35, _f(0.0))
            .put(45, _f(0.0))
            .put(55, _f(0.0))
            .put(69, "0")
        )
        add(
            _Line()
            .put(4, f"{codes.code(phase.refine_scale):8.5f}")
            .put(17, f"{codes.code(prof.refine_eta):5.3f}")
            .put(27, f"{0.0:5.3f}")
            .put(37, f"{0.0:5.3f}")
            .put(47, f"{0.0:5.3f}")
            .put(57, f"{0.0:5.3f}")
        )
        add("!       U         V          W           X          Y        GauSiz   LorSiz Size-Model")
        add(
            _Line()
            .put(3, f"{prof.u:8.6f}")
            .put(13, f"{prof.v:9.6f}")
            .put(25, f"{prof.w:8.6f}")
            .put(36, f"{prof.x:8.6f}")
            .put(47, f"{prof.y:8.6f}")
            .put(58, f"{0.0:8.6f}")
            .put(69, f"{0.0:8.6f}")
            .put(81, "0")
        )
        add(
            _Line()
            .put(6, f"{codes.code(prof.refine_u):5.3f}")
            .put(17, f"{codes.code(prof.refine_v):5.3f}")
            .put(28, f"{codes.code(prof.refine_w):5.3f}")
            .put(39, f"{codes.code(prof.refine_x):5.3f}")
            .put(50, f"{codes.code(prof.refine_y):5.3f}")
            .put(61, f"{0.0:5.3f}")
            .put(72, f"{0.0:5.3f}")
        )

        cell = phase.cell
        flags = _cell_flags(phase)
        add("!     a          b         c        alpha      beta       gamma      #Cell Info")
        add(
            _Line()
            .put(3, f"{cell.a:8.6f}")
            .put(14, f"{cell.b:8.6f}")
            .put(24, f"{cell.c:9.6f}")
            .put(35, f"{cell.alpha:9.6f}")
            .put(46, f"{cell.beta:9.6f}")
            .put(56, f"{cell.gamma:10.6f}")
        )
        add(
            _Line()
            .put(4, f"{codes.code(flags[0]):7.5f}")
            .put(15, f"{codes.code(flags[1]):7.5f}")
            .put(26, f"{codes.code(flags[2]):7.5f}")
            .put(37, f"{codes.code(flags[3]):7.5f}")
            .put(48, f"{codes.code(flags[4]):7.5f}")
            .put(59, f"{codes.code(flags[5]):7.5f}")
        )
        add("!  Pref1    Pref2      Asy1     Asy2     Asy3     Asy4  ")
        add(
            _Line()
            .put(2, f"{prof.pref1:7.5f}")
            .put(11, f"{prof.pref2:7.5f}")
            .put(20, f"{prof.asym1:7.5f}")
            .put(28, f"{prof.asym2:8.5f}")
            .put(37, f"{prof.asym3:8.5f}")
            .put(47, f"{prof.asym4:7.5f}")
        )
        add(
            _Line()
            .put(5, f"{codes.code(prof.refine_pref):4.2f}")
            .put(14, f"{codes.code(prof.refine_pref):4.2f}")
            .put(23, f"{codes.code(prof.refine_asym):4.2f}")
            .put(32, f"{codes.code(prof.refine_asym):4.2f}")
            .put(41, f"{codes.code(prof.refine_asym):4.2f}")
            .put(50, f"{codes.code(prof.refine_asym):4.2f}")
        )
        add("!  2Th1/TOF1    2Th2/TOF2  Pattern to plot")
        add(
            _Line()
            .put(0, f"{model.two_theta_min:12.3f}")
            .put(12, f"{model.two_theta_max:12.3f}")
            .put(24, "1")
        )

    out[nparam_index] = f"{codes.count:9d}    !Number of refined parameters"
    return "\n".join(out) + "\n"


def write_pcr_file(model: RietveldModel, dat_name: str, path: str) -> str:
    """Render and write a ``.pcr``; returns the path."""
    import os

    stem = os.path.splitext(os.path.basename(path))[0]
    text = write_pcr(model, dat_name=dat_name, pcr_stem=stem)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    return path
