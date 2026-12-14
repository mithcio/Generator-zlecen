"""Jedyne źródło prawdy dla kolumny „Przejściowa” pliku kampanii.

Reguła właściciela: kampania wielomiesięczna ma osobny wiersz w arkuszu każdego
miesiąca. Przejściowa = TAK, gdy kampania przechodzi na kolejny miesiąc (ma
okres w późniejszym miesiącu), w ostatnim miesiącu i przy jednym miesiącu NIE.
LEGO City Q1 (styczeń, luty, marzec) = TAK, TAK, NIE.
"""


def oblicz_przejsciowa(okresy) -> list[str]:
    """„TAK”/„NIE” dla każdego okresu, w kolejności wejściowej."""
    miesiace = [(o.data_startu.year, o.data_startu.month) for o in okresy]
    ostatni = max(miesiace, default=None)
    return ["TAK" if miesiac < ostatni else "NIE" for miesiac in miesiace]
