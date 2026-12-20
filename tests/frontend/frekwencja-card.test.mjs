import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const M = await import(join(here, "../../custom_components/librus_apix/frontend/librus-frekwencja-card.js"));

const CFG = M.normalizujKonfig({});
const nb = (data, lekcje, extra = {}) => lekcje.map((l) => ({ data, numer_lekcji: l, przedmiot: "Fizyka", nauczyciel: "J. K.", typ: "Nieobecność", usprawiedliwiona: false, temat: "T", semestr: 1, ...extra }));

// grudzień 2026: 8-11 (wt-pt) i 14 (pn) całe dni, 16 (śr) lekcje 3-5, 2 (śr) usprawiedliwione
const LISTA = [
  ...nb("2026-12-16", [3, 4, 5]),
  ...nb("2026-12-14", [1, 2, 3, 4, 5, 6, 7]),
  ...nb("2026-12-11", [1, 2, 3, 4, 5, 6]),
  ...nb("2026-12-10", [1, 2, 3, 4, 5, 6, 7]),
  ...nb("2026-12-09", [1, 2, 3, 4, 5, 6]),
  ...nb("2026-12-08", [1, 2, 3, 4, 5, 6, 7]),
  ...nb("2026-12-02", [5, 6], { usprawiedliwiona: true, przedmiot: "W-F" }),
];
const ATTRS = {
  lista: LISTA,
  spoznienia: [{ data: "2026-12-04", numer_lekcji: 1, przedmiot: "Matematyka", nauczyciel: "A. B.", temat: "", semestr: 1 }],
  frekwencja: { semestr_1: 91.2, semestr_2: null, calosc: 91.2 },
  nieusprawiedliwione: 6,
  imie: "Alex",
  wersja_integracji: M.CARD_VERSION,
};

function model(ui = {}, cfg = {}, attrs = ATTRS) {
  const c = M.normalizujKonfig(cfg);
  const wpisy = M.normalizujWpisy(attrs);
  return {
    cfg: c,
    ui: { tryb: c.widok, semestr: 0, miesiac: "2026-12", dzien: null, pokazWszystko: false, odznaczone: new Set(), przyczyna: c.przyczyna, skopiowano: "", dziecko: 0, ...ui },
    wpisy,
    frekwencja: attrs.frekwencja,
    imie: attrs.imie ?? "",
    encje: [],
    dzisIso: "2026-12-18",
    wersjaIntegracji: attrs.wersja_integracji,
    blad: null,
  };
}

test("CARD_VERSION", () => {
  assert.equal(M.CARD_VERSION, "2.8.0");
  assert.equal(M.czyInnaWersja(M.CARD_VERSION), false);
  assert.equal(M.czyInnaWersja("2.1.1"), true);
  assert.equal(M.czyInnaWersja(null), false);
});

test("esc escapuje HTML", () => {
  assert.equal(M.esc(`<img src=x onerror="a">'\``), "&lt;img src=x onerror=&quot;a&quot;&gt;&#39;&#96;");
  assert.equal(M.esc(null), "");
});

test("konfiguracja: wartości domyślne i błędy", () => {
  assert.equal(CFG.widok, "kalendarz");
  assert.equal(CFG.przyczyna, "choroba");
  assert.equal(CFG.usprawiedliwienie, true);
  assert.equal(CFG.podpis, M.PODPIS_DOMYSLNY);
  assert.throws(() => M.normalizujKonfig({ widok: "x" }), /Nieznany widok/);
  assert.throws(() => M.normalizujKonfig({ przyczyna: "x" }), /Nieznana przyczyna/);
  assert.throws(() => M.normalizujKonfig({ prog_dobry: 70, prog_ostrzezenie: 80 }), /nie może być większy/);
  assert.throws(() => M.normalizujKonfig({ prog_dobry: 120 }), /od 0 do 100/);
  assert.throws(() => M.normalizujKonfig(null), /Brak konfiguracji/);
  assert.equal(M.normalizujKonfig({ usprawiedliwienie: false }).usprawiedliwienie, false);
});

