"""Testovi upravljača s lažnim simulatorom: ciklus, ručni način, greške i Stop/Play.

Pokretanje iz mape projekta:  python -m unittest discover -s tests -t .
"""

import math
import unittest

from tests.lazni_sim import LazniSim
from ur3app.polozaji import HOME, PRETINCI, TIMOVI, Z_MIN_VODORAVNO, Z_PRILAZA_HOME, poza_prilaza
from ur3app.transformacije import kut_izmedu_orijentacija
from ur3app.upravljac import AUTO, Upravljac
from ur3app.veza import Veza


def napravi(tim="3RP1 T1"):
    sim = LazniSim()
    u = Upravljac(Veza(sim=sim), tim=tim)
    u.spoji()
    sim.startSimulation()
    vrti(u, sim, 3)
    return u, sim


def vrti(u, sim, n, koraka_po_ticku=1):
    """n puta: očitanje + korak zadatka (tick), pa koraci simulacije."""
    for _ in range(n):
        u.tick()
        for _ in range(koraka_po_ticku):
            sim.korak()


def do_kraja(u, sim, koraka_po_ticku=1, maks=20000):
    for _ in range(maks):
        if u.zadatak is None:
            return
        vrti(u, sim, 1, koraka_po_ticku)
    raise AssertionError("zadatak nije završio")


def tekstovi(u):
    return [t for _s, _r, t in u.poruke]


def ima_poruku(u, dio):
    return any(dio in t for t in tekstovi(u))


def udaljenost(a, b):
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def pokreni_ciklus(u, sim, koraka_po_ticku=1):
    u.postavi_nacin(AUTO)
    u.start_ciklusa()
    assert u.zadatak is not None, tekstovi(u)[-1]
    do_kraja(u, sim, koraka_po_ticku)


