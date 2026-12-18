# Obrana PR1 · Aplikacija za upravljanje robotom UR3: plan izlaganja

Prezentacija: `prezentacija/PR1_UR3_prezentacija.pptx` (13 slajdova)
Trajanje: oko 12–15 minuta izlaganja + pitanja (≈ 1 min po slajdu)
Videi: `video/rucni_nacin.mp4` (2:24), `video/automatski_ciklus.mp4` (0:25)

> **Prije obrane:** otvori CoppeliaSim i scenu `Industrijska robotika - projekt.ttt`, zatvori prozor
> *Registration* (Cancel), pokreni `python main.py` i provjeri da piše „spojeno” i ~9 Hz.
> Videi neka budu otvoreni u playeru kao rezerva, ako demo uživo ne uspije.
> Ako se tijekom demonstracije pojavi lažni „Ciljni pretinac pun”: **Stop i Play u CoppeliaSim-u, pa Start.**

---

## Slajd 1 · Naslovni (≈ 30 s)

**Na slajdu:** naslov, tim 3RP2 T2, slika sučelja i scene nakon ciklusa, link na GitHub.

**Govor:**
> Pozdrav, mi smo tim 3RP2 T2. Napravili smo aplikaciju s grafičkim sučeljem u Pythonu koja
> upravlja robotom UR3 u CoppeliaSim-u preko ZMQ Remote API-ja. Ima ručni i automatski način;
> u automatskom prenosi tri poklopca iz Buffer1 u Buffer2 redoslijedom našeg tima.
> Kod, testovi i oba videa su u repozitoriju.

---

## Slajd 2 · Zadatak (≈ 1 min)

**Na slajdu:** tri zahtjeva (prikaz stanja ≥ 4 Hz, ručni način, automatski način), naš redoslijed,
bodovi R1 5 + R2 3 + R3 5 = 13.

**Govor:**
> Zadatak traži tri stvari:
> 1. **prikaz stanja** najmanje 4 puta u sekundi: zglobovi, poza TCP-a, vakuum, ispuh, ikStatus,
>    toolContact, način rada, korak ciklusa i poruke;
> 2. **ručni način**: pomaci ±X/Y/Z od 1, 5 ili 10 mm i zakreti ±RX/RY/RZ od 1° ili 5°, vakuum,
>    ispuh, HOME i STOP;
> 3. **automatski način**: pick and place tri poklopca.
>
> Inverzna kinematika je u sceni, pa aplikacija šalje samo pozu vrha alata (`setTargetUR`) i
> pali ili gasi vakuum. Naš redoslijed: **Pos4 → Pos4, Pos1 → Pos2, Pos7 → Pos8**.

---

## Slajd 3 · Arhitektura (≈ 1,5 min)

**Na slajdu:** Sučelje → Upravljač → Veza → CoppeliaSim, uz pomoćne module.

**Govor:**
> Sučelje (tkinter) svakih ~50 ms poziva **upravljač**. Upravljač pročita stanje robota i napravi
> jedan korak trenutačnog zadatka: ručnog pomaka, gibanja do točke ili ciklusa.
>
> **Samo `veza.py` poziva `sim.*`.** Zato cijelu ostalu logiku možemo testirati lažnim
> simulatorom, bez CoppeliaSim-a.
>
> Pomoćni moduli: `transformacije.py` (R2, rotacije i koordinatni sustavi), `greske.py`
> (svaka greška postaje poruka), `polozaji.py` (pretinci, HOME, redoslijedi svih timova).
>
> Sve radi u **jednoj dretvi**, jer ZMQ klijent nije siguran za više dretvi.

---

## Slajd 4 · Podjela rada (≈ 1 min)

**Na slajdu:** tablica 7 dijelova koda, svaki je zasebna datoteka.

| # | Dio | Datoteke | Tko |
|---|-----|----------|-----|
| 1 | Veza sa simulatorom | `veza.py` | _upiši ime_ |
| 2 | Sučelje | `sucelje.py`, `main.py` | _upiši ime_ |
| 3 | Ručni način | `rucni.py` | _upiši ime_ |
| 4 + 5 | Gibanje + ciklus | `gibanje.py`, `ciklus.py`, `polozaji.py` | _upiši ime_ |
| 6 | Greške i glavna petlja | `greske.py`, `upravljac.py` | _upiši ime_ |
| 7 | Koordinatni sustavi (R2) | `transformacije.py` | _upiši ime_ |

**Govor:**
> Zadatak traži da aplikacija bude podijeljena na dijelove i da svaki član objasni svoj.
> Svaki dio je zasebna datoteka. Nas je šest, pa smo spojili gibanje i ciklus.
> Kod je pisan uz pomoć AI alata i zajedno smo ga prošli prije obrane.

