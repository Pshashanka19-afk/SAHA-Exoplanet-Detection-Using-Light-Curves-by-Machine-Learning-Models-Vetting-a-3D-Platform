# EXO-SCOPE Dataset Collection Report

**Generated:** 2026-12-01 11:25 UTC  
**Project:** EXO-SCOPE: Evidence-Driven Exoplanet Candidate Detection and Vetting Platform  
**Data Sources:** NASA MAST Archive (via `lightkurve`), NASA Exoplanet Archive TAP API (`cumulative`, `k2pandc`, `toi`)

---

## 1. Mission-Wise Summary

| Mission | Unique Targets Selected | Unique Targets Downloaded & Validated | Observations (Valid / Total) | FITS Files | CSV Files | Total Data Points | Failed Targets | Replaced Candidates | Data Availability |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| KEPLER | 12 | 12 | 36 / 36 | 36 | 36 | 85,416 | 0 | 0 | Verified & Available (>=10) |
| K2 | 12 | 12 | 14 / 14 | 14 | 14 | 164,555 | 0 | 0 | Verified & Available (>=10) |
| TESS | 12 | 12 | 35 / 35 | 35 | 35 | 650,144 | 0 | 0 | Verified & Available (>=10) |
| **TOTAL** | **36** | **36** | **85 / 85** | **85** | **85** | **900,115** | **0** | **0** | **PASS** |

### Classification Diversity (Unique Targets Validated)

| Mission | Confirmed Planet | Planet Candidate | False Positive | Total Unique Targets |
|---|---:|---:|---:|---:|
| KEPLER | 5 | 3 | 4 | 12 |
| K2 | 5 | 3 | 4 | 12 |
| TESS | 5 | 3 | 4 | 12 |

---

## 2. Target List

Each row below represents one **unique astronomical target star** (multiple quarters/campaigns/sectors are grouped per target).

