#!/usr/bin/env python3
# tools_ffi/summarize_deaths.py
#
# Summarize an FFA death trace log (stderr redirect file).
#
# Usage:
#   python3 tools_ffi/summarize_deaths.py <logfile>
#
# Pure standard library, read-only, tolerant of malformed lines.

import sys
from collections import Counter

CAUSE_NAMES = {0: "unknown", 1: "dart", 2: "slash", 3: "pit"}


def parse_kv(text):
    """Parse 'k=v k=v ...' into a dict of str->str. Returns {} on failure."""
    out = {}
    for tok in text.split():
        if "=" not in tok:
            continue
        k, _, v = tok.partition("=")
        if not k:
            continue
        out[k] = v
    return out


def to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: summarize_deaths.py <logfile>\n")
        return 2

    path = argv[1]
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as exc:
        sys.stderr.write("error: cannot read %s: %s\n" % (path, exc))
        return 1

    total_dth = 0
    malformed = 0
    cause_counts = Counter()
    killer_homicide = 0
    killer_suicide = 0
    times = []
    sv_seen = 0
    sv_full = 0
    mydart_counts = Counter()

    last_sv = None

    for raw in lines:
        line = raw.strip()
        if not line:
            continue

        if line.startswith("DTH"):
            fields = parse_kv(line[3:])
            if not fields:
                malformed += 1
                continue

            total_dth += 1

            cause = to_int(fields.get("cause"))
            cause_counts[cause if cause is not None else "malformed"] += 1

            killer = to_int(fields.get("killer"))
            if killer is None:
                malformed += 1
            elif killer >= 0:
                killer_homicide += 1
            else:
                killer_suicide += 1

            t = to_int(fields.get("t"))
            if t is not None:
                times.append(t)

            mydart = to_int(fields.get("mydart"))
            mydart_counts[mydart if mydart is not None else "malformed"] += 1

            if last_sv is None:
                sv_seen += 0  # no DT seen yet for this DTH
            else:
                sv_seen += 1
                if last_sv == 15:
                    sv_full += 1
            last_sv = None
            continue

        if line.startswith("DT"):
            fields = parse_kv(line[2:])
            sv = to_int(fields.get("sv"))
            if sv is None:
                malformed += 1
            else:
                last_sv = sv
            continue

        malformed += 1

    # ---- output ----
    print("DTH total: %d (malformed lines skipped: %d)" % (total_dth, malformed))

    if total_dth:
        cause_parts = []
        for cause in sorted(cause_counts, key=lambda c: (isinstance(c, str), c)):
            n = cause_counts[cause]
            if isinstance(cause, int):
                label = "%d=%s" % (cause, CAUSE_NAMES.get(cause, "?"))
            else:
                label = "malformed"
            cause_parts.append("%s:%d(%.1f%%)" % (label, n, 100.0 * n / total_dth))
        print("cause: " + " ".join(cause_parts))
    else:
        print("cause: (no data)")

    print("killer: homicide(>=0)=%d suicide/env(<0)=%d" % (killer_homicide, killer_suicide))

    if times:
        print("death t: min=%d max=%d mean=%.2f" % (min(times), max(times), sum(times) / len(times)))
    else:
        print("death t: (no data)")

    if sv_seen:
        print("last DT sv==15: %d/%d (%.1f%%)" % (sv_full, sv_seen, 100.0 * sv_full / sv_seen))
    else:
        print("last DT sv==15: (no preceding DT)")

    if mydart_counts:
        dart_parts = []
        for val in sorted(mydart_counts, key=lambda v: (isinstance(v, str), v)):
            dart_parts.append("%s:%d" % (val, mydart_counts[val]))
        print("mydart: " + " ".join(dart_parts))
    else:
        print("mydart: (no data)")

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
