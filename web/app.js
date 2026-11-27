// Parchi frontend. Plain JS, no build step. Talks to /api on the same origin (Amplify rewrites it to API Gateway).
const API = (window.PARCHI_API || "") + "/api";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const state = { result: null, lang: localStorage.getItem("parchi.lang") || "en", audioFor: null };

const rupee = (n) => "₹" + (n >= 100 ? Math.round(n).toLocaleString("en-IN") : n.toLocaleString("en-IN", { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }));
const packWords = (g) => { const m = /^\s*(\d+)\s*'?s\s*$/i.exec(g.pack || ""); return m ? `${m[1]} ${g.form === "capsule" ? "capsules" : "tablets"}` : g.pack; };
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.classList.add("on");
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("on"), 2600);
}

async function api(path, opts = {}) {
  const r = await fetch(API + path, { headers: { "content-type": "application/json" }, ...opts });
  const j = await r.json().catch(() => ({ error: "Bad response" }));
  if (!r.ok) throw new Error(j.error || "Request failed");
  return j;
}

// ---------- input ----------
$("#lang").value = state.lang;
$("#lang").addEventListener("change", async (e) => {
  state.lang = e.target.value; localStorage.setItem("parchi.lang", state.lang);
  if (state.result) {
    const t = await api("/translate", { method: "POST", body: JSON.stringify({ text: state.result.summary.en, lang: state.lang }) });
    state.result.summary.text = t.text; state.result.summary.lang = state.lang; state.audioFor = null;
    renderSummary();
  }
});

$$(".tab").forEach((b) => b.addEventListener("click", () => {
  $$(".tab").forEach((x) => x.classList.toggle("on", x === b));
  $$(".pane").forEach((p) => p.classList.toggle("on", p.dataset.pane === b.dataset.tab));
}));

const drop = $("#drop");
["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
drop.addEventListener("drop", (e) => e.dataTransfer.files[0] && handleFile(e.dataTransfer.files[0]));
$("#file").addEventListener("change", (e) => e.target.files[0] && handleFile(e.target.files[0]));
$$(".sample").forEach((b) => b.addEventListener("click", async () => {
  $("#results").classList.add("hidden");
  const blob = await (await fetch(b.dataset.src)).blob();
  handleFile(blob);
}));
$("#goTyped").addEventListener("click", () => {
  const text = $("#typed").value.trim();
  if (!text) return toast("Type at least one medicine");
  runTyped(text);
});

function shrink(file, max = 1800) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => {
      const s = Math.min(1, max / Math.max(img.width, img.height));
      const c = document.createElement("canvas");
      c.width = Math.round(img.width * s); c.height = Math.round(img.height * s);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      resolve(c.toDataURL("image/jpeg", 0.86));
    };
    img.onerror = reject;
    img.src = URL.createObjectURL(file);
  });
}

// ---------- pipeline UI ----------
function steps(show, img) {
  $("#pipeline").classList.toggle("hidden", !show);
  $("#pipeline").classList.remove("done");
  $(".preview").classList.toggle("hidden", !img);
  if (img) $("#previewImg").src = img;
  $$(".steps li").forEach((li) => { li.className = ""; $("em", li).textContent = ""; });
  $(".steps li[data-step=ocr]").classList.toggle("hidden", !img);
}
function step(name, cls, note) {
  const li = $(`.steps li[data-step=${name}]`); if (!li) return;
  li.className = cls; if (note != null) $("em", li).textContent = note;
}

async function handleFile(file) {
  $("#results").classList.add("hidden");
  let data;
  try { data = await shrink(file); } catch { return toast("Could not open that image"); }
  $("#results").classList.add("hidden");
  steps(true, data);
  $("#pipeline").scrollIntoView({ behavior: "smooth", block: "start" });
  step("ocr", "run");
  const t0 = performance.now();
  const timer = setInterval(() => {
    const s = (performance.now() - t0) / 1000;
    if (s > 1.4) { step("ocr", "ok"); step("ner", "run"); }
    if (s > 2.4) { step("ner", "ok"); step("match", "run"); }
  }, 150);
  try {
    const res = await api("/scan", { method: "POST", body: JSON.stringify({ image: data, lang: state.lang }) });
    clearInterval(timer);
    await finishSteps(res);
    show(res);
  } catch (e) {
    clearInterval(timer); steps(false); toast(e.message);
  }
}

