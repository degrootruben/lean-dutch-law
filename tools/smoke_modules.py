#!/usr/bin/env python3
"""Print the Lean modules for a smoke build: NlLaw.Basic plus the check modules that hold the
theorems of a few key regelingen (Lake builds the data modules they import).

  python3 -I tools/smoke_modules.py [BWB ids...] | xargs lake build

Default: Grondwet, BW Boek 3, BW Boek 5, Awb, Wetboek van Strafrecht.
"""
import csv, gzip, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT = ["BWBR0001840",  # Grondwet
           "BWBR0005291",  # Burgerlijk Wetboek Boek 3
           "BWBR0005288",  # Burgerlijk Wetboek Boek 5
           "BWBR0005537",  # Algemene wet bestuursrecht
           "BWBR0001854"]  # Wetboek van Strafrecht
ids = sys.argv[1:] or DEFAULT
mods, seen = set(), set()
with gzip.open(os.path.join(ROOT, "results", "theorems.csv.gz"), "rt", newline="") as f:
    for row in csv.DictReader(f):
        bwb = row["theorem"].split("_")[1]   # r_<BWB id>_<class>_<ctx>_<n>_<kind>
        if bwb in ids:
            mods.add(row["module"])
            seen.add(bwb)
if set(ids) - seen:
    sys.exit(f"no check module holds theorems for {sorted(set(ids) - seen)}")
print("\n".join(["NlLaw.Basic"] + [f"NlLaw.C.{m}" for m in sorted(mods)]))
