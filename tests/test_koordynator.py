"""Testy logiki koordynatora, uslugi tygodnia i sensorow planu (z atrapami HA)."""

import asyncio
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

import _ha_stub
from _builders import fixture, homework, tydzien
from _pure import load, load_full

pytestmark = pytest.mark.skipif(
    not _ha_stub.STUBBED, reason="testy z atrapami HA; prawdziwy HA ma wlasne testy"
)

sensor = load_full("sensor") if _ha_stub.STUBBED else None
plan = load("plan")

PN = date(2026, 10, 12)  # poniedzialek
SRODA_10 = datetime(2026, 10, 14, 10, 0, tzinfo=timezone.utc)


def _plan_tygodnia(poniedzialek_tygodnia: date) -> dict:
    t = tydzien(poniedzialek_tygodnia, {
        0: {1: ("Matematyka", "Jan Kowalski - s. 12", {}), 2: ("Język polski", "", {})},
        2: {1: ("Biologia", "", {}), 2: ("Matematyka", "", {}), 3: ("Historia", "", {"Lekcja odwołana": ""})},
        4: {1: ("Angielski", "", {})},
    })
    return plan.normalizuj_tydzien(t)


class FakeClient:
    def __init__(self):
        self.wywolania = {"timetable": [], "detail": [], "schedule": [], "homework": []}
        self.timetable_ok = True
        self.homework = [homework(**h) for h in fixture("zadania.json")]
        self.homework_ok = True
        self.terminarz = fixture("terminarz_pulapki.json")
        self.uwagi = []
        self.uwagi_ok = True
        self.ogloszenia = []
        self.ogloszenia_ok = True

    async def async_get_student_information(self):
        return SimpleNamespace(name="Ola Kowalska", class_name="5A", number=7, tutor="X", school="Y", lucky_number=3)

    async def async_get_grades(self):
        return [{"subject": "Matematyka", "grade": "5", "date": "2026-10-01", "category": "T",
                 "teacher": "X", "semester": 2, "type": "numeric",
                 "weight": 3, "counts": True, "comment": "Dobra praca",
                 "improves": [{"ocena": "2", "kategoria": "T"}]}]

    async def async_get_messages(self, count=10):
        return []

    async def async_get_homework(self, od=None, do=None):
        self.wywolania["homework"].append((od, do))
        return self.homework if self.homework_ok else None

    async def async_get_homework_detail(self, href):
        self.wywolania["detail"].append(href)
        return {"Treść": f"Zrób zadanie {href}"}

    async def async_get_schedule(self, od=None, do=None):
        self.wywolania["schedule"].append((od, do))
        return self.terminarz

    async def async_get_attendance(self):
        return {"wpisy": [], "frekwencja": {"semestr_1": 100.0, "semestr_2": 100.0, "calosc": 100.0}}

    async def async_get_uwagi(self):
        return self.uwagi if self.uwagi_ok else None

    async def async_get_ogloszenia(self):
        return [dict(o) for o in self.ogloszenia] if self.ogloszenia_ok else None

    async def async_get_timetable(self, start=None, weeks=2):
        self.wywolania["timetable"].append((start, weeks))
        if not self.timetable_ok:
            return None
        wynik = {"dni": {}, "godziny": {}, "braki": []}
        for i in range(weeks):
            czesc = _plan_tygodnia(plan.poniedzialek(start) + timedelta(weeks=i))
            wynik["dni"].update(czesc["dni"])
            wynik["godziny"].update(czesc["godziny"])
        return wynik


@pytest.fixture
def czas(monkeypatch):
    stan = {"now": SRODA_10}
    monkeypatch.setattr(sensor.dt_util, "now", lambda: stan["now"])
    return stan


@pytest.fixture
def koordynator(czas):
    _ha_stub.Store.wczytane = None
    _ha_stub.Store.wczytane_wg_klucza = {}
    hass = MagicMock()
    klient = FakeClient()
    k = sensor.LibrusDataUpdateCoordinator(hass, klient, SimpleNamespace(entry_id="e1"))
    return k, klient, hass


def odswiez(k):
    k.data = asyncio.run(k._async_update_data())
    return k.data


