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



## VVTX-only drizzle/drying correction (25 December 2026)

A user observation at VVTX reported slight drizzle and 10 km visibility from
07:00 local time on 25 December (not an independently authenticated METAR
series). The actual archived pre-event run captured 03:15 local predicted
2,200 m at 07:00–11:00 even as RH decreased, T–Td increased and the named models
forecast good visibility. The archived run captured 07:15 had 2,200 m at 08:00;
its raw IFS value was 8,680 m and GFS was at least 10 km. Exact replay of
the existing FogPhysics stage reproduced all 240/240 stored visibility values
for each run before modification.

Revision `vvtx-drizzle-drying-v1` retains the existing diagnostic key
`fog-physics-v2` but changes the VVTX worker product version. It vetoes the
local 2,200 m MOS target only for a December daylight, QC-passing drying
transition (T–Td >=2.5 C, RH <=85.5%, no worsening moisture gradient,
two same named models >=5 km now and >=4 km previously, no model fog,
convection, freezing precipitation, or independent low-visibility vote).
A model code 51 with <=0.3 mm/h can veto the collapse; this is NOT a
measured drizzle-intensity rule. If current precipitation <=0.1 mm/h and
both previous/current named models >=5 km, recover no further than the
lower current named-model visibility (capped 10 km), **only** when the
local MOS would otherwise have imposed 2,200 m. Never raise a baseline
below 3 km, override an independent extinction reduction, or modify
cloud, precipitation, wind or any other airport. No recurring METAR.

Replay: 03:15 archived run, 07:00 2,200 -> 4,086 m (no upward recovery
because the previous IFS value was 4,880 m and current precipitation 0.2 mm);
08:00 2,200 -> 10,000 m (both named members >=10 km). 07:15 archived run,
08:00 2,200 -> 8,680 m. These are retrospective comparisons, not rewritten
observations, and the 07:00 forecast remains below the reported 10 km.

Regression: replayed 18 archived raw station inputs captured Dec 15–21
with current site/PBL/historical coefficients (PBL skipped when old cycle
metadata unavailable, as production does); no regional grid supplied,
equal baseline for both variants. Exact valid-hour match using the user's
December CSV, 753 forecast/observation pairs, 145 unique observed hours.
All 753 unchanged; capped MAE 1,038.4 m both versions. Strict <3 km
hits/false alarms/misses 54/69/37 both; no <1 km observed events in this
subset. This contains development data and repeated valid hours, not an
independent blind validation. No new empirical evidence of <1 km skill.
Synthetic tests retain model-supported <1 km events and protect existing
low visibility, missing/member-disagreement, saturated, freezing,
convection and stronger-precipitation cases. The revision is narrowly
conditional, not a universal upward correction or an aviation decision aid.
