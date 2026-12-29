"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const e = Object.assign(document.createElement(tag), props);
  e.append(...kids);
  return e;
};
const KEY = location.hash.slice(1);

const AI = {
  autopilot: ["Autopilot", "Picks the best AI mode for what you're doing"],
  sound: ["Music", "Lights on the beat, colours from the song's mood"],
  screen: ["Screen", "Follows the colours of your game or film"],
  habits: ["Habits", "Uses the colours you taught it for this moment"],
  typing: ["Typing", "Reacts to your speed and rhythm"],
  game: ["Game", "Your look for each game, plus blasts and low health"],
  system: ["System", "Heat, load, memory and battery"],
  webcam: ["Webcam", "Colours from your expression, and hand signs"],
  sky: ["Sky", "The sun and weather where you are"],
  apps: ["App colours", "Matches the app you're using"],
};
const FX = {
  static: "Static",
  breathe: "Breathe",
  wave: "Wave",
  rainbow: "Rainbow",
  aurora: "Aurora",
  scanner: "Scanner",
  fire: "Fire",
  rain: "Rain",
  heartbeat: "Heartbeat",
  cpu: "CPU meter",
};
const OWN = ["static", "breathe", "wave", "aurora", "scanner", "rain", "heartbeat"];
const DIALS = [
  ["brightness", "Brightness", 0, 1, 0.02, "%", 1],
  ["speed", "Effect speed", 0.1, 3, 0.1, "x", 1],
  ["saturation", "Colour depth", 0, 1.6, 0.05, "%", 1],
  ["smoothing", "Smoothness", 0, 4, 0.1, "x", 1],
  ["sensitivity", "Music reaction", 0.2, 3, 0.1, "x", 1],
  ["idle_minutes", "Sleep after", 0, 60, 1, "m", 5],
  ["boost", "Boost", 0, 1, 0.05, "%", 0.7],
  ["floor", "Minimum glow", 0, 0.6, 0.02, "%", 0.12],
  ["flash", "Beat flash", 0, 1, 0.05, "%", 0.5],
];
const SCENES = {
  Ocean: ["0040ff", "0090ff", "00d0e0", "00ffb0"],
  Sunset: ["ff2a00", "ff6a00", "ff2060", "9020ff"],
  Forest: ["00a020", "40ff30", "a0e000", "00b070"],
  Neon: ["ff0080", "a000ff", "00e0ff", "00ff70"],
  Lava: ["ff0000", "ff4000", "ff9000", "ff1000"],
  Ice: ["ffffff", "a0e0ff", "50b0ff", "c0d0ff"],
  Candy: ["ff60a0", "ffb060", "80ffc0", "80a0ff"],
  Night: ["802000", "601000", "601000", "802000"],
};
const MOODS = {
  quiet: "Quiet",
  speech: "Someone talking",
  calm: "Calm music",
  warm: "Warm, happy music",
  energetic: "Energetic music",
  action: "Action sounds",
  nature: "Nature sounds",
};

let live = null,
  S = null,
  info = null,
  hold = 0;

function toast(text) {
  $("toast").textContent = text;
  $("toast").classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => $("toast").classList.remove("show"), 2600);
}
async function post(path, body = {}, quiet) {
  try {
    const r = await fetch("/api/" + path, {method: "POST", headers: {"X-Key": KEY}, body: JSON.stringify(body)});
    const d = await r.json();
    if (!r.ok) throw Error(d.error);
    return d;
  } catch (e) {
    if (quiet) return {error: e.message};
    toast(e.message === "Failed to fetch" ? "Aurora LOQ isn't running. Start it again." : e.message);
    return null;
  }
}
// Send only the newest value while a slider moves.
let queued = {},
  sending = false;
async function set(changes) {
  Object.assign(queued, changes);
  Object.assign(S, changes);
  hold = Date.now() + 600;
  render();
  if (sending) return;
  sending = true;
  while (Object.keys(queued).length) {
    const q = queued;
    queued = {};
    await post("set", q);
  }
  sending = false;
}

