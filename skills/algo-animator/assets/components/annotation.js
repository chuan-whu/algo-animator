// 每帧重新建立占位区。无可用位置时通知作者调整镜头或精简标注。
function annotations(ctx, width, height, hidden) {
  const boxes=[];
  function reserve(x,y,w,h) {boxes.push([x,y,w,h]);}
  function label(point,text,{size=17,color="#153552",gap=13}={}) {
    if (hidden) return;
    ctx.save();
    try {
      ctx.font='600 '+size+'px "Segoe UI","Microsoft YaHei",sans-serif';
      const w=ctx.measureText(text).width+16, h=size*1.6;
      const [a,b]=point;
      for (const [x,y] of [[a+gap,b-h/2],[a-gap-w,b-h/2],[a-w/2,b-gap-h],[a-w/2,b+gap],
                          [a+gap,b-gap-h],[a-w-gap,b-gap-h],[a+gap,b+gap],[a-gap-w,b+gap]]) {
        if (x<1 || y<1 || x+w>width-1 || y+h>height-1) continue;
        if (boxes.some(([u,v,r,s])=>x<u+r && x+w>u && y<v+s && y+h>v)) continue;
        reserve(x,y,w,h);
        ctx.fillStyle="white"; ctx.fillRect(x,y,w,h);
        ctx.fillStyle=color; ctx.textBaseline="middle"; ctx.textAlign="left";
        ctx.fillText(text,x+8,y+h/2);
        return;
      }
      throw Error("标注无法避让："+text);
    } finally {ctx.restore();}
  }
  return {label,reserve};
}
