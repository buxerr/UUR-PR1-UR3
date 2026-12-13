"""Dimni test sučelja: izgradi prozor s lažnim simulatorom, vrti petlju i klikne nekoliko tipki.
Preskače se ako Python nema tkinter ili nema zaslona."""

import time
import unittest

from tests.lazni_sim import LazniSim
from ur3app.upravljac import AUTO, Upravljac
from ur3app.veza import Veza

try:
    import tkinter as tk
    from ur3app.sucelje import Sucelje
except ImportError:      # pragma: no cover
    tk = None


@unittest.skipIf(tk is None, "nema tkintera")
class TestSucelje(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as e:      # pragma: no cover — nema zaslona
            self.skipTest(f"nema zaslona: {e}")
        self.root.withdraw()
        self.sim = LazniSim(brzina=8.0)
        self.u = Upravljac(Veza(sim=self.sim), tim="3OP1 T2")
        self.gui = Sucelje(self.root, self.u, automatski_spoji=False)

    def tearDown(self):
        self.root.destroy()

    def vrti(self, sekunde):
        kraj = time.perf_counter() + sekunde
        while time.perf_counter() < kraj:
            self.root.update()
            time.sleep(0.005)

    def test_prikaz_i_tipke(self):
        self.gui._spoji()
        self.u.play()
        self.vrti(1.2)
        v = self.gui.v
        self.assertNotEqual(v["tcp0"].get().strip(), "—")
        self.assertIn("radi", v["sim"].get())
        self.assertNotEqual(v["j0"].get().strip(), "—")
        self.assertGreaterEqual(self.gui._hz, 4.0, "prikaz se mora osvježavati barem 4 puta u sekundi")
        # ručni pomak preko sučelja
        z0 = self.sim.cilj[2]
        self.gui.korak_mm.set("5")
        self.u.rucni_pomak("Z", float(self.gui.korak_mm.get()))
        self.assertAlmostEqual(self.sim.cilj[2] - z0, 0.005, places=9)
        # automatski način: ručne tipke onemogućene, ciklus ide
        self.gui.nacin_var.set(AUTO)
        self.gui._promijeni_nacin()
        self.vrti(0.2)
        self.assertTrue(self.gui.btn_home.instate(["disabled"]))
        self.u.start_ciklusa()
        self.vrti(1.0)
        self.assertIn("poklopac", self.gui.v["korak"].get())
        self.assertFalse(self.gui.btn_start.instate(["!disabled"]))
        self.u.stop_ciklusa()
        self.vrti(0.2)
        self.assertIn("STOP", self.gui.v["status"].get())


if __name__ == "__main__":
    unittest.main()