// keyboard drawing: [label, width] rows, coloured by where the key sits. Clicking a key picks its zone.
let zone = 0;
const ROWS = [
  "Esc F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12 Ins Prt Del Home End PgUp PgDn",
  "` 1 2 3 4 5 6 7 8 9 0 - = Bksp:1.9 _:.25 Num / * -",
  "Tab:1.45 Q W E R T Y U I O P [ ] \\:1.45 _:.25 7 8 9 +",
  "Caps:1.75 A S D F G H J K L ; ' Enter:2.15 _:.25 4 5 6 +",
  "Shift:2.25 Z X C V B N M , . / Shift:1.6 ↑:1.05 _:.25 1 2 3 Ent",
  "Ctrl Fn Win Alt Space:5.6 Alt Ctrl _:1.2 ← ↓ → _:.25 0:2 . Ent",
];
for (const [n, row] of ROWS.entries()) {
  const keys = row.split(" ").map((k) => {
    const m = k.match(/^(.+?):([\d.]+)$/);
    return m ? [m[1], +m[2]] : [k, 1];
  });
  const total = keys.reduce((a, k) => a + k[1], 0);
  let x = 0;
  const line = el("div", {className: n ? "krow" : "krow f"});
  for (const [label, w] of keys) {
    const k = el("div", {className: label === "_" ? "blank" : "key", textContent: label === "_" ? "" : label});
    k.style.setProperty("--w", w);
    const z = Math.min(3, Math.floor(((x + w / 2) / total) * 4));
    k.style.setProperty("--c", `var(--z${z})`);
    k.dataset.z = z;
    if (label !== "_") k.onclick = () => pickZone(z);
    x += w;
    line.append(k);
  }
  $("board").append(line);
}
const hex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
const hsv = (h, s, v) =>
  [5, 3, 1].map((n) => {
    const k = (n + h * 6) % 6;
    return Math.round(255 * v * (1 - s * Math.max(0, Math.min(k, 4 - k, 1))));
  });
function toHsv([r, g, b]) {
  const v = Math.max(r, g, b),
    d = v - Math.min(r, g, b);
  const h = !d ? 0 : v === r ? ((g - b) / d + 6) % 6 : v === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [h / 6, v ? d / v : 0, v / 255];
}
// Choosing colours in a mode that makes its own switches to Static, so the choice shows.
const paint = (colors) => set(OWN.includes(S.mode) ? {colors} : {colors, mode: "static"});
const paintZone = (c) => paint(S.colors.map((z, i) => (i === zone ? c : [...z])));

const zoneButtons = [0, 1, 2, 3].map((i) => {
  const dot = el("i"),
    b = el("button", {onclick: () => pickZone(i)}, dot, `Zone ${i + 1}`);
  b.dot = dot;
  $("zones").append(b);
  return b;
});
function pickZone(i) {
  zone = i;
  render();
}
$("exact").oninput = () => paintZone(rgb($("exact").value));
const wheel = $("wheel");
function fromWheel(e) {
  const b = wheel.getBoundingClientRect(),
    x = e.clientX - b.x - b.width / 2,
    y = e.clientY - b.y - b.height / 2;
  paintZone(hsv((Math.atan2(x, -y) / (2 * Math.PI) + 1) % 1, Math.min(1, Math.hypot(x, y) / (b.width / 2)), 1));
}
wheel.onpointerdown = (e) => {
  wheel.setPointerCapture(e.pointerId);
  fromWheel(e);
};
wheel.onpointermove = (e) => {
  if (wheel.hasPointerCapture(e.pointerId)) fromWheel(e);
};

const lamp = () => el("div", {className: "lamp", ariaHidden: "true"}, el("i"), el("i"), el("i"), el("i"));
for (const [name, cs] of Object.entries(SCENES)) {
  const l = lamp(),
    colors = cs.map((c) => rgb("#" + c));
  colors.forEach((c, i) => {
    l.children[i].style.background = hex(c);
  });
  $("scenes").append(el("button", {onclick: () => paint(colors.map((c) => [...c]))}, l, el("b", {textContent: name})));
}
$("shuffle").onclick = () => {
  const h = Math.random(),
    step = [0.08, 0.12, 0.25, 0.33][Math.floor(Math.random() * 4)];
  paint([0, 1, 2, 3].map((i) => hsv((h + i * step) % 1, 0.75 + Math.random() * 0.25, 1)));
};

// Mode buttons carry a small lamp strip that plays the effect before you choose it.
const modeButtons = {},
  lamps = {};
for (const [m, [name, text]] of Object.entries(AI))
  $("ai").append(
    (modeButtons[m] = el(
      "button",
      {onclick: () => set({mode: m})},
      (lamps[m] = lamp()),
      el("b", {textContent: name}),
      el("span", {textContent: text}),
    )),
  );
for (const [m, name] of Object.entries(FX))
  $("fx").append(
    (modeButtons[m] = el("button", {onclick: () => set({mode: m})}, (lamps[m] = lamp()), el("b", {textContent: name}))),
  );
const mul = (c, k) => c.map((v) => v * k),
  sin = (x) => 0.5 + 0.5 * Math.sin(x);
