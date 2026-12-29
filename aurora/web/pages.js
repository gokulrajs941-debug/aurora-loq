"use strict";
// The pages behind the tabs: effect maker, sharing, stats and webcam. app.js runs first and owns S, info and post.
const PAGES = {
  lights: "Lights",
  helper: "Helper",
  make: "Effect maker",
  day: "My day",
  stats: "AI stats",
  play: "Play",
  settings: "Settings",
};
const pageButtons = {};
function openPage(p) {
  for (const [n, b] of Object.entries(pageButtons)) {
    b.setAttribute("aria-selected", n === p);
    b.tabIndex = n === p ? 0 : -1;
  }
  document.querySelectorAll("[data-page]").forEach((e) => {
    e.hidden = e.dataset.page !== p;
  });
  openPage.now = p;
  if (p === "stats") loadStats();
}
for (const [p, name] of Object.entries(PAGES))
  $("pages").append((pageButtons[p] = el("button", {role: "tab", textContent: name, onclick: () => openPage(p)})));
$("pages").onkeydown = (e) => {
  const list = Object.keys(PAGES),
    i = list.indexOf(openPage.now) + ({ArrowRight: 1, ArrowLeft: -1}[e.key] || 0);
  if (list[i] && list[i] !== openPage.now) {
    openPage(list[i]);
    pageButtons[list[i]].focus();
  }
};
openPage("lights");

// Effect maker ---------------------------------------------------------------
const OFF = [0, 0, 0];
let frames = [0, 1, 2, 3, 4, 5, 6, 7].map((i) =>
  [0, 1, 2, 3].map((z) => (z === (i < 4 ? i : 7 - i) ? [0, 200, 255] : [20, 10, 70])),
);
let ink = rgb("#ff3d9a"),
  playing = 0,
  smooth = true,
  cells = [];
const effect = () => ({frames, step: +$("step").value, smooth});
function drawGrid() {
  $("grid").style.gridTemplateColumns = `56px repeat(${frames.length},minmax(12px,1fr))`;
  cells = [];
  const all = [];
  for (let z = 0; z < 4; z++) {
    all.push(el("span", {textContent: "Zone " + (z + 1)}));
    for (let i = 0; i < frames.length; i++) {
      const c = el("div");
      c.dataset.i = i;
      c.dataset.z = z;
      c.style.background = hex(frames[i][z]);
      cells.push(c);
      all.push(c);
    }
  }
  $("grid").replaceChildren(...all);
  $("count").textContent = frames.length + (frames.length > 1 ? " steps" : " step");
  $("stepText").textContent = (+$("step").value).toFixed(2) + " s";
  if (playing) post("custom", {do: "try", effect: effect()});
}
function paintAt(e) {
  const c = document.elementFromPoint(e.clientX, e.clientY);
  if (!c || c.dataset.i === undefined || c.parentElement !== $("grid")) return;
  frames[c.dataset.i][c.dataset.z] = [...ink];
  c.style.background = hex(ink);
  paintAt.dirty = true;
}
$("grid").onpointerdown = (e) => {
  e.preventDefault();
  $("grid").setPointerCapture(e.pointerId);
  paintAt.on = true;
  paintAt(e);
};
$("grid").onpointermove = (e) => {
  if (paintAt.on) paintAt(e);
};
$("grid").onpointerup = $("grid").onpointercancel = () => {
  paintAt.on = false;
  if (paintAt.dirty && playing) post("custom", {do: "try", effect: effect()});
  paintAt.dirty = false;
};
const setInk = (c) => {
  ink = c;
  if (c !== OFF) $("ink").value = hex(c);
  $("dark").setAttribute("aria-pressed", c === OFF);
};
$("ink").oninput = () => setInk(rgb($("ink").value));
$("dark").onclick = () => setInk(OFF);
for (const h of ["#ff0000", "#ff6a00", "#ffd000", "#00e050", "#00d8ff", "#1040ff", "#a000ff", "#ff2090", "#ffffff"]) {
  const b = el("button", {ariaLabel: "Colour " + h, onclick: () => setInk(rgb(h))});
  b.style.background = h;
  $("inks").append(b);
}
$("more").onclick = () => {
  if (frames.length < 32) {
    frames.push(frames.at(-1).map((c) => [...c]));
    drawGrid();
  }
};
$("fewer").onclick = () => {
  if (frames.length > 1) {
    frames.pop();
    drawGrid();
  }
};
$("step").oninput = drawGrid;
$("smooth").onclick = () => {
  smooth = !smooth;
  $("smooth").setAttribute("aria-pressed", smooth);
  drawGrid();
};
$("wipe").onclick = () => {
  frames = frames.map(() => [0, 1, 2, 3].map(() => [...OFF]));
  drawGrid();
};
$("shift").onclick = () => {
  const f = frames[0];
  frames = [0, 1, 2, 3].map((i) => [0, 1, 2, 3].map((z) => [...f[(z - i + 4) % 4]]));
  drawGrid();
};
$("wild").onclick = () => {
  const h = Math.random(),
    n = 4 + Math.floor(Math.random() * 9),
    gap = 0.04 + Math.random() * 0.3;
  frames = Array.from({length: n}, (_, i) =>
    [0, 1, 2, 3].map((z) =>
      hsv((h + z * gap + (i / n) * (Math.random() < 0.5 ? 1 : 0.5)) % 1, 1, Math.random() < 0.25 ? 0.1 : 1),
    ),
  );
  drawGrid();
};
$("playIt").onclick = () => {
  if (playing) {
    clearInterval(playing);
    playing = 0;
  } else {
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
$("keep").onsubmit = async (e) => {
  e.preventDefault();
  if (await post("custom", {do: "save", name: $("ename").value, effect: effect()})) {
    if (playing) $("playIt").click();
    toast("Saved, and playing on your keys.");
  }
};

// Sharing --------------------------------------------------------------------
async function shareIt(body) {
  const d = await post("custom", {do: "share", ...body});
  if (!d) return;
  $("code").value = d.result;
  $("shared").hidden = false;
  $("code").select();
}
$("shareNow").onclick = () => shareIt(S.mode === "custom" ? {name: S.custom, effect: true} : {});
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("code").value);
    toast("Copied. Paste it in a message to your friend.");
  } catch {
    $("code").select();
    toast("Press Ctrl+C to copy.");
  }
};
$("file").onclick = () => {
  const a = el("a", {
    href: URL.createObjectURL(new Blob([$("code").value], {type: "text/plain"})),
    download: "my-look.aurora",
  });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
};
$("load").onsubmit = async (e) => {
  e.preventDefault();
  const d = await post("custom", {do: "load", code: $("paste").value});
  if (d) {
    $("paste").value = "";
    toast(`Loaded “${d.result}”.`);
  }
};
$("openFile").onchange = async () => {
  const f = $("openFile").files[0];
  if (f && f.size < 30000) $("paste").value = await f.text();
  $("openFile").value = "";
};

