"use strict";
// The atlas: every canon and register placed on the map, sorted into genres and set against the waves of their
// industries. Reads canon/atlas/atlas.json (maestro-explore --atlas) and its shards; routes are "#atlas/...".
// The explorer's own views (#overview, #browse, #films, ...) keep working beside it as lenses.
// Uses the explorer page's helpers: esc, plural, S, selectMaestro, discHtml, lsGet, lsSet.
const ATLAS = (() => {
  const A = { d: null, ok: null, shards: {}, geo: null, by: lsGet("atlasBy") || "films", ind: "both", wave: null, filmsFor: null };
  const DEC = d => +String(d).slice(0, 4);
  const sum = o => Object.values(o || {}).reduce((a, b) => a + (+b || 0), 0);
  const fmt = n => (+n || 0).toLocaleString("en-IN");
  const decs = (from, to) => { const out = []; for (let y = from; y <= to; y += 10) out.push(y + "s"); return out; };
  const route = () => (location.hash || "").slice(1);

  // ---------------------------------------------------------------- data
  async function boot() {
    try {
      const r = await fetch("canon/atlas/atlas.json");
      if (!r.ok) throw new Error(r.status);
      A.d = await r.json(); A.ok = true;
    } catch { A.ok = false; }
    return A.ok;
  }
  async function shard(file) {
    if (!A.shards[file]) A.shards[file] = fetch(file).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
    return A.shards[file];
  }
  async function geo() {
    if (!A.geo) A.geo = fetch("geo/world-india-view.topo.json").then(r => r.ok ? r.json() : null).catch(() => null);
    return A.geo;
  }
  const L = () => A.d.lexicon;
  const placeName = id => (L().places[id] || {}).name || id;
  const genreName = id => (L().genres[id] || {}).name || id;
  const canonName = slug => (A.d.canons[slug] || {}).name || slug;
  const regName = slug => ((A.d.registers[slug] || {}).name || slug) + " film";
  function kids(table, id) { return Object.keys(table).filter(k => table[k].parent === id); }
  function subtree(table, id) { const out = [id]; for (let i = 0; i < out.length; i++) out.push(...kids(table, out[i])); return out; }
  function chain(table, id) { const out = []; let k = id; while (k && table[k] && out.length < 12) { out.unshift(k); k = table[k].parent; } return out; }
  // A place's entry summed over the places inside it (a film is tagged with the most exact place known).
  function placeEntry(id) {
    const out = { films: {}, film_songs: {}, songs: {} };
    for (const k of subtree(L().places, id)) {
      const e = A.d.entries.place[k]; if (!e) continue;
      for (const [reg, by] of Object.entries(e.films || {})) for (const [d, n] of Object.entries(by)) { out.films[reg] ??= {}; out.films[reg][d] = (out.films[reg][d] || 0) + n; }
      for (const [reg, n] of Object.entries(e.film_songs || {})) out.film_songs[reg] = (out.film_songs[reg] || 0) + n;
      for (const [c, by] of Object.entries(e.songs || {})) for (const [d, n] of Object.entries(by)) { out.songs[c] ??= {}; out.songs[c][d] = (out.songs[c][d] || 0) + n; }
    }
    return out;
  }
  const entry = (kind, id) => kind === "place" ? placeEntry(id) : (A.d.entries[kind][id] || { films: {}, film_songs: {}, songs: {} });
  const filmsTotal = e => Object.values(e.films || {}).reduce((a, by) => a + sum(by), 0);
  const songsTotal = e => Object.values(e.songs || {}).reduce((a, by) => a + sum(by), 0);
  const obsFor = view => A.d.observations.filter(o => o.view === view);

  // ---------------------------------------------------------------- shell
  function owns(h) { return h === "" ? !!A.ok : /^(atlas(\/|$))/.test(h) || (A.ok && /^[a-z0-9-]+\/[a-z]+$/.test(h) && !!A.d.canons[h.split("/")[0]]); }
  function header(active) {
    const tab = (id, label, href) => `<a href="${href}" ${active === id ? 'aria-current="page"' : ""}>${label}</a>`;
    return `<header class="at-top"><div class="at-bar">
      <a class="at-brand" href="#atlas"><span class="disc" style="--h:38" aria-hidden="true"></span><span>MAESTRO ATLAS</span></a>
      <nav class="at-tabs" aria-label="Ways in">${tab("places", "Places", "#atlas/places")}${tab("genres", "Genres", "#atlas/genres")}${tab("waves", "Waves", "#atlas/waves")}${tab("more", "More", "#atlas/more")}${tab("maestros", "Maestros", "#home")}</nav>
      <div class="at-search"><label class="sr" for="at-q">Search the atlas</label>
        <input id="at-q" type="search" autocomplete="off" placeholder="A place, genre, wave or maestro" aria-controls="at-qres">
        <div id="at-qres" class="at-qres" role="listbox" hidden></div></div>
    </div></header>`;
  }
  function footer() {
    return `<footer class="at-foot"><span>Sources: HFGK, Wikidata, Wikipedia, MusicBrainz and the pages each canon cites. Lyrics stay private; nothing is hosted or copied.</span>
      <a href="credits.html">Image credits</a><a href="#home">All maestros</a></footer>`;
  }
  function render() {
    const h = route();
    if (A.ok === false) { document.getElementById("main").innerHTML = `<div class="empty">The atlas is not built yet.</div>`; return; }
    if (!A.d) { boot().then(render); return; }
    const m = h.match(/^([a-z0-9-]+)\/([a-z]+)$/);
    if (m && !h.startsWith("atlas")) { openMaestro(m[1], m[2]); return; }
    const p = h.split("/").slice(1);
    document.querySelector("header.top").hidden = true;
    document.getElementById("backdrop").classList.remove("on");
    const main = document.getElementById("main");
    main.classList.add("at-main");
    let body, active = "";
    if (p[0] === "places") { body = placesPage(); active = "places"; }
    else if (p[0] === "place" && L().places[p[1]]) { body = placePage(p[1]); active = "places"; }
    else if (p[0] === "genres") { body = genresPage(); active = "genres"; }
    else if (p[0] === "genre" && L().genres[p[1]]) { body = genrePage(p[1]); active = "genres"; }
    else if (p[0] === "waves") { body = wavesPage(); active = "waves"; }
    else if (p[0] === "wave" && L().waves[p[1]]) { body = wavePage(p[1]); active = "waves"; }
    else if (p[0] === "more") { body = morePage(); active = "more"; }
    else if (p[0] === "decade" && /^\d{4}s$/.test(p[1] || "")) { body = decadePage(p[1]); active = "more"; }
    else if (p[0] === "maestro" && p[1]) { openMaestro(p[1], "overview"); return; }
    else body = homePage();
    main.innerHTML = header(active) + body + footer();
    wire(main);
    if (A.last !== h) { A.last = h; scrollTo(0, 0); }
  }
  function leave() {
    document.querySelector("header.top").hidden = false;
    document.getElementById("main").classList.remove("at-main");
  }
  function openMaestro(slug, view) {
    if (!S.index.some(m => m.slug === slug)) { location.hash = "#home"; return; }
    location.hash = "#" + view;
    selectMaestro(slug);
  }

  // ---------------------------------------------------------------- pieces
  const crumbs = (table, id, base) => `<nav class="at-crumbs mono" aria-label="Breadcrumb">${chain(table, id).map((k, i, a) =>
    i === a.length - 1 ? `<span aria-current="page">${esc(table[k].name)}</span>` : `<a href="#atlas/${base}/${k}">${esc(table[k].name)}</a>`).join("<span aria-hidden=\"true\">/</span>")}</nav>`;
  function bars(rows, { href, max, cls = "" } = {}) {
    const top = max || Math.max(1, ...rows.map(r => r[1]));
    return `<ul class="at-bars ${cls}">${rows.map(([label, n, key]) => {
      const inner = `<span class="l">${esc(label)}</span><span class="b"><i style="width:${(100 * n / top).toFixed(1)}%"></i></span><span class="n mono">${fmt(n)}</span>`;
      return `<li>${href && key ? `<a href="${href(key)}">${inner}</a>` : `<span class="r">${inner}</span>`}</li>`;
    }).join("")}</ul>`;
  }
  function decadeChart(byReg, label) {
    const ds = new Set(); for (const by of Object.values(byReg)) for (const d of Object.keys(by)) if (/^\d{4}s$/.test(d)) ds.add(d);
    const list = [...ds].sort();
    if (!list.length) return `<p class="muted">No dated films.</p>`;
    const all = decs(DEC(list[0]), DEC(list[list.length - 1]));
    const regs = Object.keys(byReg);
    const tot = d => regs.reduce((a, r) => a + (byReg[r][d] || 0), 0);
    const top = Math.max(1, ...all.map(tot));
    const undated = regs.reduce((a, r) => a + (byReg[r].undated || 0), 0);
    return `<div class="at-chart" role="img" aria-label="${esc(label)}: ${all.map(d => `${fmt(tot(d))} in the ${d}`).join(", ")}">
      ${all.map(d => `<div class="col"><span class="n mono">${tot(d) ? fmt(tot(d)) : ""}</span>${regs.map((r, i) =>
        `<i class="s${i}" style="height:${(150 * (byReg[r][d] || 0) / top).toFixed(1)}px" title="${esc(regName(r))}, ${d}: ${fmt(byReg[r][d] || 0)}"></i>`).join("")}<a class="d mono" href="#atlas/decade/${d}">${d.slice(2)}</a></div>`).join("")}
    </div>${regs.length > 1 ? `<p class="at-legend">${regs.map((r, i) => `<span><i class="s${i}"></i>${esc(regName(r))}</span>`).join("")}</p>` : ""}
    ${undated ? `<p class="muted small">${fmt(undated)} undated.</p>` : ""}`;
  }
  function canonTable(songs, { limit = 12 } = {}) {
    const rows = Object.entries(songs).map(([c, by]) => [c, by, sum(by)]).sort((a, b) => b[2] - a[2]).slice(0, limit);
    if (!rows.length) return `<p class="muted">No canon songs here yet.</p>`;
    const ds = new Set(); for (const [, by] of rows) for (const d of Object.keys(by)) if (/^\d{4}s$/.test(d)) ds.add(d);
    const list = [...ds].sort(), cols = list.length ? decs(DEC(list[0]), DEC(list[list.length - 1])) : [];
    const shade = n => n >= 300 ? 5 : n >= 100 ? 4 : n >= 30 ? 3 : n >= 10 ? 2 : n > 0 ? 1 : 0;
    const anyUndated = rows.some(r => r[1].undated);
    return `<div class="at-tablebox"><table class="at-table"><thead><tr><th scope="col">Canon</th>${cols.map(d => `<th scope="col" class="mono">${d}</th>`).join("")}${anyUndated ? `<th scope="col">No year</th>` : ""}<th scope="col">All</th></tr></thead><tbody>
      ${rows.map(([c, by, t]) => `<tr><th scope="row"><a href="#atlas/maestro/${esc(c)}">${esc(canonName(c))}</a></th>${cols.map(d => `<td class="mono h${shade(by[d] || 0)}">${by[d] ? fmt(by[d]) : ""}</td>`).join("")}${anyUndated ? `<td class="mono">${by.undated ? fmt(by.undated) : ""}</td>` : ""}<td class="mono"><b>${fmt(t)}</b></td></tr>`).join("")}
    </tbody></table></div>`;
  }
  function obsCards(list, max = 6) {
    if (!list.length) return "";
    const label = { share_rank: "Share and rank", rise_fade: "Rise and fade", cross_industry: "Across industries", first_last: "Firsts and lasts",
      outlier: "Stands out", raga_decade: "Ragas by decade", word_wave: "Word wave", gems: "Gems", one_hit: "One-hit wonders", copied_tunes: "Borrowed tunes" };
    return `<div class="at-grid3">${list.slice(0, max).map(o => `<a class="at-card at-obs" href="${esc(o.view)}"><span class="k mono">${esc(label[o.template] || o.template)}</span><p>${esc(o.text)}</p></a>`).join("")}</div>`;
  }
  function disc(name, slug, src) {
    src = src && /^https:\/\/upload\.wikimedia\.org\//.test(src) ? src : "";
    return `<span class="disc${src ? " photo" : ""}" style="--h:${hueOf(slug)}" aria-hidden="true"><b>${esc(initials(name))}</b>${src ? `<img src="${esc(src)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.classList.remove('photo');this.remove()">` : ""}</span>`;
  }
  const section = (title, inner, id = "") => inner ? `<section class="at-sec"${id ? ` aria-labelledby="${id}"` : ""}><h2${id ? ` id="${id}"` : ""}>${esc(title)}</h2>${inner}</section>` : "";
  function chips(list) { return list.length ? `<div class="at-chips">${list.map(([href, label]) => `<a href="${href}">${esc(label)}</a>`).join("")}</div>` : ""; }
  function filmsBlock(kind, id) {
    return `<section class="at-sec" aria-labelledby="films-h"><h2 id="films-h">Films</h2><div id="at-films" data-kind="${kind}" data-id="${esc(id)}">
      <button type="button" class="at-btn" data-load-films>List the films</button></div></section>`;
  }

  // ---------------------------------------------------------------- map
  // The map shows the band the atlas covers (the Americas to South and East Asia), equirectangular.
  const LON0 = -135, LON1 = 150, LAT0 = 66, LAT1 = -42, W = 1000, H = Math.round(W * (LAT0 - LAT1) / (LON1 - LON0));
  const px = (lon, lat) => [((+lon - LON0) / (LON1 - LON0) * W), ((LAT0 - +lat) / (LAT0 - LAT1) * H)];
  function topoPaths(topo) {
    const [sx, sy] = topo.transform.scale, [tx, ty] = topo.transform.translate;
    const arcs = topo.arcs.map(a => { let x = 0, y = 0; return a.map(([dx, dy]) => { x += dx; y += dy; return px(x * sx + tx, y * sy + ty); }); });
    const ring = ids => { const pts = []; for (const i of ids) { const a = i < 0 ? arcs[~i].slice().reverse() : arcs[i]; pts.push(...(pts.length ? a.slice(1) : a)); }
      return "M" + pts.map(([x, y]) => x.toFixed(1) + " " + y.toFixed(1)).join("L") + "Z"; };
    const obj = Object.values(topo.objects)[0];
    return obj.geometries.filter(g => g.properties.ADM0_A3 !== "ATA" && g.arcs).map(g => ({
      iso: g.properties.ADM0_A3, name: g.properties.NAME,
      d: (g.type === "Polygon" ? [g.arcs] : g.arcs).map(poly => poly.map(ring).join("")).join("") }));
  }
  function pins() {
    const P = L().places, isCity = k => P[k].kind === "city";
    const roots = Object.keys(P).filter(k => isCity(k) && !(P[P[k].parent] && isCity(P[k].parent)));
    const val = k => { const e = placeEntry(k); return A.by === "films" ? filmsTotal(e) : songsTotal(e); };
    const list = roots.map(k => ({ id: k, v: val(k), lat: +P[k].lat, lon: +P[k].lon, with: [] })).filter(p => p.v > 0).sort((a, b) => b.v - a.v);
    const out = [];
    for (const p of list) {
      const near = out.find(q => Math.hypot(q.lat - p.lat, q.lon - p.lon) < 1.3);
      if (near) { near.v += p.v; near.with.push(p.id); } else out.push(p);
    }
    return out;
  }
  async function drawMap() {
    const box = document.getElementById("at-map"); if (!box) return;
    const topo = await geo();
    const have = new Set(Object.keys(L().places).filter(k => L().places[k].kind === "country" && (filmsTotal(placeEntry(k)) || songsTotal(placeEntry(k)))));
    const countries = topo ? topoPaths(topo) : [];
    const ps = pins(), top = Math.max(1, ...ps.map(p => p.v));
    const r = v => (3 + 22 * Math.sqrt(v / top)).toFixed(1);
    const unit = A.by === "films" ? "films" : "canon songs";
    const placed = [], label = p => {
      const [x, y] = px(p.lon, p.lat), rr = +r(p.v), t = placeName(p.id) + (p.with.length ? " +" + p.with.length : "");
      const b = [x + rr + 2, y - 9, x + rr + 8 + t.length * 7.2, y + 7];
      if (placed.length >= 6 || placed.some(q => b[0] < q[2] && q[0] < b[2] && b[1] < q[3] && q[1] < b[3])) return "";
      placed.push(b); return t;
    };
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-labelledby="at-map-t"><title id="at-map-t">World map, India's official view: ${ps.map(p => `${placeName(p.id)} ${fmt(p.v)} ${unit}`).join(", ")}</title>
      ${countries.map(c => { const id = c.iso.toLowerCase(); return have.has(id)
        ? `<a href="#atlas/place/${id}" aria-label="${esc(placeName(id))}"><path class="c on" d="${c.d}"><title>${esc(placeName(id))}</title></path></a>`
        : `<path class="c" d="${c.d}"></path>`; }).join("")}
      ${ps.map(p => { const [x, y] = px(p.lon, p.lat), rr = r(p.v), names = [p.id, ...p.with].map(placeName);
        return `<a href="#atlas/place/${p.id}" class="pin" aria-label="${esc(names.join(", "))}: ${fmt(p.v)} ${unit}"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rr}"></circle>
<title>${esc(names.join(", "))}: ${fmt(p.v)} ${unit}</title>${(t => t ? `<text x="${(x + +rr + 4).toFixed(1)}" y="${(y + 4).toFixed(1)}">${esc(t)}</text>` : "")(label(p))}</a>`; }).join("")}
    </svg>${topo ? "" : `<p class="muted">The map shapes did not load.</p>`}`;
  }

  // ---------------------------------------------------------------- home
  function homePage() {
    const regs = Object.entries(A.d.registers);
    const canons = Object.entries(A.d.canons).filter(([s]) => S.index.some(m => m.slug === s)).sort((a, b) => sum(b[1].songs) - sum(a[1].songs));
    const pick = [], seen = new Set();
    for (const t of ["share_rank", "raga_decade", "rise_fade", "cross_industry", "outlier", "word_wave"]) {
      const o = A.d.observations.find(x => x.template === t && !seen.has(t)); if (o) { pick.push(o); seen.add(t); }
    }
    const eras = Object.entries(L().waves).filter(([, w]) => w.industry === "bollywood" && w.kind === "era").sort((a, b) => a[1].start - b[1].start);
    const y0 = eras.length ? eras[0][1].start : 1913, y1 = new Date().getFullYear();
    const toggle = (k, label) => `<button type="button" data-by="${k}" aria-pressed="${A.by === k}">${label}</button>`;
    return `<section class="at-hero"><div class="at-wrap at-herogrid">
      <div class="at-mapcol"><h1>Where the songs came from</h1>
        <p class="lede">Every film song of two cinemas, placed on the map, sorted into genres and set against the waves of their industries. Pick a place to begin.</p>
        <div class="at-toggle" role="group" aria-label="Size the pins by"><span class="mono">SIZE BY</span>${toggle("films", "Films")}${toggle("songs", "Canon songs")}</div>
        <div id="at-map" class="at-map"><p class="muted">Drawing the map…</p></div></div>
      <div class="at-regs"><span class="mono k">REGISTERS</span>
        ${regs.map(([slug, r]) => `<a class="at-reg" href="#films" data-reg="${esc(slug)}"><b>${esc(regName(slug))}</b><span class="mono big">${fmt(sum(r.films))} films</span><span>${fmt(sum(r.songs))} songs · ${fmt(r.watch || 0)} free films to watch</span></a>`).join("")}
        <div class="at-reg muted">Pakistani and Malayalam cinema: canons only for now, no register yet.</div></div>
    </div></section>
    <div class="at-wrap at-body">
      <section class="at-grid4" aria-label="Ways in">
        <a class="at-card at-way" href="#atlas/places"><span class="k mono">PLACES</span><b>${esc(pins().slice(0, 3).map(p => placeName(p.id)).join(", "))}</b><span>Country, then city where the register knows it.</span></a>
        <a class="at-card at-way" href="#atlas/genres"><span class="k mono">GENRES</span><b>Ghazal, qawwali, dance numbers</b><span>Music genres, film genres and themes, as a tree.</span></a>
        <a class="at-card at-way" href="#atlas/waves"><span class="k mono">WAVES</span><b>Silent era to streaming</b><span>Sourced eras and movements on one timeline.</span></a>
        <a class="at-card at-way" href="#atlas/more"><span class="k mono">MORE</span><b>Decades and more</b><span>Other ways to slice the atlas.</span></a>
      </section>
      <section class="at-sec" aria-labelledby="at-canons"><div class="at-head"><h2 id="at-canons">Maestros</h2><span class="muted">${canons.length} canons, ${fmt(canons.reduce((a, [, c]) => a + sum(c.songs), 0))} songs placed</span></div>
        <div class="at-crate">${canons.map(([slug, c]) => `<a href="#atlas/maestro/${esc(slug)}">${disc(c.name, slug, c.portrait)}<b>${esc(c.name)}</b><span class="mono">${fmt(sum(c.songs))} songs</span></a>`).join("")}</div></section>
      <section class="at-grid2" aria-label="Shelves">${A.d.shelves.map(s => `<a class="at-card at-shelf" href="#home"><span class="discs"><span class="disc" style="--h:38"></span><span class="disc" style="--h:250"></span></span><span><b>${esc(s.name)}</b><span>${fmt(s.members)} ${s.id === "one-hit-wonders" ? "singers remembered for one song" : "maestros the charts passed by"}</span></span></a>`).join("")}</section>
      ${section("Noticed in the data", obsCards(pick, 3), "at-obs")}
      <section class="at-sec" aria-labelledby="at-eras"><div class="at-head"><h2 id="at-eras">Bollywood eras</h2><a href="#atlas/waves">All waves</a></div>
        <div class="at-strip">${eras.map(([id, w], i) => `<a href="#atlas/wave/${id}" class="e${i}" style="flex:${(w.end || y1) - w.start + 1}" title="${esc(w.name)}, ${w.start}${w.end ? "–" + w.end : " on"}">${esc(w.name)}</a>`).join("")}</div>
        <div class="at-axis mono"><span>${y0}</span><span>${y1}</span></div></section>
    </div>`;
  }

  // ---------------------------------------------------------------- places
  function placesPage() {
    const P = L().places;
    const node = (id, depth) => {
      const e = placeEntry(id), f = filmsTotal(e), s = songsTotal(e);
      if (!f && !s && P[id].kind !== "world" && P[id].kind !== "region") return "";
      const ks = kids(P, id).map(k => node(k, depth + 1)).filter(Boolean).join("");
      return `<li><a href="#atlas/place/${id}" class="at-node"><span>${esc(P[id].name)}</span><span class="mono muted">${f ? fmt(f) + " films" : ""}${f && s ? " · " : ""}${s ? fmt(s) + " songs" : ""}</span></a>${ks ? `<ul>${ks}</ul>` : ""}</li>`;
    };
    return `<div class="at-wrap at-body"><h1 class="at-h1">Places</h1>
      <p class="lede">Each film sits in the most exact place its sources give: a city where the register knows it, else the country. A place counts the places inside it. Canon songs outside film take the maestro's home.</p>
      <div class="at-split"><ul class="at-tree">${kids(P, "world").map(k => node(k, 0)).join("")}</ul>
      <div class="at-map small" id="at-map"></div></div></div>`;
  }
  function placePage(id) {
    const P = L().places, p = P[id], e = placeEntry(id);
    const f = filmsTotal(e), s = songsTotal(e), fs = sum(e.film_songs);
    const children = kids(P, id).map(k => [k, filmsTotal(placeEntry(k)), songsTotal(placeEntry(k))]).filter(r => r[1] || r[2]).sort((a, b) => b[1] - a[1] || b[2] - a[2]);
    const regs = Object.keys(e.films);
    let ind = Object.entries(L().industries).filter(([, x]) => chain(P, id).includes(x.country));
    if (regs.length && p.kind !== "country") ind = ind.filter(([, x]) => regs.includes(x.register));
    const waves = Object.entries(L().waves).filter(([, w]) => ind.some(([k]) => k === w.industry)).sort((a, b) => a[1].start - b[1].start);
    const lastCity = p.kind === "city" ? Object.values(e.films).flatMap(by => Object.keys(by)).filter(d => /^\d/.test(d)).sort().pop() : null;
    const obs = obsFor("#atlas/place/" + id);
    return `<section class="at-hero"><div class="at-wrap">${crumbs(P, id, "place")}
      <div class="at-titlerow"><div><h1>${esc(p.name)}</h1><p class="lede">${esc(p.kind === "city" ? "City" : p.kind === "country" ? "Country" : p.kind === "state" ? "State or province" : p.kind === "region" ? "Region" : "Place")}${ind.length ? " · " + ind.map(([, x]) => esc(x.name)).join(", ") : ""}${p.wikidata ? ` · <a href="https://www.wikidata.org/wiki/${esc(p.wikidata)}">Wikidata</a>` : ""}</p></div>
      <dl class="at-stats"><div><dt>FILMS</dt><dd>${fmt(f)}</dd></div><div><dt>FILM SONGS</dt><dd>${fmt(fs)}</dd></div><div><dt>CANON SONGS</dt><dd>${fmt(s)}</dd></div></dl></div></div></section>
    <div class="at-wrap at-body">
      ${lastCity && lastCity < "1990s" ? `<p class="at-note">The register gives a film's city only to the ${esc(lastCity)}. Later films are placed in the country.</p>` : ""}
      <div class="at-split">
        ${section("Films made here, by decade", f ? decadeChart(e.films, "Films made in " + p.name) : `<p class="muted">No register films are placed here.</p>`, "dec-h")}
        <div>${children.length ? section("Inside " + p.name, bars(children.map(([k, n, m]) => [placeName(k), n || m, k]), { href: k => "#atlas/place/" + k }), "in-h") : ""}
          ${waves.length ? section("Waves of its cinema", chips(waves.map(([k, w]) => ["#atlas/wave/" + k, `${w.name} ${w.start}${w.end ? "–" + w.end : "–"}`])), "wv-h") : ""}</div>
      </div>
      ${section("Voices", s ? bars(Object.entries(e.songs).map(([c, by]) => [canonName(c), sum(by), c]).sort((a, b) => b[1] - a[1]), { href: c => "#atlas/maestro/" + c, cls: "cols" }) : "", "voices-h")}
      ${section("Noticed", obsCards(obs), "obs-h")}
      ${f ? filmsBlock("place", id) : ""}
    </div>`;
  }

  // ---------------------------------------------------------------- genres
  function genreCount(id) { const e = A.d.entries.genre[id]; return e ? [filmsTotal(e), songsTotal(e)] : [0, 0]; }
  function genresPage() {
    const G = L().genres;
    const node = id => {
      const [f, s] = genreCount(id), ks = kids(G, id).map(node).filter(Boolean).join("");
      if (!f && !s && !ks) return "";
      return `<li><a href="#atlas/genre/${id}" class="at-node"><span>${esc(G[id].name)}</span><span class="mono muted">${f ? fmt(f) + " films" : ""}${f && s ? " · " : ""}${s ? fmt(s) + " songs" : ""}</span></a>${ks ? `<ul>${ks}</ul>` : ""}</li>`;
    };
    const roots = Object.keys(G).filter(k => !G[k].parent);
    const named = { music: "Music", film: "Film genres", theme: "Themes" };
    return `<div class="at-wrap at-body"><h1 class="at-h1">Genres</h1>
      <p class="lede">Music genres come from each source's own labels, film genres from the registers (Hindi film genres run to the 1980s), themes from the song lists that name a mood.</p>
      <div class="at-grid3 at-trees">${roots.map(r => `<div class="at-card"><h2>${esc(named[r] || G[r].name)}</h2><ul class="at-tree">${node(r) || `<li class="muted">Nothing tagged yet.</li>`}</ul></div>`).join("")}</div></div>`;
  }
  function genrePage(id) {
    const G = L().genres, g = G[id], e = entry("genre", id);
    const f = filmsTotal(e), s = songsTotal(e);
    const ks = kids(G, id).filter(k => genreCount(k).some(Boolean));
    const sibs = g.parent ? kids(G, g.parent).filter(k => k !== id && genreCount(k).some(Boolean)) : [];
    const obs = obsFor("#atlas/genre/" + id);
    const same = g.wikidata ? Object.keys(G).filter(k => k !== id && G[k].wikidata === g.wikidata && genreCount(k).some(Boolean)) : [];
    return `<section class="at-hero"><div class="at-wrap">${crumbs(G, id, "genre")}
      <div class="at-titlerow"><div><h1>${esc(g.name)}</h1><p class="lede">${esc({ music: "Music genre", film: "Film genre", theme: "Theme" }[g.kind] || "Genre")}${g.wikidata ? ` · <a href="https://www.wikidata.org/wiki/${esc(g.wikidata)}">Wikidata ${esc(g.wikidata)}</a>` : ""}</p></div>
      <dl class="at-stats">${f ? `<div><dt>FILMS</dt><dd>${fmt(f)}</dd></div>` : ""}<div><dt>CANON SONGS</dt><dd>${fmt(s)}</dd></div></dl></div></div></section>
    <div class="at-wrap at-body">
      ${same.length ? section("The same form elsewhere", chips(same.map(k => ["#atlas/genre/" + k, `${G[k].name} (${chain(G, k).slice(-2, -1).map(x => G[x].name).join("")})`])), "same-h") : ""}
      ${ks.length ? section("Kinds of " + g.name.toLowerCase(), chips(ks.map(k => ["#atlas/genre/" + k, G[k].name])), "k-h") : ""}
      ${sibs.length ? section("Beside it", chips(sibs.map(k => ["#atlas/genre/" + k, G[k].name])), "s-h") : ""}
      ${s ? section("Who sang it, by decade", canonTable(e.songs), "who-h") : ""}
      ${f ? section("Films, by decade", decadeChart(e.films, g.name + " films"), "fd-h") : ""}
      ${section("Noticed", obsCards(obs), "obs-h")}
      ${f ? filmsBlock("genre", id) : ""}
    </div>`;
  }

  // ---------------------------------------------------------------- waves
  function wavesPage() {
    const Wv = L().waves, y1 = new Date().getFullYear(), Y0 = 1910, Y1 = Math.ceil((y1 + 4) / 10) * 10;
    const pos = y => (100 * (y - Y0) / (Y1 - Y0)).toFixed(2);
    const lanesFor = ind => {
      const ws = Object.entries(Wv).filter(([, w]) => w.industry === ind).sort((a, b) => a[1].start - b[1].start);
      const lanes = [{ kind: "ERAS", list: ws.filter(([, w]) => w.kind === "era") }], mv = ws.filter(([, w]) => w.kind !== "era");
      const rows = [];
      for (const it of mv) { const row = rows.find(r => r[r.length - 1][1].end && r[r.length - 1][1].end < it[1].start); if (row) row.push(it); else rows.push([it]); }
      rows.forEach((r, i) => lanes.push({ kind: i ? "" : "MOVEMENTS", list: r }));
      return lanes;
    };
    const sel = A.wave && Wv[A.wave] ? A.wave : "bw-golden-age";
    const inds = [["bollywood", "Bollywood (Hindi film)"], ["hollywood", "Hollywood (American film)"]].filter(([k]) => A.ind === "both" || A.ind === k);
    const w = Wv[sel], e = entry("wave", sel);
    const top = Object.entries(e.songs).map(([c, by]) => [canonName(c), sum(by), c]).sort((a, b) => b[1] - a[1]).slice(0, 5);
    const flt = (k, label) => `<button type="button" data-ind="${k}" aria-pressed="${A.ind === k}">${label}</button>`;
    return `<div class="at-wrap at-body"><div class="at-titlerow"><div><h1 class="at-h1">Waves</h1>
      <p class="lede">Eras and movements of two film industries, each from a cited source. Eras follow one another; movements overlap them. Pick a wave.</p></div>
      <div class="at-toggle light" role="group" aria-label="Industry">${flt("both", "Both")}${flt("bollywood", "Bollywood")}${flt("hollywood", "Hollywood")}</div></div>
      <section class="at-card at-timeline" aria-label="Timeline"><div class="inner">
        ${inds.map(([ind, name]) => `<h2>${esc(name)}</h2>${lanesFor(ind).map((lane, li) => `<div class="lane"><span class="mono k">${lane.kind}</span><div class="track">
          ${lane.list.map(([id, x], i) => `<button type="button" data-wave="${id}" aria-pressed="${id === sel}" class="${li ? "mv" : "era e" + (i % 6)}${ind === "hollywood" ? " hw" : ""}" style="left:${pos(x.start)}%;width:calc(${(pos((x.end || y1) + 1) - pos(x.start)).toFixed(2)}% - 2px)" title="${esc(x.name)}, ${x.start}${x.end ? "–" + x.end : " on"}">${esc(x.name)}</button>`).join("")}</div></div>`).join("")}`).join("")}
        <div class="lane"><span></span><div class="axis mono">${[0, 1, 2, 3, 4, 5, 6].map(i => `<span>${Y0 + i * (Y1 - Y0) / 6}</span>`).join("")}</div></div>
      </div></section>
      <section class="at-card at-wavecard" aria-live="polite">
        <div><span class="k mono">${esc((w.industry === "bollywood" ? "Bollywood " : "Hollywood ") + w.kind)}</span><h2>${esc(w.name)}</h2>
          <p class="mono muted">${w.start} to ${w.end || "today"}</p><p>${esc(w.definition || "")}</p><a class="at-btn" href="#atlas/wave/${sel}">Open this wave</a></div>
        <dl class="at-stats light"><div><dt>FILMS</dt><dd>${fmt(filmsTotal(e))}</dd></div><div><dt>FILM SONGS</dt><dd>${fmt(sum(e.film_songs))}</dd></div></dl>
        <div><span class="k mono">MOST HEARD CANONS</span>${top.length ? bars(top, { href: c => "#atlas/maestro/" + c }) : `<p class="muted">No canon songs yet.</p>`}</div>
      </section>
      ${section("Noticed", obsCards(obsFor("#atlas/waves")), "obs-h")}</div>`;
  }
  function wavePage(id) {
    const w = L().waves[id], e = entry("wave", id), host = s => { try { return new URL(s).hostname.replace(/^www\./, ""); } catch { return s; } };
    const ind = L().industries[w.industry] || {};
    return `<section class="at-hero"><div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/waves">Waves</a><span aria-hidden="true">/</span><span>${esc(ind.name || w.industry)}</span></nav>
      <div class="at-titlerow"><div><h1>${esc(w.name)}</h1><p class="lede">${esc(cap2(w.kind))} of ${esc(ind.name || w.industry)}, ${w.start} to ${w.end || "today"}</p></div>
      <dl class="at-stats"><div><dt>FILMS</dt><dd>${fmt(filmsTotal(e))}</dd></div><div><dt>FILM SONGS</dt><dd>${fmt(sum(e.film_songs))}</dd></div><div><dt>CANON SONGS</dt><dd>${fmt(songsTotal(e))}</dd></div></dl></div></div></section>
    <div class="at-wrap at-body">
      <section class="at-sec"><p class="at-def">${esc(w.definition || "")}</p>${(w.sources || []).length ? `<p class="muted small">Sources: ${w.sources.map(s => `<a href="${esc(s)}">${esc(host(s))}</a>`).join(" · ")}</p>` : ""}</section>
      ${filmsTotal(e) ? section("Films, by decade", decadeChart(e.films, w.name + " films"), "fd-h") : ""}
      ${songsTotal(e) ? section("Voices of the wave", canonTable(e.songs), "who-h") : ""}
      ${filmsTotal(e) ? filmsBlock("wave", id) : ""}
    </div>`;
  }
  const cap2 = s => s ? s[0].toUpperCase() + s.slice(1) : s;

  // ---------------------------------------------------------------- more and decades
  function morePage() {
    const ds = new Set(); for (const r of Object.values(A.d.registers)) for (const d of Object.keys(r.films)) if (/^\d{4}s$/.test(d)) ds.add(d);
    const list = [...ds].sort();
    const tot = d => Object.values(A.d.registers).reduce((a, r) => a + (r.films[d] || 0), 0);
    return `<div class="at-wrap at-body"><h1 class="at-h1">More ways in</h1>
      ${section("Decades", `<div class="at-decades">${list.map(d => `<a class="at-card" href="#atlas/decade/${d}"><b>${d}</b><span class="mono muted">${fmt(tot(d))} films</span></a>`).join("")}</div>`, "d-h")}
      ${section("Lenses", `<div class="at-grid3">
        <a class="at-card at-way" href="#films"><span class="k mono">FILMS</span><b>Film registers</b><span>Every Hindi and American film with its songs.</span></a>
        <a class="at-card at-way" href="#home"><span class="k mono">MAESTROS</span><b>All maestros</b><span>The crate of every canon, with ragas, words and gems inside.</span></a>
        <div class="at-card at-way muted"><span class="k mono">COMING NEXT</span><b>Language, studio, team, raga, borrowed tunes</b><span>In the second round of this phase.</span></div></div>`, "l-h")}</div>`;
  }
  function decadePage(d) {
    const regs = Object.entries(A.d.registers).filter(([, r]) => r.films[d]);
    const top = (kind, n = 10) => Object.entries(A.d.entries[kind]).map(([k, e]) => [k, Object.values(e.films || {}).reduce((a, by) => a + (by[d] || 0), 0), Object.values(e.songs || {}).reduce((a, by) => a + (by[d] || 0), 0)])
      .filter(r => r[1] || r[2]).sort((a, b) => b[1] - a[1] || b[2] - a[2]).slice(0, n);
    const P = L().places, inD = by => Object.values(by || {}).reduce((a, x) => a + (x[d] || 0), 0);
    const placeBars = test => { const rows = Object.keys(P).filter(test).map(k => { const e = placeEntry(k); return [placeName(k), inD(e.films) || inD(e.songs), k]; }).filter(r => r[1]).sort((a, b) => b[1] - a[1]).slice(0, 8);
      return rows.length ? bars(rows, { href: k => "#atlas/place/" + k }) : `<p class="muted">No places known for this decade.</p>`; };
    const canons = Object.entries(A.d.canons).map(([s, c]) => [c.name, (c.songs || {})[d] || 0, s]).filter(r => r[1]).sort((a, b) => b[1] - a[1]).slice(0, 10);
    const y = DEC(d), waves = Object.entries(L().waves).filter(([, w]) => w.start <= y + 9 && (w.end || 9999) >= y).sort((a, b) => a[1].start - b[1].start);
    const prev = (y - 10) + "s", next = (y + 10) + "s";
    return `<section class="at-hero"><div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><span>Decades</span></nav>
      <div class="at-titlerow"><div><h1>The ${esc(d)}</h1><p class="lede"><a href="#atlas/decade/${prev}">← ${prev}</a> · <a href="#atlas/decade/${next}">${next} →</a></p></div>
      <dl class="at-stats">${regs.map(([s, r]) => `<div><dt>${esc(r.name.toUpperCase())} FILMS</dt><dd>${fmt(r.films[d])}</dd></div>`).join("")}</dl></div></div></section>
    <div class="at-wrap at-body">
      ${waves.length ? section("Waves", chips(waves.map(([k, w]) => ["#atlas/wave/" + k, `${w.name} ${w.start}–${w.end || ""}`])), "w-h") : ""}
      <div class="at-split">${section("Countries", placeBars(k => P[k].kind === "country"), "c-h")}
        ${section("Cities", placeBars(k => P[k].kind === "city" && (P[P[k].parent] || {}).kind !== "city"), "ci-h")}</div>
      <div class="at-split">${section("Voices", canons.length ? bars(canons, { href: c => "#atlas/maestro/" + c }) : `<p class="muted">No canon songs.</p>`, "v-h")}
        ${section("Genres", bars(top("genre", 10).map(([k, f, s]) => [genreName(k) + (f ? " (films)" : " (songs)"), f || s, k]), { href: k => "#atlas/genre/" + k }), "g-h")}</div>
    </div>`;
  }

  // ---------------------------------------------------------------- films lists (shards, loaded on demand)
  async function loadFilms(box) {
    const kind = box.dataset.kind, id = box.dataset.id;
    const want = kind === "place" ? new Set(subtree(L().places, id)) : new Set([id]);
    const key = { place: "p", genre: "g", wave: "w" }[kind];
    const e = entry(kind, id);
    const files = [];
    for (const [reg, by] of Object.entries(e.films || {})) for (const d of Object.keys(by)) files.push([reg, d, `canon/atlas/films/${reg}-${d}.json`]);
    box.innerHTML = `<p class="muted">Loading ${files.length} decade${files.length === 1 ? "" : "s"} of films…</p>`;
    const groups = [];
    for (const [reg, d, file] of files.sort((a, b) => a[1].localeCompare(b[1]))) {
      let sh; try { sh = await shard(file); } catch { continue; }
      const films = (sh.films || []).filter(f => (f[key] || []).some(x => want.has(x)));
      if (films.length) groups.push([reg, d, films]);
    }
    box.innerHTML = groups.map(([reg, d, films]) => `<details class="at-dec"${groups.length < 3 ? " open" : ""}><summary><b>${esc(d)}</b> <span class="muted">${esc(regName(reg))} · ${fmt(films.length)} films</span></summary>
      <ul class="at-films">${films.sort((a, b) => (a.y || 0) - (b.y || 0) || String(a.t).localeCompare(b.t)).map(f => `<li><span class="t">${esc(f.t)}</span><span class="mono muted">${f.y || ""}${f.n ? " · " + plural(f.n, "song") : ""}</span>
        ${f.watch ? `<a class="at-badge" href="${esc(f.watch.page || f.watch.embed || "")}" title="${esc(f.watch.basis || "")}">Watch free</a>` : ""}${f.q ? `<a class="muted small" href="https://www.wikidata.org/wiki/${esc(f.q)}">Wikidata</a>` : ""}</li>`).join("")}</ul></details>`).join("") || `<p class="muted">No films found.</p>`;
  }

  // ---------------------------------------------------------------- events
  function search(q) {
    const f = s => String(s || "").toLowerCase();
    q = f(q).trim(); if (q.length < 2) return [];
    const out = [];
    for (const [k, p] of Object.entries(L().places)) if (f(p.name).includes(q)) out.push(["#atlas/place/" + k, p.name, "Place"]);
    for (const [k, g] of Object.entries(L().genres)) if (f(g.name).includes(q) && genreCount(k).some(Boolean)) out.push(["#atlas/genre/" + k, g.name, "Genre"]);
    for (const [k, w] of Object.entries(L().waves)) if (f(w.name).includes(q)) out.push(["#atlas/wave/" + k, w.name, "Wave"]);
    for (const [k, c] of Object.entries(A.d.canons)) if (f(c.name).includes(q)) out.push(["#atlas/maestro/" + k, c.name, "Maestro"]);
    return out.sort((a, b) => f(a[1]).indexOf(q) - f(b[1]).indexOf(q)).slice(0, 8);
  }
  function wire(main) {
    main.querySelectorAll("[data-by]").forEach(b => b.onclick = () => { A.by = b.dataset.by; lsSet("atlasBy", A.by); main.querySelectorAll("[data-by]").forEach(x => x.setAttribute("aria-pressed", x.dataset.by === A.by)); drawMap(); });
    main.querySelectorAll("[data-ind]").forEach(b => b.onclick = () => { A.ind = b.dataset.ind; render(); main.querySelector(`[data-ind="${A.ind}"]`)?.focus(); });
    main.querySelectorAll("[data-wave]").forEach(b => b.onclick = () => { A.wave = b.dataset.wave; render(); main.querySelector(`[data-wave="${A.wave}"]`)?.focus(); });
    main.querySelectorAll("[data-reg]").forEach(a => a.onclick = () => { const i = S.registers.findIndex(r => r.slug === a.dataset.reg); if (i >= 0 && typeof FS !== "undefined") { FS.ri = i; lsSet("filmReg", a.dataset.reg); } });
    main.querySelectorAll("[data-load-films]").forEach(b => b.onclick = () => loadFilms(b.parentNode));
    const q = main.querySelector("#at-q"), res = main.querySelector("#at-qres");
    if (q) {
      q.oninput = () => { const r = search(q.value); res.hidden = !r.length; res.innerHTML = r.map(([h, n, k]) => `<a role="option" href="${h}"><span>${esc(n)}</span><span class="muted small">${k}</span></a>`).join(""); };
      q.onkeydown = ev => { if (ev.key === "Enter") { const a = res.querySelector("a"); if (a) location.hash = a.getAttribute("href"); } if (ev.key === "Escape") res.hidden = true; };
    }
    if (main.querySelector("#at-map")) drawMap();
  }

  return { boot, owns, render, leave, get ok() { return A.ok; } };
})();
