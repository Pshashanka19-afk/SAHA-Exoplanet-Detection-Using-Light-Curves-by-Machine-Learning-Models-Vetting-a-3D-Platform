"""Step 5: Generate quality-inspection and cross-mission summary plots.

Creates:
- Individual target light-curve inspection plots in `datasets/<mission>/plots/`:
  - Panel 1: Raw flux (`SAP_FLUX` or raw `FLUX`) vs Time
  - Panel 2: Corrected flux (`PDCSAP_FLUX` or detrended/HLSP `FLUX`) vs Time
  - Panel 3: Normalized comparison overlay when both raw & corrected flux exist
- Summary comparison charts in `datasets/summary/`:
  - `mission_collection_summary.png`: Unique targets vs Observations per mission
  - `classification_and_datapoints_summary.png`: Class mix & total data points
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pipeline_utils import (
    MANIFESTS_DIR,
    MISSIONS,
    PROJECT_ROOT,
    SUMMARY_DIR,
    get_mission_dirs,
    load_json,
    setup_logger,
)

logger = setup_logger("visualize_dataset")

plt.rcParams.update({
    "figure.dpi": 140,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "font.size": 9,
})


def _plot_target_lightcurve(
    target_id: str,
    target_name: str,
    mission: str,
    classification: str,
    obs_entries: list[dict[str, Any]],
    out_path: Path,
) -> bool:
    """Plot raw, corrected, and comparison light curves for one target."""
    dfs: list[tuple[str, pd.DataFrame]] = []
    time_fmt = ""
    for ent in obs_entries:
        csv_rel = ent.get("csv_path")
        if not csv_rel:
            continue
        csv_abs = PROJECT_ROOT / csv_rel
        if not csv_abs.exists():
            continue
        df = pd.read_csv(csv_abs)
        if not df.empty and "TIME" in df.columns:
            dfs.append((ent.get("sector_quarter_campaign", "Obs"), df))
            if not time_fmt:
                time_fmt = ent.get("time_format", "Days")

    if not dfs:
        return False

    has_sap = any("SAP_FLUX" in df.columns and df["SAP_FLUX"].notna().any() for _, df in dfs)
    has_pdc = any("PDCSAP_FLUX" in df.columns and df["PDCSAP_FLUX"].notna().any() for _, df in dfs)
    has_flux = any("FLUX" in df.columns and df["FLUX"].notna().any() for _, df in dfs)

    n_panels = 3 if (has_sap and has_pdc) else (2 if (has_sap or has_pdc or has_flux) else 1)
    fig, axes = plt.subplots(n_panels, 1, figsize=(11, 3.0 * n_panels), sharex=True, squeeze=False)
    ax_list = [axes[i, 0] for i in range(n_panels)]

    colors = plt.cm.tab10(np.linspace(0, 0.9, max(len(dfs), 1)))
    panel_idx = 0

    if has_sap:
        ax = ax_list[panel_idx]
        for idx, (label, df) in enumerate(dfs):
            if "SAP_FLUX" not in df.columns:
                continue
            m_good = df["TIME"].notna() & df["SAP_FLUX"].notna()
            if "QUALITY" in df.columns:
                q_ok = m_good & (df["QUALITY"] == 0)
                q_bad = m_good & (df["QUALITY"] != 0)
                ax.scatter(df.loc[q_ok, "TIME"], df.loc[q_ok, "SAP_FLUX"], s=2.5, alpha=0.75, color=colors[idx], label=f"{label} (Q=0)")
                if q_bad.any():
                    ax.scatter(df.loc[q_bad, "TIME"], df.loc[q_bad, "SAP_FLUX"], s=6, marker="x", alpha=0.5, color="crimson", label=f"{label} (Q!=0)" if idx == 0 else None)
            else:
                ax.scatter(df.loc[m_good, "TIME"], df.loc[m_good, "SAP_FLUX"], s=2.5, alpha=0.75, color=colors[idx], label=label)
        ax.set_ylabel("Raw SAP Flux (e⁻/s)")
        ax.set_title("Raw Photometric Flux (SAP_FLUX) vs Time")
        ax.legend(loc="upper right", fontsize=7, ncol=2)
        panel_idx += 1

    corr_col = "PDCSAP_FLUX" if has_pdc else ("FLUX" if has_flux else None)
    if corr_col and panel_idx < n_panels:
        ax = ax_list[panel_idx]
        for idx, (label, df) in enumerate(dfs):
            if corr_col not in df.columns:
                continue
            m_good = df["TIME"].notna() & df[corr_col].notna()
            if "QUALITY" in df.columns:
                q_ok = m_good & (df["QUALITY"] == 0)
                q_bad = m_good & (df["QUALITY"] != 0)
                ax.scatter(df.loc[q_ok, "TIME"], df.loc[q_ok, corr_col], s=2.5, alpha=0.8, color=colors[idx], label=f"{label} (Q=0)")
                if q_bad.any():
                    ax.scatter(df.loc[q_bad, "TIME"], df.loc[q_bad, corr_col], s=6, marker="x", alpha=0.45, color="darkorange", label="Quality flagged" if idx == 0 else None)
            else:
                ax.scatter(df.loc[m_good, "TIME"], df.loc[m_good, corr_col], s=2.5, alpha=0.8, color=colors[idx], label=label)
        ax.set_ylabel(f"Corrected {corr_col}")
        ax.set_title(f"Corrected / Pipeline Flux ({corr_col}) vs Time")
        ax.legend(loc="upper right", fontsize=7, ncol=2)
        panel_idx += 1

    if has_sap and has_pdc and panel_idx < n_panels:
        ax = ax_list[panel_idx]
        for idx, (label, df) in enumerate(dfs):
            if "SAP_FLUX" not in df.columns or "PDCSAP_FLUX" not in df.columns:
                continue
            mask = df["TIME"].notna() & df["SAP_FLUX"].notna() & df["PDCSAP_FLUX"].notna()
            if "QUALITY" in df.columns:
                mask = mask & (df["QUALITY"] == 0)
            if not mask.any():
                continue
            sap_med = np.nanmedian(df.loc[mask, "SAP_FLUX"])
            pdc_med = np.nanmedian(df.loc[mask, "PDCSAP_FLUX"])
            if sap_med != 0 and pdc_med != 0:
                ax.plot(df.loc[mask, "TIME"], df.loc[mask, "SAP_FLUX"] / sap_med, ".", ms=2, alpha=0.35, color="gray", label="Normalized SAP" if idx == 0 else None)
                ax.plot(df.loc[mask, "TIME"], df.loc[mask, "PDCSAP_FLUX"] / pdc_med, ".", ms=2, alpha=0.75, color="#1f77b4", label="Normalized PDCSAP" if idx == 0 else None)
        ax.set_ylabel("Normalized Flux")
        ax.set_title("Comparison: Median-Normalized Raw (SAP) vs Corrected (PDCSAP)")
        ax.legend(loc="upper right", fontsize=8)

    ax_list[-1].set_xlabel(f"Time [{time_fmt or 'Days'}]")
    fig.suptitle(
        f"{mission.upper()} | {target_id} ({target_name}) — {classification} [{len(dfs)} observation(s)]",
        fontsize=11,
        fontweight="bold",
        y=0.995,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path)
    plt.close(fig)
    return True


def _plot_summary_charts(entries: list[dict[str, Any]]) -> None:
    """Create cross-mission summary comparison charts in datasets/summary/."""
    valid = [e for e in entries if e.get("csv_path") and e.get("number_of_data_points", 0) > 0]
    mission_labels = ["Kepler", "K2", "TESS"]
    unique_targets = [
        len({e["target_id"] for e in valid if e["mission"] == m})
        for m in MISSIONS
    ]
    obs_counts = [
        sum(1 for e in valid if e["mission"] == m)
        for m in MISSIONS
    ]
    total_points = [
        sum(int(e.get("number_of_data_points", 0)) for e in valid if e["mission"] == m)
        for m in MISSIONS
    ]

    # Chart 1: Targets vs Observations per Mission
    x = np.arange(len(MISSIONS))
    width = 0.35
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    b1 = ax.bar(x - width / 2, unique_targets, width, label="Unique Targets Collected", color="#2b6cb0")
    b2 = ax.bar(x + width / 2, obs_counts, width, label="Observations / Light-Curve Files", color="#38a169")
    ax.axhline(10, color="#e53e3e", linestyle="--", linewidth=1.4, label="Minimum Target Quota (10)")
    ax.set_xticks(x)
    ax.set_xticklabels(mission_labels)
    ax.set_ylabel("Count")
    ax.set_title("EXO-SCOPE Dataset Collection: Unique Targets vs. Observations by Mission")
    ax.legend()
    for bar in list(b1) + list(b2):
        h = bar.get_height()
        ax.annotate(f"{int(h)}", xy=(bar.get_x() + bar.get_width() / 2, h), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    fig.savefig(SUMMARY_DIR / "mission_collection_summary.png")
    plt.close(fig)

    # Chart 2: Classification Breakdown & Data Volume
    classes = ["Confirmed Planet", "Planet Candidate", "False Positive"]
    cls_colors = {"Confirmed Planet": "#2f855a", "Planet Candidate": "#d69e2e", "False Positive": "#c53030"}
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))

    bottom = np.zeros(len(MISSIONS))
    for cls_name in classes:
        vals = [
            len({e["target_id"] for e in valid if e["mission"] == m and e.get("classification") == cls_name})
            for m in MISSIONS
        ]
        ax1.bar(mission_labels, vals, bottom=bottom, label=cls_name, color=cls_colors[cls_name])
        bottom += np.array(vals)
    ax1.axhline(10, color="black", linestyle="--", linewidth=1.1, label="Min 10 Targets")
    ax1.set_ylabel("Unique Target Count")
    ax1.set_title("Target Classification Diversity per Mission")
    ax1.legend(fontsize=8)

    ax2.bar(mission_labels, [p / 1000.0 for p in total_points], color=["#3182ce", "#805ad5", "#dd6b20"])
    ax2.set_ylabel("Total Photometric Data Points (Thousands)")
    ax2.set_title("Total Photometric Cadences Collected per Mission")
    for idx, p in enumerate(total_points):
        ax2.annotate(f"{p:,}", xy=(idx, p / 1000.0), xytext=(0, 3), textcoords="offset points", ha="center", va="bottom", fontsize=8)

    fig.tight_layout()
    fig.savefig(SUMMARY_DIR / "classification_and_datapoints_summary.png")
    plt.close(fig)


def generate_all_plots() -> int:
    """Generate per-target light-curve inspection plots and mission summary charts."""
    manifest_path = MANIFESTS_DIR / "dataset_manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"{manifest_path} not found. Run convert_fits_to_csv.py first.")

    entries = load_json(manifest_path)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for e in entries:
        if e.get("csv_path"):
            grouped[(e["mission"], e["target_id"])].append(e)

    plots_created = 0
    for (mission, target_id), obs_list in grouped.items():
        first = obs_list[0]
        slug = target_id.replace(" ", "_")
        out_path = get_mission_dirs(mission)["plots"] / f"{mission}_{slug}_inspection.png"
        ok = _plot_target_lightcurve(
            target_id=target_id,
            target_name=first.get("target_name", target_id),
            mission=mission,
            classification=first.get("classification", "Unknown"),
            obs_entries=obs_list,
            out_path=out_path,
        )
        if ok:
            plots_created += 1

    _plot_summary_charts(entries)
    logger.info("Generated %d per-target inspection plots and 2 summary charts.", plots_created)
    return plots_created


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate EXO-SCOPE quality inspection and summary plots.")
    parser.parse_args()
    generate_all_plots()


if __name__ == "__main__":
    main()