// Stats ----------------------------------------------------------------------
const spell = (m) =>
  m < 1 ? "under 1 min" : m < 90 ? Math.round(m) + " min" : (m / 60).toFixed(m < 600 ? 1 : 0) + " h";
const nameOf = (m) =>
  (AI[m] || [FX[m]])[0] ||
  {focus: "Focus", countdown: "Countdown", plugin: "Plugins", custom: "My effects", play: "Games"}[m] ||
  m;
const columns = (values, tips) => {
  const top = Math.max(...values, 1e-6),
    box = el("div", {className: "cols"});
  values.forEach((v, i) => {
    const bar = el("i"),
      c = el("div", {tabIndex: 0, ariaLabel: tips[i]}, bar);
    c.dataset.tip = tips[i];
    bar.style.setProperty("--v", (v / top) * 86 + "%");
    box.append(c);
  });
  return box;
};
async function loadStats(reset) {
  const d = await post("stats", {reset: !!reset});
  if (!d) return;
  const total = Object.values(d.modes).reduce((a, b) => a + b, 0),
    c = d.check,
    pct = (v) => Math.round(v * 100) + "%";
  const tile = (v, t) => el("div", {}, el("b", {textContent: v}), el("span", {textContent: t}));
  $("tiles").replaceChildren(
    tile(d.examples, "looks you taught it"),
    tile(c ? pct(c.off) : "–", "off on looks it hasn't seen"),
    tile(c ? pct(c.simple) : "–", "off if it always guessed your average"),
    tile(spell(total), "with the lights on since " + d.since),
  );
  $("verdict").textContent = !d.examples
    ? "It hasn't learned from you yet. Press “I like this now” on the Lights page at different times of day."
    : !c
      ? `${4 - d.examples} more and it can test itself. It hides some of your looks, learns from the rest, and guesses the hidden ones.`
      : (c.off < c.simple * 0.9
          ? "The network has learned real patterns in what you like."
          : c.off < c.simple * 1.1
            ? "The network does about as well as your average look. More examples at different times will help."
            : "The network still does worse than simply using your average look. It needs more examples.") +
        ` Tested on ${c.tests} looks it had not seen.`;
  const g = d.guesses.slice(-40);
  $("guesses").replaceChildren(
    ...(g.length < 3
      ? []
      : [
          el("h3", {textContent: "How far off its guess was, each time you taught it. Lower is better."}),
          columns(
            g,
            g.map((v, i) => `Look ${d.guesses.length - g.length + i + 1}: ${pct(v)} off`),
          ),
          el("div", {className: "ticks"}, el("span", {textContent: "oldest"}), el("span", {textContent: "newest"})),
        ]),
  );
  const modes = Object.entries(d.modes).sort((a, b) => b[1] - a[1]),
    shown = modes.slice(0, 7),
    rest = modes.slice(7).reduce((a, m) => a + m[1], 0);
  if (rest) shown.push(["Others", rest]);
  $("modeBars").replaceChildren(
    ...(shown.length
      ? shown.map(([m, v]) => {
          const b = el("i");
          b.style.setProperty("--v", (v / shown[0][1]) * 100 + "%");
          return el(
            "div",
            {className: "hb"},
            el("div", {textContent: nameOf(m)}),
            b,
            el("span", {textContent: spell(v)}),
          );
        })
      : [el("p", {textContent: "Nothing counted yet."})]),
  );
  const clock = (h) => String(h).padStart(2, "0") + ":00";
  $("hourBars").replaceChildren(
    columns(
      d.hours,
      d.hours.map((v, h) => `${clock(h)}: ${v ? spell(v) : "none"}`),
    ),
    el(
      "div",
      {className: "ticks"},
      ...["00:00", "06:00", "12:00", "18:00", "23:00"].map((t) => el("span", {textContent: t})),
    ),
  );
  $("hourTable").replaceChildren(
    el("tr", {}, el("th", {textContent: "Hour"}), el("th", {textContent: "Time"})),
    ...d.hours.flatMap((v, h) =>
      v ? [el("tr", {}, el("td", {textContent: clock(h)}), el("td", {textContent: spell(v)}))] : [],
    ),
  );
}
$("forget").onclick = () => {
  if ($("forget").sure) {
    $("forget").sure = false;
    $("forget").textContent = "Clear these counts";
    loadStats(true);
  } else {
    $("forget").sure = true;
    $("forget").textContent = "Press again to clear";
  }
};

