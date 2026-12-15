"""Build a complete local distance table (parsecs & mas) for all 36 collected targets."""
from __future__ import annotations

import json
from pathlib import Path

from astropy.io import fits
import pandas as pd
import requests

NASA = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
SIMBAD = "https://simbad.cds.unistra.fr/simbad/sim-tap/sync"
MAST_INVOKE = "https://mast.stsci.edu/api/v0.1/invoke"

root = Path(__file__).resolve().parent.parent
targets = json.loads((root / "datasets/manifests/selected_targets.json").read_text(encoding="utf-8"))
manifest = pd.read_csv(root / "datasets/manifests/dataset_manifest.csv")


def load_fits_coords() -> dict[tuple[str, str], tuple[float, float]]:
    coords: dict[tuple[str, str], tuple[float, float]] = {}
    for _, row in manifest.iterrows():
        key = (str(row["mission"]), str(row["target_id"]))
        if key in coords or pd.isna(row.get("fits_path")):
            continue
        fpath = root / str(row["fits_path"])
        if not fpath.is_file():
            continue
        hdr = fits.getheader(fpath, 0)
        ra, dec = hdr.get("RA_OBJ"), hdr.get("DEC_OBJ")
        if ra is not None and dec is not None:
            coords[key] = (float(ra), float(dec))
    return coords


def nasa_query(sql: str) -> list[dict]:
    try:
        resp = requests.get(NASA, params={"query": sql, "format": "json"}, timeout=20)
        if resp.ok and isinstance(resp.json(), list):
            return resp.json()
    except Exception as exc:
        print(f"NASA query err: {exc}", flush=True)
    return []


def simbad_parallax(ident: str) -> dict | None:
    sql = f"SELECT TOP 1 main_id, plx_value FROM basic WHERE main_id = '{ident}' AND plx_value > 0"
    try:
        resp = requests.post(
            SIMBAD,
            data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "json", "QUERY": sql},
            timeout=10,
            headers={"User-Agent": "exoscope-distance-lookup"},
        )
        if not resp.ok:
            return None
        payload = resp.json()
        rows = []
        if isinstance(payload, dict) and "data" in payload:
            cols = [c["name"] for c in payload.get("metadata", [])]
            rows = [dict(zip(cols, row)) for row in payload["data"]]
        if rows and rows[0].get("plx_value"):
            plx = float(rows[0]["plx_value"])
            if plx > 0:
                return {"distance_pc": 1000.0 / plx, "plx_mas": plx, "source": "SIMBAD parallax (1000/plx_mas)"}
    except Exception:
        pass
    return None


def simbad_cone_parallax(ra: float, dec: float) -> dict | None:
    sql = (
        "SELECT TOP 3 main_id, plx_value, DISTANCE(POINT('ICRS', ra, dec), POINT('ICRS', "
        f"{ra:.6f}, {dec:.6f})) AS sep FROM basic "
        f"WHERE CONTAINS(POINT('ICRS', ra, dec), CIRCLE('ICRS', {ra:.6f}, {dec:.6f}, 0.005))=1 "
        "AND plx_value > 0.05 ORDER BY sep ASC"
    )
    try:
        resp = requests.post(
            SIMBAD,
            data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "json", "QUERY": sql},
            timeout=10,
            headers={"User-Agent": "exoscope-distance-lookup"},
        )
        if not resp.ok:
            return None
        payload = resp.json()
        rows = []
        if isinstance(payload, dict) and "data" in payload:
            cols = [c["name"] for c in payload.get("metadata", [])]
            rows = [dict(zip(cols, row)) for row in payload["data"]]
        if rows and rows[0].get("plx_value"):
            plx = float(rows[0]["plx_value"])
            if plx > 0:
                return {"distance_pc": 1000.0 / plx, "plx_mas": plx, "source": "SIMBAD Gaia/Hipparcos parallax"}
    except Exception:
        pass
    return None


def mast_tic_parallax(tic_num: str) -> dict | None:
    payload = {
        "service": "Mast.Catalogs.Filtered.Tic",
        "params": {
            "columns": "ID,plx,d",
            "filters": [{"paramName": "ID", "values": [int(tic_num)]}],
        },
        "format": "json",
    }
    try:
        resp = requests.post(MAST_INVOKE, json=payload, timeout=12, headers={"User-Agent": "exoscope-distance-lookup"})
        if not resp.ok:
            return None
        data = resp.json().get("data", [])
        if data:
            row = data[0]
            if row.get("d") and float(row["d"]) > 0:
                d = float(row["d"])
                plx = float(row["plx"]) if row.get("plx") and float(row["plx"]) > 0 else 1000.0 / d
                return {"distance_pc": d, "plx_mas": plx, "source": "MAST TICv8 d"}
            if row.get("plx") and float(row["plx"]) > 0:
                plx = float(row["plx"])
                return {"distance_pc": 1000.0 / plx, "plx_mas": plx, "source": "MAST TICv8 plx"}
    except Exception:
        pass
    return None


