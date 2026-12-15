"""Gibanje do točke.

Pravila iz zadatka (poglavlje 2):
  * gibanje = JEDAN poziv setTargetUR(p) po točki, bez interpolacije i međutočaka;
  * sljedeća točka šalje se tek kad je TCP unutar 2 mm od cilja (provjera svakih ~50 ms);
  * ikStatus = "out of reach" ili cilj nije dosegnut u 10 s -> gibanje stane uz poruku;
  * vodoravno samo na z >= +0,055 m (ispod toga mijenja se samo z, okomito iznad pretinca);
  * vrijeme se mjeri satom simulacije, ne time.sleep().

Kako radi čekanje bez zamrzavanja sučelja
------------------------------------------
Funkcije ovdje su Python GENERATORI: na mjestu gdje treba pričekati napišu `yield`.
Upravljač (upravljac.py) svakih ~50 ms pročita stanje robota u `u.stanje` i pozove `next()`
na zadatku; generator tada nastavi od `yield`, pogleda novo stanje i odluči što dalje.
Tako cijela aplikacija radi u jednoj dretvi (ZMQ klijent nije siguran za više dretvi), a kod
ciklusa se i dalje čita redom, korak po korak. Složeni zadatak sastavlja se s `yield from`.
"""

import math

from .greske import CiljNedostizan, CiljNijeDosegnut, KrsenjePravila, NijeDopusteno, Sudar
from .polozaji import (HOME, TIMEOUT_GIBANJA, TOLERANCIJA, Z_MIN_VODORAVNO, poza_dolje,
                       poza_prilaza, poza_prilaza_home)
from .transformacije import kut_izmedu_orijentacija

# Koliko sata simulacije pričekati prije nego što vjerujemo ikStatus-u za NOVI cilj
# (scena ga izračuna tek u sljedećem koraku simulacije, a jedan korak traje 0,05 s).
CEKANJE_IK_STATUSA = 0.1


def udaljenost(a, b):
    """Udaljenost (m) dviju točaka po x, y, z (orijentacija se ne gleda)."""
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def provjeri_pravilo(prethodni, cilj):
    """Dvije uzastopne točke koje se razlikuju u x ili y moraju obje biti na z >= 0,055 m."""
    if prethodni is None:
        return
    pomak_xy = math.hypot(cilj[0] - prethodni[0], cilj[1] - prethodni[1])
    if pomak_xy > 0.0005 and min(prethodni[2], cilj[2]) < Z_MIN_VODORAVNO - 1e-9:
        raise KrsenjePravila(
            f"vodoravni pomak {pomak_xy * 1000:.1f} mm na z = {min(prethodni[2], cilj[2]) * 1000:.1f} mm "
            f"(dopušteno samo na z ≥ {Z_MIN_VODORAVNO * 1000:.0f} mm) — cilj nije poslan")


def posalji(u, cilj, provjeri=True):
    """Pošalji jednu točku (jedan setTargetUR) i zapamti je kao zadnji cilj."""
    if provjeri:
        provjeri_pravilo(u.zadnji_cilj, cilj)
    u.veza.posalji_cilj(cilj)
    u.zadnji_cilj = list(cilj)


def idi_do(u, cilj, opis, pazi_dodir=False, provjeri=True, upozori_dodir=False):
    """Generator: pošalji cilj i čekaj dok TCP ne bude unutar 2 mm od njega.

    pazi_dodir=True: toolContact = True za vrijeme ovog gibanja je sudar (baca Sudar).
        Zadatak to traži samo u koraku 6 (spuštanje u Buffer2 = pretinac je pun).
    upozori_dodir=True: toolContact = True samo se upiše kao upozorenje, gibanje ide dalje.
        Scena vozi svaki zglob svojim profilom brzine, pa TCP između dviju točaka ne ide po
        pravcu i pri dugim vodoravnim pomacima zna propasti i dotaknuti kutiju.
    """
    posalji(u, cilj, provjeri)
    t0 = u.stanje.vrijeme
    javljeno = False
    while True:
        yield                                   # pričekaj sljedeće očitanje stanja (~50 ms)
        s = u.stanje
        proteklo = s.vrijeme - t0
        if s.tcp is None:                       # skripta trenutačno ne odgovara
            continue
        if pazi_dodir and s.dodir and proteklo > 0.0:
            raise Sudar(f"{opis}: toolContact = True")
        if upozori_dodir and s.dodir and proteklo > 0.0 and not javljeno:
            u.poruka(f"toolContact = True za vrijeme pomaka '{opis}' (z = {s.tcp[2] * 1000:.1f} mm)",
                     "upozorenje")
            javljeno = True
        if udaljenost(s.tcp, cilj) <= TOLERANCIJA:
            return
        if proteklo >= CEKANJE_IK_STATUSA and s.ik_status == "out of reach":
            raise CiljNedostizan(f"{opis}: ikStatus = \"out of reach\"")
        if proteklo > TIMEOUT_GIBANJA:
            ostalo = udaljenost(s.tcp, cilj) * 1000
            raise CiljNijeDosegnut(f"{opis}: nakon {TIMEOUT_GIBANJA:.0f} s TCP je još {ostalo:.1f} mm od cilja")


