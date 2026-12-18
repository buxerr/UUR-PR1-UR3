# Objašnjenje koda: PR1, aplikacija za upravljanje robotom UR3

Ovo je vodič za obranu. Ide datoteku po datoteku, redom kako se program izvodi i kako dijelovi
ovise jedan o drugome. Brojevi u zagradama (npr. `r. 47–52`) su brojevi redaka u datoteci.
Na kraju su najvažniji pojmovi i pitanja koja nastavnik vjerojatno postavi.

---

## 0. Velika slika (ovo moraš znati napamet)

```
main.py ──► Upravljac (upravljac.py) ◄── Sucelje (sucelje.py, tkinter)
                │
                ├── rucni.py      (tipke ±X/Y/Z, ±RX/RY/RZ, "Idi na pozu")
                ├── gibanje.py    (idi_do: pošalji točku i čekaj 2 mm, sigurni putevi)
                ├── ciklus.py     (automatski pick and place, koraci 1–8)
                ├── transformacije.py (vlastiti račun rotacija i koordinatnih sustava, R2)
                ├── polozaji.py   (podaci iz zadatka: HOME, 16 pretinaca, timovi, granice)
                ├── greske.py     (klase grešaka, "poruka umjesto rušenja")
                └── Veza (veza.py) ──► CoppeliaSim (ZMQ Remote API, port 23000)
```

Tri ključne ideje:

1. **Samo `veza.py` razgovara sa simulatorom.** Sve ostalo zove metode klase `Veza`. Zato se vidi
   točno koje funkcije iz poglavlja 4 koristimo, i zato testovi mogu podmetnuti lažni simulator.
2. **Jedna dretva.** ZMQ klijent nije siguran za više dretvi. Tkinter svakih ~50 ms zove
   `Upravljac.tick()`, koji (a) pročita stanje robota i (b) pomakne trenutačni zadatak za jedan korak.
3. **Zadaci su generatori** (`yield`). Gibanje i ciklus pišu se kao običan kod redom, a gdje treba
   čekati stoji `yield`: funkcija se tu "zamrzne" i vrati kontrolu sučelju; sljedeći `tick()` je
   nastavi. Zato se prozor ne smrzava dok robot vozi, a STOP je jednostavan: odbaci se generator i
   pošalje se novi cilj = trenutačna poza.

Kako izgleda jedan krug (svakih ~50 ms):

```
Sucelje._petlja()  →  Upravljac.tick()  →  _citaj_stanje()  (TCP, ikStatus, toolContact, VacuumOK ...)
                                         →  _napreduj_zadatak() → next(generator) → kod do sljedećeg yield
                   →  Sucelje._osvjezi() (ispis brojeva na ekran)
                   →  root.after(~50 ms, _petlja)   (zakaži sljedeći krug)
```

**Poza** u cijelom projektu je lista `p = [x, y, z, rx, ry, rz]` u baznom sustavu `/UR3/base`:
položaj u metrima, orijentacija kao **vektor rotacije** u radijanima (smjer vektora = os, duljina =
kut). To je format koji koristi UR (Universal Robots).

---

## 1. `main.py`: ulazna točka

| Redci | Što se radi |
|---|---|
| 1–8 | Docstring: kako se pokreće (`python main.py`, `--tim`, `--demo`). |
| 10–11 | `argparse` čita argumente iz naredbenog retka, `sys` za izlaz s porukom. |
| 13–15 | Uvoz popisa timova, upravljača i veze. |
| 17 | `ZADANI_TIM = "3RP2 T2"`: naš tim je zadan ako se ne navede drugi. |
| 21–28 | Argumenti: `--host` (zadano `localhost`), `--port` (23000, port ZMQ Remote API-ja), `--tim` (smije biti samo jedan od ključeva u `TIMOVI`), `--demo` (zastavica bez vrijednosti). `parse_args()` ih pročita. |
| 30–34 | Uvoz `tkinter` u `try`: ako Python nema tkinter (čest slučaj na macOS-u s Homebrewom), program izađe s razumljivom porukom umjesto ružne greške. |
| 35 | Sučelje se uvozi tek sad, jer ono samo uvozi tkinter. |
| 37–41 | Ako je `--demo`: `Veza` dobije **lažni simulator** iz `tests/lazni_sim.py` (ide 5× brže od stvarnog vremena). Inače prava veza na host:port. |
| 43 | Napravi upravljač (mozak aplikacije). |
| 44–46 | Napravi glavni prozor `tk.Tk()`, sučelje u njemu, i `mainloop()`, beskonačnu petlju događaja tkintera (klikovi, `after` pozivi). Program živi u njoj dok se prozor ne zatvori. |
| 49–50 | `if __name__ == "__main__"`: `main()` se zove samo kad se datoteka pokrene, ne kad se uveze. |

---

## 2. `ur3app/polozaji.py`: podaci iz zadatka

Nema logike, samo konstante i tri male funkcije.

