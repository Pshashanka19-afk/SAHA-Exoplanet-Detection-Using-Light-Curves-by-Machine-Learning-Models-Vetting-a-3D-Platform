"""Step 1: Select and verify astronomical targets for Kepler, K2, and TESS.

Queries the NASA Exoplanet Archive TAP API (`cumulative`, `k2pandc`, `toi`)
to build a scientifically diverse target pool (confirmed planets, planet
candidates, and false positives), then verifies downloadable light-curve
availability in NASA MAST via `lightkurve` before finalizing each target.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from typing import Any

import lightkurve as lk
import pandas as pd

from pipeline_utils import (
    MANIFESTS_DIR,
    ensure_project_dirs,
    get_mission_dirs,
    load_json,
    query_exoplanet_archive,
    retry_call,
    save_json,
    setup_logger,
    slugify_target_id,
)

logger = setup_logger("collect_targets")

TARGET_QUOTA_PER_MISSION = 12  # Exceeds minimum requirement of 10 unique targets/mission
CLASS_QUOTAS = {
    "Confirmed Planet": 5,
    "Planet Candidate": 3,
    "False Positive": 4,
}


def _verify_mast_lightcurves(
    target_id: str,
    mission: str,
    preferred_authors: tuple[str, ...],
) -> dict[str, Any]:
    """Check MAST via Lightkurve to ensure downloadable light curves exist."""
    def _search():
        return lk.search_lightcurve(target_id, mission=mission.upper() if mission == "tess" else mission.capitalize())

    res = retry_call(
        _search,
        retries=3,
        base_delay=1.5,
        logger=logger,
        description=f"MAST search for {target_id} ({mission})",
    )
    if res is None or len(res) == 0:
        return {"available": False, "count": 0, "authors": [], "reason": "No MAST light-curve products found"}

    tbl = res.table
    authors = [str(a) for a in tbl["author"]] if "author" in tbl.colnames else []
    unique_authors = sorted(set(authors))

    # Check if any preferred author exists
    matched_authors = [a for a in unique_authors if a in preferred_authors]
    if not matched_authors:
        return {
            "available": False,
            "count": int(len(res)),
            "authors": unique_authors,
            "reason": f"Only non-preferred authors found: {unique_authors}",
        }

    preferred_count = sum(1 for a in authors if a in preferred_authors)
    return {
        "available": True,
        "count": int(preferred_count),
        "total_products": int(len(res)),
        "authors": matched_authors,
        "all_authors": unique_authors,
        "reason": "Verified downloadable light-curve observations in MAST",
    }


def _fetch_kepler_candidates() -> list[dict[str, Any]]:
    """Query NASA Exoplanet Archive KOI Cumulative table for Kepler candidates."""
    sql = """
    SELECT TOP 80
        kepid, kepoi_name, kepler_name, koi_disposition,
        koi_period, koi_depth, koi_duration, koi_model_snr,
        koi_steff, koi_srad, koi_smass, koi_kepmag
    FROM cumulative
    WHERE koi_disposition IN ('CONFIRMED', 'CANDIDATE', 'FALSE POSITIVE')
      AND koi_period BETWEEN 0.6 AND 15.0
      AND koi_kepmag < 13.8
      AND koi_model_snr > 15
    ORDER BY koi_model_snr DESC
    """
    rows = query_exoplanet_archive(" ".join(sql.split()), logger=logger)
    candidates: list[dict[str, Any]] = []
    for r in rows:
        disp = str(r.get("koi_disposition") or "").strip()
        if disp == "CONFIRMED":
            cls_norm = "Confirmed Planet"
            ml_label = 1
        elif disp == "CANDIDATE":
            cls_norm = "Planet Candidate"
            ml_label = -1
        else:
            cls_norm = "False Positive"
            ml_label = 0

        kepid = r["kepid"]
        target_id = f"KIC {kepid}"
        name = r.get("kepler_name") or r.get("kepoi_name") or target_id
        candidates.append(
            {
                "mission": "kepler",
                "target_id": target_id,
                "target_slug": slugify_target_id(target_id),
                "target_name": str(name),
                "catalog_id": str(r.get("kepoi_name") or ""),
                "classification": cls_norm,
                "raw_disposition": disp,
                "ml_label": ml_label,
                "classification_source": "NASA Exoplanet Archive KOI Cumulative Table (cumulative)",
                "catalog_period_d": r.get("koi_period"),
                "catalog_depth_ppm": r.get("koi_depth"),
                "catalog_duration_h": r.get("koi_duration"),
                "st_teff_k": r.get("koi_steff"),
                "st_rad_solar": r.get("koi_srad"),
                "st_mass_solar": r.get("koi_smass"),
                "magnitude": r.get("koi_kepmag"),
                "selection_reason": (
                    f"High-SNR ({r.get('koi_model_snr')}) Kepler {cls_norm.lower()} "
                    f"with period {r.get('koi_period'):.3f} d and Kepler mag {r.get('koi_kepmag'):.2f}"
                ),
            }
        )
    return candidates


def _fetch_k2_candidates() -> list[dict[str, Any]]:
    """Query NASA Exoplanet Archive K2 Planets and Candidates table."""
    # Simple SELECT without complex WHERE/ORDER BY avoids TAP WAF false-positives; filter/sort in Python
    sql = (
        "SELECT epic_hostname, pl_name, k2_name, epic_candname, disposition, "
        "k2_campaigns, pl_orbper, pl_trandep, pl_trandur, "
        "st_teff, st_rad, st_mass, sy_kepmag, sy_vmag "
        "FROM k2pandc"
    )
    rows = query_exoplanet_archive(sql, timeout=45, logger=logger)
    filtered = [
        r for r in rows
        if str(r.get("disposition") or "").strip() in ("CONFIRMED", "CANDIDATE", "FALSE POSITIVE")
        and r.get("epic_hostname")
        and r.get("pl_orbper") is not None
        and 0.6 <= float(r["pl_orbper"]) <= 15.0
    ]
    # Sort brightest first (fallback high mag if missing)
    filtered.sort(key=lambda r: float(r.get("sy_kepmag") or r.get("sy_vmag") or 99.0))

    candidates: list[dict[str, Any]] = []
    for r in filtered:
        disp = str(r.get("disposition") or "").strip()
        if disp == "CONFIRMED":
            cls_norm = "Confirmed Planet"
            ml_label = 1
        elif disp == "CANDIDATE":
            cls_norm = "Planet Candidate"
            ml_label = -1
        else:
            cls_norm = "False Positive"
            ml_label = 0

        epic_host = str(r.get("epic_hostname") or "").strip()
        if not epic_host.upper().startswith("EPIC"):
            epic_host = f"EPIC {epic_host}"
        name = r.get("k2_name") or r.get("pl_name") or r.get("epic_candname") or epic_host
        # In k2pandc pl_trandep is in percent; convert to ppm if present
        trandep_pct = r.get("pl_trandep")
        depth_ppm = float(trandep_pct) * 10000.0 if trandep_pct is not None else None
        dur_h = r.get("pl_trandur")
        mag = r.get("sy_kepmag") or r.get("sy_vmag")

        candidates.append(
            {
                "mission": "k2",
                "target_id": epic_host,
                "target_slug": slugify_target_id(epic_host),
                "target_name": str(name),
                "catalog_id": str(r.get("epic_candname") or ""),
                "classification": cls_norm,
                "raw_disposition": disp,
                "ml_label": ml_label,
                "classification_source": "NASA Exoplanet Archive K2 Planets and Candidates Table (k2pandc)",
                "catalog_period_d": r.get("pl_orbper"),
                "catalog_depth_ppm": depth_ppm,
                "catalog_duration_h": dur_h,
                "st_teff_k": r.get("st_teff"),
                "st_rad_solar": r.get("st_rad"),
                "st_mass_solar": r.get("st_mass"),
                "magnitude": mag,
                "catalog_campaigns": r.get("k2_campaigns"),
                "selection_reason": (
                    f"K2 {cls_norm.lower()} ({name}) in campaign(s) {r.get('k2_campaigns')} "
                    f"with period {float(r['pl_orbper']):.3f} d"
                ),
            }
        )
    return candidates


def _fetch_tess_candidates() -> list[dict[str, Any]]:
    """Query NASA Exoplanet Archive TOI table for TESS targets."""
    sql = (
        "SELECT TOP 2500 tid, toi, toidisplay, tfopwg_disp, "
        "pl_orbper, pl_trandep, pl_trandurh, "
        "st_teff, st_rad, st_tmag "
        "FROM toi"
    )
    rows = query_exoplanet_archive(sql, timeout=45, logger=logger)
    filtered = [
        r for r in rows
        if str(r.get("tfopwg_disp") or "").strip() in ("CP", "KP", "PC", "FP")
        and r.get("tid") is not None
        and r.get("pl_orbper") is not None
        and 0.6 <= float(r["pl_orbper"]) <= 15.0
        and r.get("st_tmag") is not None
        and float(r["st_tmag"]) < 11.5
    ]
    filtered.sort(key=lambda r: float(r["st_tmag"]))

    candidates: list[dict[str, Any]] = []
    for r in filtered:
        disp = str(r.get("tfopwg_disp") or "").strip()
        if disp in ("CP", "KP"):
            cls_norm = "Confirmed Planet"
            ml_label = 1
        elif disp == "PC":
            cls_norm = "Planet Candidate"
            ml_label = -1
        else:
            cls_norm = "False Positive"
            ml_label = 0

        tid = r["tid"]
        target_id = f"TIC {tid}"
        toi_name = r.get("toidisplay") or f"TOI-{r.get('toi')}"
        candidates.append(
            {
                "mission": "tess",
                "target_id": target_id,
                "target_slug": slugify_target_id(target_id),
                "target_name": str(toi_name),
                "catalog_id": str(r.get("toi") or ""),
                "classification": cls_norm,
                "raw_disposition": disp,
                "ml_label": ml_label,
                "classification_source": "NASA Exoplanet Archive TESS Objects of Interest Table (toi / TFOPWG)",
                "catalog_period_d": r.get("pl_orbper"),
                "catalog_depth_ppm": r.get("pl_trandep"),
                "catalog_duration_h": r.get("pl_trandurh"),
                "st_teff_k": r.get("st_teff"),
                "st_rad_solar": r.get("st_rad"),
                "st_mass_solar": None,
                "magnitude": r.get("st_tmag"),
                "selection_reason": (
                    f"Bright TESS {cls_norm.lower()} ({toi_name}, Tmag={float(r['st_tmag']):.2f}) "
                    f"with period {float(r['pl_orbper']):.3f} d"
                ),
            }
        )
    return candidates


def select_mission_targets(
    mission: str,
    pool: list[dict[str, Any]],
    preferred_authors: tuple[str, ...],
    quota_total: int = TARGET_QUOTA_PER_MISSION,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Select unique, MAST-verified targets across classification buckets."""
    selected: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    # Bucket candidates by normalized class
    by_class: dict[str, list[dict[str, Any]]] = {k: [] for k in CLASS_QUOTAS}
    for cand in pool:
        tid = cand["target_id"]
        if tid in seen_ids:
            continue
        seen_ids.add(tid)
        cls_name = cand["classification"]
        if cls_name in by_class:
            by_class[cls_name].append(cand)

    selected_ids: set[str] = set()

    # First pass: satisfy per-class quotas
    for cls_name, cls_quota in CLASS_QUOTAS.items():
        count_for_class = 0
        for cand in by_class[cls_name]:
            if count_for_class >= cls_quota:
                break
            ver = _verify_mast_lightcurves(cand["target_id"], mission, preferred_authors)
            if ver["available"]:
                entry = {
                    **cand,
                    "mast_verified": True,
                    "available_observations_count": ver["count"],
                    "available_authors": ver["authors"],
                    "verification_notes": ver["reason"],
                    "verified_at": datetime.now(timezone.utc).isoformat(),
                }
                selected.append(entry)
                selected_ids.add(cand["target_id"])
                count_for_class += 1
                logger.info(
                    "[%s] Verified %s (%s, %s): %d product(s) from %s",
                    mission.upper(),
                    cand["target_id"],
                    cand["target_name"],
                    cls_name,
                    ver["count"],
                    ver["authors"],
                )
            else:
                rejected.append(
                    {
                        "mission": mission,
                        "target_id": cand["target_id"],
                        "target_name": cand["target_name"],
                        "classification": cls_name,
                        "reason": ver["reason"],
                    }
                )
                logger.warning(
                    "[%s] Replaced %s (%s): %s",
                    mission.upper(),
                    cand["target_id"],
                    cand["target_name"],
                    ver["reason"],
                )

    # Fallback pass if any class fell short of quota_total
    if len(selected) < quota_total:
        for cand in pool:
            if len(selected) >= quota_total:
                break
            if cand["target_id"] in selected_ids or any(r["target_id"] == cand["target_id"] for r in rejected):
                continue
            ver = _verify_mast_lightcurves(cand["target_id"], mission, preferred_authors)
            if ver["available"]:
                entry = {
                    **cand,
                    "mast_verified": True,
                    "available_observations_count": ver["count"],
                    "available_authors": ver["authors"],
                    "verification_notes": ver["reason"],
                    "verified_at": datetime.now(timezone.utc).isoformat(),
                }
                selected.append(entry)
                selected_ids.add(cand["target_id"])
            else:
                rejected.append(
                    {
                        "mission": mission,
                        "target_id": cand["target_id"],
                        "target_name": cand["target_name"],
                        "classification": cand["classification"],
                        "reason": ver["reason"],
                    }
                )

    return selected, rejected


