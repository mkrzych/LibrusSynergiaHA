import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const M = await import(join(here, "../../custom_components/librus_apix/frontend/librus-oceny-card.js"));

const DZIS = "2026-11-28";
const CFG = M.normalizujKonfig({});
const g = (ocena, data, extra = {}) => ({ ocena, data, kategoria: "Kartkówka", nauczyciel: "N", waga: 1, liczy_sie: true, ...extra });

function model(wgPrzedmiotu, ui = {}, cfg = {}) {
  const c = M.normalizujKonfig(cfg);
  return {
    cfg: c,
    ui: { tryb: "os", filtr: "", pokazWszystko: false, rozwiniete: new Set(), otwarte: new Set(), punkt: {}, ...ui },
    oceny: M.normalizujOceny(wgPrzedmiotu, DZIS, c),
    dzisIso: DZIS,
    semestr: 1,
    wersjaIntegracji: M.CARD_VERSION,
    blad: null,
  };
}

test("CARD_VERSION", () => {
  assert.equal(M.CARD_VERSION, "2.8.0");
  assert.equal(M.czyInnaWersja(M.CARD_VERSION), false);
  assert.equal(M.czyInnaWersja("2.1.1"), true);
  assert.equal(M.czyInnaWersja(null), false);
});

test("normalizujKonfig: domyślne i błędy", () => {
  assert.deepEqual(
    { widok: CFG.widok, prog: CFG.prog, plus: CFG.plus, minus: CFG.minus, limit: CFG.limit, tytul: CFG.tytul },
    { widok: "os", prog: 3, plus: 0.5, minus: 0.25, limit: 20, tytul: "Oceny" },
  );
  assert.throws(() => M.normalizujKonfig(null));
  assert.throws(() => M.normalizujKonfig({ widok: "miesiac" }), /Nieznany widok/);
  assert.throws(() => M.normalizujKonfig({ prog: 7 }), /prog/);
  assert.throws(() => M.normalizujKonfig({ limit: 2.5 }), /limit/);
  assert.equal(M.normalizujKonfig({ prog: "3.5" }).prog, 3.5);
});

test("wartoscOceny i klasaOceny", () => {
  assert.equal(M.wartoscOceny("4+", CFG), 4.5);
  assert.equal(M.wartoscOceny("4-", CFG), 3.75);
  assert.equal(M.wartoscOceny(" 6 ", CFG), 6);
  assert.equal(M.wartoscOceny("np", CFG), null);
  assert.equal(M.wartoscOceny("bardzo dobrze", CFG), null);
  assert.equal(M.wartoscOceny("4+", { plus: 0.25, minus: 0.25 }), 4.25);
  assert.equal(M.klasaOceny("2+"), "o2");
  assert.equal(M.klasaOceny("bz"), "oinne");
});

test("średnia ważona pomija nieliczone i nieliczbowe, waga 0 = 1", () => {
  const oceny = M.normalizujOceny({ Mat: [
    g("5", "2026-11-01", { waga: 3 }),
    g("2", "2026-11-02", { waga: 1 }),
    g("1", "2026-11-03", { liczy_sie: false }),
    g("np", "2026-11-04"),
    g("4", "2026-11-05", { waga: 0 }),
  ] }, DZIS, CFG);
  const sr = M.sredniaWazona(oceny, CFG);
  assert.equal(sr.wagi, 5);
  assert.equal(sr.sr, (15 + 2 + 4) / 5);
  assert.equal(M.sredniaWazona([], CFG), null);
});

test("trend: wzrost, brak gdy wszystkie oceny z ostatniego miesiąca", () => {
  const stare = [g("2", "2026-09-10"), g("2", "2026-09-20")];
  const wzrost = M.normalizujOceny({ Mat: [...stare, g("5", "2026-11-20")] }, DZIS, CFG);
  assert.equal(M.trend(wzrost, DZIS, CFG).znak, "↗");
  const spadek = M.normalizujOceny({ Mat: [g("5", "2026-09-10"), g("2", "2026-11-20")] }, DZIS, CFG);
  assert.equal(M.trend(spadek, DZIS, CFG).klasa, "spadek");
  const swieze = M.normalizujOceny({ Mat: [g("5", "2026-11-20"), g("2", "2026-11-21")] }, DZIS, CFG);
  assert.equal(M.trend(swieze, DZIS, CFG), null);
});

