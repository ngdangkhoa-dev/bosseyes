"""BossEye command-line interface.

Commands:
    bosseye init    scaffold a sample bosseye.json + refs/ folder
    bosseye bless   run all capture commands and save outputs as references
    bosseye check   capture fresh screenshots, compare against references,
                    write bosseye-report/, exit 0 only if every shot passes

Exit codes:
    0  success (for check: every shot passed)
    1  check ran, but at least one shot failed
    2  configuration / usage error
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import BossEyeError, compare_images, load_config, run_capture

CONFIG_NAME = "bosseye.json"
REPORT_DIR_NAME = "bosseye-report"

SAMPLE_CONFIG = {
    "shots": [
        {
            "name": "home-screen",
            "capture_command": "python3 capture.py",
            "reference": "refs/home-screen.png",
            "tolerance": 0.02,
            "mask_regions": [],
        }
    ]
}

SAMPLE_CAPTURE = '''"""Example capture script for BossEye.

BossEye runs this command with $BOSSEYE_OUT set to the path the screenshot
must be written to. Replace this with whatever renders/captures your app:
a headless browser, a game engine's screenshot export, `scrot`, etc.
"""
import os

from PIL import Image, ImageDraw

out = os.environ["BOSSEYE_OUT"]
img = Image.new("RGB", (640, 400), (24, 28, 34))
draw = ImageDraw.Draw(img)
draw.rectangle([0, 0, 640, 48], fill=(38, 99, 180))
draw.text((16, 16), "My App", fill=(255, 255, 255))
draw.ellipse([270, 150, 370, 250], outline=(230, 230, 230), width=6)
img.save(out)
print(f"wrote {out}")
'''


def _find_config(explicit: str | None) -> Path:
    return Path(explicit) if explicit else Path.cwd() / CONFIG_NAME


def cmd_init(args: argparse.Namespace) -> int:
    target_dir = Path.cwd()
    config_path = target_dir / CONFIG_NAME
    if config_path.exists() and not args.force:
        print(f"{CONFIG_NAME} already exists (use --force to overwrite).")
        return 2
    config_path.write_text(json.dumps(SAMPLE_CONFIG, indent=2) + "\n", encoding="utf-8")
    (target_dir / "refs").mkdir(exist_ok=True)
    capture_path = target_dir / "capture.py"
    if not capture_path.exists() or args.force:
        capture_path.write_text(SAMPLE_CAPTURE, encoding="utf-8")
    print(f"Created {CONFIG_NAME}, refs/ and capture.py")
    print("Next steps:")
    print("  1. Edit bosseye.json: point capture_command at your real capture step.")
    print("  2. Run `bosseye bless` to record the reference screenshots.")
    print("  3. Run `bosseye check` any time to verify nothing drifted.")
    return 0


def cmd_bless(args: argparse.Namespace) -> int:
    config_path = _find_config(args.config)
    shots = load_config(config_path)
    base = config_path.resolve().parent
    for shot in shots:
        ref_path = base / shot.reference
        run_capture(shot, ref_path, cwd=base)
        print(f"blessed  {shot.name:20s} -> {shot.reference}")
    print(f"\n{len(shots)} reference image(s) recorded. "
          "Commit them to git — they are your visual contract.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    config_path = _find_config(args.config)
    shots = load_config(config_path)
    base = config_path.resolve().parent
    report_dir = base / REPORT_DIR_NAME
    report_dir.mkdir(parents=True, exist_ok=True)

    lines = ["# BossEye Report", ""]
    lines.append("| Shot | Result | Diff | Tolerance | Notes |")
    lines.append("| --- | --- | --- | --- | --- |")
    all_passed = True

    for shot in shots:
        captured_path = report_dir / f"{shot.name}.png"
        try:
            run_capture(shot, captured_path, cwd=base)
        except BossEyeError as exc:
            all_passed = False
            lines.append(f"| {shot.name} | ❌ FAIL | — | {shot.tolerance:.2%} "
                         f"| capture error: {exc} |")
            print(f"FAIL  {shot.name:20s} capture error (see report)")
            continue
        result = compare_images(base / shot.reference, captured_path,
                                shot.tolerance, shot.mask_regions)
        if result.diff_image is not None:
            result.diff_image.save(report_dir / f"{shot.name}.diff.png")
        status = "✅ PASS" if result.passed else "❌ FAIL"
        if not result.passed:
            all_passed = False
        note = result.message or (
            f"see {shot.name}.diff.png (left: reference, right: captured, red = changed)"
        )
        lines.append(f"| {shot.name} | {status} | {result.diff_ratio:.2%} "
                     f"| {shot.tolerance:.2%} | {note} |")
        print(f"{'PASS' if result.passed else 'FAIL'}  {shot.name:20s} "
              f"diff {result.diff_ratio:.2%} (tolerance {shot.tolerance:.2%})")

    verdict = "✅ ALL SHOTS PASSED" if all_passed else "❌ BOSSEYE SAYS: NOT DONE"
    lines += ["", f"## Verdict: {verdict}", ""]
    (report_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"\nReport written to {REPORT_DIR_NAME}/report.md")
    print(verdict)
    return 0 if all_passed else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bosseye",
        description="BossEye — a visual acceptance gate for vibe coding. "
                    "Your AI doesn't get to say 'done' until the screenshots prove it.",
    )
    parser.add_argument("--version", action="version",
                        version=f"bosseye {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="scaffold a sample bosseye.json + refs/")
    p_init.add_argument("--force", action="store_true",
                        help="overwrite an existing bosseye.json")
    p_init.set_defaults(func=cmd_init)

    for name, func, help_text in (
        ("bless", cmd_bless, "run captures and save them as reference images"),
        ("check", cmd_check, "capture and compare against the references"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--config", default=None,
                       help="path to bosseye.json (default: ./bosseye.json)")
        p.set_defaults(func=func)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BossEyeError as exc:
        print(f"bosseye: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
