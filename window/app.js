"use strict";
/* What the window shows. All of it comes from desk.py, which also keeps it. Here is only what's open and which file the
   panel is about. The page never knows where files are: it calls them by their number. */

/* ---------- small helpers ---------- */
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => "&#" + c.charCodeAt() + ";");
const ico = n => `<svg class="i" aria-hidden="true"><use href="#${n}"/></svg>`;
const num = n => n.toLocaleString("en-US");
const many = (n, one, more) => `${num(n)} ${n === 1 ? one : more || one + "s"}`;
const files = n => many(n, "file");
const sum = (l, f) => { let a = 0; for (const x of l) a += f(x); return a; };
const gb = b => {
  const v = b / 1e6;
  return v >= 999500 ? (v / 1e6).toFixed(1) + " TB" : v >= 99950 ? Math.round(v / 1e3) + " GB" : v >= 950 ? (v / 1e3).toFixed(1) + " GB"
    : v >= 9.95 ? Math.round(v) + " MB" : v > 0 ? Math.max(.1, v).toFixed(1).replace(".0", "") + " MB" : "0 MB";
};
const len = s => (s = Math.round(s), (s >= 3600 ? Math.floor(s / 3600) + ":" + String(Math.floor(s / 60) % 60).padStart(2, "0") : Math.floor(s / 60)) + ":" + String(s % 60).padStart(2, "0"));
const hours = s => s < 45 ? "less than a minute" : s < 90 ? "about a minute" : s < 3300 ? `about ${Math.round(s / 60)} minutes` : s < 5400 ? "about an hour" : s < 172800 ? `about ${(s < 36000 ? Math.round(s / 1800) / 2 : Math.round(s / 3600)).toString().replace(".5", "½")} hours` : `about ${Math.round(s / 86400)} days`;
/* a stretch of time in words: 31 min, 2 h 10 min */
const span = s => s < 90 ? `${Math.round(s)} s` : s < 3570 ? `${Math.round(s / 60)} min` : `${Math.floor(Math.round(s / 60) / 60)} h${Math.round(s / 60) % 60 ? ` ${Math.round(s / 60) % 60} min` : ""}`;
const sec = s => s < 60 ? `${+s.toFixed(s < 10 ? 1 : 0)} second${s === 1 ? "" : "s"}` : s < 3600 ? `${+(s / 60).toFixed(1)} minute${s === 60 ? "" : "s"}` : `${+(s / 3600).toFixed(1)} hour${s === 3600 ? "" : "s"}`;
const why = r => r ? (r[0].toUpperCase() + r.slice(1)).replace(/'/g, "’") : "";
const day = d => d ? new Date(d * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" }) : "";
const hour = d => d ? new Date(d * 1000).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", timeZone: "UTC" }) : "";
const drawn = new Map();
/* draws a piece again only when it changed, and leaves the keyboard where it was */
const put = (id, html) => { if (drawn.get(id) === html) return; drawn.set(id, html); $(id).innerHTML = html; };
const ask = (name, args = {}) => fetch("ask/" + name, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(args) }).then(r => r.ok || r.status === 500 ? r.json() : {}).catch(() => ({}));

/* ---------- what can be made ---------- */
const VIDEO = ["small", "slides", "photos", "page", "full"], PHOTO = ["each", "album", "movie"];
const OUT = {
  small: ["Smaller 360 video", "video"], slides: ["Slideshow video", "clock"], photos: ["360 photos", "photo"], page: ["Web page", "page"], full: ["Full-quality 360 video", "round"],
  each: ["A 360 photo from each", "photo"], album: ["One web page with all of them", "page"], movie: ["One slideshow video of all", "clock"]
};
const SHORT = { small: "Smaller video", slides: "Slideshow", photos: "360 photos", page: "Web page", full: "Full-quality video", each: "360 photo", album: "On the web page", movie: "In the slideshow" };
const EVERY = [.5, 1, 2, 3, 5, 10, 15, 30, 60, 120, 300, 600], WIDTH = [[0, "Full"], [5760, "5.7K"], [3840, "4K"], [2880, "Half of 5.7K"]];
const KIND = { timeshift: "TimeShift", timelapse: "Timelapse", starlapse: "Starlapse" };

/* ---------- what there is ---------- */
let S = null, UP = 0, FILES = [], BY = new Map();
/* sel: the picked files. pin: where a stretch picked with Shift begins. box: the same for ticks. sort: the column, and 1 for up */
const L = { sel: new Set(), pin: null, box: null, sort: ["t", 1], shift: false, shut: new Set(), pop: null, from: null, sheet: null, count: 0 };
const lapse = f => !!KIND[f.clip], plan = () => S.phase === "plan";
const on = () => FILES.filter(f => f.on && !f.why);
const picked = () => FILES.filter(f => L.sel.has(f.id));
const cur = () => L.sel.size === 1 ? picked()[0] || null : null;
/* the picked files when all of them have the same choice of their own. mixed: some do, or not the same one */
const usable = () => picked().filter(f => !f.why);
const owned = (l = usable()) => l.length > 0 && l.every(f => f.own && JSON.stringify(f.own) === JSON.stringify(l[0].own));
const mixed = l => l.some(f => f.own) && !owned(l);
const choice = () => owned() ? usable()[0].own : S.choice;
const theirs = () => owned() ? usable().map(f => f.id) : null;
/* the outputs a file gets with a choice */
const outs = f => { const c = f.own || S.choice; return f.kind === "photo" ? c.photo : f.made_here ? ["page"] : c.video.filter(k => k !== "full" || f.raw); };

/* ---------- drawing ---------- */
let due = 0, held = false;
const draw = () => { due ||= requestAnimationFrame(() => { due = 0; if (S && !held) show(); }); };
for (const t of ["pointerdown", "keydown"]) addEventListener(t, () => { held = true; }, true);
const loose = () => setTimeout(() => { if (held) { held = false; draw(); } }, 0);
for (const t of ["pointerup", "pointercancel", "keyup", "blur"]) addEventListener(t, loose, true);
addEventListener("pointermove", e => { if (held && !e.buttons) loose(); }, true);

function show() {
  const act = document.activeElement?.id, view = S.phase === "hello" || S.phase === "read" && !FILES.length ? S.phase : "app";
  for (const v of ["hello", "read", "app"]) $(v).hidden = v !== view;
  $("here").textContent = S.computer;
  if (view === "hello") hello();
  if (view === "read") {
    const r = S.reading || { n: 0, of: 0 };
    $("r-n").textContent = r.n ? `Looking at ${num(r.n)} of ${files(r.of)}` : r.of ? `Found ${files(r.of)} so far` : "Looking for videos and photos";
    $("r-p").style.width = r.n ? 100 * r.n / r.of + "%" : ""; $("r-p").parentElement.classList.toggle("wait", !r.n);
  }
  if (view === "app") {
    const r = S.reading;
    $("add").disabled = $("clear").disabled = !plan() || !!r;
    put("adding", r ? `${r.n ? `Looking at ${num(r.n)} of ${files(r.of)}` : r.of ? `Found ${files(r.of)} so far` : "Looking for videos and photos"} <button class="lnk" id="r-stop">Cancel</button>` : "");
    band(); where(); list(); side();
  }
  put("m-bin", `Move originals to the ${S.trash}…`);
  if (act && document.activeElement?.id !== act) $(act)?.focus({ preventScroll: true });
}

const note = (html, calm) => `<div class="only ${calm ? "calm" : ""}">${ico(calm || "warn")}<div>${html}</div></div>`;
const btn = (id, t, x = "") => `<button class="b ${x}" id="${id}">${t}</button>`;
const main = (id, t, off) => `<span class="main"><button class="b go big" id="${id}" ${off ? "disabled" : ""}>${t}</button></span>`;

function hello() {
  put("h-card", S.cards.length ? S.cards.map((c, j) => `<button class="b big" data-card="${j}" id="card-${j}">${ico("card")}Add everything from “${esc(c)}”</button>`).join(" ") : "");
  put("h-note", (S.kit.why ? note(`<b>${esc(S.kit.why)}</b> ${esc(S.kit.what)}`) : "") + (S.said ? note(esc(S.said), "clock") : ""));
}

/* The cards beside it go on by themselves, slowly: when the line in the button of the one that's shown is full (style.css).
   Turning them by hand stops that, and so does the button for it. Someone who asked for less motion starts them, if at all. */
const TURN = { at: 0, held: matchMedia("(prefers-reduced-motion:reduce)").matches, n: 0 };
const SLIDES = [...document.querySelectorAll(".slide")];
function turn() {
  SLIDES.forEach((s, j) => { s.classList.toggle("on", j === TURN.at); $("b-" + j).setAttribute("aria-current", j === TURN.at); });
  $("bro").classList.toggle("held", TURN.held);
  $("slides").setAttribute("aria-live", TURN.held ? "polite" : "off");
  const t = TURN.held ? "Play the cards" : "Stop the cards", b = $("b-hold");
  b.setAttribute("aria-label", t); b.title = t; put("b-hold", ico(TURN.held ? "play" : "hold"));
}
async function card(to, byHand) {
  const at = (to + SLIDES.length) % SLIDES.length, same = at === TURN.at, n = ++TURN.n;
  TURN.at = at; if (byHand) TURN.held = true;
  if (same) return turn();
  const i = SLIDES[at].firstElementChild;             // loaded anew, so that its drawing begins at the beginning
  i.src = i.getAttribute("src").split("?")[0] + "?" + n;
  await Promise.race([i.decode().catch(() => 0), new Promise(r => setTimeout(r, 1000))]);
  if (n === TURN.n) turn();
}
$("cards").addEventListener("animationend", e => { if (e.animationName === "turn" && !TURN.held) card(TURN.at + 1); });
$("cards").addEventListener("keydown", e => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); card(TURN.at + d, true); } });
turn();

