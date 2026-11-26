# BossEye 👁️

**A visual acceptance gate for vibe coding. Your AI doesn't get to say "done" until the screenshots prove it.**

BossEye captures screenshots of your app or game using commands *you* define, compares them against reference images *you* blessed, and fails — loudly, with a non-zero exit code — if anything drifted beyond tolerance. No more "the tests pass" while the render is quietly wrong.

---

## The origin story

BossEye was born in the K-tech workshop during the development of DYNO LAB, a car-tuning/dyno simulation game built almost entirely by AI agents under one human boss.

Three times — *three* — the boss rejected the showcase car's wheels. On screen they rendered as solid black barrels: no spokes, no brake disc, nothing. Every automated test passed. Every agent reported "done". The problem was embarrassingly simple: nobody had ever looked at the render **from the side angle the boss actually looks at**. The checks were run at the wrong angles, at the wrong quality presets, and the boss's eyes ended up being the only real QA department.

So we built the boss a tool. BossEye makes the check the boss would do — look at the exact shots, from the exact angles, against the exact reference — automatic, and impossible to skip.

## The problem

AI coding agents are wonderful and completely unreliable narrators:

- Unit tests verify logic, not pixels. A wheel can pass every test and still look like a barrel.
- Agents self-report success. "Fixed!" often means "the code changed", not "the result looks right".
- Visual regressions hide in places nobody re-opens: one specific screen, one camera angle, one quality preset.

## How BossEye fixes it

1. **You define shots** — a name, a shell command that produces a screenshot, and the reference image it must match.
2. **`bosseye bless`** — run the capture commands once, when you *know* the output is right, and commit the references to git. They become your visual contract.
3. **`bosseye check`** — re-capture everything, compare pixel-by-pixel against the contract, and write a report with side-by-side diff images (changed pixels painted red). Exit code `0` only if **every** shot passes.

If the AI changed something it shouldn't have, BossEye catches it before the boss has to.

## Install

```bash
pip install git+https://github.com/ngdangkhoa-dev/bosseyes.git
```

Or from a local clone:

```bash
git clone https://github.com/ngdangkhoa-dev/bosseyes.git
cd bosseye
pip install .
```

Requires Python 3.9+. Dependencies: Pillow and numpy — that's all.

## Quickstart

```bash
cd your-project
bosseye init     # scaffolds bosseye.json, refs/ and an example capture.py
```

Edit `bosseye.json` so `capture_command` runs *your* screenshot step — a headless browser, your game engine's screenshot export, an emulator grab, anything that writes an image:

```json
{
  "shots": [
    {
      "name": "home-screen",
      "capture_command": "python3 capture.py",
      "reference": "refs/home-screen.png",
      "tolerance": 0.02,
      "mask_regions": []
    }
  ]
}
```

**The capture contract:** BossEye runs your command with the config file's directory as the working directory, and with the environment variable **`$BOSSEYE_OUT`** set to the absolute path your command must write the screenshot to. That's the whole API.

```bash
bosseye bless    # record the reference screenshots (when output is known-good)
bosseye check    # verify: exit 0 = all shots match, exit 1 = something drifted
```

After `check`, look in `bosseye-report/`:

- `report.md` — per-shot PASS/FAIL, diff %, tolerance
- `<name>.png` — the freshly captured screenshot
- `<name>.diff.png` — reference on the left, captured on the right, changed pixels in red

## Try the demo

A self-contained demo lives in [`examples/`](examples/) — a tiny fake workshop screen whose car wheel can regress into the infamous black barrel:

```bash
cd examples
bosseye check                    # PASS — wheel has spokes, matches the blessed reference
echo BROKEN > state.txt
bosseye check                    # FAIL — exit 1, diff image shows the barrel in red
echo OK > state.txt              # restore
```

## Configuration reference

Each entry in `shots`:

| Field | Required | Description |
| --- | --- | --- |
| `name` | ✅ | Shot name. Used for report rows and output file names. |
| `capture_command` | ✅ | Shell command that writes a screenshot to `$BOSSEYE_OUT`. Runs with the config directory as cwd. |
| `reference` | ✅ | Path to the blessed reference image, relative to the config file. |
| `tolerance` | no (default `0.02`) | Maximum fraction of changed pixels allowed, `0`–`1`. `0.02` = up to 2% of pixels may differ. |
| `mask_regions` | no (default `[]`) | Regions to ignore, as `[x, y, w, h]` in normalized `0`–`1` coordinates — for clocks, random spawns, and other legitimately dynamic areas. |

A pixel counts as *changed* when any RGB channel differs by more than 16/255. Screenshots whose size differs from the reference are an automatic **FAIL** — BossEye refuses to compare apples to oranges.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | All shots passed (or `init`/`bless` succeeded) |
| `1` | `check` ran, but at least one shot failed |
| `2` | Configuration or usage error (missing config, bad JSON, capture failed, …) |

### CI usage (GitHub Actions)

```yaml
- name: Visual acceptance gate
  run: |
    pip install git+https://github.com/ngdangkhoa-dev/bosseyes.git
    bosseye check   # fails the job if any screenshot drifted
```

Commit your `refs/` images to the repository so CI compares against the same contract you blessed locally.

## For AI agents: the "done" protocol

If you are an AI coding agent working in a project that uses BossEye, paste this into your instructions file (`AGENTS.md`, `CLAUDE.md`, …) and actually follow it:

> Before reporting any visual work as done, run `bosseye check`.
> Report the result honestly, including the diff percentages.
> If a shot fails, you are not done — fix the cause or show the diff
> image to the human. Never re-run `bosseye bless` to make a failure
> disappear; blessing a new reference is a human decision.

That last line matters: `bless` rewrites the contract. In the K-tech workshop, only the boss blesses.

## Roadmap

BossEye 0.1 is deliberately small: exact pixel comparison, masks, reports, CI-friendly exit codes. Ideas under consideration — not promises:

- Optional perceptual comparison mode for noisy/3D-heavy scenes
- An HTML report with inline before/after sliders
- Per-shot multiple references (e.g. one per graphics preset)
- A `watch` mode for local development

## License

MIT — see [LICENSE](LICENSE). © 2026 Nguyen Dang Khoa / K-tech.

---

## Tiếng Việt

**BossEye — cổng nghiệm thu hình ảnh cho vibe coding.** AI của bạn không được phép nói "xong" cho đến khi ảnh chụp chứng minh được điều đó.

Cách hoạt động: bạn định nghĩa các "shot" (lệnh chụp màn hình + ảnh mẫu chuẩn đã được *sếp duyệt*), BossEye chụp lại và so sánh từng pixel. Lệch quá dung sai cho phép là **FAIL** và thoát với mã lỗi khác 0 — kèm báo cáo và ảnh diff tô đỏ phần thay đổi, để đem vào CI chặn luôn từ vòng gửi xe.

Nguồn gốc: BossEye ra đời trong xưởng K-tech khi làm game DYNO LAB — bánh xe của xe trình diễn bị sếp trả về **ba lần** vì render ra như thùng đen, trong khi mọi test tự động đều xanh và AI vẫn báo "đã xong". Lý do: không ai nhìn bản render ở đúng góc sếp hay soi. BossEye ra đời để cái nhìn đó thành bắt buộc và tự động.

Ba lệnh cần nhớ: `bosseye init` (tạo khung cấu hình), `bosseye bless` (chụp ảnh mẫu chuẩn — chỉ sếp mới được bless), `bosseye check` (kiểm tra). Bản demo chạy ngay được nằm trong thư mục `examples/`.
