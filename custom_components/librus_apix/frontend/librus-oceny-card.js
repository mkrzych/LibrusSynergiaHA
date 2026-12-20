/*
 * librus-oceny-card - karta Lovelace z ocenami Librus Synergia.
 * Dwa tryby: oś czasu (oceny po dniach, od najnowszej) i przedmioty (średnia ważona, trend, wykres).
 * Samowystarczalny moduł (bez importów), czyta atrybut `oceny_wg_przedmiotu` sensora Oceny z integracji librus_apix.
 * Każda wartość z danych trafia do HTML wyłącznie przez esc().
 */

export const CARD_VERSION = "2.8.0";

export const WIDOKI = ["os", "przedmioty"];
const DNI_TYG = ["Niedziela", "Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota"];
const DZIEN_MS = 864e5;
export const WAGA_SPRAWDZIANU = 3;

// ---------- czyste funkcje (testowane w Node) ----------

const ESC_MAPA = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;", "`": "&#96;" };

export function esc(v) {
  if (v === null || v === undefined) return "";
  return String(v).replace(/[&<>"'`]/g, (z) => ESC_MAPA[z]);
}

/** Małe litery, bez polskich znaków, tylko [a-z0-9] i pojedyncze spacje. */
export function normalizuj(tekst) {
  return String(tekst ?? "")
    .toLowerCase()
    .replace(/ł/g, "l")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

// Te same reguły (emoji i odcień) co w librus-card.js, żeby przedmioty wyglądały wszędzie tak samo.
const REGULY_PRZEDMIOTOW = [
  { re: /wychowanie fizyczne|(^| )w ?f( |$)/, emoji: "⚽", ton: 25 },
  { re: /edukacja dla bezpieczenstwa|(^| )edb( |$)/, emoji: "🩹", ton: 5 },
  { re: /zajecia z wychowawca|godzina z wychowawca|wychowawcz/, emoji: "👥", ton: 280 },
  { re: /matemat/, emoji: "🔢", ton: 210 },
  { re: /polski/, emoji: "📖", ton: 0 },
  { re: /angiel/, emoji: "🇬🇧", ton: 230 },
  { re: /niemiec/, emoji: "🇩🇪", ton: 45 },
  { re: /francus/, emoji: "🇫🇷", ton: 250 },
  { re: /hiszpan/, emoji: "🇪🇸", ton: 30 },
  { re: /wiedza o spoleczenstwie|(^| )wos( |$)/, emoji: "⚖️", ton: 190 },
  { re: /histori/, emoji: "🏛️", ton: 35 },
  { re: /geograf/, emoji: "🌍", ton: 160 },
  { re: /biolog/, emoji: "🌿", ton: 120 },
  { re: /przyrod/, emoji: "🌿", ton: 100 },
  { re: /chemi/, emoji: "🧪", ton: 290 },
  { re: /fizyk/, emoji: "⚛️", ton: 260 },
  { re: /informat/, emoji: "💻", ton: 200 },
  { re: /techni/, emoji: "🔧", ton: 20 },
  { re: /plastyk/, emoji: "🎨", ton: 320 },
  { re: /muzyk/, emoji: "🎵", ton: 340 },
  { re: /religi/, emoji: "✝️", ton: 50 },
  { re: /etyk/, emoji: "🤔", ton: 170 },
];

function hashTekstu(tekst) {
  let h = 5381;
  for (const z of String(tekst)) h = ((h * 33) ^ z.codePointAt(0)) >>> 0;
  return h;
}

function bezpiecznyKolor(kolor) {
  const k = String(kolor ?? "").trim();
  return /^[#\w\s%.,()/+-]{1,60}$/.test(k) ? k : "";
}

function znajdzNadpisanie(nazwa, nadpisania) {
  if (!nadpisania || typeof nadpisania !== "object") return null;
  if (Object.prototype.hasOwnProperty.call(nadpisania, nazwa)) return nadpisania[nazwa];
  const n = normalizuj(nazwa);
  for (const [klucz, wartosc] of Object.entries(nadpisania)) if (normalizuj(klucz) === n) return wartosc;
  return null;
}

/** Emoji, akcent i półprzezroczyste tło przedmiotu (format nadpisań jak w librus-card). */
export function stylPrzedmiotu(nazwa, nadpisania) {
  const n = normalizuj(nazwa);
  const regula = n ? REGULY_PRZEDMIOTOW.find((r) => r.re.test(n)) : null;
  const nad = znajdzNadpisanie(nazwa, nadpisania) || {};
  const emoji = nad.emoji ? String(nad.emoji) : regula ? regula.emoji : "📚";
  let kolor = bezpiecznyKolor(nad.kolor);
  if (!kolor) kolor = `${regula ? regula.ton : hashTekstu(n || "?") % 360} 65% 50%`;
  const trojka = /^\d/.test(kolor);
  return {
    emoji,
    akcent: trojka ? `hsl(${kolor})` : kolor,
    tlo: trojka ? `hsl(${kolor} / 0.18)` : `color-mix(in srgb, ${kolor} 18%, transparent)`,
  };
}

function liczbaOpcj(config, klucz, domyslna, min, max) {
  if (config[klucz] === undefined || config[klucz] === null || config[klucz] === "") return domyslna;
  const v = Number(config[klucz]);
  if (!Number.isFinite(v) || v < min || v > max) throw new Error(`Pole „${klucz}” musi być liczbą od ${min} do ${max}`);
  return v;
}

export function normalizujKonfig(config) {
  if (!config || typeof config !== "object") throw new Error("Brak konfiguracji karty");
  const widok = config.widok ?? "os";
  if (!WIDOKI.includes(widok)) throw new Error(`Nieznany widok „${widok}”. Dostępne: ${WIDOKI.join(", ")}`);
  const limit = liczbaOpcj(config, "limit", 20, 0, 500);
  if (!Number.isInteger(limit)) throw new Error("Pole „limit” musi być liczbą całkowitą");
  return {
    entity: config.entity || null,
    tytul: config.tytul ?? "Oceny",
    widok,
    prog: liczbaOpcj(config, "prog", 3, 1, 6),
    plus: liczbaOpcj(config, "plus", 0.5, 0, 1),
    minus: liczbaOpcj(config, "minus", 0.25, 0, 1),
    dni_nowe: liczbaOpcj(config, "dni_nowe", 2, 0, 30),
    limit,
    przedmioty: config.przedmioty && typeof config.przedmioty === "object" ? config.przedmioty : null,
  };
}

/** "RRRR-MM-DD" (opcjonalnie z godziną) albo "DD.MM.RRRR" -> lokalna data (północ) lub null. */
export function parsujDate(tekst) {
  const t = String(tekst ?? "").trim();
  let m = /^(\d{4})-(\d{2})-(\d{2})/.exec(t);
  if (m) return new Date(+m[1], +m[2] - 1, +m[3]);
  m = /^(\d{2})\.(\d{2})\.(\d{4})/.exec(t);
  if (m) return new Date(+m[3], +m[2] - 1, +m[1]);
  return null;
}

export function dataIso(d) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const ddmm = (d) => `${String(d.getDate()).padStart(2, "0")}.${String(d.getMonth() + 1).padStart(2, "0")}`;
const dniMiedzy = (a, b) => Math.round((b - a) / DZIEN_MS);

/** Wartość liczbowa oceny ("4+", "3-", "5") albo null dla ocen nieliczbowych (np, bz, opisowe). */
export function wartoscOceny(ocena, cfg = { plus: 0.5, minus: 0.25 }) {
  const m = /^([1-6])\s*([+-])?$/.exec(String(ocena ?? "").trim());
  if (!m) return null;
  return +m[1] + (m[2] === "+" ? cfg.plus : m[2] === "-" ? -cfg.minus : 0);
}

/** Klasa koloru odznaki: o1..o6 albo oinne. */
export function klasaOceny(ocena) {
  const m = /^\s*([1-6])/.exec(String(ocena ?? ""));
  return m ? `o${m[1]}` : "oinne";
}

/** Waga używana do średniej: brak/0 przy ocenie liczonej = 1 (szkoły bez średniej ważonej). */
export function wagaDoSredniej(g) {
  const w = Number(g?.waga);
  return Number.isFinite(w) && w > 0 ? w : 1;
}

/** Średnia ważona {sr, suma, wagi} z ocen liczbowych liczonych do średniej albo null. */
export function sredniaWazona(oceny, cfg) {
  let suma = 0;
  let wagi = 0;
  for (const g of oceny || []) {
    if (g.liczy === false) continue;
    const v = wartoscOceny(g.ocena, cfg);
    if (v === null) continue;
    const w = wagaDoSredniej(g);
    suma += v * w;
    wagi += w;
  }
  return wagi ? { sr: suma / wagi, suma, wagi } : null;
}

/** Trend: średnia z ostatnich 30 dni wobec całego okresu (gdy obie istnieją i są różnymi zbiorami). */
export function trend(oceny, dzisIso, cfg) {
  const dzis = parsujDate(dzisIso);
  const liczone = (oceny || []).filter((g) => g.liczy !== false && wartoscOceny(g.ocena, cfg) !== null);
  const ostatnie = liczone.filter((g) => g.data && dniMiedzy(g.data, dzis) <= 30);
  if (!ostatnie.length || ostatnie.length === liczone.length) return null;
  const roznica = sredniaWazona(ostatnie, cfg).sr - sredniaWazona(liczone, cfg).sr;
  if (roznica > 0.15) return { znak: "↗", klasa: "wzrost", opis: "rośnie w ostatnim miesiącu" };
  if (roznica < -0.15) return { znak: "↘", klasa: "spadek", opis: "spada w ostatnim miesiącu" };
  return { znak: "→", klasa: "stale", opis: "bez zmian w ostatnim miesiącu" };
}

/**
 * Jaka ocena z wagą WAGA_SPRAWDZIANU podniesie średnią do celu.
 * Cel: próg zagrożenia (gdy średnia jest poniżej), inaczej najbliższe ,50 albo pełna ocena wyżej.
 * Zwraca {cel, potrzeba} (potrzeba: 1-6, 0 = wystarczy dowolna, null = jedna ocena nie wystarczy) albo null.
 */
export function ilePotrzeba(sr, prog, waga = WAGA_SPRAWDZIANU) {
  if (!sr) return null;
  const calk = Math.floor(sr.sr);
  const cel = sr.sr < prog ? prog : sr.sr - calk < 0.5 ? calk + 0.5 : calk + 1;
  if (cel > 6) return null;
  const x = (cel * (sr.wagi + waga) - sr.suma) / waga;
  if (x <= 1) return { cel, potrzeba: 0 };
  if (x > 6) return { cel, potrzeba: null };
  return { cel, potrzeba: Math.ceil(x - 1e-9) };
}

/** Atrybut oceny_wg_przedmiotu -> płaska lista ocen z datami i identyfikatorami. */
export function normalizujOceny(wgPrzedmiotu, dzisIso, cfg) {
  const dzis = parsujDate(dzisIso);
  const wynik = [];
  if (!wgPrzedmiotu || typeof wgPrzedmiotu !== "object") return wynik;
  for (const [przedmiot, lista] of Object.entries(wgPrzedmiotu)) {
    if (!Array.isArray(lista)) continue;
    lista.forEach((g, i) => {
      if (!g || typeof g !== "object") return;
      const data = parsujDate(g.data);
      const waga = g.waga === null || g.waga === undefined || g.waga === "" ? null : Number(g.waga);
      wynik.push({
        id: `${przedmiot}|${i}`,
        kolejnosc: i,
        przedmiot,
        ocena: String(g.ocena ?? "").trim(),
        kategoria: String(g.kategoria ?? ""),
        nauczyciel: String(g.nauczyciel ?? ""),
        komentarz: String(g.komentarz ?? ""),
        tresc: String(g.tresc ?? ""),
        data,
        waga: Number.isFinite(waga) ? waga : null,
        liczy: typeof g.liczy_sie === "boolean" ? g.liczy_sie : null,
        nowa: Boolean(data && dzis && dniMiedzy(data, dzis) <= cfg.dni_nowe && dniMiedzy(data, dzis) >= 0),
        poprawia: (Array.isArray(g.poprawa) ? g.poprawa : [])
          .filter((p) => p && typeof p === "object" && String(p.ocena ?? "").trim())
          .map((p) => ({ ocena: String(p.ocena).trim(), kategoria: String(p.kategoria ?? "").trim(), id: null })),
        poprawionaNa: null,
        poprawionaId: null,
      });
    });
  }
  return polaczPoprawy(wynik);
}

/**
 * Łączy poprawę z oceną pierwotną. Librus podaje w poprawie tylko starą ocenę i jej kategorię,
 * więc szukamy w tym samym przedmiocie najpóźniejszej wcześniejszej oceny o tej wartości i kategorii,
 * której nie przypisano jeszcze innej poprawie. Pierwotna dostaje poprawionaNa/poprawionaId,
 * a wpis w poprawia - id pierwotnej (null, gdy jej nie ma, np. z poprzedniego semestru).
 */
export function polaczPoprawy(oceny) {
  const zajete = new Set();
  const wgCzasu = [...oceny].sort((a, b) => (a.data ?? 0) - (b.data ?? 0) || a.kolejnosc - b.kolejnosc);
  for (const popr of wgCzasu) {
    for (const wpis of popr.poprawia) {
      const kandydaci = wgCzasu.filter(
        (o) =>
          o !== popr &&
          o.przedmiot === popr.przedmiot &&
          !zajete.has(o.id) &&
          normalizuj(o.ocena) === normalizuj(wpis.ocena) &&
          (!wpis.kategoria || normalizuj(o.kategoria) === normalizuj(wpis.kategoria)) &&
          (!o.data || !popr.data || o.data <= popr.data),
      );
      const pierwotna = kandydaci[kandydaci.length - 1];
      if (!pierwotna) continue;
      zajete.add(pierwotna.id);
      wpis.id = pierwotna.id;
      pierwotna.poprawionaNa = popr.ocena;
      pierwotna.poprawionaId = popr.id;
    }
  }
  return oceny;
}

/** Atrybut uwagi (lista wpisów z sensora Oceny) -> uwagi z datami; nieprawidłowe wpisy są pomijane. */
export function normalizujUwagi(lista) {
  if (!Array.isArray(lista)) return [];
  const wynik = [];
  lista.forEach((u, i) => {
    if (!u || typeof u !== "object") return;
    const tresc = String(u.tresc ?? "").trim();
    if (!tresc) return;
    wynik.push({
      id: `uwaga|${i}`,
      kolejnosc: i,
      uwaga: true,
      tresc,
      typ: u.typ === "pochwala" || u.typ === "uwaga" ? u.typ : "informacja",
      kategoria: String(u.kategoria ?? ""),
      nauczyciel: String(u.nauczyciel ?? ""),
      data: parsujDate(u.data),
    });
  });
  return wynik;
}

/** Od najnowszej; przy tej samej dacie późniejsza w Librusie wyżej, oceny bez daty na końcu. */
export function sortujOdNajnowszej(oceny) {
  return [...oceny].sort((a, b) => (b.data ?? 0) - (a.data ?? 0) || b.kolejnosc - a.kolejnosc);
}

export function znajdzEncjeOcen(hass) {
  const wynik = [];
  for (const [id, st] of Object.entries(hass?.states ?? {})) {
    if (!id.startsWith("sensor.")) continue;
    const a = st?.attributes ?? {};
    if (a.oceny_wg_przedmiotu && typeof a.oceny_wg_przedmiotu === "object" && "liczba_przedmiotow" in a) wynik.push(id);
  }
  const platformy = hass?.entities;
  if (platformy) {
    const librus = wynik.filter((id) => platformy[id]?.platform === "librus_apix");
    if (librus.length) return librus;
  }
  return wynik;
}

export function czyInnaWersja(wersjaIntegracji) {
  return Boolean(wersjaIntegracji) && String(wersjaIntegracji) !== CARD_VERSION;
}

export function liczbaPl(v) {
  return v === null || v === undefined ? "—" : v.toFixed(2).replace(".", ",");
}

function odmiana(n, [jeden, kilka, wiele]) {
  if (n === 1) return jeden;
  const r10 = n % 10;
  const r100 = n % 100;
  return r10 >= 2 && r10 <= 4 && (r100 < 12 || r100 > 14) ? kilka : wiele;
}
const OCENY_SLOWA = ["ocena", "oceny", "ocen"];

export function etykietaDnia(data, dzisIso) {
  const r = dniMiedzy(data, parsujDate(dzisIso));
  if (r === 0) return "Dziś";
  if (r === 1) return "Wczoraj";
  return DNI_TYG[data.getDay()];
}

// ---------- renderowanie (czysty HTML z modelu) ----------

function odznaka(g, mala = false) {
  const w = g.waga >= 3 ? 3 : g.waga === 2 ? 2 : 1;
  const opisowa = klasaOceny(g.ocena) === "oinne" && (g.ocena.length > 3 || /^oo$/i.test(g.ocena));
  const tekst = opisowa ? "op." : g.ocena || "?";
  const nieLiczy = g.liczy === false || wartoscOceny(g.ocena) === null;
  const tytul = g.poprawionaNa ? `${g.ocena}, poprawiona na ${g.poprawionaNa}` : g.ocena;
  return `<span class="badge ${klasaOceny(g.ocena)} w${w}${mala ? " mala" : ""}${nieLiczy ? " nie-liczy" : ""}${g.poprawionaNa ? " poprawiona" : ""}" title="${esc(tytul)}">${esc(tekst)}</span>`;
}

/** Stara ocena przed poprawą: mała, przekreślona, ze strzałką. */
function staraOcena(ocena) {
  return `<span class="badge ${klasaOceny(ocena)} mala stara" title="${esc(`poprawa oceny ${ocena}`)}">${esc(ocena)}</span><span class="strzalka-popr" aria-hidden="true">→</span>`;
}

/** Odznaki przedmiotu w kolejności Librusa; pierwotna i poprawa stoją razem jak w Librusie: [2 → 4]. */
export function odznakiPrzedmiotu(lista) {
  const wgId = new Map(lista.map((g) => [g.id, g]));
  const pokazane = new Set();
  const czesci = [];
  for (const g of lista) {
    if (pokazane.has(g.id)) continue;
    pokazane.add(g.id);
    if (g.poprawionaId && wgId.has(g.poprawionaId)) {
      const nowa = wgId.get(g.poprawionaId);
      pokazane.add(nowa.id);
      czesci.push(`<span class="para" title="${esc(`${g.ocena} poprawiona na ${nowa.ocena}`)}">${odznaka(g, true)}<span class="strzalka-popr" aria-hidden="true">→</span>${nowa.poprawia.filter((p) => !p.id).map((p) => staraOcena(p.ocena)).join("")}${odznaka(nowa, true)}</span>`);
      continue;
    }
    const bezPierwotnej = g.poprawia.filter((p) => !p.id);
    czesci.push(bezPierwotnej.length
      ? `<span class="para">${bezPierwotnej.map((p) => staraOcena(p.ocena)).join("")}${odznaka(g, true)}</span>`
      : odznaka(g, true));
  }
  return czesci.join("");
}

function wierszOceny(g, m, { wPrzedmiocie = false } = {}) {
  const s = stylPrzedmiotu(g.przedmiot, m.cfg.przedmioty);
  const otw = m.ui.rozwiniete.has(g.id);
  const glowna = wPrzedmiocie ? esc(g.kategoria || "Ocena") : `${esc(s.emoji)} ${esc(g.przedmiot)}`;
  const podstawa = wPrzedmiocie ? (g.data ? ddmm(g.data) : "") : esc(g.kategoria);
  const opisPoprawy = g.poprawia.length
    ? `Poprawa oceny ${g.poprawia.map((p) => esc(p.ocena)).join(" i ")}`
    : "";
  const pod = [opisPoprawy, podstawa].filter(Boolean).join(" · ");
  const znacznik = g.poprawionaNa ? `<span class="tag-popr">poprawiona na ${esc(g.poprawionaNa)}</span>` : "";
  const liczona = g.liczy !== false && wartoscOceny(g.ocena, m.cfg) !== null;
  const waga = liczona && g.waga
    ? `<span class="waga" title="waga ${esc(g.waga)}"><span class="dl">waga </span><span class="kr">×</span>${esc(g.waga)}</span>`
    : liczona ? "" : `<span class="waga nie">nie liczy się</span>`;
  const szczeg = otw
    ? `<dl class="szczegoly">
      ${klasaOceny(g.ocena) === "oinne" ? `<dt>Ocena</dt><dd>${esc(g.ocena)}</dd>` : ""}
      ${g.nauczyciel ? `<dt>Nauczyciel</dt><dd>${esc(g.nauczyciel)}</dd>` : ""}
      ${g.data ? `<dt>Data</dt><dd>${esc(ddmm(g.data))}.${g.data.getFullYear()}</dd>` : ""}
      <dt>Do średniej</dt><dd>${liczona ? `tak${g.waga ? `, waga ${esc(g.waga)}` : ""}` : "nie"}</dd>
      ${g.poprawia.length ? `<dt>Poprawia</dt><dd>${g.poprawia.map((p) => `${esc(p.ocena)}${p.kategoria ? ` (${esc(p.kategoria)})` : ""}`).join(", ")}</dd>` : ""}
      ${g.poprawionaNa ? `<dt>Poprawiona na</dt><dd>${esc(g.poprawionaNa)}</dd>` : ""}
      ${g.tresc ? `<dt>Treść oceny</dt><dd>${esc(g.tresc)}</dd>` : ""}
      ${g.komentarz ? `<dt>Komentarz</dt><dd>${esc(g.komentarz)}</dd>` : ""}
    </dl>`
    : "";
  return `<li class="oc${otw ? " otwarta" : ""}" style="--akcent:${esc(s.akcent)};--tlo:${esc(s.tlo)}">
    <button class="oc-btn" data-akcja="rozwin" data-id="${esc(g.id)}" aria-expanded="${otw}">
      <span class="oceny-slot">${g.poprawia.map((p) => staraOcena(p.ocena)).join("")}${odznaka(g)}</span>
      <span class="tresc">
        <span class="linia"><span class="glowna">${glowna}</span>${g.nowa ? `<span class="nowe">nowa</span>` : ""}${znacznik}</span>
        ${pod ? `<span class="kat">${pod}</span>` : ""}
      </span>
      ${waga}
    </button>${szczeg}</li>`;
}

const FILTR_UWAGI = "__uwagi__";
const UWAGI_SLOWA = ["uwaga", "uwagi", "uwag"];
const WPISY_SLOWA = ["wpis", "wpisy", "wpisów"];
const TYPY_UWAG = {
  pochwala: { emoji: "👍", nazwa: "Pochwała", akcent: "var(--success-color, #43a047)" },
  uwaga: { emoji: "⚠️", nazwa: "Uwaga", akcent: "var(--error-color, #db4437)" },
  informacja: { emoji: "💬", nazwa: "Informacja", akcent: "var(--info-color, #039be5)" },
};

function wierszUwagi(u, m) {
  const t = TYPY_UWAG[u.typ] || TYPY_UWAG.informacja;
  const otw = m.ui.rozwiniete.has(u.id);
  const pod = [u.nauczyciel, u.kategoria].filter(Boolean).join(" · ");
  return `<li class="oc uw${otw ? " otwarta" : ""}" style="--akcent:${t.akcent};--tlo:color-mix(in srgb, ${t.akcent} 14%, transparent)">
    <button class="oc-btn" data-akcja="rozwin" data-id="${esc(u.id)}" aria-expanded="${otw}">
      <span class="oceny-slot"><span class="badge uwaga-ikona" title="${esc(t.nazwa)}">${t.emoji}</span></span>
      <span class="tresc">
        <span class="linia"><span class="glowna">${esc(t.nazwa)}</span></span>
        ${pod ? `<span class="kat">${esc(pod)}</span>` : ""}
        <span class="uw-tresc${otw ? " pelna" : ""}">${esc(u.tresc)}</span>
      </span>
    </button></li>`;
}

function widokOsi(m) {
  const { oceny, ui, cfg } = m;
  const uwagi = m.uwagi || [];
  const przedm = [...new Set(oceny.map((g) => g.przedmiot))].sort((a, b) => a.localeCompare(b, "pl"));
  const filtr = ui.filtr === FILTR_UWAGI && uwagi.length ? FILTR_UWAGI : przedm.includes(ui.filtr) ? ui.filtr : "";
  const chipsy = przedm.length > 1 || uwagi.length
    ? `<div class="chipsy" role="toolbar" aria-label="Filtr przedmiotu">
    <button class="chip${filtr ? "" : " aktywny"}" data-akcja="filtr" data-p="" aria-pressed="${!filtr}">Wszystkie</button>
    ${przedm.length > 1 ? przedm.map((p) => `<button class="chip${filtr === p ? " aktywny" : ""}" data-akcja="filtr" data-p="${esc(p)}" aria-pressed="${filtr === p}">${esc(stylPrzedmiotu(p, cfg.przedmioty).emoji)} ${esc(p)} <span class="licznik">${oceny.filter((g) => g.przedmiot === p).length}</span></button>`).join("") : ""}
    ${uwagi.length ? `<button class="chip${filtr === FILTR_UWAGI ? " aktywny" : ""}" data-akcja="filtr" data-p="${FILTR_UWAGI}" aria-pressed="${filtr === FILTR_UWAGI}">💬 Uwagi <span class="licznik">${uwagi.length}</span></button>` : ""}
  </div>`
    : "";
  const pozycje = [
    ...(filtr === FILTR_UWAGI ? [] : oceny.filter((g) => !filtr || g.przedmiot === filtr)),
    ...(!filtr || filtr === FILTR_UWAGI ? uwagi : []),
  ];
  const lista = sortujOdNajnowszej(pozycje);
  const limit = cfg.limit && !ui.pokazWszystko ? cfg.limit : lista.length;
  const grupy = [];
  for (const g of lista.slice(0, limit)) {
    const k = g.data ? dataIso(g.data) : "";
    if (!grupy.length || grupy[grupy.length - 1].k !== k) grupy.push({ k, data: g.data, oceny: [] });
    grupy[grupy.length - 1].oceny.push(g);
  }
  const jestUwaga = (g) => g.uwaga === true;
  const tresc = grupy
    .map((gr) => {
      const slaba = gr.oceny.some((g) => (jestUwaga(g) ? g.typ === "uwaga" : /^[12]/.test(g.ocena)));
      const nUw = gr.oceny.filter(jestUwaga).length;
      const licznik = nUw === 0
        ? `${gr.oceny.length} ${odmiana(gr.oceny.length, OCENY_SLOWA)}`
        : nUw === gr.oceny.length
          ? `${nUw} ${odmiana(nUw, UWAGI_SLOWA)}`
          : `${gr.oceny.length} ${odmiana(gr.oceny.length, WPISY_SLOWA)}`;
      const etykieta = gr.data ? `${etykietaDnia(gr.data, m.dzisIso)} <span class="data">${ddmm(gr.data)}</span>` : "Bez daty";
      return `<section class="dzien${slaba ? " slaba" : ""}">
      <h3 class="dzien-naglowek">${etykieta}<span class="odl">${licznik}</span></h3>
      <ul class="lista">${gr.oceny.map((g) => (jestUwaga(g) ? wierszUwagi(g, m) : wierszOceny(g, m))).join("")}</ul></section>`;
    })
    .join("");
  const wiecej = lista.length > limit ? `<button class="wiecej" data-akcja="wiecej">Pokaż starsze (${lista.length - limit})</button>` : "";
  const pusto = filtr === FILTR_UWAGI ? `<div class="pusto">Brak uwag.</div>` : pustoOcen(m);
  return chipsy + (tresc || pusto) + wiecej;
}

export function wykresSvg(lista, m, nazwa) {
  const cfg = m.cfg;
  const pkt = lista
    .filter((g) => g.data && g.liczy !== false && wartoscOceny(g.ocena, cfg) !== null)
    .sort((a, b) => a.data - b.data || a.kolejnosc - b.kolejnosc);
  if (pkt.length < 2) return "";
  const W = 320;
  const H = 110;
  const PX = 18;
  const PY = 10;
  const t0 = +pkt[0].data;
  const t1 = +pkt[pkt.length - 1].data;
  const x = (d) => PX + ((+d - t0) / (t1 - t0 || 1)) * (W - PX - 8);
  const y = (v) => PY + ((6 - v) / 5) * (H - 2 * PY);
  let s = 0;
  let w = 0;
  const linia = pkt.map((g) => {
    s += wartoscOceny(g.ocena, cfg) * wagaDoSredniej(g);
    w += wagaDoSredniej(g);
    return `${x(g.data).toFixed(1)},${y(s / w).toFixed(1)}`;
  });
  const siatka = [1, 2, 3, 4, 5, 6]
    .map((v) => `<line x1="${PX}" x2="${W - 4}" y1="${y(v)}" y2="${y(v)}" class="siatka-l"/><text x="4" y="${y(v) + 3}" class="os">${v}</text>`)
    .join("");
  const wybrany = m.ui.punkt[nazwa];
  const kropki = pkt
    .map((g) => {
      const cx = x(g.data).toFixed(1);
      const cy = y(wartoscOceny(g.ocena, cfg)).toFixed(1);
      const r = (2.5 + Math.min(3, wagaDoSredniej(g)) * 1.3).toFixed(1);
      return `<g class="pkt${wybrany === g.id ? " wybrany" : ""}" data-akcja="punkt" data-p="${esc(nazwa)}" data-id="${esc(g.id)}">
      <circle cx="${cx}" cy="${cy}" r="14" class="traf"/><circle cx="${cx}" cy="${cy}" r="${r}" class="k-${klasaOceny(g.ocena)}"/></g>`;
    })
    .join("");
  const info = wybrany ? pkt.find((g) => g.id === wybrany) : null;
  const opis = info
    ? `${odznaka(info, true)} <b>${esc(info.kategoria || "Ocena")}</b> · ${ddmm(info.data)}${info.waga ? ` · waga ${esc(info.waga)}` : ""}`
    : `<span class="podpowiedz">Linia: średnia ważona narastająco · kropki: oceny (większa = wyższa waga) · przerywana: próg ${liczbaPl(cfg.prog)}. Dotknij kropki.</span>`;
  return `<figure class="wykres">
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Średnia ważona w czasie">${siatka}
      <line x1="${PX}" x2="${W - 4}" y1="${y(cfg.prog)}" y2="${y(cfg.prog)}" class="prog-l"/>
      <polyline points="${linia.join(" ")}" class="sr-l"/>${kropki}
    </svg>
    <figcaption class="punkt-info">${opis}</figcaption>
  </figure>`;
}

function blokIle(sr, cfg) {
  const ile = ilePotrzeba(sr, cfg.prog);
  if (!ile) return "";
  const wynik = ile.potrzeba === 0
    ? "wystarczy dowolna ocena"
    : ile.potrzeba === null
      ? "jedna ocena nie wystarczy, potrzeba kilku dobrych ocen"
      : `potrzeba co najmniej <b>${ile.potrzeba}</b>`;
  return `<div class="podsumowanie ile">🎯 Żeby mieć średnią <b>${liczbaPl(ile.cel)}</b>: ze sprawdzianu (waga ${WAGA_SPRAWDZIANU}) ${wynik}.</div>`;
}

export function wierszePrzedmiotow(oceny, dzisIso, cfg) {
  const mapa = new Map();
  for (const g of oceny) {
    if (!mapa.has(g.przedmiot)) mapa.set(g.przedmiot, []);
    mapa.get(g.przedmiot).push(g);
  }
  return [...mapa]
    .map(([nazwa, lista]) => {
      const posortowane = [...lista].sort((a, b) => (a.data ?? 0) - (b.data ?? 0) || a.kolejnosc - b.kolejnosc);
      const sr = sredniaWazona(posortowane, cfg);
      return { nazwa, lista: posortowane, sr, zagrozony: Boolean(sr && sr.sr < cfg.prog), trend: trend(posortowane, dzisIso, cfg) };
    })
    .sort((a, b) => b.zagrozony - a.zagrozony || a.nazwa.localeCompare(b.nazwa, "pl"));
}

/** Pusty widok: brak ocen w semestrze albo konto bez modułu ocen (np. przedszkole). */
export function pustoOcen(m) {
  if (m?.brakModulu) {
    return `<div class="pusto">To konto nie ma w Librusie modułu ocen (np. przedszkole). Oceny pojawią się tu same, gdy Librus je udostępni.</div>`;
  }
  return `<div class="pusto">Brak ocen w tym semestrze.</div>`;
}

function widokPrzedmiotow(m) {
  const { cfg, ui } = m;
  const wiersze = wierszePrzedmiotow(m.oceny, m.dzisIso, cfg);
  if (!wiersze.length) return pustoOcen(m);
  return `<div class="przedmioty">${wiersze
    .map((p) => {
      const s = stylPrzedmiotu(p.nazwa, cfg.przedmioty);
      const otw = ui.otwarte.has(p.nazwa);
      const nowe = p.lista.filter((g) => g.nowa).length;
      const tr = p.trend
        ? ` <span class="trend ${p.trend.klasa}" title="${esc(p.trend.opis)}" aria-label="${esc(p.trend.opis)}">${p.trend.znak}</span>`
        : "";
      return `<div class="przedmiot${otw ? " otwarty" : ""}${p.zagrozony ? " zagrozony" : ""}" style="--akcent:${esc(s.akcent)};--tlo:${esc(s.tlo)}">
      <button class="p-naglowek" data-akcja="otworz" data-p="${esc(p.nazwa)}" aria-expanded="${otw}">
        <span class="p-gora">
          <span class="p-nazwa">${esc(s.emoji)} ${esc(p.nazwa)}</span>
          ${p.zagrozony ? `<span class="odznaka">zagrożenie</span>` : ""}
          ${nowe ? `<span class="nowe" title="nowe oceny">+${nowe}</span>` : ""}
          <span class="p-sr">${liczbaPl(p.sr?.sr)}${tr}</span>
          <span class="chevron" aria-hidden="true">${otw ? "▴" : "▾"}</span>
        </span>
        <span class="p-oceny">${odznakiPrzedmiotu(p.lista)}</span>
      </button>
      ${otw
        ? `<div class="p-szczegoly">${wykresSvg(p.lista, m, p.nazwa)}${blokIle(p.sr, cfg)}
        <ul class="lista">${[...p.lista].reverse().map((g) => wierszOceny(g, m, { wPrzedmiocie: true })).join("")}</ul></div>`
        : ""}
    </div>`;
    })
    .join("")}</div>`;
}

export function podsumowanie(m) {
  const { oceny, cfg, ui } = m;
  if (ui.tryb === "os") {
    const dzis = parsujDate(m.dzisIso);
    const tydzien = oceny.filter((g) => g.data && dniMiedzy(g.data, dzis) < 7 && dniMiedzy(g.data, dzis) >= 0);
    const sr = sredniaWazona(tydzien, cfg);
    const slabe = tydzien.filter((g) => /^[12]/.test(g.ocena));
    let html = `Ostatnie 7 dni: <b>${tydzien.length}</b> ${odmiana(tydzien.length, OCENY_SLOWA)}`;
    if (sr) html += ` · średnia <b>${liczbaPl(sr.sr)}</b>`;
    if (slabe.length) {
      html += `<br>⚠ ${slabe.length}× ocena 1–2: ${[...new Set(slabe.map((g) => g.przedmiot))].map(esc).join(", ")}`;
    }
    return { html, wazne: slabe.length > 0 };
  }
  const wiersze = wierszePrzedmiotow(oceny, m.dzisIso, cfg);
  const srednie = wiersze.filter((w) => w.sr);
  const ogolna = srednie.length ? srednie.reduce((a, w) => a + w.sr.sr, 0) / srednie.length : null;
  const zagr = wiersze.filter((w) => w.zagrozony).map((w) => w.nazwa);
  let html = `Średnia z przedmiotów: <b>${liczbaPl(ogolna)}</b>`;
  if (zagr.length) html += `<br>⚠ Poniżej ${liczbaPl(cfg.prog)}: ${zagr.map(esc).join(", ")}`;
  return { html, wazne: zagr.length > 0 };
}

export function budujHtml(m) {
  const { cfg, ui } = m;
  const sem = m.semestr === 1 ? "I semestr" : m.semestr === 2 ? "II semestr" : "";
  const naglowek = cfg.tytul || sem
    ? `<div class="naglowek">${cfg.tytul ? `<h2 class="tytul">${esc(cfg.tytul)}</h2>` : ""}${sem ? `<span class="semestr">${sem}</span>` : ""}</div>`
    : "";
  if (m.blad) return `<ha-card>${naglowek}<div class="pusto">${esc(m.blad)}</div></ha-card>`;
  const wersja = czyInnaWersja(m.wersjaIntegracji)
    ? `<div class="wersja" role="status">Wersja karty (${esc(CARD_VERSION)}) różni się od integracji (${esc(m.wersjaIntegracji)}). Odśwież stronę (Ctrl+Shift+R).</div>`
    : "";
  const zakladka = (t, etykieta) =>
    `<button role="tab" class="zakladka${ui.tryb === t ? " aktywna" : ""}" aria-selected="${ui.tryb === t}" data-akcja="tryb" data-t="${t}">${etykieta}</button>`;
  const zakladki = `<div class="zakladki" role="tablist">${zakladka("os", "🕒 Oś czasu")}${zakladka("przedmioty", "📚 Przedmioty")}</div>`;
  const pod = podsumowanie(m);
  const tresc = ui.tryb === "przedmioty" ? widokPrzedmiotow(m) : widokOsi(m);
  return `<ha-card>${naglowek}${wersja}${zakladki}<div class="podsumowanie${pod.wazne ? " wazne" : ""}">${pod.html}</div><div class="tresc-karty">${tresc}</div></ha-card>`;
}

// Kolory i klasy jak w librus-terminarz-card.js (zmienne motywu HA z tymi samymi wartościami awaryjnymi).
export const CSS = `
:host { display: block; }
ha-card { display: block; container-type: inline-size; padding: 12px 16px 16px; color: var(--primary-text-color); }
h2, h3 { margin: 0; font-weight: 500; }
button { font: inherit; color: inherit; }
button:focus-visible { outline: 2px solid var(--primary-color, #03a9f4); outline-offset: 2px; }
.naglowek { display: flex; align-items: center; gap: 8px; padding: 4px 0 8px; }
.tytul { font-size: 1.25rem; flex: 1; color: var(--primary-text-color); }
.semestr { margin-left: auto; padding: 2px 10px; border-radius: 12px; font-size: .8rem; color: var(--secondary-text-color);
  border: 1px solid var(--divider-color, #ccc); }
.wersja { padding: 6px 12px; margin-bottom: 8px; border-radius: 8px; font-size: .85rem;
  background: rgba(255,166,0,.18); color: var(--primary-text-color); }
.zakladki { display: grid; grid-template-columns: 1fr 1fr; gap: 4px; padding: 4px; margin-bottom: 8px; border-radius: 22px;
  background: var(--secondary-background-color, rgba(127,127,127,.1)); }
.zakladka { min-height: 40px; border: 0; border-radius: 18px; cursor: pointer; background: transparent; font-size: .9rem; }
.zakladka.aktywna { background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); font-weight: 500; }
.podsumowanie { padding: 8px 12px; margin-bottom: 8px; border-radius: 8px; color: var(--primary-text-color);
  background: var(--secondary-background-color, rgba(127,127,127,.1)); font-size: .95rem; line-height: 1.45; }
.podsumowanie.wazne { background: rgba(219,68,55,.12);
  background: color-mix(in srgb, var(--error-color, #db4437) 14%, transparent); }
.podsumowanie.ile { font-size: .85rem; margin: 8px 0; }
.chipsy { display: flex; gap: 6px; margin: 4px -16px 8px; padding: 0 16px 4px; overflow-x: auto; scrollbar-width: none; }
.chipsy::-webkit-scrollbar { display: none; }
.chip { flex: none; min-height: 40px; padding: 0 12px; border-radius: 20px; cursor: pointer; font-size: .85rem; white-space: nowrap;
  border: 1px solid var(--divider-color, #ccc); background: transparent; color: var(--primary-text-color); }
.chip.aktywny { background: var(--primary-color, #03a9f4); border-color: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
.chip .licznik { opacity: .75; margin-left: 2px; }
.dzien { margin-bottom: 8px; }
.dzien-naglowek { position: sticky; top: var(--header-height, 0px); z-index: 1; display: flex; align-items: baseline; gap: 8px;
  padding: 6px 8px; border-radius: 6px; font-size: 1rem; color: var(--primary-text-color);
  background: var(--ha-card-background, var(--card-background-color, #fff)); }
.dzien-naglowek .data { color: var(--secondary-text-color); font-size: .85rem; font-weight: 400; }
.dzien-naglowek .odl { margin-left: auto; color: var(--secondary-text-color); font-size: .8rem; font-weight: 400; }
.uw-tresc { font-size: .85rem; overflow: hidden; text-overflow: ellipsis; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; }
.uw-tresc.pelna { display: block; overflow: visible; }
.badge.uwaga-ikona { background: transparent; border-color: transparent; font-size: 1.3rem; }
.dzien.slaba .dzien-naglowek { border-left: 4px solid var(--error-color, #db4437); }
.lista { list-style: none; margin: 0; padding: 0; }
.oc { margin: 4px 0; border-left: 4px solid var(--akcent); border-radius: 0 8px 8px 0; }
.oc.otwarta { background: var(--tlo); }
.oc-btn { display: flex; width: 100%; gap: 10px; align-items: center; min-height: 52px; padding: 6px 10px;
  border: 0; background: none; text-align: left; cursor: pointer; border-radius: 0 8px 8px 0; }
.oceny-slot { display: flex; align-items: center; justify-content: center; flex: none; min-width: 40px; gap: 1px; }
.tresc { min-width: 0; flex: 1; display: flex; flex-direction: column; gap: 2px; }
.linia { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.glowna { font-weight: 500; }
.kat { color: var(--secondary-text-color); font-size: .85rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.waga { flex: none; color: var(--secondary-text-color); font-size: .75rem; }
.waga .kr { display: none; }
.nowe { padding: 1px 7px; border-radius: 10px; font-size: .7rem; font-weight: 600; letter-spacing: .04em; text-transform: uppercase;
  background: var(--primary-color, #03a9f4); color: var(--text-primary-color, #fff); }
.szczegoly { display: grid; grid-template-columns: auto 1fr; gap: 4px 12px; margin: 0; padding: 0 12px 10px 60px; font-size: .85rem; }
.szczegoly dt { color: var(--secondary-text-color); }
.szczegoly dd { margin: 0; overflow-wrap: anywhere; }
.badge { display: inline-flex; align-items: center; justify-content: center; flex: none; min-width: 32px; height: 32px;
  padding: 0 4px; box-sizing: border-box; border-radius: 8px; font-weight: 700; font-size: 1rem; border: 2px solid transparent; }
.badge.w2 { min-width: 36px; height: 36px; }
.badge.w3 { min-width: 40px; height: 40px; font-size: 1.1rem;
  box-shadow: 0 0 0 2px var(--card-background-color, #fff), 0 0 0 3px currentColor; }
.badge.mala { min-width: 26px; height: 26px; font-size: .8rem; border-radius: 6px; box-shadow: none; }
.badge.mala.w3 { border-color: var(--primary-text-color); }
.o1, .o2 { background: var(--error-color, #db4437); color: #fff; }
.o3 { background: var(--warning-color, #ffa600); color: #212121; }
.o4 { background: color-mix(in srgb, var(--success-color, #43a047) 25%, transparent); border-color: var(--success-color, #43a047);
  color: var(--primary-text-color); }
.o5, .o6 { background: var(--success-color, #43a047); color: #fff; }
.oinne { background: transparent; border-color: var(--disabled-text-color, #9e9e9e); color: var(--secondary-text-color); font-size: .8rem; }
.badge.nie-liczy { opacity: .75; border-style: dashed; }
.badge.poprawiona, .badge.stara { opacity: .6; text-decoration: line-through; text-decoration-thickness: 2px; }
.badge.stara { min-width: 22px; height: 22px; font-size: .75rem; border-radius: 5px; box-shadow: none; }
.strzalka-popr { margin: 0 2px; color: var(--secondary-text-color); font-size: .8rem; font-weight: 700; }
.para { display: inline-flex; align-items: center; padding: 1px 3px; border-radius: 8px;
  border: 1px dashed var(--secondary-text-color, #727272); }
.tag-popr { padding: 1px 7px; border-radius: 10px; font-size: .7rem; font-weight: 600; color: var(--secondary-text-color);
  border: 1px solid var(--divider-color, #ccc); }
.przedmioty { display: grid; gap: 8px; align-items: start; }
.przedmiot { border-left: 4px solid var(--akcent); border-radius: 0 10px 10px 0; background: var(--tlo); }
.p-naglowek { display: flex; flex-direction: column; gap: 6px; width: 100%; min-height: 56px; padding: 10px 12px;
  border: 0; background: none; text-align: left; cursor: pointer; }
.p-gora { display: flex; align-items: center; gap: 6px; width: 100%; }
.p-nazwa { font-weight: 500; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.p-sr { margin-left: auto; font-weight: 700; font-size: 1.05rem; white-space: nowrap; }
.zagrozony .p-sr { color: var(--error-color, #db4437); }
.chevron { color: var(--secondary-text-color); width: 16px; text-align: center; }
.trend { font-weight: 700; }
.trend.wzrost { color: var(--success-color, #43a047); }
.trend.spadek { color: var(--error-color, #db4437); }
.trend.stale { color: var(--secondary-text-color); }
.odznaka { flex: none; padding: 1px 8px; border-radius: 10px; font-size: .7rem; font-weight: 600; letter-spacing: .04em;
  text-transform: uppercase; background: var(--error-color, #db4437); color: #fff; }
.p-oceny { display: flex; flex-wrap: wrap; gap: 4px; }
.p-szczegoly { padding: 0 12px 12px; }
.p-szczegoly .oc { border-left-width: 0; border-top: 1px solid var(--divider-color, #ccc); border-radius: 0; margin: 0; }
.p-szczegoly .oc.otwarta { background: color-mix(in srgb, var(--card-background-color, #fff) 50%, transparent); }
.p-szczegoly .oc-btn { padding: 6px 0; }
.p-szczegoly .szczegoly { padding-left: 50px; }
.wykres { margin: 0 0 4px; padding: 8px; border-radius: 8px; background: var(--card-background-color, #fff); }
.wykres svg { display: block; width: 100%; height: auto; overflow: visible; }
.siatka-l { stroke: var(--divider-color, #ccc); stroke-width: 1; }
.prog-l { stroke: var(--error-color, #db4437); stroke-width: 1; stroke-dasharray: 4 3; opacity: .7; }
.sr-l { fill: none; stroke: var(--primary-color, #03a9f4); stroke-width: 2.5; stroke-linejoin: round; stroke-linecap: round; }
.os { font-size: 10px; fill: var(--secondary-text-color); }
.pkt { cursor: pointer; }
.traf { fill: transparent; }
.pkt.wybrany circle:not(.traf) { stroke: var(--primary-text-color); stroke-width: 2; }
.k-o1, .k-o2 { fill: var(--error-color, #db4437); }
.k-o3 { fill: var(--warning-color, #ffa600); }
.k-o4 { fill: color-mix(in srgb, var(--success-color, #43a047) 55%, var(--card-background-color, #fff)); stroke: var(--success-color, #43a047); }
.k-o5, .k-o6 { fill: var(--success-color, #43a047); }
.punkt-info { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-height: 30px; margin-top: 4px; font-size: .85rem; }
.podpowiedz { color: var(--secondary-text-color); font-size: .75rem; }
.wiecej { margin-top: 8px; min-height: 40px; padding: 0 16px; border-radius: 20px; cursor: pointer;
  border: 1px solid var(--divider-color, #ccc); background: transparent; color: var(--primary-color); }
.pusto { padding: 16px 8px; text-align: center; color: var(--secondary-text-color); }
@container (max-width: 380px) {
  .dzien-naglowek .data { display: none; }
  .waga .dl, .waga.nie { display: none; }
  .waga .kr { display: inline; }
  .waga { font-weight: 600; }
}
@container (min-width: 700px) { .przedmioty { grid-template-columns: 1fr 1fr; } }
@container (min-width: 1000px) { .przedmioty { grid-template-columns: 1fr 1fr 1fr; } }
@media (prefers-reduced-motion: no-preference) { .chip, .zakladka { transition: background-color .15s; } }
`;

// ---------- element karty ----------

/** Selektor CSS przycisku po atrybutach data-* (ten sam przycisk po przerysowaniu). */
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

const Baza = typeof HTMLElement !== "undefined" ? HTMLElement : class {};

export class LibrusOcenyCard extends Baza {
  constructor() {
    super();
    this._cfg = null;
    this._hass = null;
    this._podpis = "";
    this._ui = { tryb: "os", filtr: "", pokazWszystko: false, rozwiniete: new Set(), otwarte: new Set(), punkt: {} };
    if (this.attachShadow) this.attachShadow({ mode: "open" });
  }

  static getConfigElement() {
    return document.createElement("librus-oceny-card-editor");
  }

  static getStubConfig(hass) {
    const [entity] = znajdzEncjeOcen(hass);
    return { type: "custom:librus-oceny-card", ...(entity ? { entity } : {}) };
  }

  setConfig(config) {
    this._cfg = normalizujKonfig(config);
    this._ui.tryb = this._cfg.widok;
    this._podpis = "";
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const id = this._encja();
    const st = id ? hass?.states?.[id] : null;
    const podpis = `${id}|${st?.last_updated ?? ""}|${st?.state ?? ""}`;
    if (podpis !== this._podpis) {
      this._podpis = podpis;
      this._render();
    }
  }

  getCardSize() {
    return 8;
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

  _encja() {
    if (this._cfg?.entity) return this._cfg.entity;
    return this._hass ? znajdzEncjeOcen(this._hass)[0] ?? null : null;
  }

  _obsluzKlik(e) {
    const el = e.target?.closest?.("[data-akcja]");
    if (!el) return;
    const kotwica = { selektor: selektorAkcji(el.dataset), gora: el.getBoundingClientRect?.().top ?? null };
    const ui = this._ui;
    const { id, p, t } = el.dataset;
    const przelacz = (zbior, k) => (zbior.has(k) ? zbior.delete(k) : zbior.add(k));
    switch (el.dataset.akcja) {
      case "tryb":
        ui.tryb = t;
        break;
      case "filtr":
        ui.filtr = p;
        ui.pokazWszystko = false;
        break;
      case "wiecej":
        ui.pokazWszystko = true;
        break;
      case "rozwin":
        przelacz(ui.rozwiniete, id);
        break;
      case "otworz":
        przelacz(ui.otwarte, p);
        break;
      case "punkt":
        ui.punkt[p] = ui.punkt[p] === id ? undefined : id;
        break;
      default:
        return;
    }
    this._render();
    this._przywrocPozycje(kotwica);
  }

  /**
   * Po przerysowaniu (innerHTML) przeglądarka gubi fokus i potrafi przeskoczyć na górę widoku.
   * Oddajemy fokus temu samemu przyciskowi (bez przewijania) i korygujemy przewinięcie tak,
   * żeby dotknięty element został w tym samym miejscu ekranu.
   */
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
    const id = this._encja();
    const st = id ? this._hass?.states?.[id] : null;
    let blad = null;
    let oceny = [];
    let uwagi = [];
    let semestr = null;
    let wersjaIntegracji = null;
    let brakModulu = false;
    if (!this._hass) blad = "Wczytywanie…";
    else if (!id) blad = "Nie znaleziono sensora Oceny. Ustaw pole „entity”.";
    else if (!st || st.state === "unavailable" || st.state === "unknown") blad = `Encja ${id} jest niedostępna`;
    else {
      oceny = normalizujOceny(st.attributes?.oceny_wg_przedmiotu, dzisIso, cfg);
      uwagi = normalizujUwagi(st.attributes?.uwagi);
      semestr = st.attributes?.semestr ?? null;
      wersjaIntegracji = st.attributes?.wersja_integracji ?? null;
      brakModulu = st.attributes?.oceny_dostepne === false;
    }
    return { cfg, ui: this._ui, oceny, uwagi, dzisIso, semestr, wersjaIntegracji, brakModulu, blad };
  }

  _render() {
    if (!this._cfg || !this.shadowRoot) return;
    const przewiniecie = this.shadowRoot.querySelector(".chipsy")?.scrollLeft || 0;
    this.shadowRoot.innerHTML = `<style>${CSS}</style>${budujHtml(this._model())}`;
    const chipsy = this.shadowRoot.querySelector(".chipsy");
    if (chipsy) chipsy.scrollLeft = przewiniecie;
  }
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
          { value: "os", label: "Oś czasu (oceny po dniach)" },
          { value: "przedmioty", label: "Przedmioty (średnie i wykresy)" },
        ],
      },
    },
  },
  { name: "prog", selector: { number: { min: 1, max: 6, step: 0.05, mode: "box" } } },
  { name: "plus", selector: { number: { min: 0, max: 1, step: 0.05, mode: "box" } } },
  { name: "minus", selector: { number: { min: 0, max: 1, step: 0.05, mode: "box" } } },
  { name: "dni_nowe", selector: { number: { min: 0, max: 30, mode: "box" } } },
  { name: "limit", selector: { number: { min: 0, max: 500, mode: "box" } } },
];

