"""Core logic for BossEye: config loading, screenshot capture, comparison."""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

# A pixel counts as "changed" if any RGB channel differs by more than this.
PER_PIXEL_THRESHOLD = 16

DEFAULT_TOLERANCE = 0.02


class BossEyeError(Exception):
    """Configuration or usage error (exit code 2)."""


@dataclass
class Shot:
    name: str
    capture_command: str
    reference: str  # path, relative to the config file's directory
    tolerance: float = DEFAULT_TOLERANCE
    mask_regions: list = field(default_factory=list)  # each [x, y, w, h], normalized 0..1

    @classmethod
    def from_dict(cls, data: dict) -> "Shot":
        if not isinstance(data, dict):
            raise BossEyeError(f"Each shot must be an object, got: {data!r}")
        for key in ("name", "capture_command", "reference"):
            if key not in data:
                raise BossEyeError(f"Shot is missing required key '{key}': {data!r}")
        tolerance = float(data.get("tolerance", DEFAULT_TOLERANCE))
        if not 0.0 <= tolerance <= 1.0:
            raise BossEyeError(
                f"Shot '{data['name']}': tolerance must be between 0 and 1, got {tolerance}"
            )
        masks = data.get("mask_regions", []) or []
        for m in masks:
            if not (isinstance(m, (list, tuple)) and len(m) == 4):
                raise BossEyeError(
                    f"Shot '{data['name']}': each mask region must be [x, y, w, h], got {m!r}"
                )
        return cls(
            name=str(data["name"]),
            capture_command=str(data["capture_command"]),
            reference=str(data["reference"]),
            tolerance=tolerance,
            mask_regions=[list(map(float, m)) for m in masks],
        )


def load_config(config_path: Path) -> list[Shot]:
    """Load and validate a bosseye.json config file."""
    if not config_path.is_file():
        raise BossEyeError(
            f"Config file not found: {config_path}\n"
            "Run `bosseye init` to scaffold one."
        )
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise BossEyeError(f"Invalid JSON in {config_path}: {exc}") from exc
    shots_data = data.get("shots")
    if not isinstance(shots_data, list) or not shots_data:
        raise BossEyeError(f"{config_path} must contain a non-empty 'shots' list.")
    return [Shot.from_dict(s) for s in shots_data]


def run_capture(shot: Shot, out_path: Path, cwd: Path) -> None:
    """Run a shot's capture command.

    The command is executed with the config directory as the working
    directory and with the environment variable BOSSEYE_OUT set to the
    absolute path the command must write its screenshot to.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["BOSSEYE_OUT"] = str(out_path.resolve())
    result = subprocess.run(
        shot.capture_command,
        shell=True,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise BossEyeError(
            f"Shot '{shot.name}': capture command failed with exit code "
            f"{result.returncode}.\nCommand: {shot.capture_command}\n"
            f"stderr: {result.stderr.strip()}"
        )
    if not out_path.is_file():
        raise BossEyeError(
            f"Shot '{shot.name}': capture command ran but did not create "
            f"{out_path}. The command must write its screenshot to $BOSSEYE_OUT."
        )


@dataclass
class CompareResult:
    passed: bool
    diff_ratio: float  # fraction of pixels changed (0..1); 1.0 on hard failure
    message: str = ""
    diff_image: Image.Image | None = None  # side-by-side with changes in red


def _changed_mask(ref: np.ndarray, cap: np.ndarray) -> np.ndarray:
    delta = np.abs(ref.astype(np.int16) - cap.astype(np.int16))
    return delta.max(axis=2) > PER_PIXEL_THRESHOLD


def _apply_masks(changed: np.ndarray, mask_regions: list) -> np.ndarray:
    """Zero out changed pixels that fall inside any normalized mask region."""
    if not mask_regions:
        return changed
    h, w = changed.shape
    for x, y, mw, mh in mask_regions:
        x0 = max(0, int(round(x * w)))
        y0 = max(0, int(round(y * h)))
        x1 = min(w, int(round((x + mw) * w)))
        y1 = min(h, int(round((y + mh) * h)))
        if x1 > x0 and y1 > y0:
            changed[y0:y1, x0:x1] = False
    return changed


def _make_diff_image(ref_img: Image.Image, cap_img: Image.Image,
                     changed: np.ndarray) -> Image.Image:
    """Side-by-side: reference | captured with changed pixels painted red."""
    cap_arr = np.asarray(cap_img).copy()
    cap_arr[changed] = [255, 0, 0]
    highlighted = Image.fromarray(cap_arr, mode="RGB")
    combo = Image.new("RGB", (ref_img.width + highlighted.width,
                              max(ref_img.height, highlighted.height)))
    combo.paste(ref_img, (0, 0))
    combo.paste(highlighted, (ref_img.width, 0))
    return combo


def compare_images(reference_path: Path, captured_path: Path,
                   tolerance: float, mask_regions: list) -> CompareResult:
    """Compare a captured screenshot against its blessed reference."""
    if not reference_path.is_file():
        return CompareResult(
            passed=False,
            diff_ratio=1.0,
            message=f"Reference image not found: {reference_path} "
                    f"(run `bosseye bless` first)",
        )
    if not captured_path.is_file():
        return CompareResult(
            passed=False, diff_ratio=1.0,
            message=f"Captured image not found: {captured_path}",
        )
    ref_img = Image.open(reference_path).convert("RGB")
    cap_img = Image.open(captured_path).convert("RGB")
    if ref_img.size != cap_img.size:
        return CompareResult(
            passed=False,
            diff_ratio=1.0,
            message=(
                f"Image size mismatch: reference is {ref_img.width}x{ref_img.height}, "
                f"captured is {cap_img.width}x{cap_img.height}. "
                "BossEye refuses to compare different-sized screenshots."
            ),
        )
    ref = np.asarray(ref_img)
    cap = np.asarray(cap_img)
    changed = _apply_masks(_changed_mask(ref, cap), mask_regions)
    diff_ratio = float(changed.sum()) / float(changed.size)
    passed = diff_ratio <= tolerance
    diff_image = _make_diff_image(ref_img, cap_img, changed)
    return CompareResult(passed=passed, diff_ratio=diff_ratio, diff_image=diff_image)
