function circle(ctx, center, radius, fill, stroke=null, width=1.5) {
  ctx.beginPath();
  ctx.arc(...center, radius, 0, 2*Math.PI);
  if (fill) {ctx.fillStyle=fill; ctx.fill();}
  if (stroke) {ctx.strokeStyle=stroke; ctx.lineWidth=width; ctx.stroke();}
}
function line(ctx, a, b, color="#557b99", width=1.5) {
  ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b);
  ctx.strokeStyle=color; ctx.lineWidth=width; ctx.stroke();
}
function arrow(ctx, a, b, color, width=2, size=9) {
  line(ctx, a, b, color, width);
  const theta=Math.atan2(b[1]-a[1], b[0]-a[0]);
  for (const angle of [theta-.48,theta+.48])
    line(ctx, b, [b[0]-size*Math.cos(angle),b[1]-size*Math.sin(angle)],color,width);
}
// 圆心为屏幕坐标，角度按数学惯例从正 x 轴逆时针计量。
function sector(ctx, center, radius, start, angle, fill, stroke=null) {
  ctx.beginPath(); ctx.moveTo(...center);
  ctx.arc(...center, radius, -start, -start-angle, angle>0);
  ctx.closePath(); ctx.fillStyle=fill; ctx.fill();
  if (stroke) {ctx.strokeStyle=stroke; ctx.lineWidth=1.5; ctx.stroke();}
}
