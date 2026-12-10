/* Damready flood map editor (MapLibre GL JS).
 *
 * Shows the dam and its imported flood boundaries on a basemap, and lets the
 * owner mark the homes, buildings and roads at risk. Numbered markers are
 * HTML elements, so the map needs no font (glyph) server.
 */
(function () {
  "use strict";

  const cfg = window.DAMREADY;
  const data = JSON.parse(document.getElementById("map-data").textContent);
  const dialog = document.getElementById("feature-dialog");
  const form = document.getElementById("feature-form");
  const errorEl = document.getElementById("feature-error");
  const hint = document.getElementById("map-hint");
  const finishBtn = document.getElementById("finish-line");
  let features = data.features;
  let mode = "browse";
  let draft = []; // coordinates of a road being traced
  let markers = [];
  let editing = null; // {id} or {geometry} for a new feature

  const map = new maplibregl.Map({
    container: "map",
    style: {
      version: 8,
      sources: {
        basemap: {
          type: "raster",
          tiles: [cfg.basemap.url],
          tileSize: 256,
          maxzoom: cfg.basemap.maxzoom,
          attribution: cfg.basemap.attribution,
        },
      },
      layers: [
        { id: "background", type: "background", paint: { "background-color": "#e9eef4" } },
        { id: "basemap", type: "raster", source: "basemap" },
      ],
    },
    center: [data.dam.lon, data.dam.lat],
    zoom: 13,
    attributionControl: { compact: true },
  });
  map.addControl(new maplibregl.NavigationControl({ visualizePitch: false }), "top-right");
  map.addControl(new maplibregl.ScaleControl({ unit: "imperial" }), "bottom-left");
  map.addControl(new maplibregl.FullscreenControl(), "top-right");

  /* ---------- helpers ---------- */
  function bounds() {
    const b = new maplibregl.LngLatBounds([data.dam.lon, data.dam.lat], [data.dam.lon, data.dam.lat]);
    const add = (coords) => {
      if (typeof coords[0] === "number") b.extend(coords);
      else coords.forEach(add);
    };
    data.inundation.features.forEach((f) => add(f.geometry.coordinates));
    features.features.forEach((f) => add(f.geometry.coordinates));
    return b;
  }
  function lineMid(coords) { return coords[Math.floor(coords.length / 2)]; }
  function isRoad(f) { return f.geometry.type === "LineString"; }

  function damMarker() {
    const elDam = document.createElement("div");
    elDam.title = data.dam.name;
    elDam.style.cssText = "width:0;height:0;border-left:11px solid transparent;border-right:11px solid transparent;border-bottom:20px solid #13294b;filter:drop-shadow(0 1px 1px #fff) drop-shadow(0 0 1px #fff)";
    new maplibregl.Marker({ element: elDam }).setLngLat([data.dam.lon, data.dam.lat])
      .setPopup(new maplibregl.Popup({ offset: 14 }).setText(data.dam.name)).addTo(map);
  }

  function numberEl(n, road) {
    const e = document.createElement("button");
    e.type = "button";
    e.textContent = n;
    e.setAttribute("aria-label", `At-risk place ${n}`);
    e.style.cssText = `width:26px;height:26px;border-radius:50%;border:2px solid #fff;background:${road ? "#c85000" : "#b01228"};color:#fff;font:700 12px/1 system-ui,sans-serif;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.35)`;
    return e;
  }

  function renderFeatures() {
    markers.forEach((m) => m.remove());
    markers = [];
    const src = map.getSource("features");
    if (src) src.setData({ type: "FeatureCollection", features: features.features.filter(isRoad) });
    features.features.forEach((f, i) => {
      const n = i + 1;
      const at = isRoad(f) ? lineMid(f.geometry.coordinates) : f.geometry.coordinates;
      const marker = new maplibregl.Marker({ element: numberEl(n, isRoad(f)) }).setLngLat(at).addTo(map);
      marker.getElement().addEventListener("click", (ev) => { ev.stopPropagation(); if (mode === "browse") openDialog(f); });
      markers.push(marker);
    });
    renderList();
  }

  function renderList() {
    const list = document.getElementById("feature-list");
    const count = document.getElementById("feature-count");
    list.replaceChildren();
    count.textContent = `${features.features.length} marked`;
    if (!features.features.length) {
      const li = document.createElement("li");
      li.className = "muted";
      li.textContent = cfg.editable ? "Nothing marked yet. Use the tools above the map." : "Nothing marked yet.";
      list.append(li);
      return;
    }
    features.features.forEach((f, i) => {
      const p = f.properties;
      const li = document.createElement("li");
      const n = document.createElement("span");
      n.className = "n" + (isRoad(f) ? " road" : "");
      n.textContent = i + 1;
      const body = document.createElement("div");
      const name = document.createElement("strong");
      name.textContent = p.name;
      const meta = document.createElement("div");
      meta.className = "muted";
      meta.style.fontSize = ".85rem";
      meta.textContent = [p.kind_label, p.arrival_minutes != null ? `flood in ${p.arrival_minutes} min` : null,
        p.occupants ? `${p.occupants} people` : null].filter(Boolean).join(" · ");
      body.append(name, meta);
      const actions = document.createElement("div");
      const zoom = document.createElement("button");
      zoom.className = "link"; zoom.type = "button"; zoom.textContent = "Show";
      zoom.addEventListener("click", () => {
        const at = isRoad(f) ? lineMid(f.geometry.coordinates) : f.geometry.coordinates;
        map.flyTo({ center: at, zoom: Math.max(map.getZoom(), 15) });
      });
      actions.append(zoom);
      if (cfg.editable) {
        const edit = document.createElement("button");
        edit.className = "link"; edit.type = "button"; edit.textContent = "Edit";
        edit.addEventListener("click", () => openDialog(f));
        actions.append(document.createTextNode(" · "), edit);
      }
      body.append(actions);
      li.append(n, body);
      list.append(li);
    });
  }

  async function reload() {
    const res = await fetch(cfg.featuresUrl, { credentials: "same-origin" });
    if (res.ok) { features = await res.json(); renderFeatures(); }
  }

  /* ---------- modes ---------- */
  function setMode(next) {
    mode = next;
    draft = [];
    updateDraft();
    document.querySelectorAll("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
    map.getCanvas().style.cursor = mode === "browse" ? "" : "crosshair";
    finishBtn && finishBtn.classList.toggle("hidden", mode !== "line");
    if (hint) {
      hint.textContent = { browse: "", point: "Click the map where the home or building is.",
        line: "Click along the road, then press Finish road (or double-click)." }[mode];
    }
  }
  function updateDraft() {
    const src = map.getSource("draft");
    if (!src) return;
    src.setData({ type: "FeatureCollection", features: draft.length > 1
      ? [{ type: "Feature", geometry: { type: "LineString", coordinates: draft }, properties: {} }]
      : draft.map((c) => ({ type: "Feature", geometry: { type: "Point", coordinates: c }, properties: {} })) });
  }
  function finishLine() {
    if (draft.length < 2) { hint.textContent = "Click at least two points along the road."; return; }
    openDialog(null, { type: "LineString", coordinates: draft.slice() }, "road");
  }

  /* ---------- dialog ---------- */
  function openDialog(feature, geometry = null, kind = "home") {
    if (!cfg.editable && !feature) return;
    editing = feature ? { id: feature.id } : { geometry };
    errorEl.textContent = "";
    const p = feature ? feature.properties : { kind, name: "", address: "", occupants: "", arrival_minutes: "", max_depth_ft: "", contact: "", notes: "" };
    for (const key of ["kind", "name", "address", "occupants", "arrival_minutes", "max_depth_ft", "contact", "notes"]) {
      const input = form.elements[key];
      if (input) { input.value = p[key] ?? ""; input.disabled = !cfg.editable; }
    }
    document.getElementById("feature-dialog-title").textContent = feature ? p.name : (kind === "road" ? "Road at risk" : "Home or building at risk");
    document.getElementById("feature-delete").classList.toggle("hidden", !feature || !cfg.editable);
    document.getElementById("feature-save").classList.toggle("hidden", !cfg.editable);
    dialog.showModal();
    form.elements.name.focus();
  }

  async function send(method, url, body) {
    const res = await fetch(url, {
      method, credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": cfg.csrf },
      body: body ? JSON.stringify(body) : undefined,
    });
    const payload = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(payload.error || "Could not save.");
    return payload;
  }

  form.addEventListener("submit", async (e) => {
    const action = e.submitter ? e.submitter.value : "save";
    if (action === "cancel") { if (!editing?.id) setMode(mode); return; }
    e.preventDefault();
    try {
      if (action === "delete") {
        if (!confirm("Delete this place from the plan?")) return;
        await send("DELETE", `${cfg.featuresUrl}${editing.id}/`);
      } else {
        const props = {};
        for (const key of ["kind", "name", "address", "occupants", "arrival_minutes", "max_depth_ft", "contact", "notes"]) {
          const v = form.elements[key].value.trim();
          props[key] = v === "" ? null : v;
        }
        if (!props.name) { errorEl.textContent = "Give it a name."; return; }
        if (editing.id) await send("PATCH", `${cfg.featuresUrl}${editing.id}/`, { properties: props });
        else await send("POST", cfg.featuresUrl, { geometry: editing.geometry, properties: props });
      }
      dialog.close();
      setMode("browse");
      await reload();
    } catch (err) {
      errorEl.textContent = err.message;
    }
  });

  /* ---------- map setup ---------- */
  map.on("load", () => {
    map.addSource("inundation", { type: "geojson", data: data.inundation });
    map.addLayer({ id: "inundation-fill", type: "fill", source: "inundation", paint: { "fill-color": "#2574d6", "fill-opacity": 0.33 } });
    map.addLayer({ id: "inundation-line", type: "line", source: "inundation", paint: { "line-color": "#1552aa", "line-width": 2 } });
    map.addSource("features", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({ id: "roads-casing", type: "line", source: "features", paint: { "line-color": "#ffffff", "line-width": 8 }, layout: { "line-cap": "round", "line-join": "round" } });
    map.addLayer({ id: "roads", type: "line", source: "features", paint: { "line-color": "#c85000", "line-width": 4.5 }, layout: { "line-cap": "round", "line-join": "round" } });
    map.addSource("draft", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    map.addLayer({ id: "draft-line", type: "line", source: "draft", paint: { "line-color": "#13294b", "line-width": 3, "line-dasharray": [2, 1] } });
    map.addLayer({ id: "draft-points", type: "circle", source: "draft", paint: { "circle-radius": 5, "circle-color": "#13294b" } });
    damMarker();
    renderFeatures();
    const b = bounds();
    if (!b.isEmpty()) map.fitBounds(b, { padding: 50, maxZoom: 15, duration: 0 });
  });

  map.on("click", (e) => {
    const at = [e.lngLat.lng, e.lngLat.lat];
    if (mode === "point") openDialog(null, { type: "Point", coordinates: at }, "home");
    else if (mode === "line") { draft.push(at); updateDraft(); }
  });
  map.on("dblclick", (e) => { if (mode === "line") { e.preventDefault(); finishLine(); } });

  document.querySelectorAll("[data-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));
  finishBtn && finishBtn.addEventListener("click", finishLine);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && mode !== "browse" && !dialog.open) setMode("browse"); });
})();
