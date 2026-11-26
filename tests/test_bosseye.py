"""Tests for BossEye.

All images are synthetic (generated with Pillow) — no fixtures on disk.
The capture commands used here copy a "current screen" image to
$BOSSEYE_OUT, which stands in for a real screenshot step.
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bosseye.cli import main  # noqa: E402
from bosseye.core import compare_images, load_config  # noqa: E402

CAP_SCRIPT = '''
import os
from PIL import Image

src = os.environ["BOSSEYE_TEST_SRC"]
Image.open(src).save(os.environ["BOSSEYE_OUT"])
'''


def make_image(path: Path, size=(120, 80), color=(30, 60, 90)) -> Image.Image:
    img = Image.new("RGB", size, color)
    img.save(path)
    return img


def change_pixels(img: Image.Image, count: int, color=(250, 250, 250)) -> Image.Image:
    arr = np.asarray(img).copy()
    flat = arr.reshape(-1, 3)
    flat[:count] = color
    return Image.fromarray(arr.reshape(arr.shape), mode="RGB")


def setup_project(tmp_path: Path, reference_img: Image.Image,
                  current_img: Image.Image, tolerance=0.02,
                  mask_regions=None) -> Path:
    """Create a project dir with refs/, a capture script and bosseye.json."""
    (tmp_path / "refs").mkdir()
    reference_img.save(tmp_path / "refs" / "screen.png")
    current_img.save(tmp_path / "current.png")
    (tmp_path / "cap.py").write_text(CAP_SCRIPT)
    config = {
        "shots": [
            {
                "name": "screen",
                "capture_command": (
                    f'BOSSEYE_TEST_SRC={tmp_path / "current.png"} '
                    f'"{sys.executable}" cap.py'
                ),
                "reference": "refs/screen.png",
                "tolerance": tolerance,
                "mask_regions": mask_regions or [],
            }
        ]
    }
    (tmp_path / "bosseye.json").write_text(json.dumps(config))
    return tmp_path / "bosseye.json"


def run_check(tmp_path: Path, monkeypatch) -> int:
    monkeypatch.chdir(tmp_path)
    return main(["check"])


# ---------- core comparison ----------

def test_identical_images_pass(tmp_path):
    ref = make_image(tmp_path / "ref.png")
    cap = make_image(tmp_path / "cap.png")
    result = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02, [])
    assert result.passed
    assert result.diff_ratio == 0.0
    assert ref is not None and cap is not None


def test_small_change_within_tolerance_passes(tmp_path):
    base = make_image(tmp_path / "ref.png")  # 120*80 = 9600 px
    changed = change_pixels(base, 96)  # exactly 1% of pixels
    changed.save(tmp_path / "cap.png")
    result = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02, [])
    assert result.passed
    assert abs(result.diff_ratio - 0.01) < 1e-9


def test_subtle_noise_below_pixel_threshold_passes(tmp_path):
    base = make_image(tmp_path / "ref.png")
    arr = np.asarray(base).astype(np.int16)
    arr[:] = np.clip(arr + 5, 0, 255)  # every channel off by 5 (< threshold 16)
    Image.fromarray(arr.astype(np.uint8), mode="RGB").save(tmp_path / "cap.png")
    result = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.0, [])
    assert result.passed
    assert result.diff_ratio == 0.0


def test_big_change_fails(tmp_path):
    base = make_image(tmp_path / "ref.png")
    changed = change_pixels(base, 4800)  # 50% of pixels
    changed.save(tmp_path / "cap.png")
    result = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02, [])
    assert not result.passed
    assert result.diff_ratio == 0.5


def test_size_mismatch_fails(tmp_path):
    make_image(tmp_path / "ref.png", size=(120, 80))
    make_image(tmp_path / "cap.png", size=(100, 80))
    result = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02, [])
    assert not result.passed
    assert "size mismatch" in result.message


def test_missing_reference_fails(tmp_path):
    make_image(tmp_path / "cap.png")
    result = compare_images(tmp_path / "nope.png", tmp_path / "cap.png", 0.02, [])
    assert not result.passed
    assert "not found" in result.message


def test_mask_region_hides_change(tmp_path):
    base = make_image(tmp_path / "ref.png", size=(100, 100))
    arr = np.asarray(base).copy()
    arr[0:50, 0:50] = (250, 250, 250)  # change the top-left quarter
    Image.fromarray(arr, mode="RGB").save(tmp_path / "cap.png")
    # Without a mask this is a 25% diff -> fail.
    unmasked = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02, [])
    assert not unmasked.passed
    # Masking the top-left quarter (normalized) hides it -> pass.
    masked = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02,
                            [[0.0, 0.0, 0.5, 0.5]])
    assert masked.passed
    assert masked.diff_ratio == 0.0


def test_diff_image_marks_changes_red(tmp_path):
    base = make_image(tmp_path / "ref.png", size=(10, 10))
    changed = change_pixels(base, 5)
    changed.save(tmp_path / "cap.png")
    result = compare_images(tmp_path / "ref.png", tmp_path / "cap.png", 0.02, [])
    assert result.diff_image is not None
    assert result.diff_image.width == 20  # side-by-side
    right_half = np.asarray(result.diff_image)[:, 10:, :]
    red_pixels = (right_half == [255, 0, 0]).all(axis=2).sum()
    assert red_pixels == 5


# ---------- CLI end-to-end ----------

def test_cli_check_passes_and_writes_report(tmp_path, monkeypatch):
    base = make_image(tmp_path / "seed.png")
    config = setup_project(tmp_path, base, base)
    assert load_config(config)  # sanity
    code = run_check(tmp_path, monkeypatch)
    assert code == 0
    report = (tmp_path / "bosseye-report" / "report.md").read_text()
    assert "PASS" in report
    assert (tmp_path / "bosseye-report" / "screen.png").is_file()
    assert (tmp_path / "bosseye-report" / "screen.diff.png").is_file()


def test_cli_check_fails_with_exit_1(tmp_path, monkeypatch):
    base = make_image(tmp_path / "seed.png")
    changed = change_pixels(base, 5000)
    setup_project(tmp_path, base, changed)
    code = run_check(tmp_path, monkeypatch)
    assert code == 1
    report = (tmp_path / "bosseye-report" / "report.md").read_text()
    assert "FAIL" in report
    assert "NOT DONE" in report


def test_cli_bless_then_check_roundtrip(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    base = make_image(tmp_path / "seed.png")
    setup_project(tmp_path, base, base)
    # Corrupt the reference, then re-bless from the current screen.
    make_image(tmp_path / "refs" / "screen.png", color=(200, 0, 0))
    assert main(["bless"]) == 0
    assert main(["check"]) == 0


def test_cli_init_scaffolds(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["init"]) == 0
    assert (tmp_path / "bosseye.json").is_file()
    assert (tmp_path / "refs").is_dir()
    assert (tmp_path / "capture.py").is_file()
    shots = load_config(tmp_path / "bosseye.json")
    assert shots[0].name == "home-screen"


def test_cli_missing_config_is_usage_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["check"]) == 2
