"""Testy metod klienta (async_get_timetable / schedule / homework) z zamockowana biblioteka."""

import asyncio
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

import _ha_stub
from _builders import tydzien
from _pure import load_package

pytestmark = pytest.mark.skipif(
    not _ha_stub.STUBBED, reason="testy z atrapami HA; prawdziwy HA ma wlasne testy"
)

pkg = load_package() if _ha_stub.STUBBED else None

from librus_apix.exceptions import ParseError, TokenError  # noqa: E402

PN = date(2026, 10, 12)


@pytest.fixture
def klient(monkeypatch):
    monkeypatch.setattr(pkg.dt_util, "now", lambda: datetime(2026, 10, 14, 10, 0, tzinfo=timezone.utc))
    k = pkg.LibrusApiClient("u", "p")
    k._client = MagicMock()
    k._token = "t"
    return k


def _tt(plan):
    return tydzien(PN, plan)


def test_timetable_dwa_tygodnie_i_ferie_jako_puste_dni(klient):
    wywolania = []

    def fake(client, monday):
        wywolania.append(monday.date())
        if monday.date() == PN:
            return _tt({0: {1: ("Matematyka", "", {})}})
        raise ParseError("brak planu")

    with patch("librus_apix.timetable.get_timetable", side_effect=fake):
        wynik = asyncio.run(klient.async_get_timetable(start=date(2026, 10, 14), weeks=2))
    assert wywolania == [PN, date(2026, 10, 19)]
    assert len(wynik["dni"]) == 14 and wynik["braki"] == []
    assert wynik["dni"]["2026-10-12"][0]["przedmiot"] == "Matematyka"
    assert wynik["dni"]["2026-10-20"] == []  # ferie -> puste dni, a nie blad
    assert wynik["godziny"]["1"] == "08:00–08:45"


def test_timetable_jeden_tydzien_pada_drugi_dziala(klient):
    def fake(client, monday):
        if monday.date() == PN:
            raise RuntimeError("zmiana HTML")
        return tydzien(monday.date(), {0: {1: ("Matematyka", "", {})}})

    with patch("librus_apix.timetable.get_timetable", side_effect=fake):
        wynik = asyncio.run(klient.async_get_timetable(start=PN, weeks=2))
    assert wynik["braki"] == ["2026-10-12"]
    assert "2026-10-19" in wynik["dni"]


def test_timetable_wszystkie_tygodnie_pada_zwraca_none(klient):
    with patch("librus_apix.timetable.get_timetable", side_effect=RuntimeError("x")):
        assert asyncio.run(klient.async_get_timetable(start=PN, weeks=2)) is None


def test_timetable_token_wygasl_ponowne_logowanie(klient):
    proby = {"n": 0}

    def fake(client, monday):
        proby["n"] += 1
        if proby["n"] == 1:
            raise TokenError("wygasl")
        return tydzien(monday.date(), {0: {1: ("Matematyka", "", {})}})

    async def fake_auth():
        klient._client, klient._token = MagicMock(), "nowy"
        return True

    klient.async_authenticate = fake_auth
    with patch("librus_apix.timetable.get_timetable", side_effect=fake):
        wynik = asyncio.run(klient.async_get_timetable(start=PN, weeks=1))
    assert wynik is not None and proby["n"] == 2


def _ev(tytul, przedmiot="Matematyka", numer=2):
    return SimpleNamespace(title=tytul, subject=przedmiot, hour="unknown", number=numer,
                           data={"Opis": "x"}, href="h")


def test_schedule_domyslnie_od_poniedzialku_tygodnia_i_pusty_miesiac(klient):
    zapytane = []

    def fake(client, month, year):
        zapytane.append((month, year))
        if month == "11":
            raise ParseError("brak zdarzen")
        # 9 pazdziernika (przed poniedzialkiem 12.) i 14 pazdziernika
        return {9: [_ev("Stary")], 14: [_ev("Sprawdzian")]}

    with patch("librus_apix.schedule.get_schedule", side_effect=fake):
        wynik = asyncio.run(klient.async_get_schedule())
    assert zapytane == [("10", "2026"), ("11", "2026")]
    assert [e["tytul"] for e in wynik] == ["Sprawdzian"]  # 9.10 poza zakresem, listopad pusty
    assert wynik[0]["data"] == "2026-10-14" and wynik[0]["numer_lekcji"] == 2


def test_schedule_zakres_przez_granice_miesiaca_i_roku(klient):
    zapytane = []

    def fake(client, month, year):
        zapytane.append((month, year))
        return {}

    with patch("librus_apix.schedule.get_schedule", side_effect=fake):
        asyncio.run(klient.async_get_schedule(od=date(2026, 12, 28), do=date(2027, 1, 3)))
    assert zapytane == [("12", "2026"), ("01", "2027")]


