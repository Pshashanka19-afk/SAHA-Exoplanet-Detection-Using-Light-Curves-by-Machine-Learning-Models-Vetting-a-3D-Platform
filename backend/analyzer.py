"""Compact, code-efficient ML + astrophysics analyzer for EXO-SCOPE / SAHA.

Takes raw (time, flux) arrays (or a target from the collected Kepler/K2/TESS
datasets) and derives all 21 detection, ML vetting, astrophysics, NASA archive,
and observational deliverables.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any
import uuid

from astropy.timeseries import BoxLeastSquares
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from wotan import flatten

from scripts.extract_ml_features import _bin_phase_curve, _box_depth
from scripts.pipeline_utils import MANIFESTS_DIR, ML_READY_DIR, TAP_URL

PROJECT_ROOT = Path(__file__).resolve().parent.parent

MODEL_PATH = PROJECT_ROOT / "models" / "exoscope_rf.joblib"
OUTPUTS_DIR = PROJECT_ROOT / "datasets" / "outputs"

AU_KM = 149_597_870.7
R_SUN_KM = 695_700.0
R_EARTH_KM = 6_378.1
R_JUP_KM = 71_492.0
R_SUN_TO_EARTH = R_SUN_KM / R_EARTH_KM
R_JUP_TO_EARTH = R_JUP_KM / R_EARTH_KM
R_SUN_TO_AU = (R_SUN_KM * 1000.0) / (AU_KM * 1000.0)
M_SUN_KG = 1.98847e30
M_EARTH_KG = 5.9722e24
M_JUP_TO_EARTH = 317.83
T_EFF_SUN = 5772.0
KOPPARAPU_T_SUN = 5780.0
DEEP_ECLIPSE_R_EARTH = 2.0 * R_JUP_TO_EARTH  # 22.418 R_earth (= 2 R_jup)
BOND_ALBEDO_ASSUMED = 0.30
G_CONST = 6.67430e-11
K_B = 1.380649e-23
PROTON_MASS = 1.6726219e-27

_HZ_COEFFS = {
    "rg": (1.107, 1.332e-4, 1.58e-8, -8.308e-12, -1.931e-15),
    "mg": (0.356, 6.171e-5, 1.698e-9, -3.198e-12, -5.575e-16),
}

FEATURE_COLS = [
    "bls_period_d", "bls_duration_d", "duty_cycle", "primary_depth",
    "sde", "snr", "n_transits", "odd_even_sigma", "odd_even_relative",
    "secondary_depth", "secondary_snr", "harmonic_delta_log_likelihood",
    "u_shape_flatness", "star_teff_k", "star_radius_solar",
]


def _u_shape_flatness(local_vec: list[float] | np.ndarray) -> float:
    """Measure bottom flatness from 61-bin local transit vector (U-shape ~0.9, V-shape <0.65)."""
    arr = np.asarray(local_vec, dtype=float)
    if arr.size < 41:
        return 0.8
    baseline = float(np.nanmedian(np.concatenate([arr[:10], arr[-10:]])))
    # Local view spans [-2*dur, +2*dur], so transit [-0.5*dur, +0.5*dur] sits at indices ~23..37
    core_dip = max(0.0, baseline - float(np.nanmedian(arr[28:33])))
    inner_dip = max(0.0, baseline - float(np.nanmedian(np.concatenate([arr[25:28], arr[33:36]]))))
    if core_dip <= 1e-7:
        return 0.0
    return float(np.clip(inner_dip / core_dip, 0.0, 1.5))


def get_or_train_model() -> Pipeline | None:
    """Load persisted RandomForest pipeline or train from extracted dataset features."""
    if MODEL_PATH.exists():
        return joblib.load(MODEL_PATH)

    feat_path = ML_READY_DIR / "ml_features_with_curves.json"
    if not feat_path.exists():
        return None
    rows = json.loads(feat_path.read_text(encoding="utf-8"))
    sup = [r for r in rows if r.get("ml_label") in (0, 1)]
    if len(sup) < 10:
        return None

    for r in sup:
        r["u_shape_flatness"] = _u_shape_flatness(r.get("local_view_61", []))

    df = pd.DataFrame(sup)
    X = df[FEATURE_COLS]
    y = df["ml_label"].to_numpy(dtype=int)
    pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("clf", RandomForestClassifier(n_estimators=250, class_weight="balanced", random_state=42)),
    ])
    pipe.fit(X, y)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(pipe, MODEL_PATH)
    return pipe


def _spectral_type(teff: float) -> str:
    """Classify host star spectral type from effective temperature in Kelvin."""
    for limit, s_type in ((30000, "O"), (10000, "B"), (7500, "A"), (6000, "F"), (5200, "G"), (3700, "K")):
        if teff >= limit:
            return s_type
    return "M"


def _estimate_mass_earth(r_earth: float) -> float:
    """Estimate mass in Earth masses using Chen & Kipping (2017) continuous relations.

    - Terran (R < 1.23 R_E): R = 1.008 * M^0.279  => M = (R / 1.008)^(1 / 0.279)
    - Neptunian (1.23 <= R < 14.3 R_E): R = 0.808 * M^0.589 => M = (R / 0.808)^(1 / 0.589)
    - Jovian/degenerate (R >= 14.3 R_E): mass is degenerate (S = -0.044); returns 1 M_J
      reference (317.83 M_E) solely so downstream float metrics do not crash, while
      _mass_source_label explicitly flags that forecasting is not uniquely constrained.
    """
    r_safe = max(float(r_earth), 1e-6)
    if r_safe < 1.23:
        return float((r_safe / 1.008) ** (1.0 / 0.279))
    if r_safe < 14.3:
        return float((r_safe / 0.808) ** (1.0 / 0.589))
    return float(M_JUP_TO_EARTH)


def _mass_source_label(rv_mass: float | None, r_earth: float) -> str:
    """Describe whether mass came from RV measurements or which Chen & Kipping regime applies."""
    if rv_mass is not None:
        return "Radial Velocity Catalog (Measured)"
    if r_earth < 1.23:
        return "Estimated — Chen & Kipping (2017) Terran Law"
    if r_earth < 14.3:
        return "Estimated — Chen & Kipping (2017) Neptunian Law"
    return "Degenerate Jovian Regime (R >= 14.3 R_E; 1 M_J Ref; Forecaster Needed)"


def _composition(density: float, r_earth: float) -> str:
    if r_earth >= 6.0 or density < 1.6:
        return "Gas Giant (H/He Envelope)"
    if r_earth >= 2.2 or density < 3.5:
        return "Water / Sub-Neptune World"
    return "Terrestrial (Rocky / Silicate-Iron)"


def _earth_similarity_index(
    r_earth: float, density: float, v_esc_kms: float, t_eq: float
) -> tuple[float, float, float]:
    """Compute Schulze-Makuch et al. (2011) 4-parameter Global, Interior, and Surface ESI [0, 1]."""
    def _term(val: float, ref: float, w: float) -> float:
        sim = max(0.0, 1.0 - abs(val - ref) / max(val + ref, 1e-6))
        return float(sim ** (w / 4.0))

    esi_r = _term(r_earth, 1.0, 0.57)
    esi_rho = _term(density, 5.51, 1.07)
    esi_v = _term(v_esc_kms, 11.186, 0.70)
    esi_t = _term(t_eq, 288.0, 5.58)
    global_esi = float(np.clip(esi_r * esi_rho * esi_v * esi_t, 0.0, 1.0))
    interior_esi = float(np.clip(math.sqrt(esi_r * esi_rho), 0.0, 1.0))
    surface_esi = float(np.clip(math.sqrt(esi_v * esi_t), 0.0, 1.0))
    return round(global_esi, 3), round(interior_esi, 3), round(surface_esi, 3)


def _kopparapu_hz(star_teff: float, star_rad: float) -> tuple[float | None, float | None, float]:
    """Compute L/L_Sun (IAU Teff_Sun=5772 K) and Kopparapu+2013/2014 conservative HZ [AU]."""
    l_star = (star_rad ** 2) * ((star_teff / T_EFF_SUN) ** 4)
    if not (2600.0 <= star_teff <= 7200.0):
        return None, None, l_star
    t_s = star_teff - KOPPARAPU_T_SUN

    def _seff(key: str) -> float:
        s0, a, b, c, d = _HZ_COEFFS[key]
        return s0 + a * t_s + b * (t_s ** 2) + c * (t_s ** 3) + d * (t_s ** 4)

    hz_in = math.sqrt(l_star / max(_seff("rg"), 1e-6))
    hz_out = math.sqrt(l_star / max(_seff("mg"), 1e-6))
    return hz_in, hz_out, l_star


_TARGET_DISTANCES_CACHE: dict[str, dict[str, Any]] | None = None


def _load_target_distances() -> dict[str, dict[str, Any]]:
    """Load local verified stellar distances/parallaxes keyed by target_id and mission|target_id."""
    global _TARGET_DISTANCES_CACHE
    if _TARGET_DISTANCES_CACHE is not None:
        return _TARGET_DISTANCES_CACHE
    table: dict[str, dict[str, Any]] = {}
    path = MANIFESTS_DIR / "target_distances.json"
    if path.is_file():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            for row in payload.get("targets", []):
                tid = str(row.get("target_id", "")).strip()
                mission = str(row.get("mission", "")).strip().lower()
                dist_pc = row.get("distance_pc") or row.get("sy_dist")
                if tid and dist_pc is not None and float(dist_pc) > 0:
                    entry = {
                        "distance_pc": float(dist_pc),
                        "parallax_mas": float(row["parallax_mas"]) if row.get("parallax_mas") else (float(row["sy_plx"]) if row.get("sy_plx") else None),
                        "source_name": row.get("source_name") or row.get("target_name"),
                        "galactic_l_deg": float(row["galactic_l_deg"]) if row.get("galactic_l_deg") is not None else None,
                        "galactic_b_deg": float(row["galactic_b_deg"]) if row.get("galactic_b_deg") is not None else None,
                        "constellation": row.get("constellation"),
                        "jmag": float(row["jmag"]) if row.get("jmag") is not None else None,
                    }
                    table[tid.upper()] = entry
                    if mission:
                        table[f"{mission}|{tid.upper()}"] = entry
        except Exception:  # noqa: BLE001
            pass
    _TARGET_DISTANCES_CACHE = table
    return table


def _lookup_nasa_and_distance(target_id: str | None, period_d: float, depth_frac: float) -> dict[str, Any]:
    """Cross-match target against local manifest, distance table, and NASA Exoplanet Archive."""
    if not target_id:
        return {"status": "UNCONFIRMED CANDIDATE (Raw Time/Flux Input)", "distance_pc": None, "matched_name": None}

    targets_path = MANIFESTS_DIR / "selected_targets.json"
    local_match = None
    if targets_path.exists():
        for t in json.loads(targets_path.read_text(encoding="utf-8")):
            if t["target_id"].upper() == target_id.upper():
                local_match = t
                break

    dist_table = _load_target_distances()
    dist_entry = dist_table.get(target_id.upper())
    dist_pc: float | None = dist_entry["distance_pc"] if dist_entry else None
    confirmed_name: str | None = dist_entry.get("source_name") if dist_entry else None

    if dist_pc is None:
        try:
            safe_name = (local_match["target_name"] if local_match else target_id).replace("'", "")
            sql = f"SELECT TOP 1 pl_name, hostname, pl_orbper, sy_dist FROM pscomppars WHERE pl_name='{safe_name}'"
            resp = requests.get(TAP_URL, params={"query": sql, "format": "json"}, timeout=3)
            if resp.ok:
                rows = resp.json()
                if isinstance(rows, list) and rows:
                    dist_pc = rows[0].get("sy_dist")
                    confirmed_name = rows[0].get("pl_name")
        except Exception:  # noqa: BLE001
            pass

    # Prefer locally collected stellar astrometry when available.
    if dist_pc is None and local_match:
        for rel_path in ("datasets/stellar_catalogue/stellar_catalogue.csv",):
            path = PROJECT_ROOT / rel_path
            if path.is_file():
                try:
                    catalog = pd.read_csv(path)
                    name_col = next((c for c in ("hostname", "target_name", "target_id") if c in catalog.columns), None)
                    if name_col:
                        names = catalog[name_col].astype(str).str.casefold()
                        mask = names.isin({str(local_match.get("target_name", "")).casefold(), target_id.casefold()})
                        rows = catalog.loc[mask]
                        if not rows.empty:
                            row = rows.iloc[0]
                            for col in ("st_dist", "sy_dist", "dist", "distance_pc", "dist_pc"):
                                if col in catalog.columns and pd.notna(row[col]) and float(row[col]) > 0:
                                    dist_pc = float(row[col]); break
                            if dist_pc is None:
                                for col in ("st_plx", "plx", "parallax", "parallax_mas"):
                                    if col in catalog.columns and pd.notna(row[col]) and float(row[col]) > 0:
                                        dist_pc = 1000.0 / float(row[col]); break
                except Exception:  # noqa: BLE001
                    pass

    if local_match:
        cat_p = local_match.get("catalog_period_d")
        if cat_p and cat_p > 0:
            p_err = min(abs(period_d - cat_p) / cat_p, abs(period_d - 0.5 * cat_p) / (0.5 * cat_p)) * 100.0
        else:
            p_err = None
        status = f"Matched {local_match['classification']} ({local_match['target_name']})"
        if p_err is not None:
            status += f" | Period Δ = {p_err:.2f}%"
        return {
            "status": status,
            "classification_catalog": local_match["classification"],
            "matched_name": confirmed_name or local_match["target_name"],
            "distance_pc": float(dist_pc) if dist_pc else None,
            "galactic_l_deg": dist_entry.get("galactic_l_deg") if dist_entry else None,
            "galactic_b_deg": dist_entry.get("galactic_b_deg") if dist_entry else None,
            "constellation": dist_entry.get("constellation") if dist_entry else None,
        }

    return {
        "status": "UNCONFIRMED CANDIDATE",
        "distance_pc": float(dist_pc) if dist_pc else None,
        "matched_name": confirmed_name,
        "galactic_l_deg": dist_entry.get("galactic_l_deg") if dist_entry else None,
        "galactic_b_deg": dist_entry.get("galactic_b_deg") if dist_entry else None,
        "constellation": dist_entry.get("constellation") if dist_entry else None,
    }


def load_target_time_flux(mission: str, target_id: str) -> dict[str, Any]:
    """Load and stitch raw TIME and FLUX arrays for a dataset target."""
    manifest = pd.read_csv(MANIFESTS_DIR / "dataset_manifest.csv")
    sub = manifest[(manifest["mission"] == mission.lower()) & (manifest["target_id"] == target_id)]
    sub = sub[sub["csv_path"].notna()]
    if sub.empty:
        raise ValueError(f"No CSV observations found for {target_id} ({mission})")

    times, fluxes, errs = [], [], []
    for _, row in sub.iterrows():
        df = pd.read_csv(PROJECT_ROOT / row["csv_path"])
        fcol = row["flux_column_used"] if row["flux_column_used"] in df.columns else "FLUX"
        mask = df["TIME"].notna() & df[fcol].notna()
        if "QUALITY" in df.columns:
            mask = mask & (df["QUALITY"] == 0)
        clean = df.loc[mask]
        if clean.empty:
            continue
        med = float(np.nanmedian(clean[fcol]))
        if med == 0 or not np.isfinite(med):
            continue
        times.append(clean["TIME"].to_numpy(dtype=float))
        fluxes.append(clean[fcol].to_numpy(dtype=float) / med)
        ecol = f"{fcol}_ERR" if f"{fcol}_ERR" in clean.columns else ("FLUX_ERR" if "FLUX_ERR" in clean.columns else "")
        if ecol and clean[ecol].notna().any():
            errs.append(clean[ecol].to_numpy(dtype=float) / abs(med))
        else:
            errs.append(np.full(len(clean), float(np.nanstd(clean[fcol].to_numpy(dtype=float) / med) or 1e-4)))

    if not times:
        raise ValueError(f"No valid finite photometric observations found for {target_id} ({mission})")

    first = sub.iloc[0]
    dist_table = _load_target_distances()
    dist_entry = dist_table.get(f"{mission.lower()}|{target_id.upper()}") or dist_table.get(target_id.upper())
    star_teff_valid = bool(pd.notna(first.get("st_teff_k")))
    star_rad_valid = bool(pd.notna(first.get("st_rad_solar")))
    star_mass_valid = bool(pd.notna(first.get("st_mass_solar")))
    jmag_val = None
    if "st_jmag" in sub.columns and pd.notna(first.get("st_jmag")):
        jmag_val = float(first["st_jmag"])
    elif dist_entry and dist_entry.get("jmag") is not None:
        jmag_val = float(dist_entry["jmag"])
    return {
        "time": np.concatenate(times),
        "flux": np.concatenate(fluxes),
        "flux_err": np.concatenate(errs),
        "mission": mission.lower(),
        "target_id": target_id,
        "target_name": str(first["target_name"]),
        "star_teff": float(first["st_teff_k"]) if star_teff_valid else T_EFF_SUN,
        "star_rad": float(first["st_rad_solar"]) if star_rad_valid else 1.0,
        "star_mass": float(first["st_mass_solar"]) if star_mass_valid else 1.0,
        "star_jmag": jmag_val,
        "star_teff_valid": star_teff_valid,
        "star_rad_valid": star_rad_valid,
        "star_mass_valid": star_mass_valid,
        "distance_pc": dist_entry["distance_pc"] if dist_entry else None,
    }


_RV_HOST_ALIASES: dict[str, list[str]] = {
    "KIC 10666592": ["HAT-P-7", "HAT-P-7 b"],
    "KIC 11446443": ["TrES-2", "TrES-2 b"],
    "EPIC 220383386": ["HD 3167", "HD 3167 b"],
    "TIC 283722336": ["HD 219134", "HD 219134 b"],
    "TIC 136916387": ["HD 136352", "HD 136352 b"],
    "TIC 261136679": ["HD 39091", "pi Men c"],
    "TIC 332064670": ["55 Cnc", "55 Cnc e"],
    "TIC 188768068": ["HD 158259", "HD 158259 b"],
}


def _lookup_rv_mass(target_id: str | None, target_label: str | None, period_d: float) -> float | None:
    """Return a matching measured RV mass in Earth masses, if present locally."""
    path = PROJECT_ROOT / "datasets" / "radial_velocity" / "rv_stellar_integrated.csv"
    if not path.is_file():
        return None
    try:
        table = pd.read_csv(path)
        if "pl_bmasse" not in table.columns:
            return None
        keys = {str(value).casefold() for value in (target_id, target_label) if value}
        if target_label and "(" in target_label:
            keys.add(target_label.split("(")[-1].rstrip(")").casefold())
        if target_id:
            tid_up = target_id.upper()
            for alias in _RV_HOST_ALIASES.get(tid_up, []):
                keys.add(alias.casefold())
            dist_entry = _load_target_distances().get(tid_up)
            if dist_entry and dist_entry.get("source_name"):
                keys.add(str(dist_entry["source_name"]).casefold())
        match = pd.Series(False, index=table.index)
        for column in ("pl_name", "hostname"):
            if column in table.columns:
                values = table[column].fillna("").astype(str).str.casefold()
                match |= values.isin(keys)
        rows = table.loc[match].copy()
        if rows.empty:
            return None
        if "pl_orbper" in rows.columns:
            periods = pd.to_numeric(rows["pl_orbper"], errors="coerce")
            rel_diff = pd.concat([
                (periods - period_d).abs() / max(period_d, 1e-6),
                (periods - 0.5 * period_d).abs() / max(0.5 * period_d, 1e-6),
                (periods - 2.0 * period_d).abs() / max(2.0 * period_d, 1e-6),
            ], axis=1).min(axis=1)
            rows = rows.assign(_period_delta=rel_diff).sort_values("_period_delta")
            if pd.notna(rows.iloc[0]["_period_delta"]) and float(rows.iloc[0]["_period_delta"]) > 0.25:
                return None
        mass = pd.to_numeric(rows.iloc[0]["pl_bmasse"], errors="coerce")
        return float(mass) if pd.notna(mass) and mass > 0 else None
    except Exception:  # noqa: BLE001
        return None


def _save_plots_and_exports(
    run_dir: Path,
    target_label: str,
    time_c: np.ndarray,
    flux_raw_norm: np.ndarray,
    flux_flat: np.ndarray,
    trend: np.ndarray,
    phase: np.ndarray,
    period: float,
    t0: float,
    duration: float,
    depth: float,
    a_au: float,
    results: dict[str, Any],
) -> dict[str, str]:
    """Generate the 3-panel plot, 2D orbit map, folded CSV, and discovery dossier."""
    run_dir.mkdir(parents=True, exist_ok=True)

    # 1. 3-Panel Transit Plot
    fig, axes = plt.subplots(3, 1, figsize=(10, 8.2))
    axes[0].plot(time_c, flux_raw_norm, ".", ms=2, alpha=0.65, color="#4a90e2", label="Normalized Raw Flux")
    axes[0].plot(time_c, trend, "-", lw=1.2, color="#f5a623", label="Tukey Biweight Trend (cval=5.0)")
    axes[0].set_title(f"{target_label} — Raw Light Curve & Outlier-Robust Detrending")
    axes[0].set_ylabel("Normalized Flux")
    axes[0].legend(fontsize=8)

    axes[1].plot(time_c, flux_flat, ".", ms=2, alpha=0.7, color="#2ecc71")
    axes[1].axhline(1.0 - depth, color="#e74c3c", ls="--", lw=1.0, label=f"Transit Depth = {depth*1e6:.0f} ppm")
    axes[1].set_title("Detrended Light Curve (Transit Depth Preserved)")
    axes[1].set_ylabel("Detrended Flux")
    axes[1].legend(fontsize=8)

    zoom = np.abs(phase) <= min(0.5, max(0.08, 3.0 * duration / period))
    axes[2].plot(phase[zoom] * period * 24.0, flux_flat[zoom], ".", ms=3, alpha=0.55, color="#9b59b6", label="Folded Cadences")
    bins = np.linspace(-min(0.5, max(0.08, 3.0 * duration / period)), min(0.5, max(0.08, 3.0 * duration / period)), 51)
    bx, by = [], []
    for i in range(len(bins) - 1):
        m = (phase >= bins[i]) & (phase < bins[i + 1])
        if m.any():
            bx.append(0.5 * (bins[i] + bins[i + 1]) * period * 24.0)
            by.append(float(np.nanmedian(flux_flat[m])))
    axes[2].plot(bx, by, "-o", ms=3, lw=1.6, color="#ffffff", markeredgecolor="#2c3e50", label="Binned Median")
    axes[2].set_title(f"Phase-Folded Transit (P = {period:.5f} d, Dur = {duration*24:.2f} h)")
    axes[2].set_xlabel("Time from Mid-Transit (hours)")
    axes[2].set_ylabel("Normalized Flux")
    axes[2].legend(fontsize=8)
    for ax in axes:
        ax.grid(alpha=0.25)
    fig.tight_layout()
    p_3panel = run_dir / "three_panel_transit.png"
    fig.savefig(p_3panel, dpi=140)
    plt.close(fig)

    # 2. 2D Solar System Orbit Comparison Map
    fig, ax = plt.subplots(figsize=(6.2, 6.2), subplot_kw={"projection": "polar"})
    ax.set_facecolor("#050814")
    theta = np.linspace(0, 2 * np.pi, 300)
    for name, ref_au, col in (("Mercury (0.39 AU)", 0.387, "#9aa0a6"), ("Venus (0.72 AU)", 0.723, "#e6c98f"), ("Earth (1.00 AU)", 1.0, "#5b9bff")):
        if ref_au <= max(a_au * 1.6, 1.15):
            ax.plot(theta, np.full_like(theta, ref_au), "--", lw=1.0, color=col, alpha=0.65, label=name)
    ax.plot(theta, np.full_like(theta, a_au), "-", lw=2.2, color="#00f5d4", label=f"Detected Orbit ({a_au:.4f} AU)")
    ax.scatter([0], [0], s=140, color="#ffd166", zorder=5, label="Host Star")
    ax.scatter([0.7], [a_au], s=70, color="#00f5d4", edgecolor="white", zorder=6)
    ax.set_rticks([round(v, 2) for v in np.linspace(0, max(a_au * 1.25, 0.2), 4)[1:]])
    ax.set_title(f"{target_label} — 2D Orbital Comparison (a = {a_au:.4f} AU)", pad=14)
    ax.legend(loc="upper right", bbox_to_anchor=(1.25, 1.12), fontsize=7.5)
    fig.tight_layout()
    p_orbit = run_dir / "orbit_map_2d.png"
    fig.savefig(p_orbit, dpi=140)
    plt.close(fig)

    # 3. Folded Light Curve CSV
    p_csv = run_dir / "folded_lightcurve.csv"
    pd.DataFrame({
        "time_days": time_c,
        "phase": phase,
        "flux_raw_norm": flux_raw_norm,
        "flux_detrended": flux_flat,
    }).sort_values("phase").to_csv(p_csv, index=False)

    # 4. NASA Astronomical Discovery Dossier (.txt with 5-epoch forward ephemeris)
    last_t = float(np.nanmax(time_c))
    n_next = math.ceil((last_t - t0) / period)
    epochs = [t0 + (n_next + k) * period for k in range(5)]
    time_frame = results["observational"].get("time_frame", "Input Time Frame")
    bjd_offset = results["observational"].get("bjd_offset")
    epoch_lines = [
        f"  Epoch +{i+1}: {ep:.6f} d ({time_frame})"
        + (f"  |  BJD {ep + bjd_offset:.6f}" if bjd_offset is not None else "")
        for i, ep in enumerate(epochs)
    ]
    dossier_lines = [
        "========================================================================",
        "SAHA — ASTRONOMICAL DISCOVERY & VETTING DOSSIER",
        "========================================================================",
        f"Target:                {target_label}",
        f"Generated (UTC):       {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"NASA Cross-Match:      {results['observational']['nasa_cross_match']}",
        "",
        "--- A. TRANSIT DETECTION & ML CLASSIFICATION ---",
        f"Classification:        {results['detection']['classification']} (P_planet = {results['detection']['probability']:.3f})",
        f"Orbital Period (P):    {period:.6f} days ({period * 24:.2f} hours)",
        f"Transit Depth (delta): {results['detection']['depth_ppm']:.1f} ppm ({results['detection']['depth_pct']:.4f}%)",
        f"Transit Duration:      {results['detection']['duration_hours']:.2f} hours",
        f"Confidence (SDE/SNR):  SDE = {results['detection']['sde']:.2f} | SNR = {results['detection']['snr']:.2f}",
        f"Odd-Even Discrepancy:  {results['detection']['odd_even_sigma']:.2f} sigma (Harmonic 2P corrected: {results['detection']['harmonic_corrected']})",
        "",
        "--- B. PHYSICAL PLANET & SYSTEM PROPERTIES ---",
        f"Planetary Radius:      {results['physics']['radius_earth']:.2f} R_earth ({results['physics']['radius_jupiter']:.3f} R_jup, {results['physics']['radius_km']:.0f} km)",
        f"Radius Note:           Depth -> R_p assumes valid R_star and neglects limb darkening & dilution",
        f"Semi-Major Axis (a):   {a_au:.5f} AU ({results['physics']['semi_major_axis_mkm']:.2f} million km)",
        f"Mass & Source:         {results['physics']['mass_earth']:.2f} M_earth ({results['physics']['mass_jupiter']:.3f} M_jup) [{results['physics']['mass_source']}]",
        f"Bulk Density & Type:   {results['physics']['density_g_cm3']:.2f} g/cm^3 — {results['physics']['composition']}",
        f"Surface Gravity:       {results['physics']['surface_gravity_ms2']:.2f} m/s^2 ({results['physics']['surface_gravity_g']:.2f} g) | v_esc = {results['physics']['escape_velocity_kms']:.2f} km/s",
        f"70 kg Explorer Weight: {results['physics']['human_weight_70kg_kg']:.1f} kg-equivalent",
        f"Host Star:             Teff = {results['physics']['star_teff_k']:.0f} K (Type {results['physics']['star_spectral_type']}), R* = {results['physics']['star_radius_solar']:.3f} R_sun, M* = {results['physics']['star_mass_solar']:.3f} M_sun ({results['physics']['star_mass_source']})",
        f"Distance from Earth:   {results['physics']['distance_display']}",
        f"Climate & Habitability:{results['physics']['habitable_zone_status']} | Teq(A=0.30 assumed) = {results['physics']['equilibrium_temp_k']:.0f} K ({results['physics']['equilibrium_temp_c']:.0f} C) | ESI = {results['physics']['earth_similarity_index']} | {results['physics']['tidal_locking_status']}",
        "",
        "--- C. JWST FEASIBILITY & 5-EPOCH FORWARD EPHEMERIS ---",
        f"Atmospheric Scale H:   {results['observational']['scale_height_km']:.1f} km (assumed mu = {results['observational']['assumed_mu_g_mol']} g/mol)",
        f"JWST TSM (Kempton+18): {results['observational']['jwst_tsm']:.1f} ({results['observational']['jwst_priority']})",
        f"Next 5 Predicted Mid-Transit Epochs ({time_frame}, days):",
    ] + epoch_lines

    p_txt = run_dir / "discovery_dossier.txt"
    p_txt.write_text("\n".join(dossier_lines), encoding="utf-8")

    return {
        "three_panel_plot": p_3panel.name,
        "orbit_map_plot": p_orbit.name,
        "folded_csv": p_csv.name,
        "discovery_dossier": p_txt.name,
    }


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Convert numeric value to a finite JSON-safe float."""
    try:
        fval = float(val)
        return fval if math.isfinite(fval) else default
    except (TypeError, ValueError):
        return default


