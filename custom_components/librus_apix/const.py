"""Constants for the Librus APIX integration."""

from datetime import timedelta

DOMAIN = "librus_apix"
DEFAULT_NAME = "Librus"

# Configuration keys
CONF_USERNAME = "username"
CONF_PASSWORD = "password"

# Update intervals
SCAN_INTERVAL = timedelta(hours=2)
# Po odrzuconym logowaniu (zle haslo, brak dostepu do Synergii) nie probujemy ponownie przez 30 min
BLOKADA_LOGOWANIA_S = 30 * 60
TIMETABLE_REFRESH = timedelta(hours=4)

# Wynik pobierania ocen, gdy konto nie ma modulu ocen (np. przedszkole): menu Synergii
# wczytalo sie poprawnie, ale nie ma w nim linku do ocen. Inny od None (blad) i od [] (brak ocen).
MODUL_NIEDOSTEPNY = "modul_niedostepny"

# Typ konta w entry.data; brak klucza = konto szkolne (klasyczna Synergia)
CONF_TYP = "typ"
TYP_PRZEDSZKOLE = "przedszkole"
CONF_DZIECKO = "dziecko"  # identyfikator dziecka w nowym panelu
CONF_CIASTECZKA = "ciasteczka"
CONF_ZALOGOWANO = "zalogowano"

# Default values
DEFAULT_MESSAGES_COUNT = 10

# Dni tygodnia (niezalezne od locale procesu)
DNI_TYGODNIA_PL = [
    "poniedziałek",
    "wtorek",
    "środa",
    "czwartek",
    "piątek",
    "sobota",
    "niedziela",
]
SKROTY_DNI_PL = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"]

# Okno tygodni dostepne przez usluge pobierz_tydzien (wzgledem biezacego tygodnia)
TYDZIEN_OKNO_WSTECZ = 2
TYDZIEN_OKNO_NAPRZOD = 4
TYDZIEN_CACHE_TTL = timedelta(hours=1)

# Godzina uznawana za koniec zajec, gdy brak lekcji w planie
KONIEC_ZAJEC_DOMYSLNIE = "15:00"

# Zadania domowe
ZADANIA_WSTECZ_DNI = 7
ZADANIA_NAPRZOD_DNI = 30
ZADANIA_TRESC_HORYZONT_DNI = 7
ZADANIA_TRESC_LIMIT_NA_CYKL = 5
ZADANIA_TRESC_MAX_ZNAKOW = 300

# Najwiecej zdarzen jednego rodzaju ogloszonych w pierwszym cyklu po restarcie HA
SEEN_LIMIT_LAWINY = 20

# Szczegoly wpisow terminarza (zakres materialu): cache i limit nowych zapytan na cykl
SZCZEGOLY_TERMINARZA_TTL_S = 6 * 3600
SZCZEGOLY_TERMINARZA_LIMIT = 40

# Typy zdarzen terminarza. Kolejnosc ma znaczenie: pierwsza pasujaca regula wygrywa.
# Slowa kluczowe sa porownywane po normalizacji (male litery, bez polskich znakow).
REGULY_TYPOW = [
    ("odwolane", ["odwolan"]),
    ("dzien_wolny", ["dzien wolny", "dni wolne", "wolne od zajec", "ferie", "przerwa swiateczna", "dyrektorski", "dzien dyrektorski"]),
    ("kartkowka", ["kartkowk"]),
    ("sprawdzian", ["sprawdzian", "klasowk", "praca klasowa", "pisemn", "test"]),
    ("wycieczka", ["wycieczk", "wyjscie", "wyjazd"]),
    ("rada", ["rada pedagogiczna"]),
    ("zebranie", ["zebranie", "wywiadowk"]),
]
TYP_DOMYSLNY = "inne"

IKONY_TYPOW = {
    "sprawdzian": "📝",
    "kartkowka": "📝",
    "zadanie": "🏠",
    "odwolane": "❌",
    "dzien_wolny": "🎉",
    "wycieczka": "🚌",
    "rada": "👥",
    "zebranie": "👥",
    "inne": "📌",
}

# Typy zdarzen, ktore zawsze trafiaja na poziom dnia (nie do konkretnej lekcji)
TYPY_CALODNIOWE = {"dzien_wolny", "wycieczka", "rada", "zebranie"}
TYPY_SPRAWDZIAN = {"sprawdzian", "kartkowka"}

# Wersja integracji (zgodna z manifest.json); karta JS porownuje ja ze swoja
VERSION = "2.6.0"
