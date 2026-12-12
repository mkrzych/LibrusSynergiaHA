"""Konto przedszkolne: plan zajec, ogloszenia i wiadomosci z nowego panelu Synergii.

PrzedszkoleClient ma te same metody async_get_* co LibrusApiClient i zwraca te same ksztalty
danych, wiec koordynator i karty nie musza wiedziec, z ktorego konta korzystaja.

Adresy i formaty odpowiedzi wzorowane na bibliotece librus-synergia
(https://github.com/MichalZaniewicz/librus-synergia), Copyright (c) 2026 Michal Zaniewicz,
licencja MIT; obsluge przedszkola dodal tam @Lucaspog.
"""

import base64
import html
import logging
import re
import time
from datetime import date, timedelta
from types import SimpleNamespace
from typing import Any, Callable, Dict, List, Optional

from .bramka import (
    DANE,
    BladBramki,
    BladCaptcha,
    BladLogowania,
    BladPolaczenia,
    Bramka,
    Odmowa,
    SesjaWygasla,
)
from .const import MODUL_NIEDOSTEPNY, TYP_PRZEDSZKOLE
from .plan import poniedzialek

_LOGGER = logging.getLogger(__name__)

PRZEDSZKOLA = "https://synergia.librus.pl/gateway/ms/kindergartens"
URL_WIADOMOSCI_START = "https://synergia.librus.pl/wiadomosci3"
WIADOMOSCI = "https://wiadomosci.librus.pl/api"

PREFIKS_UZYTKOWNIKA = "LID-AUTH-USER-"
MAKS_KANDYDATOW = 6
SLOWNIKI_TTL_S = 24 * 3600
# Gdy dziecka nie udalo sie znalezc (np. wakacje), szukamy ponownie najwczesniej po dobie
SZUKAJ_PONOWNIE_S = 24 * 3600
# Zapisane dziecko sprawdzamy od nowa po odmowie planu (najwyzej raz na dobe) i przy pustym
# planie (najwyzej raz na tydzien) - np. nowy rok szkolny
PUSTY_PLAN_PONOWNIE_S = 7 * 24 * 3600
# Tyle odmow modulu wiadomosci z rzedu uznajemy za brak modulu, a nie chwilowy blad
MAKS_ODMOW_WIADOMOSCI = 3


# ------------------------------------------------------------------ parsery

def _obj(wartosc: Any) -> Dict[str, Any]:
    return wartosc if isinstance(wartosc, dict) else {}


def _lista(wartosc: Any) -> List[Dict[str, Any]]:
    return [x for x in wartosc if isinstance(x, dict)] if isinstance(wartosc, list) else []


def _imie_nazwisko(dane: Dict[str, Any]) -> str:
    return f"{dane.get('FirstName') or ''} {dane.get('LastName') or ''}".strip()


def identyfikatory(wartosc: Any) -> List[str]:
    """Wszystkie identyfikatory LID-AUTH-USER-... gdziekolwiek w odpowiedzi, bez powtorzen."""
    if isinstance(wartosc, str):
        return [wartosc] if wartosc.startswith(PREFIKS_UZYTKOWNIKA) else []
    if isinstance(wartosc, dict):
        wartosc = list(wartosc.values())
    if not isinstance(wartosc, list):
        return []
    return list(dict.fromkeys(i for x in wartosc for i in identyfikatory(x)))


def parsuj_zajecia(dane: Dict[str, Any]) -> Dict[str, str]:
    return {
        str(x["identifier"]): str(x["name"])
        for x in _lista(dane.get("activitiesTypes"))
        if x.get("identifier") and x.get("name")
    }


def parsuj_sale(dane: Dict[str, Any]) -> Dict[str, str]:
    wynik = {}
    for x in _lista(dane.get("data")):
        nazwa = str(x.get("name") or x.get("symbol") or "").strip()
        if x.get("identifier") and nazwa:
            wynik[str(x["identifier"])] = f"sala {nazwa}" if nazwa.isdigit() else nazwa
    return wynik


def parsuj_uzytkownikow(dane: Dict[str, Any], klucz: str) -> Dict[str, str]:
    """`Users` wg wybranego klucza: AccountId (plan i grupa) albo Id (autor ogloszenia)."""
    return {
        str(x[klucz]): _imie_nazwisko(x)
        for x in _lista(dane.get("Users"))
        if x.get(klucz) is not None and _imie_nazwisko(x)
    }


