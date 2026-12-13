"""PR1 · Aplikacija za upravljanje robotom UR3 (Uvod u robotiku, RC1 Industrijska robotika).

Pokretanje (CoppeliaSim Edu 4.9 otvoren, aktivna kartica 'Industrijska robotika - projekt'):
    python main.py
    python main.py --tim "3RP1 T1"
Bez CoppeliaSim-a, samo za razvoj sučelja (lažni simulator iz tests/):
    python main.py --demo
"""

import argparse
import sys

from ur3app.polozaji import TIMOVI
from ur3app.upravljac import Upravljac
from ur3app.veza import Veza


def main():
    ap = argparse.ArgumentParser(description="Upravljanje robotom UR3 u CoppeliaSim-u (ZMQ Remote API).")
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=23000)
    ap.add_argument("--tim", choices=list(TIMOVI), help='grupa i tim, npr. "3RP1 T1" (poglavlje 5)')
    ap.add_argument("--demo", action="store_true",
                    help="bez CoppeliaSim-a: lažni simulator (samo za isprobavanje sučelja)")
    args = ap.parse_args()

    try:
        import tkinter as tk
    except ImportError:
        sys.exit("Ovaj Python nema tkinter. macOS + Homebrew: brew install python-tk@3.12 "
                 "(ili Python s python.org); Windows: instalacija s python.org ima tkinter.")
    from ur3app.sucelje import Sucelje

    if args.demo:
        from tests.lazni_sim import LazniSim
        veza = Veza(sim=LazniSim(brzina=5.0))
    else:
        veza = Veza(args.host, args.port)

    upravljac = Upravljac(veza, tim=args.tim)
    root = tk.Tk()
    Sucelje(root, upravljac)
    root.mainloop()


if __name__ == "__main__":
    main()
