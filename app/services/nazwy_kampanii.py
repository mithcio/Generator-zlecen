"""Nazwa kampanii widoczna dla klienta - jedno miejsce z regułami
klient + format -> nazwa (np. dla LEGO format Rewarded nazywamy In-App i słowo
"Rewarded" nie może się nigdzie pojawić u klienta). Kolejne reguły można
dopisać tutaj albo, bez nowej wersji, w ustawienia.json pod "reguly_nazw"."""
import re

from app.services import ustawienia

REGULY = [
    {
        "klient": "lego",  # fragment nazwy klienta albo brandu
        "format_prefiks": "Rewarded",
        "slowo": "Rewarded",  # nie może wystąpić u klienta
        "nazwa": "In-App",  # końcówka nazwy kampanii
        "format_na_zleceniu": "In-App Video Mobile",  # pole 4.4
    },
]

_POLSKIE = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")
_APOSTROFY = re.compile("['’‘‚`´]")


def regula_dla(klient: str, brand: str = "") -> dict | None:
    tekst = f"{klient or ''} {brand or ''}".casefold()
    for regula in [*REGULY, *ustawienia.wczytaj().get("reguly_nazw", [])]:
        if regula["klient"].casefold() in tekst:
            return regula
    return None


def bez_slowa(tekst: str, regula: dict) -> str:
    return re.sub(re.escape(regula["slowo"]), regula["nazwa"], tekst or "", flags=re.IGNORECASE)


def nazwa_kampanii(nazwa: str, klient: str, brand: str = "", format_reklamowy: str = "") -> str:
    """Ostateczna nazwa kampanii: bez polskich znaków i apostrofów, a przy
    regule klienta - z właściwą końcówką (np. ..._In-App)."""
    wynik = _APOSTROFY.sub("", (nazwa or "").translate(_POLSKIE)).strip()
    regula = regula_dla(klient, brand)
    if not wynik or not regula:
        return wynik
    slowo = re.escape(regula["slowo"])
    if not (re.search(slowo, wynik, re.IGNORECASE)
            or (format_reklamowy or "").startswith(regula["format_prefiks"])):
        return wynik
    # Obcina końcówki typu _Rewarded, _Rewarded_Video_KIDS i dokleja właściwą.
    wynik = re.sub(rf"([_\- ]+{slowo}([_\- ]+(video|kids|adults|teens|silver))*)+$", "", wynik, flags=re.IGNORECASE)
    wynik = bez_slowa(wynik, regula)
    if not wynik.casefold().endswith(regula["nazwa"].casefold()):
        wynik = f"{wynik}_{regula['nazwa']}"
    return wynik
