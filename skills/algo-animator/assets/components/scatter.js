function scatter(ctx, points, {radius=4, color="#235cb0", stroke="#fff"}={}) {
  points.forEach((p,i) => circle(ctx,p,typeof radius==="function" ? radius(i) : radius,
    typeof color==="function" ? color(i) : color, stroke,1));
}
