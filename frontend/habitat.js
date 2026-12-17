(function () {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var form = $("analysis-form");
  var submitButton = $("analyze-button");
  var sourceInputs = Array.prototype.slice.call(document.querySelectorAll('input[name="source"]'));
  var dataFields = $("dataset-fields");
  var uploadFields = $("upload-fields");
  var status = $("status");
  var results = $("results");
  var batchDetails = $("batch-details");
  var batchSummary = $("batch-summary");

  var SPECTRAL_DESCRIPTIONS = {
    O: "O-type Blue Giant",
    B: "B-type Blue-White Star",
    A: "A-type White Star",
    F: "F-type Yellow-White Star",
    G: "G-type Yellow Dwarf — Sun-like",
    K: "K-type Orange Dwarf",
    M: "M-type Red Dwarf"
  };

  var INPUT_LIMITS = {
    "min-period":  { label: "Minimum Period",   min: 0.2,  max: 30,    suggested: 0.4,  unit: "days" },
    "max-period":  { label: "Maximum Period",   min: 0.7,  max: 365,   suggested: 15,   unit: "days" },
    "star-teff":   { label: "Star Temperature", min: 2300, max: 30000, suggested: 5778, unit: "K" },
    "star-radius": { label: "Star Radius",      min: 0.08, max: 25,    suggested: 1.0,  unit: "solar radii" },
    "star-mass":   { label: "Star Mass",        min: 0.08, max: 15,    suggested: 1.0,  unit: "solar masses" }
  };

  function validateNumericInputs(includeStellar) {
    var keys = includeStellar
      ? ["min-period", "max-period", "star-teff", "star-radius", "star-mass"]
      : ["min-period", "max-period"];
    var issues = [];
    var firstBadEl = null;

    Object.keys(INPUT_LIMITS).forEach(function (id) {
      var el = $(id);
      if (el) el.classList.remove("input-invalid");
    });

    keys.forEach(function (id) {
      var cfg = INPUT_LIMITS[id];
      var el = $(id);
      if (!el) return;
      var val = Number(el.value);
      if (el.value === "" || !Number.isFinite(val)) {
        el.classList.add("input-invalid");
        if (!firstBadEl) firstBadEl = el;
        issues.push(cfg.label + " is empty. Please enter a number between " + cfg.min + " and " + cfg.max + " " + cfg.unit + " (recommended: " + cfg.suggested + ").");
      } else if (val < cfg.min) {
        el.classList.add("input-invalid");
        if (!firstBadEl) firstBadEl = el;
        issues.push(cfg.label + " (" + val + ") is below the minimum of " + cfg.min + " " + cfg.unit + ". Please use at least " + cfg.min + " (recommended: " + cfg.suggested + ").");
      } else if (val > cfg.max) {
        el.classList.add("input-invalid");
        if (!firstBadEl) firstBadEl = el;
        issues.push(cfg.label + " (" + val + ") exceeds the maximum of " + cfg.max + " " + cfg.unit + ". Please use " + cfg.max + " or lower (recommended: " + cfg.suggested + ").");
      }
    });

    var minP = Number($("min-period").value);
    var maxP = Number($("max-period").value);
    if (Number.isFinite(minP) && Number.isFinite(maxP) && maxP < minP + 0.5) {
      $("max-period").classList.add("input-invalid");
      if (!firstBadEl) firstBadEl = $("max-period");
      issues.push("Maximum Period (" + maxP + " d) must be at least 0.5 days greater than Minimum Period (" + minP + " d). Try Min = 0.4 and Max = 15.");
    }

    var guard = $("input-guard");
    var guardMsg = $("input-guard-msg");
    if (issues.length) {
      guardMsg.textContent = issues[0];
      guard.hidden = false;
      return { ok: false, message: issues.join("\n\n"), firstBadEl: firstBadEl };
    }
    guard.hidden = true;
    return { ok: true };
  }

  Object.keys(INPUT_LIMITS).forEach(function (id) {
    var el = $(id);
    if (!el) return;
    el.addEventListener("input", function () {
      validateNumericInputs(selectedSource() === "upload");
    });
  });

  if ($("use-suggested-btn")) {
    $("use-suggested-btn").addEventListener("click", function () {
      Object.keys(INPUT_LIMITS).forEach(function (id) {
        var el = $(id);
        if (el) {
          el.value = String(INPUT_LIMITS[id].suggested);
          el.classList.remove("input-invalid");
        }
      });
      $("input-guard").hidden = true;
    });
  }

  function setBatchStatus(message, isError) {
    var el = $("batch-status");
    el.textContent = message || "";
    el.classList.toggle("error", Boolean(isError));
  }

  $("batch-button").addEventListener("click", async function () {
    var check = validateNumericInputs(false);
    if (!check.ok) {
      window.alert(check.message);
      $("manual-mode").open = true;
      if (check.firstBadEl) check.firstBadEl.focus();
      return;
    }
    var button = $("batch-button");
    button.disabled = true;
    setBatchStatus("Scanning 10 random targets across Kepler, K2, and TESS…", false);
    batchDetails.hidden = true;
    batchDetails.open = false;
    results.hidden = true;

    try {
      var response = await fetch("/api/analyze/random-batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          min_period: Number($("min-period").value),
          max_period: Number($("max-period").value)
        })
      });
      var batch = await response.json();
      if (!response.ok) throw new Error(batch.detail || "Batch analysis failed.");

      batchSummary.replaceChildren();
      var heading = document.createElement("p");
      heading.className = "batch-overview";
      heading.textContent =
        batch.planet_candidate_count + " planet candidates · " +
        batch.filtered_count + " filtered as noise or false positives" +
        (batch.error_count ? " · " + batch.error_count + " skipped" : "");
      batchSummary.appendChild(heading);

      var tableWrap = document.createElement("div");
      tableWrap.className = "table-wrap";
      var table = document.createElement("table");
      table.className = "batch-table";
      var head = document.createElement("tr");
      ["Rank", "Target", "Model Result", "Confidence", "Signal Strength", "Action"].forEach(function (label) {
        var th = document.createElement("th");
        th.textContent = label;
        head.appendChild(th);
      });
      table.appendChild(head);

      batch.ranking.forEach(function (item) {
        var detection = item.result.detection;
        var row = document.createElement("tr");
        [
          "#" + String(item.rank),
          item.mission.toUpperCase() + " · " + item.target_id,
          detection.classification,
          (detection.probability * 100).toFixed(1) + "%",
          "SDE " + Number(detection.sde).toFixed(1)
        ].forEach(function (value) {
          var cell = document.createElement("td");
          cell.textContent = value;
          row.appendChild(cell);
        });
        var actionCell = document.createElement("td");
        var inspectBtn = document.createElement("button");
        inspectBtn.type = "button";
        inspectBtn.className = "btn sm";
        inspectBtn.textContent = "Inspect";
        inspectBtn.addEventListener("click", function () {
          var clsLabel = detection.classification === "Planet Candidate"
            ? "PLANET CANDIDATE"
            : "FALSE POSITIVE (NO PLANET)";
          renderResult(item.result, "BATCH TARGET #" + item.rank + " · " + clsLabel);
        });
        actionCell.appendChild(inspectBtn);
        row.appendChild(actionCell);
        table.appendChild(row);
      });

      tableWrap.appendChild(table);
      batchSummary.appendChild(tableWrap);

      $("batch-details-summary").textContent =
        "View Screened Batch Details (" + batch.analyzed_count + " Targets)";
      batchDetails.hidden = false;
      batchDetails.open = false;

      var spot = batch.best_candidate;
      var spotRank = batch.spotlight_rank || 1;
      var isPlanet = spot && spot.detection && spot.detection.classification === "Planet Candidate";
      var eyebrow = isPlanet
        ? ((spotRank === 1 ? "TOP PLANET CANDIDATE · #" : "PLANET CANDIDATE · #") + spotRank + " IN BATCH")
        : ("FALSE POSITIVE (BINARY STAR / NO PLANET) · #" + spotRank + " IN BATCH");
      renderResult(spot, eyebrow);
      setBatchStatus(
        isPlanet
          ? ("Scan complete — spotlighting Planet Candidate (#" + spotRank + " of " + batch.analyzed_count + ") below.")
          : ("Scan complete — honest False Positive / Binary Star result (#" + spotRank + " of " + batch.analyzed_count + ") below."),
        false
      );
    } catch (error) {
      setBatchStatus(error.message || "Could not complete the batch scan.", true);
    } finally {
      button.disabled = false;
    }
  });

  function setStatus(message, isError) {
    status.textContent = message || "";
    status.classList.toggle("error", Boolean(isError));
  }

  function selectedSource() {
    var selected = sourceInputs.find(function (input) { return input.checked; });
    return selected ? selected.value : "dataset";
  }

  function updateSourceFields() {
    var upload = selectedSource() === "upload";
    dataFields.hidden = upload;
    uploadFields.hidden = !upload;
    $("target").required = !upload;
    $("csv-file").required = upload;
    validateNumericInputs(upload);
  }

  sourceInputs.forEach(function (input) { input.addEventListener("change", updateSourceFields); });

  async function runSelectedTarget(mission, targetId) {
    results.hidden = true;
    submitButton.disabled = true;
    setStatus("Analyzing the light curve…", false);
    try {
      var response = await fetch("/api/analyze/target", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mission: mission,
          target_id: targetId,
          min_period: Number($("min-period").value),
          max_period: Number($("max-period").value)
        })
      });
      var payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Analysis failed.");
      renderResult(payload, "TARGET ANALYSIS");
      setStatus("Analysis complete.", false);
    } catch (error) {
      setStatus(error.message || "Could not complete the analysis.", true);
    } finally {
      submitButton.disabled = false;
    }
  }

  async function loadTargets() {
    var targetSelect = $("target");
    try {
      var response = await fetch("/api/datasets");
      var data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not load the collected targets.");

      targetSelect.replaceChildren();
      var placeholder = document.createElement("option");
      placeholder.value = "";
      placeholder.textContent = "Choose a mission target";
      targetSelect.appendChild(placeholder);

      data.targets.forEach(function (target) {
        var option = document.createElement("option");
        option.value = target.mission + "|" + target.target_id;
        option.textContent = target.mission.toUpperCase() + " · " + target.target_id + " — " + target.target_name;
        targetSelect.appendChild(option);
      });

      var params = new URLSearchParams(window.location.search);
      var requestedMission = params.get("mission");
      var requestedId = params.get("target_id");
      if (requestedMission && requestedId) {
        targetSelect.value = requestedMission + "|" + requestedId;
        runSelectedTarget(requestedMission, requestedId);
      }
      setStatus(data.targets.length + " collected targets ready.", false);
    } catch (error) {
      targetSelect.replaceChildren();
      var option = document.createElement("option");
      option.value = "";
      option.textContent = "Target list unavailable";
      targetSelect.appendChild(option);
      setStatus(error.message, true);
    }
  }

  function appendFriendlyRow(container, label, value, note) {
    var row = document.createElement("div");
    row.className = "metric";
    var term = document.createElement("dt");
    term.textContent = label;
    var description = document.createElement("dd");
    var mainVal = document.createElement("span");
    mainVal.className = "metric-value";
    mainVal.textContent = value;
    description.appendChild(mainVal);
    if (note) {
      var sub = document.createElement("span");
      sub.className = "metric-note";
      sub.textContent = note;
      description.appendChild(sub);
    }
    row.append(term, description);
    container.appendChild(row);
  }

  function addArtifactLink(container, label, url) {
    if (!url) return;
    var link = document.createElement("a");
    link.href = url;
    link.textContent = label;
    link.target = "_blank";
    link.rel = "noopener";
    if (/\.csv$|\.txt$/i.test(url)) link.download = "";
    container.appendChild(link);
  }

  function formatSize(p) {
    var base = Number(p.radius_earth).toFixed(2) + "× Earth · " + Number(p.radius_km).toLocaleString() + " km";
    if (p.radius_earth >= 4.0) {
      return base + " (" + Number(p.radius_jupiter).toFixed(2) + "× Jupiter)";
    }
    return base;
  }

  function formatVetting(d, isPlanet) {
    var oeOk = d.odd_even_passed !== false;
    var secOk = d.secondary_eclipse_passed !== false;
    if (oeOk && secOk) {
      if (!isPlanet) {
        return {
          value: "ML False Positive Flag (No Planet)",
          note: "Eclipse depth (" + Number(d.depth_ppm).toFixed(0) + " ppm) and signal profile match a stellar binary / false positive"
        };
      }
      return {
        value: "Odd/Even & Secondary Eclipse passed",
        note: "Alternating transits match (" + Number(d.odd_even_sigma).toFixed(2) + " σ) · No binary secondary eclipse"
      };
    }
    var flags = [];
    if (!oeOk) flags.push("Odd/Even mismatch (" + Number(d.odd_even_sigma).toFixed(1) + " σ)");
    if (!secOk) flags.push("Secondary eclipse detected (SNR " + Number(d.secondary_snr || 0).toFixed(1) + ")");
    return {
      value: "Binary / False-Positive Flag",
      note: flags.join(" · ")
    };
  }

  function formatNasaMatch(statusText) {
    if (!statusText) return { badge: "Unconfirmed", tone: "neutral", detail: "No archive match found" };
    if (statusText.indexOf("Confirmed Planet") !== -1) {
      return { badge: "NASA Confirmed Planet", tone: "ok", detail: statusText.replace(/^Matched Confirmed Planet\s*/i, "") };
    }
    if (statusText.indexOf("Planet Candidate") !== -1) {
      return { badge: "NASA Planet Candidate", tone: "warn", detail: statusText.replace(/^Matched Planet Candidate\s*/i, "") };
    }
    if (statusText.indexOf("False Positive") !== -1) {
      return { badge: "NASA False Positive", tone: "bad", detail: statusText.replace(/^Matched False Positive\s*/i, "") };
    }
    return { badge: "Unconfirmed Candidate", tone: "neutral", detail: statusText };
  }

  function renderResult(result, eyebrowLabel) {
    var d = result.detection;
    var p = result.physics;
    var o = result.observational;
    var isPlanet = d.classification === "Planet Candidate";

    $("result-eyebrow").textContent = eyebrowLabel || "ANALYSIS RESULTS";
    $("result-target").textContent = result.target || "Analysis complete";
    var badge = $("classification");
    badge.textContent = (isPlanet ? d.classification : "Eclipsing Binary (False Positive) — No Planet") + " · " + (d.probability * 100).toFixed(1) + "%";
    badge.classList.toggle("false-positive", !isPlanet);

    if ($("no-planet-banner")) $("no-planet-banner").hidden = isPlanet;
    if ($("card-planet")) $("card-planet").hidden = !isPlanet;
    if ($("card-followup")) $("card-followup").hidden = !isPlanet;
    if ($("artifacts-section")) $("artifacts-section").hidden = !isPlanet;

    // Card 1: Signal & Detection Confidence
    var detectionEl = $("detection-output");
    detectionEl.replaceChildren();
    appendFriendlyRow(
      detectionEl,
      "Orbital Period",
      Number(d.period_days).toFixed(2) + " days (" + Number(d.period_hours).toFixed(1) + " hours)",
      d.harmonic_corrected ? "Corrected 2× orbital harmonic · Time for one full orbit" : "Time for one full orbit"
    );
    appendFriendlyRow(
      detectionEl,
      "Star Dimming Depth",
      Number(d.depth_ppm).toFixed(1) + " ppm (" + Number(d.depth_pct).toFixed(4) + "%)",
      isPlanet ? "Fraction of starlight blocked as the world crosses" : "Fraction of starlight blocked during stellar eclipse"
    );
    appendFriendlyRow(
      detectionEl,
      isPlanet ? "Transit Duration" : "Eclipse Duration",
      Number(d.duration_hours).toFixed(2) + " hours",
      isPlanet ? "How long each crossing lasts" : "How long each eclipse dip lasts"
    );
    appendFriendlyRow(
      detectionEl,
      "Detection Confidence",
      (d.probability * 100).toFixed(1) + "% ML | SDE " + Number(d.sde).toFixed(1),
      "Signal-to-Noise Ratio: " + Number(d.snr).toFixed(1)
    );
    var vet = formatVetting(d, isPlanet);
    appendFriendlyRow(detectionEl, "Vetting Checks", vet.value, vet.note);
    appendFriendlyRow(
      detectionEl,
      isPlanet ? "Transit Shape" : "Eclipse Shape",
      isPlanet
        ? (Number(d.u_shape_flatness) >= 0.65 ? "U-shaped planetary dip" : "V-shaped grazing / binary dip")
        : "Stellar / False-Positive Eclipse Profile",
      "Bottom flatness index: " + Number(d.u_shape_flatness).toFixed(2)
    );

    // Card 2: Planet vs. Earth Comparison (planets only)
    var planetEl = $("planet-output");
    planetEl.replaceChildren();
    if (isPlanet) {
      appendFriendlyRow(
        planetEl,
        "Size",
        formatSize(p),
        "Approx. R_p = √depth · R* · 109.076 (Earth eq. radius = 6,378.1 km)"
      );
      appendFriendlyRow(
        planetEl,
        "Mass",
        Number(p.mass_earth).toFixed(2) + "× Earth",
        p.mass_source + (p.mass_earth >= 10 ? " (" + Number(p.mass_jupiter).toFixed(2) + "× Jupiter)" : "")
      );
      appendFriendlyRow(
        planetEl,
        "Surface Gravity",
        Number(p.surface_gravity_g).toFixed(2) + " g (" + Number(p.surface_gravity_ms2).toFixed(1) + " m/s²)",
        "Escape velocity: " + Number(p.escape_velocity_kms || 0).toFixed(1) + " km/s · 70 kg person weighs " + Number(p.human_weight_70kg_kg).toFixed(1) + " kg"
      );
      appendFriendlyRow(
        planetEl,
        "Distance from Star",
        Number(p.semi_major_axis_au).toFixed(3) + " AU · " + Number(p.semi_major_axis_mkm).toFixed(2) + "M km",
        "Earth orbits at 1.000 AU (149.6M km)"
      );
      appendFriendlyRow(
        planetEl,
        "Year Length & Speed",
        Number(p.year_length_days).toFixed(1) + " days vs Earth's 365.256 days",
        p.orbital_velocity_kms !== undefined
          ? "Travels at " + Number(p.orbital_velocity_kms).toFixed(1) + " km/s (" + Number(p.orbital_velocity_earth_ratio).toFixed(2) + "× Earth's 29.8 km/s)"
          : null
      );
      appendFriendlyRow(
        planetEl,
        "Density & Composition",
        Number(p.density_g_cm3).toFixed(2) + " g/cm³ — " + p.composition,
        "Earth reference bulk density = 5.51 g/cm³"
      );
      appendFriendlyRow(
        planetEl,
        "Temperature & Climate",
        Math.round(p.equilibrium_temp_c).toLocaleString() + " °C (" + Math.round(p.equilibrium_temp_k).toLocaleString() + " K) · " + p.habitable_zone_status + " · " + p.tidal_locking_status,
        "Assumed Bond albedo A = 0.30 · Receives " + Number(p.insolation_earth).toFixed(1) + "× Earth flux (" + Math.round(p.insolation_w_m2).toLocaleString() + " W/m²)"
      );
      appendFriendlyRow(
        planetEl,
        "Earth Similarity Index",
        Number(p.earth_similarity_index).toFixed(3) + " / 1.00" + (p.mass_is_estimated ? " (Estimated)" : ""),
        "Interior: " + Number(p.earth_similarity_interior || 0).toFixed(3) + " · Surface: " + Number(p.earth_similarity_surface || 0).toFixed(3) + " (4-param Schulze-Makuch)"
      );
    }

    // Card 3: Host Star & Distance from Home
    var starEl = $("star-output");
    starEl.replaceChildren();
    appendFriendlyRow(
      starEl,
      "Host Star",
      Math.round(p.star_teff_k).toLocaleString() + " K · " + (SPECTRAL_DESCRIPTIONS[p.star_spectral_type] || (p.star_spectral_type + "-type Star")),
      "Compared to our Sun: 5,772 K (IAU 2015) · M* = " + Number(p.star_mass_solar || 1).toFixed(2) + " M☉" + (p.star_jmag !== null && p.star_jmag !== undefined ? " · J = " + Number(p.star_jmag).toFixed(2) : "")
    );
    appendFriendlyRow(
      starEl,
      "Star Size",
      Number(p.star_radius_solar).toFixed(2) + "× Sun",
      p.star_radius_source || "1.00× = Radius of our Sun"
    );
    appendFriendlyRow(
      starEl,
      "Star Luminosity",
      Number(p.star_luminosity_solar).toFixed(2) + "× Sun",
      "Total light & heat output vs our Sun"
    );
    appendFriendlyRow(
      starEl,
      "Distance from Earth",
      p.distance_display || "N/A",
      p.distance_ly ? "Light takes " + Number(p.distance_ly).toFixed(1) + " years to travel from this star to Earth" : "Provide stellar distance metadata for uploaded CSVs"
    );
    var galNote = p.constellation ? ("Direction: Constellation " + p.constellation) : "In our solar neighborhood";
    if (p.distance_ly) {
      var pctMw = (Number(p.distance_ly) / 100000) * 100;
      galNote += " · " + (pctMw < 0.01 ? "< 0.01%" : pctMw.toFixed(2) + "%") + " across the Milky Way's 100,000 ly disk";
    }
    appendFriendlyRow(
      starEl,
      "Galaxy & Sky Region",
      p.galaxy || "Milky Way Galaxy (Local Orion Spur)",
      galNote
    );

    // Card 4: NASA Verification & JWST Follow-Up & Plots (planets only)
    var badgeRow = $("nasa-badge-row");
    var followupEl = $("followup-output");
    var links = $("artifact-links");
    var plots = $("artifact-plots");
    badgeRow.replaceChildren();
    followupEl.replaceChildren();
    links.replaceChildren();
    plots.replaceChildren();

    if (isPlanet) {
      var nasaInfo = formatNasaMatch(o.nasa_cross_match);
      var nasaBadge = document.createElement("span");
      nasaBadge.className = "nasa-badge " + nasaInfo.tone;
      nasaBadge.textContent = nasaInfo.badge;
      badgeRow.appendChild(nasaBadge);
      if (nasaInfo.detail) {
        var nasaDetail = document.createElement("span");
        nasaDetail.className = "nasa-detail";
        nasaDetail.textContent = nasaInfo.detail;
        badgeRow.appendChild(nasaDetail);
      }

      appendFriendlyRow(
        followupEl,
        "JWST Atmospheric Scale Height",
        Number(o.scale_height_km).toFixed(1) + " km",
        "Approx. scale height (assumed mu = " + Number(o.assumed_mu_g_mol || 2.3) + " g/mol, A = 0.30)"
      );
      appendFriendlyRow(
        followupEl,
        "JWST Follow-Up Score (TSM)",
        Number(o.jwst_tsm).toFixed(1) + " — " + o.jwst_priority,
        o.jwst_tsm_calibrated
          ? "Kempton et al. (2018) Eq. 1 (A = 0 Teq & 2MASS J = " + Number(p.star_jmag).toFixed(2) + ")"
          : "Brightness-uncalibrated (missing 2MASS J-mag — Kempton cutoffs omitted)"
      );

      var artifacts = o.artifacts || {};
      addArtifactLink(links, "Discovery Dossier .txt", artifacts.discovery_dossier);
      addArtifactLink(links, "Folded Light Curve .csv", artifacts.folded_csv);

      [
        ["three_panel_plot", "Three-Panel Light Curve (Raw, Detrended & Phase-Folded)"],
        ["orbit_map_plot", "2D Orbit Comparison Map"]
      ].forEach(function (entry) {
        var url = artifacts[entry[0]];
        if (!url) return;
        var figure = document.createElement("figure");
        var image = document.createElement("img");
        image.src = url;
        image.alt = entry[1];
        image.loading = "lazy";
        var caption = document.createElement("figcaption");
        caption.textContent = entry[1];
        figure.append(image, caption);
        plots.appendChild(figure);
      });
    }

    results.hidden = false;
    if (window.Habitat3D && typeof window.Habitat3D.update === "function") {
      window.Habitat3D.update(result);
    }
    results.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  form.addEventListener("submit", async function (event) {
    event.preventDefault();
    var check = validateNumericInputs(selectedSource() === "upload");
    if (!check.ok) {
      setStatus(check.message.split("\n")[0], true);
      window.alert(check.message);
      if (check.firstBadEl) check.firstBadEl.focus();
      return;
    }
    results.hidden = true;
    submitButton.disabled = true;
    setStatus("Analyzing the light curve. This can take a little while…", false);

    try {
      var minPeriod = $("min-period").value;
      var maxPeriod = $("max-period").value;
      var response;
      if (selectedSource() === "dataset") {
        var selectedTarget = $("target").value;
        if (!selectedTarget) throw new Error("Choose a mission target first.");
        var parts = selectedTarget.split("|");
        response = await fetch("/api/analyze/target", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mission: parts[0],
            target_id: parts[1],
            min_period: Number(minPeriod),
            max_period: Number(maxPeriod)
          })
        });
      } else {
        var file = $("csv-file").files[0];
        if (!file) throw new Error("Choose a light-curve CSV first.");
        var formData = new FormData();
        formData.append("file", file);
        formData.append("min_period", minPeriod);
        formData.append("max_period", maxPeriod);
        formData.append("star_teff", $("star-teff").value);
        formData.append("star_rad", $("star-radius").value);
        formData.append("star_mass", $("star-mass").value);
        if ($("star-jmag") && $("star-jmag").value !== "") {
          formData.append("star_jmag", $("star-jmag").value);
        }
        response = await fetch("/api/analyze/csv", { method: "POST", body: formData });
      }

      var payload = await response.json();
      if (!response.ok) throw new Error(payload.detail || "Analysis failed. Check the input and try again.");
      renderResult(payload, "TARGET ANALYSIS");
      setStatus("Analysis complete.", false);
    } catch (error) {
      setStatus(error.message || "Could not complete the analysis.", true);
    } finally {
      submitButton.disabled = false;
    }
  });

  updateSourceFields();
  loadTargets();
}());