const blend = (cs, p) => {
  p = (((p % 1) + 1) % 1) * cs.length;
  const i = Math.floor(p),
    f = p - i,
    a = cs[i % cs.length],
    b = cs[(i + 1) % cs.length];
  return a.map((v, k) => v + (b[k] - v) * f);
};
const PREVIEW = {
  static: (t, i, c) => c[i],
  breathe: (t, i, c) => mul(c[i], 0.1 + 0.9 * sin(t * 1.6)),
  wave: (t, i, c) => blend(c, i / 4 - t * 0.2),
  rainbow: (t, i) => hsv((i * 0.2 - t * 0.12 + 100) % 1, 1, 1),
  aurora: (t, i, c) => mul(blend(c, i * 0.2 + sin(t * 0.5 + i)), 0.3 + 0.7 * sin(t * 0.8 + i * 2)),
  scanner: (t, i, c) => mul(c[i], Math.exp(-(((i / 3 - sin(t * 2.2)) / 0.22) ** 2))),
  fire: (t, i) => {
    const h = 0.45 + 0.55 * sin(t * 5 + i * 9) * sin(t * 3.1 + i * 4);
    return [255 * h, 115 * h * h, 0];
  },
  rain: (t, i, c) => mul(c[i], 0.08 + 0.92 * Math.exp(-((t + i * 0.7) % (1.3 + 0.4 * i)) * 3)),
  heartbeat: (t, i, c) => {
    const p = t % 1.15;
    return mul(
      c[i],
      0.08 + 0.92 * Math.max(Math.exp(-(((p - 0.12) / 0.07) ** 2)), 0.65 * Math.exp(-(((p - 0.36) / 0.09) ** 2))),
    );
  },
  cpu: (t, i) => mul([0, 200, 150], sin(t) * 4 > i ? 1 : 0.1),
  autopilot: (t, i) => PREVIEW[["sound", "game", "typing", "habits"][Math.floor(t / 2.5) % 4]](t, i),
  game: (t, i) => {
    const p = t % 3;
    return p < 0.5
      ? mul([255, 150, 50], 1 - p)
      : p > 1.8
        ? mul([255, 0, 0], 0.3 + 0.7 * sin(t * 7))
        : [
            [40, 60, 200],
            [80, 40, 200],
            [80, 40, 200],
            [40, 60, 200],
          ][i];
  },
  system: (t, i) =>
    blend(
      [
        [0, 204, 128],
        [153, 230, 0],
        [255, 115, 0],
      ],
      0.05 + 0.25 * sin(t * 0.5 + i * 1.3),
    ),
  sky: (t, i) =>
    blend(
      [
        [10, 14, 90],
        [150, 40, 150],
        [255, 110, 30],
        [120, 200, 255],
        [60, 150, 255],
        [255, 130, 40],
        [120, 40, 150],
      ],
      t * 0.05 + i * 0.03,
    ),
  apps: (t, i) =>
    [
      [
        [0, 122, 204],
        [31, 156, 240],
      ],
      [
        [29, 185, 84],
        [15, 138, 58],
      ],
      [
        [88, 101, 242],
        [64, 78, 237],
      ],
      [
        [234, 67, 53],
        [251, 188, 5],
      ],
    ][Math.floor(t / 1.6) % 4][i > 1 ? 1 : 0],
  webcam: (t, i) =>
    blend(
      [
        [255, 160, 0],
        [255, 60, 110],
        [0, 120, 255],
        [0, 200, 190],
      ],
      t * 0.1 + i * 0.08,
    ),
  sound: (t, i) =>
    mul(
      [
        [255, 0, 76],
        [190, 0, 255],
        [40, 60, 255],
        [0, 216, 255],
      ][i],
      0.2 + 0.8 * sin(t * (4 + i * 1.7) + i) ** 2,
    ),
  screen: (t, i) =>
    blend(
      [
        [20, 90, 200],
        [240, 150, 60],
        [60, 160, 80],
        [180, 60, 90],
      ],
      t * 0.08 + i * 0.13,
    ),
  habits: (t, i) =>
    blend(
      [
        [25, 150, 255],
        [0, 200, 180],
        [255, 100, 30],
        [170, 40, 10],
      ],
      t * 0.06 + i * 0.04,
    ),
  typing: (t, i) =>
    mul(
      blend(
        [
          [0, 215, 150],
          [255, 150, 0],
        ],
        t * 0.1,
      ),
      0.15 + 0.85 * Math.exp(-(((i - ((t * 5) % 7)) / 0.8) ** 2)),
    ),
};
const still = matchMedia("(prefers-reduced-motion:reduce)");
function play() {
  if (!S || document.hidden) return;
  const t = still.matches ? 1 : performance.now() / 1000;
  for (const [m, l] of Object.entries(lamps))
    for (let i = 0; i < 4; i++)
      l.children[i].style.background = `rgb(${PREVIEW[m](t, i, S.colors)
        .map((v) => Math.round(v))
        .join()})`;
}
setInterval(play, 60);

