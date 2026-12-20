"""Platforma czujników dla integracji Librus APIX."""

import asyncio
import copy
import logging
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_USERNAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .bramka import BladLogowania
from .const import (
    DOMAIN,
    MODUL_NIEDOSTEPNY,
    SCAN_INTERVAL,
    SEEN_LIMIT_LAWINY,
    TIMETABLE_REFRESH,
    TYDZIEN_CACHE_TTL,
    TYDZIEN_OKNO_NAPRZOD,
    TYDZIEN_OKNO_WSTECZ,
    TYP_PRZEDSZKOLE,
    TYPY_SPRAWDZIAN,
    VERSION,
    ZADANIA_TRESC_HORYZONT_DNI,
    ZADANIA_TRESC_LIMIT_NA_CYKL,
)
from .plan import (
    dzien_jutrzejszy,
    parse_iso,
    poniedzialek,
    przytnij_do_okna,
    wybierz_tydzien,
)
from .scalanie import pusty_dzien, scal, zbuduj_tydzien
from .terminarz import klasyfikuj, parsuj_dodano, parsuj_szczegoly, podsumowanie, wzbogac_terminarz
from .ogloszenia import dla_uslugi, posortowane, scal_archiwum
from .ogloszenia import podsumowanie as podsumowanie_ogloszen
from .uwagi import podsumowanie as podsumowanie_uwag
from .zadania import (
    do_pobrania_tresci,
    do_zrobienia,
    normalizuj_zadania,
    odswiez_pilnosc,
    podsumuj_otwarte,
    tresc_ze_szczegolow,
    zadanie_legacy,
)

_LOGGER = logging.getLogger(__name__)

ZADANIA_BLAD_MAX = timedelta(hours=24)


def _jest_nowa(date_str: str) -> bool:
    """Sprawdz czy data miesci sie w ostatnich 24 godzinach (dzis lub wczoraj)."""
    if not date_str:
        return False
    wczoraj = date.today() - timedelta(days=1)
    for fmt in (
        "%d.%m.%Y %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%d.%m.%Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
    ):
        try:
            d = datetime.strptime(date_str.strip(), fmt).date()
            return d >= wczoraj
        except ValueError:
            continue
    return False


def _srednia_ocen(oceny: List[Dict]) -> Optional[float]:
    """Oblicz srednia ocen z listy ocen."""
    wartosci = []
    for g in oceny:
        grade_str = g.get("ocena", "")
        try:
            base = float(grade_str[0])
            if len(grade_str) > 1:
                if "+" in grade_str:
                    base += 0.5
                elif "-" in grade_str:
                    base -= 0.25
            wartosci.append(base)
        except (ValueError, IndexError):
            continue
    return round(sum(wartosci) / len(wartosci), 2) if wartosci else None