| Redci | Što se radi |
|---|---|
| 8 | `HOME`: početna poza iz poglavlja 3. TCP je 292 mm iznad baze, iznad Buffer2 Pos2. `rx ≈ 3,14` znači zakret od ~180° oko x, tj. prihvatnica gleda prema dolje. |
| 11 | `Z_PRILAZA_HOME`: HOME je iznad Buffer2 Pos2, pa je "visina prilaza ispod HOME" z prilaza tog pretinca. |
| 16–33 | `PRETINCI`: rječnik, ključ `("Buffer1", 4)`, vrijednost `(x, y, z, z_prilaza, rx, ry, rz)` iz tablice. Za Buffer1 je `z` visina **uzimanja**, za Buffer2 visina **odlaganja**. `z_prilaza` je 70 mm iznad. Buffer1 ima pozitivan y, Buffer2 negativan (s dvije strane robota). |
| 37–46 | `TIMOVI`: za svaki tim lista od tri para `(Buffer1 Pos, Buffer2 Pos)`. Naš `"3RP2 T2": [(4, 4), (1, 2), (7, 8)]`. |
| 49 | `TOLERANCIJA = 0.002`: TCP mora biti unutar **2 mm** od cilja. |
| 50 | `TIMEOUT_GIBANJA = 10.0`: ako cilj nije dosegnut za 10 s (sata simulacije), greška. |
| 51 | `Z_MIN_VODORAVNO = 0.055`: vodoravno gibanje samo na z ≥ 55 mm. |
| 52–53 | Vakuum se čeka 0,5 s, ispuh traje 0,5 s. |
| 54 | `PERIOD_PROVJERE_MS = 50`: petlja svakih 50 ms. |
| 57 | Odmaci zglobova: kut UR = kut u sceni − odmak (poglavlje 4). Scena ima drugu "nulu" od pravog UR-a. |
| 60–62 | Brojevi stanja simulacije iz `sim.getSimulationState()`: 0 zaustavljena, 8 pauza, 17 radi. |
| 65–68 | `poza_dolje(kutija, pos)`: iz tablice izvadi `[x, y, z, rx, ry, rz]` (zanemari z_prilaza, `_zp`). |
| 71–74 | `poza_prilaza`: isto, ali z = z_prilaza. Isti x, y i orijentacija, pa je spuštanje okomito. |
| 77–79 | `poza_prilaza_home`: točka okomito ispod HOME na visini prilaza. `HOME[3:]` je orijentacija HOME-a. |

---

## 3. `ur3app/greske.py`: greške

Pravilo iz zadatka: **poruka umjesto rušenja**. Svaka očekivana greška ima svoju klasu; upravljač
ih hvata i pokazuje poruku.

| Redci | Što se radi |
|---|---|
| 8–18 | `GreskaRobota(Exception)`: zajednička roditeljska klasa. Atribut klase `naslov` je kratki naziv. `__init__` spremi poruku, `__str__` vrati "Naslov: poruka". Zato `str(e)` daje lijep tekst. |
| 21–76 | Podklase, svaka samo mijenja `naslov`: `NemaVeze`, `KrivaScena`, `SimulacijaZaustavljena`, `CiljNedostizan` (ikStatus = "out of reach"), `CiljNijeDosegnut` (istek 10 s), `PretinacPrazan` (VacuumOK False nakon vakuuma), `PoklopacIzgubljen`, `Sudar` (toolContact gdje ne smije), `KrsenjePravila` (vodoravno ispod 55 mm), `NijeDopusteno` (naredba sad nije dozvoljena). |
| 61 | `CiljniPretinacPun(Sudar)`: **nasljeđuje** `Sudar`, jer pun pretinac i jest sudar pri spuštanju. `except Sudar` hvata i nju. |
| 79–89 | `prevedi_gresku(iznimka)`: pretvara bilo koju iznimku u tekst. Naše greške vrate svoj `str`. Greške iz ZMQ-a prepoznaje po tekstu: `"script is not initialized"` = simulacija stoji (greška 356), `"object does not exist"` = aktivna je druga kartica (greška 1189). Sve ostalo: "Neočekivana greška: Tip: tekst". |

---

## 4. `ur3app/veza.py`: jedina veza sa simulatorom