// Rotary dial: drag up or down, arrow keys, mouse wheel when focused, double-click resets.
const svgEl = (t, a) => {
  const e = document.createElementNS("http://www.w3.org/2000/svg", t);
  for (const k in a) e.setAttribute(k, a[k]);
  return e;
};
function dial(box, name, lo, hi, step, reset, on, ring) {
  const arc = "M 21.7 78.3 A 40 40 0 1 1 78.3 78.3";
  const val = svgEl("path", {d: arc, class: "val", pathLength: 100}),
    tick = svgEl("line", {x1: 50, y1: 22, x2: 50, y2: 27, class: "tick"}),
    text = svgEl("text", {x: 50, y: 56});
  const pic = svgEl("svg", {viewBox: "0 0 100 100"});
  pic.append(
    svgEl("path", {d: arc, class: "track"}),
    val,
    svgEl("circle", {cx: 50, cy: 50, r: 30, class: "cap"}),
    tick,
    text,
  );
  const d = el(
    "div",
    {
      className: "dial",
      tabIndex: 0,
      role: "slider",
      ariaLabel: name,
      ariaValueMin: lo,
      ariaValueMax: hi,
      title: "Drag up or down. Double-click to reset.",
    },
    pic,
    el("span", {textContent: name}),
  );
  if (ring) d.style.setProperty("--ring", ring);
  let v = lo,
    from = null;
  const go = (x) => {
    x = Math.min(hi, Math.max(lo, Math.round(x / step) * step));
    x = +x.toFixed(3);
    if (x !== v) on(x);
  };
  d.onpointerdown = (e) => {
    d.setPointerCapture(e.pointerId);
    d.focus();
    from = [e.clientY - e.clientX, v];
  };
  d.onpointermove = (e) => {
    if (from && d.hasPointerCapture(e.pointerId)) go(from[1] + ((from[0] - (e.clientY - e.clientX)) / 180) * (hi - lo));
  };
  d.onpointerup = d.onpointercancel = () => {
    from = null;
  };
  d.ondblclick = () => go(reset);
  d.onkeydown = (e) => {
    const to = {
      ArrowUp: v + step,
      ArrowRight: v + step,
      ArrowDown: v - step,
      ArrowLeft: v - step,
      PageUp: v + step * 5,
      PageDown: v - step * 5,
      Home: lo,
      End: hi,
    }[e.key];
    if (to !== undefined) {
      e.preventDefault();
      go(to);
    }
  };
  d.addEventListener(
    "wheel",
    (e) => {
      if (document.activeElement === d) {
        e.preventDefault();
        go(v - Math.sign(e.deltaY) * step);
      }
    },
    {passive: false},
  );
  box.append(d);
  return (x, label) => {
    v = x;
    const f = (x - lo) / (hi - lo);
    val.setAttribute("stroke-dasharray", `${f * 100} 200`);
    val.style.visibility = f > 0.004 ? "" : "hidden";
    tick.setAttribute("transform", `rotate(${-135 + f * 270} 50 50)`);
    text.textContent = label;
    d.ariaValueNow = x;
    d.ariaValueText = label;
  };
}
const unit = (v, u) =>
  u === "%" ? Math.round(v * 100) + "%" : u === "m" ? (v ? v + "m" : "never") : v.toFixed(1) + "×";
const knobs = DIALS.map(([k, n, lo, hi, st, u, def]) => {
  const up = dial($("dials"), n, lo, hi, st, def, (v) => set({[k]: v}));
  return () => up(S[k], unit(S[k], u));
});
[
  ["Red", "#ff5a4d"],
  ["Green", "#4fd06a"],
  ["Blue", "#5b9bff"],
].forEach(([n, c], i) => {
  const up = dial(
    $("gains"),
    n,
    0.2,
    1,
    0.02,
    1,
    (v) => {
      const g = [...S.gains];
      g[i] = v;
      set({gains: g});
    },
    c,
  );
  knobs.push(() => up(S.gains[i], unit(S.gains[i], "%")));
});
const dirs = [
  [-1, "← Left"],
  [1, "Right →"],
].map(([d, n]) => {
  const b = el("button", {textContent: n, onclick: () => set({direction: d})});
  $("dir").append(b);
  return [d, b];
});

document.addEventListener("keydown", (e) => {
  if (!S || e.ctrlKey || e.altKey || e.metaKey || e.target.closest("input,button,summary")) return;
  if (e.key === " ") {
    e.preventDefault();
    set({on: !S.on});
  } else if (/^[0-9]$/.test(e.key)) set({mode: Object.keys(AI)[e.key - 1]});
});

$("power").onclick = () => set({on: !S.on});
$("same").onclick = () => paint([0, 1, 2, 3].map(() => [...S.colors[zone]]));
$("allow").onclick = () => set({allow_unlisted: true});
$("quit").onclick = async () => {
  if (await post("quit")) {
    source.close();
    $("device").textContent = "Stopped. You can close this window.";
  }
};
function say(text, bad) {
  $("answer").textContent = text;
  $("answer").className = bad ? "err" : "";
}
$("ask").onsubmit = async (e) => {
  e.preventDefault();
  const text = $("say").value.trim();
  if (!text) return;
  say("Thinking…");
  const d = await post("ask", {text}, true);
  if (d.error) say(d.error, true);
  else {
    say(d.said);
    $("say").select();
    hold = 0;
  }
};
const talk = $("talk"),
  hush = () => {
    if (talk.held) {
      talk.held = false;
      post("voice", {do: "stop"});
    }
  };
