"""Upravljač: veže vezu sa simulatorom, stanje robota, ručni i automatski način i greške.

Sučelje (sucelje.py) svakih ~50 ms zove `tick()`:
  1. pročita stanje robota u `self.stanje` (prikaz i provjere koriste ovo očitanje);
  2. pokrene jedan korak trenutačnog zadatka (generatora) — vidi gibanje.py;
  3. svaku grešku pretvori u poruku i zaustavi robota ("poruka umjesto rušenja").

Upravljač ne zna ništa o tkinteru, pa se može testirati i bez sučelja (tests/).
"""

import math
import time
from dataclasses import dataclass, field

from . import ciklus, gibanje, rucni
from .greske import (GreskaRobota, KrivaScena, KrsenjePravila, NijeDopusteno,
                     SimulacijaZaustavljena, prevedi_gresku)
from .polozaji import SIM_PAUZA, TIMOVI, VRIJEME_ISPUHA
from .transformacije import kut_izmedu_orijentacija

RUCNI = "ručni"
AUTO = "automatski"


@dataclass
class Stanje:
    """Jedno očitanje stanja robota i simulacije."""
    sim_stanje: int = 0                 # 0 zaustavljena, 17 radi, 8 pauza
    vrijeme: float = 0.0                # sat simulacije (s)
    skripta_ok: bool = False            # odgovaraju li funkcije skripte /UR3/ik_tcp
    scena_ok: bool = False              # je li aktivna prava scena
    tcp: list = None                    # izmjerena poza TCP-a [x, y, z, rx, ry, rz] u /UR3/base
    ik_status: str = ""
    dodir: bool = None                  # toolContact
    drzi: bool = None                   # BG22_VacuumOK
    vakuum: bool = None                 # MB22_GripperAirIn
    ispuh: bool = None                  # MB23_GripperAirOut
    poklopac: str = ""                  # grippedWorkpiece
    zglobovi: list = field(default_factory=lambda: [None] * 6)   # kutovi UR (°)
    vrh_baza: list = None               # /UR3/tip u /UR3/base (m), i kad je simulacija zaustavljena
    vrh_user: list = None               # izmjereno: /UR3/tip u /User (m)
    vrh_svijet: list = None             # izmjereno: /UR3/tip u svijetu (m)

    @property
    def radi(self):
        return bool(self.sim_stanje & 0x10)       # 17 i ostala stanja "advancing"

    @property
    def pauza(self):
        return self.sim_stanje == SIM_PAUZA

    @property
    def opis_simulacije(self):
        if self.radi:
            return "radi"
        if self.pauza:
            return "pauza"
        return "zaustavljena"