export const ETYKIETY_EDYTORA = {
  entity: "Sensor ocen (puste = wykryj automatycznie)",
  tytul: "Tytuł",
  widok: "Widok startowy",
  prog: "Próg zagrożenia (średnia poniżej = ostrzeżenie)",
  plus: "Wartość plusa (np. 0,5 dla 4+ = 4,5)",
  minus: "Wartość minusa (np. 0,25 dla 4- = 3,75)",
  dni_nowe: "Oznaczaj jako nowe przez (dni)",
  limit: "Ocen na osi czasu przed „Pokaż starsze” (0 = wszystkie)",
};

export class LibrusOcenyCardEditor extends Baza {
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
    this._form.data = { widok: "os", prog: 3, plus: 0.5, minus: 0.25, dni_nowe: 2, limit: 20, ...this._config };
  }
}

if (typeof customElements !== "undefined") {
  if (!customElements.get("librus-oceny-card")) customElements.define("librus-oceny-card", LibrusOcenyCard);
  if (!customElements.get("librus-oceny-card-editor")) customElements.define("librus-oceny-card-editor", LibrusOcenyCardEditor);
  globalThis.customCards = globalThis.customCards || [];
  if (!globalThis.customCards.some((c) => c.type === "librus-oceny-card")) {
    globalThis.customCards.push({
      type: "librus-oceny-card",
      name: "Librus – oceny",
      description: "Oceny Librus: oś czasu (kiedy i za co) oraz przedmioty ze średnią ważoną, trendem i wykresem",
      preview: true,
    });
  }
}
