#!/usr/bin/env python3
"""Mockupy kart Lovelace i schemat integracji do README.

    python3 tools/diagrams/build_diagrams.py            # wszystkie
    python3 tools/diagrams/build_diagrams.py oceny-os   # wybrane

Źródłem są funkcje w tym pliku (nie edytuj SVG ręcznie). Wynik: docs/img/*.svg i *.png.
PNG renderuje Chrome w trybie headless (kolorowe emoji); ścieżkę można podać w CHROME.
Wszystkie dane (uczniowie, nauczyciele, oceny, ogłoszenia) są zmyślone.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from svglib import Diagram, e, tw

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs" / "img"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

FONT = "-apple-system, Roboto, 'Segoe UI', Helvetica, Arial, sans-serif"
TXT, SUB, LINE = "#212121", "#727272", "#e0e0e0"
BLUE, RED, ORANGE, GREEN = "#03a9f4", "#db4437", "#ffa600", "#43a047"

# emoji i odcień przedmiotu – jak w librus-card.js
SUBJ = {
    "Matematyka": ("🔢", 210), "Język polski": ("📖", 0), "Język angielski": ("🇬🇧", 230),
    "Historia": ("🏛️", 35), "Geografia": ("🌍", 160), "Biologia": ("🌿", 120), "Chemia": ("🧪", 290),
    "Fizyka": ("⚛️", 260), "Informatyka": ("💻", 200), "Muzyka": ("🎵", 340), "Plastyka": ("🎨", 320),
    "Wychowanie fizyczne": ("⚽", 25), "Zajęcia z wychowawcą": ("👥", 280),
}


def hsl(hue, alpha=None):
    return f"hsl({hue},65%,50%)" if alpha is None else f"hsla({hue},65%,50%,{alpha})"


class Card:
    """Karta HA rysowana z góry na dół; `y` to bieżący kursor."""

    W, M, P = 500, 12, 18          # płótno, margines, wewnętrzny odstęp
    X = M + P                      # lewa krawędź treści
    CW = W - 2 * X                 # szerokość treści
    R = X + CW                     # prawa krawędź treści

    def __init__(self):
        self.o, self.y = [], self.M + self.P

    # ---- prymitywy
    def rect(self, x, y, w, h, fill="none", rx=10, stroke=None, sw=1, dash=None):
        s = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        s += f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"{s}/>')

    def text(self, x, y, t, size=14, color=TXT, weight=400, anchor="start", extra=""):
        a = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}"{a}{extra}>{e(t)}</text>')

    def spans(self, x, y, parts, size=14):
        """Kilka fragmentów w jednej linii: [(tekst, kolor, grubość)]."""
        body = "".join(f'<tspan fill="{c}" font-weight="{w}">{e(t)}</tspan>' for t, c, w in parts)
        self.o.append(f'<text x="{x}" y="{y}" font-size="{size}" xml:space="preserve">{body}</text>')

    def accent(self, x, y, h, color, w=4):
        """Kolorowy pasek przy lewej krawędzi kafelka."""
        self.o.append(f'<path d="M{x+8} {y} a8 8 0 0 0 -8 8 v{h-16} a8 8 0 0 0 8 8 h-{8-w} v{-h} z" fill="{color}"/>')

    def chip(self, x, y, label, on=False, size=13, h=30, stroke=LINE, color=TXT, fill="#fff"):
        w = tw(label, size) + 26
        if on:
            stroke, color, fill = BLUE, "#fff", BLUE
        self.rect(x, y, w, h, fill, h / 2, stroke)
        self.text(x + w / 2, y + h / 2 + size * .36, label, size, color, 500, "middle")
        return w

    # ---- wspólne bloki
    def students(self, lucky=True):
        x = self.X
        x += self.chip(x, self.y, "Ola", on=True) + 8
        self.chip(x, self.y, "Tomek")
        if lucky:
            self.chip(self.R - 54, self.y, "🍀 12", size=12, h=26)
        self.y += 44

    def heading(self, title, sub=""):
        self.spans(self.X, self.y + 17, [(title, TXT, 700)] + ([("   " + sub, SUB, 400)] if sub else []), 19) \
            if not sub else self.o.append(
                f'<text x="{self.X}" y="{self.y+17}" xml:space="preserve"><tspan font-size="19" font-weight="700" fill="{TXT}">{e(title)}</tspan>'
                f'<tspan dx="10" font-size="13" fill="{SUB}">{e(sub)}</tspan></text>')
        self.y += 32

    def banner(self, lines, color=BLUE, size=13):
        h = 14 + 20 * len(lines)
        self.rect(self.X, self.y, self.CW, h, color, 8)
        self.o[-1] = self.o[-1].replace("/>", ' fill-opacity=".12"/>')
        for i, parts in enumerate(lines):
            self.spans(self.X + 12, self.y + 22 + 20 * i, parts, size)
        self.y += h + 10

    def section(self, title):
        self.text(self.X, self.y + 14, title, 13.5, TXT, 700)
        self.y += 24

    def lesson(self, nr, hours, subj, who, chips=(), notes=(), now=False):
        emoji, hue = SUBJ[subj]
        h = 76 + (30 if chips else 0) + 20 * len(notes)
        x, y = self.X, self.y
        self.rect(x, y, self.CW, h, hsl(hue, .18), 10, BLUE if now else None, 2)
        self.accent(x, y, h, hsl(hue))
        self.text(x + 30, y + 30, str(nr), 21, "#3a3a3a", 700, "middle")
        self.text(x + 58, y + 22, hours, 12, SUB)
        self.text(x + 58, y + 43, f"{emoji} {subj}", 16, TXT, 600)
        self.text(x + 58, y + 63, who, 12, SUB)
        cy = y + 72
        if chips:
            cx = x + 58
            for label, color in chips:
                cx += self.chip(cx, cy, label, size=11.5, h=21, stroke=color, fill="none") + 6
            cy += 30
        for n in notes:
            self.text(x + 58, cy + 12, n, 12.5)
            cy += 20
        if now:
            self.rect(self.R - 52, y + 7, 44, 19, BLUE, 9.5)
            self.text(self.R - 30, y + 20.5, "teraz", 11.5, "#fff", 700, "middle")
        self.y += h + 8

    def gap(self, text):
        self.o.append(f'<path d="M{self.X} {self.y} H{self.R} M{self.X} {self.y+24} H{self.R}" stroke="{LINE}" stroke-dasharray="4 4"/>')
        self.text(self.X + 12, self.y + 16, text, 12, SUB)
        self.y += 32

    def task(self, subj, kind, due, body=""):
        emoji, hue = SUBJ[subj]
        h = 52 if body else 36
        x, y = self.X, self.y
        self.rect(x, y, self.CW, h, hsl(hue, .18), 10)
        self.accent(x, y, h, hsl(hue))
        self.text(x + 14, y + 23, emoji, 15)
        self.spans(x + 40, y + 22, [(subj, TXT, 700), (f" · {kind}", SUB, 400)], 13.5)
        self.text(self.R - 10, y + 20, due, 11, SUB, 400, "end")
        if body:
            self.text(x + 40, y + 42, body, 12.5)
        self.y += h + 8

    def tiles(self, subjects):
        w = (self.CW - 16) / 3
        for i, s in enumerate(subjects):
            emoji, hue = SUBJ[s]
            x, y = self.X + (i % 3) * (w + 8), self.y + (i // 3) * 92
            self.rect(x, y, w, 84, hsl(hue, .18), 10, hsl(hue))
            self.text(x + w / 2, y + 36, emoji, 24, TXT, 400, "middle")
            lines = s.split(" ", 1) if len(s) > 16 else [s]
            for j, t in enumerate(lines):
                self.text(x + w / 2, y + 62 + 15 * j, t, 12.5, TXT, 500, "middle")
        self.y += 92 * ((len(subjects) + 2) // 3)

    def svg(self, aria):
        h = int(self.y + self.P - 8 + self.M)
        return h, (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.W}" height="{h}" viewBox="0 0 {self.W} {h}" '
                   f'font-family="{FONT}" role="img" aria-label="{e(aria)}">'
                   f'<rect x="{self.M}" y="{self.M}" width="{self.W-2*self.M}" height="{h-2*self.M}" rx="14" fill="#fff" stroke="{LINE}"/>'
                   + "".join(self.o) + "</svg>\n")


# ====================================================================== librus-card
def karta_dzis():
    c = Card()
    c.students()
    c.heading("Dzisiaj", "środa 14.10 · 08:00–13:30")
    c.banner([[("Teraz: 🌍 ", TXT, 400), ("Geografia", TXT, 700), (" do 08:45 · potem 📖 Język polski", TXT, 400)]])
    c.lesson(1, "08:00–08:45", "Geografia", "Karol Mapa · sala 15", now=True)
    c.lesson(2, "08:55–09:40", "Język polski", "Ewa Przykładowa · sala 8")
    c.lesson(3, "09:50–10:35", "Matematyka", "Anna Wzorcowa · sala 12",
             chips=[("📝 sprawdzian", RED), ("🏠 zadanie", BLUE)],
             notes=["🏠 Zadanie domowe: zad. 3–7 str. 45", "📝 Sprawdzian: ułamki dziesiętne"])
    c.lesson(4, "10:45–11:30", "Informatyka", "Tomasz Bit · sala 40")
    c.gap("☕ okienko · lekcja 5 (11:30–12:45)")
    c.lesson(6, "12:45–13:30", "Zajęcia z wychowawcą", "Anna Wzorcowa · sala 12")
    return c.svg("librus-card, widok dzis: lekcje na dziś (dane zmyślone)")


def karta_jutro():
    c = Card()
    x = c.X + c.chip(c.X, c.y, "🔴 Dziś") + 8
    c.chip(x, c.y, "🟠 Jutro", on=True)
    c.y += 44
    c.heading("Jutro", "czwartek 15.10 · 08:00–11:30")
    c.lesson(1, "08:00–08:45", "Język angielski", "John Sample · sala 21")
    c.lesson(2, "08:55–09:40", "Muzyka", "Zofia Nutka · sala 5")
    c.lesson(3, "09:50–10:35", "Plastyka", "Olga Pędzel · sala 6")
    c.lesson(4, "10:45–11:30", "Wychowanie fizyczne", "Piotr Sprint · sala gim.")
    c.section("🏠 Zadania na ten dzień")
    c.task("Język polski", "Wypracowanie", "Cz 15.10", "Opis bohatera – min. 200 słów")
    c.y += 4
    c.section("🎒 Do spakowania")
    c.tiles(["Język angielski", "Muzyka", "Plastyka", "Wychowanie fizyczne"])
    return c.svg("librus-card, widok jutro: kartka na jutro (dane zmyślone)")


def karta_tydzien():
    c = Card()
    for x, label, col in ((c.X, "◀", TXT), (c.R - 44, "▶", TXT), (c.R - 112, "Teraz", "#b0b0b0")):
        w = 62 if label == "Teraz" else 44
        c.rect(x, c.y, w, 30, "#fff", 8, LINE)
        c.text(x + w / 2, c.y + 20, label, 13, col, 500, "middle")
    c.text(c.W / 2, c.y + 21, "12.10–16.10", 17, TXT, 700, "middle")
    c.y += 42
    M, P, A, H, F, G = "Matematyka", "Język polski", "Język angielski", "Historia", "Fizyka", "Geografia"
    days = [
        ("poniedziałek", "12.10", "08:00–13:30", [(1, "08:00", M, ""), (2, "08:55", P, ""), (3, "09:50", A, "✏️"), None, (5, "11:40", H, "")]),
        ("wtorek", "13.10", "08:00–11:30", [(1, "08:00", "Biologia", ""), (2, "08:55", M, ""), (3, "09:50", "Chemia", "⚠️"), (4, "10:45", F, "")]),
        ("środa", "14.10", "08:00–11:30", [(1, "08:00", G, ""), (2, "08:55", P, ""), (3, "09:50", M, "📝🏠"), (4, "10:45", "Informatyka", "")]),
        ("czwartek", "15.10", "08:00–11:30", [(1, "08:00", A, ""), (2, "08:55", "Muzyka", ""), (3, "09:50", "Plastyka", ""), (4, "10:45", "Wychowanie fizyczne", "")]),
        ("piątek", "16.10", "08:00–10:35", [(1, "08:00", M, ""), (2, "08:55", F, ""), (3, "09:50", H, "❌")]),
    ]
    for name, date, rng, rows in days:
        h = 36 + sum(30 if r is None else 34 for r in rows) + 4
        today = name == "środa"
        c.rect(c.X, c.y, c.CW, h, "#fff", 10, BLUE if today else LINE)
        if today:
            c.accent(c.X, c.y, h, BLUE)
        c.o.append(f'<text x="{c.X+10}" y="{c.y+22}" xml:space="preserve"><tspan font-size="13.5" font-weight="700" fill="{TXT}">{name}</tspan>'
                   f'<tspan dx="6" font-size="12" fill="{SUB}">{date}</tspan></text>')
        c.text(c.R - 10, c.y + 20, rng, 12, SUB, 400, "end")
        y = c.y + 34
        for r in rows:
            if r is None:
                c.text(c.X + 22, y + 17, "☕ okienko · lekcja 4 (10:35–11:40)", 12, SUB)
                y += 30
                continue
            nr, start, subj, mark = r
            emoji, hue = SUBJ[subj]
            x, w = c.X + 10, c.CW - 20
            c.rect(x, y, w, 29, hsl(hue, .16), 8)
            c.accent(x, y, 29, hsl(hue), 3)
            c.text(x + 19, y + 19.5, str(nr), 13.5, TXT, 700, "middle")
            c.text(x + 36, y + 19, start, 11, SUB)
            deco = ' text-decoration="line-through"' if mark == "❌" else ""
            c.text(x + 76, y + 19.5, f"{emoji} {subj}", 13.5, SUB if deco else TXT, 400, extra=deco)
            if mark:
                c.text(x + w - 8, y + 19.5, mark, 12, TXT, 400, "end")
            y += 34
        c.y += h + 8
    return c.svg("librus-card, widok tydzien: plan tygodnia (dane zmyślone)")


def karta_zadania():
    c = Card()
    c.heading("📚 Do odrobienia", "5 otwartych")
    for group, task in (
        ("🔴 Dziś (1)", ("Matematyka", "Zadanie domowe", "Śr 14.10", "Zad. 3–7 str. 45 (ułamki)")),
        ("🟠 Jutro (1)", ("Język polski", "Wypracowanie", "Cz 15.10", "Opis bohatera – min. 200 słów")),
        ("🟡 W tym tygodniu (1)", ("Biologia", "Projekt", "Nd 18.10", "Plakat: budowa komórki roślinnej (A3)")),
        ("⚪ Później (2)", ("Historia", "Zadanie domowe", "Pt 23.10", "")),
        (None, ("Język angielski", "Ćwiczenia", "bez terminu", "Workbook p. 22")),
    ):
        if group:
            c.section(group)
        c.task(*task)
    c.text(c.X, c.y + 16, "▶ Po terminie (1)", 13.5, RED, 700)
    c.y += 24
    return c.svg("librus-card, widok zadania: zadania domowe według pilności (dane zmyślone)")


def karta_plecak():
    c = Card()
    c.heading("🎒 Spakuj plecak", "Jutro · czwartek 15.10")
    c.section("Przedmioty (4)")
    c.tiles(["Język angielski", "Muzyka", "Plastyka", "Wychowanie fizyczne"])
    c.y += 4
    c.section("🏠 Zadania na jutro")
    c.task("Język polski", "Wypracowanie", "Cz 15.10", "Opis bohatera – min. 200 słów")
    return c.svg("librus-card, widok plecak: co spakować na jutro (dane zmyślone)")


def karta_ogloszenia():
    c = Card()
    c.heading("📢 Ogłoszenia", "3 w archiwum · usunięte z Librusa: 1")
    c.chip(c.X, c.y, "🗑️ Pokaż usunięte (1)", on=True)
    c.y += 42

    def item(title, meta, badges=(), body=(), history=False, deleted=False):
        h = 50 + 26 * bool(badges) + (20 * len(body) + 6 if body else 0) + 26 * history
        c.rect(c.X, c.y, c.CW, h, "#fff", 10, LINE)
        if deleted:
            c.accent(c.X, c.y, h, RED)
        c.text(c.X + 12, c.y + 22, title, 14, TXT, 600)
        c.text(c.X + 12, c.y + 40, meta, 12, SUB)
        y = c.y + 50
        if badges:
            x = c.X + 12
            for label, color in badges:
                x += c.chip(x, y, label, size=11, h=20, stroke=color, color=color) + 6
            y += 26
        for t in body:
            c.text(c.X + 12, y + 16, t, 13)
            y += 20
        if history:
            c.text(c.X + 12, y + (26 if body else 14), "▶ Poprzednie wersje (1)", 12.5, SUB)
        c.y += h + 8

    item("Zebranie z rodzicami", "2026-10-12 · Anna Wzorcowa", [("✏️ edytowane (2 wersje)", SUB)],
         ["Zebranie odbędzie się w środę 21.10 o godz. 17:30", "w sali 12. Prosimy o punktualne przybycie."], history=True)
    item("Zbiórka makulatury", "2026-10-08 · Samorząd Uczniowski")
    item("Wyjście do kina – zgody", "2026-10-02 · Ewa Przykładowa", [("🗑️ usunięte z Librusa 09.10", RED)], deleted=True)
    c.text(c.X, c.y + 12, "Ostatnia synchronizacja z Librusem: 14.10 08:00", 12, SUB)
    c.y += 20
    return c.svg("librus-card, widok ogloszenia: archiwum ogłoszeń (dane zmyślone)")


# ====================================================================== terminarz
def terminarz_top(c):
    c.text(c.X, c.y + 18, "Terminarz", 20, TXT, 500)
    c.y += 32
    c.banner([[("2 sprawdziany", TXT, 700), (" i 1 kartkówka w ciągu 7 dni · najbliższy:", TXT, 400)],
              [("Matematyka, dziś", TXT, 400)]], RED)
    x = c.X
    for label, on in (("Wszystko 7", True), ("📝 Sprawdziany 2", False), ("✏️ Kartkówki 1", False), ("🎉 Wolne 1", False)):
        x += c.chip(x, c.y, label, on=on, size=12) + 6
    c.y += 42


def terminarz_agenda():
    c = Card()
    terminarz_top(c)

    def week(t):
        c.text(c.X, c.y + 12, t, 11, SUB, 600, extra=' letter-spacing=".08em"')
        c.y += 18

    def day(t, date, when, color=None):
        if color:
            c.rect(c.X, c.y, c.CW, 28, color, 6)
            c.o[-1] = c.o[-1].replace("/>", ' fill-opacity=".10"/>')
            c.accent(c.X, c.y, 28, color)
        c.spans(c.X + 12, c.y + 19, [(t, TXT, 700)] + ([(f"  {date}", SUB, 400)] if date else []), 13.5)
        c.text(c.R - 8, c.y + 19, when, 12, SUB, 400, "end")
        c.y += 34

    def event(icon, title, badge, color, lines=(), tint=False, strike=False):
        h = 30 + 17 * len(lines) + 4
        if tint:
            c.rect(c.X, c.y, c.CW, h, color, 6)
            c.o[-1] = c.o[-1].replace("/>", ' fill-opacity=".10"/>')
        c.accent(c.X, c.y, h, color)
        c.text(c.X + 16, c.y + 25, icon, 16)
        extra = ' text-decoration="line-through"' if strike else ""
        c.text(c.X + 42, c.y + 21, title, 14.5, SUB if strike else TXT, 600, extra=extra)
        bx = c.X + 50 + tw(title, 14.5) * 1.09 + 4
        w = tw(badge, 10.5) + 18
        c.rect(bx, c.y + 9, w, 16, color if tint else "none", 8, color)
        c.text(bx + w / 2, c.y + 20.5, badge, 10, "#fff" if tint else color, 700, "middle")
        for i, t in enumerate(lines):
            c.text(c.X + 42, c.y + 39 + 17 * i, t, 12.5, SUB)
        c.y += h + 6

    week("TEN TYDZIEŃ")
    day("Dziś", "14 paź", "dziś", RED)
    event("📝", "Matematyka", "SPRAWDZIAN", RED, ["lekcja 3", "Ułamki zwykłe i dziesiętne. Przynieść linijkę."], tint=True)
    day("Jutro", "15 paź", "jutro")
    event("✏️", "Język polski", "KARTKÓWKA", ORANGE, ["lekcja 2", "Lektura: rozdziały 1–3"])
    day("Piątek, 16 paź", "", "pojutrze", GREEN)
    event("🎉", "Dzień wolny od zajęć", "WOLNE", GREEN)
    week("NASTĘPNY TYDZIEŃ")
    day("Poniedziałek, 19 paź", "", "za 5 dni", RED)
    event("📝", "Fizyka", "SPRAWDZIAN", RED, ["lekcja 4 · Sprawdzian z działu 1"], tint=True)
    day("Wtorek, 20 paź", "", "za 6 dni")
    event("🚌", "Wycieczka do muzeum", "WYCIECZKA", "#4285f4")
    event("❌", "Wychowanie fizyczne", "ODWOŁANE", "#9e9e9e", ["lekcja 6 · Lekcja odwołana"], strike=True)
    day("Środa, 21 paź", "", "za 7 dni")
    event("👥", "Zebranie z rodzicami", "ZEBRANIE", "#757575", ["17:30"])
    return c.svg("librus-terminarz-card, widok agenda (dane zmyślone)")


def terminarz_miesiac():
    c = Card()
    terminarz_top(c)
    c.text(c.X + 4, c.y + 18, "‹", 20, SUB)
    c.text(c.R - 4, c.y + 18, "›", 20, TXT, 400, "end")
    c.text(c.W / 2, c.y + 18, "Październik 2026", 15, TXT, 600, "middle")
    c.y += 40
    cw = c.CW / 7
    for i, d in enumerate(("Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd")):
        c.text(c.X + cw * (i + .5), c.y + 10, d, 12, SUB, 400, "middle")
    c.y += 20
    marks = {5: [ORANGE], 8: [RED], 14: [RED], 15: [ORANGE], 16: [GREEN], 19: [RED], 20: ["#4285f4", "#9e9e9e"], 21: ["#757575"]}
    days = [(d, False) for d in (28, 29, 30)] + [(d, True) for d in range(1, 32)] + [(1, False)]
    for i, (d, cur) in enumerate(days):
        x, y = c.X + cw * (i % 7), c.y + 46 * (i // 7)
        m = marks.get(d, []) if cur else []
        if cur and d == 14:
            c.rect(x + 4, y, cw - 8, 42, "none", 8, BLUE)
        color = RED if RED in m else (TXT if cur and d >= 14 else "#9e9e9e")
        c.text(x + cw / 2, y + 20, str(d), 14, color, 700 if RED in m else 400, "middle")
        for j, col in enumerate(m):
            c.o.append(f'<circle cx="{x+cw/2+10*(j-(len(m)-1)/2)}" cy="{y+32}" r="{4.5 if col==RED else 3}" fill="{col}"/>')
    c.y += 46 * 5
    return c.svg("librus-terminarz-card, widok miesiac (dane zmyślone)")


# ====================================================================== oceny
def grade_color(g):
    if g[0] in "12":
        return "#c94f43"
    if g[0] == "3":
        return "#f2a93b"
    return "#9ccc9c" if g[0] == "4" else "#5b9c50"


def grade(c, x, y, g, w=24, h=24, heavy=False, old=False):
    if g in ("np", "bz"):
        c.rect(x, y, w, h, "#fff", 6, "#9e9e9e", 1.5, "4 3")
        c.text(x + w / 2, y + h / 2 + 4.5, g, 12, "#8a8a8a", 700, "middle")
        return
    col = grade_color(g)
    if g[0] == "4" and not old:
        col = "#bfdcb9"
    c.rect(x, y, w, h, col, 6, "#212121" if heavy else None, 1.8)
    if old:
        c.o[-1] = c.o[-1].replace("/>", ' fill-opacity=".6"/>')
    fg = TXT if g[0] in "34" else "#fff"
    deco = ' text-decoration="line-through"' if old else ""
    c.text(x + w / 2, y + h / 2 + 4.5, g, 13, fg, 700, "middle", deco)


def oceny_top(c, active):
    c.text(c.X, c.y + 18, "Oceny", 20, TXT, 500)
    c.chip(c.R - 84, c.y, "I semestr", size=12, h=24, color=SUB)
    c.y += 34
    c.rect(c.X, c.y, c.CW, 42, "#e8e8e8", 21)
    half = (c.CW - 8) / 2
    for i, label in enumerate(("🕒 Oś czasu", "📚 Przedmioty")):
        x = c.X + 4 + i * half
        if i == active:
            c.rect(x, c.y + 4, half, 34, BLUE, 17)
        c.text(x + half / 2, c.y + 26, label, 13.5, "#fff" if i == active else TXT, 600, "middle")
    c.y += 52


def oceny_os():
    c = Card()
    oceny_top(c, 0)
    c.banner([[("Ostatnie 7 dni: ", TXT, 400), ("5", TXT, 700), (" ocen · średnia ", TXT, 400), ("3,69", TXT, 700)],
              [("⚠️ 1× ocena 1–2: Chemia", TXT, 400)]], RED)
    x = c.X
    for label, on in (("Wszystkie", True), ("🌿 Biologia 2", False), ("🧪 Chemia 3", False), ("💬 Uwagi 2", False)):
        x += c.chip(x, c.y, label, on=on, size=12) + 6
    c.y += 42

    def day(t, n, warn=False):
        c.rect(c.X, c.y, c.CW, 28, "#f6f6f6", 6)
        if warn:
            c.accent(c.X, c.y, 28, RED)
        c.text(c.X + 12, c.y + 19, t, 13.5, TXT, 700)
        c.text(c.R - 8, c.y + 18, n, 12, SUB, 400, "end")
        c.y += 33

    def row(g, subj, kind, weight, new=False, fixed=None):
        emoji, hue = SUBJ[subj]
        c.accent(c.X, c.y, 48, hsl(hue))
        x = c.X + 14
        if fixed:
            grade(c, x, c.y + 14, fixed, 20, 20, old=True)
            c.text(x + 30, c.y + 29, "→", 13, SUB, 400, "middle")
            x += 40
        grade(c, x, c.y + 6, g, 36, 36)
        x += 48
        c.text(x, c.y + 21, f"{emoji} {subj}", 14.5, TXT, 600)
        if new:
            bx = x + 26 + tw(subj, 14.5) * 1.05 + 4
            c.rect(bx, c.y + 9, 44, 16, BLUE, 8)
            c.text(bx + 22, c.y + 20.5, "NOWA", 10, "#fff", 700, "middle")
        c.text(x, c.y + 39, kind, 12, SUB)
        c.text(c.R - 12, c.y + 29, weight, 12, SUB, 700, "end")
        c.y += 54

    day("Dziś", "2 oceny")
    row("5", "Matematyka", "Praca domowa", "×1", new=True)
    row("3+", "Język angielski", "Kartkówka", "×1", new=True)
    day("Wczoraj", "1 ocena", warn=True)
    row("2", "Chemia", "Odpowiedź ustna", "×2", new=True)
    # uwaga nauczyciela na osi czasu
    c.accent(c.X, c.y, 56, ORANGE)
    c.text(c.X + 32, c.y + 32, "⚠️", 20, TXT, 400, "middle")
    c.text(c.X + 62, c.y + 20, "Uwaga", 14.5, TXT, 600)
    c.text(c.X + 62, c.y + 37, "Rozmowy na lekcji mimo upomnień.", 12.5)
    c.text(c.X + 62, c.y + 52, "Olga Wzorek", 12, SUB)
    c.y += 62
    day("Poniedziałek", "2 oceny")
    row("4", "Język polski", "Poprawa oceny 2 · Sprawdzian", "×3", fixed="2")
    row("5", "Wychowanie fizyczne", "Aktywność", "×1")
    return c.svg("librus-oceny-card, oś czasu (dane zmyślone)")


def oceny_przedmioty():
    c = Card()
    oceny_top(c, 1)
    c.banner([[("Średnia z przedmiotów: ", TXT, 400), ("4,12", TXT, 700)], [("⚠️ Poniżej 3,00: Chemia", TXT, 400)]], RED)
    for subj, avg, arrow, grades, warn, new in (
        ("Chemia", "2,44", "↘", ["3", "2!", "3+", "2", "2"], True, "+1"),
        ("Biologia", "4,80", "↘", ["5!", "4+"], False, ""),
        ("Historia", "3,50", "↘", ["4", "bz", "3"], False, "+1"),
        ("Język angielski", "5,05", "→", ["5", "5", "6", "5!", "5+", "3+"], False, "+1"),
        ("Język polski", "4,00", "→", ["4", ">2", "4!", "np"], False, ""),
        ("Matematyka", "4,45", "↗", ["4", "5!", "3", "4", "5!", "5"], False, "+1"),
    ):
        emoji, hue = SUBJ[subj]
        c.rect(c.X, c.y, c.CW, 70, hsl(hue, .18), 10)
        c.accent(c.X, c.y, 70, hsl(hue))
        c.text(c.X + 16, c.y + 24, f"{emoji} {subj}", 14.5, TXT, 600)
        x = c.X + 46 + tw(subj, 14.5) * 1.05
        if warn:
            c.rect(x, c.y + 11, 96, 17, RED, 8.5)
            c.text(x + 48, c.y + 23, "ZAGROŻENIE", 10, "#fff", 700, "middle")
            x += 102
        if new:
            c.rect(x, c.y + 11, 28, 17, BLUE, 8.5)
            c.text(x + 14, c.y + 23.5, new, 10.5, "#fff", 700, "middle")
        acol = {"↘": RED, "↗": GREEN, "→": SUB}[arrow]
        c.spans(c.R - 80, c.y + 25, [(avg, RED if warn else TXT, 700), (f" {arrow}", acol, 700)], 16)
        c.text(c.R - 16, c.y + 24, "▾", 12, SUB)
        x = c.X + 16
        for g in grades:
            if g.startswith(">"):                     # poprawa: stara → nowa w ramce
                c.rect(x, c.y + 36, 68, 28, "none", 7, "#9e9e9e", 1.2, "4 3")
                grade(c, x + 3, c.y + 38, g[1:], old=True)
                c.text(x + 34, c.y + 55, "→", 12, SUB, 400, "middle")
                x += 41
                continue
            grade(c, x, c.y + 38, g.rstrip("!"), heavy=g.endswith("!"))
            x += 30
        c.y += 78
    c.y -= 6
    return c.svg("librus-oceny-card, przedmioty (dane zmyślone)")


# ====================================================================== frekwencja
def frekwencja_top(c, active, banner=True):
    import math
    c.text(c.X, c.y + 18, "Frekwencja: Ola", 20, TXT, 500)
    c.y += 32
    cx, cy, r = c.X + 40, c.y + 40, 33
    obwod = 2 * math.pi * r
    c.o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#e8e8e8" stroke-width="8"/>')
    c.o.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{GREEN}" stroke-width="8" stroke-linecap="round" '
               f'stroke-dasharray="{obwod*.912:.1f} {obwod:.1f}" transform="rotate(-90 {cx} {cy})"/>')
    c.text(cx, cy + 6, "91,2%", 16, TXT, 600, "middle")
    bw = (c.CW - 92 - 16) / 3
    for i, (n, l1, l2, col) in enumerate((("6", "dni nieuspraw.", "", RED), ("3", "dni uspraw.", "", GREEN), ("1", "spóźnienie", "", ORANGE))):
        x = c.X + 92 + i * (bw + 8)
        c.rect(x, c.y + 8, bw, 64, "#f0f0f0", 8)
        c.text(x + 12, c.y + 38, n, 24, col, 600)
        c.text(x + 12, c.y + 58, l1, 11.5, SUB)
    c.y += 90
    x = c.X
    for label, on in (("Rok", True), ("Sem. 1", False), ("Sem. 2", False)):
        x += c.chip(x, c.y, label, on=on, size=12, h=26) + 6
    c.y += 38
    if banner:
        c.banner([[("⚠️ 6 dni czeka na usprawiedliwienie. Tekst do wysłania jest na dole karty.", TXT, 400)]], RED, 12.5)
    c.rect(c.X, c.y, c.CW, 42, "#e8e8e8", 21)
    third = (c.CW - 8) / 3
    for i, label in enumerate(("📅 Kalendarz", "📋 Lista", "📚 Przedmioty")):
        x = c.X + 4 + i * third
        if i == active:
            c.rect(x, c.y + 4, third, 34, BLUE, 17)
        c.text(x + third / 2, c.y + 26, label, 13, "#fff" if i == active else TXT, 600, "middle")
    c.y += 54


def frekwencja_kalendarz():
    c = Card()
    frekwencja_top(c, 0)
    c.text(c.X + c.CW / 2, c.y + 14, "grudzień 2026", 14, TXT, 600, "middle")
    for cx_ in (c.X + c.CW / 2 - 100, c.X + c.CW / 2 + 100):
        c.o.append(f'<circle cx="{cx_}" cy="{c.y+9}" r="14" fill="none" stroke="{LINE}"/>')
    c.text(c.X + c.CW / 2 - 100, c.y + 14, "‹", 15, TXT, 400, "middle")
    c.text(c.X + c.CW / 2 + 100, c.y + 14, "›", 15, TXT, 400, "middle")
    c.y += 32
    cw = c.CW / 7
    for i, d in enumerate(("Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd")):
        c.text(c.X + cw * i + cw / 2, c.y + 10, d, 11, "#9e9e9e", 400, "middle")
    c.y += 18
    marks = {2: GREEN, 4: ORANGE, 8: RED, 9: RED, 10: RED, 11: RED, 14: RED, 16: RED}
    for dzien in range(1, 32):
        pos = dzien + 0                       # 1 grudnia 2026 to wtorek (indeks 1)
        col, row = (pos) % 7, (pos) // 7
        x, y = c.X + col * cw, c.y + row * 44
        if dzien in marks:
            c.rect(x + 3, y, cw - 6, 40, "#f0f0f0", 8)
            c.o.append(f'<circle cx="{x+cw/2}" cy="{y+30}" r="4" fill="{marks[dzien]}"/>')
        if dzien == 18:
            c.rect(x + 3, y, cw - 6, 40, "none", 8, "#bdbdbd")
        c.text(x + cw / 2, y + 20, str(dzien), 13, TXT if dzien in marks else "#757575", 500 if dzien in marks else 400, "middle")
    c.y += 44 * 5 + 6
    x = c.X
    for col, label in ((RED, "nieusprawiedliwiona"), (GREEN, "usprawiedliwiona"), (ORANGE, "spóźnienie")):
        c.o.append(f'<circle cx="{x+4}" cy="{c.y+6}" r="4" fill="{col}"/>')
        c.text(x + 13, c.y + 10, label, 11.5, SUB)
        x += 28 + tw(label, 11.5)
    c.y += 20
    return c.svg("librus-frekwencja-card, kalendarz (dane zmyślone)")


def frekwencja_usprawiedliwienie():
    c = Card()
    c.text(c.X, c.y + 18, "✉️ Usprawiedliwienie dla wychowawcy", 16, TXT, 600)
    c.y += 34
    c.text(c.X, c.y + 10, "Dni do usprawiedliwienia (zaznaczone wszystkie, odznacz niepotrzebne)", 11.5, SUB)
    c.y += 20
    x = c.X
    for label in ("08.12", "09.12", "10.12", "11.12", "14.12", "16.12 (część)"):
        x += c.chip(x, c.y, label, on=True, size=12, h=26) + 6
    c.y += 38
    c.text(c.X, c.y + 10, "Przyczyna", 11.5, SUB)
    c.y += 20
    x = c.X
    for label, on in (("Choroba", True), ("Wizyta lekarska", False), ("Sprawy rodzinne", False), ("Bez przyczyny", False)):
        x += c.chip(x, c.y, label, on=on, size=12, h=26) + 6
    c.y += 38
    c.spans(c.X, c.y + 10, [("Temat: ", SUB, 400), ("Usprawiedliwienie nieobecności – Ola, 08.12–16.12.2026", TXT, 400)], 11.5)
    c.y += 20
    lines = ["Dzień dobry,", "",
             "uprzejmie proszę o usprawiedliwienie nieobecności",
             "mojego dziecka (Ola) w dniach od 08.12.2026 do",
             "14.12.2026 oraz 16.12.2026 (lekcje 3–5). Przyczyną",
             "nieobecności była choroba.", "",
             "Z poważaniem", "[imię i nazwisko rodzica]"]
    h = 24 + 21 * len(lines)
    c.rect(c.X, c.y, c.CW, h, "#f0f0f0", 8, "#d6d6d6")
    for i, t in enumerate(lines):
        c.text(c.X + 14, c.y + 28 + 21 * i, t, 13.5, TXT)
    c.y += h + 12
    c.rect(c.X, c.y, 134, 36, BLUE, 8)
    c.text(c.X + 67, c.y + 23, "📋 Kopiuj treść", 13, "#fff", 500, "middle")
    c.rect(c.X + 144, c.y, 128, 36, "#fff", 8, "#d0d0d0")
    c.text(c.X + 208, c.y + 23, "📋 Kopiuj temat", 13, TXT, 500, "middle")
    c.y += 44
    return c.svg("librus-frekwencja-card, usprawiedliwienie dla wychowawcy (dane zmyślone)")


# ====================================================================== wbudowane karty i powiadomienia
def proste_karty():
    c = Card()
    c.text(c.X, c.y + 18, "📚 Oceny", 20, TXT, 500)
    c.y += 36
    for icon, name, val in (("📊", "Średnia ocen", "4,12"), ("🎓", "Oceny", "34"), ("🍀", "Szczęśliwy numerek", "12")):
        c.o.append(f'<circle cx="{c.X+12}" cy="{c.y+14}" r="11" fill="{BLUE}" fill-opacity=".18"/>')
        c.text(c.X + 12, c.y + 19, icon, 12, TXT, 400, "middle")
        c.text(c.X + 36, c.y + 19, name, 14)
        c.text(c.R, c.y + 19, val, 14, TXT, 400, "end")
        c.y += 34

    def sep(title):
        c.o.append(f'<path d="M{c.M} {c.y+8} H{c.W-c.M}" stroke="{LINE}" stroke-width="8"/>')
        c.y += 24
        c.text(c.X, c.y + 14, title, 11, SUB, 700, extra=' letter-spacing=".08em"')
        c.y += 26

    sep("TYPE: GAUGE")
    cx, cy = c.W / 2, c.y + 82
    for d, col in ((f"M{cx-80} {cy} A80 80 0 0 1 {cx+80} {cy}", "#e8e8e8"), (f"M{cx-80} {cy} A80 80 0 0 1 {cx+47} {cy-64.7}", ORANGE)):
        c.o.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="18"/>')
    c.text(cx, cy - 6, "4,45", 26, TXT, 500, "middle")
    c.text(cx, cy + 24, "Matematyka", 14, TXT, 400, "middle")
    c.y = cy + 30

    sep("TYPE: MARKDOWN · WIADOMOŚCI")
    c.text(c.X, c.y + 18, "📬 Wiadomości", 20, TXT, 500)
    c.y += 34
    for dot, title, clip, meta in (("🔴", "Zgoda na wycieczkę", " 📎", "Anna Wzorcowa · 2026-10-13"),
                                   ("⚪", "Konkurs matematyczny", "", "Ewa Przykładowa · 2026-10-09")):
        c.spans(c.X, c.y + 14, [(dot + " ", TXT, 400), (title, TXT, 700), (clip, TXT, 400)], 14)
        c.text(c.X, c.y + 34, meta, 13)
        c.y += 48

    sep("TYPE: MARKDOWN · PLAN TYGODNIA")
    c.text(c.X, c.y + 16, "📅 12.10–16.10", 17, TXT, 600)
    c.y += 28
    widths = [34] + [(c.CW - 34) / 5] * 5
    rows = [["Nr", "Pn 12.10", "Wt 13.10", "Śr 14.10", "Cz 15.10", "Pt 16.10"],
            ["1", "Matematyka", "Biologia", "Geografia", "Język angi", "Matematyka"],
            ["2", "Język pols", "Matematyka", "Język pols", "Muzyka", "Fizyka"],
            ["3", "Język angi", "Chemia ⚠", "Matematyka 📝", "Plastyka", "Historia ❌"]]
    for i, row in enumerate(rows):
        x = c.X
        for w, t in zip(widths, row):
            c.rect(x, c.y, w, 26, "#f6f6f6" if i == 0 else "none", 0, LINE)
            c.text(x + w / 2, c.y + 17, t, 10.5, TXT, 700 if i == 0 or w == 34 else 400, "middle")
            x += w
        c.y += 26
    c.y += 4
    return c.svg("Proste karty z wbudowanych elementów HA (dane zmyślone)")


def powiadomienia():
    c = Card()
    c.text(c.W / 2, c.y + 30, "19:00", 34, TXT, 300, "middle")
    c.text(c.W / 2, c.y + 52, "środa, 14 października", 13, SUB, 400, "middle")
    c.y += 68
    for title, lines in (
        ("🎓 Ola Przykładowa: 5", ["Matematyka (Praca domowa), Anna Wzorcowa"]),
        ("📬 Ola Przykładowa: Anna Wzorcowa", ["Zgoda na wycieczkę 📎"]),
        ("⚠️ Ola Przykładowa: uwaga", ["Olga Wzorek: Rozmowy na lekcji mimo upomnień."]),
        ("✏️ Ola Przykładowa: zmienione ogłoszenie: Zebranie", ["Nowa treść (wersja 2): Zebranie o godz. 17:30…"]),
        ("🎒 Plecak na jutro", ["Przedmioty: Język angielski, Muzyka, Plastyka, WF", "🏠 Język polski: Opis bohatera – min. 200 słów"]),
    ):
        h = 52 + 18 * len(lines)
        c.rect(c.X, c.y, c.CW, h, "#f3f4f6", 18)
        c.rect(c.X + 14, c.y + 11, 16, 16, "#18bcf2", 4)
        c.text(c.X + 36, c.y + 24, "Home Assistant · teraz", 11.5, SUB)
        c.text(c.X + 14, c.y + 44, title, 13.5, TXT, 700)
        for i, t in enumerate(lines):
            c.text(c.X + 14, c.y + 62 + 18 * i, t, 12.5, "#444")
        c.y += h + 8
    return c.svg("Powiadomienia na telefon z blueprintów (dane zmyślone)")


# ====================================================================== schemat
def jak_dziala():
    d = Diagram("jak-dziala", 1080, 372, "Jak działa integracja: Librus, Home Assistant, karty i powiadomienia")
    d.zone(250, 8, 560, 318, "HOME ASSISTANT", "#f0f9ff", "#7dd3fc", "#075985")
    d.zone(850, 8, 222, 318, "CO WIDZI RODZIC", "#f0fdf4", "#86efac", "#166534", dash="6 4")

    d.integ("M180 126 H280")
    d.tag(215, 112, "co 2 h", None, "middle")
    d.arrow("M460 126 H508 V90 H566")
    d.arrow("M460 126 H508 V176 H566")
    d.arrow("M460 126 H508 V262 H566")
    d.arrow("M780 90 H880")
    d.writes("M780 176 H880")
    d.arrow("M780 262 H830 V106 H880")

    d.node(8, 92, 172, 68, "Librus Synergia", ["dziennik szkoły", "lub przedszkola"], "grey")
    d.node(280, 92, 180, 68, "Librus APIX", ["integracja", "(librus-apix)"], "svc")
    d.node(566, 60, 214, 60, "Sensory", ["oceny, plan, terminarz…"], "step")
    d.node(566, 146, 214, 60, "Zdarzenia", ["librus_apix_nowa_ocena…"], "step")
    d.node(566, 232, 214, 60, "Archiwum ogłoszeń", ["także usunięte i zmienione"], "done")
    d.node(880, 60, 172, 60, "Karty Lovelace", ["3 karty w zestawie"], "done")
    d.node(880, 146, 172, 60, "Telefon", ["blueprinty i automatyzacje"], "done")
    d.legend(16, 356, [("integ", "pobieranie z Librusa"), ("lookup", "dane dla kart"), ("writes", "zdarzenia i powiadomienia")], col_w=240)
    return d.h, d.svg().replace("<svg ", f'<svg width="{d.w}" height="{d.h}" ', 1)


DIAGRAMS = {
    "jak-dziala": jak_dziala,
    "karta-dzis": karta_dzis, "karta-jutro": karta_jutro, "karta-tydzien": karta_tydzien,
    "karta-zadania": karta_zadania, "karta-plecak": karta_plecak, "karta-ogloszenia": karta_ogloszenia,
    "terminarz-agenda": terminarz_agenda, "terminarz-miesiac": terminarz_miesiac,
    "oceny-os": oceny_os, "oceny-przedmioty": oceny_przedmioty,
    "frekwencja-kalendarz": frekwencja_kalendarz, "frekwencja-usprawiedliwienie": frekwencja_usprawiedliwienie,
    "proste-karty": proste_karty, "powiadomienia": powiadomienia,
}


def render(svg: Path, png: Path, w: int, h: int):
    with tempfile.TemporaryDirectory() as tmp:
        html = Path(tmp) / "p.html"
        html.write_text(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:#fafafa}}svg{{display:block}}</style>{svg.read_text()}', encoding="utf-8")
        shot = Path(tmp) / "p.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                        f"--user-data-dir={tmp}/profil", f"--window-size={w},{h}", f"--screenshot={shot}", html.as_uri()],
                       check=True, capture_output=True, timeout=60)
        png.write_bytes(shot.read_bytes())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or DIAGRAMS:
        h, svg = DIAGRAMS[name]()
        path = OUT / f"{name}.svg"
        path.write_text(svg, encoding="utf-8")
        render(path, path.with_suffix(".png"), 1080 if name == "jak-dziala" else Card.W, h)
        print(path.with_suffix(".png").relative_to(ROOT), f"{h}px")


if __name__ == "__main__":
    main()
