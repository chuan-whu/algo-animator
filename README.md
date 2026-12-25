# 算法可视化动画 Agent（`algo-animator`）

将科研算法（论文 PDF、源码或伪代码）转化为 **离线可交互单文件 HTML 动画 + 面向 PowerPoint 的 1080p MP4 视频 + 纯画布半栏 PPT 视频 + 高清 GIF + 关键帧总览图** 的标准化 Agent 工作区（兼容 Codex / Orca / Claude Code）。

## 目录结构

```text
algo-animator/
├── AGENTS.md / CLAUDE.md         # Agent 主规范与科研真实性红线
├── pyproject.toml                # 统一 uv 环境（含 playwright, imageio-ffmpeg, numpy, scipy, sklearn, pillow）
├── skills/                       # 已 Junction 映射至 .codex/skills、.claude/skills、.agents/skills
│   ├── algo-animator/            # ★ 核心算法动画技能
│   │   ├── SKILL.md
│   │   ├── references/
│   │   │   ├── algorithm-fidelity.md  # P0 数学真实性与断言规范
│   │   │   ├── visual-qa.md           # 视觉与双模式验收规范
│   │   │   ├── design-system.md       # 学术浅色/深色主题 + 4 种灵活布局
│   │   │   ├── player-contract.md     # 播放器契约、非均匀时长与 ?export=1 规范
│   │   │   └── storyboard.md          # 教学分镜与单点局部推演指南
│   │   └── scripts/
│   │       ├── verify_html.py         # 双模式/双视口/真离线/确定性验收 + 总览图
│   │       └── export_video.py        # 抗死锁 FFmpeg 导出（MP4 / 纯画布 MP4 / GIF + 自动解码复核）
│   ├── frontend-design/          # Anthropic 官方前端审美参考
│   └── pdf/                      # Anthropic 官方 PDF 读取辅助（仅给论文 PDF 时使用）
└── works/                        # 每个算法独立子目录
    └── <algo-slug>/
        ├── storyboard.md
        ├── trace.py / trace.json
        ├── index.html            # 单文件离线交互动画
        ├── demo.mp4              # 1080p H.264/yuv420p 完整讲解视频
        ├── demo-canvas.mp4       # （可选）纯动画画布视频（适合贴进 PPT 半栏）
        ├── demo.gif              # 调色板优化高清动图
        └── keyframes/            # 各阶段关键帧 + contact_sheet.png 总览图
```

## 环境初始化与常用命令（统一使用 `uv run`）

```powershell
# 首次初始化（仅需一次）
uv sync
uv run playwright install chromium

# 1. 全面验收交互 HTML 并生成关键帧 + 总览图
uv run python skills/algo-animator/scripts/verify_html.py works/<slug>/index.html --out-dir works/<slug>/keyframes --trace-json works/<slug>/trace.json

# 2. 导出完整 1080p MP4（面向 PowerPoint 的 H.264 + yuv420p 兼容编码）与高清 GIF
uv run python skills/algo-animator/scripts/export_video.py works/<slug>/index.html --mp4 works/<slug>/demo.mp4 --gif works/<slug>/demo.gif

# 3. 可选：仅导出主动画画布区（无侧栏无文字，方便直接贴进 PPT 半栏）
uv run python skills/algo-animator/scripts/export_video.py works/<slug>/index.html --canvas-only --mp4 works/<slug>/demo-canvas.mp4
```
