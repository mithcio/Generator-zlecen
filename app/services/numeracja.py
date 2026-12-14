"""Rezerwacja numeru zlecenia w rejestrze Numery_zlecen_<rok>.xlsx (osobny plik
na każdy rok, ścieżki per konto - patrz sciezki.py).

Plik leży na wspólnym OneDrive i openpyxl zapisuje go w CAŁOŚCI, więc zapis z
nieaktualnej kopii kasuje cudze rezerwacje (12.12.2026 zniknęło ich 7, a jeden
numer dostały dwie osoby). Dlatego: świeży odczyt tuż przed zapisem, stop przy
pliku zablokowanym / tymczasowym / kopii konfliktowej, kontrola folderów zleceń
i weryfikacja po zapisie, że liczba zajętych zmieniła się dokładnie o jeden.
To nadal nie jest serwerowa blokada: kopii, której OneDrive jeszcze nie pobrał,
nie da się wykryć z tego komputera.

Arkusz "Numery zleceń": kolumny A-D = SP. K. (numer/status/data/użytkownik),
kolumny F-I = SP. Z O.O. (to samo przesunięte o kolumnę E jako separator).
"""
import os
import re
from datetime import date, datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment
from openpyxl.worksheet.worksheet import Worksheet

from app.services import sciezki
from app.services.konta import KONTA

ARKUSZ = "Numery zleceń"

PREFIKSY = {"Sp. k.": "K", "Sp. z o.o.": "S"}

KOLUMNY = {
    "Sp. k.": {"numer": "A", "status": "B", "data": "C", "akant": "D"},
    "Sp. z o.o.": {"numer": "F", "status": "G", "data": "H", "akant": "I"},
}

WYROWNANIE_SRODEK = Alignment(horizontal="center")
NR_TYMCZASOWY = "(zostanie nadany przy generowaniu)"
_WZORZEC_NUMERU = re.compile(r"^([KS])/(\d{4})/(\d+)$")


class BladNumeracji(Exception):
    """Ścieżka do pliku nieustawiona/nieprawidłowa, brak zakładki, brak
    wolnych numerów, plik zajęty przez inny program — wszystko, co
    użytkownik musi sam poprawić (w Ustawieniach albo w samym pliku), a nie
    błąd programu."""


def _sprawdz_podmiot(podmiot_realizujacy: str) -> None:
    if podmiot_realizujacy not in KOLUMNY:
        raise ValueError(
            f"Nieznany podmiot realizujący: {podmiot_realizujacy!r} "
            f"(oczekiwano: {', '.join(KOLUMNY)})"
        )


def _sprawdz_konto(account_manager: str | None) -> str:
    """Zwraca konto w pisowni z listy - tylko taka trafia do rejestru."""
    for konto in KONTA:
        if konto.casefold() == str(account_manager or "").strip().casefold():
            return konto
    else:
        raise BladNumeracji(
            f"Numer można zarezerwować tylko na pełne imię i nazwisko konta ({', '.join(KONTA)}), "
            f"a nie „{account_manager or ''}”."
        )


def _normalizuj_numer(numer: str) -> str:
    """Rejestr trzyma numery jako K/2026/001, a w nazwach plików i folderów
    ten sam numer występuje jako K-2026-001 - przy szukaniu w rejestrze oba
    zapisy oznaczają to samo."""
    return str(numer).strip().replace("-", "/")


def rok_numeru(numer: str) -> int:
    trafienie = _WZORZEC_NUMERU.match(_normalizuj_numer(numer))
    if not trafienie:
        raise BladNumeracji(f"Niepoprawny numer zlecenia „{numer}” (oczekiwano np. K/2027/001).")
    return int(trafienie.group(2))


def _sciezka_pliku(account_manager: str | None, rok: int) -> str:
    try:
        return sciezki.rejestr(account_manager, rok)
    except sciezki.BladSciezek as err:
        raise BladNumeracji(str(err)) from err


def sprawdz_pliki(sciezka: str) -> None:
    """Zatrzymuje zapis, gdy obok rejestru widać, że ktoś go trzyma albo
    OneDrive zrobił kopię konfliktową - wtedy nie wiadomo, która wersja jest
    prawdziwa."""
    plik = Path(sciezka)
    problemy = []
    blokady = {f"~${plik.name}", f"~${plik.name[2:]}"}
    for inny in plik.parent.iterdir():
        nazwa = inny.name
        if nazwa == plik.name:
            continue
        if nazwa in blokady:
            problemy.append(f"plik jest otwarty w Excelu ({nazwa})")
        elif nazwa.lower().endswith(".tmp") and plik.stem in nazwa:
            problemy.append(f"plik tymczasowy {nazwa}")
        elif nazwa.lower().endswith(".xlsx") and nazwa.startswith(plik.stem):
            problemy.append(f"kopia/konflikt OneDrive: {nazwa}")
    try:
        with open(plik, "r+b"):
            pass
    except OSError as err:
        problemy.append(f"plik jest zablokowany ({err})")
    if problemy:
        raise BladNumeracji(
            f"Nie zapisuję do rejestru {plik}: {'; '.join(problemy)}. Zamknij plik / rozwiąż konflikt "
            "(sprawdź, która kopia ma komplet numerów) i spróbuj ponownie."
        )