test("ilePotrzeba", () => {
  // średnia 2,44 (suma 22, wagi 9), próg 3 -> (3*12-22)/3 = 4,67 -> 5
  assert.deepEqual(M.ilePotrzeba({ sr: 22 / 9, suma: 22, wagi: 9 }, 3), { cel: 3, potrzeba: 5 });
  // średnia 4,2 -> cel 4,5
  assert.deepEqual(M.ilePotrzeba({ sr: 4.2, suma: 42, wagi: 10 }, 3), { cel: 4.5, potrzeba: 6 });
  // średnia 4,6 -> cel 5, nie do zrobienia jedną oceną przy dużej liczbie ocen
  assert.deepEqual(M.ilePotrzeba({ sr: 4.6, suma: 460, wagi: 100 }, 3), { cel: 5, potrzeba: null });
  assert.equal(M.ilePotrzeba({ sr: 6, suma: 6, wagi: 1 }, 3), null);
  assert.equal(M.ilePotrzeba(null, 3), null);
});

test("normalizujOceny: daty, nowe, odporność na śmieci", () => {
  const oceny = M.normalizujOceny({
    Mat: [g("5", "2026-11-28"), g("4", "2026-11-25"), null, g("3", "15.10.2026"), g("2", "")],
    Zle: "nie lista",
  }, DZIS, CFG);
  assert.equal(oceny.length, 4);
  assert.deepEqual(oceny.map((o) => o.nowa), [true, false, false, false]);
  assert.equal(M.dataIso(oceny[2].data), "2026-10-15");
  assert.equal(oceny[3].data, null);
  assert.deepEqual(M.normalizujOceny(undefined, DZIS, CFG), []);
});

test("sortujOdNajnowszej: data malejąco, przy remisie późniejsza w Librusie, bez daty na końcu", () => {
  const oceny = M.normalizujOceny({ A: [g("1", "2026-11-01"), g("2", "2026-11-05"), g("3", "2026-11-05"), g("4", "")] }, DZIS, CFG);
  assert.deepEqual(M.sortujOdNajnowszej(oceny).map((o) => o.ocena), ["3", "2", "1", "4"]);
});

test("znajdzEncjeOcen preferuje platformę librus_apix", () => {
  const attrs = { oceny_wg_przedmiotu: {}, liczba_przedmiotow: 0 };
  const hass = {
    states: { "sensor.oceny": { attributes: attrs }, "sensor.inne": { attributes: attrs }, "sensor.x": { attributes: {} } },
    entities: { "sensor.oceny": { platform: "librus_apix" } },
  };
  assert.deepEqual(M.znajdzEncjeOcen(hass), ["sensor.oceny"]);
  assert.deepEqual(M.znajdzEncjeOcen({ states: hass.states }), ["sensor.oceny", "sensor.inne"]);
});

test("stylPrzedmiotu: reguły jak w librus-card i bezpieczne nadpisania", () => {
  assert.equal(M.stylPrzedmiotu("Matematyka").akcent, "hsl(210 65% 50%)");
  assert.equal(M.stylPrzedmiotu("Matematyka").emoji, "🔢");
  assert.equal(M.stylPrzedmiotu("matematyka", { Matematyka: { emoji: "➗", kolor: "#ff0000" } }).akcent, "#ff0000");
  const zly = M.stylPrzedmiotu("Matematyka", { Matematyka: { kolor: "red;}</style><script>" } });
  assert.equal(zly.akcent, "hsl(210 65% 50%)");
});

test("oś czasu: grupy dni, filtr, limit i ostrzeżenie o słabych ocenach", () => {
  const dane = {
    Matematyka: [g("5", "2026-11-28"), g("4", "2026-11-20")],
    Chemia: [g("2", "2026-11-27", { kategoria: "Sprawdzian", waga: 3 })],
  };
  const html = M.budujHtml(model(dane));
  assert.match(html, /Dziś/);
  assert.match(html, /Wczoraj/);
  assert.match(html, /class="podsumowanie wazne"/);
  assert.match(html, /1× ocena 1–2: Chemia/);
  assert.match(html, /badge o2 w3/);
  const filtr = M.budujHtml(model(dane, { filtr: "Chemia" }));
  assert.doesNotMatch(filtr, /🔢 Matematyka<\/span><\/span>/);
  const lim = M.budujHtml(model(dane, {}, { limit: 1 }));
  assert.match(lim, /Pokaż starsze \(2\)/);
  assert.doesNotMatch(M.budujHtml(model(dane, { pokazWszystko: true }, { limit: 1 })), /Pokaż starsze/);
});

