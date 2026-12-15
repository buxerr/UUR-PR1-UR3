"""Lažni simulator: grubo oponaša scenu 'Industrijska robotika - projekt.ttt' preko istih poziva
kao objekt `sim` iz ZMQ Remote API-ja. Služi SAMO za testove i za `python main.py --demo`.

Nije zamjena za CoppeliaSim: nema prave kinematike ni fizike. Robot se giba ravno prema cilju
(najviše 15 mm po koraku od 0,05 s), poklopac se prihvati ako je prihvatnica 0-2 mm iznad njega,
a pri otpuštanju padne u pretinac ispod. Orijentacija se računa kvaternionima (neovisno o
transformacije.py), pa testovi mogu usporediti vlastiti račun zakreta s "funkcijama scene".
"""

import math
import time

from ur3app.polozaji import HOME, ODMAK_ZGLOBOVA_DEG, PRETINCI

KORAK = 0.05                 # s — jedan korak simulacije
BRZINA_TCP = 0.30            # m/s
DEBLJINA_POKLOPCA = 0.009    # m
DNO_PRETINCA = -0.022        # m (bazni sustav)
# Doseg s prihvatnicom prema dolje, izmjeren u pravoj sceni (najviši dostižni z iznad pretinca:
# 367 mm iznad HOME, 284 mm iznad Pos5, samo ~121 mm iznad Pos8 na 512 mm od osi baze):
# dostižno ako je sqrt(r² + (z + DOSEG_Z0)²) <= DOSEG, r = udaljenost od osi baze u ravnini xy.
DOSEG = 0.58                 # m
DOSEG_Z0 = 0.1575            # m

RUKE = {"/UR3": 1, "/UR3/ik_tcp": 2, "/UR3/base": 3, "/UR3/base/ik_target": 4, "/UR3/tip": 5,
        "/User": 6, **{f"/UR3/joint{i}": 10 + i for i in range(1, 7)},
        **{f"/Workpiece{i}": 20 + i for i in range(1, 9)}}
HOME_UR_DEG = (1.74, -97.31, 64.19, -56.30, -89.70, 44.74)


# ---------------------------------------------------------------- kvaternioni (w, x, y, z)
def q_iz_rotvec(r):
    kut = math.sqrt(sum(c * c for c in r))
    if kut < 1e-12:
        return (1.0, 0.0, 0.0, 0.0)
    s = math.sin(kut / 2) / kut
    return (math.cos(kut / 2), r[0] * s, r[1] * s, r[2] * s)


def rotvec_iz_q(q):
    w, x, y, z = q
    if w < 0:
        w, x, y, z = -w, -x, -y, -z
    n = math.sqrt(x * x + y * y + z * z)
    if n < 1e-12:
        return [0.0, 0.0, 0.0]
    kut = 2 * math.atan2(n, w)
    return [x / n * kut, y / n * kut, z / n * kut]


def q_puta(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw)


def q_okreni_vektor(q, v):
    w, x, y, z = q
    r = q_puta(q_puta(q, (0.0, *v)), (w, -x, -y, -z))
    return [r[1], r[2], r[3]]


def ur_u_pozu(p):
    """[x, y, z, rx, ry, rz] -> CoppeliaSim poza [x, y, z, qx, qy, qz, qw]."""
    w, x, y, z = q_iz_rotvec(p[3:6])
    return [p[0], p[1], p[2], x, y, z, w]


def poza_u_ur(poza):
    return list(poza[0:3]) + rotvec_iz_q((poza[6], poza[3], poza[4], poza[5]))