/* what couldn't be done, with the reason for each */
const bads = (l, t) => l.length ? note(`<b>${t}</b><ul class="bads">${l.map(f => `<li>${esc(f.name)}: ${esc(f.reason || f.why)}</li>`).join("")}</ul>`) : "";
function band() {
  const l = on(), t = S.totals, j = S.job;
  let h, a = "", w = "";
  if (S.phase === "run") {
    const f = BY.get(j.id), left = j.stopping ? "Stopping…" : j.left ? `${why(hours(j.left))} left` : "Working out how long it takes";
    h = `<div class="head"><b>${num(j.n)} of ${num(j.of)}</b><span>${j.of === 1 ? "file" : "files"} done</span><p>${left}${j.failed ? `. ${num(j.failed)} couldn’t be made, and the rest go on` : ""}</p></div>`;
    a = btn("stop", "Stop", "big") + `<span class="m">What’s done stays.</span>`;
    w = `<div class="work"><div class="prog all" role="progressbar" aria-label="All files" aria-valuenow="${Math.floor(100 * j.all)}"><i style="width:${(100 * j.all).toFixed(1)}%"></i></div>` +
      `<p><span><b>Now:</b> ${esc(j.name || (f ? f.name : ""))}</span><span class="m">${esc(j.step)}${j.part ? `, ${Math.floor(100 * j.part)}%` : ""}</span></p><div class="prog ${j.part ? "" : "wait"}" role="progressbar" aria-label="This file" aria-valuenow="${Math.floor(100 * j.part)}"><i style="${j.part ? `width:${(100 * j.part).toFixed(1)}%` : ""}"></i></div></div>`;
  } else if (S.phase === "done") {
    const d = S.done, bad = FILES.filter(f => f.state === "failed");
    h = `<div class="head"><b>${num(d.made)}</b><span>${d.made === 1 ? "file" : "files"} done</span><p>${d.stopped ? esc(why(d.stopped)) + " " : ""}${d.left ? `${files(d.left)} ${d.left === 1 ? "is" : "are"} still waiting.` : bad.length ? `${files(bad.length)} couldn’t be made.` : "Everything on the list is ready."} ${d.made ? `It takes up ${gb(d.bytes)}, and the originals ${gb(d.from)}.` : ""}</p></div>`;
    a = d.left ? main("goon", `Carry on with ${d.left === 1 ? "the other one" : `the other ${num(d.left)}`}`) + btn("again", "Done") : main("again", "Done") + (bad.length ? btn("retry", bad.length === 1 ? "Try that one again" : "Try those again") : "");
    w = d.all.length ? `<div class="work got">${d.all.map((o, k) => `<div><b>${esc(o.name)}</b><button class="b" data-open="all:${k}" id="all-${k}">Open</button><small>${esc(o.say)}, ${gb(o.size)}</small></div>`).join("")}</div>` : "";
    if (d.together) w += `<div class="work got"><div><b>The photos that are done can already be put together</b>${btn("early", "Make it with these")}<small>Or carry on first, and all of them are in it.</small></div></div>`;
    w += bads([...bad, ...d.bad], bad.length + d.bad.length === 1 ? "This one couldn’t be made" : `These ${num(bad.length + d.bad.length)} couldn’t be made`);
  } else {
    const none = !l.length ? "Nothing is ticked. Tick the files you want on the left." : !l.some(f => outs(f).length) ? "Choose what to make on the right." : "";
    h = none ? `<div class="head"><span>${none}</span></div>` : `<div class="head"><span>${l.length === 1 ? "This file becomes" : `These ${files(l.length)} become`}</span><b>about ${gb(t.after)}</b><p>They take up ${gb(t.bytes)} now.${t.short ? ` <span class="err">There’s only ${gb(t.free)} free where they’re saved.</span>` : ""}</p></div>`;
    a = none ? "" : main("go", `Make ${files(l.length)}`, S.reading) + `<span class="m">Takes ${hours(t.seconds)}, one after another. Your originals stay as they are.</span>`;
    const no = FILES.filter(f => f.why);
    w = (S.kit.why && FILES.some(f => f.raw) ? note(`<b>${esc(S.kit.why)}</b> ${esc(S.kit.what)}`) : "") + (no.length ? bads(no, `${files(no.length)} can’t be used`) : "") + (l.some(f => f.kind === "video" && outs(f).some(k => k === "slides") && (f.own || S.choice).slides.codec === "av1") ? note("<b>The slideshow videos will be AV1, which only modern computers can play.</b>") : "");
    if (!none) w += `<div class="scale">${["video", "photo"].map((k, n) => { const s = t[k], z = t[k + "_after"]; return s ? `<span style="flex:${Math.max(s, t.bytes / 10).toFixed(0)} 1 0"><i><u style="width:${Math.min(100, 100 * z / s).toFixed(1)}%;background:var(--k${n + 1})"></u></i>${k === "video" ? "Videos" : "Photos"}<s> ${gb(s)} → ${gb(z)}</s></span>` : ""; }).join("")}</div>`;
  }
  put("band", h + `<div class="acts">${a}</div>` + w);
}

function where() {
  const v = S.save, done = S.phase === "done" || S.phase === "run" && S.job.n;
  put("where", `${ico("folder")}<span>${done ? "Saved in" : "Saves to"} <b>${esc(v.say)}</b>${v.why ? ` <span class="m">${esc(v.why)}</span>` : ""}</span>` + (plan() ? btn("place", "Change…") : done ? btn("finder", `Show in ${S.files_app}`) : ""));
}

