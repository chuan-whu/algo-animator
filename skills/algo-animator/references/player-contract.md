# 单文件构建与播放器接口

## 作品源码

在作品目录放 `trace.json` 和 `scene.js`。后者定义同步函数 `createScene(trace, kit)`，返回下列对象。所有数字从传入轨迹读取。无需 import、npm、独立播放器或手写 HTML 外壳。

| 属性 | 约定 |
|---|---|
| title | 整部作品标题 |
| steps | 至少两个阶段。每项有 `title`、正数秒 `duration`，可选导航短名 `short`、讲解 `caption`、公式 `formula` |
| draw(frame) | 同步画当前帧。每次调用前已清空画布并设置逻辑坐标。按传入状态重算，禁止依赖调用顺序、当前时间、异步资源或未固定种子的随机数 |
| panes | comparison 的两个栏标题，例如两种方法或两类样本。用 frame.pane 区分 |
| variants | 可选实测方案数组，每项含 title 及对应数据。interactive 模式可切换，其余模式和导出固定使用首项。caption 和 formula 也可以是接收当前方案的同步函数 |

阶段可指定 `captionAt` 与 `formulaAt`，分别决定讲解和公式从何时显示。取值为阶段内比例 [0,1)，默认 0。延迟显示仍保留空间，适合先提问再揭晓。点击章节名称定位到此阶段开头以便重看过程，前后步按钮和键盘方向键查看相邻阶段的稳定画面。空格用于播放或暂停，输入控件保留自己的按键行为。

`frame` 包含 `ctx, width, height`（Canvas 2D，按 1280×720 基准等比例缩放）、`step, index`（从 0 开始）、阶段比例 `t`、总进度 `progress`、总时间轴位置 `seconds`、`pane`（0 或 1）、`variant`、`canvasOnly`、`reserve` 与 `label`。按实际宽高布局，交互与导出可用高度不同。公式为纯文本或 `{prefix,num,den}`，使用 Unicode 符号和上下标。自定义公式可在画布中绘制，纯画布模式须隐藏文字。

从项目根目录运行 `uv run python skills/algo-animator/scripts/build_html.py works/<slug> --mode academic`。默认写作品的 index.html，只自动覆盖本构建器生成的文件。迁移旧页面先用 `--out <新路径.html>`。仅当用户允许覆盖旧版时用 `--replace`。可随时从源文件复建，勿直接改生成页。

## 公共绘图组件

`kit` 的位置均为逻辑像素对 `[x,y]`。画布原点在左上，数学坐标转换用相机。数据须为有限数。

| 方法 | 用途 |
|---|---|
| clamp(t), lerp(a,b,t), smooth(t), interval(t,from,to) | [0,1] 截断、线性插值、缓动、区间归一化 |
| camera([xmin,ymin,xmax,ymax],width,height,pad=24) | 返回等比 `scale`、`project(point)`、`unproject(pixel)`，数学 y 轴向上，半径乘 scale |
| zoom(fromBounds,toBounds,t) | 两组相机范围间平滑推拉，返回新范围 |
| circle(ctx,p,r,fill,stroke,width), line(ctx,a,b,color,width), arrow(ctx,a,b,color,width,size) | 圆、线、箭头。无填充时 fill 传 null |
| sector(ctx,p,r,start,angle,fill,stroke) | 从正 x 轴逆时针计量的起点和有向角，单位弧度 |
| scatter(ctx,points,{radius,color,stroke}) | 半径和颜色可为常量或索引函数 |
| graph(ctx,points,edges,{color,width,progress}) | 边为点下标对，颜色和绘制比例可为常量或边索引函数 |
| chart(ctx,[x,y,w,h],values,{type,color,domain,baseline}) | line 或 bar。默认覆盖完整数列，bar 包含基线。手动 domain 为 [下界,上界]，截断会抛错。返回 min、max 和数值到屏幕纵坐标的 Y 函数 |
| frame.reserve(x,y,w,h), frame.label(point,text,{size,color,gap}) | 预留核心几何区域，再放置标签。按八个方向避让已有区域，无空间会报错。每帧重新登记 |

绘图选项对象可以省略。避免在每帧重新运行算法。长序列的图表量程取自完整数据，不能让量程随播放漂移。专用图表在绘制前核对有限性及数据范围，验收器无法从任意 Canvas 像素反推出数据。

## 定制页面和兼容性

在 `window.__ALGO_PLAYER__` 同步提供以下接口。

- `totalSteps()` 返回阶段数，`currentStep()` 返回从 0 开始的阶段下标。
- `goToStep(i)` 暂停并定位第 i 阶段稳定状态；`seekProgress(p)` 同步渲染 [0,1] 任意进度，末端属于最后阶段。
- `pause()` 停止自动播放。 `getState()` 返回 `{ready:true,stepIndex,stepTitle,progress}`。
- 推荐 `stepDurations()` 返回正数秒数组，`totalDuration()` 返回秒数之和。未提供分段时长时，验收器按单调阶段变化搜索边界。
- 完整实际轨迹通过 `getTrace()`、顶层 `TRACE` 或 `<script type="application/json" id="trace">` 暴露。不能仅暴露摘要。
- 使用 `data-algo-canvas` 标出位置固定的主画布。导出 `?export=1` 禁用控件、提示和非时间轴动效，保留章节进度。`&canvas=1` 还须隐藏文字和图例。公共模板会禁用标注和 Canvas 文字，定制几何与图片内的字需自行检查。
- `data-fit` 标记需要检查内容溢出的容器，`data-interactive` 标记视频中不可见的自定义控件。
