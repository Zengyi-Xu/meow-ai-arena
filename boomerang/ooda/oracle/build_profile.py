#!/usr/bin/env python3
import argparse
import hashlib
from pathlib import Path

PROFILES = {
    "v7": {
        "OODA_VFIX_DEFAULT": "2",
        "OODA_PITKICK_DEFAULT": "150000",
        "OODA_COVER_DEFAULT": "50",
    },
    "recover": {
        "OODA_VFIX_DEFAULT": "2",
        "OODA_PITKICK_DEFAULT": "150000",
        "OODA_COVER_DEFAULT": "50",
        "OODA_FREE_D_DEFAULT": "5000",
        "OODA_COVER_FREE_DEFAULT": "50",
        "OODA_FREE_LEAD_DEFAULT": "0",
        "OODA_FREE_RECOVERY_DEFAULT": "2",
    },
}


def main():
    parser = argparse.ArgumentParser(description="Generate a self-contained official-check player from the current source.")
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--est-now", type=int)
    parser.add_argument("--dash-threat", type=int)
    args = parser.parse_args()
    defines = dict(PROFILES[args.profile])
    if args.est_now is not None:
        defines["OODA_EST_NOW_DEFAULT"] = str(args.est_now)
    if args.dash_threat is not None:
        defines["OODA_DASH_THREAT_DEFAULT"] = str(args.dash_threat)
    source = Path(__file__).resolve().parent.parent / "player.cpp"
    text = source.read_text(encoding="utf-8")
    header = "".join(f"#define {key} {value}\n" for key, value in defines.items())
    result = header + text
    out = Path(args.out)
    out.write_text(result, encoding="utf-8")
    print(f"{args.profile}: {out} sha256={hashlib.sha256(result.encode()).hexdigest()}")


if __name__ == "__main__":
    main()
