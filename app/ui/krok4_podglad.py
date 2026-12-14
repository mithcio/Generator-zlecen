import flet as ft

from app.models.kampania import PolaWspolne
from app.models.podmiot import DanePodmiotu
from app.models.zlecenie import Zlecenie
from app.services import lookup_podmiotu as lp
from app.services import nazwy_kampanii, numeracja, sciezki
from app.services.eksport_nazwy import folder_zlecenia, nazwa_pliku_zlecenie
from app.services.eksport_wiersza import ostrzezenia_wierszy, zbuduj_wiersze_do_wklejenia_per_okres
from app.services.generator_pdf import generuj_pdf
from app.services.generator_xlsx import generuj_xlsx
from app.services.walidacja import waliduj_zlecenie
from app.templates.zlecenie_layout import (
    LiniaPodpisu,
    Naglowek,
    NaglowekZIdentyfikatorem,
    Pozycja,
    Tekst,
    zbuduj_layout,
)
from app.ui.pola_pomocnicze import lista_bledow, naglowek_kroku
from app.ui.stan import LICZBA_KROKOW


def zbuduj_zlecenie(stan) -> tuple[Zlecenie | None, list[str]]:
    """Buduje Zlecenie ze stanu kreatora, zwraca (None, błędy) jeśli dane są
    niepoprawne — używane przez krok 4 (Zlecenie: podgląd + generowanie) i
    krok 5 (Dane Traffic), żeby nie zdublować reguł konwersji/walidacji."""
    bledy: list[str] = []

    # Capping pochodzi z zamkniętej listy rozwijanej ("brak" albo 1-10), więc
    # zawsze jest poprawny — nie trzeba walidować formatu.
    capping = None if stan.capping in (None, "", "brak") else int(stan.capping)

    try:
        koszt = float(str(stan.koszt_jednostkowy).replace(",", "."))
    except (ValueError, AttributeError):
        koszt = 0.0
        # FF (opłata stała) celowo nie ma kosztu jednostkowego - pole jest
        # wyłączone w kroku 3, więc puste/niepoprawne tu nie jest błędem.
        if stan.model_sprzedazy != "FF":
            bledy.append("Koszt jednostkowy musi być liczbą.")

    pola = PolaWspolne(
        account_manager=stan.account_manager,
        podmiot_realizujacy=stan.podmiot_realizujacy,
        nr_zlecenia=stan.nr_zlecenia or numeracja.NR_TYMCZASOWY,
        nazwa_kampanii=nazwy_kampanii.nazwa_kampanii(
            stan.nazwa_kampanii, stan.klient, stan.brand, stan.format_reklamowy
        ),
        dom_mediowy=stan.dom_mediowy,
        klient=stan.klient,
        brand=stan.brand,
        zlecajacy=stan.zlecajacy,
        target=stan.target,
        capping=capping,
        format_reklamowy=stan.format_reklamowy,
        model_sprzedazy=stan.model_sprzedazy,
        koszt_jednostkowy=koszt,
        uwagi=stan.uwagi,
        wydawcy_zewnetrzni=(
            [] if stan.wydawca_zewnetrzny in (None, "", "brak") else [stan.wydawca_zewnetrzny]
        ),
    )
    zlecenie = Zlecenie(pola=pola, okresy=stan.okresy)
    bledy.extend(waliduj_zlecenie(zlecenie))
    if bledy:
        return None, bledy
    return zlecenie, []


def dane_pomocnicze(stan) -> tuple[DanePodmiotu, object, dict, str | None]:
    """Zwraca (podmiot, spółka Mediafarm, kontakt accounta, ostrzeżenie).
    Nie wybucha, gdy dom_mediowy nie ma jeszcze wpisu w bazie podmiotów —
    zwraca puste dane fakturowe + ostrzeżenie do pokazania w UI zamiast
    zepsutego dokumentu bez wyjaśnienia."""
    podmiot = lp.znajdz_podmiot(stan.account_manager, stan.dom_mediowy, stan.klient, stan.rok)
    ostrzezenie = None
    if podmiot is None:
        ostrzezenie = (
            f"Nie znaleziono „{stan.dom_mediowy}” w bazie podmiotów {stan.rok} dla accounta "
            f"{stan.account_manager}. Dane fakturowe w dokumencie będą puste — "
            "uzupełnij je ręcznie przed wysłaniem zlecenia."
        )
        podmiot = DanePodmiotu(
            nazwa=stan.dom_mediowy, adres_fakturowy=None, numery_rejestrowe=None, termin_platnosci=None
        )
    spolka = lp.spolka_mediafarm(stan.podmiot_realizujacy)
    kontakt = lp.kontakt_accounta(stan.account_manager)
    return podmiot, spolka, kontakt, ostrzezenie