// Webcam ---------------------------------------------------------------------
$("cam").onclick = $("camOn").onclick = () => post("camera", {on: !info.camera.on});
for (const [k, t] of [
  ["Wave", "Next effect"],
  ["Thumb up", "Brighter"],
  ["Thumb down", "Dimmer"],
  ["V sign", "Surprise colours"],
  ["Fist", "Lights off"],
  ["Open hand", "Lights on"],
])
  $("signs").append(el("tr", {}, el("td", {textContent: k}), el("td", {textContent: t})));
$("lead").oninput = () => set({beat_lead: +$("lead").value});

window.renderPages = () => {
  renderExtras();
  renderPlay();
  renderCoach();
  renderDay();
  const c = info.camera;
  $("cam").setAttribute("aria-checked", c.on);
  $("camOn").hidden = !c.on;
  $("camText").textContent =
    c.error ||
    (c.on
      ? "Watching for hand signs. Hold a sign still for a moment. The signs work in every mode."
      : "Off. It opens only when you turn it on, and it is always off after a restart. Pictures never leave this laptop's memory.");
  $("camText").className = c.error ? "err" : "";
  if (document.activeElement !== $("lead")) $("lead").value = S.beat_lead;
  $("leadText").textContent = Math.round(S.beat_lead * 1000) + " ms";
  const names = Object.keys(S.customs).join("\n") + S.custom + S.mode;
  if (names !== renderPages.names) {
    renderPages.names = names;
    $("noCustoms").hidden = !!Object.keys(S.customs).length;
    $("customs").replaceChildren(
      ...Object.entries(S.customs).map(([n, a]) =>
        el(
          "li",
          {},
          el("button", {
            textContent: n,
            ariaPressed: S.mode === "custom" && S.custom === n,
            onclick: () => set({mode: "custom", custom: n, on: true}),
          }),
          el("button", {
            className: "quiet",
            textContent: "Edit",
            ariaLabel: "Edit " + n,
            onclick: () => {
              frames = a.frames.map((f) => f.map((c) => [...c]));
              smooth = a.smooth;
              $("smooth").setAttribute("aria-pressed", smooth);
              $("step").value = a.step;
              $("ename").value = n;
              drawGrid();
            },
          }),
          el("button", {
            className: "quiet",
            textContent: "Share",
            ariaLabel: "Share " + n,
            onclick: () => shareIt({name: n, effect: true}),
          }),
          el("button", {
            className: "quiet",
            textContent: "Delete",
            ariaLabel: "Delete " + n,
            onclick: () => post("custom", {do: "delete", name: n}),
          }),
        ),
      ),
    );
  }
};
// Helper ---------------------------------------------------------------------
const bubble = (who, text) => {
  const b = el("div", {className: "say " + who, textContent: text});
  $("log").append(b);
  $("log").scrollTop = 1e9;
  return b;
};
bubble(
  "app",
  "Tell me what you want in ordinary words. I understand the lights, your day, apps, games and timers, but I'm not a general chatbot.",
);
async function tell(text) {
  bubble("me", text);
  const wait = bubble("app", "…"),
    d = await post("ask", {text}, true);
  wait.textContent = d.said || d.error;
  $("log").scrollTop = 1e9;
  hold = 0;
}
$("talkForm").onsubmit = (e) => {
  e.preventDefault();
  const t = $("line").value.trim();
  if (t) {
    $("line").value = "";
    tell(t);
  }
};
for (const t of [
  "Make it calmer at night",
  "When I open Spotify, make it green",
  "Rainy night in Tokyo",
  "Start a 45 minute focus",
  "Undo",
])
  $("ideas").append(el("button", {textContent: t, onclick: () => tell(t)}));

