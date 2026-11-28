"""Czyste funkcje ocen (bez zaleznosci od Home Assistant i librus_apix)."""

from __future__ import annotations

import re
from typing import Any, Optional

_KOMENTARZ_RE = re.compile(r"^\s*Komentarz:\s*(.+?)\s*$", re.MULTILINE)


def komentarz_z_opisu(opis: Any) -> str:
    """Komentarz nauczyciela z opisu (tooltipa) oceny; pusty napis, gdy go nie ma."""
    m = _KOMENTARZ_RE.search(str(opis or ""))
    return m.group(1) if m else ""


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