async function runTyped(text) {
  $("#results").classList.add("hidden");
  steps(true, null);
  $("#pipeline").scrollIntoView({ behavior: "smooth", block: "start" });
  step("ner", "run");
  try {
    const res = await api("/parse", { method: "POST", body: JSON.stringify({ text, lang: state.lang }) });
    await finishSteps(res);
    show(res);
  } catch (e) { steps(false); toast(e.message); }
}

async function finishSteps(res) {
  const ms = res.source?.ms || {};
  if (ms.textract != null) step("ocr", "ok", `${ms.textract} ms · ${res.source.lines} lines`);
  step("ner", "ok", `${ms.comprehend_medical ?? "?"} ms · ${res.items.length} found`);
  step("match", "run"); await sleep(350);
  step("match", "ok", `${res.found}/${res.items.length} matched`);
  step("lang", "run"); await sleep(300);
  step("lang", "ok", res.summary.lang === "en" ? "English" : $("#lang").selectedOptions[0].text);
  $("#pipeline").classList.add("done");
}

// ---------- results ----------
const ICON = {
  morning: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4" fill="currentColor"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  afternoon: '<svg viewBox="0 0 24 24"><path d="M4 16a8 8 0 0 1 16 0" fill="none" stroke="currentColor" stroke-width="2"/><path d="M2 19h20" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
  night: '<svg viewBox="0 0 24 24"><path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z" fill="currentColor"/></svg>',
};

function show(res) {
  state.result = res; state.audioFor = null;
  $("#results").classList.remove("hidden");
  renderSave(); renderSummary(); renderItems();
  $("#ocrBox").classList.toggle("hidden", !res.source?.ocr_text);
  $("#ocrText").textContent = res.source?.ocr_text || "";
  if (res.id) history.replaceState(null, "", "?r=" + res.id);
  setTimeout(() => $("#saveCard").scrollIntoView({ behavior: "smooth", block: "start" }), 250);
}

function totals() {
  let brand = 0, gen = 0, n = 0;
  for (const it of state.result.items) if (it.compare) { brand += it.compare.brand; gen += it.compare.generic; n++; }
  return n ? { brand, gen, saved: brand - gen, pct: Math.round((100 * (brand - gen)) / brand), n } : null;
}

function renderSave() {
  const r = state.result, t = totals();
  const el = $("#saveCard");
  if (t && t.saved > 0) {
    el.innerHTML = `<div><div class="k">You could save</div><div class="big">${rupee(t.saved)}<small>${t.pct}% less</small></div>
      <p>Same salts and strength from Jan Aushadhi, on ${t.n} of ${r.items.length} medicines${r.items.some((i) => i.units_needed) ? " for the full course" : ""}.</p></div>
      <div class="bars"><div class="bar"><span>Branded</span><span class="t"><i data-w="100"></i></span><b>${rupee(t.brand)}</b></div>
      <div class="bar g"><span>Jan Aushadhi</span><span class="t"><i data-w="${Math.max(3, (100 * t.gen) / t.brand)}"></i></span><b>${rupee(t.gen)}</b></div></div>`;
  } else {
    el.innerHTML = `<div><div class="k">${r.found} of ${r.items.length} medicines on Jan Aushadhi</div><div class="big">${r.found ? "Generic found" : "No match"}</div>
      <p>${r.found ? "Add what you pay on any card below to see the saving." : "Try a clearer photo or type the names."}</p></div><div></div>`;
  }
  requestAnimationFrame(() => setTimeout(() => $$(".bar .t i", el).forEach((i) => (i.style.width = i.dataset.w + "%")), 60));
}

