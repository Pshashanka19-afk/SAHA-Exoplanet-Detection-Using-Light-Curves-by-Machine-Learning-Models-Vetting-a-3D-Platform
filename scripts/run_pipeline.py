"""End-to-end runner for the EXO-SCOPE dataset collection and preparation pipeline."""

from __future__ import annotations

import argparse

from collect_targets import run_target_collection
from convert_fits_to_csv import convert_all_fits
from download_lightcurves import download_all_targets
from generate_dataset_report import generate_report
from pipeline_utils import setup_logger
from validate_dataset import validate_all
from visualize_dataset import generate_all_plots

logger = setup_logger("run_pipeline")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the complete EXO-SCOPE astronomical dataset collection pipeline."
    )
    parser.add_argument("--force-targets", action="store_true", help="Re-query target catalogs.")
    parser.add_argument("--max-obs", type=int, default=3, help="Max observations per target (default: 3).")
    parser.add_argument("--overwrite-csv", action="store_true", help="Overwrite existing CSVs.")
    args = parser.parse_args()

    logger.info("Step 1/6: Target selection and MAST verification")
    run_target_collection(force=args.force_targets)

    logger.info("Step 2/6: Light-curve FITS download")
    download_all_targets(max_obs_per_target=args.max_obs)

    logger.info("Step 3/6: FITS-to-CSV conversion & manifest generation")
    convert_all_fits(overwrite_csv=args.overwrite_csv)

    logger.info("Step 4/6: Dataset validation")
    val = validate_all()
    if not val["overall_minimum_requirement_met"]:
        raise RuntimeError("Validation failed: minimum 10 targets per mission not met.")

    logger.info("Step 5/6: Inspection & summary visualization")
    generate_all_plots()

    logger.info("Step 6/6: Dataset report generation")
    generate_report()

    logger.info("EXO-SCOPE dataset pipeline completed successfully.")


if __name__ == "__main__":
    main()
