// Entenmarsch: Im Ruhezustand sitzen die Entchen nebeneinander rechts auf der Statusmeldung.
// Solange die KI liest, laufen sie auf den Oberkanten der Boxen quer über die Seite.
// Mama trägt die Flagge. Die Ebene nimmt keine Klicks an, die App bleibt also normal bedienbar.
import { $ } from "./dom.js";
import { DUCKLING, MOTHER } from "./ducks.js";

const FLAG = '<div class="flag"><span class="flag-cloth"><span class="flag-text">extraktion ongoing</span></span></div>';
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");

const EDGES = ".notice, .panel, .viewer";   // auf diesen Kanten wird gelaufen
const GROUPS = [
  { html: [DUCKLING, DUCKLING, DUCKLING, MOTHER], speed: 110, wait: 0 },   // Mama vorneweg, Tempo in px/s
  { html: [DUCKLING], speed: 190, wait: 2500 },                           // ein Nachzügler rennt hinterher
];

const FAMILY = GROUPS[0];
const SEAT = "health";          // Box, auf der die Familie sitzt
const HOME_SPEED = 220;         // Tempo auf dem Rückweg zum Sitzplatz

let run = 0;          // Nummer des laufenden Marschs, 0 = keiner
let counter = 0;
let ending;           // Timer fürs Beenden
let family = null;    // Familie im Ruhezustand: sitzt oder ist auf dem Weg zum Sitzplatz
const taken = new Map();   // Kante je Gruppe, damit sich die Gruppen nicht überlagern

const sleep = (ms) => new Promise((done) => { setTimeout(done, ms); });

/** Eine gerade sichtbare Kante wählen, die keine Gruppe zuletzt benutzt hat (y in Seitenkoordinaten). */
function pickEdge(group) {
  const visible = [...document.querySelectorAll(EDGES)]
    .map((el) => el.getBoundingClientRect())
    .filter((r) => r.height && r.top > 110 && r.top < innerHeight - 10)
    .map((r) => Math.round(r.top + scrollY));
  const edges = [...new Set(visible)];
  const free = edges.filter((y) => ![...taken.values()].includes(y));
  const choice = free.length ? free : edges;
  const y = choice.length ? choice[Math.floor(Math.random() * choice.length)] : scrollY + innerHeight - 10;
  taken.set(group, y);
  return y;
}

const width = () => $("parade").offsetWidth;
const at = (x, toRight) => `translateX(${x}px) scaleX(${toRight ? 1 : -1})`;

function create(group) {
  const el = document.createElement("div");
  el.className = "walkers";
  el.innerHTML = group.html.map((d) => (d === MOTHER ? `<div class="walker walker-mother">${FLAG}${d}</div>` : `<div class="walker">${d}</div>`)).join("");
  $("parade").append(el);
  return el;
}

const standOn = (el, y) => { el.style.top = `${y - el.offsetHeight}px`; };

/** Von x = from nach x = to laufen. Liefert false, wenn der Weg abgebrochen wurde. */
function walk(el, from, to, speed) {
  const toRight = to > from;
  el.classList.toggle("to-left", !toRight);
  el.style.transform = at(to, toRight);
  const way = el.animate([{ transform: at(from, toRight) }, { transform: at(to, toRight) }], (Math.abs(to - from) / speed) * 1000);
  return way.finished.then(() => true, () => false);
}

/** Linke Kante des Sitzplatzes; stellt die Gruppe zugleich auf die richtige Höhe. */
function seatX(el) {
  const box = $(SEAT).getBoundingClientRect();
  standOn(el, Math.round(box.top + scrollY));
  return Math.round(box.right + scrollX - el.offsetWidth - 14);
}

function sitDown(el) {
  el.classList.remove("to-left");
  el.classList.add("sitting");
  el.style.transform = at(seatX(el), true);
}

async function march(group, id, el = null) {
  await sleep(group.wait);
  for (let toRight = true; run === id; toRight = !toRight) {
    const start = el ? el.getBoundingClientRect().left + scrollX : null;   // steht vom Sitzplatz auf
    if (!el) { el = create(group); standOn(el, pickEdge(group)); }
    el.classList.add("with-flag");
    const outside = -el.offsetWidth;
    const done = await walk(el, start ?? (toRight ? outside : width()), toRight ? width() : outside, group.speed);
    if (!done) return;   // KI-Lauf zu Ende, stop() räumt auf
    el.remove();
    el = null;
  }
}

async function goHome() {
  const el = family = create(FAMILY);
  if (reducedMotion.matches || await walk(el, width(), seatX(el), HOME_SPEED)) sitDown(el);
}

async function start() {
  clearTimeout(ending);
  if (run) return;   // läuft noch, z. B. beim Wechsel zum nächsten Dokument
  const id = run = ++counter;
  const el = family;
  if (reducedMotion.matches) { el?.classList.add("with-flag"); return; }   // stilles Bild: sitzen bleiben, Flagge zeigen
  family = null;
  if (el) {
    const x = el.getBoundingClientRect().left + scrollX;
    el.style.transform = at(x, true);
    el.getAnimations().forEach((a) => a.cancel());
    el.classList.remove("sitting", "to-left");
    el.classList.add("with-flag");
    await sleep(450);   // aufstehen
  }
  if (run === id) GROUPS.forEach((group) => march(group, id, group === FAMILY ? el : null));
}

/** Marsch ausblenden, danach kommt die Familie zurück. Startet gleich das nächste Dokument, laufen die Entchen einfach weiter. */
function stop() {
  if (!run) return;
  clearTimeout(ending);
  ending = setTimeout(async () => {
    run = 0;
    if (reducedMotion.matches) { family?.classList.remove("with-flag"); return; }
    const old = [...$("parade").children];
    old.forEach((el) => el.classList.add("gone"));
    await sleep(400);
    old.forEach((el) => { el.getAnimations().forEach((a) => a.cancel()); el.remove(); });
    if (!run && !family) goHome();
  }, 100);
}

export function setParade(on) { if (on) start(); else stop(); }

export function initParade() {
  family = create(FAMILY);
  sitDown(family);
  // Sitzplatz anpassen, wenn sich das Layout ändert
  const observer = new ResizeObserver(() => { if (family?.classList.contains("sitting")) sitDown(family); });
  observer.observe(document.body);
  observer.observe($(SEAT));
}
