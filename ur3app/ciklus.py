"""Automatski način: uzimanje i odlaganje (pick and place) tri poklopca iz Buffer1 u Buffer2.

Tijek (poglavlje 2):
  iz HOME okomito dolje na visinu prilaza; zatim za svaki poklopac koraci 1-8;
  na kraju na visinu prilaza iznad HOME, pa okomito gore u HOME.

  korak  robot i prihvatnica                      što se provjerava
  1      iznad pretinca Buffer1 (točka prilaza)    TCP unutar 2 mm
  2      okomito dolje do z uzimanja              TCP unutar 2 mm
  3      vakuum uključiti, čekati ~0,5 s          BG22_VacuumOK True; ako nije: pretinac prazan
  4      okomito gore do točke prilaza            poklopac je na prihvatnici; ako nije: stati
  5      iznad ciljnog pretinca Buffer2           TCP unutar 2 mm; poklopac još na prihvatnici
  6      okomito dolje do z odlaganja             toolContact True na putu dolje = pretinac pun
  7      vakuum isključiti, ispuh ~0,5 s          TCP unutar 2 mm; BG22_VacuumOK False
  8      okomito gore do točke prilaza            —

toolContact zaustavlja ciklus samo u koraku 6, kako traži zadatak. U ostalim pomacima
(korak 1, korak 5, dolazak i povratak iznad HOME) dodir se samo upiše kao upozorenje: scena vozi
svaki zglob svojim profilom brzine, pa TCP pri dugim vodoravnim pomacima ne ide po pravcu.

Sve funkcije su generatori (vidi objašnjenje u gibanje.py).
"""

from .gibanje import cekaj, idi_do, je_u_home, put_do_home, udaljenost
from .greske import (CiljniPretinacPun, GreskaRobota, PoklopacIzgubljen, PretinacPrazan, Sudar)
from .polozaji import (HOME, TOLERANCIJA, VRIJEME_ISPUHA, VRIJEME_VAKUUMA, poza_dolje,
                       poza_prilaza, poza_prilaza_home)


def ciklus(u, redoslijed):
    """Generator: cijeli automatski ciklus. redoslijed = [(Buffer1 Pos, Buffer2 Pos), ...]."""
    ukupno = len(redoslijed)
    u.korak = "priprema"
    if not je_u_home(u.veza.zadana_poza()):
        u.poruka("Robot nije u HOME — najprije u HOME (gore na visinu prilaza, vodoravno iznad HOME, okomito u HOME).")
        u.korak = "do HOME"
        yield from put_do_home(u)
    u.zadnji_cilj = list(HOME)

    u.korak = "iz HOME okomito dolje na visinu prilaza"
    yield from idi_do(u, poza_prilaza_home(), u.korak, upozori_dodir=True)

    preneseno = 0
    for br, (iz, na) in enumerate(redoslijed, start=1):
        try:
            yield from prenesi_poklopac(u, br, ukupno, iz, na)
            preneseno += 1
            u.poruka(f"Poklopac {br}/{ukupno}: Buffer1 Pos{iz} → Buffer2 Pos{na} — odložen.")
        except PretinacPrazan as e:
            # zadatak: vakuum isključiti, gore, sljedeći poklopac (vakuum i "gore" već su napravljeni)
            u.poruka(f"{e} — nastavljam sa sljedećim poklopcem.", "upozorenje")

    u.korak = "na visinu prilaza iznad HOME"
    yield from idi_do(u, poza_prilaza_home(), u.korak, upozori_dodir=True)
    u.korak = "okomito gore u HOME"
    yield from idi_do(u, HOME, u.korak)
    u.korak = f"gotovo ({preneseno}/{ukupno})"
    u.poruka(f"Ciklus završen: preneseno {preneseno}/{ukupno} poklopca.", "uspjeh")