| Mission | Target ID | Target Name | Classification | Source | Obs Count | Sectors / Quarters / Campaigns | Download Status | Saved CSV Files |
|---|---|---|---|---|---:|---|---|---|
| KEPLER | `KIC 10666592` | Kepler-2 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_10666592_q00_Kepler_lc.csv, kepler_KIC_10666592_q01_Kepler_lc.csv, kepler_KIC_10666592_q02_Kepler_lc.csv` |
| KEPLER | `KIC 11446443` | Kepler-1 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_11446443_q00_Kepler_lc.csv, kepler_KIC_11446443_q01_Kepler_lc.csv, kepler_KIC_11446443_q02_Kepler_lc.csv` |
| KEPLER | `KIC 9941662` | Kepler-13 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_9941662_q00_Kepler_lc.csv, kepler_KIC_9941662_q01_Kepler_lc.csv, kepler_KIC_9941662_q02_Kepler_lc.csv` |
| KEPLER | `KIC 11359879` | Kepler-15 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 1, Quarter 2, Quarter 3 | Downloaded & Validated | `kepler_KIC_11359879_q01_Kepler_lc.csv, kepler_KIC_11359879_q02_Kepler_lc.csv, kepler_KIC_11359879_q03_Kepler_lc.csv` |
| KEPLER | `KIC 6922244` | Kepler-8 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_6922244_q00_Kepler_lc.csv, kepler_KIC_6922244_q01_Kepler_lc.csv, kepler_KIC_6922244_q02_Kepler_lc.csv` |
| KEPLER | `KIC 10295951` | K01154.01 | Planet Candidate (`CANDIDATE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_10295951_q00_Kepler_lc.csv, kepler_KIC_10295951_q01_Kepler_lc.csv, kepler_KIC_10295951_q02_Kepler_lc.csv` |
| KEPLER | `KIC 12105051` | K00141.01 | Planet Candidate (`CANDIDATE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 1, Quarter 2, Quarter 3 | Downloaded & Validated | `kepler_KIC_12105051_q01_Kepler_lc.csv, kepler_KIC_12105051_q02_Kepler_lc.csv, kepler_KIC_12105051_q03_Kepler_lc.csv` |
| KEPLER | `KIC 10319385` | K01169.01 | Planet Candidate (`CANDIDATE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_10319385_q00_Kepler_lc.csv, kepler_KIC_10319385_q01_Kepler_lc.csv, kepler_KIC_10319385_q02_Kepler_lc.csv` |
| KEPLER | `KIC 10002261` | K00959.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_10002261_q00_Kepler_lc.csv, kepler_KIC_10002261_q01_Kepler_lc.csv, kepler_KIC_10002261_q02_Kepler_lc.csv` |
| KEPLER | `KIC 8801343` | K01247.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_8801343_q00_Kepler_lc.csv, kepler_KIC_8801343_q01_Kepler_lc.csv, kepler_KIC_8801343_q02_Kepler_lc.csv` |
| KEPLER | `KIC 10657664` | K00964.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_10657664_q00_Kepler_lc.csv, kepler_KIC_10657664_q01_Kepler_lc.csv, kepler_KIC_10657664_q02_Kepler_lc.csv` |
| KEPLER | `KIC 6359798` | K01121.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive KOI Cumulative Table (cumulative) | 3 | Quarter 0, Quarter 1, Quarter 2 | Downloaded & Validated | `kepler_KIC_6359798_q00_Kepler_lc.csv, kepler_KIC_6359798_q01_Kepler_lc.csv, kepler_KIC_6359798_q02_Kepler_lc.csv` |
| K2 | `EPIC 205904628` | K2-167 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 3 | Downloaded & Validated | `k2_EPIC_205904628_c03_K2_lc.csv` |
| K2 | `EPIC 220383386` | K2-96 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 8 | Downloaded & Validated | `k2_EPIC_220383386_c08_K2_lc.csv` |
| K2 | `EPIC 248777106` | K2-234 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 2 | Campaign 14 | Downloaded & Validated | `k2_EPIC_248777106_c14_K2_lc.csv, k2_EPIC_248777106_c14_K2_2_lc.csv` |
| K2 | `EPIC 201437844` | K2-109 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 102 | Downloaded & Validated | `k2_EPIC_201437844_c102_K2_lc.csv` |
| K2 | `EPIC 251279430` | K2-312 b | Confirmed Planet (`CONFIRMED`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 16 | Downloaded & Validated | `k2_EPIC_251279430_c16_K2_lc.csv` |
| K2 | `EPIC 211993818` | EPIC 211993818.01 | Planet Candidate (`CANDIDATE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 2 | Campaign 18, Campaign 5 | Downloaded & Validated | `k2_EPIC_211993818_c05_K2_lc.csv, k2_EPIC_211993818_c18_K2_lc.csv` |
| K2 | `EPIC 201534540` | EPIC 201534540.01 | Planet Candidate (`CANDIDATE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 1 | Downloaded & Validated | `k2_EPIC_201534540_c01_K2_lc.csv` |
| K2 | `EPIC 203623230` | EPIC 203623230.01 | Planet Candidate (`CANDIDATE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 2 | Downloaded & Validated | `k2_EPIC_203623230_c02_K2_lc.csv` |
| K2 | `EPIC 204760247` | EPIC 204760247.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 2 | Downloaded & Validated | `k2_EPIC_204760247_c02_K2_lc.csv` |
| K2 | `EPIC 204165788` | EPIC 204165788.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 2 | Downloaded & Validated | `k2_EPIC_204165788_c02_K2_lc.csv` |
| K2 | `EPIC 211964025` | EPIC 211964025.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 16 | Downloaded & Validated | `k2_EPIC_211964025_c16_K2_lc.csv` |
| K2 | `EPIC 211082420` | EPIC 211082420.01 | False Positive (`FALSE POSITIVE`) | NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc) | 1 | Campaign 4 | Downloaded & Validated | `k2_EPIC_211082420_c04_K2_lc.csv` |
| TESS | `TIC 283722336` | TOI-1469.01 | Confirmed Planet (`KP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 17, Sector 24, Sector 57 | Downloaded & Validated | `tess_TIC_283722336_s17_SPOC_lc.csv, tess_TIC_283722336_s24_SPOC_lc.csv, tess_TIC_283722336_s57_SPOC_lc.csv` |
| TESS | `TIC 136916387` | TOI-2011.01 | Confirmed Planet (`KP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 12, Sector 38, Sector 65 | Downloaded & Validated | `tess_TIC_136916387_s12_SPOC_lc.csv, tess_TIC_136916387_s38_SPOC_lc.csv, tess_TIC_136916387_s65_SPOC_lc.csv` |
| TESS | `TIC 261136679` | TOI-144.01 | Confirmed Planet (`CP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 01, Sector 04, Sector 08 | Downloaded & Validated | `tess_TIC_261136679_s01_SPOC_lc.csv, tess_TIC_261136679_s04_SPOC_lc.csv, tess_TIC_261136679_s08_SPOC_lc.csv` |
| TESS | `TIC 332064670` | TOI-1773.01 | Confirmed Planet (`KP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 21, Sector 44, Sector 46 | Downloaded & Validated | `tess_TIC_332064670_s21_SPOC_lc.csv, tess_TIC_332064670_s44_SPOC_lc.csv, tess_TIC_332064670_s46_SPOC_lc.csv` |
| TESS | `TIC 188768068` | TOI-1462.01 | Confirmed Planet (`CP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 17, Sector 20, Sector 24 | Downloaded & Validated | `tess_TIC_188768068_s17_SPOC_lc.csv, tess_TIC_188768068_s20_SPOC_lc.csv, tess_TIC_188768068_s24_SPOC_lc.csv` |
| TESS | `TIC 427320001` | TOI-2112.01 | Planet Candidate (`PC`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 52, Sector 57, Sector 58 | Downloaded & Validated | `tess_TIC_427320001_s52_SPOC_lc.csv, tess_TIC_427320001_s57_SPOC_lc.csv, tess_TIC_427320001_s58_SPOC_lc.csv` |
| TESS | `TIC 85031598` | TOI-1684.01 | Planet Candidate (`PC`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 19, Sector 59, Sector 73 | Downloaded & Validated | `tess_TIC_85031598_s19_SPOC_lc.csv, tess_TIC_85031598_s59_SPOC_lc.csv, tess_TIC_85031598_s73_SPOC_lc.csv` |
| TESS | `TIC 293617835` | TOI-1719.01 | Planet Candidate (`PC`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 20, Sector 21, Sector 47 | Downloaded & Validated | `tess_TIC_293617835_s20_SPOC_lc.csv, tess_TIC_293617835_s21_SPOC_lc.csv, tess_TIC_293617835_s47_SPOC_lc.csv` |
| TESS | `TIC 297967252` | TOI-1025.01 | False Positive (`FP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 09, Sector 10, Sector 35 | Downloaded & Validated | `tess_TIC_297967252_s09_SPOC_lc.csv, tess_TIC_297967252_s10_SPOC_lc.csv, tess_TIC_297967252_s35_SPOC_lc.csv` |
| TESS | `TIC 458856474` | TOI-1978.01 | False Positive (`FP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 36, Sector 37, Sector 63 | Downloaded & Validated | `tess_TIC_458856474_s36_SPOC_lc.csv, tess_TIC_458856474_s37_SPOC_lc.csv, tess_TIC_458856474_s63_SPOC_lc.csv` |
| TESS | `TIC 354006740` | TOI-1665.01 | False Positive (`FP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 2 | Sector 59, Sector 73 | Downloaded & Validated | `tess_TIC_354006740_s59_TESS_SPOC_lc.csv, tess_TIC_354006740_s73_TESS_SPOC_lc.csv` |
| TESS | `TIC 20182165` | TOI-1830.01 | False Positive (`FP`) | NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG) | 3 | Sector 23, Sector 24, Sector 50 | Downloaded & Validated | `tess_TIC_20182165_s23_SPOC_lc.csv, tess_TIC_20182165_s24_SPOC_lc.csv, tess_TIC_20182165_s50_SPOC_lc.csv` |

---

## 3. Data Limitations & Cross-Mission Considerations

- **Retained Quality Flags & Missing Values:** Across all validated files, **96,001** cadences carry non-zero `QUALITY` bitmasks, **587,036** NaN cells exist across columns (including **39,782** cadences with `NaN` timestamps from telemetry/downlink gaps), **0** infinite values were found, and **0** finite duplicate timestamps were observed. Per scientific preservation policy, **no quality-flagged points were stripped during raw conversion** so downstream preprocessing (`wotan` biweight detrending + quality bitmask filtering) remains fully controllable and reproducible.
- **Different Time Formats & Zero Points:** Kepler and K2 timestamps are in **BKJD** (`BJD - 2454833.0`), whereas TESS timestamps are in **BTJD** (`BJD - 2457000.0`). Models or ephemeris calculators mixing missions must convert to a common BJD reference before cross-mission epoch alignment.
- **Different Cadence Regimes:** Kepler long-cadence observations use ~1765–1800 s (29.4 min) integrations, K2 standard cadence uses ~1800 s, and TESS SPOC observations use ~120 s (2-min) or FFI cadences (~600–1800 s). Phase-folded binning or duration-scaled transit windows must account for exposure smearing differences.
- **Inconsistent Data Products & Flux Columns Across Missions:** Kepler SOC and TESS SPOC FITS files provide both `SAP_FLUX` and `PDCSAP_FLUX` (with `PDCSAP_FLUX_ERR` and `QUALITY`), whereas K2 observations vary by pipeline (`K2` official vs. HLSP products like `EVEREST`/`K2SFF` which may expose `FLUX`/`FCOR` without identical `PDCSAP_FLUX` columns). Our manifest explicitly records `flux_column_used` and `author` per observation.
- **Instrumental Noise & Observation Gaps:** Kepler quarter rolls, K2 thruster-firing roll systematics (~6-hour sawtooth), and TESS Earth-shine/data-downlink mid-sector gaps introduce non-stationary trends and gaps. Downstream detrending must use outlier-robust filters (e.g., sliding Tukey biweight `cval=5.0`) to prevent transit depth erosion.
- **Candidate & False-Positive Labels:** Targets labeled `Planet Candidate` (`CANDIDATE`/`PC`) are *not* confirmed planets and should be excluded from supervised binary ground-truth labels (`1` vs `0`) unless explicitly used for inference/prioritization.

---

## 4. Final Verification

- **KEPLER:** **12** unique validated targets (minimum required: 10) across 36 observations — **[PASS]**
- **K2:** **12** unique validated targets (minimum required: 10) across 14 observations — **[PASS]**
- **TESS:** **12** unique validated targets (minimum required: 10) across 35 observations — **[PASS]**

**CONFIRMED:** Minimum target requirement of >= 10 unique targets per mission (>= 30 total unique targets with downloaded and validated FITS/CSV light curves) **HAS BEEN ACHIEVED**.