| Redci | Što se radi |
|---|---|
| 12–13 | `socket` za brzu provjeru porta, `threading` samo za spajanje (vidi niže). |
| 18 | Ime scene koju očekujemo. |
| 21–26 | Imena signala na objektu `/UR3` (prefiks `customData.`): `MB22_GripperAirIn` vakuum, `MB23_GripperAirOut` ispuh (pišemo ih), `BG22_VacuumOK` drži li poklopac, `toolContact` dodir, `grippedWorkpiece` ime poklopca, `ikStatus` ("ok" / "out of reach" / "ik off") (čitamo ih). |
| 32–43 | `__init__`: spremi host, port; `sim` se može predati gotov (lažni simulator). Ručke (handles) su na početku `None`: brojevi koje CoppeliaSim daje objektima. |
| 46–51 | `spoji()`: ako nema `sim`, najprije provjeri port, pa napravi klijenta. Zatim učita ručke. |
| 53–58 | `_provjeri_port`: pokuša otvoriti TCP vezu na port s 1 s čekanja. Ako ne uspije, CoppeliaSim nije pokrenut: `NemaVeze`. Ovo je brzo, za razliku od ZMQ klijenta koji bi čekao dugo. |
| 60–86 | `_napravi_klijenta`: `RemoteAPIClient(host, port)` i `client.require("sim")` daju objekt `sim` preko kojeg zovemo sve funkcije. To se radi u **pomoćnoj dretvi** s `join(5 s)`: ako CoppeliaSim ne odgovara (npr. otvoren prozor *Registration*), sučelje ne bi stalo zauvijek, nego javi poruku. Ovo je jedino mjesto s dretvom, i to samo za spajanje. `daemon=True` znači da dretva ne drži program na životu. `ModuleNotFoundError` znači da paket nije instaliran: poruka s `pip install`. |
| 88–90 | `scena_je_ispravna`: `getObject("/UR3/ik_tcp", {"noError": True})` vraća −1 ako objekta nema, umjesto greške. Ako ga nema, aktivna je kriva kartica. |
| 92–93 | `put_scene`: put i ime otvorene scene (za prikaz). |
| 95–108 | `ucitaj_ruke`: ako je scena kriva, `KrivaScena`. Inače dohvati ručke: `/UR3`, skripta `/UR3/ik_tcp`, `/UR3/base`, `/UR3/base/ik_target` (zadana poza = cilj IK-a), `/UR3/tip` (TCP), `/User`, i šest zglobova. Zove se opet kad se scena ponovno otvori, jer se tada ručke promijene. |
| 111–126 | `play`, `pauza`, `stop` → `sim.startSimulation/pauseSimulation/stopSimulation`. `stanje_simulacije` → `getSimulationState`. `vrijeme` → `getSimulationTime`: **sat simulacije**, njime se mjere sva čekanja. |
| 129–132 | `posalji_cilj(p)`: `callScriptFunction("setTargetUR", skripta, p)`. **Jedan poziv = jedna točka.** Vraća se odmah; robot se tek onda giba (IK u sceni izračuna kutove). |
| 134–136 | `tcp()`: `getTcpUR` = **izmjerena** poza TCP-a. Zbog težine/progiba 0,2–1,1 mm niža od zadane. |
| 138–141 | `zadana_poza()`: poza objekta `ik_target` prema bazi (`getObjectPose` daje `[x,y,z,qx,qy,qz,qw]`, kvaternion), pa `poseToUr` pretvori u UR format. To je cilj bez progiba; od njega se računaju ručni koraci. |
| 143–147 | `zakreni_scenom`: zakret **funkcijama scene**: `urToPose` (UR → poza s kvaternionom), `sim.rotateAroundAxis(poza, os, točka, kut)` gdje je točka sam TCP (`poza[0:3]`), pa natrag `poseToUr`. Služi za usporedbu s našim vlastitim računom. |
| 149–159 | `getObjectPosition(/UR3/tip, ...)` prema bazi, prema `/User` i prema svijetu (`handle_world`). Rade i kad simulacija stoji. Izmjereni položaji za usporedbu s našom pretvorbom (mjerilo 8). |
| 162–168 | `kutovi_ur_deg`: za svaki zglob `getJointPosition` (rad) → stupnjevi → minus odmak → svedi u (−180°, 180°]. |
| 171–175 | `vakuum(True/False)`, `ispuh(...)`: `setBoolProperty(/UR3, signal, vrijednost)`. |
| 177–196 | Čitanje signala preko `_bool` i `_tekst`. |
| 198–208 | `_bool`/`_tekst`: `getBoolProperty`/`getStringProperty` u `try`; ako signal još ne postoji (npr. prije prvog Play), vrati `None` ili `""` umjesto greške. |
| 211–214 | `_u_raspon_180`: `(kut + 180) % 360 − 180` daje [−180, 180); −180 se zamijeni sa 180. |

---

## 5. `ur3app/transformacije.py`: vlastiti račun (razina R2)

Ovdje nema poziva simulatora. Matrice su liste 3×3, bez numpyja.

### Osnovne operacije (r. 16–29)
* `mat_puta_mat(A, B)`: element (i, j) = Σₖ A[i][k]·B[k][j].
* `mat_puta_vek(A, v)`: i-ti element = Σₖ A[i][k]·v[k].
* `transponiraj(A)`: zamijeni retke i stupce. Za rotacijsku matricu Rᵀ = R⁻¹ (obrnuta rotacija).
* `norma(v)`: duljina vektora √(x²+y²+z²).

### Vektor rotacije ↔ matrica
* **`os_kut_u_matricu(os, kut)` (r. 35–47): Rodriguesova formula** R = I + sin θ·K + (1 − cos θ)·K².
  Os se najprije normira (kx, ky, kz). Ako je os nul-vektor, vrati jediničnu matricu (nema rotacije).
  Ispisani elementi su ta formula raspisana: na dijagonali `c + k²·v`, izvan dijagonale `kᵢkⱼ·v ± kₖ·s`,
  gdje je `s = sin θ`, `c = cos θ`, `v = 1 − cos θ`.
* `rotvec_u_matricu(r)` (r. 50–53): kut = duljina vektora, os = smjer, pa Rodrigues.
* **`matricu_u_kvaternion(R)` (r. 56–75): Shepperdova metoda.** Ako je trag (zbroj dijagonale)
  pozitivan, w se računa iz traga. Inače se gleda koji je dijagonalni element najveći i iz njega
  računa x, y ili z. **Zašto:** prihvatnica gleda prema dolje, kut je ~180°, a tada je trag ≈ −1 i
  obična formula dijeli s brojem blizu nule (nestabilna). Shepperd uvijek dijeli s najvećim brojem.
* `matricu_u_rotvec(R)` (r. 78–87): matrica → kvaternion; ako je w < 0, promijeni predznak (q i −q su
  ista rotacija), tako je kut u [0, π]. Kut = 2·atan2(|xyz|, w), os = xyz/|xyz|, rezultat os·kut.
* **`najblizi_rotvec(r, r_ref)` (r. 90–102):** ista orijentacija ima dva zapisa: kut θ oko osi n,
  ili kut θ − 2π oko iste osi (r·(1 − 2π/|r|)). Kod 180° to je npr. (+3,14; 0; 0) i (−3,14; 0; 0).
  Funkcija vrati onaj bliži prethodnoj pozi, da brojevi ne skaču iz + u − pri malim zakretima.
* **`kut_izmedu_orijentacija(r1, r2)` (r. 105–109):** relativna rotacija R = R1ᵀ·R2. Za svaku
  rotaciju vrijedi trag(R) = 1 + 2 cos θ, pa je θ = acos((trag − 1)/2). `max/min` drži broj u [−1, 1]
  da `acos` ne pukne zbog zaokruživanja.
