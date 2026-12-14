"""Lista kont (account managerów). Jest w kodzie, a nie w mediafarm.json, bo ten
plik kopiuje się ręcznie na każdy komputer - starsza kopia nie miała nowego
konta i lista różniła się między komputerami (Windows/macOS)."""

KONTA = ["Igor Samul", "Natalia Matulaniec", "Marta Urbańska", "Agnieszka Kraińska"]
KONTO_DOMYSLNE = KONTA[0]

# Gdy mediafarm.json na danym komputerze nie ma jeszcze wpisu konta.
KONTAKTY_ZAPASOWE = {
    "Natalia Matulaniec": {"email": "natalia.matulaniec@mediafarm.pl", "telefon": "667639049"},
}