test("następny dzień szkolny pomija weekend", () => {
  assert.equal(M.nastepnyDzienSzkolny("2026-12-11"), "2026-12-14"); // piątek -> poniedziałek
  assert.equal(M.nastepnyDzienSzkolny("2026-12-08"), "2026-12-09");
  assert.equal(M.nastepnyDzienSzkolny("2026-12-31"), "2027-01-01");
});

test("serie dni: weekend nie przerywa, przerwa w tygodniu tak", () => {
  assert.deepEqual(M.serieDni(["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-16"]), [
    ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"],
    ["2026-12-16"],
  ]);
  assert.deepEqual(M.serieDni([]), []);
  assert.deepEqual(M.serieDni(["2026-12-08", "2026-12-10"]), [["2026-12-08"], ["2026-12-10"]]);
});

test("normalizujWpisy: statusy, odrzucanie błędnych dat", () => {
  const w = M.normalizujWpisy({ lista: [...nb("2026-12-02", [1], { usprawiedliwiona: true }), { data: "zły" }, null], spoznienia: [{ data: "2026-12-04" }] });
  assert.deepEqual(w.map((x) => x.status), ["u", "sp"]);
  assert.equal(M.normalizujWpisy({}).length, 0);
  assert.equal(M.normalizujWpisy({ lista: [{ data: "2026-12-04", numer_lekcji: null }] })[0].lekcja, null);
});

test("grupujDni i statystyki", () => {
  const w = M.normalizujWpisy(ATTRS);
  const dni = M.grupujDni(w);
  assert.equal(dni[0].data, "2026-12-16");
  assert.equal(dni.find((d) => d.data === "2026-12-04").status, "sp");
  const st = M.statystyki(w);
  assert.deepEqual(st, { nieusprawiedliwione: 6, usprawiedliwione: 1, spoznienia: 1, lekcjeDoUsprawiedliwienia: 3 + 7 + 6 + 7 + 6 + 7 });
});

test("filtr semestru", () => {
  const w = M.normalizujWpisy({ lista: [...nb("2026-12-02", [1]), ...nb("2027-02-02", [1], { semestr: 2 })] });
  assert.equal(M.filtrujSemestr(w, 0).length, 2);
  assert.equal(M.filtrujSemestr(w, 2).length, 1);
});

