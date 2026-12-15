import lightkurve as lk

# 1. Target star
target = "Kepler-10" 

# 2. Search Kepler archive
search_result = lk.search_lightcurve(
    target,
    mission="Kepler"
)

# 3. Display available observations
print(search_result)

# 4. Download observations
lightcurves = search_result.download_all(
    download_dir="../datasets/kepler/fits"
)

# 5. Plot
lightcurves.plot()

print("Kepler data downloaded successfully!")