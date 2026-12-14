"""Wspólne reguły nazewnictwa plików eksportu (folder docelowy, oczyszczanie
znaków niedozwolonych w nazwie) — używane przez krok 4 (Zlecenie), krok 5
(Dane Traffic + plik wydawcy zewnętrznego) i MCP, żeby wszystkie trafiały do
tego samego folderu."""
import re
from pathlib import Path

from app.services import numeracja, sciezki

FOLDER_EKSPORTU_DOMYSLNY = sciezki.FOLDER_DOMYSLNY

_NIEDOZWOLONE = re.compile(r'[\\/:*?"<>|]')


def oczysc_nazwe(s: str) -> str:
    s = _NIEDOZWOLONE.sub("-", s.strip())
    s = re.sub(r"\s+", "_", s)
    return re.sub(r"_+", "_", s).strip("_")


def folder_zlecenia(nr_zlecenia: str, account_manager: str | None = None) -> Path:
    """Folder = <folder konta na rok numeru>/<sam numer> (nazwy kampanii bywają
    bardzo długie i przekroczyłyby limit ścieżki). BladSciezek, gdy rok nie
    ma skonfigurowanego folderu albo folder nie istnieje."""
    baza, _ = sciezki.folder_bazowy(account_manager, numeracja.rok_numeru(nr_zlecenia))
    return baza / oczysc_nazwe(nr_zlecenia)


def nazwa_pliku_zlecenie(nr_zlecenia: str, nazwa_kampanii: str) -> str:
    return oczysc_nazwe(f"Zlecenie_{nr_zlecenia}_{nazwa_kampanii}")


def nazwa_pliku_dane_traffic(nr_zlecenia: str, nazwa_kampanii: str) -> str:
    """DANE_ + nazwa pliku zlecenia bez "Zlecenie_"."""
    return "DANE_" + nazwa_pliku_zlecenie(nr_zlecenia, nazwa_kampanii).removeprefix("Zlecenie_")


# Nazwy plików dla wydawców zewnętrznych (KIDOZ/Adverty/Odeeo/Crazygames/
# POKI) - różnią się wzorcem per wydawca, patrz app/services/generator_wydawcy.py
# (_nazwa_pliku_purchase / _nazwa_pliku_crazygames / _nazwa_pliku_poki).