def _otworz_workbook(sciezka: str) -> openpyxl.Workbook:
    try:
        return openpyxl.load_workbook(sciezka)
    except OSError as err:
        # Najczęstsza przyczyna: plik otwarty w tej chwili w Excelu (albo
        # jeszcze w trakcie synchronizacji z chmurą) - blokuje odczyt/zapis.
        raise BladNumeracji(
            f"Nie udało się otworzyć pliku {sciezka} — prawdopodobnie jest otwarty "
            "w Excelu (albo w trakcie synchronizacji z chmurą). Zamknij go i spróbuj "
            f"ponownie. Szczegóły: {err}"
        ) from err


def _zapisz_workbook(wb: openpyxl.Workbook, sciezka: str) -> None:
    try:
        wb.save(sciezka)
    except OSError as err:
        raise BladNumeracji(
            f"Nie udało się zapisać pliku {sciezka} — prawdopodobnie jest otwarty "
            f"w Excelu. Zamknij go i spróbuj ponownie. Szczegóły: {err}"
        ) from err


def _arkusz(wb: openpyxl.Workbook, sciezka: str) -> Worksheet:
    if ARKUSZ not in wb.sheetnames:
        raise BladNumeracji(f"Plik {sciezka} nie ma zakładki „{ARKUSZ}”.")
    return wb[ARKUSZ]


def _znajdz_wiersz_numeru(ws: Worksheet, kol_numeru: str, numer: str) -> int | None:
    for r in range(2, ws.max_row + 1):
        if str(ws[f"{kol_numeru}{r}"].value or "").strip() == numer:
            return r
    return None


def _status(ws: Worksheet, kol: dict, r: int) -> str:
    return str(ws[f"{kol['status']}{r}"].value or "").strip()


def _zajete(ws: Worksheet) -> set[str]:
    return {
        str(ws[f"{kol['numer']}{r}"].value)
        for kol in KOLUMNY.values()
        for r in range(2, ws.max_row + 1)
        if _status(ws, kol, r)
    }


def _odcisk(sciezka: str) -> tuple[int, int]:
    stat = os.stat(sciezka)
    return stat.st_mtime_ns, stat.st_size


def _wpisz_rezerwacje(ws: Worksheet, kol: dict, wiersz: int, account_manager: str) -> None:
    for klucz, wartosc in (
        ("status", "zajete"),
        ("data", date.today().strftime("%d.%m.%Y")),
        ("akant", account_manager),
    ):
        komorka = ws[f"{kol[klucz]}{wiersz}"]
        komorka.value = wartosc
        komorka.alignment = WYROWNANIE_SRODEK
    ws[f"{kol['data']}{wiersz}"].number_format = "@"


def _zmien_rejestr(sciezka: str, zmiana):
    """zmiana(ws) pracuje na świeżo wczytanym arkuszu i zwraca (wynik, dodane,
    usunięte) - zbiory numerów, o które ma się zmienić lista zajętych (puste =
    nic do zapisania)."""
    for _ in range(3):
        sprawdz_pliki(sciezka)
        odcisk = _odcisk(sciezka)
        wb = _otworz_workbook(sciezka)
        try:
            ws = _arkusz(wb, sciezka)
            przed = _zajete(ws)
            wynik, dodane, usuniete = zmiana(ws)
            if not dodane and not usuniete:
                return wynik
            if _odcisk(sciezka) != odcisk:
                continue  # ktoś zmienił plik między odczytem a zapisem - od nowa
            _zapisz_workbook(wb, sciezka)
        finally:
            wb.close()
        _zweryfikuj(sciezka, (przed | dodane) - usuniete)
        return wynik
    raise BladNumeracji(f"Plik {sciezka} zmienia się w trakcie rezerwacji (synchronizacja?). Spróbuj za chwilę.")


