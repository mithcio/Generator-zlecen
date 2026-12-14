"""Ustawienia aplikacji trwałe między sesjami (panel Ustawienia, ikona koła
zębatego w prawym górnym rogu): rejestry numerów i foldery zleceń (osobno dla
konta i roku, patrz sciezki.py), domyślny account manager itd.

W przeciwieństwie do app/data/*.json (dane wsadowe generowane
app/services/export_seed_data.py) ten plik jest jedynym, który edytuje
bezpośrednio użytkownik przez UI — stąd nie ma go w .gitignore razem z
resztą wrażliwych danych, ale i tak nie trafia do repo (ścieżki są
specyficzne dla maszyny)."""
import copy
import json
from pathlib import Path

from app.services.lokalizacje import czy_spakowana_appka, katalog_danych_uzytkownika


def _katalog_ustawien() -> Path:
    """W spakowanej appce app/data/ żyje w tymczasowym folderze
    rozpakowywanym na nowo przy każdym starcie — zapis tam zniknąłby przy
    następnym uruchomieniu. Ustawienia (ścieżki do rejestrów numerów i
    inne) muszą przetrwać między sesjami, więc w wersji spakowanej trafiają
    do trwałego folderu danych użytkownika (patrz lokalizacje.py); w wersji
    uruchamianej z kodu źródłowego zostają jak dotąd w app/data/, żeby nie
    zaskakiwać podczas developmentu."""
    if czy_spakowana_appka():
        return katalog_danych_uzytkownika()
    return Path(__file__).resolve().parent.parent / "data"


DATA_PLIK = _katalog_ustawien() / "ustawienia.json"

DOMYSLNE = {
    "sciezka_numery_zlecen": None,
    "domyslny_account_manager": None,
    "folder_eksportu": None,
    # Nazwy funkcji i separator argumentów w formułach wklejanych jako tekst
    # do pliku kampanii (patrz eksport_wiersza.py) zależą od językowej wersji
    # Excela na komputerze, na którym się je wklei - "EN" (IF/INDIRECT/ROW,
    # przecinek) albo "PL" (JEŻELI/ADR.POŚR/WIERSZ, średnik). Domyślnie "EN",
    # bo to dotychczasowe (jedyne) zachowanie appki.
    "jezyk_excel": "EN",
    # Czy kolumna Uwagi wiersza wklejanego do pliku kampanii i pole 4.7 Uwagi
    # na zleceniu dla klienta mają być tym samym tekstem (w obie strony:
    # eksport_wiersza.py przy generowaniu wiersza, parser_wiersza.py przy
    # wklejaniu) - domyślnie False, bo to dwa pojęciowo różne pola (patrz
    # komentarze w tych modułach), scalenie jest świadomym wyborem użytkownika.
    "uwagi_wspolne": False,
    # Klient bezpośredni (Sp. z o.o.) niesie tę samą nazwę w Dom Mediowy i
    # Klient (patrz krok2_dane_kampanii.py) - przy generowaniu wiersza do
    # pliku kampanii (eksport_wiersza.py) trzeba wybrać, w KTÓREJ z tych
    # dwóch kolumn ją zapisać (druga zostaje pusta) - to kwestia osobistego
    # przyzwyczajenia w zespole, nie ma jednej poprawnej konwencji.
    # "agencja" (Dom Mediowy) - dotychczasowe, domyślne zachowanie.
    "klient_bezposredni_pole": "agencja",
    # {konto: {"2027": {"sciezka_numery_zlecen": ..., "folder_eksportu": ...}}}
    # - patrz app/services/sciezki.py. Dwa klucze na górze to wpis dla 2026.
    "sciezki": {},
}


def plik_ustawien() -> str:
    """Pełna ścieżka pliku ustawień, z którego korzysta TEN proces (appka, serwer
    MCP i testy mogą czytać różne pliki - patrz _katalog_ustawien)."""
    return str(DATA_PLIK)


def wczytaj() -> dict:
    if not DATA_PLIK.exists():
        return copy.deepcopy(DOMYSLNE)
    with open(DATA_PLIK, encoding="utf-8") as f:
        zapisane = json.load(f)
    return {**copy.deepcopy(DOMYSLNE), **zapisane}


def zapisz(**zmiany) -> dict:
    stan = wczytaj()
    stan.update(zmiany)
    DATA_PLIK.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_PLIK, "w", encoding="utf-8") as f:
        json.dump(stan, f, ensure_ascii=False, indent=2)
    return stan
