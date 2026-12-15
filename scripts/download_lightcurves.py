"""Step 2: Download photometric light-curve FITS files from NASA MAST.

For each verified target in `datasets/manifests/selected_targets.json`, searches
MAST via `lightkurve`, selects mission-appropriate light-curve products
(avoiding large Target Pixel Files), preserves original FITS files, supports
resumable runs without duplicate downloads, and records observation metadata.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import time
from typing import Any

from astropy.io import fits
import lightkurve as lk
from tqdm import tqdm

from pipeline_utils import (
    MANIFESTS_DIR,
    PROJECT_ROOT,
    ensure_project_dirs,
    get_mission_dirs,
    load_json,
    retry_call,
    save_json,
    setup_logger,
)

logger = setup_logger("download_lightcurves")

MISSION_AUTHOR_PRIORITY: dict[str, tuple[str, ...]] = {
    "kepler": ("Kepler",),
    "k2": ("K2", "EVEREST", "K2SFF", "K2SC"),
    "tess": ("SPOC", "TESS-SPOC", "QLP"),
}


def _is_valid_fits(path: Path) -> bool:
    """Verify a FITS file exists, is non-empty, and opens cleanly with Astropy."""
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        with fits.open(path, memmap=False) as hdul:
            return len(hdul) >= 2 and hdul[1].data is not None
    except Exception:  # noqa: BLE001
        return False


def _select_products_for_mission(
    search_result: lk.SearchResult,
    mission: str,
    max_obs: int,
) -> tuple[lk.SearchResult, str]:
    """Choose the best available author/data product for the mission."""
    tbl = search_result.table
    authors = [str(a) for a in tbl["author"]] if "author" in tbl.colnames else []
    priority = MISSION_AUTHOR_PRIORITY[mission]

    chosen_author = ""
    indices: list[int] = []
    for auth in priority:
        matched = [i for i, a in enumerate(authors) if a == auth]
        if matched:
            chosen_author = auth
            indices = matched
            break

    if not indices:
        indices = list(range(len(search_result)))
        chosen_author = authors[0] if authors else "unknown"

    # Prefer standard long/short cadence science light curves; sort by mission/exptime
    # For Kepler/TESS/K2, prefer ~1800s (LC) or 120s (TESS SPOC) consistently
    if mission == "kepler" and "exptime" in tbl.colnames:
        lc_indices = [i for i in indices if float(tbl["exptime"][i]) >= 1500]
        if lc_indices:
            indices = lc_indices
    elif mission == "tess" and "exptime" in tbl.colnames:
        # For SPOC prefer 120s 2-min cadence if present
        spoc_2min = [i for i in indices if abs(float(tbl["exptime"][i]) - 120.0) < 30]
        if spoc_2min:
            indices = spoc_2min

    selected_indices = indices[:max_obs]
    return search_result[selected_indices], chosen_author


def _extract_obs_metadata(row: Any, mission: str) -> dict[str, Any]:
    """Extract observation ID, quarter/campaign/sector, and cadence from a SearchResult row."""
    tbl = row.table
    obs_id = str(tbl["obs_id"][0]) if "obs_id" in tbl.colnames else ""
    mission_str = str(tbl["mission"][0]) if "mission" in tbl.colnames else mission.upper()
    author = str(tbl["author"][0]) if "author" in tbl.colnames else "unknown"
    exptime = float(tbl["exptime"][0]) if "exptime" in tbl.colnames and tbl["exptime"][0] is not None else None
    product_filename = str(tbl["productFilename"][0]) if "productFilename" in tbl.colnames else ""
    dataproduct_type = str(tbl["dataproduct_type"][0]) if "dataproduct_type" in tbl.colnames else "timeseries"

    return {
        "observation_id": obs_id,
        "mission_obs_label": mission_str,
        "author": author,
        "cadence_seconds": exptime,
        "expected_filename": product_filename,
        "data_product_type": dataproduct_type,
    }


def _find_existing_fits(fits_dir: Path, expected_filename: str) -> Path | None:
    """Locate an already-downloaded FITS file by filename under fits_dir."""
    if not expected_filename:
        return None
    matches = list(fits_dir.rglob(expected_filename))
    for m in matches:
        if _is_valid_fits(m):
            return m
    return None


def download_all_targets(max_obs_per_target: int = 3) -> list[dict[str, Any]]:
    """Download light-curve FITS files for all selected targets across missions."""
    ensure_project_dirs()
    selected_path = MANIFESTS_DIR / "selected_targets.json"
    if not selected_path.exists():
        raise FileNotFoundError(
            f"{selected_path} not found. Run scripts/collect_targets.py first."
        )

    targets = load_json(selected_path)
    all_records: list[dict[str, Any]] = []

    for target in tqdm(targets, desc="Downloading target light curves", unit="target"):
        mission = target["mission"]
        target_id = target["target_id"]
        mdirs = get_mission_dirs(mission)
        fits_dir = mdirs["fits"]

        def _search():
            m_arg = mission.upper() if mission == "tess" else mission.capitalize()
            return lk.search_lightcurve(target_id, mission=m_arg)

        try:
            search_res = retry_call(
                _search,
                retries=3,
                base_delay=2.0,
                logger=logger,
                description=f"Search {target_id} ({mission})",
            )
        except Exception as exc:  # noqa: BLE001
            logger.error("Failed MAST search for %s (%s): %s", target_id, mission, exc)
            all_records.append(
                {
                    **target,
                    "observation_id": None,
                    "mission_obs_label": None,
                    "author": None,
                    "cadence_seconds": None,
                    "original_filename": None,
                    "fits_path": None,
                    "download_status": "failed",
                    "download_date": datetime.now(timezone.utc).isoformat(),
                    "notes": f"Search failed: {exc}",
                }
            )
            continue

        if search_res is None or len(search_res) == 0:
            logger.warning("No light curves found for %s (%s)", target_id, mission)
            continue

        chosen_res, chosen_author = _select_products_for_mission(
            search_res, mission, max_obs=max_obs_per_target
        )
        logger.info(
            "[%s] %s: downloading %d/%d observations (author=%s)",
            mission.upper(),
            target_id,
            len(chosen_res),
            len(search_res),
            chosen_author,
        )

        for idx in range(len(chosen_res)):
            single_row = chosen_res[idx : idx + 1]
            obs_meta = _extract_obs_metadata(single_row, mission)
            expected_name = obs_meta["expected_filename"]

            existing_path = _find_existing_fits(fits_dir, expected_name)
            if existing_path is not None:
                logger.info("Reusing existing valid FITS: %s", existing_path.name)
                all_records.append(
                    {
                        **target,
                        **obs_meta,
                        "original_filename": existing_path.name,
                        "fits_path": str(existing_path.relative_to(PROJECT_ROOT)),
                        "download_status": "reused_existing",
                        "download_date": datetime.now(timezone.utc).isoformat(),
                        "notes": f"Reused validated existing FITS ({chosen_author})",
                    }
                )
                continue

            def _download_one():
                # Download without overwriting existing files
                return single_row.download(download_dir=str(fits_dir))

            try:
                lc_obj = retry_call(
                    _download_one,
                    retries=3,
                    base_delay=2.5,
                    logger=logger,
                    description=f"Download {target_id} obs {obs_meta['observation_id']}",
                )
                fits_file_path: Path | None = None
                if hasattr(lc_obj, "filename") and lc_obj.filename:
                    fits_file_path = Path(lc_obj.filename)
                elif expected_name:
                    fits_file_path = _find_existing_fits(fits_dir, expected_name)

                if fits_file_path is None or not _is_valid_fits(fits_file_path):
                    raise RuntimeError("Downloaded FITS missing or failed Astropy validation")

                all_records.append(
                    {
                        **target,
                        **obs_meta,
                        "original_filename": fits_file_path.name,
                        "fits_path": str(fits_file_path.relative_to(PROJECT_ROOT)),
                        "download_status": "downloaded",
                        "download_date": datetime.now(timezone.utc).isoformat(),
                        "notes": f"Downloaded {chosen_author} light curve from MAST",
                    }
                )
                # Polite pause between MAST downloads
                time.sleep(0.25)
            except Exception as exc:  # noqa: BLE001
                logger.error(
                    "Download failed for %s obs %s: %s",
                    target_id,
                    obs_meta["observation_id"],
                    exc,
                )
                all_records.append(
                    {
                        **target,
                        **obs_meta,
                        "original_filename": expected_name or None,
                        "fits_path": None,
                        "download_status": "failed",
                        "download_date": datetime.now(timezone.utc).isoformat(),
                        "notes": f"Download error: {exc}",
                    }
                )

    # Save per-mission download logs and combined raw manifest
    for m in ("kepler", "k2", "tess"):
        m_recs = [r for r in all_records if r["mission"] == m]
        save_json(m_recs, get_mission_dirs(m)["metadata"] / "download_log.json")

    save_json(all_records, MANIFESTS_DIR / "download_manifest_raw.json")
    ok_count = sum(1 for r in all_records if r["download_status"] in ("downloaded", "reused_existing"))
    fail_count = sum(1 for r in all_records if r["download_status"] == "failed")
    logger.info("Download phase finished: %d observations ready, %d failed.", ok_count, fail_count)
    return all_records


def main() -> None:
    parser = argparse.ArgumentParser(description="Download EXO-SCOPE light-curve FITS files.")
    parser.add_argument(
        "--max-obs",
        type=int,
        default=3,
        help="Maximum observations (quarters/campaigns/sectors) to download per target (default: 3).",
    )
    args = parser.parse_args()
    download_all_targets(max_obs_per_target=args.max_obs)


if __name__ == "__main__":
    main()
