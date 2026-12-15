"""Extract ML-ready transit features and train a GroupKFold baseline classifier.

Implements the EXO-SCOPE / exotransit ML Data Model Training Blueprint:
- Stitches target observations (per mission) and removes non-finite/quality-flagged points
- Applies sliding Tukey biweight detrending (`wotan`, cval=5.0) to prevent transit depth erosion
- Runs Astropy BoxLeastSquares (BLS) periodogram + Kovacs SDE
- Computes vetting features: odd-even sigma & relative depth diff, secondary eclipse depth & SNR,
  duty cycle, and sinusoidal vs box harmonic log-likelihood delta
- Generates 201-bin global and 61-bin local phase-folded light-curve vectors
- Trains and evaluates a class-balanced RandomForest / GradientBoosting baseline using
  StratifiedGroupKFold / GroupKFold grouped strictly by `target_id` to prevent data leakage.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from typing import Any

from astropy.timeseries import BoxLeastSquares
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from wotan import flatten

try:
    from scripts.pipeline_utils import (
        MANIFESTS_DIR,
        ML_READY_DIR,
        PROJECT_ROOT,
        load_json,
        save_json,
        setup_logger,
    )
except ImportError:
    from pipeline_utils import (
        MANIFESTS_DIR,
        ML_READY_DIR,
        PROJECT_ROOT,
        load_json,
        save_json,
        setup_logger,
    )

logger = setup_logger("extract_ml_features")


def _box_depth(phase: np.ndarray, flux: np.ndarray, center: float, half_width: float) -> tuple[float, float, int]:
    """Compute robust median transit depth and uncertainty inside a phase box."""
    dist = np.abs(((phase - center + 0.5) % 1.0) - 0.5)
    in_box = dist <= half_width
    out_box = dist > max(half_width * 1.5, 0.08)
    n_in = int(in_box.sum())
    if n_in < 3 or out_box.sum() < 10:
        return 0.0, 1.0, n_in
    in_med = float(np.nanmedian(flux[in_box]))
    out_med = float(np.nanmedian(flux[out_box]))
    depth = max(0.0, out_med - in_med)
    mad_in = float(np.nanmedian(np.abs(flux[in_box] - in_med))) * 1.4826
    mad_out = float(np.nanmedian(np.abs(flux[out_box] - out_med))) * 1.4826
    err = float(np.sqrt((mad_in ** 2) / max(n_in, 1) + (mad_out ** 2) / max(int(out_box.sum()), 1)))
    return depth, max(err, 1e-6), n_in


def _bin_phase_curve(phase: np.ndarray, flux: np.ndarray, bins: int, p_min: float, p_max: float) -> np.ndarray:
    """Bin a phase-folded flux curve into a fixed-length 1D vector."""
    edges = np.linspace(p_min, p_max, bins + 1)
    out = np.ones(bins, dtype=float)
    idx = np.digitize(phase, edges) - 1
    for b in range(bins):
        vals = flux[idx == b]
        if vals.size > 0:
            out[b] = float(np.nanmedian(vals))
    return out


def extract_features_for_target(
    mission: str,
    target_id: str,
    obs_entries: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Stitch observations, detrend with Tukey biweight, run BLS, and compute ML features."""
    times, fluxes, errs = [], [], []
    for ent in obs_entries:
        csv_rel = ent.get("csv_path")
        if not csv_rel:
            continue
        df = pd.read_csv(PROJECT_ROOT / csv_rel)
        flux_col = ent.get("flux_column_used") or "PDCSAP_FLUX"
        if flux_col not in df.columns:
            flux_col = next((c for c in ("PDCSAP_FLUX", "FLUX", "SAP_FLUX") if c in df.columns), "")
        if not flux_col or "TIME" not in df.columns:
            continue

        mask = df["TIME"].notna() & df[flux_col].notna()
        if "QUALITY" in df.columns:
            mask = mask & (df["QUALITY"] == 0)
        sub = df.loc[mask].copy()
        if len(sub) < 50:
            continue

        med = float(np.nanmedian(sub[flux_col]))
        if not np.isfinite(med) or med == 0:
            continue
        norm_flux = sub[flux_col].to_numpy(dtype=float) / med

        err_col = f"{flux_col}_ERR" if f"{flux_col}_ERR" in sub.columns else ("FLUX_ERR" if "FLUX_ERR" in sub.columns else "")
        if err_col and sub[err_col].notna().any():
            norm_err = sub[err_col].to_numpy(dtype=float) / abs(med)
            norm_err = np.where(np.isfinite(norm_err) & (norm_err > 0), norm_err, np.nanmedian(norm_err[np.isfinite(norm_err)]))
        else:
            norm_err = np.full_like(norm_flux, float(np.nanstd(norm_flux) or 1e-4))

        times.append(sub["TIME"].to_numpy(dtype=float))
        fluxes.append(norm_flux)
        errs.append(norm_err)

    if not times:
        return None

    time = np.concatenate(times)
    flux = np.concatenate(fluxes)
    flux_err = np.concatenate(errs)
    order = np.argsort(time)
    time, flux, flux_err = time[order], flux[order], flux_err[order]

    # Remove non-finite and duplicate timestamps
    finite = np.isfinite(time) & np.isfinite(flux) & np.isfinite(flux_err)
    time, flux, flux_err = time[finite], flux[finite], flux_err[finite]
    _, uniq_idx = np.unique(time, return_index=True)
    time, flux, flux_err = time[uniq_idx], flux[uniq_idx], flux_err[uniq_idx]
    if len(time) < 100:
        return None

    # Sliding Tukey Biweight detrending (cval=5.0 prevents transit depth erosion)
    baseline = float(time[-1] - time[0])
    window_length = float(np.clip(1.2, 0.5, max(0.6, min(2.0, baseline / 4.0))))
    flat_flux, _ = flatten(
        time,
        flux,
        window_length=window_length,
        method="biweight",
        cval=5.0,
        return_trend=True,
    )
    valid = np.isfinite(flat_flux)
    time_c, flux_c, err_c = time[valid], flat_flux[valid], flux_err[valid]
    if len(time_c) < 80:
        return None

    rms = float(np.nanstd(flux_c))
    err_c = np.where(err_c > 0, err_c, max(rms, 1e-4))

    # Astropy BoxLeastSquares periodogram (0.4 - 15.0 d)
    max_p = min(15.0, max(1.0, (time_c[-1] - time_c[0]) * 0.48))
    min_p = 0.4
    if max_p <= min_p:
        return None

    bls = BoxLeastSquares(time_c, flux_c, dy=err_c)
    durations = np.linspace(0.04, min(0.30, min_p * 0.4), 8)
    auto_periods = bls.autoperiod(durations, minimum_period=min_p, maximum_period=max_p, frequency_factor=1.0)
    if len(auto_periods) > 12000:
        # Cap frequency grid to max_n_periods=12000 for multi-year TESS baselines
        freqs = np.linspace(1.0 / max_p, 1.0 / min_p, 12000)
        trial_periods = 1.0 / freqs[::-1]
        periodogram = bls.power(trial_periods, durations)
    else:
        periodogram = bls.power(auto_periods, durations)
    power = np.asarray(periodogram.power, dtype=float)
    best_idx = int(np.nanargmax(power))
    period = float(periodogram.period[best_idx])
    t0 = float(periodogram.transit_time[best_idx])
    duration = float(periodogram.duration[best_idx])
    depth = float(periodogram.depth[best_idx])
    depth_err = float(periodogram.depth_err[best_idx]) if hasattr(periodogram, "depth_err") else max(rms, 1e-5)

    p_mean = float(np.nanmean(power))
    p_std = float(np.nanstd(power)) or 1e-9
    sde = float((power[best_idx] - p_mean) / p_std)
    snr = float(depth / max(depth_err, 1e-6))

    # Phase folding and vetting metrics
    phase_full = ((time_c - t0 + 0.5 * period) % period) / period - 0.5  # [-0.5, 0.5]
    half_w = min(0.1, (duration / period) * 0.5)
    n_transits = int(np.floor((time_c[-1] - time_c[0]) / period)) + 1

    # Odd vs even transit depth test (catches P/2 binary aliasing)
    epoch = np.round((time_c - t0) / period).astype(int)
    odd_mask = (epoch % 2) != 0
    even_mask = (epoch % 2) == 0
    d_odd, e_odd, _ = _box_depth(phase_full[odd_mask], flux_c[odd_mask], 0.0, half_w)
    d_even, e_even, _ = _box_depth(phase_full[even_mask], flux_c[even_mask], 0.0, half_w)
    odd_even_sigma = abs(d_odd - d_even) / float(np.sqrt(e_odd ** 2 + e_even ** 2))
    max_d = max(d_odd, d_even, depth, 1e-6)
    odd_even_relative = abs(d_odd - d_even) / max_d

    # Secondary eclipse scan across phases 0.25..0.75 (shifted to [-0.5, 0.5] -> |phase| in [0.25, 0.5])
    best_sec_d, best_sec_snr = 0.0, 0.0
    for c_phase in np.linspace(0.25, 0.75, 21):
        c_shifted = c_phase if c_phase <= 0.5 else c_phase - 1.0
        sd, se, _ = _box_depth(phase_full, flux_c, c_shifted, half_w)
        ssnr = sd / max(se, 1e-6)
        if ssnr > best_sec_snr:
            best_sec_d, best_sec_snr = sd, ssnr

    # Harmonic sinusoidal vs box check (proxy delta log-likelihood)
    angles = 2.0 * np.pi * phase_full
    design = np.column_stack([np.ones_like(angles), np.cos(angles), np.sin(angles)])
    coef, *_ = np.linalg.lstsq(design, flux_c, rcond=None)
    sin_resid = flux_c - design @ coef
    box_model = np.ones_like(flux_c)
    box_model[np.abs(phase_full) <= half_w] = 1.0 - depth
    box_resid = flux_c - box_model
    chi2_sin = float(np.sum((sin_resid / err_c) ** 2))
    chi2_box = float(np.sum((box_resid / err_c) ** 2))
    harmonic_delta_ll = 0.5 * (chi2_box - chi2_sin)

    # Global (201) and Local (61) phase-folded vectors
    global_vec = _bin_phase_curve(phase_full, flux_c, 201, -0.5, 0.5)
    local_half = max(0.02, min(0.25, 2.0 * (duration / period)))
    local_vec = _bin_phase_curve(phase_full, flux_c, 61, -local_half, local_half)

    first = obs_entries[0]
    row = {
        "mission": mission,
        "target_id": target_id,
        "target_name": first.get("target_name", ""),
        "classification": first.get("classification", "Unknown"),
        "ml_label": int(first.get("ml_label", -1)),
        "bls_period_d": period,
        "bls_duration_d": duration,
        "duty_cycle": duration / period,
        "primary_depth": depth,
        "sde": sde,
        "snr": snr,
        "n_transits": n_transits,
        "odd_even_sigma": float(odd_even_sigma),
        "odd_even_relative": float(odd_even_relative),
        "secondary_depth": float(best_sec_d),
        "secondary_snr": float(best_sec_snr),
        "harmonic_delta_log_likelihood": float(harmonic_delta_ll),
        "star_teff_k": first.get("st_teff_k"),
        "star_radius_solar": first.get("st_rad_solar"),
        "star_mass_solar": first.get("st_mass_solar"),
        "catalog_period_d": first.get("catalog_period_d"),
        "global_view_201": global_vec.tolist(),
        "local_view_61": local_vec.tolist(),
    }
    return row