class TestCiklus(unittest.TestCase):
    def provjeri_pravilo_vodoravno(self, ciljevi):
        tocke = [list(HOME)] + ciljevi
        for a, b in zip(tocke, tocke[1:]):
            if math.hypot(a[0] - b[0], a[1] - b[1]) > 0.0005:
                self.assertGreaterEqual(min(a[2], b[2]), Z_MIN_VODORAVNO, (a, b))

    def test_ciklus_svih_timova(self):
        for tim, red in TIMOVI.items():
            for kpt in (1, 4):          # 1 ili 4 koraka simulacije po očitanju (sim brža od stvarnog)
                with self.subTest(tim=tim, koraka_po_ticku=kpt):
                    u, sim = napravi(tim)
                    pokreni_ciklus(u, sim, kpt)
                    self.assertTrue(ima_poruku(u, "preneseno 3/3"), tekstovi(u)[-3:])
                    # mjerilo 1: poklopci ravno u zadanim pretincima
                    for iz, na in red:
                        ime, p = sim.poklopac_u_pretincu("Buffer2", na)
                        self.assertEqual(ime, f"Workpiece{iz}")
                        x, y = PRETINCI[("Buffer2", na)][0:2]
                        self.assertLessEqual(math.hypot(p[0] - x, p[1] - y), 0.005)
                        self.assertAlmostEqual(p[2] - 0.0045, -0.0175, delta=0.001)
                    # mjerilo 4: jedan setTargetUR po točki (3 + 3 × 6 = 21) i pravilo z >= 0,055 m
                    self.assertEqual(len(sim.ciljevi), 21)
                    self.provjeri_pravilo_vodoravno(sim.ciljevi)
                    # mjerilo 3: vakuum se uključuje/isključuje tek kad je TCP unutar 2 mm od cilja
                    vakuum = [d for d in sim.dogadaji if d[1] == "MB22_GripperAirIn"]
                    self.assertEqual(len(vakuum), 6)
                    for d in vakuum:
                        self.assertLessEqual(d[3], 0.002, d)
                    # mjerilo 2: dodir samo pri uzimanju (iznad pretinca Buffer1, nisko)
                    for _t, _drzi, x, y, z in sim.dodiri:
                        blizu_b1 = min(math.hypot(x - PRETINCI[("Buffer1", i)][0], y - PRETINCI[("Buffer1", i)][1])
                                       for i in range(1, 9))
                        self.assertLess(blizu_b1, 0.003)
                        self.assertLess(z, 0.0)
                    self.assertLessEqual(udaljenost(u.stanje.tcp, HOME), 0.002)

    def test_tri_ciklusa_stop_play(self):
        """Mjerilo 7: tri ciklusa zaredom, između njih Stop → Play u CoppeliaSim-u."""
        u, sim = napravi("3RP2 T2")
        for i in range(3):
            pokreni_ciklus(u, sim)
            self.assertEqual(sum("preneseno 3/3" in t for t in tekstovi(u)), i + 1)
            sim.stopSimulation()
            vrti(u, sim, 3)
            sim.startSimulation()
            vrti(u, sim, 3)

    def test_prazan_pretinac(self):
        """Drugi ciklus bez Stop-a: svi izvorni pretinci su prazni — poruka i sljedeći poklopac."""
        u, sim = napravi()
        pokreni_ciklus(u, sim)
        broj = len(sim.ciljevi)
        u.start_ciklusa()
        do_kraja(u, sim)
        self.assertEqual(sum("Pretinac prazan" in t for t in tekstovi(u)), 3)
        self.assertTrue(ima_poruku(u, "preneseno 0/3"))
        self.assertFalse(sim.vakuum)
        self.provjeri_pravilo_vodoravno(sim.ciljevi[broj:])

    def test_ciljni_pretinac_pun(self):
        u, sim = napravi("3RP1 T1")                      # prvi: Buffer1 Pos8 → Buffer2 Pos4
        sim.postavi_poklopac("Workpiece1", "Buffer2", 4)
        pokreni_ciklus(u, sim)
        self.assertTrue(ima_poruku(u, "Ciljni pretinac pun"), tekstovi(u)[-3:])
        self.assertIsNone(u.zadatak)
        self.assertTrue(sim.drzi)                          # poklopac je i dalje na prihvatnici
        self.assertAlmostEqual(u.stanje.tcp[2], poza_prilaza("Buffer2", 4)[2], delta=0.002)   # podigao se
        self.provjeri_pravilo_vodoravno(sim.ciljevi)

    def test_dodir_izvan_koraka_6_samo_upozorava(self):
        """U pravoj sceni TCP pri dugim vodoravnim pomacima propadne i kratko dotakne kutiju.
        Zadatak toolContact provjerava samo u koraku 6, pa korak 1 i 5 samo upozore."""
        u, sim = napravi("3RP1 T1")
        citaj = sim.getBoolProperty

        def dodir_u_koracima_1_i_5(ruka, ime):
            if ime == "customData.toolContact" and ("korak 1/8" in u.korak or "korak 5/8" in u.korak):
                return True
            return citaj(ruka, ime)

        sim.getBoolProperty = dodir_u_koracima_1_i_5
        pokreni_ciklus(u, sim)
        self.assertTrue(ima_poruku(u, "preneseno 3/3"), tekstovi(u)[-3:])
        self.assertTrue(ima_poruku(u, "toolContact = True za vrijeme pomaka"))
        self.assertFalse(ima_poruku(u, "Sudar"))

    def test_stop_usred_ciklusa(self):
        u, sim = napravi()
        u.postavi_nacin(AUTO)
        u.start_ciklusa()
        vrti(u, sim, 60)
        u.stop_ciklusa()
        self.assertIsNone(u.zadatak)
        self.assertLessEqual(udaljenost(sim.cilj, sim.pol), 0.002)   # novi cilj = trenutačna poza
        pol = list(sim.pol)
        vrti(u, sim, 20)
        self.assertLessEqual(udaljenost(pol, sim.pol), 0.002)

    def test_stop_simulacije_usred_ciklusa(self):
        """Mjerilo 12: Stop u CoppeliaSim-u usred ciklusa ne ruši aplikaciju; nakon Play radi dalje."""
        u, sim = napravi()
        u.postavi_nacin(AUTO)
        u.start_ciklusa()
        vrti(u, sim, 150)
        sim.stopSimulation()
        vrti(u, sim, 5)
        self.assertIsNone(u.zadatak)
        self.assertTrue(ima_poruku(u, "Simulacija zaustavljena"))
        u.start_ciklusa()                                 # zaustavljena: odbija uz poruku
        self.assertIsNone(u.zadatak)
        sim.startSimulation()
        vrti(u, sim, 3)
        pokreni_ciklus(u, sim)
        self.assertTrue(ima_poruku(u, "preneseno 3/3"))

    def test_pauza(self):
        u, sim = napravi()
        u.postavi_nacin(AUTO)
        u.start_ciklusa()
        vrti(u, sim, 50)
        sim.pauseSimulation()
        vrti(u, sim, 400)                                  # dulje od 10 s stvarnog čekanja: bez timeouta
        self.assertIsNotNone(u.zadatak)
        sim.startSimulation()
        do_kraja(u, sim)
        self.assertTrue(ima_poruku(u, "preneseno 3/3"))

    def test_start_samo_bez_vakuuma(self):
        u, sim = napravi()
        u.vakuum_ukljuci()
        vrti(u, sim, 2)
        u.postavi_nacin(AUTO)
        u.start_ciklusa()
        self.assertIsNone(u.zadatak)
        self.assertTrue(ima_poruku(u, "isključenim vakuumom"))

    def test_start_bez_tima(self):
        u, sim = napravi(tim=None)
        u.postavi_nacin(AUTO)
        u.start_ciklusa()
        self.assertIsNone(u.zadatak)
        self.assertTrue(ima_poruku(u, "odaberi tim"))

    def test_ciklus_iz_poze_koja_nije_home(self):
        u, sim = napravi()
        for _ in range(4):
            u.rucni_pomak("Z", -50)                        # 200 mm niže
        u.rucni_pomak("X", 30)
        vrti(u, sim, 60)
        pokreni_ciklus(u, sim)
        self.assertTrue(ima_poruku(u, "preneseno 3/3"))
        self.provjeri_pravilo_vodoravno(sim.ciljevi[5:])