> **Ovdje svaki član, ako se tako dogovorite, preuzima riječ za svoj slajd.**

---

## Slajd 5 · Četiri odluke u kodu (≈ 1,5 min)

**Ovo je najvažniji slajd za pitanja. Svatko mora znati ove četiri stvari.**

1. **Jedna dretva.** ZMQ klijent nije siguran za više dretvi. Sučelje svakih ~50 ms pozove
   `Upravljac.tick()`: očita stanje i napravi jedan korak zadatka.
2. **Zadaci su generatori.** Gibanje i ciklus pišu se redom, kao običan kod, a gdje treba čekati
   stoji `yield`. Upravljač pri svakom ticku pozove `next()`, generator nastavi. Sučelje zato ne
   zastaje dok robot vozi, a **STOP samo odbaci generator** i pošalje novi cilj = trenutačna poza.
3. **Vrijeme po satu simulacije.** Čekanja (vakuum 0,5 s, ispuh 0,5 s, istek 10 s) mjere se sa
   `sim.getSimulationTime()`, nikad s `time.sleep`. U pauzi sat stoji, pa nema lažnog isteka vremena.
4. **Ručni korak od zadane poze.** Izmjerena poza je zbog progiba 0,2–1,1 mm niža. Da se robot
   ne spušta pri svakom koraku, korak se računa od **cilja IK-a**, ne od izmjerene poze.

---

## Slajd 5a · Dijagram toka: glavna petlja i gibanje do točke (≈ 1 min)

**Na slajdu:** lijevo `Upravljac.tick()` (svakih ~50 ms), desno `gibanje.idi_do(cilj)`.

**Govor:**
> Lijevo je ono što se događa svakih 50 ms: ako smo spojeni i aktivna je prava scena, očitamo
> stanje, i ako postoji zadatak a simulacija radi, napravimo **jedan korak** generatora. U pauzi
> se samo čeka, jer sat simulacije stoji. Svaka greška završava kao poruka, a robot stane.
> Desno je svaki pomak robota: najprije provjera pravila 55 mm, pa **jedan** `setTargetUR`,
> i onda u petlji `yield` dok TCP ne dođe unutar 2 mm. Iz petlje se izlazi i ako je cilj izvan
> dosega ili prođe 10 s. Dodir je greška samo u koraku 6, inače je samo upozorenje.

---

## Slajd 6 · Ručni način (≈ 1 min) · *ovdje pustiti video ili demo*

**Na slajdu:** slika sučelja, popis tipki, rezultati 10,00 mm i 5,00°.

**Govor:**
> Tipke pomiču vrh alata duž osi baze ili sustava /User, ili ga zakreću oko osi kroz vrh alata.
> Zakret se može računati funkcijama scene ili našim vlastitim računom.
> Gumb „Postavi referencu” i okvir „Mjerenje od reference” pokazuju da korak 10 mm stvarno
> pomakne vrh za 10 mm (izmjereno 9,997–10,006 mm), a zakret 5° za 5° (5,000–5,005°).
> STOP (ili Esc) odmah zaustavlja robota: novi cilj je trenutačna poza.

**Demo (ako ima vremena):** Postavi referencu → X+ uz korak 10 mm → pokazati |Δ| ≈ 10 mm.
Inače pustiti `video/rucni_nacin.mp4` (može se premotati, traje 2:24).

---

## Slajd 7 · Automatski ciklus (≈ 1,5 min) · *ovdje pustiti video ili demo*

**Na slajdu:** 8 koraka po poklopcu, brojke 21 / 55 mm / 2 mm.

| Uzimanje (Buffer1) | Odlaganje (Buffer2) |
|---|---|
| 1. iznad pretinca (visina prilaza) | 5. vodoravno iznad ciljnog pretinca, z ≥ 55 mm |
| 2. dolje na poklopac | 6. dolje; toolContact → „Ciljni pretinac pun” |
| 3. vakuum 0,5 s; ne drži → „Pretinac prazan” | 7. otpusti: vakuum isključen, ispuh 0,5 s |
| 4. okomito gore s poklopcem | 8. okomito gore prema sljedećem poklopcu |

**Govor:**
> Svaki poklopac prolazi istih osam koraka. Vakuum se pali i gasi tek kad je TCP unutar **2 mm**
> od cilja. Vodoravni pomaci idu samo na visini **≥ 55 mm**. Jedan `setTargetUR` po točki,
> za cijeli ciklus **21 točka**. Ako poklopac nije prihvaćen, javlja se „Pretinac prazan”;
> ako pri spuštanju u Buffer2 ima dodira, „Ciljni pretinac pun”.

**Demo:** Automatski → Start (traje kratko). Rezerva: `video/automatski_ciklus.mp4` (0:25).