def _slug_i_imie(hass: HomeAssistant, config_entry: ConfigEntry, coordinator: Any) -> tuple:
    """Zwroc (slug, imie) ucznia dla entity_id; slug zapisujemy w opcjach, zeby byl stabilny."""
    info = (coordinator.data or {}).get("student_info")
    pelne = (getattr(info, "name", "") or "").strip()
    imie = pelne.split()[0] if pelne else ""
    slug = config_entry.options.get("slug")
    if not slug:
        slug = slugify(imie) or slugify(config_entry.data.get(CONF_USERNAME, "")) or "uczen"
        hass.config_entries.async_update_entry(
            config_entry, options={**config_entry.options, "slug": slug}
        )
    return slug, imie or slug.capitalize()


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Konfiguracja platformy czujnikow Librus APIX."""
    # Koordynator tworzy i pierwszy raz odswieza async_setup_entry w __init__.py
    coordinator = hass.data[DOMAIN][config_entry.entry_id]["coordinator"]

    slug, imie = _slug_i_imie(hass, config_entry, coordinator)

    entities: List[SensorEntity] = [
        LibrusUczenSensor(coordinator, config_entry),
        LibrusSzczesliwyNumerekSensor(coordinator, config_entry),
        LibrusOcenySensor(coordinator, config_entry),
        LibrusWiadomosciSensor(coordinator, config_entry),
        LibrusZadaniaSensor(coordinator, config_entry),
        LibrusTerminarzSensor(coordinator, config_entry),
        LibrusPlanDzisSensor(coordinator, config_entry, slug, imie),
        LibrusPlanJutroSensor(coordinator, config_entry, slug, imie),
        LibrusNastepnaLekcjaSensor(coordinator, config_entry, slug, imie),
        LibrusPlanTygodniaSensor(coordinator, config_entry, slug, imie),
        LibrusDoZrobieniaJutroSensor(coordinator, config_entry, slug, imie),
        LibrusZadaniaOtwarteSensor(coordinator, config_entry, slug, imie),
        LibrusFrekwencjaSensor(coordinator, config_entry),
        LibrusNieobecnosciSensor(coordinator, config_entry),
        LibrusUwagiSensor(coordinator, config_entry),
        LibrusOgloszeniaSensor(coordinator, config_entry, slug, imie),
        LibrusSprawdzianySensor(coordinator, config_entry),
    ]

    # Tworz czujniki per przedmiot na podstawie pierwszego pobrania danych
    for subject in coordinator.data.get("oceny_wg_przedmiotu", {}).keys():
        entities.append(LibrusPrzedmiotSensor(coordinator, subject, config_entry))
        entities.append(LibrusSredniaPrzedmiotuSensor(coordinator, subject, config_entry))

    # Czujnik globalnej sredniej
    entities.append(LibrusSredniaOcenSensor(coordinator, config_entry))

    if getattr(coordinator.client, "typ", None) == TYP_PRZEDSZKOLE:
        # Przedszkole nie ma ocen, frekwencji, uwag ani numerka - nie tworzymy pustych encji
        bez = (
            LibrusSzczesliwyNumerekSensor,
            LibrusOcenySensor,
            LibrusSredniaOcenSensor,
            LibrusFrekwencjaSensor,
            LibrusNieobecnosciSensor,
            LibrusUwagiSensor,
        )
        entities = [e for e in entities if not isinstance(e, bez)]

    async_add_entities(entities)


EVENT_NOWA_WIADOMOSC = f"{DOMAIN}_nowa_wiadomosc"
EVENT_NOWA_OCENA = f"{DOMAIN}_nowa_ocena"
EVENT_NOWE_ZADANIE = f"{DOMAIN}_nowe_zadanie"
EVENT_NOWE_ZDARZENIE = f"{DOMAIN}_nowe_zdarzenie"
EVENT_NOWA_NIEOBECNOSC = f"{DOMAIN}_nowa_nieobecnosc"
EVENT_NOWA_UWAGA = f"{DOMAIN}_nowa_uwaga"
EVENT_NOWE_OGLOSZENIE = f"{DOMAIN}_nowe_ogloszenie"
EVENT_OGLOSZENIE_ZMIENIONE = f"{DOMAIN}_ogloszenie_zmienione"
EVENT_OGLOSZENIE_USUNIETE = f"{DOMAIN}_ogloszenie_usuniete"

# Ile najnowszych ogloszen trafia do atrybutow sensora (pelne archiwum: usluga pobierz_ogloszenia)
OGLOSZENIA_W_ATRYBUTACH = 5

# Symbole z dziennika: nb = nieobecnosc, u = nieobecnosc usprawiedliwiona
SYMBOLE_NIEOBECNOSCI = {"nb", "u"}
SYMBOL_USPRAWIEDLIWIONA = "u"
# Spoznienie (nie jest nieobecnoscia: nie wywoluje zdarzenia i nie liczy sie do sensora)
SYMBOL_SPOZNIENIE = "sp"


def _na_tekst(*czesci: Any) -> str:
    """Zloz klucz z czesci jako tekst (klucze trafiaja do Store, wiec musza byc JSON-owalne)."""
    return "|".join(str(c) for c in czesci)


def _klucz_oceny(ocena: Dict) -> str:
    """Klucz oceny: Librus nie podaje identyfikatora, wiec przedmiot + data + wartosc."""
    return _na_tekst(ocena["subject"], ocena["date"], ocena["grade"])


def _klucz_terminarza(zdarzenie: Dict) -> str:
    """Klucz wpisu terminarza: href, a bez niego data + tytul + przedmiot."""
    return zdarzenie.get("href") or _na_tekst(
        zdarzenie["data"], zdarzenie["tytul"], zdarzenie["przedmiot"]
    )


def _klucz_nieobecnosci(wpis: Dict) -> str:
    """Klucz identyfikujacy nieobecnosc (niezalezny od statusu usprawiedliwienia)."""
    return wpis.get("href") or _na_tekst(
        wpis.get("data"), wpis.get("numer_lekcji"), wpis.get("przedmiot")
    )


def _ogranicz_lawine(nowe: List[Dict], pole_daty: str, zrodlo: str) -> List[Dict]:
    """Po restarcie zostaw do ogloszenia najwyzej SEEN_LIMIT_LAWINY najnowszych wpisow."""
    if len(nowe) <= SEEN_LIMIT_LAWINY:
        return nowe
    _LOGGER.warning(
        "Po restarcie znaleziono %d nowych elementow (%s) - ogloszone zostanie %d najnowszych",
        len(nowe), zrodlo, SEEN_LIMIT_LAWINY,
    )
    najnowsze = sorted(nowe, key=lambda e: e.get(pole_daty) or "", reverse=True)
    return najnowsze[:SEEN_LIMIT_LAWINY]



class LibrusDataUpdateCoordinator(DataUpdateCoordinator):
    """Klasa zarzadzajaca pobieraniem danych z Librus."""

    def __init__(self, hass: HomeAssistant, client: Any, config_entry: Any = None) -> None:
        """Inicjalizacja koordynatora."""
        self.client = client
        # config_entry: wpis integracji (lub samo entry_id jako tekst)
        self.entry_id = (
            config_entry if isinstance(config_entry, str)
            else getattr(config_entry, "entry_id", "")
        )
        # Klucze "widziane" (teksty) - trwale w Store, by dedup przetrwal restart HA
        self._seen_message_hrefs: set = set()
        self._seen_grade_ids: set = set()
        self._seen_homework_ids: set = set()
        self._seen_schedule_ids: set = set()
        self._seen_absence_ids: set = set()
        self._seen_uwagi_ids: set = set()
        self._attendance_seeded: bool = False
        self._uwagi_seeded: bool = False
        # Oceny maja wlasny cichy seed: konto bez modulu ocen (przedszkole) moze go dostac
        # pozniej (dziecko idzie do szkoly) i wtedy stare oceny nie moga przyjsc jako nowe
        self._oceny_seeded: bool = False
        self._first_run: bool = True
        self._seen_wczytane: bool = False
        self._seen_po_wczytaniu: bool = False  # pierwszy cykl po wczytaniu stanu ze Store
        self._seen_zapisane: Optional[Dict[str, Any]] = None
        # Przedszkole ma osobny stan: ogloszenia i wiadomosci maja tam inne identyfikatory, a po
        # zmianie typu wpisu wspolny stan dalby fale zdarzen "usuniete" i "nowe"
        przedrostek = f"{DOMAIN}_{self.entry_id}"
        if getattr(client, "typ", None) == TYP_PRZEDSZKOLE:
            przedrostek += "_przedszkole"
        self._seen_store: Optional[Store] = (
            Store(hass, 1, f"{przedrostek}_seen") if self.entry_id else None
        )
        # Plan lekcji: pobierany rzadziej niz reszta danych
        self._plan: Optional[Dict[str, Any]] = None
        self._plan_pobrano: Optional[datetime] = None
        self._plan_blad: bool = False
        # Tresci zadan (id -> tresc), trwale w Store
        self._tresci: Dict[str, str] = {}
        self._tresci_wczytane: bool = False
        self._store: Optional[Store] = (
            Store(hass, 1, f"{DOMAIN}_{self.entry_id}_tresci") if self.entry_id else None
        )
        # Archiwum ogloszen (id -> wpis): tylko rosnie, trwale w Store, nigdy nie jest czyszczone
        self._ogloszenia: Dict[str, Dict[str, Any]] = {}
        self._ogloszenia_zaladowane: bool = False  # byl juz udany pierwszy (cichy) import
        self._ogloszenia_wczytane: bool = False
        self._ogloszenia_blad_store: bool = False  # nieczytelny Store - nie nadpisujemy go
        self._ogloszenia_zapisane: Optional[Dict[str, Any]] = None
        self._ogloszenia_synchronizacja: Optional[str] = None
        self._ogloszenia_store: Optional[Store] = (
            Store(hass, 1, f"{przedrostek}_ogloszenia") if self.entry_id else None
        )
        self._zadania_blad_od: Optional[datetime] = None
        self._zadania_aktualne: bool = True
        # Cache tygodni pobieranych uslugą pobierz_tydzien
        self._cache_tygodni: Dict[str, tuple] = {}
        self._blokada_tygodnia = asyncio.Lock()
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )

    # ------------------------------------------------------------------ pobieranie

    async def _async_wczytaj_tresci(self) -> None:
        if self._tresci_wczytane:
            return
        self._tresci_wczytane = True
        if self._store is None:
            return
        zapisane = await self._store.async_load()
        if isinstance(zapisane, dict):
            self._tresci = {str(k): str(v) for k, v in zapisane.items()}

    async def _async_wczytaj_ogloszenia(self) -> None:
        if self._ogloszenia_wczytane:
            return
        self._ogloszenia_wczytane = True
        if self._ogloszenia_store is None:
            return
        try:
            zapisane = await self._ogloszenia_store.async_load()
        except Exception as err:  # noqa: BLE001
            # Archiwum to dowod - przy nieczytelnym pliku wolimy nic nie zapisywac niz go nadpisac
            self._ogloszenia_blad_store = True
            _LOGGER.error(
                "Nie udalo sie wczytac archiwum ogloszen - archiwizacja wstrzymana do restartu: %s", err
            )
            return
        if isinstance(zapisane, dict) and isinstance(zapisane.get("ogloszenia"), dict):
            self._ogloszenia = zapisane["ogloszenia"]
            self._ogloszenia_zaladowane = bool(zapisane.get("zaladowane"))
            self._ogloszenia_synchronizacja = zapisane.get("synchronizacja")
            self._ogloszenia_zapisane = copy.deepcopy(zapisane)

    async def _async_archiwizuj_ogloszenia(
        self, pobrane: Optional[List[Dict[str, str]]], now: datetime, base: Dict[str, Any]
    ) -> None:
        """Dopisz pobrane ogloszenia do archiwum, wyslij zdarzenia i zapisz Store."""
        if pobrane is None or self._ogloszenia_blad_store:
            return
        teraz = now.isoformat(timespec="seconds")
        self._ogloszenia, zmiany = scal_archiwum(self._ogloszenia, pobrane, teraz)
        self._ogloszenia_synchronizacja = teraz
        if not self._ogloszenia_zaladowane:
            # Pierwszy import: wszystko do archiwum, bez zalewu powiadomieniami
            self._ogloszenia_zaladowane = True
        else:
            self._fire_announcement_events(zmiany, base)

        migawka = {
            "zaladowane": True,
            "synchronizacja": teraz,
            "ogloszenia": self._ogloszenia,
        }
        if self._ogloszenia_store is None or migawka == self._ogloszenia_zapisane:
            return
        try:
            await self._ogloszenia_store.async_save(migawka)
            self._ogloszenia_zapisane = copy.deepcopy(migawka)
        except Exception as err:  # zapis nie moze psuc odswiezania danych
            _LOGGER.warning("Nie udalo sie zapisac archiwum ogloszen: %s", err)

    def _fire_announcement_events(self, zmiany: Dict[str, List[str]], base: Dict[str, Any]) -> None:
        """Zdarzenia HA dla nowych, zmienionych i usunietych z Librusa ogloszen."""
        for rodzaj, zdarzenie in (
            ("nowe", EVENT_NOWE_OGLOSZENIE),
            ("zmienione", EVENT_OGLOSZENIE_ZMIENIONE),
            ("usuniete", EVENT_OGLOSZENIE_USUNIETE),
        ):
            for oid in zmiany[rodzaj]:
                wpis = self._ogloszenia[oid]
                dane = {
                    "id": oid,
                    "tytul": wpis["tytul"],
                    "autor": wpis["autor"],
                    "data": wpis["data"],
                    "tresc": wpis["wersje"][-1]["tresc"],
                    "wersja": len(wpis["wersje"]),
                }
                if rodzaj == "zmienione":
                    dane["poprzednia_tresc"] = wpis["wersje"][-2]["tresc"]
                _LOGGER.debug("Ogloszenie (%s): %s", rodzaj, wpis["tytul"])
                self.hass.bus.fire(zdarzenie, {**dane, **base})

    def _ogloszenia_stan(self) -> Dict[str, Any]:
        """Lekkie podsumowanie archiwum do danych koordynatora (atrybuty sensora)."""
        lista = posortowane(self._ogloszenia)
        return {
            "liczba": len(lista),
            **podsumowanie_ogloszen(self._ogloszenia),
            "ostatnia_synchronizacja": self._ogloszenia_synchronizacja,
            "archiwum_wstrzymane": self._ogloszenia_blad_store,
            "najnowsze": [
                {
                    "tytul": w["tytul"],
                    "autor": w["autor"],
                    "data": w["data"],
                    "usuniete_z_librusa": w.get("usuniete_z_librusa"),
                    "wersje": len(w["wersje"]),
                }
                for w in lista[:OGLOSZENIA_W_ATRYBUTACH]
            ],
        }

    async def async_pobierz_wiadomosc(self, ident: str) -> Dict[str, Any]:
        """Tresc wiadomosci z listy, na zadanie. Tresci nigdzie nie zapisujemy."""
        lista = (self.data or {}).get("wiadomosci", [])
        msg = next((m for m in lista if ident and m.get("href") == ident), None)
        if msg is None:
            raise ServiceValidationError("Tej wiadomosci nie ma na liscie ostatnich")
        try:
            tresc = await self.client.async_get_message(ident)
        except Exception as ex:
            raise HomeAssistantError(f"Nie udalo sie pobrac wiadomosci ({type(ex).__name__})") from ex
        if tresc is None:
            raise HomeAssistantError("Nie udalo sie pobrac tresci wiadomosci z Librusa")
        if msg.get("unread"):
            msg["unread"] = False  # otwarcie oznaczylo ja w Librusie jako przeczytana
            self.async_update_listeners()
        return {
            "id": ident,
            "nadawca": msg["author"],
            "temat": msg["title"],
            "data": msg["date"],
            "tresc": tresc,
        }

    def pobierz_ogloszenia(self) -> Dict[str, Any]:
        """Pelne archiwum ogloszen (usluga pobierz_ogloszenia), od najnowszych."""
        return {
            "ogloszenia": [dla_uslugi(w) for w in posortowane(self._ogloszenia)],
            "ostatnia_synchronizacja": self._ogloszenia_synchronizacja,
            "archiwum_wstrzymane": self._ogloszenia_blad_store,
        }

    def _seen_migawka(self) -> Dict[str, Any]:
        return {
            "wiadomosci": sorted(self._seen_message_hrefs),
            "oceny": sorted(self._seen_grade_ids),
            "zadania": sorted(self._seen_homework_ids),
            "terminarz": sorted(self._seen_schedule_ids),
            "nieobecnosci": sorted(self._seen_absence_ids),
            "frekwencja_zaladowana": self._attendance_seeded,
            "uwagi": sorted(self._seen_uwagi_ids),
            "uwagi_zaladowane": self._uwagi_seeded,
            "oceny_zaladowane": self._oceny_seeded,
        }

    async def _async_wczytaj_seen(self) -> None:
        """Wczytaj klucze widzianych elementow; bez poprawnych danych zostaje cichy seed."""
        if self._seen_wczytane:
            return
        self._seen_wczytane = True
        if self._seen_store is None:
            return
        zapisane = await self._seen_store.async_load()
        pola = ("wiadomosci", "oceny", "zadania", "terminarz", "nieobecnosci")
        if not isinstance(zapisane, dict) or not all(
            isinstance(zapisane.get(p), list) for p in pola
        ):
            return
        self._seen_message_hrefs = {str(k) for k in zapisane["wiadomosci"]}
        self._seen_grade_ids = {str(k) for k in zapisane["oceny"]}
        self._seen_homework_ids = {str(k) for k in zapisane["zadania"]}
        self._seen_schedule_ids = {str(k) for k in zapisane["terminarz"]}
        self._seen_absence_ids = {str(k) for k in zapisane["nieobecnosci"]}
        self._attendance_seeded = bool(zapisane.get("frekwencja_zaladowana"))
        # Uwagi doszly pozniej - stary Store ich nie ma i wtedy robimy cichy seed
        if isinstance(zapisane.get("uwagi"), list):
            self._seen_uwagi_ids = {str(k) for k in zapisane["uwagi"]}
            self._uwagi_seeded = bool(zapisane.get("uwagi_zaladowane"))
        # Stary Store (sprzed tej flagi) zapisaly tylko konta z ocenami: ich oceny sa juz zapamietane
        self._oceny_seeded = bool(zapisane.get("oceny_zaladowane", True))
        self._first_run = False
        self._seen_po_wczytaniu = True
        self._seen_zapisane = self._seen_migawka()

    async def _async_zapisz_seen(self) -> None:
        migawka = self._seen_migawka()
        if self._seen_store is None or migawka == self._seen_zapisane:
            return
        try:
            await self._seen_store.async_save(migawka)
            self._seen_zapisane = migawka
        except Exception as err:  # zapis nie moze psuc odswiezania danych
            _LOGGER.warning("Nie udalo sie zapisac widzianych elementow: %s", err)

    async def _async_dolacz_tresci(self, zadania: List[Dict[str, Any]]) -> None:
        """Doczytaj tresc nowych zadan z najblizszych dni (limit zapytan na cykl)."""
        zmiana = False
        for z in do_pobrania_tresci(
            zadania, self._tresci, ZADANIA_TRESC_HORYZONT_DNI, ZADANIA_TRESC_LIMIT_NA_CYKL
        ):
            szczegoly = await self.client.async_get_homework_detail(z["href"])
            if szczegoly is None:
                continue  # blad - sprobujemy w nastepnym cyklu
            # pusty wpis oznacza "pobrano, brak rozpoznanej tresci" (nie pytamy ponownie)
            tresc = tresc_ze_szczegolow(szczegoly)
            self._tresci[z["id"]] = tresc or ""
            z["tresc"] = tresc
            zmiana = True
        # Sprzatanie wpisow dla zadan, ktorych juz nie ma
        aktualne_id = {z["id"] for z in zadania}
        for stare in [k for k in self._tresci if k not in aktualne_id]:
            del self._tresci[stare]
            zmiana = True
        if zmiana and self._store is not None:
            await self._store.async_save(dict(self._tresci))

    async def _async_plan(self, now: datetime, today: date) -> Dict[str, Any]:
        """Zwroc plan lekcji, odswiezajac go co TIMETABLE_REFRESH i po zmianie daty."""
        nieaktualny = (
            self._plan is None
            or self._plan_pobrano is None
            or self._plan_pobrano.date() != today
            or now - self._plan_pobrano >= TIMETABLE_REFRESH
        )
        if nieaktualny:
            wynik = await self.client.async_get_timetable(start=today, weeks=2)
            if wynik is not None:
                self._plan, self._plan_pobrano, self._plan_blad = wynik, now, False
            else:
                self._plan_blad = True
                _LOGGER.warning("Nie udalo sie pobrac planu lekcji - uzywam poprzednich danych")
        return self._plan or {"dni": {}, "godziny": {}, "braki": []}

    async def _async_update_data(self) -> Dict[str, Any]:
        """Pobierz aktualne dane z API Librus."""
        now = dt_util.now()
        today = now.date()
        current_sem = 1 if today.month >= 9 else 2

        try:
            await self._async_wczytaj_tresci()
            await self._async_wczytaj_seen()
            await self._async_wczytaj_ogloszenia()
            student_info = await self.client.async_get_student_information()
            grades = await self.client.async_get_grades()
            messages = await self.client.async_get_messages(count=10)
            homework_raw = await self.client.async_get_homework()
            schedule_raw = await self.client.async_get_schedule()
            attendance_raw = await self.client.async_get_attendance()
            uwagi_raw = await self.client.async_get_uwagi()
            ogloszenia_raw = await self.client.async_get_ogloszenia()
            frekwencja = self._build_frekwencja(attendance_raw)
            plan = await self._async_plan(now, today)

            prev = self.data or {}

            if grades == MODUL_NIEDOSTEPNY:
                # Konto bez modulu ocen (np. przedszkole): reszta danych dziala, oceny puste.
                # Nie zapamietujemy tego na stale - kazdy cykl sprawdza od nowa.
                oceny = []
                oceny_wg_przedmiotu = {}
                oceny_ok = False
                oceny_dostepne = False
            elif grades is None:
                # Zachowaj poprzednie dane o ocenach jesli dostepne, reszte zaktualizuj
                oceny_dostepne = prev.get("oceny_dostepne", True)
                if not prev.get("oceny") and oceny_dostepne:
                    raise UpdateFailed("Nie udalo sie pobrac ocen i brak danych w cache")
                if oceny_dostepne:
                    _LOGGER.warning("Nie udalo sie pobrac ocen - uzywam poprzednich danych z cache")
                oceny = prev.get("oceny", [])
                oceny_wg_przedmiotu = prev.get("oceny_wg_przedmiotu", {})
                student_info = student_info or prev.get("student_info")
                oceny_ok = False
            else:
                oceny = grades
                oceny_ok = True
                oceny_dostepne = True
                # Grupuj oceny wg przedmiotu i oznacz nowe
                oceny_wg_przedmiotu: Dict[str, List[Dict]] = {}
                for grade in grades:
                    subject = grade["subject"]
                    if subject not in oceny_wg_przedmiotu:
                        oceny_wg_przedmiotu[subject] = []
                    oceny_wg_przedmiotu[subject].append({
                        "ocena": grade["grade"],
                        "data": grade["date"],
                        "kategoria": grade["category"],
                        "nauczyciel": grade["teacher"],
                        "semestr": grade.get("semester"),
                        "jest_nowa": _jest_nowa(grade["date"]),
                        "waga": grade.get("weight"),
                        "liczy_sie": grade.get("counts"),
                        "komentarz": grade.get("comment", ""),
                        "tresc": grade.get("content", ""),
                        "poprawa": list(grade.get("improves") or []),
                    })

            wiadomosci = (
                self._build_wiadomosci(messages)
                if messages is not None
                else prev.get("wiadomosci", [])
            )

            # Zadania: przy bledzie zachowaj poprzednie dane; po 24 h bledow zaloz brak zadan
            if homework_raw is None:
                zadania_norm = prev.get("zadania_norm", [])
                if self._zadania_blad_od is None:
                    self._zadania_blad_od = now
                elif now - self._zadania_blad_od > ZADANIA_BLAD_MAX:
                    zadania_norm = []
                self._zadania_aktualne = False
            else:
                self._zadania_blad_od = None
                self._zadania_aktualne = True
                zadania_norm = normalizuj_zadania(homework_raw, today, self._tresci)
                await self._async_dolacz_tresci(zadania_norm)
            zadania_norm = odswiez_pilnosc(zadania_norm, today)
            zadania = [
                zadanie_legacy(z) for z in zadania_norm if z["pilnosc"] != "po_terminie"
            ]

            uwagi = uwagi_raw if uwagi_raw is not None else prev.get("uwagi", [])
            terminarz = schedule_raw if schedule_raw is not None else prev.get("terminarz", [])
            # Do zdarzen i sensora "Terminarz" bierzemy tylko przyszle wpisy (plan tygodnia widzi caly tydzien)
            terminarz_przyszly = [e for e in terminarz if e["data"] >= today.isoformat()]

            result = {
                "student_info": student_info,
                "oceny": oceny,
                "oceny_wg_przedmiotu": oceny_wg_przedmiotu,
                "oceny_dostepne": oceny_dostepne,
                "wiadomosci": wiadomosci,
                "zadania": zadania,
                "zadania_norm": zadania_norm,
                "zadania_aktualne": self._zadania_aktualne,
                "terminarz": terminarz,
                "frekwencja": frekwencja,
                "uwagi": uwagi,
                "plan": plan,
                "plan_scalony": scal(plan["dni"], terminarz, zadania_norm),
                "semestr_biezacy": current_sem,
            }

            # Oceny: pierwsze udane pobranie (swieza instalacja albo pojawienie sie modulu ocen
            # na koncie przedszkolnym) tylko zapamietuje, bez powiadomien
            oceny_do_zdarzen: List[Dict] = []
            if oceny_ok:
                if not self._oceny_seeded:
                    self._oceny_seeded = True
                    for grade in oceny:
                        self._seen_grade_ids.add(_klucz_oceny(grade))
                else:
                    oceny_do_zdarzen = oceny

            # Pierwsze pobranie bez zapisanego stanu - tylko zapamietaj, nie wysylaj powiadomien
            if self._first_run:
                self._first_run = False
                for msg in wiadomosci:
                    if msg.get("href"):
                        self._seen_message_hrefs.add(msg["href"])
                for zadanie in zadania_norm:
                    self._seen_homework_ids.add(zadanie["id"])
                for zdarzenie in terminarz_przyszly:
                    self._seen_schedule_ids.add(_klucz_terminarza(zdarzenie))
            else:
                base = self._event_base(student_info)
                self._fire_events(wiadomosci, oceny_do_zdarzen, base)
                self._fire_homework_events(zadania_norm, today, base)
                self._fire_schedule_events(terminarz_przyszly, base)

            # Nieobecnosci maja wlasny seed - gdy pierwsze pobranie frekwencji sie
            # nie powiodlo, stare nieobecnosci nie moga zostac ogloszone jako nowe
            if attendance_raw is not None:
                if not self._attendance_seeded:
                    self._attendance_seeded = True
                    for wpis in frekwencja["nieobecnosci"]:
                        self._seen_absence_ids.add(_klucz_nieobecnosci(wpis))
                else:
                    self._fire_absence_events(
                        frekwencja["nieobecnosci"], self._event_base(student_info)
                    )

            # Uwagi maja wlasny seed (jak nieobecnosci): nieudane pierwsze pobranie nie moze
            # skutkowac ogloszeniem starych uwag jako nowych
            if uwagi_raw is not None:
                if not self._uwagi_seeded:
                    self._uwagi_seeded = True
                    self._seen_uwagi_ids.update(u["id"] for u in uwagi_raw)
                else:
                    self._fire_remark_events(uwagi_raw, self._event_base(student_info))

            # Ogloszenia: archiwum bez przycinania (zniknięcie z Librusa = tylko znacznik)
            await self._async_archiwizuj_ogloszenia(
                ogloszenia_raw, now, self._event_base(student_info)
            )
            result["ogloszenia"] = self._ogloszenia_stan()

            # Przycinanie: zbiory trzymaja tylko klucze nadal widoczne w zrodle (Store nie rosnie)
            if wiadomosci:
                self._seen_message_hrefs &= {m.get("href") for m in wiadomosci}
            if oceny_ok:
                self._seen_grade_ids &= {_klucz_oceny(g) for g in oceny}
            if homework_raw is not None:
                self._seen_homework_ids &= {z["id"] for z in zadania_norm}
            if schedule_raw is not None:
                self._seen_schedule_ids &= {_klucz_terminarza(e) for e in terminarz_przyszly}
            if attendance_raw is not None:
                self._seen_absence_ids &= {
                    _klucz_nieobecnosci(w) for w in frekwencja["nieobecnosci"]
                }
            if uwagi_raw is not None:
                self._seen_uwagi_ids &= {u["id"] for u in uwagi_raw}
            self._seen_po_wczytaniu = False
            await self._async_zapisz_seen()

            # Konto przedszkolne dostalo modul ocen (dziecko poszlo do szkoly): czujniki przedmiotow
            # powstaja przy starcie platformy, wiec jednorazowo przeladuj wpis
            if prev.get("oceny_dostepne") is False and oceny_dostepne and self.entry_id:
                _LOGGER.info("Pojawil sie modul ocen - przeladowanie integracji (czujniki przedmiotow)")
                self.hass.config_entries.async_schedule_reload(self.entry_id)

            return result

        except UpdateFailed:
            raise
        except Exception as err:
            raise UpdateFailed(f"Blad komunikacji z API: {err}") from err

    # --------------------------------------------------------------- usluga tygodnia

    def pobierz_dzien(self, iso: str) -> Dict[str, Any]:
        """Dzien z planu (scalony z terminarzem i zadaniami) albo pusty dzien."""
        return (self.data or {}).get("plan_scalony", {}).get(iso) or pusty_dzien(iso)

    async def async_pobierz_tydzien(self, dowolna_data: Optional[date]) -> Dict[str, Any]:
        """Zwroc kompaktowy plan wybranego tygodnia (usluga pobierz_tydzien).

        Biezacy i nastepny tydzien pochodza z danych koordynatora (bez zapytan do Librusa),
        pozostale z okna -2..+4 tygodni sa pobierane i cachowane przez TYDZIEN_CACHE_TTL.
        """
        dzis = dt_util.now().date()
        poczatek = przytnij_do_okna(
            dowolna_data or dzis, dzis, TYDZIEN_OKNO_WSTECZ, TYDZIEN_OKNO_NAPRZOD
        )
        if poczatek is None:
            raise ServiceValidationError(
                f"Tydzien poza dozwolonym oknem (-{TYDZIEN_OKNO_WSTECZ}..+{TYDZIEN_OKNO_NAPRZOD} tygodni)"
            )
        klucz = poczatek.isoformat()
        biezacy = poniedzialek(dzis)

        async with self._blokada_tygodnia:
            plan = (self.data or {}).get("plan", {})
            if poczatek in (biezacy, biezacy + timedelta(days=7)) and klucz in {
                poniedzialek(parse_iso(k)).isoformat() for k in plan.get("dni", {}) if parse_iso(k)
            }:
                wynik = zbuduj_tydzien(self.data["plan_scalony"], plan.get("godziny", {}), poczatek)
                wynik["nieaktualne"] = self._plan_blad or klucz in plan.get("braki", [])
                return wynik

            teraz = dt_util.now()
            w_cache = self._cache_tygodni.get(klucz)
            if w_cache and teraz - w_cache[0] < TYDZIEN_CACHE_TTL:
                return w_cache[1]

            try:
                tt = await self.client.async_get_timetable(start=poczatek, weeks=1)
            except BladLogowania as err:
                raise HomeAssistantError(f"Librus odrzucil logowanie: {err}") from err
            if tt is None:
                if w_cache:
                    return {**w_cache[1], "nieaktualne": True}
                raise HomeAssistantError("Nie udalo sie pobrac planu lekcji dla wybranego tygodnia")
            koniec = poczatek + timedelta(days=6)
            terminarz = await self.client.async_get_schedule(od=poczatek, do=koniec) or []
            homework = await self.client.async_get_homework(
                od=poczatek - timedelta(days=14), do=koniec
            )
            zadania = normalizuj_zadania(homework or [], dzis, self._tresci)
            dni = scal(tt["dni"], terminarz, zadania)
            wynik = zbuduj_tydzien(dni, tt["godziny"], poczatek)
            wynik["nieaktualne"] = bool(tt["braki"]) or homework is None
            self._cache_tygodni[klucz] = (teraz, wynik)
            return wynik

    # ------------------------------------------------------------------ zdarzenia

    def _event_base(self, student_info: Any) -> Dict[str, Any]:
        """Wspolne pola zdarzen: uczen i entry_id (do filtrowania po dziecku)."""
        return {
            "uczen": getattr(student_info, "name", "") or "",
            "entry_id": self.entry_id,
        }

    def _fire_events(
        self, messages: List[Dict], grades: List[Dict], base: Optional[Dict[str, Any]] = None
    ) -> None:
        """Wyslij zdarzenia HA dla nowych wiadomosci i ocen."""
        for msg in messages:
            href = msg.get("href", "")
            if href and href not in self._seen_message_hrefs:
                self._seen_message_hrefs.add(href)
                _LOGGER.debug("Nowa wiadomosc: %s", msg.get("title"))
                self.hass.bus.fire(
                    EVENT_NOWA_WIADOMOSC,
                    {
                        "nadawca": msg.get("author", ""),
                        "temat": msg.get("title", ""),
                        "data": msg.get("date", ""),
                        "ma_zalacznik": msg.get("has_attachment", False),
                        **(base or {}),
                    },
                )

        nowe_oceny = [g for g in grades if _klucz_oceny(g) not in self._seen_grade_ids]
        if self._seen_po_wczytaniu:
            nowe_oceny = _ogranicz_lawine(nowe_oceny, "date", "oceny")
        for grade in grades:
            grade_id = _klucz_oceny(grade)
            if grade_id not in self._seen_grade_ids:
                self._seen_grade_ids.add(grade_id)
                if grade not in nowe_oceny:
                    continue
                _LOGGER.debug("Nowa ocena: %s %s", grade["subject"], grade["grade"])
                self.hass.bus.fire(
                    EVENT_NOWA_OCENA,
                    {
                        "przedmiot": grade["subject"],
                        "ocena": grade["grade"],
                        "data": grade["date"],
                        "kategoria": grade["category"],
                        "nauczyciel": grade["teacher"],
                        **(base or {}),
                    },
                )

    def _fire_schedule_events(
        self, terminarz: List[Dict], base: Optional[Dict[str, Any]] = None
    ) -> None:
        """Wyslij zdarzenia HA dla nowych zdarzen w kalendarzu."""
        nowe = [z for z in terminarz if _klucz_terminarza(z) not in self._seen_schedule_ids]
        if self._seen_po_wczytaniu:
            nowe = _ogranicz_lawine(nowe, "data", "terminarz")
        for zdarzenie in terminarz:
            ev_id = _klucz_terminarza(zdarzenie)
            if ev_id not in self._seen_schedule_ids:
                self._seen_schedule_ids.add(ev_id)
                if zdarzenie not in nowe:
                    continue
                typ = klasyfikuj(
                    f"{zdarzenie['tytul']} {zdarzenie['przedmiot']} "
                    f"{parsuj_szczegoly(zdarzenie.get('szczegoly'))[1] or ''}"
                )
                _LOGGER.debug("Nowe zdarzenie: %s %s %s", zdarzenie["data"], zdarzenie["przedmiot"], zdarzenie["tytul"])
                self.hass.bus.fire(
                    EVENT_NOWE_ZDARZENIE,
                    {
                        "data": zdarzenie["data"],
                        "tytul": zdarzenie["tytul"],
                        "przedmiot": zdarzenie["przedmiot"],
                        "godzina": zdarzenie["godzina"],
                        "dodano": parsuj_dodano(zdarzenie.get("szczegoly")),
                        "typ": typ,
                        "wazne": typ in TYPY_SPRAWDZIAN,
                        **(base or {}),
                    },
                )

    def _build_frekwencja(self, attendance_raw: Optional[Dict]) -> Dict[str, Any]:
        """Przetworz dane frekwencji; przy bledzie pobierania zachowaj poprzednie."""
        if attendance_raw is None:
            prev = (self.data or {}).get("frekwencja")
            if prev:
                return prev
            return {"procent": {}, "nieobecnosci": [], "spoznienia": []}
        nieobecnosci = [
            {
                **wpis,
                "usprawiedliwiona": wpis["symbol"] == SYMBOL_USPRAWIEDLIWIONA,
            }
            for wpis in attendance_raw["wpisy"]
            if wpis["symbol"] in SYMBOLE_NIEOBECNOSCI
        ]
        # Najnowsze pierwsze (format daty RRRR-MM-DD sortuje sie leksykograficznie)
        nieobecnosci.sort(
            key=lambda w: (w["data"], w["numer_lekcji"]), reverse=True
        )
        spoznienia = [
            dict(wpis)
            for wpis in attendance_raw["wpisy"]
            if wpis["symbol"] == SYMBOL_SPOZNIENIE
        ]
        spoznienia.sort(key=lambda w: (w["data"], w["numer_lekcji"]), reverse=True)
        return {
            "procent": attendance_raw["frekwencja"],
            "nieobecnosci": nieobecnosci,
            "spoznienia": spoznienia,
        }

    def _fire_absence_events(
        self, nieobecnosci: List[Dict], base: Optional[Dict[str, Any]] = None
    ) -> None:
        """Wyslij zdarzenia HA dla nowych nieobecnosci."""
        nowe = [w for w in nieobecnosci if _klucz_nieobecnosci(w) not in self._seen_absence_ids]
        if self._seen_po_wczytaniu:
            nowe = _ogranicz_lawine(nowe, "data", "nieobecnosci")
        for wpis in nieobecnosci:
            klucz = _klucz_nieobecnosci(wpis)
            if klucz not in self._seen_absence_ids:
                self._seen_absence_ids.add(klucz)
                if wpis not in nowe:
                    continue
                _LOGGER.debug("Nowa nieobecnosc: %s %s", wpis["data"], wpis["przedmiot"])
                self.hass.bus.fire(
                    EVENT_NOWA_NIEOBECNOSC,
                    {
                        "data": wpis["data"],
                        "przedmiot": wpis["przedmiot"],
                        "numer_lekcji": wpis["numer_lekcji"],
                        "typ": wpis["typ"],
                        "usprawiedliwiona": wpis["usprawiedliwiona"],
                        "nauczyciel": wpis["nauczyciel"],
                        "temat": wpis["temat"],
                        **(base or {}),
                    },
                )

    def _fire_remark_events(self, uwagi: List[Dict], base: Optional[Dict[str, Any]] = None) -> None:
        """Wyslij zdarzenia HA dla nowych uwag i pochwal nauczycieli."""
        nowe = [u for u in uwagi if u["id"] not in self._seen_uwagi_ids]
        if self._seen_po_wczytaniu:
            nowe = _ogranicz_lawine(nowe, "data", "uwagi")
        for uwaga in uwagi:
            if uwaga["id"] in self._seen_uwagi_ids:
                continue
            self._seen_uwagi_ids.add(uwaga["id"])
            if uwaga not in nowe:
                continue
            _LOGGER.debug("Nowa uwaga: %s %s", uwaga["data"], uwaga["typ"])
            self.hass.bus.fire(
                EVENT_NOWA_UWAGA,
                {
                    "tresc": uwaga["tresc"],
                    "data": uwaga["data"],
                    "nauczyciel": uwaga["nauczyciel"],
                    "typ": uwaga["typ"],
                    "rodzaj": uwaga["rodzaj"],
                    "kategoria": uwaga["kategoria"],
                    **(base or {}),
                },
            )

    def _build_wiadomosci(self, messages: Optional[List[Dict]]) -> List[Dict]:
        """Oznacz nowe wiadomosci i zwroc liste."""
        result = []
        for msg in messages or []:
            msg["jest_nowa"] = _jest_nowa(msg.get("date", ""))
            result.append(msg)
        return result

    def _fire_homework_events(
        self, zadania: List[Dict], today: date, base: Optional[Dict[str, Any]] = None
    ) -> None:
        """Wyslij zdarzenia HA dla nowych zadan/sprawdzianow (dedup po id zadania)."""
        nowe = [
            z for z in zadania
            if z["id"] not in self._seen_homework_ids and z["pilnosc"] != "po_terminie"
        ]
        if self._seen_po_wczytaniu:
            nowe = _ogranicz_lawine(nowe, "termin", "zadania")
        for zadanie in zadania:
            if zadanie["id"] in self._seen_homework_ids:
                continue
            self._seen_homework_ids.add(zadanie["id"])
            if zadanie["pilnosc"] == "po_terminie" or zadanie not in nowe:
                continue
            _LOGGER.debug("Nowe zadanie: %s %s", zadanie["przedmiot"], zadanie["kategoria"])
            termin = parse_iso(zadanie["termin"] or "")
            self.hass.bus.fire(
                EVENT_NOWE_ZADANIE,
                {
                    # pola dotychczasowe (termin = surowy tekst z Librusa)
                    "przedmiot": zadanie["przedmiot"],
                    "kategoria": zadanie["kategoria"],
                    "termin": zadanie["termin_raw"],
                    "nauczyciel": zadanie["nauczyciel"],
                    # nowe pola
                    "id": zadanie["id"],
                    "termin_iso": zadanie["termin"],
                    "dni_do": zadanie["dni_do"],
                    "pilnosc": zadanie["pilnosc"],
                    "tresc": zadanie["tresc"],
                    "dzien_tygodnia_terminu": (
                        ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"][
                            termin.weekday()
                        ]
                        if termin
                        else None
                    ),
                    **(base or {}),
                },
            )


def _device_info(coordinator: DataUpdateCoordinator, config_entry: ConfigEntry) -> Dict[str, Any]:
    """Zwroc informacje o urzadzeniu."""
    data = coordinator.data or {}
    student_info = data.get("student_info")
    name = student_info.name if student_info else "Librus"
    return {
        "identifiers": {(DOMAIN, config_entry.entry_id)},
        "name": f"Librus - {name}",
        "manufacturer": "Librus",
        "model": "Synergia",
    }


class LibrusUczenSensor(CoordinatorEntity, SensorEntity):
    """Czujnik z informacjami o uczniu."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Informacje o uczniu"
        self._attr_unique_id = f"{config_entry.entry_id}_uczen"
        self._attr_icon = "mdi:account-school"

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> Optional[str]:
        info = (self.coordinator.data or {}).get("student_info")
        return info.name if info else None

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        info = (self.coordinator.data or {}).get("student_info")
        if not info:
            return {}
        return {
            "klasa": info.class_name,
            "numer_w_klasie": info.number,
            "wychowawca": info.tutor,
            "szkola": info.school,
            "szczesliwy_numerek": info.lucky_number,
        }