talk.onpointerdown = (e) => {
  if (info.voice.state === "missing") return;
  talk.setPointerCapture(e.pointerId);
  talk.held = true;
  post("voice", {do: "start"});
};
talk.onpointerup = talk.onpointercancel = hush;
talk.onclick = () => {
  if (info.voice.state === "missing" && !talk.sure) {
    talk.sure = true;
    say("Voice needs a speech model: a 108 MB download from GitHub that uses 124 MB. Press the button again to start.");
  } else if (info.voice.state === "missing") {
    talk.sure = false;
    say("Downloading the speech model.");
    post("voice", {do: "install"});
  }
};
talk.onkeydown = (e) => {
  if (e.key === " " && !e.repeat && info.voice.state === "ready") {
    e.preventDefault();
    talk.held = true;
    post("voice", {do: "start"});
  }
};
talk.onkeyup = (e) => {
  if (e.key === " ") hush();
};
$("update").onclick = () =>
  info.update.state !== "available"
    ? post("update", {do: "check"})
    : info.update.installed
      ? post("update", {do: "install"})
      : window.open(info.update.page, "_blank", "noopener");
$("auto").onclick = () => set({auto_update: !S.auto_update});
$("focusGo").onclick = () => post("focus", {on: !info.focus.phase});
$("work").onchange = () => set({focus_minutes: Math.min(120, Math.max(1, +$("work").value || 25))});
$("rest").onchange = () => set({break_minutes: Math.min(60, Math.max(1, +$("rest").value || 5))});
const alertButtons = {};
for (const [k, name, text] of [
  ["alert_heat", "Too hot", "A slow glow from the middle when the processor or graphics chip stays very hot"],
  ["alert_battery", "Low battery", "Two quick blinks at 20, 10 and 5 percent"],
  ["downloads", "Download finished", "The keys fill up in green when a big browser download ends"],
  ["alert_notify", "New notification", "A light runs across the keys. Off during focus time"],
]) {
  const b = (alertButtons[k] = el(
    "button",
    {className: "switch", role: "switch", ariaLabel: name, onclick: () => set({[k]: !S[k]})},
    el("i"),
  ));
  $("alertList").append(el("div", {className: "opt"}, el("div", {}, name, el("span", {textContent: text})), b));
}
$("hot").onclick = () => set({hotkeys: !S.hotkeys});
$("teach").onclick = async () => {
  if (await post("teach")) toast("Learned. It will use this look at moments like this one.");
};
$("undo").onclick = async () => {
  if (await post("undo")) toast("Last example removed.");
};
$("save").onsubmit = async (e) => {
  e.preventDefault();
  if (await post("profile", {action: "save", name: $("pname").value})) $("pname").value = "";
};

function bar(name, v, text, fill) {
  const i = el("i");
  i.style.setProperty("--v", Math.round(v * 100) + "%");
  if (fill) i.style.setProperty("--fill", fill);
  return el(
    "div",
    {className: "bar"},
    el("span", {textContent: name, title: name}),
    i,
    el("span", {textContent: text}),
  );
}
const meters = ["Bass", "Low", "High", "Treble"].map((n, i) => {
  const m = el("i");
  m.style.setProperty("--c", `var(--z${i})`);
  m.style.setProperty("--v", "0%");
  return el("div", {}, m, n);
});
const meterBox = el("div", {className: "meters"}, ...meters);

const gameText = el("p"),
  gameList = el("ul"),
  gameBars = el("div"),
  gameSave = el("button", {
    textContent: "Save this look for the game",
    onclick: async () => {
      if (await post("game", {action: "save"})) toast("Saved. The keys use this look whenever that game is in front.");
    },
  });
const nice = (exe) => exe.replace(/[-_.]+/g, " ").replace(/(^| )\w/g, (c) => c.toUpperCase());

const SIGNS = {
  fist: "a fist",
  palm: "an open hand",
  thumb_up: "a thumb up",
  thumb_down: "a thumb down",
  victory: "a V sign",
  point: "a pointing finger",
  love: "a love sign",
};
const camButton = el("button", {className: "main", onclick: () => post("camera", {on: !info.camera.on})});
const appSave = el("button", {
    textContent: "Use my zone colours for this app",
    onclick: async () => {
      if (await post("app", {action: "save"})) toast("Saved for that app.");
    },
  }),
  appList = el("ul");
