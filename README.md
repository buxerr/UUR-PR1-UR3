# PR1 · Aplikacija za upravljanje robotom UR3

Uvod u robotiku · RC1 Industrijska robotika · scena `Industrijska robotika - projekt.ttt` ·
CoppeliaSim Edu 4.9 · ZMQ Remote API (port 23000)

Aplikacija s grafičkim sučeljem (Python + tkinter) koja se spaja na robota UR3 u CoppeliaSim-u,
najmanje 4 puta u sekundi prikazuje stanje robota i upravlja njime u **ručnom** načinu (tipke ±X/Y/Z,
±RX/RY/RZ, vakuum, ispuh, HOME, STOP) i **automatskom** načinu (pick and place tri poklopca iz
Buffer1 u Buffer2 redoslijedom tima iz poglavlja 5).

## Pokretanje

1. CoppeliaSim Edu 4.9: otvori `Industrijska robotika - projekt.ttt` (kartica te scene mora biti
   aktivna). Ako se pojavi prozor *Registration*, zatvori ga (Cancel).
2. Instaliraj klijent (jednom):
   ```bash
   pip install -r requirements.txt
   ```
3. Pokreni aplikaciju (spaja se sama; Play se može pritisnuti i u aplikaciji):
   ```bash
   python main.py
   ```
   Zadani tim je naš, **3RP2 T2** (Buffer1 Pos4 → Buffer2 Pos4, Pos1 → Pos2, Pos7 → Pos8;
   `ZADANI_TIM` u `main.py`). Drugi tim: `python main.py --tim "3RP1 T1"` ili odabir u sučelju.
   Svi timovi i njihovi redoslijedi nalaze se u `ur3app/polozaji.py`.

Bez CoppeliaSim-a (samo za isprobavanje sučelja, s grubim lažnim simulatorom):
```bash
python main.py --demo
```

Python 3.9 ili noviji, s tkinterom. Na Windowsu ga ima instalacija s python.org. Na macOS-u s
Homebrewom tkinter treba instalirati posebno (`brew install python-tk@3.12`), a Python s python.org
ga već ima.

## Struktura i podjela po članovima tima

Zadatak traži da tim dijeli aplikaciju na dijelove i da na obrani svaki član objasni svoj dio.
Svaki dio je zasebna datoteka:

| # | Dio | Datoteka | Što radi |
|---|-----|----------|----------|
| 1 | Veza sa simulatorom | `ur3app/veza.py` | Jedina datoteka koja zove `sim.*`: spajanje, provjera scene, Play/Pauza/Stop, `setTargetUR`, `getTcpUR`, zadana poza, signali, kutovi zglobova |
| 2 | Sučelje | `ur3app/sucelje.py`, `main.py` | tkinter prozor, petlja svakih ~50 ms, prikaz stanja, tipke, omogućavanje/onemogućavanje tipki po načinu rada |
| 3 | Ručni način | `ur3app/rucni.py` | Pomak ±X/Y/Z i zakret ±RX/RY/RZ **od zadane poze** (cilj IK-a), duž osi baze ili sustava /User |
| 4 | Gibanje do točke | `ur3app/gibanje.py` | Jedan `setTargetUR` po točki, čekanje dok TCP nije unutar 2 mm, `out of reach`, istek vremena (10 s), pravilo z ≥ 0,055 m, sigurni putevi (HOME, iznad, dolje) |
| 5 | Ciklus | `ur3app/ciklus.py`, `ur3app/polozaji.py` | Koraci 1–8 za svaki poklopac i provjere iz tablice; podaci o pretincima i timovima |
| 6 | Greške i glavna petlja | `ur3app/greske.py`, `ur3app/upravljac.py` | Klase grešaka, "poruka umjesto rušenja", očitanje stanja, Stop usred ciklusa, Stop/Play u CoppeliaSim-u, kriva scena |
| 7 | Koordinatni sustavi (R2) | `ur3app/transformacije.py` | Vektor rotacije ↔ matrica, vlastiti zakret, baza → svijet → /User |
| – | Testovi | `tests/` | Lažni simulator i 32 testa (bez CoppeliaSim-a) |

Za tim od 5 ili 6 članova spojite dijelove, npr. 4 + 5 i/ili 6 + 7.

> Kod je napisan uz pomoć AI alata. Prema uputama, na obrani svaki član mora znati objasniti svoj
> dio, i onaj koji je napisao AI alat. Prije obrane ga zato zajedno prođite.

## Kako radi (ukratko)

* **Jedna dretva.** ZMQ klijent nije siguran za više dretvi, pa sve radi u glavnoj dretvi tkintera.
  Sučelje svakih ~50 ms zove `Upravljac.tick()`: očita stanje (TCP, ikStatus, toolContact,
  BG22_VacuumOK svaki put, a zglobove i ostale signale svaki drugi put) i napravi jedan korak zadatka.