def przydziel_numer(stan, ostrzezenia: list | None = None) -> bool:
    """Ustawia stan.nr_zlecenia (nadaje albo rezerwuje wpisany). Zwraca True,
    gdy numer zarezerwowano teraz. Folder roku sprawdzany jest PRZED
    rezerwacją, żeby nie zająć numeru, którego nie da się zapisać."""
    numer = stan.nr_zlecenia
    if numer and numer == stan.nr_zlecenia_automatyczny and numeracja.rok_numeru(numer) != stan.rok:
        numer = ""  # po zmianie dat na inny rok poprzedni numer nie pasuje
    sciezki.folder_bazowy(stan.account_manager, stan.rok)
    nowy, zarezerwowano = numeracja.przydziel_numer(
        numer, stan.podmiot_realizujacy, stan.account_manager, stan.rok, ostrzezenia
    )
    if not numer:
        stan.nr_zlecenia_automatyczny = nowy
    stan.nr_zlecenia = nowy
    return zarezerwowano


def zwolnij_po_bledzie(stan, zarezerwowano: bool) -> None:
    if not zarezerwowano:
        return
    try:
        numeracja.zwolnij_numer(stan.nr_zlecenia, stan.podmiot_realizujacy, stan.account_manager)
    except numeracja.BladNumeracji:
        return  # numer zostaje zajęty - widać go w stan.nr_zlecenia
    if stan.nr_zlecenia == stan.nr_zlecenia_automatyczny:
        stan.nr_zlecenia, stan.nr_zlecenia_automatyczny = "", None