const WEATHER = {clear: "clear", cloudy: "cloudy", rain: "rain", storm: "a thunderstorm", snow: "snow", fog: "fog"};
const LIVE = {
  countdown() {
    const c = info.countdown;
    return [
      "Countdown",
      c.left ? `${Math.ceil(c.left / 60)} min left. The keys fill from left to right.` : "Time is up!",
      [
        bar(
          "Time",
          c.length ? 1 - c.left / c.length : 0,
          `${Math.floor(c.left / 60)}:${String(c.left % 60).padStart(2, "0")}`,
        ),
      ],
    ];
  },
  plugin() {
    const p = info.plugins.find((x) => x.file === S.plugin);
    return [
      "Plugin",
      p && p.error
        ? `${S.plugin} stopped: ${p.error}`
        : `Playing ${S.plugin}. You find plugins on the Effect maker page.`,
      [],
      p && p.error,
    ];
  },
  sky() {
    const s = info.sky,
      up = s.sun > 0 ? `The sun is ${s.sun}° above the horizon` : `The sun is ${-s.sun}° below the horizon`;
    return [
      s.place || "Sky",
      s.error ||
        (s.place
          ? `${up}. The weather is ${WEATHER[s.weather]}${s.temp == null ? "" : `, ${Math.round(s.temp)}°C`}. Weather data by Open-Meteo.com.`
          : "It uses the clock only. Choose your town on the My day page to follow the real sun and weather."),
      [],
      s.error,
    ];
  },
  apps() {
    const mine = Object.keys(S.apps),
      exe = info.app;
    appSave.hidden = !exe;
    if (appList.dataset.n !== mine.join()) {
      appList.dataset.n = mine.join();
      appList.replaceChildren(
        ...mine.map((n) =>
          el(
            "li",
            {},
            el("button", {textContent: nice(n), onclick: () => paint(S.apps[n].map((c) => [...c]))}),
            el("button", {
              className: "quiet",
              textContent: "Forget",
              onclick: () => post("app", {action: "forget", name: n}),
            }),
          ),
        ),
      );
    }
    return [
      exe ? nice(exe) : "App colours",
      "Known apps have a ready look. For any other app, the colours come from its icon.",
      [appSave, appList],
    ];
  },
  game() {
    const g = info.game,
      saved = Object.keys(S.games);
    gameBars.replaceChildren(
      bar("Low health", g.danger, Math.round(g.danger * 100) + "%"),
      bar("Blast", g.blast, Math.round(g.blast * 100) + "%"),
    );
    gameText.textContent = g.exe ? `Last program in front: ${nice(g.exe)}.` : "Open a game, then come back here.";
    gameSave.hidden = !g.exe;
    if (gameList.dataset.n !== saved.join()) {
      gameList.dataset.n = saved.join();
      gameList.replaceChildren(
        ...saved.map((n) =>
          el(
            "li",
            {},
            el("button", {textContent: nice(n), onclick: () => paint(S.games[n].colors.map((c) => [...c]))}),
            el("button", {
              className: "quiet",
              textContent: "Forget",
              onclick: () => post("game", {action: "delete", name: n}),
            }),
          ),
        ),
      );
    }
    return [
      "Game",
      g.error ||
        "Uses your saved look for a game, or the screen's colours. Explosions flash, and red screen edges make the keys pulse. Every game shows damage differently, so low health won't work in all of them.",
      [gameBars, gameText, gameSave, gameList],
      g.error,
    ];
  },
  system() {
    const s = info.system,
      pc = (v) => (v == null ? "–" : Math.round(v * 100) + "%"),
      deg = (v) => (v == null ? "" : ` ${Math.round(v)}°`);
    return [
      "Your laptop now",
      "Left to right: processor, graphics, memory, battery. Green is easy, red is hard at work or nearly empty.",
      [
        bar("Processor" + deg(s.cpu_temp), s.cpu || 0, pc(s.cpu)),
        bar("Graphics" + deg(s.gpu_temp), s.gpu || 0, pc(s.gpu)),
        bar("Memory", s.memory || 0, pc(s.memory)),
        bar(
          s.plugged ? "Battery, charging" : "Battery",
          (s.battery || 0) / 100,
          s.battery == null ? "–" : s.battery + "%",
        ),
      ],
    ];
  },
  focus() {
    return [
      "Focus timer",
      info.focus.phase === "rest"
        ? "Break time. Stand up and look at something far away."
        : "Calm light while you work. The zones go dark one by one as the time runs down.",
      [],
    ];
  },
  sound() {
    const s = info.sound;
    return [
      (["calm", "warm", "energetic"].includes(s.mood) && s.feel
        ? `${s.feel[0].toUpperCase() + s.feel.slice(1)} music`
        : MOODS[s.mood]) + (s.sure > 0.25 ? `, ${s.bpm} beats a minute` : ""),
      s.error ||
        (s.ms
          ? `YAMNet, a deep neural network, recognises 521 kinds of sound. The colours come from the song's mood, its key${s.key ? ` (probably ${s.key})` : ""} and its tempo.`
          : "Starting the sound model."),
      [meterBox, ...s.top.map(([n, v]) => bar(n, v, Math.round(v * 100) + "%"))],
      s.error,
    ];
  },
  screen() {
    const s = info.screen,
      strips = el("div", {className: "strips"});
    for (const z of s.detail) {
      const d = el("div");
      for (const [r, g, b, w] of z) {
        const c = el("span");
        c.style.background = `rgb(${r},${g},${b})`;
        c.style.flex = Math.max(w, 0.02);
        d.append(c);
      }
      strips.append(d);
    }
    return [
      "Colours found on screen",
      s.error || "Clustering finds the main colours in each quarter of the screen. The top one lights that zone.",
      [strips],
      s.error,
    ];
  },
  habits() {
    const h = info.habits,
      c = info.context;
    const t = `Right now it sees: ${String(Math.floor(c.hour)).padStart(2, "0")}:00, ${c.app === "other" ? "no known app" : c.app + " app"}, CPU ${Math.round(c.cpu * 100)}%${c.battery ? ", on battery" : ""}.`;
    const max = Math.max(...h.loss, 1e-6),
      pts = h.loss.map((v, i) => `${(i / (h.loss.length - 1)) * 300},${104 - (v / max) * 98}`).join(" ");
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 300 110");
    svg.setAttribute("preserveAspectRatio", "none");
    const line = document.createElementNS(svg.namespaceURI, "polyline");
    line.setAttribute("points", pts);
    line.setAttribute("fill", "none");
    line.setAttribute("stroke", "currentColor");
    line.setAttribute("stroke-width", "2");
    line.setAttribute("vector-effect", "non-scaling-stroke");
    svg.append(line);
    return ["Your colour habits", t, [svg, el("p", {textContent: "Training error, falling as the network learns."})]];
  },
  webcam() {
    const c = info.camera,
      face = {smile: "a smile", surprise: "a surprised face", frown: "a frown", calm: "a calm face"}[c.face];
    camButton.textContent = c.on ? "Turn the webcam off" : "Turn the webcam on";
    return [
      "Webcam",
      c.error ||
        (!c.on
          ? "The webcam is off. It opens only when you turn it on here, and it is always off after a restart. Pictures stay in this laptop's memory and are never saved."
          : !c.live
            ? "Starting the webcam…"
            : `It sees ${face || "no face"}${c.sign && c.sign !== "none" ? ` and ${SIGNS[c.sign] || "a hand"}` : c.sign ? " and a hand" : ""}. It reads the shape of a face, not what you feel.`),
      [camButton],
      c.error,
    ];
  },
  typing() {
    const t = info.typing;
    return [
      `${t.rate} keys per second`,
      `Your normal pace is about ${t.normal}. It learns that while you type, and never keeps which keys you press.`,
      [
        bar("Energy", t.energy, Math.round(t.energy * 100) + "%"),
        bar("Steady rhythm", t.steady, Math.round(t.steady * 100) + "%"),
      ],
    ];
  },
  cpu() {
    const c = info.context.cpu;
    return [
      "CPU meter",
      "More zones light up as the processor works harder.",
      [bar("Processor", c, Math.round(c * 100) + "%")],
    ];
  },
};

