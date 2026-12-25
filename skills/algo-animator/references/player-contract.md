# 统一播放器契约与双模式规范（`player-contract.md`）

## 1. 必选接口（`window.__ALGO_PLAYER__`）

每个 `works/<slug>/index.html` 必须在 `window` 上暴露以下 **6 个必选方法**（`verify_html.py` 会逐项调用并断言返回值）：

```javascript
window.__ALGO_PLAYER__ = {
  // 1. 返回总阶段数（正整数）
  totalSteps() { return STEPS.length; },

  // 2. 返回当前阶段索引（0 .. totalSteps()-1）
  currentStep() { return state.stepIndex; },

  // 3. 瞬时跳转到第 stepIndex 阶段的完整稳定画面（同步完成 DOM 与 Canvas/SVG 重绘）
  goToStep(stepIndex) { ... },

  // 4. 按全局归一化进度 progress ∈ [0, 1] 确定性渲染任意一帧（同步重绘，无异步延迟！）
  seekProgress(progress) { ... },

  // 5. 暂停自动播放循环
  pause() { ... },

  // 6. 返回状态快照（ready 必须为 true，用于导出前就绪等待）
  getState() {
    return {
      stepIndex: state.stepIndex,
      stepTitle: STEPS[state.stepIndex].title,
      progress: state.progress,
      ready: true,
    };
  },

  // --- 以下为强烈推荐的可选扩展方法（用于非均匀阶段时长）---
  // 返回建议总时长（秒），export_video.py 未传 --duration 时自动读取
  totalDuration() { return 28; },
  // 返回各阶段时长权重数组（秒），长度等于 totalSteps()
  stepDurations() { return [3, 4.5, 4, 5.5, 6, 5]; },
};
```

## 2. 强制区分：交互模式 vs 视频模式（`?export=1`）

| 界面元素 | 浏览器交互模式（默认） | 视频导出模式（`?export=1`） |
| --- | --- | --- |
| 播放/暂停、上一步/下一步、倍速按钮 | **显示** | **必须隐藏**（避免视频中出现死按钮） |
| 参数滑块、对比切换按钮、鼠标操作提示 | **显示** | **必须隐藏**（如需对照，应在分镜阶段内自动演示） |
| 阶段标题、章节进度条、核心公式、实时指标 | **显示** | **显示**（底部仅保留极简章节进度条） |
| CSS `transition` / `animation` | 可启用 | **必须禁用**（防止非时间轴驱动的异步残影） |

## 3. 纯画布导出标记（`--canvas-only`）
在主动画画布容器（包裹 Canvas 或 SVG 的元素）上添加属性 **`data-algo-canvas="true"`**，以便 `export_video.py --canvas-only` 精准裁切导出纯白底动画区域（适合嵌入已有文字排版的 PPT 半栏）。
