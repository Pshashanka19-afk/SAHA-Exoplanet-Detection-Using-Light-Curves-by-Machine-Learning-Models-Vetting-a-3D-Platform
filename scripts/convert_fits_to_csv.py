"""Step 3: Convert downloaded FITS light curves into standardized CSV files.

Inspects each mission's FITS headers and table columns without assuming
identical schemas across Kepler, K2, and TESS. Preserves original TIME values,
units, NaNs, and QUALITY flags, writes consistently named CSV files, and builds
the master CSV and JSON dataset manifests.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any

from astropy.io import fits
import numpy as np
import pandas as pd
from tqdm import tqdm

from pipeline_utils import (
    MANIFESTS_DIR,
    PROJECT_ROOT,
    ensure_project_dirs,
    get_mission_dirs,
    load_json,
    save_json,
    setup_logger,
)

logger = setup_logger("convert_fits_to_csv")

TARGET_COLUMNS_ORDER: tuple[str, ...] = (
    "TIME",
    "FLUX",
    "FLUX_ERR",
    "SAP_FLUX",
    "SAP_FLUX_ERR",
    "PDCSAP_FLUX",
    "PDCSAP_FLUX_ERR",
    "QUALITY",
)


def _to_native_array(arr: np.ndarray) -> np.ndarray:
    """Convert big-endian FITS numpy arrays to native byte order."""
    arr = np.asarray(arr)
    if arr.dtype.byteorder not in ("=", "|"):
        return arr.byteswap().view(arr.dtype.newbyteorder("="))
    return arr


def _infer_time_format(header0: fits.Header, header1: fits.Header, mission: str) -> tuple[str, str]:
    """Determine time format (e.g., BKJD, BTJD) and time unit from FITS headers."""
    time_unit = str(header1.get("TIMEUNIT") or header0.get("TIMEUNIT") or "d").strip()
    timesys = str(header1.get("TIMESYS") or header0.get("TIMESYS") or "TDB").strip()
    bjdrefi = header1.get("BJDREFI", header0.get("BJDREFI"))
    bjdreff = header1.get("BJDREFF", header0.get("BJDREFF", 0.0))

    if bjdrefi is not None:
        ref = float(bjdrefi) + float(bjdreff or 0.0)
        if abs(ref - 2454833.0) < 1.0:
            fmt = f"BKJD (BJD - 2454833.0, {timesys})"
        elif abs(ref - 2457000.0) < 1.0:
            fmt = f"BTJD (BJD - 2457000.0, {timesys})"
        else:
            fmt = f"BJD - {ref:.1f} ({timesys})"
    else:
        fmt = f"BKJD ({timesys})" if mission in ("kepler", "k2") else f"BTJD ({timesys})"
    return fmt, time_unit


def _infer_obs_tag(header0: fits.Header, header1: fits.Header, record: dict[str, Any]) -> tuple[str, str]:
    """Extract human-readable sector/quarter/campaign label and filename-safe tag."""
    mission = record["mission"]
    if mission == "kepler":
        q = header0.get("QUARTER", header1.get("QUARTER"))
        if q is not None:
            return f"Quarter {int(q)}", f"q{int(q):02d}"
    elif mission == "k2":
        c = header0.get("CAMPAIGN", header1.get("CAMPAIGN"))
        if c is not None:
            return f"Campaign {int(c)}", f"c{int(c):02d}"
    elif mission == "tess":
        s = header0.get("SECTOR", header1.get("SECTOR"))
        if s is not None:
            return f"Sector {int(s):02d}", f"s{int(s):02d}"

    label = str(record.get("mission_obs_label") or record.get("observation_id") or "obs")
    tag = re.sub(r"[^A-Za-z0-9]+", "_", label).strip("_")[:24]
    return label, tag or "obs"


def _extract_lightcurve_dataframe(fits_path: Path, record: dict[str, Any]) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Open a FITS light curve, inspect its actual columns, and extract DataFrame + metadata."""
    with fits.open(fits_path, memmap=False) as hdul:
        h0 = hdul[0].header
        h1 = hdul[1].header
        data = hdul[1].data
        if data is None:
            raise ValueError(f"Empty data table in {fits_path}")

        col_lookup = {name.upper(): name for name in data.names}
        extracted: dict[str, np.ndarray] = {}

        # Extract standard columns where present
        for std_col in TARGET_COLUMNS_ORDER:
            if std_col in col_lookup:
                extracted[std_col] = _to_native_array(data[col_lookup[std_col]])

        # Handle K2 HLSP / alternative flux column conventions gracefully
        alt_notes: list[str] = []
        if "PDCSAP_FLUX" not in extracted and "FLUX" not in extracted:
            for alt_flux in ("FCOR", "KSPSAP_FLUX", "DET_FLUX", "FRAW"):
                if alt_flux in col_lookup:
                    extracted["FLUX"] = _to_native_array(data[col_lookup[alt_flux]])
                    alt_notes.append(f"Mapped {alt_flux} -> FLUX")
                    break
        if "FLUX_ERR" not in extracted:
            for alt_err in ("FCOR_ERR", "KSPSAP_FLUX_ERR", "FRAW_ERR"):
                if alt_err in col_lookup:
                    extracted["FLUX_ERR"] = _to_native_array(data[col_lookup[alt_err]])
                    break

        # Ensure primary FLUX column is populated when PDCSAP_FLUX or SAP_FLUX exists
        if "FLUX" not in extracted:
            if "PDCSAP_FLUX" in extracted and np.isfinite(extracted["PDCSAP_FLUX"]).any():
                extracted["FLUX"] = extracted["PDCSAP_FLUX"]
                if "PDCSAP_FLUX_ERR" in extracted and "FLUX_ERR" not in extracted:
                    extracted["FLUX_ERR"] = extracted["PDCSAP_FLUX_ERR"]
                flux_used = "PDCSAP_FLUX"
            elif "SAP_FLUX" in extracted:
                extracted["FLUX"] = extracted["SAP_FLUX"]
                if "SAP_FLUX_ERR" in extracted and "FLUX_ERR" not in extracted:
                    extracted["FLUX_ERR"] = extracted["SAP_FLUX_ERR"]
                flux_used = "SAP_FLUX"
            else:
                flux_used = "NONE"
        else:
            if "PDCSAP_FLUX" in extracted and np.isfinite(extracted["PDCSAP_FLUX"]).any():
                flux_used = "PDCSAP_FLUX"
            elif "SAP_FLUX" in extracted and np.array_equal(extracted.get("FLUX"), extracted.get("SAP_FLUX"), equal_nan=True):
                flux_used = "SAP_FLUX"
            else:
                flux_used = "FLUX"

        if "TIME" not in extracted:
            raise ValueError(f"TIME column missing in {fits_path}; columns={list(data.names)}")

        # Order columns cleanly
        ordered_cols = [c for c in TARGET_COLUMNS_ORDER if c in extracted]
        df = pd.DataFrame({c: extracted[c] for c in ordered_cols})

        time_format, time_unit = _infer_time_format(h0, h1, record["mission"])
        obs_label, obs_tag = _infer_obs_tag(h0, h1, record)

        # Cadence from FITS header if missing in search metadata
        cadence_s = record.get("cadence_seconds")
        if cadence_s is None:
            timedel = h1.get("TIMEDEL", h0.get("TIMEDEL"))
            if timedel is not None:
                cadence_s = round(float(timedel) * 86400.0, 2)

        # Compute data quality metrics without discarding rows
        n_rows = int(len(df))
        missing_total = int(df.isna().sum().sum())
        num_df = df.select_dtypes(include=[np.number])
        inf_total = int(np.isinf(num_df.to_numpy(dtype=float, copy=False)).sum()) if not num_df.empty else 0
        dup_time = int(df["TIME"].dropna().duplicated().sum())
        nan_time = int(df["TIME"].isna().sum())
        q_flagged = int((df["QUALITY"] != 0).sum()) if "QUALITY" in df.columns else 0

        meta = {
            "flux_column_used": flux_used,
            "available_columns": list(ordered_cols),
            "raw_fits_columns": list(data.names),
            "time_format": time_format,
            "time_unit": time_unit,
            "sector_quarter_campaign": obs_label,
            "obs_tag": obs_tag,
            "cadence_seconds": cadence_s,
            "number_of_data_points": n_rows,
            "missing_values": missing_total,
            "infinite_values": inf_total,
            "duplicate_timestamps": dup_time,
            "nan_timestamps": nan_time,
            "quality_flagged_points": q_flagged,
            "conversion_notes": "; ".join(alt_notes) if alt_notes else "Standard extraction",
        }
        return df, meta