---

## Slajd 7a · Dijagram toka: automatski ciklus (≈ 1 min)

**Na slajdu:** priprema → uzimanje (1–4) → odlaganje (5–8) → kraj, s granama za greške.

**Govor:**
> Prije prvog poklopca provjerimo uvjete za Start i ako robot nije u HOME, najprije ga vratimo.
> Zatim za svaki poklopac iz redoslijeda tima idu koraci 1 do 8. Rombovi su provjere iz tablice
> zadatka. **Žuto** („Pretinac prazan”) nije prekid: ciklus samo prelazi na sljedeći poklopac
> (spojnica K). **Crveno** je prekid: poruka, robot stane. Kad više nema poklopaca, robot ide
> iznad HOME i okomito u HOME.

---

## Slajd 8 · R2: koordinatni sustavi (≈ 1,5 min)

**Na slajdu:** formule i rezultati 0,007 mm i 0,0000°.

**Govor:**
> Za razinu R2 sve računamo sami, bez numpyja i bez funkcija scene.
> - Vektor rotacije u matricu: **Rodriguesova formula** `R = I + sin θ·K + (1 − cos θ)·K²`, gdje je `r = θ·k`.
> - Natrag, matricu u vektor rotacije: preko **kvaterniona (Shepperdova metoda)**, jer je stabilna i
>   za kut blizu 180°, a prihvatnica gleda prema dolje pa smo baš tamo.
> - Zakret kroz TCP: `R' = R_os(α)·R`, položaj ostaje isti.
> - Položaj: `p_svijet = R·p_baza + t`, isto za /User.
>
> Vlastita pretvorba i izmjereni `/UR3/tip` razlikuju se **0,007 mm** (traži se < 1 mm),
> vlastiti zakret i funkcije scene **0,0000°** (traži se < 0,1°). Korak 10 mm duž osi /User:
> 9,997–10,007 mm.

---

## Slajd 9 · Greške: poruka umjesto rušenja (≈ 1 min)

| Greška | Kad | Što aplikacija napravi | Kako je izazvati |
|---|---|---|---|
| Cilj nedostižan | ikStatus = „out of reach” | poruka, robot ostaje na zadnjoj dostižnoj pozi | „Idi na pozu” s x = −0,9 m |
| Pretinac prazan | nakon vakuuma BG22_VacuumOK = ne | okomito gore, poruka, ciklus prekinut | „Test, jedan prijenos” iz praznog pretinca |
| Ciljni pretinac pun | toolContact pri spuštanju u Buffer2 (korak 6) | stane, okomito gore, poruka | „Test, jedan prijenos” u popunjeni pretinac |

**Govor:**
> Mjerilo 11 traži poruku umjesto rušenja za tri greške. Sve tri možemo izazvati u aplikaciji.
> Isti mehanizam vrijedi za STOP usred ciklusa, Stop i Play u CoppeliaSim-u, krivu scenu i prekid
> veze: svaka greška prolazi kroz `greske.py` i postaje poruka u sučelju.

---

## Slajd 10 · Rezultati u pravoj sceni (≈ 1 min)

**Ključne brojke:** **10 od 12** mjerila prolazi (7 djelomično, 2 ne) · **9 od 10** ciklusa 3/3 kroz
sučelje · prikaz **9–10 Hz** (traži se ≥ 4).

**Govor:**
> Aplikaciju smo isprobali u pravoj sceni u CoppeliaSim-u **4.11**, jer se 4.9 iz zadatka više ne
> može preuzeti. Prolazi deset od dvanaest mjerila. Mjerilo 2 ne prolazi, a 7 djelomično, zbog
> dodira koje izaziva sama scena. O tome govori sljedeći slajd.

---

## Slajd 11 · Otvoreno pitanje (≈ 1,5 min)

**Govor:**
> Ovo nije greška aplikacije nego ponašanje scene. Skripta scene vozi **svaki zglob zasebno**,
> svaki svojim profilom brzine, pa TCP između dviju točaka ne ide po pravcu. Zato `toolContact`
> kratko javi dodir i izvan uzimanja:
> - pri otpuštanju (korak 7), kad se poklopac odvaja od prihvatnice;
> - pri spuštanju u Buffer2 (korak 6), jer TCP bočno odluta 5–14 mm i okrzne rub;
> - pri dugim vodoravnim pomacima, kad TCP propadne i do z = −46 mm.
>
> Aplikacija radi točno po tablici koraka, pa dodir pri spuštanju čita kao pun pretinac. Zato
> povremeno dobijemo lažni „Ciljni pretinac pun” na Buffer2 Pos8: 1 od 10 ciklusa, a u stvarnom
> vremenu 4 od 6 pokušaja. Međutočke ili promjena scene to bi riješile, ali zadatak ih ne dopušta.
>
> **Pitanje za vas:** kako da provjeravamo mjerila 2, 7 i 11 u ovoj sceni, i smijemo li koristiti 4.11?

