import requests

urls = [
    "https://catalogs.mast.stsci.edu/api/v0.1/tic/advanced?ID=188768068&columns=ID,ra,dec,plx,d,Tmag",
    "https://catalogs.mast.stsci.edu/api/v0.1/tic/?ID=188768068",
]
for url in urls:
    r = requests.get(url, timeout=40, headers={"User-Agent": "exoscope-distance-lookup"})
    print("\n", r.status_code, url[:80])
    print(r.headers.get("content-type"))
    print(r.text[:500])
