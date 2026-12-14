"""Odwrotność parser_wiersza.py: buduje wiersz(e) gotowe do wklejenia do pliku
kampanii (jeden wiersz = jeden okres/miesiąc), dokładnie kolumny A-O:
Nazwa Kampanii, DOM Mediowy, Klient, Zlecający, Target, Przejściowa, Format
reklamowy, Podmiot realizujący, Uwagi, Model sprzedaży, Koszt jednostkowy,
Nr_zlecenia, Budżet, Data startu, Data końca.

Kolumna P (Liczba) to formuła tabeli w pliku kampanii - nie eksportujemy jej,
żeby wklejenie jej nie nadpisało.
"""
import re
from datetime import date

from app.models.okres import Okres
from app.models.zlecenie import Zlecenie
from app.services import listy_kampanii, ustawienia
from app.services.przejsciowa import oblicz_przejsciowa

# Accounty, u których nazwa kampanii w wierszu do pliku kampanii dostaje
# przedrostek "rrrr.mm_" (miesiąc startu CAŁEJ kampanii, nie danego okresu -
# wszystkie wiersze kampanii przejściowej mają ten sam przedrostek). Warunek
# to ustawienie "domyślny account manager" - tak jak w prośbie użytkownika.
ACCOUNTY_Z_PREFIKSEM_DATY = {"Igor Samul"}

# Accounty bez domów mediowych (sami klienci bezpośredni): klient idzie do
# kolumny Klient, a DOM Mediowy zostaje pusty - niezależnie od ustawienia.
ACCOUNTY_BEZ_DOMOW_MEDIOWYCH = {"Marta Urbańska"}

_STARY_PREFIKS = re.compile(r"^\d{2}\.\d{4}_")  # "08.2026_" - dawna konwencja
_NOWY_PREFIKS = re.compile(r"^\d{4}\.\d{2}_")


def _nazwa_z_prefiksem(nazwa: str, start: date) -> str:
    """Dokłada "rrrr.mm_" przed nazwą kampanii. Nazwa, która już ma taki
    przedrostek, zostaje bez zmian; dawny "mm.rrrr_" jest zastępowany nowym
    (żeby nie wyszło "2026.11_11.2026_...")."""
    if _NOWY_PREFIKS.match(nazwa):
        return nazwa
    return f"{start.year}.{start.month:02d}_{_STARY_PREFIKS.sub('', nazwa)}"


def _fmt_liczba(x: float, jezyk_excel: str) -> str:
    """Separator dziesiętny też zależy od językowej wersji Excela (jak nazwy
    funkcji w _formula_liczby) - wklejony tekst typu "29.4" nie jest
    rozpoznawany jako liczba przez polski Excel (oczekuje przecinka), więc
    zostaje tekstem i psuje dalsze wyliczenia w pliku kampanii."""
    s = str(int(x)) if x == int(x) else f"{x:.2f}"
    return s.replace(".", ",") if jezyk_excel == "PL" else s


def _zbuduj_wiersz(
    zlecenie: Zlecenie,
    okres: Okres,
    jezyk_excel: str,
    uwagi_wspolne: bool,
    klient_bezposredni_pole: str,
    prefiks_daty: bool,
    przejsciowa: str,
) -> str:
    pola = zlecenie.pola
    nazwa_kampanii = (
        _nazwa_z_prefiksem(pola.nazwa_kampanii, zlecenie.data_startu) if prefiks_daty else pola.nazwa_kampanii
    )
    if pola.podmiot_realizujacy == "Sp. k.":
        dom_mediowy = pola.dom_mediowy
        klient = pola.klient
    else:
        # Klient bezpośredni (Sp. z o.o.) - dom_mediowy i klient niosą tę samą
        # wartość (patrz krok2_dane_kampanii.py); w której kolumnie pliku
        # kampanii ją zapisać to kwestia osobistego przyzwyczajenia w zespole
        # (ustawienie "Klient bezpośredni w polu Agencja/Klient") - domyślnie
        # w Agencja (Dom Mediowy), jak dotychczas.
        if klient_bezposredni_pole == "klient" or pola.account_manager in ACCOUNTY_BEZ_DOMOW_MEDIOWYCH:
            dom_mediowy, klient = "", pola.dom_mediowy
        else:
            dom_mediowy, klient = pola.dom_mediowy, ""

    kolumny = [
        nazwa_kampanii,
        dom_mediowy,
        klient,
        pola.zlecajacy,
        pola.target,
        przejsciowa,
        pola.format_reklamowy,
        pola.podmiot_realizujacy,
        # Kolumna Uwagi w pliku kampanii to domyślnie co innego niż
        # Zlecenie.pola.uwagi (uwaga na dokumencie dla klienta) - zostaje
        # pusta, chyba że ustawienie "Wspólne pole Uwagi" każe je scalić.
        pola.uwagi if uwagi_wspolne else "",
        pola.model_sprzedazy,
        _fmt_liczba(pola.koszt_jednostkowy, jezyk_excel),
        pola.nr_zlecenia,
        _fmt_liczba(okres.budzet, jezyk_excel),
        okres.data_startu.strftime("%d.%m.%Y"),
        okres.data_konca.strftime("%d.%m.%Y"),
    ]
    return "\t".join(str(k) if k is not None else "" for k in kolumny)


