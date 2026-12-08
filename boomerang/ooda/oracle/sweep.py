#!/usr/bin/env python3
"""Sweep env-var configs over a fixed fixture and print win rates."""
import os, subprocess, sys, itertools, json
from pathlib import Path

HERE = Path(__file__).resolve().parent
seeds = sys.argv[1] if len(sys.argv) > 1 else "21001-21005,21501-21505"
sim = sys.argv[2] if len(sys.argv) > 2 else "./sim2"

CONFIGS = [
    ("base", {}),
    ("dash40k", {"OODA_DASH_PEN": "40000"}),
    ("dash15k", {"OODA_DASH_PEN": "15000"}),
    ("blk15k", {"OODA_BLOCK_THR": "15000"}),
    ("blk40k", {"OODA_BLOCK_THR": "40000"}),
    ("pref4400", {"OODA_PREF": "4400"}),
    ("pref5200", {"OODA_PREF": "5200"}),
    ("ndir16", {"OODA_NDIR": "16"}),
    ("ndir18", {"OODA_NDIR": "18"}),
    ("H22", {"OODA_H": "22"}),
    ("bud12k", {"OODA_BUDGET": "12000"}),
    ("push15k", {"OODA_PUSH": "15000"}),
]

for name, cfg in CONFIGS:
    env = dict(os.environ, **cfg)
    r = subprocess.run([sys.executable, str(HERE / "fixture.py"), sim, "--seeds", seeds,
                        "--workers", "7"], capture_output=True, text=True, env=env)
    line = [l for l in r.stdout.splitlines() if l.startswith("total")]
    print(f"{name:10s} {line[0] if line else 'FAIL ' + r.stderr[:80]}", flush=True)
