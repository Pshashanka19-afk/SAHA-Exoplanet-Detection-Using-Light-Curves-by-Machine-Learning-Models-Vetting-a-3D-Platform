"""FastAPI server connecting EXO-SCOPE light-curve datasets & ML backend to SAHA."""

from __future__ import annotations

import io
import json
import random
from pathlib import Path
from typing import Any
import uuid

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import pandas as pd
from pydantic import BaseModel, Field, model_validator

from backend.analyzer import (
    MODEL_PATH,
    OUTPUTS_DIR,
    PROJECT_ROOT,
    analyze_lightcurve,
    load_target_time_flux,
)
from backend.data_catalogs import catalog_inventory, catalog_path, model_comparison, result_plot_path

app = FastAPI(title="SAHA / EXO-SCOPE Backend", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = PROJECT_ROOT / "frontend"
FRONTEND_HTML = FRONTEND_DIR / "index.html"
HABITAT_HTML = FRONTEND_DIR / "habitat.html"
MANIFESTS_DIR = PROJECT_ROOT / "datasets" / "manifests"
BOOT_ID = uuid.uuid4().hex


class TargetAnalyzeRequest(BaseModel):
    mission: str
    target_id: str
    min_period: float = Field(0.4, ge=0.2, le=30.0)
    max_period: float = Field(15.0, ge=0.7, le=365.0)

    @model_validator(mode="after")
    def check_period_gap(self) -> "TargetAnalyzeRequest":
        if self.max_period < self.min_period + 0.5:
            raise ValueError(
                f"Maximum period ({self.max_period} d) must be at least 0.5 days greater than minimum period ({self.min_period} d). Try Min = 0.4 and Max = 15."
            )
        return self


class RandomBatchRequest(BaseModel):
    min_period: float = Field(0.4, ge=0.2, le=30.0)
    max_period: float = Field(15.0, ge=0.7, le=365.0)

    @model_validator(mode="after")
    def check_period_gap(self) -> "RandomBatchRequest":
        if self.max_period < self.min_period + 0.5:
            raise ValueError(
                f"Maximum period ({self.max_period} d) must be at least 0.5 days greater than minimum period ({self.min_period} d). Try Min = 0.4 and Max = 15."
            )
        return self


_previous_batch: frozenset[tuple[str, str]] | None = None
_recent_spotlights: list[tuple[str, str]] = []


def _run_target(mission: str, target_id: str, min_period: float, max_period: float) -> dict[str, Any]:
    loaded = load_target_time_flux(mission, target_id)
    return analyze_lightcurve(
        time=loaded["time"], flux=loaded["flux"], flux_err=loaded["flux_err"],
        min_period=min_period, max_period=max_period,
        star_teff=loaded["star_teff"], star_rad=loaded["star_rad"], star_mass=loaded["star_mass"],
        target_id=loaded["target_id"],
        target_label=f"{mission.upper()} | {loaded['target_id']} ({loaded['target_name']})",
        star_distance_pc=loaded.get("distance_pc"),
        star_jmag=loaded.get("star_jmag"),
        mission=loaded.get("mission") or mission,
        star_teff_valid=loaded.get("star_teff_valid", True),
        star_rad_valid=loaded.get("star_rad_valid", True),
        star_mass_valid=loaded.get("star_mass_valid", True),
    )


@app.get("/", response_class=HTMLResponse)
def serve_home() -> HTMLResponse:
    if not FRONTEND_HTML.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    html = FRONTEND_HTML.read_text(encoding="utf-8")
    boot_script = f'<script>window.__APP_BOOT_ID__ = {json.dumps(BOOT_ID)};</script>'
    if '<script src="app.js"></script>' in html:
        html = html.replace('<script src="app.js"></script>', f"{boot_script}\n  <script src=\"app.js\"></script>", 1)
    else:
        html = html.replace("</body>", f"  {boot_script}\n</body>", 1)
    return HTMLResponse(html)


@app.get("/habitat", response_class=HTMLResponse)
def serve_habitat_workspace() -> HTMLResponse:
    if not HABITAT_HTML.exists():
        raise HTTPException(status_code=404, detail="frontend/habitat.html not found")
    return HTMLResponse(HABITAT_HTML.read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "boot_id": BOOT_ID,
        "model_available": MODEL_PATH.exists(),
        "dataset_manifest_available": (MANIFESTS_DIR / "dataset_manifest.csv").exists(),
    }


@app.get("/api/datasets")
def get_datasets() -> dict[str, Any]:
    targets_path = MANIFESTS_DIR / "selected_targets.json"
    manifest_csv = MANIFESTS_DIR / "dataset_manifest.csv"
    if not targets_path.exists() or not manifest_csv.exists():
        raise HTTPException(status_code=404, detail="Dataset manifests not generated yet.")

    targets = json.loads(targets_path.read_text(encoding="utf-8"))
    mdf = pd.read_csv(manifest_csv)
    obs_counts = mdf[mdf["csv_path"].notna()].groupby(["mission", "target_id"]).size().to_dict()
    pts_counts = mdf[mdf["csv_path"].notna()].groupby(["mission", "target_id"])["number_of_data_points"].sum().to_dict()

    enriched = []
    for t in targets:
        key = (t["mission"], t["target_id"])
        enriched.append({
            "mission": t["mission"],
            "target_id": t["target_id"],
            "target_name": t.get("target_name", t["target_id"]),
            "classification": t.get("classification", "Unknown"),
            "catalog_period_d": t.get("catalog_period_d"),
            "catalog_depth_ppm": t.get("catalog_depth_ppm"),
            "st_teff_k": t.get("st_teff_k"),
            "st_rad_solar": t.get("st_rad_solar"),
            "observations": int(obs_counts.get(key, 0)),
            "data_points": int(pts_counts.get(key, 0)),
        })

    summary = {
        "total_targets": len(enriched),
        "total_observations": int(mdf["csv_path"].notna().sum()),
        "total_data_points": int(mdf["number_of_data_points"].sum()),
        "by_mission": {
            m: sum(1 for t in enriched if t["mission"] == m)
            for m in ("kepler", "k2", "tess")
        },
    }
    return {
        "summary": summary,
        "targets": enriched,
        "catalogs": catalog_inventory(),
        "model_comparison": model_comparison(),
    }


@app.get("/api/catalogs/{catalog_id}/download")
def download_catalog(catalog_id: str) -> FileResponse:
    path = catalog_path(catalog_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Catalog not found")
    return FileResponse(path, media_type="text/csv", filename=path.name)


@app.get("/api/results/model-comparison")
def get_model_comparison() -> dict[str, Any]:
    return model_comparison()


@app.get("/api/results/plots/{filename}")
def get_result_plot(filename: str) -> FileResponse:
    path = result_plot_path(filename)
    if path is None:
        raise HTTPException(status_code=404, detail="Result plot not found")
    return FileResponse(path, media_type="image/png", filename=path.name)


@app.post("/api/analyze/target")
def analyze_dataset_target(req: TargetAnalyzeRequest) -> dict[str, Any]:
    try:
        return _run_target(req.mission, req.target_id, req.min_period, req.max_period)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/analyze/random-batch")
def analyze_random_batch(req: RandomBatchRequest) -> dict[str, Any]:
    """Analyze a fresh random mix of ten targets and spotlight an unvisited detection."""
    global _previous_batch, _recent_spotlights
    manifest_path = MANIFESTS_DIR / "dataset_manifest.csv"
    if not manifest_path.is_file():
        raise HTTPException(status_code=503, detail="Dataset manifest is unavailable.")
    manifest = pd.read_csv(manifest_path)
    manifest = manifest[manifest["csv_path"].notna()]
    pools: dict[str, list[str]] = {}
    for mission in ("kepler", "k2", "tess"):
        pools[mission] = sorted(manifest.loc[manifest["mission"] == mission, "target_id"].dropna().astype(str).unique())
    if any(len(pool) < n for pool, n in ((pools["kepler"], 4), (pools["k2"], 3), (pools["tess"], 3))):
        raise HTTPException(status_code=503, detail="Need at least four Kepler and three K2/TESS targets with data.")

    total_targets = sum(len(pool) for pool in pools.values())
    if len(_recent_spotlights) >= total_targets:
        _recent_spotlights.clear()
    recent_set = set(_recent_spotlights)

    rng = random.SystemRandom()
    quotas = {"kepler": 4, "k2": 3, "tess": 3}
    chosen: list[tuple[str, str]] = []
    for mission, quota in quotas.items():
        fresh = [t for t in pools[mission] if (mission, t) not in recent_set]
        seen = [t for t in pools[mission] if (mission, t) in recent_set]
        if len(fresh) >= quota:
            picked = rng.sample(fresh, quota)
        else:
            picked = list(fresh) + rng.sample(seen, quota - len(fresh))
        chosen.extend((mission, target) for target in picked)
    chosen_set = frozenset(chosen)
    if chosen_set == _previous_batch:
        alternatives = [m for m in pools if any((m, t) not in chosen_set for t in pools[m])]
        if alternatives:
            mission = rng.choice(alternatives)
            old = next(pair for pair in chosen if pair[0] == mission)
            replacement = rng.choice([t for t in pools[mission] if (mission, t) not in chosen_set])
            chosen.remove(old)
            chosen.append((mission, replacement))
            chosen_set = frozenset(chosen)
    _previous_batch = chosen_set

    results: list[dict[str, Any]] = []
    for mission, target_id in chosen:
        try:
            result = _run_target(mission, target_id, req.min_period, req.max_period)
            results.append({"mission": mission, "target_id": target_id, "status": "analyzed", "result": result})
        except Exception as exc:  # noqa: BLE001
            results.append({"mission": mission, "target_id": target_id, "status": "error", "error": str(exc)})

    valid = [item for item in results if item.get("result")]
    if not valid:
        raise HTTPException(status_code=422, detail="No selected light curves could be analyzed.")
    valid.sort(key=lambda item: (
        item["result"]["detection"]["classification"] == "Planet Candidate",
        item["result"]["detection"]["probability"],
        item["result"]["detection"]["sde"],
    ), reverse=True)
    for rank, item in enumerate(valid, 1):
        item["rank"] = rank

    # Pick an unseen target with a real periodic signal (Planet Candidate or Binary False Positive)
    # so consecutive Auto-Scans rotate across fresh targets and show honest outcomes.
    unseen_valid = [item for item in valid if (item["mission"], item["target_id"]) not in recent_set]
    candidate_pool = unseen_valid or valid
    signal_pool = [item for item in candidate_pool if item["result"]["detection"]["sde"] >= 6.0]
    best = rng.choice(signal_pool or candidate_pool)
    best_key = (best["mission"], best["target_id"])
    if best_key not in recent_set:
        _recent_spotlights.append(best_key)

    planets = sum(item["result"]["detection"]["classification"] == "Planet Candidate" for item in valid)
    return {
        "sampled": [{"mission": m, "target_id": t} for m, t in chosen],
        "analyzed_count": len(valid), "error_count": len(results) - len(valid),
        "filtered_count": len(valid) - planets, "planet_candidate_count": planets,
        "spotlight_rank": best["rank"],
        "ranking": valid, "best_candidate": best["result"],
    }


@app.post("/api/analyze/csv")
async def analyze_uploaded_csv(
    file: UploadFile = File(...),
    min_period: float = Form(0.4),
    max_period: float = Form(15.0),
    star_teff: float = Form(5772.0),
    star_rad: float = Form(1.0),
    star_mass: float = Form(1.0),
    star_jmag: float | None = Form(None),
) -> dict[str, Any]:
    if not (0.2 <= min_period <= 30.0):
        raise HTTPException(status_code=422, detail="Minimum period must be between 0.2 and 30 days (recommended: 0.4).")
    if not (0.7 <= max_period <= 365.0) or max_period < min_period + 0.5:
        raise HTTPException(status_code=422, detail="Maximum period must be between 0.7 and 365 days and at least 0.5 days above minimum period (recommended: 15).")
    if not (2300.0 <= star_teff <= 30000.0):
        raise HTTPException(status_code=422, detail="Star temperature must be between 2,300 K and 30,000 K (Sun = 5,772 K).")
    if not (0.08 <= star_rad <= 25.0):
        raise HTTPException(status_code=422, detail="Star radius must be between 0.08 and 25.0 solar radii (recommended: 1.0).")
    if not (0.08 <= star_mass <= 15.0):
        raise HTTPException(status_code=422, detail="Star mass must be between 0.08 and 15.0 solar masses (recommended: 1.0).")
    if star_jmag is not None and not (-5.0 <= star_jmag <= 30.0):
        raise HTTPException(status_code=422, detail="Star J-band magnitude must be between -5.0 and 30.0 mag.")
    try:
        raw = await file.read(25 * 1024 * 1024 + 1)
        if len(raw) > 25 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="CSV uploads must be smaller than 25 MB.")
        if not raw:
            raise HTTPException(status_code=422, detail="The uploaded CSV is empty.")
        df = pd.read_csv(io.BytesIO(raw))
        if df.empty or len(df.columns) < 2:
            raise HTTPException(status_code=422, detail="Upload a light-curve CSV with time and flux columns.")
        cols = {c.strip().upper(): c for c in df.columns}
        numeric_cols = [c for c in df.columns if pd.to_numeric(df[c], errors="coerce").notna().sum() >= 2]
        t_col = next((cols[k] for k in ("TIME", "T", "TIME_DAYS", "BJD", "BTJD", "BKJD") if k in cols), None)
        f_col = next((cols[k] for k in ("PDCSAP_FLUX", "FLUX", "SAP_FLUX", "BRIGHTNESS", "RELATIVE_FLUX") if k in cols), None)
        if not t_col or not f_col:
            if len(numeric_cols) == 2:
                t_col, f_col = numeric_cols
        if not t_col or not f_col or t_col == f_col:
            raise HTTPException(status_code=422, detail="Could not identify numeric time and flux columns in this CSV.")
        df[t_col] = pd.to_numeric(df[t_col], errors="coerce")
        df[f_col] = pd.to_numeric(df[f_col], errors="coerce")
        df = df.dropna(subset=[t_col, f_col])
        e_col = cols.get("PDCSAP_FLUX_ERR") or cols.get("FLUX_ERR") or cols.get("SAP_FLUX_ERR")
        q_col = cols.get("QUALITY")
        if q_col and (df[q_col] == 0).sum() >= 60:
            df = df[df[q_col] == 0]
        err = pd.to_numeric(df[e_col], errors="coerce").to_numpy(dtype=float) if e_col else None
        return analyze_lightcurve(
            time=df[t_col].to_numpy(dtype=float),
            flux=df[f_col].to_numpy(dtype=float),
            flux_err=err,
            min_period=min_period,
            max_period=max_period,
            star_teff=star_teff,
            star_rad=star_rad,
            star_mass=star_mass,
            target_label=file.filename or "Uploaded Light Curve",
            star_jmag=star_jmag,
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/outputs/{run_id}/{filename}")
def get_output_artifact(run_id: str, filename: str) -> FileResponse:
    safe_run = Path(run_id).name
    safe_file = Path(filename).name
    target_file = OUTPUTS_DIR / safe_run / safe_file
    if not target_file.exists():
        raise HTTPException(status_code=404, detail="Artifact not found")
    return FileResponse(target_file)


app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
