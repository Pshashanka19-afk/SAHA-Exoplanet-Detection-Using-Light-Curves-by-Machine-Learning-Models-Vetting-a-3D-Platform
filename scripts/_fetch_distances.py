"""Fetch NASA sy_dist for the 36 collected targets and write a local fallback table."""
import json
from pathlib import Path

import requests

URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
root = Path(__file__).resolve().parent.parent
targets = json.loads((root / "datasets/manifests/selected_targets.json").read_text(encoding="utf-8"))


def q(sql: str):
    resp = requests.get(URL, params={"query": sql, "format": "json"}, timeout=90)
    if not resp.ok:
        print("FAIL", resp.status_code, sql[:160])
        print(resp.text[:300])
        return []
    data = resp.json()
    return data if isinstance(data, list) else []


tics = [t["target_id"] for t in targets if t["mission"] == "tess"]
quoted_tic = ",".join("'" + t.replace("'", "") + "'" for t in tics)
hosts = q(
    "SELECT hostname, sy_dist, sy_plx, tic_id FROM stellarhosts WHERE tic_id IN (" + quoted_tic + ")"
)
print("stellarhosts tic matches", len(hosts))

# Confirmed planet names plus a few well-known aliases used by the archive.
aliases = {
    "Kepler-1 b": ["TrES-2 b", "Kepler-1 b"],
    "Kepler-2 b": ["HAT-P-7 b", "Kepler-2 b"],
    "Kepler-13 b": ["Kepler-13 b", "Kepler-13 Ab"],
    "Kepler-8 b": ["Kepler-8 b"],
    "Kepler-15 b": ["Kepler-15 b"],
    "K2-167 b": ["K2-167 b"],
    "K2-96 b": ["K2-96 b", "HD 3167 b"],
    "K2-234 b": ["K2-234 b"],
    "K2-109 b": ["K2-109 b"],
    "K2-312 b": ["K2-312 b"],
}
names = []
for t in targets:
    names.append(t["target_name"])
    names.extend(aliases.get(t["target_name"], []))
# also try dropping .01 -> b
for t in targets:
    name = t["target_name"]
    if name.endswith(".01"):
        names.append(name[:-3] + " b")
        names.append(name[:-3] + "b")
quoted = ",".join("'" + n.replace("'", "") + "'" for n in sorted(set(names)))
planets = q(
    "SELECT pl_name, hostname, sy_dist, sy_plx, tic_id FROM pscomppars WHERE pl_name IN (" + quoted + ")"
)
print("pscomppars name matches", len(planets))

# KOI / EPIC via cumulative? Try koi table kepoi_name does not have dist.
# Try pscomppars hostname LIKE for remaining K2 confirmed.

by_tic = {}
for row in hosts:
    tic = str(row.get("tic_id") or "")
    if row.get("sy_dist"):
        by_tic[tic] = row
for row in planets:
    tic = str(row.get("tic_id") or "")
    if tic and row.get("sy_dist") and tic not in by_tic:
        by_tic[tic] = row

by_name = {}
for row in planets:
    if row.get("sy_dist"):
        by_name[str(row.get("pl_name"))] = row

resolved = []
missing = []
for t in targets:
    hit = None
    if t["mission"] == "tess":
        hit = by_tic.get(t["target_id"])
    if hit is None:
        for alias in [t["target_name"]] + aliases.get(t["target_name"], []):
            if alias in by_name:
                hit = by_name[alias]
                break
    if hit is None and str(t["target_name"]).endswith(".01"):
        base = t["target_name"][:-3]
        hit = by_name.get(base + " b") or by_name.get(base + "b")
    if hit and hit.get("sy_dist"):
        resolved.append({
            "mission": t["mission"],
            "target_id": t["target_id"],
            "target_name": t["target_name"],
            "sy_dist": hit.get("sy_dist"),
            "sy_plx": hit.get("sy_plx"),
            "source_name": hit.get("pl_name") or hit.get("hostname"),
        })
    else:
        missing.append(t["mission"] + " " + t["target_id"] + " " + t["target_name"])

print("resolved", len(resolved))
print("missing:")
for m in missing:
    print(" ", m)

out = {
    "source": "NASA Exoplanet Archive stellarhosts / pscomppars sy_dist (parsecs)",
    "targets": resolved,
}
(root / "datasets/manifests/target_distances.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print("wrote target_distances.json")
