"""Testovi vlastitog računa (R2): vektor rotacije <-> matrica, zakret, pretvorbe sustava."""

import math
import random
import unittest

from tests.lazni_sim import LazniSim, poza_u_ur, ur_u_pozu
from ur3app.polozaji import HOME, PRETINCI
from ur3app.transformacije import (baza_u_svijet, baza_u_user, kut_izmedu_orijentacija,
                                   matricu_u_rotvec, rotvec_u_matricu, user_smjer_u_bazu,
                                   zakreni_pozu)


class TestRotacije(unittest.TestCase):
    def test_rotvec_matrica_rotvec(self):
        random.seed(1)
        uzorci = [HOME[3:6]] + [list(p[4:7]) for p in PRETINCI.values()]
        for _ in range(300):
            os = [random.uniform(-1, 1) for _ in range(3)]
            n = math.sqrt(sum(c * c for c in os))
            kut = random.choice([random.uniform(0, math.pi), math.pi - 1e-7, 1e-8, math.pi])
            uzorci.append([c / n * kut for c in os])
        for r in uzorci:
            r2 = matricu_u_rotvec(rotvec_u_matricu(r))
            self.assertLess(kut_izmedu_orijentacija(r, r2), 1e-7, r)

    def test_prihvatnica_prema_dolje(self):
        R = rotvec_u_matricu([math.pi, 0, 0])
        ocekivano = [[1, 0, 0], [0, -1, 0], [0, 0, -1]]
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(R[i][j], ocekivano[i][j], places=12)
        # +3,14 i -3,14 su ista orijentacija
        self.assertAlmostEqual(kut_izmedu_orijentacija([math.pi, 0, 0], [-math.pi, 0, 0]), 0, places=7)

    def test_zakret_jednak_funkcijama_scene(self):
        """Mjerilo 10: vlastiti zakret 5° ↔ sim.rotateAroundAxis — razlika << 0,1°."""
        sim = LazniSim()
        poze = [HOME] + [[p[0], p[1], p[2], p[4], p[5], p[6]] for p in PRETINCI.values()]
        for p in poze:
            for os in ([1, 0, 0], [0, 1, 0], [0, 0, 1]):
                for kut_deg in (5, -5, 1):
                    kut = math.radians(kut_deg)
                    vlastiti = zakreni_pozu(p, os, kut)
                    poza = ur_u_pozu(p)
                    scena = poza_u_ur(sim.rotateAroundAxis(poza, os, poza[0:3], kut))
                    self.assertLess(math.degrees(kut_izmedu_orijentacija(vlastiti[3:6], scena[3:6])), 1e-4)
                    self.assertAlmostEqual(math.degrees(kut_izmedu_orijentacija(p[3:6], vlastiti[3:6])),
                                           abs(kut_deg), places=6)
                    self.assertEqual(vlastiti[0:3], list(p[0:3]))   # os prolazi kroz TCP

    def test_zakret_ne_mijenja_predznak(self):
        p = [0, 0, 0] + list(PRETINCI[("Buffer1", 1)][4:7])    # rx = -3,14
        self.assertLess(zakreni_pozu(p, [0, 0, 1], math.radians(1))[3], 0)
        p = list(HOME)                                          # rx = +3,14
        self.assertGreater(zakreni_pozu(p, [1, 0, 0], math.radians(5))[3], 0)


class TestSustavi(unittest.TestCase):
    def test_primjer_iz_zadatka(self):
        """Poglavlje 3: Buffer1 Pos1 baza (−218,2; 121,6; −1,9) → svijet (−321,5; −68,1; 215,1)
        → User (−351,5; 311,9; 25,1)."""
        b = [-0.2182, 0.1216, -0.0019]
        for dobiveno, ocekivano in ((baza_u_svijet(b), (-321.5, -68.1, 215.1)),
                                    (baza_u_user(b), (-351.5, 311.9, 25.1))):
            for d, o in zip(dobiveno, ocekivano):
                self.assertAlmostEqual(d * 1000, o, delta=0.06)

    def test_home_u_useru(self):
        u = baza_u_user(HOME)
        for d, o in zip(u, (-109.3, 302.8, 319.2)):     # izmjereno (s progibom) iz zadatka
            self.assertAlmostEqual(d * 1000, o, delta=0.3)

    def test_osi_usera_u_bazi(self):
        self.assertEqual(user_smjer_u_bazu([1, 0, 0]), [0, -1, 0])   # +x User = −y baze
        self.assertEqual(user_smjer_u_bazu([0, 1, 0]), [1, 0, 0])    # +y User = +x baze
        self.assertEqual(user_smjer_u_bazu([0, 0, 1]), [0, 0, 1])


if __name__ == "__main__":
    unittest.main()