class LibrusSzczesliwyNumerekSensor(CoordinatorEntity, SensorEntity):
    """Czujnik ze szczesliwym numerkiem dnia."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Szczesliwy numerek"
        self._attr_unique_id = f"{config_entry.entry_id}_szczesliwy_numerek"
        self._attr_icon = "mdi:numeric"

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> Any:
        info = (self.coordinator.data or {}).get("student_info")
        return info.lucky_number if info else None


class LibrusOcenySensor(CoordinatorEntity, SensorEntity):
    """Czujnik z wszystkimi ocenami pogrupowanymi wedlug przedmiotow."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Oceny"
        self._attr_unique_id = f"{config_entry.entry_id}_oceny"
        self._attr_icon = "mdi:school"

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> int:
        return len((self.coordinator.data or {}).get("oceny", []))

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        data = self.coordinator.data or {}
        oceny_wg_przedmiotu = data.get("oceny_wg_przedmiotu", {})
        sa_nowe = any(
            g["jest_nowa"]
            for grades in oceny_wg_przedmiotu.values()
            for g in grades
        )
        return {
            "oceny_wg_przedmiotu": oceny_wg_przedmiotu,
            "uwagi": [
                {k: u.get(k, "") for k in ("data", "typ", "nauczyciel", "kategoria", "tresc")}
                for u in sorted(data.get("uwagi", []), key=lambda u: u["data"], reverse=True)[:50]
            ],
            "liczba_ocen": len((self.coordinator.data or {}).get("oceny", [])),
            "liczba_przedmiotow": len(oceny_wg_przedmiotu),
            "sa_nowe_oceny": sa_nowe,
            "semestr": data.get("semestr_biezacy"),
            "oceny_dostepne": data.get("oceny_dostepne", True),
            "wersja_integracji": VERSION,
        }