/* ---------- the list ---------- */
const spanOf = f => f.kind === "photo" ? "" : lapse(f) ? `${span(f.real)} <small>${len(f.seconds)} to watch</small>` : len(f.seconds) + (f.parts.length ? `<small>${many(f.parts.length, "part")}, ${len(sum(f.parts, p => p[1] - p[0]))}</small>` : "");
const about = f => [f.what, f.size_words, f.gps ? "GPS" : "", f.sound === false && f.kind === "video" ? "no sound" : ""].filter(Boolean).join(", ");
function status(f) {
  const j = S.job, o = outs(f), what = o.length > 2 ? `${SHORT[o[0]]} and ${o.length - 1} more` : o.map((k, n) => n ? SHORT[k].toLowerCase().replace("360", "360") : SHORT[k]).join(", ");
  if (f.why) return ["bad", "Can’t be used", why(f.why)];
  if (f.state === "working") return ["now", `${esc(j?.step || "Working")}${j?.part ? `, ${Math.floor(100 * j.part)}%` : ""}`, "", j?.part || 0];
  if (f.state === "made") return ["good", what, f.got.length ? gb(sum(f.got, g => g.size)) : "Ready"];
  if (f.state === "failed") return ["bad", "Couldn’t be made", why(f.reason)];
  if (!f.on) return ["", "Left out", ""];
  return ["", what || "Nothing chosen", S.phase === "run" || S.phase === "done" ? "Waiting" : f.after ? `about ${gb(f.after)}${f.own ? ", its own choice" : ""}` : ""];
}
function row(f) {
  const [c, t, s, p] = status(f), tick = plan() && !f.why;
  return `<div class="nm"><input type="checkbox" id="t-${f.id}" data-tick="${f.id}" ${f.on && !f.why ? "checked" : ""} ${tick ? "" : "disabled"} aria-label="Make ${esc(f.name)}"><button id="f-${f.id}" data-file="${f.id}" aria-pressed="${L.sel.has(f.id)}"><b title="${esc(f.name)}">${esc(f.name)}</b><small>${lapse(f) ? `<span class="kind">${KIND[f.clip]}</span> ` : ""}${esc(about(f))}</small></button></div>` +
    `<div class="t2 ln">${day(f.taken)}<small>${hour(f.taken)}</small></div><div class="t3 ln">${spanOf(f)}</div><div class="t4 r">${gb(f.size)}</div><div class="st ${c}"><span title="${esc(s || t)}">${t}</span>${p !== undefined ? `<div class="prog"><i style="width:${(100 * p).toFixed(1)}%"></i></div>` : `<small title="${esc(s)}">${esc(s)}</small>`}</div>`;
}
/* sorted by one column, and what's the same there by name. Names go by their numbers: 9 comes before 10 */
const natural = new Intl.Collator("en", { numeric: true }).compare;
const RANK = { failed: 4, working: 3, made: 2, waiting: 1 };
const VAL = {
  t: f => f.taken || 0, l: f => f.kind === "photo" ? 0 : f.real || f.seconds, s: f => f.size,
  g: f => (f.why ? 4 : f.state === "waiting" && !f.on ? 0 : RANK[f.state] || 1) * 1e15 + (f.state === "made" ? sum(f.got, g => g.size) : f.after || 0)
};
function sorted(l) {
  const [key, dir] = L.sort, val = VAL[key];
  return [...l].sort((a, b) => (val ? (val(a) - val(b)) * dir || natural(a.name, b.name) : natural(a.name, b.name) * dir) || a.id - b.id);
}
const COLS = [["n", "Name", "nm"], ["t", "Taken", "t2"], ["l", "Length", "t3"], ["s", "Now", "t4 r"], ["g", "", ""]];
const ROWS = new Map();
let SHOWN = [];                                 // the rows from top to bottom: {key, kind} for a group, {key, f} for a file
function list() {
  const [by, dir] = L.sort;
  put("cols", COLS.map(([k, t, c]) => `<div class="${c}${k === by ? " by" : ""}"><button id="by-${k}" data-sort="${k}">${t || (plan() ? "You get" : "Result")}${k === by ? `<span aria-hidden="true"> ${dir > 0 ? "↑" : "↓"}</span><span class="sr">, sorted ${dir > 0 ? "up" : "down"}</span>` : ""}</button></div>`).join(""));
  const want = []; SHOWN = [];
  for (const [k, t] of [["video", "Videos"], ["photo", "Photos"]]) {
    const l = FILES.filter(f => f.kind === k); if (!l.length) continue;
    SHOWN.push({ key: "g" + k, kind: k });
    const gps = l.filter(f => f.gps).length, all = l.every(f => L.sel.has(f.id));
    const ok = l.filter(f => !f.why), n = ok.filter(f => f.on).length, shut = L.shut.has(k), done = l.filter(f => f.state === "made").length;
    want.push(["g" + k, `grp ${all ? "on" : ""}`, `<div class="nm"><input type="checkbox" id="g-${k}" data-all="${k}" ${n && n === ok.length ? "checked" : ""} ${n && n < ok.length ? `data-half` : ""} ${plan() ? "" : "disabled"} aria-label="All ${t.toLowerCase()}"><button class="tw ${shut ? "" : "open"}" data-fold="${k}" id="w-${k}" aria-label="${shut ? "Show" : "Hide"} the ${t.toLowerCase()}" aria-expanded="${!shut}">${ico("chev")}</button><b>${t}</b> <span class="m">${plan() ? n === l.length ? num(n) : `${num(n)} of ${num(l.length)} ticked` : `${num(done)} of ${num(l.length)} done`}${plan() && gps ? `, ${gps === l.length ? "all" : num(gps)} with GPS` : ""}</span></div><div class="t2"></div><div class="t3 ln">${k === "video" ? span(sum(ok, f => f.real || f.seconds)) : ""}</div><div class="t4 r">${gb(sum(l, f => f.size))}</div><div></div>`]);
    if (!shut) for (const f of sorted(l)) { SHOWN.push({ key: "f" + f.id, f }); want.push(["f" + f.id, `row1 ${L.sel.has(f.id) ? "on" : ""} ${f.on || f.why ? "" : "out"}`, row(f)]); }
  }
  const box = $("rows"), seen = new Set(); let at = box.firstChild;
  for (const [key, cls, html] of want) {
    let r = ROWS.get(key); seen.add(key);
    if (!r) { r = { el: document.createElement("div"), html: "", cls: "" }; r.el.dataset.key = key; ROWS.set(key, r); }
    if (r.cls !== cls) r.el.className = r.cls = cls;
    if (r.html !== html) { r.el.innerHTML = r.html = html; const h = r.el.querySelector("[data-half]"); if (h) h.indeterminate = true; }
    if (r.el !== at) box.insertBefore(r.el, at); else at = at.nextSibling;
  }
  for (const [key, r] of ROWS) if (!seen.has(key)) { r.el.remove(); ROWS.delete(key); }
}

/* ---------- picking files, as in other programs ---------- */
const under = r => r.f ? [r.f] : FILES.filter(f => f.kind === r.kind);
const from = key => SHOWN.findIndex(r => r.key === key);
const stretch = (a, b) => SHOWN.slice(Math.min(a, b), Math.max(a, b) + 1).filter(r => r.f || L.shut.has(r.kind)).flatMap(under);
/* a click takes only this one (once more: none), Cmd or Ctrl adds it or takes it out, Shift takes everything from the
   last click to here instead, and both together add that */
function choose(key, add, shift) {
  const at = from(key), start = from(L.pin); if (at < 0) return;
  if (SHOWN[at].f) $(key.replace("f", "f-")).focus({ preventScroll: true });       // Safari's engine doesn't do that by itself
  if (shift && start >= 0) { const l = stretch(start, at); if (!add) L.sel.clear(); for (const f of l.length ? l : under(SHOWN[at])) L.sel.add(f.id); return look(); }
  const l = under(SHOWN[at]), all = l.every(f => L.sel.has(f.id)); L.pin = key;
  if (add) for (const f of l) all ? L.sel.delete(f.id) : L.sel.add(f.id);
  else { const same = all && L.sel.size === l.length; L.sel.clear(); if (!same) for (const f of l) L.sel.add(f.id); }
  look();
}
const unpick = () => { L.sel.clear(); L.pin = null; look(); };