* **Zadaci su generatori.** Gibanje i ciklus napisani su redom, kao običan kod, a na mjestima gdje
  treba čekati stoji `yield` (vidi objašnjenje na vrhu `gibanje.py`). Zato sučelje ne zastaje dok
  robot vozi, a Stop samo odbaci generator i pošalje novi cilj = trenutačna poza TCP-a.
* **Vrijeme po satu simulacije.** Čekanja (0,5 s vakuum, 0,5 s ispuh, 10 s istek) mjere se s
  `sim.getSimulationTime()`, nikad s `time.sleep`. U pauzi sat stoji, pa nema lažnog isteka vremena.
* **Ručni korak od zadane poze.** Izmjerena poza je zbog progiba 0,2–1,1 mm niža, pa bi se robot
  pri svakom koraku spuštao. Zato se korak računa od `poseToUr(getObjectPose(ik_target, base))`.

## Kako pokazati mjerila (poglavlje 6)

| # | Kako pokazati u aplikaciji |
|---|---------------------|
| 1 | Automatski → Start. Na kraju su tri poklopca u pretincima tima (u CoppeliaSim-u izmjeriti npr. `sim.getObjectPosition(/WorkpieceN, /UR3/base)`) |
| 2 | Za vrijeme ciklusa pratiti polje `toolContact`: DA samo pri uzimanju |
| 3 | Ciklus uključuje i isključuje vakuum tek nakon što je TCP unutar 2 mm od cilja (`ciklus.py`, koraci 3 i 7) |
| 4 | `gibanje.posalji` šalje točno jedan `setTargetUR` po točki i odbija vodoravni pomak ispod 55 mm (`KrsenjePravila`) |
| 5 | "Postavi referencu", pa X+ uz korak 10 mm: u "Mjerenje od reference" piše \|Δ\| ≈ 10 mm. RZ+ uz korak 5°: zakret ≈ 5° |
| 6 | Uz "spojeno" piše brzina prikaza u Hz (mora biti ≥ 4) |
| 7 | Start → kraj → Stop i Play u CoppeliaSim-u → Start … tri puta |
| 8 | Okvir "R2": vlastita pretvorba (izračun) ↔ izmjereni položaj `/UR3/tip` u svijetu i u /User, razlika u mm |
| 9 | Osi: "/User", referenca, X+ 10 mm: redak "/User Δ" pokazuje ≈ 10 mm duž te osi |
| 10 | Zakret: "vlastiti račun"; nakon svakog zakreta u poruci piše razlika vlastiti↔scena (mora biti < 0,1°) |
| 11 | *Cilj nedostižan*: "Idi na pozu" s x = −0.9 · *Pretinac prazan*: drugi Start bez Stop-a (izvorni pretinci su prazni) ili "Test, jedan prijenos" iz praznog pretinca · *Ciljni pretinac pun*: "Test, jedan prijenos" u već popunjeni pretinac Buffer2 |
| 12 | Stop usred ciklusa (u aplikaciji i u CoppeliaSim-u), zatim Play: aplikacija javlja poruku i radi dalje |

Esc je prečac za STOP.

## Testovi

```bash
python -m unittest discover -s tests -t .
```

Testovi koriste lažni simulator (`tests/lazni_sim.py`) i provjeravaju logiku: ciklus za svih 8
timova, 21 `setTargetUR` po ciklusu, pravilo z ≥ 0,055 m, vakuum unutar 2 mm, prazan i pun pretinac,
nedostižan cilj, Stop i Pauzu usred ciklusa, tri ciklusa sa Stop → Play, ručni korak 10 mm i zakret
5°, vlastiti račun ↔ funkcije scene, pretvorbe iz poglavlja 3 i sučelje.

**Lažni simulator nije CoppeliaSim**: nema prave kinematike ni fizike. Doseg robota u njemu
izmjeren je u pravoj sceni, ali ostalo je grubo. Zato je aplikacija isprobana i u pravoj sceni (niže).

## Proba u pravoj sceni

CoppeliaSim Edu **4.11** na macOS-u (verzija 4.9 iz zadatka više se ne može preuzeti), scena
`Industrijska robotika - projekt.ttt`, 15. 12. 2026. Mjerenja su rađena skriptama izvan ovog
repozitorija; ciklus je pokretan iz aplikacije (`Upravljac`) i iz pravog sučelja.

