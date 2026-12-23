// Ententeich: Warteanimation, solange die KI ein Dokument liest. Bewegung und Farben: css/pond.css, css/theme.css
import { $, esc } from "./dom.js";
import { DUCKLING, MOTHER } from "./ducks.js";
import { startParade, stopParade } from "./parade.js";
import { state } from "./state.js";

const BALL = `
  <svg class="ball" viewBox="0 0 20 20">
    <circle cx="10" cy="10" r="9" fill="#fff"/>
    <path d="M10 10L10 1A9 9 0 0 1 17.8 5.5zM10 10L17.8 14.5A9 9 0 0 1 10 19zM10 10L2.2 14.5A9 9 0 0 1 2.2 5.5z" fill="#e5484d"/>
    <circle cx="10" cy="10" r="9" fill="none" stroke="#b3363a"/>
  </svg>`;

// Von hinten nach vorne: Ballspiel, schwimmende Familie, tauchendes Entchen. Dazwischen verdeckt je eine Welle die Bäuche.
const SCENE = `
  <div class="players">
    <div class="player">${DUCKLING}</div>
    <div class="player mirrored">${DUCKLING}</div>
    <div class="ball-x"><div class="ball-y">${BALL}</div></div>
  </div>
  <div class="wave wave-back"></div>
  <div class="family">
    <div class="duckling hop">${DUCKLING}</div>
    <div class="duckling">${DUCKLING}</div>
    <div class="mother">${MOTHER}</div>
  </div>
  <div class="wave wave-mid"></div>
  <div class="diver">${DUCKLING}<i class="drop-l"></i><i class="drop-m"></i><i class="drop-r"></i></div>
  <div class="wave wave-front"></div>`;

export function initPond() { $("pond-scene").innerHTML = SCENE; }

/** Teich zeigen, solange die KI arbeitet. Die Szene bleibt stehen, damit die Animation nicht von vorn beginnt. */
export function renderPond() {
  const entry = state.kiEntry;
  $("pond").hidden = !entry;
  if (!entry) { stopParade(); return; }
  startParade();
  const waiting = state.results.filter((r) => r.running && r !== entry).length;
  const html = `Die KI liest <strong>${esc(entry.filename)}</strong> …`
    + (waiting ? ` <span class="pond-waiting">${waiting} ${waiting === 1 ? "weiteres Dokument wartet" : "weitere Dokumente warten"}</span>` : "");
  const text = $("pond-text");
  if (text.dataset.html !== html) { text.dataset.html = html; text.innerHTML = html; }  // Screenreader nur bei Änderung
}