def test_homework_domyslny_zakres_i_parseerror_bez_halasu(klient):
    zakresy = []

    def fake(client, od, do):
        zakresy.append((od, do))
        return ["zadanie"]

    with patch("librus_apix.homework.get_homework", side_effect=fake):
        assert asyncio.run(klient.async_get_homework()) == ["zadanie"]
    assert zakresy == [("2026-10-07", "2026-11-13")]  # dzis-7 .. dzis+30

    with patch("librus_apix.homework.get_homework", side_effect=ParseError("pusto")):
        assert asyncio.run(klient.async_get_homework()) is None


def test_homework_detail(klient):
    with patch("librus_apix.homework.homework_detail", return_value={"Treść": "Ćw. 3"}) as m:
        assert asyncio.run(klient.async_get_homework_detail("z1")) == {"Treść": "Ćw. 3"}
        m.assert_called_once()
    with patch("librus_apix.homework.homework_detail", side_effect=RuntimeError("x")):
        assert asyncio.run(klient.async_get_homework_detail("z1")) is None


def _odpowiedz(html):
    return SimpleNamespace(text=html)


def test_uwagi_parsuje_strone_z_klienta(klient):
    from _builders import FIXTURES
    klient._client.BASE_URL = "https://synergia.librus.pl"
    klient._client.get.return_value = _odpowiedz((FIXTURES / "uwagi.html").read_text(encoding="utf-8"))
    wynik = asyncio.run(klient.async_get_uwagi())
    klient._client.get.assert_called_once_with("https://synergia.librus.pl/uwagi")
    assert len(wynik) == 4 and wynik[0]["typ"] == "pochwala"


def test_uwagi_brak_dostepu_wymusza_ponowne_logowanie(klient):
    strona = _odpowiedz('<h2 class="inside">Brak dostępu</h2>')
    klient._client.BASE_URL = "https://synergia.librus.pl"
    klient._client.get.return_value = strona
    stary = klient._client
    nowy = MagicMock()
    nowy.BASE_URL = "https://synergia.librus.pl"
    nowy.get.return_value = strona

    async def auth():
        klient._client, klient._token = nowy, "t"
        return True

    klient.async_authenticate = auth
    assert asyncio.run(klient.async_get_uwagi()) is None
    assert stary.get.call_count == 1 and nowy.get.call_count == 1  # druga proba na swiezym kliencie


def test_ogloszenia_parsuje_strone_z_klienta(klient):
    from _builders import FIXTURES
    klient._client.BASE_URL = "https://synergia.librus.pl"
    klient._client.get.return_value = _odpowiedz((FIXTURES / "ogloszenia.html").read_text(encoding="utf-8"))
    wynik = asyncio.run(klient.async_get_ogloszenia())
    klient._client.get.assert_called_once_with("https://synergia.librus.pl/ogloszenia")
    assert [w["tytul"] for w in wynik] == ["Zebranie z rodzicami klas 5", "Dzień otwarty"]


def test_ogloszenia_nieznany_uklad_daje_none_po_ponownym_logowaniu(klient):
    strona = _odpowiedz("<html><body><form>Zaloguj</form></body></html>")
    klient._client.BASE_URL = "https://synergia.librus.pl"
    klient._client.get.return_value = strona

    async def auth():
        return True

    klient.async_authenticate = auth
    klient._token = "t"
    assert asyncio.run(klient.async_get_ogloszenia()) is None


def test_schedule_dolacza_szczegoly_przyszlych_wpisow_z_cache(klient):
    def ev(href):
        e = _ev("Sprawdzian")
        e.href = href
        return e

    def fake(client, month, year):
        return {9: [ev("a/old")], 14: [ev("a/b")], 15: [ev("")]} if month == "10" else {}

    detail = MagicMock(return_value={"Opis": "Pelny opis ze strony wpisu", "Data dodania": "2026-10-01"})
    with patch("librus_apix.schedule.get_schedule", side_effect=fake), patch(
        "librus_apix.schedule.schedule_detail", detail
    ):
        wynik = asyncio.run(klient.async_get_schedule(od=date(2026, 10, 1)))
        asyncio.run(klient.async_get_schedule(od=date(2026, 10, 1)))
    # 9.10 jest przeszle, a wpis bez href nie ma podstrony; drugi cykl bierze z cache
    assert detail.call_count == 1 and detail.call_args.args[1:] == ("a", "b")
    przyszly = next(e for e in wynik if e["href"] == "a/b")
    assert przyszly["szczegoly"]["Opis"] == "Pelny opis ze strony wpisu"


def test_schedule_blad_szczegolow_nie_psuje_terminarza(klient):
    e = _ev("Sprawdzian")
    e.href = "a/b"
    with patch("librus_apix.schedule.get_schedule", side_effect=lambda c, m, y: {14: [e]} if m == "10" else {}), patch(
        "librus_apix.schedule.schedule_detail", side_effect=ParseError("zla strona")
    ):
        wynik = asyncio.run(klient.async_get_schedule())
    assert [x["tytul"] for x in wynik] == ["Sprawdzian"]


