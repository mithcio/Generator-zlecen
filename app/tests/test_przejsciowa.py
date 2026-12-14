"""Strażnik reguły kolumny „Przejściowa” i kontrakt wiersza eksportu (kolumny
A-O pliku kampanii 2027). Reguła: CLAUDE.md, app/services/przejsciowa.py."""
from datetime import date

import openpyxl
import pytest
from openpyxl.worksheet.table import Table

from app.models.kampania import PolaWspolne
from app.models.okres import Okres
from app.models.zlecenie import Zlecenie
from app.services import listy_kampanii, ustawienia
from app.services.eksport_wiersza import ostrzezenia_wierszy, zbuduj_wiersze_do_wklejenia
from app.services.parser_wiersza import parsuj_wiersze, rozdziel_pola_wspolne_i_okresy, wykryj_ostrzezenia
from app.services.przejsciowa import oblicz_przejsciowa

STYCZEN = Okres(date(2027, 1, 4), date(2027, 1, 31), 58100.0)
LUTY = Okres(date(2027, 2, 1), date(2027, 2, 28), 40000.0)
MARZEC = Okres(date(2027, 3, 1), date(2027, 3, 31), 30000.0)


def _zlecenie(okresy, **nadpisania):
    pola = dict(
        account_manager="Igor Samul", podmiot_realizujacy="Sp. k.", nr_zlecenia="K/2027/001",
        nazwa_kampanii="Starcom_LEGO_City_In-App", dom_mediowy="Starcom Sp. z o.o.", klient="LEGO",
        brand="City", zlecajacy="Jan Testowy", target="KIDS", capping=3, format_reklamowy="Rewarded KIDS",
        model_sprzedazy="CPM", koszt_jednostkowy=38.0, uwagi="uwaga na zlecenie",
    )
    pola.update(nadpisania)
    return Zlecenie(pola=PolaWspolne(**pola), okresy=okresy)


def _wiersze(zlecenie):
    return zbuduj_wiersze_do_wklejenia(
        zlecenie, jezyk_excel="EN", uwagi_wspolne=False, klient_bezposredni_pole="agencja", prefiks_daty=False
    ).splitlines()


@pytest.mark.parametrize("okresy, oczekiwane", [
    ([STYCZEN], ["NIE"]),
    ([STYCZEN, LUTY], ["TAK", "NIE"]),
    ([STYCZEN, LUTY, MARZEC], ["TAK", "TAK", "NIE"]),
    ([MARZEC, LUTY, STYCZEN], ["TAK", "TAK", "NIE"]),
    ([STYCZEN, MARZEC], ["TAK", "NIE"]),
    ([Okres(date(2027, 3, 1), date(2027, 3, 14), 1.0), Okres(date(2027, 3, 15), date(2027, 3, 31), 1.0)],
     ["NIE", "NIE"]),
    ([Okres(date(2026, 12, 1), date(2026, 12, 31), 1.0), Okres(date(2027, 1, 1), date(2027, 1, 31), 1.0)],
     ["TAK", "NIE"]),
])
def test_przejsciowa_w_wierszach_eksportu(okresy, oczekiwane):
    wiersze = [w.split("\t") for w in _wiersze(_zlecenie(okresy))]
    assert [w[5] for w in wiersze] == oczekiwane
    assert [w[13] for w in wiersze] == sorted(
        (w[13] for w in wiersze), key=lambda d: tuple(reversed(d.split(".")))
    )


def test_funkcja_zachowuje_kolejnosc_wejsciowa():
    assert oblicz_przejsciowa([MARZEC, STYCZEN]) == ["NIE", "TAK"]
    assert oblicz_przejsciowa([]) == []


def test_eksport_przez_parser_nie_daje_ostrzezen_o_przejsciowej():
    tekst = "\n".join(_wiersze(_zlecenie([STYCZEN, LUTY, MARZEC])))
    wiersze = parsuj_wiersze(tekst)
    okresy = rozdziel_pola_wspolne_i_okresy(wiersze)[1]
    assert wykryj_ostrzezenia(wiersze, okresy) == []


def test_kontrakt_wiersza_kolumny_a_do_o():
    kolumny = _wiersze(_zlecenie([STYCZEN]))[0].split("\t")
    assert dict(zip("ABCDEFGHIJKLMNO", kolumny, strict=True)) == {
        "A": "Starcom_LEGO_City_In-App",  # Nazwa Kampanii
        "B": "Starcom Sp. z o.o.",        # DOM Mediowy
        "C": "LEGO",                      # Klient
        "D": "Jan Testowy",               # Zlecający
        "E": "KIDS",                      # Target
        "F": "NIE",                       # Przejściowa
        "G": "Rewarded KIDS",             # Format reklamowy
        "H": "Sp. k.",                    # Podmiot realizujący
        "I": "",                          # Uwagi (domyślnie puste)
        "J": "CPM",                       # Model sprzedaży
        "K": "38",                        # Koszt jednostkowy
        "L": "K/2027/001",                # Nr_zlecenia
        "M": "58100",                     # Budżet
        "N": "04.01.2027",                # Data startu
        "O": "31.01.2027",                # Data końca
    }