def test_pierwsze_odswiezenie_buduje_plan_zadania_i_nie_wysyla_zdarzen(koordynator):
    k, klient, hass = koordynator
    dane = odswiez(k)
    assert dane["plan_scalony"]["2026-10-14"]["przedmioty"] == ["Biologia", "Matematyka"]  # Historia odwolana
    assert dane["plan_scalony"]["2026-10-14"]["zakres"] == "08:00–09:40"
    assert len(dane["zadania_norm"]) == 5
    hass.bus.fire.assert_not_called()


def test_oceny_maja_wage_liczenie_i_komentarz_dla_karty(koordynator):
    k, _, _ = koordynator
    ocena = odswiez(k)["oceny_wg_przedmiotu"]["Matematyka"][0]
    assert (ocena["waga"], ocena["liczy_sie"], ocena["komentarz"]) == (3, True, "Dobra praca")
    assert ocena["poprawa"] == [{"ocena": "2", "kategoria": "T"}]
    attrs = sensor.LibrusOcenySensor(k, SimpleNamespace(entry_id="e1")).extra_state_attributes
    assert attrs["wersja_integracji"] == load("const").VERSION
    assert attrs["oceny_wg_przedmiotu"]["Matematyka"][0]["waga"] == 3


def test_zadania_legacy_zachowuja_stare_klucze_i_pomijaja_zalegle(koordynator):
    k, _, _ = koordynator
    dane = odswiez(k)
    legacy = dane["zadania"]
    assert {z["przedmiot"] for z in legacy} == {"Matematyka", "Język angielski", "Historia"}  # bez Geografii (po terminie)
    z = next(x for x in legacy if x["przedmiot"] == "Język angielski")
    assert set(z) == {"przedmiot", "kategoria", "nauczyciel", "lekcja", "data_zadania", "termin", "termin_iso", "href"}
    assert z["termin"] == "16.10.2026" and z["termin_iso"] == "2026-10-16"


def test_tresci_pobierane_dla_nowych_zadan_z_limitem_i_cache(koordynator):
    k, klient, _ = koordynator
    dane = odswiez(k)
    # w horyzoncie 7 dni sa z1, z2 (14.10); angielski bez href, historia bez daty, geografia po terminie
    assert sorted(klient.wywolania["detail"]) == ["z1", "z2"]
    tresci = {z["id"]: z["tresc"] for z in dane["zadania_norm"]}
    assert tresci["z1"] == "Zrób zadanie z1"
    odswiez(k)
    assert sorted(klient.wywolania["detail"]) == ["z1", "z2"]  # bez ponownego pobierania
    assert k._store.zapisane == {"z1": "Zrób zadanie z1", "z2": "Zrób zadanie z2"}


def test_nowe_zadanie_wysyla_rozszerzone_zdarzenie(koordynator):
    k, klient, hass = koordynator
    odswiez(k)
    klient.homework.append(homework(subject="Fizyka", category="Zadanie domowe", teacher="X", lesson="1",
                                    task_date="2026-10-14", completion_date="2026-10-15", href="z9"))
    odswiez(k)
    wywolania = [c for c in hass.bus.fire.call_args_list if c.args[0] == sensor.EVENT_NOWE_ZADANIE]
    assert len(wywolania) == 1
    dane = wywolania[0].args[1]
    assert dane["przedmiot"] == "Fizyka" and dane["termin"] == "2026-10-15"
    assert dane["id"] == "z9" and dane["pilnosc"] == "jutro" and dane["dzien_tygodnia_terminu"] == "czwartek"
    assert dane["tresc"] == "Zrób zadanie z9"


def test_plan_jest_ograniczany_czasowo_i_odswiezany_po_zmianie_daty(koordynator, czas):
    k, klient, _ = koordynator
    odswiez(k)
    czas["now"] = SRODA_10 + timedelta(hours=1)
    odswiez(k)
    assert len(klient.wywolania["timetable"]) == 1
    czas["now"] = SRODA_10 + timedelta(hours=4)
    odswiez(k)
    assert len(klient.wywolania["timetable"]) == 2
    czas["now"] = SRODA_10 + timedelta(days=1)
    odswiez(k)
    assert len(klient.wywolania["timetable"]) == 3


def test_blad_planu_zachowuje_poprzednie_dane(koordynator, czas):
    k, klient, _ = koordynator
    odswiez(k)
    klient.timetable_ok = False
    czas["now"] = SRODA_10 + timedelta(days=1)
    dane = odswiez(k)
    assert k._plan_blad is True
    assert dane["plan_scalony"]["2026-10-14"]["liczba_lekcji"] == 2


