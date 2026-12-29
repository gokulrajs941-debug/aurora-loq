"use strict";
// The pages behind the tabs: effect maker, sharing, stats and webcam. app.js runs first and owns S, info and post.
const PAGES = {lights: "Lights", make: "Effect maker", day: "My day", stats: "AI stats", settings: "Settings"};
const pageButtons = {};
function openPage(p) {
  for (const [n, b] of Object.entries(pageButtons)) { b.setAttribute("aria-selected", n === p); b.tabIndex = n === p ? 0 : -1; }
  document.querySelectorAll("[data-page]").forEach(e => { e.hidden = e.dataset.page !== p; });
  openPage.now = p;
  if (p === "stats") loadStats();
}
for (const [p, name] of Object.entries(PAGES)) $("pages").append(pageButtons[p] = el("button", {role: "tab", textContent: name, onclick: () => openPage(p)}));
$("pages").onkeydown = e => {
  const list = Object.keys(PAGES), i = list.indexOf(openPage.now) + ({ArrowRight: 1, ArrowLeft: -1}[e.key] || 0);
  if (list[i] && list[i] !== openPage.now) { openPage(list[i]); pageButtons[list[i]].focus(); }
};
openPage("lights");

// Effect maker ---------------------------------------------------------------
const OFF = [0, 0, 0];
let frames = [0, 1, 2, 3, 4, 5, 6, 7].map(i => [0, 1, 2, 3].map(z => z === (i < 4 ? i : 7 - i) ? [0, 200, 255] : [20, 10, 70]));
let ink = rgb("#ff3d9a"), playing = 0, smooth = true, cells = [];
const effect = () => ({frames, step: +$("step").value, smooth});
function drawGrid() {
  $("grid").style.gridTemplateColumns = `56px repeat(${frames.length},minmax(12px,1fr))`;
  cells = [];
  const all = [];
  for (let z = 0; z < 4; z++) {
    all.push(el("span", {textContent: "Zone " + (z + 1)}));
    for (let i = 0; i < frames.length; i++) { const c = el("div"); c.dataset.i = i; c.dataset.z = z; c.style.background = hex(frames[i][z]); cells.push(c); all.push(c); }
  }
  $("grid").replaceChildren(...all);
  $("count").textContent = frames.length + (frames.length > 1 ? " steps" : " step");
  $("stepText").textContent = (+$("step").value).toFixed(2) + " s";
  if (playing) post("custom", {do: "try", effect: effect()});
}
function paintAt(e) {
  const c = document.elementFromPoint(e.clientX, e.clientY);
  if (!c || c.dataset.i === undefined || c.parentElement !== $("grid")) return;
  frames[c.dataset.i][c.dataset.z] = [...ink]; c.style.background = hex(ink); paintAt.dirty = true;
}
$("grid").onpointerdown = e => { e.preventDefault(); $("grid").setPointerCapture(e.pointerId); paintAt.on = true; paintAt(e); };
$("grid").onpointermove = e => { if (paintAt.on) paintAt(e); };
$("grid").onpointerup = $("grid").onpointercancel = () => { paintAt.on = false; if (paintAt.dirty && playing) post("custom", {do: "try", effect: effect()}); paintAt.dirty = false; };
const setInk = c => { ink = c; if (c !== OFF) $("ink").value = hex(c); $("dark").setAttribute("aria-pressed", c === OFF); };
$("ink").oninput = () => setInk(rgb($("ink").value));
$("dark").onclick = () => setInk(OFF);
for (const h of ["#ff0000", "#ff6a00", "#ffd000", "#00e050", "#00d8ff", "#1040ff", "#a000ff", "#ff2090", "#ffffff"]) {
  const b = el("button", {ariaLabel: "Colour " + h, onclick: () => setInk(rgb(h))}); b.style.background = h; $("inks").append(b);
}
$("more").onclick = () => { if (frames.length < 32) { frames.push(frames.at(-1).map(c => [...c])); drawGrid(); } };
$("fewer").onclick = () => { if (frames.length > 1) { frames.pop(); drawGrid(); } };
$("step").oninput = drawGrid;
$("smooth").onclick = () => { smooth = !smooth; $("smooth").setAttribute("aria-pressed", smooth); drawGrid(); };
$("wipe").onclick = () => { frames = frames.map(() => [0, 1, 2, 3].map(() => [...OFF])); drawGrid(); };
$("shift").onclick = () => { const f = frames[0]; frames = [0, 1, 2, 3].map(i => [0, 1, 2, 3].map(z => [...f[(z - i + 4) % 4]])); drawGrid(); };
$("wild").onclick = () => {
  const h = Math.random(), n = 4 + Math.floor(Math.random() * 9), gap = .04 + Math.random() * .3;
  frames = Array.from({length: n}, (_, i) => [0, 1, 2, 3].map(z => hsv((h + z * gap + i / n * (Math.random() < .5 ? 1 : .5)) % 1, 1, Math.random() < .25 ? .1 : 1))); drawGrid();
};
$("playIt").onclick = () => {
  if (playing) { clearInterval(playing); playing = 0; } else {
    post("custom", {do: "try", effect: effect()});
    playing = setInterval(() => post("custom", {do: "try", effect: effect()}), 3000);
  }
  $("playIt").textContent = playing ? "Stop" : "Play on the keys";
};
setInterval(() => {
  if (openPage.now !== "make" || document.hidden) return;
  const now = playing ? Math.floor(performance.now() / 1000 / +$("step").value) % frames.length : -1;
  for (const c of cells) c.classList.toggle("now", +c.dataset.i === now);
}, 50);
$("keep").onsubmit = async e => {
  e.preventDefault();
  if (await post("custom", {do: "save", name: $("ename").value, effect: effect()})) { if (playing) $("playIt").click(); toast("Saved, and playing on your keys."); }
};