def _plik_kampanii(folder):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Listy"
    listy = {
        "tblFormaty": ["Rewarded KIDS"], "tblTargety": ["KIDS"], "tblPodmioty": ["Sp. k."],
        "tblModele": ["CPM"], "tblPrzejsciowa": ["TAK", "NIE"],
        "tblDomyMediowe": ["Starcom Sp. z o.o."], "tblKlienci": ["LEGO"],
    }
    for numer, (tabela, wartosci) in enumerate(listy.items()):
        litera = "ACEGIKM"[numer]
        for wiersz, wartosc in enumerate([tabela, *wartosci], start=1):
            ws[f"{litera}{wiersz}"] = wartosc
        ws.add_table(Table(displayName=tabela, ref=f"{litera}1:{litera}{len(wartosci) + 1}"))
    wb.save(folder / "Igor_Kampanie_MediaFarm_2027.xlsx")


def test_wartosc_spoza_listy_daje_ostrzezenie_a_plik_nie_jest_zmieniany(tmp_path, monkeypatch):
    monkeypatch.setattr(ustawienia, "DATA_PLIK", tmp_path / "ustawienia.json")
    ustawienia.zapisz(sciezki={"Igor Samul": {"2027": {
        "sciezka_numery_zlecen": str(tmp_path / "Numery_zlecen_2027.xlsx")}}})
    zle = _zlecenie([STYCZEN], format_reklamowy="In-App")

    assert any("nie znaleziono pliku kampanii" in o for o in ostrzezenia_wierszy(zle))

    _plik_kampanii(tmp_path)
    przed = listy_kampanii.plik_kampanii("Igor Samul", 2027).read_bytes()
    assert ostrzezenia_wierszy(_zlecenie([STYCZEN])) == []
    assert [o for o in ostrzezenia_wierszy(zle) if "Format reklamowy „In-App”" in o]
    assert "In-App\t" in _wiersze(zle)[0] + "\t"  # nazwa formatu nie jest podmieniana
    assert listy_kampanii.plik_kampanii("Igor Samul", 2027).read_bytes() == przed


def test_okres_dluzszy_niz_miesiac_daje_ostrzezenie(tmp_path, monkeypatch):
    monkeypatch.setattr(ustawienia, "DATA_PLIK", tmp_path / "ustawienia.json")
    zlecenie = _zlecenie([Okres(date(2026, 1, 15), date(2026, 2, 15), 1.0)])
    assert any("więcej niż jeden miesiąc" in o for o in ostrzezenia_wierszy(zlecenie))


def test_wiersz_jest_sprawdzany_z_lista_pliku_swojego_roku(tmp_path, monkeypatch):
    monkeypatch.setattr(ustawienia, "DATA_PLIK", tmp_path / "ustawienia.json")
    ustawienia.zapisz(sciezki={"Igor Samul": {"2027": {
        "sciezka_numery_zlecen": str(tmp_path / "Numery_zlecen_2027.xlsx")}}})
    _plik_kampanii(tmp_path)
    grudzien = Okres(date(2026, 12, 1), date(2026, 12, 31), 1.0)
    styczen = Okres(date(2027, 1, 1), date(2027, 1, 31), 1.0)

    assert listy_kampanii.sprawdz_wiersze(
        [(2026, _wiersze(_zlecenie([grudzien], format_reklamowy="In-App"))[0])], "Igor Samul") == []
    assert ostrzezenia_wierszy(_zlecenie([grudzien, styczen])) == []


def test_marta_ma_klienta_w_kolumnie_klient_i_pusty_dom_mediowy():
    zlecenie = _zlecenie(
        [STYCZEN], account_manager="Marta Urbańska", podmiot_realizujacy="Sp. z o.o.",
        dom_mediowy="Klient Testowy", klient="Klient Testowy")
    wiersz = zbuduj_wiersze_do_wklejenia(
        zlecenie, jezyk_excel="PL", uwagi_wspolne=False,
        klient_bezposredni_pole="agencja", prefiks_daty=False)
    assert wiersz.split("\t")[1:3] == ["", "Klient Testowy"]


def test_pusta_lista_nie_daje_ostrzezen(tmp_path, monkeypatch):
    monkeypatch.setattr(listy_kampanii, "plik_kampanii", lambda konto, rok: tmp_path / "p.xlsx")
    monkeypatch.setattr(listy_kampanii, "wczytaj_listy", lambda plik: {"tblDomyMediowe": set()})
    wiersz = _wiersze(_zlecenie([STYCZEN]))[0]
    assert listy_kampanii.sprawdz_wiersze([(2027, wiersz)], "Marta Urbańska") == []