def test_blad_zadan_zachowuje_dane_a_po_24h_zaklada_brak(koordynator, czas):
    k, klient, _ = koordynator
    odswiez(k)
    klient.homework_ok = False
    czas["now"] = SRODA_10 + timedelta(hours=2)
    assert len(odswiez(k)["zadania_norm"]) == 5
    assert k.data["zadania_aktualne"] is False
    czas["now"] = SRODA_10 + timedelta(hours=27)
    assert odswiez(k)["zadania_norm"] == []


def test_usluga_biezacy_tydzien_bez_zapytan_do_librusa(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    n_tt = len(klient.wywolania["timetable"])
    wynik = asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 16)))
    assert wynik["tydzien_od"] == "2026-10-12" and wynik["tydzien_do"] == "2026-10-18"
    assert len(wynik["dni"]) == 7 and wynik["numery_lekcji"] == [1, 2, 3]
    assert wynik["nieaktualne"] is False
    nastepny = asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 20)))
    assert nastepny["tydzien_od"] == "2026-10-19"
    assert len(klient.wywolania["timetable"]) == n_tt
    assert "nauczyciel" not in wynik["dni"][0]["lekcje"][0]  # kompaktowe


def test_usluga_poprzedni_tydzien_pobiera_i_cachuje(koordynator, czas):
    k, klient, _ = koordynator
    odswiez(k)
    wynik = asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 7)))
    assert wynik["tydzien_od"] == "2026-10-05"
    assert klient.wywolania["timetable"][-1] == (date(2026, 10, 5), 1)
    n = len(klient.wywolania["timetable"])
    asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 5)))
    assert len(klient.wywolania["timetable"]) == n  # z cache
    czas["now"] = SRODA_10 + timedelta(hours=2)  # po TTL
    asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 5)))
    assert len(klient.wywolania["timetable"]) == n + 1


def test_usluga_poza_oknem_i_blad_pobierania(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    with pytest.raises(sensor.ServiceValidationError):
        asyncio.run(k.async_pobierz_tydzien(date(2026, 12, 21)))  # +10 tygodni
    with pytest.raises(sensor.ServiceValidationError):
        asyncio.run(k.async_pobierz_tydzien(date(2026, 8, 31)))
    klient.timetable_ok = False
    with pytest.raises(sensor.HomeAssistantError):
        asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 5)))


def test_usluga_zwraca_cache_oznaczony_jako_nieaktualny_przy_bledzie(koordynator, czas):
    k, klient, _ = koordynator
    odswiez(k)
    asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 5)))
    klient.timetable_ok = False
    czas["now"] = SRODA_10 + timedelta(hours=3)
    wynik = asyncio.run(k.async_pobierz_tydzien(date(2026, 10, 5)))
    assert wynik["nieaktualne"] is True


# ----------------------------------------------------------------------------- sensory


def _encje(koordynator):
    k, _, _ = koordynator
    odswiez(k)
    wpis = SimpleNamespace(entry_id="e1", options={}, data={"username": "ola"})
    return {
        "dzis": sensor.LibrusPlanDzisSensor(k, wpis, "ola", "Ola"),
        "jutro": sensor.LibrusPlanJutroSensor(k, wpis, "ola", "Ola"),
        "nastepna": sensor.LibrusNastepnaLekcjaSensor(k, wpis, "ola", "Ola"),
        "tydzien": sensor.LibrusPlanTygodniaSensor(k, wpis, "ola", "Ola"),
        "do_zrobienia": sensor.LibrusDoZrobieniaJutroSensor(k, wpis, "ola", "Ola"),
        "otwarte": sensor.LibrusZadaniaOtwarteSensor(k, wpis, "ola", "Ola"),
    }


def test_entity_id_i_unique_id_sa_jawne(koordynator):
    e = _encje(koordynator)
    assert e["dzis"].entity_id == "sensor.librus_ola_plan_dzis"
    assert e["tydzien"].entity_id == "sensor.librus_ola_plan_tygodnia"
    assert e["do_zrobienia"].entity_id == "sensor.librus_ola_do_zrobienia_jutro"
    assert e["otwarte"]._attr_unique_id == "e1_zadania_otwarte"