/* ---------- the panel ---------- */
const pick = (k, key, l, v) => `<select id="o-${k}-${key}" data-k="${k}" data-key="${key}">${(l.some(x => x[0] === v) ? l : [...l, [v, key === "every" ? sec(v) : v]].sort((a, b) => a[0] - b[0])).map(([a, t]) => `<option value="${a}" ${a === v ? "selected" : ""}>${t}</option>`).join("")}</select>`;
const nears = (k, c, l) => k === "album" && c.map && c.guess ? l.filter(f => f.near).length : 0;      // go on the map at an estimated place
const guess = (k, c, l) => { const n = l.filter(f => f.near).length; return k === "album" && c.map && n ? `<label class="ck"><input type="checkbox" id="o-album-guess" data-k="album" data-key="guess" ${c.guess ? "checked" : ""}>Estimate the place of ${n === 1 ? "one photo" : num(n) + " photos"} without GPS</label><p class="m">Worked out from the time between two places with GPS. Often about 100 meters off, sometimes a few hundred. The map marks them as estimated.</p>` : ""; };
const mapped = (k, c, l) => l.some(f => f.gps || k === "album" && f.near) ? `<label class="ck"><input type="checkbox" id="o-${k}-map" data-k="${k}" data-key="map" ${c.map ? "checked" : ""}>${k === "album" ? "Show on a map where they were taken" : "Show the way on a map"}</label>${guess(k, c, l)}` : "";
const every = (k, c) => `<label>${k === "photos" ? "A photo every" : "A view every"}${pick(k, "every", EVERY.map(n => [n, sec(n)]), c.every)}</label>`;
const size = (k, c) => `<label>Picture size${pick(k, "width", WIDTH, c.width)}</label>`;
const check = (k, key, c, t) => `<label class="ck"><input type="checkbox" id="o-${k}-${key}" data-k="${k}" data-key="${key}" ${c[key] ? "checked" : ""}>${t}</label>`;
const FPS = [[8, "8"], [12, "12"], [15, "15"], [24, "24"], [0, "All of them"]];
function knobs(k, c, l) {
  const lap = l.some(lapse), hint = lap ? `<p class="m">In timelapses this counts the time that really passed, not the playing time.</p>` : "";
  const more = `<div class="pair">${k === "full" ? "" : `<button class="lnk" data-more="${k}" id="more-${k}">More settings…</button>`}${PHOTO.includes(k) || k === "full" ? "" : `<button class="lnk" data-keep="${k}" id="keep-${k}">Save this choice…</button>`}</div>`;
  const x = k === "small" ? `<label>Frames a second${pick(k, "fps", FPS, c.fps)}</label>${lap ? `<label>In timelapses${pick(k, "lapse_all", [[0, "Same speed"], [1, "Every picture, slower"]], c.lapse_all)}</label>` : ""}${size(k, c)}`
    : k === "slides" ? every(k, c) + hint + `<label>Each stays up for${pick(k, "hold", [[1.5, "1.5 seconds"], [3, "3 seconds"], [5, "5 seconds"], [0, "Until the next"]], c.hold)}</label>` + size(k, c)
    : k === "photos" ? every(k, c) + hint + size(k, c)
    : k === "page" ? `<label>On the page${pick(k, "video", [[0, "Separate views"], [1, "The video"]], c.video)}</label>` + (c.video ? "" : every(k, c) + hint + size(k, c) + mapped(k, c, l))
    : k === "album" ? `<label>Title<input type="text" id="o-album-title" data-k="album" data-key="title" maxlength="80" value="${esc(c.title)}" placeholder="The day they were taken"></label>` + size(k, c) + mapped(k, c, l)
    : k === "movie" ? `<label>Each stays up for${pick(k, "hold", [[2, "2 seconds"], [4, "4 seconds"], [6, "6 seconds"], [10, "10 seconds"]], c.hold)}</label>` + size(k, c) : k === "each" ? size(k, c) : "";
  return x || k !== "full" ? `<div class="knobs">${x}${more}</div>` : "";
}
function says(k, c, l) {
  const g = l.filter(f => f.gps).length, near = nears(k, c, l), can = g || k === "album" && l.some(f => f.near), n = S.est[k]?.n || 0;
  const map = can && !c.map ? "Without a map" : near ? `${num(g + near)} of ${num(l.length)} ${g + near === 1 ? "goes" : "go"} on the map${g ? `, ${num(near)}` : ""} at an estimated place` : !g ? `No map, because there’s no GPS in ${l.length === 1 ? "it" : "them"}` : g === l.length ? `With a map of ${k === "album" ? "where they were taken" : "the way"}` : `${num(g)} of ${num(l.length)} ${g === 1 ? "has GPS and goes" : "have GPS and go"} on the map`;
  return k === "small" ? `The whole video${l.some(f => f.sound) && c.audio !== "none" ? " with its sound" : ""}, easy to play and send` : k === "slides" ? `One sharp view after another${n ? `, ${num(n)} in all` : ""}` : k === "photos" ? `Photos to look around in${n ? `, ${num(n)} in all` : ""}`
    : k === "page" ? `One file that opens in any browser. ${c.video ? "It plays the video" : map}` : k === "full" ? "Every frame, as sharp as it gets. Big files" : k === "each" ? "To look around in, on any device that shows 360 photos" : k === "album" ? `All the photos on one page. ${map}` : "One after another, with a chapter for each";
}
/* pages that will have a map say so in their name */
const title = (k, c, l) => ["page", "album"].includes(k) && !c.video && c.map && (l.some(f => f.gps) || nears(k, c, l)) ? k === "album" ? "One web page with a map" : "Web page with a map" : OUT[k][0];
function opt(k, l) {
  const c = choice(), is = c[l[0].kind].includes(k), e = S.est[k], locked = l[0].made_here;
  return `<div class="opt ${is || locked ? "on" : ""}"><label><input type="checkbox" data-out="${k}" id="u-${k}" ${is || locked ? "checked" : ""} ${locked ? "disabled" : ""}><b>${title(k, c[k], l)}</b><span>${e?.bytes ? "~" + gb(e.bytes) : ""}</span><small>${says(k, c[k], l)}</small></label>${is && !locked ? knobs(k, c[k], l) : ""}</div>`;
}
const fact = (i, t) => `<div>${ico(i)}<span>${t}</span></div>`;
function facts(f) {
  if (f.kind === "photo") return fact("photo", f.raw ? "Straight from the camera, so its two halves get joined first" : "Ready to look around in") + fact("pin", f.gps ? "Knows where it was taken" : f.near ? "No GPS, but its place can be estimated from the time" : "No GPS, so it can’t go on a map");
  return (lapse(f) ? fact("clock", `${span(f.real)} filmed, ${len(f.seconds)} to watch`) + fact("photo", `${num(f.pictures)} pictures, ${f.every[0] === f.every[1] ? `one every ${sec(f.every[0])}` : `${sec(f.every[0])} to ${sec(f.every[1])} apart`}`) : fact("clock", `${len(f.seconds)} long, ${f.fps} frames a second`)) +
    fact("sound", f.sound ? "With sound" : lapse(f) ? "No sound: the camera doesn’t record any for these" : "No sound") + fact("pin", f.gps ? "Knows where it was filmed" : "No GPS, so no map") + (f.raw ? fact("round", "Straight from the camera, so its two halves get joined first") : "");
}
const got = f => f.got.map((g, k) => `<div><b>${esc(g.say)}</b><button class="b" data-open="${f.id}:${k}" id="got-${f.id}-${k}">Open</button><small>${esc(g.name)}, ${gb(g.size)}</small></div>`).join("");

