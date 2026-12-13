"""Ručni način: pomak i zakret vrha alata (TCP) tipkama.

Ručni korak računa se od ZADANE poze TCP-a (cilj IK-a), ne od izmjerene: izmjerena je zbog
progiba 0,2 ... 1,1 mm niža, pa bi se robot pri svakom koraku malo spustio (poglavlje 2).
Zato se i više brzih pritisaka točno zbroji, iako robot još nije stigao do prethodnog cilja.

Svaki korak je jedan setTargetUR — ne čeka se dolazak (to radi prikaz stanja).
"""

import math

from .gibanje import idi_do
from .transformacije import kut_izmedu_orijentacija, user_smjer_u_bazu, zakreni_pozu

OSI = {"X": 0, "Y": 1, "Z": 2}


def smjer_osi(os, sustav):
    """Jedinični vektor osi ('X', 'Y', 'Z') u baznom sustavu; sustav je 'baza' ili 'user'."""
    v = [0.0, 0.0, 0.0]
    v[OSI[os]] = 1.0
    return user_smjer_u_bazu(v) if sustav == "user" else v


def pomak(u, os, korak_m, sustav="baza"):
    """Pomak TCP-a za korak_m (m, može biti negativan) duž osi baznog sustava ili sustava /User."""
    p = u.veza.zadana_poza()
    d = smjer_osi(os, sustav)
    cilj = [p[i] + korak_m * d[i] for i in range(3)] + p[3:6]
    u.veza.posalji_cilj(cilj)
    u.zadnji_cilj = cilj
    oznaka = "/User" if sustav == "user" else "baze"
    u.poruka(f"Pomak {os}{'+' if korak_m > 0 else '−'}{abs(korak_m) * 1000:g} mm duž osi {oznaka} "
             f"→ cilj z = {cilj[2] * 1000:.2f} mm")


def zakret(u, os, kut_rad, sustav="baza", racun="scena"):
    """Zakret TCP-a oko osi baznog sustava (ili /User) kroz TCP.

    racun = 'scena'    -> urToPose + sim.rotateAroundAxis + poseToUr (funkcije scene)
    racun = 'vlastiti' -> vektor rotacije -> matrica -> zakret -> vektor rotacije (transformacije.py)
    Uvijek se izračunaju oba, a u poruci piše razlika (mjerilo 10: manje od 0,1°).
    """
    p = u.veza.zadana_poza()
    smjer = smjer_osi(os, sustav)
    p_scena = u.veza.zakreni_scenom(p, smjer, kut_rad)
    p_vlastiti = zakreni_pozu(p, smjer, kut_rad)
    cilj = p_vlastiti if racun == "vlastiti" else p_scena
    u.veza.posalji_cilj(cilj)
    u.zadnji_cilj = cilj
    razlika = math.degrees(kut_izmedu_orijentacija(p_scena[3:6], p_vlastiti[3:6]))
    zadano = math.degrees(kut_izmedu_orijentacija(p[3:6], cilj[3:6]))
    u.poruka(f"Zakret R{os}{'+' if kut_rad > 0 else '−'}{abs(math.degrees(kut_rad)):g}° ({racun} račun): "
             f"cilj zakrenut za {zadano:.3f}°, razlika vlastiti↔scena {razlika:.4f}°")


def idi_na_pozu(u, p):
    """Generator: gibanje na upisanu pozu (jedna točka). Služi i za izazivanje greške 'cilj nedostižan'."""
    u.zadnji_cilj = u.veza.zadana_poza()
    yield from idi_do(u, list(p), "idi na pozu")
