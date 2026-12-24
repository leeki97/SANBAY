"""Compare independent archived baseline and candidate forecasts against METAR.

Input CSV: icao,issued_at,valid_at,observed_at,observed_m,baseline_m,candidate_m
One row per airport/target/issue, exactly matched across versions; missing forecast
cells are empty. All dates must include timezone. 9999/CAVOK observed is encoded
as 10000; visibility >=10 km is right-censored. Only use the held-out period and
forecast snapshots actually available as of issued_at. No model fitting.
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from datetime import datetime


def time(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.utcoffset() is None:
        raise ValueError("timestamps require timezone")
    return dt


def number(value):
    if value == "":
        return None
    v = float(value)
    if not math.isfinite(v) or not 0 <= v <= 200000:
        raise ValueError("invalid visibility")
    return min(v, 10000)


def read(file):
    seen = set()
    for r in csv.DictReader(file):
        issued, target, observed = map(time, (r["issued_at"], r["valid_at"], r["observed_at"]))
        lead = (target-issued).total_seconds()/3600
        if lead <= 0 or abs((observed-target).total_seconds()) > 1800 or observed <= issued:
            raise ValueError("invalid forecast chronology or METAR alignment")
        airport = r["icao"].strip().upper()
        if len(airport) != 4 or not airport.isalpha():
            raise ValueError("invalid ICAO")
        key = (airport, issued, target)
        if key in seen:
            raise ValueError("duplicate forecast pair")
        seen.add(key)
        obs = number(r["observed_m"])
        if obs is None:
            continue
        if obs == 9999:
            obs = 10000
        yield airport, lead, obs, number(r["baseline_m"]), number(r["candidate_m"])


def div(a,b):
    return round(a/b, 5) if b else None


def scores(pairs):
    out = {"n": len(pairs), "mae_capped_m": div(sum(abs(p-o) for o,p in pairs),len(pairs)),
           "bias_capped_m": div(sum(p-o for o,p in pairs),len(pairs)), "thresholds": {}}
    for threshold in (500,1000,3000,5000):
        h = sum(o<threshold and p<threshold for o,p in pairs)
        m = sum(o<threshold and p>=threshold for o,p in pairs)
        f = sum(o>=threshold and p<threshold for o,p in pairs)
        c = len(pairs)-h-m-f
        out["thresholds"][str(threshold)] = {"hits":h,"misses":m,"false_alarms":f,"correct_negatives":c,
                                            "POD":div(h,h+m),"FAR":div(f,h+f),"CSI":div(h,h+m+f)}
    return out


def compare(rows):
    groups = defaultdict(list)
    for airport, lead, obs, baseline, candidate in rows:
        band = "0–6h" if lead<=6 else "6–24h" if lead<=24 else "24–72h" if lead<=72 else ">72h"
        for k in ("all",airport,band,airport+"/"+band):
            groups[k].append((obs,baseline,candidate))
    result = {}
    for group, samples in sorted(groups.items()):
        common = [(o,b,c) for o,b,c in samples if b is not None and c is not None]
        result[group] = {"observed_cases":len(samples),
                         "baseline_available":sum(b is not None for o,b,c in samples),
                         "candidate_available":sum(c is not None for o,b,c in samples),
                         "common_cases":len(common),
                         "baseline":scores([(o,b) for o,b,c in common]),
                         "candidate":scores([(o,c) for o,b,c in common])}
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv")
    args=parser.parse_args()
    with open(args.csv, newline="", encoding="utf-8-sig") as f:
        print(json.dumps(compare(read(f)),ensure_ascii=False,indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