// Picture --------------------------------------------------------------------
async function usePicture(f) {
  if (!f || !f.type.startsWith("image/")) return toast("That isn't a picture.");
  try {
    const im = await createImageBitmap(f),
      c = el("canvas", {width: 48, height: 48}),
      g = c.getContext("2d");
    g.drawImage(im, 0, 0, 48, 48);
    const p = g.getImageData(0, 0, 48, 48).data,
      pixels = [];
    for (let i = 0; i < p.length; i += 4) if (p[i + 3] > 128) pixels.push([p[i], p[i + 1], p[i + 2]]);
    const d = await post("photo", {pixels});
    if (d) toast(d.said);
  } catch {
    toast("This picture can't be opened. Try a JPG or PNG.");
  }
}
$("photo").onchange = () => {
  usePicture($("photo").files[0]);
  $("photo").value = "";
};
document.ondragover = (e) => {
  e.preventDefault();
  $("drop").classList.add("over");
};
document.ondragleave = () => $("drop").classList.remove("over");
document.ondrop = (e) => {
  e.preventDefault();
  $("drop").classList.remove("over");
  usePicture(e.dataTransfer.files[0]);
};

// Games ----------------------------------------------------------------------
const LEFT =
    "Escape Backquote Tab CapsLock ShiftLeft ControlLeft AltLeft MetaLeft F1 F2 F3 F4 Digit1 Digit2 Digit3 Digit4 KeyQ KeyW KeyA KeyS KeyZ KeyX".split(
      " ",
    ),
  MIDDLE =
    "KeyE KeyR KeyT KeyY KeyD KeyF KeyG KeyH KeyC KeyV KeyB KeyN Digit5 Digit6 Digit7 Digit8 F5 F6 F7 F8 Space".split(
      " ",
    );
const zoneOf = (code) =>
  LEFT.includes(code)
    ? 0
    : MIDDLE.includes(code)
      ? 1
      : /^(Numpad|Arrow|Home|End|Page|Insert|Delete|NumLock)/.test(code)
        ? 3
        : 2;
