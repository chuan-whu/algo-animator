"""将作品的 scene.js 与 trace.json 和公共组件打包为可直接打开的单文件。"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

from verify_trace import read_json, validate

ASSETS = Path(__file__).resolve().parents[1] / "assets"
MODES = {"academic": "academic", "interactive": "academic", "lecture": "lecture",
         "quick": "lecture", "comparison": "comparison", "ppt": "canvas-only"}
MODULES = ("runtime/easing", "runtime/timeline", "runtime/camera", "components/geometry",
           "components/scatter", "components/graph", "components/annotation",
           "components/formula", "components/charts", "runtime/player")
MARK = '<meta name="generator" content="algo-animator">'


def build(work: Path, mode: str, output: Path | None = None, replace=False):
    trace = read_json(work / "trace.json")
    validate(trace)
    scene = (work / "scene.js").read_text(encoding="utf-8-sig")
    dest = output or work / "index.html"
    if dest.suffix.lower() != ".html":
        raise ValueError("output must end in .html")
    if dest.exists() and not replace and MARK not in dest.read_text(encoding="utf-8-sig"):
        raise ValueError("unmanaged HTML: use --out or explicitly pass --replace")
    layout = MODES[mode]

    def asset(name):
        return (ASSETS / name).read_text(encoding="utf-8-sig").strip()

    scripts = "\n".join(asset(name + ".js") for name in MODULES)
    if re.search(r"</script\b", scene + scripts, re.I):
        raise ValueError(r"escape </script> in JavaScript strings as <\/script>")
    data = json.dumps(trace, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">{MARK}
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:">
<title>算法演示</title>
<style>{asset("runtime/theme.css")}</style></head>
<body data-mode="{mode}" data-layout="{layout}">
<main>
<header><strong id="name"></strong><span id="counter"></span></header>
{asset("templates/" + layout + ".html")}
<footer><nav aria-label="阶段"></nav>
<div class="controls" data-interactive>
<button id="prev" aria-label="上一步">上一步</button>
<button id="play">播放</button><button id="next" aria-label="下一步">下一步</button>
<input type="range" min="0" max="10000" value="0" id="seek" aria-label="进度">
<time></time><select id="speed" aria-label="播放速度">
<option value=".5">0.5×</option><option value="1" selected>1×</option>
<option value="1.5">1.5×</option><option value="2">2×</option></select>
</div></footer>
</main>
<script type="application/json" id="trace">{data}</script>
<script>
"use strict";
const TRACE = JSON.parse(document.getElementById("trace").textContent);
(() => {{
{scripts}
const scene = (() => {{
{scene}
return createScene(TRACE, kit);
}})();
mount(scene);
}})();
</script></body></html>
"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=dest.parent, delete=False, mode="w", encoding="utf-8") as tmp:
        staged = Path(tmp.name)
        tmp.write(html)
    try:
        staged.replace(dest)
    finally:
        staged.unlink(missing_ok=True)
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--mode", choices=MODES, default="academic")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--replace", action="store_true", help="允许覆盖非本工具生成的 HTML")
    args = parser.parse_args()
    try:
        print(build(args.work, args.mode, args.out, args.replace))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"FAIL: {exc}\n")
