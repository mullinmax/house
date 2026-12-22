#!/usr/bin/env python3
"""Builds every generated model file from model/config.toml, in the order they depend on each other:

    python3 model/build.py

writes site/models/house.json, site/models/equipment.json, site/models/bom.json and docs/hvac-bom.md / .csv.
None of these are committed (12/12/2026): they are rebuilt here, by every GitHub Action that needs them and by the
Pages deploy, so two branches can never conflict on them. Run this after a fresh clone or a merge, before opening
the walkthrough locally or running any tool that reads site/models/*.json.

make_house.py reads the last equipment.json (duct and pipe holes through plates and the attic deck) and
make_equipment.py reads house.json (rooms, partitions), so the pair runs twice. From nothing the second pass lands
on the same bytes as a long lived checkout; --check proves that by running a third pass and comparing.
"""
import hashlib, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUTS = ["site/models/house.json", "site/models/equipment.json"]


def run(script):
    r = subprocess.run([sys.executable, os.path.join(HERE, script)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        sys.stdout.write(r.stdout)
        sys.stderr.write(r.stderr)
        sys.exit(f"model/build.py: {script} failed")


def digest():
    return [hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() for p in OUTS]


for _ in range(2):
    run("make_house.py")
    run("make_equipment.py")
    run("make_wiring.py")       # planned branch circuit cables, added to equipment.json under "wiring"
if "--check" in sys.argv:
    before = digest()
    run("make_house.py")
    run("make_equipment.py")
    run("make_wiring.py")
    if digest() != before:
        sys.exit("model/build.py: house.json and equipment.json did not settle after two passes")
run("make_bom.py")
print("built " + ", ".join(OUTS + ["site/models/bom.json", "docs/hvac-bom.md", "docs/hvac-bom.csv"]))
