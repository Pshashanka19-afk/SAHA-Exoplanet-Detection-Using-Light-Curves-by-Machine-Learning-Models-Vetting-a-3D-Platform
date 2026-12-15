import requests

sql = (
    "SELECT TOP 1 source_id, parallax FROM gaiadr3.gaia_source "
    "WHERE ra BETWEEN 286.0 AND 286.05 AND dec BETWEEN 38.0 AND 38.05 AND parallax > 0"
)
r = requests.post(
    "https://gea.esac.esa.int/tap-server/tap/sync",
    data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "json", "QUERY": sql},
    timeout=60,
)
print(r.status_code)
print(r.headers.get("content-type"))
print(r.text[:800])