def analyze_lightcurve(
    time: np.ndarray,
    flux: np.ndarray,
    flux_err: np.ndarray | None = None,
    min_period: float = 0.4,
    max_period: float = 15.0,
    star_teff: float = T_EFF_SUN,
    star_rad: float = 1.0,
    star_mass: float = 1.0,
    target_id: str | None = None,
    target_label: str | None = None,
    star_distance_pc: float | None = None,
    star_jmag: float | None = None,
    mission: str | None = None,
    star_teff_valid: bool = True,
    star_rad_valid: bool = True,
    star_mass_valid: bool = True,
) -> dict[str, Any]:
    """Run end-to-end preprocessing, BLS, ML vetting, astrophysics, and deliverables."""
    star_teff = max(_safe_float(star_teff, T_EFF_SUN), 2000.0)
    star_rad = max(_safe_float(star_rad, 1.0), 0.05)
    star_mass = max(_safe_float(star_mass, 1.0), 0.05)
    min_period = max(_safe_float(min_period, 0.4), 0.05)
    max_period = max(_safe_float(max_period, 15.0), min_period + 0.5)
    jmag_clean: float | None = None
    if star_jmag is not None:
        jf = _safe_float(star_jmag, float("nan"))
        if math.isfinite(jf):
            jmag_clean = jf

    t = np.asarray(time, dtype=float)
    f = np.asarray(flux, dtype=float)
    fe = np.asarray(flux_err, dtype=float) if flux_err is not None else np.full_like(f, np.nan)

    valid = np.isfinite(t) & np.isfinite(f)
    t, f, fe = t[valid], f[valid], fe[valid]
    order = np.argsort(t)
    t, f, fe = t[order], f[order], fe[order]
    _, uniq = np.unique(t, return_index=True)
    t, f, fe = t[uniq], f[uniq], fe[uniq]
    if len(t) < 60:
        raise ValueError("Need at least 60 finite photometric points for transit analysis.")

    med_f = float(np.nanmedian(f))
    scale = med_f if med_f != 0 else 1.0
    f_norm = f / scale
    fe = fe / abs(scale)
    baseline = float(t[-1] - t[0])
    if baseline <= 0.1:
        raise ValueError("Observation time baseline is too short for periodogram search.")
    win = float(np.clip(1.2, 0.5, max(0.6, min(2.0, baseline / 4.0))))

    flat_flux, trend = flatten(t, f_norm, window_length=win, method="biweight", cval=5.0, return_trend=True)
    ok = np.isfinite(flat_flux) & np.isfinite(trend)
    t_c, f_raw_c, f_flat, tr_c, fe_c = t[ok], f_norm[ok], flat_flux[ok], trend[ok], fe[ok]
    if len(t_c) < 60:
        raise ValueError("Fewer than 60 valid points remained after biweight detrending.")
    rms = _safe_float(np.nanstd(f_flat), 1e-4) or 1e-4
    fe_c = np.where(np.isfinite(fe_c) & (fe_c > 0), fe_c, rms)

    eff_max_p = min(float(max_period), max(min_period + 0.5, baseline * 0.48))
    bls = BoxLeastSquares(t_c, f_flat, dy=fe_c)
    d_min = min(0.04, min_period * 0.2)
    d_max = max(d_min * 1.5, min(0.30, min_period * 0.45))
    durations = np.linspace(d_min, d_max, 8)
    auto_p = bls.autoperiod(durations, minimum_period=min_period, maximum_period=eff_max_p, frequency_factor=1.0)
    if len(auto_p) > 12000:
        trial_p = 1.0 / np.linspace(1.0 / eff_max_p, 1.0 / min_period, 12000)[::-1]
        pg = bls.power(trial_p, durations)
    else:
        pg = bls.power(auto_p, durations)

    power = np.asarray(pg.power, dtype=float)
    if not np.isfinite(power).any():
        raise ValueError("BLS periodogram returned no finite power values.")
    best = int(np.nanargmax(power))
    period = max(1e-4, _safe_float(pg.period[best], min_period))
    t0 = _safe_float(pg.transit_time[best], float(t_c[0]))
    duration = max(1e-4, min(period * 0.45, _safe_float(pg.duration[best], d_min)))
    depth = max(1e-6, _safe_float(pg.depth[best], 1e-4))
    raw_d_err = pg.depth_err[best] if hasattr(pg, "depth_err") else rms
    depth_err = max(1e-6, _safe_float(raw_d_err, rms))
    p_std = _safe_float(np.nanstd(power), 1e-9) or 1e-9
    sde = _safe_float((power[best] - np.nanmean(power)) / p_std, 0.0)
    snr = _safe_float(depth / depth_err, 0.0)

    # Odd/even check & P/2 -> 2P harmonic correction
    def _eval_vet(p_val: float) -> tuple[np.ndarray, float, float, float, float, float]:
        ph = ((t_c - t0 + 0.5 * p_val) % p_val) / p_val - 0.5
        hw = min(0.1, (duration / p_val) * 0.5)
        ep = np.round((t_c - t0) / p_val).astype(int)
        d_odd, e_odd, _ = _box_depth(ph[ep % 2 != 0], f_flat[ep % 2 != 0], 0.0, hw)
        d_even, e_even, _ = _box_depth(ph[ep % 2 == 0], f_flat[ep % 2 == 0], 0.0, hw)
        oe_sig = abs(d_odd - d_even) / float(np.sqrt(e_odd ** 2 + e_even ** 2))
        oe_rel = abs(d_odd - d_even) / max(d_odd, d_even, depth, 1e-6)
        sec_d, sec_s = 0.0, 0.0
        for cp in np.linspace(0.25, 0.75, 21):
            sd, se, _ = _box_depth(ph, f_flat, cp if cp <= 0.5 else cp - 1.0, hw)
            if sd / max(se, 1e-6) > sec_s:
                sec_d, sec_s = sd, sd / max(se, 1e-6)
        return ph, hw, oe_sig, oe_rel, sec_d, sec_s

    phase, half_w, oe_sigma, oe_rel, sec_depth, sec_snr = _eval_vet(period)
    harmonic_corrected = False
    if oe_sigma >= 5.0 and oe_rel >= 0.30 and (period * 2.0) <= eff_max_p:
        period *= 2.0
        harmonic_corrected = True
        phase, half_w, oe_sigma, oe_rel, sec_depth, sec_snr = _eval_vet(period)

    ang = 2.0 * np.pi * phase
    des = np.column_stack([np.ones_like(ang), np.cos(ang), np.sin(ang)])
    coef, *_ = np.linalg.lstsq(des, f_flat, rcond=None)
    chi_sin = float(np.sum(((f_flat - des @ coef) / fe_c) ** 2))
    box_m = np.where(np.abs(phase) <= half_w, 1.0 - depth, 1.0)
    chi_box = float(np.sum(((f_flat - box_m) / fe_c) ** 2))
    harm_dll = 0.5 * (chi_box - chi_sin)

    local_vec = _bin_phase_curve(phase, f_flat, 61, -max(0.02, min(0.25, 2.0 * duration / period)), max(0.02, min(0.25, 2.0 * duration / period)))
    u_flat = _u_shape_flatness(local_vec)
    n_transits = int(np.floor(baseline / period)) + 1

    # Derive approximate planet radius before ML gating so deep eclipses use physical size
    # (R_p >= 22.42 R_earth = 2 R_J) when valid R_star is available, else depth >= 0.04.
    r_earth = float(star_rad * R_SUN_TO_EARTH * math.sqrt(depth))
    r_jup = r_earth * (R_EARTH_KM / R_JUP_KM)
    r_km = r_earth * R_EARTH_KM
    deep_eclipse_flag = (r_earth >= DEEP_ECLIPSE_R_EARTH) if star_rad_valid else (depth >= 0.04)

    # ML prediction + physical deep-eclipse guard
    feat_row = pd.DataFrame([{
        "bls_period_d": _safe_float(period), "bls_duration_d": _safe_float(duration),
        "duty_cycle": _safe_float(duration / period),
        "primary_depth": _safe_float(depth), "sde": _safe_float(sde), "snr": _safe_float(snr),
        "n_transits": n_transits,
        "odd_even_sigma": _safe_float(oe_sigma), "odd_even_relative": _safe_float(oe_rel),
        "secondary_depth": _safe_float(sec_depth), "secondary_snr": _safe_float(sec_snr),
        "harmonic_delta_log_likelihood": _safe_float(harm_dll), "u_shape_flatness": _safe_float(u_flat),
        "star_teff_k": _safe_float(star_teff, T_EFF_SUN), "star_radius_solar": _safe_float(star_rad, 1.0),
    }]).replace([np.inf, -np.inf], np.nan)
    model = get_or_train_model()
    prob_planet = float(model.predict_proba(feat_row)[0, 1]) if model is not None else (0.85 if sde >= 6.0 else 0.3)
    if deep_eclipse_flag or (oe_sigma >= 5.0 and oe_rel >= 0.30) or (sec_snr >= 6.0 and sec_depth > 0.2 * depth):
        prob_planet = min(prob_planet, 0.15)
    cls_label = "Planet Candidate" if prob_planet >= 0.5 else "Eclipsing Binary (False Positive)"

    # Physics derivations (IAU 2015 nominal constants)
    p_sec = period * 86400.0
    m_star_kg = star_mass * M_SUN_KG
    a_m = (G_CONST * m_star_kg * (p_sec ** 2) / (4.0 * math.pi ** 2)) ** (1.0 / 3.0)
    a_au = a_m / (AU_KM * 1000.0)
    a_mkm = a_au * AU_KM / 1e6

    rv_mass = _lookup_rv_mass(target_id, target_label, period)
    m_earth = rv_mass if rv_mass is not None else _estimate_mass_earth(r_earth)
    mass_is_estimated = rv_mass is None
    m_jup = m_earth / M_JUP_TO_EARTH
    density = 5.51 * m_earth / max(r_earth ** 3, 1e-9)
    grav_ms2 = (G_CONST * m_earth * M_EARTH_KG) / max((r_km * 1000.0) ** 2, 1.0)
    grav_g = grav_ms2 / 9.80665
    v_esc_kms = 11.186 * math.sqrt(max(m_earth, 0.0) / max(r_earth, 1e-6))
    weight_70kg = 70.0 * grav_g
    orbital_vel_kms = (2.0 * math.pi * a_au * AU_KM) / p_sec
    orbital_vel_ratio = orbital_vel_kms / 29.78

    hz_in, hz_out, l_star = _kopparapu_hz(star_teff, star_rad)
    insol = l_star / max(a_au ** 2, 1e-8)
    rs_over_a = (star_rad * R_SUN_TO_AU) / max(a_au, 1e-8)
    t_eq_tsm = star_teff * math.sqrt(rs_over_a) * ((0.25 * (1.0 - 0.0)) ** 0.25)
    t_eq = star_teff * math.sqrt(rs_over_a) * ((0.25 * (1.0 - BOND_ALBEDO_ASSUMED)) ** 0.25)

    if hz_in is None or hz_out is None:
        hz_status = "HZ Unavailable (Teff outside 2,600–7,200 K)"
    elif hz_in <= a_au <= hz_out:
        hz_status = "Inside Conservative Habitable Zone"
    elif a_au < hz_in:
        hz_status = "Too Hot (Inside Inner HZ Edge)"
    else:
        hz_status = "Too Cold (Outside Outer HZ Edge)"

    esi, esi_interior, esi_surface = _earth_similarity_index(r_earth, density, v_esc_kms, t_eq)
    tidal_lock = "Tidally Locked Eyeball World" if period < 25.0 else "Non-Synchronous Rotation Possible"

    mu_g_mol = 18.0 if r_earth < 1.5 else (4.0 if r_earth < 2.75 else 2.3)
    scale_h_km = (8.314462618 * t_eq) / (mu_g_mol * max(grav_ms2, 0.1))

    # Kempton et al. (2018) TSM (A = 0 equilibrium temperature + 10^(-mJ / 5))
    tsm_c = 0.190 if r_earth < 1.5 else (1.26 if r_earth < 2.75 else (1.28 if r_earth < 4.0 else 1.15))
    tsm_base = tsm_c * (r_earth ** 3) * t_eq_tsm / (max(m_earth, 0.1) * (star_rad ** 2))
    tsm_calibrated = jmag_clean is not None
    if tsm_calibrated:
        tsm = tsm_base * (10.0 ** (-jmag_clean / 5.0))
        if r_earth >= 10.0:
            jwst_prio = "Outside Calibration (R >= 10 R_E)"
        elif r_earth < 1.5:
            jwst_prio = "High Priority" if tsm > 10.0 else "Below Kempton Cutoff"
        else:
            jwst_prio = "High Priority" if tsm > 90.0 else "Below Kempton Cutoff"
    else:
        tsm = tsm_base
        jwst_prio = "Brightness-Uncalibrated (No J-mag)"

    nasa_info = _lookup_nasa_and_distance(target_id, period, depth)
    dist_pc = _safe_float(star_distance_pc, 0.0) or _safe_float(nasa_info["distance_pc"], 0.0) or None
    if dist_pc is not None and dist_pc <= 0:
        dist_pc = None
    dist_ly = dist_pc * 3.26156 if dist_pc else None
    dist_disp = (
        f"{dist_ly:.1f} Light-Years ({dist_pc:.1f} pc)"
        if dist_pc else "N/A (no stellar distance metadata)"
    )

    odd_even_passed = not (oe_sigma >= 5.0 and oe_rel >= 0.30)
    sec_eclipse_passed = not (sec_snr >= 6.0 and sec_depth > 0.2 * depth)

    m_norm = (mission or "").strip().lower()
    if not m_norm and target_id:
        tid_u = target_id.upper()
        m_norm = "kepler" if tid_u.startswith("KIC") else ("k2" if tid_u.startswith("EPIC") else ("tess" if tid_u.startswith("TIC") else ""))
    if m_norm in ("kepler", "k2"):
        time_frame, bjd_offset = "BKJD", 2454833.0
    elif m_norm == "tess":
        time_frame, bjd_offset = "BTJD", 2457000.0
    else:
        time_frame, bjd_offset = "Input Time Frame", None

    label = target_label or target_id or "Custom Light Curve"
    safe_slug = "".join(ch if ch.isalnum() else "_" for ch in (target_id or label)).strip("_")[:24] or "run"
    run_id = f"{safe_slug}_{uuid.uuid4().hex[:6]}"
    payload: dict[str, Any] = {
        "run_id": run_id,
        "target": label,
        "detection": {
            "period_days": round(period, 6),
            "period_hours": round(period * 24.0, 2),
            "depth_ppm": round(depth * 1e6, 1),
            "depth_pct": round(depth * 100.0, 4),
            "duration_hours": round(duration * 24.0, 2),
            "sde": round(sde, 2),
            "snr": round(snr, 2),
            "classification": cls_label,
            "probability": round(prob_planet, 4),
            "odd_even_sigma": round(oe_sigma, 2),
            "odd_even_passed": odd_even_passed,
            "secondary_snr": round(sec_snr, 2),
            "secondary_depth_ppm": round(sec_depth * 1e6, 1),
            "secondary_eclipse_passed": sec_eclipse_passed,
            "u_shape_flatness": round(u_flat, 3),
            "harmonic_corrected": harmonic_corrected,
            "deep_eclipse_criterion": f"R_p >= {DEEP_ECLIPSE_R_EARTH:.2f} R_E" if star_rad_valid else "depth >= 0.04 (fallback: R* unavailable)",
        },
        "physics": {
            "radius_earth": round(r_earth, 2),
            "radius_jupiter": round(r_jup, 3),
            "radius_km": round(r_km, 0),
            "radius_approximate": True,
            "semi_major_axis_au": round(a_au, 5),
            "semi_major_axis_mkm": round(a_mkm, 2),
            "orbital_velocity_kms": round(orbital_vel_kms, 2),
            "orbital_velocity_earth_ratio": round(orbital_vel_ratio, 2),
            "year_length_days": round(period, 3),
            "year_vs_earth": f"{period:.2f} days vs Earth 365.25 days",
            "mass_earth": round(m_earth, 2),
            "mass_jupiter": round(m_jup, 3),
            "mass_source": _mass_source_label(rv_mass, r_earth),
            "mass_is_estimated": mass_is_estimated,
            "density_g_cm3": round(density, 2),
            "composition": _composition(density, r_earth),
            "surface_gravity_ms2": round(grav_ms2, 2),
            "surface_gravity_g": round(grav_g, 2),
            "escape_velocity_kms": round(v_esc_kms, 2),
            "human_weight_70kg_kg": round(weight_70kg, 1),
            "star_teff_k": round(star_teff, 0),
            "star_spectral_type": _spectral_type(star_teff),
            "star_radius_solar": round(star_rad, 3),
            "star_radius_source": "Catalog / Input" if star_rad_valid else "Fallback 1.0 R_sun (catalog R* unavailable)",
            "star_mass_solar": round(star_mass, 3),
            "star_mass_source": "Catalog / Input" if star_mass_valid else "Fallback 1.0 M_sun (catalog M* unavailable)",
            "star_jmag": round(jmag_clean, 3) if jmag_clean is not None else None,
            "star_luminosity_solar": round(l_star, 3),
            "solar_comparison": "Sun: 5,772 K (IAU 2015), G class, 1.0 R_sun, 1.0 L_sun",
            "earth_comparison": "Earth: 1.0 R_earth (6,378.1 km eq.), 5.51 g/cm^3, 11.186 km/s v_esc, 365.256 d",
            "distance_ly": round(dist_ly, 1) if dist_ly else None,
            "distance_pc": round(dist_pc, 1) if dist_pc else None,
            "distance_display": dist_disp,
            "galaxy": "Milky Way Galaxy (Local Orion Spur)",
            "constellation": nasa_info.get("constellation"),
            "galactic_l_deg": nasa_info.get("galactic_l_deg"),
            "galactic_b_deg": nasa_info.get("galactic_b_deg"),
            "equilibrium_temp_k": round(t_eq, 1),
            "equilibrium_temp_c": round(t_eq - 273.15, 1),
            "equilibrium_temp_albedo_assumed": BOND_ALBEDO_ASSUMED,
            "equilibrium_temp_tsm_k": round(t_eq_tsm, 1),
            "insolation_earth": round(insol, 2),
            "insolation_w_m2": round(insol * 1361.0, 1),
            "earth_insolation_comparison": f"{insol:.2f} S_earth ({insol * 1361.0:.1f} W/m²) vs Earth 1.00 S_earth (1,361 W/m²)",
            "hz_inner_au": round(hz_in, 3) if hz_in is not None else None,
            "hz_outer_au": round(hz_out, 3) if hz_out is not None else None,
            "habitable_zone_status": hz_status,
            "earth_similarity_index": esi,
            "earth_similarity_interior": esi_interior,
            "earth_similarity_surface": esi_surface,
            "tidal_locking_status": tidal_lock,
        },
        "observational": {
            "nasa_cross_match": nasa_info["status"],
            "scale_height_km": round(scale_h_km, 1),
            "assumed_mu_g_mol": mu_g_mol,
            "jwst_tsm": round(tsm, 1),
            "jwst_tsm_calibrated": tsm_calibrated,
            "jwst_priority": jwst_prio,
            "time_frame": time_frame,
            "bjd_offset": bjd_offset,
        },
    }

    artifacts = _save_plots_and_exports(
        OUTPUTS_DIR / run_id, label, t_c, f_raw_c, f_flat, tr_c, phase, period, t0, duration, depth, a_au, payload
    )
    payload["observational"]["artifacts"] = {
        k: f"/api/outputs/{run_id}/{v}" for k, v in artifacts.items()
    }
    return payload