// Sharing --------------------------------------------------------------------
async function shareIt(body) {
  const d = await post("custom", {do: "share", ...body});
  if (!d) return;
  $("code").value = d.result; $("shared").hidden = false; $("code").select();
}
$("shareNow").onclick = () => shareIt(S.mode === "custom" ? {name: S.custom, effect: true} : {});
$("copy").onclick = async () => { try { await navigator.clipboard.writeText($("code").value); toast("Copied. Paste it in a message to your friend."); } catch { $("code").select(); toast("Press Ctrl+C to copy."); } };
$("file").onclick = () => { const a = el("a", {href: URL.createObjectURL(new Blob([$("code").value], {type: "text/plain"})), download: "my-look.aurora"}); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); };
$("load").onsubmit = async e => {
  e.preventDefault();
  const d = await post("custom", {do: "load", code: $("paste").value});
  if (d) { $("paste").value = ""; toast(`Loaded “${d.result}”.`); }
};
$("openFile").onchange = async () => { const f = $("openFile").files[0]; if (f && f.size < 30000) $("paste").value = await f.text(); $("openFile").value = ""; };

// Stats ----------------------------------------------------------------------
const spell = m => m < 1 ? "under 1 min" : m < 90 ? Math.round(m) + " min" : (m / 60).toFixed(m < 600 ? 1 : 0) + " h";
const nameOf = m => (AI[m] || [FX[m]])[0] || {focus: "Focus", custom: "My effects"}[m] || m;
const columns = (values, tips) => {
  const top = Math.max(...values, 1e-6), box = el("div", {className: "cols"});
  values.forEach((v, i) => { const bar = el("i"), c = el("div", {tabIndex: 0, ariaLabel: tips[i]}, bar); c.dataset.tip = tips[i]; bar.style.setProperty("--v", v / top * 86 + "%"); box.append(c); });
  return box;
};
async function loadStats(reset) {
  const d = await post("stats", {reset: !!reset});
  if (!d) return;
  const total = Object.values(d.modes).reduce((a, b) => a + b, 0), c = d.check, pct = v => Math.round(v * 100) + "%";
  const tile = (v, t) => el("div", {}, el("b", {textContent: v}), el("span", {textContent: t}));
  $("tiles").replaceChildren(tile(d.examples, "looks you taught it"), tile(c ? pct(c.off) : "–", "off on looks it hasn't seen"), tile(c ? pct(c.simple) : "–", "off if it always guessed your average"), tile(spell(total), "with the lights on since " + d.since));
  $("verdict").textContent = !d.examples ? "It hasn't learned from you yet. Press “I like this now” on the Lights page at different times of day."
    : !c ? `${4 - d.examples} more and it can test itself. It hides some of your looks, learns from the rest, and guesses the hidden ones.`
    : (c.off < c.simple * .9 ? "The network has learned real patterns in what you like." : c.off < c.simple * 1.1 ? "The network does about as well as your average look. More examples at different times will help." : "The network still does worse than simply using your average look. It needs more examples.") + ` Tested on ${c.tests} looks it had not seen.`;
  const g = d.guesses.slice(-40);
  $("guesses").replaceChildren(...(g.length < 3 ? [] : [el("h3", {textContent: "How far off its guess was, each time you taught it. Lower is better."}), columns(g, g.map((v, i) => `Look ${d.guesses.length - g.length + i + 1}: ${pct(v)} off`)),
    el("div", {className: "ticks"}, el("span", {textContent: "oldest"}), el("span", {textContent: "newest"}))]));
  const modes = Object.entries(d.modes).sort((a, b) => b[1] - a[1]), shown = modes.slice(0, 7), rest = modes.slice(7).reduce((a, m) => a + m[1], 0);
  if (rest) shown.push(["Others", rest]);
  $("modeBars").replaceChildren(...(shown.length ? shown.map(([m, v]) => { const b = el("i"); b.style.setProperty("--v", v / shown[0][1] * 100 + "%"); return el("div", {className: "hb"}, el("div", {textContent: nameOf(m)}), b, el("span", {textContent: spell(v)})); }) : [el("p", {textContent: "Nothing counted yet."})]));
  const clock = h => String(h).padStart(2, "0") + ":00";
  $("hourBars").replaceChildren(columns(d.hours, d.hours.map((v, h) => `${clock(h)}: ${v ? spell(v) : "none"}`)), el("div", {className: "ticks"}, ...["00:00", "06:00", "12:00", "18:00", "23:00"].map(t => el("span", {textContent: t}))));
  $("hourTable").replaceChildren(el("tr", {}, el("th", {textContent: "Hour"}), el("th", {textContent: "Time"})), ...d.hours.flatMap((v, h) => v ? [el("tr", {}, el("td", {textContent: clock(h)}), el("td", {textContent: spell(v)}))] : []));
}
$("forget").onclick = () => { if ($("forget").sure) { $("forget").sure = false; $("forget").textContent = "Clear these counts"; loadStats(true); } else { $("forget").sure = true; $("forget").textContent = "Press again to clear"; } };