class LazniSim:
    stringparam_scene_path_and_name = 74
    handle_world = -1

    def __init__(self, brzina=None):
        """brzina=None: vrijeme ide samo pozivom korak() (testovi);
        brzina=5.0: simulacija sama ide 5x brže od stvarnog vremena (demo)."""
        self.brzina = brzina
        self._zadnji_sat = time.perf_counter()
        self.stanje = 0
        self.t = 0.0
        self.aktivna_prava_scena = True
        self.ciljevi = []            # povijest setTargetUR (za provjere u testovima)
        self.dogadaji = []           # (vrijeme, signal, vrijednost, udaljenost TCP-cilj u m)
        self.dodiri = []             # (vrijeme, drži li poklopac, x, y, z)
        self._reset()

    # ------------------------------------------------------------ unutarnje stanje
    def _reset(self):
        self.cilj = list(HOME)               # zadnji poslani cilj (ik_target)
        self.ik_cilj = list(HOME)            # zadnji DOSTIŽNI cilj
        self.pol = list(HOME[0:3])           # stvarni položaj TCP-a
        self.ori = list(HOME[3:6])
        self.ik = "ok"
        self.vakuum = False
        self.ispuh = False
        self.drzi = None
        self.dodir = False
        self._prvi_korak = False
        # poklopac -> (x, y, z_gornje_plohe) ili None dok ga prihvatnica drži
        self.poklopci = {f"Workpiece{i}": (PRETINCI[("Buffer1", i)][0], PRETINCI[("Buffer1", i)][1],
                                           PRETINCI[("Buffer1", i)][2]) for i in range(1, 9)}

    def postavi_poklopac(self, ime, kutija, pos):
        """Za testove: stavi poklopac u zadani pretinac (npr. da ciljni pretinac bude pun)."""
        x, y = PRETINCI[(kutija, pos)][0:2]
        self.poklopci[ime] = (x, y, DNO_PRETINCA + DEBLJINA_POKLOPCA)

    def poklopac_u_pretincu(self, kutija, pos):
        x, y = PRETINCI[(kutija, pos)][0:2]
        for ime, p in self.poklopci.items():
            if p is not None and math.hypot(p[0] - x, p[1] - y) < 0.01:
                return ime, p
        return None, None

    def _azuriraj(self):
        if self.brzina is None:
            return
        sad = time.perf_counter()
        koraka = int((sad - self._zadnji_sat) * self.brzina / KORAK)
        if koraka > 0:
            self._zadnji_sat += koraka * KORAK / self.brzina
            for _ in range(min(koraka, 40)):
                self.korak()

    def korak(self):
        """Jedan korak simulacije (0,05 s)."""
        if not (self.stanje & 0x10):
            return
        self.t += KORAK
        self._prvi_korak = True
        # IK: je li cilj dostižan?
        r = math.hypot(self.cilj[0], self.cilj[1])
        if math.hypot(r, self.cilj[2] + DOSEG_Z0) > DOSEG or self.cilj[2] < -0.05:
            self.ik = "out of reach"
        else:
            self.ik = "ok"
            self.ik_cilj = list(self.cilj)
        # gibanje prema cilju (s progibom pod težinom)
        progib = 0.0008 if self.drzi else 0.0003
        meta = [self.ik_cilj[0], self.ik_cilj[1], self.ik_cilj[2] - progib]
        d = [meta[i] - self.pol[i] for i in range(3)]
        dulj = math.sqrt(sum(c * c for c in d))
        maks = BRZINA_TCP * KORAK
        if dulj > maks:
            d = [c * maks / dulj for c in d]
        novi = [self.pol[i] + d[i] for i in range(3)]
        self.ori = list(self.ik_cilj[3:6])
        # prepreke: poklopci ispod prihvatnice (ili ispod poklopca koji drži)
        z_min, uzrok = -1.0, None
        for ime, p in self.poklopci.items():
            if p is None or math.hypot(p[0] - novi[0], p[1] - novi[1]) > 0.03:
                continue
            granica = p[2] + (DEBLJINA_POKLOPCA if self.drzi else 0.0)
            if granica > z_min:
                z_min, uzrok = granica, ime
        if self.drzi:                                # poklopac koji drži ne može kroz dno pretinca
            dno = DNO_PRETINCA + DEBLJINA_POKLOPCA
            if self._iznad_pretinca(novi) and dno > z_min:
                z_min, uzrok = dno, "dno"
        self.dodir = False
        if uzrok is not None and novi[2] <= z_min + 0.0003:
            novi[2] = max(novi[2], z_min)
            self.dodir = True
            self.dodiri.append((self.t, self.drzi is not None, *novi))
        self.pol = novi
        # prihvat i otpuštanje
        if self.vakuum and self.drzi is None:
            for ime, p in self.poklopci.items():
                if p is not None and math.hypot(p[0] - novi[0], p[1] - novi[1]) < 0.005 \
                        and -0.0005 <= novi[2] - p[2] <= 0.002:
                    self.drzi = ime
                    self.poklopci[ime] = None
                    break
        if not self.vakuum and self.drzi is not None:
            ime, self.drzi = self.drzi, None
            if self._iznad_pretinca(novi):
                self.poklopci[ime] = (novi[0], novi[1], DNO_PRETINCA + DEBLJINA_POKLOPCA)
            else:
                self.poklopci[ime] = (novi[0], novi[1], -0.027 + DEBLJINA_POKLOPCA)   # na stolu

    @staticmethod
    def _iznad_pretinca(pol):
        return any(math.hypot(x - pol[0], y - pol[1]) < 0.01 for (x, y, *_r) in PRETINCI.values())

    def _skripta(self):
        self._azuriraj()
        if self.stanje == 0 or not self._prvi_korak:
            raise Exception("356: in sim.callScriptFunction: script is not initialized.")

    # ------------------------------------------------------------ API (podskup poziva iz poglavlja 4)
    def getObject(self, put, opcije=None):
        self._azuriraj()
        if not self.aktivna_prava_scena or put not in RUKE:
            if opcije and opcije.get("noError"):
                return -1
            raise Exception("1189: in sim.getObject: object does not exist.")
        return RUKE[put]

    def getStringParam(self, _param):
        ime = "Industrijska robotika - projekt.ttt" if self.aktivna_prava_scena else "new scene"
        return f"/lazni/{ime}"

    def startSimulation(self):
        if self.stanje in (0, 8):
            if self.stanje == 0:
                self._prvi_korak = False
            self.stanje = 17
            self._zadnji_sat = time.perf_counter()

    def pauseSimulation(self):
        if self.stanje & 0x10:
            self.stanje = 8

    def stopSimulation(self):
        self.stanje = 0
        self.t = 0.0
        self._reset()

    def getSimulationState(self):
        self._azuriraj()
        return self.stanje

    def getSimulationTime(self):
        self._azuriraj()
        return self.t

    def callScriptFunction(self, ime, _skripta, *args):
        self._skripta()
        if ime == "setTargetUR":
            self.cilj = [float(v) for v in args[0]]
            self.ciljevi.append(list(self.cilj))
            return None
        if ime == "getTcpUR":
            return list(self.pol) + list(self.ori)
        if ime == "poseToUr":
            return poza_u_ur(args[0])
        if ime == "urToPose":
            return ur_u_pozu(args[0])
        raise Exception(f"nepoznata funkcija skripte: {ime}")

    def getObjectPose(self, ruka, _rel):
        self._azuriraj()
        if ruka == RUKE["/UR3/base/ik_target"]:
            return ur_u_pozu(self.cilj)
        if ruka == RUKE["/UR3/tip"]:
            return ur_u_pozu(self.pol + self.ori)
        raise Exception("getObjectPose: nije podržano u lažnom simulatoru")

    def getObjectPosition(self, ruka, rel):
        self._azuriraj()
        if ruka == RUKE["/UR3/tip"]:
            xb, yb, zb = self.pol
        elif 21 <= ruka <= 28:
            p = self.poklopci[f"Workpiece{ruka - 20}"]
            xb, yb, zb = (self.pol[0], self.pol[1], self.pol[2] - 0.0045) if p is None else \
                (p[0], p[1], p[2] - DEBLJINA_POKLOPCA / 2)
        else:
            raise Exception("getObjectPosition: nije podržano u lažnom simulatoru")
        if rel == RUKE["/UR3/base"]:
            return [xb, yb, zb]
        if rel == RUKE["/User"]:
            return [-0.22988 - yb, 0.53009 + xb, 0.02697 + zb]
        if rel == self.handle_world:
            return [-0.19988 - yb, 0.15009 + xb, 0.21697 + zb]
        raise Exception("getObjectPosition: nepoznat referentni sustav")

    def getJointPosition(self, ruka):
        j = ruka - 11
        return math.radians(HOME_UR_DEG[j] + ODMAK_ZGLOBOVA_DEG[j])

    def setBoolProperty(self, _ruka, ime, vrijednost):
        self._azuriraj()
        if self.stanje == 0:
            return                                  # Play ne vraća signale, Stop ih briše
        udaljenost = math.sqrt(sum((self.pol[i] - self.cilj[i]) ** 2 for i in range(3)))
        if ime.endswith("MB22_GripperAirIn"):
            self.vakuum = bool(vrijednost)
        elif ime.endswith("MB23_GripperAirOut"):
            self.ispuh = bool(vrijednost)
        self.dogadaji.append((self.t, ime.split(".")[-1], bool(vrijednost), udaljenost))

    def getBoolProperty(self, _ruka, ime):
        self._azuriraj()
        return {"customData.BG22_VacuumOK": self.drzi is not None,
                "customData.toolContact": self.dodir,
                "customData.MB22_GripperAirIn": self.vakuum,
                "customData.MB23_GripperAirOut": self.ispuh}[ime]

    def getStringProperty(self, _ruka, ime):
        self._azuriraj()
        if ime == "customData.grippedWorkpiece":
            return self.drzi or ""
        if ime == "customData.ikStatus":
            return self.ik if self.stanje != 0 else ""
        raise Exception(f"nepoznat signal {ime}")

    def rotateAroundAxis(self, poza, os, tocka, kut):
        n = math.sqrt(sum(c * c for c in os))
        q_os = q_iz_rotvec([c / n * kut for c in os])
        q = (poza[6], poza[3], poza[4], poza[5])
        qn = q_puta(q_os, q)
        rel = [poza[i] - tocka[i] for i in range(3)]
        pol = [tocka[i] + v for i, v in enumerate(q_okreni_vektor(q_os, rel))]
        return pol + [qn[1], qn[2], qn[3], qn[0]]