function render() {
  if (!S || !info) return;
  const d = info.device;
  $("device").textContent = info.error
    ? "Problem: " + info.error
    : d.state === "connected"
      ? `${d.name} connected`
      : d.name + (d.detail ? ". " + d.detail : "");
  $("allow").hidden = d.state !== "unlisted";
  $("power").setAttribute("aria-checked", S.on);
  for (const [m, b] of Object.entries(modeButtons)) b.setAttribute("aria-pressed", m === S.mode);
  zoneButtons.forEach((b, i) => {
    b.setAttribute("aria-pressed", i === zone);
    b.dot.style.background = hex(S.colors[i]);
  });
  document.querySelectorAll(".key").forEach((k) => k.classList.toggle("sel", +k.dataset.z === zone));
  if (document.activeElement !== $("exact") || Date.now() > hold) $("exact").value = hex(S.colors[zone]);
  const [h, sat] = toHsv(S.colors[zone]),
    a = h * 2 * Math.PI;
  wheel.firstChild.style.left = 50 + Math.sin(a) * sat * 50 + "%";
  wheel.firstChild.style.top = 50 - Math.cos(a) * sat * 50 + "%";
  wheel.firstChild.style.background = hex(S.colors[zone]);
  dirs.forEach(([d, b]) => b.setAttribute("aria-pressed", d === S.direction));
  knobs.forEach((f) => f());

  const active = ["focus", "countdown"].includes(info.active) || S.mode === "autopilot" ? info.active : S.mode;
  const [title, text, body, bad] = LIVE[active]
    ? LIVE[active]()
    : [
        FX[active] || "",
        OWN.includes(active)
          ? "This effect uses your four zone colours. Click a key to pick its zone, then choose a colour."
          : "This effect makes its own colours.",
        [],
      ];
  $("liveTitle").textContent = title;
  $("liveText").textContent =
    (S.mode === "autopilot" && AI[active] && info.why ? `Autopilot chose ${AI[active][0]} because ${info.why}. ` : "") +
    text;
  $("liveText").className = bad ? "err" : "";
  const now = [...$("liveBody").childNodes];
  if (now.length !== body.length || now.some((n, i) => n !== body[i])) $("liveBody").replaceChildren(...body);

  if (window.renderPages) renderPages();
  const v = info.voice,
    f = info.focus;
  if (v) {
    $("talk").textContent = {
      missing: "Set up voice",
      downloading: `Downloading ${Math.round(v.progress * 100)}%`,
      ready: "Hold to speak",
      listening: "Listening…",
      thinking: "Thinking…",
    }[v.state];
    $("talk").classList.toggle("on", v.state === "listening");
    $("talk").style.setProperty(
      "--p",
      (v.state === "downloading" ? v.progress : v.state === "listening" ? v.level : 0) * 100 + "%",
    );
    const spoke = v.error || (v.heard ? `Heard “${v.heard}”. ${v.answer}` : v.answer);
    if (spoke !== render.spoke) {
      render.spoke = spoke;
      if (spoke) say(spoke, v.error);
    }
    const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    $("left").textContent = clock(f.phase ? f.left : S.focus_minutes * 60);
    $("run").style.setProperty("--v", f.phase ? (1 - f.left / f.length) * 100 + "%" : "0%");
    $("run").parentElement.classList.toggle("rest", f.phase === "rest");
    $("focusGo").textContent = f.phase ? "Stop" : "Start";
    $("focusText").textContent =
      f.phase === "rest"
        ? "Break time."
        : f.phase
          ? `Working. ${f.rounds} round${f.rounds === 1 ? "" : "s"} done.`
          : "Work in calm light, then the keys tell you to take a break.";
    for (const [id, k] of [
      ["work", "focus_minutes"],
      ["rest", "break_minutes"],
    ])
      if (document.activeElement !== $(id)) $(id).value = S[k];
    for (const [k, b] of Object.entries(alertButtons)) b.setAttribute("aria-checked", S[k]);
  }
  const u = info.update;
  if (u) {
    $("version").textContent =
      `Aurora LOQ ${u.version}. ` +
      (u.error ||
        {
          idle: "",
          checking: "Looking for updates…",
          latest: "This is the newest version.",
          available: `Version ${u.found} is ready.`,
          downloading: `Downloading version ${u.found}, ${Math.round(u.progress * 100)}%`,
          installing: "Installing. This window closes and a new one opens.",
        }[u.state]);
    $("update").textContent =
      u.state === "available" ? (u.installed ? "Update now" : "Open the download page") : "Check for updates";
    $("update").disabled = ["checking", "downloading", "installing"].includes(u.state);
    $("auto").setAttribute("aria-checked", S.auto_update);
    $("auto").hidden = $("autoText").hidden = !u.installed;
  }
  const hot = info.hotkeys;
  if (hot) {
    const taken = hot.keys.filter((k) => k[2]).map((k) => k[0]);
    $("hot").setAttribute("aria-checked", S.hotkeys);
    $("hotText").textContent = !S.hotkeys
      ? "Shortcuts are off."
      : "Hold Ctrl + Alt and press a key. Works in any app or game." +
        (taken.length ? ` Another program already uses: ${taken.join(", ")}.` : "");
    if (!$("keys").children.length)
      $("keys").append(...hot.keys.flatMap(([k, t]) => [el("dt", {textContent: k}), el("dd", {textContent: t})]));
  }
  const hb = info.habits;
  $("habitText").textContent = hb.busy
    ? "Learning…"
    : hb.count
      ? `${hb.count} example${hb.count > 1 ? "s" : ""} from you.` +
        (hb.fit != null ? ` It reproduces them within ${Math.round(hb.fit * 100)}% on average.` : "")
      : "Set colours you like, then press the button. A small neural network trains on this laptop to remember them for this time and app.";
  $("undo").hidden = !hb.count;
  const names = Object.keys(S.profiles).join("\n");
  if (names !== render.names) {
    render.names = names;
    $("profiles").replaceChildren(
      ...Object.keys(S.profiles).map((n) =>
        el(
          "li",
          {},
          el("button", {textContent: n, onclick: () => post("profile", {action: "apply", name: n})}),
          el("button", {
            className: "quiet",
            textContent: "Delete",
            ariaLabel: "Delete " + n,
            onclick: () => post("profile", {action: "delete", name: n}),
          }),
        ),
      ),
    );
  }
}

const source = new EventSource("/api/stream?k=" + encodeURIComponent(KEY));
source.onmessage = (e) => {
  const d = JSON.parse(e.data);
  live = d;
  if (d.bye) {
    source.close();
    const updating = info && info.update && info.update.state === "installing";
    $("device").textContent = updating ? "Installing the new version…" : "Stopped. You can close this window.";
    if (updating) window.close();
    return;
  }
  d.z.forEach((c, i) => document.documentElement.style.setProperty("--z" + i, c.map((v) => Math.max(v, 22)).join(",")));
  meters.forEach((m, i) => {
    m.firstChild.style.setProperty("--v", d.b[i] * 100 + "%");
  });
  if (d.info) {
    info = d.info;
    if (Date.now() > hold || !S) S = info.settings;
    render();
  }
};
source.onerror = () => {
  $("device").textContent = "Aurora LOQ isn't running. Start it again.";
};