class LibrusPrzedmiotSensor(CoordinatorEntity, SensorEntity):
    """Czujnik z ocenami dla konkretnego przedmiotu."""

    def __init__(
        self,
        coordinator: LibrusDataUpdateCoordinator,
        subject: str,
        config_entry: ConfigEntry,
    ) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._subject = subject
        safe_name = subject.lower().replace(" ", "_").replace("/", "_")
        self._attr_has_entity_name = False
        self._attr_name = subject
        self._attr_unique_id = f"{config_entry.entry_id}_przedmiot_{safe_name}"
        self._attr_icon = "mdi:book-open-variant"

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> Optional[str]:
        oceny = (self.coordinator.data or {}).get("oceny_wg_przedmiotu", {}).get(self._subject, [])
        if not oceny:
            return None
        return ", ".join(g["ocena"] for g in oceny)

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        oceny = (self.coordinator.data or {}).get("oceny_wg_przedmiotu", {}).get(self._subject, [])
        if not oceny:
            return {}

        srednia = _srednia_ocen(oceny)

        # Najnowsza ocena wg daty
        najnowsza: Optional[Dict] = None
        najnowsza_data: Optional[date] = None
        for g in oceny:
            for fmt in ("%d.%m.%Y", "%Y-%m-%d"):
                try:
                    d = datetime.strptime(g["data"].strip(), fmt).date()
                    if najnowsza_data is None or d > najnowsza_data:
                        najnowsza_data = d
                        najnowsza = g
                    break
                except ValueError:
                    continue

        return {
            "oceny": oceny,
            "lista_ocen": ", ".join(g["ocena"] for g in oceny),
            "srednia": srednia,
            "najnowsza_ocena": najnowsza,
            "sa_nowe_oceny": any(g["jest_nowa"] for g in oceny),
        }


