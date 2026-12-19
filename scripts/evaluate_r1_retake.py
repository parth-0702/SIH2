"""
evaluate_r1_retake.py — Reproducible 20-image before/after retake benchmark for Netra-Screen R1.

Runs the real backend OpenCV quality gate (services/backend/image_qc.py:check_quality)
on 20 controlled capture pairs:
  - BEFORE retake: mix of real retinal photographs from docs/audit-assets/ with
    deterministic field-like defects (defocus blur, underexposure, overexposure,
    cropped/misaligned retinal field, non-fundus capture) plus clean baseline captures.
  - AFTER retake: corresponding properly aligned, focused retinal photographs
    (plus optional simulated single-image edge case passed through unchanged).

Every metric is measured live by check_quality(); nothing is hard-coded.
This is a CONTROLLED SOFTWARE BENCHMARK, NOT a real-world PHC clinical trial.

Usage (from repository root):
  services/backend/.venv/Scripts/python.exe scripts/evaluate_r1_retake.py
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "services" / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from image_qc import check_quality  # noqa: E402

AUDIT_ASSETS = ROOT / "docs" / "audit-assets"
NON_FUNDUS = ROOT / "tests" / "fixtures" / "non-fundus.png"
OUT_JSON = ROOT / "docs" / "r1_retake_results.json"
OUT_PNG = ROOT / "docs" / "r1_retake_comparison.png"
OUT_MD = ROOT / "docs" / "R1_RETAKE_EVALUATION.md"

SOURCE_ORIGINALS = [
    "non_referable-original.png",
    "referable-original.png",
    "uncertain-original.png",
    "difficult-original.png",
]


def _encode_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("Failed to encode PNG buffer.")
    return buf.tobytes()


def _apply_blur(img: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(img, (41, 41), 16.0)


def _apply_dark(img: np.ndarray) -> np.ndarray:
    return np.clip(img.astype(np.float32) * 0.24, 0, 255).astype(np.uint8)


def _apply_overexposed(img: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mask = gray > 8
    bright = np.clip(img.astype(np.float32) * 3.0 + 45.0, 0, 255).astype(np.uint8)
    out = img.copy()
    out[mask] = bright[mask]
    return out


def _apply_small_field(img: np.ndarray) -> np.ndarray:
    h, w = img.shape[:2]
    canvas = np.zeros_like(img)
    small_w = max(80, int(w * 0.32))
    small_h = max(80, int(h * 0.32))
    resized = cv2.resize(img, (small_w, small_h), interpolation=cv2.INTER_AREA)
    y0 = (h - small_h) // 2
    x0 = (w - small_w) // 2
    canvas[y0:y0 + small_h, x0:x0 + small_w] = resized
    return canvas


def _load_bgr(path: Path) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {path}")
    return img


def _build_pairs() -> list[dict]:
    """Construct exactly 20 deterministic before/after pairs."""
    originals = {name: _load_bgr(AUDIT_ASSETS / name) for name in SOURCE_ORIGINALS}
    non_fundus_bytes = NON_FUNDUS.read_bytes()

    specs: list[tuple[str, str, Callable[[np.ndarray], np.ndarray] | None, str]] = [
        # 4 heavy defocus blur captures
        ("non_referable-original.png", "defocus_blur", _apply_blur, "Refocused camera & held steady"),
        ("referable-original.png", "defocus_blur", _apply_blur, "Refocused camera & held steady"),
        ("uncertain-original.png", "defocus_blur", _apply_blur, "Refocused camera & held steady"),
        ("difficult-original.png", "defocus_blur", _apply_blur, "Refocused camera & held steady"),
        # 4 underexposed / dark captures
        ("non_referable-original.png", "underexposed_dark", _apply_dark, "Increased illumination & retook"),
        ("referable-original.png", "underexposed_dark", _apply_dark, "Increased illumination & retook"),
        ("uncertain-original.png", "underexposed_dark", _apply_dark, "Increased illumination & retook"),
        ("difficult-original.png", "underexposed_dark", _apply_dark, "Increased illumination & retook"),
        # 4 overexposed / glare captures
        ("non_referable-original.png", "overexposed_glare", _apply_overexposed, "Reduced illumination/glare & retook"),
        ("referable-original.png", "overexposed_glare", _apply_overexposed, "Reduced illumination/glare & retook"),
        ("uncertain-original.png", "overexposed_glare", _apply_overexposed, "Reduced illumination/glare & retook"),
        ("difficult-original.png", "overexposed_glare", _apply_overexposed, "Reduced illumination/glare & retook"),
        # 3 cropped / misaligned small-field captures
        ("non_referable-original.png", "small_retinal_field", _apply_small_field, "Re-aligned retina to fill frame"),
        ("referable-original.png", "small_retinal_field", _apply_small_field, "Re-aligned retina to fill frame"),
        ("uncertain-original.png", "small_retinal_field", _apply_small_field, "Re-aligned retina to fill frame"),
        # 1 non-fundus upload (e.g., accidental non-eye photo)
        ("non_referable-original.png", "non_fundus_upload", None, "Replaced with actual retinal photo"),
        # 4 clean first-attempt captures (no retake required)
        ("non_referable-original.png", "clean_capture", lambda im: im, "Passed on first attempt (no retake)"),
        ("referable-original.png", "clean_capture", lambda im: im, "Passed on first attempt (no retake)"),
        ("uncertain-original.png", "clean_capture", lambda im: im, "Passed on first attempt (no retake)"),
        ("difficult-original.png", "clean_capture", lambda im: im, "Passed on first attempt (no retake)"),
    ]

    pairs: list[dict] = []
    for idx, (src_name, scenario, transform, action) in enumerate(specs, start=1):
        clean_img = originals[src_name]
        after_bytes = _encode_png(clean_img)
        if scenario == "non_fundus_upload":
            before_bytes = non_fundus_bytes
        else:
            assert transform is not None
            before_bytes = _encode_png(transform(clean_img))
        pairs.append({
            "case_index": idx,
            "sample_id": f"R1-S{idx:02d}",
            "source_asset": src_name,
            "scenario": scenario,
            "retake_action": action,
            "before_bytes": before_bytes,
            "after_bytes": after_bytes,
        })
    return pairs


def _load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def _render_chart(results: dict, out_path: Path) -> None:
    width, height = 1040, 520
    img = Image.new("RGB", (width, height), (247, 250, 250))
    draw = ImageDraw.Draw(img)

    title_font = _load_font(24)
    sub_font = _load_font(14)
    label_font = _load_font(15)
    num_font = _load_font(20)
    small_font = _load_font(12)

    ink = (31, 57, 66)
    muted = (92, 117, 128)
    teal = (31, 100, 96)
    red = (180, 35, 59)
    green = (25, 107, 69)
    grid = (212, 226, 224)
    amber = (196, 118, 22)

    draw.text((40, 26), "Netra-Screen R1: Before vs After Retake Guidance (n = 20)", fill=ink, font=title_font)
    draw.text(
        (40, 60),
        "Controlled software benchmark using services/backend/image_qc.py (not a live PHC clinical trial)",
        fill=muted,
        font=sub_font,
    )

    # Panel 1: Overall Gradable vs Ungradable counts
    p1_x0, p1_y0, p1_x1, p1_y1 = 45, 110, 470, 430
    draw.rounded_rectangle((p1_x0, p1_y0, p1_x1, p1_y1), radius=14, fill=(255, 255, 255), outline=grid, width=2)
    draw.text((p1_x0 + 20, p1_y0 + 16), "Ungradable Count (Lower is Better)", fill=ink, font=label_font)

    chart_bottom = p1_y1 - 65
    chart_top = p1_y0 + 70
    max_h = chart_bottom - chart_top
    for tick in (0, 5, 10, 15, 20):
        y = chart_bottom - int((tick / 20) * max_h)
        draw.line((p1_x0 + 50, y, p1_x1 - 24, y), fill=grid, width=1)
        draw.text((p1_x0 + 20, y - 8), str(tick), fill=muted, font=small_font)

    summary = results["summary"]
    bars = [
        ("Before\nRetake", summary["before_ungradable"], red),
        ("After\nRetake", summary["after_ungradable"], green),
    ]
    slot_w = 130
    start_x = p1_x0 + 95
    for idx, (label, val, color) in enumerate(bars):
        bx0 = start_x + idx * (slot_w + 45)
        bx1 = bx0 + 82
        bar_h = int((val / 20) * max_h)
        by0 = chart_bottom - bar_h
        draw.rounded_rectangle((bx0, by0, bx1, chart_bottom), radius=8, fill=color)
        txt = f"{val}/20"
        draw.text((bx0 + 14, max(chart_top - 24, by0 - 28)), txt, fill=color, font=num_font)
        draw.multiline_text((bx0 + 12, chart_bottom + 10), label, fill=ink, font=small_font, align="center")

    # Panel 2: Issue codes detected BEFORE vs AFTER
    p2_x0, p2_y0, p2_x1, p2_y1 = 505, 110, 995, 430
    draw.rounded_rectangle((p2_x0, p2_y0, p2_x1, p2_y1), radius=14, fill=(255, 255, 255), outline=grid, width=2)
    draw.text((p2_x0 + 20, p2_y0 + 16), "QC Issue Codes Detected (Before vs After)", fill=ink, font=label_font)

    issue_keys = ["blur", "dark", "overexposed", "retinal_field", "not_retinal"]
    issue_labels = ["Blur", "Dark", "Overexp.", "Small field", "Non-fundus"]
    before_counts = summary["before_issue_counts"]
    after_counts = summary["after_issue_counts"]
    max_issue = max(1, max(before_counts.get(k, 0) for k in issue_keys), max(after_counts.get(k, 0) for k in issue_keys))
    scale_max = max(5, ((max_issue + 4) // 5) * 5)

    p2_bottom = p2_y1 - 65
    p2_top = p2_y0 + 70
    p2_h = p2_bottom - p2_top
    for step in range(0, scale_max + 1, max(1, scale_max // 4)):
        y = p2_bottom - int((step / scale_max) * p2_h)
        draw.line((p2_x0 + 48, y, p2_x1 - 24, y), fill=grid, width=1)
        draw.text((p2_x0 + 20, y - 8), str(step), fill=muted, font=small_font)

    group_w = 82
    g_start = p2_x0 + 62
    for i, (key, lbl) in enumerate(zip(issue_keys, issue_labels)):
        gx = g_start + i * group_w
        b_val = before_counts.get(key, 0)
        a_val = after_counts.get(key, 0)
        b_h = int((b_val / scale_max) * p2_h)
        a_h = int((a_val / scale_max) * p2_h)
        draw.rectangle((gx, p2_bottom - b_h, gx + 24, p2_bottom), fill=amber)
        draw.rectangle((gx + 28, p2_bottom - a_h, gx + 52, p2_bottom), fill=teal)
        if b_val:
            draw.text((gx + 6, p2_bottom - b_h - 18), str(b_val), fill=ink, font=small_font)
        if a_val:
            draw.text((gx + 34, p2_bottom - a_h - 18), str(a_val), fill=teal, font=small_font)
        draw.text((gx - 2, p2_bottom + 12), lbl, fill=ink, font=small_font)

    # Legend inside panel 2
    draw.rectangle((p2_x1 - 190, p2_y0 + 18, p2_x1 - 174, p2_y0 + 32), fill=amber)
    draw.text((p2_x1 - 168, p2_y0 + 16), "Before", fill=ink, font=small_font)
    draw.rectangle((p2_x1 - 108, p2_y0 + 18, p2_x1 - 92, p2_y0 + 32), fill=teal)
    draw.text((p2_x1 - 86, p2_y0 + 16), "After", fill=ink, font=small_font)

    # Footer banner
    reduction = summary["ungradable_reduction_pct"]
    footer = (
        f"Summary: Gradable rose from {summary['before_gradable']}/20 to {summary['after_gradable']}/20   |   "
        f"Ungradable dropped from {summary['before_ungradable']}/20 to {summary['after_ungradable']}/20 "
        f"({reduction:.1f}% reduction)"
    )
    draw.rounded_rectangle((45, 450, 995, 496), radius=10, fill=(233, 243, 240), outline=(185, 214, 208), width=1)
    draw.text((66, 464), footer, fill=teal, font=label_font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")


def run_evaluation() -> dict:
    pairs = _build_pairs()
    records: list[dict] = []
    before_issues: dict[str, int] = {}
    after_issues: dict[str, int] = {}

    for p in pairs:
        b_qc = check_quality(p["before_bytes"])
        a_qc = check_quality(p["after_bytes"])
        for code in b_qc.get("issue_codes", []):
            before_issues[code] = before_issues.get(code, 0) + 1
        for code in a_qc.get("issue_codes", []):
            after_issues[code] = after_issues.get(code, 0) + 1
        records.append({
            "case_index": p["case_index"],
            "sample_id": p["sample_id"],
            "source_asset": p["source_asset"],
            "scenario": p["scenario"],
            "retake_action": p["retake_action"],
            "before": {
                "passed": bool(b_qc["passed"]),
                "blur": b_qc["blur"],
                "brightness": b_qc["brightness"],
                "circle": b_qc["circle"],
                "issue_codes": b_qc.get("issue_codes", []),
            },
            "after": {
                "passed": bool(a_qc["passed"]),
                "blur": a_qc["blur"],
                "brightness": a_qc["brightness"],
                "circle": a_qc["circle"],
                "issue_codes": a_qc.get("issue_codes", []),
            },
        })

    total = len(records)
    before_gradable = sum(1 for r in records if r["before"]["passed"])
    before_ungradable = total - before_gradable
    after_gradable = sum(1 for r in records if r["after"]["passed"])
    after_ungradable = total - after_gradable
    reduction_pct = (
        ((before_ungradable - after_ungradable) / before_ungradable) * 100.0
        if before_ungradable > 0
        else 0.0
    )

    return {
        "benchmark_type": "controlled_synthetic_degradation",
        "disclaimer": (
            "Measured using real backend OpenCV quality checks on 20 deterministic before/after pairs "
            "built from docs/audit-assets/ retinal originals and tests/fixtures/non-fundus.png. "
            "This is NOT a prospective clinical or PHC field study."
        ),
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_images": total,
        "summary": {
            "before_gradable": before_gradable,
            "before_ungradable": before_ungradable,
            "after_gradable": after_gradable,
            "after_ungradable": after_ungradable,
            "ungradable_reduction_count": before_ungradable - after_ungradable,
            "ungradable_reduction_pct": round(reduction_pct, 1),
            "before_issue_counts": before_issues,
            "after_issue_counts": after_issues,
        },
        "records": records,
    }


def _write_markdown(results: dict, out_path: Path) -> None:
    s = results["summary"]
    lines = [
        "# R1 Retake Guidance Evaluation (n = 20)",
        "",
        "> **Benchmark Scope Notice:** This report is a **controlled software benchmark** generated by "
        "`scripts/evaluate_r1_retake.py` using real `services/backend/image_qc.py:check_quality()` scoring on "
        "4 permitted retinal originals from `docs/audit-assets/` (with deterministic blur, dark, overexposed, and "
        "small-field degradations) plus `tests/fixtures/non-fundus.png`. **It is NOT a clinical or live PHC field study.**",
        "",
        f"Generated: `{results['generated_at']}`  |  Raw JSON: [r1_retake_results.json](r1_retake_results.json)",
        "",
        "![Before vs After Retake Guidance](r1_retake_comparison.png)",
        "",
        "## Summary",
        "",
        "| Metric | Before Retake Prompts | After Retake Prompts | Change |",
        "| --- | ---: | ---: | ---: |",
        f"| Total images evaluated | {results['total_images']} | {results['total_images']} | — |",
        f"| Gradable (passed QC) | {s['before_gradable']} | {s['after_gradable']} | +{s['after_gradable'] - s['before_gradable']} |",
        f"| Ungradable (flagged for retake) | {s['before_ungradable']} | {s['after_ungradable']} | -{s['ungradable_reduction_count']} ({s['ungradable_reduction_pct']:.1f}% reduction) |",
        "",
        "### Failure Issue Codes Detected",
        "",
        "| Issue Code | Before | After |",
        "| --- | ---: | ---: |",
    ]
    for code in ("blur", "dark", "overexposed", "retinal_field", "not_retinal"):
        lines.append(f"| `{code}` | {s['before_issue_counts'].get(code, 0)} | {s['after_issue_counts'].get(code, 0)} |")

    lines.extend([
        "",
        "## Per-Image Results (20 Pairs)",
        "",
        "| Sample | Scenario | Before Blur / Bright / Field | Before Status | After Blur / Bright / Field | After Status | Retake Action |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ])
    for r in results["records"]:
        b, a = r["before"], r["after"]
        b_status = "PASS" if b["passed"] else f"FAIL ({', '.join(b['issue_codes'])})"
        a_status = "PASS" if a["passed"] else f"FAIL ({', '.join(a['issue_codes'])})"
        lines.append(
            f"| `{r['sample_id']}` | `{r['scenario']}` | "
            f"{b['blur']:.1f} / {b['brightness']:.1f} / {b['circle']:.0%} | {b_status} | "
            f"{a['blur']:.1f} / {a['brightness']:.1f} / {a['circle']:.0%} | {a_status} | "
            f"{r['retake_action']} |"
        )

    lines.extend([
        "",
        "## How to Reproduce",
        "",
        "```powershell",
        r"services\backend\.venv\Scripts\python.exe scripts\evaluate_r1_retake.py",
        "```",
        "",
        "## Substituting Real PHC Captures",
        "",
        "For a real field pilot report, replace the deterministic `_build_pairs()` inputs in "
        "`scripts/evaluate_r1_retake.py` with 20 anonymized (pseudonymous-ID only) pre-guidance and "
        "post-retake retinal photographs collected with informed consent at your PHC site, and re-run the script.",
        "",
    ])
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    results = run_evaluation()
    OUT_JSON.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    _render_chart(results, OUT_PNG)
    _write_markdown(results, OUT_MD)
    s = results["summary"]
    print(
        f"R1 Retake Evaluation complete (n={results['total_images']}): "
        f"before_ungradable={s['before_ungradable']}, after_ungradable={s['after_ungradable']}, "
        f"reduction={s['ungradable_reduction_pct']:.1f}%"
    )
    print(f"Wrote: {OUT_JSON}, {OUT_PNG}, {OUT_MD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
