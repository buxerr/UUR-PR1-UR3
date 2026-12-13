"""Koordinatni sustavi i orijentacija TCP-a (razina R2) — vlastiti račun, bez funkcija scene.

* vektor rotacije  <->  matrica rotacije (Rodriguesova formula; natrag preko kvaterniona,
  jer je prihvatnica okrenuta prema dolje, tj. kut je blizu 180° gdje je obična formula nestabilna);
* zakret poze oko osi baznog sustava kroz TCP;
* pretvorba položaja: bazni sustav /UR3/base -> svijet -> korisnički sustav /User (poglavlje 3).

Matrice su obične liste 3x3, vektori liste od 3 broja, da nije potreban numpy.
"""

import math

# --------------------------------------------------------------------- osnovne operacije


def mat_puta_mat(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def mat_puta_vek(A, v):
    return [sum(A[i][k] * v[k] for k in range(3)) for i in range(3)]


def transponiraj(A):
    return [[A[j][i] for j in range(3)] for i in range(3)]


def norma(v):
    return math.sqrt(sum(c * c for c in v))


# --------------------------------------------------------------------- vektor rotacije <-> matrica


def os_kut_u_matricu(os, kut):
    """Rodriguesova formula: R = I + sin(t)·K + (1 - cos(t))·K², K = antisimetrična matrica osi."""
    n = norma(os)
    if n < 1e-12:
        return [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    kx, ky, kz = (c / n for c in os)
    s, c = math.sin(kut), math.cos(kut)
    v = 1.0 - c
    return [
        [c + kx * kx * v, kx * ky * v - kz * s, kx * kz * v + ky * s],
        [ky * kx * v + kz * s, c + ky * ky * v, ky * kz * v - kx * s],
        [kz * kx * v - ky * s, kz * ky * v + kx * s, c + kz * kz * v],
    ]


def rotvec_u_matricu(r):
    """Vektor rotacije r = os · kut  ->  matrica rotacije."""
    kut = norma(r)
    return os_kut_u_matricu(r, kut)


def matricu_u_kvaternion(R):
    """Matrica rotacije -> jedinični kvaternion (w, x, y, z), Shepperdova metoda (stabilna i za 180°)."""
    trag = R[0][0] + R[1][1] + R[2][2]
    if trag > 0.0:
        s = math.sqrt(trag + 1.0) * 2.0
        w, x = 0.25 * s, (R[2][1] - R[1][2]) / s
        y, z = (R[0][2] - R[2][0]) / s, (R[1][0] - R[0][1]) / s
    elif R[0][0] > R[1][1] and R[0][0] > R[2][2]:
        s = math.sqrt(1.0 + R[0][0] - R[1][1] - R[2][2]) * 2.0
        w, x = (R[2][1] - R[1][2]) / s, 0.25 * s
        y, z = (R[0][1] + R[1][0]) / s, (R[0][2] + R[2][0]) / s
    elif R[1][1] > R[2][2]:
        s = math.sqrt(1.0 + R[1][1] - R[0][0] - R[2][2]) * 2.0
        w, x = (R[0][2] - R[2][0]) / s, (R[0][1] + R[1][0]) / s
        y, z = 0.25 * s, (R[1][2] + R[2][1]) / s
    else:
        s = math.sqrt(1.0 + R[2][2] - R[0][0] - R[1][1]) * 2.0
        w, x = (R[1][0] - R[0][1]) / s, (R[0][2] + R[2][0]) / s
        y, z = (R[1][2] + R[2][1]) / s, 0.25 * s
    return w, x, y, z


def matricu_u_rotvec(R):
    """Matrica rotacije -> vektor rotacije s kutom u [0, pi]."""
    w, x, y, z = matricu_u_kvaternion(R)
    if w < 0.0:                       # q i -q su ista rotacija; biramo w >= 0 -> kut <= pi
        w, x, y, z = -w, -x, -y, -z
    n = math.sqrt(x * x + y * y + z * z)
    if n < 1e-12:
        return [0.0, 0.0, 0.0]
    kut = 2.0 * math.atan2(n, w)
    return [x / n * kut, y / n * kut, z / n * kut]


def najblizi_rotvec(r, r_ref):
    """Od dva zapisa iste orijentacije (r i r·(1 - 2π/|r|)) vrati onaj bliži r_ref.

    Kod prihvatnice okrenute prema dolje kut je oko 180°, pa su npr. (+3,14; 0; 0) i (-3,14; 0; 0)
    ista orijentacija. Ovime brojevi ne skaču između + i - pri malim zakretima.
    """
    kut = norma(r)
    if kut < 1e-9:
        return list(r)
    drugi = [c * (1.0 - 2.0 * math.pi / kut) for c in r]
    d1 = norma([a - b for a, b in zip(r, r_ref)])
    d2 = norma([a - b for a, b in zip(drugi, r_ref)])
    return list(r) if d1 <= d2 else drugi


def kut_izmedu_orijentacija(r1, r2):
    """Kut (rad) za koji se treba zakrenuti da se iz orijentacije r1 dođe u r2."""
    R = mat_puta_mat(transponiraj(rotvec_u_matricu(r1)), rotvec_u_matricu(r2))
    c = (R[0][0] + R[1][1] + R[2][2] - 1.0) / 2.0
    return math.acos(max(-1.0, min(1.0, c)))


def zakreni_pozu(p, os_baze, kut):
    """Zakret poze p = [x, y, z, rx, ry, rz] za `kut` (rad) oko osi baznog sustava kroz TCP.

    Os je zadana u baznom sustavu (nepomična os), pa se nova matrica dobiva množenjem s lijeve
    strane: R_novo = R(os, kut) · R_staro. Položaj TCP-a se ne mijenja jer os prolazi kroz TCP.
    """
    R_staro = rotvec_u_matricu(p[3:6])
    R_novo = mat_puta_mat(os_kut_u_matricu(os_baze, kut), R_staro)
    r_novo = najblizi_rotvec(matricu_u_rotvec(R_novo), p[3:6])
    return list(p[0:3]) + r_novo


# --------------------------------------------------------------------- bazni sustav -> svijet -> /User
# Poglavlje 3 (u mm):  xw = -199,88 - yb   yw = 150,09 + xb   zw = 216,97 + zb
#                      xu = -229,88 - yb   yu = 530,09 + xb   zu =  26,97 + zb
# Bazni sustav je zakrenut +90° oko z prema svijetu; /User ima iste osi kao svijet.

R_BAZA_U_SVIJET = [[0.0, -1.0, 0.0],
                   [1.0, 0.0, 0.0],
                   [0.0, 0.0, 1.0]]            # Rz(+90°)
T_BAZA_U_SVIJETU = [-0.19988, 0.15009, 0.21697]  # ishodište baze u svijetu (m)
T_BAZA_U_USERU = [-0.22988, 0.53009, 0.02697]    # ishodište baze u sustavu /User (m)


def baza_u_svijet(p_baza):
    """Položaj (m) iz baznog sustava u sustav svijeta: p_w = R · p_b + t."""
    rp = mat_puta_vek(R_BAZA_U_SVIJET, p_baza[0:3])
    return [rp[i] + T_BAZA_U_SVIJETU[i] for i in range(3)]


def baza_u_user(p_baza):
    """Položaj (m) iz baznog sustava u korisnički sustav /User: p_u = R · p_b + t."""
    rp = mat_puta_vek(R_BAZA_U_SVIJET, p_baza[0:3])
    return [rp[i] + T_BAZA_U_USERU[i] for i in range(3)]


def user_smjer_u_bazu(v_user):
    """Smjer (vektor bez pomaka) iz sustava /User u bazni sustav: v_b = Rᵀ · v_u.
    Npr. +x sustava /User je -y baze."""
    return mat_puta_vek(transponiraj(R_BAZA_U_SVIJET), v_user)
