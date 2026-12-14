"""Orkiestrator kreatora: trzyma stan, przełącza kroki, wspólne akcje UI
(błędy, nawigacja, ustawienia) wołane przez poszczególne kroki."""
import re
from datetime import date
from pathlib import Path

import flet as ft

from app.services import aktualizacje
from app.services import lookup_podmiotu as lp
from app.services import mcp_konfiguracja
from app.services import ustawienia
from app.services import odswiezanie, sciezki
from app.services.konta import KONTA
from app.services.export_seed_data import (
    export_cennik_wydawcow,
    export_klienci_agencyjni,
    export_podmioty,
    export_terminy_platnosci_klientow,
)
from app.services.lokalizacje import czy_spakowana_appka, katalog_danych_uzytkownika
from app.ui import (
    krok1_podmiot,
    krok2_dane_kampanii,
    krok3_okresy,
    krok4_podglad,
    krok5_dane_traffic,
)
from app.ui.stan import LICZBA_KROKOW, StanKreatora

WIDOKI = {
    1: krok1_podmiot.buduj,
    2: krok2_dane_kampanii.buduj,
    3: krok3_okresy.buduj,
    4: krok4_podglad.buduj,
    5: krok5_dane_traffic.buduj,
}

ETYKIETY_KROKOW = ["Podmiot", "Dane kampanii", "Okresy", "Zlecenie", "Dane Traffic"]


