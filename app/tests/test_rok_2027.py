"""Scenariusze przejścia na 2027: osobny rejestr, foldery i podmioty per rok,
konto Natalii, bezpieczna rezerwacja i nazwa In-App dla LEGO. Wszystko na
plikach w tmp_path - żaden prawdziwy rejestr ani app/data nie jest dotykane."""
import json
import shutil
from pathlib import Path

import openpyxl
import pytest
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table

from app.services import (
    export_seed_data, lookup_podmiotu as lp, numeracja, odswiezanie, sciezki, ustawienia, wystawianie,
)
from app.services.konta import KONTA
from app.services.nazwy_kampanii import nazwa_kampanii

FOLDERY = {
    "Igor Samul": "Igor_Zlecenia",
    "Natalia Matulaniec": "Natalia_zlecenia",
    "Marta Urbańska": "Marta_Zlecenia",
    "Agnieszka Kraińska": "Agnieszka Zlecenia",
}


def _rejestr(plik: Path, rok: int) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Numery zleceń"
    ws.append(["SP. K.", "status", "data", "użytkownik", None, "SP. Z O.O.", "status", "data", "użytkownik"])
    for i in range(1, 6):
        ws.append([f"K/{rok}/{i:03d}", None, None, None, None, f"S/{rok}/{i:03d}", None, None, None])
    ws.add_table(Table(displayName="Table3", ref="A1:D6"))
    ws.add_table(Table(displayName="Table4", ref="F1:I6"))
    lista = DataValidation(type="list", formula1='"zajete,wolne"')
    lista.add("B2:B6")
    ws.add_data_validation(lista)
    for akant in KONTA:
        arkusz = wb.create_sheet(akant)
        arkusz.append(["baner"])
        arkusz.append(["Nazwa", "Podmiot", "Adres", "Numery", "Termin", None, "Klient", "Agencja"])
        arkusz.append([f"Agencja {rok}", "Sp. k.", f"Adres {rok}", "NIP 1", "30 dni", None, "LEGO", f"Agencja {rok}"])
        arkusz.append([f"Bezposredni {rok}", "Sp. z o.o.", f"Adres {rok}", "NIP 2", "14 dni"])
    plik.parent.mkdir(parents=True, exist_ok=True)
    wb.save(plik)
    return plik


@pytest.fixture
def srodowisko(tmp_path, monkeypatch):
    monkeypatch.setattr(ustawienia, "DATA_PLIK", tmp_path / "ustawienia.json")
    dane = tmp_path / "dane"
    dane.mkdir()
    shutil.copy(lp.DATA_DIR / "slowniki.json", dane)
    spolka = {"nazwa": "Testowa", "numery_rejestrowe": "-", "konto_bankowe": "-"}
    (dane / "mediafarm.json").write_text(json.dumps({
        "spolki": {"Sp. k.": spolka, "Sp. z o.o.": spolka, "adres": "ul. Testowa 1"},
        "accounts": {"Igor Samul": {"email": "a@example.com", "telefon": "500000000"}},
    }), encoding="utf-8")
    monkeypatch.setattr(lp, "DATA_DIR", dane)
    monkeypatch.setattr(export_seed_data, "DATA_OUT", dane)

    rejestry = {rok: _rejestr(tmp_path / f"Kampanie {rok}" / f"Numery_zlecen_{rok}.xlsx", rok) for rok in (2026, 2027)}
    wpisy = {}
    for konto, katalog in FOLDERY.items():
        wpisy[konto] = {}
        for rok in (2026, 2027):
            folder = tmp_path / "Zlecenia" / katalog / str(rok)
            folder.mkdir(parents=True)
            wpisy[konto][str(rok)] = {"sciezka_numery_zlecen": str(rejestry[rok]), "folder_eksportu": str(folder)}
    ustawienia.zapisz(sciezki=wpisy, domyslny_account_manager="Igor Samul")
    for rok in (2026, 2027):
        assert odswiezanie.odswiez_rok(rok)
    return tmp_path, rejestry


