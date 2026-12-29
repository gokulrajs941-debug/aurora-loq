"use strict";
const $ = (id) => document.getElementById(id),
  KEY = location.hash.slice(1);
const MODES = {
  autopilot: "Autopilot",
  sound: "Music",
  screen: "Screen",
  habits: "Habits",
  typing: "Typing",
  game: "Game",
  system: "System",
  sky: "Sky",
  apps: "App colours",
  static: "Static",
  breathe: "Breathe",
  wave: "Wave",
  rainbow: "Rainbow",
  aurora: "Aurora",
  scanner: "Scanner",
  fire: "Fire",
  rain: "Rain",
  heartbeat: "Heartbeat",
};
let S = null,
  busy = 0;
async function send(d = {}) {
  try {
    const r = await fetch("/api", {method: "POST", headers: {"X-Key": KEY}, body: JSON.stringify(d)}),
      a = await r.json();
    if (!r.ok) throw Error(a.error);
    S = a;
    draw();
  } catch (e) {
    $("status").textContent = /fetch|load|network/i.test(e.message)
      ? "Can't reach the laptop. Is it on, and on the same Wi-Fi?"
      : e.message;
  }
}
const act = (d) => {
  busy = Date.now() + 800;
  return send(d);
};
const button = (box, text, on) => {
  const b = document.createElement("button");
  b.textContent = text;
  b.onclick = on;
  $(box).append(b);
  return b;
};
const modes = Object.entries(MODES).map(([m, t]) => [m, button("modes", t, () => act({do: "set", mode: m, on: true}))]);
for (const h of ["ff0000", "ff6a00", "ffd000", "00e050", "00d8ff", "1040ff", "a000ff", "ff2090", "ffffff", "ff9040"]) {
  const c = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)),
    b = button("colours", "", () => act({do: "set", mode: "static", colors: [c, c, c, c], on: true}));
  b.style.background = "#" + h;
  b.ariaLabel = "Colour #" + h;
}
$("power").onclick = () => act({do: "set", on: !S.on});
$("bright").onchange = () => act({do: "set", brightness: +$("bright").value});
$("ask").onsubmit = async (e) => {
  e.preventDefault();
  $("status").textContent = "Thinking…";
  await act({do: "look", text: $("text").value});
};
function draw() {
  $("power").setAttribute("aria-checked", S.on);
  [...$("keys").children].forEach((k, i) => {
    k.style.background = `rgb(${S.shown[i].join()})`;
  });
  $("status").textContent = S.on ? (S.mode === "custom" ? S.custom : MODES[S.mode] || S.mode) : "Lights are off";
  if (document.activeElement !== $("bright")) $("bright").value = S.brightness;
  modes.forEach(([m, b]) => b.setAttribute("aria-pressed", S.mode === m));
  const key = JSON.stringify([S.profiles, S.customs]);
  if (key !== draw.key) {
    draw.key = key;
    $("mine").replaceChildren();
    $("mineTitle").hidden = !S.profiles.length && !S.customs.length;
    for (const n of S.profiles) button("mine", n, () => act({do: "profile", name: n}));
    for (const n of S.customs) button("mine", n, () => act({do: "set", custom: n, on: true}));
  }
}
send();
setInterval(() => {
  if (!document.hidden && Date.now() > busy) send();
}, 1500);