/* who goes on a map: said at the top, because the choice itself is further down */
function where360() {
  const l = on().filter(f => !f.made_here); if (!l.length) return "";
  const said = ["photo", "video"].map(k => { const x = l.filter(f => f.kind === k), g = x.filter(f => f.gps).length; return !g ? "" : x.length === 1 ? `the ${k}` : g === x.length ? `all ${many(g, k)}` : `${num(g)} of ${many(x.length, k)}`; }).filter(Boolean);
  const near = l.filter(f => f.near).length, rest = l.some(f => !f.gps && !f.near);
  if (near) said.length ? 0 : said.push("");
  return `<div class="onmap">${ico("pin")}<div>${said.length ? `<b>Can go on a map:</b> ${said[0] ? said.join(" and ") + (near ? " with GPS" : "") + "." : ""}${near ? ` ${said[0] ? num(near) + " more" : many(near, "photo")} at an estimated place.` : ""}${rest ? " The others have no GPS." : ""}` : "<b>No map this time:</b> none of these files has GPS."} <span class="pair">${said.length ? `<button class="lnk" id="tomap">Show the map choice</button>` : ""}<button class="lnk" id="gpshelp">${said.length ? "Get more on the map" : "How to get a map"}</button></span></div></div>`;
}
/* the choice itself, chosen if it isn't yet */
async function toMap() {
  const l = on(), k = l.some(f => f.kind === "photo" && (f.gps || f.near)) ? "album" : "page", kind = k === "album" ? "photo" : "video";
  if (!S.choice[kind].includes(k)) await run("out", { ids: null, k, on: true });
  if (k === "page" && S.choice.page.video) await run("set", { ids: null, k, key: "video", v: 0 });
  for (let n = 0; n < 20 && !$(`o-${k}-map`); n++) await new Promise(r => setTimeout(r, 50));
  const e = $(`o-${k}-map`); if (!e) return;
  e.closest(".opt").scrollIntoView({ block: "center" }); e.focus({ preventScroll: true });
}
function side() {
  const p = picked(), f = cur(), some = p.length > 1, l = p.length ? p : on().filter(x => !x.own), use = l.filter(y => !y.why), vid = use.filter(x => x.kind === "video"), pho = use.filter(x => x.kind === "photo"), x = p.length ? `<button class="b sq" id="close" aria-label="Back to all files" title="Back to all files">${ico("x")}</button>` : "";
  const v = p.filter(y => y.kind === "video").length, both = some && v && v < p.length, head = some ? `<header><div><h2>${v === p.length ? many(v, "video") : v ? files(p.length) : many(p.length, "photo")} selected</h2><p class="m">${both ? `${many(v, "video")} and ${many(p.length - v, "photo")}, ` : ""}${gb(sum(p, y => y.size))}</p></div>${x}</header>` : "";
  if (!plan()) {
    const j = S.job, run = S.phase === "run", now = f || !some && run && BY.get(j.id) || null;
    put("s-head", head || (now ? `<header><div><h2>${esc(now.name)}</h2><p class="m">${esc(about(now))}</p></div>${x}</header>` : `<h2>What was made</h2>`));
    if (some) {
      const made = p.filter(y => y.got.length), bad = p.filter(y => y.why || y.state === "failed").length, wait = p.length - made.length - bad;
      return put("s-body", `<p class="m">${[made.length ? `${num(made.length)} done` : "", bad ? `${num(bad)} couldn’t be made` : "", wait ? `${num(wait)} not made yet` : ""].filter(Boolean).join(", ")}</p>${made.length ? `<div class="got">${made.slice(0, 40).map(got).join("")}</div>` : ""}${made.length > 40 ? `<p class="m">And ${num(made.length - 40)} more.</p>` : ""}`);
    }
    const steps = run && now && now.id === j.id ? `<ul class="steps">${j.steps.map((s, k) => `<li class="${k < j.at ? "ok" : k === j.at ? "now" : ""}">${ico(k < j.at ? "ok" : "dot")}${esc(s)}</li>`).join("")}</ul>` : "";
    put("s-body", now ? (now.state === "failed" ? note(`<b>Couldn’t be made.</b> ${esc(why(now.reason))}`) : "") + steps + (now.got.length ? `<div class="got">${got(now)}</div>` : steps ? "" : `<p class="m">${now.state === "waiting" ? "Waiting for its turn." : ""}</p>`) + (now.notes?.length ? `<p class="m">${now.notes.map(esc).join("<br>")}</p>` : "") : `<p class="m">Click a file in the list to open what was made from it.</p>`);
    return;
  }
  const mix = mixed(use), full = use.length && use.every(y => y.on), none = !use.some(y => y.on), only = full && !FILES.some(y => y.on && !y.why && !L.sel.has(y.id));
  const own = p.length && use.length ? `<div><label class="ck ${mix ? "tall" : ""}"><input type="checkbox" id="own" ${owned(use) ? "checked" : ""}><span>Choose separately for ${f ? "this file" : "these files"}${mix ? "<small>They have different choices now. Tick this to give them all the same one.</small>" : ""}</span></label></div>` : "";
  const acts = some && use.length ? `<div class="picks">${only ? "" : btn("only", `Make only these ${num(use.length)}`)}${full ? btn("untick", "Leave these out") : btn("tickem", none ? "Make these too" : "Tick all of these")}</div>` : "";
  put("s-head", head || (f ? `<header><div><h2>${esc(f.name)}</h2><p class="m">${esc(about(f))}</p></div>${x}</header>` : `<h2>What to make</h2><p class="m">${l.length ? `For ${on().some(y => y.own) ? "all the others" : l.length === 1 ? "the ticked file" : `all ${files(l.length)}`}. You can tick more than one.` : ""}</p>`));
  const set = (t, ks, l) => l.length ? `<fieldset><legend>${t}</legend>${ks.map(k => opt(k, l)).join("")}</fieldset>` : "", all = owned(use) ? "" : ", for all files";
  put("s-body", (f ? f.why ? note(`<b>Can’t be used.</b> ${esc(why(f.why))}`) : `<div class="facts">${facts(f)}</div>${f.kind === "video" && !f.made_here ? `<p><button class="b" id="parts">${ico("cut")}${f.parts.length ? `Change the ${many(f.parts.length, "part")}…` : "Use only part…"}</button></p>` : ""}${own}`
    : some ? use.length ? acts + own : note("<b>None of these can be used.</b> Click one to see why.") : where360()) +
    (p.length && (!use.length || mix) ? "" : set(f ? "What to make" + all : "From each video" + (some ? all : ""), use[0]?.made_here && vid.every(y => y.made_here) ? ["page"] : VIDEO.filter(k => k !== "full" || vid.some(v => v.raw)), vid) + set(f ? "What to make" + all : "From the photos" + (some ? all : ""), PHOTO, pho) +
      `<div class="pair"><button class="lnk" id="saved">Saved choices…</button>${use.some(y => y.raw) ? `<button class="lnk" id="join">Joining the two lenses…</button>` : ""}</div>`));
}

/* ---------- windows on top ---------- */
function pop(id, b) {
  for (const p of ["menu", "amenu"]) $(p).hidden = p !== id;
  $("mbtn").setAttribute("aria-expanded", id === "menu"); L.pop = id;
  if (!id) return;
  if (id === "amenu") { const r = $(b).getBoundingClientRect(); $(id).style.top = r.bottom + 6 + "px"; $(id).style.insetInlineStart = r.left + "px"; }
  $(id).querySelector("button").focus();
}
function toast(t) { clearTimeout(L.tt); put("toast", t ? `<span>${esc(t)}</span>` : ""); if (t) L.tt = setTimeout(() => put("toast", ""), 7000); }
async function run(name, args) { const a = await ask(name, args); if (a.said) toast(a.said); return a; }
function sheet(html, name) {
  L.from ||= document.activeElement?.id; pop(null); L.sheet = name || null;
  $("veil").innerHTML = `<div class="sheet" role="dialog" aria-modal="true" aria-labelledby="sh" tabindex="-1">${html}</div>`; $("veil").hidden = false;
  ($("veil").querySelector("[data-first]") || $("veil").firstChild).focus({ preventScroll: true });
}
function shut() { if ($("veil").hidden) return; $("veil").hidden = true; $("veil").innerHTML = ""; L.sheet = null; if (L.from) $(L.from)?.focus({ preventScroll: true }); L.from = null; }
const end = b => `<div class="end">${b}</div>`, no = t => btn("no", t), go = (id, t) => `<button class="b go" id="${id}">${t}</button>`;

function placeSheet() {
  const v = S.save;
  sheet(`<h2 id="sh">Where should everything be saved?</h2><fieldset class="opts"><legend class="sr">Where</legend>
<div class="opt ${v.mode === "folder" ? "on" : ""}"><label><input type="radio" name="where" value="folder" ${v.mode === "folder" ? "checked" : ""}><b>In one folder</b><span></span><small>${esc(v.folder_say)}</small></label></div>
<div class="opt ${v.mode === "next" ? "on" : ""}"><label><input type="radio" name="where" value="next" ${v.mode === "next" ? "checked" : ""} ${v.next_ok ? "" : "disabled"}><b>Next to each original</b><span></span><small>${v.next_ok ? "In the same folder as the file it’s made from" : esc(v.next_why)}</small></label></div></fieldset>
<p class="m">Nothing is ever written over. If a name is taken, the new file gets a number.</p>${end(btn("folder", "Choose another folder…") + go("no", "Done"))}`, "place");
}

