# VVTX METAR nowcast

This short-range observational product is presented separately from the model. It is not an operational flight decision tool.

- Use prevailing visibility from a current same-station METAR or explicit manual input; 9999 means at least 10 km. Do not use RVR.
- Use numeric ceiling only with explicit lowest BKN/OVC input, in feet AGL. Do not infer ceiling from FEW/SCT, CAVOK, VV or missing reports. The existing MOS ceiling estimate is distinct from estimated cloud base.
- For a future target at most 60 minutes after the report, carry forward the observed value. Preserve a lower model indication when visibility is below 3 km or ceiling below 1,000 ft. Exclude missing, invalid, future or stale observations.
- The model forecast is not overwritten. Do not extrapolate observational persistence to longer horizons; it cannot predict newly forming fog or rapid clearing.
- `panel/test_vvtx_nowcast.js` checks boundaries, freshness, rendering and unchanged model values.
- `node panel/verify_vvtx_metar.js /private/matched.json cutoff_ISO_timestamp` evaluates matched observations and archived predictions with chronological separation. Input schema is documented in the script. Use NWP runs available at issue (not target), exclude unknown cloud states, and report both numerical error and threshold hits/misses/false alarms. Do not commit private observation data or derived validation results.
- Revalidate on independent episodes across seasons before considering any replacement of primary forecasts.
