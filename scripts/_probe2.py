import json
import requests

URL = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"


def q(sql):
    resp = requests.get(URL, params={"query": sql, "format": "json"}, timeout=60)
    print("\n", resp.status_code, sql[:200])
    if not resp.ok:
        print(resp.text[:250])
        return []
    data = resp.json()
    if isinstance(data, list) and data:
        print("rows", len(data), "keys", list(data[0].keys())[:25])
        print(json.dumps(data[0])[:500])
    else:
        print(data if not isinstance(data, list) else "rows 0")
    return data if isinstance(data, list) else []


q("SELECT TOP 1 kepid, dist FROM keplerstellar")
q("SELECT TOP 1 kepid, kic_dist FROM q1_q17_dr25_stellar")
q("SELECT TOP 1 tid, toi, ra, dec FROM toi")
q("SELECT tid, toi, st_rad, st_teff FROM toi WHERE tid=188768068")
