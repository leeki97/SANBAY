# VVTX historical model-only calibration

This postprocess applies at VVTX after existing station and PBL calibration and before product diagnostics. It is the base forecast adjustment, not a real-time observation nowcast. It needs only valid model predictors. It runs on normal current publications in December, up to 48 hours after model capture, excluding elapsed forecast targets; it does not apply when explicitly recalculating an archival cycle.

## Separation of estimates
- The numerical visibility estimate is adjusted by a bounded, regularized conditional residual in surface temperature, dew-point depression and pressure. Do not cross the existing 3 km or 10 km bands into unverified low visibility. Preserve directly reported model values, missing values and previously modeled low visibility. The gate excludes out-of-domain input and thunder.
- BKN/OVC height in feet AGL is a conditional numerical MOS estimate, separate from the existing cloud-base estimate. Use modeled deck evidence and QC; lack of a numerical ceiling means insufficient evidence, not clear skies. Retain very low modeled ceilings and the 3,000 ft indication. The original MOS estimate remains available in details.
- No live METAR is required; optional real-time METAR nowcast remains separate.
- Verification uses matched METAR and archived NWP predictions, captures strictly before targets, chronological holdout, group-weighted training and date blocks; missing values and unknown cloud states are never treated as clear. Private observations and verification results are not committed. Run unit tests before publication.
- These are site/month-limited estimates, not an official METAR or TAF. Performance for severe new fog and extremely low deck events is not established; no unsupported threshold crossing is enabled. Revalidate prospectively before expanding the domain.
