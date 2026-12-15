"""Veza sa simulatorom CoppeliaSim (ZMQ Remote API, port 23000).

Ovo je JEDINA datoteka koja zove funkcije simulatora. Ostatak aplikacije zove metode
klase Veza, pa se vidi točno koje pozive iz poglavlja 4 projekt koristi.

Napomene iz zadatka:
  * funkcije skripte /UR3/ik_tcp rade samo dok simulacija radi (inače greška 356);
  * signale (customData.*) pisati samo dok simulacija radi;
  * čitanje poza, kutova i signala radi i dok je simulacija zaustavljena.
"""

import socket
import threading

from .greske import KrivaScena, NemaVeze
from .polozaji import ODMAK_ZGLOBOVA_DEG

PUT_SCENE = "Industrijska robotika - projekt.ttt"

# Imena signala na objektu /UR3 (prefiks customData.)
SIG_VAKUUM = "customData.MB22_GripperAirIn"      # vakuum uključi / isključi (pisanje)
SIG_ISPUH = "customData.MB23_GripperAirOut"      # ispuh (pisanje)
SIG_DRZI = "customData.BG22_VacuumOK"            # drži li prihvatnica poklopac (čitanje)
SIG_DODIR = "customData.toolContact"             # dodir prihvatnice/poklopca (čitanje)
SIG_POKLOPAC = "customData.grippedWorkpiece"     # ime poklopca koji se drži (čitanje)
SIG_IK = "customData.ikStatus"                   # "ok" / "out of reach" / "ik off" (čitanje)


