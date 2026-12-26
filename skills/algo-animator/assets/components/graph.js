function graph(ctx, points, edges, {color="#90a9bc", width=1.4, progress=1}={}) {
  edges.forEach(([a,b],i) => {
    const t=clamp(typeof progress==="function" ? progress(i) : progress);
    if (!points[a] || !points[b] || !Number.isFinite(t)) throw Error("无效的连边或进度 "+i);
    if (t>0) line(ctx,points[a],points[a].map((v,j)=>lerp(v,points[b][j],t)),
      typeof color==="function" ? color(i) : color,width);
  });
}