def _dane(rok=2027, **nadpisania):
    dane = {
        "podmiot_realizujacy": "Sp. k.",
        "nazwa_kampanii": "Starcom_LEGO_City_Styczen",
        "dom_mediowy": f"Agencja {rok}",
        "klient": "LEGO",
        "brand": "City",
        "zlecajacy": "Jan Testowy",
        "target": "KIDS",
        "format_reklamowy": "Mobistitial KIDS",
        "model_sprzedazy": "CPM",
        "koszt_jednostkowy": 20,
        "capping": 3,
        "okresy": [{"start": "2027-01-04", "koniec": "2027-01-31", "budzet": 1000}],
    }
    dane.update(nadpisania)
    return dane


def _komorki(plik):
    return "\n".join(
        str(c.value) for ws in openpyxl.load_workbook(plik).worksheets
        for row in ws.iter_rows() for c in row if c.value is not None
    )


def _zajete(plik):
    ws = openpyxl.load_workbook(plik)["Numery zleceń"]
    return {ws[f"{k}{r}"].value for k, s in (("A", "B"), ("F", "G")) for r in range(2, 7) if ws[f"{s}{r}"].value}


def test_start_2027_daje_rejestr_i_folder_2027(srodowisko):
    tmp, rejestry = srodowisko
    wynik = wystawianie.wystaw(_dane())
    assert wynik["ok"], wynik
    assert wynik["nr_zlecenia"] == "K/2027/001" and wynik["rok"] == 2027
    folder = tmp / "Zlecenia" / "Igor_Zlecenia" / "2027" / "K-2027-001"
    nazwy = sorted(Path(p).name for p in wynik["pliki"])
    assert nazwy == [
        "DANE_K-2027-001_Starcom_LEGO_City_Styczen.xlsx",
        "Zlecenie_K-2027-001_Starcom_LEGO_City_Styczen.pdf",
        "Zlecenie_K-2027-001_Starcom_LEGO_City_Styczen.xlsx",
    ]
    assert all(Path(p).parent == folder for p in wynik["pliki"])
    assert _zajete(rejestry[2026]) == set()


def test_data_rezerwacji_jest_tekstem_wysrodkowanym_a_tabele_i_walidacje_zostaja(srodowisko):
    _, rejestry = srodowisko
    assert wystawianie.wystaw(_dane(dane_traffic=False))["ok"]
    ws = openpyxl.load_workbook(rejestry[2027])["Numery zleceń"]
    assert ws["C2"].number_format == "@" and isinstance(ws["C2"].value, str) and len(ws["C2"].value) == 10
    assert ws["C2"].alignment.horizontal == "center"
    assert ws["D2"].value == "Igor Samul"
    assert set(ws.tables) == {"Table3", "Table4"}
    assert len(ws.data_validations.dataValidation) == 1


def test_start_w_grudniu_2026_z_koncem_w_2027_to_rok_2026(srodowisko):
    okresy = [
        {"start": "2026-12-15", "koniec": "2026-12-31", "budzet": 500},
        {"start": "2027-01-01", "koniec": "2027-01-15", "budzet": 500},
    ]
    wynik = wystawianie.wystaw(_dane(2026, okresy=okresy, dane_traffic=False))
    assert wynik["ok"], wynik
    assert wynik["nr_zlecenia"] == "K/2026/001"


def test_zlecenie_natalii_i_sp_zoo(srodowisko):
    tmp, rejestry = srodowisko
    wynik = wystawianie.wystaw(_dane(
        account_manager="Natalia Matulaniec", podmiot_realizujacy="Sp. z o.o.",
        klient="Bezposredni 2027", dom_mediowy="", dane_traffic=False,
    ))
    assert wynik["ok"], wynik
    assert wynik["nr_zlecenia"] == "S/2027/001"
    assert Path(wynik["folder"]) == tmp / "Zlecenia" / "Natalia_zlecenia" / "2027" / "S-2027-001"
    ws = openpyxl.load_workbook(rejestry[2027])["Numery zleceń"]
    assert ws["I2"].value == "Natalia Matulaniec"
    assert lp.lista_accountow() == KONTA and KONTA[0] == "Igor Samul" and len(KONTA) == 4


def test_rok_bez_sciezek_to_blad_bez_powrotu_do_2026(srodowisko):
    _, rejestry = srodowisko
    okresy = [{"start": "2028-03-01", "koniec": "2028-03-31", "budzet": 100}]
    for wynik in (wystawianie.podglad(_dane(okresy=okresy)), wystawianie.wystaw(_dane(okresy=okresy))):
        assert wynik["ok"] is False and "2028" in " ".join(wynik["bledy"])
    assert _zajete(rejestry[2026]) == set() == _zajete(rejestry[2027])