| # | Rezultat |
|---|----------|
| 1 | prošlo — središta poklopaca na z = −17,47 mm, x/y najviše 0,4 mm od pretinca |
| 2 | **ne** — kratki dodiri koje izaziva scena (vidi niže) |
| 3 | prošlo — vakuum se uključuje i isključuje najviše 1,7 mm od cilja |
| 4 | prošlo — 21 `setTargetUR` po ciklusu, nijedan vodoravni pomak ispod 55 mm |
| 5 | prošlo — korak 10 mm: 9,997 … 10,006 mm; zakret 5°: 5,000 … 5,005° |
| 6 | prošlo — prikaz 9,4 … 9,9 Hz (jedan ZMQ poziv traje ~1–2 ms) |
| 7 | djelomično — bez sučelja svih 8 timova po dva ciklusa 3/3 i tri ciklusa zaredom sa Stop → Play; kroz sučelje 14 od 20 ciklusa 3/3, a 6 je prekinuto porukom „Ciljni pretinac pun” za prazan pretinac (vidi niže) |
| 8 | prošlo — vlastita pretvorba i izmjereni `/UR3/tip` razlikuju se 0,007 mm (svijet i /User) |
| 9 | prošlo — korak 10 mm duž osi /User: 9,997 … 10,007 mm |
| 10 | prošlo — vlastiti račun: 5,000 … 5,005°, razlika prema funkcijama scene 0,0000° |
| 11 | prošlo — poruke za nedostižan cilj, prazan pretinac i pun ciljni pretinac (B2 Pos4); ali u pokusu je 1 od 8 punih pretinaca prošao bez ijednog dodira (vidi niže) |
| 12 | prošlo — Stop u aplikaciji, Stop u CoppeliaSim-u usred ciklusa, pa Play i novi ciklus 3/3 |

**Mjerilo 2 — dodiri koje izaziva scena.** Skripta `/UR3/ik_tcp` izračuna kutove zglobova za cilj,
a motori zglobova (način *position*, profil brzine po zglobu) voze svaki zglob zasebno. Zato TCP
između dviju točaka ne ide po pravcu. S točkama iz zadatka (jedan `setTargetUR` po točki, bez
međutočaka) `toolContact` u pravoj sceni kratko postane True i izvan uzimanja:

* pri otpuštanju (korak 7), gotovo kod svakog poklopca, jedan korak simulacije: poklopac se odvaja
  od prihvatnice u koju je zbog progiba malo utisnut;
* pri spuštanju u prazan pretinac Buffer2 (korak 6): TCP pri okomitom spuštanju bočno odluta
  5–14 mm, pa poklopac okrzne rub pretinca (z ≈ 25 mm) ili, kad robot prebaci cilj, dno pretinca;
* pri dugim vodoravnim pomacima (korak 1 ili 5) kod nekih timova TCP propadne i do z = −46 mm
  i dotakne kutiju ili poklopac. Primjer: tim 3RP1 T1, iznad HOME → iznad Buffer1 Pos8.

Čekanje da se robot smiri prije sljedeće točke ne mijenja ništa (izmjereno). Aplikacija bez
međutočaka ili promjene scene to ne može izbjeći, a zadatak oboje zabranjuje.

**Posljedica za korak 6 (mjerila 7 i 11).** Aplikacija radi točno po tablici: `toolContact` na
putu dolje znači da je pretinac pun. Zbog gornjih dodira scena to javlja i za prazan pretinac:
kroz sučelje je 6 od 20 ciklusa prekinuto porukom „Ciljni pretinac pun”, iako je pretinac bio
prazan (ovisi o tome u kojem trenutku aplikacija pročita `toolContact`). Isprobana su i dva
druga pravila, ali nijedno nije pouzdano:

* dodir mora trajati ≥ 0,3 s: pravi pun pretinac se više ne prepozna, jer poklopac na
  prihvatnici prođe kroz onaj u pretincu i TCP stigne do visine odlaganja prije isteka 0,3 s;
* dodir 0,3 s nakon dolaska na visinu odlaganja: griješi u 4 od 32 spuštanja (dva prazna
  pretinca s dodirom, dva puna bez dodira).

**Naš tim, 3RP2 T2:** sva mjerila osim mjerila 2 prolaze. Kroz sučelje je 9 od 10 ciklusa 3/3
(prikaz 8,9 … 9,6 Hz), a jedan je prekinut lažnim „Ciljni pretinac pun” na Buffer2 Pos8 (3. poklopac).
Dodiri izvan uzimanja kod nas su uglavnom samo pri otpuštanju (korak 7), a u jednom od četiri
ciklusa nije ih bilo uopće.

Kad CoppeliaSim radi u stvarnom vremenu (gumb sa satom u alatnoj traci; scena ga ima isključenog,
pa na brzom računalu simulacija ide 7–17 puta brže), aplikacija `toolContact` očita češće po sekundi
simulacije. Pri snimanju videa (16. 12. 2026.) lažni „Ciljni pretinac pun” na Buffer2 Pos8 dogodio
se u 4 od 6 pokušaja.