class LibrusSredniaOcenSensor(CoordinatorEntity, SensorEntity):
    """Czujnik ze srednia wszystkich ocen biezacego semestru (do wykresu)."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Srednia ocen"
        self._attr_unique_id = f"{config_entry.entry_id}_srednia_ocen"
        self._attr_icon = "mdi:chart-line"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = None

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def available(self) -> bool:
        # Konto bez modulu ocen (przedszkole): srednia nie ma sensu, wiec encja jest niedostepna
        if (self.coordinator.data or {}).get("oceny_dostepne") is False:
            return False
        return getattr(super(), "available", True)

    @property
    def native_value(self) -> Optional[float]:
        data = self.coordinator.data or {}
        wszystkie = [
            g
            for oceny in data.get("oceny_wg_przedmiotu", {}).values()
            for g in oceny
        ]
        return _srednia_ocen(wszystkie)

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        data = self.coordinator.data or {}
        srednie_przedmiotow = {
            subject: _srednia_ocen(oceny)
            for subject, oceny in data.get("oceny_wg_przedmiotu", {}).items()
            if _srednia_ocen(oceny) is not None
        }
        return {
            "srednie_wg_przedmiotow": srednie_przedmiotow,
            "semestr": data.get("semestr_biezacy"),
        }


class LibrusSredniaPrzedmiotuSensor(CoordinatorEntity, SensorEntity):
    """Czujnik ze srednia ocen dla konkretnego przedmiotu (do wykresu)."""

    def __init__(
        self,
        coordinator: LibrusDataUpdateCoordinator,
        subject: str,
        config_entry: ConfigEntry,
    ) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._subject = subject
        safe_name = subject.lower().replace(" ", "_").replace("/", "_")
        self._attr_has_entity_name = False
        self._attr_name = f"Srednia {subject}"
        self._attr_unique_id = f"{config_entry.entry_id}_srednia_{safe_name}"
        self._attr_icon = "mdi:chart-bar"
        self._attr_state_class = SensorStateClass.MEASUREMENT
        self._attr_native_unit_of_measurement = None

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> Optional[float]:
        oceny = (self.coordinator.data or {}).get("oceny_wg_przedmiotu", {}).get(self._subject, [])
        return _srednia_ocen(oceny)

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        oceny = (self.coordinator.data or {}).get("oceny_wg_przedmiotu", {}).get(self._subject, [])
        return {
            "przedmiot": self._subject,
            "lista_ocen": ", ".join(g["ocena"] for g in oceny),
            "liczba_ocen": len(oceny),
        }


def _terminarz_wzbogacony(coordinator: Any) -> List[Dict[str, Any]]:
    """Terminarz z koordynatora: tylko przyszle zdarzenia (wg czasu HA) z polami typ, dni_do itd."""
    surowy = (coordinator.data or {}).get("terminarz", [])
    return wzbogac_terminarz(surowy, dt_util.now().date())


class _TerminarzBaza(CoordinatorEntity, SensorEntity):
    """Wspolna baza: odswiezenie stanu o polnocy, zeby dni_do i lista byly aktualne."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_time_change(
                self.hass, lambda _now: self.async_write_ha_state(), hour=0, minute=0, second=5
            )
        )


