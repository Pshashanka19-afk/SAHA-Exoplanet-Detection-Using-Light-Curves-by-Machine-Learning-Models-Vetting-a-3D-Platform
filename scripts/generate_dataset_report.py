"""Step 6: Generate the formal DATASET_COLLECTION_REPORT.md summary."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from pipeline_utils import (
    MANIFESTS_DIR,
    MISSIONS,
    PROJECT_ROOT,
    SUMMARY_DIR,
    load_json,
    setup_logger,
)

logger = setup_logger("generate_dataset_report")


def generate_report() -> str:
    """Build DATASET_COLLECTION_REPORT.md from manifests and validation outputs."""
    manifest_path = MANIFESTS_DIR / "dataset_manifest.json"
    selected_path = MANIFESTS_DIR / "selected_targets.json"
    replaced_path = MANIFESTS_DIR / "replaced_targets.json"
    validation_path = SUMMARY_DIR / "validation_results.json"

    if not manifest_path.exists() or not validation_path.exists():
        raise FileNotFoundError(
            "Manifest or validation_results.json missing. Run conversion and validation first."
        )

    entries = load_json(manifest_path)
    selected_targets = load_json(selected_path) if selected_path.exists() else []
    replaced_targets = load_json(replaced_path) if replaced_path.exists() else []
    validation = load_json(validation_path)

    # Group manifest entries by mission and target
    by_mission: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for e in entries:
        by_mission[e["mission"]].append(e)

    sel_by_mission: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in selected_targets:
        sel_by_mission[t["mission"]].append(t)

    rep_by_mission: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in replaced_targets:
        rep_by_mission[r["mission"]].append(r)

    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = [
        "# EXO-SCOPE Dataset Collection Report",
        "",
        f"**Generated:** {now_str}  ",
        "**Project:** EXO-SCOPE: Evidence-Driven Exoplanet Candidate Detection and Vetting Platform  ",
        "**Data Sources:** NASA MAST Archive (via `lightkurve`), NASA Exoplanet Archive TAP API (`cumulative`, `k2pandc`, `toi`)",
        "",
        "---",
        "",
        "## 1. Mission-Wise Summary",
        "",
        "| Mission | Unique Targets Selected | Unique Targets Downloaded & Validated | Observations (Valid / Total) | FITS Files | CSV Files | Total Data Points | Failed Targets | Replaced Candidates | Data Availability |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    total_sel = 0
    total_val_targets = 0
    total_valid_obs = 0
    total_fits = 0
    total_csv = 0
    total_pts = 0
    total_failed_targets = 0
    total_replaced = 0

    for m in MISSIONS:
        m_entries = by_mission[m]
        val_ms = validation["mission_summary"][m]
        n_sel = len({t["target_id"] for t in sel_by_mission[m]})
        n_val = val_ms["unique_validated_targets"]
        n_valid_obs = val_ms["validated_observations"]
        n_total_obs = len(m_entries)
        n_fits = len({e["fits_path"] for e in m_entries if e.get("fits_path")})
        n_csv = len({e["csv_path"] for e in m_entries if e.get("csv_path")})
        n_pts = val_ms["total_data_points"]
        valid_ids = set(val_ms["validated_target_ids"])
        sel_ids = {t["target_id"] for t in sel_by_mission[m]}
        failed_ids = sel_ids - valid_ids
        n_rep = len(rep_by_mission[m])

        avail = "Verified & Available (>=10)" if val_ms["meets_minimum_10"] else "Below Minimum"
        lines.append(
            f"| {m.upper()} | {n_sel} | {n_val} | {n_valid_obs} / {n_total_obs} | "
            f"{n_fits} | {n_csv} | {n_pts:,} | {len(failed_ids)} | {n_rep} | {avail} |"
        )

        total_sel += n_sel
        total_val_targets += n_val
        total_valid_obs += n_valid_obs
        total_fits += n_fits
        total_csv += n_csv
        total_pts += n_pts
        total_failed_targets += len(failed_ids)
        total_replaced += n_rep

    lines.append(
        f"| **TOTAL** | **{total_sel}** | **{total_val_targets}** | **{total_valid_obs} / {len(entries)}** | "
        f"**{total_fits}** | **{total_csv}** | **{total_pts:,}** | **{total_failed_targets}** | **{total_replaced}** | **{'PASS' if validation['overall_minimum_requirement_met'] else 'FAIL'}** |"
    )

    lines.extend([
        "",
        "### Classification Diversity (Unique Targets Validated)",
        "",
        "| Mission | Confirmed Planet | Planet Candidate | False Positive | Total Unique Targets |",
        "|---|---:|---:|---:|---:|",
    ])
    for m in MISSIONS:
        m_valid = [e for e in by_mission[m] if e.get("csv_path")]
        c_conf = len({e["target_id"] for e in m_valid if e.get("classification") == "Confirmed Planet"})
        c_cand = len({e["target_id"] for e in m_valid if e.get("classification") == "Planet Candidate"})
        c_fp = len({e["target_id"] for e in m_valid if e.get("classification") == "False Positive"})
        lines.append(f"| {m.upper()} | {c_conf} | {c_cand} | {c_fp} | {c_conf + c_cand + c_fp} |")

    lines.extend([
        "",
        "---",
        "",
        "## 2. Target List",
        "",
        "Each row below represents one **unique astronomical target star** (multiple quarters/campaigns/sectors are grouped per target).",
        "",
        "| Mission | Target ID | Target Name | Classification | Source | Obs Count | Sectors / Quarters / Campaigns | Download Status | Saved CSV Files |",
        "|---|---|---|---|---|---:|---|---|---|",
    ])

    for m in MISSIONS:
        grouped_target: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for e in by_mission[m]:
            grouped_target[e["target_id"]].append(e)

        for t in sel_by_mission[m]:
            tid = t["target_id"]
            obs = grouped_target.get(tid, [])
            ok_obs = [o for o in obs if o.get("csv_path")]
            obs_labels = ", ".join(sorted({str(o.get("sector_quarter_campaign", "")) for o in ok_obs if o.get("sector_quarter_campaign")}))
            csv_files = ", ".join(o["csv_filename"] for o in ok_obs if o.get("csv_filename"))
            status = "Downloaded & Validated" if ok_obs else "Failed"
            lines.append(
                f"| {m.upper()} | `{tid}` | {t.get('target_name', '')} | "
                f"{t.get('classification', 'Unknown')} (`{t.get('raw_disposition', '')}`) | "
                f"{t.get('classification_source', '')} | {len(ok_obs)} | {obs_labels or '—'} | "
                f"{status} | `{csv_files or '—'}` |"
            )

    if replaced_targets:
        lines.extend([
            "",
            "### Replaced / Skipped Candidates During Verification",
            "",
            "| Mission | Target ID | Target Name | Classification | Reason Replaced |",
            "|---|---|---|---|---|",
        ])
        for r in replaced_targets:
            lines.append(
                f"| {r['mission'].upper()} | `{r['target_id']}` | {r.get('target_name', '')} | "
                f"{r.get('classification', '')} | {r.get('reason', '')} |"
            )

    # Compute aggregate QC stats across observations
    total_missing = sum(int(o.get("missing_values", 0)) for o in validation["observations"])
    total_inf = sum(int(o.get("infinite_values", 0)) for o in validation["observations"])
    total_dups = sum(int(o.get("duplicate_timestamps", 0)) for o in validation["observations"])
    total_nan_time = sum(int(o.get("nan_timestamps", 0)) for o in validation["observations"])
    total_qflag = sum(int(o.get("quality_flagged_points", 0)) for o in validation["observations"])

    lines.extend([
        "",
        "---",
        "",
        "## 3. Data Limitations & Cross-Mission Considerations",
        "",
        f"- **Retained Quality Flags & Missing Values:** Across all validated files, **{total_qflag:,}** cadences carry non-zero `QUALITY` bitmasks, **{total_missing:,}** NaN cells exist across columns (including **{total_nan_time:,}** cadences with `NaN` timestamps from telemetry/downlink gaps), **{total_inf:,}** infinite values were found, and **{total_dups:,}** finite duplicate timestamps were observed. Per scientific preservation policy, **no quality-flagged points were stripped during raw conversion** so downstream preprocessing (`wotan` biweight detrending + quality bitmask filtering) remains fully controllable and reproducible.",
        "- **Different Time Formats & Zero Points:** Kepler and K2 timestamps are in **BKJD** (`BJD - 2454833.0`), whereas TESS timestamps are in **BTJD** (`BJD - 2457000.0`). Models or ephemeris calculators mixing missions must convert to a common BJD reference before cross-mission epoch alignment.",
        "- **Different Cadence Regimes:** Kepler long-cadence observations use ~1765–1800 s (29.4 min) integrations, K2 standard cadence uses ~1800 s, and TESS SPOC observations use ~120 s (2-min) or FFI cadences (~600–1800 s). Phase-folded binning or duration-scaled transit windows must account for exposure smearing differences.",
        "- **Inconsistent Data Products & Flux Columns Across Missions:** Kepler SOC and TESS SPOC FITS files provide both `SAP_FLUX` and `PDCSAP_FLUX` (with `PDCSAP_FLUX_ERR` and `QUALITY`), whereas K2 observations vary by pipeline (`K2` official vs. HLSP products like `EVEREST`/`K2SFF` which may expose `FLUX`/`FCOR` without identical `PDCSAP_FLUX` columns). Our manifest explicitly records `flux_column_used` and `author` per observation.",
        "- **Instrumental Noise & Observation Gaps:** Kepler quarter rolls, K2 thruster-firing roll systematics (~6-hour sawtooth), and TESS Earth-shine/data-downlink mid-sector gaps introduce non-stationary trends and gaps. Downstream detrending must use outlier-robust filters (e.g., sliding Tukey biweight `cval=5.0`) to prevent transit depth erosion.",
        "- **Candidate & False-Positive Labels:** Targets labeled `Planet Candidate` (`CANDIDATE`/`PC`) are *not* confirmed planets and should be excluded from supervised binary ground-truth labels (`1` vs `0`) unless explicitly used for inference/prioritization.",
        "",
        "---",
        "",
        "## 4. Final Verification",
        "",
    ])

    for m in MISSIONS:
        ms = validation["mission_summary"][m]
        status_icon = "PASS" if ms["meets_minimum_10"] else "FAIL"
        lines.append(
            f"- **{m.upper()}:** **{ms['unique_validated_targets']}** unique validated targets "
            f"(minimum required: 10) across {ms['validated_observations']} observations — **[{status_icon}]**"
        )

    overall_msg = (
        "**CONFIRMED:** Minimum target requirement of >= 10 unique targets per mission "
        "(>= 30 total unique targets with downloaded and validated FITS/CSV light curves) **HAS BEEN ACHIEVED**."
        if validation["overall_minimum_requirement_met"]
        else "**NOT MET:** One or more missions fell below 10 unique validated targets."
    )
    lines.extend(["", overall_msg, ""])

    report_text = "\n".join(lines)
    root_report = PROJECT_ROOT / "DATASET_COLLECTION_REPORT.md"
    summary_report = SUMMARY_DIR / "DATASET_COLLECTION_REPORT.md"
    root_report.write_text(report_text, encoding="utf-8")
    summary_report.write_text(report_text, encoding="utf-8")
    logger.info("Generated %s and %s", root_report, summary_report)
    return report_text


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate DATASET_COLLECTION_REPORT.md.")
    parser.parse_args()
    generate_report()


if __name__ == "__main__":
    main()
