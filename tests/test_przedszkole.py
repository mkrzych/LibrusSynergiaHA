"""Konto przedszkolne: logowanie do nowego panelu, parsery, klient i koordynator (bez sieci)."""

import base64
import asyncio
import json
from datetime import date, datetime, timezone
from http.cookies import SimpleCookie
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from yarl import URL

import _ha_stub
from _pure import load_full, load_package

pytestmark = pytest.mark.skipif(
    not _ha_stub.STUBBED, reason="testy z atrapami HA; prawdziwy HA ma wlasne testy"
)

pkg = load_package() if _ha_stub.STUBBED else None
bramka = load_full("bramka") if _ha_stub.STUBBED else None
przedszkole = load_full("przedszkole") if _ha_stub.STUBBED else None

DZIECKO = "LID-AUTH-USER-1-DZIECKO"
RODZIC = "LID-AUTH-USER-1-RODZIC"
NAUCZYCIEL = "LID-AUTH-USER-1-PANI"


# ------------------------------------------------------------------ atrapy HTTP

class Odpowiedz:
    def __init__(self, status=200, tresc="", naglowki=None, ciasteczka=(), url=""):
        self.status = status
        self.headers = naglowki or {}
        self.url = url
        self._tresc = tresc if isinstance(tresc, str) else json.dumps(tresc)
        self.cookies = SimpleCookie()
        self.do_sloju = ciasteczka  # (nazwa, domena, path)
        for nazwa, _, _ in ciasteczka:
            self.cookies[nazwa] = "x"

    async def text(self, errors=None):
        return self._tresc

    async def read(self):
        return self._tresc.encode()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class Sesja:
    """Minimalna aiohttp.ClientSession: `trasy` to funkcja (metoda, url, params) -> Odpowiedz."""

    def __init__(self, trasy):
        self.trasy = trasy
        self.cookie_jar = aiohttp.CookieJar()
        self.wywolania = []
        self.zamknieta = False

    def _odp(self, metoda, url, params):
        self.wywolania.append((metoda, url))
        odp = self.trasy(metoda, url, params)
        odp.url = url
        for nazwa, domena, path in odp.do_sloju:
            paczka = SimpleCookie()
            paczka[nazwa] = "x"
            paczka[nazwa]["path"] = path
            self.cookie_jar.update_cookies(paczka, response_url=URL(f"https://{domena}{path}"))
        return odp

    def get(self, url, params=None, **kw):
        return self._odp("GET", url, params)

    def post(self, url, **kw):
        return self._odp("POST", url, None)

    def detach(self):
        self.zamknieta = True

    def ile(self, fragment, metoda="GET"):
        return sum(1 for m, u in self.wywolania if m == metoda and fragment in u)


def _trasy_logowania(haslo_ok=True, po_zalogowaniu=None):
    def trasy(metoda, url, params):
        if url == bramka.URL_PORTAL:
            return Odpowiedz(302, naglowki={"Location": bramka.URL_AUTORYZACJA})
        if metoda == "POST":
            return Odpowiedz(tresc={"goTo": "/OAuth/dalej"} if haslo_ok else {"status": "error"})
        if url.startswith(bramka.URL_AUTORYZACJA):
            return Odpowiedz(ciasteczka=[("DeviceCookie", "api.librus.pl", "/OAuth")])
        if url.endswith("/OAuth/dalej"):
            return Odpowiedz(ciasteczka=[("oauth_token", "synergia.librus.pl", "/")])
        if po_zalogowaniu:
            return po_zalogowaniu(url, params)
        return Odpowiedz(tresc={"ok": True})

    return trasy


