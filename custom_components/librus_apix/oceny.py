"""Czyste funkcje ocen (bez zaleznosci od Home Assistant i librus_apix)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# Etykiety z dymka oceny w Librusie. librus_apix czasem usuwa <br/>, wiec pola potrafia sie skleic
# w jedna linie - wartosc konczy sie na nowej linii albo na poczatku kolejnej znanej etykiety.
_ETYKIETY = (
    "Ocena", "Przedmiot", "Kategoria", "Data", "Nauczyciel", "Licz do średniej", "Waga",
    "Dodał", "Dodała", "Poprawa oceny", "Komentarz", "Obszar", "Treść oceny",
)
_KONIEC = r"(?=\s*(?:" + "|".join(re.escape(e) for e in _ETYKIETY) + r")\s*:|\n|$)"
_KOMENTARZ_RE = re.compile(r"Komentarz:[ \t]*(.+?)" + _KONIEC)
_TRESC_RE = re.compile(r"Treść oceny:[ \t]*(.+?)" + _KONIEC)
_OBSZAR_RE = re.compile(r"Obszar:[ \t]*(.+?)" + _KONIEC)
_POPRAWA_RE = re.compile(r"Poprawa oceny:[ \t]*([^\s(]+)[ \t]*(?:\(([^)\n]*)\))?")


def komentarz_z_opisu(opis: Any) -> str:
    """Komentarz nauczyciela z opisu (tooltipa) oceny; pusty napis, gdy go nie ma."""
    m = _KOMENTARZ_RE.search(str(opis or ""))
    return m.group(1).strip() if m else ""


def tresc_z_opisu(opis: Any) -> str:
    """Tresc oceny opisowej ("Tresc oceny: ...") z opisu; pusty napis, gdy jej nie ma."""
    m = _TRESC_RE.search(str(opis or ""))
    return m.group(1).strip() if m else ""


def obszar_z_opisu(opis: Any) -> str:
    """Obszar oceny opisowej ("Obszar: ...") z opisu; pusty napis, gdy go nie ma."""
    m = _OBSZAR_RE.search(str(opis or ""))
    return m.group(1).strip() if m else ""


def poprawy_z_opisu(opis: Any) -> List[Dict[str, str]]:
    """Oceny poprawiane przez te ocene: [{"ocena": "1", "kategoria": "recytacja"}, ...].

    Librus wpisuje w dymku poprawy "Poprawa oceny: 1 (recytacja)"; ocena poprawiajaca
    dwie oceny ma te pare dwa razy.
    """
    return [
        {"ocena": m.group(1).strip(), "kategoria": (m.group(2) or "").strip()}
        for m in _POPRAWA_RE.finditer(str(opis or ""))
    ]


def waga_oceny(waga: Any) -> Optional[int]:
    """Waga oceny jako liczba calkowita >= 0 albo None, gdy Librus jej nie podal."""
    if isinstance(waga, bool):
        return None
    try:
        w = int(waga)
    except (TypeError, ValueError):
        return None
    return w if w >= 0 else None


def liczy_sie(wartosc: Any) -> Optional[bool]:
    """Czy ocena liczy sie do sredniej (None = nieznane, np. ocena opisowa)."""
    return wartosc if isinstance(wartosc, bool) else None