class LibrusTerminarzSensor(_TerminarzBaza):
    """Czujnik z nadchodzacymi zdarzeniami z kalendarza Librusa (biezacy + nastepny miesiac)."""

    # Lista jest duza i nie ma wartosci historycznej (limit 16 KB atrybutow w rekorderze)
    _unrecorded_attributes = frozenset({"zdarzenia", "sprawdziany_7_dni"})

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator, config_entry)
        self._attr_name = "Terminarz"
        self._attr_unique_id = f"{config_entry.entry_id}_terminarz"
        self._attr_icon = "mdi:calendar-month"

    @property
    def native_value(self) -> int:
        return len(_terminarz_wzbogacony(self.coordinator))

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        terminarz = _terminarz_wzbogacony(self.coordinator)
        typy: Dict[str, int] = {}
        for z in terminarz:
            t = z.get("tytul", "")
            typy[t] = typy.get(t, 0) + 1
        return {
            "zdarzenia": terminarz,
            "liczba_zdarzen": len(terminarz),
            "typy": typy,
            **podsumowanie(terminarz),
            "zakres_do": terminarz[-1]["data"] if terminarz else None,
            "wersja_integracji": VERSION,
        }


class LibrusSprawdzianySensor(_TerminarzBaza):
    """Liczba sprawdzianow i kartkowek w ciagu 7 dni - do odznak i automatyzacji."""

    _unrecorded_attributes = frozenset({"lista"})

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        super().__init__(coordinator, config_entry)
        self._attr_name = "Sprawdziany"
        self._attr_unique_id = f"{config_entry.entry_id}_sprawdziany"
        self._attr_icon = "mdi:file-document-edit"

    def _podsumowanie(self) -> Dict[str, Any]:
        return podsumowanie(_terminarz_wzbogacony(self.coordinator))

    @property
    def native_value(self) -> int:
        return self._podsumowanie()["liczba_sprawdzianow_7_dni"]

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        p = self._podsumowanie()
        return {
            "najblizszy": p["najblizszy_sprawdzian"],
            "lista": p["sprawdziany_7_dni"],
        }