def test_plan_dzis_i_jutro_w_srode(koordynator):
    e = _encje(koordynator)
    assert e["dzis"].native_value == "08:00–09:40"
    assert e["dzis"].extra_state_attributes["przedmioty"] == ["Biologia", "Matematyka"]
    # czwartek (15.10) nie ma lekcji, ale to nadal "jutro" - widok pokaze dzien wolny
    a = e["jutro"].extra_state_attributes
    assert a["data"] == "2026-10-15" and a["czy_jutro"] is True and a["dzien_wolny"] is True
    assert e["jutro"].native_value == "Wolne"


def test_plan_jutro_w_piatek_to_poniedzialek(koordynator, czas):
    czas["now"] = datetime(2026, 10, 16, 12, 0, tzinfo=timezone.utc)
    e = _encje(koordynator)
    a = e["jutro"].extra_state_attributes
    assert a["data"] == "2026-10-19" and a["dzien"] == "poniedziałek" and a["czy_jutro"] is False


@pytest.mark.parametrize("dzien,oczekiwane", [(16, "2026-10-19"), (17, "2026-10-19"), (18, "2026-10-19")])
def test_plan_jutro_pt_sob_nd_to_poniedzialek(koordynator, czas, dzien, oczekiwane):
    czas["now"] = datetime(2026, 10, dzien, 12, 0, tzinfo=timezone.utc)
    assert _encje(koordynator)["jutro"].extra_state_attributes["data"] == oczekiwane


def test_nastepna_lekcja_w_ciagu_dnia(koordynator, czas):
    e = _encje(koordynator)
    czas["now"] = datetime(2026, 10, 14, 7, 0, tzinfo=timezone.utc)
    assert e["nastepna"].native_value == "Biologia" and e["nastepna"].extra_state_attributes["trwa"] is False
    czas["now"] = datetime(2026, 10, 14, 8, 30, tzinfo=timezone.utc)
    assert e["nastepna"].native_value == "Biologia" and e["nastepna"].extra_state_attributes["trwa"] is True
    czas["now"] = datetime(2026, 10, 14, 8, 50, tzinfo=timezone.utc)
    assert e["nastepna"].native_value == "Matematyka"
    czas["now"] = datetime(2026, 10, 14, 12, 0, tzinfo=timezone.utc)
    assert e["nastepna"].native_value == "Koniec lekcji"  # trzecia lekcja jest odwolana
    czas["now"] = datetime(2026, 10, 15, 9, 0, tzinfo=timezone.utc)
    assert e["nastepna"].native_value == "Brak lekcji"


def test_plan_tygodnia_domyslnie_najblizszy_tydzien_nauki(koordynator, czas):
    e = _encje(koordynator)
    a = e["tydzien"].extra_state_attributes
    assert e["tydzien"].native_value == "12.10–18.10"
    assert a["entry_id"] == "e1" and a["tryb"] == "auto" and a["wersja_integracji"] == "2.5.0"
    czas["now"] = datetime(2026, 10, 17, 9, 0, tzinfo=timezone.utc)  # sobota
    assert e["tydzien"].native_value == "19.10–25.10"
    assert e["tydzien"].extra_state_attributes["dni"][0]["lekcje"][0]["przedmiot"] == "Matematyka"


def test_do_zrobienia_i_zadania_otwarte(koordynator, czas):
    e = _encje(koordynator)
    czas["now"] = datetime(2026, 10, 13, 18, 0, tzinfo=timezone.utc)  # wtorek wieczor, jutro = sroda 14.10
    # wtorek nie ma lekcji -> najblizszy dzien nauki to sroda 14.10 (termin dwoch zadan z matematyki)
    d = e["do_zrobienia"].extra_state_attributes
    assert d["data"] == "2026-10-14"
    assert len(d["zadania"]) == 2 and d["przedmioty_do_spakowania"] == ["Biologia", "Matematyka"]
    assert e["do_zrobienia"].native_value == 2
    o = e["otwarte"].extra_state_attributes
    assert o["liczba_dzis"] == 0 and o["liczba_jutro"] == 2 and len(o["po_terminie"]) == 1
    assert e["otwarte"].native_value == 4  # 2 mat + angielski + historia bez daty (otwarte)


def test_terminarz_sensor_pokazuje_tylko_przyszle(koordynator, czas):
    k, _, _ = koordynator
    odswiez(k)
    wpis = SimpleNamespace(entry_id="e1", options={}, data={})
    czas["now"] = datetime(2026, 10, 16, 8, 0, tzinfo=timezone.utc)
    s = sensor.LibrusTerminarzSensor(k, wpis)
    assert {z["data"] for z in s.extra_state_attributes["zdarzenia"]} == {"2026-10-16"}


