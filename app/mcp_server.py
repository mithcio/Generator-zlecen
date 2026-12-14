"""Serwer MCP (stdio) dla Claude Desktop: wystawianie zleceń z czatu na
podstawie maila/xlsx. Uruchamiany przez Claude Desktop jako `GeneratorZlecen.exe
--mcp` (patrz app/services/mcp_konfiguracja.py i przełącznik w Ustawieniach) -
nie działa w tle sam z siebie. Cała logika w app/services/wystawianie.py."""
from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

from app.services import odswiezanie, wystawianie

LEGO = (
    "Dla klienta LEGO format Rewarded nazywa się In-App: nazwa kampanii kończy się na _In-App, "
    "a słowo Rewarded nie może wystąpić w niczym, co widzi klient."
)

mcp = FastMCP("generator-zlecen")


class OkresIn(BaseModel):
    start: str = Field(description="Data startu okresu, RRRR-MM-DD albo DD.MM.RRRR")
    koniec: str = Field(description="Data końca okresu (ten sam miesiąc co start; dłuższy zakres zostanie podzielony na miesiące)")
    budzet: float = Field(description="Budżet netto okresu w PLN")


class ZlecenieIn(BaseModel):
    podmiot_realizujacy: str = Field(description='"Sp. k." (agencja) albo "Sp. z o.o." (klient bezpośredni)')
    nazwa_kampanii: str = Field(description="Bez polskich znaków i apostrofów. " + LEGO)
    dom_mediowy: str = Field(description='Pełna nazwa agencji dokładnie jak w bazie (sprawdź słownikiem); dla "Sp. z o.o." można pominąć')
    klient: str
    brand: str = ""
    zlecajacy: str = Field(description="Osoba zlecająca po stronie klienta/agencji")
    target: str = Field(description="KIDS / ADULTS / SILVER")
    format_reklamowy: str
    model_sprzedazy: str = Field(description="CPM / CPC / FF ...")
    koszt_jednostkowy: float | None = Field(default=None, description="Pomiń dla FF")
    capping: int | str | None = Field(default=None, description='Liczba albo "brak"')
    okresy: list[OkresIn]
    account_manager: str = Field(default="", description="Pomiń, by użyć domyślnego z Ustawień")
    uwagi: str = Field(default="", description="Uwagi na zleceniu dla klienta (pole 4.7)")
    nr_zlecenia: str = Field(default="", description="Pomiń, by nadać numer automatycznie (rezerwacja w pliku Numery_zlecen)")
    wydawca_zewnetrzny: str = "brak"
    poki_placement: str = ""
    uwagi_traffic: str = ""
    link_spot: str = ""
    link_kody: str = ""
    dane_traffic: bool = Field(default=True, description="Czy wygenerować też plik Dane Traffic (i plik wydawcy)")


def _odswiez_dla(dane: dict) -> None:
    """Serwer działa długo - przed użyciem danych roku czyta je z rejestru."""
    okresy, _ = wystawianie._okresy(dane.get("okresy"))
    if okresy:
        odswiezanie.odswiez_rok(min(o.data_startu for o in okresy).year)


@mcp.tool()
def slowniki_i_podmioty(fraza: str = "", account_manager: str = "", rok: int | None = None) -> dict:
    """Dozwolone wartości pól (account, formaty, targety, modele, wydawcy) oraz,
    gdy podasz frazę (np. "Starcom"), pasujące agencje/klienci z bazy podmiotów.
    Wołaj przed podglądem, żeby wpisać nazwy dokładnie jak w bazie. rok = rok
    daty startu kampanii (z niego pochodzą podmioty i rejestr numerów)."""
    if rok:
        odswiezanie.odswiez_rok(rok)
    return wystawianie.slowniki_i_podmioty(fraza, account_manager, rok)


@mcp.tool()
def podglad_zlecenia(zlecenie: ZlecenieIn) -> dict:
    """Waliduje dane i pokazuje podsumowanie (budżet, liczba, daty, format na
    zleceniu, rok, plik rejestru, docelowy folder, ostateczna nazwa kampanii,
    ostrzeżenia). NIC nie zapisuje i nie pobiera numeru - zawsze pokaż to
    użytkownikowi przed wystawieniem.
    Dla klienta LEGO format Rewarded nazywa się In-App (nazwa kampanii kończy
    się na _In-App); słowa Rewarded nie pokazuj klientowi."""
    dane = zlecenie.model_dump()
    _odswiez_dla(dane)
    return wystawianie.podglad(dane)


@mcp.tool()
def wystaw_zlecenie(zlecenie: ZlecenieIn) -> dict:
    """Wystawia zlecenie: rezerwuje numer w rejestrze roku kampanii, generuje
    Zlecenie (xlsx+PDF), opcjonalnie Dane Traffic i plik wydawcy, zwraca ścieżki
    i wiersze do wklejenia do pliku kampanii. Woła się dopiero po akceptacji
    podglądu przez użytkownika. Rok numeru i folderu = rok daty startu.
    Dla klienta LEGO format Rewarded nazywa się In-App (nazwa kampanii kończy
    się na _In-App); słowa Rewarded nie pokazuj klientowi."""
    dane = zlecenie.model_dump()
    _odswiez_dla(dane)
    return wystawianie.wystaw(dane)


def uruchom() -> None:
    mcp.run()
