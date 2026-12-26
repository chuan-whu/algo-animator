"""离线、轨迹、双模式布局、逐阶段关键帧和确定性检查。"""

from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

from PIL import Image, ImageDraw
from playwright.sync_api import Error, sync_playwright

from verify_trace import compare, numeric, read_json, require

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
            thumb = im.convert("RGB")
            thumb.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(thumb, (x+(thumb_w-thumb.width)//2, y+label_h+(thumb_h-thumb.height)//2))
        draw.rectangle([x, y + label_h, x + thumb_w - 1, y + label_h + thumb_h - 1], outline=(203, 213, 225), width=2)
        draw.text((x + 6, y + 4), p.stem, fill=(15, 23, 42))

    sheet.save(out_path, optimize=True)



def offline(page, uri, blocked):
    def route(request):
        url = request.request.url
        if url == uri or url.startswith(("data:", "blob:")):
            request.continue_()
        else:
            blocked.append(url)
            request.abort()

    page.route("**/*", route)
    def reject_socket(socket):
        blocked.append(socket.url)
        socket.close()
    page.route_web_socket("**/*", reject_socket)


def wait_for_player(page):
    # 在浏览器外轮询，避免 wait_for_function 的字符串求值触发页面 CSP。
    deadline = time.monotonic() + 10
    while not page.evaluate("() => window.__ALGO_PLAYER__?.getState?.()?.ready === true"):
        if time.monotonic() >= deadline:
            raise ValueError("player did not report ready within 10 seconds")
        page.wait_for_timeout(50)
    page.evaluate("window.__ALGO_PLAYER__.pause()")
    page.evaluate("document.fonts.ready")


def locate_canvas_clip(page) -> dict[str, float]:
    box = page.evaluate(
        """() => {
            const candidates = [
                document.querySelector('[data-algo-canvas]'),
                document.getElementById('canvasWrap'),
                document.querySelector('.canvas-wrap'),
                document.querySelector('canvas'),
                document.querySelector('svg'),
            ].filter(Boolean);
            for (const el of candidates) {
                const r = el.getBoundingClientRect();
                if (r.width >= 200 && r.height >= 150) {
                    return { x: Math.max(0, r.left), y: Math.max(0, r.top), width: r.width, height: r.height };
                }
            }
            return null;
        }"""
    )
    if not box:
        raise ValueError("Could not locate main canvas element for --canvas-only (add data-algo-canvas='true').")
    return box


def inspect_frame(page, index, progress, export):
    # 同步跳转并检查，避免异步重绘掩盖契约错误。
    return page.evaluate("""([i, t, movie]) => {
        const p = window.__ALGO_PLAYER__;
        if (t === null) p.goToStep(i); else p.seekProgress(t);
        const s = p.getState(), problems = [];
        if (s.ready !== true || s.stepIndex !== i || p.currentStep() !== i ||
            !Number.isFinite(s.progress) || s.progress < 0 || s.progress > 1 ||
            (t !== null && Math.abs(t - s.progress) > 0.000051) ||
            typeof s.stepTitle !== 'string' || !s.stepTitle.trim())
            problems.push('invalid player state ' + JSON.stringify(s));
        for (const e of document.querySelectorAll('html,body,body *')) {
            if (!(e instanceof HTMLElement || e instanceof SVGSVGElement)) continue;
            const b = e.getBoundingClientRect();
            if (!b.width || !b.height) continue;
            const css = getComputedStyle(e);
            if (css.visibility === 'hidden' || css.opacity === '0') continue;
            const name = e.tagName + (e.id ? '#' + e.id : '.' + e.getAttribute('class'));
            if (movie && e.matches('button, input, select, textarea, [role=button], [data-interactive]'))
                problems.push('visible control: ' + name);
            if (b.x < -2 || b.y < -2 || b.right > innerWidth+2 || b.bottom > innerHeight+2)
                problems.push('outside viewport: ' + name);
            // 滑块圆柄等允许伸出轨道。正文、指定内容框和裁切容器检查实际溢出。
            const box = e.matches('html,body,.info-box,.code-box,.formula-box,.controls,header,.header,[data-fit]') ||
                [...e.childNodes].some(node => node.nodeType===3 && node.textContent.trim());
            if (e.clientWidth && e.clientHeight && !e.matches('input,select,textarea') &&
                (((box || css.overflowY !== 'visible') && e.scrollHeight > e.clientHeight+4) ||
                 ((box || css.overflowX !== 'visible') && e.scrollWidth > e.clientWidth+4)))
                problems.push('clipped: '+name+' '+[e.scrollWidth,e.scrollHeight]+' / '+[e.clientWidth,e.clientHeight]);
        }
        return problems;
    }""", [index, progress, export])


def schedule(page):
    info = page.evaluate("""methods => {
        const p = window.__ALGO_PLAYER__;
        const missing = methods.filter(m => typeof p[m] !== 'function');
        if (missing.length) throw Error('missing player methods: '+missing);
        p.pause();
        return [p.totalSteps(), p.stepDurations?.(), p.totalDuration?.()];
    }""", list(REQUIRED_METHODS))
    n, weights, duration = info
    require(type(n) is int and n >= 2, "invalid totalSteps")
    if duration is not None:
        require(numeric(duration) and duration > 0, "invalid totalDuration")
    if weights is None:
        # 旧作品可能未暴露非均匀时长，按 currentStep 切换点定位。
        bounds = page.evaluate("""n => {
            const p = window.__ALGO_PLAYER__, starts = [0];
            for(let i=1;i<n;i++){
                let lo=starts.at(-1), hi=1;
                for(let j=0;j<24;j++){
                    const t=(lo+hi)/2;
                    p.seekProgress(t);
                    if(p.currentStep()<i) lo=t; else hi=t;
                }
                starts.push(hi);
            }
            return [...starts,1];
        }""", n)
    else:
        require(isinstance(weights, list) and len(weights) == n and
                all(numeric(w) and w > 0 for w in weights), "invalid stepDurations")
        length = sum(weights)
        if duration is not None:
            require(math.isclose(length, duration, abs_tol=1e-6), "duration sum mismatch")
        duration = length
        bounds = [sum(weights[:i]) / length for i in range(n+1)]
    require(all(b > a for a, b in zip(bounds, bounds[1:])), "missing stage")
    return bounds, duration


def check_controls(page):
    """检查新版播放器的真实控件，旧页只消费公开契约。"""
    page.locator("#next").click(timeout=2000)
    require(page.evaluate("window.__ALGO_PLAYER__.currentStep()") == 1, "next did not advance")
    page.locator("#prev").click(timeout=2000)
    require(page.evaluate("window.__ALGO_PLAYER__.currentStep()") == 0, "prev did not return")
    page.locator("nav button").last.click(timeout=2000)
    require(page.evaluate("window.__ALGO_PLAYER__.currentStep()+1===window.__ALGO_PLAYER__.totalSteps()"),
            "navigation failed")
    page.select_option("#speed", "2", timeout=2000)
    page.fill("#seek", "2500", timeout=2000)
    require(page.evaluate("Math.abs(window.__ALGO_PLAYER__.getState().progress-.25)<1e-6"), "seek failed")
    page.click("#play", timeout=2000)
    advanced = page.evaluate("""() => new Promise(resolve => {
        const start = performance.now();
        function check() {
            if (window.__ALGO_PLAYER__.getState().progress > .25) resolve(true);
            else if (performance.now() - start > 2000) resolve(false);
            else requestAnimationFrame(check);
        }
        check();
    })""")
    require(advanced, "play did not advance")
    page.evaluate("window.__ALGO_PLAYER__.pause()")
    require(not page.evaluate("window.__ALGO_PLAYER__.getState().playing"), "pause failed")
    page.select_option("#speed", "1")
    page.evaluate("window.__ALGO_PLAYER__.seekProgress(0)")


def verify(html, out, trace_path=None, scale=2, canvas_only=False):
    html = html.resolve()
    require(html.is_file() and scale > 0, "invalid input or scale")
    out.mkdir(parents=True, exist_ok=True)
    if trace_path is None and html.with_name("trace.json").exists():
        trace_path = html.with_name("trace.json")
    reference = read_json(trace_path) if trace_path else None
    frames, transitions, starts, errors, blocked, issues = [], [], [], [], [], []
    timing = None
    checks = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in [(1280, 720), (1920, 1080)]:
            for movie in [False, True]:
                label = f"{'export' if movie else 'interactive'}_{height}p"
                capture = movie and height == 720
                uri = html.as_uri() + ("?export=1" if movie else "")
                if movie and canvas_only:
                    uri += "&canvas=1"
                page = browser.new_page(viewport={"width":width, "height":height},
                                        device_scale_factor=scale if height == 720 else 1,
                                        service_workers="block")
                offline(page, uri, blocked)
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                page.goto(uri)
                require(not errors, str(errors[:3]))
                wait_for_player(page)
                clip = locate_canvas_clip(page) if movie and canvas_only else None
                if not movie and height == 720:
                    page.screenshot(path=out / "interactive_view.png")
                if trace_path:
                    inline = page.evaluate("""() => {
                        const p = window.__ALGO_PLAYER__, el=document.getElementById('trace');
                        if (typeof p.getTrace === 'function') return JSON.stringify(p.getTrace());
                        if (typeof TRACE !== 'undefined') return JSON.stringify(TRACE);
                        if (el?.type === 'application/json') return el.textContent;
                        throw Error('missing TRACE, #trace or getTrace()');
                    }""")
                    compare(reference, json.loads(inline), label + ".TRACE")
                bounds, duration = schedule(page)
                if not movie and page.locator('meta[name=generator][content="algo-animator"]').count():
                    check_controls(page)
                    options = page.locator("#variant option").count()
                    for j in range(1, options):
                        page.select_option("#variant", index=j)
                        for i in range(len(bounds)-1):
                            problems = inspect_frame(page, i, None, False)
                            if problems:
                                issues.append([label, i+1, f"variant {j}", problems[:5]])
                    if options:
                        page.select_option("#variant", index=0)
                if timing is None:
                    timing = (bounds, duration)
                require(timing == (bounds, duration), f"{label}: timeline differs")
                for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
                    for part, fraction in (("start", 0), ("mid", .35), ("late", .65), ("hold", .93), ("step", None)):
                        progress = None if fraction is None else a+(b-a)*fraction
                        problems = inspect_frame(page, i, progress, movie)
                        if clip and clip != locate_canvas_clip(page):
                            problems.append("canvas crop moved or changed size")
                        checks += 1
                        if problems:
                            issues.append([label, i+1, part, problems[:5]])
                        if capture and part in ("start", "mid", "step"):
                            path = out / f"{part}_{i+1:02d}.png"
                            page.screenshot(path=path, clip=clip)
                            {"start": starts, "mid": transitions, "step": frames}[part].append(path)
                    if capture:
                        # 各阶段过渡帧，先跳到远端，随后回跳并做像素对照。
                        page.evaluate("window.__ALGO_PLAYER__.seekProgress", 1 if a < .5 else 0)
                        page.evaluate("window.__ALGO_PLAYER__.seekProgress", a+(b-a)*.35)
                        if page.screenshot(clip=clip) != transitions[-1].read_bytes():
                            issues.append([label, i+1, "non-deterministic frame"])
                problems = inspect_frame(page, len(bounds)-2, 1, movie)
                if problems:
                    issues.append([label, "end", problems])
                page.close()
        browser.close()

    build_contact_sheet(frames, out / "contact_sheet.png")
    build_contact_sheet([item for row in zip(starts, transitions, frames) for item in row],
                        out / "timeline.png", 384, 216)
    report = dict(html=str(html), total_steps=len(frames), recommended_duration_sec=duration,
                  keyframes=list(map(str,frames)), mid_frames=list(map(str,transitions)),
                  start_frames=list(map(str,starts)),
                  checks=checks, trace_sync="full" if trace_path else "not checked",
                  external_requests=sorted(set(blocked)), runtime_errors=errors[:10],
                  issues=issues[:20], determinism_ok=not any("non-deterministic frame" in i for i in issues),
                  contact_sheet=str(out / "contact_sheet.png"), timeline=str(out / "timeline.png"))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    require(not (issues or errors or blocked), "HTML QA failed; see report")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("--out-dir", type=Path)
    parser.add_argument("--trace-json", type=Path)
    parser.add_argument("--scale", type=int, default=2)
    parser.add_argument("--canvas-only", action="store_true", help="验证 ?export=1&canvas=1 分支")
    args = parser.parse_args()
    try:
        verify(args.html, args.out_dir or args.html.parent / "keyframes", args.trace_json, args.scale,
               args.canvas_only)
    except (ValueError, OSError, Error) as exc:
        parser.exit(1, f"FAIL: {exc}\n")
    print("PASS: both modes, both viewports, offline, player and deterministic frames")


if __name__ == "__main__":
    main()