class Veza:
    """Omotač oko objekta `sim` iz ZMQ Remote API-ja."""

    def __init__(self, host="localhost", port=23000, sim=None):
        self.host = host
        self.port = port
        self.sim = sim            # može se predati gotov objekt (npr. lažni simulator za testove)
        self.klijent = None
        self.robot = None         # ručka /UR3
        self.ik = None            # ručka skripte /UR3/ik_tcp
        self.baza = None          # ručka /UR3/base
        self.ik_cilj = None       # ručka /UR3/base/ik_target (zadana poza, cilj IK-a)
        self.vrh = None           # ručka /UR3/tip (TCP)
        self.user = None          # ručka /User
        self.zglobovi = []        # ručke /UR3/joint1 ... joint6

    # ------------------------------------------------------------------ spajanje
    def spoji(self, cekanje_s=5.0):
        """Spoji se na CoppeliaSim i provjeri scenu. Baca NemaVeze ili KrivaScena."""
        if self.sim is None:
            self._provjeri_port()
            self.sim = self._napravi_klijenta(cekanje_s)
        self.ucitaj_ruke()

    def _provjeri_port(self):
        try:
            with socket.create_connection((self.host, self.port), timeout=1.0):
                pass
        except OSError:
            raise NemaVeze(f"CoppeliaSim ne sluša na {self.host}:{self.port} — je li pokrenut?")

    def _napravi_klijenta(self, cekanje_s):
        """RemoteAPIClient + require("sim") u pomoćnoj dretvi, da sučelje ne stoji zauvijek
        ako CoppeliaSim ne odgovara (npr. otvoren prozor Registration u verziji Edu)."""
        rezultat = {}

        def posao():
            try:
                from coppeliasim_zmqremoteapi_client import RemoteAPIClient
                klijent = RemoteAPIClient(self.host, self.port)
                rezultat["sim"] = klijent.require("sim")
                rezultat["klijent"] = klijent
            except Exception as e:  # noqa: BLE001 — sve javljamo porukom
                rezultat["greska"] = e

        dretva = threading.Thread(target=posao, daemon=True)
        dretva.start()
        dretva.join(cekanje_s)
        if dretva.is_alive():
            raise NemaVeze("CoppeliaSim ne odgovara — je li otvoren prozor Registration? "
                           "Zatvori ga (Cancel) pa se spoji ponovno.")
        if "greska" in rezultat:
            e = rezultat["greska"]
            if isinstance(e, ModuleNotFoundError):
                raise NemaVeze("Nije instaliran klijent: pip install coppeliasim-zmqremoteapi-client")
            raise NemaVeze(str(e))
        self.klijent = rezultat["klijent"]
        return rezultat["sim"]

    def scena_je_ispravna(self):
        """True ako je u CoppeliaSim-u aktivna kartica s ovom scenom."""
        return self.sim.getObject("/UR3/ik_tcp", {"noError": True}) != -1

    def put_scene(self):
        return self.sim.getStringParam(self.sim.stringparam_scene_path_and_name)

    def ucitaj_ruke(self):
        """Dohvati ručke objekata. Zove se pri spajanju i kad se scena ponovno otvori."""
        if not self.scena_je_ispravna():
            otvorena = f"'{self.put_scene()}'" if self.put_scene() else "nova (nespremljena) scena"
            raise KrivaScena(f"Otvorena je {otvorena}. Otvori scenu '{PUT_SCENE}' "
                             "i klikni njezinu karticu.")
        g = self.sim.getObject
        self.robot = g("/UR3")
        self.ik = g("/UR3/ik_tcp")
        self.baza = g("/UR3/base")
        self.ik_cilj = g("/UR3/base/ik_target")
        self.vrh = g("/UR3/tip")
        self.user = g("/User")
        self.zglobovi = [g(f"/UR3/joint{i}") for i in range(1, 7)]

    # ------------------------------------------------------------------ simulacija
    def play(self):
        self.sim.startSimulation()

    def pauza(self):
        self.sim.pauseSimulation()

    def stop(self):
        self.sim.stopSimulation()

    def stanje_simulacije(self):
        """0 = zaustavljena, 17 = radi, 8 = pauza."""
        return self.sim.getSimulationState()

    def vrijeme(self):
        """Sat simulacije u sekundama — njime se mjere sva čekanja (ne time.sleep)."""
        return self.sim.getSimulationTime()

    # ------------------------------------------------------------------ TCP
    def posalji_cilj(self, p):
        """Pošalji cilj TCP-a [x, y, z, rx, ry, rz] (m, rad) u sustavu /UR3/base.
        Vraća se odmah; robot se tek nakon toga giba."""
        self.sim.callScriptFunction("setTargetUR", self.ik, [float(v) for v in p])

    def tcp(self):
        """Stvarna (izmjerena) poza TCP-a — pod težinom 0,2 ... 1,1 mm niže od zadane."""
        return list(self.sim.callScriptFunction("getTcpUR", self.ik))

    def zadana_poza(self):
        """Zadana poza TCP-a (cilj IK-a, bez progiba) — polazište za ručne korake."""
        poza = self.sim.getObjectPose(self.ik_cilj, self.baza)
        return list(self.sim.callScriptFunction("poseToUr", self.ik, poza))

    def zakreni_scenom(self, p, os, kut):
        """Zakret poze p oko osi `os` (u baznom sustavu) kroz TCP — funkcijama scene."""
        poza = self.sim.callScriptFunction("urToPose", self.ik, [float(v) for v in p])
        poza = self.sim.rotateAroundAxis(poza, list(os), poza[0:3], kut)
        return list(self.sim.callScriptFunction("poseToUr", self.ik, poza))

    def vrh_u_bazi(self):
        """Položaj objekta /UR3/tip u baznom sustavu (m) — radi i kad je simulacija zaustavljena."""
        return list(self.sim.getObjectPosition(self.vrh, self.baza))

    def vrh_u_useru(self):
        """Izmjereni položaj TCP-a u sustavu /User (m) — za mjerilo 8."""
        return list(self.sim.getObjectPosition(self.vrh, self.user))

    def vrh_u_svijetu(self):
        """Izmjereni položaj TCP-a u sustavu svijeta (m) — za mjerilo 8."""
        return list(self.sim.getObjectPosition(self.vrh, self.sim.handle_world))

    # ------------------------------------------------------------------ zglobovi
    def kutovi_ur_deg(self):
        """Kutovi šest zglobova u stupnjevima, dogovor UR: kut UR = kut u sceni - odmak."""
        kutovi = []
        for ruka, odmak in zip(self.zglobovi, ODMAK_ZGLOBOVA_DEG):
            scena_deg = self.sim.getJointPosition(ruka) * 180.0 / 3.141592653589793
            kutovi.append(_u_raspon_180(scena_deg - odmak))
        return kutovi

    # ------------------------------------------------------------------ prihvatnica
    def vakuum(self, ukljuci):
        self.sim.setBoolProperty(self.robot, SIG_VAKUUM, bool(ukljuci))

    def ispuh(self, ukljuci):
        self.sim.setBoolProperty(self.robot, SIG_ISPUH, bool(ukljuci))

    def vakuum_ukljucen(self):
        return self._bool(SIG_VAKUUM)

    def ispuh_ukljucen(self):
        return self._bool(SIG_ISPUH)

    def drzi_poklopac(self):
        """BG22_VacuumOK — True ako vakuumska prihvatnica drži poklopac."""
        return self._bool(SIG_DRZI)

    def dodir(self):
        """toolContact — True ako prihvatnica ili poklopac na njoj nešto dodiruje."""
        return self._bool(SIG_DODIR)

    def ime_poklopca(self):
        return self._tekst(SIG_POKLOPAC)

    def ik_status(self):
        """"ok", "out of reach", "ik off"; prazno dok je simulacija zaustavljena."""
        return self._tekst(SIG_IK)

    def _bool(self, ime):
        try:
            return bool(self.sim.getBoolProperty(self.robot, ime))
        except Exception:  # noqa: BLE001 — signal još ne postoji
            return None

    def _tekst(self, ime):
        try:
            return self.sim.getStringProperty(self.robot, ime) or ""
        except Exception:  # noqa: BLE001
            return ""


def _u_raspon_180(kut_deg):
    """Svedi kut na raspon (-180°, 180°]."""
    kut = (kut_deg + 180.0) % 360.0 - 180.0
    return 180.0 if kut == -180.0 else kut