def zbuduj_wiersze_do_wklejenia_per_okres(
    zlecenie: Zlecenie,
    jezyk_excel: str | None = None,
    uwagi_wspolne: bool | None = None,
    klient_bezposredni_pole: str | None = None,
    prefiks_daty: bool | None = None,
) -> list[tuple[Okres, str]]:
    """Jak zbuduj_wiersze_do_wklejenia, ale zwraca listę (okres, wiersz) -
    do pokazania jako osobne pole tekstowe per miesiąc, każde podpisane
    zakresem dat, którego dotyczy (każdy miesiąc trafia do innej zakładki
    pliku kampanii, więc jedno wspólne pole tekstowe myliło, do której
    zakładki wkleić który wiersz).

    jezyk_excel: "EN"/"PL" - domyślnie (None) brany z Ustawień, bo zależy od
    komputera, na którym wiersz zostanie wklejony, nie od danych zlecenia."""
    if (
        jezyk_excel is None or uwagi_wspolne is None
        or klient_bezposredni_pole is None or prefiks_daty is None
    ):
        biezace = ustawienia.wczytaj()
        jezyk_excel = jezyk_excel if jezyk_excel is not None else biezace["jezyk_excel"]
        uwagi_wspolne = uwagi_wspolne if uwagi_wspolne is not None else bool(biezace["uwagi_wspolne"])
        klient_bezposredni_pole = (
            klient_bezposredni_pole
            if klient_bezposredni_pole is not None
            else biezace["klient_bezposredni_pole"]
        )
        if prefiks_daty is None:
            prefiks_daty = biezace["domyslny_account_manager"] in ACCOUNTY_Z_PREFIKSEM_DATY
    posortowane = sorted(zlecenie.okresy, key=lambda o: o.data_startu)
    return [
        (
            okres,
            _zbuduj_wiersz(
                zlecenie, okres, jezyk_excel, uwagi_wspolne, klient_bezposredni_pole, prefiks_daty, przejsciowa
            ),
        )
        for okres, przejsciowa in zip(posortowane, oblicz_przejsciowa(posortowane))
    ]


def ostrzezenia_wierszy(zlecenie: Zlecenie) -> list[str]:
    """To, co właściciel ma zobaczyć przed wklejeniem wierszy do pliku kampanii."""
    ostrzezenia = [
        f"Okres {o.data_startu:%d.%m.%Y}–{o.data_konca:%d.%m.%Y} obejmuje więcej niż jeden miesiąc - "
        "plik kampanii ma osobny wiersz na każdy miesiąc (rozbij okres na miesiące)."
        for o in zlecenie.okresy
        if (o.data_startu.year, o.data_startu.month) != (o.data_konca.year, o.data_konca.month)
    ]
    wiersze = [(o.data_startu.year, w) for o, w in zbuduj_wiersze_do_wklejenia_per_okres(zlecenie)]
    return ostrzezenia + listy_kampanii.sprawdz_wiersze(wiersze, zlecenie.pola.account_manager)


def zbuduj_wiersze_do_wklejenia(
    zlecenie: Zlecenie,
    jezyk_excel: str | None = None,
    uwagi_wspolne: bool | None = None,
    klient_bezposredni_pole: str | None = None,
    prefiks_daty: bool | None = None,
) -> str:
    """Jeden wiersz tekstu per okres (miesiąc), rozdzielone nowymi liniami -
    gotowe do wklejenia bezpośrednio do zakładek miesięcznych pliku kampanii."""
    return "\n".join(
        wiersz
        for _, wiersz in zbuduj_wiersze_do_wklejenia_per_okres(
            zlecenie, jezyk_excel, uwagi_wspolne, klient_bezposredni_pole, prefiks_daty
        )
    )
