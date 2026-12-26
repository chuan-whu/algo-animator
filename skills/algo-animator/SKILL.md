---
name: algo-animator
description: 用论文、代码、伪代码或算法名称制作科研教学动画，生成可离线交互的单文件 HTML、关键帧，并按需导出 PPT 视频和 GIF。也用于复核已有算法动画的数学轨迹、镜头和播放器。
---

# AlgoAnimator

在项目根目录执行命令，Python 统一使用 `uv run`。数学正确性优先于视觉效果。保留用户指定的实现、受众、审批点和交付格式。作品放在 `works/<slug>/`。以下以 PowerShell 的 `$w` 指向该目录，`$s = 'skills/algo-animator/scripts'`。

## 研究和教学设计

1. **确认算法版本**。读 [真实性规范](references/algorithm-fidelity.md)，先看用户给出的源码、参数和论文。只有 PDF 时用项目 pdf 技能提取公式和伪代码。遇到同名算法或论文与实现分歧，注明采用的口径和影响。
2. **定位理解难点**。读 [教学分镜](references/storyboard.md)。明确观众看完能回答的一个问题，识别最容易误解的一步，选择适合的演示模式。
3. **设计输入**。优先使用用户数据。合成数据要能显露目标现象，记录生成方式、种子、选择理由和局限；对照实验保持其他条件一致。
4. **计算轨迹**。编写作品的 `trace.py`，运行 `uv run python "$w/trace.py"`。保存真实坐标、关键决策、完整指标和来源。用代码断言算法特有的不变量。
5. **独立核对**。运行 `uv run python "$s/verify_trace.py" "$w/trace.json"`。有参考实现时在相同输入上独立运行，以 `--reference` 加 `--compare` 或 `--partition` 比较可检查的中间量或结果。不得用自身输出伪造参考。没有参考时报告实际验证范围。

## 分镜和实现

6. **确定分镜**。根据实算数据选出代表样本和必要的反例，在作品的 `storyboard.md` 记录因果链、阶段时长、聚焦对象和证据。仅修复已有作品时沿用已有资料。
7. **先看静帧**。读 [设计体系](references/design-system.md) 和 [播放器与组件接口](references/player-contract.md)。先确定最拥挤、最关键和最终三个状态，按真实数据排版，渲染检查后再加过渡。可用 frontend-design 提升质感。
8. **实现动画**。新作品优先只写 `scene.js`，引用公共组件，执行 `uv run python "$s/build_html.py" $w --mode academic`。按用途选择模板。允许定制特殊几何或旧页面，保持播放器契约、离线单文件和可读完整轨迹。修改源数据或场景后重新构建。过渡只改变视觉呈现，读数始终取自实测记录。

## 验收和输出

9. **自动检查后单独目检**。执行 `uv run python "$s/verify_html.py" "$w/index.html" --trace-json "$w/trace.json"`，按 [视觉审查](references/visual-qa.md) 查看总览、过渡帧及单帧。逐条复核图、公式、标签和讲解是否一致。出错回到对应步骤修复并复验。纯画布另加 `--canvas-only --out-dir "$w/keyframes/canvas"`。
10. **交付**。视频按需导出。完成上述检查后运行 `uv run python "$s/export_video.py" "$w/index.html" --mp4 "$w/demo.mp4" --gif "$w/demo.gif"`。半栏用 `--canvas-only --mp4 "$w/demo-canvas.mp4"`。抽看成片首、中、尾帧和教学难点。报告文件位置、模式、时长、来源、简化假设与未验证项。
