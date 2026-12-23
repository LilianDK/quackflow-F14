// Entenmarsch: Solange die KI liest, laufen Entchen auf den Oberkanten der Boxen quer über die Seite.
// Die Ebene nimmt keine Klicks an, die App bleibt also normal bedienbar.
import { $ } from "./dom.js";
import { DUCKLING, MOTHER } from "./ducks.js";

const EDGES = ".notice, .panel, .viewer";   // auf diesen Kanten wird gelaufen
const GROUPS = [
  { html: [DUCKLING, DUCKLING, DUCKLING, MOTHER], speed: 110, wait: 0 },   // Mama vorneweg, Tempo in px/s
  { html: [DUCKLING], speed: 190, wait: 2500 },                           // ein Nachzügler rennt hinterher
];

let run = 0;          // Nummer des laufenden Marschs, 0 = keiner
let counter = 0;
let ending;           // Timer fürs Aufräumen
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

async function march(group, id) {
  await sleep(group.wait);
  for (let toRight = true; run === id; toRight = !toRight) {
    const el = document.createElement("div");
    el.className = "walkers";
    el.innerHTML = group.html.map((d) => `<div class="walker${d === MOTHER ? " walker-mother" : ""}">${d}</div>`).join("");
    $("parade").append(el);
    el.style.top = `${pickEdge(group) - el.offsetHeight}px`;
    const from = -el.offsetWidth, to = $("parade").offsetWidth;
    const at = (x) => ({ transform: `translateX(${x}px) scaleX(${toRight ? 1 : -1})` });
    const walk = el.animate(toRight ? [at(from), at(to)] : [at(to), at(from)], { duration: ((to - from) / group.speed) * 1000, fill: "both" });
    await walk.finished.catch(() => {});   // abgebrochen, wenn der KI-Lauf endet
    el.remove();
  }
}

export function startParade() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  clearTimeout(ending);
  $("parade").classList.add("on");
  if (run) return;   // läuft noch, z. B. beim Wechsel zum nächsten Dokument
  run = ++counter;
  GROUPS.forEach((group) => march(group, run));
}

/** Ausblenden und danach aufräumen. Startet gleich das nächste Dokument, laufen die Entchen einfach weiter. */
export function stopParade() {
  if (!run) return;
  const layer = $("parade");
  layer.classList.remove("on");
  clearTimeout(ending);
  ending = setTimeout(() => {
    run = 0;
    layer.querySelectorAll(".walkers").forEach((el) => el.getAnimations().forEach((a) => a.cancel()));
  }, 500);
}
