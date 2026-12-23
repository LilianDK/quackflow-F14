// Ententeich: Warteanimation, solange die KI ein Dokument liest. Bewegung und Farben: css/pond.css, css/theme.css
import { $, esc } from "./dom.js";
import { state } from "./state.js";

const duck = ({ body, beak, eye, cheek, wing }) => `
  <svg class="duck" viewBox="0 0 64 64">
    <g class="duck-feet"><path d="M20 51l-3 10 8-2zM30 52l-1 10 8-3z"/></g>
    <path class="duck-body" d="${body}"/>
    <path class="duck-beak" d="${beak}"/>
    <circle class="duck-cheek" cx="${cheek[0]}" cy="${cheek[1]}" r="3.2"/>
    <g class="duck-eye" style="transform-origin: ${eye[0]}px ${eye[1]}px">
      <circle cx="${eye[0]}" cy="${eye[1]}" r="${eye[2]}" fill="#1a1a1a"/><circle cx="${eye[0] + 1}" cy="${eye[1] - 1.2}" r="${eye[2] * 0.36}" fill="#fff"/>
    </g>
    <path class="duck-wing" d="${wing}"/>
  </svg>`;

// Entenmama: gleiche Form wie das Favicon
const MOTHER = duck({
  body: "M8 38c0-6 5-9 11-8 4 1 8 2 12 1-3-3-4-7-4-11 0-8 6-14 14-14s13 6 13 13c0 4-2 7-4 9 5 2 8 7 7 13-2 9-11 13-25 13C17 54 8 48 8 38z",
  beak: "M53 15l9 3-9 4z", eye: [44, 16, 3], cheek: [42, 23],
  wing: "M17 37c7-3 17-2 24 3-4 8-20 9-24-3z",
});

// Entchen: großer runder Kopf, kleiner Körper, große Augen
const DUCKLING = duck({
  body: "M9 42c0-5 4-7 8-6 3 1 5 1 8 0-4-4-6-8-6-13 0-10 8-17 18-17s18 7 18 17c0 5-2 9-5 12 3 3 5 6 4 10-2 8-11 12-23 12C18 57 9 51 9 42z",
  beak: "M53 20c4 0 8 1 9 3-1 3-5 4-9 4z", eye: [44, 20, 4.2], cheek: [39, 29],
  wing: "M17 43c5-3 13-2 18 2-3 7-14 7-18-2z",
});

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
  if (!entry) return;
  const waiting = state.results.filter((r) => r.running && r !== entry).length;
  const html = `Die KI liest <strong>${esc(entry.filename)}</strong> …`
    + (waiting ? ` <span class="pond-waiting">${waiting} ${waiting === 1 ? "weiteres Dokument wartet" : "weitere Dokumente warten"}</span>` : "");
  const text = $("pond-text");
  if (text.dataset.html !== html) { text.dataset.html = html; text.innerHTML = html; }  // Screenreader nur bei Änderung
}
