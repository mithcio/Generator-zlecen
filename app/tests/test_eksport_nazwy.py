from pathlib import Path

import pytest

from app.services import eksport_nazwy, ustawienia


@pytest.fixture(autouse=True)
def _izolacja(tmp_path, monkeypatch):
    monkeypatch.setattr(ustawienia, "DATA_PLIK", tmp_path / "ustawienia.json")


def test_folder_zlecenia_dokleja_numer_pod_folderem_bazowym(tmp_path):
    ustawienia.zapisz(folder_eksportu=str(tmp_path))
    assert eksport_nazwy.folder_zlecenia("K/2026/078") == tmp_path / "K-2026-078"


def test_nazwa_pliku_zlecenie_uzywa_numeru_i_nazwy_kampanii():
    nazwa = eksport_nazwy.nazwa_pliku_zlecenie("K/2026/078", "LEGO City Sierpień")
    assert nazwa == "Zlecenie_K-2026-078_LEGO_City_Sierpień"


def test_nazwa_pliku_dane_to_nazwa_zlecenia_bez_przedrostka():
    assert eksport_nazwy.nazwa_pliku_dane_traffic("K/2027/001", "Starcom_LEGO_City_In-App") == (
        "DANE_K-2027-001_Starcom_LEGO_City_In-App"
    )
