---
name: algo-animator
description: 将科研或经典算法转化为高审美、数学严谨的单文件可交互 HTML 动画，并确定性导出面向 PowerPoint 的 1080p MP4 视频、纯画布无字版视频、高清 GIF 与关键帧 PNG。当用户要求把某个算法、论文方法或数据结构做成交互动画、教学演示网页或讲解视频时调用。
---

# 算法可视化动画制作工作流（`algo-animator`）

本 Skill 采用 **「一套状态机 HTML，双模式呈现（交互网页 / 纯净视频），多形态导出（完整 MP4 / 纯画布 MP4 / 高清 GIF / 关键帧总览）」** 架构。

> **优先级铁律**：**数学与代码真实性 (`references/algorithm-fidelity.md`) > 教学清晰度与投影可读性 (`references/visual-qa.md`) > 视觉装饰审美 (`skills/frontend-design`)**。

---

## 标准 5 步流水线

### 第 1 步：核实算法原理与教学分镜（`works/<slug>/storyboard.md`）
先阅读 `references/algorithm-fidelity.md` 与 `references/storyboard.md`。
- 若用户提供本地源码，**必须先读源码核实真实步骤、公式与参数**；若用户仅提供 PDF 论文，调用 `skills/pdf/SKILL.md` 提取原论文公式与算法伪代码框。
- 为每个阶段回答 5 个教学问题（见 `references/storyboard.md`），并**明确选出 1 个具有解释力的真实代表样本/节点做局部机理推演**。
- 根据内容密度决定各阶段时长与总时长（不必机械写死 24 秒）。

### 第 2 步：真实算法轨迹计算与数学断言（`works/<slug>/trace.py` → `trace.json`）
- 编写 `works/<slug>/trace.py` 并运行 `uv run python works/<slug>/trace.py`：
  - 优先调用原始算法包或参考源码；独立简化复现时在 `meta` 中显式披露差异；
  - 记录完整每轮实测指标数组（禁止前端插值伪造精确指标读数）；
  - 写入 `meta` 溯源信息（来源、版本、随机种子、参数）并通过**核心数学性质断言**（如覆盖约束、归一化、几何残差 `< 1e-6`）。

### 第 3 步：编写单文件可交互 HTML（`works/<slug>/index.html`）
先阅读 `references/design-system.md` 与 `references/player-contract.md`（参考 `skills/frontend-design/SKILL.md` 提升质感，但不得违背白底学术规范与数学真实性）。
- **单文件真离线自包含**：所有数据内联进 `<script>`，零外部 CDN 依赖（`verify_html.py` 会拦截外部网络请求）。
- **按算法内容选用合适布局**（主画布+侧栏、全画布+局部标注、双画布同步对照、主画布+局部放大），避免所有算法套用同一种密集仪表盘。
- **严格区分交互模式与 `?export=1` 视频模式**：视频模式自动隐藏播放/倍速/点击切换等不可点击按钮，只保留干净的标题、阶段进度条与核心画面；并在主动画容器上标注 `data-algo-canvas` 属性以支持 `--canvas-only` 纯画布导出。
- **所有指标/参数动态读取自内联 `TRACE`**，杜绝硬编码数字漂移。

### 第 4 步：全面自动验收与视觉自检（必做）
运行统一 `uv` 验收脚本：
```bash
uv run python skills/algo-animator/scripts/verify_html.py works/<slug>/index.html \
  --out-dir works/<slug>/keyframes \
  --trace-json works/<slug>/trace.json
```
脚本自动完成：全 6 项契约方法行为验证、交互模式 + `?export=1` 双模式检查、`1280×720` + `1920×1080` 双视口与子容器溢出检查、外部网络拦截（真离线检查）、乱序 `seekProgress` 确定性验证、过渡帧抽查、内联轨迹一致性核验，并生成 `keyframes/contact_sheet.png` 总览图。
- 随后按 `references/visual-qa.md` 逐张用图像工具检查关键帧与总览图，修正任何重叠、截断或文案不一致后再导出视频。

### 第 5 步：安全逐帧导出 MP4 / 纯画布 MP4 / GIF
```bash
# 完整讲解版 MP4 + 高清 GIF（若播放器实现了 totalDuration() 可省略 --duration）
uv run python skills/algo-animator/scripts/export_video.py works/<slug>/index.html \
  --mp4 works/<slug>/demo.mp4 \
  --gif works/<slug>/demo.gif

# 可选：仅裁切主动画画布区，生成适合贴进 PPT 半栏的纯白底无字视频
uv run python skills/algo-animator/scripts/export_video.py works/<slug>/index.html \
  --canvas-only --mp4 works/<slug>/demo-canvas.mp4
```
导出结束后脚本会自动通过 FFmpeg 校验编码格式（H.264 / `yuv420p`）、分辨率、总帧数并解码抽检首尾帧。