* **`zakreni_pozu(p, os_baze, kut)` (r. 112–121):** zakret oko osi baze kroz TCP.
  R_novo = R(os, kut) · R_staro. Množi se **s lijeve strane** jer je os zadana u nepomičnom
  (baznom) sustavu; s desne strane bila bi os alata. Položaj (x, y, z) ostaje isti jer os prolazi
  kroz TCP. Rezultat se vrati u vektor rotacije i uzme se zapis najbliži starom.

### Bazni sustav → svijet → /User (r. 125–151)
Iz poglavlja 3 (mm): `xw = −199,88 − yb`, `yw = 150,09 + xb`, `zw = 216,97 + zb`.
To je zakret **+90° oko z** plus pomak:

```
R = | 0 −1  0 |       R · [xb, yb, zb] = [−yb, xb, zb]
    | 1  0  0 |
    | 0  0  1 |
```

* `T_BAZA_U_SVIJETU`: ishodište baze u svijetu, `T_BAZA_U_USERU`: ishodište baze u /User
  (/User ima iste osi kao svijet, samo drugo ishodište).
* `baza_u_svijet(p)` = R·p + t_svijet; `baza_u_user(p)` = R·p + t_user. To je **homogena transformacija**
  napisana kao rotacija + translacija.
* `user_smjer_u_bazu(v)` = Rᵀ·v. Smjer (ne točka), pa nema translacije. Npr. +x u /User = −y baze.
  Koristi se kad korisnik odabere ručno gibanje "duž osi /User".

---

## 6. `ur3app/gibanje.py`: gibanje do točke (srce aplikacije)

### Pravila iz zadatka (docstring, r. 1–17)
Jedan `setTargetUR` po točki, bez međutočaka; sljedeća točka tek kad je TCP unutar 2 mm; `out of
reach` ili 10 s = poruka; vodoravno samo na z ≥ 55 mm; vrijeme po satu simulacije.

### Generatori, ukratko
Funkcija u kojoj piše `yield` ne izvodi se odmah kad je pozovemo, nego vrati **generator**. Svaki
`next(generator)` izvodi kod do sljedećeg `yield` i tu stane. `yield from drugi()` znači "izvodi
drugi generator do kraja, prosljeđujući njegove `yield`-ove van". Kad generator završi (`return`),
`next` baci `StopIteration`. Ako se u njemu baci greška, ona izađe kroz `next` do upravljača.

| Redci | Što se radi |
|---|---|
| 28 | `CEKANJE_IK_STATUSA = 0.1`: za novi cilj scena izračuna ikStatus tek u sljedećem koraku simulacije (korak = 0,05 s). Prije 0,1 s ne vjerujemo staroj vrijednosti. |
| 31–33 | `udaljenost(a, b)`: euklidska udaljenost samo po x, y, z. |
| 36–44 | **`provjeri_pravilo(prethodni, cilj)`**: ako se točke razlikuju u x/y za više od 0,5 mm (vodoravni pomak), obje moraju biti na z ≥ 55 mm. Inače `KrsenjePravila` i **cilj se ne šalje**. `−1e-9` je mala tolerancija za zaokruživanje. |
| 47–52 | `posalji(u, cilj)`: provjeri pravilo prema zadnjem cilju, pošalji jedan `setTargetUR`, zapamti cilj kao `u.zadnji_cilj`. |
| 55–85 | **`idi_do(u, cilj, opis, ...)`**: pošalji cilj, zapamti početno vrijeme `t0` (sat simulacije). Zatim petlja: `yield` (čekaj sljedeće očitanje ~50 ms), pa provjere redom: |
| 71–72 | ako `tcp` nije pročitan (skripta ne odgovara), samo čekaj dalje; |
| 73–74 | `pazi_dodir` (samo korak 6) i `toolContact` = True → `Sudar`. `proteklo > 0` ignorira prvo očitanje u istom trenutku slanja; |
| 75–78 | `upozori_dodir` (dugi vodoravni pomaci) → samo jedno upozorenje (`javljeno`), gibanje ide dalje; |
| 79–80 | TCP unutar 2 mm od cilja → `return` (gibanje gotovo, generator završava); |
| 81–82 | nakon 0,1 s i `ikStatus == "out of reach"` → `CiljNedostizan`; |
| 83–85 | više od 10 s → `CiljNijeDosegnut` s preostalom udaljenošću u mm. |
| 88–92 | `cekaj(u, sekunde)`: `yield` dok sat simulacije ne odmakne za zadano vrijeme. **Nema `time.sleep`**: u pauzi sat stoji, pa nema lažnog isteka; a simulacija ide brže od stvarnog vremena. |
| 95–96 | `je_u_home(p)`: položaj unutar 2 mm i orijentacija unutar 0,5° od HOME. |
| 102–118 | **`put_do_home`**: polazi od zadane poze. Ako je već u HOME, kraj. Inače: (1) okomito gore na visinu prilaza ako je robot niže (`z_vod = max(tren_z, z_prilaza)`), (2) vodoravno iznad HOME, (3) okomito dolje/gore u HOME. **Zašto ne odmah gore na visinu HOME:** iznad dalekih pretinaca (npr. Buffer1 Pos8, 512 mm od osi) ta točka je izvan dosega. |
| 121–128 | `put_iznad`: ako je robot niže od visine prilaza, najprije okomito gore, pa vodoravno iznad pretinca. |
| 131–142 | `put_dolje`: dopušteno samo ako je robot već iznad tog pretinca (xy unutar 2 mm i z ≥ 55 mm), inače `NijeDopusteno`. Za Buffer2 `pazi_dodir=True` (dodir = pretinac pun). |

---

