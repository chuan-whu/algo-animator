"""Deterministically export an interactive HTML algorithm animation to MP4 (H.264/yuv420p) and GIF.

Key guarantees:
- Deadlock-free FFmpeg piping (`-loglevel error -nostats` + background stderr reader thread)
- Atomic output file replacement + clean subprocess teardown on error
- Deterministic readiness wait (`document.fonts.ready` + `getState().ready`) & CSS transition freeze
- Auto-reads `window.__ALGO_PLAYER__.totalDuration()` when `--duration` is omitted
- Supports `--canvas-only` to crop cleanly to `[data-algo-canvas]` / `#canvasWrap` / primary canvas for half-slide PPTs
- Automatic post-export decode & stream verification

Usage:
    uv run python skills/algo-animator/scripts/export_video.py works/sude-codex/index.html --mp4 works/sude-codex/demo.mp4 --gif works/sude-codex/demo.gif
    uv run python skills/algo-animator/scripts/export_video.py works/sude-codex/index.html --canvas-only --mp4 works/sude-codex/demo-canvas.mp4
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import imageio_ffmpeg
from PIL import Image
from playwright.sync_api import sync_playwright

from verify_html import locate_canvas_clip, offline, wait_for_player

FREEZE_CSS = """
*, *::before, *::after {
  transition: none !important;
  animation: none !important;
}
"""


def find_ffmpeg() -> str:
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def drain_stderr(pipe, sink: list[str]) -> None:
    try:
        for line in iter(pipe.readline, b""):
            sink.append(line.decode("utf-8", errors="ignore"))
    except Exception:
        pass


def verify_media(ffmpeg: str, media_path: Path, size: tuple[int, int], frames: int,
                 fps: int, duration: float) -> dict:
    """完整解码并校验实际输出，GIF 的时间单位为 10 ms。"""
    probe = subprocess.run(
        [ffmpeg, "-xerror", "-nostats", "-progress", "pipe:1", "-i", str(media_path),
         "-map", "0:v:0", "-fps_mode", "passthrough", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    if probe.returncode != 0:
        raise RuntimeError(f"Post-export decode verification failed for {media_path}:\n{probe.stderr[-800:]}")
    info_line = ""
    for line in probe.stderr.splitlines():
        if "Video:" in line:
            info_line = line.strip()
            break
    progress = dict(line.split("=", 1) for line in probe.stdout.splitlines() if "=" in line)
    actual = int(progress.get("frame", -1))
    seconds = int(progress.get("out_time_us", -1)) / 1e6
    if media_path.suffix == ".gif":
        with Image.open(media_path) as im:
            if im.format != "GIF" or im.size != size or im.n_frames != actual:
                raise RuntimeError(f"GIF size/frame mismatch: {im.size} / {actual}")
            ms = 0
            for i in range(actual):
                im.seek(i)
                ms += im.info["duration"]
        seconds = ms / 1000
        tolerance = 0.011 + 0.5 / fps
    else:
        w, h = size
        rate = re.search(r"([\d.]+) fps", info_line)
        if not ("Video: h264 " in info_line and " yuv420p" in info_line and
                re.search(rf"\b{w}x{h}\b", info_line) and rate and float(rate[1]) == fps):
            raise RuntimeError(f"Expected H.264 yuv420p {w}x{h} @ {fps}fps, got {info_line}")
        tolerance = 0.001
    if actual != frames or abs(seconds - duration) > tolerance:
        raise RuntimeError(f"Expected {frames} frames / {duration:.4f}s, got {actual} / {seconds:.4f}s")
    return {"file": str(media_path), "stream": info_line, "frames": actual, "duration": seconds}


def export_video(
    html_path: Path,
    mp4_path: Path | None,
    gif_path: Path | None,
    width: int = 1280,
    height: int = 720,
    scale: float = 1.5,
    fps: int = 30,
    duration: float | None = None,
    gif_fps: int = 12,
    gif_width: int = 960,
    canvas_only: bool = False,
) -> None:
    ffmpeg = find_ffmpeg()
    if min(width, height, fps, gif_width, gif_fps) <= 0 or not math.isfinite(scale) or scale <= 0:
        raise ValueError("Size, scale and frame rates must be positive")
    if gif_path and gif_fps > 50:
        raise ValueError("GIF requires at least 20 ms per frame")
    for target, suffix in [(mp4_path, ".mp4"), (gif_path, ".gif")]:
        if target and (target.suffix.lower() != suffix or target.resolve() == html_path.resolve()):
            raise ValueError(f"Expected {suffix} output: {target}")
    if mp4_path is None and gif_path is None:
        default_name = "demo-canvas.mp4" if canvas_only else "demo.mp4"
        mp4_path = html_path.parent / default_name

    console_errors: list[str] = []
    page_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=scale,
                                service_workers="block")
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        uri = html_path.resolve().as_uri() + "?export=1" + ("&canvas=1" if canvas_only else "")
        offline(page, uri, console_errors)
        page.goto(uri, wait_until="load")
        page.add_style_tag(content=FREEZE_CSS)
        wait_for_player(page)

        # Determine duration (CLI > player.totalDuration() > sum(stepDurations()) > 24s)
        if duration is None:
            player_dur = page.evaluate(
                """() => {
                    const p = window.__ALGO_PLAYER__;
                    if (typeof p.totalDuration === 'function') return Number(p.totalDuration());
                    if (typeof p.stepDurations === 'function') {
                        const arr = p.stepDurations();
                        if (Array.isArray(arr) && arr.length) return arr.reduce((a, b) => a + Number(b), 0);
                    }
                    return null;
                }"""
            )
            duration = float(player_dur) if player_dur is not None else 24.0
        if not math.isfinite(duration) or duration <= 0:
            raise ValueError("Invalid duration")

        clip_box = locate_canvas_clip(page) if canvas_only else None
        out_w = int(round((clip_box["width"] if clip_box else width) * scale))
        out_h = int(round((clip_box["height"] if clip_box else height) * scale))
        # H.264 requires even dimensions
        out_w -= out_w % 2
        out_h -= out_h % 2

        total_frames = int(round(fps * duration))
        if total_frames < 2 or min(out_w, out_h) < 2:
            raise ValueError("Need at least two frames and a 2x2 image")
        encoded_duration = total_frames / fps

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_mp4 = Path(tmpdir) / "encoded.mp4"
            ffmpeg_cmd = [
                ffmpeg,
                "-y",
                "-loglevel", "error",
                "-nostats",
                "-f", "image2pipe",
                "-vcodec", "png",
                "-framerate", str(fps),
                "-i", "-",
                "-vf", f"scale={out_w}:{out_h}:flags=lanczos",
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-crf", "18",
                "-preset", "medium",
                "-movflags", "+faststart",
                str(tmp_mp4),
            ]

            mode_lbl = "canvas-only" if canvas_only else "full-slide"
            print(f"Rendering {total_frames} frames ({out_w}x{out_h} @ {fps}fps, {duration:.1f}s, {mode_lbl})...")

            proc = subprocess.Popen(
                ffmpeg_cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            assert proc.stdin is not None and proc.stderr is not None
            stderr_lines: list[str] = []
            t_err = threading.Thread(target=drain_stderr, args=(proc.stderr, stderr_lines), daemon=True)
            t_err.start()

            t0 = time.perf_counter()
            report_every = max(1, total_frames // 10)
            try:
                for idx in range(total_frames):
                    prog = idx / (total_frames - 1)
                    page.evaluate(f"window.__ALGO_PLAYER__.seekProgress({prog:.6f})")
                    if console_errors or page_errors:
                        raise RuntimeError(f"JS error during frame {idx}: {console_errors + page_errors}")
                    shot_kwargs = {"type": "png", "full_page": False}
                    if clip_box:
                        shot_kwargs["clip"] = clip_box
                    png_bytes = page.screenshot(**shot_kwargs)
                    proc.stdin.write(png_bytes)

                    done = idx + 1
                    if done % report_every == 0 or done == total_frames:
                        elapsed = max(0.001, time.perf_counter() - t0)
                        rate = done / elapsed
                        eta = (total_frames - done) / max(rate, 0.01)
                        pct = int(round(done / total_frames * 100))
                        print(f"  {done}/{total_frames} ({pct:3d}%) | {rate:.1f} fps | ETA {eta:.0f}s", flush=True)
            except Exception:
                try:
                    proc.stdin.close()
                except Exception:
                    pass
                proc.terminate()
                proc.wait(timeout=5)
                browser.close()
                raise
            finally:
                try:
                    proc.stdin.close()
                except Exception:
                    pass

            browser.close()
            ret = proc.wait()
            t_err.join(timeout=3)
            if ret != 0:
                raise RuntimeError(f"FFmpeg MP4 encoding failed (code {ret}):\n{''.join(stderr_lines)[-1200:]}")

            # Verify decoded MP4 stream before atomic move
            mp4_check = verify_media(ffmpeg, tmp_mp4, (out_w, out_h), total_frames, fps, encoded_duration)

            if mp4_path:
                final_mp4 = mp4_path.resolve()
                final_mp4.parent.mkdir(parents=True, exist_ok=True)
                tmp_final = final_mp4.with_suffix(".tmp.mp4")
                shutil.copy2(tmp_mp4, tmp_final)
                tmp_final.replace(final_mp4)
                size_mb = final_mp4.stat().st_size / (1024 * 1024)
                print(f"MP4 verified & saved: {final_mp4} ({size_mb:.2f} MB) | {mp4_check['stream']}")

            if gif_path:
                tmp_gif = Path(tmpdir) / "encoded.gif"
                g_w = min(gif_width, out_w)
                g_h = max(1, math.floor(g_w * out_h / out_w + 0.5))
                gif_frames = max(1, math.floor(encoded_duration * gif_fps + 0.5))
                vf = (
                    f"fps={gif_fps},scale={g_w}:{g_h}:flags=lanczos,"
                    "split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];"
                    "[s1][p]paletteuse=dither=bayer:bayer_scale=3"
                )
                gproc = subprocess.run(
                    [ffmpeg, "-y", "-loglevel", "error", "-nostats", "-i", str(tmp_mp4), "-vf", vf, "-loop", "0", str(tmp_gif)],
                    capture_output=True,
                    text=True,
                )
                if gproc.returncode != 0:
                    raise RuntimeError(f"FFmpeg GIF encoding failed:\n{gproc.stderr[-1200:]}")
                gif_check = verify_media(ffmpeg, tmp_gif, (g_w, g_h), gif_frames, gif_fps, encoded_duration)
                final_gif = gif_path.resolve()
                final_gif.parent.mkdir(parents=True, exist_ok=True)
                tmp_gfinal = final_gif.with_suffix(".tmp.gif")
                shutil.copy2(tmp_gif, tmp_gfinal)
                tmp_gfinal.replace(final_gif)
                gsize_mb = final_gif.stat().st_size / (1024 * 1024)
                print(f"GIF verified & saved: {final_gif} ({gsize_mb:.2f} MB) | {gif_check['stream']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export interactive HTML algorithm animation to MP4/GIF")
    parser.add_argument("html", type=Path)
    parser.add_argument("--mp4", type=Path, default=None)
    parser.add_argument("--gif", type=Path, default=None)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--scale", type=float, default=1.5, help="1.5 on 1280x720 => 1920x1080 Full HD")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--duration", type=float, default=None, help="Override duration in seconds (default: read from player or 24s)")
    parser.add_argument("--gif-fps", type=int, default=12)
    parser.add_argument("--gif-width", type=int, default=960)
    parser.add_argument("--canvas-only", action="store_true", help="Crop cleanly to main animation canvas for half-slide PPTs")
    args = parser.parse_args()

    export_video(
        args.html,
        args.mp4,
        args.gif,
        args.width,
        args.height,
        args.scale,
        args.fps,
        args.duration,
        args.gif_fps,
        args.gif_width,
        args.canvas_only,
    )


if __name__ == "__main__":
    main()
