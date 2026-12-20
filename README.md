# 🎓 Librus Synergia dla Home Assistant

Integracja Home Assistant z dziennikiem **Librus Synergia**: oceny, średnie, frekwencja, terminarz, zadania domowe, wiadomości i plan lekcji w jednym miejscu, razem z gotowymi kartami Lovelace i zdarzeniami do powiadomień na telefon.

> Projekt powstał jako fork [LukMaverick/LibrusSynergiaHA](https://github.com/LukMaverick/LibrusSynergiaHA) i jest rozwijany niezależnie. Dane z Librusa pobiera biblioteka [librus-apix](https://github.com/RustySnek/librus-apix).

![HACS: custom](https://img.shields.io/badge/HACS-custom-41BDF5)
![Home Assistant 2024.8+](https://img.shields.io/badge/Home%20Assistant-2024.8%2B-03a9f4)
![3 karty Lovelace](https://img.shields.io/badge/karty%20Lovelace-3-43a047)
![13 blueprintów](https://img.shields.io/badge/blueprinty-13-ffa600)

[Instalacja](#-instalacja) · [Konfiguracja](#️-konfiguracja) · [Karty](#-karty-lovelace) · [Powiadomienia](#-powiadomienia-i-automatyzacje)

<p align="center">
  <img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-dzis.png" width="270" alt="Karta librus-card: plan lekcji na dziś">
  <img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/oceny-przedmioty.png" width="270" alt="Karta librus-oceny-card: oceny według przedmiotów">
  <img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/terminarz-agenda.png" width="270" alt="Karta librus-terminarz-card: nadchodzące zdarzenia">
</p>
<p align="center">
  <img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/frekwencja-kalendarz.png" width="270" alt="Karta librus-frekwencja-card: kalendarz nieobecności">
  <img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/frekwencja-usprawiedliwienie.png" width="270" alt="Karta librus-frekwencja-card: tekst usprawiedliwienia dla wychowawcy">
</p>
<p align="center"><sub>Mockupy kart. Wszystkie dane (dzieci, nauczyciele, oceny, ogłoszenia) są zmyślone.</sub></p>

## 🗺️ Jak to działa

![Librus Synergia → integracja Librus APIX w Home Assistant → sensory, zdarzenia i archiwum → karty i powiadomienia](https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/jak-dziala.png)

## ✨ Co potrafi

| Obszar | Szczegóły |
|--------|-----------|
| 📊 **Oceny** | oceny z podziałem na przedmioty, średnia globalna i średnie z przedmiotów (z wykresami historii) |
| 🕒 **Frekwencja** | procent frekwencji, liczba nieobecności, listy usprawiedliwionych i nieusprawiedliwionych |
| 📅 **Plan lekcji** | dziś, jutro, następna lekcja i cały tydzień, scalone ze sprawdzianami, zadaniami i zastępstwami |
| 🗓️ **Terminarz** | zdarzenia sklasyfikowane według typu (sprawdzian, kartkówka, wycieczka, dzień wolny...) |
| 🏠 **Zadania domowe** | lista z pilnością oraz sensor „do zrobienia na jutro" i „co spakować do plecaka" |
| 💬 **Uwagi nauczycieli** | pochwały i uwagi z dziennika (data, nauczyciel, treść, kategoria), liczniki i lista ostatnich wpisów |
| 📢 **Archiwum ogłoszeń** | ogłoszenia szkolne z pełną treścią zapisywane w Home Assistant na stałe: wszystkie wersje po edycji i znacznik, gdy szkoła usunie ogłoszenie z Librusa |
| 📬 **Wiadomości** | nadawca, temat, data i załączniki; treść dopiero po kliknięciu w karcie (Librus oznacza wtedy wiadomość jako przeczytaną) |
| 🔔 **Zdarzenia** | nowa ocena, wiadomość, nieobecność, uwaga lub pochwała, zadanie, wpis w terminarzu oraz nowe, zmienione i usunięte ogłoszenie, gotowe do automatyzacji |
| 📲 **Blueprinty** | gotowe powiadomienia na telefon importowane jednym kliknięciem: nowości w dzienniku, wieczorny plecak, przypomnienie przed sprawdzianem, zmiany w planie |
| 🧒 **Cztery karty** | `librus-card` (dashboard dziecka), `librus-terminarz-card`, `librus-oceny-card` (oś czasu ocen i średnie ważone) i `librus-frekwencja-card` (kalendarz nieobecności i gotowy tekst usprawiedliwienia) instalują się razem z integracją |
| 👧👦 **Wielu uczniów** | każde dziecko to osobny wpis integracji, a zdarzenia niosą imię ucznia i `entry_id` |
| 🧸 **Przedszkole i zerówka** | przedszkole w nowym panelu Librusa (eksperymentalnie): plan zajęć, ogłoszenia i wiadomości. Konto bez modułu ocen: wszystko poza ocenami. [Szczegóły](#-przedszkole-i-zerówka) |

## 📦 Instalacja

### HACS (zalecane)

[![Otwórz w HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mkrzych&repository=LibrusSynergiaHA&category=integration)

Albo ręcznie:

1. HACS → menu ⋮ → **Custom repositories**.
2. URL: `https://github.com/mkrzych/LibrusSynergiaHA` (bez `.git` na końcu), kategoria: **Integration**.
3. Znajdź **Librus Synergia HA**, zainstaluj i zrestartuj Home Assistant.

> Błąd *„is not a valid app repository"* oznacza, że w kroku 2 wybrano złą kategorię (np. AppDaemon). Musi być **Integration**.

### Ręcznie

Skopiuj `custom_components/librus_apix` do katalogu `config/custom_components/` i zrestartuj Home Assistant.

Wymagania: Home Assistant **2024.8.0** lub nowszy.

## ⚙️ Konfiguracja

1. **Ustawienia → Urządzenia i usługi → Dodaj integrację**.
2. Wyszukaj **Librus APIX**.
3. Podaj login i hasło do Librus Synergia.

Dane odświeżają się **co 2 godziny**. Pierwsze uruchomienie tylko zapamiętuje stan, więc nie dostaniesz lawiny powiadomień o starych ocenach. Zapamiętane elementy (oceny, wiadomości, zadania, terminarz, nieobecności) są zapisywane trwale, więc po restarcie Home Assistanta zdarzenia o rzeczach, które pojawiły się w Librusie w czasie przerwy, zostaną wysłane (maksymalnie 20 najnowszych danego rodzaju). Drugie dziecko dodajesz jako kolejny wpis integracji (jeden login = jeden wpis).

### 🧸 Przedszkole i zerówka

Są dwa rodzaje takich kont i integracja rozpoznaje je sama.

**Przedszkole w nowym panelu** (klasyczna Synergia odpowiada „Brak dostępu”): integracja loguje się do nowego panelu i pobiera **plan zajęć, ogłoszenia i wiadomości**. Ocen, frekwencji, uwag, zadań i terminarza takie konto nie ma, więc czujniki ocen, frekwencji, nieobecności, uwag i szczęśliwego numerka nie są tworzone. Bloki zajęć nie mają numerów lekcji, więc numery w planie nadawane są według kolejnych godzin rozpoczęcia. Ta ścieżka jest **eksperymentalna**: powstała bez dostępu do konta przedszkolnego. Jeśli coś nie działa, włącz log debug dla `custom_components.librus_apix` i dołącz go do zgłoszenia (identyfikatory dziecka są w nim zamaskowane, ale przejrzyj log przed wysłaniem). Wpis, który wcześniej kończył się błędem „Brak dostępu”, wystarczy przeładować. Gdy ten sam login dostanie klasyczną Synergię z ocenami (dziecko idzie do szkoły), po przeładowaniu wpis sam wróci na ścieżkę szkolną.

**Konto na klasycznej Synergii bez ocen** (np. zerówka): nie ma sekcji „Oceny”. Integracja rozpoznaje to po menu Synergii i działa bez ocen: `sensor.oceny` pokazuje 0 z atrybutem `oceny_dostepne: false`, `sensor.srednia_ocen` jest niedostępny, a karta ocen wyświetla „To konto nie ma w Librusie modułu ocen”. Pozostałe dane (wiadomości, terminarz, ogłoszenia, frekwencja, zadania) działają normalnie.

Brak modułu jest sprawdzany przy każdym odświeżeniu, więc gdy dziecko pójdzie do szkoły i ten sam login dostanie oceny, integracja przełączy się sama. Pierwsze pobrane oceny tylko zapamięta (bez lawiny powiadomień), przeładuje się raz, żeby utworzyć czujniki przedmiotów, a od następnego odświeżenia każda nowa ocena wyśle zdarzenie. Jeśli szkoła wyda nowy login, dodaj go jako nowy wpis integracji i usuń stary.

Dla kont szkolnych nic się nie zmienia: menu jest sprawdzane tylko wtedy, gdy pobranie ocen się nie uda, a przy każdej wątpliwości (przerwa techniczna, wygasła sesja) integracja zachowuje się jak dotąd.

## 🧩 Encje

> Identyfikatory powstają z nazw w Librusie. Jeśli Twoje wyglądają inaczej, sprawdź je w **Narzędzia deweloperskie → Stany**.

### Podstawowe

| Sensor | Stan | Uwagi |
|--------|------|-------|
| `sensor.informacje_o_uczniu` | imię i nazwisko | klasa, wychowawca, szkoła w atrybutach |
| `sensor.szczesliwy_numerek` | numer | |
| `sensor.oceny` | liczba ocen | wszystkie oceny bieżącego semestru (z wagą, „licz do średniej”, komentarzem i poprawami), atrybut `uwagi` (50 najnowszych uwag i pochwał, dla osi czasu karty), źródło `librus-oceny-card`; `oceny_dostepne: false` na koncie bez modułu ocen (przedszkole); od 2.8.0 także oceny opisowe (np. „OO”) z polami `kategoria` (obszar), `tresc` i `komentarz`, nieliczone do średnich |
| `sensor.srednia_ocen` | średnia globalna | wykres historii; niedostępny na koncie bez modułu ocen |
| `sensor.<przedmiot>` | lista ocen, np. „4, 3+, 5" | |
| `sensor.srednia_<przedmiot>` | średnia z przedmiotu | wykres historii |
| `sensor.frekwencja` | % frekwencji | atrybuty `semestr_1`, `semestr_2` |
| `sensor.nieobecnosci` | liczba nieobecności | `usprawiedliwione`, `nieusprawiedliwione`, `lista` (do 200 wpisów z tematem i semestrem), `spoznienia`, `frekwencja` (procenty), `imie`; `lista` i `spoznienia` nie trafiają do historii (recorder) |
| `sensor.uwagi_nauczycieli` | liczba wpisów | `pochwaly`, `uwagi`, `lista` (ostatnie 30, najnowsze pierwsze) |
| `sensor.wiadomosci` | liczba nieprzeczytanych | lista wiadomości w atrybutach |
| `sensor.terminarz` | liczba zdarzeń | atrybuty opisane w sekcji `librus-terminarz-card` |
| `sensor.sprawdziany` | sprawdziany i kartkówki w ciągu 7 dni | pod odznaki i automatyzacje |
| `sensor.zadania` | liczba zadań (bez przeterminowanych) | |

### Plan lekcji i zadania (od v1.3.0)

Te sensory mają stałe nazwy `sensor.librus_<imię>_...`, gdzie `<imię>` to imię ucznia (np. `ola`).

| Sensor | Stan | Najważniejsze atrybuty |
|--------|------|------------------------|
| `..._plan_dzis` | zakres godzin („08:00–14:30") lub „Wolne" | `lekcje`, `przedmioty`, `liczba_sprawdzianow`, `wydarzenia_dnia`, `dzien_wolny` |
| `..._plan_jutro` | jak wyżej, dla najbliższego dnia nauki | dodatkowo `data`, `dzien`, `czy_jutro` |
| `..._nastepna_lekcja` | przedmiot trwającej lub najbliższej lekcji | `od`, `do`, `sala`, `nauczyciel`, `trwa`, `sprawdzian` |
| `..._plan_tygodnia` | zakres dat („12.10–18.10") | `dni`, `numery_lekcji`, `godziny`, `entry_id` |
| `..._do_zrobienia_jutro` | liczba zadań i sprawdzianów | `zadania`, `sprawdziany`, `przedmioty_do_spakowania`, `data` |
| `..._zadania_otwarte` | liczba zadań od dziś | `zadania` (z `pilnosc`, `tresc`), `liczba_dzis`, `liczba_jutro`, `po_terminie` |
| `..._ogloszenia` | liczba ogłoszeń w archiwum | `aktywne`, `usuniete_z_librusa`, `edytowane`, `najnowsze` (5 tytułów), `ostatnia_synchronizacja`, `entry_id` |

`plan_tygodnia` pokazuje najbliższy tydzień nauki, a od piątku po ostatniej lekcji (i w weekend) tydzień **następny**. Lekcje mają znaczniki: 📝 sprawdzian, 🏠 zadanie, ⚠ zastępstwo, ❌ odwołanie. Wycieczki, rady pedagogiczne i dni wolne trafiają do `wydarzenia_dnia`.

### Usługa `librus_apix.pobierz_tydzien`

Zwraca plan wybranego tygodnia scalony z terminarzem i zadaniami (`entry_id` znajdziesz w atrybutach `plan_tygodnia`). Bieżący i następny tydzień pochodzą z danych integracji, pozostałe są pobierane z Librusa i trzymane w pamięci przez godzinę. Z usługi korzysta karta przy przełączaniu tygodni.

### Archiwum ogłoszeń szkolnych

Szkoła może zmienić albo usunąć ogłoszenie w Librusie. Integracja zapisuje każde pobrane ogłoszenie w Home Assistant (plik `.storage/librus_apix_<entry_id>_ogloszenia`) i niczego z tego archiwum nie kasuje:

- **edycja treści** dopisuje nową wersję, a poprzednie zostają z datami, kiedy były widoczne w Librusie;
- **usunięcie z Librusa** nie usuwa wpisu, tylko dodaje znacznik `usuniete_z_librusa` z datą. Żeby chwilowy błąd Librusa nie dał fałszywego alarmu, ogłoszenie musi zniknąć w dwóch kolejnych udanych pobraniach. Nieudane pobranie niczego nie oznacza;
- archiwum przetrwa restart, aktualizację i usunięcie integracji. Plik trafia do zwykłej kopii zapasowej Home Assistanta, więc przy ważnych sprawach warto ją mieć;
- przy pierwszym uruchomieniu wszystkie obecne ogłoszenia trafiają do archiwum bez powiadomień.

Archiwum zawiera to, co integracja zdążyła pobrać (co 2 godziny). Ogłoszenie dodane i usunięte między odświeżeniami nie zostanie złapane.

Pełne archiwum (treść i wszystkie wersje) zwraca usługa `librus_apix.pobierz_ogloszenia` z parametrem `entry_id` (z atrybutów sensora `..._ogloszenia`). Korzysta z niej widok `ogloszenia` karty. Sensor trzyma w atrybutach tylko liczniki i kilka tytułów, żeby długie treści nie puchły w bazie historii.

## 🧒 Karty Lovelace

Wszystkie karty są częścią integracji, więc nie trzeba niczego dodatkowo instalować z HACS. W trybie *storage* integracja sama dodaje je do zasobów dashboardów (po aktualizacji odśwież stronę: Ctrl+Shift+R). W trybie YAML:

```yaml
lovelace:
  resources:
    - url: /librus_apix_static/librus-card.js
      type: module
    - url: /librus_apix_static/librus-terminarz-card.js
      type: module
    - url: /librus_apix_static/librus-oceny-card.js
      type: module
    - url: /librus_apix_static/librus-frekwencja-card.js
      type: module
```

### `librus-card`: dashboard dziecka

Sześć widoków (`widok:`): `dzis`, `jutro`, `tydzien`, `zadania`, `plecak` i `ogloszenia`. Obok definicji YAML widać, czego się po niej spodziewać. Dane na obrazkach są zmyślone, a kolory tła zależą od motywu.

#### 🔴 `dzis`: plan na dziś, także dla kilkorga dzieci

Trwająca lekcja jest obrysowana, sprawdziany i zadania widać przy lekcji, a okienka są zaznaczone. Przełącznik dzieci pojawia się, gdy w `uczniowie` jest więcej niż jedno, i zapamiętuje wybór na urządzeniu.

<table>
<tr>
<td valign="top">

```yaml
type: custom:librus-card
widok: dzis
uczniowie:
  - slug: ola
    nazwa: Ola
    numerek: sensor.szczesliwy_numerek   # opcjonalnie
    numer_w_dzienniku: 7                  # opcjonalnie: podświetla szczęśliwy numerek
  - slug: tomek
przedmioty:                               # opcjonalne nadpisania wyglądu
  Matematyka: { emoji: "🔢", kolor: "210 70% 55%" }
```

</td>
<td valign="top" width="400"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-dzis.png" width="360" alt="Widok dzis"></td>
</tr>
</table>

#### 🟠 `jutro`: kartka na jutro

Widok ma przełącznik **🔴 Dziś / 🟠 Jutro**. Do godziny 12:00 domyślnie pokazuje dziś (plan z oznaczeniem trwającej lekcji), od 12:00 „kartkę na jutro": plan lekcji, sprawdziany, zadania i przedmioty do spakowania. W piątek, sobotę i niedzielę „jutro" to poniedziałek (także gdy jest wolny, wtedy z powodem, np. świętem). Ręczny wybór przełącznika wygrywa z godziną do odświeżenia strony.

<table>
<tr>
<td valign="top">

```yaml
type: custom:librus-card
widok: jutro
slug: ola
```

</td>
<td valign="top" width="400"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-jutro.png" width="360" alt="Widok jutro"></td>
</tr>
</table>

#### 📅 `tydzien`: cały tydzień

Strzałki ◀ Teraz ▶ pozwalają zajrzeć 2 tygodnie wstecz i 4 w przód.

<table>
<tr>
<td valign="top">

```yaml
type: custom:librus-card
widok: tydzien
slug: ola              # imię z identyfikatorów sensor.librus_ola_*
```

</td>
<td valign="top" width="400"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-tydzien.png" width="360" alt="Widok tydzien"></td>
</tr>
</table>

#### 📚 `zadania`: kolory pilności

<table>
<tr>
<td valign="top">

```yaml
type: custom:librus-card
widok: zadania
slug: ola
```

</td>
<td valign="top" width="400"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-zadania.png" width="360" alt="Widok zadania"></td>
</tr>
</table>

#### 🎒 `plecak`: co spakować

Przedmioty oraz zadania i sprawdziany na następny dzień nauki.

<table>
<tr>
<td valign="top">

```yaml
type: custom:librus-card
widok: plecak
slug: ola
```

</td>
<td valign="top" width="400"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-plecak.png" width="360" alt="Widok plecak"></td>
</tr>
</table>

#### 📢 `ogloszenia`: archiwum ogłoszeń

Rozwiń ogłoszenie, by zobaczyć treść i poprzednie wersje. Ogłoszenia usunięte z Librusa są domyślnie ukryte; przycisk **🗑️ Pokaż usunięte** wyświetla je z czerwonym paskiem i datą usunięcia (tak jak na obrazku).

<table>
<tr>
<td valign="top">

```yaml
type: custom:librus-card
widok: ogloszenia
slug: ola
```

</td>
<td valign="top" width="400"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/karta-ogloszenia.png" width="360" alt="Widok ogloszenia"></td>
</tr>
</table>

#### 📬 `wiadomosci`: czytanie po kliknięciu

```yaml
type: custom:librus-card
widok: wiadomosci
slug: ola
```

Lista ostatnich 10 wiadomości. Treść jest pobierana dopiero po rozwinięciu wiadomości i zostaje tylko w pamięci przeglądarki. **Librus oznacza wtedy wiadomość jako przeczytaną** i nie da się tego cofnąć z Home Assistanta. Na koncie przedszkolnym czytanie treści jest eksperymentalne.

### `librus-terminarz-card`

Terminarz pogrupowany po dniach (Dziś / Jutro / Środa, 14 paź), z ikonami typów, wyróżnionymi sprawdzianami, filtrami, podsumowaniem „2 sprawdziany w ciągu 7 dni" i widokiem miesiąca. Ma edytor wizualny.

<table>
<tr>
<td valign="top" align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/terminarz-agenda.png" width="390" alt="Terminarz, widok agenda"><br><sub><code>widok: agenda</code></sub></td>
<td valign="top" align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/terminarz-miesiac.png" width="390" alt="Terminarz, widok miesiac"><br><sub><code>widok: miesiac</code></sub></td>
</tr>
</table>

```yaml
type: custom:librus-terminarz-card
entity: sensor.terminarz       # puste = wykryj automatycznie
tytul: Terminarz
widok: agenda                  # agenda | miesiac
dni: 30                        # horyzont agendy
typy: [sprawdzian, kartkowka]  # opcjonalnie: sprawdzian, kartkowka, dzien_wolny, wycieczka, odwolane, rada, zebranie, inne
filtry: true
kompakt: false                 # jedna linia na zdarzenie
pokaz_opis: true
pokaz_nauczyciela: false
max_zdarzen: 0                 # 0 = bez limitu
```

Pełny opis wpisu karta bierze ze strony szczegółów wpisu w Librusie (jedno zapytanie na wpis, wynik trzymany 6 godzin, najwyżej 40 nowych zapytań na odświeżenie), więc po restarcie pełne opisy mogą pojawić się dopiero po kilku odświeżeniach. Wpisy bez własnej podstrony mają tylko krótki opis z listy.

Jedna karta obsługuje jednego ucznia (jedną encję). Dla kilku dzieci dodaj osobne karty z różnym `entity`.

Atrybuty `sensor.terminarz` (oprócz `zdarzenia`, `liczba_zdarzen`, `typy`): w każdym zdarzeniu `typ`, `ikona`, `wazne`, `dni_do`, `dzien_tygodnia`, `nauczyciel`, `opis`, `dodano` (czas dodania wpisu w Librusie, `RRRR-MM-DD GG:MM:SS`), a na poziomie sensora `typy_zdarzen`, `liczba_sprawdzianow_7_dni`, `najblizszy_sprawdzian`, `zakres_do`.

### `librus-oceny-card`

Oceny w dwóch trybach przełączanych u góry karty:

- **🕒 Oś czasu**: oceny od najnowszej, pogrupowane po dniach (Dziś / Wczoraj / Poniedziałek 23.11), z kategorią („za co”), wagą i oznaczeniem nowych. W osi są też **uwagi i pochwały nauczycieli** (⚠️ / 👍 / 💬, rozwijane po dotknięciu), a negatywna uwaga zaznacza dzień na czerwono. Pasek filtrów ma „Wszystkie", przedmioty (tylko oceny przedmiotu) i **💬 Uwagi** (tylko uwagi). Dotknięcie oceny pokazuje nauczyciela, datę, wagę i komentarz. Podsumowanie u góry: liczba ocen i średnia z ostatnich 7 dni oraz ostrzeżenie o ocenach 1–2.
- **📚 Przedmioty**: każdy przedmiot ze średnią ważoną, strzałką trendu (ostatnie 30 dni wobec całego semestru) i ocenami w kolejności dodania. Przedmioty poniżej progu są na górze z odznaką „zagrożenie”. Po rozwinięciu: wykres średniej narastająco (dotknij kropki, by zobaczyć ocenę), podpowiedź „ile potrzeba ze sprawdzianu, żeby podnieść średnią” i lista ocen.

Poprawione oceny są oznaczone jak w Librusie: w widoku przedmiotów stara i nowa ocena stoją razem w ramce (przekreślona 2 → 4), a na liście przy poprawie widać „Poprawa oceny 2”, a przy starej ocenie „poprawiona na 4”.

Kolory ocen: 1–2 czerwone, 3 pomarańczowe, 4 jasnozielone, 5–6 zielone, oceny nieliczone do średniej (np. „np”, „bz”) szare z przerywaną ramką. Większa odznaka oznacza wyższą wagę. Karta korzysta z kolorów motywu Home Assistanta i tych samych kolorów przedmiotów co `librus-card`. Ma edytor wizualny.

<table>
<tr>
<td valign="top" align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/oceny-os.png" width="390" alt="Oceny, oś czasu"><br><sub><code>widok: os</code></sub></td>
<td valign="top" align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/oceny-przedmioty.png" width="390" alt="Oceny, przedmioty"><br><sub><code>widok: przedmioty</code></sub></td>
</tr>
</table>

```yaml
type: custom:librus-oceny-card
entity: sensor.oceny     # puste = wykryj automatycznie
tytul: Oceny
widok: os                # widok startowy: os | przedmioty
prog: 3                  # średnia poniżej progu = ostrzeżenie „zagrożenie”
plus: 0.5                # 4+ = 4,5
minus: 0.25              # 4- = 3,75
dni_nowe: 2              # ile dni ocena jest oznaczona jako nowa
limit: 20                # ocen na osi czasu przed „Pokaż starsze” (0 = wszystkie)
przedmioty:              # opcjonalne nadpisania wyglądu (jak w librus-card)
  Matematyka: { emoji: "🔢", kolor: "210 70% 55%" }
```

**Na telefonie** najlepiej sprawdza się osobna zakładka dashboardu w trybie *Panel* (jedna karta na cały ekran): karta ma jedną kolumnę, duże pola do dotknięcia i nie wymaga przewijania w poziomie (poza paskiem przedmiotów). Na szerokim ekranie przedmioty układają się w 2–3 kolumny.

```yaml
views:
  - title: Oceny
    path: oceny
    icon: mdi:school
    type: panel
    cards:
      - type: custom:librus-oceny-card
        entity: sensor.oceny
```

Średnia ważona liczy tylko oceny liczbowe z „Licz do średniej: tak”. Ocena bez podanej wagi liczy się z wagą 1, więc w szkołach bez średniej ważonej wychodzi zwykła średnia. Sposób liczenia plusów i minusów różni się między szkołami, dlatego można go ustawić (`plus`, `minus`). Wynik karty jest orientacyjny: wiążąca jest średnia w Librusie.

Jedna karta pokazuje jednego ucznia. Dla kilkorga dzieci dodaj osobne karty z różnym `entity` (zwykle `sensor.oceny`, `sensor.oceny_2`...).

Karta czyta atrybut `oceny_wg_przedmiotu` sensora `sensor.oceny`: dla każdego przedmiotu listę ocen z polami `ocena`, `data`, `kategoria`, `nauczyciel`, `waga`, `liczy_sie`, `komentarz`, `poprawa` (lista poprawianych ocen: `ocena` i `kategoria`), `semestr`, `jest_nowa`. Integracja pobiera oceny bieżącego semestru.

### `librus-frekwencja-card`

Frekwencja i nieobecności w jednej karcie. U góry pierścień z procentem frekwencji (zielony, żółty albo czerwony według progów), liczniki dni nieusprawiedliwionych, usprawiedliwionych i spóźnień oraz przełącznik semestru. Pasek ostrzeżenia mówi, ile dni czeka na usprawiedliwienie. Trzy widoki:

- **📅 Kalendarz**: miesiąc z kolorowymi kropkami (czerwona nieusprawiedliwiona, zielona usprawiedliwiona, żółta spóźnienie). Dotknięcie dnia pokazuje lekcje, przedmioty, nauczycieli i tematy.
- **📋 Lista**: dni od najnowszego. Cały dzień nieobecności to jedna pozycja („Cały dzień, 7 lekcji”), dzień częściowy pokazuje lekcje zgrupowane po przedmiocie.
- **📚 Przedmioty**: z którego przedmiotu jest najwięcej nieobecności, jako poziome paski.

<table>
<tr>
<td valign="top" align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/frekwencja-kalendarz.png" width="390" alt="Frekwencja, kalendarz"><br><sub><code>widok: kalendarz</code></sub></td>
<td valign="top" align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/frekwencja-usprawiedliwienie.png" width="390" alt="Frekwencja, usprawiedliwienie dla wychowawcy"><br><sub>generator usprawiedliwienia (pod widokami)</sub></td>
</tr>
</table>

**✉️ Usprawiedliwienie dla wychowawcy.** Pod widokami karta składa gotowy e-mail z nieusprawiedliwionych dni i daje dwa przyciski: kopiuj treść i kopiuj temat. Tekst jest neutralny płciowo i nie zwraca się do nikogo z imienia:

> Dzień dobry,
>
> uprzejmie proszę o usprawiedliwienie nieobecności mojego dziecka (Ola) w dniach od 08.12.2026 do 14.12.2026 oraz 16.12.2026 (lekcje 3–5). Przyczyną nieobecności była choroba.
>
> Z poważaniem
> [imię i nazwisko rodzica]

Jeden e-mail obsługuje dowolny zestaw dni:

- Dni następujące po sobie łączą się w zakres „od … do …”, a **weekend nie przerywa serii** (piątek i poniedziałek są sąsiednie).
- Rozrzucone dni lub kilka serii łączy słowo „oraz”. Dni zaznaczone są domyślnie wszystkie, możesz odznaczyć niepotrzebne.
- Pojedynczy dzień z kilkoma lekcjami dostaje dopisek „(lekcje 3–5)”. Dzień z co najmniej 6 lekcjami nieobecności liczy się jako cały.
- Przyczynę wybierasz chipem: choroba, wizyta lekarska, sprawy rodzinne albo bez przyczyny.
- Karta nie zna ferii ani dni wolnych od zajęć. Jeśli taki dzień wypadnie w środku choroby, seria rozpadnie się na dwa zakresy, które i tak trafią do jednego e-maila.
- Gdy schowek jest zablokowany (np. strona po http w aplikacji mobilnej), zaznacz tekst w polu i skopiuj go ręcznie: pole jest zawsze widoczne.

```yaml
type: custom:librus-frekwencja-card
entity: sensor.nieobecnosci   # puste = wykryj automatycznie
# entities: [sensor.nieobecnosci, sensor.nieobecnosci_2]   # kilkoro dzieci: przełącznik z imionami
tytul: Frekwencja             # puste = „Frekwencja: imię”
widok: kalendarz              # widok startowy: kalendarz | lista | przedmioty
prog_dobry: 90                # od tego procenta pierścień jest zielony
prog_ostrzezenie: 80          # od tego żółty, poniżej czerwony
usprawiedliwienie: true       # false ukrywa generator tekstu
przyczyna: choroba            # domyślna: choroba | lekarz | rodzina | brak
podpis: "Anna Nowak"          # puste = „[imię i nazwisko rodzica]” do uzupełnienia
# szablon: "Dzień dobry,\n\nproszę o usprawiedliwienie{dziecko} {dni}.{przyczyna}\n\n{podpis}"
```

#### Dodanie karty do dashboardu

Karta instaluje się razem z integracją, więc po aktualizacji wystarczy odświeżyć stronę (Ctrl+Shift+R).

**Z poziomu interfejsu:** otwórz dashboard, wybierz ⋮ → *Edytuj dashboard* → *Dodaj kartę* i wyszukaj **„Librus – frekwencja”**. Edytor wizualny pozwala ustawić widok startowy, progi kolorów, domyślną przyczynę i podpis. Pole `entity` możesz zostawić puste: karta sama znajdzie sensor Nieobecności.

**Z poziomu YAML** (edytor surowej konfiguracji dashboardu albo ręczne dodanie karty):

```yaml
type: custom:librus-frekwencja-card
entity: sensor.nieobecnosci
```

Pełna zakładka dashboardu w trybie *Panel* (jedna karta na cały ekran, najwygodniejsza na telefonie):

```yaml
views:
  - title: Frekwencja
    path: frekwencja
    icon: mdi:calendar-check
    type: panel
    cards:
      - type: custom:librus-frekwencja-card
        entity: sensor.nieobecnosci
        podpis: "Anna Nowak"
```

Kilkoro dzieci w jednej karcie (przełącznik z imionami; każdy login to osobny wpis integracji, więc osobny sensor):

```yaml
type: custom:librus-frekwencja-card
entities:
  - sensor.nieobecnosci
  - sensor.nieobecnosci_2
podpis: "Anna Nowak"
```

Albo osobne karty obok siebie, każda z innym `entity`:

```yaml
type: horizontal-stack
cards:
  - type: custom:librus-frekwencja-card
    entity: sensor.nieobecnosci
  - type: custom:librus-frekwencja-card
    entity: sensor.nieobecnosci_2
```

Dokładną nazwę sensora znajdziesz w *Narzędzia deweloperskie → Stany* (szukaj `nieobecnosci`). Jeśli karta pokazuje „Nie znaleziono sensora Nieobecności”, wpisz `entity` ręcznie.

Własny `szablon` może używać znaczników `{dziecko}`, `{dni}` (razem z „w dniu” albo „w dniach”), `{przyczyna}` i `{podpis}`. Karta czyta atrybuty `sensor.nieobecnosci` (`lista`, `spoznienia`, `frekwencja`, `imie`), więc nie potrzebuje osobnej encji. Konta przedszkolne nie mają frekwencji i nie mają tego sensora, więc karta pokaże tam komunikat o braku encji.

### Podgląd bez Home Assistanta

W katalogu repozytorium uruchom `python3 -m http.server` i otwórz `/custom_components/librus_apix/frontend/demo.html`, `demo-terminarz.html`, `demo-oceny.html` lub `demo-frekwencja.html` (dane w demach są zmyślone).

### Prostsze karty z wbudowanych elementów

Nie chcesz kart z integracji? Te cztery definicje używają tylko elementów wbudowanych w Home Assistanta. Tak mniej więcej wyglądają razem (od góry w kolejności jak niżej):

<p align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/proste-karty.png" width="360" alt="Karty entities, gauge i markdown"></p>

Oceny i średnie:

```yaml
type: entities
title: "📚 Oceny"
entities:
  - sensor.srednia_ocen
  - sensor.oceny
  - sensor.szczesliwy_numerek
```

Średnia z przedmiotu:

```yaml
type: gauge
entity: sensor.srednia_matematyka
name: Matematyka
min: 1
max: 6
severity: { green: 4.5, yellow: 3, red: 0 }
```

Ostatnie wiadomości (markdown, bez dodatkowych kart):

```yaml
type: markdown
title: 📬 Wiadomości
content: >
  {% for w in (state_attr('sensor.wiadomosci', 'wiadomosci') or [])[:5] %}
  {{ '🔴' if w.nieprzeczytana else '⚪' }} **{{ w.temat }}**{{ ' 📎' if w.ma_zalacznik }}
  {{ w.nadawca }} · {{ w.data }}

  {% endfor %}
```

Plan tygodnia jako tabela (plan awaryjny bez karty):

```yaml
type: markdown
content: >
  {% set s = 'sensor.librus_ola_plan_tygodnia' %}
  {% set dni = state_attr(s, 'dni') or [] %}
  ### 📅 {{ states(s) }}
  | Nr |{% for d in dni[:5] %} {{ d.skrot }} {{ d.data[8:] }}.{{ d.data[5:7] }}{{ ' 🎉' if d.dzien_wolny }} |{% endfor %}
  |---|{% for d in dni[:5] %}---|{% endfor %}
  {% for n in state_attr(s, 'numery_lekcji') or [] -%}
  | **{{ n }}** |{% for d in dni[:5] -%}
  {%- set l = d.lekcje | selectattr('numer', 'eq', n) | list | first | default(none) -%}
  {%- if l %} {{ '~~' if l.odwolana }}{{ l.przedmiot[:12] }}{{ '~~ ❌' if l.odwolana }}{{ ' ⚠' if l.zastepstwo }}{{ ' 📝' if l.sprawdzian }}{{ ' 🏠' if l.zadania }}{% endif %} |
  {%- endfor %}
  {% endfor %}
```

## 🔔 Powiadomienia i automatyzacje

### Gotowe blueprinty (najprościej)

<p align="center"><img src="https://raw.githubusercontent.com/mkrzych/LibrusSynergiaHA/main/docs/img/powiadomienia.png" width="360" alt="Przykładowe powiadomienia na telefonie"></p>

Blueprint to gotowa automatyzacja, w której wybierasz tylko telefon i kilka opcji, bez pisania YAML-a. Kliknij **Importuj blueprint**, potwierdź w Home Assistancie, a potem **Ustawienia → Automatyzacje i sceny → Dodaj automatyzację** i wybierz Librus z listy blueprintów.

| Blueprint | Co robi | Import |
|-----------|---------|--------|
| **Nowości w dzienniku** | ocena, wiadomość, nieobecność, uwaga lub pochwała, zadanie, wpis w terminarzu, ogłoszenie (nowe, zmienione, usunięte); filtr po dziecku, wybór rodzajów, opcjonalnie tylko niskie oceny | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fpowiadomienia_zdarzenia.yaml) |
| **Wieczorny plecak** | o ustalonej godzinie: przedmioty do spakowania, zadania i sprawdziany na następny dzień nauki (w dni wolne cisza) | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fwieczorny_plecak.yaml) |
| **Przed sprawdzianem** | przypomnienie o sprawdzianach i kartkówkach za wybraną liczbę dni (domyślnie jutro) | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fdzien_przed_sprawdzianem.yaml) |
| **Zmiany w planie** | rano: lekcje odwołane i zastępstwa na dziś | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fzmiany_w_planie.yaml) |
| **Pobudka według planu** | światło, muzyka lub rolety na wybrany czas przed pierwszą lekcją | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fpobudka_z_planu.yaml) |
| **Poranny komunikat** | głośnik czyta godziny, przedmioty, sprawdziany i szczęśliwy numerek | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fporanny_komunikat.yaml) |
| **Odbiór ze szkoły** | powiadomienie przed końcem ostatniej lekcji | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fodbior_ze_szkoly.yaml) |
| **Szczęśliwy numerek** | tylko gdy wypadnie numer Twojego dziecka | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fszczesliwy_numerek.yaml) |
| **Spadek średniej** | średnia z przedmiotu spadła poniżej progu | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fspadek_sredniej.yaml) |
| **Niska frekwencja** | frekwencja spadła poniżej progu | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fniska_frekwencja.yaml) |
| **Podsumowanie tygodnia** | oceny i nieobecności z 7 dni oraz nadchodzące sprawdziany | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fpodsumowanie_tygodnia.yaml) |
| **Terminarz do kalendarza** | nowe wpisy z terminarza jako wydarzenia całodniowe | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fterminarz_do_kalendarza.yaml) |
| **Kontrola synchronizacji** | alert, gdy od kilku godzin nie ma nowych danych z Librusa | [![Importuj blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fmkrzych%2FLibrusSynergiaHA%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Flibrus_apix%2Fkontrola_synchronizacji.yaml) |

- W blueprintach z powiadomieniami telefon wybierasz z listy urządzeń z aplikacją Home Assistant, nie trzeba znać nazwy usługi `notify.mobile_app_...`.
- Blueprint „Nowości w dzienniku" reaguje na zdarzenia z tabeli poniżej. W polu **Tylko to dziecko** wpisz imię i nazwisko jak w sensorze „Informacje o uczniu" albo zostaw puste. Pole **Oceny tylko do progu** pozwala dostawać tylko niskie oceny: przy progu 3 przyjdą 1, 2+ i 3, ale nie 3+ (plus liczy się jako +0,5, minus jako −0,25), a oceny nieliczbowe, np. „np", są pomijane.
- Blueprinty czytające sensory (plan, terminarz, oceny itd.) obsługują zwykle jedno dziecko na automatyzację, więc przy dwójce dzieci utwórz po jednej dla każdego. Spadek średniej i niska frekwencja przyjmują kilka sensorów naraz.
- Poranny komunikat wymaga skonfigurowanej syntezy mowy (TTS), a terminarz do kalendarza kalendarza, który pozwala dodawać wydarzenia.
- Dane odświeżają się co 2 godziny, więc zmiana w planie wpisana w Librusie po godzinie z blueprintu „Zmiany w planie" dotrze dopiero przy następnym odświeżeniu.
- Importowane są wersje z gałęzi `main`. Pliki znajdziesz w katalogu [`blueprints/automation/librus_apix`](blueprints/automation/librus_apix).

### Własne automatyzacje na zdarzeniach

Integracja wysyła zdarzenia Home Assistant przy każdym odświeżeniu danych. Możesz je przetestować bez czekania: **Narzędzia deweloperskie → Zdarzenia**, wpisz nazwę zdarzenia i dane, kliknij **Wyślij zdarzenie**.

| Zdarzenie | Dane |
|-----------|------|
| `librus_apix_nowa_ocena` | `przedmiot`, `ocena`, `data`, `kategoria`, `nauczyciel`, `uczen`, `entry_id` |
| `librus_apix_nowa_wiadomosc` | `nadawca`, `temat`, `data`, `ma_zalacznik`, `uczen`, `entry_id` |
| `librus_apix_nowa_nieobecnosc` | `data`, `przedmiot`, `numer_lekcji`, `typ`, `usprawiedliwiona`, `nauczyciel`, `temat`, `uczen`, `entry_id` |
| `librus_apix_nowa_uwaga` | `tresc`, `data`, `nauczyciel`, `typ` (`pochwala` / `uwaga` / `informacja`), `rodzaj`, `kategoria`, `uczen`, `entry_id` |
| `librus_apix_nowe_zadanie` | `przedmiot`, `kategoria`, `termin`, `nauczyciel`, `uczen`, `entry_id`, a także `id`, `termin_iso`, `dni_do`, `pilnosc`, `tresc`, `dzien_tygodnia_terminu` |
| `librus_apix_nowe_zdarzenie` | `data`, `tytul`, `przedmiot`, `godzina`, `dodano` (może być puste, gdy szczegóły wpisu nie zdążyły się pobrać), `typ`, `wazne`, `uczen`, `entry_id` |
| `librus_apix_nowe_ogloszenie` | `id`, `tytul`, `autor`, `data`, `tresc`, `wersja`, `uczen`, `entry_id` |
| `librus_apix_ogloszenie_zmienione` | jak wyżej oraz `poprzednia_tresc` |
| `librus_apix_ogloszenie_usuniete` | jak `nowe_ogloszenie` (ostatnia znana treść) |

Nieobecność oznacza wpisy `nb` i `u` w dzienniku. Spóźnienia i zwolnienia jej nie wywołują, a samo usprawiedliwienie wcześniejszej nieobecności nie jest nową nieobecnością.

Uwagi nie mają w Librusie identyfikatora, więc rozpoznajemy je po dacie, nauczycielu i treści. Dwa identyczne wpisy z tego samego dnia są traktowane jako osobne.

### Nowa pochwała lub uwaga

```yaml
automation:
  - alias: "Librus: uwaga lub pochwała"
    trigger:
      platform: event
      event_type: librus_apix_nowa_uwaga
    action:
      - service: notify.mobile_app_TWOJ_TELEFON
        data:
          title: "{{ '👏' if trigger.event.data.typ == 'pochwala' else '⚠️' }} {{ trigger.event.data.uczen }}"
          message: "{{ trigger.event.data.nauczyciel }}: {{ trigger.event.data.tresc }}"
```

### Nowa ocena (dla wszystkich dzieci)

```yaml
automation:
  - alias: "Librus: nowa ocena"
    trigger:
      platform: event
      event_type: librus_apix_nowa_ocena
    action:
      - service: notify.mobile_app_TWOJ_TELEFON
        data:
          title: "🎓 {{ trigger.event.data.uczen }}: {{ trigger.event.data.ocena }}"
          message: >-
            {{ trigger.event.data.przedmiot }} ({{ trigger.event.data.kategoria }}),
            {{ trigger.event.data.nauczyciel }}
```

Tylko dla jednego dziecka, dodaj warunek:

```yaml
    condition:
      - condition: template
        value_template: "{{ trigger.event.data.uczen == 'Ola Kowalska' }}"
```

### Nowa nieobecność

```yaml
automation:
  - alias: "Librus: nowa nieobecność"
    trigger:
      platform: event
      event_type: librus_apix_nowa_nieobecnosc
    action:
      - service: notify.mobile_app_TWOJ_TELEFON
        data:
          title: "🚫 Librus: nieobecność"
          message: >-
            {{ trigger.event.data.data }}, lekcja {{ trigger.event.data.numer_lekcji }}:
            {{ trigger.event.data.przedmiot }}
            ({{ 'usprawiedliwiona' if trigger.event.data.usprawiedliwiona else 'nieusprawiedliwiona' }})
```

### Nowa wiadomość

```yaml
automation:
  - alias: "Librus: nowa wiadomość"
    trigger:
      platform: event
      event_type: librus_apix_nowa_wiadomosc
    action:
      - service: notify.mobile_app_TWOJ_TELEFON
        data:
          title: "📬 {{ trigger.event.data.nadawca }}"
          message: "{{ trigger.event.data.temat }}"
```

### Wieczorne przypomnienie o plecaku

```yaml
automation:
  - alias: "Librus: spakuj się na jutro"
    trigger:
      - platform: time
        at: "19:00:00"
    condition:
      - condition: template
        value_template: "{{ states('sensor.librus_ola_plan_jutro') != 'Wolne' }}"
    action:
      - service: notify.mobile_app_telefon_oli
        data:
          title: "Plecak na jutro 🎒"
          message: >
            {% set d = 'sensor.librus_ola_do_zrobienia_jutro' %}
            Przedmioty: {{ state_attr(d, 'przedmioty_do_spakowania') | join(', ') }}.
            {% for z in state_attr(d, 'zadania') %}
            🏠 {{ z.przedmiot }}{{ ': ' ~ z.tresc if z.tresc }}
            {% endfor %}
            {% for s in state_attr(d, 'sprawdziany') %}
            📝 {{ s.tytul }} {{ s.przedmiot }}
            {% endfor %}
```

### Dzień przed sprawdzianem

```yaml
automation:
  - alias: "Librus: jutro sprawdzian"
    trigger:
      - platform: time
        at: "18:00:00"
    condition:
      - condition: template
        value_template: "{{ state_attr('sensor.terminarz', 'najblizszy_sprawdzian').dni_do == 1 }}"
    action:
      - service: notify.mobile_app_TWOJ_TELEFON
        data:
          message: "Jutro sprawdzian: {{ state_attr('sensor.terminarz', 'najblizszy_sprawdzian').przedmiot }}"
```

> Nazwę telefonu znajdziesz w **Ustawienia → Urządzenia i usługi → Mobile App** (np. `notify.mobile_app_samsung_galaxy_s24`).

## 🩺 Rozwiązywanie problemów

**Włączenie logów debug** (`configuration.yaml`):

```yaml
logger:
  logs:
    custom_components.librus_apix: debug
```

**Błąd logowania.** Sprawdź login i hasło w przeglądarce. Po zmianach po stronie Librusa może być potrzebna nowsza wersja `librus-apix`. Integracja wymaga `>=1.5.2`.

**Przedszkole: „Brak dostępu” przy dodawaniu konta.** Od 2.5.0 integracja sprawdza wtedy nowy panel Librusa (patrz [Przedszkole i zerówka](#-przedszkole-i-zerówka)). Konto zostaje rozpoznane, gdy dziecko ma plan zajęć albo przypisaną grupę, więc w wakacje może się to nie udać. Jeśli błąd zostaje, włącz log debug i dołącz go do zgłoszenia.

**Przedszkole: nie ma ocen ani czujników przedmiotów.** To prawidłowe, konto przedszkolne nie ma w Librusie modułu ocen (patrz [Przedszkole i zerówka](#-przedszkole-i-zerówka)). W starszych wersjach takie konto kończyło się błędem „Nie udało się pobrać ocen i brak danych w cache”; od 2.3.0 integracja startuje bez ocen.

**Nie widzę encji.** Szukaj po części nazwy w **Narzędzia deweloperskie → Stany**. Nazwy zależą od języka i danych w dzienniku.

**Karta się nie ładuje.** Odśwież stronę z pominięciem pamięci podręcznej (Ctrl+Shift+R) i sprawdź, czy zasób `/librus_apix_static/...` jest na liście zasobów dashboardu.

**Zgłaszanie błędów.** Otwórz [issue](https://github.com/mkrzych/LibrusSynergiaHA/issues) z opisem problemu, krokami do odtworzenia i logami (usuń dane osobowe!).

## 🛠️ Rozwój

```bash
git clone https://github.com/mkrzych/LibrusSynergiaHA
cd LibrusSynergiaHA

# środowisko testowe z Home Assistantem i Code Server
docker-compose up -d
# Home Assistant: http://localhost:8123, Code Server: http://localhost:8443

# testy logiki (z atrapami HA)
pip install -r requirements_test.txt
pytest tests/
```

Obrazki w README generuje skrypt [`tools/diagrams/build_diagrams.py`](tools/diagrams/build_diagrams.py) (SVG z Pythona, PNG przez Chrome w trybie headless; ścieżkę do Chrome można podać w zmiennej `CHROME`). Po zmianie wyglądu karty popraw funkcję w skrypcie i uruchom:

```bash
python3 tools/diagrams/build_diagrams.py
```

W CI działają trzy workflowy: testy (`tests.yml`), `hassfest` oraz walidacja HACS (`validate.yml`). Pull requesty są mile widziane.

## 🛡️ Bezpieczeństwo i prywatność

- Dane logowania trafiają do magazynu Home Assistant na Twoim serwerze i nigdzie poza Librus nie są wysyłane. Home Assistant nie szyfruje ich w konfiguracji, więc zabezpiecz kopie zapasowe i dostęp do `.storage`.
- Dla konta przedszkolnego w nowym panelu w konfiguracji wpisu zapisywane są też ciasteczka sesji i identyfikator dziecka.
- Biblioteka `librus-apix` korzysta z portalu Librus Synergia. Nie jest to oficjalne API, więc zmiany po stronie Librusa mogą chwilowo psuć integrację.
- `visible: - user: <id dziecka>` w widoku dashboardu ukrywa tylko zakładkę i **nie jest kontrolą dostępu**. Konto dziecka z dostępem do HA może odczytać wszystkie encje (także wiadomości) przez narzędzia deweloperskie lub API. Nie umieszczaj wiadomości na dashboardzie dziecka, a jeśli to ważne, ogranicz uprawnienia jego konta.
- Treść wiadomości jest pobierana tylko po jej otwarciu (karta `wiadomosci` albo usługa `librus_apix.pobierz_wiadomosc`) i nie jest zapisywana w Home Assistant. Otwarcie oznacza wiadomość jako przeczytaną w Librusie, a usługę może wywołać każdy użytkownik HA.

## 📄 Licencja i pochodzenie

Licencja [MIT](LICENSE). Projekt rozwija [Marcin Krzych](https://github.com/mkrzych) jako fork [LukMaverick/LibrusSynergiaHA](https://github.com/LukMaverick/LibrusSynergiaHA) (MIT). Dane z Librusa pobiera [librus-apix](https://github.com/RustySnek/librus-apix) autorstwa RustySnek. Obsługa przedszkola w nowym panelu (`bramka.py`, `przedszkole.py`) jest wzorowana na [librus-synergia](https://github.com/MichalZaniewicz/librus-synergia) (MIT, Copyright (c) 2026 Michał Zaniewicz; część przedszkolną przygotował tam @Lucaspog).

Projekt nie jest związany z firmą Librus ani przez nią wspierany.
