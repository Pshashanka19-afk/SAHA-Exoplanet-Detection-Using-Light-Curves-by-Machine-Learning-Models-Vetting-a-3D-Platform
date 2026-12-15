# SAHA — Exoplanet Detection Using Light Curves by Machine Learning Models, Vetting & a 3D Platform

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-REST%20API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Scikit-Learn](https://img.shields.io/badge/ML-Random%20Forest-F7931E?logo=scikit-learn&logoColor=white)](https://scikit-learn.org/)
[![Astropy](https://img.shields.io/badge/Astropy-BLS%20Photometry-E34F26)](https://www.astropy.org/)
[![Three.js](https://img.shields.io/badge/3D-Three.js%20WebGL-000000?logo=three.js&logoColor=white)](https://threejs.org/)

**SAHA** started with a simple curiosity: *"What if, from nothing more than tiny periodic dips in a star's brightness (`TIME` and `FLUX`), we could verify whether a real world is orbiting there — and then reconstruct its radius, gravity, temperature, composition, and habitability?"*

Most ML transit notebooks stop at a binary label (`Planet` vs. `False Positive`). **SAHA** goes end-to-end: it cleans raw **NASA Kepler, K2, and TESS** light curves (or custom CSV uploads), suppresses stellar flicker, searches periodic transits with Box Least Squares (BLS), vettes out eclipsing binaries via physics + ML, computes a full **20+ parameter astrophysical profile** for every planet candidate, and renders the system in real-time 3D.

---

## From a Tiny Dip in Starlight to an Entire World

Once a periodic transit signal passes ML and binary-star vetting, SAHA applies classical orbital mechanics and radiative physics (`backend/analyzer.py`) to turn photometric dimming ($\delta$) and orbital period ($P$) into real physical properties:

| Category | What SAHA Computes from the Light Curve & Stellar Data |
|---|---|
| **Planet Size & Geometry** | Planetary radius in Earth radii ($R_\oplus$), Jupiter radii ($R_J$), kilometers, and dimming depth in ppm |
| **Mass, Density & Gravity** | Measured Radial Velocity mass (when matched in NASA RV catalog) or Chen & Kipping (2017) scaling, bulk density ($\text{g/cm}^3$), interior/atmosphere type (*Rocky / Sub-Neptune / Gas Giant*), surface gravity ($g$, $\text{m/s}^2$), and **what a 70 kg human would weigh** |
| **Orbit & Speed** | Semi-major axis in AU & millions of km (Kepler's Third Law), year length in Earth days, and orbital velocity ($\text{km/s}$ vs. Earth's `29.78 km/s`) |
| **Climate & Habitability** | Stellar luminosity ($L_\odot$), stellar insolation ($S_\oplus$, $\text{W/m}^2$), equilibrium temperature ($T_{\text{eq}}$ in K and °C), **Habitable Zone** status (`0.95`–`1.40` $\sqrt{L_\star}$ AU), tidal-locking state, and **Earth Similarity Index (0–1)** |
| **Host Star & Cosmic Address** | Spectral class (`O/B/A/F/G/K/M`), distance from Earth in **Light-Years & Parsecs**, constellation, and Galactic `(l, b)` coordinates |
| **Follow-Up & Observations** | Atmospheric scale height ($H$ in km), **JWST Transmission Spectroscopy Metric (TSM)** & priority tier, NASA Archive period match, 3-panel transit plots, 2D orbit map, and a **5-epoch forward transit ephemeris dossier** |

---

## Key Capabilities

* **Raw Multi-Mission Light-Curve Processing:** Operates directly on raw photometric time series (`TIME`, `FLUX`, `QUALITY`) across **36 curated targets** (`85` observations, `900,115` cadences across Kepler, K2, and TESS) as well as **custom CSV uploads** (`TIME` & `FLUX`, up to 25 MB).
* **Outlier-Robust Detrending & Transit Search:** Applies median normalization and **Tukey Biweight flattening** (`wotan`, `cval=5.0`) followed by **Astropy `BoxLeastSquares`** periodograms to measure orbital period, transit duration, depth (ppm), SDE, and MAD-based SNR.
* **Physics-Guided False-Positive Vetting:** Computes 15 engineered vetting features—including **Odd vs. Even transit depth significance ($\sigma$)** with automatic $P/2 \to 2P$ harmonic aliasing correction, **Secondary Eclipse scanning**, **Sinusoidal vs. Box harmonic $\Delta\ln\mathcal{L}$**, and **U-shape vs. V-shape flatness**.
* **Honest Planet vs. Binary Star Separation:** Paired `RandomForestClassifier` (250 trees, balanced weights) + physical eclipse guards separate **Planet Candidates** from **Eclipsing Binary (False Positive)** stars. When no planet is detected, the UI suppresses invalid Earth comparisons/JWST scores and switches the 3D scene to a **glowing companion binary star**.
* **Astrophysics, Radial-Velocity Matching & JWST Readiness:** Derives planetary radius ($R_\oplus$, $R_J$), semi-major axis (Kepler's Third Law), measured **Radial Velocity mass** (or Chen & Kipping 2017 fallback), equilibrium temperature ($T_{\text{eq}}$), Habitable Zone bounds, 3-term **Earth Similarity Index (ESI)**, atmospheric scale height ($H$), **JWST Transmission Spectroscopy Metric (TSM)**, and a downloadable **5-epoch forward transit ephemeris dossier** (`.txt`).
* **Interactive 3D Astronomy & Milky Way Bridge:** WebGL Three.js Solar System portal (`/`) and live `/habitat` 3D workspace showing scaled planet/star orbits, Habitable Zone rings, and a **Milky Way Starlight Beam** mode mapped from real Gaia/astrometric distances and Galactic `(l, b)` coordinates.

---

## System Architecture

```mermaid
flowchart LR
    A["NASA MAST Archives<br/>Kepler · K2 · TESS<br/>or Custom CSV Upload"] --> B["Cleaning & Detrending<br/>Finite/QUALITY Filter<br/>Wotan Tukey Biweight"]
    B --> C["Transit Search & Vetting<br/>Astropy BoxLeastSquares<br/>Odd/Even · 2P Harmonic · Sec Eclipse"]
    C --> D["ML Classifier<br/>15 Physics Features<br/>RandomForest (250 trees) + Guards"]
    D --> E{"Planet Candidate<br/>or False Positive?"}
    E -->|Planet Candidate| F["Astrophysics + RV Mass + JWST TSM<br/>All 4 Cards · Plots · 3D Orbit & Milky Way"]
    E -->|Binary / False Positive| G["Honest Binary Star Mode<br/>Signals + Host Star · 3D Companion Star"]
```

---

## Verified Performance & Sample Classifications

### 1. Model Benchmarks

| Evaluation Setting | Model | Accuracy | Precision | Recall | F1-Score | PR-AUC | ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|
| **Tabular Catalog Benchmark** (`datasets/summary/metrics/model_comparision.csv`) | **Random Forest** | **83.32%** | **82.00%** | **84.87%** | **83.41%** | **0.916** | — |
| Tabular Catalog Benchmark | Logistic Regression | 66.44% | 61.70% | 84.55% | 71.34% | 0.664 | — |
| **Raw Light-Curve 5-Fold CV** (`27` targets: `15` Confirmed, `12` FP) | **Random Forest** | — | — | — | **0.750** | **0.900** | **0.858** |

<p align="center">
  <img src="datasets/summary/plots/model_comparison.png" alt="Model Performance Comparison" width="48%" />
  <img src="datasets/summary/plots/random_forest_confusion_matrix.png" alt="Random Forest Confusion Matrix" width="48%" />
</p>

### 2. Multi-Mission Light-Curve Dataset (`datasets/manifests/dataset_manifest.csv`)

| Mission | Targets | Confirmed Planets | Candidates | False Positives | Observations | Photometric Points |
|---|---:|---:|---:|---:|---:|---:|
| **Kepler** | 12 | 5 | 3 | 4 | 36 | 85,416 |
| **K2** | 12 | 5 | 3 | 4 | 14 | 164,555 |
| **TESS** | 12 | 5 | 3 | 4 | 35 | 650,144 |
| **Total** | **36** | **15** | **9** | **12** | **85** | **900,115** |

### 3. Representative Targets Classified by SAHA

| Mission | Target ID | Name | Period (d) | Depth (ppm) | SDE | Live Classification |
|---|---|---|---:|---:|---:|---|
| **Kepler** | `KIC 10666592` | Kepler-2 b | 2.205 | 5,990.0 | 33.98 | **Planet Candidate** *(70.8%)* |
| **TESS** | `TIC 188768068` | TOI-1462.01 | 2.178 | 74.8 | 23.23 | **Planet Candidate** *(97.2%)* |
| **K2** | `EPIC 211964025` | EPIC 211964025.01 | 7.22 | 29,989.7 | 31.4 | **Eclipsing Binary / False Positive** *(5.2%)* |
| **Kepler** | `KIC 6359798` | K01121.01 | 14.14 | 32,786.4 | 40.12 | **Eclipsing Binary / False Positive** *(12.8%)* |

---

## Quick Start

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Launch the Application
```bash
python start_app.py
```

* Starts the FastAPI + Uvicorn server on **`http://127.0.0.1:8000/`** (or the next free port in `8001–8010`) and automatically opens your browser once `/api/health` is ready.
* **Important:** Launch via `python start_app.py` rather than opening HTML files directly so the frontend can communicate with the FastAPI backend.

### Main Views
* **`/`** — 3D Solar System explorer, **Guide**, live **Calculation Reference**, **Datasets & Model Benchmarks**, and **Exoplanet Lab**.
* **`/habitat`** — Full analysis workspace featuring **1-Click 10-Target Auto-Scan**, **Manual Target Selection**, **Custom Light-Curve CSV Upload**, **3D Exoplanet / Binary Star Orbit Viewer**, and **Milky Way Starlight Bridge**.

---

## API Reference

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | `GET` | Server health, boot ID, model & manifest status |
| `/api/datasets` | `GET` | Curated Kepler/K2/TESS targets, tabular catalog counts & benchmark metrics |
| `/api/analyze/target` | `POST` | Run detrending, BLS, vetting, ML & physics on a dataset target |
| `/api/analyze/random-batch` | `POST` | Sample and screen 10 Kepler/K2/TESS targets; spotlight an unvisited detection |
| `/api/analyze/csv` | `POST` | Analyze a user-uploaded light-curve CSV (`TIME`, `FLUX`, optional stellar params) |
| `/api/results/model-comparison` | `GET` | Saved Random Forest vs. Logistic Regression metrics and plot links |
| `/api/catalogs/{catalog_id}/download` | `GET` | Download processed KOI, Radial Velocity, or Stellar catalogs |
| `/api/outputs/{run_id}/{filename}` | `GET` | Retrieve generated transit plots, folded CSVs, and discovery dossiers |

---

## Repository Structure

```text
├── start_app.py                      # Local FastAPI launcher & browser opener
├── requirements.txt                  # Python scientific & web dependencies
├── DATASET_COLLECTION_REPORT.md      # Target-by-target NASA MAST data collection report
├── README_DATASETS.md                # Data collection & leakage-free ML preparation guide
│
├── backend/
│   ├── app.py                        # FastAPI server, batch auto-scan & CSV validation
│   ├── analyzer.py                   # Detrending, BLS, vetting, ML inference & astrophysics
│   └── data_catalogs.py              # Catalog inventory & model evaluation loader
│
├── frontend/
│   ├── index.html / styles.css / app.js        # 3D Solar System home, Guide, Calculation & Datasets UI
│   ├── habitat.html / habitat.css / habitat.js # Auto-Scan, Result Cards & CSV upload workspace
│   └── habitat3d.js                            # Three.js Exoplanet, Binary Star & Milky Way scenes
│
├── models/
│   └── exoscope_rf.joblib            # Trained Scikit-learn Random Forest pipeline
│
├── scripts/                          # Reproducible NASA data ingestion & feature extraction scripts
├── notebooks/                        # Exploratory data analysis notebook
└── datasets/                         # Curated Kepler/K2/TESS curves, catalogs, manifests & metrics
```

---

## Scientific Integrity & Limitations

* Photometric transits alone cannot confirm planetary mass or eliminate every faint background eclipsing binary blend; **SAHA** strictly classifies signals as **Planet Candidate** or **Eclipsing Binary (False Positive)** rather than claiming confirmed exoplanets without spectroscopic/RV confirmation.
* When measured Doppler masses are unavailable in `datasets/radial_velocity/rv_stellar_integrated.csv`, planetary mass falls back to Chen & Kipping (2017) empirical scaling, and equilibrium temperature assumes a default Bond albedo of $A = 0.30$.
* Re-running the full NASA archive collection & ML feature extraction pipeline is documented in [README_DATASETS.md](README_DATASETS.md).