## 7. `ur3app/rucni.py`: ručni način

Važno (r. 3–7): korak se računa od **zadane poze** (cilj IK-a), ne od izmjerene. Izmjerena je zbog
progiba niža za 0,2–1,1 mm; da je od nje računamo, robot bi pri svakom koraku malo "propao". Zato se
i više brzih pritisaka točno zbroji.

| Redci | Što se radi |
|---|---|
| 15 | `OSI`: ime osi → indeks 0, 1, 2. |
| 18–22 | `smjer_osi(os, sustav)`: jedinični vektor, npr. X = [1, 0, 0]. Za sustav "user" pretvori ga u bazni (`user_smjer_u_bazu`). |
| 25–34 | `pomak`: uzmi zadanu pozu `p`, cilj = p + korak·smjer (samo x, y, z; orijentacija ista), pošalji **jedan** `setTargetUR`, zapamti cilj, napiši poruku. **Ne čeka** dolazak, nije generator. |
| 37–54 | `zakret`: izračuna novu pozu **na oba načina**: `p_scena` funkcijama scene (`veza.zakreni_scenom`) i `p_vlastiti` našim računom (`zakreni_pozu`). Pošalje onaj koji je korisnik odabrao. U poruci ispiše za koliko je cilj stvarno zakrenut i **razliku vlastiti↔scena** (mjerilo 10: < 0,1°; izmjereno 0,0000°). |
| 57–60 | `idi_na_pozu`: generator, jedna točka preko `idi_do` (s provjerom pravila). Služi i za izazivanje greške "cilj nedostižan" (npr. x = −0,9). |

---

## 8. `ur3app/ciklus.py`: automatski način

Tablica koraka 1–8 je u docstringu (r. 7–15). Sve funkcije su generatori; `u` je upravljač.

### `ciklus(u, redoslijed)` (r. 30–58)
| Redci | Što se radi |
|---|---|
| 32–33 | Broj poklopaca, opis koraka "priprema" (prikazuje se u sučelju). |
| 34–37 | Ako robot nije u HOME (npr. nakon ručnog vođenja), najprije `put_do_home`. |
| 38 | `zadnji_cilj = HOME`: od toga se provjerava pravilo za prvu točku. |
| 40–41 | Iz HOME okomito dolje na visinu prilaza. |
| 43–51 | Za svaki par `(iz, na)`: `prenesi_poklopac`. Uspjeh → `preneseno += 1` i poruka. **`PretinacPrazan` se hvata ovdje** → upozorenje i nastavlja se sa sljedećim poklopcem (zadatak tako traži). Sve druge greške izlaze van i prekidaju ciklus. |
| 53–58 | Na kraju na visinu prilaza iznad HOME, pa okomito u HOME, poruka "Ciklus završen: preneseno X/3". |

### `prenesi_poklopac(u, br, ukupno, iz, na)` (r. 61–114)
| Redci | Korak |
|---|---|
| 63–64 | Izračunaj četiri točke: prilaz i dolje za izvorni (Buffer1) i ciljni (Buffer2) pretinac. |
| 66–68 | Pomoćna `korak(n, tekst)` postavi opis "poklopac 1/3 · korak 2/8 · …". |
| 71 | **1.** Vodoravno iznad Buffer1 (dodir samo upozorava). |
| 74 | **2.** Okomito dolje na visinu uzimanja (dodir je ovdje normalan). |
| 77–83 | **3.** Vakuum uključi, čekaj 0,5 s (sat simulacije). Ako `drzi` (BG22_VacuumOK) nije True: vakuum isključi, okomito gore, `PretinacPrazan`. |
| 86–88 | **4.** Okomito gore; ako poklopca više nema na prihvatnici: `PoklopacIzgubljen`. |
| 91–93 | **5.** Vodoravno iznad Buffer2; poklopac još mora biti tu. |
| 96–100 | **6.** Okomito dolje s `pazi_dodir=True`. Ako dođe `Sudar` (toolContact): `_stani_i_gore` pa `CiljniPretinacPun`. |
| 103–111 | **7.** Najprije provjera da je TCP unutar 2 mm od točke odlaganja (inače ne otpušta). Vakuum isključi, ispuh uključi, čekaj 0,5 s, ispuh isključi. Ako VacuumOK i dalje True: greška. |
| 114 | **8.** Okomito gore na visinu prilaza. |

### `_stani_i_gore` (r. 117–124)
Nakon sudara: novi cilj je isti x, y kao točka odlaganja, ali **trenutačna** visina (robot stane), pa
okomito gore do prilaza. Sve okomito, pa pravilo 55 mm nije prekršeno.

---

## 9. `ur3app/upravljac.py`: upravljač i glavna petlja

### `Stanje` (r. 25–58)
`@dataclass` automatski napravi `__init__` iz popisa polja. Jedno očitanje: stanje i sat
simulacije, radi li skripta, je li scena ispravna, `tcp`, `ik_status`, `dodir`, `drzi`, `vakuum`,
`ispuh`, `poklopac`, `zglobovi`, i izmjereni položaji vrha u bazi, /User i svijetu.
`field(default_factory=...)` je potreban za listu: inače bi svi objekti dijelili istu listu.
* `radi`: `sim_stanje & 0x10` (bit "advancing", uključuje 17 i ostala stanja dok simulacija teče).
* `pauza`: stanje == 8. `opis_simulacije`: tekst "radi"/"pauza"/"zaustavljena".

