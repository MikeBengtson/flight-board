"use strict";
/* The recorder's controls: live or recorded, the time, the speed, the buttons, the hours, and one hour's graph with its slider.
   The DVR tab (web/admin) and the live board (web/watch.js) both use this. steer(body) sends a press to the board.
   The board answers with what board/tracks.py calls state(), and day() for the hours. */
class Dvr {
  constructor(root, steer) {
    Object.assign(this, { root, steer, s: null, hours: [], picked: null, hold: false, words: "", drawn: {} });
    root.classList.add("dvr");
    root.innerHTML = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><pattern id="dvr-none" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V7" stroke="var(--dvr-soft)" stroke-width="1.6" opacity=".6"/></pattern></defs></svg>
      <div class="top"><span class="badge"></span><span class="clock"></span><span class="deck" role="group" aria-label="Playback">
        <button data-press="back" aria-label="Back"><svg viewBox="0 0 26 18"><path d="M13 1v16L1 9zM25 1v16L13 9z"/></svg><i style="font-style:normal"></i></button>
        <button data-press="toggle"></button>
        <button data-press="forward" aria-label="Forward"><svg viewBox="0 0 26 18"><path d="M1 1v16l12-8zM13 1v16l12-8z"/></svg><i style="font-style:normal"></i></button>
        <button data-press="live">Live</button></span><span class="how"></span></div>
      <p class="note" role="status"></p>
      <div class="more"><div class="slices" role="group" aria-label="Hours"></div>
      <div class="hour"><span></span><span>Aircraft/min</span></div>
      <div class="graph"><svg viewBox="0 0 600 74" preserveAspectRatio="none" aria-hidden="true"></svg><span class="most"></span><div class="gaps"></div><div class="at"></div><input type="range" min="0" max="3600" step="10" aria-label="Moment in this hour"></div><div class="ticks"></div></div>`;
    const $ = this.$ = q => root.querySelector(q), bar = $("input");
    root.addEventListener("click", e => {
      const b = e.target.closest("[data-press]"), h = e.target.closest("[data-at]");
      if (b) this.send({ press: b.dataset.press });
      else if (h) this.jump(this.hours.find(x => x.at === Number(h.dataset.at)));
    });
    bar.oninput = () => { this.hold = true; this.point(this.picked + Number(bar.value), true); };
    bar.onchange = () => { const at = this.picked + Number(bar.value); clearTimeout(this.wait); this.wait = setTimeout(() => this.send({ at }).finally(() => { this.hold = false; }), 250); };
  }
  known(h) { return h.minutes.some(n => n !== null && n >= 0); }
  async send(body) {
    this.words = "";
    const problem = await this.steer(body);
    if (problem) { this.words = problem; clearTimeout(this.hush); this.hush = setTimeout(() => { this.words = ""; this.show(); }, 6000); }
    if ("press" in body || !problem) this.chosen = null;
    this.show();
  }
  jump(h) {
    this.chosen = h.at;   // its graph shows at once, also where there is nothing to play
    if (this.known(h)) this.send({ at: h.at }); else { this.words = "No recording in that hour"; this.show(); }
  }
  time(t, seconds) { return new Date(t * 1000).toLocaleTimeString("en-US", { hour: this.day24 ? "2-digit" : "numeric", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}), hourCycle: this.day24 ? "h23" : "h12" }); }
  /** Draws an answer of the board. Hours come only now and then, because they change once a minute. */
  show(s = this.s) {
    if (!s) return;
    this.s = s; this.day24 = s.clock === "24";
    if (s.hours) this.hours = s.hours;
    const { $ } = this, now = s.now, text = (q, w) => { const el = $(q); if (el.textContent !== w) el.textContent = w; };
    this.root.classList.toggle("playing", !!now);
    $(".badge").classList.toggle("past", !!now); text(".badge", now ? "RECORDED" : "LIVE");
    text(".clock", now ? now.clock : this.time(s.at, true));
    text(".how", now ? [now.name, now.how].filter(Boolean).join(", ") : "normal speed");
    const runs = !now || (!now.paused && now.speed === 1), key = $("[data-press=toggle]");
    if (key.dataset.runs !== String(runs)) {
      key.dataset.runs = runs; key.setAttribute("aria-label", runs ? "Pause" : "Play");
      key.innerHTML = `<svg viewBox="0 0 26 18"><path d="${runs ? "M7 1h4v16H7zM15 1h4v16h-4z" : "M7 1v16l14-8z"}"/></svg>`;
    }
    for (const [name, way] of [["back", -1], ["forward", 1]]) {
      const b = $(`[data-press=${name}]`), fast = now && !now.paused && now.speed * way > 1;
      b.classList.toggle("fast", !!fast);
      const words = fast ? `${Math.abs(now.speed)}x` : "";
      if (b.lastChild.textContent !== words) b.lastChild.textContent = words;
    }
    const told = this.words || (now && now.note) || "";
    $(".note").classList.toggle("told", !!told);
    if (!told && s.paired === false) { if (!$(".note a")) $(".note").innerHTML = `To play recordings, <a href="/admin">pair this phone</a> first.`; }
    else text(".note", told);
    if (this.hours.length) this.graph(now ? now.when : s.at);
  }
  graph(when) {
    const { $ } = this, hour = t => [...this.hours].reverse().find(h => h.at <= t) || this.hours[0];
    const h = this.hours.find(x => x.at === this.chosen) || (this.hold && this.hours.find(x => x.at === this.picked)) || hour(when);
    const most = Math.max(1, ...this.hours.flatMap(x => x.minutes)), key = JSON.stringify([this.hours, h.at, this.day24]);
    this.picked = h.at;
    if (this.drawn.key !== key) {
      this.drawn.key = key;
      const focused = document.activeElement?.dataset?.at, name = t => new Date(t * 1000).toLocaleDateString("en-US", { weekday: "long" });
      const small = x => this.known(x) ? `<svg viewBox="0 0 60 26" preserveAspectRatio="none">${x.minutes.map((n, i) => n > 0 ? `<rect class="n" x="${i}" y="${26 - Math.max(1.5, n / most * 26)}" width="1.05" height="26"/>` : "").join("")}</svg>` : `<svg viewBox="0 0 60 26" preserveAspectRatio="xMinYMin slice"><rect class="none" width="60" height="26"/></svg>`;
      $(".slices").innerHTML = this.hours.map(x => `<button data-at="${x.at}" aria-pressed="${x === h}" aria-label="${name(x.at)} ${x.label}${this.known(x) ? "" : ", no recording"}">${x.label}${small(x)}</button>`).join("");
      if (focused) $(`[data-at="${focused}"]`)?.focus({ preventScroll: true });
      $(".hour span").textContent = `${name(h.at).slice(0, 3)}, ${this.time(h.at)} to ${this.time(h.at + 3600)}`;
      const top = Math.max(4, ...h.minutes), spans = [];
      let art = "";
      h.minutes.forEach((n, i) => {
        if (n > 0) art += `<rect class="n" x="${i * 10 + .8}" y="${74 - n / top * 72}" width="8.4" height="${n / top * 72}"/>`;
        if (n === null || n < 0) { const last = spans[spans.length - 1]; if (last && last.to === i && last.n === n) last.to++; else spans.push({ from: i, to: i + 1, n }); }
      });
      $(".graph svg").innerHTML = art + spans.map(x => `<rect class="none" x="${x.from * 10}" width="${(x.to - x.from) * 10}" height="74"/>`).join("");
      $(".gaps").innerHTML = spans.filter(x => x.to - x.from >= 15).map(x => `<span class="gap" style="left:${(x.from + x.to) / 1.2}%">${x.n === null ? "No recording" : "Nothing known"}</span>`).join("");
      $(".most").textContent = top;
      $(".ticks").innerHTML = [0, 15, 30, 45, 60].map(m => `<span style="left:${m / .6}%">${this.time(h.at + m * 60).replace(/ [AP]M/, "")}</span>`).join("");
    }
    const strip = $(".slices");
    if (this.drawn.at !== h.at && strip.clientWidth) {   // brings the hour into sight, once it can be seen at all
      const on = $(".slices [aria-pressed=true]").getBoundingClientRect(), all = strip.getBoundingClientRect();
      strip.scrollLeft += on.left - all.left - (all.width - on.width) / 2;
      this.drawn.at = h.at;
    }
    $("input").style.visibility = this.known(h) ? "" : "hidden";
    if (!this.hold) this.point(when);
  }
  point(at, dragged) {   // where the slider and its line stand
    const { $ } = this, part = Math.max(0, Math.min(3600, at - this.picked)), here = at >= this.picked && at < this.picked + 3600 + (dragged ? 1 : 0);
    $(".at").hidden = !here; $("input").style.opacity = here ? "" : .4; $(".at").style.left = `${part / 36}%`;
    if (!dragged) $("input").value = part;
    $("input").setAttribute("aria-valuetext", this.time(this.picked + part, true));
    if (dragged) $(".clock").textContent = this.time(at, true);
  }
}
