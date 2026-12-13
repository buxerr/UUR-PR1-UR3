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
   python main.py --tim "3RP1 T1"
   ```
   Tim se može odabrati i u sučelju. Svi timovi i njihovi redoslijedi nalaze se u `ur3app/polozaji.py`.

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
| – | Testovi | `tests/` | Lažni simulator i 31 test (bez CoppeliaSim-a) |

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

**Lažni simulator nije CoppeliaSim**: nema prave kinematike ni fizike. Prije snimanja videa
aplikaciju obavezno isprobajte u pravoj sceni, posebno:
- brzinu prikaza (Hz) — ovisi o brzini ZMQ poziva;
- prihvat i otpuštanje poklopca;
- je li `toolContact` pri spuštanju u pun pretinac stvarno True.

## Odstupanja i dodaci (preporuka: potvrditi s nastavnikom)

* Ako robot pri Startu nije u HOME (npr. nakon ručnog vođenja), aplikacija ga najprije sigurno
  vrati u HOME (okomito gore, pa vodoravno). Zadatak pretpostavlja početak iz HOME.
* Pravilo "vodoravno samo na z ≥ 0,055 m" vrijedi i za "Idi na pozu" i za tipke Iznad/Dolje.
  Tipke ±X/Y/Z ga ne provjeravaju jer ručno vođenje mora moći i nisko.
* Dodaci koji nisu traženi: "Test, jedan prijenos" (za izazivanje grešaka iz mjerila 11), "Mjerenje
  od reference" i lažni simulator (`--demo`).

## Što se predaje (poglavlje 7)

* izvorni kôd (ova mapa, bez `__pycache__`);
* video: snimka ručnog načina i snimka jednog automatskog ciklusa, na kojima se vide sučelje i scena.