class LibrusZadaniaSensor(CoordinatorEntity, SensorEntity):
    """Czujnik z nadchodzacymi zadaniami i sprawdzianami (30 dni do przodu)."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Zadania"
        self._attr_unique_id = f"{config_entry.entry_id}_zadania"
        self._attr_icon = "mdi:calendar-check"

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> int:
        return len((self.coordinator.data or {}).get("zadania", []))

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        zadania = (self.coordinator.data or {}).get("zadania", [])
        kategorie: Dict[str, int] = {}
        for z in zadania:
            k = z.get("kategoria", "")
            kategorie[k] = kategorie.get(k, 0) + 1
        return {
            "zadania": zadania,
            "liczba_zadan": len(zadania),
            "kategorie": kategorie,
        }


class LibrusWiadomosciSensor(CoordinatorEntity, SensorEntity):
    """Czujnik z wiadomosciami (temat i nadawca; tresc tylko przez usluge pobierz_wiadomosc)."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Wiadomosci"
        self._attr_unique_id = f"{config_entry.entry_id}_wiadomosci"
        self._attr_icon = "mdi:message-text"

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> int:
        """Liczba nieprzeczytanych wiadomosci."""
        msgs = (self.coordinator.data or {}).get("wiadomosci", [])
        return sum(1 for m in msgs if m.get("unread", False))

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        msgs = (self.coordinator.data or {}).get("wiadomosci", [])[:10]
        return {
            "entry_id": self._config_entry.entry_id,
            "wiadomosci": [
                {
                    "id": m.get("href", ""),
                    "nadawca": m["author"],
                    "temat": m["title"],
                    "data": m["date"],
                    "nieprzeczytana": m.get("unread", False),
                    "jest_nowa": m.get("jest_nowa", False),
                    "ma_zalacznik": m.get("has_attachment", False),
                }
                for m in msgs
            ],
            "liczba_nieprzeczytanych": sum(1 for m in msgs if m.get("unread", False)),
            "sa_nowe_wiadomosci": any(m.get("jest_nowa", False) for m in msgs),
        }


# ----------------------------------------------------------------------------
# Plan lekcji, plan tygodnia i zadania do zrobienia
# ----------------------------------------------------------------------------


class _LibrusPlanSensor(CoordinatorEntity, SensorEntity):
    """Baza czujnikow planu: jawne entity_id sensor.librus_<slug>_<klucz> i odswiezanie w czasie."""

    _tick_co_minute = False

    def __init__(
        self,
        coordinator: LibrusDataUpdateCoordinator,
        config_entry: ConfigEntry,
        slug: str,
        imie: str,
        klucz: str,
        nazwa: str,
        ikona: str,
    ) -> None:
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = f"Librus {imie} - {nazwa}"
        self._attr_unique_id = f"{config_entry.entry_id}_{klucz}"
        self.entity_id = f"sensor.librus_{slug}_{klucz}"
        self._attr_icon = ikona

    @property
    def device_info(self) -> Dict[str, Any]:
        return _device_info(self.coordinator, self._config_entry)

    async def async_added_to_hass(self) -> None:
        """Przelicz stan o polnocy (albo co minute), bez nowego pobierania z API."""
        await super().async_added_to_hass()
        if self._tick_co_minute:
            odliczanie = async_track_time_change(self.hass, self._tick, second=0)
        else:
            odliczanie = async_track_time_change(self.hass, self._tick, hour=0, minute=0, second=5)
        self.async_on_remove(odliczanie)

    @callback
    def _tick(self, _now: datetime) -> None:
        self.async_write_ha_state()

    # pomocnicze
    def _plan_dni(self) -> Dict[str, List[Dict[str, Any]]]:
        return ((self.coordinator.data or {}).get("plan") or {}).get("dni", {})

    def _godziny(self) -> Dict[str, str]:
        return ((self.coordinator.data or {}).get("plan") or {}).get("godziny", {})

    def _iso_jutro(self, dzis: date) -> str:
        """Jutro; w piatek, sobote i niedziele najblizszy poniedzialek (takze gdy wolny)."""
        return dzien_jutrzejszy(dzis).isoformat()


class LibrusPlanDzisSensor(_LibrusPlanSensor):
    """Plan lekcji na dzisiaj."""

    _unrecorded_attributes = frozenset({"lekcje", "wydarzenia_dnia", "godziny"})

    def __init__(self, coordinator, config_entry, slug, imie) -> None:
        super().__init__(coordinator, config_entry, slug, imie, "plan_dzis", "Plan lekcji dziś", "mdi:calendar-today")

    def _dzien(self) -> Dict[str, Any]:
        return self.coordinator.pobierz_dzien(dt_util.now().date().isoformat())

    @property
    def native_value(self) -> str:
        return self._dzien()["zakres"]

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        return {**self._dzien(), "godziny": self._godziny()}


class LibrusPlanJutroSensor(_LibrusPlanSensor):
    """Plan lekcji na najblizszy dzien nauki (jutro; w piatek poniedzialek)."""

    _unrecorded_attributes = frozenset({"lekcje", "wydarzenia_dnia", "godziny"})

    def __init__(self, coordinator, config_entry, slug, imie) -> None:
        super().__init__(coordinator, config_entry, slug, imie, "plan_jutro", "Plan lekcji jutro", "mdi:calendar-arrow-right")

    def _dzien(self) -> Dict[str, Any]:
        return self.coordinator.pobierz_dzien(self._iso_jutro(dt_util.now().date()))

    @property
    def native_value(self) -> str:
        return self._dzien()["zakres"]

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        dzis = dt_util.now().date()
        dzien = self._dzien()
        return {
            **dzien,
            "godziny": self._godziny(),
            "czy_jutro": dzien["data"] == (dzis + timedelta(days=1)).isoformat(),
        }


class LibrusNastepnaLekcjaSensor(_LibrusPlanSensor):
    """Trwajaca albo najblizsza dzisiejsza lekcja (liczone na biezaco)."""

    _tick_co_minute = True

    def __init__(self, coordinator, config_entry, slug, imie) -> None:
        super().__init__(coordinator, config_entry, slug, imie, "nastepna_lekcja", "Następna lekcja", "mdi:clock-start")

    def _lekcja(self) -> tuple:
        """Zwroc (lekcja, trwa) albo (None, tekst stanu gdy brak lekcji)."""
        teraz = dt_util.now()
        dzien = self.coordinator.pobierz_dzien(teraz.date().isoformat())
        aktywne = [l for l in dzien["lekcje"] if not l.get("odwolana")]
        if not aktywne:
            return None, "Brak lekcji"
        godz = teraz.strftime("%H:%M")
        for l in aktywne:
            if l["do"] > godz:
                return l, l["od"] <= godz
        return None, "Koniec lekcji"

    @property
    def native_value(self) -> str:
        lekcja, trwa = self._lekcja()
        return lekcja["przedmiot"] if lekcja else trwa

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        lekcja, trwa = self._lekcja()
        if not lekcja:
            return {}
        return {
            "numer": lekcja["numer"],
            "od": lekcja["od"],
            "do": lekcja["do"],
            "sala": lekcja["sala"],
            "nauczyciel": lekcja["nauczyciel"],
            "sprawdzian": lekcja.get("sprawdzian", False),
            "zastepstwo": lekcja.get("zastepstwo", False),
            "trwa": trwa,
        }


class LibrusPlanTygodniaSensor(_LibrusPlanSensor):
    """Plan tygodnia: domyslnie najblizszy tydzien nauki (od piatku po lekcjach nastepny)."""

    _unrecorded_attributes = frozenset({"dni", "godziny"})

    def __init__(self, coordinator, config_entry, slug, imie) -> None:
        super().__init__(coordinator, config_entry, slug, imie, "plan_tygodnia", "Plan tygodnia", "mdi:calendar-week")

    def _tydzien(self) -> Dict[str, Any]:
        teraz = dt_util.now()
        dane = self.coordinator.data or {}
        poczatek = wybierz_tydzien(teraz, self._plan_dni())
        tydzien = zbuduj_tydzien(dane.get("plan_scalony", {}), self._godziny(), poczatek)
        tydzien["nieaktualne"] = self.coordinator._plan_blad or poczatek.isoformat() in (
            (dane.get("plan") or {}).get("braki", [])
        )
        return tydzien

    @property
    def native_value(self) -> str:
        t = self._tydzien()
        od, do = parse_iso(t["tydzien_od"]), parse_iso(t["tydzien_do"])
        return f"{od:%d.%m}–{do:%d.%m}"

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        return {
            **self._tydzien(),
            "entry_id": self._config_entry.entry_id,
            "tryb": "auto",
            "wersja_integracji": VERSION,
        }