test("przedmioty: zagrożone na górze, wykres i 'ile potrzeba' po rozwinięciu", () => {
  const dane = {
    Biologia: [g("5", "2026-10-01"), g("5", "2026-11-01")],
    Chemia: [g("2", "2026-10-01", { waga: 3 }), g("3", "2026-11-01")],
  };
  const m = model(dane, { tryb: "przedmioty", otwarte: new Set(["Chemia"]) });
  const html = M.budujHtml(m);
  assert.ok(html.indexOf("Chemia") < html.indexOf("Biologia"));
  assert.match(html, /zagrożenie/);
  assert.match(html, /<svg/);
  assert.match(html, /Żeby mieć średnią <b>3,00<\/b>/);
  assert.match(html, /Poniżej 3,00: Chemia/);
});

test("wszystkie dane z Librusa są escapowane", () => {
  const zle = "<img src=x onerror=alert(1)>";
  const dane = { [zle]: [g(zle, "2026-11-28", { kategoria: zle, nauczyciel: zle, komentarz: zle })] };
  const m = model(dane, { tryb: "os" });
  m.ui.rozwiniete.add(m.oceny[0].id);
  for (const tryb of ["os", "przedmioty"]) {
    m.ui.tryb = tryb;
    m.ui.otwarte.add(zle);
    assert.doesNotMatch(M.budujHtml(m), /<img/);
  }
});

test("błąd i brak ocen", () => {
  assert.match(M.budujHtml({ ...model({}), blad: "Encja sensor.x jest niedostępna" }), /niedostępna/);
  assert.match(M.budujHtml(model({})), /Brak ocen w tym semestrze/);
  assert.match(M.budujHtml({ ...model({}), wersjaIntegracji: "1.0.0" }), /różni się od integracji/);
});

test("polaczPoprawy: najpóźniejsza wcześniejsza o tej wartości i kategorii, każda pierwotna raz", () => {
  const oceny = M.normalizujOceny({
    Polski: [
      g("2", "2026-10-01", { kategoria: "Sprawdzian" }),
      g("2", "2026-10-10", { kategoria: "Kartkówka" }),
      g("2", "2026-10-15", { kategoria: "Sprawdzian" }),
      g("4", "2026-11-01", { kategoria: "Sprawdzian", poprawa: [{ ocena: "2", kategoria: "Sprawdzian" }] }),
      g("5", "2026-11-05", { kategoria: "Sprawdzian", poprawa: [{ ocena: "2", kategoria: "sprawdzian" }] }),
      g("3", "2026-11-06", { poprawa: [{ ocena: "1", kategoria: "Kartkówka" }, null, { ocena: "" }] }),
    ],
    Inny: [g("2", "2026-10-01", { kategoria: "Sprawdzian" })],
  }, DZIS, CFG);
  const [s1, k, s2, p4, p5, p3] = oceny;
  assert.equal(s2.poprawionaNa, "4");
  assert.equal(s1.poprawionaNa, "5");
  assert.equal(k.poprawionaNa, null);
  assert.equal(p4.poprawia[0].id, s2.id);
  assert.equal(p5.poprawia[0].id, s1.id);
  assert.deepEqual(p3.poprawia, [{ ocena: "1", kategoria: "Kartkówka", id: null }]);
  assert.equal(oceny[6].poprawionaNa, null); // inny przedmiot
});

test("odznakiPrzedmiotu i wiersze pokazują, co na co poprawiono", () => {
  const dane = {
    Polski: [
      g("2", "2026-10-15", { kategoria: "Sprawdzian", waga: 3 }),
      g("4", "2026-11-27", { kategoria: "Sprawdzian", waga: 3, poprawa: [{ ocena: "2", kategoria: "Sprawdzian" }] }),
      g("3", "2026-11-28", { poprawa: [{ ocena: "1", kategoria: "Kartkówka" }] }),
    ],
  };
  const m = model(dane, { tryb: "przedmioty", otwarte: new Set(["Polski"]) });
  const odznaki = M.odznakiPrzedmiotu(m.oceny);
  assert.equal((odznaki.match(/class="para"/g) || []).length, 2);
  assert.match(odznaki, /title="2 poprawiona na 4"/);
  assert.match(odznaki, /badge o1 mala stara/);
  const html = M.budujHtml(m);
  assert.match(html, /poprawiona na 4/);
  assert.match(html, /Poprawa oceny 2/);
  assert.match(html, /badge o2 w3 poprawiona/);
  m.ui.rozwiniete.add(m.oceny[1].id);
  assert.match(M.budujHtml(m), /<dt>Poprawia<\/dt><dd>2 \(Sprawdzian\)<\/dd>/);
  const os = M.budujHtml({ ...m, ui: { ...m.ui, tryb: "os" } });
  assert.match(os, /badge o2 mala stara/);
});

