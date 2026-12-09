"""Rozpoznawanie modulow dostepnych na koncie Synergii po menu (bez zaleznosci od Home Assistant).

Konto dziecka w przedszkolu lub zerowce nie ma w Synergii sekcji "Oceny". Zeby odroznic to
od chwilowego bledu (przerwa techniczna, wygasla sesja, zmiana strony), patrzymy na menu strony
glownej. Wynik "modulu nie ma" zapada tylko wtedy, gdy strona wczytala sie poprawnie, menu ma
inne typowe moduly, a linku do danego modulu brak. Kazda watpliwosc daje None ("nie wiem"),
a wtedy integracja zachowuje sie tak jak przed ta zmiana.
"""

from typing import Optional

from bs4 import BeautifulSoup

HREF_OCENY = "/przegladaj_oceny"
HREF_WIADOMOSCI = "/wiadomosci"
# Poza wiadomosciami menu musi miec co najmniej jeden z tych modulow, by uznac je za wczytane
HREFY_INNYCH_MODULOW = ("/ogloszenia", "/terminarz", "/przegladaj_nb", "/moje_zadania")


def modul_w_menu(html: str, href_modulu: str, url: str = "") -> Optional[bool]:
    """Czy menu Synergii ma link do modulu.

    True: link jest. False: menu wczytane poprawnie (sa Wiadomosci i inny modul), linku brak.
    None: nie da sie tego stwierdzic (pusta strona, logowanie, "Brak dostepu", brak menu).
    """
    if not html or "/loguj" in (url or ""):
        return None
    soup = BeautifulSoup(html, "lxml")
    naglowek = soup.select_one("h2.inside")
    if naglowek is not None and "Brak dostępu" in naglowek.get_text():
        return None
    hrefy = [str(a.get("href") or "") for a in soup.select("a[href]")]
    if any(href_modulu in h for h in hrefy):
        return True
    ma_wiadomosci = any(HREF_WIADOMOSCI in h for h in hrefy)
    ma_inny = any(m in h for h in hrefy for m in HREFY_INNYCH_MODULOW)
    if not (ma_wiadomosci and ma_inny):
        return None
    return False