def parsuj_plan(
    wpisy: Any, zajecia: Dict[str, str], nauczyciele: Dict[str, str], sale: Dict[str, str]
) -> Dict[str, List[Dict[str, Any]]]:
    """`timetableEntries` -> {data: [lekcje w formacie plan.normalizuj_lekcje, bez numerow]}.

    Typy wpisow: planned, cancelled, substitution (zastepstwo, z zastapionym w `substitutedLesson`)
    i substituted (zastapiony). Zastapiony znika, gdy ma zastepstwo; inaczej jest odwolany.
    """
    wpisy = _lista(wpisy)
    zastapione = {
        str(_obj(w.get("substitutedLesson")).get("identifier"))
        for w in wpisy
        if str(w.get("type", "")).lower() == "substitution"
        and _obj(w.get("substitutedLesson")).get("identifier")
    }
    dni: Dict[str, List[Dict[str, Any]]] = {}
    for w in wpisy:
        try:
            dzien = date.fromisoformat(str(w.get("date"))[:10]).isoformat()
        except ValueError:
            continue
        typ = str(w.get("type") or "planned").lower()
        odwolana = "cancel" in typ
        if typ == "substituted":
            if w.get("substitutions") or str(w.get("identifier")) in zastapione:
                continue
            odwolana = True
        kto = w.get("teachers") if isinstance(w.get("teachers"), list) else []
        osoby = [nauczyciele[str(i)] for i in kto if str(i) in nauczyciele]
        info = ""
        if typ == "substitution":
            bylo = _obj(w.get("substitutedLesson"))
            bylo_kto = bylo.get("teachers") if isinstance(bylo.get("teachers"), list) else []
            zamiast = ", ".join(x for x in (
                zajecia.get(str(bylo.get("activityTypeIdentifier")), ""),
                ", ".join(nauczyciele[str(i)] for i in bylo_kto if str(i) in nauczyciele),
                "–".join(str(bylo[k])[:5] for k in ("startTime", "endTime") if bylo.get(k)),
            ) if x)
            komentarz = str(w.get("comments") or "").strip()
            info = "; ".join(x for x in (f"Zamiast: {zamiast}" if zamiast else "", komentarz) if x)
        dni.setdefault(dzien, []).append({
            "numer": None,
            "od": str(w.get("startTime") or "")[:5],
            "do": str(w.get("endTime") or "")[:5],
            "przedmiot": zajecia.get(str(w.get("activityTypeIdentifier")), "Zajęcia"),
            "nauczyciel": ", ".join(osoby),
            "sala": sale.get(str(w.get("classroomIdentifier")), ""),
            "grupy": [],
            "zastepstwo": typ == "substitution",
            "odwolana": odwolana,
            "info": info,
            "zmiana": {},
        })
    for lekcje in dni.values():
        lekcje.sort(key=lambda l: (l["od"], l["do"]))
    return dni


def ponumeruj(dni: Dict[str, List[Dict[str, Any]]]) -> Dict[str, str]:
    """Nadaj blokom numery wg kolejnych godzin rozpoczecia (siatka w karcie dziala po numerach).

    Zwraca {numer: "od–do"}, jak `godziny` w planie szkolnym.
    """
    starty = sorted({l["od"] for lekcje in dni.values() for l in lekcje if l["od"]})
    godziny: Dict[str, str] = {}
    for lekcje in dni.values():
        for l in lekcje:
            if not l["od"]:
                continue
            l["numer"] = starty.index(l["od"]) + 1
            godziny.setdefault(str(l["numer"]), f"{l['od']}–{l['do']}")
    return godziny


def _data_czas(wartosc: Any) -> str:
    return str(wartosc or "").replace("T", " ")[:19]


def parsuj_ogloszenia(dane: Dict[str, Any], autorzy: Dict[str, str]) -> List[Dict[str, str]]:
    wynik = []
    for x in _lista(dane.get("SchoolNotices")):
        if x.get("Id") is None:
            continue
        wynik.append({
            "id": str(x["Id"]),
            "tytul": str(x.get("Subject") or "").strip(),
            "autor": autorzy.get(str(_obj(x.get("AddedBy")).get("Id")), ""),
            "data": _data_czas(x.get("CreationDate") or x.get("StartDate")),
            "tresc": str(x.get("Content") or "").replace("\r\n", "\n").strip(),
        })
    return wynik