test("poprawa: escapowanie danych z Librusa", () => {
  const zle = "<img src=x onerror=alert(1)>";
  const m = model({ P: [g("4", "2026-11-28", { poprawa: [{ ocena: zle, kategoria: zle }] })] }, { tryb: "przedmioty", otwarte: new Set(["P"]) });
  m.ui.rozwiniete.add(m.oceny[0].id);
  assert.doesNotMatch(M.budujHtml(m), /<img/);
  assert.doesNotMatch(M.budujHtml({ ...m, ui: { ...m.ui, tryb: "os" } }), /<img/);
});

test("selektorAkcji odtwarza przycisk po przerysowaniu", () => {
  assert.equal(M.selektorAkcji({ akcja: "rozwin", id: "Język polski|3" }), '[data-akcja="rozwin"][data-id="Język polski|3"]');
  assert.equal(M.selektorAkcji({ akcja: "otworz", p: 'a"b\\c' }), '[data-akcja="otworz"][data-p="a\\"b\\\\c"]');
  assert.equal(M.selektorAkcji({ akcja: "wiecej" }), '[data-akcja="wiecej"]');
});

test("pusty widok: konto bez modułu ocen (przedszkole) ma własny komunikat", () => {
  assert.match(M.pustoOcen({ brakModulu: true }), /nie ma w Librusie modułu ocen/);
  assert.match(M.pustoOcen({ brakModulu: false }), /Brak ocen w tym semestrze/);
  assert.match(M.pustoOcen(undefined), /Brak ocen w tym semestrze/);
});

test("oś czasu: uwagi w osi i filtr „Uwagi”", () => {
  const wg = { Mat: [g("5", "2026-11-27")], Pol: [g("4", "2026-11-20")] };
  const uwagi = M.normalizujUwagi([
    { data: "2026-11-27", typ: "uwaga", nauczyciel: "Nowak <b>", kategoria: "Zachowanie", tresc: "Rozmowa <script>" },
    { data: "2026-11-10", typ: "pochwala", nauczyciel: "K", kategoria: "", tresc: "Brawo" },
    { typ: "uwaga", tresc: "" },
  ]);
  assert.equal(uwagi.length, 2);
  const m = (ui) => ({ ...model(wg, ui), uwagi });
  const wszystkie = M.budujHtml(m({}));
  assert.match(wszystkie, /Rozmowa/);
  assert.match(wszystkie, /Uwagi <span class="licznik">2/);
  assert.match(wszystkie, /2 wpisy/);
  assert.doesNotMatch(wszystkie, /<script>/);
  assert.match(wszystkie, /Nowak &lt;b&gt;/);
  const tylko = M.budujHtml(m({ filtr: "__uwagi__" }));
  assert.match(tylko, /Brawo/);
  assert.doesNotMatch(tylko, /badge o5/);
  const przedmiot = M.budujHtml(m({ filtr: "Mat" }));
  assert.doesNotMatch(przedmiot, /Rozmowa/);
  assert.match(M.budujHtml({ ...model(wg, {}), uwagi: [] }), /Filtr przedmiotu/);
  assert.doesNotMatch(M.budujHtml({ ...model({ Mat: [g("5", "2026-11-27")] }), uwagi: [] }), /Filtr przedmiotu/);
});

test("ocena opisowa: odznaka „op.”, treść w szczegółach, poza średnią i ostrzeżeniami", () => {
  const dane = {
    Plastyka: [g("OO", "2026-11-27", { kategoria: "Prace plastyczne", tresc: "Samodzielnie wykonuje prace", komentarz: "Brawo", waga: null, liczy_sie: null })],
    Mat: [g("4", "2026-11-20")],
  };
  const m = model(dane, { tryb: "przedmioty", otwarte: new Set(["Plastyka"]) });
  assert.equal(m.oceny.find((o) => o.przedmiot === "Plastyka").tresc, "Samodzielnie wykonuje prace");
  assert.equal(M.sredniaWazona(m.oceny.filter((o) => o.przedmiot === "Plastyka"), m.cfg), null);
  m.ui.rozwiniete.add(m.oceny.find((o) => o.przedmiot === "Plastyka").id);
  const html = M.budujHtml(m);
  assert.match(html, />op\.</);
  assert.match(html, /<dt>Treść oceny<\/dt><dd>Samodzielnie wykonuje prace<\/dd>/);
  assert.doesNotMatch(html, /ostrze/i);
});
