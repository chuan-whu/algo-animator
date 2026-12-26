# 算法可视化动画 Agent（`algo-animator` 1.2）

将科研算法（论文 PDF、源码或伪代码）转化为 **离线可交互单文件 HTML 动画 + 面向 PowerPoint 的 1080p MP4 视频 + 纯画布半栏 PPT 视频 + 高清 GIF + 关键帧总览图** 的标准化 Agent 工作区（兼容 Codex / Orca / Claude Code）。

## 目录结构

```text
algo-animator/
├── AGENTS.md / CLAUDE.md         # Agent 主规范与科研真实性红线
├── pyproject.toml                # 统一 uv 环境（含 playwright, imageio-ffmpeg, numpy, scipy, sklearn, pillow）
├── skills/                       # 已 Junction 映射至 .codex/skills、.claude/skills、.agents/skills
│   ├── algo-animator/            # ★ 核心算法动画技能
│   │   ├── SKILL.md
│   │   ├── assets/
│   │   │   ├── runtime/              # 播放器、时间轴、等比相机、缓动、主题
│   │   │   ├── components/           # 散点、图、几何、标注、公式、统计图
│   │   │   └── templates/            # 侧栏、通栏、同步对照、纯画布
│   │   ├── references/
│   │   │   ├── algorithm-fidelity.md  # P0 数学真实性与断言规范
│   │   │   ├── visual-qa.md           # 视觉与双模式验收规范
│   │   │   ├── design-system.md       # 学术浅色/深色主题 + 4 种灵活布局
│   │   │   ├── player-contract.md     # 播放器契约、非均匀时长与 ?export=1 规范
│   │   │   └── storyboard.md          # 教学分镜与单点局部推演指南
│   │   └── scripts/
│   │       ├── verify_trace.py        # 轨迹、数学约束与独立参考结果核对
│   │       ├── build_html.py          # 打包离线作品
│   │       ├── verify_html.py         # 双模式/双视口/真离线/确定性验收 + 总览图
│   │       └── export_video.py        # 抗死锁 FFmpeg 导出（MP4 / 纯画布 MP4 / GIF + 自动解码复核）
│   ├── frontend-design/          # Anthropic 官方前端审美参考
│   └── pdf/                      # Anthropic 官方 PDF 读取辅助（仅给论文 PDF 时使用）
└── works/                        # 每个算法独立子目录
    └── <algo-slug>/
        ├── storyboard.md
        ├── trace.py / trace.json
        ├── scene.js              # 作者编写的阶段及绘制逻辑
        ├── index.html            # 单文件离线交互动画
        ├── demo.mp4              # 1080p H.264/yuv420p 完整讲解视频
        ├── demo-canvas.mp4       # （可选）纯动画画布视频（适合贴进 PPT 半栏）
        ├── demo.gif              # 调色板优化高清动图
        └── keyframes/            # 关键帧总览 contact_sheet.png 与各阶段过程图 timeline.png
```

## 环境初始化与常用命令（统一使用 `uv run`）

```powershell
# 首次初始化（仅需一次）
uv sync
uv run playwright install chromium

# 将 <slug> 替换为作品目录名。新作品先准备 trace.py 和 scene.js
$w = 'works/<slug>'
$s = 'skills/algo-animator/scripts'
uv run python "$w/trace.py"
uv run python "$s/verify_trace.py" "$w/trace.json"
uv run python "$s/build_html.py" $w --mode academic

# 已有单文件作品从这里开始。默认比对同目录 trace.json
uv run python "$s/verify_html.py" "$w/index.html"

# 目检关键帧和过渡图后，导出完整 1080p MP4 与 GIF
uv run python "$s/export_video.py" "$w/index.html" --mp4 "$w/demo.mp4" --gif "$w/demo.gif"

# 只需要半栏插图时，验收裁切分支后导出
uv run python "$s/verify_html.py" "$w/index.html" --canvas-only --out-dir "$w/keyframes/canvas"
uv run python "$s/export_video.py" "$w/index.html" --canvas-only --mp4 "$w/demo-canvas.mp4"
```

新作品按[主技能](skills/algo-animator/SKILL.md)设计教学过程，按[接口说明](skills/algo-animator/references/player-contract.md)定义 `createScene(trace, kit)`。可选模式有 `quick`、`academic`、`lecture`、`comparison`、`ppt` 和 `interactive`。具体布局见[模板选择](skills/algo-animator/references/design-system.md)。单文件构建不会自动改写旧版手工页面。

修改公共组件或脚本后运行 `uv run python -m unittest discover -s tests -v -b`。测试使用临时轨迹，覆盖模板播放、错误拦截、轨迹比对和媒体导出，无需预先生成作品。
