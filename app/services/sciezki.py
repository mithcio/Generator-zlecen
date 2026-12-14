"""Ścieżki zależne od roku i konta: rejestr numerów (osobny plik na każdy rok) i
folder zleceń. Rok zlecenia wynika z daty startu kampanii.

W ustawienia.json: {"sciezki": {konto: {"2027": {"sciezka_numery_zlecen": ...,
"folder_eksportu": ...}}}}. Dawne pojedyncze klucze (sciezka_numery_zlecen,
folder_eksportu) są czytane jako wpis dla roku 2026 dla każdego konta. Dla
innych lat nie ma żadnego zapasu - brak wpisu to błąd, nigdy cichy powrót
do 2026."""
import re
import sys
from datetime import date
from pathlib import Path

from app.services import ustawienia
from app.services.konta import KONTA, KONTO_DOMYSLNE

ROK_BAZOWY = 2026
WSZYSTKIE = "*"
KLUCZ_REJESTRU = "sciezka_numery_zlecen"
KLUCZ_FOLDERU = "folder_eksportu"
FOLDER_DOMYSLNY = Path.home() / "Zlecenia_Mediafarm"


class BladSciezek(Exception):
    """Brak ścieżki dla (konto, rok) albo folder z Ustawień nie istnieje - do
    poprawienia przez użytkownika w Ustawieniach."""


def mobilna() -> bool:
    return sys.platform in ("android", "ios")


def lata() -> list[int]:
    dzis = date.today().year
    return sorted({ROK_BAZOWY, ROK_BAZOWY + 1, dzis, dzis + 1})


def plik_roku(nazwa: str, rok: int | None) -> str:
    """Nazwa pliku cache dla roku: podmioty.json (2026) / podmioty_2027.json."""
    if not rok or rok <= ROK_BAZOWY:
        return nazwa
    rdzen, _, rozszerzenie = nazwa.rpartition(".")
    return f"{rdzen}_{rok}.{rozszerzenie}"


def dla(konto: str | None, rok: int) -> dict:
    """Skuteczne ścieżki konta w danym roku: {klucz: wartość albo None}."""
    stan = ustawienia.wczytaj()
    zapisane = stan.get("sciezki") or {}
    wynik = {KLUCZ_REJESTRU: None, KLUCZ_FOLDERU: None}
    if rok == ROK_BAZOWY:
        wynik = {k: stan.get(k) for k in wynik}
    for wlasciciel in (WSZYSTKIE, konto or konto_uzytkownika()):
        wpis = (zapisane.get(wlasciciel) or {}).get(str(rok)) or {}
        wynik.update({k: v for k, v in wpis.items() if k in wynik and v})
    return wynik


def konto_uzytkownika() -> str:
    return ustawienia.wczytaj().get("domyslny_account_manager") or KONTO_DOMYSLNE


def rejestr(konto: str | None, rok: int) -> str:
    sciezka = dla(konto, rok)[KLUCZ_REJESTRU]
    if not sciezka:
        raise BladSciezek(
            f"Nie ustawiono pliku z numerami zleceń na rok {rok} dla konta „{konto or konto_uzytkownika()}” "
            "- ustaw ścieżkę w Ustawieniach (ikona koła zębatego)."
        )
    if not Path(sciezka).exists():
        raise BladSciezek(f"Plik z numerami zleceń na rok {rok} nie istnieje: {sciezka}")
    return sciezka


def rejestr_do_odczytu(rok: int) -> str | None:
    """Rejestr roku do czytania podmiotów (plik wspólny - wystarczy ścieżka
    dowolnego konta, własne najpierw). None gdy nikt nie ma go ustawionego."""
    for konto in [konto_uzytkownika(), *KONTA]:
        sciezka = dla(konto, rok)[KLUCZ_REJESTRU]
        if sciezka and Path(sciezka).exists():
            return sciezka
    return None


def wariant_z_apostrofem(folder: Path) -> Path:
    """Ten sam folder z apostrofem albo bez na początku ostatniego segmentu
    ('2026 <-> 2026) - zmiana nazw na wspólnym OneDrive w styczniu 2027."""
    nazwa = folder.name
    return folder.with_name(nazwa[1:] if nazwa.startswith("'") else f"'{nazwa}")


def folder_bazowy(konto: str | None, rok: int) -> tuple[Path, Path | None]:
    """(folder istniejący na dysku, ścieżka z Ustawień jeśli trzeba było użyć
    wariantu z/bez apostrofu - do zaproponowania zapisania poprawki)."""
    ustawiony = dla(konto, rok)[KLUCZ_FOLDERU]
    if not ustawiony:
        if rok == ROK_BAZOWY or mobilna():
            return FOLDER_DOMYSLNY, None
        raise BladSciezek(
            f"Nie ustawiono folderu zleceń na rok {rok} dla konta „{konto or konto_uzytkownika()}” "
            "- ustaw go w Ustawieniach (ikona koła zębatego)."
        )
    folder = Path(ustawiony)
    if folder.is_dir():
        return folder, None
    wariant = wariant_z_apostrofem(folder)
    if wariant.is_dir():
        return wariant, folder
    raise BladSciezek(f"Brak folderu zleceń na rok {rok}: {folder} (nie ma też „{wariant.name}” obok).")


def zapisz_wpis(konto: str, rok: int, **wartosci) -> None:
    zapisane = dict(ustawienia.wczytaj().get("sciezki") or {})
    konta = dict(zapisane.get(konto) or {})
    konta[str(rok)] = {**(konta.get(str(rok)) or {}), **wartosci}
    zapisane[konto] = konta
    ustawienia.zapisz(sciezki=zapisane)


def foldery_z_numerem(numer: str, rok: int) -> tuple[list[Path], list[str]]:
    """(foldery/pliki zleceń tego roku z tym numerem u dowolnego z kont,
    konta, których folderu nie dało się sprawdzić)."""
    prefiks, _, nnn = numer.split("/")
    wzorzec = re.compile(rf"(?<![0-9A-Za-z]){prefiks}[-_ ]{rok}[-_ ]{nnn}(?!\d)")
    trafienia: list[Path] = []
    niesprawdzone: list[str] = []
    sprawdzone: set[Path] = set()
    zapisane = ustawienia.wczytaj().get("sciezki") or {}
    for konto in KONTA:
        ustawiony = dla(konto, rok)[KLUCZ_FOLDERU]
        # Stary, pojedynczy klucz folderu (wpis 2026) to folder właściciela
        # komputera - u pozostałych kont nie liczy się jako sprawdzenie.
        jawny = any(
            ((zapisane.get(w) or {}).get(str(rok)) or {}).get(KLUCZ_FOLDERU) for w in (konto, WSZYSTKIE)
        )
        if not ustawiony or (not jawny and konto != konto_uzytkownika()):
            niesprawdzone.append(konto)
            continue
        folder = Path(ustawiony)
        istniejace = [f for f in (folder, wariant_z_apostrofem(folder)) if f.is_dir()]
        if not istniejace:
            niesprawdzone.append(konto)
        for f in istniejace:
            if f not in sprawdzone:
                sprawdzone.add(f)
                trafienia.extend(p for p in f.iterdir() if wzorzec.search(p.name))
    return trafienia, niesprawdzone