def run_target_collection(force: bool = False) -> dict[str, Any]:
    """Execute target selection and MAST availability verification for all missions."""
    ensure_project_dirs()
    out_json = MANIFESTS_DIR / "selected_targets.json"
    out_csv = MANIFESTS_DIR / "selected_targets.csv"
    rej_json = MANIFESTS_DIR / "replaced_targets.json"

    if out_json.exists() and not force:
        existing = load_json(out_json)
        counts = {m: sum(1 for t in existing if t["mission"] == m) for m in ("kepler", "k2", "tess")}
        if all(c >= 10 for c in counts.values()):
            logger.info("Reusing existing verified selected_targets.json: %s", counts)
            return {"selected": existing, "counts": counts}

    mission_configs = {
        "kepler": (_fetch_kepler_candidates, ("Kepler",)),
        "k2": (_fetch_k2_candidates, ("K2", "EVEREST", "K2SFF")),
        "tess": (_fetch_tess_candidates, ("SPOC", "TESS-SPOC", "QLP")),
    }

    all_selected: list[dict[str, Any]] = []
    all_rejected: list[dict[str, Any]] = []

    for mission, (fetcher, authors) in mission_configs.items():
        mdirs = get_mission_dirs(mission)
        mission_meta_path = mdirs["metadata"] / "targets_metadata.json"
        if mission_meta_path.exists() and not force:
            cached = load_json(mission_meta_path)
            if len(cached) >= 10:
                logger.info("[%s] Reusing %d already-verified targets from %s", mission.upper(), len(cached), mission_meta_path)
                all_selected.extend(cached)
                continue

        logger.info("=== Collecting & verifying targets for %s ===", mission.upper())
        pool = fetcher()
        logger.info("[%s] Fetched %d candidate rows from NASA Exoplanet Archive", mission.upper(), len(pool))
        sel, rej = select_mission_targets(mission, pool, authors, TARGET_QUOTA_PER_MISSION)
        all_selected.extend(sel)
        all_rejected.extend(rej)

        save_json(sel, mission_meta_path)
        logger.info("[%s] Finalized %d unique verified targets (%d replaced/skipped)", mission.upper(), len(sel), len(rej))

    save_json(all_selected, out_json)
    save_json(all_rejected, rej_json)
    pd.DataFrame(all_selected).to_csv(out_csv, index=False)

    counts = {m: sum(1 for t in all_selected if t["mission"] == m) for m in ("kepler", "k2", "tess")}
    logger.info("Target collection complete. Unique verified targets per mission: %s", counts)
    return {"selected": all_selected, "rejected": all_rejected, "counts": counts}


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect and verify EXO-SCOPE mission targets.")
    parser.add_argument("--force", action="store_true", help="Re-query NASA Exoplanet Archive and MAST.")
    args = parser.parse_args()
    run_target_collection(force=args.force)


if __name__ == "__main__":
    main()
