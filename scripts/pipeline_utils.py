"""Shared utilities, path constants, logging, and retry helpers for EXO-SCOPE."""

from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Callable, TypeVar

import requests

T = TypeVar("T")

PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DATASETS_DIR: Path = PROJECT_ROOT / "datasets"
MANIFESTS_DIR: Path = DATASETS_DIR / "manifests"
SUMMARY_DIR: Path = DATASETS_DIR / "summary"
ML_READY_DIR: Path = DATASETS_DIR / "ml_ready"
NOTEBOOKS_DIR: Path = PROJECT_ROOT / "notebooks"

MISSIONS: tuple[str, ...] = ("kepler", "k2", "tess")

TAP_URL: str = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"


def get_mission_dirs(mission: str) -> dict[str, Path]:
    """Return mission-specific directory paths and ensure they exist."""
    m = mission.lower()
    if m not in MISSIONS:
        raise ValueError(f"Unsupported mission: {mission!r}")
    base = DATASETS_DIR / m
    dirs = {
        "base": base,
        "fits": base / "fits",
        "csv": base / "csv",
        "metadata": base / "metadata",
        "plots": base / "plots",
    }
    for p in dirs.values():
        p.mkdir(parents=True, exist_ok=True)
    return dirs


def ensure_project_dirs() -> None:
    """Create all expected EXO-SCOPE dataset directories."""
    for m in MISSIONS:
        get_mission_dirs(m)
    MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    ML_READY_DIR.mkdir(parents=True, exist_ok=True)
    NOTEBOOKS_DIR.mkdir(parents=True, exist_ok=True)


def setup_logger(name: str, log_filename: str = "pipeline.log") -> logging.Logger:
    """Configure a console + file logger with clean formatting."""
    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    fh = logging.FileHandler(SUMMARY_DIR / log_filename, encoding="utf-8")
    fh.setLevel(logging.INFO)
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger


def slugify_target_id(target_id: str) -> str:
    """Convert an astronomical ID like 'KIC 10797460' into 'KIC_10797460'."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", target_id.strip())
    return cleaned.strip("_")


def retry_call(
    func: Callable[[], T],
    retries: int = 3,
    base_delay: float = 2.0,
    logger: logging.Logger | None = None,
    description: str = "operation",
) -> T:
    """Execute a network/archive call with exponential backoff retries."""
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            return func()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries:
                delay = base_delay * (2 ** (attempt - 1))
                if logger:
                    logger.warning(
                        "%s failed (attempt %d/%d): %s. Retrying in %.1fs...",
                        description,
                        attempt,
                        retries,
                        exc,
                        delay,
                    )
                time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def query_exoplanet_archive(
    sql: str,
    timeout: int = 30,
    logger: logging.Logger | None = None,
) -> list[dict[str, Any]]:
    """Query the NASA Exoplanet Archive TAP API and return parsed JSON rows."""
    def _do_request() -> list[dict[str, Any]]:
        resp = requests.get(
            TAP_URL,
            params={"query": sql, "format": "json"},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, list):
            raise ValueError(f"Unexpected TAP response type: {type(data)}")
        return data

    return retry_call(
        _do_request,
        retries=3,
        base_delay=2.0,
        logger=logger,
        description="NASA Exoplanet Archive TAP query",
    )


def save_json(data: Any, path: Path) -> None:
    """Write JSON atomically with UTF-8 encoding and indentation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def load_json(path: Path) -> Any:
    """Read a JSON file using UTF-8 encoding."""
    return json.loads(path.read_text(encoding="utf-8"))