def test_podglad_pokazuje_rok_rejestr_i_folder_bez_rezerwacji(srodowisko):
    tmp, rejestry = srodowisko
    wynik = wystawianie.podglad(_dane())
    assert wynik["ok"], wynik
    assert wynik["rok"] == 2027 and wynik["rejestr_numerow"]["plik"] == str(rejestry[2027])
    assert Path(wynik["docelowy_folder"]) == tmp / "Zlecenia" / "Igor_Zlecenia" / "2027" / "K-2027-001"
    assert _zajete(rejestry[2027]) == set()


def test_podmioty_z_pliku_wlasciwego_dla_roku(srodowisko):
    assert list(lp.podmioty_dla_accounta_i_typu("Igor Samul", "Sp. k.", 2027)) == ["Agencja 2027"]
    assert list(lp.podmioty_dla_accounta_i_typu("Igor Samul", "Sp. k.", 2026)) == ["Agencja 2026"]
    assert lp.podmioty_dla_accounta("Igor Samul", 2028) == {}  # bez zapasu z 2026
    assert lp.znajdz_podmiot("Igor Samul", "Agencja 2027", rok=2027).adres_fakturowy == "Adres 2027"
    trafienia = wystawianie.slowniki_i_podmioty("agencja", rok=2027)["trafienia"]
    assert [t["dom_mediowy_lub_klient_bezposredni"] for t in trafienia] == ["Agencja 2027"]


def test_zmiana_nazwy_folderu_na_wariant_z_apostrofem(srodowisko):
    tmp, _ = srodowisko
    stary = tmp / "Zlecenia" / "Igor_Zlecenia" / "2027"
    nowy = stary.with_name("'2027")
    stary.rename(nowy)
    wynik = wystawianie.wystaw(_dane(dane_traffic=False))
    assert wynik["ok"], wynik
    assert Path(wynik["folder"]) == nowy / "K-2027-001"
    assert any("Zapisz tę ścieżkę" in o for o in wynik["ostrzezenia"])
    assert sciezki.folder_bazowy("Igor Samul", 2027) == (nowy, stary)
    shutil.rmtree(nowy)
    with pytest.raises(sciezki.BladSciezek, match="2027"):
        sciezki.folder_bazowy("Igor Samul", 2027)


def test_numer_z_istniejacym_folderem_u_innego_konta_jest_pomijany(srodowisko):
    tmp, _ = srodowisko
    (tmp / "Zlecenia" / "Marta_Zlecenia" / "2027" / "K-2027-001_cos").mkdir()
    wynik = wystawianie.wystaw(_dane(dane_traffic=False))
    assert wynik["ok"], wynik
    assert wynik["nr_zlecenia"] == "K/2027/002"
    assert any("K/2027/001 pominięty" in o for o in wynik["ostrzezenia"])
    konflikt = wystawianie.wystaw(_dane(nr_zlecenia="K/2027/001", dane_traffic=False))
    assert konflikt["ok"] is False and "Konflikt" in " ".join(konflikt["bledy"])


@pytest.mark.parametrize("nazwa", [
    "~$Numery_zlecen_2027.xlsx",
    "Numery_zlecen_2027-LAPTOP-AGNIESZKI.xlsx",
    "Numery_zlecen_2027 (1).xlsx",
    "Numery_zlecen_2027.xlsx.tmp",
])
def test_plik_zablokowany_tymczasowy_albo_kopia_konfliktowa_zatrzymuje_zapis(srodowisko, nazwa):
    _, rejestry = srodowisko
    (rejestry[2027].parent / nazwa).write_bytes(b"x")
    przed = rejestry[2027].read_bytes()
    with pytest.raises(numeracja.BladNumeracji, match="Nie zapisuję"):
        numeracja.zarezerwuj_numer("Sp. k.", "Igor Samul", 2027)
    assert rejestry[2027].read_bytes() == przed