def run_feature_extraction_and_baseline() -> dict[str, Any]:
    """Extract ML-ready features for all validated targets and run GroupKFold evaluation."""
    manifest_path = MANIFESTS_DIR / "dataset_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"{manifest_path} missing.")

    entries = load_json(manifest_path)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in entries:
        if e.get("csv_path"):
            grouped[(e["mission"], e["target_id"])].append(e)

    records: list[dict[str, Any]] = []
    for (mission, tid), obs_list in grouped.items():
        try:
            feat = extract_features_for_target(mission, tid, obs_list)
            if feat is not None:
                records.append(feat)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Feature extraction failed for %s (%s): %s", tid, mission, exc)

    ML_READY_DIR.mkdir(parents=True, exist_ok=True)
    save_json(records, ML_READY_DIR / "ml_features_with_curves.json")

    tabular_cols = [
        "mission", "target_id", "target_name", "classification", "ml_label",
        "bls_period_d", "bls_duration_d", "duty_cycle", "primary_depth",
        "sde", "snr", "n_transits", "odd_even_sigma", "odd_even_relative",
        "secondary_depth", "secondary_snr", "harmonic_delta_log_likelihood",
        "star_teff_k", "star_radius_solar", "star_mass_solar", "catalog_period_d",
    ]
    df_tab = pd.DataFrame([{c: r[c] for c in tabular_cols} for r in records])
    df_tab.to_csv(ML_READY_DIR / "ml_tabular_features.csv", index=False)

    # Train/Evaluate supervised GroupKFold baseline on confirmed (1) vs false positive (0)
    sup = df_tab[df_tab["ml_label"].isin([0, 1])].reset_index(drop=True)
    feature_cols = [
        "bls_period_d", "bls_duration_d", "duty_cycle", "primary_depth",
        "sde", "snr", "n_transits", "odd_even_sigma", "odd_even_relative",
        "secondary_depth", "secondary_snr", "harmonic_delta_log_likelihood",
        "star_teff_k", "star_radius_solar",
    ]
    metrics: dict[str, Any] = {
        "total_targets_extracted": len(df_tab),
        "supervised_samples_confirmed_vs_fp": len(sup),
        "class_counts": sup["classification"].value_counts().to_dict(),
    }

    if len(sup) >= 10 and sup["ml_label"].nunique() == 2:
        X = sup[feature_cols]
        y = sup["ml_label"].to_numpy(dtype=int)
        groups = sup["target_id"].to_numpy()
        n_splits = min(5, int(sup.groupby("ml_label")["target_id"].nunique().min()))
        if n_splits >= 2:
            cv = StratifiedGroupKFold(n_splits=n_splits)
            oof_probs = np.zeros(len(sup), dtype=float)
            for train_idx, val_idx in cv.split(X, y, groups):
                pipe = Pipeline([
                    ("imputer", SimpleImputer(strategy="median")),
                    ("clf", RandomForestClassifier(
                        n_estimators=200,
                        class_weight="balanced",
                        random_state=42,
                    )),
                ])
                pipe.fit(X.iloc[train_idx], y[train_idx])
                oof_probs[val_idx] = pipe.predict_proba(X.iloc[val_idx])[:, 1]

            oof_pred = (oof_probs >= 0.5).astype(int)
            metrics["cv_folds"] = n_splits
            metrics["roc_auc"] = round(float(roc_auc_score(y, oof_probs)), 4)
            metrics["pr_auc"] = round(float(average_precision_score(y, oof_probs)), 4)
            metrics["f1_score"] = round(float(f1_score(y, oof_pred)), 4)

    save_json(metrics, ML_READY_DIR / "baseline_cv_metrics.json")
    logger.info("ML feature extraction & baseline summary: %s", metrics)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract EXO-SCOPE ML features and run GroupKFold baseline.")
    parser.parse_args()
    run_feature_extraction_and_baseline()


if __name__ == "__main__":
    main()