def buduj(kreator) -> ft.Control:
    stan = kreator.stan
    zlecenie, bledy = zbuduj_zlecenie(stan)

    tresc: list[ft.Control] = [naglowek_kroku(4, LICZBA_KROKOW, "Zlecenie")]

    if bledy:
        tresc.append(lista_bledow(bledy))
        tresc.append(
            ft.Row(
                [ft.TextButton("Wstecz", on_click=lambda e: kreator.wroc())],
                alignment=ft.MainAxisAlignment.START,
            )
        )
        return ft.Column(tresc, spacing=16)

    podmiot, spolka, kontakt, ostrzezenie = dane_pomocnicze(stan)
    if ostrzezenie:
        tresc.append(
            ft.Container(
                content=ft.Text(ostrzezenie, color=ft.Colors.ORANGE_900),
                bgcolor=ft.Colors.ORANGE_50,
                border_radius=8,
                padding=12,
            )
        )

    tresc.append(ft.Text(
        f"Rok zlecenia: {stan.rok} (z daty startu). "
        + (f"Numer: {stan.nr_zlecenia}." if stan.nr_zlecenia else "Numer zostanie nadany przy generowaniu."),
        size=12, color=ft.Colors.GREY_700,
    ))
    layout = zbuduj_layout(zlecenie, podmiot, spolka, kontakt, stan.zlecenie_nadpisania)
    tresc.append(_render_layout(layout, stan, kreator))

    def dalej(e: ft.Event) -> None:
        stan.krok = 5
        kreator.odswiez()

    def przelacz_wiersze(e: ft.Event) -> None:
        stan.pokaz_wiersze_kampanii = not stan.pokaz_wiersze_kampanii
        kreator.odswiez()

    def generuj(e: ft.Event) -> None:
        # Numer jest rezerwowany dopiero tutaj - rok (czyli rejestr) wynika z
        # daty startu. Dane Traffic to osobny plik, generowany w kroku 5.
        ostrzezenia: list[str] = []
        try:
            zarezerwowano = przydziel_numer(stan, ostrzezenia)
        except (numeracja.BladNumeracji, sciezki.BladSciezek) as err:
            kreator.pokaz_blad([str(err)])
            return
        gotowe, _ = zbuduj_zlecenie(stan)
        try:
            folder = folder_zlecenia(stan.nr_zlecenia, stan.account_manager)
            nazwa_pliku = nazwa_pliku_zlecenie(stan.nr_zlecenia, gotowe.pola.nazwa_kampanii)
            sciezka_xlsx = generuj_xlsx(
                gotowe, podmiot, spolka, kontakt, folder / f"{nazwa_pliku}.xlsx",
                nadpisania=stan.zlecenie_nadpisania,
            )
            sciezka_pdf = generuj_pdf(
                gotowe, podmiot, spolka, kontakt, folder / f"{nazwa_pliku}.pdf",
                nadpisania=stan.zlecenie_nadpisania,
            )
        except (OSError, sciezki.BladSciezek) as err:
            zwolnij_po_bledzie(stan, zarezerwowano)
            kreator.pokaz_blad([f"Nie udało się zapisać plików: {err}"])
            return
        stan.zlecenie_wygenerowane = (str(folder), str(sciezka_xlsx), str(sciezka_pdf))
        kreator.odswiez()
        if ostrzezenia:
            kreator.pokaz_blad(ostrzezenia, tytul="Uwaga")

    tresc.append(
        ft.Row(
            [
                ft.OutlinedButton(
                    "Ukryj wiersz(e) do pliku kampanii"
                    if stan.pokaz_wiersze_kampanii
                    else "Pokaż wiersz(e) do pliku kampanii",
                    on_click=przelacz_wiersze,
                ),
                ft.FilledButton("Generuj zlecenie", on_click=generuj),
            ],
            spacing=12,
        )
    )
    if stan.zlecenie_wygenerowane:
        folder, xlsx, pdf = stan.zlecenie_wygenerowane
        tresc.append(
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text(f"Zapisano w: {folder}", color=ft.Colors.GREEN_800),
                        ft.Text(f"Plik xlsx: {xlsx}", selectable=True, color=ft.Colors.GREEN_800),
                        ft.Text(f"Plik PDF: {pdf}", selectable=True, color=ft.Colors.GREEN_800),
                    ],
                    spacing=4,
                ),
                bgcolor=ft.Colors.GREEN_50,
                border_radius=8,
                padding=12,
            )
        )
    if stan.pokaz_wiersze_kampanii:
        tresc.append(ft.Divider())
        if stan.nr_zlecenia:
            tresc.append(widok_wierszy_do_wklejenia(zlecenie))
        else:
            tresc.append(ft.Text(
                "Wiersze pojawią się po kliknięciu „Generuj zlecenie” - wtedy zlecenie dostaje numer.",
                color=ft.Colors.ORANGE_800,
            ))

    tresc.append(
        ft.Row(
            [
                ft.TextButton("Wstecz", on_click=lambda e: kreator.wroc()),
                ft.FilledButton("Dalej", on_click=dalej),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        )
    )
    return ft.Column(tresc, spacing=16, scroll=ft.ScrollMode.AUTO)


def widok_wierszy_do_wklejenia(zlecenie: Zlecenie) -> ft.Control:
    """Jedno pole tekstowe per okres (miesiąc), podpisane zakresem dat,
    którego dotyczy — każdy miesiąc trafia do innej zakładki pliku kampanii,
    więc osobne pola zamiast jednego dużego z wszystkimi wierszami naraz.
    Dostępne w kroku 4 niezależnie od generowania zlecenia (przycisk
    "Pokaż wiersz(e) do pliku kampanii")."""
    wiersze = zbuduj_wiersze_do_wklejenia_per_okres(zlecenie)
    pola = [
        ft.Column(
            [
                ft.Text(
                    f"Okres: {okres.data_startu.strftime('%d.%m.%Y')} – {okres.data_konca.strftime('%d.%m.%Y')}"
                    f" → plik kampanii {okres.data_startu.year}",
                    size=12,
                    weight=ft.FontWeight.W_500,
                    color=ft.Colors.GREY_700,
                ),
                ft.TextField(value=wiersz_tekst, read_only=True),
            ],
            spacing=2,
        )
        for okres, wiersz_tekst in wiersze
    ]
    return ft.Column(
        [
            ft.Text("Wiersz(e) do wklejenia do pliku z kampaniami", weight=ft.FontWeight.BOLD),
            ft.Text(
                "Osobne pole na każdy miesiąc — wklej do właściwej zakładki miesięcznej "
                "pliku kampanii z roku tego okresu (kolumny A–O; kolumnę Liczba liczy sam plik). Kliknij w pole, "
                "zaznacz całość (Ctrl+A) i skopiuj (Ctrl+C).",
                size=12,
                color=ft.Colors.GREY_700,
            ),
            *[ft.Text(f"⚠ {o}", size=12, color=ft.Colors.ORANGE_900) for o in ostrzezenia_wierszy(zlecenie)],
            *pola,
        ],
        spacing=10,
    )


# Pozycje wyliczane automatycznie z danych zlecenia i wstawiane w
# generator_xlsx.py jako prawdziwe formuły Excela (patrz _wstaw_formuly) -
# ręczna edycja samego tekstu w podglądzie i tak zostałaby nadpisana
# przeliczoną wartością w wygenerowanym xlsx, więc pencil dla nich jest
# celowo wyłączony, żeby nie sugerować edytowalności, która nie zadziała.
POLA_TYLKO_OBLICZANE = {"4.3", "4.5", "4.6", "7.1", "7.2", "7.3"}


def _rozpocznij_edycje(numer: str, stan, kreator) -> None:
    stan.pole_w_edycji = numer
    kreator.odswiez()


def _anuluj_edycje(stan, kreator) -> None:
    stan.pole_w_edycji = None
    kreator.odswiez()


def _zapisz_nadpisanie(pole: ft.TextField, numer: str, stan, kreator) -> None:
    stan.zlecenie_nadpisania[numer] = (pole.value or "").strip()
    stan.pole_w_edycji = None
    kreator.odswiez()


def _przywroc_domyslne(numer: str, stan, kreator) -> None:
    stan.zlecenie_nadpisania.pop(numer, None)
    stan.pole_w_edycji = None
    kreator.odswiez()


def _wiersz_pozycja(pozycja: Pozycja, stan, kreator) -> ft.Control:
    etykieta = ft.Text(f"{pozycja.numer} {pozycja.etykieta}".strip(), width=280, weight=ft.FontWeight.W_500)

    if pozycja.numer in POLA_TYLKO_OBLICZANE:
        return ft.Row([etykieta, ft.Text(pozycja.wartosc, expand=True)])

    if stan.pole_w_edycji == pozycja.numer:
        pole = ft.TextField(value=pozycja.wartosc, expand=True, dense=True, autofocus=True)
        pole.on_submit = lambda e: _zapisz_nadpisanie(pole, pozycja.numer, stan, kreator)
        return ft.Row(
            [
                etykieta,
                pole,
                ft.IconButton(
                    icon=ft.Icons.CHECK, icon_size=16, tooltip="Zapisz",
                    on_click=lambda e: _zapisz_nadpisanie(pole, pozycja.numer, stan, kreator),
                ),
                ft.IconButton(
                    icon=ft.Icons.CLOSE, icon_size=16, tooltip="Anuluj",
                    on_click=lambda e: _anuluj_edycje(stan, kreator),
                ),
            ]
        )

    nadpisane = pozycja.numer in stan.zlecenie_nadpisania
    ikony = [
        ft.IconButton(
            icon=ft.Icons.EDIT_OUTLINED, icon_size=16,
            tooltip="Zmień na potrzeby tego dokumentu",
            on_click=lambda e, numer=pozycja.numer: _rozpocznij_edycje(numer, stan, kreator),
        )
    ]
    if nadpisane:
        ikony.insert(
            0,
            ft.IconButton(
                icon=ft.Icons.UNDO, icon_size=16,
                tooltip="Przywróć wartość domyślną",
                on_click=lambda e, numer=pozycja.numer: _przywroc_domyslne(numer, stan, kreator),
            ),
        )
    return ft.Row(
        [
            etykieta,
            ft.Text(pozycja.wartosc, expand=True, color=ft.Colors.BLUE_900 if nadpisane else None),
            *ikony,
        ]
    )


def _render_layout(layout, stan, kreator) -> ft.Control:
    elementy = []
    for pozycja in layout:
        if isinstance(pozycja, NaglowekZIdentyfikatorem):
            elementy.append(ft.Divider())
            elementy.append(
                ft.Row(
                    [
                        ft.Text(pozycja.tekst, weight=ft.FontWeight.BOLD, size=14, color=ft.Colors.BLUE_900),
                        ft.Text(pozycja.etykieta_id, weight=ft.FontWeight.W_500),
                        ft.Text(pozycja.wartosc_id),
                    ],
                    spacing=16,
                )
            )
        elif isinstance(pozycja, Naglowek):
            elementy.append(ft.Divider())
            elementy.append(ft.Text(pozycja.tekst, weight=ft.FontWeight.BOLD, size=14, color=ft.Colors.BLUE_900))
        elif isinstance(pozycja, Pozycja):
            elementy.append(_wiersz_pozycja(pozycja, stan, kreator))
        elif isinstance(pozycja, LiniaPodpisu):
            elementy.append(
                ft.Row(
                    [ft.Text(pozycja.lewa, italic=True, color=ft.Colors.GREY_700, expand=True),
                     ft.Text(pozycja.prawa, italic=True, color=ft.Colors.GREY_700, expand=True)]
                )
            )
        elif isinstance(pozycja, Tekst):
            elementy.append(ft.Text(pozycja.tresc, size=10, italic=True, color=ft.Colors.GREY_700))
    return ft.Container(
        content=ft.Column(elementy, spacing=6),
        bgcolor=ft.Colors.GREY_50,
        border_radius=8,
        padding=16,
    )
