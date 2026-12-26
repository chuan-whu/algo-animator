function camera(bounds, width, height, pad=24) {
  const [left,bottom,right,top] = bounds;
  const scale = Math.min((width-2*pad)/(right-left), (height-2*pad)/(top-bottom));
  if (![...bounds,width,height,scale].every(Number.isFinite) || right<=left || top<=bottom ||
      pad<0 || scale<=0) throw Error("相机范围无效");
  const cx = (left+right)/2, cy = (top+bottom)/2;
  const project = ([x,y]) => [width/2+(x-cx)*scale, height/2-(y-cy)*scale];
  const unproject = ([x,y]) => [cx+(x-width/2)/scale, cy-(y-height/2)/scale];
  return {scale, project, unproject};
}
function zoom(from, to, t) {
  return from.map((v,i) => lerp(v,to[i],smooth(t)));
}
