"""Collect RA/Dec for the 36 targets and Gaia DR3 parallax distances."""
import json
from pathlib import Path

import requests

NASA = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
GAIA = "https://gea.esac.esa.int/tap-server/tap/sync"
root = Path(__file__).resolve().parent.parent
targets = json.loads((root / "datasets/manifests/selected_targets.json").read_text(encoding="utf-8"))


def nasa(sql):
    resp = requests.get(NASA, params={"query": sql, "format": "json"}, timeout=90)
    if not resp.ok:
        print("NASA FAIL", resp.status_code, sql[:140], resp.text[:200])
        return []
    data = resp.json()
    return data if isinstance(data, list) else []


def gaia(sql):
    resp = requests.post(GAIA, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "json", "QUERY": sql}, timeout=90)
    if not resp.ok:
        print("GAIA FAIL", resp.status_code, resp.text[:250])
        return []
    payload = resp.json()
    if isinstance(payload, dict) and "data" in payload:
        cols = [c["name"] for c in payload.get("metadata", [])]
        return [dict(zip(cols, row)) for row in payload["data"]]
    if isinstance(payload, list):
        return payload
    print("GAIA unexpected", str(payload)[:300])
    return []


kics = [t["target_id"].split()[-1] for t in targets if t["mission"] == "kepler"]
epics = [t["target_id"].split()[-1] for t in targets if t["mission"] == "k2"]
tics = [t["target_id"].split()[-1] for t in targets if t["mission"] == "tess"]

kep = nasa(
    "SELECT kepid, kepoi_name, ra, dec, koi_disposition FROM cumulative WHERE kepid IN (" + ",".join(kics) + ")"
)
print("koi rows", len(kep))
k2 = nasa(
    "SELECT epic_name, pl_name, ra, dec, sy_dist FROM k2pandc WHERE epic_name IN ("
    + ",".join("'" + e + "'" for e in ["EPIC " + n for n in epics])
    + ")"
)
print("k2pandc", len(k2), k2[:1])
# try epic catalog
if not k2:
    k2 = nasa("SELECT TOP 1 epic_number, ra, dec, k2_dist FROM k2targets")
    print("k2targets probe", k2[:1] if k2 else None)

toi = nasa("SELECT tid, toi, ra, dec FROM toi WHERE tid IN (" + ",".join(tics) + ")")
print("toi rows", len(toi))

coords = {}
for row in kep:
    coords[("kepler", f"KIC {int(row['kepid'])}")] = (row.get("ra"), row.get("dec"), row.get("kepoi_name"))
for row in toi:
    coords[("tess", f"TIC {int(row['tid'])}")] = (row.get("ra"), row.get("dec"), row.get("toi"))

# K2 coordinates via MAST or NASA k2names
if not any(isinstance(k2, list) and k2 and "ra" in k2[0] for _ in [0]):
    pass

print("coords so far", len(coords))
missing_k2 = [t for t in targets if t["mission"] == "k2"]
print("k2 still need coords", len(missing_k2))

# Probe a couple of k2 tables
for sql in (
    "SELECT TOP 1 epic_candname, ra, dec FROM k2candidates",
    "SELECT TOP 1 epic_id, ra, dec FROM k2targets",
):
    rows = nasa(sql)
    print("probe", sql, rows[:1])

out = {"kep": kep, "toi": toi, "k2": k2}
(root / "datasets/manifests/_coords_raw.json").write_text(json.dumps(out, default=str)[:200000], encoding="utf-8")
print("saved raw")