// Webcam ---------------------------------------------------------------------
$("cam").onclick = $("camOn").onclick = () => post("camera", {on: !info.camera.on});
for (const [k, t] of [["Wave", "Next effect"], ["Thumb up", "Brighter"], ["Thumb down", "Dimmer"], ["V sign", "Surprise colours"], ["Fist", "Lights off"], ["Open hand", "Lights on"]]) $("signs").append(el("tr", {}, el("td", {textContent: k}), el("td", {textContent: t})));
$("lead").oninput = () => set({beat_lead: +$("lead").value});

window.renderPages = () => {
  renderDay();
  const c = info.camera;
  $("cam").setAttribute("aria-checked", c.on); $("camOn").hidden = !c.on;
  $("camText").textContent = c.error || (c.on ? "Watching for hand signs. Hold a sign still for a moment. The signs work in every mode." : "Off. It opens only when you turn it on, and it is always off after a restart. Pictures never leave this laptop's memory.");
  $("camText").className = c.error ? "err" : "";
  if (document.activeElement !== $("lead")) $("lead").value = S.beat_lead;
  $("leadText").textContent = Math.round(S.beat_lead * 1000) + " ms";
  const names = Object.keys(S.customs).join("\n") + S.custom + S.mode;
  if (names !== renderPages.names) {
    renderPages.names = names;
    $("noCustoms").hidden = !!Object.keys(S.customs).length;
    $("customs").replaceChildren(...Object.entries(S.customs).map(([n, a]) => el("li", {},
      el("button", {textContent: n, ariaPressed: S.mode === "custom" && S.custom === n, onclick: () => set({mode: "custom", custom: n, on: true})}),
      el("button", {className: "quiet", textContent: "Edit", ariaLabel: "Edit " + n, onclick: () => { frames = a.frames.map(f => f.map(c => [...c])); smooth = a.smooth; $("smooth").setAttribute("aria-pressed", smooth); $("step").value = a.step; $("ename").value = n; drawGrid(); }}),
      el("button", {className: "quiet", textContent: "Share", ariaLabel: "Share " + n, onclick: () => shareIt({name: n, effect: true})}),
      el("button", {className: "quiet", textContent: "Delete", ariaLabel: "Delete " + n, onclick: () => post("custom", {do: "delete", name: n})}))));
  }
};
// My day ---------------------------------------------------------------------
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], chosen = new Set([0, 1, 2, 3, 4, 5, 6]);
DAYS.forEach((d, i) => { const b = el("button", {type: "button", textContent: d, ariaPressed: "true", onclick: () => { chosen.has(i) ? chosen.delete(i) : chosen.add(i); b.setAttribute("aria-pressed", chosen.has(i)); }}); $("weekdays").append(b); });
const doing = d => d === "off" ? "Lights off" : d.startsWith("mode:") ? nameOf(d.slice(5)) : "Profile " + d.slice(8);
const spanOf = d => d.length === 7 ? "every day" : d.join() === "0,1,2,3,4" ? "Monday to Friday" : d.join() === "5,6" ? "weekends" : d.map(i => DAYS[i]).join(", ");
$("addEntry").onsubmit = async e => {
  e.preventDefault();
  const list = [...S.schedule, {at: $("at").value, days: [...chosen].sort(), do: $("does").value}].sort((a, b) => a.at < b.at ? -1 : 1);
  if (await post("set", {schedule: list})) toast("Added to your day.");
};
$("townForm").onsubmit = async e => { e.preventDefault(); const d = await post("town", {name: $("town").value}); if (d) { $("town").value = ""; toast(d.settings.place.name ? "Town set to " + d.settings.place.name : "Town removed."); } };
$("smart").onclick = () => set({smart_sleep: !S.smart_sleep});
const SIGHT = {all: "All colours", redgreen: "Red-green", blueyellow: "Blue-yellow"}, sightButtons = Object.entries(SIGHT).map(([k, t]) => { const b = el("button", {textContent: t, onclick: () => set({sight: k})}); $("sight").append(b); return [k, b]; });
function renderDay() {
  const key = JSON.stringify([S.schedule, Object.keys(S.profiles)]);
  if (key !== renderDay.key) {
    renderDay.key = key;
    $("entries").replaceChildren(...S.schedule.map((x, i) => el("li", {}, el("div", {className: "entry"}, el("b", {textContent: x.at}), " " + doing(x.do), el("span", {textContent: spanOf(x.days)})),
      el("button", {className: "quiet", textContent: "Delete", ariaLabel: `Delete ${x.at} ${doing(x.do)}`, onclick: () => set({schedule: S.schedule.filter((_, j) => j !== i)})}))));
    const keep = $("does").value;
    $("does").replaceChildren(...Object.keys(S.profiles).map(n => el("option", {value: "profile:" + n, textContent: "Profile " + n})), ...Object.keys(AI).concat(Object.keys(FX)).map(m => el("option", {value: "mode:" + m, textContent: nameOf(m)})), el("option", {value: "off", textContent: "Lights off"}));
    if (keep) $("does").value = keep;
    $("planText").textContent = S.schedule.length ? "Changes happen at these times while the app is running." : "Set looks for study, gaming and sleep. Save a profile on the Lights page first if you want your own colours.";
  }
  $("skyText").textContent = info.sky.place ? `${info.sky.place}. Leave the box empty and press Save to remove it.` : "Used for the real sunrise, sunset and weather. The town's name goes to Open-Meteo, and nothing else about you does.";
  $("smart").setAttribute("aria-checked", S.smart_sleep);
  const z = info.sleep;
  $("sleepText").textContent = !S.smart_sleep ? `Off. The keys go dark after ${S.idle_minutes} minutes without a key or mouse.` : !S.idle_minutes ? "“Sleep after” is set to 0, so the keys stay on unless Windows is locked."
    : `Dims after ${z.patience} seconds without a key or mouse, goes dark after ${S.idle_minutes} minutes, and stays on while you watch or play. ${z.learned < 10 ? "It is still learning how long your pauses are." : `That time comes from your last ${z.learned} pauses.`} With the webcam on, it also notices when you leave.`;
  sightButtons.forEach(([k, b]) => b.setAttribute("aria-pressed", S.sight === k));
}
drawGrid();
if (info) renderPages();
