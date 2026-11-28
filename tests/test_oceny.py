"""Testy czystych funkcji ocen (oceny.py)."""

from _pure import load

oceny = load("oceny")


def test_komentarz_z_opisu():
    opis = "Ocena: 5\nPrzedmiot: Matematyka\nKategoria: Sprawdzian\nKomentarz: Bardzo dobra praca \nWaga: 3"
    assert oceny.komentarz_z_opisu(opis) == "Bardzo dobra praca"
    assert oceny.komentarz_z_opisu("Ocena: 4\nKategoria: Kartkówka") == ""
    assert oceny.komentarz_z_opisu(None) == ""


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