const row2 = (t, x, s) => `<label>${t}${s ? `<small>${s}</small>` : ""}</label>${x}`;
const JPG = [[75, "Small files"], [80, "Standard"], [90, "High"], [95, "Highest"]];
function moreSheet(k) {
  const c = choice()[k], which = row2("Which picture", pick(k, "pick", [["sharpest", "The sharpest one nearby"], ["nearest", "The one exactly on time"]], c.pick)), skip = check(k, "skip", c, "Leave out repeats while the camera stands still");
  const q = row2("Picture quality", pick(k, k === "small" ? "qp" : "crf", k === "small" ? [[38, "Smallest files"], [32, "Standard"], [28, "High"], [24, "Highest"]] : [[36, "Smallest files"], [32, "Standard"], [28, "High"], [24, "Highest"]], c[k === "small" ? "qp" : "crf"]));
  const snd = t => row2("Sound", pick(k, "audio", [["copy", "Keep it"], ["speech", "Voices only, smaller"], ["none", "No sound"]], c.audio), t);
  sheet(`<h2 id="sh">${OUT[k][0]}: more settings</h2><div class="pref">${k === "small" ? snd("Timelapses usually have none") + q + row2("A mark to jump to, every", pick(k, "chapter", [[1, "1 second"], [2, "2 seconds"], [3, "3 seconds"], [5, "5 seconds"]], c.chapter), "On the sharpest frame, in playing time") + row2("Leave out blurry frames", pick(k, "cut", [[0, "Keep them all"], [10, "The worst 10%"], [20, "The worst 20%"], [35, "The worst 35%"]], c.cut))
    : k === "slides" ? which + q + row2("Kind of file", pick(k, "codec", [["hevc", "HEVC, plays almost anywhere"], ["h264", "H.264, plays everywhere"], ["av1", "AV1, for modern computers"]], c.codec)) + (c.hold ? "" : snd("Only when each view stays until the next"))
    : k === "photos" || k === "page" ? (k === "page" && c.video ? snd() : which + row2("Picture quality", pick(k, "quality", JPG, c.quality)))
    : k === "movie" ? "" : row2("Picture quality", pick(k, "quality", JPG, c.quality))}</div>${["slides", "photos", "page"].includes(k) && !c.video ? skip : ""}${k === "album" ? `<p class="m">When there are very many photos they get a little smaller, so the page still opens in every browser.</p>` : ""}${end(go("no", "Done"))}`, "more:" + k);
}
const keepSheet = k => sheet(`<h2 id="sh">Save this choice</h2><label for="mname">Give it a name, and it’s one click from now on.</label><input type="text" id="mname" maxlength="60" placeholder="Site walks" autocomplete="off" data-first>${end(no("Cancel") + `<button class="b go" id="keepit" data-k="${k}">Save</button>`)}`);
const savedSheet = () => sheet(`<h2 id="sh">Saved choices</h2><div class="lines">${S.saved.map((m, j) => `<div>${ico(OUT[m.k]?.[1] || "round")}<b>${esc(m.name)}</b><span><button class="b" data-use="${j}" id="use-${j}">Use</button> <button class="b sq" data-drop="${j}" id="drop-${j}" aria-label="Delete ${esc(m.name)}" title="Delete">${ico("x")}</button></span><small>${esc(m.say)}</small></div>`).join("") || `<p class="m">Nothing saved yet.</p>`}</div>${end(go("no", "Done"))}`, "saved");

const JOIN = [["aistitch", "Best, takes longest"], ["dynamicstitch", "Good, for things that move"], ["optflow", "Quick"], ["template", "Quickest, seams may show"]];
const GUARD = [["auto", "Read it from the file"], ["none", "Nothing"], ["lens guard A (plastic)", "Lens guard A, plastic"], ["lens guard S (glass)", "Lens guard S, glass"], ["invisible dive case (air)", "Dive case, above water"], ["invisible dive case (water)", "Dive case, under water"]];
const LOOKS = [["exposure", "Exposure"], ["brightness", "Brightness"], ["contrast", "Contrast"], ["highlights", "Highlights"], ["shadows", "Shadows"], ["blackpoint", "Black point"], ["saturation", "Color strength"], ["vibrance", "Muted colors"], ["warmth", "Warmth"], ["tint", "Tint"], ["definition", "Clarity"]];
function joinSheet() {
  const j = S.joining, sel = (key, l) => `<select id="j-${key}" data-join="${key}">${l.map(([v, t]) => `<option value="${esc(v)}" ${v === j[key] ? "selected" : ""}>${t}</option>`).join("")}</select>`, box = (key, t, s) => `<label class="ck tall"><input type="checkbox" id="j-${key}" data-join="${key}" ${j[key] ? "checked" : ""}><span>${t}${s ? `<small>${s}</small>` : ""}</span></label>`;
  sheet(`<h2 id="sh">Joining the two lenses</h2><p>The camera films two round halves. They’re joined with Insta360’s own software before anything else is made.</p><div class="pref">${row2("How well", sel("stitch_type", JOIN))}${row2("On the camera", sel("accessory", GUARD))}</div>
<div>${box("stabilize", "Keep it steady and level")}${box("direction_lock", "Keep looking the same way", "Instead of turning with the camera")}${box("stitch_fusion", "Even out the brightness where the halves meet")}${box("denoise", "Remove grain")}${box("colorplus", "Livelier colors")}${S.joins_more ? box("deflicker", "Remove flicker from lamps") + box("defringe", "Remove purple edges") : ""}</div>
${S.joins_more ? `<details><summary>Adjust the picture</summary><div class="pref">${LOOKS.map(([k, t]) => row2(t, `<input type="range" id="j-${k}" data-join="${k}" min="${k === "definition" ? 0 : -100}" max="100" value="${j[k]}">`)).join("")}</div></details>` : ""}${end(btn("j-reset", "Set back") + go("no", "Done"))}`, "join");
}

/* only parts of a video: typed in playing time, and for a timelapse the time of day or how long it had been going is shown under it */
const clock = t => { const m = String(t).trim().match(/^(?:(?:(\d+):)?(\d+):)?(\d+(?:[.,]\d+)?)$/); return m ? (+m[1] || 0) * 3600 + (+m[2] || 0) * 60 + +m[3].replace(",", ".") : NaN; };
const tenth = s => { const r = Math.round(s * 10) / 10; return len(Math.floor(r)) + (r % 1 ? "." + Math.round(r % 1 * 10) : ""); };
let PARTS = [];
function partsSheet() {
  const f = cur(); if (!f) return;
  PARTS = f.parts.length ? f.parts.map(p => [tenth(p[0]), tenth(p[1]), p[2]]) : [["0:00", tenth(f.seconds), ""]];
  drawParts();
}
function drawParts() {
  const f = cur();
  sheet(`<h2 id="sh">Only parts of ${esc(f.name)}</h2><p class="m">It’s ${tenth(f.seconds)} long${lapse(f) ? ` to watch, and shows ${span(f.real)}` : ""}. Each part becomes its own file.</p><div id="pl">${PARTS.map((p, j) => `<div class="part"><input type="text" id="p-n-${j}" data-p="${j}:2" value="${esc(p[2])}" maxlength="60" placeholder="Name, if you like" aria-label="Name"><input type="text" id="p-a-${j}" data-p="${j}:0" value="${esc(p[0])}" aria-label="From"><span>to</span><input type="text" id="p-b-${j}" data-p="${j}:1" value="${esc(p[1])}" aria-label="To"><button class="b sq" data-cut="${j}" id="p-x-${j}" aria-label="Remove this part" title="Remove this part">${ico("x")}</button><small id="p-s-${j}"></small></div>`).join("")}</div><div class="pair">${btn("p-add", ico("plus") + "Add a part")}</div>${end((f.parts.length ? btn("p-all", "Use all of it") : no("Cancel")) + go("p-ok", "Use these parts"))}`, "parts");
  sayParts();
}
function sayParts() {
  const f = cur(), real = s => { const w = f.when; if (!w) return s; const k = Math.min(w.length - 1, Math.max(0, s / f.seconds * (w.length - 1))), i = Math.floor(k); return w[i] + (w[Math.min(i + 1, w.length - 1)] - w[i]) * (k - i); };
  let bad = false;
  PARTS.forEach((p, j) => {
    const a = clock(p[0]), b = clock(p[1]), e = $("p-s-" + j), err = isNaN(a) || isNaN(b) ? "Type times like 0:45 or 1:02:30." : b <= a ? "The end has to come after the start." : b > f.seconds + .06 ? `It’s only ${tenth(f.seconds)} long.` : "";
    e.className = err ? "err" : ""; bad ||= !!err;
    e.textContent = err || (lapse(f) ? `${span(real(b) - real(a))} of real time, from ${span(real(a))} to ${span(real(b))} after the start` : `${tenth(b - a)} long`);
  });
  $("p-ok").disabled = bad || !PARTS.length;
}

