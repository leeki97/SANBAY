# FogPhysics v2 (SANBAY web V10), 24 Dec 2026

## Method and deployment domain
22 per-station profiles, 17 Copernicus DEM samples per location (center,
8 directions each at 5 and 15 km). Physically motivated parameterization,
not fitted physics at every site. Use VPD (Magnus), T–Td, wind, nighttime,
cooling rate, shelter, terrain-facing wind, precipitation, skin temperature,
prior accumulated rain and cloud/PBL evidence. Inference uses only existing
NWP and stored coefficients. No recurring METAR requirement.

Use named IFS, ICON, GFS visibility votes over consecutive hours, blend inverse
visibility (optical extinction proxy; aviation prevailing visibility is not
exact MOR), not a retrieved droplet population. For crossing 3/1 km require
two models and physical support in consecutive hours, stronger saturation or
precipitation evidence for 1 km. A contradictory member blocks crossing.
Within-category consensus cannot cross the 3/1 km floor. VVTX-only December
MOS uses fixed logistic score and median training-event visibility 2200 m as
a conditional correction; never predicts <1 km on this basis. Its score is
not a calibrated probability. Existing VVTX/VVTH historical MOS is retained.

Cloud ceiling: retain existing conditional BKN/OVC/VV numeric estimate;
cloud fraction, LCL, NWP bases and 850-hPa RH provide risk, not a newly
invented numeric ceiling. New strong <3000-ft flags on observed sites
are restricted to VVCI; new strong <1000-ft flags are held on all 8 observed
sites because the archive did not support sufficient skill. Other sites:
experimental physics-only, not METAR-validated. Strict inequalities.
Live application within 0–48 hours of NWP receipt and only future times.
Do not use as standalone operational aviation guidance.

## Retrospective validation
Reference: baseline SANBAY V9, current coefficients and archived NWP inputs.
88 station runs (22 x 4 archived cycles: Dec 15 06, 17 12, 19 00, 22 00 UTC)
with matching grids, plus 2 VVTX cycles (Dec 20, 23 00 UTC) and 12 VVTH
archived external single-run forecasts (8h assumed availability buffer).
102 station-runs, 22,464 rows, 4,764 evaluated future forecast hours,
51 numerical changes (40 new <3km, none new <1km); 0 execution errors.
Changes in 4 airports: VVTX 40, VVCA 8, VVBH 2, VVMC 1. These are time/run
pairs, not unique weather events. Repeated observed hours across runs possible.
Current production refresh separately checked.

Observation sources: user's VVTX December and VVTH October–December METAR
PDFs; historical hourly IEM archive (VVNB,VVCI,VVDN,VVCR,VVTS,VVCT), AWC
supplement where available. Exact valid-hour matching. Visibility capped 10km,
ceiling lowest BKN/OVC/VV or known clear above threshold; unknown excluded.
No METAR at the other 14 airports. This is retrospective with current
coefficients and partly development data, not a prospective blind trial.

Counts (event hits, false alarms, misses); equal pairs and strict thresholds:
| metric | pairs | V9 | V10 |
|---|---:|---|---|
| vis <3000m | 1868 | 7,125,41 | 21,141,27 |
| vis <1000m | 1868 | 0,26,1 | 0,26,1 |
| ceiling <3000ft | 1823 | 276,366,151 | 282,366,145 |
| ceiling <1000ft | 1823 | 0,0,52 | 0,0,52 |

Overall visibility MAE 1934→1933 m. This is not evidence of broad improvement.
VVCI adds six true ceiling hits and zero false alarms. Some baseline false
alarms remain. Rare <1km and <1000ft performance not demonstrated; do not
infer safety or reliability from engineering tests or generic profile checks.

VVTX fixed balanced logistic model C=1: fit 93 pairs, 14 events, two early
cycles; train hits/false/misses 0/0/14 -> 10/16/4, MAE 1414->1501 m.
Development holdout (used to explore alternatives, NOT blind) 91 pairs:
0/0/9 -> 4/0/5, MAE 1240->1126 m.
Two subsequently retrieved cycles (not fitted or used for recipe selection),
67 pairs, six event-hours: unchanged 0/0/6, MAE 891 m. Valid hours overlap
some earlier forecasts, so not independent weather events. No claim of
verified generalizable improvement; retained as narrow conditional December
research correction. Revisit with more independent events and seasons.