class LibrusDoZrobieniaJutroSensor(_LibrusPlanSensor):
    """Zadania, sprawdziany i przedmioty do spakowania na najblizszy dzien nauki."""

    _unrecorded_attributes = frozenset({"zadania", "sprawdziany", "przedmioty_do_spakowania"})

    def __init__(self, coordinator, config_entry, slug, imie) -> None:
        super().__init__(coordinator, config_entry, slug, imie, "do_zrobienia_jutro", "Do zrobienia na jutro", "mdi:bag-personal")

    def _dane(self) -> Dict[str, Any]:
        iso = self._iso_jutro(dt_util.now().date())
        zadania = odswiez_pilnosc(
            (self.coordinator.data or {}).get("zadania_norm", []), dt_util.now().date()
        )
        dzien = self.coordinator.pobierz_dzien(iso)
        wynik = do_zrobienia(dzien, zadania, iso)
        wynik["dzien"] = dzien.get("dzien", "")
        return wynik

    @property
    def native_value(self) -> int:
        d = self._dane()
        return len(d["zadania"]) + len(d["sprawdziany"])

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        return self._dane()


class LibrusZadaniaOtwarteSensor(_LibrusPlanSensor):
    """Zadania domowe do zrobienia (od dzisiaj) z pilnoscia; zalegle osobno."""

    _unrecorded_attributes = frozenset({"zadania", "po_terminie"})

    def __init__(self, coordinator, config_entry, slug, imie) -> None:
        super().__init__(coordinator, config_entry, slug, imie, "zadania_otwarte", "Zadania otwarte", "mdi:clipboard-text-clock")

    def _dane(self) -> Dict[str, Any]:
        zadania = odswiez_pilnosc(
            (self.coordinator.data or {}).get("zadania_norm", []), dt_util.now().date()
        )
        return podsumuj_otwarte(zadania)

    @property
    def native_value(self) -> int:
        return len(self._dane()["zadania"])

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        return {
            **self._dane(),
            "aktualne": (self.coordinator.data or {}).get("zadania_aktualne", True),
        }


class LibrusFrekwencjaSensor(CoordinatorEntity, SensorEntity):
    """Czujnik procentowej frekwencji."""

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Frekwencja"
        self._attr_unique_id = f"{config_entry.entry_id}_frekwencja"
        self._attr_icon = "mdi:calendar-check-outline"
        self._attr_native_unit_of_measurement = "%"
        self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def device_info(self) -> Dict[str, Any]:
        """Informacje o urzadzeniu."""
        return _device_info(self.coordinator, self._config_entry)

    @property
    def native_value(self) -> Optional[float]:
        """Frekwencja calkowita w procentach."""
        procent = ((self.coordinator.data or {}).get("frekwencja") or {}).get("procent", {})
        return procent.get("calosc")

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Frekwencja w podziale na semestry."""
        procent = ((self.coordinator.data or {}).get("frekwencja") or {}).get("procent", {})
        return {
            "semestr_1": procent.get("semestr_1"),
            "semestr_2": procent.get("semestr_2"),
        }


class LibrusNieobecnosciSensor(CoordinatorEntity, SensorEntity):
    """Czujnik liczby nieobecnosci."""

    # Karta frekwencji potrzebuje calego roku (kalendarz, usprawiedliwienia), wiec lista jest dluga;
    # nie trafia do bazy recordera (limit 16 KB na atrybuty).
    MAX_LISTA = 200
    _unrecorded_attributes = frozenset({"lista", "spoznienia"})

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Nieobecności"
        self._attr_unique_id = f"{config_entry.entry_id}_nieobecnosci"
        self._attr_icon = "mdi:account-off-outline"

    @property
    def device_info(self) -> Dict[str, Any]:
        """Informacje o urzadzeniu."""
        return _device_info(self.coordinator, self._config_entry)

    def _nieobecnosci(self) -> List[Dict]:
        return ((self.coordinator.data or {}).get("frekwencja") or {}).get("nieobecnosci", [])

    def _spoznienia(self) -> List[Dict]:
        return ((self.coordinator.data or {}).get("frekwencja") or {}).get("spoznienia", [])

    @property
    def native_value(self) -> int:
        """Liczba nieobecnosci (usprawiedliwionych i nie)."""
        return len(self._nieobecnosci())

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Podzial wg usprawiedliwienia i lista ostatnich nieobecnosci."""
        lista = self._nieobecnosci()
        usprawiedliwione = sum(1 for w in lista if w["usprawiedliwiona"])
        data = self.coordinator.data or {}
        info = data.get("student_info")
        pelne = (getattr(info, "name", "") or "").strip()
        procent = (data.get("frekwencja") or {}).get("procent") or {}
        return {
            "usprawiedliwione": usprawiedliwione,
            "nieusprawiedliwione": len(lista) - usprawiedliwione,
            "lista": [
                {
                    "data": w["data"],
                    "przedmiot": w["przedmiot"],
                    "numer_lekcji": w["numer_lekcji"],
                    "typ": w["typ"],
                    "usprawiedliwiona": w["usprawiedliwiona"],
                    "nauczyciel": w["nauczyciel"],
                    "temat": w.get("temat", ""),
                    "semestr": w.get("semestr"),
                }
                for w in lista[: self.MAX_LISTA]
            ],
            "spoznienia": [
                {
                    "data": w["data"],
                    "przedmiot": w["przedmiot"],
                    "numer_lekcji": w["numer_lekcji"],
                    "nauczyciel": w["nauczyciel"],
                    "temat": w.get("temat", ""),
                    "semestr": w.get("semestr"),
                }
                for w in self._spoznienia()[: self.MAX_LISTA]
            ],
            "frekwencja": {
                "semestr_1": procent.get("semestr_1"),
                "semestr_2": procent.get("semestr_2"),
                "calosc": procent.get("calosc"),
            },
            "imie": pelne.split()[0] if pelne else "",
            "wersja_integracji": VERSION,
        }


class LibrusOgloszeniaSensor(CoordinatorEntity, SensorEntity):
    """Czujnik archiwum ogloszen szkolnych (pelna tresc: usluga pobierz_ogloszenia)."""

    def __init__(
        self,
        coordinator: LibrusDataUpdateCoordinator,
        config_entry: ConfigEntry,
        slug: str,
        imie: str,
    ) -> None:
        """Inicjalizacja; jawne entity_id jak w sensorach planu (karta szuka po slugu)."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = f"Librus {imie} - Ogłoszenia"
        self._attr_unique_id = f"{config_entry.entry_id}_ogloszenia"
        self.entity_id = f"sensor.librus_{slug}_ogloszenia"
        self._attr_icon = "mdi:bullhorn-outline"

    @property
    def device_info(self) -> Dict[str, Any]:
        """Informacje o urzadzeniu."""
        return _device_info(self.coordinator, self._config_entry)

    def _stan(self) -> Dict[str, Any]:
        return (self.coordinator.data or {}).get("ogloszenia") or {}

    @property
    def native_value(self) -> int:
        """Liczba ogloszen w archiwum (takze usunietych z Librusa)."""
        return self._stan().get("liczba", 0)

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Liczniki i kilka najnowszych ogloszen; tresci nie trafiaja do recordera."""
        stan = self._stan()
        return {
            "entry_id": self._config_entry.entry_id,
            **{k: v for k, v in stan.items() if k != "liczba"},
        }


class LibrusUwagiSensor(CoordinatorEntity, SensorEntity):
    """Czujnik uwag i pochwal nauczycieli."""

    MAX_LISTA = 30

    def __init__(self, coordinator: LibrusDataUpdateCoordinator, config_entry: ConfigEntry) -> None:
        """Inicjalizacja."""
        super().__init__(coordinator)
        self._config_entry = config_entry
        self._attr_has_entity_name = False
        self._attr_name = "Uwagi nauczycieli"
        self._attr_unique_id = f"{config_entry.entry_id}_uwagi"
        self._attr_icon = "mdi:comment-text-outline"

    @property
    def device_info(self) -> Dict[str, Any]:
        """Informacje o urzadzeniu."""
        return _device_info(self.coordinator, self._config_entry)

    def _uwagi(self) -> List[Dict]:
        return (self.coordinator.data or {}).get("uwagi", [])

    @property
    def native_value(self) -> int:
        """Liczba wszystkich wpisow (uwagi i pochwaly)."""
        return len(self._uwagi())

    @property
    def extra_state_attributes(self) -> Dict[str, Any]:
        """Liczniki pochwal i uwag oraz lista wpisow (najnowsze pierwsze)."""
        lista = sorted(self._uwagi(), key=lambda u: u["data"], reverse=True)
        return {
            **podsumowanie_uwag(lista),
            "lista": [
                {k: u[k] for k in ("data", "typ", "nauczyciel", "kategoria", "tresc")}
                for u in lista[: self.MAX_LISTA]
            ],
        }
