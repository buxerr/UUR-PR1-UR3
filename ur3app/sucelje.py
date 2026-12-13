"""Grafičko sučelje (tkinter/ttk).

Lijevo: stanje robota (osvježava se svakih ~50 ms, prikaz najmanje 4 puta u sekundi).
Desno: način rada, automatski ciklus, ručne tipke, prihvatnica, HOME/STOP, poza, pretinci.
Dolje: redak za poruke i dnevnik.

Sučelje samo prikazuje `upravljac.stanje` i zove metode upravljača; samo ne zove simulator.
"""

import time
import tkinter as tk
from tkinter import ttk

from .polozaji import PERIOD_PROVJERE_MS, TIMOVI
from .transformacije import R_BAZA_U_SVIJET, baza_u_svijet, baza_u_user, mat_puta_vek
from .upravljac import AUTO, RUCNI

BOJE = {"info": "#1f1f1f", "uspjeh": "#1a7f37", "upozorenje": "#a15c00", "greska": "#c62828"}


def mm(v):
    return "—" if v is None else f"{v * 1000:9.2f}"


def rad(v):
    return "—" if v is None else f"{v:9.5f}"


def da_ne(v):
    return "—" if v is None else ("DA" if v else "ne")


class Sucelje:
    def __init__(self, root, upravljac, automatski_spoji=True):
        self.root = root
        self.u = upravljac
        self.v = {}                       # ime -> tk.StringVar za prikaz
        self._prikazano_poruka = 0
        self._omoguceno = {}              # okvir -> zadnje stanje (da se ne mijenja svaki put)
        self._hz = 0.0
        self._hz_t0 = time.perf_counter()
        self._hz_n0 = 0

        root.title("UR3 — upravljanje robotom · PR1 Uvod u robotiku")
        root.minsize(1100, 720)
        self._stilovi()
        self._izgradi()
        root.bind("<Escape>", lambda _e: self.u.stop())
        if automatski_spoji:
            root.after(300, self._spoji)
        root.after(PERIOD_PROVJERE_MS, self._petlja)

    # ================================================================== izgled
    def _stilovi(self):
        s = ttk.Style(self.root)
        s.configure("Naslov.TLabelframe.Label", font=("TkDefaultFont", 11, "bold"))
        s.configure("Vrijednost.TLabel", font=("TkFixedFont", 11))
        s.configure("Stop.TButton", foreground="#c62828", font=("TkDefaultFont", 12, "bold"))
        s.configure("Veliki.TButton", font=("TkDefaultFont", 11, "bold"))
        s.configure("Status.TLabel", font=("TkDefaultFont", 12, "bold"))

    def _sv(self, ime, pocetno="—"):
        var = tk.StringVar(value=pocetno)
        self.v[ime] = var
        return var

    def _okvir(self, roditelj, naslov):
        f = ttk.LabelFrame(roditelj, text=naslov, padding=6, style="Naslov.TLabelframe")
        f.pack(fill="x", pady=3)
        return f

    def _vrijednost(self, roditelj, ime, r, c, sirina=10):
        ttk.Label(roditelj, textvariable=self._sv(ime), style="Vrijednost.TLabel",
                  width=sirina, anchor="e").grid(row=r, column=c, sticky="e", padx=2)

    def _izgradi(self):
        glavni = ttk.Frame(self.root, padding=6)
        glavni.pack(fill="both", expand=True)
        lijevo = ttk.Frame(glavni)
        desno = ttk.Frame(glavni)
        lijevo.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        desno.grid(row=0, column=1, sticky="nsew")
        glavni.columnconfigure(0, weight=1)
        glavni.columnconfigure(1, weight=1)

        self._izgradi_vezu(lijevo)
        self._izgradi_tcp(lijevo)
        self._izgradi_zglobove(lijevo)
        self._izgradi_signale(lijevo)
        self._izgradi_r2(lijevo)
        self._izgradi_mjerenje(lijevo)

        self._izgradi_nacin(desno)
        self._izgradi_auto(desno)
        self._izgradi_rucni(desno)

        poruke = ttk.LabelFrame(glavni, text="Poruke", padding=6, style="Naslov.TLabelframe")
        poruke.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        glavni.rowconfigure(1, weight=1)
        self.lbl_status = ttk.Label(poruke, textvariable=self._sv("status", "Pokrećem…"),
                                    style="Status.TLabel", wraplength=1050)
        self.lbl_status.pack(fill="x")
        okvir_dnevnika = ttk.Frame(poruke)
        okvir_dnevnika.pack(fill="both", expand=True, pady=(4, 0))
        self.dnevnik = tk.Text(okvir_dnevnika, height=8, wrap="word", font=("TkFixedFont", 10),
                               state="disabled")
        klizac = ttk.Scrollbar(okvir_dnevnika, command=self.dnevnik.yview)
        self.dnevnik.configure(yscrollcommand=klizac.set)
        self.dnevnik.pack(side="left", fill="both", expand=True)
        klizac.pack(side="right", fill="y")
        for razina, boja in BOJE.items():
            self.dnevnik.tag_configure(razina, foreground=boja)

    # ------------------------------------------------------------------ lijevi stupac
    def _izgradi_vezu(self, rod):
        f = self._okvir(rod, "Veza i simulacija")
        ttk.Button(f, text="Spoji", command=self._spoji).grid(row=0, column=0, sticky="w")
        ttk.Label(f, textvariable=self._sv("veza", "nije spojeno")).grid(row=0, column=1, columnspan=4, sticky="w", padx=6)
        ttk.Label(f, text="Simulacija:").grid(row=1, column=0, sticky="w")
        ttk.Label(f, textvariable=self._sv("sim")).grid(row=1, column=1, sticky="w", padx=6)
        ttk.Button(f, text="▶ Play", command=self.u.play).grid(row=1, column=2)
        ttk.Button(f, text="❚❚ Pauza", command=self.u.pauza).grid(row=1, column=3)
        ttk.Button(f, text="■ Stop", command=self.u.stop_simulacije).grid(row=1, column=4)
        ttk.Label(f, textvariable=self._sv("scena", ""), foreground="#555").grid(row=2, column=0, columnspan=5, sticky="w")

    def _izgradi_tcp(self, rod):
        f = self._okvir(rod, "TCP — izmjerena poza u baznom sustavu /UR3/base (getTcpUR)")
        for i, (os, jed) in enumerate([("X", "mm"), ("Y", "mm"), ("Z", "mm")]):
            ttk.Label(f, text=f"{os} [{jed}]").grid(row=i, column=0, sticky="w")
            self._vrijednost(f, f"tcp{i}", i, 1)
        for i, os in enumerate(["RX", "RY", "RZ"]):
            ttk.Label(f, text=f"   {os} [rad]").grid(row=i, column=2, sticky="w")
            self._vrijednost(f, f"tcp{i + 3}", i, 3)

    def _izgradi_zglobove(self, rod):
        f = self._okvir(rod, "Zglobovi [°] — dogovor UR (kut UR = kut u sceni − odmak)")
        for j in range(6):
            ttk.Label(f, text=f"J{j + 1}").grid(row=0, column=j, padx=4)
            ttk.Label(f, textvariable=self._sv(f"j{j}"), style="Vrijednost.TLabel", width=8,
                      anchor="e").grid(row=1, column=j, padx=4)

    def _izgradi_signale(self, rod):
        f = self._okvir(rod, "Prihvatnica i signali")
        redovi = [("Vakuum (MB22_GripperAirIn)", "vakuum"), ("Ispuh (MB23_GripperAirOut)", "ispuh"),
                  ("Drži poklopac (BG22_VacuumOK)", "drzi"), ("Poklopac (grippedWorkpiece)", "poklopac"),
                  ("toolContact", "dodir"), ("ikStatus", "ik")]
        for i, (tekst, ime) in enumerate(redovi):
            r, c = i % 3, (i // 3) * 2
            ttk.Label(f, text=tekst).grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else 16, 4))
            ttk.Label(f, textvariable=self._sv(ime), style="Vrijednost.TLabel", width=13).grid(row=r, column=c + 1, sticky="w")

    def _izgradi_r2(self, rod):
        f = self._okvir(rod, "R2 — položaj TCP-a u drugim sustavima [mm] (vlastita pretvorba ↔ izmjereno)")
        for c, tekst in enumerate(["", "izračun (x, y, z)", "izmjereno /UR3/tip", "razlika"]):
            ttk.Label(f, text=tekst, foreground="#555").grid(row=0, column=c, sticky="w", padx=4)
        for r, (tekst, ime) in enumerate([("svijet", "sv"), ("/User", "us")], start=1):
            ttk.Label(f, text=tekst).grid(row=r, column=0, sticky="w")
            for c, dio in enumerate(["izr", "izm", "raz"], start=1):
                ttk.Label(f, textvariable=self._sv(f"{ime}_{dio}"), style="Vrijednost.TLabel",
                          width=24 if dio != "raz" else 9).grid(row=r, column=c, sticky="w", padx=4)

    def _izgradi_mjerenje(self, rod):
        f = self._okvir(rod, "Mjerenje od reference (provjera koraka 10 mm i zakreta 5°)")
        ttk.Button(f, text="Postavi referencu", command=self.u.postavi_referencu).grid(row=0, column=0, rowspan=2, sticky="w")
        ttk.Label(f, textvariable=self._sv("mj_baza", "—"), style="Vrijednost.TLabel").grid(row=0, column=1, sticky="w", padx=8)
        ttk.Label(f, textvariable=self._sv("mj_user", ""), style="Vrijednost.TLabel").grid(row=1, column=1, sticky="w", padx=8)

    # ------------------------------------------------------------------ desni stupac
    def _izgradi_nacin(self, rod):
        f = self._okvir(rod, "Način rada")
        self.nacin_var = tk.StringVar(value=self.u.nacin)
        for i, n in enumerate([RUCNI, AUTO]):
            ttk.Radiobutton(f, text=n.capitalize(), value=n, variable=self.nacin_var,
                            command=self._promijeni_nacin).grid(row=0, column=i, sticky="w", padx=(0, 12))
        ttk.Label(f, text="Tim:").grid(row=0, column=2, sticky="e")
        self.tim_var = tk.StringVar(value=self.u.tim or "")
        cb = ttk.Combobox(f, textvariable=self.tim_var, values=list(TIMOVI), width=9, state="readonly")
        cb.grid(row=0, column=3, sticky="w", padx=4)
        cb.bind("<<ComboboxSelected>>", lambda _e: self.u.postavi_tim(self.tim_var.get()))
        ttk.Label(f, textvariable=self._sv("redoslijed", ""), foreground="#555").grid(row=1, column=0, columnspan=4, sticky="w")
        ttk.Label(f, text="Korak ciklusa:").grid(row=2, column=0, sticky="w")
        ttk.Label(f, textvariable=self._sv("korak"), wraplength=420).grid(row=2, column=1, columnspan=3, sticky="w")

    def _izgradi_auto(self, rod):
        f = self._okvir(rod, "Automatski način — pick and place tri poklopca")
        self.okvir_auto = f
        self.btn_start = ttk.Button(f, text="▶ Start", style="Veliki.TButton", command=self.u.start_ciklusa)
        self.btn_start.grid(row=0, column=0, padx=(0, 6))
        ttk.Button(f, text="■ Stop", style="Stop.TButton", command=self.u.stop_ciklusa).grid(row=0, column=1)
        ttk.Label(f, text="   Test, jedan prijenos: B1 Pos").grid(row=0, column=2)
        self.test_iz = tk.StringVar(value="1")
        self.test_na = tk.StringVar(value="1")
        ttk.Combobox(f, textvariable=self.test_iz, values=[str(i) for i in range(1, 9)], width=2,
                     state="readonly").grid(row=0, column=3)
        ttk.Label(f, text="→ B2 Pos").grid(row=0, column=4)
        ttk.Combobox(f, textvariable=self.test_na, values=[str(i) for i in range(1, 9)], width=2,
                     state="readonly").grid(row=0, column=5)
        ttk.Button(f, text="Pokreni", command=lambda: self.u.jedan_prijenos(
            int(self.test_iz.get()), int(self.test_na.get()))).grid(row=0, column=6, padx=4)

    def _izgradi_rucni(self, rod):
        okvir = ttk.Frame(rod)
        okvir.pack(fill="x")
        self.okvir_rucni = okvir

        f = self._okvir(okvir, "Ručni način — pomak i zakret TCP-a (od zadane poze)")
        self.korak_mm = tk.StringVar(value="10")
        self.korak_deg = tk.StringVar(value="5")
        for r, os in enumerate("XYZ"):
            ttk.Label(f, text=os, width=3).grid(row=r, column=0)
            ttk.Button(f, text="−", width=3, command=lambda o=os: self.u.rucni_pomak(o, -float(self.korak_mm.get()))).grid(row=r, column=1)
            ttk.Button(f, text="+", width=3, command=lambda o=os: self.u.rucni_pomak(o, float(self.korak_mm.get()))).grid(row=r, column=2)
            ttk.Label(f, text=f"   R{os}", width=5).grid(row=r, column=3)
            ttk.Button(f, text="−", width=3, command=lambda o=os: self.u.rucni_zakret(o, -float(self.korak_deg.get()))).grid(row=r, column=4)
            ttk.Button(f, text="+", width=3, command=lambda o=os: self.u.rucni_zakret(o, float(self.korak_deg.get()))).grid(row=r, column=5)
        ttk.Label(f, text="   korak [mm]").grid(row=0, column=6, sticky="e")
        ttk.Combobox(f, textvariable=self.korak_mm, values=["1", "5", "10"], width=4, state="readonly").grid(row=0, column=7, sticky="w")
        ttk.Label(f, text="   korak [°]").grid(row=1, column=6, sticky="e")
        ttk.Combobox(f, textvariable=self.korak_deg, values=["1", "5"], width=4, state="readonly").grid(row=1, column=7, sticky="w")

        self.sustav_var = tk.StringVar(value=self.u.sustav_rucno)
        self.racun_var = tk.StringVar(value=self.u.racun_zakreta)
        opcije = ttk.Frame(f)
        opcije.grid(row=3, column=0, columnspan=8, sticky="w", pady=(4, 0))
        ttk.Label(opcije, text="Osi:").pack(side="left")
        ttk.Radiobutton(opcije, text="baza /UR3/base", value="baza", variable=self.sustav_var,
                        command=self._promijeni_opcije).pack(side="left")
        ttk.Radiobutton(opcije, text="/User (R2)", value="user", variable=self.sustav_var,
                        command=self._promijeni_opcije).pack(side="left")
        ttk.Label(opcije, text="    Zakret:").pack(side="left")
        ttk.Radiobutton(opcije, text="funkcije scene", value="scena", variable=self.racun_var,
                        command=self._promijeni_opcije).pack(side="left")
        ttk.Radiobutton(opcije, text="vlastiti račun (R2)", value="vlastiti", variable=self.racun_var,
                        command=self._promijeni_opcije).pack(side="left")

        f = self._okvir(okvir, "Prihvatnica")
        ttk.Button(f, text="Vakuum UKLJ", command=self.u.vakuum_ukljuci).pack(side="left", padx=2)
        ttk.Button(f, text="Vakuum ISKLJ", command=self.u.vakuum_iskljuci).pack(side="left", padx=2)
        ttk.Button(f, text="Ispuh 0,5 s", command=self.u.ispuh).pack(side="left", padx=2)
        ttk.Button(f, text="Otpusti (isklj. + ispuh)", command=self.u.otpusti).pack(side="left", padx=2)

        f = self._okvir(okvir, "Idi na pozu p = [x, y, z, rx, ry, rz]  (m, rad, bazni sustav)")
        self.poza_vars = []
        for i, ime in enumerate(["x", "y", "z", "rx", "ry", "rz"]):
            r, c = divmod(i, 3)
            ttk.Label(f, text=ime).grid(row=r, column=c * 2, sticky="e", padx=(6, 2))
            var = tk.StringVar()
            ttk.Entry(f, textvariable=var, width=10).grid(row=r, column=c * 2 + 1)
            self.poza_vars.append(var)
        ttk.Button(f, text="Pročitaj TCP", command=self._procitaj_tcp).grid(row=0, column=6, padx=6)
        ttk.Button(f, text="Idi", command=self._idi_na_pozu).grid(row=1, column=6, padx=6)

        f = self._okvir(okvir, "Pretinci")
        self.kutija_var = tk.StringVar(value="Buffer1")
        self.pos_var = tk.StringVar(value="1")
        ttk.Radiobutton(f, text="Buffer1", value="Buffer1", variable=self.kutija_var).pack(side="left")
        ttk.Radiobutton(f, text="Buffer2", value="Buffer2", variable=self.kutija_var).pack(side="left")
        ttk.Label(f, text="  Pos").pack(side="left")
        ttk.Combobox(f, textvariable=self.pos_var, values=[str(i) for i in range(1, 9)], width=2,
                     state="readonly").pack(side="left")
        ttk.Button(f, text="Iznad (prilaz)", command=lambda: self.u.iznad(
            self.kutija_var.get(), int(self.pos_var.get()))).pack(side="left", padx=4)
        ttk.Button(f, text="Dolje", command=lambda: self.u.dolje(
            self.kutija_var.get(), int(self.pos_var.get()))).pack(side="left")

        f = ttk.Frame(rod)
        f.pack(fill="x", pady=6)
        self.btn_home = ttk.Button(f, text="⌂ HOME", style="Veliki.TButton", command=self.u.home)
        self.btn_home.pack(side="left", padx=(0, 6), ipady=4)
        ttk.Button(f, text="STOP  (Esc)", style="Stop.TButton", command=self.u.stop).pack(
            side="left", fill="x", expand=True, ipady=4)

    # ================================================================== akcije
    def _spoji(self):
        self.v["veza"].set("spajam…")
        self.root.update_idletasks()
        self.u.spoji()

    def _promijeni_nacin(self):
        if not self.u.postavi_nacin(self.nacin_var.get()):
            self.nacin_var.set(self.u.nacin)

    def _promijeni_opcije(self):
        self.u.sustav_rucno = self.sustav_var.get()
        self.u.racun_zakreta = self.racun_var.get()

    def _procitaj_tcp(self):
        tcp = self.u.stanje.tcp
        if tcp is None:
            self.u.poruka("Nema poze TCP-a (simulacija ne radi).", "upozorenje")
            return
        for var, vrijednost in zip(self.poza_vars, tcp):
            var.set(f"{vrijednost:.5f}")

    def _idi_na_pozu(self):
        try:
            p = [float(var.get().replace(",", ".")) for var in self.poza_vars]
        except ValueError:
            self.u.poruka("Poza mora imati 6 brojeva (x, y, z u m; rx, ry, rz u rad).", "upozorenje")
            return
        self.u.idi_na_pozu(p)

    # ================================================================== petlja i prikaz
    def _petlja(self):
        t0 = time.perf_counter()
        try:
            self.u.tick()
            self._osvjezi()
        except Exception as e:  # noqa: BLE001 — sučelje se nikad ne smije srušiti
            self.u.poruka(f"Greška u sučelju: {type(e).__name__}: {e}", "greska", jednom=True)
        trajanje_ms = (time.perf_counter() - t0) * 1000.0
        self.root.after(max(5, int(PERIOD_PROVJERE_MS - trajanje_ms)), self._petlja)

    def _osvjezi(self):
        u, s, v = self.u, self.u.stanje, self.v

        # brzina osvježavanja (puna očitanja u sekundi)
        sad = time.perf_counter()
        if sad - self._hz_t0 >= 1.0:
            self._hz = (u.broj_ocitanja - self._hz_n0) / (sad - self._hz_t0)
            self._hz_t0, self._hz_n0 = sad, u.broj_ocitanja

        if not u.spojen:
            v["veza"].set("nije spojeno — pokreni CoppeliaSim i klikni Spoji")
        elif not s.scena_ok:
            v["veza"].set("spojeno, ali je aktivna KRIVA scena")
        else:
            v["veza"].set(f"spojeno · prikaz {self._hz:4.1f} Hz")
        v["sim"].set(f"{s.opis_simulacije} · t = {s.vrijeme:7.2f} s")
        v["scena"].set(u.put_scene)

        # TCP: dok simulacija ne radi, getTcpUR ne radi — prikaži bar položaj /UR3/tip
        if s.tcp is not None:
            for i in range(3):
                v[f"tcp{i}"].set(mm(s.tcp[i]))
            for i in range(3, 6):
                v[f"tcp{i}"].set(rad(s.tcp[i]))
        else:
            for i in range(3):
                v[f"tcp{i}"].set(mm(s.vrh_baza[i]) if s.vrh_baza else "—")
            for i in range(3, 6):
                v[f"tcp{i}"].set("—")

        for j in range(6):
            kut = s.zglobovi[j] if s.zglobovi else None
            v[f"j{j}"].set("—" if kut is None else f"{kut:7.2f}")

        v["vakuum"].set(da_ne(s.vakuum))
        v["ispuh"].set(da_ne(s.ispuh))
        v["drzi"].set(da_ne(s.drzi))
        v["poklopac"].set(s.poklopac or "—")
        v["dodir"].set(da_ne(s.dodir))
        v["ik"].set(s.ik_status or "—")

        self._osvjezi_r2(s)
        self._osvjezi_mjerenje()

        v["korak"].set(u.korak if u.vrsta_zadatka is not None or u.korak != "—" else "—")
        if u.tim in TIMOVI:
            v["redoslijed"].set("Redoslijed: " + ",  ".join(f"B1 Pos{a} → B2 Pos{b}" for a, b in TIMOVI[u.tim]))
        else:
            v["redoslijed"].set("Odaberi tim (poglavlje 5) prije Starta.")

        self._osvjezi_poruke()
        self._osvjezi_omogucenost()

    def _osvjezi_r2(self, s):
        v = self.v
        if s.tcp is None or s.vrh_user is None:
            for ime in ("sv", "us"):
                for dio in ("izr", "izm", "raz"):
                    v[f"{ime}_{dio}"].set("—")
            return
        parovi = {"sv": (baza_u_svijet(s.tcp), s.vrh_svijet), "us": (baza_u_user(s.tcp), s.vrh_user)}
        for ime, (izracun, izmjereno) in parovi.items():
            v[f"{ime}_izr"].set(" ".join(f"{c * 1000:8.1f}" for c in izracun))
            v[f"{ime}_izm"].set(" ".join(f"{c * 1000:8.1f}" for c in izmjereno))
            razlika = sum((a - b) ** 2 for a, b in zip(izracun, izmjereno)) ** 0.5
            v[f"{ime}_raz"].set(f"{razlika * 1000:6.2f}")

    def _osvjezi_mjerenje(self):
        m = self.u.mjerenje()
        if m is None:
            self.v["mj_baza"].set("— (postavi referencu)")
            self.v["mj_user"].set("")
            return
        d, kut = m
        duljina = sum(c * c for c in d) ** 0.5
        d_user = mat_puta_vek(R_BAZA_U_SVIJET, d)     # isti pomak izražen u osima /User
        self.v["mj_baza"].set(f"baza Δ = ({d[0] * 1000:7.2f}, {d[1] * 1000:7.2f}, {d[2] * 1000:7.2f}) mm   "
                              f"|Δ| = {duljina * 1000:6.2f} mm   zakret = {kut * 57.29578:6.3f}°")
        self.v["mj_user"].set(f"/User Δ = ({d_user[0] * 1000:7.2f}, {d_user[1] * 1000:7.2f}, {d_user[2] * 1000:7.2f}) mm")

    def _osvjezi_poruke(self):
        poruke = self.u.poruke
        if self._prikazano_poruka >= len(poruke):
            return
        self.dnevnik.configure(state="normal")
        for sat, razina, tekst in poruke[self._prikazano_poruka:]:
            self.dnevnik.insert("end", f"{sat}  {tekst}\n", razina)
        self.dnevnik.configure(state="disabled")
        self.dnevnik.see("end")
        self._prikazano_poruka = len(poruke)
        _sat, razina, tekst = poruke[-1]
        self.v["status"].set(tekst)
        self.lbl_status.configure(foreground=BOJE.get(razina, BOJE["info"]))

    def _osvjezi_omogucenost(self):
        u = self.u
        spreman = u.spojen and u.stanje.scena_ok
        self._omoguci(self.okvir_rucni, spreman and u.nacin == RUCNI and u.vrsta_zadatka != AUTO)
        self._omoguci(self.btn_home, spreman and u.nacin == RUCNI and u.vrsta_zadatka != AUTO)
        self._omoguci(self.okvir_auto, spreman and u.nacin == AUTO)
        if spreman and u.nacin == AUTO:
            self._omoguci(self.btn_start, u.zadatak is None)

    def _omoguci(self, widget, da):
        if self._omoguceno.get(str(widget)) == da:
            return
        self._omoguceno[str(widget)] = da
        self._postavi_stanje(widget, da)

    def _postavi_stanje(self, widget, da):
        """Omogući/onemogući tipke, polja i izbornike u okviru (rekurzivno)."""
        if isinstance(widget, ttk.Combobox):
            widget.state(["!disabled", "readonly"] if da else ["disabled"])
        elif isinstance(widget, (ttk.Button, ttk.Entry, ttk.Radiobutton, ttk.Checkbutton)):
            widget.state(["!disabled"] if da else ["disabled"])
        for dijete in widget.winfo_children():
            self._omoguceno.pop(str(dijete), None)     # roditelj je promijenio i dijete
            self._postavi_stanje(dijete, da)