def test_grades_waga_liczenie_i_komentarz(klient, monkeypatch):
    monkeypatch.setattr(pkg, "_current_semester", lambda: 1)
    liczbowa = SimpleNamespace(
        grade="5", date="2026-10-01", category="Sprawdzian", teacher="Nauczyciel", semester=1,
        weight=3, counts=True, href="/x",
        desc="Ocena: 5\nPoprawa oceny: 2 (Sprawdzian)\nKomentarz: Dobra praca\nWaga: 3",
    )
    inny_semestr = SimpleNamespace(**{**vars(liczbowa), "semester": 2})
    opisowa = SimpleNamespace(grade="4+", date="2026-10-02", teacher="N", semester=1, href="",
                              desc="Aktywność\nKomentarz: Brawo")
    wynik_lib = ([{"Matematyka": [liczbowa, inny_semestr]}], [], [{"Plastyka": [opisowa]}])
    with patch("librus_apix.grades.get_grades", return_value=wynik_lib):
        oceny = asyncio.run(klient.async_get_grades())
    assert len(oceny) == 2
    mat, plast = oceny
    assert (mat["weight"], mat["counts"], mat["comment"]) == (3, True, "Dobra praca")
    assert mat["improves"] == [{"ocena": "2", "kategoria": "Sprawdzian"}]
    assert (plast["weight"], plast["counts"], plast["comment"], plast["improves"]) == (None, None, "Brawo", [])


def test_ocena_opisowa_tekstowa_nie_jest_pomijana(klient, monkeypatch):
    monkeypatch.setattr(pkg, "_current_semester", lambda: 1)
    tekstowa = SimpleNamespace(
        grade="OO", date="2026-10-03", teacher="Kowalska Anna", semester=1, href="",
        desc="Ocena: OO\nObszar: Prace plastyczne\nTreść oceny: Samodzielnie wykonuje prace\nKomentarz: Brawo\n",
    )
    with patch("librus_apix.grades.get_grades", return_value=([], [], [{"Plastyka": [tekstowa]}])):
        oceny = asyncio.run(klient.async_get_grades())
    assert len(oceny) == 1
    o = oceny[0]
    assert (o["grade"], o["category"], o["type"]) == ("OO", "Prace plastyczne", "descriptive")
    assert (o["content"], o["comment"]) == ("Samodzielnie wykonuje prace", "Brawo")



# ------------------------------------------- konto bez modulu ocen (przedszkole)

MENU_PRZEDSZKOLE = ('<div id="graphic-menu"><ul><li><a href="/ogloszenia">O</a></li>'
                    '<li><a href="/wiadomosci">W</a></li><li><a href="/terminarz">T</a></li></ul></div>')
MENU_SZKOLA = MENU_PRZEDSZKOLE.replace("</ul>", '<li><a href="/przegladaj_oceny/uczen">Oceny</a></li></ul>')


def _strona_glowna(klient, html):
    klient._client.get.return_value = SimpleNamespace(text=html, url="https://synergia.librus.pl/uczen/index")


def _logowanie_bez_sieci(klient, html):
    """async_authenticate bez prawdziwego logowania: nowa sesja z ta sama strona glowna."""
    async def fake():
        klient._client = MagicMock()
        klient._token = "t2"
        _strona_glowna(klient, html)
        return True
    klient.async_authenticate = fake


def test_grades_brak_modulu_w_menu_zwraca_znacznik_bez_ponownego_logowania(klient):
    _strona_glowna(klient, MENU_PRZEDSZKOLE)
    sesja = klient._client
    with patch("librus_apix.grades.get_grades", side_effect=TokenError("Brak dostępu")) as gg:
        wynik = asyncio.run(klient.async_get_grades())
    assert wynik == pkg.MODUL_NIEDOSTEPNY
    assert gg.call_count == 1 and klient._client is sesja  # bez _reset_auth i drugiej proby


def test_grades_parseerror_i_brak_modulu_w_menu_zwraca_znacznik(klient):
    _strona_glowna(klient, MENU_PRZEDSZKOLE)
    with patch("librus_apix.grades.get_grades", side_effect=ParseError("Error in parsing grades")):
        assert asyncio.run(klient.async_get_grades()) == pkg.MODUL_NIEDOSTEPNY


def test_grades_szkola_z_bledem_zachowuje_sie_jak_dotad(klient):
    _strona_glowna(klient, MENU_SZKOLA)
    _logowanie_bez_sieci(klient, MENU_SZKOLA)
    with patch("librus_apix.grades.get_grades", side_effect=TokenError("wygasl")) as gg:
        wynik = asyncio.run(klient.async_get_grades())
    assert wynik is None and gg.call_count == 2


def test_grades_menu_niepewne_lub_blad_detektora_zachowuje_sie_jak_dotad(klient):
    klient._client.get.side_effect = RuntimeError("siec")
    _logowanie_bez_sieci(klient, "<html>Przerwa techniczna</html>")
    with patch("librus_apix.grades.get_grades", side_effect=ParseError("x")) as gg:
        wynik = asyncio.run(klient.async_get_grades())
    assert wynik is None and gg.call_count == 2
