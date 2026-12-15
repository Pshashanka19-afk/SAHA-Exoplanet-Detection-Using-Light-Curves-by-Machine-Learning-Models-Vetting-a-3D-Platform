"""Probe NASA TAP tables for distance columns that match our 36 targets."""
import json
from pathlib import Path

import requests

URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
root = Path(__file__).resolve().parent.parent
targets = json.loads((root / "datasets/manifests/selected_targets.json").read_text(encoding="utf-8"))


def q(sql: str):
    resp = requests.get(URL, params={"query": sql, "format": "json"}, timeout=60)
    print("\nSQL", sql[:180], "... status", resp.status_code)
    if not resp.ok:
        print(resp.text[:400])
        return []
    data = resp.json()
    if isinstance(data, list):
        print("rows", len(data))
        if data:
            print("keys", list(data[0].keys())[:20])
            print("sample", json.dumps(data[0])[:400])
        return data
    print(str(data)[:400])
    return []


q("SELECT TOP 1 hostname, sy_dist, sy_plx, tic_id FROM stellarhosts")
q("SELECT TOP 3 hostname, sy_dist, tic_id FROM stellarhosts WHERE tic_id IN (188768068, 261136679, 283722336)")

kics = []
epics = []
tics = []
for t in targets:
    num = t["target_id"].split()[-1]
    if t["mission"] == "kepler":
        kics.append(num)
    elif t["mission"] == "k2":
        epics.append(num)
    else:
        tics.append(num)

q(
    "SELECT hostname, sy_dist, sy_plx, tic_id FROM stellarhosts WHERE tic_id IN ("
    + ",".join(tics)
    + ")"
)
q("SELECT TOP 1 * FROM pscomppars WHERE pl_name LIKE 'HAT-P-7%'")
q("SELECT pl_name, hostname, sy_dist FROM pscomppars WHERE hostname IN ('HAT-P-7','TrES-2','Kepler-13','Kepler-8','Kepler-15')")
