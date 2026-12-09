"""Testy rozpoznawania modulu ocen po menu Synergii (konto przedszkolne vs szkolne)."""

from _pure import load

moduly = load("moduly")
HREF = moduly.HREF_OCENY
URL = "https://synergia.librus.pl/uczen/index"


def _menu(*hrefy):
    linki = "".join(f'<li><a href="{h}">x</a></li>' for h in hrefy)
    return f'<html><body><div id="graphic-menu"><ul>{linki}</ul></div></body></html>'


SZKOLA = _menu("/ogloszenia", "/moje_zadania", "/wiadomosci", "/przegladaj_oceny/uczen",
               "/przegladaj_nb/uczen", "/terminarz")
PRZEDSZKOLE = _menu("/ogloszenia", "/wiadomosci", "/terminarz", "/przegladaj_nb/uczen")


def test_konto_szkolne_ma_modul_ocen():
    assert moduly.modul_w_menu(SZKOLA, HREF, URL) is True


def test_link_do_ocen_jako_pelny_adres():
    html = _menu("/wiadomosci", "https://synergia.librus.pl/przegladaj_oceny/uczen")
    assert moduly.modul_w_menu(html, HREF, URL) is True


def test_konto_przedszkolne_bez_linku_do_ocen():
    assert moduly.modul_w_menu(PRZEDSZKOLE, HREF, URL) is False


def test_pusta_strona_to_nie_wiem():
    assert moduly.modul_w_menu("", HREF, URL) is None
    assert moduly.modul_w_menu("<html><body>Przerwa techniczna</body></html>", HREF, URL) is None


def test_przekierowanie_na_logowanie_to_nie_wiem():
    assert moduly.modul_w_menu(PRZEDSZKOLE, HREF, "https://synergia.librus.pl/loguj") is None


def test_brak_dostepu_to_nie_wiem():
    html = PRZEDSZKOLE.replace("<body>", '<body><h2 class="inside">Brak dostępu</h2>')
    assert moduly.modul_w_menu(html, HREF, URL) is None


def test_menu_bez_wiadomosci_albo_bez_innego_modulu_to_nie_wiem():
    assert moduly.modul_w_menu(_menu("/ogloszenia", "/terminarz"), HREF, URL) is None
    assert moduly.modul_w_menu(_menu("/wiadomosci"), HREF, URL) is None
