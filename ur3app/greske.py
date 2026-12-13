"""Greške aplikacije.

Pravilo iz zadatka: "poruka umjesto rušenja". Svaka očekivana greška ima svoju klasu;
upravljač (upravljac.py) ih hvata, ispisuje poruku i zaustavlja robota.
"""


class GreskaRobota(Exception):
    """Zajednička klasa za sve greške koje aplikacija javlja porukom."""

    naslov = "Greška"

    def __init__(self, poruka=""):
        super().__init__(poruka)
        self.poruka = poruka

    def __str__(self):
        return f"{self.naslov}: {self.poruka}" if self.poruka else self.naslov


class NemaVeze(GreskaRobota):
    naslov = "Nema veze sa simulatorom"


class KrivaScena(GreskaRobota):
    naslov = "Kriva scena"


class SimulacijaZaustavljena(GreskaRobota):
    naslov = "Simulacija zaustavljena"


class CiljNedostizan(GreskaRobota):
    """ikStatus = "out of reach" — robot stoji na zadnjoj dostižnoj pozi."""

    naslov = "Cilj nedostižan"


class CiljNijeDosegnut(GreskaRobota):
    """TCP nije došao unutar 2 mm od cilja u zadanom vremenu."""

    naslov = "Cilj nije dosegnut"


class PretinacPrazan(GreskaRobota):
    """BG22_VacuumOK je False nakon uključivanja vakuuma na visini uzimanja."""

    naslov = "Pretinac prazan"


class PoklopacIzgubljen(GreskaRobota):
    naslov = "Poklopac izgubljen"


class Sudar(GreskaRobota):
    """toolContact je True u gibanju u kojem dodira ne smije biti."""

    naslov = "Sudar"


class CiljniPretinacPun(Sudar):
    """toolContact je True pri spuštanju na visinu odlaganja = ciljni pretinac je pun."""

    naslov = "Ciljni pretinac pun"


class KrsenjePravila(GreskaRobota):
    """Vodoravno gibanje ispod z = +0,055 m — aplikacija takav cilj ni ne šalje."""

    naslov = "Pravilo gibanja"


class NijeDopusteno(GreskaRobota):
    """Naredba trenutačno nije dopuštena (npr. Start s uključenim vakuumom)."""

    naslov = "Nije dopušteno"


def prevedi_gresku(iznimka):
    """Pretvori grešku iz ZMQ Remote API-ja u razumljivu poruku (poglavlje 5, 'Ako aplikacija ne radi')."""
    if isinstance(iznimka, GreskaRobota):
        return str(iznimka)
    tekst = str(iznimka)
    if "script is not initialized" in tekst:
        return "Simulacija je zaustavljena (greška 356) — prvo Play."
    if "object does not exist" in tekst:
        return ("Objekt ne postoji (greška 1189) — u CoppeliaSim-u je aktivna druga kartica: "
                "klikni karticu 'Industrijska robotika - projekt'.")
    return f"Neočekivana greška: {type(iznimka).__name__}: {tekst}"