---

## Slajd 12 · Testovi i video (≈ 45 s)

**Govor:**
> Logiku pokriva **32 testa** s lažnim simulatorom, bez CoppeliaSim-a: ciklus za svih 8 timova,
> 21 `setTargetUR`, z ≥ 55 mm, vakuum unutar 2 mm, prazan i pun pretinac, nedostižan cilj, Stop i
> Pauza usred ciklusa, korak 10 mm, zakret 5° i pretvorbe. Pokreće se s
> `python -m unittest discover -s tests -t .`
> Za predaju imamo dva videa, ručni način i automatski ciklus, snimljena 16. 12. u stvarnom vremenu.

---

## Slajd 13 · Hvala, pitanja (≈ 20 s)

> Ukratko: aplikacija radi u pravoj sceni, razinu R2 smo izračunali vlastitim kodom, a otvoreno je
> samo pitanje dodira koje izaziva scena. Hvala, rado odgovaramo na pitanja.

---

## Moguća pitanja i kratki odgovori

**Zašto ne koristite dretve (threading)?**
ZMQ Remote API klijent nije siguran za više dretvi. Umjesto toga, generatori + tkinter `after()`
petlja svakih ~50 ms. Sučelje ostaje živo, a sve je u jednoj dretvi.

**Kako radi STOP?**
Upravljač odbaci generator trenutačnog zadatka i pošalje `setTargetUR` s trenutačnom pozom TCP-a,
pa robot stane tu gdje jest.

**Kako znate da je robot stigao do točke?**
Svakih ~50 ms usporedimo TCP i cilj; kad je udaljenost < 2 mm, šaljemo sljedeću točku. Ako ne
stigne u 10 s po satu simulacije → poruka „cilj nije dosegnut”. Ako je ikStatus „out of reach” → poruka.

**Zašto `getSimulationTime()`, a ne `time.sleep()`?**
`sleep` bi zamrznuo sučelje, a ne zna za pauzu simulacije. Sat simulacije u pauzi stoji, pa nema lažnog isteka.

**Što je pravilo z ≥ 55 mm i gdje se provjerava?**
Vodoravni pomak smije se raditi samo kad su obje točke na z ≥ 0,055 m, ispod toga samo okomito.
Provjerava `gibanje.provjeri_pravilo()`; prekršaj baca `KrsenjePravila` i cilj se ne šalje.
Ručne tipke ±X/Y/Z ga ne provjeravaju, jer ručno vođenje mora moći i nisko.

**Zašto se ručni korak računa od zadane, a ne od izmjerene poze?**
Zbog progiba je izmjerena poza 0,2–1,1 mm niža; da računamo od nje, robot bi se svakim korakom
malo spustio. Zadana poza = `poseToUr(getObjectPose(ik_target, base))`.

**Zašto kvaternioni za matricu → vektor rotacije?**
Klasična formula preko `acos((tr−1)/2)` i `sin θ` je nestabilna blizu 180° (sin θ → 0), a
prihvatnica gleda prema dolje, pa je kut baš oko 180°. Shepperd bira najveću komponentu kvaterniona i ostaje stabilan.

**Što se dogodi ako robot pri Startu nije u HOME?**
Aplikacija ga najprije vrati: okomito gore na visinu prilaza, vodoravno iznad HOME, okomito dolje u HOME.

**Što ako se CoppeliaSim zaustavi usred ciklusa?**
Iznimka iz poziva ide kroz `greske.py`, prevede se u poruku, zadatak se prekine. Nakon Play
aplikacija radi dalje (mjerilo 12).

**Kako biste riješili lažne dodire?**
Međutočkama (pravocrtna interpolacija) ili promjenom scene, ali zadatak traži jedan `setTargetUR`
po točki i zabranjuje mijenjanje scene. Isprobali smo i filtre (trajanje dodira ≥ 0,3 s, dodir
0,3 s nakon dolaska), ali nijedan nije pouzdan.

**Koliko je osvježavanje?**
Prikazano uz „spojeno”: oko 9–10 Hz. Jedan ZMQ poziv traje 1–2 ms. Zglobovi i manje važni
signali čitaju se svaki drugi tick, TCP, ikStatus, toolContact i vakuum svaki put.

**Odstupanja od zadatka koja treba spomenuti ako pitaju:**
povratak u HOME prije Starta; `toolContact` zaustavlja ciklus samo u koraku 6 (drugdje samo
upozorenje); dodaci koji nisu traženi: „Test, jedan prijenos”, „Mjerenje od reference” i `--demo`.
