import json
import requests

headers = {"User-Agent": "exoscope-distance-lookup"}

print("--- MAST invoke ---")
payload = {
    "service": "Mast.Catalogs.Filtered.Tic",
    "params": {
        "columns": "ID,ra,dec,plx,d,Tmag",
        "filters": [{"paramName": "ID", "values": [188768068]}],
    },
    "format": "json",
}
r = requests.post("https://mast.stsci.edu/api/v0.1/invoke", json=payload, timeout=40, headers=headers)
print(r.status_code, r.headers.get("content-type"), r.text[:400])

print("\n--- VizieR Gaia ---")
sql = 'SELECT TOP 1 Source, Plx, Gmag FROM "I/355/gaiadr3" WHERE RAJ2000 BETWEEN 286 AND 286.1'
r = requests.post(
    "https://tapvizier.cds.unistra.fr/TAPVizieR/tap/sync",
    data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "json", "QUERY": sql},
    timeout=60,
    headers=headers,
)
print(r.status_code, r.headers.get("content-type"), r.text[:400])

print("\n--- SIMBAD ---")
sql = "SELECT TOP 1 main_id, plx_value FROM basic WHERE main_id='Kepler-8'"
r = requests.post(
    "https://simbad.cds.unistra.fr/simbad/sim-tap/sync",
    data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "json", "QUERY": sql},
    timeout=40,
    headers=headers,
)
print(r.status_code, r.headers.get("content-type"), r.text[:400])
