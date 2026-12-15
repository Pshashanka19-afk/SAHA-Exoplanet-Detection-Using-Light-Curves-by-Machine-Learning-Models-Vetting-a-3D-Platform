import lightkurve as lk

target = "EPIC 211939984"

search_result = lk.search_lightcurve(
    target,
    mission="K2"
)

print(search_result)

lightcurves = search_result.download_all(
    download_dir="../datasets/k2/fits"
)

lightcurves.plt()

print("K2 data downloaded successfully!")