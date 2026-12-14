"""Przeliczanie lokalnych plików JSON (podmioty, klienci pod agencjami, terminy,
cennik) z rejestrów - osobny komplet dla każdego roku."""
from app.services import export_seed_data as eksport
from app.services import sciezki
from app.services.lokalizacje import czy_spakowana_appka, katalog_danych_uzytkownika


def odswiez_rok(rok: int) -> bool:
    """True, gdy dane roku zostały przeliczone. Błąd (plik zajęty w Excelu,
    brak pliku, zła struktura) nie blokuje - zostaje ostatni zapisany JSON."""
    try:
        sciezka = sciezki.rejestr_do_odczytu(rok)
        # W spakowanej appce czytniki patrzą najpierw do folderu danych
        # użytkownika, a app/data/ leży wewnątrz instalki.
        katalog = None
        if czy_spakowana_appka():
            katalog = katalog_danych_uzytkownika()
            katalog.mkdir(parents=True, exist_ok=True)
        if not sciezka and rok > sciezki.ROK_BAZOWY:
            return False
        eksport.export_podmioty(sciezka, katalog, rok=rok)
        eksport.export_klienci_agencyjni(sciezka, katalog, rok=rok)
        eksport.export_terminy_platnosci_klientow(sciezka, katalog, rok=rok)
        eksport.export_cennik_wydawcow(sciezka, katalog, rok=rok)
        return True
    except Exception as err:
        print(f"Nie udało się odświeżyć bazy klientów na rok {rok}: {err}")
        return False


def odswiez_wszystkie() -> None:
    for rok in sciezki.lata():
        odswiez_rok(rok)
