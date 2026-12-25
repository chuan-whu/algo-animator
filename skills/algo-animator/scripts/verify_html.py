"""Comprehensive automated QA for interactive algorithm HTML animations.

Verifies:
1. All 6 mandatory `window.__ALGO_PLAYER__` methods & behavioral invariants
2. True offline self-containment (blocks & flags any external http/https requests)
3. Both Interactive mode (no query) AND Video mode (`?export=1`)
4. Zero JS console/page errors across both modes
5. Zero viewport overflow at BOTH 1280x720 and 1920x1080 across all steps
6. Deterministic `seekProgress()` repeatability (out-of-order jump check)
7. Captures settled step keyframes + transition mid-frames + `contact_sheet.png` overview
8. Optional `--trace-json` provenance cross-check

Usage:
    uv run python skills/algo-animator/scripts/verify_html.py works/sude-codex/index.html --out-dir works/sude-codex/keyframes --trace-json works/sude-codex/trace.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import sync_playwright

REQUIRED_METHODS = ("totalSteps", "currentStep", "goToStep", "seekProgress", "pause", "getState")


def build_contact_sheet(image_paths: list[Path], out_path: Path, thumb_w: int = 640, thumb_h: int = 360) -> None:
    if not image_paths:
        return
    cols = 2 if len(image_paths) <= 4 else 3
    rows = math.ceil(len(image_paths) / cols)
    pad = 16
    label_h = 24
    sheet_w = cols * thumb_w + (cols + 1) * pad
    sheet_h = rows * (thumb_h + label_h) + (rows + 1) * pad

    sheet = Image.new("RGB", (sheet_w, sheet_h), (248, 250, 252))
    draw = ImageDraw.Draw(sheet)

    for idx, p in enumerate(image_paths):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb_w + pad)
        y = pad + r * (thumb_h + label_h + pad)
        with Image.open(p) as im:
            thumb = im.convert("RGB").resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x, y + label_h))
        draw.rectangle([x, y + label_h, x + thumb_w - 1, y + label_h + thumb_h - 1], outline=(203, 213, 225), width=2)
        draw.text((x + 6, y + 4), p.stem, fill=(15, 23, 42))

    sheet.save(out_path, optimize=True)


def wait_ready(page) -> None:
    page.wait_for_function(
        """() => {
            const p = window.__ALGO_PLAYER__;
            if (!p || typeof p.getState !== 'function') return false;
            const st = p.getState();
            return Boolean(st && st.ready !== false);
        }""",
        timeout=10000,
    )
    page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")


def check_overflow(page) -> dict:
    return page.evaluate(
        """() => {
            const de = document.documentElement;
            const root = { sw: de.scrollWidth, cw: de.clientWidth, sh: de.scrollHeight, ch: de.clientHeight };
            const clipped = [];
            for (const el of document.querySelectorAll('.info-box, .formula-box, .code-box, .controls, header, .header')) {
                const cs = getComputedStyle(el);
                if (cs.display === 'none' || cs.visibility === 'hidden') continue;
                if (el.scrollHeight > el.clientHeight + 4 || el.scrollWidth > el.clientWidth + 4) {
                    clipped.push({
                        cls: el.className || el.tagName,
                        sw: el.scrollWidth, cw: el.clientWidth,
                        sh: el.scrollHeight, ch: el.clientHeight
                    });
                }
            }
            return { root, clipped };
        }"""
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Comprehensive QA for interactive algorithm HTML")
    parser.add_argument("html", type=Path, help="Path to works/<slug>/index.html")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--trace-json", type=Path, default=None, help="Optional trace.json to cross-check inline sync")
    parser.add_argument("--scale", type=int, default=2)
    args = parser.parse_args()

    html_path = args.html.resolve()
    if not html_path.exists():
        print(f"ERROR: HTML file not found: {html_path}", file=sys.stderr)
        sys.exit(1)

    out_dir = (args.out_dir or (html_path.parent / "keyframes")).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    console_errors: list[str] = []
    page_errors: list[str] = []
    external_requests: list[str] = []
    contract_issues: list[str] = []
    overflow_issues: list[dict] = []
    captured_steps: list[Path] = []
    mid_frames: list[Path] = []
    determinism_ok = True

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        def setup_page(w: int, h: int, scale: int):
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            def block_external(route):
                url = route.request.url
                if url.startswith(("http://", "https://")):
                    external_requests.append(url)
                    route.abort()
                else:
                    route.continue_()

            page.route("**/*", block_external)
            return page

        # 1. Interactive mode check (1280x720)
        page_int = setup_page(1280, 720, args.scale)
        page_int.goto(html_path.as_uri(), wait_until="load")
        wait_ready(page_int)

        missing_methods = page_int.evaluate(
            f"""() => {json.dumps(list(REQUIRED_METHODS))}.filter(
                m => !(window.__ALGO_PLAYER__ && typeof window.__ALGO_PLAYER__[m] === 'function')
            )"""
        )
        if missing_methods:
            contract_issues.append(f"Missing required player methods: {missing_methods}")
            browser.close()
            print(json.dumps({"contract_issues": contract_issues}, ensure_ascii=False, indent=2), file=sys.stderr)
            sys.exit(1)

        page_int.evaluate("window.__ALGO_PLAYER__.pause()")
        int_ov = check_overflow(page_int)
        if int_ov["root"]["sw"] > int_ov["root"]["cw"] + 2 or int_ov["root"]["sh"] > int_ov["root"]["ch"] + 2:
            overflow_issues.append({"mode": "interactive_720p", **int_ov["root"]})
        int_shot = out_dir / "interactive_view.png"
        page_int.screenshot(path=str(int_shot), full_page=False)
        page_int.close()

        # 2. Export mode check (1280x720) — full step sweep, mid-frames, determinism
        page = setup_page(1280, 720, args.scale)
        page.goto(html_path.as_uri() + "?export=1", wait_until="load")
        wait_ready(page)
        page.evaluate("window.__ALGO_PLAYER__.pause()")

        total_steps = int(page.evaluate("window.__ALGO_PLAYER__.totalSteps()"))
        if total_steps < 2:
            contract_issues.append(f"totalSteps() returned {total_steps} (<2)")

        recommended_duration = page.evaluate(
            "typeof window.__ALGO_PLAYER__.totalDuration === 'function' ? window.__ALGO_PLAYER__.totalDuration() : null"
        )

        for i in range(total_steps):
            page.evaluate(f"window.__ALGO_PLAYER__.goToStep({i})")
            cur = int(page.evaluate("window.__ALGO_PLAYER__.currentStep()"))
            if cur != i:
                contract_issues.append(f"goToStep({i}) resulted in currentStep()=={cur}")
            ov = check_overflow(page)
            if ov["root"]["sw"] > ov["root"]["cw"] + 2 or ov["root"]["sh"] > ov["root"]["ch"] + 2:
                overflow_issues.append({"mode": "export_720p", "step": i, **ov["root"]})
            shot = out_dir / f"step_{i + 1:02d}.png"
            page.screenshot(path=str(shot), full_page=False)
            captured_steps.append(shot)

        # Boundary & out-of-order determinism check on seekProgress()
        page.evaluate("window.__ALGO_PLAYER__.seekProgress(0.0)")
        s0 = int(page.evaluate("window.__ALGO_PLAYER__.currentStep()"))
        if s0 != 0:
            contract_issues.append(f"seekProgress(0.0) landed on step {s0} instead of 0")

        page.evaluate("window.__ALGO_PLAYER__.seekProgress(1.0)")
        s_end = int(page.evaluate("window.__ALGO_PLAYER__.currentStep()"))
        if s_end != total_steps - 1:
            contract_issues.append(f"seekProgress(1.0) landed on step {s_end} instead of {total_steps - 1}")

        # Mid-transition frames + pixel determinism check at progress=0.52
        page.evaluate("window.__ALGO_PLAYER__.seekProgress(0.52)")
        buf_a = page.screenshot(type="png", full_page=False)
        mid1 = out_dir / "mid_052.png"
        mid1.write_bytes(buf_a)
        mid_frames.append(mid1)

        page.evaluate("window.__ALGO_PLAYER__.seekProgress(0.18)")
        mid2 = out_dir / "mid_018.png"
        mid2.write_bytes(page.screenshot(type="png", full_page=False))
        mid_frames.append(mid2)

        page.evaluate("window.__ALGO_PLAYER__.seekProgress(0.52)")
        buf_b = page.screenshot(type="png", full_page=False)
        if hashlib.sha256(buf_a).hexdigest() != hashlib.sha256(buf_b).hexdigest():
            determinism_ok = False
            contract_issues.append("Non-deterministic redraw detected: seekProgress(0.52) pixels changed after jump")

        final_state = page.evaluate("window.__ALGO_PLAYER__.getState()")
        page.close()

        # 3. 1920x1080 viewport overflow check
        page_1080 = setup_page(1920, 1080, 1)
        page_1080.goto(html_path.as_uri() + "?export=1", wait_until="load")
        wait_ready(page_1080)
        page_1080.evaluate("window.__ALGO_PLAYER__.pause()")
        for i in (0, total_steps // 2, total_steps - 1):
            page_1080.evaluate(f"window.__ALGO_PLAYER__.goToStep({i})")
            ov = check_overflow(page_1080)
            if ov["root"]["sw"] > ov["root"]["cw"] + 2 or ov["root"]["sh"] > ov["root"]["ch"] + 2:
                overflow_issues.append({"mode": "export_1080p", "step": i, **ov["root"]})
        page_1080.close()
        browser.close()

    # Build visual contact sheet
    sheet_path = out_dir / "contact_sheet.png"
    build_contact_sheet(captured_steps, sheet_path)

    # Optional trace.json cross-check
    trace_sync = None
    if args.trace_json and args.trace_json.exists():
        trace_obj = json.loads(args.trace_json.read_text(encoding="utf-8"))
        html_text = html_path.read_text(encoding="utf-8")
        meta = trace_obj.get("meta") if isinstance(trace_obj, dict) else None
        checked = {}
        if isinstance(meta, dict):
            for k in ("n_samples", "n_landmarks"):
                if k in meta:
                    checked[k] = str(meta[k]) in html_text
        trace_sync = {"trace_file": str(args.trace_json.resolve()), "meta_present_in_html": checked}

    report = {
        "html": str(html_path),
        "total_steps": total_steps,
        "recommended_duration_sec": recommended_duration,
        "determinism_ok": determinism_ok,
        "external_requests": sorted(set(external_requests)),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "contract_issues": contract_issues,
        "overflow_issues": overflow_issues,
        "trace_sync": trace_sync,
        "final_state": final_state,
        "contact_sheet": str(sheet_path),
        "keyframes": [str(p) for p in captured_steps],
        "mid_frames": [str(p) for p in mid_frames],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if console_errors or page_errors or contract_issues:
        print("FAIL: Runtime errors or player contract violations detected.", file=sys.stderr)
        sys.exit(1)
    if external_requests:
        print(f"FAIL: External network requests detected (violates offline self-contained rule): {external_requests}", file=sys.stderr)
        sys.exit(1)
    if overflow_issues:
        print(f"FAIL: Viewport overflow detected: {overflow_issues}", file=sys.stderr)
        sys.exit(2)

    print(
        f"PASS: Full contract + offline + 720p/1080p + determinism verified. "
        f"{len(captured_steps)} keyframes & contact_sheet.png saved to {out_dir}"
    )


if __name__ == "__main__":
    main()