def cekaj(u, sekunde):
    """Generator: čekaj zadano vrijeme po SATU SIMULACIJE (simulacija radi 3-10x brže od stvarnog)."""
    t0 = u.stanje.vrijeme
    while u.stanje.vrijeme - t0 < sekunde - 1e-9:
        yield


def je_u_home(p):
    return udaljenost(p, HOME) <= TOLERANCIJA and kut_izmedu_orijentacija(p[3:6], HOME[3:6]) < math.radians(0.5)


# ------------------------------------------------------------------------- sigurni putevi


def put_do_home(u):
    """Generator: iz bilo koje poze u HOME, istim putem kojim ciklus završava:
    okomito gore na visinu prilaza (ako je robot niže), vodoravno iznad HOME, okomito u HOME.

    Ne ide okomito gore na visinu HOME odmah: iznad dalekih pretinaca (npr. Buffer1 Pos8,
    512 mm od osi baze) ta je točka izvan dosega robota (ikStatus = "out of reach")."""
    tren = u.veza.zadana_poza()
    u.zadnji_cilj = tren
    if je_u_home(tren):
        return
    z_vod = max(tren[2], poza_prilaza_home()[2])
    if z_vod - tren[2] > 0.0005:
        yield from idi_do(u, [tren[0], tren[1], z_vod] + tren[3:6], "okomito gore na visinu prilaza")
    iznad_home = [HOME[0], HOME[1], z_vod] + HOME[3:6]
    if udaljenost([tren[0], tren[1], z_vod], iznad_home) > 0.0005:
        yield from idi_do(u, iznad_home, "vodoravno iznad HOME", upozori_dodir=True)
    yield from idi_do(u, HOME, "okomito u HOME")


def put_iznad(u, kutija, pos):
    """Generator: do točke prilaza iznad pretinca (ako je robot nisko, najprije okomito gore)."""
    cilj = poza_prilaza(kutija, pos)
    tren = u.veza.zadana_poza()
    u.zadnji_cilj = tren
    if tren[2] < cilj[2] - 0.0005:
        yield from idi_do(u, [tren[0], tren[1], cilj[2]] + tren[3:6], "okomito gore na visinu prilaza")
    yield from idi_do(u, cilj, f"iznad {kutija} Pos{pos}")


def put_dolje(u, kutija, pos):
    """Generator: okomito dolje na visinu uzimanja (Buffer1) ili odlaganja (Buffer2).
    Dopušteno samo kad je robot iznad tog pretinca."""
    prilaz = poza_prilaza(kutija, pos)
    tren = u.veza.zadana_poza()
    u.zadnji_cilj = tren
    if math.hypot(tren[0] - prilaz[0], tren[1] - prilaz[1]) > TOLERANCIJA or tren[2] < Z_MIN_VODORAVNO:
        raise NijeDopusteno(f"robot nije iznad {kutija} Pos{pos} — najprije 'Iznad'")
    if udaljenost(tren, prilaz) > 0.0005:
        yield from idi_do(u, prilaz, f"iznad {kutija} Pos{pos}")
    pazi = kutija == "Buffer2"          # pri odlaganju dodir znači da je pretinac pun
    yield from idi_do(u, poza_dolje(kutija, pos), f"dolje u {kutija} Pos{pos}", pazi_dodir=pazi)