def convert_all_fits(overwrite_csv: bool = False) -> list[dict[str, Any]]:
    """Convert all downloaded FITS files to CSV and build dataset_manifest.{csv,json}."""
    ensure_project_dirs()
    raw_manifest_path = MANIFESTS_DIR / "download_manifest_raw.json"
    if not raw_manifest_path.exists():
        raise FileNotFoundError(
            f"{raw_manifest_path} not found. Run scripts/download_lightcurves.py first."
        )

    raw_records = load_json(raw_manifest_path)
    manifest_entries: list[dict[str, Any]] = []
    used_csv_names: set[str] = set()

    for rec in tqdm(raw_records, desc="Converting FITS to CSV", unit="file"):
        mission = rec["mission"]
        fits_rel = rec.get("fits_path")
        if rec.get("download_status") not in ("downloaded", "reused_existing") or not fits_rel:
            manifest_entries.append(
                {
                    "mission": mission,
                    "target_id": rec["target_id"],
                    "target_name": rec.get("target_name", ""),
                    "classification": rec.get("classification", "Unknown"),
                    "ml_label": rec.get("ml_label", -1),
                    "classification_source": rec.get("classification_source", ""),
                    "observation_id": rec.get("observation_id", ""),
                    "sector_quarter_campaign": rec.get("mission_obs_label", ""),
                    "cadence": rec.get("cadence_seconds"),
                    "author": rec.get("author", ""),
                    "source_archive": "NASA MAST",
                    "original_filename": rec.get("original_filename", ""),
                    "fits_path": fits_rel or "",
                    "csv_filename": "",
                    "csv_path": "",
                    "download_status": rec.get("download_status", "failed"),
                    "number_of_data_points": 0,
                    "missing_values": 0,
                    "infinite_values": 0,
                    "duplicate_timestamps": 0,
                    "nan_timestamps": 0,
                    "quality_flagged_points": 0,
                    "flux_column_used": "",
                    "time_format": "",
                    "time_unit": "",
                    "data_product_type": rec.get("data_product_type", "timeseries"),
                    "download_date": rec.get("download_date", ""),
                    "st_teff_k": rec.get("st_teff_k"),
                    "st_rad_solar": rec.get("st_rad_solar"),
                    "st_mass_solar": rec.get("st_mass_solar"),
                    "catalog_period_d": rec.get("catalog_period_d"),
                    "catalog_depth_ppm": rec.get("catalog_depth_ppm"),
                    "notes": rec.get("notes", ""),
                }
            )
            continue

        fits_abs = PROJECT_ROOT / fits_rel
        try:
            df, meta = _extract_lightcurve_dataframe(fits_abs, rec)
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed converting %s: %s", fits_abs, exc)
            manifest_entries.append(
                {
                    "mission": mission,
                    "target_id": rec["target_id"],
                    "target_name": rec.get("target_name", ""),
                    "classification": rec.get("classification", "Unknown"),
                    "ml_label": rec.get("ml_label", -1),
                    "classification_source": rec.get("classification_source", ""),
                    "observation_id": rec.get("observation_id", ""),
                    "sector_quarter_campaign": rec.get("mission_obs_label", ""),
                    "cadence": rec.get("cadence_seconds"),
                    "author": rec.get("author", ""),
                    "source_archive": "NASA MAST",
                    "original_filename": rec.get("original_filename", ""),
                    "fits_path": fits_rel,
                    "csv_filename": "",
                    "csv_path": "",
                    "download_status": "conversion_failed",
                    "number_of_data_points": 0,
                    "missing_values": 0,
                    "infinite_values": 0,
                    "duplicate_timestamps": 0,
                    "nan_timestamps": 0,
                    "quality_flagged_points": 0,
                    "flux_column_used": "",
                    "time_format": "",
                    "time_unit": "",
                    "data_product_type": rec.get("data_product_type", "timeseries"),
                    "download_date": rec.get("download_date", ""),
                    "st_teff_k": rec.get("st_teff_k"),
                    "st_rad_solar": rec.get("st_rad_solar"),
                    "st_mass_solar": rec.get("st_mass_solar"),
                    "catalog_period_d": rec.get("catalog_period_d"),
                    "catalog_depth_ppm": rec.get("catalog_depth_ppm"),
                    "notes": f"Conversion error: {exc}",
                }
            )
            continue

        author_slug = re.sub(r"[^A-Za-z0-9]+", "_", str(rec.get("author") or "lc")).strip("_")
        base_csv_name = f"{mission}_{rec['target_slug']}_{meta['obs_tag']}_{author_slug}_lc.csv"
        csv_name = base_csv_name
        suffix = 2
        while csv_name in used_csv_names:
            csv_name = base_csv_name.replace("_lc.csv", f"_{suffix}_lc.csv")
            suffix += 1
        used_csv_names.add(csv_name)

        csv_dir = get_mission_dirs(mission)["csv"]
        csv_abs = csv_dir / csv_name
        if overwrite_csv or not csv_abs.exists():
            df.to_csv(csv_abs, index=False)

        csv_rel = str(csv_abs.relative_to(PROJECT_ROOT))
        cadence_label = (
            f"{int(round(meta['cadence_seconds']))}s"
            if meta["cadence_seconds"] is not None
            else "unknown"
        )

        manifest_entries.append(
            {
                "mission": mission,
                "target_id": rec["target_id"],
                "target_name": rec.get("target_name", ""),
                "classification": rec.get("classification", "Unknown"),
                "ml_label": rec.get("ml_label", -1),
                "classification_source": rec.get("classification_source", ""),
                "observation_id": rec.get("observation_id", ""),
                "sector_quarter_campaign": meta["sector_quarter_campaign"],
                "cadence": cadence_label,
                "author": rec.get("author", ""),
                "source_archive": "NASA MAST",
                "original_filename": rec.get("original_filename", ""),
                "fits_path": fits_rel,
                "csv_filename": csv_name,
                "csv_path": csv_rel,
                "download_status": rec.get("download_status", "downloaded"),
                "number_of_data_points": meta["number_of_data_points"],
                "missing_values": meta["missing_values"],
                "infinite_values": meta["infinite_values"],
                "duplicate_timestamps": meta["duplicate_timestamps"],
                "nan_timestamps": meta["nan_timestamps"],
                "quality_flagged_points": meta["quality_flagged_points"],
                "flux_column_used": meta["flux_column_used"],
                "time_format": meta["time_format"],
                "time_unit": meta["time_unit"],
                "data_product_type": rec.get("data_product_type", "timeseries"),
                "download_date": rec.get("download_date", datetime.now(timezone.utc).isoformat()),
                "st_teff_k": rec.get("st_teff_k"),
                "st_rad_solar": rec.get("st_rad_solar"),
                "st_mass_solar": rec.get("st_mass_solar"),
                "catalog_period_d": rec.get("catalog_period_d"),
                "catalog_depth_ppm": rec.get("catalog_depth_ppm"),
                "notes": f"{rec.get('notes', '')}; {meta['conversion_notes']}".strip("; "),
            }
        )

    manifest_json = MANIFESTS_DIR / "dataset_manifest.json"
    manifest_csv = MANIFESTS_DIR / "dataset_manifest.csv"
    save_json(manifest_entries, manifest_json)
    pd.DataFrame(manifest_entries).to_csv(manifest_csv, index=False)

    logger.info(
        "Conversion complete: %d manifest entries written to %s and %s",
        len(manifest_entries),
        manifest_csv,
        manifest_json,
    )
    return manifest_entries


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert FITS light curves to CSV and generate manifests.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing CSV files.")
    args = parser.parse_args()
    convert_all_fits(overwrite_csv=args.overwrite)


if __name__ == "__main__":
    main()
