function formula(el, value) {
  el.replaceChildren();
  if (value == null) return;
  if (typeof value === "string") {el.textContent=value; return;}
  const {prefix="",num,den}=value;
  if (num==null || den==null) throw Error("公式需要 num 和 den");
  const fraction=document.createElement("span");
  fraction.className="fraction";
  for (const text of [num,den]) {
    const row=document.createElement("span");
    row.textContent=text; fraction.append(row);
  }
  el.append(prefix,fraction);
}