function renderSummary() {
  const s = state.result.summary;
  $("#summary").textContent = s.text;
  const voiced = ["en", "hi"].includes(s.lang);
  $("#voiceNote").textContent = voiced ? `Amazon Polly, Kajal voice, ${s.lang === "hi" ? "Hindi" : "Indian English"}` : "Voice is in Hindi and English. Text below is in your language.";
}

function renderItems() {
  $("#items").innerHTML = state.result.items.map((it, i) => {
    const g = it.generic;
    const salts = it.salts.map((s) => `${esc(s.name)} ${esc(s.strength || "")}`.trim()).join(" + ");
    const badge = g ? `<span class="badge ${g.match}">${g.match === "exact" ? "Exact match" : "Close match"}</span>` : `<span class="badge none">Not on list</span>`;
    const dose = it.when ? ["morning", "afternoon", "night"].map((k) => {
      const on = new RegExp(k === "night" ? "at night" : `in the ${k}`).test(it.when);
      return `<span class="chip ${on ? "" : "off"}">${ICON[k]}${k[0].toUpperCase() + k.slice(1)}</span>`;
    }).join("") + (/(before|after|with) food/.test(it.when) ? `<span class="chip">${it.when.match(/(before|after|with) food/)[0]}</span>` : "") + (it.days ? `<span class="chip">${it.days} days</span>` : "") : "";
    const gen = g ? `<div class="gen"><div class="lbl">Jan Aushadhi generic · code ${esc(g.code)}</div><div class="nm">${esc(g.name)}</div>
      <div class="pr"><b>${rupee(g.mrp)}</b><span>for ${esc(packWords(g))}</span>${g.per_unit ? `<span>${rupee(g.per_unit)} each</span>` : ""}</div></div>` : `<p class="warn">No Jan Aushadhi product with this salt and strength. Ask the Kendra pharmacist for the nearest option.</p>`;
    const cmp = g && g.per_unit ? `<div class="cmp"><label class="yp">You pay ₹<input type="number" min="0" step="0.5" data-i="${i}" class="paid" value="${it.brand_unit_price ?? ""}" placeholder="each"> per ${g.unit_kind === "unit" ? (it.form === "capsule" ? "capsule" : "tablet") : "pack"}</label>
      <span class="sv" id="sv${i}">${it.compare ? `Save ${rupee(it.compare.saved)} (${it.compare.pct}%)` : ""}</span></div>` : "";
    const alts = it.alternatives?.length ? `<details class="alts"><summary>${it.alternatives.length} other option${it.alternatives.length > 1 ? "s" : ""}</summary><ul>${it.alternatives.map((a) => `<li>${esc(a.name)}, ${rupee(a.mrp)} for ${esc(packWords(a))}</li>`).join("")}</ul></details>` : "";
    const low = it.confidence === "low" ? `<p class="warn">Low confidence read. Check the name on your parchi.</p>` : "";
    return `<article class="item card" style="animation-delay:${i * 70}ms"><div class="ih"><div><div class="bn">${esc(it.brand || it.salts[0]?.name)}</div><div class="sl">${salts}</div></div>${badge}</div>
      ${dose ? `<div class="sched">${dose}</div>` : ""}${gen}${cmp}${alts}${low}</article>`;
  }).join("");
  $$(".paid").forEach((inp) => inp.addEventListener("input", () => recompute(+inp.dataset.i, parseFloat(inp.value))));
}

function recompute(i, unit) {
  const it = state.result.items[i], g = it.generic;
  if (!g?.per_unit || !(unit > 0)) { delete it.compare; $("#sv" + i).textContent = ""; renderSave(); return; }
  const units = it.units_needed || g.units;
  const b = unit * units, j = g.per_unit * units;
  it.compare = { units, brand: b, generic: j, saved: b - j, pct: Math.round((100 * (b - j)) / b) };
  $("#sv" + i).textContent = b > j ? `Save ${rupee(b - j)} (${it.compare.pct}%)` : "Already cheaper";
  renderSave();
}

