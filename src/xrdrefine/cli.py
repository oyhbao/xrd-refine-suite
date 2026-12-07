"""Command-line interface: ``xrdrefine <command> ...``"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional, Sequence

from ._version import __version__


def _cmd_info(args: argparse.Namespace) -> int:
    from .io import load_pattern

    pattern = load_pattern(args.file)
    info = {
        "file": os.path.abspath(args.file),
        "n_points": pattern.n_points,
        "two_theta_range": list(pattern.two_theta_range),
        "step": pattern.step,
        "wavelength": pattern.wavelength,
        "max_intensity": float(pattern.intensity.max()),
        "noise_estimate": pattern.noise_level(),
        "has_sigma": pattern.sigma is not None,
    }
    print(json.dumps(info, indent=2, ensure_ascii=False))
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    from .io import load_pattern
    from .workflow import analyze_pattern

    pattern = load_pattern(args.file)
    report = analyze_pattern(
        pattern,
        background=args.background,
        snip_iterations=args.snip_iterations,
        poly_order=args.poly_order,
        strip_ka2_flag=args.strip_ka2,
        instrument_fwhm_deg=args.instrument_fwhm,
        prominence_sigma=args.prominence,
    )
    text = json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


def _cmd_plot(args: argparse.Namespace) -> int:
    from .io import load_pattern, read_prf
    from .plotting import figure_from_pattern, plot_rietveld, save_figure
    import matplotlib.pyplot as plt

    if args.file.lower().endswith(".prf"):
        prf = read_prf(args.file)
        plot_rietveld(prf.two_theta, prf.y_obs, prf.y_calc, difference=prf.y_diff)
        fig = plt.gcf()
        save_figure(fig, args.out)
    else:
        figure_from_pattern(load_pattern(args.file), args.out)
    print(f"wrote {args.out}")
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    from .provenance import verify_manifest

    ok = verify_manifest(args.manifest)
    print("OK: every recorded input matches its SHA-256" if ok else "FAILED: a recorded input changed or is missing")
    return 0 if ok else 1


def _cmd_refine(args: argparse.Namespace) -> int:
    from .rietveld.runner import FullProfRunner

    runner = FullProfRunner(args.fullprof)
    run = runner.run(args.pcr, workdir=args.workdir)
    payload = run.to_dict()
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0 if run.success else 2


def _cmd_joint(args: argparse.Namespace) -> int:
    from .pipeline import run_joint_workflow

    result = run_joint_workflow(
        args.raw,
        args.workdir,
        template_pcr=args.template,
        fullprof_executable=args.fullprof,
        write_jade=not args.no_jade,
        launch_jade=args.open_jade,
        origin_image=args.origin_image,
        origin_project=args.origin_project,
        run_origin=args.origin,
    )
    text = json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0 if result.unchanged else 3


def _cmd_update(args: argparse.Namespace) -> int:
    from .update import run_update

    result = run_update(check_only=not args.apply)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="xrdrefine",
        description="Reproducible, publication-grade XRD refinement with FullProf, Jade and Origin.",
    )
    parser.add_argument("--version", action="version", version=f"xrdrefine {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_info = sub.add_parser("info", help="summarise a pattern file")
    p_info.add_argument("file")
    p_info.set_defaults(func=_cmd_info)

    p_an = sub.add_parser("analyze", help="background + peaks + Williamson-Hall")
    p_an.add_argument("file")
    p_an.add_argument("--background", choices=["snip", "poly", "none"], default="snip")
    p_an.add_argument("--snip-iterations", type=int, default=40)
    p_an.add_argument("--poly-order", type=int, default=6)
    p_an.add_argument("--strip-ka2", action="store_true")
    p_an.add_argument("--instrument-fwhm", type=float, default=0.0)
    p_an.add_argument("--prominence", type=float, default=5.0)
    p_an.add_argument("-o", "--out")
    p_an.set_defaults(func=_cmd_analyze)

    p_plot = sub.add_parser("plot", help="render a pattern or a .prf fit")
    p_plot.add_argument("file")
    p_plot.add_argument("-o", "--out", default="figure.png")
    p_plot.set_defaults(func=_cmd_plot)

    p_ref = sub.add_parser("refine", help="run FullProf on an existing .pcr")
    p_ref.add_argument("pcr")
    p_ref.add_argument("--workdir")
    p_ref.add_argument("--fullprof")
    p_ref.add_argument("-o", "--out")
    p_ref.set_defaults(func=_cmd_refine)

    p_ver = sub.add_parser("verify", help="check a provenance manifest")
    p_ver.add_argument("manifest")
    p_ver.set_defaults(func=_cmd_verify)

    p_joint = sub.add_parser(
        "joint", help="run the vault -> Jade -> FullProf -> Origin workflow"
    )
    p_joint.add_argument("raw", help="untouched measurement file")
    p_joint.add_argument("workdir", help="working directory for staged copies")
    p_joint.add_argument("--template", required=True, help="existing known-good .pcr")
    p_joint.add_argument("--fullprof", help="path to fp2k.exe")
    p_joint.add_argument("--no-jade", action="store_true", help="skip the Jade input file")
    p_joint.add_argument("--open-jade", action="store_true", help="launch Jade for the operator")
    p_joint.add_argument("--origin", action="store_true", help="build the figure inside Origin")
    p_joint.add_argument("--origin-image")
    p_joint.add_argument("--origin-project")
    p_joint.add_argument("-o", "--out")
    p_joint.set_defaults(func=_cmd_joint)

    p_up = sub.add_parser("update", help="check for a newer release")
    p_up.add_argument("--apply", action="store_true", help="execute the update commands")
    p_up.set_defaults(func=_cmd_update)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
