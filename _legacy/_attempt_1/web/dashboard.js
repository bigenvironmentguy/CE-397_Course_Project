// Draws the dashboard from DATA (spliced in by src/build_dashboard.py).
// Every number shown is computed in Python; this file only maps values to colours, shapes and text.
(function () {
  "use strict";

  // ------------------------------------------------------------------ lookups
  const table = (t) => t.rows.map((r) => Object.fromEntries(t.cols.map((c, i) => [c, r[i]])));
  const buses = table(DATA.buses);
  const branches = table(DATA.branches);
  const generators = table(DATA.generators);
  const busIndex = new Map(buses.map((b, i) => [b.bus_num, i]));
  const subs = DATA.substations;
  const subIndex = new Map(subs.map((s, i) => [s.id, i]));
  const FUELS = ["gas", "coal", "nuclear", "hydro", "wind", "solar"];
  const SHAPES = {
    gas: '<circle cx="5" cy="5" r="4.4"/>',
    coal: '<rect x="0.8" y="0.8" width="8.4" height="8.4"/>',
    nuclear: '<polygon points="2.5,0.6 7.5,0.6 9.8,5 7.5,9.4 2.5,9.4 0.2,5"/>',
    hydro: '<polygon points="0.4,0.8 9.6,0.8 5,9.6"/>',
    wind: '<polygon points="5,0.4 9.6,9.2 0.4,9.2"/>',
    solar: '<polygon points="5,0.2 9.8,5 5,9.8 0.2,5"/>',
  };
  const FUEL_OFFSET = { gas: [7, -7], coal: [-7, -7], nuclear: [0, -10], hydro: [-7, 7], wind: [7, 7], solar: [0, 10] };

  let hour = 0;
  const state = { transmission: true, generators: false, constraints: true, outages: false, prices: false, live: false };

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const fmt = (v, d = 0) => Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const money = (v) => (v < 0 ? "−$" : "$") + fmt(Math.abs(v), 2);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // ------------------------------------------------------------------ colour scales
  function lerpColor(a, b, t) {
    const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
    const ch = (p, s) => (p >> s) & 255;
    const mix = (s) => Math.round(ch(pa, s) + (ch(pb, s) - ch(pa, s)) * t);
    return "#" + ((1 << 24) | (mix(16) << 16) | (mix(8) << 8) | mix(0)).toString(16).slice(1);
  }
  function divergingStops() {
    return ["--div-neg-3", "--div-neg-2", "--div-neg-1", "--div-mid", "--div-pos-1", "--div-pos-2", "--div-pos-3"].map(css);
  }
  function lmpColor(v, scale, stops) {
    const t = Math.max(-1, Math.min(1, (v - scale.mid) / scale.half)); // -1..1
    const x = (t + 1) * 3; // 0..6 across the 7 stops
    const i = Math.min(5, Math.floor(x));
    return lerpColor(stops[i], stops[i + 1], x - i);
  }
  function loadingColor(pct) {
    if (pct >= 90) return css("--load-3");
    if (pct >= 75) return css("--load-2");
    if (pct >= 50) return css("--load-1");
    return css("--line-base");
  }
  const lineWeight = (kv) => (kv >= 345 ? 2.6 : kv >= 200 ? 1.7 : 1.1);

  // ------------------------------------------------------------------ map
  const map = L.map("map", { preferCanvas: true, zoomControl: true }).setView([31.2, -99.3], 6);
  let tiles = null;
  function setTiles() {
    const dark = css("color-scheme") === "dark";
    if (tiles) map.removeLayer(tiles);
    const style = dark ? "Dark_Gray_Base" : "Light_Gray_Base";
    tiles = L.tileLayer(`https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_${style}/MapServer/tile/{z}/{y}/{x}`, {
      attribution: "Tiles &copy; Esri &mdash; Esri, HERE, Garmin, &copy; OpenStreetMap contributors",
      maxZoom: 16,
    }).addTo(map);
    tiles.bringToBack();
  }

  // Square marker for substations that contain a transformer (canvas renderer).
  const SquareMarker = L.CircleMarker.extend({
    _updatePath() {
      const r = this._renderer;
      if (!r._drawing || this._empty()) return;
      const p = this._point, s = Math.max(Math.round(this._radius), 1), ctx = r._ctx;
      ctx.beginPath();
      ctx.rect(p.x - s, p.y - s, 2 * s, 2 * s);
      r._fillStroke(ctx, this);
    },
  });

  const lineLayer = L.layerGroup();
  const constraintLayer = L.layerGroup();
  const nodeLayer = L.layerGroup();
  const genLayer = L.layerGroup();

  const corridorLines = DATA.corridors.map((c, i) => {
    const a = subs[subIndex.get(c.a)], b = subs[subIndex.get(c.b)];
    const line = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], { weight: lineWeight(c.kv), opacity: 0.9, interactive: true });
    line.bindTooltip(() => corridorTooltip(i), { sticky: true });
    line.on("click", (e) => openCorridor(i, e.latlng));
    lineLayer.addLayer(line);
    return line;
  });
  const corridorHighlights = DATA.corridors.map((c, i) => {
    const a = subs[subIndex.get(c.a)], b = subs[subIndex.get(c.b)];
    const line = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], { weight: lineWeight(c.kv) + 4, opacity: 0.95 });
    line.on("click", (e) => openCorridor(i, e.latlng));
    line.bindTooltip(() => corridorTooltip(i), { sticky: true });
    return line;
  });

  const nodeMarkers = subs.map((s, i) => {
    const opts = { radius: s.kv >= 345 ? 4 : 3, weight: 1, fillOpacity: 1 };
    const m = s.xfmr ? new SquareMarker([s.lat, s.lon], opts) : L.circleMarker([s.lat, s.lon], opts);
    m.bindTooltip(() => subTooltip(i));
    m.on("click", () => openSub(i));
    nodeLayer.addLayer(m);
    return m;
  });
  const subRings = subs.map((s) => L.circleMarker([s.lat, s.lon], { radius: 8, weight: 3, fill: false, interactive: false }));

  function genIcon(fuel, pmax) {
    const size = Math.round(Math.min(22, 8 + 10 * Math.sqrt(pmax / 1500)));
    const [dx, dy] = FUEL_OFFSET[fuel];
    return L.divIcon({
      className: "gen-icon",
      html: `<svg viewBox="0 0 10 10" width="${size}" height="${size}" style="fill:var(--fuel-${fuel});stroke:var(--surface);stroke-width:0.8">${SHAPES[fuel]}</svg>`,
      iconSize: [size, size],
      iconAnchor: [size / 2 - dx, size / 2 - dy],
    });
  }
  const genMarkers = DATA.gen_groups.map((g, i) => {
    const s = subs[subIndex.get(g.sub)];
    const m = L.marker([s.lat, s.lon], { icon: genIcon(g.fuel, g.p_max), keyboard: false });
    m.bindTooltip(() => `${esc(s.name)} · ${g.fuel} · ${fmt(DATA.hours[hour].group_p[i], 0)} / ${fmt(g.p_max, 0)} MW`);
    m.on("click", () => openSub(subIndex.get(g.sub)));
    genLayer.addLayer(m);
    return m;
  });

  // ------------------------------------------------------------------ popups & tooltips
  const H = () => DATA.hours[hour];
  function statusTag(st) {
    if (st === 2) return '<span class="status violated">Violated</span>';
    if (st === 1) return '<span class="status binding">Binding</span>';
    return "";
  }
  function branchRows(ids) {
    const h = H();
    return ids.map((id) => {
      const b = branches[id];
      return `<tr><td>${esc(b.label)}<br><span style="color:var(--muted)">${b.type} · ${esc(b.name)}</span></td>
        <td class="num">${fmt(h.branch_flow[id], 1)}</td><td class="num">${fmt(b.rate_mw, 0)}</td>
        <td class="num">${fmt(h.branch_loading[id], 0)}%</td><td class="num">${h.branch_mu[id] > 0.001 ? money(h.branch_mu[id]) : "–"}</td>
        <td>${statusTag(h.branch_state[id])}</td></tr>`;
    }).join("");
  }
  const branchHead = '<table><tr><th>Branch</th><th class="num">Flow MW</th><th class="num">Rating</th><th class="num">Load</th><th class="num">μ $/MWh</th><th></th></tr>';

  function corridorTooltip(i) {
    const c = DATA.corridors[i], h = H(), v = h.corridors[i];
    const a = subs[subIndex.get(c.a)].name, b = subs[subIndex.get(c.b)].name;
    return `${esc(a)} – ${esc(b)} · ${fmt(c.kv)} kV · ${c.branches.length} ckt · ${fmt(v[1], 0)}% loaded`;
  }
  function openCorridor(i, latlng) {
    const c = DATA.corridors[i], v = H().corridors[i];
    const a = subs[subIndex.get(c.a)].name, b = subs[subIndex.get(c.b)].name;
    const dir = v[0] >= 0 ? `${esc(a)} → ${esc(b)}` : `${esc(b)} → ${esc(a)}`;
    L.popup({ maxWidth: 460 }).setLatLng(latlng).setContent(
      `<h3>${esc(a)} – ${esc(b)}</h3><div class="sub">${fmt(c.kv)} kV corridor · ${c.branches.length} circuit(s) · net ${fmt(Math.abs(v[0]), 1)} MW ${dir}</div>` +
      branchHead + branchRows(c.branches) + "</table>").openOn(map);
  }
  function subTooltip(i) {
    const s = subs[i];
    return `${esc(s.name)} · ${fmt(s.kv)} kV · LMP ${money(H().sub_lmp[i])}`;
  }
  function openSub(i) {
    const s = subs[i], h = H();
    const busRows = s.buses.map((n) => {
      const k = busIndex.get(n), b = buses[k];
      return `<tr><td>${b.bus_num}</td><td>${esc(b.name)}</td><td class="num">${fmt(b.kv, 1)}</td><td class="num">${money(h.bus_lmp[k])}</td><td class="num">${fmt(h.bus_load[k], 1)}</td></tr>`;
    }).join("");
    const gens = generators.filter((g) => s.buses.includes(g.bus_num));
    const genRows = gens.map((g) => `<tr><td>${g.gen_id}</td><td>${g.fuel}</td><td class="num">${fmt(h.gen_p[g.gen_id], 1)}</td><td class="num">${fmt(g.p_max_mw, 1)}</td></tr>`).join("");
    const b0 = buses[busIndex.get(s.buses[0])];
    L.popup({ maxWidth: 460 }).setLatLng([s.lat, s.lon]).setContent(
      `<h3>${esc(s.name)}</h3><div class="sub">Substation ${s.id} · ${esc(b0.area)} area · ${esc(b0.zone)} zone</div>` +
      `<table><tr><th>Bus</th><th>Name</th><th class="num">kV</th><th class="num">LMP</th><th class="num">Load MW</th></tr>${busRows}</table>` +
      (s.internal.length ? `<br>${branchHead}${branchRows(s.internal)}</table>` : "") +
      (gens.length ? `<br><table><tr><th>Gen</th><th>Fuel</th><th class="num">Output MW</th><th class="num">Max MW</th></tr>${genRows}</table>` : "")
    ).openOn(map);
  }

  // ------------------------------------------------------------------ render
  function render() {
    const h = H();
    const stops = divergingStops();
    const node = css("--node"), surface = css("--surface");
    const base = css("--line-base"), binding = css("--binding"), violated = css("--violated");

    // layer visibility
    const show = (layer, on) => (on ? layer.addTo(map) : map.removeLayer(layer));
    show(lineLayer, state.transmission);
    show(nodeLayer, state.transmission || state.prices);
    show(genLayer, state.generators);
    show(constraintLayer, state.constraints);

    corridorLines.forEach((line, i) => {
      line.setStyle({ color: state.live ? loadingColor(h.corridors[i][1]) : base });
    });
    nodeMarkers.forEach((m, i) => {
      m.setStyle({
        fillColor: state.prices ? lmpColor(h.sub_lmp[i], h.lmp_scale, stops) : node,
        color: state.prices ? node : surface,
        weight: state.prices ? 0.6 : 1,
      });
    });
    constraintLayer.clearLayers();
    DATA.corridors.forEach((c, i) => {
      const st = h.corridors[i][2];
      if (st > 0) constraintLayer.addLayer(corridorHighlights[i].setStyle({ color: st === 2 ? violated : binding }));
    });
    subs.forEach((s, i) => {
      const st = h.sub_state[i];
      if (st > 0) constraintLayer.addLayer(subRings[i].setStyle({ color: st === 2 ? violated : binding }));
    });
    if (state.transmission || state.prices) nodeLayer.eachLayer((m) => m.bringToFront());

    genMarkers.forEach((m, i) => m.setOpacity(h.group_p[i] > 0.05 ? 1 : 0.35));

    renderTiles(h);
    renderLegend(h);
    renderConstraints(h);
    renderFlowgates(h);
  }

  function renderTiles(h) {
    const s = h.summary;
    const tile = (k, v, sub = "") => `<div class="tile"><div class="k">${k}</div><div class="v">${v}</div><div class="s">${sub}</div></div>`;
    document.getElementById("tiles").innerHTML =
      tile("Load", `${fmt(s.load_mw / 1000, 1)} GW`, h.timestamp) +
      tile("Avg LMP", money(s.lmp_avg), "load-weighted, $/MWh") +
      tile("LMP range", `${money(s.lmp_min)}`, `to ${money(s.lmp_max)}`) +
      tile("Constraints", `${s.n_binding}`, s.n_violated ? `${s.n_violated} violated` : "binding, none violated") +
      tile("Wind output", `${fmt(s.wind_mw / 1000, 1)} GW`, `solar ${fmt(s.solar_mw, 0)} MW · ${fmt(s.curtailed_mw, 0)} MW curtailed`) +
      tile("Production cost", `$${fmt(s.cost / 1e6, 2)}M`, "this hour");
  }

  function renderLegend(h) {
    const stops = divergingStops();
    const sc = h.lmp_scale;
    const parts = [];
    if (state.prices) {
      parts.push(`<div class="legend-block"><div class="legend-title">Nodal price, $/MWh (substation average)</div>
        <div class="ramp" style="background:linear-gradient(90deg,${stops.join(",")})"></div>
        <div class="ramp-labels"><span>≤ ${money(sc.mid - sc.half)}</span><span>${money(sc.mid)}</span><span>≥ ${money(sc.mid + sc.half)}</span></div></div>`);
    }
    const nodeSvg = (shape) => `<svg viewBox="0 0 10 10" style="fill:var(--node)">${shape}</svg>`;
    parts.push(`<div class="legend-block"><div class="legend-title">Nodes</div><div class="swatches">
      <span class="swatch">${nodeSvg('<circle cx="5" cy="5" r="4"/>')}Substation</span>
      <span class="swatch">${nodeSvg('<rect x="1" y="1" width="8" height="8"/>')}Has transformer</span></div></div>`);
    if (state.live) {
      parts.push(`<div class="legend-block"><div class="legend-title">Line loading (highest circuit)</div><div class="swatches">
        <span class="swatch"><i style="background:var(--line-base)"></i>&lt; 50%</span>
        <span class="swatch"><i style="background:var(--load-1)"></i>50–75%</span>
        <span class="swatch"><i style="background:var(--load-2)"></i>75–90%</span>
        <span class="swatch"><i style="background:var(--load-3)"></i>≥ 90%</span></div></div>`);
    }
    if (state.constraints) {
      parts.push(`<div class="legend-block"><div class="legend-title">Constraints</div><div class="swatches">
        <span class="swatch"><i style="background:var(--binding);height:6px"></i>Binding</span>
        <span class="swatch"><i style="background:var(--violated);height:6px"></i>Violated</span>
        <span class="swatch"><svg viewBox="0 0 10 10" style="fill:none;stroke:var(--binding);stroke-width:2"><circle cx="5" cy="5" r="3.8"/></svg>Transformer binding</span></div></div>`);
    }
    if (state.generators) {
      parts.push(`<div class="legend-block"><div class="legend-title">Generators (size = capacity, faded = off)</div><div class="swatches">` +
        FUELS.map((f) => `<span class="swatch"><svg viewBox="0 0 10 10" style="fill:var(--fuel-${f})">${SHAPES[f]}</svg>${f}</span>`).join("") +
        `</div></div>`);
    }
    document.getElementById("legend").innerHTML = parts.join("");
  }

  function renderConstraints(h) {
    const el = document.getElementById("tab-constraints");
    if (!h.constraints.length) {
      el.innerHTML = '<p class="hint">No binding constraints this hour: every node has the same price.</p>';
      return;
    }
    const rows = h.constraints.map((c, k) => {
      const b = branches[c.branch_id];
      return `<tr class="clickable" data-k="${k}"><td>${esc(b.label)}<br><span style="color:var(--muted)">${b.type} · ${esc(b.name)}</span></td>
        <td class="num">${fmt(Math.abs(c.flow_mw), 0)} / ${fmt(c.rate_mw, 0)}</td><td class="num">${money(c.mu)}</td>
        <td>${statusTag(c.violation_mw > 0 ? 2 : 1)}</td></tr>`;
    }).join("");
    el.innerHTML = `<p class="hint">Shadow price μ = system cost saved per extra MW of rating. Click a row to find it on the map.</p>
      <table><tr><th>Branch</th><th class="num">Flow / rating MW</th><th class="num">μ $/MWh</th><th></th></tr>${rows}</table>`;
    el.querySelectorAll("tr.clickable").forEach((tr) => tr.addEventListener("click", () => {
      const id = h.constraints[+tr.dataset.k].branch_id;
      const corr = branches[id].corridor;
      if (corr >= 0) {
        const ll = corridorLines[corr].getCenter();
        map.flyTo(ll, Math.max(map.getZoom(), 9), { duration: 0.6 });
        map.once("moveend", () => openCorridor(corr, ll));
      } else {
        const s = subs.findIndex((x) => x.internal.includes(id));
        map.flyTo([subs[s].lat, subs[s].lon], Math.max(map.getZoom(), 9), { duration: 0.6 });
        map.once("moveend", () => openSub(s));
      }
    }));
  }

  function renderFlowgates(h) {
    const rows = DATA.interfaces.map((f, i) => {
      const [flow, pct] = h.interfaces[i];
      return `<tr><td>${esc(f.name)}<div class="meter"><span style="width:${Math.min(100, pct)}%"></span></div></td>
        <td class="num">${fmt(flow, 0)}</td><td class="num">${fmt(f.limit_mw, 0)}</td><td class="num">${fmt(pct, 0)}%</td></tr>`;
    }).join("");
    document.getElementById("tab-flowgates").innerHTML =
      `<p class="hint">TAMU's 16 area-to-area interfaces. Flow = sum of all tie lines between the two areas (positive = first area → second). Shown only, not enforced in the OPF.</p>
      <table><tr><th>Interface</th><th class="num">Flow MW</th><th class="num">Limit</th><th class="num">Use</th></tr>${rows}</table>`;
  }

  // ------------------------------------------------------------------ controls
  function buildControls() {
    document.getElementById("title").textContent = DATA.meta.title;
    document.getElementById("subtitle").textContent =
      `Our DC-OPF on TAMU ACTIVSg2000 · 2016 hourly data · built ${DATA.meta.generated}`;
    document.getElementById("tab-assumptions").innerHTML =
      `<ul class="assumptions">${DATA.meta.assumptions.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>`;

    const sel = document.getElementById("hour-select");
    sel.innerHTML = DATA.hours.map((h, i) => `<option value="${i}">${esc(h.label)} — ${h.timestamp}</option>`).join("");
    sel.addEventListener("change", () => { hour = +sel.value; map.closePopup(); render(); });
    const step = (d) => { hour = (hour + d + DATA.hours.length) % DATA.hours.length; sel.value = hour; map.closePopup(); render(); };
    document.getElementById("prev-hour").addEventListener("click", () => step(-1));
    document.getElementById("next-hour").addEventListener("click", () => step(1));

    const toggles = [
      ["transmission", "Transmission system"],
      ["generators", "Generators"],
      ["constraints", "Constraints"],
      ["outages", "Outages", "none modeled yet"],
      ["prices", "Nodal prices"],
      ["live", "Live power (line loading)"],
    ];
    document.getElementById("toggles").innerHTML = toggles.map(([k, label, note]) =>
      `<label class="${note ? "disabled" : ""}"><input type="checkbox" data-k="${k}" ${state[k] ? "checked" : ""} ${note ? "disabled" : ""}>
        ${label}${note ? ` <span class="note">(${note})</span>` : ""}</label>`).join("");
    document.querySelectorAll("#toggles input").forEach((cb) =>
      cb.addEventListener("change", () => { state[cb.dataset.k] = cb.checked; render(); }));

    document.querySelectorAll(".tabs button").forEach((btn) => btn.addEventListener("click", () => {
      document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === btn));
      document.querySelectorAll(".tab-body").forEach((p) => { p.hidden = p.id !== `tab-${btn.dataset.tab}`; });
    }));

    document.getElementById("theme-toggle").addEventListener("click", () => {
      const dark = css("color-scheme") === "dark";
      document.documentElement.dataset.theme = dark ? "light" : "dark";
      setTiles();
      render();
    });
  }

  buildControls();
  setTiles();
  render();
})();
