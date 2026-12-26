const clamp = x => Math.max(0, Math.min(1, x));
const lerp = (a, b, t) => a + (b - a) * t;
const smooth = x => { const t = clamp(x); return t*t*(3-2*t); };
const interval = (t, from, to) => {
  if (!(to > from)) throw Error("Invalid interval");
  return clamp((t - from) / (to - from));
};