class Upravljac:
    def __init__(self, veza, tim=None):
        self.veza = veza
        self.stanje = Stanje()
        self.spojen = False
        self.put_scene = ""             # put otvorene scene (za prikaz)
        self.nacin = RUCNI
        self.tim = tim
        self.sustav_rucno = "baza"      # 'baza' ili 'user' — za ručni pomak i zakret
        self.racun_zakreta = "scena"    # 'scena' ili 'vlastiti'
        self.zadatak = None             # generator koji se upravo izvodi
        self.vrsta_zadatka = None       # RUCNI ili AUTO
        self.korak = "—"                # opis koraka ciklusa za prikaz
        self.zadnji_cilj = None         # zadnja poslana točka (za pravilo z >= 0,055 m)
        self.referenca = None           # poza TCP-a za mjerenje pomaka/zakreta
        self.poruke = []                # [(sat, razina, tekst)]
        self.broj_ocitanja = 0          # koliko je puta pročitano puno stanje (za Hz na zaslonu)
        self._tick_br = 0
        self._provjeri_scenu = True
        self._ispuh_do = None           # sat simulacije kad treba isključiti ispuh (ručni impuls)

    # ================================================================== poruke
    def poruka(self, tekst, razina="info", jednom=False):
        """razina: info, uspjeh, upozorenje, greska. jednom=True: ne ponavljaj istu poruku zaredom."""
        if jednom and self.poruke and self.poruke[-1][2] == tekst:
            return
        self.poruke.append((time.strftime("%H:%M:%S"), razina, tekst))

    # ================================================================== veza
    def spoji(self):
        try:
            self.veza.spoji()
            self.spojen = True
            self.stanje.scena_ok = True
            self._provjeri_scenu = False
            self.put_scene = self.veza.put_scene()
            self.poruka(f"Spojeno na CoppeliaSim ({self.put_scene}).", "uspjeh")
        except GreskaRobota as e:
            self.spojen = isinstance(e, KrivaScena)   # veza postoji, samo je kartica kriva
            self.stanje.scena_ok = False
            self._provjeri_scenu = True
            self.poruka(str(e), "greska")
        except Exception as e:  # noqa: BLE001
            self.poruka(prevedi_gresku(e), "greska")

    # ================================================================== glavna petlja
    def tick(self):
        """Poziva se svakih ~50 ms: očitaj stanje, napravi korak zadatka, javi greške."""
        if not self.spojen:
            return
        self._tick_br += 1
        try:
            if not self._provjera_scene():
                return
            self._citaj_stanje(puno=(self._tick_br % 2 == 0))
        except Exception as e:  # noqa: BLE001 — npr. Stop u CoppeliaSim-u usred poziva
            self.poruka(prevedi_gresku(e), "greska", jednom=True)
            self._provjeri_scenu = True
            return
        self._ispuh_impuls()
        self._napreduj_zadatak()

    def _provjera_scene(self):
        """Je li u CoppeliaSim-u aktivna prava kartica? Provjera svakih 20 očitanja ili nakon greške."""
        if not (self._provjeri_scenu or self._tick_br % 20 == 0):
            return True
        if not self.veza.scena_je_ispravna():
            self.put_scene = self.veza.put_scene()
            if self.stanje.scena_ok:
                self.poruka("Aktivna je druga scena — klikni karticu 'Industrijska robotika - projekt'.",
                            "greska")
                self._prekini_zadatak(None, zaustavi=False)
            self.stanje.scena_ok = False
            self._provjeri_scenu = True
            return False
        if self._provjeri_scenu:
            self.veza.ucitaj_ruke()              # nakon ponovnog otvaranja scene ručke se mijenjaju
            self.put_scene = self.veza.put_scene()
            if not self.stanje.scena_ok:
                self.poruka("Scena 'Industrijska robotika - projekt' je aktivna.", "uspjeh")
        self.stanje.scena_ok = True
        self._provjeri_scenu = False
        return True

    def _citaj_stanje(self, puno):
        s, v = self.stanje, self.veza
        prije_radi = s.radi
        s.sim_stanje = v.stanje_simulacije()
        s.vrijeme = v.vrijeme()
        if prije_radi and not s.radi and not s.pauza:
            self.poruka("Simulacija je zaustavljena (Stop vraća poklopce i robota u HOME).", "upozorenje")
            self._ispuh_do = None
        if not prije_radi and s.radi:
            self.poruka("Simulacija radi.")

        # funkcije skripte rade samo dok simulacija radi (ili je u pauzi)
        if s.radi or s.pauza:
            try:
                s.tcp = v.tcp()
                s.ik_status = v.ik_status()
                s.skripta_ok = True
            except Exception:  # noqa: BLE001 — prvi korak nakon Play još nije prošao
                s.tcp, s.ik_status, s.skripta_ok = None, "", False
        else:
            s.tcp, s.ik_status, s.skripta_ok = None, "", False
        s.dodir = v.dodir()
        s.drzi = v.drzi_poklopac()

        if puno:   # ostatak prikaza čita se svako drugo očitanje (manje poziva, i dalje > 4 Hz)
            s.zglobovi = v.kutovi_ur_deg()
            s.vakuum = v.vakuum_ukljucen()
            s.ispuh = v.ispuh_ukljucen()
            s.poklopac = v.ime_poklopca()
            s.vrh_baza = v.vrh_u_bazi()
            s.vrh_user = v.vrh_u_useru()
            s.vrh_svijet = v.vrh_u_svijetu()
            self.broj_ocitanja += 1

    def _ispuh_impuls(self):
        if self._ispuh_do is not None and self.stanje.radi and self.stanje.vrijeme >= self._ispuh_do:
            self._ispuh_do = None
            self.veza.ispuh(False)

    def _napreduj_zadatak(self):
        if self.zadatak is None:
            return
        s = self.stanje
        if not s.radi and not s.pauza:
            self._prekini_zadatak(SimulacijaZaustavljena(f"{self.opis_zadatka()} prekinut"), zaustavi=False)
            return
        if s.pauza or not s.skripta_ok:
            return                                # čekaj; sat simulacije u pauzi stoji
        try:
            next(self.zadatak)
        except StopIteration:
            self.zadatak = None
            self.vrsta_zadatka = None
        except Exception as e:  # noqa: BLE001 — svaka greška postaje poruka
            self._prekini_zadatak(e)

    def opis_zadatka(self):
        return "ciklus" if self.vrsta_zadatka == AUTO else "zadatak"

    def _pokreni(self, generator, vrsta):
        self.zadatak = generator
        self.vrsta_zadatka = vrsta

    def _prekini_zadatak(self, greska, zaustavi=True):
        """Prekini zadatak; ako je zadano, zaustavi robota (novi cilj = trenutačna poza TCP-a)."""
        if isinstance(greska, (KrsenjePravila, NijeDopusteno)):
            zaustavi = False             # cilj nije ni poslan, robot već stoji na prethodnoj točki
        if greska is not None:
            self.poruka(prevedi_gresku(greska), "greska")
        if self.vrsta_zadatka == AUTO:
            self.korak = "prekinuto"
        self.zadatak = None
        self.vrsta_zadatka = None
        if zaustavi:
            self._zaustavi_robota()

    def _zaustavi_robota(self):
        try:
            if self.stanje.radi:
                tcp = self.veza.tcp()
                self.veza.posalji_cilj(tcp)
                self.zadnji_cilj = tcp
        except Exception as e:  # noqa: BLE001
            self.poruka(prevedi_gresku(e), "greska")

    # ================================================================== provjere za naredbe
    def _izvrsi(self, funkcija, nacin=RUCNI):
        """Izvrši naredbu sa sučelja; svaku grešku pretvori u poruku."""
        try:
            self._provjeri_smije(nacin)
            if nacin == RUCNI and self.vrsta_zadatka == RUCNI:
                self.zadatak = None          # nova ručna naredba zamjenjuje prethodnu (npr. HOME)
                self.vrsta_zadatka = None
            funkcija()
        except GreskaRobota as e:
            self.poruka(str(e), "upozorenje" if isinstance(e, NijeDopusteno) else "greska")
        except Exception as e:  # noqa: BLE001
            self.poruka(prevedi_gresku(e), "greska")

    def _provjeri_smije(self, nacin):
        if not self.spojen:
            raise NijeDopusteno("nisi spojen na CoppeliaSim")
        if not self.stanje.scena_ok:
            raise NijeDopusteno("aktivna je kriva scena")
        if not self.stanje.radi:
            raise NijeDopusteno("simulacija ne radi — pritisni Play")
        if not self.stanje.skripta_ok:
            raise NijeDopusteno("skripta scene još ne odgovara — pričekaj trenutak")
        if nacin is not None and self.nacin != nacin:
            raise NijeDopusteno(f"ova tipka radi samo u načinu '{nacin}'")
        if nacin == RUCNI and self.vrsta_zadatka == AUTO:
            raise NijeDopusteno("ciklus je u tijeku")

    # ================================================================== simulacija
    def play(self):
        self._sim_naredba(self.veza.play)

    def pauza(self):
        self._sim_naredba(self.veza.pauza)

    def stop_simulacije(self):
        self._sim_naredba(self.veza.stop)

    def _sim_naredba(self, f):
        if not self.spojen:
            self.poruka("Nisi spojen na CoppeliaSim.", "upozorenje")
            return
        try:
            f()
        except Exception as e:  # noqa: BLE001
            self.poruka(prevedi_gresku(e), "greska")

    # ================================================================== način rada
    def postavi_nacin(self, nacin):
        if nacin == self.nacin:
            return True
        if self.vrsta_zadatka == AUTO:
            self.poruka("Ciklus je u tijeku — najprije Stop.", "upozorenje")
            return False
        if self.zadatak is not None:
            self._prekini_zadatak(None)
        self.nacin = nacin
        self.poruka(f"Način rada: {nacin}.")
        return True

    def postavi_tim(self, tim):
        if tim not in TIMOVI:
            return
        self.tim = tim
        red = ", ".join(f"B1 Pos{a}→B2 Pos{b}" for a, b in TIMOVI[tim])
        self.poruka(f"Tim {tim}: {red}.")

    # ================================================================== ručni način
    def rucni_pomak(self, os, korak_mm):
        self._izvrsi(lambda: rucni.pomak(self, os, korak_mm / 1000.0, self.sustav_rucno))

    def rucni_zakret(self, os, korak_deg):
        self._izvrsi(lambda: rucni.zakret(self, os, math.radians(korak_deg),
                                          self.sustav_rucno, self.racun_zakreta))

    def vakuum_ukljuci(self):
        self._izvrsi(lambda: (self.veza.vakuum(True), self.poruka("Vakuum uključen.")))

    def vakuum_iskljuci(self):
        self._izvrsi(lambda: (self.veza.vakuum(False), self.poruka("Vakuum isključen.")))

    def ispuh(self):
        """Ispuh 0,5 s (po satu simulacije) — poklopac pada."""
        def f():
            self.veza.ispuh(True)
            self._ispuh_do = self.stanje.vrijeme + VRIJEME_ISPUHA
            self.poruka("Ispuh 0,5 s.")
        self._izvrsi(f)

    def otpusti(self):
        """Vakuum isključiti + ispuh 0,5 s."""
        def f():
            self.veza.vakuum(False)
            self.veza.ispuh(True)
            self._ispuh_do = self.stanje.vrijeme + VRIJEME_ISPUHA
            self.poruka("Otpuštanje: vakuum isključen, ispuh 0,5 s.")
        self._izvrsi(f)

    def home(self):
        self._izvrsi(lambda: (self._pokreni(gibanje.put_do_home(self), RUCNI),
                              self.poruka("HOME: okomito gore, zatim u HOME.")))

    def iznad(self, kutija, pos):
        self._izvrsi(lambda: self._pokreni(gibanje.put_iznad(self, kutija, pos), RUCNI))

    def dolje(self, kutija, pos):
        self._izvrsi(lambda: self._pokreni(gibanje.put_dolje(self, kutija, pos), RUCNI))

    def idi_na_pozu(self, p):
        self._izvrsi(lambda: self._pokreni(rucni.idi_na_pozu(self, p), RUCNI))

    def stop(self):
        """STOP: robot stane odmah — novi cilj je trenutačna poza TCP-a iz getTcpUR."""
        bio = self.opis_zadatka() if self.zadatak is not None else None
        self._prekini_zadatak(None, zaustavi=False)
        try:
            self._provjeri_smije(None)
            self._zaustavi_robota()
            self.poruka(f"STOP{' — ' + bio + ' prekinut' if bio else ''}: robot stoji.", "upozorenje")
        except GreskaRobota as e:
            self.poruka(str(e), "upozorenje")

    # ================================================================== automatski način
    def start_ciklusa(self):
        self._pokreni_ciklus(None)

    def jedan_prijenos(self, iz, na):
        """Test: ciklus sa samo jednim poklopcem (npr. za izazivanje grešaka iz mjerila 11)."""
        self._pokreni_ciklus([(iz, na)])

    def _pokreni_ciklus(self, redoslijed):
        def f():
            if self.zadatak is not None:
                raise NijeDopusteno("ciklus je već u tijeku")
            red = redoslijed
            if red is None:
                if self.tim not in TIMOVI:
                    raise NijeDopusteno("odaberi tim (redoslijed poklopaca iz poglavlja 5)")
                red = TIMOVI[self.tim]
            if self.veza.vakuum_ukljucen() or self.veza.drzi_poklopac():
                raise NijeDopusteno("Start samo s isključenim vakuumom i praznom prihvatnicom")
            self._pokreni(ciklus.ciklus(self, red), AUTO)
            self.korak = "pokrenut"
            self.poruka(f"Start ciklusa ({len(red)} poklopca).")
        self._izvrsi(f, nacin=AUTO)

    def stop_ciklusa(self):
        self.stop()

    # ================================================================== mjerenje
    def postavi_referencu(self):
        if self.stanje.tcp is None:
            self.poruka("Nema poze TCP-a (simulacija ne radi).", "upozorenje")
            return
        self.referenca = list(self.stanje.tcp)
        self.poruka("Referenca za mjerenje postavljena na trenutačnu pozu TCP-a.")

    def mjerenje(self):
        """Pomak (m) i zakret (rad) trenutačne poze TCP-a u odnosu na referencu, ili None."""
        if self.referenca is None or self.stanje.tcp is None:
            return None
        d = [self.stanje.tcp[i] - self.referenca[i] for i in range(3)]
        kut = kut_izmedu_orijentacija(self.referenca[3:6], self.stanje.tcp[3:6])
        return d, kut