def odkoduj_temat(wartosc: Any) -> str:
    """Temat wiadomosci przychodzi jawnie; tresc w base64 nie jest nam potrzebna."""
    return html.unescape(re.sub(r"<[^>]+>", "", str(wartosc or ""))).strip()


def odkoduj_tresc(dane: Dict[str, Any]) -> Optional[str]:
    """Tresc wiadomosci: pole `Message` w base64, czasem XML z CDATA; None, gdy brak."""
    wiadomosc = dane.get("data")
    surowa = wiadomosc.get("Message") if isinstance(wiadomosc, dict) else None
    if not surowa:
        return None
    try:
        tekst = base64.b64decode(str(surowa), validate=True).decode("utf-8")
    except ValueError:  # binascii.Error i UnicodeDecodeError to ValueError
        return None
    cdata = re.search(r"<Content><!\[CDATA\[(.*?)\]\]></Content>", tekst, re.S)
    if cdata:
        tekst = cdata.group(1)
    tekst = re.sub(r"<br\s*/?>\n?|</p>\n?", "\n", tekst, flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", tekst)).strip()


def parsuj_wiadomosci(dane: Dict[str, Any]) -> List[Dict[str, Any]]:
    wynik = []
    for x in _lista(dane.get("data")):
        if x.get("messageId") is None:
            continue
        nadawca = x.get("senderName") or (
            f"{x.get('senderFirstName') or ''} {x.get('senderLastName') or ''}".strip()
        )
        wynik.append({
            "author": str(nadawca or ""),
            "title": odkoduj_temat(x.get("topic")),
            "date": _data_czas(x.get("sendDate")),
            "href": f"przedszkole/{x['messageId']}",
            "unread": not x.get("readDate"),
            "has_attachment": bool(x.get("isAnyFileAttached")),
        })
    return wynik


# ------------------------------------------------------------------ klient

class PrzedszkoleClient:
    """Dane konta przedszkolnego w ksztaltach oczekiwanych przez koordynator."""

    typ = TYP_PRZEDSZKOLE

    def __init__(
        self,
        bramka: Bramka,
        dziecko: Optional[str] = None,
        na_dziecko: Optional[Callable[[str], None]] = None,
    ):
        self.bramka = bramka
        self.dziecko = dziecko
        self._na_dziecko = na_dziecko
        self._szukano: Optional[float] = None
        self._slowniki: Optional[tuple] = None  # (czas, zajecia, sale, uzytkownicy)
        self._uczen: Any = None
        self._ostatni_uczen: Any = None  # na cykl, w ktorym nie da sie pobrac /Me
        self._wiadomosci_start: Optional[int] = None  # numer logowania, dla ktorego sa gotowe
        self._wiadomosci_byly = False
        self._odmowy_wiadomosci = 0
        self._sprawdzono_dziecko: Optional[float] = None

    async def async_zaloguj(self) -> None:
        """Sprawdz sesje (z zapisanych ciasteczek albo nowa). Rzuca BladBramki."""
        await self.bramka.pobierz(f"{DANE}/Me")

    async def async_close(self) -> None:
        self.bramka.session.detach()

    # ------------------------------------------------------------ dziecko

    async def _proba(self, url: str, params: Optional[Dict[str, str]], bledy: list) -> Dict[str, Any]:
        """Zapytanie rozpoznawcze: odmowa to {}, brak polaczenia trafia do `bledy`."""
        try:
            return await self.bramka.pobierz(url, params, proba=True)
        except (BladPolaczenia, BladLogowania) as ex:
            bledy.append(ex)
        except BladBramki as ex:
            _LOGGER.debug("Rozpoznanie: %s", ex)
        return {}

    async def async_znajdz_dziecko(self) -> Optional[str]:
        """Identyfikator dziecka w planie przedszkolnym albo None.

        Rzuca BladPolaczenia / BladLogowania, gdy szukania nie udalo sie dokonczyc.
        """
        if self.dziecko:
            return self.dziecko
        if self._szukano is not None and time.monotonic() - self._szukano < SZUKAJ_PONOWNIE_S:
            return None
        await self.async_zaloguj()
        znalezione = await self._async_szukaj()
        if znalezione is None:
            self._szukano = time.monotonic()
            return None
        self._ustaw_dziecko(znalezione)
        return znalezione

    def _ustaw_dziecko(self, lid: str) -> None:
        self.dziecko = lid
        self._uczen = None
        if self._na_dziecko:
            self._na_dziecko(lid)

    async def _async_zweryfikuj_dziecko(self, odstep: float) -> bool:
        """Szukaj od nowa mimo zapisanego dziecka; True, gdy znalazlo sie inne.

        Nieudane szukanie (np. wakacje) zostawia dotychczasowe.
        """
        teraz = time.monotonic()
        if self._sprawdzono_dziecko is not None and teraz - self._sprawdzono_dziecko < odstep:
            return False
        self._sprawdzono_dziecko = teraz
        try:
            znalezione = await self._async_szukaj()
        except BladBramki as ex:
            _LOGGER.debug("Nie udalo sie zweryfikowac dziecka: %s", ex)
            return False
        if znalezione is None or znalezione == self.dziecko:
            return False
        self._ustaw_dziecko(znalezione)
        return True

    async def _async_szukaj(self) -> Optional[str]:
        bledy: list = []
        ja = _obj((await self._proba(f"{DANE}/Me", None, bledy)).get("Me"))
        kandydaci = identyfikatory(ja.get("User")) + identyfikatory(ja)
        token = await self._proba(f"{DANE}/Auth/TokenInfo", None, bledy)
        for klucz in ("UserIdentifier", "userIdentifier", "Identifier", "identifier"):
            moj = str(token.get(klucz) or "")
            if moj.startswith(PREFIKS_UZYTKOWNIKA):
                kandydaci.append(moj)
                kandydaci += identyfikatory(
                    await self._proba(f"{DANE}/Auth/UserInfo/{moj}", None, bledy)
                )
                break
        konto = _obj(ja.get("Account"))
        for numer in dict.fromkeys((konto.get("UserId"), konto.get("Id"))):
            if isinstance(numer, int):
                kandydaci += identyfikatory(await self._proba(f"{DANE}/Users/{numer}", None, bledy))
        kandydaci = list(dict.fromkeys(kandydaci))[:MAKS_KANDYDATOW]
        _LOGGER.debug("Kandydatow na identyfikator dziecka: %d", len(kandydaci))

        # Pewny dowod: plan przedszkolny z wpisami. Konto rodzica zwraca pusty.
        dzis = date.today()
        zakres = {
            "dateFrom": (dzis - timedelta(days=30)).isoformat(),
            "dateTo": (dzis + timedelta(days=60)).isoformat(),
        }
        znalezione = None
        for lid in kandydaci:
            plan = await self._proba(f"{PRZEDSZKOLA}/timetable/kindergarteners/{lid}", zakres, bledy)
            if plan.get("timetableEntries"):
                znalezione = lid
                break
        if znalezione is None:
            # Wakacje albo dluga przerwa: wystarczy, ze dziecko ma przypisana grupe
            for lid in kandydaci:
                dane = await self._proba(f"{DANE}/Auth/Users/Kindergarteners/{lid}", None, bledy)
                if _obj(dane.get("data")).get("groupIdentifier"):
                    znalezione = lid
                    break
        if znalezione is None and bledy:
            raise bledy[0]
        return znalezione

    async def async_czy_przedszkole(self) -> bool:
        """Dla konta odrzuconego przez klasyczna Synergie: czy to przedszkole.

        Tylko pewny dowod (dziecko w planie albo grupie przedszkolnej). Sama odmowa szkolnego
        planu lekcji to za malo: zdarza sie tez uczniom, np. przed publikacja planu.
        """
        return await self.async_znajdz_dziecko() is not None

    # ------------------------------------------------------------ plan

    async def _async_slowniki(self) -> tuple:
        """(zajecia, sale, odpowiedz Users) - zmieniaja sie rzadko."""
        if self._slowniki and time.monotonic() - self._slowniki[0] < SLOWNIKI_TTL_S:
            return self._slowniki[1:]
        kompletne = True

        async def pobierz(url: str) -> Dict[str, Any]:
            nonlocal kompletne
            try:
                return await self.bramka.pobierz(url)
            except Odmowa:
                return {}
            except BladBramki as ex:
                _LOGGER.debug("Nie pobrano slownika: %s", ex)
                kompletne = False
                return {}

        zajecia = parsuj_zajecia(await pobierz(f"{PRZEDSZKOLA}/activities-types"))
        sale = parsuj_sale(await pobierz(f"{DANE}/Auth/Classrooms"))
        uzytkownicy = await pobierz(f"{DANE}/Users")
        if kompletne:
            self._slowniki = (time.monotonic(), zajecia, sale, uzytkownicy)
        return zajecia, sale, uzytkownicy

    async def async_get_timetable(self, start: Optional[date] = None, weeks: int = 2):
        """Jak LibrusApiClient.async_get_timetable: {"dni", "godziny", "braki"} albo None."""
        start = poniedzialek(start or date.today())
        poniedzialki = [start + timedelta(weeks=i) for i in range(weeks)]
        dni = {
            (p + timedelta(days=d)).isoformat(): [] for p in poniedzialki for d in range(7)
        }
        braki: List[str] = []
        try:
            lid = await self.async_znajdz_dziecko()
            if lid:
                zajecia, sale, uzytkownicy = await self._async_slowniki()
                nauczyciele = parsuj_uzytkownikow(uzytkownicy, "AccountId")
        except BladLogowania:
            raise
        except BladBramki as ex:
            _LOGGER.warning("Nie udalo sie pobrac planu przedszkola: %s", ex)
            return None
        odmowy = 0
        for p in poniedzialki if lid else []:
            try:
                dane = await self.bramka.pobierz(
                    f"{PRZEDSZKOLA}/timetable/kindergarteners/{lid}",
                    {"dateFrom": p.isoformat(), "dateTo": (p + timedelta(days=6)).isoformat()},
                )
            except Odmowa as ex:
                _LOGGER.debug("Plan niedostepny: %s", ex)
                odmowy += 1
                continue
            except BladLogowania:
                raise
            except BladBramki as ex:
                _LOGGER.warning("Nie udalo sie pobrac planu tygodnia %s: %s", p, ex)
                braki.append(p.isoformat())
                continue
            pobrane = parsuj_plan(dane.get("timetableEntries"), zajecia, nauczyciele, sale)
            dni.update({d: l for d, l in pobrane.items() if d in dni})
        if len(braki) >= weeks:
            return None
        # Tylko przy biezacym planie (nie przy przegladaniu innych tygodni)
        if lid and weeks > 1 and (odmowy or not any(dni.values())):
            odstep = SZUKAJ_PONOWNIE_S if odmowy else PUSTY_PLAN_PONOWNIE_S
            if await self._async_zweryfikuj_dziecko(odstep):
                return await self.async_get_timetable(start, weeks)
        return {"dni": dni, "godziny": ponumeruj(dni), "braki": braki}

    # ------------------------------------------------------------ dziecko, ogloszenia, wiadomosci

    async def _async_opcjonalnie(self, url: str) -> Dict[str, Any]:
        """Dane dodatkowe: ich brak nie moze zabrac reszty."""
        try:
            return await self.bramka.pobierz(url)
        except BladLogowania:
            raise
        except BladBramki as ex:
            _LOGGER.debug("Pominieto dane dodatkowe: %s", ex)
            return {}

    async def async_get_student_information(self):
        if self._uczen is not None:
            return self._uczen
        try:
            ja = _obj((await self.bramka.pobierz(f"{DANE}/Me")).get("Me"))
        except BladLogowania:
            raise
        except BladBramki as ex:
            _LOGGER.warning("Nie udalo sie pobrac danych dziecka: %s", ex)
            return self._ostatni_uczen
        grupa: Dict[str, Any] = {}
        wychowawca = ""
        try:
            lid = await self.async_znajdz_dziecko()
        except BladLogowania:
            raise
        except BladBramki as ex:
            _LOGGER.debug("Nie znaleziono dziecka: %s", ex)
            lid = None
        if lid:
            dziecko = await self._async_opcjonalnie(f"{DANE}/Auth/Users/Kindergarteners/{lid}")
            numer_grupy = _obj(dziecko.get("data")).get("groupIdentifier")
            if numer_grupy:
                grupa = await self._async_opcjonalnie(f"{PRZEDSZKOLA}/groups/{numer_grupy}")
            opiekunowie = grupa.get("tutors")
            if isinstance(opiekunowie, list) and opiekunowie:
                _, _, uzytkownicy = await self._async_slowniki()
                nazwy = parsuj_uzytkownikow(uzytkownicy, "AccountId")
                wychowawca = ", ".join(nazwy[str(o)] for o in opiekunowie if str(o) in nazwy)
        uczen = SimpleNamespace(
            name=_imie_nazwisko(_obj(ja.get("User"))),
            class_name=str(grupa.get("name") or ""),
            number="",
            tutor=wychowawca,
            school="",
            lucky_number="",
        )
        self._ostatni_uczen = uczen
        if uczen.class_name:  # niepelne dane pobieramy ponownie w nastepnym cyklu
            self._uczen = uczen
        return uczen

    async def async_get_ogloszenia(self):
        """None przy kazdym niepowodzeniu - [] oznaczyloby cale archiwum jako usuniete."""
        try:
            dane = await self.bramka.pobierz(f"{DANE}/SchoolNotices")
            _, _, uzytkownicy = await self._async_slowniki()
        except BladLogowania:
            raise
        except BladBramki as ex:
            _LOGGER.debug("Nie pobrano ogloszen: %s", ex)
            return None
        if not isinstance(dane.get("SchoolNotices"), list):
            return None
        return parsuj_ogloszenia(dane, parsuj_uzytkownikow(uzytkownicy, "Id"))

    async def _async_start_wiadomosci(self) -> bool:
        """Osobna sesja modulu wiadomosci; False, gdy konto go nie ma."""
        tresc = await self.bramka.strona(URL_WIADOMOSCI_START)
        if "Brak dostępu" in tresc:
            return False
        self.bramka.bez_captcha(tresc)
        self._wiadomosci_start = self.bramka.numer_logowania
        return True

    async def async_get_messages(self, count: int = 10):
        """Tylko lista - nie oznacza wiadomosci jako przeczytanych."""
        url = f"{WIADOMOSCI}/inbox/messages"
        parametry = {"limit": str(count)}
        try:
            await self.async_zaloguj()
            if self._wiadomosci_start != self.bramka.numer_logowania:
                if not await self._async_start_wiadomosci():
                    return self._brak_modulu_wiadomosci()
            try:
                dane = await self.bramka.pobierz(url, parametry, proba=True)
            except (SesjaWygasla, Odmowa):
                # Sesja wiadomosci wygasa czesciej niz glowna - najpierw odnawiamy tylko ja
                if not await self._async_start_wiadomosci():
                    return self._brak_modulu_wiadomosci()
                dane = await self.bramka.pobierz(url, parametry, proba=True)
        except BladCaptcha as ex:
            _LOGGER.warning("Nie udalo sie pobrac wiadomosci: %s", ex)
            return None
        except BladLogowania:
            raise
        except BladBramki as ex:
            _LOGGER.warning("Nie udalo sie pobrac wiadomosci: %s", ex)
            self._wiadomosci_start = None
            return None
        self._wiadomosci_byly, self._odmowy_wiadomosci = True, 0
        return parsuj_wiadomosci(dane)[:count]

    async def async_get_message(self, href: str) -> Optional[str]:
        """Tresc jednej wiadomosci. UWAGA: Librus oznacza ja wtedy jako przeczytana."""
        url = f"{WIADOMOSCI}/inbox/messages/{href.rsplit('/', 1)[-1]}"
        try:
            await self.async_zaloguj()
            if self._wiadomosci_start != self.bramka.numer_logowania:
                if not await self._async_start_wiadomosci():
                    return None
            try:
                dane = await self.bramka.pobierz(url, proba=True)
            except (SesjaWygasla, Odmowa):
                if not await self._async_start_wiadomosci():
                    return None
                dane = await self.bramka.pobierz(url, proba=True)
        except BladBramki as ex:
            _LOGGER.warning("Nie udalo sie pobrac tresci wiadomosci: %s", ex)
            return None
        return odkoduj_tresc(dane)

    def _brak_modulu_wiadomosci(self) -> Optional[list]:
        """[] = nie ma wiadomosci; None = chwilowa odmowa, zostaw poprzednie."""
        self._odmowy_wiadomosci += 1
        if self._wiadomosci_byly and self._odmowy_wiadomosci < MAKS_ODMOW_WIADOMOSCI:
            return None
        return []

    # ------------------------------------------------------------ czego przedszkole nie ma

    async def async_get_grades(self):
        return MODUL_NIEDOSTEPNY

    async def async_get_homework(self, od: Optional[date] = None, do: Optional[date] = None):
        return []

    async def async_get_homework_detail(self, href: str):
        return None

    async def async_get_schedule(self, od: Optional[date] = None, do: Optional[date] = None):
        return []

    async def async_get_attendance(self):
        return {"wpisy": [], "frekwencja": {}}

    async def async_get_uwagi(self):
        return []
