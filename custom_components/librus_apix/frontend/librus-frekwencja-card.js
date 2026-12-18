/*
 * librus-frekwencja-card - karta Lovelace z frekwencją i nieobecnościami z Librus Synergia.
 * Pierścień z procentem, liczniki, trzy widoki (kalendarz, lista, przedmioty) i generator tekstu
 * usprawiedliwienia dla wychowawcy (jeden e-mail na dowolny zestaw dni, także wielodniowych).
 * Samowystarczalny moduł (bez importów), czyta atrybuty sensora Nieobecności z integracji librus_apix.
 * Każda wartość z danych trafia do HTML wyłącznie przez esc().
 */

export const CARD_VERSION = "2.7.0";

export const WIDOKI = ["kalendarz", "lista", "przedmioty"];
export const PRZYCZYNY = {
  choroba: { etykieta: "Choroba", zdanie: "Przyczyną nieobecności była choroba." },
  lekarz: { etykieta: "Wizyta lekarska", zdanie: "Nieobecność była spowodowana wizytą lekarską." },
  rodzina: { etykieta: "Sprawy rodzinne", zdanie: "Nieobecność wynikała z ważnych spraw rodzinnych." },
  brak: { etykieta: "Bez przyczyny", zdanie: "" },
};
// Dzień z co najmniej tyloma lekcjami nieobecności uznajemy za nieobecny cały dzień
export const LEKCJI_CALY_DZIEN = 6;
export const PODPIS_DOMYSLNY = "[imię i nazwisko rodzica]";
export const SZABLON_DOMYSLNY =
  "Dzień dobry,\n\nuprzejmie proszę o usprawiedliwienie nieobecności mojego dziecka{dziecko} {dni}.{przyczyna}\n\nZ poważaniem\n{podpis}";

const DNI_TYG = ["niedziela", "poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota"];
const DNI_TYG_SKROT = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"];
const MIESIACE = [
  "styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec",
  "lipiec", "sierpień", "wrzesień", "październik", "listopad", "grudzień",
];
const DZIEN_MS = 864e5;
const LIMIT_LISTY = 15;

// ---------- czyste funkcje (testowane w Node) ----------

const ESC_MAPA = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;" };

export function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/[&<>"'`]/g, (z) => ESC_MAPA[z]);
}

const RE_ISO = /^\d{4}-\d{2}-\d{2}$/;
const pad = (n) => String(n).padStart(2, "0");

/** Data ISO (RRRR-MM-DD) jako północ UTC, żeby zmiana czasu nie psuła arytmetyki dni. */
function parsujIso(iso) {
  const [r, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(r, m - 1, d));
}

const doIso = (d) => d.toISOString().slice(0, 10);

