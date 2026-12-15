"""Read-only catalog and model-result metadata exposed by the API."""

from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATASETS_DIR = PROJECT_ROOT / "datasets"

_CATALOGS: dict[str, tuple[str, str, str]] = {
    "koi_raw": ("NASA KOI source data", "planet_catalogs/koi/raw/koi_data.csv", "Raw KOI catalog source"),
    "koi_classed": ("KOI classed", "planet_catalogs/koi/koi_classed.csv", "Processed KOI data with class labels"),
    "koi_classification": ("KOI classification", "planet_catalogs/koi/koi_classification.csv", "Processed KOI classification table"),
    "koi_stellar_integrated": ("KOI with stellar parameters", "planet_catalogs/koi/koi_stellar_integrated.csv", "KOI table integrated with stellar parameters"),
    "rv_raw": ("Radial velocity source data", "radial_velocity/raw/radial_velocity_data.csv", "Raw radial velocity source"),
    "rv_cleaned": ("Radial velocity cleaned", "radial_velocity/radial_velocity_cleaned.csv", "Cleaned radial velocity table"),
    "rv_stellar_integrated": ("Radial velocity with stellar parameters", "radial_velocity/rv_stellar_integrated.csv", "Radial velocity table integrated with stellar parameters"),
    "stellar_raw": ("Stellar catalogue source data", "stellar_catalogue/raw/stellar_catalogue_data.csv", "Raw stellar catalogue source"),
    "stellar_catalogue": ("Stellar catalogue", "stellar_catalogue/stellar_catalogue.csv", "Processed stellar catalogue"),
}

_METRICS_PATH = DATASETS_DIR / "summary" / "metrics" / "model_comparision.csv"
_PLOTS: dict[str, tuple[str, str]] = {
    "model_comparison.png": ("Model performance comparison", "model_comparison.png"),
    "random_forest_confusion_matrix.png": ("Random Forest confusion matrix", "random_forest_confusion_matrix.png"),
    "logistic_regression_confusion_matrix.png": ("Logistic Regression confusion matrix", "logistic_regression_confusion_matrix.png"),
}


@lru_cache(maxsize=1)
def catalog_inventory() -> list[dict[str, Any]]:
    """Return cached row counts and download links for the organized tabular data."""
    items: list[dict[str, Any]] = []
    for catalog_id, (title, relative_path, description) in _CATALOGS.items():
        path = DATASETS_DIR / Path(relative_path)
        row_count: int | None = None
        columns: list[str] = []
        if path.is_file():
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.reader(stream)
                columns = next(reader, [])
                row_count = sum(1 for _ in reader)
        items.append({
            "id": catalog_id,
            "title": title,
            "description": description,
            "rows": row_count,
            "columns": len(columns),
            "available": path.is_file(),
            "download_url": f"/api/catalogs/{catalog_id}/download" if path.is_file() else None,
        })
    return items


@lru_cache(maxsize=1)
def model_comparison() -> dict[str, Any]:
    """Load the saved metrics table and describe the associated plot artifacts."""
    models: list[dict[str, Any]] = []
    if _METRICS_PATH.is_file():
        with _METRICS_PATH.open("r", encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                item: dict[str, Any] = {"model": row.get("Model", "")}
                for key, value in row.items():
                    if key == "Model":
                        continue
                    try:
                        item[key] = float(value) if value not in (None, "") else None
                    except ValueError:
                        item[key] = value
                models.append(item)
    plots = [
        {"title": title, "url": f"/api/results/plots/{filename}"}
        for filename, (title, _) in _PLOTS.items()
        if (DATASETS_DIR / "summary" / "plots" / filename).is_file()
    ]
    return {"models": models, "plots": plots, "available": bool(models)}


def catalog_path(catalog_id: str) -> Path | None:
    entry = _CATALOGS.get(catalog_id)
    if entry is None:
        return None
    path = DATASETS_DIR / Path(entry[1])
    return path if path.is_file() else None


def result_plot_path(filename: str) -> Path | None:
    if filename not in _PLOTS:
        return None
    path = DATASETS_DIR / "summary" / "plots" / _PLOTS[filename][1]
    return path if path.is_file() else None