const pads = [0, 1, 2, 3].map((i) => {
  const p = el("button", {
    textContent: ["Q", "F", "J", "Numpad"][i],
    ariaLabel: "Zone " + (i + 1),
    onpointerdown: () => hit(i),
  });
  p.style.background = `rgb(var(--z${i}))`;
  $("pads").append(p);
  return p;
});
const hit = (z) => {
  if (info.play.game) post("play", {zone: z});
};
const startGame = (g) => {
  document.activeElement.blur();
  post("play", {game: g});
};
$("goReaction").onclick = () => startGame("reaction");
$("goMemory").onclick = () => startGame("memory");
$("stopPlay").onclick = () => post("play", {});
addEventListener(
  "keydown",
  (e) => {
    if (
      !info ||
      !info.play.game ||
      info.play.state === "over" ||
      openPage.now !== "play" ||
      e.ctrlKey ||
      e.metaKey ||
      /^(Alt|Meta|Control)/.test(e.key)
    )
      return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (!e.repeat) hit(zoneOf(e.code));
  },
  true,
);
function renderPlay() {
  const p = info.play,
    b = S.best;
  $("playText").textContent = !p.game
    ? "Reaction: press any key in the zone that lights up, five times. Memory: repeat the order of the zones, one longer each round."
    : p.state === "over"
      ? p.note + ". Play again?"
      : p.game === "reaction"
        ? (p.last ? `${p.last} ms. ` : "") + `Round ${Math.min(5, p.done + 1)} of 5. Wait for the light…`
        : p.state === "show"
          ? `Watch: ${p.length} ${p.length > 1 ? "lights" : "light"}…`
          : "Your turn.";
  $("bests").textContent =
    (b.reaction ? `Best reaction: ${b.reaction} ms. ` : "") + (b.memory ? `Longest memory: ${b.memory}.` : "");
  $("stopPlay").hidden = !p.game;
}

// Typing coach ---------------------------------------------------------------
$("coachOn").onclick = () => set({coach: !S.coach});
$("coachForget").onclick = () => {
  if ($("coachForget").sure) {
    $("coachForget").sure = false;
    post("coach");
  } else $("coachForget").sure = true;
  $("coachForget").textContent = $("coachForget").sure ? "Press again to forget it" : "Forget my typing history";
};
function renderCoach() {
  const c = info.coach,
    key = JSON.stringify([c, S.coach]);
  if (key === renderCoach.key) return;
  renderCoach.key = key;
  $("coachOn").setAttribute("aria-checked", S.coach);
  $("coachText").textContent = !S.coach
    ? "Off. When it is on, it counts your key presses and corrections in every app. It never knows which letters you type."
    : c.tired
      ? "You are slower than earlier and correct yourself more. A short break would help."
      : "On. The keys breathe orange when you get slower and correct yourself more than earlier in the same sitting.";
  const days = Object.entries(c.days),
    tile = (v, t) => el("div", {}, el("b", {textContent: v}), el("span", {textContent: t}));
  const today = days.at(-1);
  $("coachTiles").replaceChildren(
    ...(c.speed
      ? [
          tile(c.speed, "words a minute, last 10 typing minutes"),
          tile(Math.round(c.right * 100) + "%", "keys kept, not corrected"),
        ]
      : []),
    ...(today ? [tile(today[1].best, "best minute on " + today[0])] : []),
  );
  $("coachChart").replaceChildren(
    ...(days.length > 1
      ? [
          el("h3", {textContent: "Words a minute, day by day"}),
          columns(
            days.map((d) => d[1].speed),
            days.map(([d, v]) => `${d}: ${v.speed} words a minute, ${Math.round(v.right * 100)}% kept`),
          ),
          el(
            "div",
            {className: "ticks"},
            el("span", {textContent: days[0][0]}),
            el("span", {textContent: days.at(-1)[0]}),
          ),
        ]
      : []),
  );
  $("coachForget").hidden = !days.length;
}

// Full-screen visualiser -----------------------------------------------------
const stage = $("stageShow"),
  pen = stage.getContext("2d");
let style = "",
  soft = [0, 0, 0, 0],
  tint = [
    [0, 0, 0],
    [0, 0, 0],
    [0, 0, 0],
    [0, 0, 0],
  ],
  punch = 0,
  dots = [];
