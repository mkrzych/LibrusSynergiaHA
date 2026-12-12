"""Sesja nowego panelu Synergii (API JSON pod /gateway), bez zaleznosci od Home Assistant.

Uzywana przez konta przedszkolne, ktore nie maja klasycznej Synergii (a wiec i librus-apix).

Kolejnosc logowania, odswiezanie tokenu i trwale ciasteczka wzorowane na bibliotece
librus-synergia (https://github.com/MichalZaniewicz/librus-synergia),
Copyright (c) 2026 Michal Zaniewicz, licencja MIT.
"""

import asyncio
import json
import logging
import re
import time
from http.cookies import SimpleCookie
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urljoin

import aiohttp
from yarl import URL

_LOGGER = logging.getLogger(__name__)

SYNERGIA = "synergia.librus.pl"
API = "api.librus.pl"
URL_PORTAL = f"https://{SYNERGIA}/loguj/portalRodzina"
URL_AUTORYZACJA = f"https://{API}/OAuth/Authorization?client_id=46"
URL_ODSWIEZ = f"https://{SYNERGIA}/refreshToken"
DANE = f"https://{SYNERGIA}/gateway/api/2.0"

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/146.0.0.0 Safari/537.36"
)
NAGLOWKI = {"User-Agent": USER_AGENT}
NAGLOWKI_LOGOWANIA = {
    "User-Agent": USER_AGENT,
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9,pl;q=0.8",
    "Cache-Control": "no-cache",
    "Origin": f"https://{API}",
    "Pragma": "no-cache",
    "Referer": URL_AUTORYZACJA,
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
    "X-Requested-With": "XMLHttpRequest",
}

# Ciasteczka warte zapisania; DeviceCookie (Path=/OAuth) chroni przed captcha przy kolejnych logowaniach
TRWALE = {
    SYNERGIA: ("oauth_token", "DZIENNIKSID", "SDZIENNIKSID"),
    API: ("DeviceCookie", "DZIENNIKSID", "SDZIENNIKSID"),
}

LIMIT_CZASU = aiohttp.ClientTimeout(total=30, connect=10)
# Librus porzuca sesje po ok. 10 minutach bez zapytan - wtedy najpierw odswiezamy token
BEZCZYNNOSC_S = 8 * 60
# Po odrzuconym logowaniu nie probujemy hasla ponownie przez 30 minut (ryzyko captcha)
BLOKADA_S = 30 * 60
# Ratowanie odrzuconej sesji haslem najwyzej raz na ten czas, zeby jeden zepsuty zasob
# nie powodowal kilku logowan w kazdym cyklu
ODSTEP_HASLA_S = 15 * 60
MAKS_PRZEKIEROWAN = 10

_LID = re.compile(r"LID-[A-Za-z0-9-]+")


class BladBramki(Exception):
    """Dowolny blad nowego API."""

    def __init__(self, komunikat: str, status: Optional[int] = None):
        super().__init__(komunikat)
        self.status = status


class BladLogowania(BladBramki):
    """Haslo odrzucone, captcha albo logowanie nie dalo sesji - ponawianie nic nie da."""


class BladCaptcha(BladLogowania):
    """Librus zada captcha - trzeba sie raz zalogowac w przegladarce."""


class BladPolaczenia(BladBramki):
    """Siec, limit zapytan albo przerwa po stronie Librusa - mozna sprobowac pozniej."""


class SesjaWygasla(BladBramki):
    """Sesja odrzucona (401 albo przekierowanie na logowanie)."""


class Odmowa(BladBramki):
    """Konto nie ma dostepu do tego zasobu (403, 404, brak uprawnien)."""


def _bez_identyfikatorow(url: str) -> str:
    """Adres do logu bez identyfikatorow dziecka."""
    return _LID.sub("LID", url)


