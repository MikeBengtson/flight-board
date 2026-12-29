"use strict";
/* The live board as something to use: flights open where they are, and the recorder's bar slides in from below.
   A mouse brings the bar only at the very bottom edge, a finger with the small handle there. The owner asked for this.
   Everything works with a finger, a mouse, and the arrows and OK of a remote. The display itself has the same in board/watch.py. */
const watch = { timer: 0, day: 0, last: null, paired: false, order: [] }, BAR_MS = 8000, LEFT_MS = 1200, EDGE = 8, EDGE_MS = 200;
const bar = $("dvr"), sheet = $("sheet");
const dvr = new Dvr($("deck"), async body => {
  if (!watch.paired) return "Pair this phone first: open Admin.";
  const r = await fetch("api/admin/replay", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  if (!r) return "The board is not answering.";
  const found = await r.json();
  if (!r.ok) return found.problem || "That did not work.";
  await learn(true);
});

async function learn(whole) {   // what the recorder is doing, and the hours when somebody looks at them
  const day = whole || (bar.classList.contains("open") && Date.now() - watch.day > 15000);
  const r = await fetch(`api/dvr${day ? "?day=1" : ""}`, { cache: "no-store" });
  if (!r.ok) return;
  const s = await r.json();
  if (day) watch.day = Date.now();
  watch.paired = s.paired;
  dvr.show(s); cover();
  watch.wants = s.wants; watch.last = (s.events || [])[0]; watch.live = !s.now; drawWants();
  bar.classList.toggle("past", !!s.now);
  document.body.classList.toggle("taped", !!s.now || bar.classList.contains("open"));
}
(async function again() { try { await learn(); } catch (e) { /* tick() in board.js says that the board is silent */ } setTimeout(again, 1000); })();

function cover() {   // the bar takes the place of the panel in the picture, so that there are never two along the bottom
  const img = $("painted"), at = !img.hidden && foot && room(img);
  bar.style.minHeight = at ? `${Math.ceil(innerHeight - at.y - at.h * (1 - foot))}px` : "";
}
addEventListener("resize", cover);

function wake(ms = BAR_MS) {   // shows the whole bar. Without another touch it goes away again; during playback its first line stays
  const was = bar.classList.contains("open");
  bar.classList.add("open"); document.body.classList.add("taped");
  if (!was) learn(true).catch(() => {});
  clearTimeout(watch.timer);
  watch.timer = setTimeout(() => dvr.hold ? wake() : rest(), ms);
}
function rest() {
  clearTimeout(watch.timer);
  bar.classList.remove("open"); watch.list = null;
  if (!bar.classList.contains("past")) document.body.classList.remove("taped");
  if (bar.contains(document.activeElement)) document.activeElement.blur();
}
for (const what of ["pointerdown", "input", "focusin", "scroll"]) bar.addEventListener(what, () => wake(), true);
bar.addEventListener("pointermove", () => { if (bar.classList.contains("open")) wake(); });
bar.addEventListener("pointerleave", e => { if (e.pointerType === "mouse" && bar.classList.contains("open")) wake(LEFT_MS); });
// The mouse has to stay at the edge for a moment, so that one on its way out of the window doesn't open the bar.
const away = () => { clearTimeout(watch.edge); watch.edge = 0; };
addEventListener("mousemove", e => {
  document.body.classList.add("mouse");
  if (e.clientY < innerHeight - EDGE || sheet.open) away();
  else if (!watch.edge && !bar.classList.contains("open")) watch.edge = setTimeout(() => { away(); wake(); }, EDGE_MS);
});
document.documentElement.addEventListener("mouseleave", away);
$("dvr-tab").onclick = () => wake();
$("dvr-close").onclick = rest;

// ---- the display's view, its range, and the last emergency, for paired phones and computers
async function ask(what, body) {
  const r = await fetch(`api/admin/${what}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  const found = r && await r.json().catch(() => ({}));
  if (!r || !r.ok) { dvr.words = (found && found.problem) || "The board is not answering."; dvr.show(); wake(); setTimeout(() => { dvr.words = ""; }, 6000); }
  await learn(true).catch(() => {});
  return !!r && r.ok;
}
function drawWants() {
  const w = watch.wants, box = $("wants");
  box.hidden = !w;
  if (!w) return;
  const word = (list, k) => (list.find(([x]) => x === k) || [])[1] || "";
  const list = { view: w.views, range: w.ranges }[watch.list], now = { view: w.view, range: w.range }[watch.list];
  const key = JSON.stringify([w, watch.list, watch.last]);
  if (box.drawn === key) return;
  box.drawn = key;
  const had = box.contains(document.activeElement) ? [document.activeElement.dataset.want, document.activeElement.dataset.pick] : null;
  box.innerHTML = `<div><button data-want="view" aria-expanded="${watch.list === "view"}">View: ${safe(word(w.views, w.view))}</button>`
    + (w.ranges ? `<button data-want="range" aria-expanded="${watch.list === "range"}">Range: ${safe(word(w.ranges, w.range))}</button>` : "")
    + (w.follow ? `<button data-want="stop">Stop following ${safe(w.follow.name)}</button>` : "")
    + (watch.last ? `<button data-want="emergency">Last emergency</button>` : "") + "</div>"
    + (list ? `<div>${list.map(([k, words]) => `<button data-pick="${safe(k)}" aria-pressed="${k === now}">${safe(words)}</button>`).join("")}</div>` : "");
  if (had) (had[1] ? box.querySelector(`[data-pick="${CSS.escape(had[1])}"]`) || box.querySelector("button") : box.querySelector(`[data-want="${had[0]}"]`))?.focus({ preventScroll: true });
}
$("wants").onclick = e => {
  const b = e.target.closest("button"), w = watch.wants;
  if (!b || !w) return;
  const { want, pick } = b.dataset;
  if (pick) { ask("settings", { [watch.list === "view" ? "view" : w.range_key]: pick }); if (watch.list === "view") { watch.list = null; $("wants").querySelector("[data-want=view]").focus(); } }
  else if (want === "stop") ask("follow", { hex: null });
  else if (want === "emergency") watch.list = null, dvr.send({ event: watch.last.first, hex: watch.last.hex });
  else watch.list = watch.list === want ? null : want;
  drawWants();
};

// ---- one flight, opened in place
const safe = s => String(s ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
async function openFlight(hex) {
  const r = await fetch(`api/flight?hex=${encodeURIComponent(hex)}`, { cache: "no-store" }).catch(() => null);
  if (!r || !r.ok) { dvr.words = "Nothing is known about that aircraft."; wake(); dvr.show(); return; }
  sheet.hex = hex; sheet.drawn = "";
  drawSheet((await r.json()).flight);
  if (!sheet.open) { sheet.back = document.activeElement?.dataset?.flight; sheet.showModal(); history.pushState({ flight: hex }, ""); }
  sheet.scrollTop = 0;
  clearInterval(sheet.timer);
  sheet.timer = setInterval(async () => {
    const more = await fetch(`api/flight?hex=${encodeURIComponent(sheet.hex)}`, { cache: "no-store" }).then(x => x.ok ? x.json() : null, () => null);
    if (more && sheet.open && more.flight.hex === sheet.hex) drawSheet(more.flight);
  }, 1500);
}
function chase(t) {   // the button that follows this flight on the display
  const f = watch.wants && watch.wants.follow, may = t.follow || {}, key = (id, to, words) => `<button id="sheet-${id}" data-chase="${to}">${words}</button>`;
  if (f && f.hex === t.hex) return key("stop", "", "Stop following");
  return may.here ? key("here", "here", "Follow into my airspace") : may.airport ? key("airport", "airport", `Follow to ${safe(may.airport)}`) : may.away ? key("away", "away", `Follow it out of ${safe(may.away)}`) : "";
}
function drawSheet(t) {
  const rows = list => `<dl>${list.map(([k, v]) => `<div><dt>${safe(k)}</dt><dd>${safe(v)}</dd></div>`).join("")}</dl>`;
  const still = JSON.stringify({ ...t, live: 0, air: 0, lost: 0, web: 0 }) + watch.paired + JSON.stringify(watch.wants && watch.wants.follow);
  if (still !== sheet.drawn) {
    sheet.drawn = still;
    const place = a => `<div><b class="${a.home ? "home" : ""}">${safe(a.code)}</b>${safe(a.city)}</div>`, focus = document.activeElement?.id;
    const shot = t.photo ? `<img class="shot" src="api/photo.jpg?hex=${safe(t.hex)}" alt="${safe(t.registration || t.title)}"><small>Photo: ${t.photo_page ? `<a href="${safe(t.photo_page)}" target="_blank" rel="noopener noreferrer">${safe(t.photographer)}</a>` : safe(t.photographer)}, airport-data.com</small>`
      : t.picture ? `<img class="shot" src="${safe(t.picture)}" alt="">` : "";
    $("sheet-body").innerHTML = `${t.past ? `<p class="past">Recorded. Only what the radio heard then.</p>` : ""}${shot}<h2 id="sheet-name">${safe(t.title)}</h2><p>${safe([t.airline || (t.kind === "private" ? "Private flight" : ""), t.type].filter(Boolean).join(", "))}</p>
      ${t.ends ? `<div class="way">${place(t.ends.origin)}<i aria-label="to">→</i>${place(t.ends.destination)}</div>` : ""}<div id="sheet-live"></div>
      ${watch.paired ? `<div class="does">${chase(t)}${t.replay ? `<button id="sheet-replay">Replay this flight</button>` : ""}<a href="admin#flight=${safe(t.hex)}">Show on the display</a></div>` : ""}`
      + t.sections.map(s => `<h3>${safe(s.title)}</h3>${s.note ? `<small>${safe(s.note)}</small>` : ""}${s.text ? `<p>${safe(s.text)}</p>` : ""}${s.facts.length ? rows(s.facts) : ""}`).join("");
    if (focus && focus.startsWith("sheet-")) $(focus)?.focus({ preventScroll: true });
  }
  $("sheet-live").innerHTML = `${t.web ? `<small>${safe(t.web)}</small>` : ""}<div class="now">${t.live.map(([k, v]) => `<div><b>${safe(v)}</b>${safe(k)}</div>`).join("")}</div>${t.lost ? `<p><b>${safe(t.lost)}</b></p>` : ""}${t.air.length ? rows(t.air) : ""}`;
}
$("sheet-body").onclick = e => {
  if ("chase" in e.target.dataset) { const to = e.target.dataset.chase; return void ask("follow", to ? { hex: sheet.hex, to } : { hex: null }).then(ok => ok ? null : sheet.close()); }
  if (e.target.id === "sheet-replay") { const hex = sheet.hex; sheet.close(); dvr.send({ hex }); wake(); }
};
$("sheet-close").onclick = () => sheet.close();
sheet.onclick = e => { if (e.target === sheet) sheet.close(); };   // a tap beside it
sheet.onclose = () => {
  clearInterval(sheet.timer);
  if (history.state && history.state.flight) history.back();   // so that the phone's own Back also just closes it
  document.querySelector(`[data-flight="${CSS.escape(sheet.back || sheet.hex)}"]`)?.focus({ preventScroll: true });
};
addEventListener("popstate", () => { if (sheet.open) sheet.close(); });
if (history.state && history.state.flight) history.replaceState(null, "");

// ---- taps. The picture knows where its flights are; anywhere else puts the bar away
boardEl.addEventListener("click", e => { const el = e.target.closest("[data-flight]"); if (el) { e.stopPropagation(); openFlight(el.dataset.flight); } });
document.addEventListener("click", e => {
  if (e.target.closest("#dvr, #sheet, a, button, input")) return;
  const img = $("painted"), at = room(img), x = (e.clientX - at.x) / at.w, y = (e.clientY - at.y) / at.h;
  const hit = !img.hidden && touch.find(([, a, b, w, h]) => x >= a && x <= a + w && y >= b && y <= b + h);
  if (hit) return openFlight(hit[0]);
  if (bar.classList.contains("open")) rest();
});
// A button for each flight lies over the picture, for the remote and for screen readers. Fingers and the mouse go through to the picture.
function drawSpots() {
  const at = !$("painted").hidden && room($("painted")), first = new Map();
  for (const t of at ? touch : []) if (!first.has(t[0])) first.set(t[0], t);
  const old = new Map([...$("spots").children].map(b => [b.dataset.flight, b]));
  for (const [hex, b] of old) if (!first.has(hex)) b.remove();
  [...first.values()].forEach(([hex, x, y, w, h], i) => {
    let b = old.get(hex);
    if (!b) { b = $("spots").appendChild(document.createElement("button")); b.dataset.flight = hex; b.setAttribute("aria-label", `Flight ${i + 1}: details`); b.onclick = () => openFlight(hex); }
    b.dataset.n = i;
    b.style.cssText = `left:${at.x + x * at.w}px;top:${at.y + y * at.h}px;width:${w * at.w}px;height:${h * at.h}px`;
  });
}

// ---- keys: left and right within a row, up and down between the flights, the buttons, the hours and the slider
const seen = el => el.offsetParent !== null || el.closest("#spots");
const flights = () => ($("painted").hidden ? [...boardEl.querySelectorAll("[data-flight]")] : [...$("spots").children].sort((a, b) => a.dataset.n - b.dataset.n));
const lines = () => [flights(), [...bar.querySelectorAll(".deck button, #dvr-admin, #dvr-close")].filter(seen), [...bar.querySelectorAll("[data-at]")].filter(seen), [bar.querySelector("input")].filter(seen),
  ...[...$("wants").children].map(row => [...row.children].filter(seen))].filter((r, i) => i < 1 || r.length);
const MEDIA = { MediaPlayPause: "toggle", MediaPlay: "play", MediaPause: "pause", MediaFastForward: "forward", MediaTrackNext: "forward", MediaRewind: "back", MediaTrackPrevious: "back", MediaStop: "live", l: "live", L: "live" };
addEventListener("keydown", e => {
  if (e.metaKey || e.ctrlKey || e.altKey || !document.hasFocus()) return;
  const here = document.activeElement, press = MEDIA[e.key] || (e.key === " " && !here.closest("button, a, input") && !sheet.open ? "toggle" : null);
  if (press) { e.preventDefault(); wake(); return void dvr.send({ press }); }
  const back = ["Escape", "Backspace", "GoBack", "BrowserBack"].includes(e.key), way = { ArrowLeft: -1, ArrowRight: 1 }[e.key], turn = { ArrowUp: -1, ArrowDown: 1 }[e.key];
  if (sheet.open) {
    if (back) { e.preventDefault(); sheet.close(); }
    else if (turn) { e.preventDefault(); sheet.scrollBy({ top: turn * innerHeight * .4, behavior: "smooth" }); }
    else if (way) { const list = flights().map(b => b.dataset.flight); if (list.length) { e.preventDefault(); sheet.back = null; openFlight(list[(list.indexOf(sheet.hex) + way + list.length) % list.length]); } }
    return;
  }
  if (back) { e.preventDefault(); return bar.classList.contains("open") ? rest() : here.blur(); }
  if (e.key === "Enter" && here.dataset.flight && here.tagName !== "BUTTON") return void openFlight(here.dataset.flight);
  if (e.key === "Enter" && here === document.body) return wake();
  if (e.key === "Enter" && here.type === "range") { wake(); return void dvr.send({ press: "toggle" }); }   // as on the display
  if (!way && !turn) return;
  if (here.type === "range" && way) return;   // the slider moves by itself
  e.preventDefault();
  let rows = lines();
  const row = rows.findIndex(r => r.includes(here)), to = el => { el?.focus({ preventScroll: el.closest("#spots") }); if (el && !el.closest("#spots")) el.scrollIntoView({ block: "nearest", inline: "nearest" }); };
  if (way) return to(row < 0 ? rows[0][0] || rows[1][0] : rows[row][Math.max(0, Math.min(rows[row].length - 1, rows[row].indexOf(here) + way))]);
  if (turn > 0 && row < 1) { wake(); rows = lines(); return to(rows[1][1]); }
  if (turn < 0 && row === 0 && watch.wants) { wake(); return to($("wants").querySelector("button")); }   // up from the flights, as on the display
  const next = rows[row + turn];
  if (row < 0) return to(rows[0][0]);
  if (next && next.length) to(next.find(b => b.getAttribute("aria-pressed") === "true") || next[row + turn === 1 ? 1 : 0]);
  if (row + turn === 0) rest();
});
