function chart(ctx, rect, values, {domain, color="#195bab", type="line", baseline=0}={}) {
  if (!values.length || !values.every(Number.isFinite) || !["bar","line"].includes(type))
    throw Error("图表需要非空有限数列及 line 或 bar 类型");
  let low=values[0], high=low;
  for (const v of values) {low=Math.min(low,v); high=Math.max(high,v);}
  if (type==="bar") {low=Math.min(low,baseline); high=Math.max(high,baseline);}
  const [min,max]=domain ?? [low,high===low ? low+1 : high];
  if (![min,max,low,high].every(Number.isFinite) || min>=max || min>low || max<high)
    throw Error("图表范围 ["+[min,max]+"] 未覆盖数据 ["+[low,high]+"]");
  const [x,y,w,h]=rect;
  if (!rect.every(Number.isFinite) || w<=0 || h<=0) throw Error("无效图表尺寸");
  const Y=v=>y+h*(max-v)/(max-min);
  const X=i=>x+w*i/Math.max(1,values.length-1);
  line(ctx,[x,y],[x,y+h],"#9bafc2");
  line(ctx,[x,y+h],[x+w,y+h],"#9bafc2");
  if (type==="bar") {
    const step=w/values.length;
    ctx.fillStyle=color;
    values.forEach((v,i)=>ctx.fillRect(x+step*(i+.12),Y(baseline),.76*step,Y(v)-Y(baseline)));
  } else if (values.length===1) circle(ctx,[X(0),Y(values[0])],3,color);
  else {
    ctx.strokeStyle=color; ctx.lineWidth=2.2; ctx.beginPath();
    values.forEach((v,i)=>ctx.lineTo(X(i),Y(v)));
    ctx.stroke();
  }
  return {min,max,Y};
}
