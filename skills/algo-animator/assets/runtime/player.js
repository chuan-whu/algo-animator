const kit=Object.freeze({clamp,lerp,smooth,interval,camera,zoom,circle,line,arrow,sector,scatter,graph,chart});

function mount(scene) {
  const {steps,title,draw}=scene, clock=timeline(steps);
  const query=new URLSearchParams(location.search);
  const movie=query.get("export")==="1";
  const ppt=document.body.dataset.mode==="ppt";
  const canvasOnly=ppt || query.get("canvas")==="1";
  const $=selector=>document.querySelector(selector);
  const canvases=[...document.querySelectorAll("canvas")];
  if (!title || typeof draw!=="function") throw Error("作品缺少 title 或 draw");
  if (canvases.length===2 && scene.panes?.length!==2) throw Error("对照模板需要两个 panes 标题");
  document.body.classList.toggle("movie",movie);
  document.body.classList.toggle("plain",movie && ppt);
  document.body.classList.toggle("crop",movie && canvasOnly);
  if (canvasOnly) document.querySelectorAll("figcaption").forEach(e=>e.hidden=true);
  document.title=$("#name").textContent=title;
  const nav=$("nav"), play=$("#play"), seek=$("#seek"), speed=$("#speed");
  const variants=scene.variants ?? [];
  if (!Array.isArray(variants) || variants.some(v=>!v?.title))
    throw Error("variants 需要一组带 title 的实测方案");
  let variant=variants[0];
  if (!movie && variants.length>1 && document.body.dataset.mode==="interactive") {
    const selector=document.createElement("select");
    selector.id="variant";
    selector.setAttribute("aria-label","对照参数");
    variants.forEach((v,i)=>selector.add(new Option(v.title,String(i))));
    selector.onchange=()=>{
      pause();
      variant=variants[selector.selectedIndex];
      render(state.seconds);
    };
    speed.after(selector);
  }
  const pad=n=>String(n).padStart(2,"0");
  const time=s=>pad(Math.floor(s/60))+":"+pad(Math.floor(s%60));
  const tabs=steps.map((s,i)=>{
    const item=document.createElement(movie?"span":"button");
    item.textContent=pad(i+1)+"  "+(s.short || s.title);
    if (!movie) item.onclick=()=>{pause(); render(clock.starts[i]);};
    nav.append(item);
    return item;
  });
  let state, playing=false, last=0, request=0;
  function render(seconds) {
    const next=clock.at(seconds);
    const {index,t,step,progress}=next;
    next.variant=variant;
    if (index!==state?.index || variant!==state?.variant) {
      $("#counter").textContent=pad(index+1)+" / "+pad(steps.length);
      if ($("h1")) {
        $("h1").textContent=step.title;
        const resolve=value=>typeof value==="function" ? value(variant) : value;
        $("article p").textContent=resolve(step.caption) || "";
        formula($(".formula-box"),resolve(step.formula));
      }
      document.querySelectorAll("figcaption").forEach((el,i)=>el.textContent=scene.panes[i]);
      $("#prev").disabled=index===0;
      $("#next").disabled=index===steps.length-1;
    }
    if (!ppt) {
      // 预留正文和公式的尺寸，揭晓答案时不移动镜头。
      $("article p").style.visibility=t<(step.captionAt ?? 0)?"hidden":"visible";
      $(".formula-box").style.visibility=t<(step.formulaAt ?? 0)?"hidden":"visible";
    }
    state=next;
    tabs.forEach((el,i)=>{
      el.setAttribute("aria-current",i===index?"step":"false");
      el.style.setProperty("--fill",(i<index?100:i===index?t*100:0)+"%");
    });
    seek.value=progress*10000;
    $("time").textContent=time(seconds)+" / "+time(clock.total);
    play.textContent=playing?"暂停":progress===1?"重播":"播放";
    canvases.forEach((canvas,pane)=>{
      const rect=canvas.getBoundingClientRect();
      const unit=$("main").getBoundingClientRect().width/1280;
      const width=rect.width/unit, height=rect.height/unit;
      const scale=Math.max(devicePixelRatio,2/unit);
      const w=Math.round(rect.width*scale), h=Math.round(rect.height*scale);
      if (!w || !h) throw Error("画布尺寸为零");
      if (canvas.width!==w || canvas.height!==h) {canvas.width=w; canvas.height=h;}
      const ctx=canvas.getContext("2d");
      ctx.reset();
      ctx.setTransform(w/width,0,0,h/height,0,0);
      ctx.fillStyle="white"; ctx.fillRect(0,0,width,height);
      const labels=annotations(ctx,width,height,canvasOnly);
      if (canvasOnly) ctx.fillText=ctx.strokeText=()=>{};
      const result=draw({...next,ctx,width,height,pane,canvasOnly,...labels});
      if (result?.then) throw Error("draw 必须同步完成");
    });
  }
  function pause() {
    cancelAnimationFrame(request); playing=false;
    play.textContent=state?.progress===1?"重播":"播放";
  }
  function tick(now) {
    if (!playing) return;
    const seconds=Math.min(clock.total,state.seconds+(now-last)/1000*Number(speed.value));
    last=now; render(seconds);
    if (seconds>=clock.total) pause();
    else request=requestAnimationFrame(tick);
  }
  function toggle() {
    if (movie) return;
    if (playing) return pause();
    if (state.progress===1) render(0);
    playing=true; play.textContent="暂停"; last=performance.now();
    request=requestAnimationFrame(tick);
  }
  function goToStep(i) {
    pause();
    const j=Math.max(0,Math.min(steps.length-1,Math.floor(i)));
    render(clock.starts[j]+clock.durations[j]*(j===steps.length-1?1:.999999));
  }
  function seekProgress(p) {pause();render(clamp(p)*clock.total);}
  if (!movie) {
    play.onclick=toggle;
    $("#prev").onclick=()=>goToStep(state.index-1);
    $("#next").onclick=()=>goToStep(state.index+1);
    seek.oninput=()=>seekProgress(seek.value/10000);
    addEventListener("keydown",e=>{
      if (e.target.closest("button,input,select,textarea") || e.repeat) return;
      if (e.code==="Space") {e.preventDefault();toggle();}
      if (e.code==="ArrowLeft") goToStep(state.index-1);
      if (e.code==="ArrowRight") goToStep(state.index+1);
    });
  }
  addEventListener("resize",()=>render(state.seconds));
  render(0);
  window.__ALGO_PLAYER__={
    totalSteps:()=>steps.length, currentStep:()=>state.index, pause, goToStep, seekProgress,
    totalDuration:()=>clock.total, stepDurations:()=>clock.durations.slice(), getTrace:()=>TRACE,
    getState:()=>({stepIndex:state.index,stepTitle:state.step.title,progress:state.progress,
                   ready:true,playing,variant:variant?.title})
  };
}
