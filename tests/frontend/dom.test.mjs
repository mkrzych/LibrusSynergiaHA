// Testy aktualizacji DOM w miejscu (librus-dom.js) i jej użycia w kartach.
// Wymagają jsdom (npm i --no-save jsdom); bez niego testy są pomijane, reszta testów frontendu działa bez zależności.
import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const front = join(here, "../../custom_components/librus_apix/frontend");

let JSDOM = null;
try {
  ({ JSDOM } = await import("jsdom"));
} catch (_) {
  // brak jsdom
}
const opcje = { skip: JSDOM ? false : "brak jsdom" };

let okno = null;
let D = null;
if (JSDOM) {
  okno = new JSDOM("<!doctype html><body></body>").window;
  for (const k of ["HTMLElement", "customElements", "document", "Node", "getComputedStyle"]) globalThis[k] = okno[k] ?? okno.document?.[k];
  D = await import(join(front, "librus-dom.js"));
}

const nowyKorzen = () => {
  const el = okno.document.createElement("div");
  okno.document.body.append(el);
  return el;
};

test("wstawHtml zachowuje te same węzły i poprawia tylko różnice", opcje, () => {
  const r = nowyKorzen();
  D.wstawHtml(r, `<ul><li><button data-akcja="rozwin" data-id="a" aria-expanded="false">A</button></li><li><button data-akcja="rozwin" data-id="b" aria-expanded="false">B</button></li></ul>`);
  const [bA, bB] = r.querySelectorAll("button");
  const li = bA.parentNode;
  D.wstawHtml(r, `<ul><li class="otwarta"><button data-akcja="rozwin" data-id="a" aria-expanded="true">A</button><dl><dt>x</dt></dl></li><li><button data-akcja="rozwin" data-id="b" aria-expanded="false">B</button></li></ul>`);
  const [nA, nB] = r.querySelectorAll("button");
  assert.equal(nA, bA);
  assert.equal(nB, bB);
  assert.equal(nA.parentNode, li);
  assert.equal(nA.getAttribute("aria-expanded"), "true");
  assert.equal(li.className, "otwarta");
  assert.equal(li.querySelector("dt").textContent, "x");
  // zwinięcie usuwa tylko dodany fragment
  D.wstawHtml(r, `<ul><li><button data-akcja="rozwin" data-id="a" aria-expanded="false">A</button></li><li><button data-akcja="rozwin" data-id="b" aria-expanded="false">B</button></li></ul>`);
  assert.equal(r.querySelector("dl"), null);
  assert.equal(r.querySelector("button"), bA);
  assert.equal(li.hasAttribute("class"), false);
});

test("wstawHtml: filtr usuwa wiersze, a pozostałe zachowują tożsamość i kolejność", opcje, () => {
  const r = nowyKorzen();
  const wiersz = (id) => `<li><button data-akcja="rozwin" data-id="${id}">${id}</button></li>`;
  D.wstawHtml(r, `<ul>${["a", "b", "c"].map(wiersz).join("")}</ul>`);
  const btn = Object.fromEntries([...r.querySelectorAll("button")].map((b) => [b.dataset.id, b]));
  D.wstawHtml(r, `<ul>${["c", "a"].map(wiersz).join("")}</ul>`);
  const po = [...r.querySelectorAll("button")];
  assert.deepEqual(po.map((b) => b.dataset.id), ["c", "a"]);
  assert.equal(po[0], btn.c);
  assert.equal(po[1], btn.a);
  D.wstawHtml(r, `<ul>${["a", "b", "c"].map(wiersz).join("")}</ul>`);
  assert.deepEqual([...r.querySelectorAll("button")].map((b) => b.dataset.id), ["a", "b", "c"]);
});

test("wstawHtml: zmiana tekstu, usunięcie atrybutu, element SVG i textarea", opcje, () => {
  const r = nowyKorzen();
  D.wstawHtml(r, `<p title="t">raz</p><svg viewBox="0 0 2 2"><g data-akcja="punkt" data-id="1" class="pkt"><circle r="1"/></g></svg><textarea readonly>stary</textarea>`);
  const p = r.querySelector("p");
  const g = r.querySelector("g");
  const ta = r.querySelector("textarea");
  D.wstawHtml(r, `<p>dwa</p><svg viewBox="0 0 2 2"><g data-akcja="punkt" data-id="1" class="pkt wybrany"><circle r="1"/></g></svg><textarea readonly>nowy</textarea>`);
  assert.equal(r.querySelector("p"), p);
  assert.equal(p.textContent, "dwa");
  assert.equal(p.hasAttribute("title"), false);
  assert.equal(r.querySelector("g"), g);
  assert.equal(g.getAttribute("class"), "pkt wybrany");
  assert.equal(r.querySelector("textarea"), ta);
  assert.equal(ta.value, "nowy");
});

test("karta ocen: klik w ocenę nie niszczy DOM (przycisk, chipsy) i rozwija szczegóły", opcje, async () => {
  const M = await import(join(front, "librus-oceny-card.js"));
  const karta = okno.document.createElement("librus-oceny-card");
  okno.document.body.append(karta);
  const dzis = new Date().toISOString().slice(0, 10);
  const ocena = (o, id) => ({ ocena: o, data: dzis, kategoria: "Kartkówka", nauczyciel: "N", waga: 1, liczy_sie: true, id });
  karta.setConfig({ type: "custom:librus-oceny-card", entity: "sensor.oceny" });
  karta.hass = {
    states: {
      "sensor.oceny": {
        state: "2",
        last_updated: "x",
        attributes: { oceny_wg_przedmiotu: { Matematyka: [ocena("5", "m1")], Chemia: [ocena("3", "c1")] }, semestr: 1, wersja_integracji: M.CARD_VERSION },
      },
    },
  };
  const rt = karta.shadowRoot;
  const chipsy = rt.querySelector(".chipsy");
  const przyciski = rt.querySelectorAll('[data-akcja="rozwin"]');
  assert.ok(przyciski.length >= 2);
  const kliknieta = przyciski[0];
  const li = kliknieta.parentNode;
  kliknieta.click();
  assert.equal(rt.querySelector(".chipsy"), chipsy, "chipsy muszą zostać tym samym węzłem");
  const po = rt.querySelectorAll('[data-akcja="rozwin"]');
  assert.equal(po[0], kliknieta, "kliknięty przycisk musi zostać tym samym węzłem");
  assert.equal(kliknieta.parentNode, li);
  assert.equal(kliknieta.getAttribute("aria-expanded"), "true");
  assert.ok(li.querySelector("dl.szczegoly"));
  kliknieta.click();
  assert.equal(rt.querySelector('[data-akcja="rozwin"]'), kliknieta);
  assert.equal(li.querySelector("dl.szczegoly"), null);
});