def _zweryfikuj(sciezka: str, oczekiwane: set[str]) -> None:
    """Otwiera plik z dysku od nowa (nie obiekt z pamięci). Bez tego zapis,
    który nie dotarł na dysk, wyglądał jak udana rezerwacja."""
    wb = _otworz_workbook(sciezka)
    try:
        zajete = _zajete(_arkusz(wb, sciezka))
    finally:
        wb.close()
    if zajete != oczekiwane:
        raise BladNumeracji(
            f"Rezerwacja nie została potwierdzona odczytem pliku {sciezka}: brakuje "
            f"{sorted(oczekiwane - zajete) or 'nic'}, nadmiarowe {sorted(zajete - oczekiwane) or 'nic'}. "
            "Sprawdź plik ręcznie przed wystawieniem zlecenia."
        )


def sciezka_rejestru(account_manager: str | None, rok: int) -> str:
    """Plik, w którym ten proces faktycznie rezerwuje numery (diagnostyka:
    serwer MCP i okno aplikacji mogą mieć różne ustawienia)."""
    return _sciezka_pliku(account_manager, rok)


def stan_rejestru(account_manager: str | None, rok: int) -> dict:
    """Odczyt (bez zapisu): który plik jest używany, kiedy był zmieniony oraz
    ostatni zajęty i pierwszy wolny numer dla każdego podmiotu."""
    sciezka = _sciezka_pliku(account_manager, rok)
    wb = _otworz_workbook(sciezka)
    try:
        ws = _arkusz(wb, sciezka)
        wynik = {
            "rok": rok,
            "plik": sciezka,
            "plik_zmieniony": datetime.fromtimestamp(os.stat(sciezka).st_mtime).isoformat(timespec="seconds"),
        }
        for podmiot, kol in KOLUMNY.items():
            zajete, wolny = 0, None
            ostatni = None
            for r in range(2, ws.max_row + 1):
                if _status(ws, kol, r):
                    zajete += 1
                    ostatni = {
                        "numer": ws[f"{kol['numer']}{r}"].value,
                        "data": str(ws[f"{kol['data']}{r}"].value or ""),
                        "account": str(ws[f"{kol['akant']}{r}"].value or ""),
                    }
                elif wolny is None:
                    wolny = ws[f"{kol['numer']}{r}"].value
            wynik[PREFIKSY[podmiot]] = {"zajetych": zajete, "ostatni_zajety": ostatni, "nastepny_wolny": wolny}
        return wynik
    finally:
        wb.close()


def zajmij_numer(numer: str, podmiot_realizujacy: str, account_manager: str | None) -> bool:
    """Rezerwuje KONKRETNY numer (podany ręcznie, np. przy ponownym wystawieniu
    zlecenia) - ta sama rezerwacja co przy numerze nadawanym automatycznie.

    Zwraca True, gdy numer był wolny i został teraz zarezerwowany, False, gdy
    był już zajęty przez tego samego account managera (powtórne wystawienie
    własnego numeru - nic nie zmieniamy). Numer zajęty przez kogo innego albo
    nieistniejący w pliku to BladNumeracji: zlecenie z takim numerem nie może
    powstać."""
    _sprawdz_podmiot(podmiot_realizujacy)
    account_manager = _sprawdz_konto(account_manager)
    kol = KOLUMNY[podmiot_realizujacy]
    numer = _normalizuj_numer(numer)
    prefiks = PREFIKSY[podmiot_realizujacy] + "/"
    if not numer.startswith(prefiks):
        raise BladNumeracji(
            f"Numer {numer} nie pasuje do podmiotu „{podmiot_realizujacy}” (oczekiwano numeru zaczynającego się od {prefiks})."
        )
    rok = rok_numeru(numer)
    sciezka = _sciezka_pliku(account_manager, rok)

    def zmiana(ws):
        wiersz = _znajdz_wiersz_numeru(ws, kol["numer"], numer)
        if wiersz is None:
            raise BladNumeracji(f"Numeru {numer} nie ma w pliku {sciezka} - nie mogę go zarezerwować.")
        if _status(ws, kol, wiersz):
            wlasciciel = str(ws[f"{kol['akant']}{wiersz}"].value or "").strip()
            data = str(ws[f"{kol['data']}{wiersz}"].value or "").strip()
            if wlasciciel.casefold() == account_manager.casefold():
                return False, set(), set()
            raise BladNumeracji(
                f"Numer {numer} jest już zajęty w pliku {sciezka} (account: {wlasciciel or 'brak'}, "
                f"data: {data or 'brak'}). Wybierz inny numer."
            )
        foldery, _ = sciezki.foldery_z_numerem(numer, rok)
        wlasny = Path(sciezki.dla(account_manager, rok)[sciezki.KLUCZ_FOLDERU] or sciezki.FOLDER_DOMYSLNY)
        cudze = [f for f in foldery if f.parent not in (wlasny, sciezki.wariant_z_apostrofem(wlasny))]
        if cudze:
            raise BladNumeracji(
                f"Konflikt: numer {numer} jest wolny w rejestrze, ale ma już folder zlecenia: {cudze[0]}."
            )
        _wpisz_rezerwacje(ws, kol, wiersz, account_manager)
        return True, {numer}, set()

    return _zmien_rejestr(sciezka, zmiana)