def test_logowanie_zapisuje_ciasteczka_takze_device_cookie():
    async def run():
        zapisane = []
        s = Sesja(_trasy_logowania())
        b = bramka.Bramka(s, "u", "p", na_zmiane=lambda c, t: zapisane.append(c))
        assert await b.pobierz(f"{bramka.DANE}/Me") == {"ok": True}
        nazwy = {c["name"] for c in zapisane[-1]}
        assert nazwy == {"oauth_token", "DeviceCookie"}
        # Po restarcie z zapisanymi ciasteczkami nie logujemy sie haslem
        s2 = Sesja(_trasy_logowania())
        b2 = bramka.Bramka(s2, "u", "p", ciasteczka=zapisane[-1], zalogowano=1.0)
        await b2.pobierz(f"{bramka.DANE}/Me")
        assert s2.ile("OAuth", "POST") == 0
        assert {c["name"] for c in b2.ciasteczka()} == nazwy

    asyncio.run(run())


def test_zle_haslo_nie_jest_ponawiane_w_kolko():
    async def run():
        s = Sesja(_trasy_logowania(haslo_ok=False))
        b = bramka.Bramka(s, "u", "zle")
        for _ in range(3):
            with pytest.raises(bramka.BladLogowania):
                await b.pobierz(f"{bramka.DANE}/Me")
        assert s.ile("OAuth/Authorization", "POST") == 1

    asyncio.run(run())


@pytest.mark.parametrize("status, wyjatek", [(403, "Odmowa"), (404, "Odmowa"), (503, "BladPolaczenia")])
def test_odmowa_i_przerwa_nie_loguja_ponownie(status, wyjatek):
    async def run():
        s = Sesja(_trasy_logowania(po_zalogowaniu=lambda u, p: Odpowiedz(status)))
        b = bramka.Bramka(s, "u", "p")
        with pytest.raises(getattr(bramka, wyjatek)):
            await b.pobierz(f"{bramka.DANE}/SchoolNotices")
        assert s.ile("OAuth/Authorization", "POST") == 1

    asyncio.run(run())


def test_wygasla_sesja_odswieza_token_bez_hasla():
    async def run():
        stan = {"odrzuc": 1}

        def po(url, params):
            if url == bramka.URL_ODSWIEZ:
                return Odpowiedz(ciasteczka=[("oauth_token", "synergia.librus.pl", "/")])
            if stan["odrzuc"]:
                stan["odrzuc"] -= 1
                return Odpowiedz(401)
            return Odpowiedz(tresc={"ok": True})

        s = Sesja(_trasy_logowania(po_zalogowaniu=po))
        b = bramka.Bramka(s, "u", "p")
        assert await b.pobierz(f"{bramka.DANE}/Me") == {"ok": True}
        assert s.ile("refreshToken") == 1
        assert s.ile("OAuth/Authorization", "POST") == 1

    asyncio.run(run())


# ------------------------------------------------------------------ parsery

def _wpis(ident, typ="planned", od="08:00", do="09:00", dzien="2026-10-14", **dalej):
    return {
        "identifier": ident, "type": typ, "date": dzien, "startTime": od, "endTime": do,
        "activityTypeIdentifier": "ACT", "classroomIdentifier": "SALA",
        "teachers": [NAUCZYCIEL], **dalej,
    }


def test_parsuj_plan_i_numeracja():
    wpisy = [
        _wpis("B", od="09:00", do="10:00"),
        _wpis("A"),
        _wpis("C", "substituted", "10:00", "11:00", substitutions=[{"identifier": "D"}]),
        _wpis("D", "substitution", "10:00", "11:00", substitutedLesson={"identifier": "C"}, comments="za panią X"),
        _wpis("E", "cancelled", "11:00", "12:00", dzien="2026-10-15"),
    ]
    dni = przedszkole.parsuj_plan(
        wpisy, {"ACT": "Religia"}, {NAUCZYCIEL: "Anna Nowak"}, {"SALA": "sala 2"}
    )
    godziny = przedszkole.ponumeruj(dni)
    sroda = dni["2026-10-14"]
    assert [(l["numer"], l["od"]) for l in sroda] == [(1, "08:00"), (2, "09:00"), (3, "10:00")]
    assert sroda[0]["przedmiot"] == "Religia"
    assert sroda[0]["nauczyciel"] == "Anna Nowak" and sroda[0]["sala"] == "sala 2"
    assert sroda[2]["zastepstwo"] and sroda[2]["info"] == "za panią X"
    assert dni["2026-10-15"][0]["odwolana"]
    assert godziny["1"] == "08:00–09:00" and godziny["4"] == "11:00–12:00"


