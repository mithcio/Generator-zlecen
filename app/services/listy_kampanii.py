"""Sprawdzenie wiersza eksportu względem list rozwijanych pliku kampanii
(arkusz Listy). Wklejenie tekstu omija walidację Excela, więc bez tego wartość
spoza listy weszłaby do pliku po cichu. Plik kampanii jest tylko czytany, a
listy (nazwy klientów) nigdy nie trafiają do kodu ani na dysk.
"""
import warnings
from pathlib import Path

import openpyxl

from app.services import sciezki

# numer kolumny wiersza (od 0) -> (nagłówek, tabela w arkuszu Listy)
KOLUMNY_Z_LISTA = {
    1: ("DOM Mediowy", "tblDomyMediowe"),
    2: ("Klient", "tblKlienci"),
    4: ("Target", "tblTargety"),
    5: ("Przejściowa", "tblPrzejsciowa"),
    6: ("Format reklamowy", "tblFormaty"),
    7: ("Podmiot realizujący", "tblPodmioty"),
    9: ("Model sprzedaży", "tblModele"),
}
PIERWSZY_ROK_Z_LISTAMI = 2027


def plik_kampanii(konto: str | None, rok: int) -> Path | None:
    """<Imię>_Kampanie_MediaFarm_<rok>.xlsx/.xlsm obok rejestru numerów roku."""
    rejestr = sciezki.dla(konto, rok)[sciezki.KLUCZ_REJESTRU]
    if not rejestr:
        return None
    imie = (konto or sciezki.konto_uzytkownika()).split()[0]
    pliki = sorted(Path(rejestr).parent.glob(f"{imie}_Kampanie_MediaFarm_{rok}.xls[xm]"))
    return pliki[0] if pliki else None


def wczytaj_listy(plik: Path) -> dict[str, set[str]] | None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # rozszerzenia walidacji, których openpyxl nie zna
        wb = openpyxl.load_workbook(plik, data_only=True)
    if "Listy" not in wb.sheetnames:
        return None
    ws = wb["Listy"]
    return {
        nazwa: {str(w[0].value).strip() for w in ws[zakres][1:] if w[0].value not in (None, "")}
        for nazwa, zakres in ws.tables.items()
    }


def sprawdz_wiersze(wiersze: list[tuple[int, str]], konto: str | None) -> list[str]:
    """Ostrzeżenia o wartościach spoza list. `wiersze` to (rok okresu, wiersz):
    każdy wiersz trafia do pliku kampanii swojego roku, więc z listami tego
    pliku jest porównywany."""
    ostrzezenia: list[str] = []
    for rok in sorted({rok for rok, _ in wiersze}):
        komorki = [w.split("\t") for r, w in wiersze if r == rok]
        plik = plik_kampanii(konto, rok)
        try:
            listy = wczytaj_listy(plik) if plik else None
            powod = f"w {plik.name} nie ma arkusza Listy" if plik else "nie znaleziono pliku kampanii"
        except Exception as err:  # sprawdzenie nie może zablokować zlecenia
            listy, powod = None, f"nie da się odczytać {plik.name}: {err}"
        if listy is None:
            if rok >= PIERWSZY_ROK_Z_LISTAMI:
                ostrzezenia.append(f"Nie sprawdzono wiersza z listami pliku kampanii {rok}: {powod}.")
            continue
        for numer, (naglowek, tabela) in KOLUMNY_Z_LISTA.items():
            if not listy.get(tabela):  # pusta lista = właściciel jej nie prowadzi
                continue
            for wartosc in dict.fromkeys(k[numer].strip() for k in komorki):
                if wartosc and wartosc not in listy[tabela]:
                    ostrzezenia.append(
                        f"{naglowek} „{wartosc}” nie ma na liście w {plik.name} (arkusz Listy) - "
                        "popraw wartość albo dodaj ją do listy przed wklejeniem."
                    )
    return ostrzezenia