def zarezerwuj_numer(
    podmiot_realizujacy: str, account_manager: str | None, rok: int, ostrzezenia: list | None = None
) -> str:
    """Pierwszy wolny numer danego podmiotu w rejestrze roku, dla którego nie
    ma jeszcze folderu zlecenia u żadnego z kont; zapisuje status "zajete",
    dzisiejszą datę i pełne imię i nazwisko konta."""
    _sprawdz_podmiot(podmiot_realizujacy)
    account_manager = _sprawdz_konto(account_manager)
    kol = KOLUMNY[podmiot_realizujacy]
    sciezka = _sciezka_pliku(account_manager, rok)
    uwagi: list[str] = []

    def zmiana(ws):
        uwagi.clear()
        for r in range(2, ws.max_row + 1):
            if _status(ws, kol, r):
                continue
            numer = str(ws[f"{kol['numer']}{r}"].value or "").strip()
            if not numer:
                continue
            if rok_numeru(numer) != rok:
                raise BladNumeracji(
                    f"Rejestr na rok {rok} ({sciezka}) zawiera numer {numer} - zła ścieżka w Ustawieniach?"
                )
            foldery, niesprawdzone = sciezki.foldery_z_numerem(numer, rok)
            if foldery:
                uwagi.append(f"Numer {numer} pominięty - jest wolny w rejestrze, ale ma już folder: {foldery[0]}.")
                continue
            if niesprawdzone:
                uwagi.append(
                    f"Nie sprawdzono folderów zleceń {rok} dla: {', '.join(niesprawdzone)} "
                    "(brak ścieżek w Ustawieniach albo folder nie istnieje)."
                )
            _wpisz_rezerwacje(ws, kol, r, account_manager)
            return numer, {numer}, set()
        raise BladNumeracji(f"Brak wolnych numerów zleceń dla „{podmiot_realizujacy}” w pliku {sciezka}.")

    numer = _zmien_rejestr(sciezka, zmiana)
    if ostrzezenia is not None:
        ostrzezenia.extend(uwagi)
    return numer


def zwolnij_numer(numer: str, podmiot_realizujacy: str, account_manager: str | None = None) -> None:
    """Czyści rezerwację (status/data/akant) numeru pobranego automatycznie,
    gdy generowanie plików się nie udało."""
    _sprawdz_podmiot(podmiot_realizujacy)
    kol = KOLUMNY[podmiot_realizujacy]
    numer = _normalizuj_numer(numer)
    sciezka = _sciezka_pliku(account_manager, rok_numeru(numer))

    def zmiana(ws):
        wiersz = _znajdz_wiersz_numeru(ws, kol["numer"], numer)
        if wiersz is None:
            raise BladNumeracji(
                f"Nie znaleziono numeru {numer} w pliku {sciezka} — rezerwacja nie została zwolniona."
            )
        if not _status(ws, kol, wiersz):
            return None, set(), set()
        for klucz in ("status", "data", "akant"):
            ws[f"{kol[klucz]}{wiersz}"] = None
        return None, set(), {numer}

    _zmien_rejestr(sciezka, zmiana)


def przydziel_numer(
    numer: str, podmiot_realizujacy: str, account_manager: str | None, rok: int,
    ostrzezenia: list | None = None,
) -> tuple[str, bool]:
    """Wspólna droga kreatora i MCP, tuż przed generowaniem plików: pusty numer
    = nadaj z rejestru roku; podany = zarezerwuj dokładnie ten. Zwraca
    (numer, czy zarezerwowano go teraz - wolno go oddać, gdy generowanie padnie)."""
    if not numer or numer == NR_TYMCZASOWY:
        return zarezerwuj_numer(podmiot_realizujacy, account_manager, rok, ostrzezenia), True
    numer = _normalizuj_numer(numer)
    if rok_numeru(numer) != rok:
        raise BladNumeracji(
            f"Numer {numer} jest z roku {rok_numeru(numer)}, a kampania startuje w {rok}. "
            "Zostaw numer pusty, żeby nadać go z rejestru właściwego roku."
        )
    if sciezki.mobilna():
        return numer, False  # telefon: rejestr niedostępny, numer wpisany ręcznie
    return numer, zajmij_numer(numer, podmiot_realizujacy, account_manager)