test("dniDoUsprawiedliwienia: rosnąco, pełne i częściowe dni", () => {
  const dni = M.dniDoUsprawiedliwienia(M.normalizujWpisy(ATTRS));
  assert.deepEqual(dni.map((d) => d.data), ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-16"]);
  assert.equal(dni[0].caly, true);
  assert.equal(dni[5].caly, false);
  assert.deepEqual(dni[5].lekcje, [3, 4, 5]);
});

test("zakresLekcji", () => {
  assert.equal(M.zakresLekcji([3, 4, 5]), "3–5");
  assert.equal(M.zakresLekcji([2]), "2");
  assert.equal(M.zakresLekcji([1, 3]), "1, 3");
  assert.equal(M.zakresLekcji([]), "");
});

const dzien = (data, caly = true, lekcje = [1]) => ({ data, caly, lekcje });

test("tekstDni: jeden dzień, zakres, kilka serii, dzień częściowy", () => {
  assert.equal(M.tekstDni([dzien("2026-12-12")]), "w dniu 12.12.2026");
  assert.equal(M.tekstDni([dzien("2026-12-16", false, [3, 4, 5])]), "w dniu 16.12.2026 (lekcje 3–5)");
  assert.equal(
    M.tekstDni([dzien("2026-12-08"), dzien("2026-12-09"), dzien("2026-12-10"), dzien("2026-12-11"), dzien("2026-12-14")]),
    "w dniach od 08.12.2026 do 14.12.2026",
  );
  assert.equal(
    M.tekstDni([dzien("2026-12-16", false, [3, 4, 5]), dzien("2026-12-08"), dzien("2026-12-09")]),
    "w dniach od 08.12.2026 do 09.12.2026 oraz 16.12.2026 (lekcje 3–5)",
  );
  assert.equal(
    M.tekstDni([dzien("2026-12-01"), dzien("2026-12-03"), dzien("2026-12-07")]),
    "w dniach 01.12.2026, 03.12.2026 oraz 07.12.2026",
  );
  assert.equal(M.tekstDni([]), "");
});

test("budujTekst: neutralny płciowo, bez adresata, z przyczyną i podpisem", () => {
  const dni = M.dniDoUsprawiedliwienia(M.normalizujWpisy(ATTRS)).slice(0, 5);
  const t = M.budujTekst({ imie: "Alex", wybrane: dni });
  assert.equal(
    t,
    "Dzień dobry,\n\nuprzejmie proszę o usprawiedliwienie nieobecności mojego dziecka (Alex) w dniach od 08.12.2026 do 14.12.2026. Przyczyną nieobecności była choroba.\n\nZ poważaniem\n[imię i nazwisko rodzica]",
  );
  assert.ok(!/Szanown|Pani|Panie|Pan /.test(t), "bez zwrotu do konkretnej osoby");
  assert.ok(!/ był | była chor|\bchory\b|\bchora\b/.test(t.replace("była choroba", "")), "bez form z rodzajem");
  const brak = M.budujTekst({ wybrane: dni.slice(0, 1), przyczyna: "brak", podpis: "Anna Nowak" });
  assert.equal(brak, "Dzień dobry,\n\nuprzejmie proszę o usprawiedliwienie nieobecności mojego dziecka w dniu 08.12.2026.\n\nZ poważaniem\nAnna Nowak");
  assert.match(M.budujTekst({ wybrane: dni.slice(0, 1), przyczyna: "lekarz" }), /wizytą lekarską/);
  assert.match(M.budujTekst({ wybrane: dni.slice(0, 1), przyczyna: "rodzina" }), /spraw rodzinnych/);
  assert.equal(M.budujTekst({ wybrane: [] }), "Zaznacz co najmniej jeden dzień.");
});

test("budujTekst: własny szablon z placeholderami", () => {
  const t = M.budujTekst({ imie: "Alex", wybrane: [dzien("2026-12-12")], szablon: "Proszę usprawiedliwić{dziecko} {dni}. {przyczyna}|{podpis}", podpis: "AN" });
  assert.equal(t, "Proszę usprawiedliwić (Alex) w dniu 12.12.2026.  Przyczyną nieobecności była choroba.|AN");
});

test("budujTemat", () => {
  assert.equal(M.budujTemat({ imie: "Alex", wybrane: [dzien("2026-12-12")] }), "Usprawiedliwienie nieobecności – Alex, 12.12.2026");
  assert.equal(
    M.budujTemat({ imie: "Alex", wybrane: [dzien("2026-12-14"), dzien("2026-12-08")] }),
    "Usprawiedliwienie nieobecności – Alex, 08.12–14.12.2026",
  );
  assert.equal(M.budujTemat({ wybrane: [dzien("2026-12-12")] }), "Usprawiedliwienie nieobecności, 12.12.2026");
  assert.equal(M.budujTemat({ wybrane: [] }), "");
});

test("siatkaMiesiaca: grudzień 2026 zaczyna się we wtorek", () => {
  const t = M.siatkaMiesiaca("2026-12");
  assert.equal(t[0][0], null);
  assert.equal(t[0][1].iso, "2026-12-01");
  assert.ok(t.every((w) => w.length === 7));
  assert.equal(t.flat().filter(Boolean).length, 31);
  assert.equal(M.siatkaMiesiaca("2026-02").flat().filter(Boolean).length, 28);
});

test("przesunMiesiac i nazwa", () => {
  assert.equal(M.przesunMiesiac("2026-12", 1), "2027-01");
  assert.equal(M.przesunMiesiac("2026-01", -1), "2025-12");
  assert.equal(M.nazwaMiesiaca("2026-12"), "grudzień 2026");
});

test("wgPrzedmiotow pomija spóźnienia i sortuje", () => {
  const p = M.wgPrzedmiotow(M.normalizujWpisy(ATTRS));
  assert.equal(p[0].nazwa, "Fizyka");
  assert.equal(p[0].razem, 36);
  assert.equal(p[0].nieusprawiedliwione, 36);
  assert.ok(!p.some((x) => x.nazwa === "Matematyka"));
  assert.equal(p.find((x) => x.nazwa === "W-F").razem, 2);
});

test("kolor frekwencji i procent semestru", () => {
  assert.equal(M.kolorFrekwencji(95, CFG), "dobra");
  assert.equal(M.kolorFrekwencji(85, CFG), "srednia");
  assert.equal(M.kolorFrekwencji(50, CFG), "zla");
  assert.equal(M.kolorFrekwencji(null, CFG), "brak");
  assert.equal(M.procentDla(ATTRS.frekwencja, 0), 91.2);
  assert.equal(M.procentDla(ATTRS.frekwencja, 2), null);
  assert.equal(M.liczbaPl(91.25), "91,3");
  assert.equal(M.liczbaPl(null), "—");
});

test("emoji przedmiotu", () => {
  assert.equal(M.emojiPrzedmiotu("Matematyka"), "🔢");
  assert.equal(M.emojiPrzedmiotu("Zupełnie inny"), "📚");
});

test("znajdzEncjeFrekwencji rozpoznaje sensor po atrybutach", () => {
  const hass = { states: { "sensor.nieobecnosci": { attributes: ATTRS }, "sensor.inny": { attributes: { lista: [] } }, "light.x": { attributes: ATTRS } } };
  assert.deepEqual(M.znajdzEncjeFrekwencji(hass), ["sensor.nieobecnosci"]);
  assert.deepEqual(M.znajdzEncjeFrekwencji({}), []);
});

test("HTML: kalendarz z dniem do usprawiedliwienia i sekcją e-maila", () => {
  const h = M.budujHtml(model());
  assert.match(h, /Frekwencja: Alex/);
  assert.match(h, /91,2%/);
  assert.match(h, /6 dni czeka na usprawiedliwienie/);
  assert.match(h, /grudzień 2026/);
  assert.match(h, /data-akcja="dzien" data-id="2026-12-08"/);
  assert.match(h, /Usprawiedliwienie dla wychowawcy/);
  assert.match(h, /w dniach od 08\.12\.2026 do 14\.12\.2026 oraz 16\.12\.2026 \(lekcje 3–5\)/);
  assert.match(h, /Temat: <span class="temat">Usprawiedliwienie nieobecności – Alex, 08\.12–16\.12\.2026/);
});

test("HTML: odznaczenie dnia zmienia tekst", () => {
  const h = M.budujHtml(model({ odznaczone: new Set(["2026-12-14", "2026-12-16"]) }));
  assert.match(h, /w dniach od 08\.12\.2026 do 11\.12\.2026\./);
  assert.ok(!/<textarea[^>]*>[^<]*lekcje 3–5/.test(h));
});

test("HTML: szczegóły wybranego dnia w kalendarzu", () => {
  const h = M.budujHtml(model({ dzien: "2026-12-16" }));
  assert.match(h, /środa, 16\.12\.2026/);
  assert.match(h, /lekcja 3 · Fizyka/);
});

test("HTML: lista grupuje cały dzień", () => {
  const h = M.budujHtml(model({ tryb: "lista" }));
  assert.match(h, /Cały dzień, 7 lekcji/);
  assert.match(h, /Cały dzień, 6 lekcji/);
  assert.match(h, /spóźnienie/);
});

test("opisCzesci grupuje lekcje po przedmiocie", () => {
  const w = M.normalizujWpisy({ lista: nb("2026-12-16", [3, 4, 5]), spoznienia: [{ data: "2026-12-16", numer_lekcji: 1, przedmiot: "Matematyka" }] });
  assert.equal(M.opisCzesci(M.grupujDni(w)[0].wpisy), "spóźnienie · lekcja 1 · Matematyka; lekcje 3–5 · Fizyka");
  assert.match(M.budujHtml(model({ tryb: "lista" })), /lekcje 3–5 · Fizyka/);
});

test("HTML: przedmioty", () => {
  const h = M.budujHtml(model({ tryb: "przedmioty" }));
  assert.match(h, /Fizyka/);
  assert.match(h, /<b>36<\/b>/);
});

test("HTML: filtr semestru zmienia licznik i procent", () => {
  const h = M.budujHtml(model({ semestr: 2 }));
  assert.match(h, /aria-label="Frekwencja —"/);
  assert.match(h, /Brak wpisów|Brak nieobecności|brak/i);
});

test("HTML: wszystko usprawiedliwione ukrywa generator", () => {
  const attrs = { ...ATTRS, lista: nb("2026-12-02", [1, 2], { usprawiedliwiona: true }), spoznienia: [] };
  const h = M.budujHtml(model({}, {}, attrs));
  assert.match(h, /Wszystkie nieobecności są usprawiedliwione/);
  assert.ok(!/Usprawiedliwienie dla wychowawcy/.test(h));
});

test("HTML: usprawiedliwienie: false ukrywa generator", () => {
  const h = M.budujHtml(model({}, { usprawiedliwienie: false }));
  assert.ok(!/Usprawiedliwienie dla wychowawcy/.test(h));
  assert.ok(!/Tekst do wysłania/.test(h));
});

test("HTML: dane są escapowane (XSS)", () => {
  const zly = { ...ATTRS, imie: "<script>x</script>", lista: nb("2026-12-16", [3], { przedmiot: "<img onerror=1>", temat: "<b>t</b>" }) };
  const h = M.budujHtml(model({ dzien: "2026-12-16" }, {}, zly));
  assert.ok(!/<script>x/.test(h));
  assert.ok(!/<img onerror/.test(h));
  assert.match(h, /&lt;script&gt;/);
  const hp = M.budujHtml(model({ tryb: "przedmioty" }, {}, zly));
  assert.ok(!/<img onerror/.test(hp));
});

test("HTML: błąd, inna wersja integracji, przełącznik dzieci", () => {
  const m = model();
  m.blad = "Encja sensor.x jest niedostępna";
  assert.match(M.budujHtml(m), /niedostępna/);
  const w = model({}, {}, { ...ATTRS, wersja_integracji: "2.1.1" });
  assert.match(M.budujHtml(w), /Odśwież stronę/);
  const d = model();
  d.encje = [{ id: "sensor.a", imie: "Alex" }, { id: "sensor.b", imie: "Ola" }];
  const h = M.budujHtml(d);
  assert.match(h, /data-akcja="dziecko" data-id="0"/);
  assert.match(h, /data-akcja="dziecko" data-id="1"/);
});

test("HTML: pusta frekwencja nie wywala karty", () => {
  const h = M.budujHtml(model({}, {}, { lista: [], spoznienia: [], frekwencja: {}, imie: "" }));
  assert.match(h, /Frekwencja/);
  assert.match(h, /aria-label="Frekwencja —"/);
});

test("selektorAkcji", () => {
  assert.equal(M.selektorAkcji({ akcja: "wyb", id: "2026-12-08" }), '[data-akcja="wyb"][data-id="2026-12-08"]');
});

test("edytor: schema i etykiety", () => {
  for (const f of M.EDITOR_SCHEMA) assert.ok(M.ETYKIETY_EDYTORA[f.name], f.name);
});