const css = (c, a) => `rgba(${c.map(Math.round).join()},${a})`;
const SHOWS = {
  Curtains(w, h, t) {
    pen.globalCompositeOperation = "lighter";
    for (let z = 0; z < 4; z++)
      for (let k = 0; k < 7; k++) {
        const x = ((z + (k + 0.5) / 7 + 0.12 * Math.sin(t * 0.4 + k * 1.7 + z)) * w) / 4,
          high = h * (0.25 + 0.7 * soft[z] * (0.6 + 0.4 * Math.sin(t * 0.9 + k * 2.3 + z * 1.1)) + 0.12 * punch);
        const g = pen.createLinearGradient(0, h, 0, h - high);
        g.addColorStop(0, css(tint[z], 0.5));
        g.addColorStop(1, css(tint[z], 0));
        pen.fillStyle = g;
        pen.beginPath();
        const s = w / 26;
        pen.moveTo(x - s, h);
        pen.quadraticCurveTo(x + s * Math.sin(t + k), h - high * 0.5, x - s * 0.6, h - high);
        pen.lineTo(x + s * 0.6, h - high);
        pen.quadraticCurveTo(x + s * 1.6 * Math.sin(t + k), h - high * 0.5, x + s, h);
        pen.fill();
      }
  },
  Rings(w, h, t) {
    pen.globalCompositeOperation = "lighter";
    const m = Math.min(w, h);
    for (let z = 3; z >= 0; z--) {
      pen.strokeStyle = css(tint[z], 0.85);
      pen.lineWidth = m * (0.012 + 0.03 * soft[z]);
      pen.beginPath();
      for (let a = 0; a <= 180; a++) {
        const q = (a / 180) * 2 * Math.PI,
          r =
            m *
            (0.11 + z * 0.09 + 0.05 * soft[z] * Math.sin(q * (5 + z * 2) + t * (z % 2 ? 1.4 : -1.4)) + 0.035 * punch);
        pen[a ? "lineTo" : "moveTo"](w / 2 + r * Math.cos(q), h / 2 + r * Math.sin(q));
      }
      pen.stroke();
    }
  },
  Sparks(w, h, t, dt) {
    pen.globalCompositeOperation = "lighter";
    for (let z = 0; z < 4; z++)
      if (dots.length < 700 && Math.random() < soft[z] * 0.9 + (punch > 0.9 ? 1 : 0))
        for (let k = 0; k < (punch > 0.9 ? 9 : 2); k++)
          dots.push({
            x: ((z + Math.random()) * w) / 4,
            y: h,
            vx: (Math.random() - 0.5) * w * 0.12,
            vy: -h * (0.45 + Math.random() * 0.75 * (0.5 + soft[z])),
            c: tint[z],
            life: 1,
          });
    dots = dots.filter((d) => (d.life -= dt * 0.55) > 0);
    for (const d of dots) {
      d.x += d.vx * dt;
      d.y += d.vy * dt;
      d.vy += h * 0.55 * dt;
      pen.fillStyle = css(d.c, d.life);
      pen.beginPath();
      pen.arc(d.x, d.y, (w / 420) * (1 + 2 * d.life), 0, 7);
      pen.fill();
    }
  },
};
function drawShow(now) {
  if (!style) return;
  const w = stage.width,
    h = stage.height,
    t = now / 1000,
    dt = Math.min(0.05, t - (drawShow.t || t));
  drawShow.t = t;
  if (live)
    for (let i = 0; i < 4; i++) {
      soft[i] += (live.b[i] - soft[i]) * 0.22;
      tint[i] = tint[i].map((v, k) => v + (live.z[i][k] - v) * 0.15);
    }
  if (live) punch = Math.max(punch * 0.9, live.p);
  pen.globalCompositeOperation = "source-over";
  pen.fillStyle = `rgba(4,5,8,${style === "Sparks" ? 0.3 : 0.45})`;
  pen.fillRect(0, 0, w, h);
  SHOWS[style](w, h, t, dt);
  requestAnimationFrame(drawShow);
}
async function startShow(name) {
  if (S.mode !== "sound") set({mode: "sound", on: true});
  stage.hidden = false;
  stage.width = innerWidth;
  stage.height = innerHeight;
  const run = !style;
  style = name;
  try {
    await stage.requestFullscreen();
    stage.width = innerWidth;
    stage.height = innerHeight;
  } catch {
    /* it still fills the window */
  }
  if (run) requestAnimationFrame(drawShow);
}
const endShow = () => {
  style = "";
  stage.hidden = true;
  dots = [];
};
document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement) endShow();
});
addEventListener("resize", () => {
  if (style) {
    stage.width = innerWidth;
    stage.height = innerHeight;
  }
});
stage.onclick = () => (document.fullscreenElement ? document.exitFullscreen() : endShow());
for (const n of Object.keys(SHOWS)) $("styles").append(el("button", {textContent: n, onclick: () => startShow(n)}));

// My day ---------------------------------------------------------------------
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
  chosen = new Set([0, 1, 2, 3, 4, 5, 6]);
DAYS.forEach((d, i) => {
  const b = el("button", {
    type: "button",
    textContent: d,
    ariaPressed: "true",
    onclick: () => {
      chosen.has(i) ? chosen.delete(i) : chosen.add(i);
      b.setAttribute("aria-pressed", chosen.has(i));
    },
  });
  $("weekdays").append(b);
});
const doing = (d) =>
  d === "off" ? "Lights off" : d.startsWith("mode:") ? nameOf(d.slice(5)) : "Profile " + d.slice(8);