const HELP = () => [
  ["What goes in?", "Videos and photos straight from an Insta360 camera, timelapses and TimeShifts too, and finished 360 videos and photos from any camera. Add a whole camera card at once if you like."],
  ["What happens to the originals?", `Nothing. They’re only read. Everything new is saved in the folder shown above the list.`],
  ["How do my photos get on a map?", "The camera needs to know where it was. Keep the Insta360 app connected on your phone while you film, or use a GPS remote. Then choose Web page, or One web page for photos. Its map is on unless you turn it off. Photos without GPS that were taken between two places with GPS go on it at an estimated place, marked as estimated."],
  ["How do I pick several files?", `Click the first one, then hold Shift and click the last one to take everything between them. Hold ${S.computer === "Mac" ? "Command" : "Ctrl"} to add single files or take them out again. What you choose on the right is then for these. Click the top of a column to sort by it.`],
  ["What about timelapses and TimeShifts?", "They work like any other video. “A view every 30 seconds” means 30 seconds that really passed, and each picture goes on the map where it was really taken."],
  ["Why does it take long?", "Joining the two halves of a 360 video is a lot of work. Files are done one after another, so your computer stays usable. You can stop at any time and carry on later."],
  ["What if one file doesn’t work?", "The others go on. At the end you see which ones couldn’t be made, and why."],
  ["Which file should I send?", "The web page opens in any browser with nothing to install. The smaller 360 video needs a player that knows 360, such as VLC."]
];
const GPS = ["Keep the Insta360 app open and connected on your phone the whole time, and let it use your location. The camera gets the place from there.", "Or use Insta360’s GPS remote.", "If the connection drops, what you film after that has no place, until it’s connected again."];
const gpsSheet = () => sheet(`<h2 id="sh">How photos get on a map</h2><p>A photo or video goes on the map only when the camera knew where it was at that moment.</p><ul class="tips">${GPS.map(t => `<li>${t}</li>`).join("")}</ul><p class="m">Photos without GPS that were taken between two places with GPS can go on the map at an estimated place, if those two are at most 30 minutes and 1 kilometer apart. Add the videos and photos with GPS from the same day, so there’s more to go by. The estimate is only for the map: it isn’t written into your photos.</p>${end(go("no", "Got it"))}`);
const helpSheet = () => sheet(`<h2 id="sh">How it works</h2><div class="qa">${HELP().map(([q, a]) => `<div><h3>${q}</h3><p>${a}</p></div>`).join("")}</div>${end(btn("skill", "Teach an AI assistant…") + (S.can_guide ? btn("guide", "Full guide") : "") + go("no", "Got it"))}`);
const setSheet = () => sheet(`<h2 id="sh">Settings</h2><div class="pref">${row2("What does the work", `<select id="c-encoder" data-cfg="encoder"><option value="auto" ${S.cfg.encoder === "auto" ? "selected" : ""}>The graphics chip, fast</option><option value="cpu" ${S.cfg.encoder === "cpu" ? "selected" : ""}>The main processor, slow</option></select>`, S.chip)}</div>
<div><label class="ck tall"><input type="checkbox" id="c-awake" data-cfg="awake" ${S.cfg.awake ? "checked" : ""}><span>Keep the ${S.computer} awake while it works</span></label>${S.can_menu ? `<label class="ck tall"><input type="checkbox" id="c-menu" data-cfg="menu" ${S.cfg.menu ? "checked" : ""}><span>Show saved choices when I right-click a video</span></label>` : ""}</div><p class="m">Version ${esc(S.version)}</p>${end(go("no", "Done"))}`, "set");
async function binSheet() {
  const a = await ask("bin"), l = a.files || [];
  sheet(`<h2 id="sh">Move originals to the ${S.trash}</h2>${l.length ? `<p>These ${l.length === 1 ? "one has" : `${num(l.length)} have`} a checked result, but no result has everything that’s in its original. Moving ${l.length === 1 ? "it" : "them"} frees ${gb(sum(l, f => f.size))} once you empty the ${S.trash}. Until then you can put ${l.length === 1 ? "it" : "them"} back.</p><div class="lines" id="bl">${l.map(f => `<label class="ck"><input type="checkbox" value="${f.id}"><b>${esc(f.name)}</b><span>${gb(f.size)}</span></label>`).join("")}</div>` : `<p>There’s nothing to move. Only originals with a finished, checked result can go, and never ones on a camera or card.</p>`}${end(l.length ? no("Keep them") + `<button class="b go" id="binit" disabled>Move the ticked ones</button>` : go("no", "OK"))}`);
}
const stopSheet = close => sheet(`<h2 id="sh">${close ? "Stop and close?" : "Stop here?"}</h2><p>${S.job?.n > S.job?.failed ? `The ${files(S.job.n - S.job.failed)} already done stay.` : "Nothing is done yet."} The one it’s working on starts over next time.</p>${end(btn(close ? "leave" : "stopit", close ? "Stop and close" : "Stop") + `<button class="b go" id="no" data-first>Keep going</button>`)}`);

