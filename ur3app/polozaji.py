"""Podaci iz projektnog zadatka (poglavlja 3 i 5) i dogovorene granice.

SVE POZE SU U BAZNOM SUSTAVU ROBOTA /UR3/base:
    poza p = [x, y, z, rx, ry, rz]   (položaj u metrima, vektor rotacije u radijanima)
"""

# --- HOME (poglavlje 3): TCP 292 mm iznad baze, iznad Buffer2 Pos2 -------------------
HOME = [-0.22720, -0.12045, 0.29241, 3.13591, 0.05470, 0.01595]

# HOME je iznad Buffer2 Pos2, pa je "visina prilaza iznad HOME" z prilaza tog pretinca.
Z_PRILAZA_HOME = 0.05918

# --- 16 pretinaca (poglavlje 3, tablica) --------------------------------------------
# kljuc: (kutija, pos)  ->  (x, y, z, z_prilaza, rx, ry, rz)
# Buffer1: z je visina UZIMANJA, Buffer2: z je visina ODLAGANJA.
PRETINCI = {
    ("Buffer1", 1): (-0.21818, 0.12159, -0.01285, 0.05715, -3.14133, 0.01758, -0.01539),
    ("Buffer1", 2): (-0.21736, 0.24342, -0.01302, 0.05698, -3.13737, 0.01155, -0.01542),
    ("Buffer1", 3): (-0.29593, 0.12176, -0.01266, 0.05734, -3.13977, 0.01216, -0.01530),
    ("Buffer1", 4): (-0.29512, 0.24365, -0.01285, 0.05715, -3.13718, 0.00815, -0.01537),
    ("Buffer1", 5): (-0.37368, 0.12193, -0.01246, 0.05754, -3.13820, 0.00675, -0.01522),
    ("Buffer1", 6): (-0.37287, 0.24388, -0.01267, 0.05733, -3.13699, 0.00475, -0.01533),
    ("Buffer1", 7): (-0.45143, 0.12209, -0.01226, 0.05774, -3.13663, 0.00135, -0.01513),
    ("Buffer1", 8): (-0.45062, 0.24411, -0.01249, 0.05751, -3.13679, 0.00136, -0.01529),
    ("Buffer2", 1): (-0.22016, -0.24121, -0.01082, 0.05918, 3.12430, -0.00276, 0.01522),
    ("Buffer2", 2): (-0.21957, -0.11925, -0.01082, 0.05918, 3.13608, -0.00270, 0.01525),
    ("Buffer2", 3): (-0.29772, -0.24086, -0.01074, 0.05926, 3.12501, -0.00270, 0.01519),
    ("Buffer2", 4): (-0.29712, -0.11907, -0.01083, 0.05917, 3.13643, -0.00665, 0.01530),
    ("Buffer2", 5): (-0.37528, -0.24051, -0.01065, 0.05935, 3.12572, -0.00264, 0.01517),
    ("Buffer2", 6): (-0.37467, -0.11889, -0.01085, 0.05915, 3.13678, -0.01060, 0.01536),
    ("Buffer2", 7): (-0.45284, -0.24016, -0.01056, 0.05944, 3.12643, -0.00257, 0.01515),
    ("Buffer2", 8): (-0.45222, -0.11870, -0.01086, 0.05914, 3.13712, -0.01456, 0.01541),
}

# --- Redoslijed po timovima (poglavlje 5) ---------------------------------------------
# kljuc: "grupa tim"  ->  [(Buffer1 Pos, Buffer2 Pos) za 1., 2. i 3. poklopac]
TIMOVI = {
    "3RP1 T1": [(8, 4), (6, 7), (5, 1)],
    "3RP1 T2": [(5, 8), (8, 3), (6, 1)],
    "3RP1 T3": [(5, 3), (8, 6), (1, 8)],
    "3RP2 T1": [(1, 6), (5, 3), (4, 5)],
    "3RP2 T2": [(4, 4), (1, 2), (7, 8)],
    "3RP2 T3": [(1, 7), (2, 1), (3, 6)],
    "3OP1 T1": [(1, 6), (2, 2), (5, 7)],
    "3OP1 T2": [(5, 8), (1, 7), (4, 5)],
}

# --- Granice i vremena (poglavlje 2) --------------------------------------------------
TOLERANCIJA = 0.002        # m  — TCP mora biti unutar 2 mm od cilja
TIMEOUT_GIBANJA = 10.0     # s  (sat simulacije) — inače "cilj nije dosegnut"
Z_MIN_VODORAVNO = 0.055    # m  — vodoravno gibanje samo na z >= +0,055 m
VRIJEME_VAKUUMA = 0.5      # s  — čekanje nakon uključivanja vakuuma
VRIJEME_ISPUHA = 0.5       # s  — trajanje ispuha pri otpuštanju
PERIOD_PROVJERE_MS = 50    # ms — koliko često aplikacija provjerava stanje (spec: npr. 50 ms)

# Kut UR = kut u sceni - odmak (poglavlje 4), za zglobove 1 ... 6, u stupnjevima
ODMAK_ZGLOBOVA_DEG = (180.0, 90.0, 90.0, 90.0, -90.0, 90.0)

# Stanja simulacije (sim.getSimulationState)
SIM_ZAUSTAVLJENA = 0
SIM_PAUZA = 8
SIM_RADI = 17


def poza_dolje(kutija, pos):
    """Poza uzimanja (Buffer1) ili odlaganja (Buffer2) za zadani pretinac."""
    x, y, z, _zp, rx, ry, rz = PRETINCI[(kutija, pos)]
    return [x, y, z, rx, ry, rz]


def poza_prilaza(kutija, pos):
    """Točka prilaza: isti x, y i orijentacija, z = z prilaza (70 mm iznad)."""
    x, y, _z, zp, rx, ry, rz = PRETINCI[(kutija, pos)]
    return [x, y, zp, rx, ry, rz]


def poza_prilaza_home():
    """Točka na visini prilaza okomito ispod HOME (orijentacija kao u HOME)."""
    return [HOME[0], HOME[1], Z_PRILAZA_HOME] + HOME[3:]