def prenesi_poklopac(u, br, ukupno, iz, na):
    """Generator: koraci 1-8 za jedan poklopac (Buffer1 Pos`iz` -> Buffer2 Pos`na`)."""
    prilaz_iz, dolje_iz = poza_prilaza("Buffer1", iz), poza_dolje("Buffer1", iz)
    prilaz_na, dolje_na = poza_prilaza("Buffer2", na), poza_dolje("Buffer2", na)

    def korak(n, tekst):
        u.korak = f"poklopac {br}/{ukupno} · korak {n}/8 · {tekst}"
        return u.korak

    # 1 — iznad pretinca Buffer1 (vodoravno, na visini prilaza)
    yield from idi_do(u, prilaz_iz, korak(1, f"iznad Buffer1 Pos{iz}"), upozori_dodir=True)

    # 2 — okomito dolje do z uzimanja (dodir je ovdje normalan)
    yield from idi_do(u, dolje_iz, korak(2, f"dolje u Buffer1 Pos{iz}"))

    # 3 — vakuum uključiti, pričekati ~0,5 s
    korak(3, "vakuum uključen, čekam 0,5 s")
    u.veza.vakuum(True)
    yield from cekaj(u, VRIJEME_VAKUUMA)
    if not u.stanje.drzi:
        u.veza.vakuum(False)
        yield from idi_do(u, prilaz_iz, korak(4, f"gore iz praznog Buffer1 Pos{iz}"))
        raise PretinacPrazan(f"Buffer1 Pos{iz} (BG22_VacuumOK = False)")

    # 4 — okomito gore do točke prilaza; poklopac mora biti na prihvatnici
    yield from idi_do(u, prilaz_iz, korak(4, f"gore iz Buffer1 Pos{iz}"))
    if not u.stanje.drzi:
        raise PoklopacIzgubljen(f"nakon dizanja iz Buffer1 Pos{iz} poklopac nije na prihvatnici")

    # 5 — iznad ciljnog pretinca Buffer2; poklopac još mora biti na prihvatnici
    yield from idi_do(u, prilaz_na, korak(5, f"iznad Buffer2 Pos{na}"), upozori_dodir=True)
    if not u.stanje.drzi:
        raise PoklopacIzgubljen(f"poklopac je ispao na putu do Buffer2 Pos{na}")

    # 6 — okomito dolje do z odlaganja; dodir na putu dolje = pretinac je pun
    try:
        yield from idi_do(u, dolje_na, korak(6, f"dolje u Buffer2 Pos{na}"), pazi_dodir=True)
    except Sudar:
        yield from _stani_i_gore(u, prilaz_na, dolje_na)
        raise CiljniPretinacPun(f"Buffer2 Pos{na} — toolContact pri spuštanju; robot je stao i podigao se")

    # 7 — otpustiti: vakuum isključiti, ispuh ~0,5 s, ispuh isključiti
    if udaljenost(u.stanje.tcp, dolje_na) > TOLERANCIJA:
        raise GreskaRobota("TCP nije unutar 2 mm od visine odlaganja — ne otpuštam")
    korak(7, "otpuštam: vakuum isključen, ispuh 0,5 s")
    u.veza.vakuum(False)
    u.veza.ispuh(True)
    yield from cekaj(u, VRIJEME_ISPUHA)
    u.veza.ispuh(False)
    if u.stanje.drzi:
        raise GreskaRobota(f"poklopac se nije otpustio u Buffer2 Pos{na} (BG22_VacuumOK = True)")

    # 8 — okomito gore do točke prilaza
    yield from idi_do(u, prilaz_na, korak(8, f"gore iz Buffer2 Pos{na}"))


def _stani_i_gore(u, prilaz, dolje):
    """Nakon sudara: stati na trenutačnoj visini (isti x, y), zatim okomito gore do točke prilaza."""
    z_sada = u.stanje.tcp[2] if u.stanje.tcp else dolje[2]
    stani = [dolje[0], dolje[1], z_sada] + dolje[3:6]
    u.korak = "sudar — stajem"
    yield from idi_do(u, stani, "stani nakon sudara")
    u.korak = "sudar — okomito gore"
    yield from idi_do(u, prilaz, "gore nakon sudara")