### `Upravljac.__init__` (r. 62–80)
Atributi: `veza`, `stanje`, `spojen`, `nacin` (ručni/automatski), `tim`, `sustav_rucno` (baza/user),
`racun_zakreta` (scena/vlastiti), **`zadatak`** (generator koji se izvodi, ili None),
`vrsta_zadatka`, `korak` (opis za prikaz), `zadnji_cilj` (za pravilo 55 mm), `referenca`
(za mjerenje), `poruke` (lista), `broj_ocitanja` (za Hz), `_tick_br`, `_provjeri_scenu`, `_ispuh_do`.

### Poruke (r. 83–87)
`poruka(tekst, razina)` doda `(sat, razina, tekst)` u listu. Sučelje ih ispisuje. `jednom=True`
ne ponavlja istu poruku zaredom (da greška koja se ponavlja svakih 50 ms ne zatrpa dnevnik).

### `spoji` (r. 90–104)
Pozove `veza.spoji()`. Uspjeh → spojen, scena OK, poruka. `KrivaScena` → `spojen = True` (veza
postoji, samo je kriva kartica), scena nije OK. Ostale greške → poruka.

### **`tick()` (r. 107–121): glavna petlja**
1. Ako nije spojen, ništa.
2. Provjeri scenu (vidi niže); ako je kriva, stani.
3. `_citaj_stanje(puno=...)`: svaki tick čita važne stvari, a svaki **drugi** tick i ostatak.
4. Svaka greška pri čitanju (npr. Stop u CoppeliaSim-u usred poziva) postaje poruka (`jednom=True`) i
   uključi ponovnu provjeru scene.
5. `_ispuh_impuls()`: gasi ručni ispuh nakon 0,5 s.
6. `_napreduj_zadatak()`: jedan korak generatora.

### `_provjera_scene` (r. 123–143)
Provjerava se svakih 20 tickova (~1 s) ili nakon greške (da ne trošimo pozive svaki put). Ako je
aktivna kriva kartica: poruka, prekid zadatka (bez slanja cilja), `scena_ok = False`. Ako se scena
vratila, ponovno učitaj ručke (jer se pri ponovnom otvaranju promijene).

### `_citaj_stanje(puno)` (r. 145–177)
* Pamti je li prije radila (`prije_radi`) da bi uočio **prijelaz**: radila → zaustavljena (poruka
  "Stop vraća poklopce i robota u HOME") ili zaustavljena → radi ("Simulacija radi").
* `getTcpUR` i `ikStatus` samo dok simulacija radi ili je u pauzi (skripta inače ne odgovara, greška
  356). U `try`: prvi korak nakon Play može još ne raditi, tada `skripta_ok = False`.
* `dodir` i `drzi` svaki put (trebaju ciklusu).
* Ako `puno`: zglobovi, vakuum, ispuh, ime poklopca, položaji vrha; `broj_ocitanja += 1`.
  Tick je 20 Hz, puno očitanje ~10 Hz, a zadatak traži ≥ 4 Hz (izmjereno 9,4–9,9 Hz).

### `_napreduj_zadatak` (r. 184–199)
* Nema zadatka → ništa.
* Simulacija zaustavljena → prekini zadatak porukom `SimulacijaZaustavljena`, bez slanja cilja.
* Pauza ili skripta ne odgovara → samo čekaj (sat stoji, pa nema lažnog isteka).
* Inače `next(self.zadatak)`. `StopIteration` = zadatak gotov. Svaka druga greška → `_prekini_zadatak(e)`.

### `_prekini_zadatak` i `_zaustavi_robota` (r. 208–228)
Ispiše grešku, makne generator, i po potrebi **zaustavi robota: novi cilj = trenutačna izmjerena
poza** (`getTcpUR` → `setTargetUR`). Za `KrsenjePravila` i `NijeDopusteno` ne šalje ništa, jer cilj
nije ni poslan.

### `_izvrsi` i `_provjeri_smije` (r. 231–256)
Svaka tipka iz sučelja ide kroz `_izvrsi`: provjeri smije li (spojen? prava scena? simulacija radi?
skripta odgovara? pravi način rada? nije u tijeku ciklus?), nova ručna naredba zamijeni staru ručnu,
izvrši; greške → poruke (`NijeDopusteno` kao upozorenje).

### Naredbe (r. 259–377)
* `play/pauza/stop_simulacije` → `veza.*` kroz `_sim_naredba` (s porukom za grešku).
* `postavi_nacin`: ne da promjenu dok ciklus traje; prekine ručni zadatak.
* `postavi_tim`: postavi tim i napiše redoslijed.
* `rucni_pomak`: mm → m, poziv `rucni.pomak`. `rucni_zakret`: ° → rad, `rucni.zakret`.
* `vakuum_ukljuci/iskljuci`: lambda s tupleom `(a, b)` samo je trik da se izvedu dvije naredbe.
* `ispuh`, `otpusti`: uključe ispuh i zapamte `_ispuh_do = sada + 0,5 s`; `_ispuh_impuls` ga ugasi.
* `home`, `iznad`, `dolje`, `idi_na_pozu`: pokreću **generatore** kao ručni zadatak.
* **`stop()`**: prekine zadatak, provjeri da simulacija radi, `_zaustavi_robota()`, poruka.
  Esc u sučelju zove ovo isto.
* `start_ciklusa` / `jedan_prijenos` → `_pokreni_ciklus`: ne ako ciklus već traje, ne bez tima, ne s
  uključenim vakuumom ili poklopcem na prihvatnici; inače pokreni generator `ciklus.ciklus(...)`.
* `postavi_referencu` / `mjerenje`: zapamti pozu TCP-a; vrati pomak (Δx, Δy, Δz) i kut zakreta od nje.

---

## 10. `ur3app/sucelje.py`: grafičko sučelje

Sučelje **ne zove simulator**, samo čita `upravljac.stanje` i zove metode upravljača.

