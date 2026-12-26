function timeline(steps) {
  if (!Array.isArray(steps) || steps.length < 2) throw Error("需要至少两个阶段");
  const starts = [], durations = [];
  let total = 0;
  for (const {title, duration, captionAt=0, formulaAt=0} of steps) {
    if (typeof title !== "string" || !title.trim() || !Number.isFinite(duration) || duration <= 0)
      throw Error("阶段需要标题和正数时长");
    if (![captionAt,formulaAt].every(v=>Number.isFinite(v) && v>=0 && v<1))
      throw Error("captionAt 和 formulaAt 应在 [0,1) 内");
    starts.push(total);
    durations.push(duration);
    total += duration;
  }
  function at(time) {
    const seconds = Math.min(total, Math.max(0, time));
    let index = starts.length - 1;
    while (index && starts[index] > seconds + 1e-10) index--;
    const t = clamp((seconds - starts[index]) / durations[index]);
    return {index, seconds, t, progress:seconds / total, step:steps[index]};
  }
  return {total, starts, durations, at};
}