const spanOf = (d) =>
  d.length === 7
    ? "every day"
    : d.join() === "0,1,2,3,4"
      ? "Monday to Friday"
      : d.join() === "5,6"
        ? "weekends"
        : d.map((i) => DAYS[i]).join(", ");
$("addEntry").onsubmit = async (e) => {
  e.preventDefault();
  const list = [...S.schedule, {at: $("at").value, days: [...chosen].sort(), do: $("does").value}].sort((a, b) =>
    a.at < b.at ? -1 : 1,
  );
  if (await post("set", {schedule: list})) toast("Added to your day.");
};
$("townForm").onsubmit = async (e) => {
  e.preventDefault();
  const d = await post("town", {name: $("town").value});
  if (d) {
    $("town").value = "";
    toast(d.settings.place.name ? "Town set to " + d.settings.place.name : "Town removed.");
  }
};
$("smart").onclick = () => set({smart_sleep: !S.smart_sleep});
const SIGHT = {all: "All colours", redgreen: "Red-green", blueyellow: "Blue-yellow"},
  sightButtons = Object.entries(SIGHT).map(([k, t]) => {
    const b = el("button", {textContent: t, onclick: () => set({sight: k})});
    $("sight").append(b);
    return [k, b];
  });
function renderDay() {
  const key = JSON.stringify([S.schedule, Object.keys(S.profiles)]);
  if (key !== renderDay.key) {
    renderDay.key = key;
    $("entries").replaceChildren(
      ...S.schedule.map((x, i) =>
        el(
          "li",
          {},
          el(
            "div",
            {className: "entry"},
            el("b", {textContent: x.at}),
            " " + doing(x.do),
            el("span", {textContent: spanOf(x.days)}),
          ),
          el("button", {
            className: "quiet",
            textContent: "Delete",
            ariaLabel: `Delete ${x.at} ${doing(x.do)}`,
            onclick: () => set({schedule: S.schedule.filter((_, j) => j !== i)}),
          }),
        ),
      ),
    );
    const keep = $("does").value;
    $("does").replaceChildren(
      ...Object.keys(S.profiles).map((n) => el("option", {value: "profile:" + n, textContent: "Profile " + n})),
      ...Object.keys(AI)
        .concat(Object.keys(FX))
        .map((m) => el("option", {value: "mode:" + m, textContent: nameOf(m)})),
      el("option", {value: "off", textContent: "Lights off"}),
    );
    if (keep) $("does").value = keep;
    $("planText").textContent = S.schedule.length
      ? "Changes happen at these times while the app is running."
      : "Set looks for study, gaming and sleep. Save a profile on the Lights page first if you want your own colours.";
  }
  $("skyText").textContent = info.sky.place
    ? `${info.sky.place}. Leave the box empty and press Save to remove it.`
    : "Used for the real sunrise, sunset and weather. The town's name goes to Open-Meteo, and nothing else about you does.";
  $("smart").setAttribute("aria-checked", S.smart_sleep);
  const z = info.sleep;
  $("sleepText").textContent = !S.smart_sleep
    ? `Off. The keys go dark after ${S.idle_minutes} minutes without a key or mouse.`
    : !S.idle_minutes
      ? "“Sleep after” is set to 0, so the keys stay on unless Windows is locked."
      : `Dims after ${z.patience} seconds without a key or mouse, goes dark after ${S.idle_minutes} minutes, and stays on while you watch or play. ${z.learned < 10 ? "It is still learning how long your pauses are." : `That time comes from your last ${z.learned} pauses.`} With the webcam on, it also notices when you leave.`;
  sightButtons.forEach(([k, b]) => b.setAttribute("aria-pressed", S.sight === k));
}

// Countdown, calendar, phone and plugins -------------------------------------
const count = (m) => post("count", {seconds: m * 60});
$("countForm").onsubmit = (e) => {
  e.preventDefault();
  count(+$("minutes").value);
};
$("countStop").onclick = () => post("count");
for (const m of [1, 5, 15, 30, 60])
  $("counts").append(el("button", {textContent: m + " min", onclick: () => count(m)}));