| Redci | Što se radi |
|---|---|
| 18 | Boje poruka po razini. |
| 21–30 | `mm`, `rad`, `da_ne`: oblikovanje brojeva (m → mm s 2 decimale, rad s 5, bool → DA/ne, None → "—"). |
| 34–51 | `__init__`: rječnik `self.v` (ime → `StringVar`, varijabla vezana uz natpis: promjena vrijednosti odmah mijenja tekst na ekranu), naslov i minimalna veličina prozora, stilovi, izgradnja. `bind("<Escape>")` → STOP. `root.after(300, _spoji)`: automatsko spajanje nakon 0,3 s. `root.after(50, _petlja)`: pokretanje petlje. |
| 54–60 | `_stilovi`: fontovi i boje (crveni STOP). |
| 62–74 | Pomoćne: `_sv` napravi i spremi `StringVar`; `_okvir` napravi `LabelFrame` s naslovom; `_vrijednost` natpis s brojem. |
| 76–112 | `_izgradi`: dva stupca (`grid`), lijevo stanje, desno upravljanje, dolje "Poruke": statusni redak + `Text` dnevnik s klizačem; `tag_configure` boja po razini. |
| 115–166 | Lijevi stupac: veza (Spoji, Play/Pauza/Stop), TCP (X/Y/Z mm, RX/RY/RZ rad), 6 zglobova, signali (vakuum, ispuh, drži, poklopac, toolContact, ikStatus), R2 tablica (izračun ↔ izmjereno ↔ razlika za svijet i /User), mjerenje od reference. |
| 169–182 | Način rada (radio tipke), izbor tima (`Combobox` readonly; `<<ComboboxSelected>>` → `postavi_tim`), redoslijed, opis koraka ciklusa. |
| 184–199 | Automatski: Start, Stop, "Test, jedan prijenos" (B1 Pos → B2 Pos). |
| 201–271 | Ručni: tipke −/+ za X/Y/Z i RX/RY/RZ, izbor koraka (1/5/10 mm, 1/5°), izbor osi (baza / /User) i računa zakreta (scena / vlastiti); prihvatnica (vakuum, ispuh, otpusti); "Idi na pozu" (6 polja, Pročitaj TCP, Idi); pretinci (Iznad, Dolje); HOME i veliki STOP. |
| 211–215 | **Pozor, pitanje za obranu:** `lambda o=os: ...`. Default argument `o=os` "zamrzne" vrijednost u trenutku stvaranja. Bez toga bi sve tri tipke koristile zadnju vrijednost petlje ("Z"), jer lambda pamti varijablu, ne vrijednost. |
| 274–301 | Akcije: `_spoji` (napiše "spajam…", `update_idletasks` da se odmah vidi), `_promijeni_nacin` (ako upravljač odbije, vrati radio tipku), `_procitaj_tcp` (upiše TCP u polja), `_idi_na_pozu` (pretvori tekst u brojeve, zarez → točka; greška → poruka). |
| **304–312** | **`_petlja`**: zapamti vrijeme, `u.tick()` i `_osvjezi()` u `try` (sučelje se nikad ne smije srušiti), izmjeri koliko je trajalo i zakaži sljedeći poziv za `50 ms − trajanje` (najmanje 5 ms). Tako je period ~50 ms bez obzira koliko traje ZMQ poziv. `after` ne blokira, za razliku od `sleep`. |
| 314–365 | `_osvjezi`: jednom u sekundi izračuna Hz = broj punih očitanja / proteklo vrijeme. Status veze, simulacija i sat. TCP (ako simulacija stoji, barem položaj `/UR3/tip`), zglobovi, signali, R2, mjerenje, korak, redoslijed, poruke, omogućenost tipki. |
| 367–379 | `_osvjezi_r2`: za svijet i /User: naš izračun (`baza_u_svijet(tcp)`, `baza_u_user(tcp)`) ↔ izmjereni `/UR3/tip`, i razlika u mm (mjerilo 8, izmjereno 0,007 mm). |
| 381–392 | `_osvjezi_mjerenje`: Δ u bazi, |Δ|, zakret u ° (`57.29578` = 180/π), i isti Δ u osima /User (R·d). |
| 394–406 | `_osvjezi_poruke`: dopiše samo **nove** poruke u dnevnik (pamti koliko je već prikazano), `Text` privremeno `normal` pa natrag `disabled` (samo za čitanje), skrol na kraj, zadnja poruka u statusni redak u boji. |
| 408–431 | `_osvjezi_omogucenost`: ručne tipke i HOME samo u ručnom načinu i bez ciklusa; automatski okvir samo u automatskom; Start samo kad nema zadatka. `_omoguci` pamti zadnje stanje da ne mijenja svaki put; `_postavi_stanje` rekurzivno prolazi kroz svu djecu okvira (`winfo_children`). |

---

## 11. Testovi (`tests/`)

Pokretanje: `python -m unittest discover -s tests -t .`

* `lazni_sim.py`: **lažni simulator** s istim metodama kao `sim` (`getObject`,
  `callScriptFunction("setTargetUR")`, `getBoolProperty`...). Robot ide ravno prema cilju (najviše
  15 mm po koraku od 0,05 s), doseg je izmjeren u pravoj sceni, poklopac se prihvati ako je
  prihvatnica 0–2 mm iznad njega. Orijentaciju računa **kvaternionima**, neovisno o
  `transformacije.py`, pa test može usporediti naš račun sa "scenom". `brzina=None`: vrijeme ide
  samo pozivom `korak()` (testovi su deterministični). Pamti sve poslane ciljeve (`ciljevi`) da test
  provjeri npr. 21 `setTargetUR` po ciklusu i pravilo 55 mm.