export function dataIso(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** 2026-12-08 -> 08.12.2026 */
export function formatDaty(iso) {
  const [r, m, d] = iso.split("-");
  return `${d}.${m}.${r}`;
}

const formatKrotki = (iso) => `${iso.slice(8, 10)}.${iso.slice(5, 7)}`;

export function nazwaDnia(iso) {
  return DNI_TYG[parsujIso(iso).getUTCDay()];
}

/** Następny dzień szkolny po podanym (sobota i niedziela są pomijane). */
export function nastepnyDzienSzkolny(iso) {
  let d = parsujIso(iso);
  do {
    d = new Date(d.getTime() + DZIEN_MS);
  } while (d.getUTCDay() === 0 || d.getUTCDay() === 6);
  return doIso(d);
}

/** Dzielenie posortowanych rosnąco dat na serie kolejnych dni szkolnych (weekend nie przerywa serii). */
export function serieDni(daty) {
  const serie = [];
  let biezaca = null;
  for (const d of daty) {
    if (biezaca && nastepnyDzienSzkolny(biezaca[biezaca.length - 1]) === d) biezaca.push(d);
    else {
      biezaca = [d];
      serie.push(biezaca);
    }
  }
  return serie;
}

function odmiana(n, [jeden, kilka, wiele]) {
  if (n === 1) return jeden;
  const r10 = n % 10;
  const r100 = n % 100;
  return r10 >= 2 && r10 <= 4 && (r100 < 12 || r100 > 14) ? kilka : wiele;
}

export function czyInnaWersja(wersjaIntegracji) {
  return Boolean(wersjaIntegracji) && String(wersjaIntegracji) !== CARD_VERSION;
}

function liczbaOpcj(config, klucz, domyslna, min, max) {
  const v = config[klucz];
  if (v === undefined || v === null || v === "") return domyslna;
  const n = Number(v);
  if (!Number.isFinite(n) || n < min || n > max) throw new Error(`Pole „${klucz}” musi być liczbą od ${min} do ${max}`);
  return n;
}

export function normalizujKonfig(config) {
  if (!config || typeof config !== "object") throw new Error("Brak konfiguracji karty");
  const widok = config.widok ?? "kalendarz";
  if (!WIDOKI.includes(widok)) throw new Error(`Nieznany widok „${widok}”. Dostępne: ${WIDOKI.join(", ")}`);
  const przyczyna = config.przyczyna ?? "choroba";
  if (!Object.prototype.hasOwnProperty.call(PRZYCZYNY, przyczyna))
    throw new Error(`Nieznana przyczyna „${przyczyna}”. Dostępne: ${Object.keys(PRZYCZYNY).join(", ")}`);
  const prog_dobry = liczbaOpcj(config, "prog_dobry", 90, 0, 100);
  const prog_ostrzezenie = liczbaOpcj(config, "prog_ostrzezenie", 80, 0, 100);
  if (prog_ostrzezenie > prog_dobry) throw new Error("„prog_ostrzezenie” nie może być większy niż „prog_dobry”");
  const entities = Array.isArray(config.entities) ? config.entities.filter(Boolean) : [];
  return {
    entity: config.entity || null,
    entities,
    tytul: config.tytul ?? "",
    widok,
    prog_dobry,
    prog_ostrzezenie,
    usprawiedliwienie: config.usprawiedliwienie !== false,
    przyczyna,
    podpis: config.podpis ? String(config.podpis) : PODPIS_DOMYSLNY,
    szablon: config.szablon ? String(config.szablon) : SZABLON_DOMYSLNY,
    imie: config.imie ? String(config.imie) : "",
  };
}

/** Wpisy z atrybutów sensora: nieobecności (status n/u) i spóźnienia (sp), tylko z poprawną datą. */
export function normalizujWpisy(attrs) {
  const wpis = (w, status) => ({
    data: String(w?.data ?? ""),
    lekcja: Number.isFinite(Number(w?.numer_lekcji)) && w?.numer_lekcji !== null && w?.numer_lekcji !== "" ? Number(w.numer_lekcji) : null,
    przedmiot: String(w?.przedmiot ?? ""),
    nauczyciel: String(w?.nauczyciel ?? ""),
    temat: String(w?.temat ?? ""),
    semestr: Number(w?.semestr) || 0,
    status,
  });
  const lista = Array.isArray(attrs?.lista) ? attrs.lista : [];
  const spoznienia = Array.isArray(attrs?.spoznienia) ? attrs.spoznienia : [];
  return [
    ...lista.map((w) => wpis(w, w?.usprawiedliwiona ? "u" : "n")),
    ...spoznienia.map((w) => wpis(w, "sp")),
  ].filter((w) => RE_ISO.test(w.data));
}

export function filtrujSemestr(wpisy, semestr) {
  return semestr ? wpisy.filter((w) => w.semestr === semestr) : wpisy;
}

const rangaStatusu = { n: 3, u: 2, sp: 1 };

/** Wpisy pogrupowane po dniach, najnowszy dzień pierwszy; status dnia = najważniejszy z wpisów. */
export function grupujDni(wpisy) {
  const mapa = new Map();
  for (const w of wpisy) {
    if (!mapa.has(w.data)) mapa.set(w.data, []);
    mapa.get(w.data).push(w);
  }
  return [...mapa.entries()]
    .sort((a, b) => (a[0] < b[0] ? 1 : -1))
    .map(([data, lista]) => {
      lista.sort((a, b) => (a.lekcja ?? 99) - (b.lekcja ?? 99));
      const status = lista.reduce((acc, w) => (rangaStatusu[w.status] > rangaStatusu[acc] ? w.status : acc), "sp");
      return { data, wpisy: lista, status };
    });
}

export function statystyki(wpisy) {
  const dni = grupujDni(wpisy);
  return {
    nieusprawiedliwione: dni.filter((d) => d.status === "n").length,
    usprawiedliwione: dni.filter((d) => d.status === "u").length,
    spoznienia: wpisy.filter((w) => w.status === "sp").length,
    lekcjeDoUsprawiedliwienia: wpisy.filter((w) => w.status === "n").length,
  };
}

/** Dni z nieusprawiedliwionymi lekcjami, rosnąco: [{data, lekcje:[...], caly}] */
export function dniDoUsprawiedliwienia(wpisy) {
  return grupujDni(wpisy)
    .filter((d) => d.status === "n")
    .map((d) => {
      const lekcje = d.wpisy.filter((w) => w.status === "n").map((w) => w.lekcja).filter((l) => l !== null);
      const liczba = d.wpisy.filter((w) => w.status === "n").length;
      return { data: d.data, lekcje, caly: liczba >= LEKCJI_CALY_DZIEN };
    })
    .sort((a, b) => (a.data < b.data ? -1 : 1));
}

/** "3, 4, 5" -> "3–5", "1, 3" -> "1, 3" */
export function zakresLekcji(lekcje) {
  const l = [...new Set(lekcje)].sort((a, b) => a - b);
  if (!l.length) return "";
  if (l[l.length - 1] - l[0] + 1 === l.length) return l.length === 1 ? String(l[0]) : `${l[0]}–${l[l.length - 1]}`;
  return l.join(", ");
}

/** Lista z "oraz" przed ostatnim elementem. */
function polacz(czesci) {
  if (czesci.length <= 1) return czesci.join("");
  return `${czesci.slice(0, -1).join(", ")} oraz ${czesci[czesci.length - 1]}`;
}

/**
 * Część zdania z datami: "w dniu 12.12.2026", "w dniach od 08.12.2026 do 14.12.2026",
 * "w dniach 03.12.2026 oraz od 08.12.2026 do 10.12.2026". Dzień częściowy (pojedynczy) dostaje "(lekcje 3–5)".
 */
export function tekstDni(wybrane) {
  const dni = [...wybrane].sort((a, b) => (a.data < b.data ? -1 : 1));
  if (!dni.length) return "";
  const opis = new Map(dni.map((d) => [d.data, d]));
  const czesci = serieDni(dni.map((d) => d.data)).map((seria) => {
    if (seria.length > 1) return `od ${formatDaty(seria[0])} do ${formatDaty(seria[seria.length - 1])}`;
    const d = opis.get(seria[0]);
    const dopisek = !d.caly && d.lekcje.length ? ` (lekcje ${zakresLekcji(d.lekcje)})` : "";
    return `${formatDaty(seria[0])}${dopisek}`;
  });
  return `${dni.length === 1 ? "w dniu" : "w dniach"} ${polacz(czesci)}`;
}

/** Treść e-maila. Placeholdery szablonu: {dziecko} {dni} {przyczyna} {podpis}. */
export function budujTekst({ imie = "", wybrane = [], przyczyna = "choroba", podpis = PODPIS_DOMYSLNY, szablon = SZABLON_DOMYSLNY }) {
  if (!wybrane.length) return "Zaznacz co najmniej jeden dzień.";
  const zdanie = (PRZYCZYNY[przyczyna] ?? PRZYCZYNY.brak).zdanie;
  const wartosci = {
    dziecko: imie ? ` (${imie})` : "",
    dni: tekstDni(wybrane),
    przyczyna: zdanie ? ` ${zdanie}` : "",
    podpis,
  };
  return szablon.replace(/\{(dziecko|dni|przyczyna|podpis)\}/g, (_, k) => wartosci[k]);
}

export function budujTemat({ imie = "", wybrane = [] }) {
  if (!wybrane.length) return "";
  const daty = wybrane.map((d) => d.data).sort();
  const pierwsza = daty[0];
  const ostatnia = daty[daty.length - 1];
  const zakres = daty.length === 1 ? formatDaty(pierwsza) : `${formatKrotki(pierwsza)}–${formatDaty(ostatnia)}`;
  return `Usprawiedliwienie nieobecności${imie ? ` – ${imie}` : ""}, ${zakres}`;
}

/** Siatka miesiąca "RRRR-MM" (poniedziałek pierwszy): lista tygodni po 7 komórek {dzien, iso} lub null. */
export function siatkaMiesiaca(ym) {
  const [r, m] = ym.split("-").map(Number);
  const pierwszy = new Date(Date.UTC(r, m - 1, 1));
  const przesuniecie = (pierwszy.getUTCDay() + 6) % 7;
  const dniWMiesiacu = new Date(Date.UTC(r, m, 0)).getUTCDate();
  const komorki = Array(przesuniecie).fill(null);
  for (let d = 1; d <= dniWMiesiacu; d++) komorki.push({ dzien: d, iso: `${ym}-${pad(d)}` });
  while (komorki.length % 7) komorki.push(null);
  const tygodnie = [];
  for (let i = 0; i < komorki.length; i += 7) tygodnie.push(komorki.slice(i, i + 7));
  return tygodnie;
}

export function przesunMiesiac(ym, delta) {
  const [r, m] = ym.split("-").map(Number);
  const d = new Date(Date.UTC(r, m - 1 + delta, 1));
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}`;
}

export function nazwaMiesiaca(ym) {
  const [r, m] = ym.split("-").map(Number);
  return `${MIESIACE[m - 1]} ${r}`;
}

/** Nieobecności (bez spóźnień) według przedmiotu, najwięcej pierwsze. */
export function wgPrzedmiotow(wpisy) {
  const mapa = new Map();
  for (const w of wpisy) {
    if (w.status === "sp") continue;
    const nazwa = w.przedmiot || "Bez przedmiotu";
    const el = mapa.get(nazwa) ?? { nazwa, razem: 0, nieusprawiedliwione: 0 };
    el.razem += 1;
    if (w.status === "n") el.nieusprawiedliwione += 1;
    mapa.set(nazwa, el);
  }
  return [...mapa.values()].sort((a, b) => b.razem - a.razem || a.nazwa.localeCompare(b.nazwa, "pl"));
}

export function kolorFrekwencji(procent, cfg) {
  if (procent === null || procent === undefined) return "brak";
  if (procent >= cfg.prog_dobry) return "dobra";
  if (procent >= cfg.prog_ostrzezenie) return "srednia";
  return "zla";
}

/** Procent frekwencji dla wybranego semestru (0 = cały rok). */
export function procentDla(frekwencja, semestr) {
  const f = frekwencja ?? {};
  const v = semestr === 1 ? f.semestr_1 : semestr === 2 ? f.semestr_2 : f.calosc;
  return typeof v === "number" ? v : null;
}

export function liczbaPl(v) {
  return v === null || v === undefined ? "—" : String(Math.round(v * 10) / 10).replace(".", ",");
}

const EMOJI_PRZEDMIOTOW = [
  [/wychowanie fizyczne|^w-?f$/, "⚽"], [/matemat/, "🔢"], [/polski/, "📖"], [/angiel/, "🇬🇧"], [/niemiec/, "🇩🇪"],
  [/francus/, "🇫🇷"], [/histori/, "🏛️"], [/geograf/, "🌍"], [/biolog|przyrod/, "🌿"], [/chemi/, "🧪"],
  [/fizyk/, "⚛️"], [/informat/, "💻"], [/plastyk/, "🎨"], [/muzyk/, "🎵"], [/religi/, "✝️"], [/wychowawc/, "👥"],
];

export function emojiPrzedmiotu(nazwa) {
  const n = String(nazwa ?? "").toLowerCase();
  return (EMOJI_PRZEDMIOTOW.find(([re]) => re.test(n)) ?? [null, "📚"])[1];
}

/** Sensory frekwencji z integracji (atrybuty `lista` + `nieusprawiedliwione` + `frekwencja`). */
export function znajdzEncjeFrekwencji(hass) {
  const wynik = [];
  for (const [id, st] of Object.entries(hass?.states ?? {})) {
    if (!id.startsWith("sensor.")) continue;
    const a = st?.attributes ?? {};
    if (Array.isArray(a.lista) && "nieusprawiedliwione" in a && "frekwencja" in a) wynik.push(id);
  }
  const platformy = hass?.entities;
  if (platformy) {
    const librus = wynik.filter((id) => platformy[id]?.platform === "librus_apix");
    if (librus.length) return librus;
  }
  return wynik;
}

// ---------- widok ----------

const STATUS = {
  n: { klasa: "nb", nazwa: "nieusprawiedliwiona" },
  u: { klasa: "ub", nazwa: "usprawiedliwiona" },
  sp: { klasa: "sp", nazwa: "spóźnienie" },
};

function przycisk(akcja, atrybuty, tresc, klasa = "", aktywny = null) {
  const dane = Object.entries(atrybuty)
    .map(([k, v]) => ` data-${k}="${esc(v)}"`)
    .join("");
  const aria = aktywny === null ? "" : ` aria-pressed="${aktywny}"`;
  return `<button class="${klasa}" data-akcja="${akcja}"${dane}${aria}>${tresc}</button>`;
}

function pierscien(procent, kolor) {
  const obwod = 2 * Math.PI * 40;
  const dl = procent === null ? 0 : Math.max(0, Math.min(100, procent)) * obwod / 100;
  const tekst = procent === null ? "—" : `${liczbaPl(procent)}%`;
  return `<svg class="pierscien ${kolor}" viewBox="0 0 96 96" role="img" aria-label="Frekwencja ${esc(tekst)}">
    <circle class="tor" cx="48" cy="48" r="40" fill="none" stroke-width="9"/>
    <circle class="luk" cx="48" cy="48" r="40" fill="none" stroke-width="9" stroke-linecap="round"
      stroke-dasharray="${dl.toFixed(1)} ${obwod.toFixed(1)}" transform="rotate(-90 48 48)"/>
    <text x="48" y="54" text-anchor="middle">${esc(tekst)}</text></svg>`;
}

function opisWpisu(w) {
  const lekcja = w.lekcja === null ? "" : `lekcja ${w.lekcja}`;
  const czesci = [lekcja, w.przedmiot].filter(Boolean).join(" · ");
  const dodatek = [w.nauczyciel, w.temat].filter(Boolean).join(" · ");
  return `<li class="wpis"><span class="kropka ${STATUS[w.status].klasa}"></span>
    <div><div>${esc(czesci || "Wpis")} <span class="etyk">${STATUS[w.status].nazwa}</span></div>
    ${dodatek ? `<div class="dod">${esc(dodatek)}</div>` : ""}</div></li>`;
}

function widokKalendarza(m, wpisy) {
  const dni = new Map(grupujDni(wpisy).map((d) => [d.data, d]));
  const ym = m.ui.miesiac;
  const tygodnie = siatkaMiesiaca(ym);
  const naglowek = DNI_TYG_SKROT.map((d) => `<div class="kh">${d}</div>`).join("");
  const komorki = tygodnie
    .flat()
    .map((k) => {
      if (!k) return `<div></div>`;
      const dzien = dni.get(k.iso);
      const dzis = k.iso === m.dzisIso ? " dzis" : "";
      if (!dzien) return `<div class="kd${dzis}"><span>${k.dzien}</span></div>`;
      const wybrany = m.ui.dzien === k.iso ? " wybrany" : "";
      const opis = `${formatDaty(k.iso)}: ${STATUS[dzien.status].nazwa}`;
      return `<button class="kd ma ${STATUS[dzien.status].klasa}${dzis}${wybrany}" data-akcja="dzien" data-id="${esc(k.iso)}"
        aria-label="${esc(opis)}" aria-pressed="${m.ui.dzien === k.iso}"><span>${k.dzien}</span><i class="kropka ${STATUS[dzien.status].klasa}"></i></button>`;
    })
    .join("");
  const wybrany = m.ui.dzien ? dni.get(m.ui.dzien) : null;
  const szczegoly = wybrany
    ? `<div class="szczegoly"><div class="sz-tytul">${esc(nazwaDnia(wybrany.data))}, ${esc(formatDaty(wybrany.data))}</div>
       <ul>${wybrany.wpisy.map(opisWpisu).join("")}</ul></div>`
    : "";
  return `<div class="miesiac"><button class="strzalka" data-akcja="mies" data-t="-1" aria-label="Poprzedni miesiąc">‹</button>
    <span class="mies-nazwa">${esc(nazwaMiesiaca(ym))}</span>
    <button class="strzalka" data-akcja="mies" data-t="1" aria-label="Następny miesiąc">›</button></div>
    <div class="kalendarz">${naglowek}${komorki}</div>
    <div class="legenda"><span><i class="kropka nb"></i> nieusprawiedliwiona</span><span><i class="kropka ub"></i> usprawiedliwiona</span><span><i class="kropka sp"></i> spóźnienie</span></div>
    ${szczegoly}`;
}

/** Dzień częściowy: lekcje zgrupowane po przedmiocie ("lekcje 3–5 · Fizyka; spóźnienie · Matematyka"). */
export function opisCzesci(wpisy) {
  const grupy = new Map();
  for (const w of wpisy) {
    const klucz = `${w.status === "sp" ? "sp" : "nb"}|${w.przedmiot}`;
    if (!grupy.has(klucz)) grupy.set(klucz, { sp: w.status === "sp", przedmiot: w.przedmiot, lekcje: [] });
    if (w.lekcja !== null) grupy.get(klucz).lekcje.push(w.lekcja);
  }
  return [...grupy.values()]
    .map((g) => {
      const l = zakresLekcji(g.lekcje);
      const lekcje = l ? `${g.lekcje.length > 1 ? "lekcje" : "lekcja"} ${l}` : "";
      return [g.sp ? "spóźnienie" : "", lekcje, g.przedmiot].filter(Boolean).join(" · ");
    })
    .join("; ");
}

function widokListy(m, wpisy) {
  const dni = grupujDni(wpisy);
  if (!dni.length) return `<div class="pusto">Brak wpisów w tym okresie.</div>`;
  const widoczne = m.ui.pokazWszystko ? dni : dni.slice(0, LIMIT_LISTY);
  const wiersze = widoczne
    .map((d) => {
      const nb = d.wpisy.filter((w) => w.status !== "sp");
      const caly = nb.length >= LEKCJI_CALY_DZIEN && nb.every((w) => w.status === nb[0].status);
      const opis = caly
        ? `Cały dzień, ${nb.length} ${odmiana(nb.length, ["lekcja", "lekcje", "lekcji"])}`
        : opisCzesci(d.wpisy);
      return `<div class="wiersz"><i class="kropka ${STATUS[d.status].klasa}"></i>
        <div class="w-data"><b>${esc(formatKrotki(d.data))}</b><span>${esc(nazwaDnia(d.data))}</span></div>
        <div class="w-opis">${esc(opis)}</div><div class="w-status">${STATUS[d.status].nazwa}</div></div>`;
    })
    .join("");
  const wiecej =
    !m.ui.pokazWszystko && dni.length > LIMIT_LISTY
      ? `<button class="wiecej" data-akcja="wiecej">Pokaż starsze (${dni.length - LIMIT_LISTY})</button>`
      : "";
  return `<div class="lista">${wiersze}</div>${wiecej}`;
}

function widokPrzedmiotow(wpisy) {
  const dane = wgPrzedmiotow(wpisy);
  if (!dane.length) return `<div class="pusto">Brak nieobecności w tym okresie.</div>`;
  const maks = dane[0].razem;
  return `<div class="przedmioty">${dane
    .map(
      (p) => `<div class="prz"><span class="prz-nazwa">${emojiPrzedmiotu(p.nazwa)} ${esc(p.nazwa)}</span>
      <div class="pasek"><div class="pasek-w" style="width:${Math.round((p.razem / maks) * 100)}%"></div></div>
      <b>${p.razem}</b></div>`,
    )
    .join("")}</div>`;
}

function sekcjaUsprawiedliwienia(m, wszystkieWpisy) {
  const dni = dniDoUsprawiedliwienia(wszystkieWpisy);
  if (!dni.length) return "";
  const odznaczone = m.ui.odznaczone;
  const wybrane = dni.filter((d) => !odznaczone.has(d.data));
  const imie = m.imie;
  const tekst = budujTekst({ imie, wybrane, przyczyna: m.ui.przyczyna, podpis: m.cfg.podpis, szablon: m.cfg.szablon });
  const temat = budujTemat({ imie, wybrane });
  const chipyDni = dni
    .map((d) =>
      przycisk("wyb", { id: d.data }, `${esc(formatKrotki(d.data))}${d.caly ? "" : " (część)"}`, "chip", !odznaczone.has(d.data)),
    )
    .join("");
  const chipyPrzyczyn = Object.entries(PRZYCZYNY)
    .map(([k, p]) => przycisk("przyczyna", { p: k }, esc(p.etykieta), "chip", m.ui.przyczyna === k))
    .join("");
  const stan = (t) => (m.ui.skopiowano === t ? " ok" : "");
  const etyk = (t, a, b) => (m.ui.skopiowano === t ? a : b);
  return `<section class="usp"><h3>✉️ Usprawiedliwienie dla wychowawcy</h3>
    <div class="usp-et">Dni do usprawiedliwienia (zaznaczone wszystkie, odznacz niepotrzebne)</div><div class="chipy">${chipyDni}</div>
    <div class="usp-et">Przyczyna</div><div class="chipy">${chipyPrzyczyn}</div>
    <div class="usp-et">Temat: <span class="temat">${esc(temat)}</span></div>
    <textarea class="tresc" readonly rows="9" aria-label="Treść usprawiedliwienia">${esc(tekst)}</textarea>
    <div class="usp-akcje">
      <button class="kopiuj${stan("tresc")}" data-akcja="kopiuj" data-t="tresc">${etyk("tresc", "✓ Skopiowano", "📋 Kopiuj treść")}</button>
      <button class="kopiuj${stan("temat")}" data-akcja="kopiuj" data-t="temat">${etyk("temat", "✓ Skopiowano", "📋 Kopiuj temat")}</button>
    </div></section>`;
}

export function budujHtml(m) {
  const { cfg, ui } = m;
  const tytul = cfg.tytul || (m.imie ? `Frekwencja: ${m.imie}` : "Frekwencja");
  const przelacznik =
    m.encje && m.encje.length > 1
      ? `<div class="chipy dzieci">${m.encje
          .map((e, i) => przycisk("dziecko", { id: i }, esc(e.imie || e.id), "chip", i === ui.dziecko))
          .join("")}</div>`
      : "";
  const naglowek = `<div class="naglowek"><h2 class="tytul">${esc(tytul)}</h2></div>${przelacznik}`;
  if (m.blad) return `<ha-card>${naglowek}<div class="pusto">${esc(m.blad)}</div></ha-card>`;
  const wersja = czyInnaWersja(m.wersjaIntegracji)
    ? `<div class="wersja" role="status">Wersja karty (${esc(CARD_VERSION)}) różni się od integracji (${esc(m.wersjaIntegracji)}). Odśwież stronę (Ctrl+Shift+R).</div>`
    : "";
  const wpisySem = filtrujSemestr(m.wpisy, ui.semestr);
  const st = statystyki(wpisySem);
  const procent = procentDla(m.frekwencja, ui.semestr);
  const kolor = kolorFrekwencji(procent, cfg);
  const semestry = [[0, "Rok"], [1, "Sem. 1"], [2, "Sem. 2"]]
    .map(([s, e]) => przycisk("sem", { t: s }, e, "chip", ui.semestr === s))
    .join("");
  const licznik = (liczba, etykieta, klasa) => `<div class="licznik ${klasa}"><b>${liczba}</b><span>${etykieta}</span></div>`;
  const dniDoUsp = dniDoUsprawiedliwienia(m.wpisy);
  const alert = dniDoUsp.length
    ? `<div class="alert" role="status">⚠️ ${dniDoUsp.length} ${odmiana(dniDoUsp.length, ["dzień czeka", "dni czekają", "dni czeka"])} na usprawiedliwienie.${cfg.usprawiedliwienie ? " Tekst do wysłania jest na dole karty." : ""}</div>`
    : m.wpisy.length
      ? `<div class="alert ok" role="status">✅ Wszystkie nieobecności są usprawiedliwione.</div>`
      : "";
  const zakladka = (t, e) => przycisk("tryb", { t }, e, `zakladka${ui.tryb === t ? " aktywna" : ""}`, ui.tryb === t);
  const zakladki = `<div class="zakladki">${zakladka("kalendarz", "📅 Kalendarz")}${zakladka("lista", "📋 Lista")}${zakladka("przedmioty", "📚 Przedmioty")}</div>`;
  const tresc =
    ui.tryb === "kalendarz" ? widokKalendarza(m, wpisySem) : ui.tryb === "lista" ? widokListy(m, wpisySem) : widokPrzedmiotow(wpisySem);
  const usp = cfg.usprawiedliwienie ? sekcjaUsprawiedliwienia(m, m.wpisy) : "";
  return `<ha-card>${naglowek}${wersja}
    <div class="gora">${pierscien(procent, kolor)}
      <div class="liczniki">${licznik(st.nieusprawiedliwione, "dni nieusprawiedliwione", "nb")}${licznik(st.usprawiedliwione, "dni usprawiedliwione", "ub")}${licznik(st.spoznienia, odmiana(st.spoznienia, ["spóźnienie", "spóźnienia", "spóźnień"]), "sp")}</div></div>
    <div class="chipy">${semestry}</div>${alert}${zakladki}<div class="tresc-karty">${tresc}</div>${usp}</ha-card>`;
}

export const CSS = `
:host { display: block; }
ha-card { display: block; container-type: inline-size; padding: 12px 16px 16px; color: var(--primary-text-color); }
button { font: inherit; cursor: pointer; color: inherit; }
button:focus-visible, textarea:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; }
.naglowek { display: flex; align-items: center; margin-bottom: 8px; }
.tytul { font-size: 1.25rem; font-weight: 500; margin: 0; flex: 1; }
.wersja { padding: 6px 10px; margin-bottom: 8px; border-radius: 8px; font-size: .85rem; background: rgba(255,166,0,.18); }
.pusto { padding: 16px 4px; color: var(--secondary-text-color); text-align: center; }
.gora { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; margin-bottom: 8px; }
.pierscien { width: 96px; height: 96px; flex: none; }
.pierscien .tor { stroke: var(--secondary-background-color, rgba(127,127,127,.18)); }
.pierscien text { font-size: 19px; font-weight: 500; fill: var(--primary-text-color); }
.pierscien.dobra .luk { stroke: var(--success-color, #43a047); }
.pierscien.srednia .luk { stroke: var(--warning-color, #ffa600); }
.pierscien.zla .luk { stroke: var(--error-color, #db4437); }
.pierscien.brak .luk { stroke: transparent; }
.liczniki { display: flex; gap: 8px; flex-wrap: wrap; flex: 1; }
.licznik { flex: 1; min-width: 92px; padding: 8px 12px; border-radius: 8px; background: var(--secondary-background-color, rgba(127,127,127,.1)); }
.licznik b { display: block; font-size: 1.4rem; font-weight: 500; }
.licznik span { font-size: .75rem; color: var(--secondary-text-color); }
.licznik.nb b { color: var(--error-color, #db4437); }
.licznik.ub b { color: var(--success-color, #43a047); }
.licznik.sp b { color: var(--warning-color, #ffa600); }
.chipy { display: flex; gap: 6px; flex-wrap: wrap; margin: 6px 0; }
.chip { padding: 3px 12px; border-radius: 16px; font-size: .8rem; border: 1px solid var(--divider-color, #ccc); background: transparent; }
.chip[aria-pressed="true"] { background: var(--primary-color, #03a9f4); border-color: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
.alert { padding: 8px 12px; margin: 8px 0; border-radius: 8px; font-size: .9rem;
  background: color-mix(in srgb, var(--error-color, #db4437) 14%, transparent); }
.alert.ok { background: color-mix(in srgb, var(--success-color, #43a047) 14%, transparent); }
.zakladki { display: flex; gap: 6px; margin: 8px 0; flex-wrap: wrap; }
.zakladka { padding: 6px 12px; border-radius: 8px; border: none; background: var(--secondary-background-color, rgba(127,127,127,.1)); }
.zakladka.aktywna { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); font-weight: 500; }
.miesiac { display: flex; align-items: center; justify-content: center; gap: 12px; margin: 4px 0; }
.mies-nazwa { font-weight: 500; text-transform: capitalize; min-width: 150px; text-align: center; }
.strzalka { width: 32px; height: 32px; border-radius: 50%; border: 1px solid var(--divider-color, #ccc); background: transparent; font-size: 1.1rem; }
.kalendarz { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.kh { text-align: center; font-size: .7rem; color: var(--secondary-text-color); padding: 2px 0; }
.kd { aspect-ratio: 1.4; border-radius: 8px; border: 1px solid transparent; background: transparent; font-size: .85rem;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 3px; color: var(--secondary-text-color); padding: 0; }
.kd.dzis { border-color: var(--divider-color, #ccc); }
.kd.ma { color: var(--primary-text-color); background: var(--secondary-background-color, rgba(127,127,127,.1)); }
.kd.wybrany { border-color: var(--primary-color, #03a9f4); }
.kropka { display: inline-block; width: 8px; height: 8px; border-radius: 50%; flex: none; }
.kropka.nb { background: var(--error-color, #db4437); }
.kropka.ub { background: var(--success-color, #43a047); }
.kropka.sp { background: var(--warning-color, #ffa600); }
.legenda { display: flex; gap: 14px; flex-wrap: wrap; margin-top: 8px; font-size: .75rem; color: var(--secondary-text-color); }
.szczegoly { margin-top: 10px; padding: 8px 12px; border-radius: 8px; background: var(--secondary-background-color, rgba(127,127,127,.1)); }
.sz-tytul { font-weight: 500; text-transform: capitalize; margin-bottom: 4px; }
.szczegoly ul { list-style: none; margin: 0; padding: 0; }
.wpis { display: flex; gap: 8px; padding: 4px 0; align-items: flex-start; font-size: .9rem; }
.wpis .kropka { margin-top: 6px; }
.etyk { color: var(--secondary-text-color); font-size: .75rem; }
.dod { color: var(--secondary-text-color); font-size: .8rem; }
.wiersz { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-top: 1px solid var(--divider-color, #e0e0e0); font-size: .9rem; }
.w-data { min-width: 76px; display: flex; flex-direction: column; }
.w-data span { font-size: .75rem; color: var(--secondary-text-color); }
.w-opis { flex: 1; }
.w-status { font-size: .75rem; color: var(--secondary-text-color); text-align: right; }
.wiecej { margin-top: 8px; padding: 6px 12px; border-radius: 8px; border: 1px solid var(--divider-color, #ccc); background: transparent; }
.prz { display: flex; align-items: center; gap: 10px; padding: 6px 0; font-size: .9rem; }
.prz-nazwa { width: 130px; flex: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.pasek { flex: 1; height: 8px; border-radius: 4px; background: var(--secondary-background-color, rgba(127,127,127,.1)); }
.pasek-w { height: 100%; border-radius: 4px; background: var(--error-color, #db4437); }
@container (max-width: 440px) {
  .wiersz { flex-wrap: wrap; }
  .w-status { width: 100%; text-align: left; padding-left: 18px; }
  .prz-nazwa { width: 100px; }
}
.usp { margin-top: 16px; padding-top: 12px; border-top: 1px solid var(--divider-color, #e0e0e0); }
.usp h3 { margin: 0 0 8px; font-size: 1rem; font-weight: 500; }
.usp-et { font-size: .75rem; color: var(--secondary-text-color); margin-top: 6px; }
.temat { color: var(--primary-text-color); }
.tresc { width: 100%; box-sizing: border-box; margin-top: 6px; padding: 10px 12px; border-radius: 8px; resize: vertical;
  border: 1px solid var(--divider-color, #ccc); background: var(--secondary-background-color, rgba(127,127,127,.1));
  color: var(--primary-text-color); font: inherit; font-size: .9rem; line-height: 1.5; }
.usp-akcje { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
.kopiuj { padding: 8px 14px; border-radius: 8px; border: 1px solid var(--divider-color, #ccc); background: transparent; }
.kopiuj:first-child { background: var(--primary-color, #03a9f4); border-color: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
.kopiuj.ok { background: var(--success-color, #43a047); border-color: var(--success-color, #43a047); color: #fff; }
`;

// ---------- element niestandardowy ----------

const Baza = typeof HTMLElement !== "undefined" ? HTMLElement : class {};

function biezacyMiesiac(wpisy, dzisIso) {
  const najnowszy = wpisy.map((w) => w.data).sort().pop();
  return (najnowszy ?? dzisIso).slice(0, 7);
}

export class LibrusFrekwencjaCard extends Baza {
  constructor() {
    super();
    this._cfg = null;
    this._hass = null;
    this._podpis = "";
    this._ui = {
      tryb: "kalendarz", semestr: 0, miesiac: null, dzien: null, pokazWszystko: false,
      odznaczone: new Set(), przyczyna: "choroba", skopiowano: "", dziecko: 0,
    };
    if (this.attachShadow) this.attachShadow({ mode: "open" });
  }

  static getConfigElement() {
    return document.createElement("librus-frekwencja-card-editor");
  }

  static getStubConfig(hass) {
    const [entity] = znajdzEncjeFrekwencji(hass);
    return { type: "custom:librus-frekwencja-card", ...(entity ? { entity } : {}) };
  }

  setConfig(config) {
    this._cfg = normalizujKonfig(config);
    this._ui.tryb = this._cfg.widok;
    this._ui.przyczyna = this._cfg.przyczyna;
    this._ui.miesiac = null;
    this._podpis = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const e = this._encja();
    const st = e ? hass?.states?.[e.id] : null;
    const podpis = `${e?.id}|${st?.last_updated ?? ""}|${st?.state ?? ""}`;
    if (podpis !== this._podpis) {
      this._podpis = podpis;
      this._render();
    }
  }

  getCardSize() {
    return 10;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  connectedCallback() {
    if (this.shadowRoot && !this._klik) {
      this._klik = (e) => this._obsluzKlik(e);
      this.shadowRoot.addEventListener("click", this._klik);
    }
  }

  /** Lista encji dzieci: `entities` z konfiguracji, pojedyncze `entity` albo wykryte automatycznie. */
  _encje() {
    const cfg = this._cfg;
    if (!cfg) return [];
    const ids = cfg.entities.length ? cfg.entities : cfg.entity ? [cfg.entity] : this._hass ? znajdzEncjeFrekwencji(this._hass).slice(0, 1) : [];
    return ids.map((id) => ({ id, imie: this._hass?.states?.[id]?.attributes?.imie || "" }));
  }

  _encja() {
    const lista = this._encje();
    return lista[Math.min(this._ui.dziecko, Math.max(lista.length - 1, 0))] ?? null;
  }

  _obsluzKlik(e) {
    const el = e.target?.closest?.("[data-akcja]");
    if (!el) return;
    const ui = this._ui;
    const { id, p, t } = el.dataset;
    const kotwica = { selektor: selektorAkcji(el.dataset), gora: el.getBoundingClientRect?.().top ?? null };
    switch (el.dataset.akcja) {
      case "tryb":
        ui.tryb = t;
        break;
      case "sem":
        ui.semestr = Number(t);
        ui.miesiac = null;
        ui.dzien = null;
        ui.pokazWszystko = false;
        break;
      case "mies":
        ui.miesiac = przesunMiesiac(ui.miesiac ?? dataIso(new Date()).slice(0, 7), Number(t));
        ui.dzien = null;
        break;
      case "dzien":
        ui.dzien = ui.dzien === id ? null : id;
        break;
      case "wiecej":
        ui.pokazWszystko = true;
        break;
      case "wyb":
        if (ui.odznaczone.has(id)) ui.odznaczone.delete(id);
        else ui.odznaczone.add(id);
        break;
      case "przyczyna":
        ui.przyczyna = p;
        break;
      case "dziecko":
        ui.dziecko = Number(id);
        ui.miesiac = null;
        ui.dzien = null;
        ui.odznaczone = new Set();
        break;
      case "kopiuj":
        this._kopiuj(t);
        return;
      default:
        return;
    }
    this._render();
    this._przywrocPozycje(kotwica);
  }

  async _kopiuj(co) {
    const tekst = co === "temat" ? this._temat : this._tekst;
    // Bez zaznaczonych dni temat jest pusty, a treść to tylko podpowiedź: nie kopiujemy jej do schowka
    if (!tekst || !this._temat) return;
    let udalo = false;
    try {
      await navigator.clipboard.writeText(tekst);
      udalo = true;
    } catch (_) {
      // brak uprawnień do schowka (np. http w aplikacji mobilnej): zaznaczamy pole i kopiujemy starą metodą
      const pole = this.shadowRoot?.querySelector(".tresc");
      if (pole && co === "tresc") {
        pole.focus();
        pole.select();
        try {
          udalo = document.execCommand("copy");
        } catch (_e) {
          udalo = false;
        }
      } else if (pole) {
        pole.focus();
        pole.select();
      }
    }
    if (!udalo) return;
    this._ui.skopiowano = co;
    this._render();
    clearTimeout(this._zegar);
    this._zegar = setTimeout(() => {
      this._ui.skopiowano = "";
      this._render();
    }, 2000);
  }

  _przywrocPozycje(kotwica) {
    if (!kotwica?.selektor || !this.shadowRoot?.querySelector) return;
    const el = this.shadowRoot.querySelector(kotwica.selektor);
    if (!el) return;
    try {
      el.focus?.({ preventScroll: true });
    } catch (_) {
      // starsze przeglądarki bez preventScroll
    }
    if (kotwica.gora === null) return;
    const roznica = el.getBoundingClientRect().top - kotwica.gora;
    if (Math.abs(roznica) < 1) return;
    const przewijany = przewijanyPrzodek(this);
    if (przewijany) przewijany.scrollTop += roznica;
    else globalThis.scrollBy?.(0, roznica);
  }

  _model() {
    const cfg = this._cfg;
    const dzisIso = dataIso(new Date());
    const encje = this._encje();
    const e = this._encja();
    const st = e ? this._hass?.states?.[e.id] : null;
    let blad = null;
    let wpisy = [];
    let frekwencja = null;
    let wersjaIntegracji = null;
    let imie = cfg.imie;
    if (!this._hass) blad = "Wczytywanie…";
    else if (!e) blad = "Nie znaleziono sensora Nieobecności. Ustaw pole „entity”.";
    else if (!st || st.state === "unavailable" || st.state === "unknown") blad = `Encja ${e.id} jest niedostępna`;
    else {
      wpisy = normalizujWpisy(st.attributes);
      frekwencja = st.attributes?.frekwencja ?? null;
      wersjaIntegracji = st.attributes?.wersja_integracji ?? null;
      imie = imie || st.attributes?.imie || "";
    }
    if (!this._ui.miesiac) this._ui.miesiac = biezacyMiesiac(filtrujSemestr(wpisy, this._ui.semestr), dzisIso);
    return { cfg, ui: this._ui, wpisy, frekwencja, imie, encje, dzisIso, wersjaIntegracji, blad };
  }

  _render() {
    if (!this._cfg || !this.shadowRoot) return;
    const m = this._model();
    const dni = dniDoUsprawiedliwienia(m.wpisy);
    const wybrane = dni.filter((d) => !this._ui.odznaczone.has(d.data));
    this._tekst = budujTekst({ imie: m.imie, wybrane, przyczyna: this._ui.przyczyna, podpis: this._cfg.podpis, szablon: this._cfg.szablon });
    this._temat = budujTemat({ imie: m.imie, wybrane });
    this.shadowRoot.innerHTML = `<style>${CSS}</style>${budujHtml(m)}`;
  }
}

export function selektorAkcji(dataset) {
  const cudzyslow = (v) => `"${String(v).replace(/["\\]/g, "\\$&")}"`;
  return ["akcja", "id", "p", "t"]
    .filter((k) => dataset?.[k] !== undefined)
    .map((k) => `[data-${k}=${cudzyslow(dataset[k])}]`)
    .join("");
}

/** Najbliższy przodek z własnym paskiem przewijania, także przez granice shadow DOM. */
function przewijanyPrzodek(el) {
  let n = el;
  while (n) {
    n = n.parentNode || n.host || null;
    if (!n || n.nodeType !== 1) continue;
    const styl = getComputedStyle(n);
    if (/(auto|scroll)/.test(styl.overflowY) && n.scrollHeight > n.clientHeight) return n;
  }
  const doc = el.ownerDocument;
  return doc?.scrollingElement && doc.scrollingElement.scrollHeight > doc.scrollingElement.clientHeight
    ? doc.scrollingElement
    : null;
}

// ---------- edytor wizualny ----------

export const EDITOR_SCHEMA = [
  { name: "entity", selector: { entity: { integration: "librus_apix", domain: "sensor" } } },
  { name: "tytul", selector: { text: {} } },
  {
    name: "widok",
    selector: {
      select: {
        mode: "dropdown",
        options: [
          { value: "kalendarz", label: "Kalendarz" },
          { value: "lista", label: "Lista" },
          { value: "przedmioty", label: "Przedmioty" },
        ],
      },
    },
  },
  { name: "prog_dobry", selector: { number: { min: 0, max: 100, mode: "box" } } },
  { name: "prog_ostrzezenie", selector: { number: { min: 0, max: 100, mode: "box" } } },
  { name: "usprawiedliwienie", selector: { boolean: {} } },
  {
    name: "przyczyna",
    selector: {
      select: { mode: "dropdown", options: Object.entries(PRZYCZYNY).map(([value, p]) => ({ value, label: p.etykieta })) },
    },
  },
  { name: "podpis", selector: { text: {} } },
];

export const ETYKIETY_EDYTORA = {
  entity: "Sensor Nieobecności (puste = wykryj automatycznie)",
  tytul: "Tytuł (puste = „Frekwencja: imię”)",
  widok: "Widok startowy",
  prog_dobry: "Frekwencja dobra od (%)",
  prog_ostrzezenie: "Frekwencja ostrzegawcza od (%)",
  usprawiedliwienie: "Pokaż generator usprawiedliwienia",
  przyczyna: "Domyślna przyczyna nieobecności",
  podpis: "Podpis w e-mailu (puste = pole do uzupełnienia)",
};

export class LibrusFrekwencjaCardEditor extends Baza {
  setConfig(config) {
    this._config = config;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (this._form) this._form.hass = hass;
  }

  _render() {
    if (!this._form) {
      this._form = document.createElement("ha-form");
      this._form.computeLabel = (s) => ETYKIETY_EDYTORA[s.name] ?? s.name;
      this._form.schema = EDITOR_SCHEMA;
      this._form.addEventListener("value-changed", (e) => {
        const config = { ...e.detail.value };
        for (const k of Object.keys(config)) if (config[k] === "" || config[k] === undefined) delete config[k];
        this.dispatchEvent(new CustomEvent("config-changed", { detail: { config }, bubbles: true, composed: true }));
      });
      this.appendChild(this._form);
    }
    this._form.hass = this._hass;
    this._form.data = { widok: "kalendarz", prog_dobry: 90, prog_ostrzezenie: 80, usprawiedliwienie: true, przyczyna: "choroba", ...this._config };
  }
}

if (typeof customElements !== "undefined") {
  if (!customElements.get("librus-frekwencja-card")) customElements.define("librus-frekwencja-card", LibrusFrekwencjaCard);
  if (!customElements.get("librus-frekwencja-card-editor")) customElements.define("librus-frekwencja-card-editor", LibrusFrekwencjaCardEditor);
  globalThis.customCards = globalThis.customCards || [];
  if (!globalThis.customCards.some((c) => c.type === "librus-frekwencja-card")) {
    globalThis.customCards.push({
      type: "librus-frekwencja-card",
      name: "Librus – frekwencja",
      description: "Frekwencja i nieobecności Librus: kalendarz, lista, przedmioty oraz gotowy tekst usprawiedliwienia dla wychowawcy",
      preview: true,
    });
  }
}