// ---------- voice ----------
$("#play").addEventListener("click", async () => {
  const a = $("#audio"), s = state.result.summary, btn = $("#play");
  if (!a.paused) { a.pause(); btn.classList.remove("on"); return; }
  const lang = ["en", "hi"].includes(s.lang) ? s.lang : "en";
  const text = lang === s.lang ? s.text : s.en;
  if (state.audioFor !== lang + text) {
    btn.classList.add("on");
    try {
      const r = await api("/speak", { method: "POST", body: JSON.stringify({ text, lang }) });
      a.src = r.audio; state.audioFor = lang + text;
    } catch (e) { btn.classList.remove("on"); return toast(e.message); }
  }
  a.play(); btn.classList.add("on");
  a.onended = () => btn.classList.remove("on");
});

$("#share").addEventListener("click", async () => {
  const id = state.result?.id; if (!id) return toast("Nothing to share yet");
  const url = location.origin + "/?r=" + id;
  const t = totals();
  const msg = `Parchi: ${state.result.found} of my medicines are on Jan Aushadhi${t && t.saved > 0 ? `, saving ${rupee(t.saved)} (${t.pct}%)` : ""}. ${url}`;
  if (navigator.share) { try { await navigator.share({ title: "Parchi", text: msg, url }); return; } catch {} }
  await navigator.clipboard?.writeText(msg).catch(() => {});
  toast("Link copied. Valid for 7 days.");
});

// ---------- kendras ----------
async function findKendras(q) {
  const ul = $("#kendras");
  ul.innerHTML = `<li class="mt">Looking up Kendras…</li>`;
  try {
    const r = await api("/kendras?" + new URLSearchParams(q));
    if (!r.kendras.length) { ul.innerHTML = `<li class="mt">No Kendra found near there. Try a nearby pincode.</li>`; return; }
    ul.innerHTML = r.kendras.map((k, i) => `<li style="animation-delay:${i * 60}ms">${k.km != null ? `<span class="km">${k.km} km</span>` : ""}
      <span class="ad">${esc(k.address)}</span><span class="mt">${esc(k.district)}, ${esc(k.state)} ${esc(k.pin || "")} · ${esc(k.code)}</span>
      <span class="ac"><a target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${k.lat},${k.lon}">Directions</a>${k.phone ? `<a href="tel:${esc(k.phone)}">Call</a>` : ""}</span></li>`).join("");
  } catch (e) { ul.innerHTML = `<li class="mt">${esc(e.message)}</li>`; }
}
$("#pinGo").addEventListener("click", () => {
  const pin = $("#pin").value.trim();
  if (!/^\d{6}$/.test(pin)) return toast("Enter a 6 digit pincode");
  localStorage.setItem("parchi.pin", pin);
  findKendras({ pin });
});
$("#pin").addEventListener("keydown", (e) => e.key === "Enter" && $("#pinGo").click());
$("#pin").value = localStorage.getItem("parchi.pin") || "";
$("#locGo").addEventListener("click", () => {
  if (!navigator.geolocation) return toast("Location not available");
  navigator.geolocation.getCurrentPosition((p) => findKendras({ lat: p.coords.latitude.toFixed(5), lon: p.coords.longitude.toFixed(5) }), () => toast("Allow location or use pincode"));
});

$("#again").addEventListener("click", () => {
  $("#results").classList.add("hidden"); $("#pipeline").classList.add("hidden");
  history.replaceState(null, "", "/"); window.scrollTo({ top: 0, behavior: "smooth" });
});

// shared link
const rid = new URLSearchParams(location.search).get("r");
if (rid) api("/r/" + encodeURIComponent(rid)).then(show).catch((e) => toast(e.message));
api("/health").then((h) => h.catalog && ($("#f-cat").textContent = h.catalog.toLocaleString("en-IN"))).catch(() => {});
