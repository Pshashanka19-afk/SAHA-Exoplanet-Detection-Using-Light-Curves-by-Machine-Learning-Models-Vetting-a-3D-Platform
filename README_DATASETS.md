# EXO-SCOPE Astronomical Light-Curve Dataset Documentation

**EXO-SCOPE: Evidence-Driven Exoplanet Candidate Detection and Vetting Platform**

This document explains how the multi-mission photometric light-curve dataset (Kepler, K2, and TESS) and the associated KOI, radial-velocity, stellar-catalogue, and model-evaluation files are organized, how the photometric data was collected and validated, and how to reproduce or extend the pipeline.

---

## 1. Directory Layout

```
haas/
├── datasets/
│   ├── kepler/
│   │   ├── fits/       # Preserved original MAST FITS files (never overwritten)
│   │   ├── csv/        # Standardized CSV light curves per observation
│   │   ├── metadata/   # Mission target metadata & download logs
│   │   └── plots/      # Quality-inspection plots (SAP vs PDCSAP)
│   ├── k2/
│   │   ├── fits/
│   │   ├── csv/
│   │   ├── metadata/
│   │   └── plots/
│   ├── tess/
│   │   ├── fits/
│   │   ├── csv/
│   │   ├── metadata/
│   │   └── plots/
│   ├── manifests/      # selected_targets.{csv,json}, dataset_manifest.{csv,json}, replaced_targets.json
│   ├── summary/        # validation results, model metrics, plots, charts, logs
│   └── ml_ready/       # BLS + vetting features, 201/61-bin phase curves, GroupKFold baseline metrics
│   ├── planet_catalogs/koi/ # raw/ source and processed KOI tables
│   ├── radial_velocity/     # raw/, cleaned and stellar-integrated RV tables
│   └── stellar_catalogue/   # raw/ source and processed stellar catalogue
├── scripts/
│   ├── pipeline_utils.py
│   ├── collect_targets.py
│   ├── download_lightcurves.py
│   ├── convert_fits_to_csv.py
│   ├── validate_dataset.py
│   ├── visualize_dataset.py
│   ├── generate_dataset_report.py
│   ├── extract_ml_features.py
│   └── run_pipeline.py
├── notebooks/
│   └── exo_scope_dataset_exploration.ipynb
├── requirements.txt
├── README_DATASETS.md
└── DATASET_COLLECTION_REPORT.md
```

---

## 2. How to Rerun the Pipeline

Install dependencies (if not already installed):

```bash
pip install -r requirements.txt
```

Run the full pipeline end-to-end (resumable; existing validated FITS files are reused without duplicate downloads):

```bash
python scripts/run_pipeline.py --max-obs 3
```

Or run individual stages step by step:

```bash
python scripts/collect_targets.py
python scripts/download_lightcurves.py --max-obs 3
python scripts/convert_fits_to_csv.py
python scripts/validate_dataset.py
python scripts/visualize_dataset.py
python scripts/generate_dataset_report.py
python scripts/extract_ml_features.py
```

---

## 3. Scientific & ML Integrity Rules

1. **Target vs. Observation Counts:** A single star observed across multiple quarters, campaigns, or sectors produces multiple files. Target counts always count unique star identifiers (`KIC`, `EPIC`, `TIC`), never file counts.
2. **Raw Preservation:** CSV files preserve original `TIME` values/units (`BKJD` for Kepler/K2, `BTJD` for TESS), NaNs, and non-zero `QUALITY` flags. No cadences are silently discarded during conversion.
3. **Classification Provenance:** All target dispositions (`Confirmed Planet`, `Planet Candidate`, `False Positive`) come directly from NASA Exoplanet Archive TAP tables (`cumulative`, `k2pandc`, `toi`) and record `classification_source`.
4. **Leakage-Free ML Splits:** `scripts/extract_ml_features.py` groups cross-validation folds strictly by `target_id` (`StratifiedGroupKFold`) and applies sliding Tukey biweight detrending (`wotan`, `cval=5.0`) so transit depths are not eroded.
