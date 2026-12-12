"""The Librus APIX integration."""

import asyncio
import logging
import time
import traceback
from datetime import date, datetime, timedelta
from typing import Dict, Any, Optional

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import (
    ConfigEntryError,
    ConfigEntryNotReady,
    ServiceValidationError,
)
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from bs4 import BeautifulSoup
from requests.cookies import RequestsCookieJar
from librus_apix.client import Client, new_client
from librus_apix.exceptions import AuthorizationError, ParseError, TokenError
from librus_apix.helpers import no_access_check

from .bramka import BladBramki, BladCaptcha, BladLogowania, Bramka
from .const import (
    BLOKADA_LOGOWANIA_S,
    CONF_CIASTECZKA,
    CONF_DZIECKO,
    CONF_TYP,
    CONF_ZALOGOWANO,
    DOMAIN,
    MODUL_NIEDOSTEPNY,
    SCAN_INTERVAL,
    SZCZEGOLY_TERMINARZA_LIMIT,
    SZCZEGOLY_TERMINARZA_TTL_S,
    TYP_PRZEDSZKOLE,
    ZADANIA_NAPRZOD_DNI,
    ZADANIA_WSTECZ_DNI,
)
from .karta import async_register_frontend
from .moduly import HREF_OCENY, modul_w_menu
from .oceny import komentarz_z_opisu, liczy_sie, poprawy_z_opisu, waga_oceny
from .plan import normalizuj_tydzien, poniedzialek
from .przedszkole import PrzedszkoleClient

_LOGGER = logging.getLogger(__name__)


def _current_semester() -> int:
    """Zwroc numer biezacego semestru (1 lub 2) wg polskiego roku szkolnego.

    Semestr 1: wrzesien (9) - styczen (1)
    Semestr 2: luty (2) - czerwiec (6)
    Lipiec-sierpien to wakacje - zwracamy 2 (ostatni semestr roku).
    """
    m = date.today().month
    return 1 if m >= 9 else 2

PLATFORMS = ["sensor"]

KOMUNIKAT_BRAK_DOSTEPU = (
    "Librus przyjal login i haslo, ale Synergia nie wpuscila sesji (\"Brak dostepu\"). "
    "Zaloguj sie raz na synergia.librus.pl tym samym loginem, zaakceptuj wszystkie komunikaty "
    "(regulamin, zmiana hasla) i sprawdz, czy konto nie ma wlaczonego 2FA - "
    "librus-apix nie obsluguje logowania dwuetapowego."
)


class BrakDostepuSynergii(Exception):
    """Login i haslo przyjete, ale strony Synergii odpowiadaja 'Brak dostepu'.

    librus-apix uznaje logowanie za udane, gdy ma ciasteczka DZIENNIKSID/SDZIENNIKSID, a te
    dostajemy jeszcze przed wyslaniem hasla - wiec 2FA czy niezaakceptowany regulamin
    przechodza przez get_token bez bledu i wychodza dopiero na pierwszej stronie.
    """


def zaloguj(username: str, password: str):
    """Zaloguj i sprawdz, czy Synergia faktycznie wpuszcza sesje (blokujace, do executora).

    Zwraca (client, token). Rzuca AuthorizationError (zly login/haslo), MaintananceError,
    BrakDostepuSynergii albo bledy sieciowe.
    """
    client = new_client()
    # librus-apix 1.6 ma jeden slownik ciasteczek wspolny dla wszystkich klientow - przy dwoch
    # kontach w jednym HA mieszalby sesje
    client.cookies = RequestsCookieJar()
    token = client.get_token(username, password)
    resp = client.get(client.INFO_URL)
    if "/loguj" in str(getattr(resp, "url", "") or ""):
        raise BrakDostepuSynergii(KOMUNIKAT_BRAK_DOSTEPU)
    try:
        no_access_check(BeautifulSoup(resp.text or "", "lxml"))
    except TokenError as ex:
        raise BrakDostepuSynergii(KOMUNIKAT_BRAK_DOSTEPU) from ex
    return client, token


CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_USERNAME): cv.string,
                vol.Required(CONF_PASSWORD): cv.string,
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


