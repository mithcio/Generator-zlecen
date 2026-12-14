import app.main as main
from app.services import odswiezanie, sciezki

NAZWY = ("export_podmioty", "export_klienci_agencyjni",
         "export_terminy_platnosci_klientow", "export_cennik_wydawcow")


def _przechwyc(monkeypatch, wywolania):
    for nazwa in NAZWY:
        monkeypatch.setattr(
            odswiezanie.eksport, nazwa,
            lambda sciezka, katalog, rok, n=nazwa: wywolania.append((n, sciezka, katalog, rok)),
        )
    monkeypatch.setattr(sciezki, "lata", lambda: [2026, 2027])


def test_spakowana_appka_zapisuje_do_folderu_uzytkownika(tmp_path, monkeypatch):
    wywolania = []
    _przechwyc(monkeypatch, wywolania)
    monkeypatch.setattr(sciezki, "rejestr_do_odczytu", lambda rok: f"rejestr_{rok}.xlsx")
    monkeypatch.setattr(odswiezanie, "czy_spakowana_appka", lambda: True)
    monkeypatch.setattr(odswiezanie, "katalog_danych_uzytkownika", lambda: tmp_path / "dane")

    main.odswiez_baze_klientow()

    assert len(wywolania) == 8
    assert all(katalog == tmp_path / "dane" for _, _, katalog, _ in wywolania)
    assert all(sciezka == f"rejestr_{rok}.xlsx" for _, sciezka, _, rok in wywolania)
    assert (tmp_path / "dane").is_dir()


def test_rok_bez_rejestru_nie_dostaje_danych_z_2026(monkeypatch):
    wywolania = []
    _przechwyc(monkeypatch, wywolania)
    monkeypatch.setattr(sciezki, "rejestr_do_odczytu", lambda rok: "r.xlsx" if rok == 2026 else None)
    monkeypatch.setattr(odswiezanie, "czy_spakowana_appka", lambda: False)

    main.odswiez_baze_klientow()

    assert [(katalog, rok) for _, _, katalog, rok in wywolania] == [(None, 2026)] * 4
