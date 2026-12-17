(function () {
  "use strict";

  var container = document.getElementById("stage-3d");
  if (!container || typeof THREE === "undefined") {
    window.Habitat3D = { update: function () {} };
    return;
  }

  var canvas = document.getElementById("gl-result");
  var viewportEl = container.querySelector(".stage-3d-viewport");
  var modeSystemBtn = document.getElementById("mode-system");
  var modeGalaxyBtn = document.getElementById("mode-galaxy");
  var replayBeamBtn = document.getElementById("replay-beam");
  var maximizeBtn = document.getElementById("maximize-3d");
  var beamHud = document.getElementById("beam-hud");
  var beamPhaseEl = document.getElementById("beam-phase");
  var beamCounterEl = document.getElementById("beam-counter");
  var captionEl = document.getElementById("stage-3d-caption");
  var badgeEl = document.getElementById("stage-3d-badge");

  var mode = "system"; // "system" | "galaxy"
  var blend = 0; // 0 = system, 1 = galaxy
  var targetBlend = 0;
  var az = 0.55;
  var el = 0.42;
  var camRadius = 11.5;
  var dragging = false;
  var lastX = 0;
  var lastY = 0;
  var orbitPhase = 0;
  var beamStartTime = performance.now();
  var beamDurationMs = 3600;
  var currentRes = null;

  var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;

  var scene = new THREE.Scene();
  scene.background = new THREE.Color(0x02030a);
  var camera = new THREE.PerspectiveCamera(45, 16 / 9, 0.1, 600);

  function resize() {
    var isMax = container.classList.contains("maximized");
    var w = (viewportEl ? viewportEl.clientWidth : container.clientWidth) || 720;
    var h = isMax
      ? Math.max(320, (viewportEl ? viewportEl.clientHeight : window.innerHeight - 140))
      : Math.max(300, Math.min(430, Math.round(w * 0.48)));
    if (canvas.width !== w || canvas.height !== h) {
      renderer.setSize(w, h, false);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    }
  }

  function makeGlowTex(inner, mid) {
    var cv = document.createElement("canvas");
    cv.width = 256;
    cv.height = 256;
    var g = cv.getContext("2d");
    var rg = g.createRadialGradient(128, 128, 0, 128, 128, 128);
    rg.addColorStop(0, "rgba(255,255,255,1)");
    rg.addColorStop(0.22, inner);
    rg.addColorStop(0.58, mid);
    rg.addColorStop(1, "rgba(0,0,0,0)");
    g.fillStyle = rg;
    g.fillRect(0, 0, 256, 256);
    return new THREE.CanvasTexture(cv);
  }

  function hash(a, b, s) {
    var n = Math.sin(a * 127.1 + b * 311.7 + s * 74.7) * 43758.5453;
    return n - Math.floor(n);
  }

  function fbm(u, v, oct, s, sy) {
    sy = sy || 1;
    var t = 0, a = 0.5, f = 1, w = 0;
    for (var o = 0; o < oct; o++) {
      var gx = 4 * f, gy = 2 * f * sy;
      var X = u * gx, Y = v * gy;
      var x0 = Math.floor(X), y0 = Math.floor(Y);
      var fx = X - x0, fy = Y - y0;
      fx = fx * fx * (3 - 2 * fx);
      fy = fy * fy * (3 - 2 * fy);
      var xa = ((x0 % gx) + gx) % gx, xb = (xa + 1) % gx;
      var q1 = hash(xa, y0, s + o), q2 = hash(xb, y0, s + o);
      var q3 = hash(xa, y0 + 1, s + o), q4 = hash(xb, y0 + 1, s + o);
      t += a * (q1 + (q2 - q1) * fx + (q3 + (q4 - q3) * fx - (q1 + (q2 - q1) * fx)) * fy);
      w += a;
      a *= 0.5;
      f *= 2;
    }
    return t / w;
  }

  function mix(a, b, t) {
    t = Math.max(0, Math.min(1, t));
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  }

  function makeExoplanetTexture(p) {
    var w = 256, h = 128;
    var cv = document.createElement("canvas");
    cv.width = w;
    cv.height = h;
    var g = cv.getContext("2d");
    var im = g.createImageData(w, h);
    var teq = Number(p.equilibrium_temp_k || 300);
    var rEarth = Number(p.radius_earth || 1);
    var isGas = rEarth >= 5.0 || (p.composition || "").indexOf("Gas Giant") !== -1;
    var isWater = !isGas && ((p.composition || "").indexOf("Sub-Neptune") !== -1 || (p.habitable_zone_status || "").indexOf("Inside") !== -1);
    var isLava = !isGas && teq >= 900;
    var isIce = !isGas && teq < 210;

    for (var y = 0; y < h; y++) {
      for (var x = 0; x < w; x++) {
        var u = x / w, v = y / h, c;
        if (isGas) {
          var n = fbm(u, v, 4, 14, 4);
          var band = Math.sin(v * 6.2832 * 7 + n * 3.2) * 0.5 + 0.5;
          c = teq >= 800
            ? mix([185, 86, 62], [242, 198, 138], band)
            : mix([138, 178, 224], [228, 214, 182], band);
        } else if (isLava) {
          var crust = fbm(u, v, 5, 22);
          var crack = Math.abs(crust - 0.5);
          if (crack < 0.055) {
            c = mix([255, 195, 75], [235, 72, 24], crack / 0.055);
          } else {
            c = mix([28, 22, 26], [78, 42, 36], crust);
          }
        } else if (isIce) {
          var ice = fbm(u, v, 4, 31);
          c = mix([168, 210, 238], [238, 248, 255], ice);
        } else if (isWater) {
          var elev = fbm(u, v, 5, 8);
          var pole = Math.abs(v - 0.5) * 2;
          if (pole > 0.88) c = [240, 246, 255];
          else if (elev > 0.54) c = mix([54, 148, 86], [176, 152, 98], (elev - 0.54) * 3.5);
          else c = mix([14, 58, 155], [46, 132, 220], elev * 1.7);
        } else {
          var rock = fbm(u, v, 5, 19);
          c = mix([132, 102, 82], [218, 175, 132], rock);
        }
        var k = (y * w + x) * 4;
        im.data[k] = c[0];
        im.data[k + 1] = c[1];
        im.data[k + 2] = c[2];
        im.data[k + 3] = 255;
      }
    }
    g.putImageData(im, 0, 0);
    var tx = new THREE.CanvasTexture(cv);
    tx.wrapS = THREE.RepeatWrapping;
    return tx;
  }

  function makeCompanionStarTexture() {
    var w = 256, h = 128;
    var cv = document.createElement("canvas");
    cv.width = w;
    cv.height = h;
    var g = cv.getContext("2d");
    var im = g.createImageData(w, h);
    for (var y = 0; y < h; y++) {
      for (var x = 0; x < w; x++) {
        var u = x / w, v = y / h;
        var gran = fbm(u, v, 4, 41);
        var flare = fbm(u, v, 3, 57);
        var c = flare > 0.66
          ? mix([255, 224, 150], [255, 248, 220], (flare - 0.66) * 3.0)
          : mix([225, 92, 34], [255, 178, 86], gran);
        var k = (y * w + x) * 4;
        im.data[k] = c[0];
        im.data[k + 1] = c[1];
        im.data[k + 2] = c[2];
        im.data[k + 3] = 255;
      }
    }
    g.putImageData(im, 0, 0);
    var tx = new THREE.CanvasTexture(cv);
    tx.wrapS = THREE.RepeatWrapping;
    return tx;
  }

  function starPalette(spectral) {
    var map = {
      O: { hex: 0x9bb8ff, inner: "rgba(165,200,255,.95)", mid: "rgba(95,145,255,.30)" },
      B: { hex: 0xb6ccff, inner: "rgba(185,212,255,.95)", mid: "rgba(110,160,255,.30)" },
      A: { hex: 0xdce8ff, inner: "rgba(225,236,255,.95)", mid: "rgba(160,195,255,.28)" },
      F: { hex: 0xf7f4e8, inner: "rgba(255,248,225,.95)", mid: "rgba(235,210,150,.28)" },
      G: { hex: 0xffe9b5, inner: "rgba(255,220,135,.95)", mid: "rgba(255,158,60,.30)" },
      K: { hex: 0xffc382, inner: "rgba(255,180,105,.95)", mid: "rgba(255,105,40,.30)" },
      M: { hex: 0xff8d61, inner: "rgba(255,125,75,.95)", mid: "rgba(220,55,25,.30)" }
    };
    return map[spectral] || map.G;
  }

  function makeLabelSprite(text, colorHex) {
    var cv = document.createElement("canvas");
    cv.width = 512;
    cv.height = 96;
    var g = cv.getContext("2d");
    g.font = "600 26px system-ui, -apple-system, sans-serif";
    g.textAlign = "center";
    g.textBaseline = "middle";
    g.fillStyle = "rgba(3, 7, 18, 0.72)";
    var tw = Math.min(480, g.measureText(text).width + 36);
    g.fillRect(256 - tw / 2, 22, tw, 52);
    g.strokeStyle = colorHex || "#7ef5e8";
    g.lineWidth = 2;
    g.strokeRect(256 - tw / 2, 22, tw, 52);
    g.fillStyle = "#eff6ff";
    g.fillText(text, 256, 48);
    var tex = new THREE.CanvasTexture(cv);
    var sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false }));
    sp.scale.set(5.4, 1.0, 1);
    return sp;
  }

  // Deep starfield shared across both modes
  var bgGeo = new THREE.BufferGeometry();
  var bgPos = [], bgCol = [];
  for (var i = 0; i < 1600; i++) {
    var r = 90 + Math.random() * 140;
    var th = Math.random() * Math.PI * 2;
    var ph = Math.acos(2 * Math.random() - 1);
    bgPos.push(r * Math.sin(ph) * Math.cos(th), r * Math.sin(ph) * Math.sin(th), r * Math.cos(ph));
    var tint = Math.random();
    bgCol.push(tint < 0.3 ? 0.75 : 1.0, tint < 0.3 ? 0.85 : 0.95, tint > 0.7 ? 0.75 : 1.0);
  }
  bgGeo.setAttribute("position", new THREE.Float32BufferAttribute(bgPos, 3));
  bgGeo.setAttribute("color", new THREE.Float32BufferAttribute(bgCol, 3));
  var bgStars = new THREE.Points(bgGeo, new THREE.PointsMaterial({ size: 0.65, vertexColors: true, transparent: true, opacity: 0.82 }));
  scene.add(bgStars);

  // --- GROUP A: 3D Exoplanet & Host Star System ---
  var sysGroup = new THREE.Group();
  scene.add(sysGroup);

  var sysLight = new THREE.PointLight(0xfff1d0, 3.0, 0, 0);
  sysGroup.add(sysLight);
  sysGroup.add(new THREE.AmbientLight(0x1b2642, 0.55));

  var hostStarMesh = new THREE.Mesh(
    new THREE.SphereGeometry(1.35, 40, 28),
    new THREE.MeshBasicMaterial({ color: 0xffe9b5 })
  );
  var hostCorona = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeGlowTex("rgba(255,220,135,.95)", "rgba(255,158,60,.30)"),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  }));
  hostCorona.scale.set(7.8, 7.8, 1);
  sysGroup.add(hostStarMesh, hostCorona);

  var orbitPts = [];
  for (var k = 0; k <= 128; k++) {
    var ang = (k / 128) * Math.PI * 2;
    orbitPts.push(new THREE.Vector3(Math.cos(ang), 0, Math.sin(ang)));
  }
  var planetOrbitLine = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(orbitPts),
    new THREE.LineBasicMaterial({ color: 0x9fc5ff, transparent: true, opacity: 0.62 })
  );
  sysGroup.add(planetOrbitLine);

  var earthRefLine = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(orbitPts),
    new THREE.LineBasicMaterial({ color: 0x5b9bff, transparent: true, opacity: 0.32 })
  );
  sysGroup.add(earthRefLine);

  var hzRingMesh = new THREE.Mesh(
    new THREE.RingGeometry(0.95, 1.4, 96),
    new THREE.MeshBasicMaterial({
      color: 0x6ec896,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.14,
      depthWrite: false
    })
  );
  hzRingMesh.rotation.x = Math.PI / 2;
  sysGroup.add(hzRingMesh);

  var trailPts = [];
  for (var tr = 0; tr <= 28; tr++) {
    trailPts.push(new THREE.Vector3(1, 0, 0));
  }
  var trailGeo = new THREE.BufferGeometry().setFromPoints(trailPts);
  var trailLine = new THREE.Line(
    trailGeo,
    new THREE.LineBasicMaterial({ color: 0x9fc5ff, transparent: true, opacity: 0.72 })
  );
  sysGroup.add(trailLine);

  var planetHolder = new THREE.Group();
  var planetMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.78, metalness: 0.06 });
  var planetMesh = new THREE.Mesh(new THREE.SphereGeometry(0.45, 40, 28), planetMat);
  var planetAtmo = new THREE.Mesh(
    new THREE.SphereGeometry(0.51, 36, 24),
    new THREE.ShaderMaterial({
      transparent: true,
      side: THREE.BackSide,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      uniforms: { uColor: { value: new THREE.Color(0x5bb2ff) } },
      vertexShader: "varying vec3 vN,vV;void main(){vN=normalize(normalMatrix*normal);vec4 mv=modelViewMatrix*vec4(position,1.0);vV=normalize(-mv.xyz);gl_Position=projectionMatrix*mv;}",
      fragmentShader: "varying vec3 vN,vV;uniform vec3 uColor;void main(){float f=pow(0.72-dot(vN,vV),2.8);gl_FragColor=vec4(uColor,clamp(f,0.0,1.0)*0.7);}"
    })
  );
  var companionCorona = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeGlowTex("rgba(255,195,120,.95)", "rgba(255,105,40,.34)"),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  }));
  companionCorona.scale.set(3.6, 3.6, 1);
  companionCorona.visible = false;
  planetHolder.add(planetMesh, planetAtmo, companionCorona);
  sysGroup.add(planetHolder);

  // --- GROUP B: Far From Home (Milky Way Distance Bridge) ---
  var galGroup = new THREE.Group();
  galGroup.visible = false;
  scene.add(galGroup);

  // Subtle spiral Milky Way disk particles in the background
  var mwGeo = new THREE.BufferGeometry();
  var mwPos = [], mwCol = [];
  for (var m = 0; m < 2400; m++) {
    var arm = m % 4;
    var rad = 2.0 + Math.pow(Math.random(), 0.72) * 24.0;
    var theta = arm * (Math.PI / 2) + rad * 0.34 + (Math.random() - 0.5) * 0.75;
    var yOff = (Math.random() - 0.5) * (1.5 / (1 + rad * 0.14));
    mwPos.push(Math.cos(theta) * rad, yOff - 3.6, Math.sin(theta) * rad - 4.0);
    var coreMix = Math.max(0, 1 - rad / 22.0);
    mwCol.push(0.55 + 0.45 * coreMix, 0.72 + 0.22 * coreMix, 1.0 - 0.18 * coreMix);
  }
  mwGeo.setAttribute("position", new THREE.Float32BufferAttribute(mwPos, 3));
  mwGeo.setAttribute("color", new THREE.Float32BufferAttribute(mwCol, 3));
  var mwPoints = new THREE.Points(mwGeo, new THREE.PointsMaterial({ size: 0.22, vertexColors: true, transparent: true, opacity: 0.52, blending: THREE.AdditiveBlending }));
  galGroup.add(mwPoints);

  var earthBeacon = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeGlowTex("rgba(110,185,255,1)", "rgba(65,130,255,.35)"),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  }));
  earthBeacon.scale.set(2.3, 2.3, 1);
  galGroup.add(earthBeacon);

  var targetBeacon = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeGlowTex("rgba(180,210,255,1)", "rgba(91,155,255,.35)"),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  }));
  targetBeacon.scale.set(2.8, 2.8, 1);
  galGroup.add(targetBeacon);

  var beamGeo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-4, 0, 0), new THREE.Vector3(4, 0, 0)]);
  var beamLine = new THREE.Line(beamGeo, new THREE.LineBasicMaterial({ color: 0x9fc5ff, transparent: true, opacity: 0.28 }));
  galGroup.add(beamLine);

  var beamTubeMat = new THREE.MeshBasicMaterial({
    color: 0xffdf8e,
    transparent: true,
    opacity: 0.9,
    blending: THREE.AdditiveBlending,
    depthWrite: false
  });
  var beamTube = new THREE.Mesh(new THREE.CylinderGeometry(0.055, 0.055, 1, 16), beamTubeMat);
  galGroup.add(beamTube);

  var miniOrbitRing = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(orbitPts),
    new THREE.LineBasicMaterial({ color: 0x9fc5ff, transparent: true, opacity: 0.45 })
  );
  miniOrbitRing.scale.set(0.85, 1, 0.85);
  galGroup.add(miniOrbitRing);

  var miniPlanet = new THREE.Mesh(
    new THREE.SphereGeometry(0.14, 16, 12),
    new THREE.MeshBasicMaterial({ color: 0x9fc5ff })
  );
  galGroup.add(miniPlanet);

  var photonPulse = new THREE.Sprite(new THREE.SpriteMaterial({
    map: makeGlowTex("rgba(255,255,255,1)", "rgba(255,220,130,.6)"),
    blending: THREE.AdditiveBlending,
    depthWrite: false
  }));
  photonPulse.scale.set(1.5, 1.5, 1);
  galGroup.add(photonPulse);

  var earthLabel = makeLabelSprite("Earth & Sun (0 ly)", "#5b9bff");
  var targetLabel = makeLabelSprite("Target World", "#9fc5ff");
  var distLabel = makeLabelSprite("Distance", "#ffd97d");
  galGroup.add(earthLabel, targetLabel, distLabel);

  var earthPosVec = new THREE.Vector3(-4.5, 0.2, 1.2);
  var targetPosVec = new THREE.Vector3(4.5, 0.8, -1.2);
  var sysOrbitR = 4.2;
  var sysTidallyLocked = false;
  var sysPeriod = 3.0;

  function replayBeam() {
    beamStartTime = performance.now();
  }

  function setMode(nextMode) {
    mode = nextMode;
    targetBlend = mode === "galaxy" ? 1 : 0;
    modeSystemBtn.classList.toggle("active", mode === "system");
    modeGalaxyBtn.classList.toggle("active", mode === "galaxy");
    if (replayBeamBtn) replayBeamBtn.hidden = mode !== "galaxy";
    if (beamHud) beamHud.hidden = mode !== "galaxy";
    if (mode === "galaxy") replayBeam();
    updateCaption();
  }

  function toggleMaximize(forceState) {
    var next = typeof forceState === "boolean" ? forceState : !container.classList.contains("maximized");
    container.classList.toggle("maximized", next);
    document.body.style.overflow = next ? "hidden" : "";
    if (maximizeBtn) {
      maximizeBtn.textContent = next ? "✕ Exit Maximize" : "⛶ Maximize";
      maximizeBtn.classList.toggle("active", next);
    }
    setTimeout(resize, 20);
  }

  function updateCaption() {
    if (!currentRes) return;
    var p = currentRes.physics;
    var ly = p.distance_ly;
    var pc = p.distance_pc;
    var d = currentRes.detection || {};
    var galaxyText = p.galaxy || "Milky Way Galaxy";
    var dirText = p.constellation ? " · Direction: " + p.constellation : "";

    if (mode === "system") {
      var isFp = d.classification && d.classification.indexOf("False Positive") !== -1;
      badgeEl.textContent = isFp
        ? "Eclipsing Binary (False Positive) · No Planet"
        : (p.habitable_zone_status + " · " + p.composition);
      captionEl.textContent = isFp
        ? ("Binary star pair (no planet discovered): a companion star eclipses the host star every " +
           Number(d.period_days || 0).toFixed(2) + " days (" +
           Number(d.depth_ppm || 0).toFixed(0) + " ppm stellar eclipse).")
        : ("Interactive 3D view scaled to live transit results: " +
           Number(p.radius_earth).toFixed(2) + "× Earth radius orbiting at " +
           Number(p.semi_major_axis_au).toFixed(4) + " AU (" +
           Math.round(p.equilibrium_temp_c).toLocaleString() + " °C)" +
           (sysTidallyLocked ? " — tidally locked (one side always faces its star)." : "."));
    } else {
      badgeEl.textContent = galaxyText;
      if (ly) {
        var pctMilkyWay = (ly / 100000) * 100;
        captionEl.textContent =
          "Inside our " + galaxyText + dirText + ". Light takes " +
          Number(ly).toLocaleString() + " years (" + Number(pc).toLocaleString() + " pc) to travel from this star to Earth — " +
          (pctMilkyWay < 0.01 ? "< 0.01%" : pctMilkyWay.toFixed(2) + "%") +
          " across the 100,000 ly Milky Way disk.";
      } else {
        captionEl.textContent =
          "Inside our " + galaxyText + ". Upload stellar parallax or distance metadata to plot its exact light-year bridge from Earth.";
      }
    }
  }

  function update(res) {
    currentRes = res;
    if (!res || !res.physics) return;
    var p = res.physics;
    var d = res.detection;

    var pal = starPalette(p.star_spectral_type);
    hostStarMesh.material.color.setHex(pal.hex);
    sysLight.color.setHex(pal.hex);
    hostCorona.material.map = makeGlowTex(pal.inner, pal.mid);
    hostCorona.material.needsUpdate = true;

    var starScale = Math.max(0.68, Math.min(1.85, Math.pow(Number(p.star_radius_solar || 1), 0.35)));
    hostStarMesh.scale.setScalar(starScale);
    hostCorona.scale.setScalar(starScale * 5.8);

    var aAu = Number(p.semi_major_axis_au || 0.05);
    sysOrbitR = Math.max(2.6, Math.min(6.4, 2.6 + Math.sqrt(aAu) * 3.4));
    planetOrbitLine.scale.set(sysOrbitR, 1, sysOrbitR);

    var isFp = Boolean(d && d.classification && d.classification.indexOf("False Positive") !== -1);
    modeSystemBtn.textContent = isFp ? "3D Binary Star System" : "3D World & Orbit";

    var earthScaledR = 2.6 + Math.sqrt(1.0) * 3.4; // 6.0
    earthRefLine.scale.set(earthScaledR, 1, earthScaledR);
    earthRefLine.visible = !isFp && aAu < 2.2;

    var hasHz = p.hz_inner_au !== null && p.hz_inner_au !== undefined && p.hz_outer_au !== null && p.hz_outer_au !== undefined;
    var hzInAu = hasHz ? Number(p.hz_inner_au) : 0.95;
    var hzOutAu = hasHz ? Number(p.hz_outer_au) : 1.68;
    var hzInR = Math.max(2.0, Math.min(8.5, 2.6 + Math.sqrt(hzInAu) * 3.4));
    var hzOutR = Math.max(hzInR + 0.35, Math.min(9.5, 2.6 + Math.sqrt(hzOutAu) * 3.4));
    hzRingMesh.geometry.dispose();
    hzRingMesh.geometry = new THREE.RingGeometry(hzInR, hzOutR, 96);
    hzRingMesh.visible = !isFp && hasHz && hzInAu < 3.0;

    if (isFp) {
      planetHolder.scale.setScalar(1.35);
      planetMat.map = makeCompanionStarTexture();
      planetMat.emissive.setHex(0xff8a3d);
      planetMat.emissiveIntensity = 1.05;
      planetMat.roughness = 0.25;
      planetMat.needsUpdate = true;
      planetAtmo.visible = false;
      companionCorona.visible = true;
      miniPlanet.material.color.setHex(0xff9d52);
    } else {
      var rEarth = Number(p.radius_earth || 1);
      var pScale = Math.max(0.55, Math.min(2.1, 0.58 + Math.log10(1 + rEarth) * 0.95));
      planetHolder.scale.setScalar(pScale);

      planetMat.map = makeExoplanetTexture(p);
      planetMat.emissive.setHex(0x000000);
      planetMat.emissiveIntensity = 0;
      planetMat.roughness = 0.78;
      planetMat.needsUpdate = true;
      planetAtmo.visible = true;
      companionCorona.visible = false;
      miniPlanet.material.color.setHex(0x9fc5ff);

      var teq = Number(p.equilibrium_temp_k || 300);
      if (teq >= 900) {
        planetAtmo.material.uniforms.uColor.value.setHex(0xff7838);
      } else if (teq < 210) {
        planetAtmo.material.uniforms.uColor.value.setHex(0xb8ecff);
      } else {
        planetAtmo.material.uniforms.uColor.value.setHex(0x5bb2ff);
      }
    }

    sysPeriod = Math.max(0.4, Number(d.period_days || 3.0));
    sysTidallyLocked = (p.tidal_locking_status || "").indexOf("Tidally Locked") !== -1;

    // Position the target beacon in its real Galactic (l, b) direction scaled visually
    var ly = Number(p.distance_ly || 120);
    var lRad = ((p.galactic_l_deg !== null && p.galactic_l_deg !== undefined) ? p.galactic_l_deg : 72) * Math.PI / 180;
    var bRad = ((p.galactic_b_deg !== null && p.galactic_b_deg !== undefined) ? p.galactic_b_deg : 18) * Math.PI / 180;
    var span = Math.max(3.8, Math.min(10.5, 2.8 + Math.log10(1 + ly) * 2.1));

    earthPosVec.set(-span * 0.48, -0.4, 0.8);
    targetPosVec.set(
      earthPosVec.x + Math.cos(bRad) * Math.cos(lRad) * span * 0.9 + span * 0.35,
      earthPosVec.y + Math.sin(bRad) * span * 0.55 + 0.5,
      earthPosVec.z + Math.cos(bRad) * Math.sin(lRad) * span * 0.65 - 0.6
    );
    // Keep Earth & target nicely framed horizontally
    if (earthPosVec.distanceTo(targetPosVec) < 4.5) {
      targetPosVec.set(span * 0.48, 0.7, -0.6);
    }

    earthBeacon.position.copy(earthPosVec);
    targetBeacon.position.copy(targetPosVec);
    miniOrbitRing.position.copy(targetPosVec);
    targetBeacon.material.map = makeGlowTex(pal.inner, pal.mid);
    targetBeacon.material.needsUpdate = true;

    beamGeo.setFromPoints([targetPosVec, earthPosVec]);
    earthLabel.position.copy(earthPosVec).add(new THREE.Vector3(0, -1.45, 0));

    var shortName = (res.target || "Target").split("(").pop().replace(")", "").trim();
    if (shortName.length > 22) shortName = shortName.slice(0, 22);
    var newTargetLabel = makeLabelSprite(shortName, "#9fc5ff");
    targetLabel.material.map.dispose();
    targetLabel.material.map = newTargetLabel.material.map;
    targetLabel.material.needsUpdate = true;
    targetLabel.position.copy(targetPosVec).add(new THREE.Vector3(0, 1.55, 0));

    var distText = ly ? (Number(ly).toLocaleString() + " Light-Years") : "Distance Unknown";
    var newDistLabel = makeLabelSprite(distText, "#ffd97d");
    distLabel.material.map.dispose();
    distLabel.material.map = newDistLabel.material.map;
    distLabel.material.needsUpdate = true;
    distLabel.position.copy(earthPosVec).lerp(targetPosVec, 0.5).add(new THREE.Vector3(0, 1.05, 0));

    setMode("system");
    resize();
  }

  modeSystemBtn.addEventListener("click", function () { setMode("system"); });
  modeGalaxyBtn.addEventListener("click", function () { setMode("galaxy"); });
  if (replayBeamBtn) replayBeamBtn.addEventListener("click", replayBeam);
  if (maximizeBtn) maximizeBtn.addEventListener("click", function () { toggleMaximize(); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && container.classList.contains("maximized")) toggleMaximize(false);
  });

  canvas.addEventListener("pointerdown", function (e) {
    dragging = true;
    lastX = e.clientX;
    lastY = e.clientY;
  });
  window.addEventListener("pointermove", function (e) {
    if (!dragging) return;
    var dx = e.clientX - lastX;
    var dy = e.clientY - lastY;
    az -= dx * 0.007;
    el = Math.max(0.12, Math.min(1.35, el + dy * 0.006));
    lastX = e.clientX;
    lastY = e.clientY;
  });
  ["pointerup", "pointercancel"].forEach(function (ev) {
    window.addEventListener(ev, function () { dragging = false; });
  });

  var zoomInBtn = document.getElementById("zoom-in-3d");
  var zoomOutBtn = document.getElementById("zoom-out-3d");
  if (zoomInBtn) zoomInBtn.addEventListener("click", function () { camRadius = Math.max(5.5, camRadius - 2.0); });
  if (zoomOutBtn) zoomOutBtn.addEventListener("click", function () { camRadius = Math.min(24.0, camRadius + 2.0); });

  window.addEventListener("resize", resize);

  var prevTime = performance.now();
  function animate(now) {
    requestAnimationFrame(animate);
    if (container.closest("#results") && container.closest("#results").hidden) return;
    resize();

    var dt = Math.min(0.05, (now - prevTime) / 1000);
    prevTime = now;

    blend += (targetBlend - blend) * 0.08;
    sysGroup.visible = blend < 0.96;
    galGroup.visible = blend > 0.04;

    bgStars.rotation.y += dt * 0.015;

    var speed = Math.max(0.35, Math.min(2.2, 2.2 / Math.sqrt(sysPeriod)));
    orbitPhase += dt * speed;
    planetHolder.position.set(Math.cos(orbitPhase) * sysOrbitR, 0, Math.sin(orbitPhase) * sysOrbitR);
    var trArr = trailGeo.attributes.position.array;
    for (var ti = 0; ti <= 28; ti++) {
      var ta = orbitPhase - (ti / 28) * 1.15;
      trArr[ti * 3] = Math.cos(ta) * sysOrbitR;
      trArr[ti * 3 + 1] = 0;
      trArr[ti * 3 + 2] = Math.sin(ta) * sysOrbitR;
    }
    trailGeo.attributes.position.needsUpdate = true;
    if (sysTidallyLocked) {
      planetMesh.rotation.y = -orbitPhase;
    } else {
      planetMesh.rotation.y += dt * 0.7;
    }

    mwPoints.rotation.y += dt * 0.025;
    miniPlanet.position.set(
      targetPosVec.x + Math.cos(orbitPhase * 1.4) * 0.85,
      targetPosVec.y,
      targetPosVec.z + Math.sin(orbitPhase * 1.4) * 0.85
    );

    // Animate beam of starlight leaving the transiting planet's star and travelling to Earth
    var beamT = Math.min(1, Math.max(0, (now - beamStartTime) / beamDurationMs));
    var easedT = beamT < 1 ? (1 - Math.pow(1 - beamT, 2.2)) : 1;
    var tipPos = new THREE.Vector3().lerpVectors(targetPosVec, earthPosVec, Math.max(0.02, easedT));
    var segVec = new THREE.Vector3().subVectors(tipPos, targetPosVec);
    var segLen = Math.max(0.05, segVec.length());
    beamTube.position.copy(targetPosVec).addScaledVector(segVec, 0.5);
    beamTube.scale.set(1, segLen, 1);
    beamTube.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), segVec.clone().normalize());
    beamTubeMat.opacity = beamT < 0.22 ? 0.68 : 0.92;
    photonPulse.position.copy(tipPos);

    if (mode === "galaxy" && currentRes && beamPhaseEl && beamCounterEl) {
      var pPhys = currentRes.physics || {};
      var dDet = currentRes.detection || {};
      var totalLy = Number(pPhys.distance_ly || 0);
      var totalPc = Number(pPhys.distance_pc || 0);
      if (!totalLy) {
        beamPhaseEl.textContent = "Starlight passing transiting planet toward Earth";
        beamCounterEl.textContent = "Distance metadata unavailable for uploaded CSV";
      } else if (beamT < 0.20) {
        var fpBeam = dDet.classification && dDet.classification.indexOf("False Positive") !== -1;
        beamPhaseEl.textContent = fpBeam
          ? ("1/3 · Binary companion eclipses host star (dip " + Number(dDet.depth_ppm || 0).toFixed(1) + " ppm · no planet)")
          : ("1/3 · Starlight crosses transiting planet (dip " + Number(dDet.depth_ppm || 0).toFixed(1) + " ppm)");
        beamCounterEl.textContent = "0.0 Light-Years";
      } else if (beamT < 1.0) {
        var travelRatio = (easedT - 0.20) / 0.80;
        var currentLy = Math.max(0, totalLy * Math.min(1, Math.max(0, travelRatio)));
        beamPhaseEl.textContent = "2/3 · Light beam travelling across Milky Way → Earth";
        beamCounterEl.textContent = currentLy.toFixed(1) + " / " + totalLy.toLocaleString() + " Light-Years";
      } else {
        beamPhaseEl.textContent = "3/3 · Light arrived at Earth telescope · Milky Way Galaxy";
        beamCounterEl.textContent = totalLy.toLocaleString() + " Light-Years (" + totalPc.toLocaleString() + " pc) away";
      }
    }

    var r = camRadius + blend * 4.5;
    var center = new THREE.Vector3().lerpVectors(
      new THREE.Vector3(0, 0, 0),
      earthPosVec.clone().lerp(targetPosVec, 0.5),
      blend
    );
    camera.position.set(
      center.x + r * Math.cos(el) * Math.sin(az),
      center.y + r * Math.sin(el),
      center.z + r * Math.cos(el) * Math.cos(az)
    );
    camera.lookAt(center);
    renderer.render(scene, camera);
  }
  requestAnimationFrame(animate);

  window.Habitat3D = { update: update, setMode: setMode };
}());