Ako se na snimci dogodi lažni „Ciljni pretinac pun”: Stop i Play u CoppeliaSim-u, pa Start.
Preporuka: pokazati ovo nastavniku i pitati kako da se mjerila 2, 7 i 11 provjeravaju u ovoj
sceni (i isprobati u verziji 4.9, koju zadatak navodi).

**Prozor *Registration*** (CoppeliaSim Edu) može se otvoriti i usred rada. Dok je otvoren,
CoppeliaSim ne odgovara, pa aplikacija stoji (zadatak, „Ako aplikacija ne radi”). Zatvoriti ga (Cancel).

## Odstupanja i dodaci (preporuka: potvrditi s nastavnikom)

* Ako robot pri Startu nije u HOME (npr. nakon ručnog vođenja), aplikacija ga najprije vrati u
  HOME: okomito gore na visinu prilaza, vodoravno iznad HOME, okomito u HOME (istim putem i tipka
  HOME). Zadatak pretpostavlja početak iz HOME.
* `toolContact` zaustavlja ciklus samo u koraku 6 (pretinac je pun), kako piše u tablici koraka.
  Dodir za vrijeme drugih pomaka (korak 1, korak 5, dolazak i povratak iznad HOME) aplikacija
  samo upiše kao upozorenje (vidi „Proba u pravoj sceni”).
* Pravilo "vodoravno samo na z ≥ 0,055 m" vrijedi i za "Idi na pozu" i za tipke Iznad/Dolje.
  Tipke ±X/Y/Z ga ne provjeravaju jer ručno vođenje mora moći i nisko.
* Dodaci koji nisu traženi: "Test, jedan prijenos" (za izazivanje grešaka iz mjerila 11), "Mjerenje
  od reference" i lažni simulator (`--demo`).

## Video materijali i prezentacija

| Datoteka | Sadržaj |
|----------|---------|
| `video/rucni_nacin.mp4` (2:24) | Play; pomaci ±X/Y/Z (10, 5 i 1 mm) i zakreti ±RX/RY/RZ 5° uz „Mjerenje od reference”; osi /User; vlastiti račun zakreta; HOME; ručno uzimanje poklopca iz Buffer1 Pos4 i odlaganje u Buffer2 Pos4 (vakuum, otpusti, ispuh); STOP usred pomaka prema Buffer1 Pos1 (robot stane između kutija, „STOP — zadatak prekinut”), pa HOME |
| `video/automatski_ciklus.mp4` (0:25) | Play, automatski način, Start: tim 3RP2 T2, tri poklopca, „Ciklus završen: preneseno 3/3 poklopca” |
| `prezentacija/PR1_UR3_prezentacija.pptx` | 13 slajdova za obranu (zadatak, arhitektura, podjela rada, ručni i automatski način, R2, greške, rezultati, otvoreno pitanje), s bilješkama za govornika |

Kako su videi snimljeni (16. 12. 2026., macOS, CoppeliaSim Edu 4.11, scena iz zadatka):

* snimljen je dio ekrana s pravom aplikacijom i scenom (ffmpeg), 1920 × 1070, bez zvuka;
* za vrijeme snimanja CoppeliaSim je bio u stvarnom vremenu, inače robot na ovom računalu vozi
  7–17 puta brže od stvarnog vremena i gibanje se na snimci ne vidi; pogled kamere bio je
  pomaknut udesno (kao povlačenjem mišem), da prozor aplikacije ne prekriva robota; nakon
  snimanja oboje je vraćeno, a scena nije spremljena;
* tipke u aplikaciji pritiskala je skripta (izvan repozitorija) njihovom vlastitom naredbom, istom
  kao klik mišem, a pokazivač miša pomicala je na svaki gumb; slova u prozoru aplikacije bila su
  samo za snimku sitnija, da prozor stane uz scenu;
* pomak iznad Buffer1 Pos1 i u stvarnom vremenu traje samo oko 0,3 s, pa je skripta STOP
  pritisnula oko 0,15 s nakon klika na „Iznad”;
* automatski ciklus uspio je u trećem pokušaju; prva dva prekinuta su lažnim „Ciljni pretinac pun”
  na Buffer2 Pos8 (vidi „Proba u pravoj sceni”).

Ako nastavnik traži snimku na kojoj tipke pritišće član tima, snimite ručni način ponovno
(na Macu Cmd+Shift+5, na Windowsima Win+Alt+R).

## Što se predaje (poglavlje 7)

* izvorni kôd (ova mapa, bez `__pycache__`);
* video: snimka ručnog načina i snimka jednog automatskog ciklusa, na kojima se vide sučelje i
  scena — `video/rucni_nacin.mp4` i `video/automatski_ciklus.mp4`.