def test_cudza_rezerwacja_miedzy_odczytem_a_zapisem_nie_ginie(srodowisko, monkeypatch):
    _, rejestry = srodowisko
    plik = rejestry[2027]
    oryginal = numeracja._wpisz_rezerwacje
    wtracenia = []

    def ktos_w_miedzyczasie(ws, kol, wiersz, konto):
        if not wtracenia:  # inna osoba zapisuje plik po naszym odczycie
            wtracenia.append(1)
            wb = openpyxl.load_workbook(plik)
            obcy = wb["Numery zleceń"]
            obcy["B2"], obcy["D2"] = "zajete", "Marta Urbańska"
            wb.save(plik)
        oryginal(ws, kol, wiersz, konto)

    monkeypatch.setattr(numeracja, "_wpisz_rezerwacje", ktos_w_miedzyczasie)
    assert numeracja.zarezerwuj_numer("Sp. k.", "Igor Samul", 2027) == "K/2027/002"
    assert _zajete(plik) == {"K/2027/001", "K/2027/002"}


def test_rejestr_ze_zlym_rokiem_i_konto_w_wariancie_sa_odrzucane(srodowisko):
    _, rejestry = srodowisko
    with pytest.raises(numeracja.BladNumeracji, match="pełne imię"):
        numeracja.zarezerwuj_numer("Sp. k.", "Marta", 2027)
    shutil.copy(rejestry[2026], rejestry[2027])
    with pytest.raises(numeracja.BladNumeracji, match="zła ścieżka"):
        numeracja.zarezerwuj_numer("Sp. k.", "Igor Samul", 2027)


def test_numer_z_innego_roku_niz_start_kampanii_jest_odrzucany(srodowisko):
    wynik = wystawianie.wystaw(_dane(nr_zlecenia="K/2026/001", dane_traffic=False))
    assert wynik["ok"] is False and "2027" in " ".join(wynik["bledy"])


def test_lego_rewarded_nigdzie_dla_klienta_jako_in_app(srodowisko):
    dane = _dane(
        nazwa_kampanii="Starcom_LEGO_City_Styczeń_Luty_Marzec_Rewarded",
        format_reklamowy="Rewarded ADULTS", target="ADULTS", uwagi="pakiet rewarded",
    )
    nazwa = "Starcom_LEGO_City_Styczen_Luty_Marzec_In-App"
    podglad = wystawianie.podglad(dane)
    assert podglad["podsumowanie"]["nazwa_kampanii"] == nazwa
    assert podglad["podsumowanie"]["format_na_zleceniu"] == "In-App Video Mobile"

    wynik = wystawianie.wystaw(dane)
    assert wynik["ok"], wynik
    pliki = [Path(p) for p in wynik["pliki"]]
    assert all("rewarded" not in p.name.lower() and nazwa in p.name for p in pliki)
    zlecenie = next(p for p in pliki if p.name.startswith("Zlecenie") and p.suffix == ".xlsx")
    assert "rewarded" not in _komorki(zlecenie).lower() and nazwa in _komorki(zlecenie)
    dane_xlsx = next(p for p in pliki if p.name.startswith("DANE"))
    assert "Rewarded ADULTS" in _komorki(dane_xlsx)  # wewnętrzny plik: format bez zmian


def test_reguly_nazw_kampanii():
    assert nazwa_kampanii("LEGO_City_Rewarded_Video_KIDS", "LEGO", "", "Rewarded KIDS") == "LEGO_City_In-App"
    assert nazwa_kampanii("LEGO City", "LEGO", "", "Rewarded KIDS") == "LEGO City_In-App"
    assert nazwa_kampanii("LEGO_City_In-App", "LEGO", "", "Rewarded KIDS") == "LEGO_City_In-App"
    assert nazwa_kampanii("Lody_REWARDED", "Colian", "Hellena", "Rewarded KIDS") == "Lody_REWARDED"
    assert nazwa_kampanii("Zażółć ’Gęślą’", "Colian") == "Zazolc Gesla"


def test_stary_pojedynczy_folder_nie_udaje_sprawdzenia_cudzych_kont(srodowisko):
    tmp, _ = srodowisko
    ustawienia.zapisz(sciezki={}, folder_eksportu=str(tmp / "Zlecenia" / "Igor_Zlecenia" / "2026"))
    trafienia, niesprawdzone = sciezki.foldery_z_numerem("K/2026/001", 2026)
    assert trafienia == [] and niesprawdzone == KONTA[1:]