# ----------------------------------------------------- trwala deduplikacja (Store seen)

def _nowy_koordynator(klient):
    return sensor.LibrusDataUpdateCoordinator(MagicMock(), klient, SimpleNamespace(entry_id="e1"))


def _zdarzenia(hass, nazwa):
    return [c.args[1] for c in hass.bus.fire.call_args_list if c.args[0] == nazwa]


def test_seen_jest_zapisywane_jako_json(koordynator):
    import json
    k, _, _ = koordynator
    odswiez(k)
    zapisane = k._seen_store.zapisane
    assert zapisane["oceny"] == ["Matematyka|2026-10-01|5"]
    assert zapisane["frekwencja_zaladowana"] is True
    json.dumps(zapisane)


def test_po_restarcie_nowe_elementy_z_przerwy_sa_oglaszane(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    _ha_stub.Store.wczytane_wg_klucza = {k._seen_store.key: k._seen_store.zapisane}
    klient.homework.append(homework(subject="Fizyka", category="Zadanie domowe", teacher="X", lesson="1",
                                    task_date="2026-10-14", completion_date="2026-10-15", href="z9"))
    k2 = _nowy_koordynator(klient)
    odswiez(k2)
    zadania = _zdarzenia(k2.hass, sensor.EVENT_NOWE_ZADANIE)
    assert [z["id"] for z in zadania] == ["z9"]  # stare zadania nie sa ogloszone ponownie


def test_bez_zapisanego_stanu_pierwszy_cykl_jest_cichy(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    k2 = _nowy_koordynator(klient)  # Store seen pusty (jak po aktualizacji z 1.3.0)
    odswiez(k2)
    k2.hass.bus.fire.assert_not_called()


def test_uszkodzony_store_seen_traktowany_jak_brak(koordynator):
    k, klient, _ = koordynator
    _ha_stub.Store.wczytane_wg_klucza = {"librus_apix_e1_seen": ["cos", "nie tak"]}
    odswiez(k)
    k.hass.bus.fire.assert_not_called()


def test_terminarz_dwa_wpisy_o_tym_samym_tytule_ale_innym_href_to_dwa_zdarzenia(koordynator):
    k, klient, hass = koordynator
    base = {"data": "2026-10-20", "tytul": "Sprawdzian", "przedmiot": "Fizyka", "godzina": "",
            "numer_lekcji": "", "szczegoly": "", "tydzien": ""}
    klient.terminarz = [{**base, "href": "t1"}]
    odswiez(k)
    klient.terminarz = [{**base, "href": "t1"}, {**base, "href": "t2"}]
    odswiez(k)
    assert len(_zdarzenia(hass, sensor.EVENT_NOWE_ZDARZENIE)) == 1


def test_terminarz_zmiana_tytulu_przy_tym_samym_href_nie_jest_nowym_zdarzeniem(koordynator):
    k, klient, hass = koordynator
    base = {"data": "2026-10-20", "przedmiot": "Fizyka", "godzina": "",
            "numer_lekcji": "", "szczegoly": "", "tydzien": "", "href": "t1"}
    klient.terminarz = [{**base, "tytul": "Sprawdzian"}]
    odswiez(k)
    klient.terminarz = [{**base, "tytul": "Sprawdzian (zmiana sali)"}]
    odswiez(k)
    assert _zdarzenia(hass, sensor.EVENT_NOWE_ZDARZENIE) == []


def test_przycinanie_usuwa_znikniete_klucze_ale_nie_przy_bledzie_zrodla(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    assert len(k._seen_homework_ids) == 5
    klient.homework_ok = False  # blad pobierania - bez przycinania
    odswiez(k)
    assert len(k._seen_homework_ids) == 5
    klient.homework_ok = True
    klient.homework = klient.homework[:2]
    odswiez(k)
    assert len(k._seen_homework_ids) == 2
    assert len(k._seen_store.zapisane["zadania"]) == 2


def test_limit_lawiny_po_restarcie(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    _ha_stub.Store.wczytane_wg_klucza = {k._seen_store.key: k._seen_store.zapisane}
    klient.terminarz = [
        {"data": f"2026-11-{d:02d}", "tytul": f"Wydarzenie {d}", "przedmiot": "X", "godzina": "",
         "numer_lekcji": "", "szczegoly": "", "tydzien": "", "href": f"h{d}"}
        for d in range(1, 26)
    ]
    k2 = _nowy_koordynator(klient)
    odswiez(k2)
    daty = [z["data"] for z in _zdarzenia(k2.hass, sensor.EVENT_NOWE_ZDARZENIE)]
    assert len(daty) == sensor.SEEN_LIMIT_LAWINY
    assert "2026-11-25" in daty and "2026-11-01" not in daty
    odswiez(k2)  # pominiete nie wracaja
    assert len(_zdarzenia(k2.hass, sensor.EVENT_NOWE_ZDARZENIE)) == sensor.SEEN_LIMIT_LAWINY


def _uwaga(tresc="Reprezentowanie szkoly", typ="pochwala", data="2026-10-15"):
    return {"id": f"{data}|Kowalska Anna|{tresc}", "tresc": tresc, "data": data,
            "nauczyciel": "Kowalska Anna", "rodzaj": "pozytywna", "kategoria": "Uwaga", "typ": typ}


def test_uwagi_pierwszy_cykl_cichy_potem_nowa_uwaga_daje_zdarzenie(koordynator):
    k, klient, hass = koordynator
    klient.uwagi = [_uwaga()]
    odswiez(k)
    assert _zdarzenia(hass, sensor.EVENT_NOWA_UWAGA) == []
    assert k.data["uwagi"] == klient.uwagi
    klient.uwagi = [_uwaga(), _uwaga("Rozmowa na lekcji", "uwaga", "2026-10-16")]
    odswiez(k)
    odswiez(k)  # ponowne odswiezenie nie duplikuje zdarzenia
    zd = _zdarzenia(hass, sensor.EVENT_NOWA_UWAGA)
    assert len(zd) == 1 and zd[0]["typ"] == "uwaga" and zd[0]["tresc"] == "Rozmowa na lekcji"
    assert zd[0]["entry_id"] == "e1" and zd[0]["uczen"] == "Ola Kowalska"


def test_uwagi_blad_pobrania_zachowuje_poprzednie_i_nie_ogasza_starych(koordynator):
    k, klient, hass = koordynator
    klient.uwagi_ok = False
    odswiez(k)  # pierwsze pobranie nieudane - brak seedu
    klient.uwagi_ok, klient.uwagi = True, [_uwaga()]
    odswiez(k)
    assert _zdarzenia(hass, sensor.EVENT_NOWA_UWAGA) == []  # stare uwagi to seed, nie nowosc
    klient.uwagi_ok = False
    odswiez(k)
    assert k.data["uwagi"] == [_uwaga()]


def test_uwagi_dedup_przetrwa_restart_a_stary_store_bez_uwag_jest_cichy(koordynator):
    k, klient, _ = koordynator
    klient.uwagi = [_uwaga()]
    odswiez(k)
    zapisane = dict(k._seen_store.zapisane)
    assert zapisane["uwagi"] == [_uwaga()["id"]] and zapisane["uwagi_zaladowane"] is True

    klient.uwagi.append(_uwaga("Nowa pochwala", "pochwala", "2026-10-17"))
    _ha_stub.Store.wczytane_wg_klucza = {k._seen_store.key: zapisane}
    k2 = _nowy_koordynator(klient)
    odswiez(k2)
    assert [z["tresc"] for z in _zdarzenia(k2.hass, sensor.EVENT_NOWA_UWAGA)] == ["Nowa pochwala"]

    stary = {p: v for p, v in zapisane.items() if p not in ("uwagi", "uwagi_zaladowane")}
    _ha_stub.Store.wczytane_wg_klucza = {k._seen_store.key: stary}
    k3 = _nowy_koordynator(klient)
    odswiez(k3)
    assert _zdarzenia(k3.hass, sensor.EVENT_NOWA_UWAGA) == []


def _ogloszenie(tytul="Zebranie", tresc="Zapraszamy o 17", data="2026-10-15"):
    og = load("ogloszenia")
    return {"id": og.oblicz_id(tytul, "Kowalska Anna", data), "tytul": tytul,
            "autor": "Kowalska Anna", "data": data, "tresc": tresc}


def test_ogloszenia_pierwszy_import_cichy_potem_zdarzenia_nowe_zmienione_usuniete(koordynator, czas):
    k, klient, hass = koordynator
    klient.ogloszenia = [_ogloszenie()]
    odswiez(k)
    assert [n for n in (sensor.EVENT_NOWE_OGLOSZENIE, sensor.EVENT_OGLOSZENIE_ZMIENIONE,
                        sensor.EVENT_OGLOSZENIE_USUNIETE) if _zdarzenia(hass, n)] == []
    assert k.data["ogloszenia"]["liczba"] == 1

    klient.ogloszenia = [_ogloszenie("Dzien otwarty", "Sobota 10:00", "2026-10-16"),
                         _ogloszenie(tresc="Zapraszamy o 18")]
    odswiez(k)
    nowe = _zdarzenia(hass, sensor.EVENT_NOWE_OGLOSZENIE)
    assert [z["tytul"] for z in nowe] == ["Dzien otwarty"]
    assert nowe[0]["tresc"] == "Sobota 10:00" and nowe[0]["entry_id"] == "e1" and nowe[0]["uczen"] == "Ola Kowalska"
    zm = _zdarzenia(hass, sensor.EVENT_OGLOSZENIE_ZMIENIONE)
    assert len(zm) == 1 and zm[0]["poprzednia_tresc"] == "Zapraszamy o 17" and zm[0]["wersja"] == 2

    klient.ogloszenia = [_ogloszenie("Dzien otwarty", "Sobota 10:00", "2026-10-16")]
    odswiez(k)
    odswiez(k)
    odswiez(k)  # kolejne braki nie dublują zdarzenia
    us = _zdarzenia(hass, sensor.EVENT_OGLOSZENIE_USUNIETE)
    assert [z["tytul"] for z in us] == ["Zebranie"] and us[0]["tresc"] == "Zapraszamy o 18"

    archiwum = k.pobierz_ogloszenia()["ogloszenia"]
    assert [w["tytul"] for w in archiwum] == ["Dzien otwarty", "Zebranie"]  # usuniete zostaje w archiwum
    assert [v["tresc"] for v in archiwum[1]["wersje"]] == ["Zapraszamy o 17", "Zapraszamy o 18"]
    assert archiwum[1]["usuniete_z_librusa"]
    assert k.data["ogloszenia"]["usuniete_z_librusa"] == 1


def test_ogloszenia_blad_pobrania_nie_oznacza_usuniecia(koordynator):
    k, klient, hass = koordynator
    klient.ogloszenia = [_ogloszenie()]
    odswiez(k)
    klient.ogloszenia_ok = False
    for _ in range(4):
        odswiez(k)
    assert _zdarzenia(hass, sensor.EVENT_OGLOSZENIE_USUNIETE) == []
    assert k.pobierz_ogloszenia()["ogloszenia"][0]["usuniete_z_librusa"] is None


def test_ogloszenia_archiwum_przetrwa_restart_i_nie_jest_przycinane(koordynator):
    import json
    k, klient, _ = koordynator
    klient.ogloszenia = [_ogloszenie()]
    odswiez(k)
    zapisane = json.loads(json.dumps(k._ogloszenia_store.zapisane))
    assert zapisane["zaladowane"] is True and len(zapisane["ogloszenia"]) == 1

    klient.ogloszenia = [_ogloszenie("Nowe", "Tresc", "2026-10-20")]
    _ha_stub.Store.wczytane_wg_klucza = {k._ogloszenia_store.key: zapisane}
    k2 = _nowy_koordynator(klient)
    odswiez(k2)
    assert [z["tytul"] for z in _zdarzenia(k2.hass, sensor.EVENT_NOWE_OGLOSZENIE)] == ["Nowe"]
    assert {w["tytul"] for w in k2.pobierz_ogloszenia()["ogloszenia"]} == {"Zebranie", "Nowe"}
    assert len(k2._ogloszenia_store.zapisane["ogloszenia"]) == 2


def test_ogloszenia_nieczytelny_store_wstrzymuje_zapis(koordynator, monkeypatch):
    k, klient, _ = koordynator

    async def zepsuty(self):
        raise ValueError("uszkodzony JSON")

    monkeypatch.setattr(_ha_stub.Store, "async_load", zepsuty, raising=True)
    klient.ogloszenia = [_ogloszenie()]
    try:
        odswiez(k)
    except Exception:
        pass  # inne Store tez sa zepsute; liczy sie archiwum ogloszen
    assert k._ogloszenia_store.zapisane is None


# ------------------------------------------- konto bez modulu ocen i przejscie do szkoly

def _ocena(przedmiot, dzien):
    return {"subject": przedmiot, "grade": "5", "date": f"2026-10-{dzien:02d}", "category": "T",
            "teacher": "X", "semester": 2, "type": "numeric", "weight": 1, "counts": True,
            "comment": "", "improves": []}


class KlientPrzedszkolny(FakeClient):
    def __init__(self):
        super().__init__()
        self.oceny = sensor.MODUL_NIEDOSTEPNY

    async def async_get_grades(self):
        return self.oceny


def test_konto_bez_modulu_ocen_startuje_z_reszta_danych(koordynator):
    k, _, _ = koordynator
    klient = KlientPrzedszkolny()
    k = _nowy_koordynator(klient)
    data = odswiez(k)
    assert data["oceny"] == [] and data["oceny_wg_przedmiotu"] == {}
    assert data["oceny_dostepne"] is False
    assert data["zadania_norm"] and data["terminarz"]  # reszta danych jest
    assert k._seen_store.zapisane["oceny_zaladowane"] is False
    wpis = SimpleNamespace(entry_id="e1", options={}, data={})
    assert sensor.LibrusSredniaOcenSensor(k, wpis).available is False
    assert sensor.LibrusOcenySensor(k, wpis).extra_state_attributes["oceny_dostepne"] is False


def test_konto_szkolne_bez_ocen_przy_pierwszym_starcie_nadal_updatefailed(koordynator):
    k, klient, _ = koordynator

    async def brak():
        return None
    klient.async_get_grades = brak
    with pytest.raises(sensor.UpdateFailed):
        odswiez(k)


def test_konto_szkolne_ma_oceny_dostepne(koordynator):
    k, _, _ = koordynator
    data = odswiez(k)
    assert data["oceny_dostepne"] is True
    assert k._seen_store.zapisane["oceny_zaladowane"] is True
    k.hass.config_entries.async_schedule_reload.assert_not_called()


def test_przedszkole_chwilowy_blad_nie_wywraca_integracji(koordynator):
    klient = KlientPrzedszkolny()
    k = _nowy_koordynator(klient)
    odswiez(k)
    klient.oceny = None  # np. przerwa techniczna, detektor nie mial pewnosci
    data = odswiez(k)
    assert data["oceny_dostepne"] is False and data["oceny"] == []


def test_przejscie_do_szkoly_bez_lawiny_i_z_jednym_przeladowaniem(koordynator):
    klient = KlientPrzedszkolny()
    k = _nowy_koordynator(klient)
    odswiez(k)
    odswiez(k)
    klient.oceny = [_ocena("Matematyka", d) for d in range(1, 11)]
    data = odswiez(k)
    assert data["oceny_dostepne"] is True and len(data["oceny"]) == 10
    assert _zdarzenia(k.hass, sensor.EVENT_NOWA_OCENA) == []
    k.hass.config_entries.async_schedule_reload.assert_called_once_with("e1")

    klient.oceny = klient.oceny + [_ocena("Polski", 12)]
    odswiez(k)
    assert [z["przedmiot"] for z in _zdarzenia(k.hass, sensor.EVENT_NOWA_OCENA)] == ["Polski"]
    k.hass.config_entries.async_schedule_reload.assert_called_once()


def test_restart_w_przedszkolu_a_potem_oceny_sa_ciche(koordynator):
    klient = KlientPrzedszkolny()
    k = _nowy_koordynator(klient)
    odswiez(k)
    _ha_stub.Store.wczytane_wg_klucza = {k._seen_store.key: dict(k._seen_store.zapisane)}
    klient.oceny = [_ocena("Matematyka", 1), _ocena("Matematyka", 2)]
    k2 = _nowy_koordynator(klient)
    odswiez(k2)
    assert _zdarzenia(k2.hass, sensor.EVENT_NOWA_OCENA) == []


def test_stary_store_bez_flagi_ocen_oglasza_nowe_oceny_jak_dotad(koordynator):
    k, klient, _ = koordynator
    odswiez(k)
    stary = {p: v for p, v in k._seen_store.zapisane.items() if p != "oceny_zaladowane"}
    _ha_stub.Store.wczytane_wg_klucza = {k._seen_store.key: stary}
    nowa = _ocena("Fizyka", 9)

    async def oceny():
        return [nowa]
    klient.async_get_grades = oceny
    k2 = _nowy_koordynator(klient)
    odswiez(k2)
    assert [z["przedmiot"] for z in _zdarzenia(k2.hass, sensor.EVENT_NOWA_OCENA)] == ["Fizyka"]