def test_parsuj_ogloszenia_i_wiadomosci():
    og = przedszkole.parsuj_ogloszenia(
        {"SchoolNotices": [{"Id": "N1", "Subject": "Bal", "Content": "a\r\nb",
                            "CreationDate": "2026-10-01 12:00:00", "AddedBy": {"Id": 5}}]},
        {"5": "Anna Nowak"},
    )
    assert og == [{"id": "N1", "tytul": "Bal", "autor": "Anna Nowak",
                   "data": "2026-10-01 12:00:00", "tresc": "a\nb"}]
    wiad = przedszkole.parsuj_wiadomosci(
        {"data": [{"messageId": 7, "senderFirstName": "Anna", "senderLastName": "Nowak",
                   "topic": "Wycieczka", "sendDate": "2026-10-01T12:00:00", "readDate": None,
                   "isAnyFileAttached": True}]}
    )
    assert wiad == [{"author": "Anna Nowak", "title": "Wycieczka", "date": "2026-10-01 12:00:00",
                     "href": "przedszkole/7", "unread": True, "has_attachment": True}]


def test_odkoduj_tresc_wiadomosci():
    xml = "<Message><Content><![CDATA[Dzień dobry,<br />zebranie &amp; bal]]></Content></Message>"
    dane = {"data": {"Message": base64.b64encode(xml.encode()).decode()}}
    assert przedszkole.odkoduj_tresc(dane) == "Dzień dobry,\nzebranie & bal"
    assert przedszkole.odkoduj_tresc({"data": {"Message": "to nie base64!"}}) is None
    assert przedszkole.odkoduj_tresc({"data": []}) is None


# ------------------------------------------------------------------ klient

class FakeBramka:
    """Odpowiedzi nowego panelu dla konta przedszkolnego."""

    def __init__(self, plan_pusty=False):
        self.plan_pusty = plan_pusty
        self.numer_logowania = 1
        self.wywolania = []
        self.odmowa = set()
        self.session = MagicMock()

    async def strona(self, url):
        return "<html>Wiadomosci</html>"

    def bez_captcha(self, tekst):
        pass

    async def pobierz(self, url, params=None, proba=False):
        self.wywolania.append(url)
        if any(o in url for o in self.odmowa):
            raise bramka.Odmowa("nie", 403)
        if url.endswith("/Me"):
            return {"Me": {"Account": {"Id": 1, "UserId": 2},
                           "User": {"FirstName": "Ola", "LastName": "Kowalska"}}}
        if url.endswith("/Auth/TokenInfo"):
            return {"UserIdentifier": RODZIC}
        if "/Auth/UserInfo/" in url:
            return {"children": [{"identifier": DZIECKO}]}
        if "/timetable/kindergarteners/" in url:
            if self.plan_pusty or not url.endswith(DZIECKO):
                return {"timetableEntries": []}
            return {"timetableEntries": [_wpis("A", dzien=params["dateFrom"])]}
        if "/Auth/Users/Kindergarteners/" in url:
            return {"data": {"groupIdentifier": "G"}} if url.endswith(DZIECKO) else {}
        if url.endswith("/groups/G"):
            return {"name": "Motylki", "tutors": [NAUCZYCIEL]}
        if url.endswith("/activities-types"):
            return {"activitiesTypes": [{"identifier": "ACT", "name": "Religia"}]}
        if url.endswith("/Auth/Classrooms"):
            return {"data": [{"identifier": "SALA", "symbol": "2"}]}
        if url.endswith("/Users"):
            return {"Users": [{"Id": 5, "AccountId": NAUCZYCIEL, "FirstName": "Anna", "LastName": "Nowak"}]}
        if url.endswith("/SchoolNotices"):
            return {"SchoolNotices": [{"Id": "N1", "Subject": "Bal", "Content": "x"}]}
        if url.endswith("/inbox/messages"):
            return {"data": []}
        raise bramka.Odmowa("nieznane", 403)