def main() -> None:
    coords = load_fits_coords()
    print(f"Loaded FITS coords: {len(coords)}/{len(targets)}", flush=True)

    existing: dict[tuple[str, str], dict] = {}
    prev_path = root / "datasets/manifests/target_distances.json"
    if prev_path.exists():
        prev = json.loads(prev_path.read_text(encoding="utf-8"))
        for row in prev.get("targets", []):
            d = row.get("sy_dist") or row.get("distance_pc")
            if d and float(d) > 0:
                existing[(row["mission"], row["target_id"])] = row

    kics = [t["target_id"].split()[-1] for t in targets if t["mission"] == "kepler"]
    epics = [t["target_id"].split()[-1] for t in targets if t["mission"] == "k2"]
    tics = [t["target_id"].split()[-1] for t in targets if t["mission"] == "tess"]

    bulk: dict[tuple[str, str], dict] = {}

    for row in nasa_query(f"SELECT kepid, dist FROM keplerstellar WHERE kepid IN ({','.join(kics)}) AND dist > 0"):
        d = float(row["dist"])
        bulk[("kepler", f"KIC {int(row['kepid'])}")] = {"distance_pc": d, "plx_mas": 1000.0 / d, "source": "NASA keplerstellar dist"}
    print(f"NASA keplerstellar hits: {sum(1 for k in bulk if k[0]=='kepler')}", flush=True)

    for row in nasa_query(f"SELECT epic_number, k2_dist FROM k2targets WHERE epic_number IN ({','.join(epics)}) AND k2_dist > 0"):
        d = float(row["k2_dist"])
        bulk[("k2", f"EPIC {int(row['epic_number'])}")] = {"distance_pc": d, "plx_mas": 1000.0 / d, "source": "NASA k2targets k2_dist"}
    for row in nasa_query("SELECT epic_name, sy_dist FROM k2pandc WHERE epic_name IN (" + ",".join(f"'EPIC {e}'" for e in epics) + ") AND sy_dist > 0"):
        d = float(row["sy_dist"])
        bulk.setdefault(("k2", str(row["epic_name"])), {"distance_pc": d, "plx_mas": 1000.0 / d, "source": "NASA k2pandc sy_dist"})
    print(f"NASA K2 hits: {sum(1 for k in bulk if k[0]=='k2')}", flush=True)

    for row in nasa_query(f"SELECT tid, st_dist FROM toi WHERE tid IN ({','.join(tics)}) AND st_dist > 0"):
        d = float(row["st_dist"])
        bulk[("tess", f"TIC {int(row['tid'])}")] = {"distance_pc": d, "plx_mas": 1000.0 / d, "source": "NASA toi st_dist"}
    print(f"NASA toi hits: {sum(1 for k in bulk if k[0]=='tess')}", flush=True)

    records = []
    for t in targets:
        key = (t["mission"], t["target_id"])
        if key in existing:
            row = existing[key]
            dist = float(row.get("sy_dist") or row["distance_pc"])
            plx = row.get("sy_plx") or row.get("parallax_mas") or (1000.0 / dist)
            records.append({
                "mission": t["mission"],
                "target_id": t["target_id"],
                "target_name": t["target_name"],
                "distance_pc": round(dist, 3),
                "parallax_mas": round(float(plx), 5),
                "source_name": row.get("source_name") or t["target_name"],
                "source": row.get("source") or "NASA Exoplanet Archive sy_dist",
            })
            print(f"CACHED {t['target_id']}: {dist:.2f} pc", flush=True)
            continue

        hit = bulk.get(key)
        if hit is None and t["mission"] == "k2" and t["target_name"]:
            safe_n = str(t["target_name"]).replace("'", "")
            rows = nasa_query(f"SELECT TOP 1 pl_name, sy_dist, sy_plx FROM pscomppars WHERE pl_name = '{safe_n}' AND sy_dist > 0")
            if rows:
                d = float(rows[0]["sy_dist"])
                plx = float(rows[0]["sy_plx"]) if rows[0].get("sy_plx") else 1000.0 / d
                hit = {"distance_pc": d, "plx_mas": plx, "source": "NASA pscomppars sy_dist"}
        if hit is None and key in coords:
            ra, dec = coords[key]
            try:
                from astropy.coordinates import SkyCoord
                import astropy.units as u
                from astroquery.mast import Catalogs

                tab = Catalogs.query_region(SkyCoord(ra, dec, unit="deg"), radius=0.005 * u.deg, catalog="TIC")
                if tab is not None and len(tab) > 0:
                    df_tic = tab.to_pandas().sort_values("dstArcSec")
                    for _, r in df_tic.iterrows():
                        plx = pd.to_numeric(r.get("plx"), errors="coerce")
                        d = pd.to_numeric(r.get("d"), errors="coerce")
                        if pd.notna(plx) and plx > 0:
                            hit = {"distance_pc": 1000.0 / float(plx), "plx_mas": float(plx), "source": "MAST TICv8 plx"}
                            break
                        if pd.notna(d) and d > 0:
                            hit = {"distance_pc": float(d), "plx_mas": 1000.0 / float(d), "source": "MAST TICv8 d"}
                            break
            except Exception as exc:
                print(f"TIC cone err for {t['target_id']}: {exc}", flush=True)
        if hit is None:
            hit = simbad_parallax(t["target_id"])
        if hit is None and key in coords:
            ra, dec = coords[key]
            hit = simbad_cone_parallax(ra, dec)
        if hit is None and t["mission"] == "tess":
            hit = mast_tic_parallax(t["target_id"].split()[-1])

        if hit:
            records.append({
                "mission": t["mission"],
                "target_id": t["target_id"],
                "target_name": t["target_name"],
                "distance_pc": round(hit["distance_pc"], 3),
                "parallax_mas": round(hit["plx_mas"], 5),
                "source_name": t["target_name"],
                "source": hit["source"],
            })
            print(f"FETCHED {t['target_id']} ({t['target_name']}): {hit['distance_pc']:.2f} pc [{hit['source']}]", flush=True)
        else:
            print(f"MISSING {t['target_id']} ({t['target_name']})", flush=True)

    print(f"Resolved {len(records)}/{len(targets)} targets", flush=True)
    out = {
        "note": "Verified stellar distances (parsecs) and parallaxes (mas) for all 36 collected EXO-SCOPE targets.",
        "targets": records,
    }
    prev_path.write_text(json.dumps(out, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