/* ---------- what's clicked and typed ---------- */
const adding = b => S.two_dialogs ? L.pop === "amenu" ? pop(null) : pop("amenu", b) : run("add", { what: "any" });
const set = (k, key, v) => run("set", { ids: theirs(), k, key, v });
const all = () => { if (S && !["hello", "read"].includes(S.phase) && $("veil").hidden) { for (const f of FILES) L.sel.add(f.id); look(); } };
const typing = () => document.activeElement?.matches("input[type=text]");
const CLICK = {
  first: () => adding("first"), add: () => adding("add"), "a-folder": () => (pop(null), run("add", { what: "folder" })), "a-files": () => (pop(null), run("add", { what: "files" })),
  mbtn: () => pop(L.pop === "menu" ? null : "menu"), "r-no": () => run("cancel"), "r-stop": () => run("cancel"), clear: () => { L.sel.clear(); run("clear"); },
  go: () => run("go"), goon: () => run("go"), retry: () => run("retry"), early: () => run("together"), again: () => { L.sel.clear(); run("again"); }, stop: () => stopSheet(), stopit: () => (shut(), run("stop")), leave: () => run("leave"),
  place: placeSheet, folder: () => run("place", { mode: "pick" }), finder: () => run("open", { what: "folder" }), close: unpick, parts: partsSheet, tomap: toMap, gpshelp: gpsSheet,
  only: () => tick(picked(), true, true), untick: () => tick(picked(), false), tickem: () => tick(picked(), true), "m-all": () => typing() ? document.activeElement.select() : all(),
  saved: savedSheet, join: joinSheet, "m-saved": savedSheet, "m-join": joinSheet, "m-list": () => (pop(null), run("joblist")), "h-list": () => run("joblist"), "m-bin": binSheet, "m-set": setSheet, "m-help": helpSheet, "h-help": helpSheet, guide: () => run("open", { what: "guide" }), skill: () => (shut(), run("skill")),
  "b-back": () => card(TURN.at - 1, true), "b-next": () => card(TURN.at + 1, true), "b-hold": () => { TURN.held = !TURN.held; turn(); }, "b-0": () => card(0, true), "b-1": () => card(1, true), "b-2": () => card(2, true), "b-3": () => card(3, true),
  no: shut, "j-reset": () => run("join", { reset: true }), "p-add": () => { PARTS.push(["0:00", tenth(cur().seconds), ""]); drawParts(); }, "p-all": () => { run("parts", { id: cur()?.id, parts: [] }); shut(); },
  "p-ok": () => { run("parts", { id: cur()?.id, parts: PARTS.map(p => [clock(p[0]), clock(p[1]), p[2].trim()]) }); shut(); },
  keepit: async e => { const a = await run("keep", { k: e.dataset.k, name: $("mname").value, ids: theirs() }); if (a.ok) shut(); },
  binit: () => { const ids = [...document.querySelectorAll("#bl :checked")].map(x => +x.value); shut(); run("binit", { ids }); }
};
const look = () => { run("look", { ids: [...L.sel] }); draw(); };
/* ticks: what gets made. only: and nothing else */
function tick(l, v, only) {
  l = l.filter(f => !f.why); const ids = l.map(f => f.id);
  if (only) for (const f of FILES) if (!f.why) f.on = false;
  for (const f of l) f.on = v;
  draw(); run("tick", { ids, on: v, only: !!only });
}
document.addEventListener("click", e => {
  const b = e.target.closest("button"), d = b?.dataset;
  if (L.pop && !e.target.closest(".pop") && !["mbtn", "add", "first"].includes(b?.id)) pop(null);
  if (e.target.id === "veil") return shut();
  if (e.target.matches("[data-tick]")) { L.shift = e.shiftKey; return; }          // "change" comes next, and does it
  const line = e.target.closest(".row1,.grp");
  if (line && !e.target.closest("input,[data-fold]")) return void (e.detail > 1 || choose(line.dataset.key, e.metaKey || e.ctrlKey, e.shiftKey));      // a double click counts once
  if (!b || b.disabled) return;
  if (CLICK[b.id]) return void CLICK[b.id](b);
  if (d.sort) { L.sort = L.sort[0] === d.sort ? [d.sort, -L.sort[1]] : [d.sort, "nt".includes(d.sort) ? 1 : -1]; draw(); }
  else if (d.fold) { L.shut.has(d.fold) ? L.shut.delete(d.fold) : L.shut.add(d.fold); draw(); }
  else if (d.card) run("add", { what: "card", n: +d.card });
  else if (d.more) moreSheet(d.more);
  else if (d.keep) keepSheet(d.keep);
  else if (d.open) run("open", { what: d.open });
  else if (d.use) { run("use", { n: +d.use, ids: theirs() }); shut(); }
  else if (d.drop) run("forget", { n: +d.drop });
  else if (d.cut) { PARTS.splice(+d.cut, 1); PARTS.length ? drawParts() : CLICK["p-all"](); }
});
document.addEventListener("change", e => {
  const t = e.target, d = t.dataset, v = t.type === "checkbox" ? t.checked : t.value;
  if (d.tick) {                                 // a box in the picked files ticks all of them, Shift ticks everything from the last box
    const f = BY.get(+d.tick), key = "f" + f.id, start = from(L.box), far = L.shift && start >= 0; L.shift = false;
    tick(far ? stretch(start, from(key)) : L.sel.size > 1 && L.sel.has(f.id) ? picked() : [f], v); L.box = key;
  }
  else if (d.all) tick(FILES.filter(f => f.kind === d.all), v);
  else if (d.out) run("out", { ids: theirs(), k: d.out, on: v });
  else if (d.k && d.key) set(d.k, d.key, t.tagName === "SELECT" && !isNaN(+v) ? +v : v);
  else if (d.join) run("join", { key: d.join, v: t.type === "range" ? +v : v });
  else if (d.cfg) run("cfg", { key: d.cfg, v });
  else if (t.id === "own") run("own", { ids: usable().map(f => f.id), on: v });
  else if (t.name === "where") run("place", { mode: v });
  else if (t.closest("#bl")) $("binit").disabled = !document.querySelector("#bl :checked");
});
document.addEventListener("input", e => { const p = e.target.dataset.p; if (p) { const [j, k] = p.split(":"); PARTS[j][k] = e.target.value; sayParts(); } });
document.addEventListener("contextmenu", e => { if (!e.target.closest("input[type=text]")) e.preventDefault(); });
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { if (!$("veil").hidden) shut(); else if (L.pop) pop(null); else if (L.sel.size) unpick(); return; }
  if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "a" && !typing()) { e.preventDefault(); all(); }
  if (e.key === " " && e.target.dataset?.file) { e.preventDefault(); choose("f" + e.target.dataset.file, true); }
  if (e.key === "Enter" && e.target.id === "mname") return void $("keepit").click();
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "o" && S && (S.phase === "hello" || plan())) { e.preventDefault(); adding(S.phase === "hello" ? "first" : "add"); }
  if (e.target.dataset?.file && !e.metaKey && !e.ctrlKey && !e.altKey) {
    const l = [...document.querySelectorAll("[data-file]")], at = l.indexOf(e.target), page = Math.max(1, Math.floor(($("list").clientHeight - 38) / 46) - 1);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, PageDown: at + page, PageUp: at - page, Home: 0, End: l.length - 1 }[e.key];
    if (to !== undefined) {
      e.preventDefault(); const n = l[Math.min(Math.max(to, 0), l.length - 1)], key = "f" + n.dataset.file;
      n.focus({ preventScroll: true }); n.closest(".row1").scrollIntoView({ block: "nearest" });
      if (!e.shiftKey) L.pin = key;               // a stretch picked with Shift starts where the keys were last without it
      else { if (from(L.pin) < 0) L.pin = "f" + e.target.dataset.file; choose(key, false, true); }
    }
  }
  if (e.key === "Tab" && !$("veil").hidden) {
    const l = [...$("veil").querySelectorAll("button:not(:disabled),input:not(:disabled),select,summary")], a = document.activeElement; if (!l.length) return;
    if (e.shiftKey ? a === l[0] || a === $("veil").firstChild : a === l.at(-1)) { e.preventDefault(); l.at(e.shiftKey ? -1 : 0).focus(); }
  }
});
/* files dropped on the window: the page only shows that they can land. The window itself (window.py) learns where they are */
for (const t of ["dragenter", "dragover", "dragleave", "drop"]) document.addEventListener(t, e => {
  e.preventDefault(); const out = t === "drop" || t === "dragleave" && !e.relatedTarget;
  document.body.classList.toggle("over", !out && !!S && ["hello", "plan"].includes(S.phase));
  if (t === "drop") run("dropped");
});

/* ---------- news from desk.py ---------- */
function take(a) {
  UP = a.v; S = a.state;
  if (a.whole) { FILES = a.files; BY = new Map(FILES.map(f => [f.id, f])); for (const id of L.sel) if (!BY.has(id)) L.sel.delete(id); if (S.phase === "read" || FILES.length > 60 && !L.count) { if (FILES.filter(f => f.kind === "photo").length > 60) L.shut.add("photo"); } L.count = FILES.length; }
  else for (const f of a.files) { const had = BY.get(f.id); if (had) Object.assign(had, f); }
  if (L.sheet && !$("veil").contains(document.activeElement?.matches("input[type=text]") ? document.activeElement : null)) again();
  if (S.said_now !== L.said) { if (S.said_now && L.said !== undefined || S.said_now && UP < 9) toast(S.said_now); L.said = S.said_now; }
  if (S.closing !== L.closing && L.closing !== undefined && S.job) stopSheet(true); L.closing = S.closing;
  if (S.told && S.told[0] !== L.told) { if (L.told !== undefined) { const n = S.told[1]; if (n === "add") { if (S.phase === "hello" || plan() && !S.reading) adding(S.phase === "hello" ? "first" : "add"); } else CLICK[n]?.(); } L.told = S.told[0]; }
  draw();
}
/* an open window on top shows what's new, too */
function again() {
  const [n, k] = L.sheet.split(":"), act = document.activeElement?.id, top = $("veil").firstChild?.scrollTop, open = $("veil").querySelector("details")?.open;
  if (n === "place") placeSheet(); else if (n === "more") moreSheet(k); else if (n === "saved") savedSheet(); else if (n === "join") joinSheet(); else if (n === "set") setSheet(); else return;
  $("veil").firstChild.scrollTop = top; if (open) $("veil").querySelector("details").open = true; if (act) $(act)?.focus({ preventScroll: true });
}
async function news() {
  for (let wait = 300; ;) {
    try { const r = await fetch("news?since=" + UP); if (!r.ok) throw r.status; take(await r.json()); wait = 300; }
    catch { await new Promise(r => setTimeout(r, wait)); wait = Math.min(5000, wait * 2); }
  }
}
news();