class Bramka:
    """Zalogowana sesja jednego konta. Sesja aiohttp nie moze byc wspoldzielona z innym kontem."""

    def __init__(
        self,
        session: Any,
        username: str,
        password: str,
        ciasteczka: Optional[List[Dict[str, str]]] = None,
        zalogowano: float = 0.0,
        na_zmiane: Optional[Callable[[List[Dict[str, str]], float], None]] = None,
    ):
        self.session = session
        self._username = username
        self._password = password
        self._zalogowano = zalogowano if ciasteczka else 0.0  # time.time()
        self._aktywnosc: Optional[float] = None  # time.monotonic() ostatniej udanej odpowiedzi
        self._numer_sesji = 0  # rosnie przy kazdym logowaniu i odswiezeniu
        self._blokada: Optional[tuple] = None  # (do kiedy, blad)
        self._haslo_ostatnio: Optional[float] = None  # time.monotonic() ostatniego logowania haslem
        self._zamek = asyncio.Lock()
        self._na_zmiane = na_zmiane
        self._wczytaj_ciasteczka(ciasteczka or [])

    @property
    def numer_logowania(self) -> int:
        return self._numer_sesji

    # ------------------------------------------------------------ ciasteczka

    def _wczytaj_ciasteczka(self, ciasteczka: List[Dict[str, str]]) -> None:
        for c in ciasteczka:
            paczka: SimpleCookie = SimpleCookie()
            paczka[c["name"]] = c["value"]
            paczka[c["name"]]["path"] = c.get("path", "/")
            self.session.cookie_jar.update_cookies(paczka, response_url=URL(f"https://{c['domain']}/"))

    def ciasteczka(self) -> List[Dict[str, str]]:
        # Po calym sloju, a nie filter_cookies(https://domena/) - to pominelaby DeviceCookie z /OAuth
        wynik = []
        for morsel in self.session.cookie_jar:
            domena = morsel["domain"].lstrip(".")
            if morsel.key not in TRWALE.get(domena, ()):
                continue
            c = {"name": morsel.key, "value": morsel.value, "domain": domena}
            if morsel["path"] not in ("", "/"):
                c["path"] = morsel["path"]
            wynik.append(c)
        return sorted(wynik, key=lambda c: (c["domain"], c["name"]))

    def _ma_token(self) -> bool:
        return "oauth_token" in self.session.cookie_jar.filter_cookies(URL(f"https://{SYNERGIA}/"))

    def _nowa_sesja(self) -> None:
        self._zalogowano = time.time()
        self._aktywnosc = time.monotonic()
        self._numer_sesji += 1
        if self._na_zmiane:
            self._na_zmiane(self.ciasteczka(), self._zalogowano)

    # ------------------------------------------------------------ logowanie

    async def zaloguj(self) -> None:
        """Pelne logowanie haslem. Rzuca BladLogowania albo BladPolaczenia."""
        if self._blokada and time.monotonic() < self._blokada[0]:
            blad = self._blokada[1]
            # Nowy obiekt: ponownie rzucany ten sam zbieralby coraz dluzszy traceback
            raise type(blad)(str(blad), blad.status)
        self._haslo_ostatnio = time.monotonic()
        # Stary oauth_token udawalby udane logowanie, gdy lancuch stanie np. na regulaminie
        self.session.cookie_jar.clear(lambda morsel: morsel.key == "oauth_token")
        self._zalogowano = 0.0
        try:
            await self._uzgodnij()
        except BladLogowania as ex:
            self._blokada = (time.monotonic() + BLOKADA_S, ex)
            raise
        except BladPolaczenia as ex:
            # Kazde nastepne zapytanie tez wyslaloby haslo - przy 429/503 to prosta droga do captcha
            self._blokada = (time.monotonic() + ODSTEP_HASLA_S, ex)
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError) as ex:
            blad = BladPolaczenia(f"Brak polaczenia przy logowaniu: {type(ex).__name__}")
            self._blokada = (time.monotonic() + ODSTEP_HASLA_S, blad)
            raise blad from ex
        self._blokada = None
        self._nowa_sesja()
        _LOGGER.debug("Zalogowano do nowego panelu Synergii")

    async def _krok(self, url: str) -> tuple:
        """GET bez przekierowan: (status, Location, adres, tresc)."""
        async with self.session.get(
            url, headers=NAGLOWKI, allow_redirects=False, timeout=LIMIT_CZASU
        ) as odp:
            tekst = await odp.text(errors="replace")
            status = odp.status
            if status == 429 or status >= 500:
                raise BladPolaczenia(f"Librus odpowiada HTTP {status}", status)
            return status, odp.headers.get("Location"), str(odp.url), tekst

    async def _uzgodnij(self) -> None:
        _, adres, _, _ = await self._krok(URL_PORTAL)
        if not adres:
            raise BladPolaczenia("Strona logowania nie zwrocila przekierowania")
        await self._krok(urljoin(URL_PORTAL, adres))  # ustawia ciasteczka api.librus.pl

        async with self.session.post(
            URL_AUTORYZACJA,
            data={"action": "login", "login": self._username, "pass": self._password},
            headers=NAGLOWKI_LOGOWANIA,
            timeout=LIMIT_CZASU,
        ) as odp:
            if odp.status == 429 or odp.status >= 500:
                raise BladPolaczenia(f"Librus odpowiada HTTP {odp.status}", odp.status)
            tekst = await odp.text(errors="replace")
        self.bez_captcha(tekst)
        try:
            odpowiedz = json.loads(tekst.lstrip("﻿"))
        except ValueError as ex:
            raise BladPolaczenia("Odpowiedz logowania nie jest JSON-em") from ex
        dalej = odpowiedz.get("goTo") if isinstance(odpowiedz, dict) else None
        if not dalej:
            raise BladLogowania("Librus odrzucil login lub haslo")

        adres = urljoin(f"{URL_AUTORYZACJA}&response_type=code&scope=mydata", dalej)
        for _ in range(MAKS_PRZEKIEROWAN):
            _, nastepny, skad, tekst = await self._krok(adres)
            self.bez_captcha(tekst)
            if not nastepny:
                break
            adres = urljoin(skad, nastepny)
        else:
            raise BladPolaczenia("Zbyt wiele przekierowan przy logowaniu")
        if not self._ma_token():
            raise BladLogowania(
                "Logowanie nie dalo sesji (brak oauth_token) - sprawdz regulamin, zmiane hasla i 2FA"
            )

    @staticmethod
    def bez_captcha(tekst: str) -> None:
        if "captcha" in tekst.lower():
            raise BladCaptcha("Librus zada captcha - zaloguj sie raz w przegladarce")

    async def odswiez(self) -> bool:
        """Odnow oauth_token bez hasla. False, gdy sie nie udalo."""
        if self._zalogowano <= 0:
            return False
        try:
            async with self.session.get(
                URL_ODSWIEZ, headers=NAGLOWKI, allow_redirects=False, timeout=LIMIT_CZASU
            ) as odp:
                await odp.read()
                ok = odp.status == 200 and "oauth_token" in odp.cookies
        except (aiohttp.ClientError, asyncio.TimeoutError):
            return False
        if not ok or not self._ma_token():
            return False
        self._nowa_sesja()
        return True

    # ------------------------------------------------------------ zapytania

    def _wolno_haslem(self) -> bool:
        return (
            self._haslo_ostatnio is None
            or time.monotonic() - self._haslo_ostatnio >= ODSTEP_HASLA_S
        )

    async def pobierz(
        self, url: str, params: Optional[Dict[str, str]] = None, proba: bool = False
    ) -> Dict[str, Any]:
        """GET zwracajacy JSON-owy obiekt.

        Po odrzuconej sesji odswieza token, a gdy to nie pomaga - loguje sie haslem.
        `proba` = jedno zapytanie bez ratowania sesji (rozpoznawanie, czy zasob w ogole jest),
        zeby odmowa nie kosztowala logowania haslem.
        """
        async with self._zamek:
            if self._zalogowano <= 0:
                await self.zaloguj()
            elif self._aktywnosc is None or time.monotonic() - self._aktywnosc >= BEZCZYNNOSC_S:
                await self.odswiez()
        numer = self._numer_sesji
        try:
            return await self._get(url, params)
        except SesjaWygasla:
            if proba:
                raise
        odswiezono = False
        async with self._zamek:
            if numer == self._numer_sesji:  # nikt inny jeszcze nie odnowil sesji
                odswiezono = await self.odswiez()
                if not odswiezono:
                    if not self._wolno_haslem():
                        raise SesjaWygasla("Sesja odrzucona tuz po logowaniu", 401)
                    await self.zaloguj()
            numer = self._numer_sesji
        try:
            return await self._get(url, params)
        except SesjaWygasla:
            if not odswiezono:
                raise
        async with self._zamek:
            if numer == self._numer_sesji:
                if not self._wolno_haslem():
                    raise SesjaWygasla("Sesja odrzucona tuz po logowaniu", 401)
                await self.zaloguj()
        return await self._get(url, params)

    async def _get(self, url: str, params: Optional[Dict[str, str]]) -> Dict[str, Any]:
        try:
            async with self.session.get(
                url, params=params, headers=NAGLOWKI, allow_redirects=False, timeout=LIMIT_CZASU
            ) as odp:
                status = odp.status
                tekst = await odp.text(errors="replace")
        except (aiohttp.ClientError, asyncio.TimeoutError) as ex:
            raise BladPolaczenia(f"Brak polaczenia: {type(ex).__name__}") from ex

        adres = _bez_identyfikatorow(url)
        _LOGGER.debug("GET %s -> %s", adres, status)
        if status == 429 or status >= 500:
            raise BladPolaczenia(f"HTTP {status} z {adres}", status)
        if status in (301, 302, 303, 307):
            raise SesjaWygasla(f"Przekierowanie z {adres}", status)
        if status == 401:
            if "insufficient scopes" in tekst.lower():
                raise Odmowa(f"Brak uprawnien do {adres}", status)
            raise SesjaWygasla(f"Sesja odrzucona na {adres}", status)
        if status in (403, 404):
            raise Odmowa(f"Brak dostepu do {adres}", status)
        if status >= 400:
            raise BladBramki(f"HTTP {status} z {adres}", status)
        if url.startswith(f"https://{SYNERGIA}/"):
            self._aktywnosc = time.monotonic()
        try:
            dane = json.loads(tekst.lstrip("﻿"))
        except ValueError as ex:
            raise BladBramki(f"Odpowiedz z {adres} nie jest JSON-em", status) from ex
        if isinstance(dane, list):
            return {"data": dane}
        if not isinstance(dane, dict):
            raise BladBramki(f"Nieoczekiwana odpowiedz z {adres}", status)
        return dane

    async def strona(self, url: str) -> str:
        """Tresc strony po przekierowaniach (start sesji modulu wiadomosci)."""
        try:
            async with self.session.get(url, headers=NAGLOWKI, timeout=LIMIT_CZASU) as odp:
                if odp.status == 429 or odp.status >= 500:
                    raise BladPolaczenia(f"HTTP {odp.status}", odp.status)
                return await odp.text(errors="replace")
        except (aiohttp.ClientError, asyncio.TimeoutError) as ex:
            raise BladPolaczenia(f"Brak polaczenia: {type(ex).__name__}") from ex