class Kreator:
    def __init__(self, page: ft.Page):
        self.page = page
        self.stan = StanKreatora()
        self._file_picker = ft.FilePicker()
        self.page.services.append(self._file_picker)
        self.page.appbar = ft.AppBar(
            title=ft.Row(
                [
                    ft.Text("Generator Zleceń"),
                    # Widoczny numer wersji - żeby zgłaszający problem od razu
                    # wiedział/mógł podać, jaki build ma zainstalowany (patrz
                    # WERSJA_APP w aktualizacje.py), bez szukania w Ustawieniach.
                    ft.Text(f"v{aktualizacje.WERSJA_APP}", size=12, color=ft.Colors.GREY_500),
                ],
                spacing=8,
                vertical_alignment=ft.CrossAxisAlignment.END,
            ),
            actions=[
                ft.IconButton(
                    icon=ft.Icons.SYSTEM_UPDATE_ALT,
                    tooltip="Sprawdź aktualizacje",
                    on_click=lambda e: self.sprawdz_aktualizacje(),
                ),
                ft.IconButton(
                    icon=ft.Icons.SETTINGS,
                    tooltip="Ustawienia",
                    on_click=lambda e: self.pokaz_ustawienia(),
                ),
            ],
        )

    def sprawdz_foldery(self) -> None:
        """Przy starcie: czy foldery zleceń z Ustawień istnieją (w styczniu 2027
        zmieniają się nazwy '2026/2027). Znaleziony wariant z/bez apostrofu
        można od razu zapisać, brak obu to czytelny błąd."""
        if sciezki.mobilna():
            return
        konto = sciezki.konto_uzytkownika()
        poprawki: list[tuple[int, str]] = []
        braki: list[str] = []
        for rok in sciezki.lata():
            if not sciezki.dla(konto, rok)[sciezki.KLUCZ_FOLDERU]:
                continue
            try:
                folder, poprawiony_z = sciezki.folder_bazowy(konto, rok)
            except sciezki.BladSciezek as err:
                braki.append(str(err))
                continue
            if poprawiony_z:
                poprawki.append((rok, str(folder)))
        if not poprawki:
            if braki:
                self.pokaz_blad(braki)
            return

        def zapisz_poprawki(e: ft.Event) -> None:
            for rok, folder in poprawki:
                sciezki.zapisz_wpis(konto, rok, **{sciezki.KLUCZ_FOLDERU: folder})
            self.page.pop_dialog()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Zmieniona nazwa folderu zleceń"),
                content=ft.Text(
                    "Zapisać w Ustawieniach?\n"
                    + "\n".join(f"{rok}: {folder}" for rok, folder in poprawki)
                    + "".join(f"\n\n{b}" for b in braki)
                ),
                actions=[
                    ft.TextButton("Nie teraz", on_click=lambda e: self.page.pop_dialog()),
                    ft.FilledButton("Zapisz", on_click=zapisz_poprawki),
                ],
            )
        )

    def odswiez(self) -> None:
        self.page.clean()
        widok = WIDOKI[self.stan.krok](self)
        self.page.add(
            ft.Container(
                content=ft.Column(
                    [self._pasek_postepu(), ft.Divider(), widok],
                    spacing=20,
                    scroll=ft.ScrollMode.AUTO,
                ),
                padding=30,
                expand=True,
            )
        )

    def wroc(self) -> None:
        if self.stan.krok > 1:
            self.stan.krok -= 1
            self.odswiez()

    def idz_do_kroku(self, krok: int) -> None:
        self.stan.krok = krok
        self.odswiez()

    def _pasek_postepu(self) -> ft.Control:
        elementy = []
        for i, etykieta in enumerate(ETYKIETY_KROKOW, start=1):
            aktywny = i == self.stan.krok
            zrobiony = i < self.stan.krok
            kolor = ft.Colors.BLUE_700 if aktywny else (ft.Colors.GREEN_700 if zrobiony else ft.Colors.GREY_400)
            elementy.append(
                ft.Container(
                    content=ft.Text(
                        f"{i}. {etykieta}",
                        weight=ft.FontWeight.BOLD if aktywny else ft.FontWeight.NORMAL,
                        color=kolor,
                    ),
                    on_click=(lambda e, krok=i: self.idz_do_kroku(krok)),
                    ink=True,
                    border_radius=4,
                    padding=ft.Padding(4, 2, 4, 2),
                )
            )
        return ft.Row(elementy, spacing=8, wrap=True)

    def pokaz_blad(self, bledy: list[str] | str, tytul: str = "Popraw dane") -> None:
        if isinstance(bledy, list):
            tresc = ft.Column([ft.Text(f"• {b}") for b in bledy], tight=True)
        else:
            tresc = ft.Text(bledy)

        dlg = ft.AlertDialog(
            title=ft.Text(tytul),
            content=tresc,
            actions=[ft.TextButton("OK", on_click=lambda e: self.page.pop_dialog())],
        )
        self.page.show_dialog(dlg)

    def sprawdz_aktualizacje(self) -> None:
        wynik = aktualizacje.sprawdz()

        if wynik.blad:
            tresc = ft.Text(wynik.blad)
            akcje = [ft.TextButton("OK", on_click=lambda e: self.page.pop_dialog())]
        elif wynik.dostepna_nowsza:
            tresc = ft.Text(
                f"Dostępna nowa wersja {wynik.wersja_najnowsza} "
                f"(masz {aktualizacje.WERSJA_APP}). Otworzyć stronę pobierania?"
            )

            def otworz(e: ft.Event) -> None:
                aktualizacje.otworz_strone_pobierania(wynik.url_do_otwarcia)
                self.page.pop_dialog()

            akcje = [
                ft.TextButton("Anuluj", on_click=lambda e: self.page.pop_dialog()),
                ft.FilledButton("Pobierz", on_click=otworz),
            ]
        else:
            tresc = ft.Text(f"Masz najnowszą wersję ({aktualizacje.WERSJA_APP}).")
            akcje = [ft.TextButton("OK", on_click=lambda e: self.page.pop_dialog())]

        self.page.show_dialog(
            ft.AlertDialog(title=ft.Text("Aktualizacje"), content=tresc, actions=akcje)
        )

    def pokaz_ustawienia(self, komunikat: str | None = None) -> None:
        biezace = ustawienia.wczytaj()
        # Na Androidzie/iOS nie ma pliku z numerami zleceń (OneDrive nie
        # jest tam lokalnie zamontowany) - użytkownik świadomie wpisuje numer
        # ręcznie, więc to pole na telefonie jest tylko
        # niepotrzebnym, mylącym polem w Ustawieniach.
        mobilna = bool(self.page.platform and self.page.platform.is_mobile())

        konto_startowe = sciezki.konto_uzytkownika()
        dd_konto_sciezek = ft.Dropdown(
            label="Konto", value=konto_startowe,
            options=[ft.DropdownOption(key=a, text=a) for a in KONTA], expand=True,
        )
        dd_rok_sciezek = ft.Dropdown(
            label="Rok", value=str(date.today().year),
            options=[ft.DropdownOption(key=str(r), text=str(r)) for r in sciezki.lata()], width=130,
        )
        wybrane = [konto_startowe, date.today().year]  # konto i rok pokazane w polach
        szkic: dict[tuple[str, int], dict] = {}
        pole_numery = ft.TextField(
            label="Plik z numerami zleceń (Numery_zlecen_<rok>.xlsx)",
            hint_text="wklej/wpisz pełną ścieżkę albo wybierz przyciskiem obok",
            expand=True,
        )
        blad_numery = ft.Text("", color=ft.Colors.RED_800, size=11)
        pole_folder = ft.TextField(
            label="Folder zleceń tego roku (nadrzędny)",
            hint_text="wklej/wpisz ścieżkę albo wybierz przyciskiem obok",
            expand=True,
        )
        blad_folder = ft.Text("", color=ft.Colors.RED_800, size=11)

        def pokaz_wpis() -> None:
            konto, rok = wybrane
            wpis = szkic.get((konto, rok)) or sciezki.dla(konto, rok)
            pole_numery.value = wpis.get(sciezki.KLUCZ_REJESTRU) or ""
            pole_folder.value = wpis.get(sciezki.KLUCZ_FOLDERU) or ""

        def zapamietaj_wpis() -> None:
            konto, rok = wybrane
            wpis = {
                sciezki.KLUCZ_REJESTRU: (pole_numery.value or "").strip() or None,
                sciezki.KLUCZ_FOLDERU: (pole_folder.value or "").strip() or None,
            }
            if wpis != sciezki.dla(konto, rok):
                szkic[(konto, rok)] = wpis
            else:
                szkic.pop((konto, rok), None)

        def zmien_wpis(e: ft.Event) -> None:
            zapamietaj_wpis()
            wybrane[:] = [dd_konto_sciezek.value, int(dd_rok_sciezek.value)]
            pokaz_wpis()
            pole_numery.update()
            pole_folder.update()

        dd_konto_sciezek.on_select = zmien_wpis
        dd_rok_sciezek.on_select = zmien_wpis
        pokaz_wpis()

        async def wybierz_plik_numery(e: ft.Event) -> None:
            wynik = await self._file_picker.pick_files(
                dialog_title="Wybierz plik z numerami zleceń",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["xlsx"],
            )
            if not wynik:
                return
            sciezka = wynik[0].path
            # Tryb web: przeglądarka nie udostępnia pełnej ścieżki pliku (tylko
            # samą nazwę, czasem wcale) - w tym trybie okienko wyboru nie da się
            # użyć do niczego poza podpowiedzią nazwy, więc zostawiamy pole do
            # ręcznego wpisania/wklejenia zamiast nadpisywać je bezużyteczną
            # wartością.
            if not sciezka or not Path(sciezka).is_absolute():
                blad_numery.value = (
                    "Przeglądarka nie udostępnia pełnej ścieżki do wybranego pliku "
                    "(ograniczenie trybu web) — wpisz albo wklej ją ręcznie w polu "
                    "wyżej, np. skopiowaną z paska adresu Eksploratora plików."
                )
                blad_numery.update()
                return
            blad_numery.value = ""
            pole_numery.value = sciezka
            pole_numery.update()
            blad_numery.update()

        opcje_account = [ft.DropdownOption(key="brak", text="Brak")] + [
            ft.DropdownOption(key=a, text=a) for a in lp.lista_accountow()
        ]
        dd_akant = ft.Dropdown(
            label="Domyślny account manager",
            value=biezace.get("domyslny_account_manager") or "brak",
            options=opcje_account,
            expand=True,
        )

        checkbox_uwagi_wspolne = ft.Checkbox(
            label="Wspólne pole Uwagi (wiersz do pliku kampanii ↔ 4.7 Uwagi na zleceniu)",
            value=bool(biezace.get("uwagi_wspolne")),
        )

        dd_klient_bezposredni_pole = ft.Dropdown(
            label="Klient bezpośredni w polu Agencja/Klient",
            value=biezace.get("klient_bezposredni_pole") or "agencja",
            options=[
                ft.DropdownOption(key="agencja", text="Agencja (Dom Mediowy)"),
                ft.DropdownOption(key="klient", text="Klient"),
            ],
            expand=True,
        )

        przelacznik_mcp = ft.Switch(
            label="Uruchom MCP dla Claude (wystawianie zleceń z czatu w Claude Desktop)",
            value=mcp_konfiguracja.czy_wlaczony() if mcp_konfiguracja.obslugiwane() else False,
        )
        mcp_na_starcie = przelacznik_mcp.value
        status_mcp = ft.Text("", color=ft.Colors.RED_800, size=11)

        dd_jezyk_excel = ft.Dropdown(
            label="Język Excela na tym komputerze",
            value=biezace.get("jezyk_excel") or "EN",
            options=[
                ft.DropdownOption(key="PL", text="Polski"),
                ft.DropdownOption(key="EN", text="English"),
            ],
            expand=True,
        )

        status_import = ft.Text("", size=11)

        async def importuj_plik_danych(nazwa_docelowa: str, e: ft.Event) -> None:
            wynik = await self._file_picker.pick_files(
                dialog_title=f"Wybierz plik {nazwa_docelowa}",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["json"],
            )
            if not wynik:
                return
            sciezka_zrodlowa = wynik[0].path
            # Tryb web: jak przy wybierz_plik_numery, brak pełnej ścieżki -
            # tu nie ma pola do ręcznego wpisania (plik trzeba faktycznie
            # skopiować), więc to twardy błąd, nie tylko podpowiedź.
            if not sciezka_zrodlowa or not Path(sciezka_zrodlowa).is_absolute():
                status_import.value = (
                    "Przeglądarka nie udostępnia pełnej ścieżki do wybranego pliku "
                    "- import działa tylko w wersji desktopowej/mobilnej aplikacji."
                )
                status_import.color = ft.Colors.RED_800
                status_import.update()
                return
            try:
                docelowy_katalog = katalog_danych_uzytkownika()
                docelowy_katalog.mkdir(parents=True, exist_ok=True)
                (docelowy_katalog / nazwa_docelowa).write_bytes(Path(sciezka_zrodlowa).read_bytes())
            except OSError as err:
                status_import.value = f"Nie udało się zapisać {nazwa_docelowa}: {err}"
                status_import.color = ft.Colors.RED_800
                status_import.update()
                return
            # Zamknij i odtwórz dialog od nowa zamiast tylko pokazać status w
            # miejscu - lista accountów (dd_akant) jest budowana raz, przy
            # otwarciu dialogu, z lp.lista_accountow() - bez ponownego
            # zbudowania dialogu użytkownik importuje mediafarm.json, a lista
            # nadal pokazuje "Brak", co wygląda jak import się nie udał.
            self.page.pop_dialog()
            self.pokaz_ustawienia(komunikat=f"Zaimportowano {nazwa_docelowa}.")

        # on_click musi dostać funkcję async BEZPOŚREDNIO (tak jak
        # wybierz_plik_numery/wybierz_folder niżej) - Flet rozpoznaje i
        # awaituje handler tylko wtedy, gdy sam jest coroutine function.
        # `on_click=lambda e: importuj_plik_danych("x", e)` wygląda poprawnie,
        # ale lambda jest zwykłą funkcją synchroniczną - jej wywołanie tworzy
        # coroutine i od razu ją porzuca (nigdy nie jest odpalona), więc klik
        # nic nie robi. Fabryka poniżej zwraca prawdziwą funkcję async per plik.
        def _handler_importu(nazwa_docelowa: str):
            async def _handler(e: ft.Event) -> None:
                await importuj_plik_danych(nazwa_docelowa, e)

            return _handler

        # mediafarm.json (dane spółek Mediafarm/kontakty accountów) zmienia
        # się rzadko i pochodzi z zupełnie innego pliku źródłowego niż
        # poniższe cztery - zostaje jako osobny, ręczny import gotowego JSON.
        PLIKI_DO_IMPORTU = [("mediafarm.json", "Importuj mediafarm.json")]

        status_aktualizacji = ft.Text("", size=11)

        async def aktualizuj_z_pliku_numerow(e: ft.Event) -> None:
            """podmioty.json/klienci_agencyjni.json/terminy_platnosci_klientow.json/
            cennik_wydawcow.json pochodzą wszystkie z Numery_zlecen_<rok>.xlsx i na
            desktopie regenerują się same przy każdym starcie appki
            (main.odswiez_baze_klientow) - na Androidzie/iOS ten plik nie jest
            automatycznie dostępny (OneDrive niezamontowany), ale JEST czytelny
            przez systemowy wybór pliku (w odróżnieniu od zapisu, który tam nie
            wraca do OneDrive - patrz ręczny numer zlecenia).
            Ten przycisk pozwala odświeżyć wszystkie cztery pliki naraz, kiedy
            tylko coś się zmieni w źródle, bez pośrednictwa kogoś na Windows/macOS."""
            wynik = await self._file_picker.pick_files(
                dialog_title="Wybierz plik Numery_zlecen_<rok>.xlsx",
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["xlsx"],
            )
            if not wynik:
                return
            sciezka_zrodlowa = wynik[0].path
            if not sciezka_zrodlowa or not Path(sciezka_zrodlowa).is_absolute():
                status_aktualizacji.value = (
                    "Przeglądarka nie udostępnia pełnej ścieżki do wybranego pliku "
                    "- aktualizacja działa tylko w wersji desktopowej/mobilnej aplikacji."
                )
                status_aktualizacji.color = ft.Colors.RED_800
                status_aktualizacji.update()
                return
            try:
                docelowy_katalog = katalog_danych_uzytkownika()
                docelowy_katalog.mkdir(parents=True, exist_ok=True)
                z_nazwy = re.search(r"20\d\d", Path(sciezka_zrodlowa).name)
                rok = int(z_nazwy.group()) if z_nazwy else sciezki.ROK_BAZOWY
                export_podmioty(sciezka_zrodlowa, docelowy_katalog, rok=rok)
                export_klienci_agencyjni(sciezka_zrodlowa, docelowy_katalog, rok=rok)
                export_terminy_platnosci_klientow(sciezka_zrodlowa, docelowy_katalog, rok=rok)
                export_cennik_wydawcow(sciezka_zrodlowa, docelowy_katalog, rok=rok)
            except Exception as err:  # xlsx uszkodzony/zła struktura zakładek itp.
                status_aktualizacji.value = f"Nie udało się zaktualizować danych: {err}"
                status_aktualizacji.color = ft.Colors.RED_800
                status_aktualizacji.update()
                return
            self.page.pop_dialog()
            self.pokaz_ustawienia(
                komunikat="Zaktualizowano podmioty, klientów pod agencjami, terminy płatności i cennik wydawców."
            )

        async def wybierz_folder(e: ft.Event) -> None:
            try:
                wynik = await self._file_picker.get_directory_path(
                    dialog_title="Wybierz folder zapisu zleceń",
                )
            except ft.FletUnsupportedPlatformException:
                # Natywny wybór folderu nie działa w trybie web (przeglądarka
                # nie ma dostępu do wyboru katalogów systemowych) - pole zostaje
                # edytowalne, żeby dało się ścieżkę wkleić/wpisać ręcznie.
                blad_folder.value = (
                    "Wybór folderu przez okno systemowe działa tylko w wersji "
                    "desktopowej aplikacji. Wpisz albo wklej ścieżkę ręcznie w polu wyżej."
                )
                blad_folder.update()
                return
            if wynik:
                blad_folder.value = ""
                pole_folder.value = wynik
                pole_folder.update()
                blad_folder.update()

        def zapisz(e: ft.Event) -> None:
            akant = dd_akant.value
            if mcp_konfiguracja.obslugiwane() and przelacznik_mcp.value != mcp_na_starcie:
                if mcp_konfiguracja.claude_desktop_dziala():
                    # Claude Desktop przepisałby plik konfiguracji z pamięci i
                    # skasował wpis - patrz claude_desktop_dziala().
                    status_mcp.value = (
                        "Zamknij Claude Desktop całkowicie (także z zasobnika przy zegarze), "
                        "potem kliknij Zapisz - przy uruchomionym Claude zmiana zniknie."
                    )
                    status_mcp.update()
                    return
                try:
                    mcp_konfiguracja.ustaw(przelacznik_mcp.value)
                except mcp_konfiguracja.BladKonfiguracjiClaude as err:
                    self.page.pop_dialog()
                    self.pokaz_blad([str(err)])
                    return
            zapamietaj_wpis()
            for (konto, rok), wpis in szkic.items():
                sciezki.zapisz_wpis(konto, rok, **wpis)
            ustawienia.zapisz(
                domyslny_account_manager=None if akant in (None, "brak") else akant,
                jezyk_excel=dd_jezyk_excel.value or "EN",
                uwagi_wspolne=checkbox_uwagi_wspolne.value or False,
                klient_bezposredni_pole=dd_klient_bezposredni_pole.value or "agencja",
            )
            self.page.pop_dialog()
            if szkic:
                odswiezanie.odswiez_wszystkie()
            self.odswiez()

        sekcje: list[list[ft.Control]] = []

        if komunikat:
            sekcje.append([ft.Text(komunikat, color=ft.Colors.GREEN_800, size=12)])

        if czy_spakowana_appka():
            # Pierwsza sekcja, nie ostatnia - bez mediafarm.json appka nie ma
            # ŻADNEGO accounta do wyboru (patrz "Domyślny account manager"
            # niżej), więc na świeżej instalacji (zwłaszcza na Androidzie,
            # gdzie nie da się tych plików wgrać inaczej niż tym przyciskiem)
            # to jest pierwsza rzecz, którą trzeba zrobić - nie coś do
            # przewinięcia na sam dół.
            sekcje.append(
                [
                    ft.Text("Dane klienta i spółek", weight=ft.FontWeight.BOLD, size=12),
                    ft.Text(
                        "Te pliki nie trafiają do instalki (dane wrażliwe). mediafarm.json "
                        "zmienia się rzadko - zaimportuj gotowy plik raz, przyciskiem niżej. "
                        "Alternatywnie, na Windows/macOS, można go skopiować ręcznie do:",
                        size=11,
                        color=ft.Colors.GREY_700,
                    ),
                    ft.Text(
                        str(katalog_danych_uzytkownika()),
                        size=11,
                        selectable=True,
                        weight=ft.FontWeight.BOLD,
                    ),
                    ft.Row(
                        [
                            ft.OutlinedButton(etykieta, on_click=_handler_importu(nazwa))
                            for nazwa, etykieta in PLIKI_DO_IMPORTU
                        ],
                        spacing=8,
                        wrap=True,
                    ),
                    status_import,
                    ft.Divider(),
                    ft.Text(
                        "Podmioty, klienci pod agencjami, terminy płatności i cennik "
                        "wydawców pochodzą wszystkie z Numery_zlecen_<rok>.xlsx i na "
                        "Windows/macOS regenerują się same przy każdym starcie. Na "
                        "telefonie wskaż ten sam plik (odczyt działa, nawet gdy nie da się "
                        "do niego zapisać z powrotem) - jeden przycisk zaktualizuje od razu "
                        "wszystkie cztery, ilekroć coś się w nim zmieni.",
                        size=11,
                        color=ft.Colors.GREY_700,
                    ),
                    ft.OutlinedButton(
                        "Zaktualizuj z Numery_zlecen_<rok>.xlsx",
                        on_click=aktualizuj_z_pliku_numerow,
                    ),
                    status_aktualizacji,
                ]
            )

        sekcje.append(
            [
                ft.Text("Domyślny account manager", weight=ft.FontWeight.BOLD, size=12),
                ft.Text(
                    "Jeśli wybierzesz nazwisko, krok 1 ustawi je na stałe (bez możliwości "
                    "zmiany). Wybierz „Brak”, żeby zostawić wolny wybór w kroku 1.",
                    size=11,
                    color=ft.Colors.GREY_700,
                ),
                dd_akant,
            ]
        )

        if not mobilna:
            sekcje.append(
                [
                    ft.Text("Ścieżki (osobno dla konta i roku)", weight=ft.FontWeight.BOLD, size=12),
                    ft.Text(
                        "Rok zlecenia wynika z daty startu kampanii. Rok bez ścieżek = błąd, appka "
                        "nie użyje wtedy plików z innego roku. Uzupełnij foldery wszystkich kont - "
                        "po nich sprawdzane jest, czy numer nie ma już folderu.",
                        size=11,
                        color=ft.Colors.GREY_700,
                    ),
                    ft.Row([dd_konto_sciezek, dd_rok_sciezek]),
                    ft.Row(
                        [pole_numery, ft.IconButton(icon=ft.Icons.FOLDER_OPEN, on_click=wybierz_plik_numery)]
                    ),
                    blad_numery,
                    ft.Row(
                        [pole_folder, ft.IconButton(icon=ft.Icons.FOLDER_OPEN, on_click=wybierz_folder)]
                    ),
                    blad_folder,
                ]
            )

        if mcp_konfiguracja.obslugiwane():
            sekcje.append(
                [
                    ft.Text("Claude (MCP)", weight=ft.FontWeight.BOLD, size=12),
                    ft.Text(
                        "Włączone: Claude Desktop sam uruchamia serwer przy każdym swoim "
                        "starcie, więc w czacie można prosić o wystawienie zlecenia z "
                        "maila/xlsx. Wyłączone: nic nie chodzi. Po zmianie zrestartuj "
                        "Claude Desktop.",
                        size=11,
                        color=ft.Colors.GREY_700,
                    ),
                    przelacznik_mcp,
                    status_mcp,
                ]
            )

        sekcje.append(
            [
                ft.Text("Język Excela", weight=ft.FontWeight.BOLD, size=12),
                ft.Text(
                    "Decyduje o nazwach funkcji w formule wklejanej do pliku kampanii "
                    "(krok „Pokaż wiersz(e) do pliku kampanii”) - musi zgadzać się z "
                    "wersją językową Excela na TYM komputerze, nie z wersją Windows.",
                    size=11,
                    color=ft.Colors.GREY_700,
                ),
                dd_jezyk_excel,
            ]
        )

        sekcje.append(
            [
                ft.Text("Pole Uwagi", weight=ft.FontWeight.BOLD, size=12),
                ft.Text(
                    "Zaznacz, żeby pole 4.7 Uwagi (zlecenie dla klienta) i kolumna Uwagi "
                    "wiersza do pliku kampanii były tą samą treścią - w obie strony "
                    "(wklejenie wiersza uzupełni 4.7, a wygenerowany wiersz przeniesie "
                    "4.7 z powrotem do kolumny Uwagi). Odznaczone = jak dotychczas, dwa "
                    "niezależne pola.",
                    size=11,
                    color=ft.Colors.GREY_700,
                ),
                checkbox_uwagi_wspolne,
            ]
        )

        sekcje.append(
            [
                ft.Text("Klient bezpośredni w polu Agencja/Klient", weight=ft.FontWeight.BOLD, size=12),
                ft.Text(
                    "Dla zlecenia na Sp. z o.o. (klient bezpośredni) wiersz do pliku "
                    "kampanii zapisuje nazwę klienta w JEDNEJ z tych dwóch kolumn "
                    "(druga zostaje pusta) - wybierz, w której. Wklejenie wiersza z "
                    "powrotem działa poprawnie niezależnie od wyboru.",
                    size=11,
                    color=ft.Colors.GREY_700,
                ),
                dd_klient_bezposredni_pole,
            ]
        )

        zawartosc: list[ft.Control] = []
        for i, sekcja in enumerate(sekcje):
            if i > 0:
                zawartosc.append(ft.Divider())
            zawartosc.extend(sekcja)

        dlg = ft.AlertDialog(
            title=ft.Text("Ustawienia"),
            content=ft.Column(
                zawartosc,
                tight=True,
                spacing=8,
                width=480,
                # Przybyło sekcji (język Excela, pole Uwagi...) - bez scroll ta
                # kolumna potrafi być wyższa niż okno, dialog ją wtedy po
                # prostu przycina (potwierdzone realnym zrzutem ekranu, tekst
                # ucięty w połowie zdania) - a rozwijane listy (Domyślny
                # account manager, Język Excela) w takiej sytuacji w ogóle się
                # nie otwierają, bo nie mają się gdzie zmieścić (potwierdzone
                # w przeglądarce: te same dropdowny działają przy wyższym
                # oknie, nie działają przy niższym).
                scroll=ft.ScrollMode.AUTO,
                height=520,
            ),
            actions=[
                ft.TextButton("Anuluj", on_click=lambda e: self.page.pop_dialog()),
                ft.FilledButton("Zapisz", on_click=zapisz),
            ],
        )
        self.page.show_dialog(dlg)