class LibrusApiClient:
    """Class to interface with the Librus API."""

    def __init__(self, username: str, password: str):
        """Initialize the client."""
        self.username = username
        self.password = password
        self._client: Client = None
        self._token = None
        self._auth_lock = asyncio.Lock()
        self._blokada_do = 0.0  # time.monotonic(), do kiedy nie probujemy logowac sie ponownie
        # Szczegoly wpisow terminarza (href -> (czas pobrania, slownik)); jedno zapytanie HTTP na wpis
        self._szczegoly_terminarza: Dict[str, Any] = {}

    def _reset_auth(self) -> None:
        """Reset authentication state to force re-authentication on next call."""
        self._client = None
        self._token = None

    async def async_zaloguj(self) -> None:
        """Zaloguj ze sprawdzeniem dostepu; bledy (BrakDostepuSynergii, AuthorizationError...) leca dalej."""
        async with self._auth_lock:
            try:
                loop = asyncio.get_running_loop()
                self._client, self._token = await loop.run_in_executor(
                    None, zaloguj, self.username, self.password
                )
            except Exception:
                self._reset_auth()
                raise
            self._blokada_do = 0.0
            _LOGGER.debug("Authentication successful for %s", self.username)

    async def async_authenticate(self):
        """Authenticate with Librus API; False przy bledzie.

        Po bledzie, ktorego ponawianie nic nie da (zly login/haslo, brak dostepu do Synergii),
        kolejne wywolania przez BLOKADA_LOGOWANIA_S od razu zwracaja False - inaczej kazda
        metoda pobierajaca w jednym cyklu logowalaby sie od nowa (kilkanascie logowan).
        """
        if time.monotonic() < self._blokada_do:
            _LOGGER.debug("Logowanie wstrzymane po poprzednim bledzie")
            return False
        try:
            await self.async_zaloguj()
            return True
        except (BrakDostepuSynergii, AuthorizationError) as ex:
            _LOGGER.error("Authentication failed: %s", ex)
            self._blokada_do = time.monotonic() + BLOKADA_LOGOWANIA_S
            return False
        except Exception as ex:
            _LOGGER.error("Authentication failed: %s\n%s", ex, traceback.format_exc())
            return False

    def _modul_ocen_w_menu(self) -> Optional[bool]:
        """Sprawdz menu strony glownej Synergii w biezacej sesji (blokujace, do executora)."""
        resp = self._client.get(self._client.INDEX_URL)
        return modul_w_menu(resp.text or "", HREF_OCENY, str(getattr(resp, "url", "") or ""))

    async def _async_brak_modulu_ocen(self) -> bool:
        """True tylko, gdy menu Synergii na pewno nie ma modulu ocen (np. konto przedszkolne).

        Wolane wylacznie po nieudanym pobraniu ocen. Kazda watpliwosc (blad, brak menu) daje False,
        a wtedy obowiazuje dotychczasowa obsluga bledu.
        """
        if not self._client:
            return False
        try:
            loop = asyncio.get_running_loop()
            wynik = await loop.run_in_executor(None, self._modul_ocen_w_menu)
        except Exception as ex:  # noqa: BLE001 - detektor nigdy nie moze psuc pobierania
            _LOGGER.debug("Nie udalo sie sprawdzic menu Synergii: %s", ex)
            return False
        if wynik is False:
            _LOGGER.info(
                "Konto nie ma modulu ocen w Synergii (np. przedszkole) - oceny pominiete w tym cyklu"
            )
        return wynik is False

    async def async_get_grades(self):
        """Get grades from Librus.

        Zwraca liste ocen, None przy bledzie albo MODUL_NIEDOSTEPNY, gdy konto nie ma modulu ocen.
        """
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None
                client = self._client

                from librus_apix.grades import get_grades

                loop = asyncio.get_running_loop()
                numeric_grades, average_grades, descriptive_grades = await loop.run_in_executor(
                    None, get_grades, client, "all"
                )

                current_sem = _current_semester()
                _LOGGER.debug("Filtrowanie ocen dla semestru %d", current_sem)

                # Process all grades
                all_grades = []

                # Process numeric grades (only current semester)
                for subject_grades in numeric_grades:
                    for subject, grades_list in subject_grades.items():
                        for grade in grades_list:
                            if grade.semester != current_sem:
                                continue
                            all_grades.append({
                                'subject': subject,
                                'grade': grade.grade,
                                'date': grade.date,
                                'category': grade.category,
                                'teacher': getattr(grade, 'teacher', ''),
                                'semester': grade.semester,
                                'weight': waga_oceny(getattr(grade, 'weight', None)),
                                'counts': liczy_sie(getattr(grade, 'counts', None)),
                                'comment': komentarz_z_opisu(getattr(grade, 'desc', '')),
                                'improves': poprawy_z_opisu(getattr(grade, 'desc', '')),
                                'type': 'numeric'
                            })

                # Process descriptive grades (only current semester, many are actually numeric)
                for subject_grades in descriptive_grades:
                    for subject, grades_list in subject_grades.items():
                        for desc_grade in grades_list:
                            if desc_grade.semester != current_sem:
                                continue
                            grade_val = desc_grade.grade.strip()
                            if grade_val and (grade_val.replace('+', '').replace('-', '').isdigit() or
                                            grade_val in ['1', '2', '3', '4', '5', '6', '1+', '1-', '2+', '2-',
                                                         '3+', '3-', '4+', '4-', '5+', '5-', '6+', '6-']):
                                all_grades.append({
                                    'subject': subject,
                                    'grade': desc_grade.grade,
                                    'date': desc_grade.date,
                                    'category': getattr(desc_grade, 'desc', '').split('\n')[0] if hasattr(desc_grade, 'desc') else '',
                                    'teacher': getattr(desc_grade, 'teacher', ''),
                                    'semester': desc_grade.semester,
                                    'weight': None,
                                    'counts': None,
                                    'comment': komentarz_z_opisu(getattr(desc_grade, 'desc', '')),
                                    'improves': poprawy_z_opisu(getattr(desc_grade, 'desc', '')),
                                    'type': 'descriptive'
                                })

                return all_grades

            except TokenError as ex:
                if await self._async_brak_modulu_ocen():
                    return MODUL_NIEDOSTEPNY
                _LOGGER.warning(
                    "Token expired fetching grades (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get grades after re-authentication.")
                    return None
            except Exception as ex:
                if await self._async_brak_modulu_ocen():
                    return MODUL_NIEDOSTEPNY
                _LOGGER.error(
                    "Failed to get grades (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    async def async_get_messages(self, count: int = 10):
        """Get latest messages from Librus (subject and sender only, no content fetch to avoid marking as read)."""
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None
                client = self._client

                from librus_apix.messages import get_received

                loop = asyncio.get_running_loop()
                messages = await loop.run_in_executor(None, get_received, client, 0)
                messages = messages[:count] if messages else []

                result = [
                    {
                        "author": msg.author,
                        "title": msg.title,
                        "date": msg.date,
                        "href": msg.href,
                        "unread": msg.unread,
                        "has_attachment": msg.has_attachment,
                    }
                    for msg in messages
                ]

                return result

            except TokenError as ex:
                _LOGGER.warning(
                    "Token expired fetching messages (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get messages after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get messages (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    async def async_get_message(self, href: str) -> Optional[str]:
        """Tresc jednej wiadomosci. UWAGA: Librus oznacza ja wtedy jako przeczytana."""
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.messages import message_content

                loop = asyncio.get_running_loop()
                dane = await loop.run_in_executor(None, message_content, self._client, href)
                return dane.content.strip()

            except TokenError:
                self._reset_auth()
            except Exception as ex:
                # bez tracebacku z trescia strony - moze zawierac wiadomosc
                _LOGGER.error("Failed to get message content: %s", type(ex).__name__)
                return None
        return None

    async def async_get_homework(self, od: Optional[date] = None, do: Optional[date] = None):
        """Get homework assignments from Librus (default: 7 days back to 30 days ahead)."""
        today = dt_util.now().date()
        od = od or today - timedelta(days=ZADANIA_WSTECZ_DNI)
        do = do or today + timedelta(days=ZADANIA_NAPRZOD_DNI)
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.homework import get_homework

                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(
                    None,
                    get_homework,
                    self._client,
                    od.strftime("%Y-%m-%d"),
                    do.strftime("%Y-%m-%d"),
                )

            except TokenError:
                _LOGGER.warning(
                    "Token expired fetching homework (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get homework after re-authentication.")
                    return None
            except ParseError as ex:
                # Biblioteka nie odroznia pustej tabeli od zmiany HTML - koordynator zachowa
                # poprzednie dane, a po 24 h zalozy brak zadan
                _LOGGER.debug("Homework ParseError: %s", ex)
                return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get homework (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    async def async_get_homework_detail(self, href: str):
        """Get homework details (label -> value) or None on failure."""
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.homework import homework_detail

                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(
                    None, homework_detail, self._client, href
                )

            except TokenError:
                self._reset_auth()
                if attempt == 1:
                    return None
            except Exception as ex:
                _LOGGER.debug("Failed to get homework detail %s: %s", href, ex)
                return None

    @staticmethod
    def _fetch_attendance(client):
        """Pobierz nieobecnosci i procent frekwencji (blokujace, do executora)."""
        from librus_apix.attendance import get_attendance, get_attendance_frequency

        semestry = get_attendance(client)
        sem1, sem2, calosc = get_attendance_frequency(client)
        # Pozycja na liscie = numer semestru (biblioteka sama porzadkuje kolejnosc)
        wpisy = [(nr, wpis) for nr, semestr in enumerate(semestry, 1) for wpis in semestr]
        return wpisy, {
            "semestr_1": round(sem1 * 100, 2),
            "semestr_2": round(sem2 * 100, 2),
            "calosc": round(calosc * 100, 2),
        }

    async def async_get_attendance(self):
        """Get attendance records (all semesters) and attendance frequency."""
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                loop = asyncio.get_running_loop()
                wpisy, frekwencja = await loop.run_in_executor(
                    None, self._fetch_attendance, self._client
                )
                return {
                    "wpisy": [
                        {
                            "symbol": w.symbol.strip().lower(),
                            "typ": w.type,
                            "data": w.date,
                            "numer_lekcji": w.period,
                            "przedmiot": w.subject,
                            "nauczyciel": w.teacher,
                            "temat": w.topic,
                            "semestr": nr,
                            "href": w.href,
                        }
                        for nr, w in wpisy
                    ],
                    "frekwencja": frekwencja,
                }

            except TokenError:
                _LOGGER.warning(
                    "Token expired fetching attendance (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get attendance after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get attendance (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    @staticmethod
    def _fetch_uwagi(client):
        """Pobierz i sparsuj strone uwag (blokujace, do executora)."""
        from .uwagi import BrakDostepu, NieznanyUklad, parsuj_uwagi

        resp = client.get(client.BASE_URL + "/uwagi")
        try:
            return parsuj_uwagi(resp.text)
        except BrakDostepu as ex:
            raise TokenError("Malformed or expired token.") from ex
        except NieznanyUklad as ex:
            raise ParseError(str(ex)) from ex

    async def async_get_uwagi(self):
        """Get teacher remarks (praise and notes) or None on failure."""
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(None, self._fetch_uwagi, self._client)

            except (TokenError, ParseError) as ex:
                # Wygasla sesja czesto konczy sie ekranem logowania (brak tabeli) - ponow logowanie raz
                _LOGGER.warning(
                    "Remarks unavailable (attempt %d/2): %s, re-authenticating...",
                    attempt + 1, ex,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get remarks after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get remarks (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    @staticmethod
    def _fetch_ogloszenia(client):
        """Pobierz i sparsuj strone ogloszen (blokujace, do executora)."""
        from .ogloszenia import BrakDostepu, NieznanyUklad, parsuj_ogloszenia

        resp = client.get(client.BASE_URL + "/ogloszenia")
        try:
            return parsuj_ogloszenia(resp.text)
        except BrakDostepu as ex:
            raise TokenError("Malformed or expired token.") from ex
        except NieznanyUklad as ex:
            raise ParseError(str(ex)) from ex

    async def async_get_ogloszenia(self):
        """Get school announcements or None on failure."""
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(None, self._fetch_ogloszenia, self._client)

            except (TokenError, ParseError) as ex:
                _LOGGER.warning(
                    "Announcements unavailable (attempt %d/2): %s, re-authenticating...",
                    attempt + 1, ex,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get announcements after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get announcements (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    def _dolacz_szczegoly(self, events, schedule_detail, today: date) -> None:
        """Dolacz do przyszlych wpisow pelne szczegoly (m.in. pelny opis) z podstrony wpisu.

        Wynik jest w pamieci przez SZCZEGOLY_TERMINARZA_TTL_S; w jednym cyklu pobieramy
        najwyzej SZCZEGOLY_TERMINARZA_LIMIT nowych wpisow, reszta w nastepnych. Blad
        pojedynczego wpisu nie psuje terminarza - zostaja dane z listy.
        """
        teraz = time.monotonic()
        pobrane = 0
        dzis = today.isoformat()
        for ev in events:
            href = ev.get("href")
            if not href or ev["data"] < dzis or "/" not in href:
                continue
            wpis = self._szczegoly_terminarza.get(href)
            if wpis is None or teraz - wpis[0] > SZCZEGOLY_TERMINARZA_TTL_S:
                if pobrane >= SZCZEGOLY_TERMINARZA_LIMIT:
                    continue
                pobrane += 1
                prefix, suffix = href.split("/", 1)
                try:
                    szczegoly = schedule_detail(self._client, prefix, suffix)
                except TokenError:
                    raise
                except Exception as ex:  # noqa: BLE001 - zla strona wpisu nie moze zablokowac terminarza
                    _LOGGER.debug("Nie pobrano szczegolow wpisu %s: %s", href, ex)
                    if wpis is None:
                        continue
                    szczegoly = wpis[1]
                wpis = self._szczegoly_terminarza[href] = (teraz, szczegoly)
            if wpis[1]:
                ev["szczegoly"] = {**(ev["szczegoly"] if isinstance(ev["szczegoly"], dict) else {}), **wpis[1]}

    async def async_get_schedule(self, od: Optional[date] = None, do: Optional[date] = None):
        """Get calendar events from Librus.

        Domyslnie: od poniedzialku biezacego tygodnia do konca nastepnego miesiaca.
        Miesiac bez zdarzen (ParseError z biblioteki) traktujemy jako pusty.
        """
        today = dt_util.now().date()
        od = od or poniedzialek(today)
        if do is None:
            nast = (today.replace(day=1) + timedelta(days=32)).replace(day=1)
            do = (nast.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)

        miesiace = []
        cur = od.replace(day=1)
        while cur <= do:
            miesiace.append((cur.year, cur.month))
            cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)

        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.schedule import get_schedule, schedule_detail
                from librus_apix.exceptions import ParseError

                loop = asyncio.get_running_loop()

                def _fetch_months():
                    events = []
                    for year, month in miesiace:
                        try:
                            monthly = get_schedule(self._client, str(month).zfill(2), str(year))
                        except ParseError:
                            continue
                        for day_num, day_events in monthly.items():
                            event_date = date(year, month, int(day_num))
                            if event_date < od or event_date > do:
                                continue
                            for ev in day_events:
                                events.append({
                                    "data": event_date.strftime("%Y-%m-%d"),
                                    "tydzien": event_date.strftime("%A"),
                                    "tytul": ev.title,
                                    "przedmiot": ev.subject,
                                    "godzina": ev.hour,
                                    "numer_lekcji": ev.number,
                                    "szczegoly": ev.data,
                                    "href": ev.href,
                                })
                    self._dolacz_szczegoly(events, schedule_detail, today)
                    return sorted(events, key=lambda e: e["data"])

                return await loop.run_in_executor(None, _fetch_months)

            except TokenError:
                _LOGGER.warning(
                    "Token expired fetching schedule (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get schedule after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get schedule (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    async def async_get_timetable(self, start: Optional[date] = None, weeks: int = 2):
        """Get the lesson plan for `weeks` weeks from the Monday of `start`'s week.

        Zwraca {"dni": {iso: [lekcje]}, "godziny": {...}, "braki": [poniedzialki]} albo None,
        gdy nie udalo sie pobrac zadnego tygodnia. Tydzien bez planu (ParseError, np. ferie)
        to puste dni, a nie blad.
        """
        start = poniedzialek(start or dt_util.now().date())
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.timetable import get_timetable
                from librus_apix.exceptions import ParseError

                loop = asyncio.get_running_loop()

                def _fetch_weeks():
                    dni, godziny, braki = {}, {}, []
                    for i in range(weeks):
                        monday = start + timedelta(weeks=i)
                        try:
                            tydzien = get_timetable(
                                self._client, datetime(monday.year, monday.month, monday.day)
                            )
                            znormalizowany = normalizuj_tydzien(tydzien)
                            dni.update(znormalizowany["dni"])
                            godziny.update(znormalizowany["godziny"])
                        except ParseError:
                            for d in range(7):
                                dni.setdefault((monday + timedelta(days=d)).isoformat(), [])
                        except TokenError:
                            raise
                        except Exception as ex:
                            _LOGGER.warning("Nie udalo sie pobrac planu tygodnia %s: %s", monday, ex)
                            braki.append(monday.isoformat())
                    return {"dni": dni, "godziny": godziny, "braki": braki}

                wynik = await loop.run_in_executor(None, _fetch_weeks)
                if len(wynik["braki"]) >= weeks:
                    return None
                return wynik

            except TokenError:
                _LOGGER.warning(
                    "Token expired fetching timetable (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get timetable after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get timetable (attempt %d/2): %s\n%s",
                    attempt + 1, ex, traceback.format_exc(),
                )
                self._reset_auth()
                if attempt == 1:
                    return None

    async def async_get_student_information(self):
        """Get student information from Librus."""
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return None

            from librus_apix.student_information import get_student_information

            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, get_student_information, self._client)

        except Exception as ex:
            _LOGGER.error(
                "Failed to get student information: %s\n%s", ex, traceback.format_exc()
            )
            self._reset_auth()
            return None


SERVICE_POBIERZ_TYDZIEN = "pobierz_tydzien"
POBIERZ_TYDZIEN_SCHEMA = vol.Schema(
    {
        vol.Required("entry_id"): cv.string,
        vol.Optional("poniedzialek"): cv.date,
    }
)


SERVICE_POBIERZ_OGLOSZENIA = "pobierz_ogloszenia"
POBIERZ_OGLOSZENIA_SCHEMA = vol.Schema({vol.Required("entry_id"): cv.string})


SERVICE_POBIERZ_WIADOMOSC = "pobierz_wiadomosc"
POBIERZ_WIADOMOSC_SCHEMA = vol.Schema(
    {vol.Required("entry_id"): cv.string, vol.Required("id"): cv.string}
)


async def _async_register_services(hass: HomeAssistant) -> None:
    """Zarejestruj uslugi zwracajace dane (raz dla calego HA)."""

    def _koordynator(call: ServiceCall):
        dane = hass.data.get(DOMAIN, {}).get(call.data["entry_id"])
        coordinator = dane.get("coordinator") if isinstance(dane, dict) else None
        if coordinator is None:
            raise ServiceValidationError(
                f"Nieznany wpis Librus: {call.data['entry_id']}"
            )
        return coordinator

    async def _handle_pobierz_tydzien(call: ServiceCall) -> ServiceResponse:
        return await _koordynator(call).async_pobierz_tydzien(call.data.get("poniedzialek"))

    async def _handle_pobierz_ogloszenia(call: ServiceCall) -> ServiceResponse:
        return _koordynator(call).pobierz_ogloszenia()

    async def _handle_pobierz_wiadomosc(call: ServiceCall) -> ServiceResponse:
        return await _koordynator(call).async_pobierz_wiadomosc(call.data["id"])

    if not hass.services.has_service(DOMAIN, SERVICE_POBIERZ_WIADOMOSC):
        hass.services.async_register(
            DOMAIN,
            SERVICE_POBIERZ_WIADOMOSC,
            _handle_pobierz_wiadomosc,
            schema=POBIERZ_WIADOMOSC_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_POBIERZ_TYDZIEN):
        hass.services.async_register(
            DOMAIN,
            SERVICE_POBIERZ_TYDZIEN,
            _handle_pobierz_tydzien,
            schema=POBIERZ_TYDZIEN_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )
    if not hass.services.has_service(DOMAIN, SERVICE_POBIERZ_OGLOSZENIA):
        hass.services.async_register(
            DOMAIN,
            SERVICE_POBIERZ_OGLOSZENIA,
            _handle_pobierz_ogloszenia,
            schema=POBIERZ_OGLOSZENIA_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )


async def async_setup(hass: HomeAssistant, config: Dict[str, Any]) -> bool:
    """Set up the Librus APIX component."""
    hass.data.setdefault(DOMAIN, {})

    # Karta frontendowa i usluga nie moga blokowac reszty integracji
    try:
        await async_register_frontend(hass)
    except Exception:  # noqa: BLE001
        _LOGGER.warning(
            "Nie udalo sie zarejestrowac karty librus-card; dodaj zasob recznie (patrz README): %s",
            traceback.format_exc(),
        )
    await _async_register_services(hass)

    if DOMAIN in config:
        username = config[DOMAIN][CONF_USERNAME]
        password = config[DOMAIN][CONF_PASSWORD]

        client = LibrusApiClient(username, password)
        hass.data[DOMAIN]["client"] = client

        # Test authentication
        if not await client.async_authenticate():
            _LOGGER.error("Failed to authenticate")
            return False

    return True


def _nowa_bramka(hass: HomeAssistant, dane: Dict[str, Any], na_zmiane=None) -> Bramka:
    """Bramka nowego panelu z wlasna sesja HTTP (ciasteczka nie moga sie mieszac miedzy kontami)."""
    return Bramka(
        async_create_clientsession(hass),
        dane[CONF_USERNAME],
        dane[CONF_PASSWORD],
        ciasteczka=dane.get(CONF_CIASTECZKA),
        zalogowano=dane.get(CONF_ZALOGOWANO, 0.0),
        na_zmiane=na_zmiane,
    )


async def sprawdz_przedszkole(
    hass: HomeAssistant, username: str, password: str
) -> Optional[Dict[str, Any]]:
    """Dla konta odrzuconego przez klasyczna Synergie: dane wpisu przedszkolnego albo None.

    Rzuca BladBramki, gdy nie dalo sie tego sprawdzic (siec, przerwa techniczna).
    """
    dane = {CONF_USERNAME: username, CONF_PASSWORD: password}
    klient = PrzedszkoleClient(_nowa_bramka(hass, dane))
    try:
        if not await klient.async_czy_przedszkole():
            return None
        nowe = {
            CONF_TYP: TYP_PRZEDSZKOLE,
            CONF_CIASTECZKA: klient.bramka.ciasteczka(),
            CONF_ZALOGOWANO: time.time(),
        }
        if klient.dziecko:
            nowe[CONF_DZIECKO] = klient.dziecko
        return {**dane, **nowe}
    except BladCaptcha:
        raise  # uzytkownik musi wiedziec o captcha, a nie dostac "Brak dostepu"
    except BladLogowania as ex:
        _LOGGER.debug("Nowy panel tez odrzucil logowanie: %s", ex)
        return None
    finally:
        await klient.async_close()


def _klient_przedszkola(hass: HomeAssistant, entry: ConfigEntry) -> PrzedszkoleClient:
    """Klient z zapisem ciasteczek i identyfikatora dziecka do wpisu (przetrwaja restart HA)."""

    def _zapisz(zmiany: Dict[str, Any]) -> None:
        if any(entry.data.get(k) != v for k, v in zmiany.items()):
            hass.config_entries.async_update_entry(entry, data={**entry.data, **zmiany})

    bramka = _nowa_bramka(
        hass,
        entry.data,
        na_zmiane=lambda c, kiedy: _zapisz({CONF_CIASTECZKA: c, CONF_ZALOGOWANO: kiedy}),
    )
    return PrzedszkoleClient(
        bramka,
        dziecko=entry.data.get(CONF_DZIECKO),
        na_dziecko=lambda lid: _zapisz({CONF_DZIECKO: lid}),
    )


async def _async_klient_szkolny_dla_przedszkola(
    hass: HomeAssistant, entry: ConfigEntry
) -> Optional[LibrusApiClient]:
    """Wpis przedszkolny, ktory dziala na klasycznej Synergii z ocenami, wraca na sciezke szkolna.

    Dziecko poszlo do szkoly z tym samym loginem albo wpis zostal blednie rozpoznany. Wymagany
    jest dowod (menu z modulem ocen) - sama udana odpowiedz strony to za malo.
    """
    client = LibrusApiClient(entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    try:
        await client.async_zaloguj()
        loop = asyncio.get_running_loop()
        if await loop.run_in_executor(None, client._modul_ocen_w_menu) is not True:
            return None
    except Exception as ex:  # noqa: BLE001 - zwykle "Brak dostepu": to nadal przedszkole
        _LOGGER.debug("Klasyczna Synergia niedostepna dla wpisu przedszkolnego: %s", ex)
        return None
    klucze = (CONF_TYP, CONF_DZIECKO, CONF_CIASTECZKA, CONF_ZALOGOWANO)
    hass.config_entries.async_update_entry(
        entry, data={k: v for k, v in entry.data.items() if k not in klucze}
    )
    _LOGGER.info("Konto ma klasyczna Synergie z ocenami - wpis obslugiwany jako szkolny")
    return client


async def _async_klient_wpisu(hass: HomeAssistant, entry: ConfigEntry):
    """Zalogowany klient wlasciwy dla typu konta. Rzuca ConfigEntryError / ConfigEntryNotReady."""
    if entry.data.get(CONF_TYP) == TYP_PRZEDSZKOLE:
        szkolny = await _async_klient_szkolny_dla_przedszkola(hass, entry)
        if szkolny is not None:
            return szkolny
    else:
        client = LibrusApiClient(entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
        try:
            await client.async_zaloguj()
            return client
        except BrakDostepuSynergii as ex:
            # Wpis dodany przed obsluga przedszkola - sprawdz raz, czy to takie konto
            try:
                dane = await sprawdz_przedszkole(
                    hass, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD]
                )
            except Exception as blad:  # noqa: BLE001
                # Bez ponawiania: konto szkolne z 2FA czy regulaminem logowaloby sie w kolko
                _LOGGER.warning(
                    "Nie udalo sie sprawdzic, czy to konto przedszkolne (%s) - "
                    "przeladuj integracje, zeby sprobowac ponownie", blad,
                )
                # Przy captcha pokazujemy prawdziwa przyczyne, a nie "Brak dostepu"
                powod = blad if isinstance(blad, BladCaptcha) else ex
                raise ConfigEntryError(str(powod)) from powod
            if dane is None:
                raise ConfigEntryError(str(ex)) from ex
            hass.config_entries.async_update_entry(entry, data={**entry.data, **dane})
        except AuthorizationError as ex:
            raise ConfigEntryError(f"Librus odrzucil logowanie: {ex}") from ex
        except Exception as ex:  # noqa: BLE001 - przerwa techniczna, siec: HA sprobuje ponownie
            raise ConfigEntryNotReady(f"Nie udalo sie polaczyc z Librusem: {ex}") from ex

    klient = _klient_przedszkola(hass, entry)
    try:
        await klient.async_zaloguj()
    except BladLogowania as ex:
        await klient.async_close()
        raise ConfigEntryError(f"Librus odrzucil logowanie: {ex}") from ex
    except BladBramki as ex:
        await klient.async_close()
        raise ConfigEntryNotReady(f"Nie udalo sie polaczyc z Librusem: {ex}") from ex
    return klient


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Librus APIX from a config entry."""
    client = await _async_klient_wpisu(hass, entry)

    # Pierwsze pobranie przed przekazaniem platform - HA wymaga, by ConfigEntryNotReady
    # padalo tutaj, a nie w platformie sensor
    from .sensor import LibrusDataUpdateCoordinator

    coordinator = LibrusDataUpdateCoordinator(hass, client, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        zamknij = getattr(client, "async_close", None)
        if zamknij:
            await zamknij()
        raise

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = {"client": client, "coordinator": coordinator}

    # Setup platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        dane = hass.data[DOMAIN].pop(entry.entry_id)
        zamknij = getattr(dane.get("client"), "async_close", None)
        if zamknij:
            await zamknij()

    return unload_ok
