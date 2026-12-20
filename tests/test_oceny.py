"""Testy czystych funkcji ocen (oceny.py)."""

from _pure import load

oceny = load("oceny")


def test_komentarz_z_opisu():
    opis = "Ocena: 5\nPrzedmiot: Matematyka\nKategoria: Sprawdzian\nKomentarz: Bardzo dobra praca \nWaga: 3"
    assert oceny.komentarz_z_opisu(opis) == "Bardzo dobra praca"
    assert oceny.komentarz_z_opisu("Ocena: 4\nKategoria: Kartkówka") == ""
    assert oceny.komentarz_z_opisu(None) == ""


def test_komentarz_gdy_librus_apix_skleil_linie():
    # librus_apix usuwa "<br/>", wiec kolejne pola potrafia byc w jednej linii
    opis = "Ocena: 4Kategoria: KartkówkaKomentarz: Popraw zeszytDodał: Nauczyciel"
    assert oceny.komentarz_z_opisu(opis) == "Popraw zeszyt"


def test_poprawy_z_opisu():
    assert oceny.poprawy_z_opisu("Kategoria: Sprawdzian\nPoprawa oceny: 2 (Sprawdzian)\nWaga: 3") == [
        {"ocena": "2", "kategoria": "Sprawdzian"}
    ]
    dwie = "Poprawa oceny: 1 (recytacja)Poprawa oceny: 2+ (recytacja)Komentarz: x"
    assert oceny.poprawy_z_opisu(dwie) == [
        {"ocena": "1", "kategoria": "recytacja"},
        {"ocena": "2+", "kategoria": "recytacja"},
    ]
    assert oceny.poprawy_z_opisu("Poprawa oceny: np") == [{"ocena": "np", "kategoria": ""}]
    assert oceny.poprawy_z_opisu("Ocena: 5") == []
    assert oceny.poprawy_z_opisu(None) == []


def test_waga_oceny():
    assert oceny.waga_oceny(3) == 3
    assert oceny.waga_oceny("2") == 2
    assert oceny.waga_oceny(0) == 0
    for zla in (None, "", "x", -1, True):
        assert oceny.waga_oceny(zla) is None


def test_liczy_sie():
    assert oceny.liczy_sie(True) is True
    assert oceny.liczy_sie(False) is False
    assert oceny.liczy_sie(None) is None
    assert oceny.liczy_sie("tak") is None


def test_ocena_opisowa_nowego_schematu():
    opis = ("Ocena: OO\nPrzedmiot: Plastyka\nObszar: Prace plastyczne\nData: 2026-10-02\n"
            "Nauczyciel: Kowalska Anna\nTreść oceny: Samodzielnie wykonuje prace\n"
            "Dodał: Kowalska Anna\nKomentarz: Brawo\n")
    assert oceny.tresc_z_opisu(opis) == "Samodzielnie wykonuje prace"
    assert oceny.obszar_z_opisu(opis) == "Prace plastyczne"
    assert oceny.komentarz_z_opisu(opis) == "Brawo"
    assert oceny.tresc_z_opisu("Ocena: 4") == "" and oceny.obszar_z_opisu(None) == ""