$("calForm").onsubmit = async (e) => {
  e.preventDefault();
  if ($("calUrl").value && (await post("calendar", {url: $("calUrl").value}))) {
    $("calUrl").value = "";
    toast("Saved. Reading your calendar now.");
  }
};
$("calOff").onclick = () => post("calendar", {url: ""});
$("remind").onchange = () => set({remind_minutes: +$("remind").value || 10});
$("phoneOn").onclick = () => set({remote: !S.remote});
$("phoneNew").onclick = async () => {
  if (await post("remote")) toast("The old code stops working in a moment.");
};
$("phoneUrl").onclick = () => $("phoneUrl").select();
let reading = null;
const plug = (d, file) => post("plugin", {do: d, file, ...(d === "allow" ? {sum: reading.sum} : {})});
async function readPlugin(file) {
  const d = await plug("read", file);
  if (!d) return;
  reading = {file, sum: d.result.sum};
  $("sourceName").textContent = file;
  $("sourceText").textContent = d.result.source;
  $("source").hidden = false;
  $("trust").focus();
}
$("trust").onclick = async () => {
  if (await plug("allow", reading.file)) {
    $("source").hidden = true;
    toast("It's on your keys now.");
  }
};
$("noTrust").onclick = () => {
  $("source").hidden = true;
};
$("plugFolder").onclick = () => plug("folder");
$("plugFile").onchange = async () => {
  const f = $("plugFile").files[0];
  if (f && (await post("plugin", {do: "add", file: f.name, source: await f.text()}))) readPlugin(f.name);
  $("plugFile").value = "";
};
function renderExtras() {
  const c = info.countdown,
    k = info.calendar,
    r = info.remote,
    two = (n) => String(n).padStart(2, "0");
  $("countText").textContent = !c.on
    ? "The keys fill from left to right, then celebrate when time is up."
    : c.left
      ? `${Math.floor(c.left / 60)}:${two(c.left % 60)} left`
      : "Time is up!";
  $("countStop").hidden = !c.on;
  $("calText").textContent =
    k.error ||
    (!k.set
      ? "The keys glow purple before a meeting or class. Paste your calendar's private address once."
      : k.next
        ? `Next: ${k.next.title} at ${k.next.at}.`
        : "Connected. Nothing in the next day.");
  $("calText").className = k.error ? "err" : "";
  $("calForm").hidden = k.set;
  $("calOff").hidden = $("before").hidden = !k.set;
  if (document.activeElement !== $("remind")) $("remind").value = S.remind_minutes;
  $("phoneOn").setAttribute("aria-checked", S.remote);
  $("phoneText").textContent = !S.remote
    ? "Off. Turn it on to change the lights from a phone on the same Wi-Fi. Use it at home, not on public Wi-Fi."
    : r.error ||
      (r.on
        ? "Scan this with your phone's camera. If Windows asks, allow private networks. The phone can only change lights."
        : "Starting…");
  $("phoneText").className = S.remote && r.error ? "err" : "";
  $("phoneBox").hidden = !r.on;
  if (r.url !== renderExtras.url) {
    renderExtras.url = $("phoneUrl").value = r.url;
    const q = $("qr"),
      g = q.getContext("2d"),
      n = r.rows.length;
    q.width = q.height = (n + 8) * 6;
    g.fillStyle = "#fff";
    g.fillRect(0, 0, q.width, q.height);
    g.fillStyle = "#000";
    r.rows.forEach((row, y) =>
      [...row].forEach((v, x) => {
        if (v === "1") g.fillRect((x + 4) * 6, (y + 4) * 6, 6, 6);
      }),
    );
  }
  const key = JSON.stringify([info.plugins, S.plugin, S.mode === "plugin"]);
  if (key !== renderExtras.key) {
    renderExtras.key = key;
    $("plugList").replaceChildren(
      ...info.plugins.map((p) =>
        el(
          "li",
          {},
          el(
            "div",
            {className: "entry"},
            p.file,
            el("span", {
              className: p.error ? "err" : "",
              textContent:
                p.error ||
                (p.changed
                  ? "The file changed, so it is off"
                  : p.on
                    ? S.mode === "plugin" && S.plugin === p.file
                      ? "Playing"
                      : "On"
                    : "Off"),
            }),
          ),
          ...(p.on
            ? [
                el("button", {textContent: "Play", ariaLabel: "Play " + p.file, onclick: () => plug("play", p.file)}),
                el("button", {
                  className: "quiet",
                  textContent: "Turn off",
                  ariaLabel: "Turn off " + p.file,
                  onclick: () => plug("forbid", p.file),
                }),
              ]
            : [
                el("button", {
                  textContent: "Read and turn on",
                  ariaLabel: "Read and turn on " + p.file,
                  onclick: () => readPlugin(p.file),
                }),
              ]),
        ),
      ),
    );
  }
}
drawGrid();
if (info) renderPages();