class TestRucni(unittest.TestCase):
    def test_pomak_10mm_od_zadane_poze(self):
        """Mjerilo 5: korak 10 mm pomakne TCP za 10 ± 1 mm; korak se računa od zadane poze."""
        u, sim = napravi()
        for os, i in (("X", 0), ("Y", 1), ("Z", 2)):
            prije_cilj, prije_tcp = list(sim.cilj), list(sim.pol)
            u.rucni_pomak(os, 10)
            vrti(u, sim, 20)
            self.assertAlmostEqual(sim.cilj[i] - prije_cilj[i], 0.010, places=9)
            self.assertAlmostEqual(udaljenost(sim.pol, prije_tcp), 0.010, delta=0.001)

    def test_vise_brzih_pritisaka_bez_spustanja(self):
        u, sim = napravi()
        z0 = sim.cilj[2]
        for _ in range(3):
            u.rucni_pomak("X", 10)                         # bez čekanja između pritisaka
        self.assertAlmostEqual(sim.cilj[0] - HOME[0], 0.030, places=9)
        for _ in range(20):
            u.rucni_pomak("Y", 1)
            vrti(u, sim, 2)
        self.assertAlmostEqual(sim.cilj[2], z0, places=9)   # nema puzanja prema dolje zbog progiba

    def test_pomak_duz_osi_usera(self):
        """Mjerilo 9: korak 10 mm duž osi /User pomakne TCP za 10 ± 1 mm duž te osi."""
        u, sim = napravi()
        u.sustav_rucno = "user"
        veza = u.veza
        for os, i in (("X", 0), ("Y", 1), ("Z", 2)):
            prije = veza.vrh_u_useru()
            u.rucni_pomak(os, 10)
            vrti(u, sim, 20)
            poslije = veza.vrh_u_useru()
            self.assertAlmostEqual(poslije[i] - prije[i], 0.010, delta=0.001)
            for j in range(3):
                if j != i:
                    self.assertAlmostEqual(poslije[j] - prije[j], 0.0, delta=0.001)

    def test_zakret_5(self):
        """Mjerila 5 i 10: zakret 5° (funkcije scene i vlastiti račun), razlika < 0,1°."""
        for racun in ("scena", "vlastiti"):
            u, sim = napravi()
            u.racun_zakreta = racun
            for os in "XYZ":
                prije = list(sim.cilj)
                u.rucni_zakret(os, 5)
                vrti(u, sim, 3)
                self.assertAlmostEqual(math.degrees(kut_izmedu_orijentacija(prije[3:6], sim.cilj[3:6])), 5.0, delta=0.5)
                self.assertLessEqual(udaljenost(prije, sim.cilj), 1e-9)
                razlika = float(tekstovi(u)[-1].split("razlika vlastiti↔scena ")[1].rstrip("°"))
                self.assertLess(razlika, 0.1)

    def test_home_iz_niske_poze(self):
        """HOME iz pretinca: okomito gore na visinu prilaza, vodoravno iznad HOME, okomito u HOME.
        Pos8 je 512 mm od osi baze: okomito gore na visinu HOME tamo je izvan dosega."""
        for pos in (3, 8):
            u, sim = napravi()
            u.iznad("Buffer1", pos)
            do_kraja(u, sim)
            u.dolje("Buffer1", pos)
            do_kraja(u, sim)
            n = len(sim.ciljevi)
            u.home()
            do_kraja(u, sim)
            gore, vodoravno, home = sim.ciljevi[n:n + 3]
            self.assertEqual(len(sim.ciljevi), n + 3)
            self.assertAlmostEqual(gore[0], PRETINCI[("Buffer1", pos)][0], places=9)   # okomito gore
            self.assertAlmostEqual(gore[2], Z_PRILAZA_HOME, places=9)
            self.assertAlmostEqual(vodoravno[0], HOME[0], places=9)                     # vodoravno iznad HOME
            self.assertAlmostEqual(vodoravno[2], Z_PRILAZA_HOME, places=9)
            self.assertEqual(home, HOME)
            self.assertLessEqual(udaljenost(sim.pol, HOME), 0.002)
            self.assertFalse(ima_poruku(u, "nedostiž"))

    def test_rucno_uzimanje_i_odlaganje(self):
        u, sim = napravi()
        for naredba in (lambda: u.iznad("Buffer1", 2), lambda: u.dolje("Buffer1", 2)):
            naredba()
            do_kraja(u, sim)
        u.vakuum_ukljuci()
        vrti(u, sim, 12)
        self.assertEqual(u.stanje.poklopac, "Workpiece2")
        for naredba in (lambda: u.iznad("Buffer2", 5), lambda: u.dolje("Buffer2", 5)):
            naredba()
            do_kraja(u, sim)
        u.otpusti()
        vrti(u, sim, 15)
        self.assertFalse(sim.ispuh)                        # ispuh se sam isključi nakon 0,5 s
        self.assertEqual(sim.poklopac_u_pretincu("Buffer2", 5)[0], "Workpiece2")

    def test_dolje_samo_iznad_pretinca(self):
        u, sim = napravi()
        n = len(sim.ciljevi)
        u.dolje("Buffer1", 1)
        vrti(u, sim, 2)                                    # zadatak se izvodi u sljedećem očitanju
        self.assertIsNone(u.zadatak)
        self.assertEqual(len(sim.ciljevi), n)
        self.assertTrue(ima_poruku(u, "najprije 'Iznad'"))

    def test_rucne_tipke_iskljucene_u_automatskom(self):
        u, sim = napravi()
        u.postavi_nacin(AUTO)
        n = len(sim.ciljevi)
        u.rucni_pomak("X", 10)
        self.assertEqual(len(sim.ciljevi), n)
        self.assertTrue(ima_poruku(u, "samo u načinu"))


