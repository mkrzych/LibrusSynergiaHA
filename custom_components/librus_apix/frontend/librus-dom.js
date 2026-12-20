// Wspólny pomocnik kart Librus: aktualizacja DOM „w miejscu” zamiast `innerHTML = …`.
//
// Dlaczego: przypisanie innerHTML niszczy wszystkie węzły, także kliknięty przycisk i jego fokus.
// Przeglądarki (WebKit w aplikacji HA na Macu i na iOS, Android WebView) potrafią wtedy przyciąć
// pozycję przewijania, a strona skacze na górę. Tu przeliczamy nowy HTML do osobnego fragmentu
// i nanosimy tylko różnice na istniejące węzły. Niezmienione elementy (kliknięty przycisk, chipsy
// z własnym przewinięciem, pole tekstowe z fokusem) zostają tymi samymi obiektami.

/**
 * Klucz pozwalający rozpoznać „ten sam” element po przerysowaniu: przyciski akcji po data-*,
 * kontenery (wiersz, przedmiot, dzień) po kluczu pierwszego przycisku akcji w środku.
 * Zwraca null dla elementów bez klucza (dopasowanie wtedy po kolejności i nazwie tagu).
 */
export function kluczWezla(el) {
  if (!el || el.nodeType !== 1) return null;
  const wlasny = kluczAkcji(el);
  if (wlasny) return wlasny;
  for (const dziecko of el.children || []) {
    const k = kluczAkcji(dziecko);
    if (k) return `${el.nodeName}>${k}`;
  }
  return null;
}

function kluczAkcji(el) {
  const akcja = el.getAttribute?.("data-akcja");
  if (!akcja) return null;
  return [`a:${akcja}`, ...["id", "p", "t"].map((k) => el.getAttribute(`data-${k}`))].join("|");
}

function synchronizujAtrybuty(stary, nowy) {
  for (const a of [...stary.attributes]) {
    if (!nowy.hasAttribute(a.name)) stary.removeAttribute(a.name);
  }
  for (const a of nowy.attributes) {
    if (stary.getAttribute(a.name) !== a.value) stary.setAttribute(a.name, a.value);
  }
}

function synchronizujWezel(stary, nowy) {
  if (stary.nodeType === 3 || stary.nodeType === 8) {
    if (stary.nodeValue !== nowy.nodeValue) stary.nodeValue = nowy.nodeValue;
    return;
  }
  synchronizujAtrybuty(stary, nowy);
  synchronizujDzieci(stary, nowy);
  // wartość pola formularza nie podąża za tekstem dziecka, gdy była już zmieniana
  if (stary.nodeName === "TEXTAREA" && stary.value !== nowy.textContent) stary.value = nowy.textContent;
}

/** Dzieci `cel` mają wyglądać jak dzieci `wzor`; pasujące węzły są zachowane i tylko poprawiane. */
export function synchronizujDzieci(cel, wzor) {
  const stare = [...cel.childNodes];
  const nowe = [...wzor.childNodes];
  const wgKlucza = new Map();
  const bezKlucza = [];
  for (const w of stare) {
    const k = kluczWezla(w);
    if (k && !wgKlucza.has(`${w.nodeName}|${k}`)) wgKlucza.set(`${w.nodeName}|${k}`, w);
    else if (!k) bezKlucza.push(w);
  }
  const uzyte = new Set();
  const wynik = [];
  let wskaznik = 0;
  for (const n of nowe) {
    const k = kluczWezla(n);
    let dopasowany = null;
    if (k) {
      const kandydat = wgKlucza.get(`${n.nodeName}|${k}`);
      if (kandydat && !uzyte.has(kandydat)) dopasowany = kandydat;
    } else {
      // pierwszy nieużyty węzeł bez klucza o tej samej nazwie, nie cofamy się za wskaźnik
      for (let i = wskaznik; i < bezKlucza.length; i++) {
        if (bezKlucza[i].nodeName === n.nodeName) {
          dopasowany = bezKlucza[i];
          wskaznik = i + 1;
          break;
        }
      }
    }
    if (dopasowany) {
      uzyte.add(dopasowany);
      synchronizujWezel(dopasowany, n);
      wynik.push(dopasowany);
    } else {
      wynik.push(n);
    }
  }
  for (const w of stare) if (!uzyte.has(w)) cel.removeChild(w);
  wynik.forEach((w, i) => {
    const obecny = cel.childNodes[i] ?? null;
    if (obecny !== w) cel.insertBefore(w, obecny);
  });
}

/**
 * Wstaw `html` do `korzen` (np. shadowRoot), zmieniając tylko to, co się różni.
 * Gdy brakuje <template> (testy bez DOM), wraca do zwykłego innerHTML.
 */
export function wstawHtml(korzen, html) {
  const doc = korzen.ownerDocument || globalThis.document;
  if (!doc?.createElement) {
    korzen.innerHTML = html;
    return;
  }
  const szablon = doc.createElement("template");
  szablon.innerHTML = html;
  synchronizujDzieci(korzen, szablon.content);
}