@pytest.mark.parametrize("plan_pusty", [False, True])
def test_znajduje_dziecko_takze_w_wakacje(plan_pusty):
    zapisane = []
    k = przedszkole.PrzedszkoleClient(FakeBramka(plan_pusty), na_dziecko=zapisane.append)
    assert asyncio.run(k.async_znajdz_dziecko()) == DZIECKO
    assert zapisane == [DZIECKO]


def test_koordynator_z_kontem_przedszkolnym(monkeypatch):
    sensor = load_full("sensor")
    teraz = datetime(2026, 10, 14, 10, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(sensor.dt_util, "now", lambda: teraz)
    k = przedszkole.PrzedszkoleClient(FakeBramka(), dziecko=DZIECKO)
    koordynator = sensor.LibrusDataUpdateCoordinator(MagicMock(), k, "wpis")

    async def run():
        with patch.object(przedszkole, "date", wraps=date) as d:
            d.today.return_value = teraz.date()
            return await koordynator._async_update_data()

    dane = asyncio.run(run())
    assert dane["oceny_dostepne"] is False and dane["oceny"] == []
    assert dane["student_info"].name == "Ola Kowalska"
    assert dane["student_info"].class_name == "Motylki"
    assert dane["student_info"].tutor == "Anna Nowak"
    assert dane["plan"]["dni"]["2026-10-12"][0]["przedmiot"] == "Religia"
    assert [o["tytul"] for o in koordynator.pobierz_ogloszenia()["ogloszenia"]] == ["Bal"]
    assert dane["frekwencja"]["procent"] == {}


def test_odmowa_ogloszen_po_udanym_pobraniu_nie_czysci_archiwum():
    async def run():
        fake = FakeBramka()
        k = przedszkole.PrzedszkoleClient(fake, dziecko=DZIECKO)
        assert len(await k.async_get_ogloszenia()) == 1
        fake.odmowa.add("SchoolNotices")
        assert await k.async_get_ogloszenia() is None

    asyncio.run(run())


def test_konto_szkolne_na_nowym_panelu_to_nie_przedszkole():
    fake = FakeBramka(plan_pusty=True)

    async def pobierz(url, params=None, proba=False):
        if url.endswith("/Timetables"):
            return {"Timetable": {}}
        raise bramka.Odmowa("nie", 403)

    fake.pobierz = pobierz
    k = przedszkole.PrzedszkoleClient(fake)
    k.async_zaloguj = AsyncMock()
    assert asyncio.run(k.async_czy_przedszkole()) is False


# ------------------------------------------------------------------ setup i ciasteczka

def test_stary_wpis_przedszkolny_dostaje_typ_i_nowego_klienta():
    hass, entry = MagicMock(), MagicMock()
    entry.data = {"username": "u", "password": "p"}

    def zapisz(e, data):
        e.data = data

    hass.config_entries.async_update_entry.side_effect = zapisz
    nowe = {"username": "u", "password": "p", "typ": "przedszkole", "dziecko": DZIECKO}
    with patch.object(pkg, "zaloguj", MagicMock(side_effect=pkg.BrakDostepuSynergii("x"))), patch.object(
        pkg, "sprawdz_przedszkole", AsyncMock(return_value=nowe)
    ), patch.object(pkg, "async_create_clientsession", MagicMock()), patch.object(
        pkg.PrzedszkoleClient, "async_zaloguj", AsyncMock()
    ):
        klient = asyncio.run(pkg._async_klient_wpisu(hass, entry))
    assert klient.typ == "przedszkole" and klient.dziecko == DZIECKO
    assert entry.data["typ"] == "przedszkole"


def test_kazdy_klient_librus_ma_wlasne_ciasteczka():
    klienci = []

    def nowy():
        from librus_apix.client import new_client

        c = new_client()
        c.get_token = MagicMock(return_value="t")
        c.get = MagicMock(return_value=MagicMock(text="<html></html>", url="x"))
        klienci.append(c)
        return c

    with patch.object(pkg, "new_client", nowy):
        pkg.zaloguj("a", "p")
        pkg.zaloguj("b", "p")
    assert klienci[0].cookies is not klienci[1].cookies


# ------------------------------------------------------------------ poprawki po porownaniu

def test_uczen_bez_potwierdzenia_przedszkola_nie_jest_przerabiany():
    """Odmowa szkolnego planu to za malo - potrzebne dziecko w planie albo grupie."""
    fake = FakeBramka(plan_pusty=True)

    async def pobierz(url, params=None, proba=False):
        if url.endswith("/Me"):
            return {"Me": {"Account": {"Id": 1}, "User": {"FirstName": "Jan", "LastName": "K"}}}
        raise bramka.Odmowa("nie", 403)

    fake.pobierz = pobierz
    assert asyncio.run(przedszkole.PrzedszkoleClient(fake).async_czy_przedszkole()) is False


@pytest.mark.parametrize("menu, wraca", [(True, True), (False, False), (None, False)])
def test_wpis_przedszkolny_wraca_na_sciezke_szkolna_tylko_z_modulem_ocen(menu, wraca):
    hass, entry = MagicMock(), MagicMock()
    entry.data = {"username": "u", "password": "p", "typ": "przedszkole", "dziecko": DZIECKO}
    hass.config_entries.async_update_entry.side_effect = lambda e, data: setattr(e, "data", data)
    with patch.object(pkg.LibrusApiClient, "async_zaloguj", AsyncMock()), patch.object(
        pkg.LibrusApiClient, "_modul_ocen_w_menu", MagicMock(return_value=menu)
    ), patch.object(pkg, "async_create_clientsession", MagicMock()), patch.object(
        pkg.PrzedszkoleClient, "async_zaloguj", AsyncMock()
    ):
        klient = asyncio.run(pkg._async_klient_wpisu(hass, entry))
    assert isinstance(klient, pkg.LibrusApiClient) is wraca
    assert ("typ" not in entry.data) is wraca


def test_odmowa_grupy_nie_kasuje_imienia():
    fake = FakeBramka()
    fake.odmowa.update({"/groups/", "/Auth/Users/Kindergarteners/"})
    k = przedszkole.PrzedszkoleClient(fake, dziecko=DZIECKO)
    uczen = asyncio.run(k.async_get_student_information())
    assert uczen.name == "Ola Kowalska" and uczen.class_name == ""


def test_odmowa_ogloszen_zaraz_po_restarcie_nie_czysci_archiwum():
    fake = FakeBramka()
    fake.odmowa.add("SchoolNotices")
    k = przedszkole.PrzedszkoleClient(fake, dziecko=DZIECKO)
    assert asyncio.run(k.async_get_ogloszenia()) is None


def test_nieaktualne_dziecko_jest_zastepowane():
    zapisane = []
    fake = FakeBramka()
    fake.odmowa.add("kindergarteners/LID-AUTH-USER-1-STARE")
    k = przedszkole.PrzedszkoleClient(fake, dziecko="LID-AUTH-USER-1-STARE", na_dziecko=zapisane.append)
    wynik = asyncio.run(k.async_get_timetable(start=date(2026, 10, 14), weeks=2))
    assert zapisane == [DZIECKO] and k.dziecko == DZIECKO
    assert wynik["dni"]["2026-10-12"][0]["przedmiot"] == "Religia"


def test_pusty_plan_w_wakacje_zostawia_dziecko():
    fake = FakeBramka(plan_pusty=True)
    k = przedszkole.PrzedszkoleClient(fake, dziecko=DZIECKO)
    asyncio.run(k.async_get_timetable(start=date(2026, 7, 14), weeks=2))
    ile = len(fake.wywolania)
    asyncio.run(k.async_get_timetable(start=date(2026, 7, 14), weeks=2))
    assert k.dziecko == DZIECKO
    assert len(fake.wywolania) - ile == 2  # same dwa tygodnie, bez ponownego szukania


def test_zastepstwo_mowi_co_zastapiono():
    wpisy = [_wpis("D", "substitution", substitutedLesson={
        "identifier": "C", "activityTypeIdentifier": "ACT", "teachers": [NAUCZYCIEL],
        "startTime": "08:00", "endTime": "09:00"}, comments="choroba")]
    dni = przedszkole.parsuj_plan(wpisy, {"ACT": "Religia"}, {NAUCZYCIEL: "Anna Nowak"}, {})
    assert dni["2026-10-14"][0]["info"] == "Zamiast: Religia, Anna Nowak, 08:00–09:00; choroba"


def test_zmiana_hasla_w_trakcie_pracy_jest_widoczna_jako_blad():
    fake = FakeBramka()

    async def pobierz(url, params=None, proba=False):
        raise bramka.BladLogowania("zle haslo")

    fake.pobierz = pobierz
    k = przedszkole.PrzedszkoleClient(fake, dziecko=DZIECKO)
    for metoda in ("async_get_student_information", "async_get_ogloszenia",
                   "async_get_timetable", "async_get_messages"):
        with pytest.raises(bramka.BladLogowania):
            asyncio.run(getattr(k, metoda)())


def test_zepsuty_zasob_nie_loguje_haslem_w_kolko():
    async def run():
        def po(url, params):
            return Odpowiedz(401)

        s = Sesja(_trasy_logowania(po_zalogowaniu=po))
        b = bramka.Bramka(s, "u", "p")
        for _ in range(4):
            with pytest.raises(bramka.SesjaWygasla):
                await b.pobierz(f"{bramka.DANE}/Zepsute")
        assert s.ile("OAuth/Authorization", "POST") == 1

    asyncio.run(run())


def test_stary_token_nie_udaje_udanego_logowania():
    async def run():
        def trasy(metoda, url, params):
            if url == bramka.URL_PORTAL:
                return Odpowiedz(302, naglowki={"Location": bramka.URL_AUTORYZACJA})
            if metoda == "POST":
                return Odpowiedz(tresc={"goTo": "/OAuth/regulamin"})
            return Odpowiedz()

        b = bramka.Bramka(Sesja(trasy), "u", "p", zalogowano=1.0, ciasteczka=[
            {"name": "oauth_token", "value": "stary", "domain": "synergia.librus.pl"}])
        with pytest.raises(bramka.BladLogowania):
            await b.zaloguj()

    asyncio.run(run())


def test_captcha_to_osobny_komunikat():
    cf = load_full("config_flow")
    hass = MagicMock()
    hass.async_add_executor_job = AsyncMock(side_effect=pkg.BrakDostepuSynergii("x"))
    with patch.object(pkg, "sprawdz_przedszkole", AsyncMock(side_effect=bramka.BladCaptcha("c"))):
        with pytest.raises(cf.WymaganaCaptcha):
            asyncio.run(cf.validate_input(hass, {"username": "u", "password": "p"}))


# ------------------------------------------------------------------ druga recenzja

@pytest.mark.parametrize("status", [429, 503])
def test_awaria_przy_logowaniu_nie_wysyla_hasla_przy_kazdym_zapytaniu(status):
    async def run():
        def trasy(metoda, url, params):
            if url == bramka.URL_PORTAL:
                return Odpowiedz(302, naglowki={"Location": bramka.URL_AUTORYZACJA})
            if metoda == "POST":
                return Odpowiedz(tresc={"goTo": "/OAuth/dalej"})
            if url.endswith("/OAuth/dalej"):
                return Odpowiedz(status)
            return Odpowiedz()

        s = Sesja(trasy)
        b = bramka.Bramka(s, "u", "p")
        bledy = []
        for _ in range(6):
            with pytest.raises(bramka.BladPolaczenia) as info:
                await b.pobierz(f"{bramka.DANE}/Me")
            bledy.append(info.value)
        assert s.ile("OAuth/Authorization", "POST") == 1
        assert bledy[1] is not bledy[2]

    asyncio.run(run())


@pytest.mark.parametrize("blad", [bramka.BladPolaczenia("503"), bramka.BladCaptcha("c"), KeyError("x")]
                         if bramka else [])
def test_nieudane_sprawdzenie_przedszkola_nie_ponawia_logowan(blad):
    hass, entry = MagicMock(), MagicMock()
    entry.data = {"username": "u", "password": "p"}
    with patch.object(pkg, "zaloguj", MagicMock(side_effect=pkg.BrakDostepuSynergii("x"))), patch.object(
        pkg, "sprawdz_przedszkole", AsyncMock(side_effect=blad)
    ):
        with pytest.raises(_ha_stub.ConfigEntryError) as info:
            asyncio.run(pkg._async_klient_wpisu(hass, entry))
    # Captcha ma wlasny komunikat, reszta zostaje przy "Brak dostepu"
    assert str(info.value) == ("c" if isinstance(blad, bramka.BladCaptcha) else "x")


def test_przedszkole_ma_osobny_stan_od_szkoly():
    sensor = load_full("sensor")
    szkolny = sensor.LibrusDataUpdateCoordinator(MagicMock(), pkg.LibrusApiClient("u", "p"), "wpis")
    k = przedszkole.PrzedszkoleClient(FakeBramka())
    maluch = sensor.LibrusDataUpdateCoordinator(MagicMock(), k, "wpis")
    # Klucze szkolne bez zmian - istniejace instalacje czytaja swoje archiwum
    assert szkolny._seen_store.key == "librus_apix_wpis_seen"
    assert szkolny._ogloszenia_store.key == "librus_apix_wpis_ogloszenia"
    assert maluch._seen_store.key == "librus_apix_wpis_przedszkole_seen"
    assert maluch._ogloszenia_store.key == "librus_apix_wpis_przedszkole_ogloszenia"


def test_blad_me_zostawia_ostatnie_dane_dziecka():
    fake = FakeBramka()
    fake.odmowa.add("/groups/")  # dane niepelne, wiec pobierane w kazdym cyklu
    k = przedszkole.PrzedszkoleClient(fake, dziecko=DZIECKO)
    assert asyncio.run(k.async_get_student_information()).name == "Ola Kowalska"
    fake.odmowa.add("/Me")
    assert asyncio.run(k.async_get_student_information()).name == "Ola Kowalska"


def test_nieudane_pierwsze_pobranie_zamyka_sesje():
    hass, entry = MagicMock(), MagicMock()
    klient = MagicMock()
    klient.async_close = AsyncMock()
    koordynator = MagicMock()
    koordynator.async_config_entry_first_refresh = AsyncMock(side_effect=RuntimeError("x"))
    sensor = load_full("sensor")
    with patch.object(pkg, "_async_klient_wpisu", AsyncMock(return_value=klient)), patch.object(
        sensor, "LibrusDataUpdateCoordinator", MagicMock(return_value=koordynator)
    ):
        with pytest.raises(RuntimeError):
            asyncio.run(pkg.async_setup_entry(hass, entry))
    klient.async_close.assert_awaited_once()


def test_usluga_tygodnia_przy_odrzuconym_logowaniu(monkeypatch):
    sensor = load_full("sensor")
    monkeypatch.setattr(sensor.dt_util, "now", lambda: datetime(2026, 10, 14, 10, 0, tzinfo=timezone.utc))
    k = przedszkole.PrzedszkoleClient(FakeBramka(), dziecko=DZIECKO)
    k.async_get_timetable = AsyncMock(side_effect=bramka.BladLogowania("zle"))
    koordynator = sensor.LibrusDataUpdateCoordinator(MagicMock(), k, "wpis")
    with pytest.raises(_ha_stub.HomeAssistantError):
        asyncio.run(koordynator.async_pobierz_tydzien(None))
