"""Step 4: Validate downloaded FITS and converted CSV datasets.

Checks every EXO-SCOPE quality criterion:
- At least 10 unique validated targets per mission (Kepler, K2, TESS)
- FITS files exist, are non-empty, and open cleanly with Astropy
- CSV files exist, are non-empty, and read cleanly with Pandas
- TIME and flux columns exist with finite data
- Records data points, NaN missing values, infinite values, duplicate timestamps
- Verifies QUALITY flags are retained (not stripped during raw conversion)
- Verifies each target maps to catalog metadata
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import sys
from typing import Any

from astropy.io import fits
import numpy as np
import pandas as pd

from pipeline_utils import (
    MANIFESTS_DIR,
    MISSIONS,
    PROJECT_ROOT,
    SUMMARY_DIR,
    load_json,
    save_json,
    setup_logger,
)

logger = setup_logger("validate_dataset")

MIN_TARGETS_PER_MISSION = 10


def validate_all() -> dict[str, Any]:
    """Run comprehensive validation checks over manifests, FITS, and CSV files."""
    manifest_path = MANIFESTS_DIR / "dataset_manifest.json"
    targets_path = MANIFESTS_DIR / "selected_targets.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"{manifest_path} not found. Run convert_fits_to_csv.py first.")

    entries = load_json(manifest_path)
    selected_targets = load_json(targets_path) if targets_path.exists() else []
    target_meta_lookup = {
        (t["mission"], t["target_id"]): t for t in selected_targets
    }

    obs_results: list[dict[str, Any]] = []
    mission_valid_targets: dict[str, set[str]] = defaultdict(set)
    mission_valid_obs: dict[str, int] = defaultdict(int)
    mission_failed_obs: dict[str, int] = defaultdict(int)
    mission_total_points: dict[str, int] = defaultdict(int)

    for entry in entries:
        mission = entry["mission"]
        target_id = entry["target_id"]
        status = entry.get("download_status", "failed")
        fits_rel = entry.get("fits_path", "")
        csv_rel = entry.get("csv_path", "")

        checks = {
            "mission": mission,
            "target_id": target_id,
            "observation_id": entry.get("observation_id", ""),
            "fits_exists_nonempty": False,
            "fits_readable": False,
            "csv_exists_nonempty": False,
            "csv_readable": False,
            "has_time_and_flux": False,
            "quality_retained": False,
            "metadata_mapped": (mission, target_id) in target_meta_lookup,
            "n_rows": 0,
            "missing_values": 0,
            "infinite_values": 0,
            "duplicate_timestamps": 0,
            "nan_timestamps": 0,
            "quality_flagged_points": 0,
            "flux_column_used": entry.get("flux_column_used", ""),
            "passed": False,
            "errors": [],
        }

        if status not in ("downloaded", "reused_existing") or not fits_rel or not csv_rel:
            checks["errors"].append(f"Download/conversion status={status}")
            mission_failed_obs[mission] += 1
            obs_results.append(checks)
            continue

        fits_abs = PROJECT_ROOT / fits_rel
        csv_abs = PROJECT_ROOT / csv_rel

        if fits_abs.exists() and fits_abs.stat().st_size > 0:
            checks["fits_exists_nonempty"] = True
            try:
                with fits.open(fits_abs, memmap=False) as hdul:
                    if len(hdul) >= 2 and hdul[1].data is not None:
                        checks["fits_readable"] = True
                    else:
                        checks["errors"].append("FITS missing table HDU[1]")
            except Exception as exc:  # noqa: BLE001
                checks["errors"].append(f"FITS open error: {exc}")
        else:
            checks["errors"].append("FITS file missing or empty")

        if csv_abs.exists() and csv_abs.stat().st_size > 0:
            checks["csv_exists_nonempty"] = True
            try:
                df = pd.read_csv(csv_abs)
                checks["csv_readable"] = True
                checks["n_rows"] = int(len(df))

                flux_candidates = [c for c in ("PDCSAP_FLUX", "FLUX", "SAP_FLUX") if c in df.columns]
                has_time = "TIME" in df.columns and df["TIME"].notna().any()
                has_flux = any(df[c].notna().any() for c in flux_candidates)
                checks["has_time_and_flux"] = bool(has_time and has_flux)
                if not checks["has_time_and_flux"]:
                    checks["errors"].append("Missing valid TIME or flux values in CSV")

                checks["quality_retained"] = "QUALITY" in df.columns
                checks["missing_values"] = int(df.isna().sum().sum())
                num_df = df.select_dtypes(include=[np.number])
                checks["infinite_values"] = (
                    int(np.isinf(num_df.to_numpy(dtype=float, copy=False)).sum())
                    if not num_df.empty
                    else 0
                )
                checks["duplicate_timestamps"] = int(df["TIME"].dropna().duplicated().sum()) if "TIME" in df.columns else 0
                checks["nan_timestamps"] = int(df["TIME"].isna().sum()) if "TIME" in df.columns else 0
                checks["quality_flagged_points"] = (
                    int((df["QUALITY"] != 0).sum()) if "QUALITY" in df.columns else 0
                )
            except Exception as exc:  # noqa: BLE001
                checks["errors"].append(f"CSV read error: {exc}")
        else:
            checks["errors"].append("CSV file missing or empty")

        if not checks["metadata_mapped"]:
            checks["errors"].append("Target missing from selected_targets.json metadata")

        checks["passed"] = (
            checks["fits_exists_nonempty"]
            and checks["fits_readable"]
            and checks["csv_exists_nonempty"]
            and checks["csv_readable"]
            and checks["has_time_and_flux"]
            and checks["metadata_mapped"]
            and checks["n_rows"] > 0
        )

        if checks["passed"]:
            mission_valid_targets[mission].add(target_id)
            mission_valid_obs[mission] += 1
            mission_total_points[mission] += checks["n_rows"]
        else:
            mission_failed_obs[mission] += 1

        obs_results.append(checks)

    mission_summary = {}
    all_missions_meet_min = True
    for m in MISSIONS:
        unique_cnt = len(mission_valid_targets[m])
        meets_min = unique_cnt >= MIN_TARGETS_PER_MISSION
        if not meets_min:
            all_missions_meet_min = False
        mission_summary[m] = {
            "unique_validated_targets": unique_cnt,
            "meets_minimum_10": meets_min,
            "validated_observations": mission_valid_obs[m],
            "failed_observations": mission_failed_obs[m],
            "total_data_points": mission_total_points[m],
            "validated_target_ids": sorted(mission_valid_targets[m]),
        }

    overall_passed = all_missions_meet_min and all(r["passed"] for r in obs_results if r["errors"] == [])
    summary_payload = {
        "overall_minimum_requirement_met": all_missions_meet_min,
        "all_observations_valid": all(r["passed"] for r in obs_results),
        "mission_summary": mission_summary,
        "total_unique_targets_validated": sum(len(mission_valid_targets[m]) for m in MISSIONS),
        "total_observations_validated": sum(mission_valid_obs.values()),
        "observations": obs_results,
    }

    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    save_json(summary_payload, SUMMARY_DIR / "validation_results.json")
    pd.DataFrame(obs_results).to_csv(SUMMARY_DIR / "validation_summary.csv", index=False)

    for m in MISSIONS:
        ms = mission_summary[m]
        logger.info(
            "[%s] Validated %d unique targets (>=10: %s), %d observations, %d data points",
            m.upper(),
            ms["unique_validated_targets"],
            ms["meets_minimum_10"],
            ms["validated_observations"],
            ms["total_data_points"],
        )

    if not all_missions_meet_min:
        logger.error("Minimum target threshold (10 per mission) NOT met!")
    else:
        logger.info("VALIDATION PASSED: All missions have >= 10 validated unique targets.")

    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate EXO-SCOPE FITS and CSV datasets.")
    parser.parse_args()
    res = validate_all()
    if not res["overall_minimum_requirement_met"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