* `test_transformacije.py`: rotvec → matrica → rotvec daje isto; prihvatnica prema dolje (180°);
  naš zakret = zakret "scene"; zakret ne mijenja predznak; primjer pretvorbe iz zadatka; HOME u /User;
  osi /User u bazi.
* `test_upravljac.py`: ciklus za svih 8 timova; tri ciklusa sa Stop → Play; prazan pretinac; pun
  ciljni pretinac; dodir izvan koraka 6 samo upozorava; Stop i Stop simulacije usred ciklusa; pauza;
  Start samo bez vakuuma i s timom; ciklus iz poze koja nije HOME; ručni pomak 10 mm; brzi pritisci
  bez propadanja; pomak duž /User; zakret 5°; HOME iz niske poze; ručno uzimanje i odlaganje; Dolje
  samo iznad pretinca; ručne tipke isključene u automatskom; cilj nedostižan; pravilo 55 mm; kriva
  scena; naredbe bez simulacije; nema veze.
* `test_sucelje.py`: "dimni test": napravi pravi tkinter prozor (skriven), vrti petlju i klikne
  nekoliko tipki; preskače se ako nema tkintera ili zaslona.

---

## 12. Pitanja koja će vjerojatno pitati (s kratkim odgovorima)

**Zašto generatori, a ne dretve ili `time.sleep`?**
`sleep` bi zamrznuo prozor. Dretve ne smijemo jer ZMQ klijent nije siguran za više dretvi. Generator
se "pauzira" na `yield`, sučelje ostaje živo, a kod ciklusa se i dalje čita redom.

**Kako radi STOP?**
Odbaci se generator (zadatak) i pošalje se `setTargetUR(trenutačna poza iz getTcpUR)`. Robot nema
kamo ići pa stane. Esc radi isto.

**Kako znaš da je robot stigao?**
Svakih ~50 ms se uspoređuje izmjerena poza (`getTcpUR`) s ciljem; udaljenost ≤ 2 mm = stigao.

**Zašto se ručni korak računa od zadane, a ne izmjerene poze?**
Izmjerena je zbog progiba 0,2–1,1 mm niža; robot bi pri svakom koraku propao. Zadana je
`ik_target` (`getObjectPose` + `poseToUr`).

**Zašto vrijeme po satu simulacije?**
Simulacija ide brže od stvarnog vremena (7–17× na brzom računalu), a u pauzi stoji. `getSimulationTime`
je ispravno u oba slučaja; `time.sleep` nije.

**Što je vektor rotacije?** Vektor čiji je smjer os rotacije, a duljina kut u radijanima.
(3,14; 0; 0) = 180° oko x = prihvatnica gleda dolje.

**Rodriguesova formula?** R = I + sin θ·K + (1 − cos θ)·K², K je antisimetrična matrica jedinične osi.

**Zašto natrag preko kvaterniona (Shepperd)?** Kod 180° je obična formula (dijeli sa sin θ ≈ 0)
nestabilna; Shepperd bira najveći element i uvijek je stabilan.

**Zašto se kod zakreta oko osi baze množi s lijeve strane?** Os je u nepomičnom sustavu:
R_novo = R(os, θ)·R_staro. S desne strane bila bi os alata (pomični sustav).

**Kako ide pretvorba baza → svijet → /User?** p_w = Rz(90°)·p_b + t. /User ima iste osi kao svijet,
samo drugo ishodište. Razlika prema izmjerenom `/UR3/tip` je 0,007 mm.

**Pravilo 55 mm: tko ga provjerava?** `gibanje.provjeri_pravilo` prije svakog slanja u ciklusu,
"Idi na pozu" i Iznad/Dolje. Ako se prekrši, cilj se uopće ne šalje (`KrsenjePravila`). Ručne tipke
±X/Y/Z ga ne provjeravaju, jer ručno vođenje mora moći i nisko.

**Kako se otkriva prazan pretinac?** Nakon vakuuma i 0,5 s `BG22_VacuumOK` je False → vakuum
isključi, gore, sljedeći poklopac.

**Kako se otkriva pun ciljni pretinac?** `toolContact` = True pri spuštanju u koraku 6 → stani,
okomito gore, poruka.

**Zašto `toolContact` u drugim koracima samo upozorava?** Scena vozi svaki zglob svojim profilom
brzine, pa TCP između točaka ne ide pravcem i pri dugim pomacima zna dotaknuti kutiju. Zadatak dodir
traži samo u koraku 6 (vidi README, "Proba u pravoj sceni").

**Kako se postiže ≥ 4 Hz?** Petlja svakih 50 ms (20 Hz), puno očitanje svaki drugi put (~10 Hz).
Izmjereno 9,4–9,9 Hz, piše uz "spojeno".

**Što ako korisnik pritisne Stop u CoppeliaSim-u usred ciklusa?** `_citaj_stanje` vidi da simulacija
ne radi, `_napreduj_zadatak` prekine ciklus porukom; nakon Play može se ponovno Start.

**Što ako je aktivna kriva kartica?** `getObject("/UR3/ik_tcp", noError)` vrati −1 → `KrivaScena`,
tipke se onemoguće; provjera svake ~1 s, pa kad se kartica vrati, ručke se ponovno učitaju.

**Zašto `lambda o=os:` u sučelju?** Da svaka tipka zapamti svoju os; bez default argumenta sve bi
lambde koristile zadnju vrijednost petlje.

**Zašto lažni simulator?** Da se logika (ciklus, greške, Stop) može testirati bez CoppeliaSim-a,
brzo i ponovljivo. Nije zamjena za pravu scenu: nema prave kinematike ni fizike.