class TestGreske(unittest.TestCase):
    def test_cilj_nedostizan(self):
        u, sim = napravi()
        u.idi_na_pozu([-0.9, 0.0, 0.29, math.pi, 0, 0])
        do_kraja(u, sim)
        self.assertTrue(ima_poruku(u, "Cilj nedostižan"))
        self.assertLessEqual(udaljenost(sim.cilj, sim.pol), 0.002)    # stao: novi cilj = trenutačna poza

    def test_pravilo_odbija_vodoravno_nisko(self):
        u, sim = napravi()
        n = len(sim.ciljevi)
        u.idi_na_pozu([-0.30, 0.12, 0.0, math.pi, 0, 0])   # s HOME (z 292 mm) dijagonalno na z = 0
        do_kraja(u, sim)
        self.assertEqual(len(sim.ciljevi), n)
        self.assertTrue(ima_poruku(u, "Pravilo gibanja"))

    def test_kriva_scena(self):
        u, sim = napravi()
        sim.aktivna_prava_scena = False
        vrti(u, sim, 25)
        self.assertFalse(u.stanje.scena_ok)
        self.assertTrue(ima_poruku(u, "druga scena"))
        sim.aktivna_prava_scena = True
        vrti(u, sim, 25)
        self.assertTrue(u.stanje.scena_ok)
        u.rucni_pomak("Z", 5)
        self.assertAlmostEqual(sim.cilj[2], HOME[2] + 0.005, places=9)

    def test_naredbe_bez_simulacije(self):
        u, sim = napravi()
        sim.stopSimulation()
        vrti(u, sim, 3)
        u.rucni_pomak("X", 10)
        u.home()
        u.stop()
        self.assertIsNone(u.zadatak)
        self.assertTrue(ima_poruku(u, "pritisni Play"))

    def test_nema_veze(self):
        u = Upravljac(Veza("127.0.0.1", 1))               # nitko ne sluša na portu 1
        u.spoji()
        self.assertFalse(u.spojen)
        self.assertTrue(ima_poruku(u, "ne sluša"))
        u.tick()
        u.rucni_pomak("X", 10)
        self.assertTrue(ima_poruku(u, "nisi spojen"))


if __name__ == "__main__":
    unittest.main()
