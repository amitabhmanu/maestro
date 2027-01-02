"use strict";
// The atlas: every canon and register placed on the map, sorted into genres and set against the waves of their
// industries. Reads canon/atlas/atlas.json (maestro-explore --atlas) and its shards; routes are "#atlas/...".
// The explorer's own views (#overview, #browse, #films, ...) keep working beside it as lenses.
// Uses the explorer page's helpers: esc, plural, S, selectMaestro, discHtml, lsGet, lsSet.
const ATLAS = (() => {
  const A = { d: null, ok: null, shards: {}, geo: null, by: lsGet("atlasBy") || "films", ind: "both", wave: null, filmsFor: null, filmView: lsGet("atlasFilmView") === "wall" ? "wall" : "list" };
  const DEC = d => +String(d).slice(0, 4);
  const sum = o => Object.values(o || {}).reduce((a, b) => a + (+b || 0), 0);
  const fmt = n => (+n || 0).toLocaleString("en-IN");
  const decs = (from, to) => { const out = []; for (let y = from; y <= to; y += 10) out.push(y + "s"); return out; };
  const route = () => (location.hash || "").slice(1);
  if (!document.documentElement.lang) document.documentElement.lang = "en";
  const okImg = u => /^https:\/\/upload\.wikimedia\.org\//.test(u || "");

  // ---------------------------------------------------------------- theme (auto follows the system)
  const THEMES = [["auto", '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="8" cy="8" r="6.5" fill="none" stroke="currentColor" stroke-width="1.5"/><path d="M8 1.5a6.5 6.5 0 0 1 0 13z" fill="currentColor"/></svg>', "Auto"],
    ["light", '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="8" cy="8" r="3.2" fill="currentColor"/><path d="M8 1v2M8 13v2M1 8h2M13 8h2M3 3l1.4 1.4M11.6 11.6 13 13M3 13l1.4-1.4M11.6 4.4 13 3" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>', "Light"],
    ["dark", '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M13.5 10.2A6 6 0 0 1 5.8 2.5a6 6 0 1 0 7.7 7.7z" fill="currentColor"/></svg>', "Dark"]];
  const theme = () => { const t = lsGet("theme"); return THEMES.some(x => x[0] === t) ? t : "auto"; };
  function applyTheme() { const t = theme(); if (t === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.dataset.theme = t; }
  applyTheme();
  document.addEventListener("click", ev => {
    const b = ev.target.closest("[data-theme-btn]"); if (!b) return;
    const i = THEMES.findIndex(x => x[0] === theme()); lsSet("theme", THEMES[(i + 1) % THEMES.length][0]);
    const swap = () => { applyTheme(); b.outerHTML = themeBtn(); document.querySelector("[data-theme-btn]")?.focus(); };
    if (!motionOK() || !document.startViewTransition) return swap();
    const r = b.getBoundingClientRect(), root = document.documentElement;
    root.style.setProperty("--vt-x", `${r.left + r.width / 2}px`); root.style.setProperty("--vt-y", `${r.top + r.height / 2}px`);
    root.classList.add("vt-theme");
    const vt = document.startViewTransition(swap);
    vt.ready.catch(() => {});
    vt.finished.catch(() => {}).finally(() => root.classList.remove("vt-theme"));
  });
  // ---------------------------------------------------------------- motion
  // Page changes cross-fade and slide (deeper pages in from the right, going back from the left) through the
  // View Transitions API where the browser has it; a film's picture grows from its tile into the film page.
  // Lists, bars and map pins ease in. Everything stays still for visitors who ask for reduced motion.
  const motionOK = () => !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const depth = h => h.split("/").filter(Boolean).length + (/^atlas\/(place|genre|wave|decade|maestro|film|lens)\//.test(h) ? 1 : 0);
  let lastHash = (location.hash || "").slice(1);
  function navigate(draw) {
    const h = (location.hash || "").slice(1), root = document.documentElement;
    const run = () => { const out = draw(); return out && typeof out.then === "function" ? Promise.race([out, new Promise(r => setTimeout(r, 900))]) : out; };
    if (h !== lastHash) setTimeout(() => soundUpdate(h), 0);
    if (h === lastHash || !motionOK() || !document.startViewTransition) { lastHash = h; return run(); }
    root.dataset.nav = depth(h) > depth(lastHash) ? "in" : depth(h) < depth(lastHash) ? "out" : "side";
    lastHash = h;
    const vt = document.startViewTransition(run);
    vt.ready.catch(() => {});  // skipped when another page change starts first: nothing to do
    vt.finished.catch(() => {}).finally(() => { delete root.dataset.nav; document.querySelectorAll("[data-vt-pic]").forEach(x => { x.style.viewTransitionName = ""; x.removeAttribute("data-vt-pic"); }); });
    return vt.updateCallbackDone.catch(() => {});
  }
  // the film picture the visitor clicked becomes the film page's picture
  document.addEventListener("click", ev => {
    const a = ev.target.closest && ev.target.closest('a[href^="#atlas/film/"]'); if (!a) return;
    const img = a.querySelector("img"); if (!img || !motionOK()) return;
    img.style.viewTransitionName = "film-pic"; img.dataset.vtPic = "";
  }, true);
  // ---------------------------------------------------------------- sound
  // With sound on (off by default, kept in the browser), each page plays a short stretch of a song that fits it:
  // the place, genre, wave, decade, raga or maestro's best-known songs with a free recording on the Internet
  // Archive (sound.json). It streams from archive.org; nothing is copied. A film playing in the dock wins.
  const SND = { on: lsGet("atlasSound") === "on", key: null, el: null, data: null, last: null, timer: 0, fade: 0, resume: null };
  const CLIP_SECONDS = 28;
  function soundKeys(h) {
    const p = h.split("/"), m = h.match(/^([a-z0-9-]+)\/[a-z]+$/);
    if (m && !h.startsWith("atlas")) return [`maestro:${m[1]}`];
    if (p[0] !== "atlas" && h) return [];
    if (p[1] === "maestro" && p[2]) return [`maestro:${p[2]}`];
    if (p[1] === "maestros") return ["all"];
    if (p[1] === "film") return [];  // the film page has the film itself
    if (p[1] === "gems" || p[1] === "song") return [];  // the gems page plays its own music
    const up = (table, id) => { const out = []; let k = id; while (k && table[k] && !out.includes(k)) { out.push(k); k = table[k].parent; } return out; };
    if (p[1] === "place" && p[2]) return up(L().places, p[2]).filter(k => !["world", "region"].includes(L().places[k].kind)).map(k => "place:" + k);
    if (p[1] === "genre" && p[2]) return up(L().genres, p[2]).filter(k => L().genres[k].parent).map(k => "genre:" + k);
    if (["wave", "decade", "lens"].includes(p[1]) && p[2]) return [`${p[1]}:${p[2]}`];
    if (p[1] === "raga" && p[2]) return [`raga:${decodeURIComponent(p.slice(2).join("/"))}`, "raga"];
    return ["all"];
  }
  function soundBtn() {
    return `<button type="button" class="at-theme at-soundbtn" data-sound-btn aria-pressed="${SND.on}" aria-label="Music on page changes: ${SND.on ? "on" : "off"}. Change"><svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2 6h3l4-3v10l-4-3H2z" fill="currentColor"/>${SND.on ? '<path d="M11 5.5a3.5 3.5 0 0 1 0 5M12.8 3.6a6 6 0 0 1 0 8.8" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>' : '<path d="M11 6l4 4M15 6l-4 4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/>'}</svg><span>${SND.on ? "Sound" : "Sound off"}</span></button>`;
  }
  function soundChip() {
    let c = document.getElementById("at-soundchip");
    if (!c) { c = document.createElement("div"); c.id = "at-soundchip"; c.className = "at-soundchip"; c.setAttribute("aria-live", "polite"); document.body.appendChild(c); }
    return c;
  }
  function fadeTo(target, ms, then) {
    const a = SND.el; if (!a) return then && then();
    cancelAnimationFrame(SND.fade);
    const from = a.volume, t0 = performance.now();
    const step = now => { const t = Math.min(1, (now - t0) / ms); a.volume = Math.max(0, Math.min(1, from + (target - from) * t));
      if (t < 1) SND.fade = requestAnimationFrame(step); else if (then) then(); };
    SND.fade = requestAnimationFrame(step);
  }
  function soundStop(hideChip = true) {
    clearTimeout(SND.timer);
    if (SND.el && !SND.el.paused) fadeTo(0, 500, () => SND.el.pause());
    if (hideChip) soundChip().classList.remove("on");
    SND.key = null;
  }
  // a short note in the chip when sound is on but nothing plays, so silence is never a mystery
  function soundNote(msg, action = "") {
    const c = soundChip();
    c.innerHTML = `<span class="note" aria-hidden="true">♪</span><span class="txt"><span>${esc(msg)}</span></span>${action}<button type="button" data-sound-off aria-label="Turn music off">✕</button>`;
    c.classList.add("on", "quiet");
    clearTimeout(SND.timer); if (!action) SND.timer = setTimeout(() => c.classList.remove("on"), 5000);
  }
  async function soundUpdate(h) {
    if (!SND.on) return;
    if (typeof D !== "undefined" && D.cur) return soundStop();
    const keys = soundKeys(h);
    if (!keys.length) return soundStop();
    try { SND.data ??= (await shard("canon/atlas/sound.json")).sound || {}; }
    catch (e) { soundStop(false); return soundNote(`Could not load the page music (${e && e.message ? "HTTP " + e.message : "network error"}).`); }
    const key = keys.find(k => (SND.data[k] || []).length);
    if (!key) { soundStop(false); return soundNote("No free recording for this page yet: music plays on Hindi film pages (places, genres, ragas, Rafi and Lata)."); }
    if (key === SND.key && SND.el && !SND.el.paused) return;
    const list = SND.data[key].filter(c => /^https:\/\/archive\.org\/download\//.test(c.a));
    SND.key = key;
    const tried = new Set();
    const pick = () => {
      let pool = list.filter(c => !tried.has(c.a));
      if (pool.length > 1) pool = pool.filter(c => c.a !== SND.last);
      return pool[Math.floor(Math.random() * pool.length)];
    };
    const start = clip => {
      if (!clip) return soundNote("The recordings for this page could not be reached on archive.org just now.");
      if (SND.key !== key) return;  // the visitor has moved on
      tried.add(clip.a); SND.last = clip.a;
      const a = SND.el || (SND.el = new Audio());
      a.preload = "auto"; a.volume = 0; a.src = clip.a;
      a.onplay = () => document.documentElement.classList.add("at-playing");
      a.onpause = a.onended = () => document.documentElement.classList.remove("at-playing");
      a.onerror = () => { if (tried.size < 4) start(pick()); else soundNote("The recordings for this page could not be reached on archive.org just now."); };
      a.onloadedmetadata = () => { if (isFinite(a.duration) && a.duration > 60) a.currentTime = Math.min(35, a.duration * .2); };
      const playing = () => {
        fadeTo(.7, 900);
        clearTimeout(SND.timer); SND.timer = setTimeout(() => fadeTo(0, 2500, () => a.pause()), CLIP_SECONDS * 1000);
      };
      const c = soundChip();
      const showClip = () => {
        c.innerHTML = `<span class="note" aria-hidden="true">♪</span><span class="txt"><b>${esc(clip.t)}</b> <span>${esc(clip.m)}${clip.f ? " · " + esc(clip.f) : ""}${clip.y ? " (" + clip.y + ")" : ""}${clip.r ? " · raga " + esc(clip.r) : ""}</span></span><a href="${esc(clip.p)}" rel="noopener" title="The recording on the Internet Archive">archive.org</a><button type="button" data-sound-off aria-label="Turn music off">✕</button>`;
        c.classList.remove("quiet"); c.classList.add("on");
      };
      showClip();
      a.play().then(playing).catch(err => {
        if (err && err.name === "NotAllowedError") {
          // the browser wants a click before it plays sound: offer one
          soundNote(`Your browser is holding back the music: ${clip.t}.`, `<button type="button" class="play" data-sound-play aria-label="Play">▶ Play</button>`);
          SND.resume = () => { showClip(); a.play().then(playing).catch(() => {}); };
        }
        // other failures come through onerror, which tries the next recording
      });
    };
    if (SND.el && !SND.el.paused) fadeTo(0, 450, () => { SND.el.pause(); start(pick()); }); else start(pick());
  }
  document.addEventListener("click", ev => {
    if (ev.target.closest("[data-sound-play]") && SND.resume) { const r = SND.resume; SND.resume = null; r(); }
  });
  document.addEventListener("click", ev => {
    const b = ev.target.closest("[data-sound-btn], [data-sound-off]"); if (!b) return;
    SND.on = b.hasAttribute("data-sound-btn") ? !SND.on : false;
    lsSet("atlasSound", SND.on ? "on" : "off");
    if (SND.on && !SND.el) { SND.el = new Audio(); SND.el.play().catch(() => {}); }  // made inside the click, so browsers let it play later
    document.querySelectorAll("[data-sound-btn]").forEach(x => x.outerHTML = soundBtn());
    if (SND.on) soundUpdate((location.hash || "").slice(1)); else soundStop();
  });

  function stagger(root) {
    if (!motionOK()) return;
    root.querySelectorAll(".at-grid2, .at-grid3, .at-grid4, .at-wall, .at-decades, .at-regs, .at-bars, .at-chart, .at-art .strip").forEach(g => {
      g.classList.add("at-anim");
      [...g.children].slice(0, 24).forEach((c, i) => c.style.setProperty("--i", i));
    });
  }

  const themeBtn = () => { const [, icon, label] = THEMES.find(x => x[0] === theme()); return `<button type="button" class="at-theme" data-theme-btn aria-label="Colours: ${label}. Change">${icon}<span>${label}</span></button>`; };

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
  // Old links: "#maestros" and a bare "#<slug>" open the atlas pages; "#<slug>/<view>" opens the maestro's view,
  // or the maestro's page when the view is not one the explorer has. The explorer's own "#overview", "#browse",
  // "#films" ... keep working as they always did.
  const VIEWS = ["overview", "browse", "ragas", "gems", "map", "insights", "words", "coverage"];
  function redirect(h) {
    if (!A.ok) return null;
    if (h === "maestros" || h === "atlas/maestro" || h === "atlas/maestro/") return "atlas/maestros";
    if (Object.hasOwn(A.d.canons, h)) return "atlas/maestro/" + h;
    const m = h.match(/^([a-z0-9-]+)\/([a-z-]+)$/);
    if (m && m[1] !== "atlas" && Object.hasOwn(A.d.canons, m[1]) && !VIEWS.includes(m[2])) return "atlas/maestro/" + m[1];
    return null;
  }
  function owns(h) { return h === "" ? !!A.ok : /^(atlas(\/|$))/.test(h) || !!redirect(h) || (A.ok && /^[a-z0-9-]+\/[a-z]+$/.test(h) && Object.hasOwn(A.d.canons, h.split("/")[0])); }
  function header(active) {
    const tab = (id, label, href) => `<a href="${href}" ${active === id ? 'aria-current="page"' : ""}>${label}</a>`;
    return `<header class="at-top"><div class="at-bar">
      <a class="at-brand" href="#atlas"><span class="disc" style="--h:38" aria-hidden="true"></span><span>MAESTRO ATLAS</span></a>
      <nav class="at-tabs" aria-label="Ways in">${tab("places", "Places", "#atlas/places")}${tab("genres", "Genres", "#atlas/genres")}${tab("waves", "Waves", "#atlas/waves")}${tab("gems", "Gems", "#atlas/gems")}${tab("more", "More", "#atlas/more")}${tab("maestros", "Maestros", "#atlas/maestros")}</nav>
      <div class="at-search"><label class="sr" for="at-q">Search the atlas</label>
        <input id="at-q" type="search" autocomplete="off" placeholder="A place, genre, wave or maestro" aria-controls="at-qres">
        <div id="at-qres" class="at-qres" role="listbox" hidden></div></div>
      ${soundBtn()}${themeBtn()}
    </div></header>`;
  }
  function footer() {
    return `<footer class="at-foot"><span>Sources: HFGK, Wikidata, Wikipedia, MusicBrainz and the pages each canon cites. Lyrics stay private; nothing is hosted or copied.</span>
      <a href="credits.html">Image credits</a><a href="#home">The full catalogue</a></footer>`;
  }
  function render() {
    const h = route();
    if (A.ok === false) { document.getElementById("main").innerHTML = `<div class="empty">The atlas is not built yet.</div>`; return; }
    if (!A.d) { boot().then(render); return; }
    const to = redirect(h); if (to) { location.replace("#" + to); return; }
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
    else if (p[0] === "decade" && knownDecades().includes(p[1])) { body = decadePage(p[1]); active = "more"; }
    else if (p[0] === "maestros") { body = maestrosPage(p.slice(1).join("/")); active = "maestros"; }
    else if (p[0] === "maestro" && Object.hasOwn(A.d.canons, p[1] || "")) { body = maestroPage(p[1]); active = "maestros"; }
    else if (p[0] === "gems") {
      active = "gems";
      // a window that only changes size (full screen, a phone's address bar) keeps the ride it has: it fits itself
      if (A.last === h && GM.ride && main.querySelector(".gr")) return;
      if (!main.querySelector(".gm-page")) main.innerHTML = header(active) + `<div class="at-wrap at-body"><p class="muted">Loading the gems…</p></div>` + footer();
      return gemsPage().then(html => { if (route() !== h) return; main.innerHTML = header(active) + html + footer(); wire(main); wireGems(main); if (A.last !== h) { A.last = h; scrollTo(0, 0); } })
        .catch(() => { if (route() === h) main.innerHTML = header(active) + `<div class="at-wrap at-body"><p class="muted">The gems could not be loaded.</p></div>` + footer(); });
    }
    else if (p[0] === "song" && Object.hasOwn(A.d.canons, p[1] || "") && /^\d+$/.test(p[2] || "")) { openSong(p[1], +p[2]); return; }
    else if (p[0] === "lens" && LENSES[p[1]]) {
      active = "more";
      if (!main.querySelector(".at-lens") || A.last !== h) main.innerHTML = header(active) + `<div class="at-wrap at-body at-lens"><p class="muted">Loading…</p></div>` + footer();
      const [page, wireIt] = LENSES[p[1]];
      return page().then(html => { if (route() !== h) return; main.innerHTML = header(active) + html + footer(); wire(main); wireIt && wireIt(main); paintScene(main, h); paintArt(main, h); if (A.last !== h) { A.last = h; scrollTo(0, 0); } })
        .catch(() => { if (route() === h) main.innerHTML = header(active) + `<div class="at-wrap at-body"><p class="muted">This lens could not be loaded.</p></div>` + footer(); });
    }
    else if (p[0] === "raga" && p[1]) {
      active = "more";
      const name = decodeURIComponent(p.slice(1).join("/"));
      return ragaLens().then(() => { if (route() !== h) return;
        if (!(RG.lens.ragas || {})[name]) { location.replace("#atlas/lens/ragas"); return; }
        main.innerHTML = header(active) + ragaPage(name) + footer(); wire(main); paintScene(main, h); paintArt(main, h); if (A.last !== h) { A.last = h; scrollTo(0, 0); } })
        .catch(() => { if (route() === h) main.innerHTML = header(active) + `<div class="at-wrap at-body"><p class="muted">This raga could not be loaded.</p></div>` + footer(); });
    }
    else if (p[0] === "film" && p[1] && /^(\d{4}s|undated)$/.test(p[2] || "") && /^\d+$/.test(p[3] || "")) {
      active = "";
      main.innerHTML = header(active) + `<div class="at-wrap at-body"><p class="muted">Loading the film…</p></div>` + footer();
      wire(main);
      if (A.last !== h) { A.last = h; scrollTo(0, 0); }
      return filmPage(p[1], p[2], +p[3]).then(html => { if (route() !== h) return; main.innerHTML = header(active) + html + footer(); wire(main); wireFilm(main); })
        .catch(() => { if (route() === h) main.querySelector(".at-body").innerHTML = `<p class="muted">This film could not be loaded.</p>`; });
    }
    else { body = homePage(); if (h !== "" && h !== "atlas") { history.replaceState(null, "", "#atlas"); A.last = "atlas"; } }
    main.innerHTML = header(active) + body + footer();
    wire(main);
    paintScene(main, h);
    paintArt(main, h);
    if (A.last !== h) { A.last = h; scrollTo(0, 0); }
  }
  function leave() {
    document.querySelector("header.top").hidden = false;
    document.getElementById("main").classList.remove("at-main");
  }
  // a song in its canon: the maestro's Songs view with the song open
  function openSong(slug, id) {
    if (!S.index.some(m => m.slug === slug)) { location.hash = "#home"; return; }
    S.view = "browse";
    location.replace("#browse");
    Promise.resolve(selectMaestro(slug)).then(() => { if (S.slug === slug && S.d && S.d.byId && S.d.byId.has(id)) openUnit(id); });
  }
  function openMaestro(slug, view) {
    if (!S.index.some(m => m.slug === slug)) { location.hash = "#home"; return; }
    S.view = view; // set before selectMaestro, which sends a maestro opened from the picker to #overview
    location.replace("#" + view);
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
    return `<div class="at-chart" role="group" aria-label="${esc(label)}: ${all.map(d => `${fmt(tot(d))} in the ${d}`).join(", ")}">
      ${all.map(d => `<div class="col"><span class="n mono">${tot(d) ? fmt(tot(d)) : ""}</span>${regs.map((r, i) =>
        `<i class="s${i}" style="height:${(150 * (byReg[r][d] || 0) / top).toFixed(1)}px" title="${esc(regName(r))}, ${d}: ${fmt(byReg[r][d] || 0)}"></i>`).join("")}${tot(d) ? `<a class="d mono" href="#atlas/decade/${d}" aria-label="The ${d}: ${fmt(tot(d))}">${d.slice(2)}</a>` : `<span class="d mono" aria-label="The ${d}: none">${d.slice(2)}</span>`}</div>`).join("")}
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
    return `<div class="at-tablebox" tabindex="0" role="region" aria-label="Table (scrolls sideways on narrow screens)"><table class="at-table"><thead><tr><th scope="col">Canon</th>${cols.map(d => `<th scope="col" class="mono">${d}</th>`).join("")}${anyUndated ? `<th scope="col">No year</th>` : ""}<th scope="col">All</th></tr></thead><tbody>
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
  function pins(near = 1.3) {
    const P = L().places, isCity = k => P[k].kind === "city";
    const roots = Object.keys(P).filter(k => isCity(k) && !(P[P[k].parent] && isCity(P[k].parent)));
    const capN = k => ((A.d.capitals || {})[k] || { maestros: [] }).maestros.length;
    const val = k => { if (A.by === "maestros") return capN(k); const e = placeEntry(k); return A.by === "films" ? filmsTotal(e) : songsTotal(e); };
    const list = roots.map(k => ({ id: k, v: val(k), lat: +P[k].lat, lon: +P[k].lon, with: [] })).filter(p => p.v > 0).sort((a, b) => b.v - a.v);
    const out = [];
    for (const p of list) {
      const q = out.find(o => Math.hypot(o.lat - p.lat, o.lon - p.lon) < near);
      if (q) { q.v += p.v; q.with.push(p.id); } else out.push(p);
    }
    return out;
  }
  // Zoom: Ctrl (or Cmd) + scroll, a trackpad or touch pinch, double-click, the + and - buttons or keys; drag to
  // move once zoomed in. Plain scrolling still scrolls the page. Pins keep their size on screen and split
  // into their cities as the map zooms in.
  const ZMAX = 12;
  async function drawMap() {
    const box = document.getElementById("at-map"); if (!box) return;
    const topo = await geo();
    const capC = new Set(Object.entries(A.d.capitals || {}).filter(([, c]) => c.maestros.length).flatMap(([k]) => chain(L().places, k)));
    const have = new Set(Object.keys(L().places).filter(k => L().places[k].kind === "country" && (filmsTotal(placeEntry(k)) || songsTotal(placeEntry(k)) || capC.has(k))));
    const countries = topo ? topoPaths(topo) : [];
    if (!A.mapView || A.mapView.hash !== location.hash) A.mapView = { hash: location.hash, x: 0, y: 0, w: W };
    const v = A.mapView;
    box.innerHTML = `<div class="at-mapview" tabindex="0" role="group" aria-label="Map. Plus and minus zoom, arrow keys move, 0 shows the whole map.">
      <svg viewBox="${v.x} ${v.y} ${v.w} ${v.w * H / W}" role="group" aria-labelledby="at-map-t"><title id="at-map-t"></title>
      <g class="cs">${countries.map(c => { const id = c.iso.toLowerCase(); return have.has(id)
        ? `<a href="#atlas/place/${id}" aria-label="${esc(placeName(id))}"><path class="c on" d="${c.d}"><title>${esc(placeName(id))}</title></path></a>`
        : `<path class="c" d="${c.d}"></path>`; }).join("")}</g><g class="ps first"></g></svg>
      <div class="at-zoom" role="group" aria-label="Zoom the map"><button type="button" data-z="in" aria-label="Zoom in">+</button><button type="button" data-z="out" aria-label="Zoom out">−</button><button type="button" data-z="reset" aria-label="Show the whole map" title="Show the whole map"><svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2 6V2h4M14 6V2h-4M2 10v4h4M14 10v4h-4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></button></div>
      <p class="at-maphint" aria-hidden="true">Hold Ctrl (⌘ on a Mac) and scroll to zoom</p></div>${topo ? "" : `<p class="muted">The map shapes did not load.</p>`}`;
    drawPins(box);
    wireZoom(box);
  }
  function drawPins(box) {
    const svg = box.querySelector("svg"), g = svg && svg.querySelector(".ps"); if (!g) return;
    const v = A.mapView, k = W / v.w, h = v.w * H / W;
    // on a phone the whole map is drawn small: names keep their size on screen, pins shrink less than the land does
    const f = Math.min(1, (svg.clientWidth || W) / 900), kt = k * f, kp = k * Math.sqrt(f);
    const ps = pins(1.3 / kp), top = Math.max(1, ...ps.map(p => p.v));
    const r = val => (3 + 22 * Math.sqrt(val / top)) / kp;
    const unit = A.by === "films" ? "films" : A.by === "maestros" ? "maestros on the picker" : "canon songs";
    const inView = ([x, y]) => x >= v.x && x <= v.x + v.w && y >= v.y && y <= v.y + h;
    const placed = [], most = Math.min(30, Math.round(6 * Math.sqrt(kt))), label = (p, x, y, rr) => {
      const t = placeName(p.id) + (p.with.length ? " +" + p.with.length : "");
      const b = [x + rr + 2 / kt, y - 9 / kt, x + rr + (8 + t.length * 7.2) / kt, y + 7 / kt];
      if (!inView([x, y]) || (f < 1 && b[2] > v.x + v.w) || placed.length >= most || placed.some(q => b[0] < q[2] && q[0] < b[2] && b[1] < q[3] && q[1] < b[3])) return "";
      placed.push(b); return t;
    };
    svg.querySelector("title").textContent = `World map, India's official view: ${ps.map(p => `${placeName(p.id)} ${fmt(p.v)} ${unit}`).join(", ")}`;
    g.innerHTML = ps.map((p, i) => { const [x, y] = px(p.lon, p.lat), rr = r(p.v), names = [p.id, ...p.with].map(placeName), t = label(p, x, y, rr);
      return `<a href="#atlas/place/${p.id}" class="pin" style="--i:${Math.min(i, 20)}" aria-label="${esc(names.join(", "))}: ${fmt(p.v)} ${unit}"><circle cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${rr.toFixed(2)}" stroke-width="${(1.2 / kp).toFixed(3)}"></circle>
<title>${esc(names.join(", "))}: ${fmt(p.v)} ${unit}</title>${t ? `<text x="${(x + rr + 4 / kt).toFixed(2)}" y="${(y + 4 / kt).toFixed(2)}" font-size="${(13 / kt).toFixed(2)}" stroke-width="${(3 / kt).toFixed(2)}">${esc(t)}</text>` : ""}</a>`; }).join("");
    box.querySelector(".at-mapview").classList.toggle("zoomed", k > 1.01);
    box.querySelector('[data-z="out"]').disabled = k <= 1.01;
    box.querySelector('[data-z="reset"]').disabled = k <= 1.01;
    box.querySelector('[data-z="in"]').disabled = k >= ZMAX - .01;
  }
  function wireZoom(box) {
    const view = box.querySelector(".at-mapview"), svg = view && view.querySelector("svg"); if (!svg) return;
    let raf = 0;
    const apply = () => {
      const v = A.mapView;
      svg.setAttribute("viewBox", `${v.x} ${v.y} ${v.w} ${v.w * H / W}`);
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; svg.querySelector(".ps").classList.remove("first"); drawPins(box); });
    };
    const clampView = () => {
      const v = A.mapView; v.w = Math.min(W, Math.max(W / ZMAX, v.w));
      v.x = Math.min(W - v.w, Math.max(0, v.x)); v.y = Math.min(H - v.w * H / W, Math.max(0, v.y));
    };
    const toMap = (cx, cy) => { const b = svg.getBoundingClientRect(), v = A.mapView; return [v.x + (cx - b.left) / b.width * v.w, v.y + (cy - b.top) / b.height * v.w * H / W]; };
    const zoomAt = (mx, my, f) => {
      const v = A.mapView, w = Math.min(W, Math.max(W / ZMAX, v.w / f)), s = w / v.w;
      v.x = mx - (mx - v.x) * s; v.y = my - (my - v.y) * s; v.w = w; clampView(); apply();
    };
    let anim = 0;
    const animateTo = (target, ms = 260) => {
      if (!motionOK()) { Object.assign(A.mapView, target); clampView(); return apply(); }
      const from = { ...A.mapView }, t0 = performance.now(); cancelAnimationFrame(anim);
      const step = now => { const t = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - t, 3);
        for (const key of ["x", "y", "w"]) A.mapView[key] = from[key] + (target[key] - from[key]) * e;
        clampView(); apply(); if (t < 1) anim = requestAnimationFrame(step); };
      anim = requestAnimationFrame(step);
    };
    const zoomCentre = f => { const v = A.mapView, w = Math.min(W, Math.max(W / ZMAX, v.w / f)), cx = v.x + v.w / 2, cy = v.y + v.w * H / W / 2;
      animateTo({ x: cx - w / 2, y: cy - w * H / W / 2, w }); };
    box.querySelectorAll("[data-z]").forEach(b => b.onclick = () => b.dataset.z === "reset" ? animateTo({ x: 0, y: 0, w: W }) : zoomCentre(b.dataset.z === "in" ? 2 : .5));
    let hintT = 0;
    view.addEventListener("wheel", e => {
      if (e.ctrlKey || e.metaKey) { e.preventDefault(); const [mx, my] = toMap(e.clientX, e.clientY); zoomAt(mx, my, Math.exp(-e.deltaY * (e.deltaMode ? .05 : .0025))); return; }
      view.classList.add("hint"); clearTimeout(hintT); hintT = setTimeout(() => view.classList.remove("hint"), 1400);
    }, { passive: false });
    view.addEventListener("dblclick", e => { e.preventDefault(); const [mx, my] = toMap(e.clientX, e.clientY); const v = A.mapView, w = Math.max(W / ZMAX, v.w / 2);
      animateTo({ x: mx - (mx - v.x) * w / v.w, y: my - (my - v.y) * w / v.w, w }); });
    view.addEventListener("keydown", e => {
      if (e.target !== view) return;
      const v = A.mapView, step = v.w * .15;
      const moves = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
      if (e.key === "+" || e.key === "=") zoomCentre(2);
      else if (e.key === "-" || e.key === "_") zoomCentre(.5);
      else if (e.key === "0") animateTo({ x: 0, y: 0, w: W });
      else if (moves[e.key] && v.w < W) animateTo({ x: v.x + moves[e.key][0], y: v.y + moves[e.key][1], w: v.w }, 160);
      else return;
      e.preventDefault();
    });
    // drag to move, two fingers to pinch
    const pts = new Map(); let start = null, moved = false;
    view.addEventListener("pointerdown", e => {
      if (e.button || e.target.closest(".at-zoom")) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      start = { pts: new Map(pts), v: { ...A.mapView } }; moved = false;
    });
    view.addEventListener("pointermove", e => {
      if (!pts.has(e.pointerId) || !start) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      const b = svg.getBoundingClientRect(), per = start.v.w / b.width;
      if (pts.size === 1 && start.pts.size === 1) {
        const [sx, sy] = start.pts.get(e.pointerId) || [e.clientX, e.clientY], dx = e.clientX - sx, dy = e.clientY - sy;
        if (!moved && Math.hypot(dx, dy) < 5) return;
        if (start.v.w >= W && e.pointerType !== "mouse") return;  // the whole map: let the finger scroll the page
        moved = true; view.setPointerCapture(e.pointerId); view.classList.add("dragging");
        Object.assign(A.mapView, { x: start.v.x - dx * per, y: start.v.y - dy * per, w: start.v.w }); clampView(); apply();
      } else if (pts.size === 2 && start.pts.size === 2) {
        const [a0, b0] = [...start.pts.values()], [a1, b1] = [...pts.values()];
        const d0 = Math.hypot(a0[0] - b0[0], a0[1] - b0[1]), d1 = Math.hypot(a1[0] - b1[0], a1[1] - b1[1]); if (!d0) return;
        moved = true;
        const m0 = [(a0[0] + b0[0]) / 2 - b.left, (a0[1] + b0[1]) / 2 - b.top], m1 = [(a1[0] + b1[0]) / 2 - b.left, (a1[1] + b1[1]) / 2 - b.top];
        const w = Math.min(W, Math.max(W / ZMAX, start.v.w * d0 / d1)), mx = start.v.x + m0[0] * per, my = start.v.y + m0[1] * per;
        Object.assign(A.mapView, { w, x: mx - m1[0] * w / b.width, y: my - m1[1] * w / b.width }); clampView(); apply();
      }
    });
    const end = e => { pts.delete(e.pointerId); view.classList.remove("dragging"); start = pts.size ? { pts: new Map(pts), v: { ...A.mapView } } : null; };
    view.addEventListener("pointerup", end); view.addEventListener("pointercancel", end);
    view.addEventListener("click", e => { if (moved) { e.preventDefault(); e.stopPropagation(); moved = false; } }, true);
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
    return `<section class="at-hero at-home at-scene" data-scene="home"><div class="at-scene-bg" aria-hidden="true"></div><div class="at-wrap at-herogrid">
      <div class="at-mapcol"><h1>Where the songs came from</h1>
        <p class="lede">Every film song of two cinemas and the canons of the world's music capitals, placed on the map, sorted into genres and set against the waves of their industries and of music. Pick a place to begin.</p>
        <div class="at-toggle" role="group" aria-label="Size the pins by"><span class="mono">SIZE BY</span>${toggle("films", "Films")}${toggle("songs", "Canon songs")}${toggle("maestros", "Music capitals")}</div>
        <div id="at-map" class="at-map"><p class="muted">Drawing the map…</p></div></div>
      <div class="at-regs"><span class="mono k">REGISTERS</span>
        ${regs.map(([slug, r]) => `<a class="at-reg" href="#films" data-reg="${esc(slug)}"><b>${esc(regName(slug))}</b><span class="mono big">${fmt(sum(r.films))} films</span><span>${fmt(sum(r.songs))} songs · ${fmt(r.watch || 0)} films to watch</span></a>`).join("")}
        <div class="at-reg muted">Pakistani and Malayalam cinema: canons only for now, no register yet.</div>
        <span class="mono k">MAESTROS</span>
        <a class="at-reg" href="#atlas/maestros" data-reg="maestros"><b>Maestros' canons</b><span class="mono big">${fmt(canons.length)} maestros</span><span>${fmt(S.index.reduce((n, m) => n + (m.units || 0), 0))} songs · a duet counts once for each maestro</span></a></div>
    </div></section>
    <div class="at-wrap at-body">
      <section class="at-grid4" aria-label="Ways in">
        <a class="at-card at-way" href="#atlas/places"><span class="k mono">PLACES</span><b>${esc(pins().slice(0, 3).map(p => placeName(p.id)).join(", "))}</b><span>Country, then city where the register knows it.</span></a>
        <a class="at-card at-way" href="#atlas/genres"><span class="k mono">GENRES</span><b>Ghazal, qawwali, dance numbers</b><span>Music genres, film genres and themes, as a tree.</span></a>
        <a class="at-card at-way" href="#atlas/waves"><span class="k mono">WAVES</span><b>Silent era to streaming</b><span>Sourced eras and movements of film and of music, each on its timeline.</span></a>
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
      const ks = kids(P, id).map(k => node(k, depth + 1)).filter(Boolean).join("");
      const cap = (A.d.capitals || {})[id], mn = cap ? cap.maestros.length : 0;
      if (!f && !s && !mn && !ks && P[id].kind !== "world" && P[id].kind !== "region") return "";
      const counts = [f ? fmt(f) + " films" : "", s ? fmt(s) + " songs" : "", mn ? fmt(mn) + (mn === 1 ? " maestro" : " maestros") : ""].filter(Boolean).join(" · ");
      return `<li><a href="#atlas/place/${id}" class="at-node"><span>${esc(P[id].name)}${cap ? ' <span class="mono muted" title="Music capital">♪</span>' : ""}</span><span class="mono muted">${counts}</span></a>${ks ? `<ul>${ks}</ul>` : ""}</li>`;
    };
    return `<div class="at-wrap at-body"><h1 class="at-h1">Places</h1>
      <p class="lede">Each film sits in the most exact place its sources give: a city where the register knows it, else the country. A place counts the places inside it. Canon songs outside film take the maestro's home.</p>
      <div class="at-split"><ul class="at-tree">${kids(P, "world").map(k => node(k, 0)).join("")}</ul>
      <div class="at-map small" id="at-map"></div></div></div>`;
  }
  // A music capital: the picker's maestros whose home city it is, and the music waves they worked in or whose
  // rule names the place (atlas.json `capitals`).
  function capitalBlock(id) {
    const cap = (A.d.capitals || {})[id];
    if (!cap) return "";
    const Wv = L().waves;
    const waves = Object.entries(cap.waves).filter(([w]) => Wv[w]).map(([w, x]) => ["#atlas/wave/" + w, `${Wv[w].name} ${Wv[w].start}–${Wv[w].end || ""}${x.maestros ? " · " + x.maestros : ""}`]);
    const ms = cap.maestros.map(m => m.canon ? `<li><a href="#atlas/maestro/${esc(m.canon)}"><b>${esc(m.name)}</b></a> <span class="mono muted">canon</span></li>`
      : `<li>${esc(m.name)}${m.wikidata ? ` <a class="mono muted" href="https://www.wikidata.org/wiki/${esc(m.wikidata)}">${esc(m.wikidata)}</a>` : ""}</li>`).join("");
    return `${waves.length ? section("Music waves here", chips(waves), "cap-w-h") : ""}
      ${ms ? section("Maestros of " + L().places[id].name, `<ul class="at-cols">${ms}</ul>`, "cap-m-h") : ""}`;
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
    return `${sceneHead("place", id)}<div class="at-wrap">${crumbs(P, id, "place")}
      <div class="at-titlerow"><div><h1>${esc(p.name)}</h1><p class="lede">${esc(p.kind === "city" ? "City" : p.kind === "country" ? "Country" : p.kind === "state" ? "State or province" : p.kind === "region" ? "Region" : "Place")}${ind.length ? " · " + ind.map(([, x]) => esc(x.name)).join(", ") : ""}${p.wikidata ? ` · <a href="https://www.wikidata.org/wiki/${esc(p.wikidata)}">Wikidata</a>` : ""}</p></div>
      <dl class="at-stats">${f ? `<div><dt>FILMS</dt><dd>${fmt(f)}</dd></div><div><dt>FILM SONGS</dt><dd>${fmt(fs)}</dd></div>` : `<div><dt>CANONS</dt><dd>${fmt(Object.keys(e.songs || {}).length)}</dd></div>`}<div><dt>CANON SONGS</dt><dd>${fmt(s)}</dd></div></dl></div></div>${sceneTail()}
    <div class="at-wrap at-body">
      ${lastCity && lastCity < "1990s" ? `<p class="at-note">The register gives a film's city only to the ${esc(lastCity)}. Later films are placed in the country.</p>` : ""}
      <div class="at-split">
        ${f || !(A.d.capitals || {})[id] ? section("Films made here, by decade", f ? decadeChart(e.films, "Films made in " + p.name) : `<p class="muted">No register films are placed here.</p>`, "dec-h") : ""}
        <div>${children.length ? section("Inside " + p.name, bars(children.map(([k, n, m]) => [placeName(k), n || m, k]), { href: k => "#atlas/place/" + k }), "in-h") : ""}
          ${waves.length ? section("Waves of its cinema", chips(waves.map(([k, w]) => ["#atlas/wave/" + k, `${w.name} ${w.start}${w.end ? "–" + w.end : "–"}`])), "wv-h") : ""}</div>
      </div>
      ${capitalBlock(id)}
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
    return `${sceneHead("genre", id)}<div class="at-wrap">${crumbs(G, id, "genre")}
      <div class="at-titlerow"><div><h1>${esc(g.name)}</h1><p class="lede">${esc({ music: "Music genre", film: "Film genre", theme: "Theme" }[g.kind] || "Genre")}${g.wikidata ? ` · <a href="https://www.wikidata.org/wiki/${esc(g.wikidata)}">Wikidata ${esc(g.wikidata)}</a>` : ""}</p></div>
      <dl class="at-stats">${f ? `<div><dt>FILMS</dt><dd>${fmt(f)}</dd></div>` : ""}<div><dt>CANON SONGS</dt><dd>${fmt(s)}</dd></div></dl></div></div>${sceneTail()}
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
    const Wv = L().waves, y1 = new Date().getFullYear(), Y0 = A.ind === "music" ? 1780 : 1910, Y1 = Math.ceil((y1 + 4) / 10) * 10;
    const pos = y => (100 * (y - Y0) / (Y1 - Y0)).toFixed(2);
    const lanesFor = ind => {
      const ws = Object.entries(Wv).filter(([, w]) => w.industry === ind).sort((a, b) => a[1].start - b[1].start);
      const eraList = ws.filter(([, w]) => w.kind === "era"), lanes = eraList.length ? [{ kind: "ERAS", list: eraList }] : [], mv = ws.filter(([, w]) => w.kind !== "era");
      const rows = [];
      for (const it of mv) { const row = rows.find(r => r[r.length - 1][1].end && r[r.length - 1][1].end < it[1].start); if (row) row.push(it); else rows.push([it]); }
      rows.forEach((r, i) => lanes.push({ kind: i ? "" : "MOVEMENTS", list: r, mv: true }));
      return lanes;
    };
    const inds = [["bollywood", "Bollywood (Hindi film)"], ["hollywood", "Hollywood (American film)"], ["music", "Music (beside the film waves)"]].filter(([k]) => showInds().includes(k));
    const fallback = A.ind === "music" ? Object.keys(Wv).filter(k => Wv[k].industry === "music").sort((a, b) => songsTotal(entry("wave", b)) - songsTotal(entry("wave", a)))[0] : "bw-golden-age";
    const sel = A.wave && Wv[A.wave] && showInds().includes(Wv[A.wave].industry) ? A.wave : fallback;
    const w = Wv[sel], e = entry("wave", sel);
    const top = Object.entries(e.songs).map(([c, by]) => [canonName(c), sum(by), c]).sort((a, b) => b[1] - a[1]).slice(0, 5);
    const flt = (k, label) => `<button type="button" data-ind="${k}" aria-pressed="${A.ind === k}">${label}</button>`;
    const [cy0, cy1] = centuryYears(), cy = A.waveYear && A.waveYear >= cy0 && A.waveYear <= cy1 ? A.waveYear : cy0;
    return `${sceneHead("waves", "")}<div class="at-wrap"><div class="at-titlerow"><div><h1>Waves</h1>
      <p class="lede">${A.ind === "music" ? "Movements of music on their own timeline, beside the film waves, each from cited sources. A song joins a wave when its year, genre, place or maestro meets the wave's rule; counts come from the canons built so far, not every song of a wave." : "Eras and movements of two film industries, each from a cited source. Play the century to run through the years, one at a time, as each wave rises and passes."}</p></div>
      <div class="at-toggle" role="group" aria-label="Industry">${flt("both", "Both cinemas")}${flt("bollywood", "Bollywood")}${flt("hollywood", "Hollywood")}${flt("music", "Music")}</div></div>
      <div class="at-playrow"><button type="button" class="at-play" data-play-century aria-pressed="false">▶ Play the century</button>
        <label class="at-scrub"><span class="sr">Year</span><input type="range" min="${cy0}" max="${cy1}" step="1" value="${cy}" data-dec-scrub aria-valuetext="${cy}"></label>
        <span class="mono muted small">${cy0} to ${cy1}</span></div>
      <div class="at-wavestage"><div class="at-yearstage" data-yearstage><div class="yr" aria-hidden="true">${A.waveYear ? cy : cy0}</div><div class="pics"></div></div><div class="at-readout" aria-live="polite"><p class="muted">Press play, or move the slider, to run through the years. Each year shows its films and the waves alive in it.</p></div></div>
      <section class="at-card at-timeline" aria-label="Timeline"><div class="inner">
        ${inds.map(([ind, name]) => `<h2>${esc(name)}</h2>${lanesFor(ind).map((lane, li) => `<div class="lane"><span class="mono k">${lane.kind}</span><div class="track"><i class="ph" hidden aria-hidden="true"></i>
          ${lane.list.map(([id, x], i) => `<button type="button" data-wave="${id}" aria-pressed="${id === sel}" class="${lane.mv ? "mv" : "era e" + (i % 6)}${ind === "hollywood" ? " hw" : ind === "music" ? " mu" : ""}" style="left:${pos(Math.max(x.start, Y0))}%;width:calc(${(pos((x.end || y1) + 1) - pos(Math.max(x.start, Y0))).toFixed(2)}% - 2px)" title="${esc(x.name)}, ${x.start}${x.end ? "–" + x.end : " on"}">${esc(x.name)}</button>`).join("")}</div></div>`).join("")}`).join("")}
        <div class="lane"><span></span><div class="axis mono">${[0, 1, 2, 3, 4, 5, 6].map(i => `<span>${Math.round(Y0 + i * (Y1 - Y0) / 6)}</span>`).join("")}</div></div>
      </div></section></div></section>
      <div class="at-wrap at-body">
      <section class="at-card at-wavecard" aria-live="polite">
        <div><span class="k mono">${esc((w.industry === "bollywood" ? "Bollywood " : w.industry === "music" ? "Music " : "Hollywood ") + w.kind)}</span><h2>${esc(w.name)}</h2>
          <p class="mono muted">${w.start} to ${w.end || "today"}</p><p>${esc(w.definition || "")}</p><a class="at-btn" href="#atlas/wave/${sel}">Open this wave</a></div>
        <dl class="at-stats light">${w.industry === "music" ? `<div><dt>CANON SONGS</dt><dd>${fmt(songsTotal(e))}</dd></div><div><dt>CANONS</dt><dd>${fmt(Object.keys(e.songs).length)}</dd></div>` : `<div><dt>FILMS</dt><dd>${fmt(filmsTotal(e))}</dd></div><div><dt>FILM SONGS</dt><dd>${fmt(sum(e.film_songs))}</dd></div>`}</dl>
        <div><span class="k mono">MOST HEARD CANONS</span>${top.length ? bars(top, { href: c => "#atlas/maestro/" + c }) : `<p class="muted">No canon songs yet.</p>`}</div>
      </section>
      ${section("Noticed", obsCards(obsFor("#atlas/waves")), "obs-h")}</div>`;
  }
  function wavePage(id) {
    if (isMusic(id)) return musicWavePage(id);
    const w = L().waves[id], e = entry("wave", id), host = s => { try { return new URL(s).hostname.replace(/^www\./, ""); } catch { return s; } };
    const ind = L().industries[w.industry] || {};
    return `${sceneHead("wave", id)}<div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/waves">Waves</a><span aria-hidden="true">/</span><span>${esc(ind.name || w.industry)}</span></nav>
      <div class="at-titlerow"><div><h1>${esc(w.name)}</h1><p class="lede">${esc(cap2(w.kind))} of ${esc(ind.name || w.industry)}, ${w.start} to ${w.end || "today"}</p></div>
      <dl class="at-stats"><div><dt>FILMS</dt><dd>${fmt(filmsTotal(e))}</dd></div><div><dt>FILM SONGS</dt><dd>${fmt(sum(e.film_songs))}</dd></div><div><dt>CANON SONGS</dt><dd>${fmt(songsTotal(e))}</dd></div></dl></div></div>${sceneTail()}
    <div class="at-wrap at-body">
      <section class="at-sec"><p class="at-def">${esc(w.definition || "")}</p>${(w.sources || []).length ? `<p class="muted small">Sources: ${w.sources.map(s => `<a href="${esc(s)}">${esc(host(s))}</a>`).join(" · ")}</p>` : ""}</section>
      ${filmsTotal(e) ? section("Films, by decade", decadeChart(e.films, w.name + " films"), "fd-h") : ""}
      ${songsTotal(e) ? section("Voices of the wave", canonTable(e.songs), "who-h") : ""}
      ${filmsTotal(e) ? filmsBlock("wave", id) : ""}
    </div>`;
  }
  const cap2 = s => s ? s[0].toUpperCase() + s.slice(1) : s;
  // A music wave (industry `music`): its scene is the medium of its time, its body the canons' songs in it and
  // the picker's maestros active in it (the wave's shelf, `lenses/shelves.json`).
  const hostOf = s => { try { return new URL(s).hostname.replace(/^www\./, ""); } catch { return s; } };
  function musicWavePage(id) {
    const w = L().waves[id], e = entry("wave", id), n = songsTotal(e);
    const med = mediumOf(id);
    return `${sceneHead("wave", id)}<div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/waves" data-ind-go="music">Waves</a><span aria-hidden="true">/</span><span>Music</span></nav>
      <div class="at-titlerow"><div><h1>${esc(w.name)}</h1><p class="lede">Movement in music, ${w.start} to ${w.end || "today"} · heard on ${esc(MEDIUM[med].name)}</p></div>
      <dl class="at-stats"><div><dt>CANON SONGS</dt><dd>${fmt(n)}</dd></div><div><dt>CANONS</dt><dd>${fmt(Object.keys(e.songs).length)}</dd></div><div><dt>ON THE PICKER</dt><dd data-shelf-n>…</dd></div></dl></div></div>${sceneTail()}
    <div class="at-wrap at-body">
      <section class="at-sec"><p class="at-def">${esc(w.definition || "")}</p>${(w.sources || []).length ? `<p class="muted small">Sources: ${w.sources.map(s => `<a href="${esc(s)}">${esc(hostOf(s))}</a>`).join(" · ")}</p>` : ""}
        <p class="muted small">Counts come from the canons built so far, not from every song of the wave.</p></section>
      ${n ? section("Voices of the wave", canonTable(e.songs), "who-h") : `<p class="muted">No canon built so far has songs in this wave.</p>`}
      ${section("Noticed", obsCards(obsFor("#atlas/wave/" + id)), "obs-h")}
      <section class="at-sec" aria-labelledby="shelf-h"><h2 id="shelf-h">Maestros of the wave</h2><div data-wave-shelf="${esc(id)}"><p class="muted">Loading…</p></div></section>
    </div>`;
  }
  async function portraits() { try { return (await shard("canon/images.json")).maestros || {}; } catch { return {}; } }
  async function shelfLens() { try { return await shard("canon/atlas/lenses/shelves.json"); } catch { return { shelves: [] }; } }
  async function fillWaveShelf(main) {
    const box = main.querySelector("[data-wave-shelf]"); if (!box) return;
    const id = box.dataset.waveShelf, [S2, P] = await Promise.all([shelfLens(), portraits()]);
    const sh = (S2.shelves || []).find(x => x.id === "wave-" + id), ms = sh ? sh.members : [];
    const nEl = main.querySelector("[data-shelf-n]"); if (nEl) nEl.textContent = fmt(ms.length);
    box.innerHTML = ms.length ? `<p class="small muted">Maestros on the picker whose working years, genre or home meet the wave's rule${sh.about ? "" : ""}. A face with a canon opens it; the others open their home city.</p>
      <div class="at-wall at-faces">${ms.map(m => { const pic = (P[m.wikidata] || {}).thumb, href = m.canon ? "#atlas/maestro/" + m.canon : (m.place || [])[0] ? "#atlas/place/" + m.place[0] : "#atlas/waves";
        return tile(href, m.name, [placeName((m.place || [])[0] || ""), m.canon ? "canon" : ""].filter(Boolean).join(" · "), pic, (P[m.wikidata] || {}).credit || ""); }).join("")}</div>`
      : `<p class="muted">No maestro on the picker meets this wave yet.</p>`;
    stagger(box);
  }

  // The medium a music wave was heard on, from its years (78 rpm shellac, the LP, the cassette, the CD, streams)
  const MEDIUM = { shellac: { name: "78 rpm shellac" }, vinyl: { name: "the long-playing record" }, cassette: { name: "cassette tape" }, cd: { name: "the compact disc" }, stream: { name: "streams" }, score: { name: "the printed score and the concert hall" } };
  const MEDIUM_OF = { "mw-cassette": "cassette", "mw-record-radio": "shellac", "mw-viennese-classicism": "score" };
  function mediumOf(id) {
    const w = L().waves[id] || {}, end = w.end || new Date().getFullYear(), mid = (w.start + end) / 2;
    if (MEDIUM_OF[id]) return MEDIUM_OF[id];
    if (end < 1900) return "score";
    if (mid < 1950) return "shellac";
    if (mid < 1978) return "vinyl";
    if (mid < 1992) return "cassette";
    if (w.start >= 2000) return "stream";
    return "cd";
  }
  // songs per decade across the wave's span (canon songs only), and the busiest voices
  function waveDecades(id) {
    const w = L().waves[id], e = entry("wave", id), by = flat(e.songs), end = w.end || new Date().getFullYear();
    const D = []; for (let y = w.start - (w.start % 10); y <= end; y += 10) D.push(y + "s");
    return { D, by, voices: Object.entries(e.songs).map(([c, v]) => [c, sum(v)]).sort((a, b) => b[1] - a[1]).slice(0, 6) };
  }
  function vizMedium(id, w, h) {
    const wv = L().waves[id], med = mediumOf(id), { D, by, voices } = waveDecades(id), max = Math.max(1, ...D.map(d => by[d] || 0)), tot = sum(by);
    const end = wv.end || "today", cx = Math.min(w * .32, h * .62), cy = h / 2, R = Math.min(h * .46, w * .3), say0 = `${wv.name}, ${wv.start} to ${end}, heard on ${MEDIUM[med].name}`;
    let vx = cx + R + 60;
    const vy = 34, voiceList = () => voices.length && vx < w - 120 ? `<g class="voices">${voices.map(([c, n], i) => vLink(c, `<text x="${vx}" y="${vy + i * 30}" class="vn">${esc(canonName(c))}</text><text x="${vx}" y="${vy + 14 + i * 30}" class="vc">${fmt(n)} songs</text>`)).join("")}</g>` : "";
    let art = "", say = "";
    if (med === "shellac" || med === "vinyl" || med === "score") {
      // a record on a turntable: one groove ring per decade, brighter where the canons have more songs
      const rings = D.map((d, i) => { const r = R * (.36 + .6 * (i + .5) / D.length), a = .15 + .85 * ((by[d] || 0) / max);
        return `<circle cx="${cx}" cy="${cy}" r="${r.toFixed(1)}" class="groove" style="--a:${a.toFixed(2)}"><title>${esc(`${d}: ${fmt(by[d] || 0)} canon songs`)}</title></circle>`; }).join("");
      const label = `<circle cx="${cx}" cy="${cy}" r="${(R * .3).toFixed(1)}" class="label"/><text x="${cx}" y="${cy - 4}" class="lt" style="font-size:${Math.min(13, R * .6 / (Math.min(26, wv.name.length) * .52)).toFixed(1)}px">${esc(wv.name.length > 26 ? wv.name.slice(0, 25) + "…" : wv.name)}</text><text x="${cx}" y="${cy + 14}" class="ly">${wv.start}–${wv.end || ""}</text><circle cx="${cx}" cy="${cy}" r="3" class="hole"/>`;
      const arm = `<g class="arm"><circle cx="${(cx + R * 1.02).toFixed(1)}" cy="${(cy - R * .9).toFixed(1)}" r="9" class="pivot"/><path d="M${(cx + R * 1.02).toFixed(1)} ${(cy - R * .9).toFixed(1)} L${(cx + R * .78).toFixed(1)} ${(cy + R * .1).toFixed(1)} L${(cx + R * .62).toFixed(1)} ${(cy + R * .3).toFixed(1)}" class="tone"/></g>`;
      art = `<g class="m-${med}"><g class="disc spin m-${med}" style="transform-origin:${cx}px ${cy}px"><circle cx="${cx}" cy="${cy}" r="${R.toFixed(1)}" class="vinyl"/>${rings}<circle cx="${cx}" cy="${cy}" r="${(R * .3).toFixed(1)}" class="label"/><circle cx="${cx + R * .2}" cy="${cy}" r="2" class="hole"/></g>${label.replace(/<circle[^>]*class="label"\/>/, "")}</g>${med === "score" ? "" : arm}`;
      say = `${say0}: a record whose grooves are its decades, brighter where the canons have more songs (${fmt(tot)} in all).`;
    } else if (med === "cassette") {
      const bw = Math.min(w * .52, h * 1.55), bh = bw * .62, x0 = 24, y0 = cy - bh / 2, half = Math.ceil(D.length / 2);
      const left = D.slice(0, half).reduce((a, d) => a + (by[d] || 0), 0), right = tot - left, rr = v => bh * .12 + bh * .16 * Math.sqrt(v / Math.max(1, tot));
      const reel = (x, v) => `<g class="reel spin" style="transform-origin:${x}px ${cy + bh * .06}px"><circle cx="${x}" cy="${cy + bh * .06}" r="${rr(v).toFixed(1)}" class="tape"/><circle cx="${x}" cy="${cy + bh * .06}" r="${(bh * .1).toFixed(1)}" class="hub"/>${[0, 60, 120].map(a => `<rect x="${x - 2}" y="${cy + bh * .06 - bh * .1}" width="4" height="${bh * .2}" transform="rotate(${a} ${x} ${cy + bh * .06})" class="spoke"/>`).join("")}</g>`;
      art = `<rect x="${x0}" y="${y0}" width="${bw}" height="${bh}" rx="12" class="shell"/><rect x="${x0 + bw * .07}" y="${y0 + bh * .08}" width="${bw * .86}" height="${bh * .26}" rx="4" class="sticker"/>
        <text x="${x0 + bw * .1}" y="${y0 + bh * .2}" class="lt l">${esc(wv.name)}</text><text x="${x0 + bw * .1}" y="${y0 + bh * .3}" class="ly l">${wv.start}–${wv.end || ""} · side A ${D[0] || ""} · side B ${D[half] || D[D.length - 1] || ""}</text>
        <rect x="${x0 + bw * .2}" y="${y0 + bh * .42}" width="${bw * .6}" height="${bh * .3}" rx="${bh * .15}" class="window"/>${reel(x0 + bw * .32, left)}${reel(x0 + bw * .68, right)}<path d="M${x0 + bw * .25} ${y0 + bh} l${bw * .06} -${bh * .14} h${bw * .38} l${bw * .06} ${bh * .14}" class="lip"/>`;
      vx = x0 + bw + 40;
      say = `${say0}: a tape whose reels hold the canons' songs of its first and second halves (${fmt(left)} and ${fmt(right)}).`;
    } else {
      // a stream or a disc: a player bar with one waveform column per year-decade
      const x0 = 24, x1 = Math.min(w - 260, w * .6, x0 + 64 * Math.max(3, D.length)), bwid = (x1 - x0) / Math.max(1, D.length), base = cy + 30;
      const cols = D.map((d, i) => { const v = by[d] || 0, bh = 6 + (h * .45) * Math.sqrt(v / max);
        return `<rect x="${(x0 + i * bwid + bwid * .15).toFixed(1)}" y="${(base - bh).toFixed(1)}" width="${(bwid * .7).toFixed(1)}" height="${bh.toFixed(1)}" rx="3" class="col" style="--i:${i}"><title>${esc(`${d}: ${fmt(v)} canon songs`)}</title></rect>`; }).join("");
      art = `${med === "cd" ? `<circle cx="${x0 + 60}" cy="${cy - h * .3}" r="0" class="cdg"/>` : ""}${cols}<rect x="${x0}" y="${base + 14}" width="${x1 - x0}" height="4" rx="2" class="ptrack"/><rect x="${x0}" y="${base + 14}" width="${(x1 - x0) * .35}" height="4" rx="2" class="prog"/>
        ${D.length ? `<text x="${x0}" y="${base + 36}" class="ly l">${D[0]}</text><text x="${x1}" y="${base + 36}" class="ly r">${D[D.length - 1]}</text>` : ""}<text x="${x0}" y="${cy - h * .32}" class="lt l">${esc(wv.name)}</text>`;
      vx = x1 + 40;
      say = `${say0}: a player whose waveform is its decades, taller where the canons have more songs (${fmt(tot)} in all).`;
    }
    return { say: say + (voices.length ? ` Busiest voices: ${voices.slice(0, 3).map(([c]) => canonName(c)).join(", ")}.` : " No canon built so far has songs in it."), cls: "mediumbox",
      svg: `<svg class="medium" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(say0)}">${art}${voiceList()}</svg>` };
  }


  // ---------------------------------------------------------------- more and decades
  // decades with a register film or a canon song: the decade pages that exist
  function knownDecades() {
    const ds = new Set(), add = by => { for (const d of Object.keys(by || {})) if (/^\d{4}s$/.test(d)) ds.add(d); };
    for (const r of Object.values(A.d.registers)) add(r.films);
    for (const c of Object.values(A.d.canons)) add(c.songs);
    return [...ds].sort();
  }
  function morePage() {
    const list = knownDecades().filter(d => Object.values(A.d.registers).some(r => r.films[d]));
    const tot = d => Object.values(A.d.registers).reduce((a, r) => a + (r.films[d] || 0), 0);
    return `<div class="at-wrap at-body"><h1 class="at-h1">More ways in</h1>
      ${section("Decades", `<div class="at-decades">${list.map(d => `<a class="at-card" href="#atlas/decade/${d}"><b>${d}</b><span class="mono muted">${fmt(tot(d))} films</span></a>`).join("")}</div>`, "d-h")}
      ${section("Lenses", `<div class="at-grid3">
        <a class="at-card at-way" href="#films"><span class="k mono">FILMS</span><b>Film registers</b><span>Every Hindi and American film with its songs.</span></a>
        <a class="at-card at-way" href="#atlas/gems"><span class="k mono">GEMS</span><b>The gem ride</b><span>Every song tagged as a gem, one at a time, from the window of its own wave's train, car or bus.</span></a>
        <a class="at-card at-way" href="#atlas/maestros"><span class="k mono">MAESTROS</span><b>All maestros</b><span>The crate of every canon, with ragas, words and gems inside.</span></a>
        <a class="at-card at-way" href="#atlas/lens/borrowed-tunes"><span class="k mono">LENS · HINDI FILM</span><b>Borrowed tunes</b><span>Songs reported as taken from an earlier tune, from where and when.</span></a>
        <a class="at-card at-way" href="#atlas/lens/lyric-words"><span class="k mono">LENS · HINDI FILM LYRICS</span><b>How the words changed</b><span>When the words of film songs turned, who sang them and which lyricists were ahead, from the full lyrics of 25,056 songs (counts only).</span></a>
        <a class="at-card at-way" href="#atlas/lens/ragas"><span class="k mono">LENS · HINDI FILM</span><b>Ragas by decade</b><span>Which ragas each decade's film songs were set in.</span></a>
        <a class="at-card at-way" href="#atlas/lens/people"><span class="k mono">LENS · PEOPLE</span><b>Degrees of Lata</b><span>Who worked with whom: chains between any two people, most partners, bridges.</span></a>
        <a class="at-card at-way" href="world.html"><span class="k mono">LENS · PEOPLE</span><b>The world as a network</b><span>Over 100,000 musicians in one connected web: find anyone, and the chain between any two.</span></a>
        <a class="at-card at-way" href="#atlas/lens/teams"><span class="k mono">LENS · FILMS</span><b>Teams</b><span>Composers and lyricists who worked together most, film by film.</span></a>
        <a class="at-card at-way" href="#atlas/lens/studios"><span class="k mono">LENS · FILMS</span><b>Studios and banners</b><span>The banners that made the most films, by decade.</span></a>
        <a class="at-card at-way" href="#atlas/lens/languages"><span class="k mono">LENS · SONGS</span><b>Languages</b><span>The languages each canon sang in.</span></a></div>`, "l-h")}</div>`;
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
    const prev = (y - 10) + "s", next = (y + 10) + "s", known = knownDecades();
    return `${sceneHead("decade", d)}<div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><span>Decades</span></nav>
      <div class="at-titlerow"><div><h1>The ${esc(d)}</h1><p class="lede">${[known.includes(prev) ? `<a href="#atlas/decade/${prev}">← ${prev}</a>` : "", known.includes(next) ? `<a href="#atlas/decade/${next}">${next} →</a>` : ""].filter(Boolean).join(" · ")}</p></div>
      <dl class="at-stats">${regs.map(([s, r]) => `<div><dt>${esc(r.name.toUpperCase())} FILMS</dt><dd>${fmt(r.films[d])}</dd></div>`).join("")}</dl></div></div>${sceneTail()}
    <div class="at-wrap at-body">
      ${waves.length ? section("Waves", chips(waves.map(([k, w]) => ["#atlas/wave/" + k, `${w.name} ${w.start}–${w.end || ""}`])), "w-h") : ""}
      <div class="at-split">${section("Countries", placeBars(k => P[k].kind === "country"), "c-h")}
        ${section("Cities", placeBars(k => P[k].kind === "city" && (P[P[k].parent] || {}).kind !== "city"), "ci-h")}</div>
      ${section("Films in pictures", `<div id="at-dwall" data-dec="${esc(d)}"><button type="button" class="at-btn" data-load-wall>Show the films in pictures</button></div>`, "fp-h")}
      <div class="at-split">${section("Voices", canons.length ? bars(canons, { href: c => "#atlas/maestro/" + c }) : `<p class="muted">No canon songs.</p>`, "v-h")}
        ${section("Genres", bars(top("genre", 10).map(([k, f, s]) => [genreName(k) + (f ? " (films)" : " (songs)"), f || s, k]), { href: k => "#atlas/genre/" + k }), "g-h")}</div>
    </div>`;
  }

  // ---------------------------------------------------------------- image walls
  // Pictures are Commons' own scaled copies (Wikidata's image or poster, licence checked); credits.html names each.
  function tile(href, name, sub, src, credit, cls = "") {
    return `<a class="at-tile${cls}" href="${esc(href)}"${credit ? ` title="${esc(credit)}"` : ""}><span class="ph" aria-hidden="true">${esc(initials(name))}${okImg(src) ? `<img src="${esc(src)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">` : ""}</span><b>${esc(name)}</b>${sub ? `<span class="mono">${esc(sub)}</span>` : ""}</a>`;
  }
  const filmTile = (reg, d, f) => tile(`#atlas/film/${reg}/${d}/${f.id}`, f.t, [f.y, f.n ? plural(f.n, "song") : ""].filter(Boolean).join(" · "), f.img && f.img.thumb, f.img && f.img.credit);
  // Every page's pictures (art.json): the place, genre or wave's own Commons picture and its films' free pictures.
  // A page with no pictures of its own borrows its parent's (a city its state's, a song genre its family's, a
  // wave its industry's films), else all films'.
  function artKeys(h) {
    const p = h.split("/").slice(1), up = (table, id) => { const out = []; let k = id; while (k && table[k] && !out.includes(k)) { out.push(k); k = table[k].parent; } return out; };
    if (p[0] === "place" && p[1]) return [...up(L().places, p[1]).map(k => "place:" + k), "all"];
    if (p[0] === "genre" && p[1]) return [...up(L().genres, p[1]).map(k => "genre:" + k), "all"];
    if (p[0] === "wave" && p[1] && isMusic(p[1])) return [`wave:${p[1]}`];  // a music wave borrows no film pictures
    if (p[0] === "wave" && p[1]) { const w = L().waves[p[1]] || {}, reg = ((L().industries || {})[w.industry] || {}).register; return [`wave:${p[1]}`, ...(reg ? [`reg:${reg}`] : []), "all"]; }
    if (p[0] === "lens" && p[1] === "people" && PP.reg) return ["lens:people", `reg:${PP.reg}`, "all"];
    if (p[0] === "lens" && p[1] === "lyric-words") return ["lens:lyric-words", "genre:hindi-film-song", "reg:hindi-films"];
    if (["decade", "lens"].includes(p[0]) && p[1]) return [`${p[0]}:${p[1]}`, "all"];
    if (p[0] === "raga") return ["lens:ragas", "all"];
    if (p[0] === "places") return ["place:world", "all"];
    if (p[0] === "maestro" && p[1]) { const c = A.d.canons[p[1]] || {}; return [`maestro:${p[1]}`, ...(c.home && c.home.place ? [`place:${c.home.place}`] : []), "all"]; }
    if (["genres", "waves", "more"].includes(p[0]) || h === "atlas" || h === "") return ["all"];
    return [];
  }
  async function paintArt(main, h) {
    const keys = artKeys(h), hero = main.querySelector(".at-hero > .at-wrap"), lede = !hero && (main.querySelector(".at-body > .at-titlerow") || main.querySelector(".at-body > .at-h1 + .lede") || main.querySelector(".at-body > .at-h1"));
    if (!keys.length || (!hero && !lede) || main.querySelector(".at-art")) return;
    let art;
    try { art = (await shard("canon/atlas/art.json")).art || {}; } catch { return; }
    if (route() !== h || !main.contains(hero || lede)) return;
    const own = art[keys[0]] || {}, lead = own.img && okImg(own.img.thumb) ? own.img : null;
    let films = ((keys.map(k => art[k]).find(a => a && (a.films || []).length) || {}).films || []).filter(f => okImg(f.thumb));
    const mw = (h.match(/^atlas\/wave\/(.+)$/) || [])[1];
    const gg = (h.match(/^atlas\/genre\/(.+)$/) || [])[1];
    if (gg && !filmsTotal(entry("genre", gg)) && motifOf(gg) && !["lamps", "mehfil", "stage", "rain", "night", "desert", "marquee"].includes(motifOf(gg))) {
      const ps = Object.keys(entry("genre", gg).songs).map(c => ({ thumb: (A.d.canons[c] || {}).portrait })).filter(f => okImg(f.thumb));
      if (ps.length) films = ps;  // a world genre with no films: its voices' portraits, not film posters
    }
    const ms = (h.match(/^atlas\/maestro\/(.+)$/) || [])[1], mc = ms && A.d.canons[ms];
    if (mc && !mc.film) {  // a canon with no film songs: the voices of its music waves and genre, not film posters
      const near = new Set(Object.entries(A.d.entries.wave).filter(([k, e]) => isMusic(k) && (e.songs || {})[ms]).flatMap(([, e]) => Object.keys(e.songs || {})));
      for (const g of (mc.home && mc.home.genres) || []) for (const k of Object.keys(entry("genre", g).songs || {})) near.add(k);
      let ps = [...near].filter(k => k !== ms).map(k => ({ thumb: (A.d.canons[k] || {}).portrait })).filter(f => okImg(f.thumb));
      if (ps.length < 4) ps = Object.entries(A.d.canons).filter(([k, x]) => !x.film && k !== ms).map(([, x]) => ({ thumb: x.portrait })).filter(f => okImg(f.thumb));
      films = ps;
    }
    const pl = (h.match(/^atlas\/place\/(.+)$/) || [])[1];
    if (pl && !filmsTotal(placeEntry(pl)) && songsTotal(placeEntry(pl))) {  // a music capital with no films: its voices
      let ps = Object.keys(placeEntry(pl).songs || {}).map(k => ({ thumb: (A.d.canons[k] || {}).portrait })).filter(f => okImg(f.thumb));
      if (ps.length < 4) ps = [...ps, ...Object.values(A.d.canons).filter(x => !x.film).map(x => ({ thumb: x.portrait })).filter(f => okImg(f.thumb) && !ps.some(q => q.thumb === f.thumb))];
      films = ps;
    }
    if (mw && isMusic(mw)) films = Object.keys(entry("wave", mw).songs).map(c => ({ thumb: (A.d.canons[c] || {}).portrait })).filter(f => okImg(f.thumb));  // its voices' portraits
    if (!films.length && !lead) return;
    const sc = main.querySelector(".at-scene");
    if (sc) {
      sceneBg(sc, lead, films);
      const cap = document.createElement("p"); cap.className = "at-scene-cred";
      cap.innerHTML = `${lead ? esc(lead.credit) + " · " : ""}Pictures from Wikimedia Commons under free licences · <a href="credits.html">credits</a>`;
      (sc.querySelector(".at-downrow") || sc.querySelector(".at-herogrid"))?.appendChild(cap);
      return;
    }
    const box = document.createElement("div");
    box.className = "at-art" + (lead ? " has-lead" : "") + (hero ? "" : " on-page");
    box.innerHTML = `${lead ? `<figure class="lead"><a href="${esc(lead.page)}"><img src="${esc(lead.thumb.replace(/\/250px-/, "/500px-"))}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="if (this.src.includes('/500px-')) this.src = this.src.replace('/500px-', '/250px-'); else this.closest('figure').remove()"></a><figcaption>${esc(lead.credit)}</figcaption></figure>` : ""}
      ${films.length ? `<div class="strip">${films.map(f => `<a class="frame" href="#atlas/film/${esc(f.r)}/${esc(f.d)}/${f.id}" title="${esc(f.t + (f.y ? ` (${f.y})` : "") + ". " + f.credit)}"><img src="${esc(f.thumb)}" alt="${esc(f.t)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.parentNode.remove()"></a>`).join("")}</div>` : ""}
      <p class="cap">Pictures from Wikimedia Commons under free licences · <a href="credits.html">credits</a></p>`;
    if (hero) hero.appendChild(box); else lede.after(box);
    stagger(box);
  }
  // ---------------------------------------------------------------- scenes
  // Each page opens on a full-screen scene (Amitabh, 12 Dec 2026): its films' free pictures drifting behind, one
  // picture of what the page holds in front (a place's skyline, a genre's river of voices, a wave's beam across the
  // century, a maestro's record, a decade's reel), and a sentence that says the same in words. The lists and
  // tables follow below it. Drawn after the page, sized to the screen; nothing moves under reduced motion.
  const hueOf = s => { let h = 7; for (const ch of String(s)) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; };
  const decRange = keys => { const ds = keys.filter(d => /^\d{4}s$/.test(d)).map(DEC).sort((a, b) => a - b); if (!ds.length) return [];
    const out = []; for (let y = ds[0]; y <= ds[ds.length - 1]; y += 10) out.push(y + "s"); return out; };
  const flat = map => { const out = {}; for (const by of Object.values(map || {})) for (const [d, n] of Object.entries(by)) out[d] = (out[d] || 0) + n; return out; };
  const rnd = seed => () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
  const sceneHead = (kind, id) => `<section class="at-hero at-scene" data-scene="${kind}" data-id="${esc(id)}" style="--sh:${hueOf(kind + id)}"><div class="at-scene-bg" aria-hidden="true"></div>`;
  const sceneTail = () => `<figure class="at-viz at-wrap" data-viz><div class="at-vizbox"></div><figcaption class="at-scene-sum"></figcaption></figure>
    <div class="at-wrap at-downrow"><button type="button" class="at-down" data-down>Lists, tables and films below <span aria-hidden="true">↓</span></button></div></section>`;
  // a smooth line through points (Catmull-Rom as cubic Béziers)
  function smooth(pts) {
    if (pts.length < 3) return pts.map(([x, y], i) => (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1)).join("");
    let d = `M${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6], c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += `C${c1.map(v => v.toFixed(1)).join(" ")} ${c2.map(v => v.toFixed(1)).join(" ")} ${p2[0].toFixed(1)} ${p2[1].toFixed(1)}`;
    }
    return d;
  }
  const decLabel = (d, per) => per < 48 ? "’" + d.slice(2) : d;

  // A place: each decade a building as tall as the films made there; its lit windows are canon songs.
  function vizSkyline(id, w, h) {
    const e = placeEntry(id), F = flat(e.films), S2 = flat(e.songs), D = decRange([...Object.keys(F), ...Object.keys(S2)]);
    if (!D.length) return null;
    const useF = Object.values(F).some(Boolean), V = useF ? F : S2, maxV = Math.max(1, ...D.map(d => V[d] || 0)), maxS = Math.max(1, ...D.map(d => S2[d] || 0));
    const ground = h - 26, bw = w / D.length, r = rnd(hueOf(id) + 11);
    const stars = Array.from({ length: 40 }, () => `<circle cx="${(r() * w).toFixed(0)}" cy="${(r() * ground * .55).toFixed(0)}" r="${(r() * 1.2 + .3).toFixed(1)}" class="star" style="--d:${(r() * 4).toFixed(1)}s"></circle>`).join("");
    let lit = 0;
    const blds = D.map((d, i) => {
      const v = V[d] || 0, bh = v ? 18 + (ground - 70) * Math.sqrt(v / maxV) : 4, x = i * bw + bw * .12, bwid = bw * .76, y = ground - bh;
      const cols = Math.max(1, Math.floor((bwid - 6) / 11)), rows = Math.max(0, Math.floor((bh - 10) / 14)), slots = cols * rows;
      const on = Math.round(slots * Math.min(1, (S2[d] || 0) / maxS)), pick = new Set(); const rr = rnd(i * 97 + 5);
      while (pick.size < on) pick.add(Math.floor(rr() * slots));
      const gx = (bwid - cols * 11 + 5) / 2;
      const wins = [...pick].map(k => { lit++; const cx = x + gx + (k % cols) * 11, cy = y + 8 + Math.floor(k / cols) * 14;
        return `<rect x="${cx.toFixed(1)}" y="${cy.toFixed(1)}" width="6" height="8" rx="1" class="win${lit % 7 === 0 ? " tw" : ""}" style="--d:${(rr() * 5).toFixed(1)}s"></rect>`; }).join("");
      const tip = `${d}: ${fmt(F[d] || 0)} films, ${fmt(S2[d] || 0)} canon songs`;
      return `<g class="bld" style="--i:${i}"><title>${esc(tip)}</title><rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bwid.toFixed(1)}" height="${bh.toFixed(1)}" rx="2" class="body"></rect>${wins}
        <text x="${(x + bwid / 2).toFixed(1)}" y="${h - 8}" text-anchor="middle" class="lab">${decLabel(d, bw)}</text></g>`;
    }).join("");
    const peak = D.reduce((a, d) => (V[d] || 0) > (V[a] || 0) ? d : a, D[0]), speak = D.reduce((a, d) => (S2[d] || 0) > (S2[a] || 0) ? d : a, D[0]);
    const say = `${placeName(id)} as a skyline, one building per decade from the ${D[0]} to the ${D[D.length - 1]}: ${useF ? "height is films made there" : "height is canon songs"}, lit windows are canon songs. The tallest is the ${peak} (${fmt(V[peak])} ${useF ? "films" : "songs"})${Object.keys(S2).length && useF ? `; most canon songs came in the ${speak} (${fmt(S2[speak])})` : ""}.`;
    return { say, svg: `<svg class="sky" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><defs><linearGradient id="skyb" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="b1"/><stop offset="1" class="b2"/></linearGradient></defs>
      ${stars}<circle cx="${w - 60}" cy="46" r="22" class="moon"></circle><line x1="0" x2="${w}" y1="${ground}" y2="${ground}" class="gnd"></line>${blds}</svg>` };
  }

  // A genre: each voice's songs of it flow through the decades as one stream (films by register when no canon sings it).
  function vizRiver(kind, id, w, h) {
    const e = entry(kind, id), bySongs = songsTotal(e) >= 12, src = bySongs ? e.songs : e.films;
    const layers = Object.entries(src).map(([k, by]) => [k, by, sum(by)]).filter(r => r[2]).sort((a, b) => b[2] - a[2]);
    if (!layers.length) return null;
    const keep = layers.slice(0, 7), rest = layers.slice(7), L2 = keep.map(([k, by]) => [k, by]);
    if (rest.length) L2.push(["~", flat(Object.fromEntries(rest.map(([k, by]) => [k, by])))]);
    const D = decRange(L2.flatMap(([, by]) => Object.keys(by)));
    if (D.length < 2) return null;
    const pad = 28, x = i => pad + i * (w - 2 * pad) / (D.length - 1), T = D.map(d => L2.reduce((a, [, by]) => a + (by[d] || 0), 0)), maxT = Math.max(1, ...T);
    const sc = (h - 56) / maxT, mid = (h - 22) / 2, base = D.map((d, i) => mid - T[i] * sc / 2), acc = D.map(() => 0);
    const tags = [], hue = hueOf(id), name = k => k === "~" ? `${rest.length} more` : bySongs ? canonName(k) : regName(k) + "s";
    const paths = L2.map(([k, by], li) => {
      const top = D.map((d, i) => [x(i), base[i] + acc[i] * sc]); D.forEach((d, i) => acc[i] += by[d] || 0);
      const bot = D.map((d, i) => [x(i), base[i] + acc[i] * sc]);
      const p = smooth(top) + "L" + smooth(bot.slice().reverse()).slice(1) + "Z";
      let bi = 0; D.forEach((d, i) => { if ((by[d] || 0) > (by[D[bi]] || 0)) bi = i; });
      const thick = (by[D[bi]] || 0) * sc, lx = Math.min(w - pad - 40, Math.max(pad + 40, x(bi))), ly = (top[bi][1] + bot[bi][1]) / 2 + 5;
      const tip = `${name(k)}: ${fmt(sum(by))} ${bySongs ? "songs" : "films"}, most in the ${D[bi]}`;
      const fill = `hsl(${(hue + li * 47) % 360} 62% ${58 + (li % 2) * 10}%)`;
      if (thick > 15) tags.push(`<text x="${lx.toFixed(1)}" y="${ly.toFixed(1)}" text-anchor="middle">${esc(name(k))}</text>`);
      const body = `<path d="${p}" style="fill:${fill}"><title>${esc(tip)}</title></path>`;
      return k !== "~" && bySongs ? `<a href="#atlas/maestro/${esc(k)}" class="lay" aria-label="${esc(tip)}">${body}</a>` : `<g class="lay">${body}</g>`;
    }).join("");
    const labs = D.map((d, i) => `<text x="${x(i).toFixed(1)}" y="${h - 6}" text-anchor="middle" class="lab">${decLabel(d, (w - 2 * pad) / (D.length - 1))}</text>`).join("");
    const pk = D[T.indexOf(Math.max(...T))], g = (kind === "genre" ? genreName(id) : id);
    const say = `${g} as a river through the decades: each stream is ${bySongs ? "one voice's songs of it" : "one register's films"}, as wide as how many. It runs widest in the ${pk}; ${name(L2[0][0])} carries most (${fmt(sum(L2[0][1]))}).`;
    return { say, svg: `<svg class="river" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${paths}<g class="tags" aria-hidden="true">${tags.join("")}</g>${labs}</svg>` };
  }

  // A genre's scene follows the genre (Amitabh, 12 Dec 2026): lamps for ghazal and bhajan, a mehfil for qawwali,
  // a stage of spotlights for dance, rain for sad songs, a night sky for lullabies and love songs, a desert for
  // westerns, a marquee for musicals; every other genre keeps the river of voices. All read the same counts.
  const MOTIF = { lamps: ["ghazal", "filmi-ghazal", "filmi-bhajan", "theme-praise", "film-devotional", "film-mythological", "sa-light-song"],
    mehfil: ["qawwali", "filmi-qawwali", "sufi", "filmi-mujra"], stage: ["filmi-dance", "filmi-item", "filmi-disco", "filmi-rock", "theme-party", "theme-wedding", "theme-festivals"],
    rain: ["theme-sad", "theme-rain", "theme-complaint", "theme-waiting"], night: ["filmi-lori", "theme-moon", "theme-dream", "theme-romantic", "theme-haunting", "theme-eyes"],
    desert: ["film-western"], marquee: ["film-musical", "film-music-film", "great-american-songbook", "hollywood-film-song"],
    // world families (W6, 18 Dec 2026)
    drums: ["african-popular", "reggae", "hip-hop"], tiles: ["latin"], streetlamps: ["pop-europe"], lanterns: ["east-asian-popular", "pop-southeast-asia"],
    arches: ["arabic-song", "arabic-maqam"], pipes: ["art-music", "western-classical", "film-score"], porch: ["country", "folk-traditional", "blues"], smoke: ["jazz"] };
  const motifOf = id => { for (const k of chain(L().genres, id).reverse()) for (const [m, ids] of Object.entries(MOTIF)) if (ids.includes(k)) return m; return null; };
  function gSeries(id) {
    const e = entry("genre", id), bySongs = songsTotal(e) >= Math.max(1, filmsTotal(e) ? 12 : 1);
    const V = flat(bySongs ? e.songs : e.films), D = decRange(Object.keys(V));
    const voices = Object.entries(e.songs || {}).map(([c, by]) => [c, sum(by), by]).filter(r => r[1]).sort((a, b) => b[1] - a[1]);
    return { D, V, unit: bySongs ? "songs" : "films", voices, max: Math.max(1, ...D.map(d => V[d] || 0)), name: genreName(id) };
  }
  const peakOf = (D, V) => D.reduce((a, d) => (V[d] || 0) > (V[a] || 0) ? d : a, D[0]);
  const vLink = (c, inner, extra = "") => `<a href="#atlas/maestro/${esc(c)}" ${extra}>${inner}</a>`;
  function vizMotif(id, w, h) {
    const m = motifOf(id); if (!m) return null;
    const G = gSeries(id), { D, V, max } = G; if (D.length < 2) return null;
    const pad = 30, n = D.length, X = i => pad + (i + .5) * (w - 2 * pad) / n, col = (w - 2 * pad) / n, r = rnd(hueOf(id) + 3), ground = h - 26;
    const labs = D.map((d, i) => `<text x="${X(i).toFixed(1)}" y="${h - 6}" text-anchor="middle" class="lab">${decLabel(d, col)}</text>`).join("");
    const tip = d => `${d}: ${fmt(V[d] || 0)} ${G.unit}`, f = d => Math.sqrt((V[d] || 0) / max), pk = peakOf(D, V);
    const top3 = G.voices.slice(0, 3).map(([c, t]) => `${canonName(c)} (${fmt(t)})`).join(", ");
    let svg = "", say = "", extra = "";
    if (m === "lamps") {
      const lamps = D.map((d, i) => { const x = X(i), fh = 8 + f(d) * Math.min(150, (ground - 110) * .75), by = ground - 30;
        return `<g class="lamp" style="--i:${i}"><title>${esc(tip(d))}</title><ellipse cx="${x.toFixed(1)}" cy="${by - fh * .45}" rx="${(8 + fh * .35).toFixed(1)}" ry="${(fh * .6 + 8).toFixed(1)}" class="halo" style="opacity:${(.15 + .6 * f(d)).toFixed(2)}"></ellipse>
          <path d="M${x - 20} ${by}Q${x} ${by + 22} ${x + 20} ${by}Z" class="diya"></path><line x1="${x}" x2="${x}" y1="${by}" y2="${by - 6}" class="wick"></line>
          <path d="M${x} ${by - 6 - fh}C${x + fh * .2} ${by - 6 - fh * .45} ${x + fh * .16} ${by - 4} ${x} ${by - 4}C${x - fh * .16} ${by - 4} ${x - fh * .2} ${by - 6 - fh * .45} ${x} ${by - 6 - fh}Z" class="flame" style="--d:${(r() * 2).toFixed(2)}s"></path></g>`; }).join("");
      const moths = G.voices.slice(0, 6).map(([c, t, by], k) => { const pd = peakOf(D, by), i = D.indexOf(pd); if (i < 0) return ""; const x = X(i), y = ground - 30 - 10 - f(pd) * (ground - 120) * .6, rr = 26 + k * 9;
        return vLink(c, `<g class="moth" style="transform-origin:${x.toFixed(1)}px ${y.toFixed(1)}px;--t:${(5 + k * 1.3).toFixed(1)}s;--d:${(-r() * 6).toFixed(1)}s"><circle cx="${(x + rr).toFixed(1)}" cy="${y.toFixed(1)}" r="4"><title>${esc(canonName(c))}</title></circle></g>`, `aria-label="${esc(canonName(c))}: ${fmt(t)} songs, most in the ${pd}"`); }).join("");
      extra = G.voices.length ? `<div class="at-mothlist"><span class="k mono">MOTHS TO THE FLAME</span>${G.voices.slice(0, 6).map(([c, t]) => vLink(c, `${esc(canonName(c))} <span class="mono">${fmt(t)}</span>`)).join("")}</div>` : "";
      svg = lamps + moths; say = `${G.name} as a row of lamps, one per decade, each flame as tall as that decade's ${G.unit}; the brightest burns in the ${pk} (${fmt(V[pk])}). Its voices circle like moths${top3 ? ": " + top3 : ""}.`;
    } else if (m === "mehfil") {
      const vs = G.voices.slice(0, 9), cx = w / 2, cy = ground - 20, R = Math.min(w * .42, (ground - 40) * 1.25), vmax = Math.max(1, ...vs.map(v => v[1]));
      const rings = [0, 1, 2].map(k => `<circle cx="${cx}" cy="${cy}" r="30" class="clap" style="--d:${k * .9}s"></circle>`).join("");
      const seats = vs.map(([c, t], k) => { const a = Math.PI + (k + .5) / vs.length * Math.PI, x = cx + R * Math.cos(a), y = cy + R * .62 * Math.sin(a), rr = 14 + 22 * Math.sqrt(t / vmax);
        return vLink(c, `<g class="seat" style="--i:${k}"><ellipse cx="${x.toFixed(1)}" cy="${(y + rr * .8).toFixed(1)}" rx="${(rr * 1.4).toFixed(1)}" ry="${(rr * .45).toFixed(1)}" class="cushion"></ellipse><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rr.toFixed(1)}"></circle>${okImg((A.d.canons[c] || {}).portrait) ? `<clipPath id="mf${k}"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(rr - 1.5).toFixed(1)}"></circle></clipPath><image href="${esc(A.d.canons[c].portrait)}" x="${(x - rr).toFixed(1)}" y="${(y - rr).toFixed(1)}" width="${(2 * rr).toFixed(1)}" height="${(2 * rr).toFixed(1)}" preserveAspectRatio="xMidYMid slice" clip-path="url(#mf${k})"></image>` : ""}<text x="${x.toFixed(1)}" y="${(y - rr - 6).toFixed(1)}" text-anchor="middle">${esc(canonName(c))}</text></g>`, `aria-label="${esc(canonName(c))}: ${fmt(t)} songs"`); }).join("");
      const rug = D.map((d, i) => `<rect x="${(X(i) - col / 2 + 2).toFixed(1)}" y="${ground - 8}" width="${(col - 4).toFixed(1)}" height="10" rx="3" class="rug" style="opacity:${(.15 + .85 * f(d)).toFixed(2)}"><title>${esc(tip(d))}</title></rect>`).join("");
      svg = `<ellipse cx="${cx}" cy="${cy - 4}" rx="${(R * .8).toFixed(1)}" ry="${(R * .2).toFixed(1)}" class="carpet"></ellipse>${rings}<circle cx="${cx}" cy="${cy}" r="9" class="lampc"></circle>${seats}${rug}`;
      say = `${G.name} as a mehfil: its voices seated in a half circle, each as large as their songs${top3 ? " (" + top3 + ")" : ""}. The rug below glows by decade, brightest in the ${pk}.`;
    } else if (m === "stage") {
      const beams = D.map((d, i) => { const x = X(i), bw = 6 + f(d) * col * .9, hue = (hueOf(id) + i * 37) % 360;
        return `<g class="spot" style="--i:${i};transform-origin:${x.toFixed(1)}px 0px;--sw:${(r() * 4 + 2).toFixed(1)}deg"><title>${esc(tip(d))}</title><path d="M${x - 4} 0L${x + 4} 0L${x + bw / 2} ${ground}L${x - bw / 2} ${ground}Z" style="fill:hsl(${hue} 90% 70% / ${(.12 + .35 * f(d)).toFixed(2)})"></path>
          <ellipse cx="${x.toFixed(1)}" cy="${ground}" rx="${(bw / 2).toFixed(1)}" ry="6" style="fill:hsl(${hue} 90% 75% / ${(.3 + .5 * f(d)).toFixed(2)})"></ellipse><circle cx="${x.toFixed(1)}" cy="4" r="5" class="can"></circle></g>`; }).join("");
      const ball = /disco/.test(id) ? `<circle cx="${w / 2}" cy="38" r="22" class="ball"></circle>` : "";
      svg = `<rect y="${ground}" width="${w}" height="6" class="floor"></rect>${beams}${ball}`;
      say = `${G.name} on a stage: one spotlight per decade, as wide as that decade's ${G.unit}; the widest falls on the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "rain") {
      const drops = D.map((d, i) => { const x = X(i), k = Math.round(4 + f(d) * 34);
        return `<g style="--i:${i}"><title>${esc(tip(d))}</title><ellipse cx="${x.toFixed(1)}" cy="34" rx="${(col * .42).toFixed(1)}" ry="${(12 + f(d) * 14).toFixed(1)}" class="cl" style="opacity:${(.35 + .6 * f(d)).toFixed(2)}"></ellipse>
          ${Array.from({ length: k }, () => { const dx = (r() - .5) * col * .8, y0 = 50 + r() * (ground - 80); return `<line x1="${(x + dx).toFixed(1)}" x2="${(x + dx - 3).toFixed(1)}" y1="${y0.toFixed(0)}" y2="${(y0 + 12).toFixed(0)}" class="drop" style="--d:${(-r() * 1.2).toFixed(2)}s;--t:${(.8 + r() * .5).toFixed(2)}s"></line>`; }).join("")}
          <ellipse cx="${x.toFixed(1)}" cy="${ground}" rx="${(4 + f(d) * col * .35).toFixed(1)}" ry="3" class="pud"></ellipse></g>`; }).join("");
      svg = drops; say = `${G.name} as rain: each decade a cloud, the rain as heavy as its ${G.unit}; it pours hardest in the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "night") {
      const stars = D.map((d, i) => { const x = X(i), k = Math.round(2 + f(d) * 40);
        return `<g><title>${esc(tip(d))}</title>${Array.from({ length: k }, () => `<circle cx="${(x + (r() - .5) * col * .9).toFixed(1)}" cy="${(30 + r() * (ground - 60)).toFixed(1)}" r="${(r() * 1.6 + .6).toFixed(1)}" class="st" style="--d:${(r() * 4).toFixed(1)}s"></circle>`).join("")}</g>`; }).join("");
      const pi = D.indexOf(pk);
      svg = `${stars}<circle cx="${X(pi).toFixed(1)}" cy="${(ground * .28).toFixed(0)}" r="26" class="moonn"></circle><path d="M0 ${ground}${Array.from({ length: 12 }, (_, k) => `L${(k + 1) * w / 12} ${(ground - 8 - r() * 14).toFixed(0)}`).join("")}L${w} ${ground}Z" class="hill"></path>`;
      say = `${G.name} as a night sky: each decade a field of stars, one star for roughly every ${Math.max(1, Math.round(max / 40))} ${G.unit}; the moon hangs over the ${pk}, when there were most (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "desert") {
      const mesas = D.map((d, i) => { const x = X(i), mh = 8 + f(d) * (ground - 90), bw2 = col * .8;
        return `<path d="M${x - bw2 / 2} ${ground}L${x - bw2 * .32} ${ground - mh}L${x + bw2 * .32} ${ground - mh}L${x + bw2 / 2} ${ground}Z" class="mesa" style="--i:${i}"><title>${esc(tip(d))}</title></path>`; }).join("");
      svg = `<circle cx="${w * .78}" cy="${ground - 40}" r="46" class="dsun"></circle>${mesas}<rect y="${ground}" width="${w}" height="4" class="sand"></rect>`;
      say = `${G.name} as a desert skyline: each decade a mesa as tall as its films; the highest stands in the ${pk} (${fmt(V[pk])}).`;
    } else if (m === "marquee") {
      const rows = 12, bulbs = D.map((d, i) => { const x = X(i), k = Math.round(f(d) * rows);
        return `<g><title>${esc(tip(d))}</title>${Array.from({ length: rows }, (_, j) => `<circle cx="${x.toFixed(1)}" cy="${(ground - 14 - j * (ground - 90) / rows).toFixed(1)}" r="${Math.min(7, col * .2).toFixed(1)}" class="bulb${j < k ? " on" : ""}" style="--d:${((i + j) * .08).toFixed(2)}s"></circle>`).join("")}</g>`; }).join("");
      svg = `<rect x="${pad - 10}" y="8" width="${w - 2 * pad + 20}" height="44" rx="8" class="board"></rect><text x="${w / 2}" y="40" text-anchor="middle" class="mq">${esc(G.name.toUpperCase())}</text>${bulbs}`;
      say = `${G.name} in lights: each decade a column of bulbs, lit as far as its ${G.unit} go; the brightest is the ${pk} (${fmt(V[pk])}).`;
    }
    else if (m === "drums") {
      const drums = D.map((d, i) => { const x = X(i), dw = Math.min(col * .7, 70), dh = 14 + f(d) * (ground - 70), top = ground - dh;
        return `<g class="drum" style="--i:${i};--d:${(r() * .6).toFixed(2)}s"><title>${esc(tip(d))}</title><rect x="${(x - dw / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${dw.toFixed(1)}" height="${dh.toFixed(1)}" rx="4" class="shell"></rect>
          ${Array.from({ length: Math.max(1, Math.round(dh / 22)) }, (_, k) => `<path d="M${(x - dw / 2).toFixed(1)} ${(top + 10 + k * 22).toFixed(1)}l${(dw / 2).toFixed(1)} 11l${(dw / 2).toFixed(1)} -11" class="lace"></path>`).join("")}
          <ellipse cx="${x.toFixed(1)}" cy="${top.toFixed(1)}" rx="${(dw / 2).toFixed(1)}" ry="${(dw * .16).toFixed(1)}" class="skin"></ellipse></g>`; }).join("");
      svg = `<rect y="${ground}" width="${w}" height="5" class="earth"></rect>${drums}`;
      say = `${G.name} as a row of drums, one per decade, each as tall as its ${G.unit}; the tallest beats in the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "tiles") {
      const rows = 10, tiles = D.map((d, i) => { const x = X(i), k = Math.round(f(d) * rows), tw = col * .86, th = (ground - 40) / rows;
        return `<g><title>${esc(tip(d))}</title>${Array.from({ length: rows }, (_, j) => `<rect x="${(x - tw / 2).toFixed(1)}" y="${(ground - (j + 1) * th).toFixed(1)}" width="${tw.toFixed(1)}" height="${(th - 3).toFixed(1)}" rx="2" class="tile${j < k ? " on" : ""}" style="--h:${(hueOf(id) + (i + j) * 23) % 360};--d:${((i * 3 + j) * .11 % 2).toFixed(2)}s"></rect>`).join("")}</g>`; }).join("");
      svg = tiles; say = `${G.name} as a dance floor: each decade a column of tiles, lit as far as its ${G.unit} go; the floor is brightest in the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "streetlamps") {
      const lamps = D.map((d, i) => { const x = X(i), ph = ground - 60, gr = 8 + f(d) * Math.min(56, col * .55);
        return `<g class="slamp"><title>${esc(tip(d))}</title><circle cx="${x.toFixed(1)}" cy="${(ground - ph).toFixed(1)}" r="${gr.toFixed(1)}" class="glow" style="opacity:${(.2 + .7 * f(d)).toFixed(2)}"></circle>
          <line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="${(ground - ph + 8).toFixed(1)}" y2="${ground}" class="post"></line><path d="M${(x - 9).toFixed(1)} ${(ground - ph + 8).toFixed(1)}h18l-4 -14h-10z" class="head"></path></g>`; }).join("");
      svg = `<path d="M0 0h${w}v18${Array.from({ length: Math.ceil(w / 40) }, () => "q10 12 20 0q10 12 20 0").join("")}V0z" class="awning"></path>${lamps}<rect y="${ground}" width="${w}" height="5" class="pave"></rect>`;
      say = `${G.name} as a street at night: one lamp per decade, its glow as wide as that decade's ${G.unit}; the brightest is the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "lanterns") {
      const ls = D.map((d, i) => { const x = X(i), lr = 6 + f(d) * Math.min(38, col * .42), y = 40 + (i % 2) * 18 + lr;
        return `<g class="lant" style="transform-origin:${x.toFixed(1)}px 22px;--d:${(-r() * 4).toFixed(1)}s"><title>${esc(tip(d))}</title><line x1="${x.toFixed(1)}" x2="${x.toFixed(1)}" y1="22" y2="${(y - lr).toFixed(1)}" class="cord"></line><ellipse cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" rx="${(lr * .85).toFixed(1)}" ry="${lr.toFixed(1)}" class="paper" style="opacity:${(.45 + .55 * f(d)).toFixed(2)}"></ellipse><rect x="${(x - lr * .4).toFixed(1)}" y="${(y + lr - 2).toFixed(1)}" width="${(lr * .8).toFixed(1)}" height="4" class="cap"></rect></g>`; }).join("");
      svg = `<path d="M0 22Q${w / 2} 34 ${w} 22" class="string"></path>${ls}`;
      say = `${G.name} as paper lanterns on a string, one per decade, each as big as its ${G.unit}; the largest glows for the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "arches") {
      const ar = D.map((d, i) => { const x = X(i), aw = col * .8, ah = 20 + f(d) * (ground - 70), top = ground - ah;
        return `<path d="M${(x - aw / 2).toFixed(1)} ${ground}V${(top + aw * .5).toFixed(1)}Q${(x - aw / 2).toFixed(1)} ${top.toFixed(1)} ${x.toFixed(1)} ${(top - aw * .2).toFixed(1)}Q${(x + aw / 2).toFixed(1)} ${top.toFixed(1)} ${(x + aw / 2).toFixed(1)} ${(top + aw * .5).toFixed(1)}V${ground}Z" class="arch" style="opacity:${(.4 + .6 * f(d)).toFixed(2)}"><title>${esc(tip(d))}</title></path>`; }).join("");
      svg = `<circle cx="${w * .86}" cy="40" r="20" class="crescent"></circle><circle cx="${w * .86 + 8}" cy="34" r="18" class="crescent-cut"></circle>${ar}<rect y="${ground}" width="${w}" height="4" class="pave"></rect>`;
      say = `${G.name} as a row of arches, one per decade, each as tall as its ${G.unit}; the highest is the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "pipes") {
      const pipes = D.map((d, i) => { const x = X(i), pw = Math.min(col * .5, 34), ph = 16 + f(d) * (ground - 40);
        return `<g><title>${esc(tip(d))}</title><rect x="${(x - pw / 2).toFixed(1)}" y="${(ground - ph).toFixed(1)}" width="${pw.toFixed(1)}" height="${ph.toFixed(1)}" rx="${(pw / 2).toFixed(1)}" class="pipe" style="--i:${i}"></rect><rect x="${(x - pw / 2).toFixed(1)}" y="${(ground - ph * .18).toFixed(1)}" width="${pw.toFixed(1)}" height="5" class="mouth"></rect></g>`; }).join("");
      svg = `<rect x="${pad - 12}" y="${ground}" width="${w - 2 * pad + 24}" height="10" class="console"></rect>${pipes}`;
      say = `${G.name} as organ pipes in a concert hall, one per decade, as tall as its ${G.unit}; the longest sounds the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "porch") {
      const posts = D.map((d, i) => { const x = X(i), ph = 12 + f(d) * (ground - 80);
        return `<rect x="${(x - 5).toFixed(1)}" y="${(ground - ph).toFixed(1)}" width="10" height="${ph.toFixed(1)}" class="post" style="--i:${i}"><title>${esc(tip(d))}</title></rect>`; }).join("");
      svg = `<circle cx="${w * .5}" cy="${ground}" r="${(ground * .7).toFixed(0)}" class="dsun"></circle><line x1="0" x2="${w}" y1="${ground - 30}" y2="${ground - 30}" class="rail"></line><line x1="0" x2="${w}" y1="${ground - 60}" y2="${ground - 60}" class="rail"></line>${posts}<rect y="${ground}" width="${w}" height="5" class="earth"></rect>`;
      say = `${G.name} as a fence at sundown: each decade a post as tall as its ${G.unit}; the tallest is the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    } else if (m === "smoke") {
      const curls = D.map((d, i) => { const x = X(i), sh = 20 + f(d) * (ground - 50);
        return `<path d="M${x.toFixed(1)} ${ground}c-14 -${(sh * .25).toFixed(0)} 14 -${(sh * .5).toFixed(0)} 0 -${(sh * .75).toFixed(0)}s14 -${(sh * .25).toFixed(0)} 0 -${(sh * .25).toFixed(0)}" class="smk" style="--d:${(-r() * 5).toFixed(1)}s;opacity:${(.3 + .6 * f(d)).toFixed(2)}"><title>${esc(tip(d))}</title></path>`; }).join("");
      svg = `${curls}<rect y="${ground}" width="${w}" height="5" class="pave"></rect>`;
      say = `${G.name} as smoke in a club: one curl per decade, rising as high as its ${G.unit}; the highest in the ${pk} (${fmt(V[pk])})${top3 ? ". Most heard: " + top3 : ""}.`;
    }
    return { say, cls: "motif m-" + m, svg: `<svg class="motif-svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${svg}${labs}</svg>${extra}` };
  }
  // A wave: its years lit as a beam across the century, its films rising against all of its industry's films.
  function vizBeam(id, w, h, compact) {
    const wv = L().waves[id], ind = L().industries[wv.industry] || {}, reg = A.d.registers[ind.register] || {}, e = entry("wave", id);
    const all = reg.films || {}, mine = flat(e.films), now = new Date().getFullYear();
    const y0 = Math.min(1910, wv.start - (wv.start % 10)), y1 = Math.max(now + 4, 2030), pad = 24, ground = h - 30;
    const X = y => pad + (y - y0) / (y1 - y0) * (w - 2 * pad), bw = (X(1920) - X(1910)) * .7;
    const D = decRange(Object.keys(all)), maxA = Math.max(1, ...D.map(d => all[d] || 0)), H2 = ground - 50;
    const hgt = n => n ? 4 + H2 * Math.sqrt(n / maxA) : 0;
    const barsA = D.map((d, i) => { const n = all[d] || 0, bh = hgt(n), x = X(DEC(d) + 5) - bw / 2;
      return `<rect x="${x.toFixed(1)}" y="${(ground - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" class="all" style="--i:${i}"><title>${esc(`${d}: ${fmt(n)} ${ind.name || ""} films`)}</title></rect>`; }).join("");
    const barsM = D.filter(d => mine[d]).map((d, i) => { const n = mine[d], bh = hgt(n), x = X(DEC(d) + 5) - bw / 2;
      return `<rect x="${x.toFixed(1)}" y="${(ground - bh).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh.toFixed(1)}" class="mine" style="--i:${i + 3}"><title>${esc(`${d}: ${fmt(n)} films of the ${wv.name}`)}</title></rect>`; }).join("");
    const bx0 = X(wv.start), bx1 = X((wv.end || now) + 1), r = rnd(hueOf(id));
    const sparks = Array.from({ length: 26 }, () => `<circle cx="${(bx0 + r() * (bx1 - bx0)).toFixed(1)}" cy="${(ground - 4).toFixed(1)}" r="${(r() * 1.8 + .8).toFixed(1)}" class="spark" style="--d:${(r() * 6).toFixed(1)}s;--t:${(4 + r() * 4).toFixed(1)}s;--x:${((r() - .5) * 30).toFixed(0)}px"></circle>`).join("");
    const ticks = []; for (let y = Math.ceil(y0 / 20) * 20; y <= y1; y += 20) ticks.push(`<text x="${X(y).toFixed(1)}" y="${h - 8}" text-anchor="middle" class="lab">${y}</text>`);
    const tot = sum(mine), inAll = D.filter(d => DEC(d) + 9 >= wv.start && DEC(d) <= (wv.end || now)).reduce((a, d) => a + (all[d] || 0), 0);
    const say = `${compact ? `Below, its years ${wv.start} to ${wv.end || "today"} are lit across the century` : `${wv.name} lit across the century, ${wv.start} to ${wv.end || "today"}`}. Faint bars are all ${ind.name || ""} films by decade; bright bars are the ${fmt(tot)} films of the wave${inAll && tot ? `, about ${Math.max(1, Math.round(tot / inAll * 100))} in every 100 of its decades' films` : ""}.`;
    return { say, svg: `<svg class="beam" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><defs><linearGradient id="bm" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="g0"/><stop offset=".7" class="g1"/><stop offset="1" class="g2"/></linearGradient></defs>
      <rect x="${bx0.toFixed(1)}" y="0" width="${Math.max(3, bx1 - bx0).toFixed(1)}" height="${ground}" class="light"></rect><line x1="${bx0.toFixed(1)}" x2="${bx0.toFixed(1)}" y1="0" y2="${ground}" class="edge"></line><line x1="${bx1.toFixed(1)}" x2="${bx1.toFixed(1)}" y1="0" y2="${ground}" class="edge"></line>
      ${barsA}${barsM}${compact ? "" : sparks}<line x1="0" x2="${w}" y1="${ground}" y2="${ground}" class="gnd"></line>${ticks.join("")}
      ${compact ? "" : `<text x="${(bx0 - 8).toFixed(1)}" y="40" text-anchor="end" class="yr">${wv.start}</text><text x="${(bx1 + 8).toFixed(1)}" y="40" class="yr">${wv.end || "now"}</text>`}</svg>` };
  }

  // A wave on a cinema screen: a projector throws the wave's films onto a screen in the film stock of its time
  // (sepia and flicker for the silent era, black and white, Technicolor, colour, wide digital), and streaming
  // waves are a grid of tiles. Below, the wave lit across its industry's century.
  const STOCK = { "hw-musical-golden-age": "techni", "hw-freed-unit": "techni", "hw-big-musicals": "techni", "bw-romantic-musicals": "techni" };
  function stockOf(id) {
    const wv = L().waves[id] || {}, end = wv.end || new Date().getFullYear(), mid = (wv.start + end) / 2;
    if (/ott|streaming/.test(id) || /streaming/.test(wv.rule || "")) return "stream";
    if (STOCK[id]) return STOCK[id];
    if (end <= 1931) return "silent";
    if (mid < (wv.industry === "bollywood" ? 1960 : 1953)) return "bw";
    return wv.start >= 1990 ? "digital" : "colour";
  }
  const STOCK_SAY = { silent: "projected in sepia, flickering like a silent print", bw: "projected in black and white", techni: "projected in saturated Technicolor", colour: "projected in colour", digital: "projected wide, as a digital print", stream: "as a streaming grid" };
  function vizProjector(id, w, h, art) {
    const wv = L().waves[id], ind = L().industries[wv.industry] || {}, end = wv.end || new Date().getFullYear(), stock = stockOf(id);
    let films = ((art[`wave:${id}`] || {}).films || []).filter(f => okImg(f.thumb));
    if (films.length < 3) { const more = ((art[`reg:${ind.register}`] || {}).films || []).filter(f => okImg(f.thumb) && f.y >= wv.start && f.y <= end && !films.some(g => g.id === f.id)); films = films.concat(more); }
    const beam = vizBeam(id, w, Math.max(96, Math.round(h * .34)), true);
    const sh = Math.max(150, h - (w < 700 ? 90 : 60)), sayB = beam.say;
    const fh = f => `#atlas/film/${esc(f.r)}/${esc(f.d)}/${f.id}`, cap = f => `${esc(f.t)}${f.y ? ` <span class="mono">${f.y}</span>` : ""}`;
    const title = `<div class="slide card on"><b>${esc(wv.name)}</b><span class="mono">${wv.start} to ${wv.end || "today"}</span><i>${esc(ind.name || "")}</i></div>`;
    let screen;
    if (stock === "stream") {
      const tiles = films.length && films.slice(0, 12).map((f, i) => `<a class="tile" href="${fh(f)}" style="--i:${i};--p:${(18 + (i * 37) % 70)}%" title="${esc(f.t + (f.y ? ` (${f.y})` : "") + ". " + f.credit)}"><img src="${esc(f.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.remove()"><span>${cap(f)}</span><em></em></a>`).join("") + Array.from({ length: Math.max(0, 12 - films.length) }, (_, i) => `<span class="tile ghost" style="--i:${films.length + i}"></span>`).join("");
      screen = `<div class="at-stream" style="--sh:${sh}px"><p class="mono">${esc(wv.name)} · ${wv.start} to ${wv.end || "today"}</p>${tiles ? `<div class="tiles">${tiles}</div>` : `<div class="tiles">${Array.from({ length: 8 }, (_, i) => `<span class="tile ghost" style="--i:${i}"></span>`).join("")}</div><p class="none">No free pictures of this wave's films yet</p>`}</div>`;
    } else {
      const slides = films.slice(0, 12).map(f => `<a class="slide" href="${fh(f)}" tabindex="-1" title="${esc(f.t + (f.y ? ` (${f.y})` : "") + ". " + f.credit)}"><img class="blur" src="${esc(f.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer"><img class="pic" src="${esc(f.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.closest('.slide').remove()"><span class="cap">${cap(f)}</span></a>`).join("");
      const pw = w < 700 ? 0 : Math.min(170, Math.round(w * .17));
      const ratio = stock === "digital" ? 2.39 : stock === "silent" || stock === "bw" ? 1.37 : 1.85;
      const sw = Math.min(w - pw - (pw ? 40 : 0), Math.round(sh * ratio));
      const proj = pw ? `<svg class="proj" viewBox="0 0 170 ${sh}" width="${pw}" height="${sh}" aria-hidden="true" preserveAspectRatio="xMinYMid meet">
        <g transform="translate(0 ${sh / 2 - 70})"><g class="reel" style="transform-origin:48px 34px"><circle cx="48" cy="34" r="30"/><circle cx="48" cy="34" r="6" class="hub"/>${[0, 60, 120, 180, 240, 300].map(a => `<circle cx="${(48 + 17 * Math.cos(a * Math.PI / 180)).toFixed(1)}" cy="${(34 + 17 * Math.sin(a * Math.PI / 180)).toFixed(1)}" r="6" class="hole"/>`).join("")}</g>
        <g class="reel r2" style="transform-origin:112px 40px"><circle cx="112" cy="40" r="24"/><circle cx="112" cy="40" r="5" class="hub"/>${[30, 90, 150, 210, 270, 330].map(a => `<circle cx="${(112 + 13 * Math.cos(a * Math.PI / 180)).toFixed(1)}" cy="${(40 + 13 * Math.sin(a * Math.PI / 180)).toFixed(1)}" r="4.5" class="hole"/>`).join("")}</g>
        <rect x="22" y="70" width="118" height="62" rx="8" class="body"/><rect x="140" y="88" width="26" height="26" rx="4" class="lens"/><circle cx="166" cy="101" r="5" class="glow"/><rect x="40" y="132" width="10" height="26" class="leg"/><rect x="110" y="132" width="10" height="26" class="leg"/></g></svg>` : "";
      const cone = pw ? `<svg class="cone" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="cn" x1="0" x2="1"><stop offset="0" class="c0"/><stop offset="1" class="c1"/></linearGradient></defs><polygon points="0,49 0,51 100,100 100,0" fill="url(#cn)"/>${Array.from({ length: 18 }, (_, i) => { const x = 10 + (i * 47) % 85, y = (50 + ((i * 29) % 60 - 30) * x / 100).toFixed(1); return `<line x1="${x}" x2="${x}" y1="${y}" y2="${y}" class="mote" vector-effect="non-scaling-stroke" style="--d:${(i * .37 % 5).toFixed(2)}s"/>`; }).join("")}</svg>` : "";
      screen = `<div class="at-cinema s-${stock}" style="--sh:${sh}px;--sw:${sw}px;--pw:${pw}px">${proj}${cone}<div class="screen" data-screen>${title}${slides}<span class="grain"></span><span class="scratch"></span></div>
        <div class="at-screenctl"><button type="button" data-slide="-1" aria-label="Previous film">←</button><button type="button" data-slide="1" aria-label="Next film">→</button></div></div>`;
    }
    const n = films.length, say = `${wv.name} ${STOCK_SAY[stock]}${n ? `: ${Math.min(12, n)} of its films with ${n === 1 ? "a free picture" : "free pictures"}, each a link to its page` : ""}. ${sayB}`;
    const after = box => {
      const scr = box.querySelector("[data-screen]"); if (!scr) return;
      let k = 0, timer = null;
      const show = j => { const sl = [...scr.querySelectorAll(".slide")]; if (sl.length < 2) return; k = (j + sl.length) % sl.length; sl.forEach((s, i) => { s.classList.toggle("on", i === k); s.tabIndex = i === k ? 0 : -1; }); };
      const tick = () => { if (!scr.isConnected) { clearInterval(timer); return; } if (!document.hidden) show(k + 1); };
      if (motionOK()) setTimeout(() => { if (scr.isConnected && !timer) { show(1); timer = setInterval(tick, 3800); } }, 1800);
      box.querySelectorAll("[data-slide]").forEach(b => b.addEventListener("click", () => { clearInterval(timer); timer = -1; show(k + +b.dataset.slide); }));
    };
    return { say, cls: "projbox", svg: screen + `<div class="at-century">${beam.svg}</div>`, after };
  }

  // A maestro: their portrait as the label of a record; each groove a decade, brighter where they sang more,
  // and the outer ring their genres. The label turns while music plays.
  function vizRecord(slug, w, h) {
    const c = A.d.canons[slug], by = c.songs || {}, D = decRange(Object.keys(by));
    if (!D.length) return null;
    const s = Math.min(h, w - 8, 460), R = s / 2 - 16, r0 = s * .2, cx = s / 2, maxV = Math.max(1, ...D.map(d => by[d] || 0)), band = (R - r0 - 14) / D.length, hue = hueOf(slug);
    const grooves = D.map((d, i) => { const v = (by[d] || 0) / maxV, rr = r0 + 10 + (i + .5) * band;
      return `<circle cx="${cx}" cy="${cx}" r="${rr.toFixed(1)}" stroke-width="${(band * .86).toFixed(1)}" class="gr" style="stroke:hsl(${hue} ${30 + 50 * v}% ${16 + 52 * v}%)"><title>${esc(`${d}: ${fmt(by[d] || 0)} songs`)}</title></circle>`; }).join("");
    const fine = []; for (let rr = r0 + 8; rr < R; rr += 3.2) fine.push(`<circle cx="${cx}" cy="${cx}" r="${rr.toFixed(1)}" class="fine"></circle>`);
    const labs = D.map((d, i) => { const rr = r0 + 10 + (i + .5) * band; return band > 11 ? `<text x="${cx}" y="${(cx - rr + 3.5).toFixed(1)}" text-anchor="middle" class="lab">${decLabel(d, 99)}</text>` : ""; }).join("");
    const G = Object.entries(A.d.entries.genre).map(([k, e]) => [k, sum((e.songs || {})[slug])]).filter(([k, n]) => n && L().genres[k] && L().genres[k].parent).sort((a, b) => b[1] - a[1]).slice(0, 6);
    const gt = Math.max(1, G.reduce((a, [, n]) => a + n, 0)); let a0 = -Math.PI / 2;
    const arc = (a, b, rr) => `M${(cx + rr * Math.cos(a)).toFixed(1)} ${(cx + rr * Math.sin(a)).toFixed(1)}A${rr} ${rr} 0 ${b - a > Math.PI ? 1 : 0} 1 ${(cx + rr * Math.cos(b)).toFixed(1)} ${(cx + rr * Math.sin(b)).toFixed(1)}`;
    const ring = G.map(([k, n], i) => { const a1 = a0 + 2 * Math.PI * n / gt, p = arc(a0 + .02, a1 - .02, R + 8), col = `hsl(${(hue + 40 + i * 53) % 360} 60% 62%)`; a0 = a1;
      return `<a href="#atlas/genre/${esc(k)}" aria-label="${esc(genreName(k))}: ${fmt(n)} songs"><path d="${p}" class="gn" style="stroke:${col}"><title>${esc(genreName(k))}: ${fmt(n)} songs</title></path></a>`; }).join("");
    const legend = G.map(([k, n], i) => `<a href="#atlas/genre/${esc(k)}"><i style="background:hsl(${(hue + 40 + i * 53) % 360} 60% 62%)"></i>${esc(genreName(k))} <span class="mono">${fmt(n)}</span></a>`).join("");
    const pk = D.reduce((a, d) => (by[d] || 0) > (by[a] || 0) ? d : a, D[0]);
    const say = `${c.name}'s songs as a record: each groove is a decade from the ${D[0]} (inside) to the ${D[D.length - 1]} (outside), brighter where there were more songs. The brightest is the ${pk} (${fmt(by[pk])} songs). The outer ring shows their genres${G.length ? `, ${genreName(G[0][0])} most` : ""}.`;
    const label = okImg(c.portrait) ? `<img class="label" src="${esc(c.portrait)}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">` : "";
    return { say, cls: "rec", svg: `<div class="at-record" style="--s:${s}px"><div class="spin"><svg viewBox="0 0 ${s} ${s}" width="${s}" height="${s}"><circle cx="${cx}" cy="${cx}" r="${R}" class="vinyl"></circle>${fine.join("")}${grooves}${labs}<circle cx="${cx}" cy="${cx}" r="${r0}" class="rlbl" style="fill:hsl(${hue} 55% 45%)"></circle></svg>${label}<span class="hole"></span></div>
      <svg class="ring" viewBox="0 0 ${s} ${s}" width="${s}" height="${s}">${ring}</svg><span class="sheen" aria-hidden="true"></span></div>${legend ? `<div class="at-reclegend">${legend}</div>` : ""}` };
  }

  // A maestro's scene follows their role: a singer's record (above), a composer's harmonium (keys as decades,
  // stops as genres), a lyricist's open notebook (a line of ink per decade, genres as margin notes).
  function canonGenres(slug, n = 6) {
    return Object.entries(A.d.entries.genre).map(([k, e]) => [k, sum((e.songs || {})[slug])]).filter(([k, v]) => v && L().genres[k] && L().genres[k].parent).sort((a, b) => b[1] - a[1]).slice(0, n);
  }
  function vizMaestro(slug, w, h) {
    const role = (A.d.canons[slug] || {}).role;
    return role === "composer" ? vizHarmonium(slug, w, h) : role === "lyricist" ? vizNotebook(slug, w, h) : vizMic(slug, w, h);
  }
  // A singer: a studio microphone with their portrait behind the grille, their voice going out as waves, one
  // ring per decade (earliest nearest), brighter where they sang more; genres beside it. The waves pulse while
  // music plays.
  function vizMic(slug, w, h) {
    const c = A.d.canons[slug], by = c.songs || {}, D = decRange(Object.keys(by)).filter(d => /^\d{4}s$/.test(d));
    if (!D.length) return null;
    const hue = hueOf(slug), maxV = Math.max(1, ...D.map(d => by[d] || 0)), G = canonGenres(slug, 6);
    const W2 = Math.min(w - (w > 900 ? 260 : 0), 640), H2 = h, cx = W2 / 2, cy = H2 * .42, mr = Math.min(62, H2 * .17);
    const step = Math.min(30, (Math.min(cx, H2 * .9) - mr - 14) / D.length);
    const arc = (r, side) => { const a = .62; const x1 = cx + side * r * Math.cos(a), y1 = cy - r * Math.sin(a), x2 = cx + side * r * Math.cos(a), y2 = cy + r * Math.sin(a);
      return `M${x1.toFixed(1)} ${y1.toFixed(1)}A${r.toFixed(1)} ${r.toFixed(1)} 0 0 ${side > 0 ? 1 : 0} ${x2.toFixed(1)} ${y2.toFixed(1)}`; };
    const waves = D.map((d, i) => { const v = (by[d] || 0) / maxV, r = mr + 22 + i * step, sw = 2 + 7 * v, col = `hsl(${hue} ${30 + 55 * v}% ${30 + 45 * v}%)`;
      return `<a ${by[d] ? `href="#atlas/decade/${d}"` : ""} aria-label="${esc(d)}: ${fmt(by[d] || 0)} songs" class="wv" style="--i:${i}">${[1, -1].map(sd => `<path d="${arc(r, sd)}" stroke-width="${sw.toFixed(1)}" style="stroke:${col}"/>`).join("")}<title>${esc(`${d}: ${fmt(by[d] || 0)} songs`)}</title>${i === 0 || i === D.length - 1 ? `<text x="${(cx + r * Math.cos(.62)).toFixed(1)}" y="${(cy + r * Math.sin(.62) + 16).toFixed(1)}" text-anchor="middle" class="lab">${esc(d)}</text>` : ""}</a>`; }).join("");
    const grille = Array.from({ length: 9 }, (_, i) => `<line x1="${(cx - mr).toFixed(1)}" x2="${(cx + mr).toFixed(1)}" y1="${(cy - mr * 1.25 + i * mr * 2.5 / 8).toFixed(1)}" y2="${(cy - mr * 1.25 + i * mr * 2.5 / 8).toFixed(1)}"/>`).join("") + Array.from({ length: 7 }, (_, i) => `<line y1="${(cy - mr * 1.3).toFixed(1)}" y2="${(cy + mr * 1.3).toFixed(1)}" x1="${(cx - mr + i * mr * 2 / 6).toFixed(1)}" x2="${(cx - mr + i * mr * 2 / 6).toFixed(1)}"/>`).join("");
    const pic = okImg(c.portrait) ? `<image href="${esc(c.portrait)}" x="${(cx - mr).toFixed(1)}" y="${(cy - mr * 1.3).toFixed(1)}" width="${(mr * 2).toFixed(1)}" height="${(mr * 2.6).toFixed(1)}" preserveAspectRatio="xMidYMid slice" clip-path="url(#micclip)"/>` : "";
    const head = `<defs><clipPath id="micclip"><rect x="${(cx - mr).toFixed(1)}" y="${(cy - mr * 1.3).toFixed(1)}" width="${(mr * 2).toFixed(1)}" height="${(mr * 2.6).toFixed(1)}" rx="${mr.toFixed(1)}"/></clipPath></defs>
      <rect x="${(cx - mr).toFixed(1)}" y="${(cy - mr * 1.3).toFixed(1)}" width="${(mr * 2).toFixed(1)}" height="${(mr * 2.6).toFixed(1)}" rx="${mr.toFixed(1)}" class="capsule" style="fill:hsl(${hue} 40% 22%)"/>${pic}
      <g clip-path="url(#micclip)" class="grille">${grille}</g><rect x="${(cx - mr).toFixed(1)}" y="${(cy - mr * 1.3).toFixed(1)}" width="${(mr * 2).toFixed(1)}" height="${(mr * 2.6).toFixed(1)}" rx="${mr.toFixed(1)}" class="rim"/>
      <rect x="${(cx - mr * .7).toFixed(1)}" y="${(cy + mr * 1.3 - 2).toFixed(1)}" width="${(mr * 1.4).toFixed(1)}" height="10" rx="5" class="band"/>
      <path d="M${(cx - mr * .8).toFixed(1)} ${(cy + mr * 1.3 + 6).toFixed(1)} Q${cx} ${(cy + mr * 1.3 + 36).toFixed(1)} ${(cx + mr * .8).toFixed(1)} ${(cy + mr * 1.3 + 6).toFixed(1)}" class="yoke"/>
      <rect x="${(cx - 4).toFixed(1)}" y="${(cy + mr * 1.3 + 24).toFixed(1)}" width="8" height="${Math.max(10, H2 - (cy + mr * 1.3 + 24) - 22).toFixed(1)}" class="stand"/><ellipse cx="${cx}" cy="${(H2 - 16).toFixed(1)}" rx="${(mr * 1.1).toFixed(1)}" ry="9" class="base"/>`;
    const legend = G.map(([k, n], i) => `<a href="#atlas/genre/${esc(k)}"><i style="background:hsl(${(hue + 40 + i * 53) % 360} 60% 62%)"></i>${esc(genreName(k))} <span class="mono">${fmt(n)}</span></a>`).join("");
    const pk = D.reduce((a, d) => (by[d] || 0) > (by[a] || 0) ? d : a, D[0]);
    const say = `${c.name} at the microphone: each wave of sound is a decade, from the ${D[0]} nearest to the ${D[D.length - 1]} furthest out, brighter and wider where there were more songs. The strongest is the ${pk} (${fmt(by[pk])} songs).${G.length ? ` Most sung: ${genreName(G[0][0])}.` : ""}`;
    return { say, cls: "rec", svg: `<div class="at-mic"><svg viewBox="0 0 ${W2} ${H2}" width="${W2}" height="${H2}">${waves}${head}</svg></div>${legend ? `<div class="at-reclegend">${legend}</div>` : ""}` };
  }
  function vizHarmonium(slug, w, h) {
    const c = A.d.canons[slug], by = c.songs || {}, D = decRange(Object.keys(by)).filter(d => /^\d{4}s$/.test(d));
    if (!D.length) return null;
    const hue = hueOf(slug), maxV = Math.max(1, ...D.map(d => by[d] || 0)), G = canonGenres(slug, 5), gt = Math.max(1, ...G.map(g => g[1]));
    const W2 = Math.min(w, 860), bw = Math.min(W2 - 20, Math.max(640, D.length * 64 + 48)), bx = (W2 - bw) / 2;
    const kw = Math.min(90, (bw - 48) / D.length), kb = Math.min(26, kw * .45), kx0 = (W2 - kw * D.length) / 2;
    const keyH = Math.min(150, h * .42), top = h - keyH - 14, port = okImg(c.portrait);
    const keys = D.map((d, i) => { const v = (by[d] || 0) / maxV, x = kx0 + i * kw;
      return `<a ${by[d] ? `href="#atlas/decade/${d}"` : ""} aria-label="${esc(d)}: ${fmt(by[d] || 0)} songs" class="key" style="--i:${i};--v:${v.toFixed(3)}"><rect x="${(x + 1).toFixed(1)}" y="${top}" width="${(kw - 2).toFixed(1)}" height="${keyH.toFixed(1)}" rx="4" style="fill:hsl(${hue} ${20 + 60 * v}% ${86 - 30 * v}%)"><title>${esc(`${d}: ${fmt(by[d] || 0)} songs`)}</title></rect>
        <rect x="${(x + 4).toFixed(1)}" y="${(top + keyH - 10 - (keyH - 40) * v).toFixed(1)}" width="${(kw - 8).toFixed(1)}" height="${((keyH - 40) * v + 4).toFixed(1)}" rx="3" class="lvl" style="fill:hsl(${hue} 70% 50% / .55)"/>
        <text x="${(x + kw / 2).toFixed(1)}" y="${(top + keyH - 14).toFixed(1)}" text-anchor="middle" class="lab">${decLabel(d, kw)}</text></a>`; }).join("");
    const blacks = D.slice(0, -1).map((d, i) => [0, 1, 3, 4, 5].includes(i % 7) ? `<rect x="${(kx0 + (i + 1) * kw - kb / 2).toFixed(1)}" y="${top}" width="${kb.toFixed(1)}" height="${(keyH * .55).toFixed(1)}" rx="2" class="blk"/>` : "").join("");
    // stops: one per genre across the panel, the knob raised as far as the genre's share, its name beneath
    const sp = (bw - 40) / Math.max(1, G.length), base = top - 26;
    const stops = G.map(([k, n], i) => { const x = bx + 20 + sp * (i + .5), pull = 6 + 26 * n / gt, nm = genreName(k), cut = Math.max(4, Math.floor(sp / 7.2));
      return `<a href="#atlas/genre/${esc(k)}" aria-label="${esc(nm)}: ${fmt(n)} songs" class="stop" style="--i:${i}"><rect x="${(x - 3).toFixed(1)}" y="${(base - pull).toFixed(1)}" width="6" height="${pull.toFixed(1)}" class="rod"/><circle cx="${x.toFixed(1)}" cy="${(base - pull).toFixed(1)}" r="10" class="knob" style="fill:hsl(${(hue + 40 + i * 53) % 360} 55% 55%)"/><text x="${x.toFixed(1)}" y="${(base + 16).toFixed(1)}" text-anchor="middle" class="slab">${esc(nm.length > cut ? nm.slice(0, cut - 1) + "…" : nm)}</text><title>${esc(nm)}: ${fmt(n)} songs</title></a>`; }).join("");
    const notes = D.map((d, i) => (by[d] || 0) / maxV > .5 ? `<text x="${(kx0 + i * kw + kw / 2).toFixed(1)}" y="${(top + 30).toFixed(1)}" text-anchor="middle" class="note" style="--d:${(i * .45).toFixed(2)}s">${i % 2 ? "♫" : "♪"}</text>` : "").join("");
    const btop = top - 92;
    const body = `<rect x="${bx.toFixed(1)}" y="${btop.toFixed(1)}" width="${bw.toFixed(1)}" height="${(keyH + 106).toFixed(1)}" rx="14" class="wood"/><rect x="${bx.toFixed(1)}" y="${btop.toFixed(1)}" width="${bw.toFixed(1)}" height="18" rx="9" class="lid"/><line x1="${(bx + 16).toFixed(1)}" x2="${(bx + bw - 16).toFixed(1)}" y1="${base}" y2="${base}" class="sill"/>`;
    const pk = D.reduce((a, d) => (by[d] || 0) > (by[a] || 0) ? d : a, D[0]);
    const label = port ? `<img class="hport" src="${esc(c.portrait)}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">` : "";
    const say = `${c.name}'s songs on a harmonium: each key is a decade from the ${D[0]} to the ${D[D.length - 1]}, filled as far as that decade's songs reach; the fullest is the ${pk} (${fmt(by[pk])} songs). The stops above are their genres, raised as far as each one's share${G.length ? `; ${genreName(G[0][0])} is highest` : ""}.`;
    const vy = btop - (port ? 70 : 8), vh = h - vy;
    return { say, cls: "harm", svg: `<div class="at-harm" style="--w:${W2}px">${label}<svg viewBox="0 ${vy.toFixed(1)} ${W2} ${vh.toFixed(1)}" width="${W2}" height="${vh.toFixed(1)}">${body}${stops}${keys}${blacks}${notes}</svg></div>` };
  }
  function vizNotebook(slug, w, h) {
    const c = A.d.canons[slug], by = c.songs || {}, D = decRange(Object.keys(by)).filter(d => /^\d{4}s$/.test(d));
    if (!D.length) return null;
    const hue = hueOf(slug), maxV = Math.max(1, ...D.map(d => by[d] || 0)), G = canonGenres(slug, 5), r = rnd(hue + 7);
    const W2 = Math.min(w, 880), one = W2 < 600, pg = one ? 0 : W2 / 2, top0 = one ? 92 : 54, lh = Math.max(22, Math.min(34, (h - top0 - 16) / Math.max(D.length, 6)));
    const scrib = (x0, y, len) => { let d = `M${x0.toFixed(1)} ${y.toFixed(1)}`, x = x0; while (x < x0 + len) { const s2 = 8 + r() * 14; d += ` q${(s2 / 2).toFixed(1)} ${(-6 - r() * 6).toFixed(1)} ${s2.toFixed(1)} ${(r() * 2 - 1).toFixed(1)}`; x += s2; if (r() < .18) { d += ` m${(4 + r() * 6).toFixed(1)} 0`; x += 6; } } return d; };
    const lines = D.map((d, i) => { const y = top0 + i * lh, v = (by[d] || 0) / maxV, len = Math.max(10, ((one ? W2 : pg) - 140) * v);
      return `<a ${by[d] ? `href="#atlas/decade/${d}"` : ""} aria-label="${esc(d)}: ${fmt(by[d] || 0)} songs"><text x="${(pg + 26).toFixed(1)}" y="${(y + 4).toFixed(1)}" class="dl">${esc(d)}</text><path d="${scrib(pg + 84, y, len)}" class="ink" style="--i:${i}"/><title>${esc(`${d}: ${fmt(by[d] || 0)} songs`)}</title></a>`; }).join("");
    const rules = Array.from({ length: Math.floor((h - 40) / lh) }, (_, i) => { const y = (top0 + 4 + i * lh).toFixed(1); return `<line x1="${pg + 14}" x2="${W2 - 14}" y1="${y}" y2="${y}" class="rule"/>${one ? "" : `<line x1="14" x2="${pg - 14}" y1="${y}" y2="${y}" class="rule"/>`}`; }).join("");
    const notes = one ? `<text x="20" y="68" class="mn">${G.slice(0, 1).map(([k, n]) => `<a href="#atlas/genre/${esc(k)}" aria-label="${esc(genreName(k))}: ${fmt(n)} songs"><tspan>${esc(genreName(k))} · ${fmt(n)}  </tspan></a>`).join("")}</text>`
      : G.map(([k, n], i) => `<a href="#atlas/genre/${esc(k)}" aria-label="${esc(genreName(k))}: ${fmt(n)} songs"><text x="${(pg - 30).toFixed(1)}" y="${(h * .55 + i * 26).toFixed(1)}" text-anchor="end" class="mn" style="--r:${((r() - .5) * 5).toFixed(1)}deg">${esc(genreName(k))} · ${fmt(n)}</text></a>`).join("");
    const pk = D.reduce((a, d) => (by[d] || 0) > (by[a] || 0) ? d : a, D[0]);
    const photo = okImg(c.portrait) && !one ? `<img class="npic" src="${esc(c.portrait)}" alt="" referrerpolicy="no-referrer" onerror="this.remove()">` : "";
    const say = `${c.name}'s songs in an open notebook: each line is a decade from the ${D[0]} to the ${D[D.length - 1]}, its ink as long as that decade's songs; the longest is the ${pk} (${fmt(by[pk])} songs). The margin notes are their genres${G.length ? `, ${genreName(G[0][0])} first` : ""}.`;
    return { say, cls: "nb", svg: `<div class="at-notebook" style="--w:${W2}px;--h:${h}px">${photo}<svg viewBox="0 0 ${W2} ${h}" width="${W2}" height="${h}">
      <rect x="2" y="6" width="${W2 - 4}" height="${h - 12}" rx="8" class="cover"/>${one ? "" : `<rect x="10" y="12" width="${pg - 12}" height="${h - 24}" rx="4" class="page"/>`}<rect x="${pg + (one ? 10 : 2)}" y="12" width="${(one ? W2 - 20 : pg - 12)}" height="${h - 24}" rx="4" class="page"/>
      ${one ? "" : `<line x1="${pg}" x2="${pg}" y1="12" y2="${h - 12}" class="spine"/>`}${rules}<line x1="${pg + 76}" x2="${pg + 76}" y1="${one ? top0 - 18 : 14}" y2="${h - 14}" class="margin"/>
      <text x="${one ? 20 : pg - 30}" y="${(one ? 44 : h * .55 - 30).toFixed(1)}" text-anchor="${one ? "start" : "end"}" class="name">${esc(c.name)}</text>${notes}${lines}
      <g transform="translate(${(W2 - 70).toFixed(1)} ${(h - 96).toFixed(1)}) rotate(35)"><g class="pen"><rect x="0" y="0" width="12" height="74" rx="5" class="barrel"/><path d="M0 74 L6 94 L12 74 Z" class="nib"/></g></g></svg></div>` };
  }

  // A decade: a film reel of its posters running past, and the pulse of its busiest voices.
  function vizReel(d, w, h, art) {
    const films = ((art[`decade:${d}`] || {}).films || []).filter(f => okImg(f.thumb));
    const canons = Object.entries(A.d.canons).map(([s, c]) => [s, c.name, (c.songs || {})[d] || 0]).filter(r => r[2]).sort((a, b) => b[2] - a[2]).slice(0, 10);
    if (!films.length && !canons.length) return null;
    const max = Math.max(1, ...canons.map(r => r[2])), fh = Math.round(Math.min(220, h * .58));
    const frames = films.map(f => `<a class="rf" href="#atlas/film/${esc(f.r)}/${esc(f.d)}/${f.id}" title="${esc(f.t + (f.y ? ` (${f.y})` : "") + ". " + f.credit)}" tabindex="-1"><img src="${esc(f.thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.parentNode.remove()"></a>`).join("");
    const reel = films.length ? `<div class="at-reel" style="--fh:${fh}px"><div class="reeltrack">${frames}${frames}</div></div>` : "";
    const eq = canons.length ? `<div class="at-eq">${canons.map(([s, n, v], i) => `<a href="#atlas/maestro/${esc(s)}" style="--v:${(v / max).toFixed(3)};--i:${i};--hue:${hueOf(s)}" aria-label="${esc(n)}: ${fmt(v)} songs"><span class="bar"></span><b>${esc(n)}</b><span class="mono">${fmt(v)}</span></a>`).join("")}</div>` : "";
    const regs = Object.values(A.d.registers).filter(r => r.films[d]).map(r => `${fmt(r.films[d])} ${r.name} films`);
    const say = `The ${d} in one reel: ${regs.join(" and ") || "no register films"}${canons.length ? `. Busiest voices: ${canons.slice(0, 3).map(([, n, v]) => `${n} (${fmt(v)})`).join(", ")}` : ""}.`;
    return { say, cls: "reelbox", svg: reel + eq };
  }

  const PRAHAR = { d1: 6, d2: 9, d3: 12, d4: 15, n1: 18, n2: 21, n3: 0, n4: 3 };
  const prOf = hr => Object.keys(PRAHAR).find(k => hr >= PRAHAR[k] && hr < PRAHAR[k] + 3);
  const RG = { lens: null };
  async function ragaLens() { RG.lens ??= await shard("canon/atlas/lenses/ragas.json"); return RG.lens; }
  const ragaHref = r => "#atlas/raga/" + encodeURIComponent(r);
  // Ragas across one day, dawn to dawn, scrolling sideways: the sky changes with the hours, each raga floats in
  // its traditional prahar, as large as the canons' songs in it, and a line marks the visitor's hour. Ragas with
  // no fixed time (light, Carnatic-born, the monsoon Malhars) drift in the clouds below.
  const DAY0 = 6, PXH = 150;
  const SKY = [[0, "#0b0a1f"], [3, "#12123a"], [5, "#3b2f6b"], [6, "#c9708a"], [7, "#e9a46a"], [9, "#6fa7d6"], [12, "#86bde6"], [15, "#79a6d2"],
    [17, "#e0a066"], [18, "#c45f78"], [19, "#5b3d82"], [21, "#1f1b4d"], [24, "#0b0a1f"]];
  function vizDay(cur, w, h) {
    const R0 = RG.lens; if (!R0) return null;
    const R = R0.ragas || {}, info = R0.info || {}, times = R0.times || {};
    const tot = Object.fromEntries(Object.entries(R).map(([r, by]) => [r, Object.values(by).reduce((a, x) => a + sum(x), 0)]));
    const max = Math.max(1, ...Object.values(tot)), W2 = 24 * PXH, H2 = Math.max(300, h), ground = H2 - 46;
    const X = hr => ((hr - DAY0 + 24) % 24) * PXH, now = new Date(), nh = now.getHours() + now.getMinutes() / 60, np = prOf(now.getHours());
    const stops = []; for (let k = 0; k <= 24; k++) { const hr = (DAY0 + k) % 24, j = SKY.findIndex(s => s[0] >= hr), a = SKY[Math.max(0, j - 1)], b = SKY[j];
      stops.push(`<stop offset="${(k / 24).toFixed(4)}" stop-color="${b[0] === hr ? b[1] : a[1]}"/>`); }
    const by = {}; for (const r of Object.keys(R)) { const k = (info[r] || {}).time || "any"; (by[k] ??= []).push(r); }
    const rad = r => 5 + 22 * Math.sqrt(tot[r] / max);
    const tip = r => { const i = info[r] || {}; return `${r}: ${fmt(tot[r])} songs${i.thaat ? ", " + i.thaat + " thaat" : ""}${i.time ? ", " + (times[i.time] || i.time) : ", no fixed time"}${i.mood ? ", " + i.mood : ""}`; };
    let dots = "";
    for (const [k, h0] of Object.entries(PRAHAR)) {
      const list = (by[k] || []).sort((a, b) => tot[b] - tot[a]), rows = list.length > 10 ? 4 : 3, per = Math.ceil(list.length / rows);
      list.forEach((r, i) => { const row = i % rows, col = Math.floor(i / rows), x = X(h0) + (col + .5 + (row % 2) * .35) / (per + .35) * 3 * PXH, y = 70 + row * (ground - 120) / (rows - 1 || 1), on = r === cur;
        dots += `<a href="${ragaHref(r)}" class="rg${on ? " cur" : ""}" aria-label="${esc(tip(r))}"${on ? ' aria-current="page"' : ""} style="--i:${i}"><circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rad(r).toFixed(1)}"><title>${esc(tip(r))}</title></circle><text x="${x.toFixed(1)}" y="${(y + rad(r) + 14).toFixed(1)}" text-anchor="middle">${esc(r)}</text></a>`; });
    }
    const hours = Array.from({ length: 24 }, (_, k) => { const hr = (DAY0 + k) % 24, x = X(hr), lab = hr === 0 ? "midnight" : hr === 12 ? "noon" : hr < 12 ? hr + " am" : hr - 12 + " pm";
      return `<line x1="${x}" x2="${x}" y1="${ground}" y2="${ground + (hr % 3 ? 5 : 10)}" class="tk"></line>${hr % 3 ? "" : `<text x="${x + 4}" y="${ground + 22}" class="lab">${lab}</text>`}`; }).join("");
    const bands = Object.entries(PRAHAR).map(([k, h0]) => `<line x1="${X(h0)}" x2="${X(h0)}" y1="0" y2="${ground}" class="sep"></line><text x="${X(h0) + 1.5 * PXH}" y="28" text-anchor="middle" class="pn${k === np ? " now" : ""}${cur && (info[cur] || {}).time === k ? " cur" : ""}">${esc(String(times[k] || k).split(",")[0])}</text>`).join("");
    // the sun climbs from 6 am to its noon height and sets at 6 pm; the moon rides the night
    const arc = (h0, h1, cls) => { const x0 = X(h0), x1 = X(h0) + (h1 - h0 + 24) % 24 * PXH, mx = (x0 + x1) / 2; return `<path d="M${x0} ${ground}Q${mx} ${-ground * .35} ${x1} ${ground}" class="${cls}"></path>`; };
    const sx = X(12), mx = X(0);
    const hills = (() => { let d = `M0 ${ground}`; const r = rnd(42); for (let x = 0; x <= W2; x += 60) d += `L${x} ${(ground - 6 - r() * 16).toFixed(1)}`; return d + `L${W2} ${ground}Z`; })();
    const any = (by.any || []).sort((a, b) => tot[b] - tot[a]);
    const clouds = any.length ? `<ul class="at-clouds" aria-label="Ragas with no fixed time">${any.map(r => `<li><a href="${ragaHref(r)}" class="cloud${/malhar/i.test(r) ? " rain" : ""}${r === cur ? " cur" : ""}"${r === cur ? ' aria-current="page"' : ""} title="${esc(tip(r))}"><span>${esc(r)}</span><span class="mono">${fmt(tot[r])}</span></a></li>`).join("")}</ul>` : "";
    const ci = cur && info[cur], tops = (by[np] || []).sort((a, b) => tot[b] - tot[a]).slice(0, 2);
    const say = cur
      ? `${cur} in the day: ${ci && ci.time ? `sung ${String(times[ci.time] || ci.time).toLowerCase()}` : "no fixed time of day, so it drifts in the clouds"}${ci && ci.thaat ? `, ${ci.thaat} thaat` : ""}${ci && ci.season ? `, ${ci.season}` : ""}${ci && ci.mood ? `, mood ${ci.mood}` : ""}. The canons hold ${fmt(tot[cur] || 0)} songs in it. Scroll sideways through the day.`
      : `${Object.keys(R).length} ragas across one day, dawn to dawn, each in its traditional time and as large as the canons' songs in it; ragas with no fixed time drift in the clouds. It is now ${String(times[np] || "").toLowerCase()}${tops.length ? `: ${tops.join(" and ")} fit the hour` : ""}. Scroll sideways through the day.`;
    const focus = cur ? (ci && ci.time ? PRAHAR[ci.time] + 1.5 : nh) : nh;
    return { say, cls: "day", svg: `<div class="at-dayctl"><button type="button" data-day="-3" aria-label="Earlier in the day">←</button><button type="button" data-day="now">Now</button><button type="button" data-day="3" aria-label="Later in the day">→</button></div>
      <div class="at-dayscroll" tabindex="0" role="group" aria-label="The day, dawn to dawn. Scroll sideways or use the arrow keys." data-focus="${X(focus)}"><svg viewBox="0 0 ${W2} ${H2}" width="${W2}" height="${H2}">
      <defs><linearGradient id="sky24" x1="0" x2="1" y1="0" y2="0">${stops.join("")}</linearGradient><linearGradient id="skyfade" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".35"/><stop offset=".6" stop-color="#000" stop-opacity="0"/></linearGradient></defs>
      <rect width="${W2}" height="${ground}" fill="url(#sky24)" class="skyb"></rect><rect width="${W2}" height="${ground}" fill="url(#skyfade)"></rect>
      ${arc(6, 18, "sunpath")}${arc(18, 6, "moonpath")}<circle cx="${sx}" cy="${(ground * .32).toFixed(0)}" r="20" class="sun"></circle><circle cx="${mx}" cy="${(ground * .32).toFixed(0)}" r="15" class="moonc"></circle>
      ${bands}<path d="${hills}" class="hills"></path><rect y="${ground}" width="${W2}" height="${H2 - ground}" class="earth"></rect>${hours}
      ${dots}<line x1="${X(nh)}" x2="${X(nh)}" y1="40" y2="${ground}" class="nowl"></line><text x="${X(nh) + 6}" y="${ground - 8}" class="nowt">now</text></svg></div>${clouds}`,
      after: box => {
        const sc = box.querySelector(".at-dayscroll"), go = (x, smooth) => sc.scrollTo({ left: Math.max(0, x - sc.clientWidth / 2), behavior: smooth && motionOK() ? "smooth" : "auto" });
        go(+sc.dataset.focus, false);
        box.querySelectorAll("[data-day]").forEach(b => b.onclick = () => b.dataset.day === "now" ? go(X(nh), true) : sc.scrollBy({ left: +b.dataset.day * PXH, behavior: motionOK() ? "smooth" : "auto" }));
        sc.addEventListener("keydown", e => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); sc.scrollBy({ left: d * PXH, behavior: motionOK() ? "smooth" : "auto" }); } });
        // drag to scroll with a mouse; wheel turns sideways
        let x0 = null, s0 = 0, moved = false;
        sc.addEventListener("pointerdown", e => { if (e.pointerType !== "mouse" || e.button) return; x0 = e.clientX; s0 = sc.scrollLeft; moved = false; });
        sc.addEventListener("pointermove", e => { if (x0 === null) return; const dx = e.clientX - x0; if (Math.abs(dx) > 4) { moved = true; sc.classList.add("drag"); } sc.scrollLeft = s0 - dx; });
        const up = () => { x0 = null; sc.classList.remove("drag"); }; sc.addEventListener("pointerup", up); sc.addEventListener("pointerleave", up);
        sc.addEventListener("click", e => { if (moved) { e.preventDefault(); moved = false; } }, true);
        sc.addEventListener("wheel", e => { if (Math.abs(e.deltaY) > Math.abs(e.deltaX) && !e.shiftKey && sc.scrollWidth > sc.clientWidth) { const l = sc.scrollLeft; sc.scrollLeft += e.deltaY; if (sc.scrollLeft !== l) e.preventDefault(); } }, { passive: false });
      } };
  }
  function ragaPage(name) {
    const R = RG.lens.ragas || {}, info = (RG.lens.info || {})[name] || {}, times = RG.lens.times || {}, songs = R[name] || {};
    const total = Object.values(songs).reduce((a, x) => a + sum(x), 0), I = RG.lens.info || {};
    const near = (key, val) => Object.keys(R).filter(r => r !== name && val && (I[r] || {})[key] === val).sort((a, b) => Object.values(R[b]).reduce((x, y) => x + sum(y), 0) - Object.values(R[a]).reduce((x, y) => x + sum(y), 0));
    return `${sceneHead("raga", name)}<div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><a href="#atlas/lens/ragas">Ragas</a><span aria-hidden="true">/</span><span aria-current="page">${esc(name)}</span></nav>
      <div class="at-titlerow"><div><h1>${esc(name)}</h1><p class="lede">${esc(["Raga", info.thaat ? info.thaat + " thaat" : "", info.time ? times[info.time] : "No fixed time of day", info.season || "", info.mood || ""].filter(Boolean).join(" · "))}</p></div>
      <dl class="at-stats"><div><dt>CANON SONGS</dt><dd>${fmt(total)}</dd></div><div><dt>VOICES</dt><dd>${fmt(Object.keys(songs).length)}</dd></div></dl></div></div>${sceneTail()}
    <div class="at-wrap at-body">
      ${section("Who sang it, by decade", canonTable(songs), "who-h")}
      ${section("In each maestro's raga view", chips(Object.entries(songs).sort((a, b) => sum(b[1]) - sum(a[1])).map(([c]) => [`#${c}/ragas`, canonName(c)])), "mv-h")}
      ${info.time ? section("Ragas of the same hour", chips(near("time", info.time).map(r => [ragaHref(r), r])), "t-h") : ""}
      ${info.thaat ? section(`Ragas of ${info.thaat} thaat`, chips(near("thaat", info.thaat).map(r => [ragaHref(r), r])), "th-h") : ""}
      <p class="muted small">Only ragas a source names or you confirmed count; a song with no known raga is left out.</p>
    </div>`;
  }
  async function paintScene(main, h) {
    const sc = main.querySelector(".at-scene"); if (!sc) return;
    const top = main.querySelector(".at-top"); if (top) document.documentElement.style.setProperty("--top-h", top.offsetHeight + "px");
    if (!sc.querySelector("[data-viz]")) return;
    const box = sc.querySelector(".at-vizbox"), cap = sc.querySelector(".at-scene-sum"), fig = sc.querySelector("[data-viz]");
    const kind = sc.dataset.scene, id = sc.dataset.id;
    const w = Math.max(280, Math.round(box.clientWidth || 900)), hh = Math.round(Math.max(200, Math.min(380, innerHeight * (innerWidth < 700 ? .34 : .42))));
    let art = {};
    if (kind === "decade" || kind === "wave") { try { art = (await shard("canon/atlas/art.json")).art || {}; } catch { /* no pictures */ } if (route() !== h) return; }
    const out = kind === "place" ? vizSkyline(id, w, hh) : kind === "genre" ? (vizMotif(id, w, hh) || vizRiver("genre", id, w, hh)) : kind === "wave" ? (isMusic(id) ? vizMedium(id, w, hh + 40) : vizProjector(id, w, hh + 60, art))
      : kind === "maestro" ? vizMaestro(id, w, hh + 60) : kind === "decade" ? vizReel(id, w, hh, art) : kind === "raga" ? vizDay(id, w, hh + 40) : null;
    if (!out) { fig.remove(); return; }
    box.innerHTML = out.svg; box.className = "at-vizbox " + (out.cls || kind);
    if (out.after) out.after(box);
    cap.textContent = out.say;
    fig.classList.add("on");
  }
  // the scene's backdrop: its pictures in two slowly drifting rows, tinted in the page's colour
  function sceneBg(sc, lead, films) {
    const bg = sc.querySelector(".at-scene-bg"); if (!bg) return;
    const pics = [...(lead ? [lead.thumb] : []), ...films.map(f => f.thumb)].filter(okImg);
    if (!pics.length) return;
    while (pics.length < 10) pics.push(...pics.slice(0, 10 - pics.length));
    const row = (list, k) => { const im = list.map(u => `<img src="${esc(u)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()">`).join("");
      return `<div class="bgrow r${k}"><div class="run">${im}${im}</div></div>`; };
    const half = Math.ceil(pics.length / 2);
    bg.innerHTML = row(pics, 0) + row(pics.slice(half).concat(pics.slice(0, half)).reverse(), 1);
    requestAnimationFrame(() => bg.classList.add("on"));
  }
  document.addEventListener("click", ev => {
    const b = ev.target.closest("[data-down]"); if (!b) return;
    const body = document.querySelector(".at-scene + .at-body"); if (!body) return;
    body.scrollIntoView({ behavior: motionOK() ? "smooth" : "auto", block: "start" });
    const h2 = body.querySelector("h2"); if (h2) { h2.tabIndex = -1; h2.focus({ preventScroll: true }); }
  });

  // Waves: play the century (Amitabh, 12 Dec 2026): year by year through the span of the waves shown, the
  // playhead runs along the waves timeline lighting the waves alive that year, a stage shows the year's films
  // (`years.json`: counts per wave, the films with most songs, free pictures) and a panel says which waves
  // begin, run and end. A slider moves through the years by hand.
  const CENTURY_STEP = 650;
  const showInds = () => A.ind === "both" ? ["bollywood", "hollywood"] : [A.ind];
  const isMusic = id => (L().waves[id] || {}).industry === "music";
  function centuryYears() {
    const now = new Date().getFullYear(), ws = Object.values(L().waves).filter(w => showInds().includes(w.industry));
    return [Math.min(...ws.map(w => w.start)), now];
  }
  function centuryStop(main, keep) {
    clearInterval(A.century); A.century = 0;
    const btn = main && main.querySelector("[data-play-century]");
    if (btn) { btn.setAttribute("aria-pressed", "false"); btn.innerHTML = keep ? "▶ Play on" : "▶ Play the century"; }
  }
  function centuryShow(main, y, years) {
    A.waveYear = y;
    const now = new Date().getFullYear(), Y0 = 1910, Y1 = Math.ceil((now + 4) / 10) * 10, pos = (y + .5 - Y0) / (Y1 - Y0) * 100;
    main.querySelectorAll(".at-timeline .track .ph").forEach(p => { p.style.left = pos.toFixed(2) + "%"; p.hidden = false; });
    const live = Object.entries(L().waves).filter(([, w]) => showInds().includes(w.industry) && w.start <= y && (w.end || now) >= y).sort((a, b) => showInds().indexOf(a[1].industry) - showInds().indexOf(b[1].industry) || a[1].start - b[1].start);
    main.querySelectorAll(".at-timeline [data-wave]").forEach(b => b.classList.toggle("live", live.some(([k]) => k === b.dataset.wave)));
    const regs = showInds().map(k => (L().industries[k] || {}).register).filter(slug => A.d.registers[slug]).map(slug => [slug, A.d.registers[slug]]);
    const yr = regs.map(([slug, r]) => [slug, r, ((years[slug] || {})[y]) || { n: 0, w: {}, top: [], pics: [] }]);
    const stage = main.querySelector("[data-yearstage]");
    if (stage) {
      stage.querySelector(".yr").textContent = y;
      const pics = yr.flatMap(([slug, , e]) => e.pics.slice(0, yr.length > 1 ? 3 : 5).map(f => ({ ...f, r: slug }))).filter(f => okImg(f.thumb));
      const tops = yr.flatMap(([slug, , e]) => e.top.map(f => ({ ...f, r: slug }))).filter(f => !pics.some(p => p.id === f.id && p.r === f.r)).slice(0, 4);
      stage.querySelector(".pics").innerHTML = pics.map((f, i) => `<a class="yp" style="--i:${i}" href="#atlas/film/${esc(f.r)}/${esc(f.d)}/${f.id}" title="${esc(f.t + " (" + y + "). " + f.credit)}"><img src="${esc(f.thumb)}" alt="" referrerpolicy="no-referrer" onerror="this.parentNode.remove()"><span>${esc(f.t)}</span></a>`).join("")
        + tops.map((f, i) => `<a class="yt" style="--i:${pics.length + i}" href="#atlas/film/${esc(f.r)}/${esc(f.d)}/${f.id}"><b>${esc(f.t)}</b><span class="mono">${fmt(f.n)} songs</span></a>`).join("");
      stage.classList.toggle("empty", !pics.length && !tops.length);
    }
    const out = main.querySelector(".at-readout");
    if (out) {
      const nums = yr.map(([, r, e]) => `<li><b>${fmt(e.n)}</b> ${esc(r.name)} films</li>`).join("");
      const tag = w => w.start === y ? `<em>begins</em>` : w.end === y ? `<em>ends</em>` : `<span class="mono">year ${y - w.start + 1}</span>`;
      const waveRow = ([k, w]) => { const n = yr.reduce((a, [, , e]) => a + (e.w[k] || 0), 0), span = (w.end || now) - w.start + 1, f = Math.min(1, (y - w.start + 1) / span);
        return `<li><a href="#atlas/wave/${k}">${esc(w.name)}</a> ${tag(w)}${n ? `<span class="mono"> · ${fmt(n)} films</span>` : ""}<i class="bar" style="--f:${f.toFixed(3)}"></i></li>`; };
      const d = Math.floor(y / 10) * 10 + "s";
      const voice = Object.entries(A.d.canons).map(([s, c]) => [s, c.name, (c.songs || {})[d] || 0]).filter(r => r[2]).sort((a, b) => b[2] - a[2]).slice(0, 3);
      out.innerHTML = `<ul class="nums">${nums}</ul>
        ${live.length ? `<div class="k mono">WAVES THIS YEAR</div><ul class="wl">${live.map(waveRow).join("")}</ul>` : `<p class="muted">No wave on the timeline this year.</p>`}
        ${voice.length ? `<div class="k mono">MOST HEARD VOICES OF THE ${esc(d.toUpperCase())}</div><p>${voice.map(([s, n, v]) => `<a href="#atlas/maestro/${esc(s)}">${esc(n)}</a> <span class="mono">${fmt(v)}</span>`).join(" · ")}</p>` : ""}`;
    }
    const sl = main.querySelector("[data-dec-scrub]"); if (sl) { sl.value = y; sl.setAttribute("aria-valuetext", String(y)); }
  }
  async function wireCentury(main) {
    const btn = main.querySelector("[data-play-century]"), sl = main.querySelector("[data-dec-scrub]"); if (!btn) return;
    const h = route(), [y0, y1] = centuryYears();
    let years = {};
    try { years = (await shard("canon/atlas/years.json")).years || {}; } catch { /* counts only */ }
    if (route() !== h || !document.body.contains(btn)) return;
    btn.onclick = () => {
      if (A.century) return centuryStop(main, true);
      let y = A.waveYear && A.waveYear >= y0 && A.waveYear < y1 ? A.waveYear : y0 - 1;
      const step = () => {
        if (route() !== h || !document.body.contains(btn)) { clearInterval(A.century); A.century = 0; return; }
        if (++y > y1) { centuryStop(main); btn.innerHTML = "↻ Play the century again"; return; }
        centuryShow(main, y, years);
      };
      btn.setAttribute("aria-pressed", "true"); btn.innerHTML = "❚❚ Pause";
      step(); A.century = setInterval(step, motionOK() ? CENTURY_STEP : CENTURY_STEP * 2);
    };
    if (sl) sl.oninput = () => { centuryStop(main, true); centuryShow(main, +sl.value, years); };
    if (A.waveYear && A.waveYear >= y0 && A.waveYear <= y1) centuryShow(main, A.waveYear, years);
  }

  // Where a film to watch comes from. Whatever a site lets us embed is shown; when its rights are not
  // confirmed the page names the site, the uploader and the link (Amitabh, 12 Dec 2026).
  function watchSource(w, plain) {
    const site = ({ commons_video: "Wikimedia Commons", youtube: "YouTube", internet_archive: "the Internet Archive" })[w.kind] || "its site";
    const src = w.source && /^https:\/\//.test(w.source) ? w.source : "";
    const by = w.channel ? `, uploaded by ${w.channel}` : "";
    const rights = w.rights === "unconfirmed" ? `Its rights are not confirmed; ${site} allows it to be shown here.`
      : w.rights === "public domain" ? "In the public domain." : w.rights === "free licence" ? "Under a free licence."
      : w.rights === "rights holder" ? "Uploaded by the rights holder." : "";
    const text = `Sourced from ${site}${by}. ${rights} It plays from ${site}; nothing is copied.`;
    return plain ? text : `Sourced from ${src ? `<a href="${esc(src)}" rel="noopener">${esc(site)}</a>` : esc(site)}${esc(by)}. ${esc(rights)} It plays from ${esc(site)}${w.kind === "youtube" ? " in its privacy-enhanced mode" : ""}; nothing is copied.`;
  }
  const creditNote = anchor => `<p class="small muted">Pictures from Wikimedia Commons, each under a free licence; authors and licences are on the <a href="credits.html${anchor ? "#" + anchor : ""}">image credits</a> page.</p>`;
  // The maestros page: halls (a tradition or a part of the world, from maestro_halls.tsv), each with its own page and
  // groups. Search, role and "canon built" narrow every hall at once (Amitabh, 26 Dec 2026: room to keep adding).
  const HALL_ROLES = [["", "Everyone"], ["singer", "Singers"], ["composer", "Composers"], ["lyricist", "Lyricists"], ["instrumentalist", "Instrumentalists"]];
  const HF = { q: "", role: "", built: false, az: false, open: new Set() };
  const GROUP_FIRST = 16;
  const hallsLens = () => shard("canon/atlas/lenses/maestros.json");
  const mFold = t => String(t || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[.\s'’-]+/g, "");
  function maestrosPage(hall) {
    return `<div data-halls="${esc(hall || "")}"><section class="at-hero"><div class="at-wrap"><h1>Maestros</h1><p class="lede">Loading…</p></div></section></div>`;
  }
  const mPlanned = m => !m.slug;
  function mTile(m) {
    const yrs = m.born ? `${m.born}–${m.died || ""}` : "";
    const sub = m.slug ? `${fmt(m.n)} in canon` : yrs;
    const href = m.slug ? "#atlas/maestro/" + m.slug : m.place ? "#atlas/place/" + m.place : "#atlas/maestros";
    return tile(href, m.name, sub, m.thumb, [m.note, m.credit].filter(Boolean).join(" · "), mPlanned(m) ? " planned" : "");
  }
  // built canons first, largest first; then the planned ones by birth year
  const mOrder = (a, b) => (mPlanned(a) - mPlanned(b)) || (a.slug ? b.n - a.n : (a.born || 9999) - (b.born || 9999)) || a.name.localeCompare(b.name);
  const mFilter = ms => { const q = mFold(HF.q); return ms.filter(m => (!q || mFold(m.name).includes(q)) && (!HF.role || (m.roles || []).includes(HF.role)) && (!HF.built || m.slug)); };
  const mCount = ms => { const n = ms.filter(m => m.slug).length; return `${fmt(ms.length)} · ${fmt(n)} with a canon`; };
  function mWall(ms, key) {
    const open = !key || HF.open.has(key) || ms.length <= GROUP_FIRST + 4, show = open ? ms : ms.slice(0, GROUP_FIRST);
    return `<div class="at-wall at-faces">${show.map(mTile).join("")}</div>${open ? "" : `<button type="button" class="at-btn ghost" data-hall-more="${esc(key)}">Show all ${fmt(ms.length)}</button>`}`;
  }
  function hallCard(h, ms) {
    const faces = [...ms].filter(m => okImg(m.thumb)).sort(mOrder).slice(0, 6);
    return `<article class="at-card at-hall"><span class="faces" aria-hidden="true">${faces.map(m => `<span class="at-face">${esc(initials(m.name))}<img src="${esc(m.thumb)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="this.remove()"></span>`).join("")}</span>
      <h2><a href="#atlas/maestros/${esc(h.id)}">${esc(h.name)}</a></h2><p class="mono small">${mCount(ms)}</p><p class="muted">${esc(h.about)}</p>
      ${h.groups.length > 1 ? `<ul>${h.groups.map(g => [g, ms.filter(m => m.group === g.id).length]).filter(r => r[1]).map(([g, n]) => `<li><a href="#atlas/maestros/${esc(h.id)}/${esc(g.id)}">${esc(g.name)}</a> <span class="mono">${fmt(n)}</span></li>`).join("")}</ul>` : ""}</article>`;
  }
  function hallResults(d, hall) {
    const inHall = h => { const ids = new Set(h.groups.map(g => g.id)); return m => ids.has(m.group); };
    const halls = hall ? [hall] : d.halls, pool = mFilter(hall ? d.maestros.filter(inHall(hall)) : d.maestros);
    const narrowed = !!(HF.q || HF.role || HF.built);
    const say = narrowed ? `<p class="small muted" role="status">${pool.length ? plural(pool.length, "maestro") + " found" : `Nobody ${hall ? "in this hall " : ""}matches. ${hall ? "Try all maestros, or clear the filters." : "Clear the filters to see everyone."}`}</p>` : "";
    if (HF.az) {
      const by = {}; for (const m of [...pool].sort((a, b) => a.name.localeCompare(b.name))) { const l = m.name.normalize("NFD")[0].toUpperCase(); (by[/[A-Z]/.test(l) ? l : "#"] ??= []).push(m); }
      return say + Object.keys(by).sort().map(l => `<section class="at-azrow" aria-label="${l}"><h3>${l}</h3><ul>${by[l].map(m => `<li><a href="${m.slug ? "#atlas/maestro/" + m.slug : m.place ? "#atlas/place/" + m.place : "#atlas/maestros"}"${m.slug ? "" : ' class="planned"'}>${esc(m.name)}</a></li>`).join("")}</ul></section>`).join("");
    }
    if (!hall && !narrowed) {
      const loose = d.maestros.filter(m => !m.group);
      return `<div class="at-halls">${halls.map(h => hallCard(h, d.maestros.filter(inHall(h)))).join("")}</div>${loose.length ? `<section class="at-sec"><h2>Not shelved yet</h2>${mWall(loose.sort(mOrder), "loose")}</section>` : ""}`;
    }
    if (!hall) return say + halls.map(h => [h, pool.filter(inHall(h)).sort(mOrder)]).filter(r => r[1].length).map(([h, ms]) => `<section class="at-sec"><h2><a href="#atlas/maestros/${esc(h.id)}">${esc(h.name)}</a> <span class="mono small muted">${fmt(ms.length)}</span></h2>${mWall(ms, "all:" + h.id)}</section>`).join("");
    return say + hall.groups.map(g => [g, pool.filter(m => m.group === g.id).sort(mOrder)]).filter(r => r[1].length).map(([g, ms]) => `<section class="at-sec" id="g-${esc(g.id)}" tabindex="-1">${hall.groups.length > 1 ? `<h2>${esc(g.name)}</h2>` : ""}<p class="muted small">${esc(g.about ? g.about + ". " : "")}${mCount(ms)}</p>${mWall(ms, g.id)}</section>`).join("");
  }
  async function fillHalls(main) {
    const box = main.querySelector("[data-halls]"); if (!box) return;
    const [hid, gid] = box.dataset.halls.split("/"), h0 = route();
    let d; try { d = await hallsLens(); } catch { box.querySelector(".lede").textContent = "The maestros could not be loaded."; return; }
    if (route() !== h0 || !document.body.contains(box)) return;
    const hall = d.halls.find(h => h.id === hid);
    if (hid && !hall) { location.replace("#atlas/maestros"); return; }
    if (gid) HF.open.add(gid);
    const ids = hall && new Set(hall.groups.map(g => g.id)), mine = hall ? d.maestros.filter(m => ids.has(m.group)) : d.maestros;
    const pressed = v => `aria-pressed="${!!v}"`;
    box.innerHTML = `<section class="at-hero"><div class="at-wrap">${hall ? `<nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/maestros">Maestros</a><span aria-hidden="true">/</span><span aria-current="page">${esc(hall.name)}</span></nav>` : ""}
      <div class="at-titlerow"><div><h1>${esc(hall ? hall.name : "Maestros")}</h1><p class="lede">${esc(hall ? hall.about : "Pick a tradition or a part of the world, or search for a name.")}</p></div>
      <dl class="at-stats"><div><dt>MAESTROS</dt><dd>${fmt(mine.length)}</dd></div><div><dt>WITH A CANON</dt><dd>${fmt(mine.filter(m => m.slug).length)}</dd></div></dl></div></div></section>
      <div class="at-wrap at-body"><div class="at-hallbar">
        <label class="sr" for="at-mq">Find a maestro</label><input id="at-mq" type="search" autocomplete="off" placeholder="${esc(hall ? "Find in " + hall.name : "Find a maestro")}" value="${esc(HF.q)}">
        <div class="at-toggle light" role="group" aria-label="Role">${HALL_ROLES.map(([k, l]) => `<button type="button" data-mrole="${k}" ${pressed(HF.role === k)}>${l}</button>`).join("")}</div>
        <div class="at-toggle light" role="group" aria-label="Show"><button type="button" data-mbuilt ${pressed(HF.built)}>With a canon</button><button type="button" data-maz ${pressed(HF.az)}>A to Z</button></div></div>
      ${hall ? `<nav class="at-hallnav" aria-label="Other halls">${d.halls.map(x => x === hall ? `<span aria-current="page">${esc(x.name)}</span>` : `<a href="#atlas/maestros/${esc(x.id)}">${esc(x.name)}</a>`).join("")}</nav>` : ""}
      ${hall && hall.groups.length > 1 ? `<nav class="at-chips" aria-label="Groups in ${esc(hall.name)}">${hall.groups.map(g => [g, mine.filter(m => m.group === g.id).length]).filter(r => r[1]).map(([g, n]) => `<a href="#atlas/maestros/${esc(hall.id)}/${esc(g.id)}">${esc(g.name)} · ${fmt(n)}</a>`).join("")}</nav>` : ""}
      <div data-hall-out></div>
      <p class="small muted">A dashed ring marks a maestro whose canon is not built yet; the link opens their home city. Portraits from Wikimedia Commons; authors and licences are on the <a href="credits.html#maestros">image credits</a> page.</p></div>`;
    const out = box.querySelector("[data-hall-out]");
    const draw = () => {
      out.innerHTML = hallResults(d, hall);
      out.querySelectorAll("[data-hall-more]").forEach(b => b.onclick = () => { const key = b.dataset.hallMore; HF.open.add(key); const n = b.previousElementSibling.children.length, at = [...out.querySelectorAll(".at-wall")].indexOf(b.previousElementSibling); draw(); out.querySelectorAll(".at-wall")[at]?.children[n]?.focus(); });
    };
    box.querySelector("#at-mq").oninput = ev => { HF.q = ev.target.value; draw(); };
    box.querySelectorAll("[data-mrole]").forEach(b => b.onclick = () => { HF.role = b.dataset.mrole; box.querySelectorAll("[data-mrole]").forEach(x => x.setAttribute("aria-pressed", x === b)); draw(); });
    for (const [sel, k] of [["[data-mbuilt]", "built"], ["[data-maz]", "az"]]) { const b = box.querySelector(sel); b.onclick = () => { HF[k] = !HF[k]; b.setAttribute("aria-pressed", HF[k]); draw(); }; }
    draw(); stagger(box);
    if (gid) { const g = out.querySelector("#g-" + CSS.escape(gid)); if (g) { g.scrollIntoView({ block: "start" }); g.focus({ preventScroll: true }); } }
  }
  async function loadWall(box) {
    const d = box.dataset.dec, regs = Object.entries(A.d.registers).filter(([, r]) => r.films[d]).map(([s]) => s);
    box.innerHTML = `<p class="muted">Loading the films of the ${esc(d)}…</p>`;
    const films = [];
    for (const reg of regs) { try { for (const f of (await shard(`canon/atlas/films/${reg}-${d}.json`)).films || []) if (f.img && okImg(f.img.thumb)) films.push([reg, f]); } catch { /* a missing shard shows nothing */ } }
    films.sort((a, b) => (b[1].n || 0) - (a[1].n || 0) || (a[1].y || 0) - (b[1].y || 0) || String(a[1].t).localeCompare(b[1].t));
    const draw = n => {
      box.innerHTML = films.length ? `<p class="small muted">${fmt(films.length)} films of the ${esc(d)} have a free picture; those with the most songs first.</p>
        <div class="at-wall">${films.slice(0, n).map(([reg, f]) => filmTile(reg, d, f)).join("")}</div>
        ${films.length > n ? `<button type="button" class="at-btn ghost" data-more-wall>Show all ${fmt(films.length)}</button>` : ""}${creditNote()}` : `<p class="muted">No film of the ${esc(d)} has a free picture yet.</p>`;
      const more = box.querySelector("[data-more-wall]"); if (more) more.onclick = () => { draw(films.length); box.querySelectorAll(".at-tile")[n]?.focus(); };
      stagger(box);
    };
    draw(48);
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
    box._groups = groups;
    drawFilms(box);
  }
  function drawFilms(box) {
    const groups = box._groups || [], wall = A.filmView === "wall";
    const pics = groups.reduce((a, [, , fs]) => a + fs.filter(f => f.img && okImg(f.img.thumb)).length, 0);
    const toggle = groups.length ? `<div class="at-toggle light" role="group" aria-label="Show the films as"><button type="button" data-fview="list" aria-pressed="${!wall}">List</button><button type="button" data-fview="wall" aria-pressed="${wall}">Pictures (${fmt(pics)})</button></div>` : "";
    const open = [...box.querySelectorAll("details.at-dec")].map(x => x.open);
    box.innerHTML = toggle + groups.map(([reg, d, films], gi) => `<details class="at-dec"${(open.length ? open[gi] : groups.length < 3) ? " open" : ""}><summary><b>${esc(d)}</b> <span class="muted">${esc(regName(reg))} · ${fmt(films.length)} films</span></summary>
      ${wall ? (() => { const w = films.filter(f => f.img && okImg(f.img.thumb)).sort((a, b) => (a.y || 0) - (b.y || 0) || String(a.t).localeCompare(b.t));
        return w.length ? `<div class="at-wall">${w.map(f => filmTile(reg, d, f)).join("")}</div>${w.length < films.length ? `<p class="small muted">${fmt(films.length - w.length)} more without a free picture: switch to the list.</p>` : ""}` : `<p class="small muted">None of these films has a free picture.</p>`; })() : `<ul class="at-films">${films.sort((a, b) => (a.y || 0) - (b.y || 0) || String(a.t).localeCompare(b.t)).map(f => `<li><a class="t" href="#atlas/film/${esc(reg)}/${esc(d)}/${f.id}">${esc(f.t)}</a><span class="mono muted">${f.y || ""}${f.n ? " · " + plural(f.n, "song") : ""}</span>
        ${f.watch ? `<button type="button" class="at-badge" data-dock="${esc(JSON.stringify({ t: f.t + (f.y ? ` (${f.y})` : ""), e: f.watch.embed, h: `#atlas/film/${reg}/${d}/${f.id}` }))}" title="${esc(f.watch.clip ? "A clip or trailer" : watchSource(f.watch, true))}">${f.watch.clip ? "▶ Clip" : "▶ Watch"}</button>` : ""}${f.q ? `<a class="muted small" href="https://www.wikidata.org/wiki/${esc(f.q)}">Wikidata</a>` : ""}</li>`).join("")}</ul>`}</details>`).join("") + (wall && pics ? creditNote() : "") || `<p class="muted">No films found.</p>`;
    box.querySelectorAll("[data-fview]").forEach(b => b.onclick = () => { A.filmView = b.dataset.fview; lsSet("atlasFilmView", A.filmView); drawFilms(box); box.querySelector(`[data-fview="${A.filmView}"]`)?.focus(); });    stagger(box);
  }

  // ---------------------------------------------------------------- film page (#atlas/film/<register>/<decade>/<id>)
  async function songsOf(file, id) {
    A.songIdx ??= {};
    if (!A.songIdx[file]) A.songIdx[file] = shard(file).then(d => { const by = new Map(); for (const x of d.songs || []) { if (!by.has(x.f)) by.set(x.f, []); by.get(x.f).push(x); } return by; });
    return (await A.songIdx[file]).get(id) || [];
  }
  const names = xs => (xs || []).filter(Boolean).map(n => n === "Others" ? "others" : n).map(esc).join(", ");
  const same = (a, b) => a && b && a.length === b.length && a.every((x, i) => x === b[i]);
  const ytSearch = q => `https://www.youtube.com/results?search_query=${encodeURIComponent(q)}`;
  async function filmPage(reg, d, id) {
    let sh = await shard(`canon/atlas/films/${reg}-${d}.json`).catch(() => ({ films: [] }));
    let f = (sh.films || []).find(x => x.id === id);
    if (!f && /^\d{4}s$/.test(d)) for (const alt of [DEC(d) - 10 + "s", DEC(d) + 10 + "s"]) {
      const s2 = await shard(`canon/atlas/films/${reg}-${alt}.json`).catch(() => null);
      const g = s2 && (s2.films || []).find(x => x.id === id);
      if (g) { sh = s2; f = g; d = alt; break; }
    }
    const ab = await shard(`canon/atlas/films/${reg}-${d}-about.json`).catch(() => ({ films: [] }));
    if (!f) return `<div class="at-wrap at-body"><h1 class="at-h1">Film not found</h1><p class="muted">The register has no film ${esc(id)} in the ${esc(d)}.</p></div>`;
    const a = (ab.films || []).find(x => x.id === id) || {};
    const file = a.sf && (ab.song_files || {})[a.sf];
    let songs = [];
    if (file) try { songs = await songsOf(file, id); } catch { songs = []; }
    A.film = { reg, d, f, a, songs };
    const ind = Object.values(L().industries).find(x => x.register === reg);
    const nNew = f.n || 0, nAll = songs.filter(x => x.on !== "soundtrack").length, reused = songs.filter(x => x.u).length;
    const tagChips = [...(f.p || []).map(k => ["#atlas/place/" + k, placeName(k)]), ...(f.g || []).map(k => ["#atlas/genre/" + k, genreName(k)]),
      ...(f.w || []).map(k => ["#atlas/wave/" + k, (L().waves[k] || {}).name || k])];
    const dl = [["Director", a.d], ["Music", a.m], ["Lyrics", a.l], ["Writer", a.wr], ["Cast", a.c], ["Banner", a.b], ["Remade as", a.r]]
      .filter(([, v]) => v && v.length).map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${names(v)}</dd></div>`).join("");
    const img = f.img && /^https:\/\/upload\.wikimedia\.org\//.test(f.img.thumb) ? f.img : null;
    const watch = f.watch && /^https:\/\/(commons\.wikimedia\.org|archive\.org|www\.youtube-nocookie\.com\/embed)\//.test(f.watch.embed || "") ? f.watch : null;
    const near = (sh.films || []).filter(x => x.id !== id && x.y === f.y && (x.p || []).some(k => (f.p || []).includes(k))).sort((x, y) => (y.n || 0) - (x.n || 0));
    const src = [];
    if (f.q) src.push(`<a href="https://www.wikidata.org/wiki/${esc(f.q)}">Wikidata</a>`);
    if (a.wp) src.push(`<a href="https://en.wikipedia.org/wiki/${encodeURIComponent(a.wp.replace(/ /g, "_"))}">Wikipedia</a>`);
    if (a.hf) src.push(`<a href="https://hamraaz.org/filmssite/public/film.php?id=${encodeURIComponent(a.hf)}">HFGK film ${esc(a.hf)}</a>`);
    const reg_t = songs.length ? (songs[0].src === "hfgk_online" ? "HFGK" : "Wikipedia") : "";
    const row = x => {
      const tid = typeof tagDocId === "function" ? tagDocId(reg, x.id) : null, on = tid && TAGS.map.has(tid);
      const notes = [x.k && x.k !== "solo" ? x.k + (x.ch && x.k !== "chorus" ? " + chorus" : "") : x.ch ? "with chorus" : "", ...(x.r || []).map(r => "raga " + r), x.v || "", x.on === "soundtrack" ? "on the soundtrack album" : ""].filter(Boolean);
      const reuse = x.u ? `<div class="small"><b>${x.u.kind === "reused" ? "Reused" : "Recreated"}</b>${x.u.title ? ` from ${esc(x.u.title)}${x.u.year ? ` (${x.u.year})` : ""}` : ""}: not a new song</div>` : "";
      return `<tr class="${x.u ? "at-reused" : ""}"><td class="mono muted">${x.n || ""}</td>
        <th scope="row">${esc(x.t)}${notes.length ? `<div class="small muted">${esc(notes.join(" · "))}</div>` : ""}${reuse}</th>
        <td>${x.s && x.s.length ? names(x.s) : `<span class="muted">not listed</span>`}</td>
        <td>${x.l && x.l.length && !same(x.l, a.l) ? names(x.l) : `<span class="muted">${a.l ? "as the film" : ""}</span>`}${x.m && x.m.length && !same(x.m, a.m) ? `<div class="small">music ${names(x.m)}</div>` : ""}</td>
        <td>${names(x.sc)}</td>
        <td><div class="at-acts">${x.id != null && tid ? `<button type="button" class="at-gem${on ? " on" : ""}" data-gem="${x.id}" aria-pressed="${!!on}" title="Tag this song as a gem">${on ? "★" : "☆"}</button>` : ""}<a href="${esc(ytSearch(`${x.t} ${f.t} ${f.y || ""}`))}" target="_blank" rel="noopener noreferrer" title="A YouTube search, not a known video">Search</a></div></td></tr>`;
    };
    return `<section class="at-hero"><div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb">${/^\d{4}s$/.test(d) ? `<a href="#atlas/decade/${esc(d)}">${esc(d)}</a>` : `<span>Undated</span>`}<span aria-hidden="true">/</span><span>${esc(regName(reg))}</span></nav>
      <div class="at-filmhead">${img ? `<figure class="at-poster"><img style="view-transition-name:film-pic" src="${esc(img.thumb)}" alt="${esc(({ poster: "Poster of ", frame: "A frame from " })[img.role] ? ({ poster: "Poster of ", frame: "A frame from " })[img.role] + f.t : "Still from " + f.t)}" referrerpolicy="no-referrer"><figcaption><a href="${esc(img.page)}">${esc(img.credit)}</a></figcaption></figure>` : ""}
        <div class="at-filminfo"><span class="k mono">${esc((ind ? ind.name : regName(reg)).toUpperCase())}${f.y ? " · " + f.y : ""}${nNew ? " · " + plural(nNew, "song").toUpperCase() : ""}</span>
          <h1>${esc(f.t)}</h1>${a.h || (a.a && a.a.length) ? `<p class="lede">${[a.h ? esc(a.h) : "", a.a && a.a.length ? "also " + names(a.a) : ""].filter(Boolean).join(" · ")}</p>` : ""}
          ${chips(tagChips)}
          ${dl ? `<dl class="at-credits">${dl}</dl>` : ""}</div></div></div></section>
    <div class="at-wrap at-body">
      ${watch ? `<section class="at-sec at-watch" aria-labelledby="w-h"><h2 id="w-h">${watch.clip ? "Watch a clip" : "Watch the film"}</h2><div class="at-player" id="at-player"><button type="button" class="at-btn" data-play="${esc(watch.embed)}">▶ Play on the page</button></div>
        <p><button type="button" class="at-btn ghost" data-queue="${esc(JSON.stringify({ t: f.t + (f.y ? ` (${f.y})` : ""), e: watch.embed, h: location.hash }))}">＋ Add to the queue</button></p>
        <p class="small muted at-source">${watchSource(watch)}</p></section>` : ""}
      ${section("Songs", songs.length ? `<p class="small muted">${plural(nAll, "song")} from ${reg_t}${reused ? `, ${reused} reused from earlier films and not counted as new` : ""}. Tag any song as a gem with ☆.</p>
        <div class="at-tablebox" tabindex="0" role="region" aria-label="Table (scrolls sideways on narrow screens)"><table class="at-table at-songs"><thead><tr><th scope="col">#</th><th scope="col">Song</th><th scope="col">Singers</th><th scope="col">Lyrics</th><th scope="col">On screen</th><th scope="col"><span class="sr">Actions</span></th></tr></thead>
        <tbody>${songs.map(row).join("")}</tbody></table></div>` : `<p class="muted">${nNew ? `${plural(nNew, "song")}, not listed one by one yet.` : "No song list yet."}</p>`, "s-h")}
      <div class="at-split">
        ${near.length ? section(`Also from ${f.y}, ${placeName((f.p || [])[0])}`, `<ul class="at-films">${near.slice(0, 12).map(x => `<li><a class="t" href="#atlas/film/${esc(reg)}/${esc(d)}/${x.id}">${esc(x.t)}</a><span class="mono muted">${x.n ? plural(x.n, "song") : ""}</span></li>`).join("")}</ul>${near.length > 12 ? `<p class="small muted">and ${near.length - 12} more</p>` : ""}`, "n-h") : ""}
        ${section("Sources", `<p>${src.join(" · ") || "The register"}</p><p class="small muted">Song titles as the source lists them. Lyrics are never shown.</p>`, "src-h")}
      </div>
    </div>`;
  }
  function wireFilm(main) {
    main.querySelectorAll("[data-play]").forEach(b => b.onclick = () => {
      const box = document.getElementById("at-player");
      box.classList.add("on");
      box.innerHTML = `<iframe src="${esc(b.dataset.play)}" title="The film" allow="fullscreen; autoplay" allowfullscreen loading="lazy"></iframe>`;
    });
    main.querySelectorAll("[data-gem]").forEach(b => b.onclick = () => {
      const F = A.film; if (!F) return;
      const x = F.songs.find(y => String(y.id) === b.dataset.gem); if (!x) return;
      const id = tagDocId(F.reg, x.id), on = !TAGS.map.has(id);
      writeTag(id, on ? { maestro: F.reg, unit: x.id, title: x.t, year: F.f.y || null, container: F.f.t, film: F.f.id, singers: (x.s || []).slice(0, 12), tagged_at: new Date().toISOString() } : null);
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); b.textContent = on ? "★" : "☆";
    });
  }

  // ---------------------------------------------------------------- maestro page (#atlas/maestro/<slug>)
  // Teachers and pupils (atlas.json `lineages`, from maestros/atlas/lexicon/lineages.tsv): each link with the page
  // that states it; a name with a canon of its own links to its page.
  function lineageHtml(name) {
    const rows = A.d.lineages || [];
    const bySlug = {}; for (const [k, c] of Object.entries(A.d.canons || {})) bySlug[c.name] = k;
    const who = n => bySlug[n] ? `<a href="#atlas/maestro/${esc(bySlug[n])}">${esc(n)}</a>` : esc(n);
    const host = u => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return ""; } };
    const item = (other, r) => `<li><b>${who(other)}</b>${r.relation === "parent" ? ` <span class="muted small">(${r.teacher === name ? "child" : "parent"})</span>` : ""}${r.school ? ` <span class="muted small">${esc(r.school.replace(/-/g, " ").replace(/\b\w/g, ch => ch.toUpperCase()))}</span>` : ""} <a class="small" href="${esc(r.source)}" target="_blank" rel="noopener noreferrer">${esc(host(r.source))}</a></li>`;
    const up = rows.filter(r => r.pupil === name), down = rows.filter(r => r.teacher === name);
    if (!up.length && !down.length) return "";
    const list = (title, rs, side) => rs.length ? `<div><h3 class="small mono">${title}</h3><ul class="pp-list">${rs.map(r => item(r[side], r)).join("")}</ul></div>` : "";
    return `<div class="at-split">${list("LEARNED FROM", up, "teacher")}${list("TAUGHT", down, "pupil")}</div><p class="muted small">Each link names the page that states it. A parent link means the source names the family tie but not yet the teaching.</p>`;
  }

  function maestroPage(slug) {
    const c = A.d.canons[slug];
    const pick = kind => Object.entries(A.d.entries[kind]).map(([k, e]) => [k, sum((e.songs || {})[slug])]).filter(r => r[1]);
    const P = L().places;
    // a song is tagged with its most exact place: roll each up to its city (or the place itself)
    const city = {}; for (const [k, n] of pick("place")) { const ch = chain(P, k), top = ch.find(x => P[x].kind === "city") || k; city[top] = (city[top] || 0) + n; }
    const genres = pick("genre").sort((a, b) => b[1] - a[1]);
    const waves = pick("wave").sort((a, b) => (L().waves[a[0]].start || 0) - (L().waves[b[0]].start || 0));
    const byDec = c.songs || {};
    const lenses = [["overview", "Overview", "Career, signature songs, gems and milestones"], ["browse", "Songs", "Every song, searchable"], ["ragas", "Ragas", "The day strip of ragas"],
      ["gems", "Gems & hits", "What became popular, and the rare gems"], ["map", "Map", "Popularity against gemness"], ["insights", "Collaborators", "Who they worked with most"],
      ["words", "Words", "Lyric words that rose and faded (counts only)"], ["coverage", "Coverage", "How complete the canon is"]];
    const obs = (A.d.observations || []).filter(o => String(o.view || "").startsWith("#" + slug + "/") || (o.evidence && (o.evidence.canon === slug || (o.evidence.canons || []).includes?.(slug))));
    const total = sum(byDec);
    return `${sceneHead("maestro", slug)}<div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/maestros">Maestros</a><span aria-hidden="true">/</span>${c.hall ? `<a href="#atlas/maestros/${esc(c.hall.id)}">${esc(c.hall.name)}</a><span aria-hidden="true">/</span>` : ""}<span aria-current="page">${esc(c.name)}</span></nav>
      <div class="at-titlerow"><div class="at-mhead">${disc(c.name, slug, c.portrait)}<div><h1>${esc(c.name)}</h1><p class="lede">${esc([c.industry ? ((L().industries[c.industry] || {}).name || "") : "", c.home && c.home.place ? placeName(c.home.place) : "", ...((c.home && c.home.genres) || []).map(genreName)].filter(Boolean).join(" · "))}</p></div></div>
      <dl class="at-stats"><div><dt>SONGS PLACED</dt><dd>${fmt(total)}</dd></div>${c.film ? `<div><dt>FILM SONGS</dt><dd>${fmt(c.film)}</dd></div>${c.coverage ? `<div><dt>IN A FILM TO WATCH</dt><dd>${fmt(c.coverage.in_watchable_film || 0)}</dd></div>` : ""}` : `<div><dt>DATED</dt><dd>${fmt(total - (byDec.undated || 0))}</dd></div><div><dt>IN MUSIC WAVES</dt><dd>${fmt(waves.filter(([k]) => isMusic(k)).reduce((t, r) => t + r[1], 0))}</dd></div>`}</dl></div></div>${sceneTail()}
    <div class="at-wrap at-body">
      ${section("Lenses", `<div class="at-grid4">${lenses.map(([v, n, t]) => `<a class="at-card" href="#${esc(slug)}/${v}"><span class="k mono">${esc(n)}</span><p class="small">${esc(t)}</p></a>`).join("")}</div>`, "l-h")}
      <div class="at-split">
        ${section("Songs, by decade", decadeChart({ [slug]: byDec }, c.name + " songs"), "d-h")}
        ${section("Where the songs come from", bars(Object.entries(city).sort((a, b) => b[1] - a[1]).slice(0, 10).map(([k, n]) => [placeName(k), n, k]), { href: k => "#atlas/place/" + k }), "p-h")}
      </div>
      <div class="at-split">
        ${section("Genres", bars(genres.slice(0, 12).map(([k, n]) => [genreName(k), n, k]), { href: k => "#atlas/genre/" + k }), "g-h")}
        ${section("Waves", waves.length ? chips(waves.map(([k, n]) => ["#atlas/wave/" + k, `${L().waves[k].name} · ${fmt(n)}`])) : `<p class="muted">Album and other non-film songs have no wave.</p>`, "w-h")}
      </div>
      ${section("Teachers and pupils", lineageHtml(c.name), "tp-h")}
      ${section("In the people network", `<div data-people-slug="${esc(slug)}"><p class="muted small">Loading…</p></div>`, "pp-h")}
      ${section("Noticed", obsCards(obs), "o-h")}
    </div>`;
  }

  // ---------------------------------------------------------------- lenses (#atlas/lens/<id>)
  const ORIGIN_HUE = { western: 255, latin: 22, mideast: 165, asian: 330, pakistani: 42, folk: 90, classical: 300 };
  const decOf = y => y ? Math.floor(y / 10) * 10 + "s" : "undated";
  async function borrowedPage() {
    const L2 = await shard("canon/atlas/lenses/copied-tunes.json");
    const T = (L2.tunes || []).slice().sort((a, b) => (a.year || 0) - (b.year || 0));
    const O = L2.origins || {}, off = A.btOff || (A.btOff = new Set());
    const shown = T.filter(t => !off.has(t.origin));
    // years: 1780-1930 squeezed into the first 15% of the width
    const W2 = 1000, H2 = 260, X = y => y < 1930 ? 20 + (Math.max(y, 1780) - 1780) / 150 * 140 : 160 + (y - 1930) / 80 * (W2 - 180);
    const arcs = shown.map((t, i) => {
      const x1 = X(t.source_year || t.year), x2 = X(t.year), top = 40, bot = H2 - 40;
      const cls = t.source_year ? "" : " nodate";
      return `<path class="at-arc${cls}${A.bt === T.indexOf(t) ? " sel" : ""}" data-tune="${T.indexOf(t)}" d="M${x1.toFixed(1)} ${top} C${x1.toFixed(1)} ${(top + bot) / 2} ${x2.toFixed(1)} ${(top + bot) / 2} ${x2.toFixed(1)} ${bot}" style="--h:${ORIGIN_HUE[t.origin] ?? 0}" tabindex="0" role="button" aria-label="${esc(`${t.song} (${t.year}) from ${t.source_song} (${t.source_year || "year unknown"})`)}"><title>${esc(`${t.song}, ${t.year} ← ${t.source_song}, ${t.source_artist || ""} ${t.source_year || ""}`)}</title></path>`;
    }).join("");
    const ticks = [1800, 1900, 1940, 1960, 1980, 2000].map(y => `<text x="${X(y)}" y="${H2 - 8}" class="at-tick">${y}</text><line x1="${X(y)}" x2="${X(y)}" y1="36" y2="${H2 - 36}" class="at-grid"/>`).join("");
    const t = T[A.bt ?? T.findIndex(x => x.song === "Mehbooba Mehbooba")] || T[0];
    const filmHref = x => x.register_film ? `#atlas/film/hindi-films/${decOf(x.year)}/${x.register_film}` : "";
    const host = u => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } };
    const panel = t ? `<div class="at-card at-tune"><span class="k mono">REPORTED · ${esc((O[t.origin] || t.origin || "").toUpperCase())}</span>
      <h3>${filmHref(t) ? `<a href="${filmHref(t)}">${esc(t.song)}</a>` : esc(t.song)}</h3>
      <p class="small muted">${esc(t.film)}, ${t.year} · music ${esc(t.composer)}</p>
      <p>from <b>${esc(t.source_song)}</b>${t.source_artist ? ` by ${esc(t.source_artist)}` : ""}${t.source_year ? `, ${t.source_year}` : ""}${t.source_year ? ` <span class="muted">(${t.year - t.source_year} years earlier)</span>` : ""}</p>
      <p class="small"><b>Reported by</b> ${(t.cited_by || []).filter(u => /^https:\/\//.test(u)).map(u => `<a href="${esc(u)}" target="_blank" rel="noopener noreferrer">${esc(host(u))}</a>`).join(" · ")}</p>
      <p class="small muted">A report is not proof.</p></div>` : "";
    const comps = Object.entries(L2.composers || {}).map(([c, by]) => [c, by, sum(by)]).sort((a, b) => b[2] - a[2]);
    const topN = Math.max(1, ...comps.map(c => c[2]));
    const legend = Object.entries(O).map(([k, n]) => `<button type="button" class="at-orig" data-orig="${k}" aria-pressed="${!off.has(k)}" style="--h:${ORIGIN_HUE[k] ?? 0}"><i></i>${esc(n)} <span class="muted">${T.filter(x => x.origin === k).length}</span></button>`).join("");
    return `<section class="at-hero"><div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><span>Lenses</span></nav>
      <div class="at-titlerow"><div><span class="k mono">LENS · HINDI FILM</span><h1>Borrowed tunes</h1><p class="lede">${T.length} Hindi film songs reported as taken from an earlier tune. Each arc runs from the source song, on top, to the Hindi song below. Only reported cases are shown, each with the pages that report it.</p></div></div></div></section>
    <div class="at-wrap at-body">
      <section class="at-sec" aria-labelledby="bt-h"><h2 id="bt-h">From where, to when</h2>
        <div class="at-legendrow">${legend}</div>
        <div class="at-btgrid"><div class="at-arcbox"><svg viewBox="0 0 ${W2} ${H2}" role="group" aria-label="Arcs from source songs to Hindi songs">
          <text x="4" y="26" class="at-lane">SOURCE SONG</text><text x="4" y="${H2 - 22}" class="at-lane">HINDI SONG</text>${ticks}${arcs}</svg>
          <p class="small muted">Years before 1930 are squeezed to the left. ${T.filter(x => !x.source_year).length} sources have no known year and start at the Hindi song's year.</p></div>
        ${panel}</div></section>
      ${section("Composer lens", `<p class="small muted">Where each composer's reported borrowings came from.</p><ul class="at-stack">${comps.map(([c, by, n]) => `<li><span class="l">${esc(c)}</span><span class="b">${Object.entries(by).map(([o, k]) => `<i style="width:${(100 * k / topN).toFixed(1)}%;--h:${ORIGIN_HUE[o] ?? 0}" title="${esc(`${O[o] || o}: ${k}`)}"></i>`).join("")}</span><span class="n mono">${n}</span></li>`).join("")}</ul>`, "c-h")}
      ${section("Every reported song", `<div class="at-tablebox" tabindex="0" role="region" aria-label="Table (scrolls sideways on narrow screens)"><table class="at-table at-songs"><thead><tr><th scope="col">Year</th><th scope="col">Song</th><th scope="col">Composer</th><th scope="col">Earlier song</th><th scope="col">Origin</th></tr></thead><tbody>
        ${T.map((x, i) => `<tr><td class="mono">${x.year}</td><th scope="row"><button type="button" class="linklike" data-tune="${i}">${esc(x.song)}</button><div class="small muted">${filmHref(x) ? `<a href="${filmHref(x)}">${esc(x.film)}</a>` : esc(x.film)}</div></th><td>${esc(x.composer)}</td><td>${esc(x.source_song)}<div class="small muted">${esc([x.source_artist, x.source_year].filter(Boolean).join(", "))}</div></td><td>${esc(O[x.origin] || x.origin || "")}</td></tr>`).join("")}</tbody></table></div>`, "all-h")}
      <p class="small muted">${esc(L2.about || "")}</p>
    </div>`;
  }
  function wireBorrowed(main) {
    main.querySelectorAll("[data-tune]").forEach(el => {
      const go = () => { A.bt = +el.dataset.tune; render(); document.querySelector(".at-tune")?.scrollIntoView({ block: "nearest" }); };
      el.addEventListener("click", go);
      el.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
    main.querySelectorAll("[data-orig]").forEach(b => b.onclick = () => { const k = b.dataset.orig; A.btOff.has(k) ? A.btOff.delete(k) : A.btOff.add(k); render(); });
  }

  function lensHero(kind, title, lede) {
    return `<section class="at-hero"><div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><span>Lenses</span></nav>
      <div class="at-titlerow"><div><span class="k mono">${esc(kind)}</span><h1>${esc(title)}</h1><p class="lede">${esc(lede)}</p></div></div></div></section>`;
  }
  // rows: [label, {decade: n}, href?] -> a heat table by decade
  function heat(rows, head) {
    const ds = new Set(); for (const [, by] of rows) for (const d of Object.keys(by)) if (/^\d{4}s$/.test(d)) ds.add(d);
    const list = [...ds].sort(), cols = list.length ? decs(DEC(list[0]), DEC(list[list.length - 1])) : [];
    const shade = n => n >= 100 ? 5 : n >= 40 ? 4 : n >= 15 ? 3 : n >= 5 ? 2 : n > 0 ? 1 : 0;
    return `<div class="at-tablebox" tabindex="0" role="region" aria-label="Table (scrolls sideways on narrow screens)"><table class="at-table"><thead><tr><th scope="col">${esc(head)}</th>${cols.map(d => `<th scope="col" class="mono">${d}</th>`).join("")}<th scope="col">All</th></tr></thead><tbody>
      ${rows.map(([label, by, href, pre]) => `<tr><th scope="row">${pre || ""}${href ? `<a href="${href}">${esc(label)}</a>` : esc(label)}</th>${cols.map(d => `<td class="mono h${shade(by[d] || 0)}">${by[d] ? fmt(by[d]) : ""}</td>`).join("")}<td class="mono"><b>${fmt(sum(by))}</b></td></tr>`).join("")}</tbody></table></div>`;
  }
  const regTabs = (regs, cur, attr) => regs.length > 1 ? `<div class="at-toggle light" role="group" aria-label="Register">${regs.map(r => `<button type="button" data-${attr}="${esc(r)}" aria-pressed="${r === cur}">${esc(regName(r))}s</button>`).join("")}</div>` : "";
  function filmsLensPage(key, kind, title, lede, rowOf, head) {
    return async () => {
      const F = await shard("canon/atlas/lenses/films.json");
      const regs = Object.keys(F.registers).filter(r => (F.registers[r][key] || []).length);
      A.lensReg = regs.includes(A.lensReg) ? A.lensReg : regs[0];
      const rows = (F.registers[A.lensReg] || {})[key] || [];
      return lensHero(kind, title, lede) + `<div class="at-wrap at-body">${regTabs(regs, A.lensReg, "lreg")}
        ${section(regName(A.lensReg) + "s", rows.length ? heat(rows.map(r => rowOf(r, F)), head) : `<p class="muted">Nothing to show.</p>`, "t-h")}
        <p class="small muted">Counted from the register's own credits; a film counts once per row.${key === "teams" ? ` Faces are Wikimedia Commons portraits matched by exact name, credited on the <a href="credits.html#people">image credits</a> page; a name with no free portrait keeps its initials.` : ""}</p></div>`;
    };
  }
  function face(F, name) {
    const x = (F.faces || {})[name];
    return x && okImg(x.thumb) ? `<span class="at-face"><img src="${esc(x.thumb)}" alt="" title="${esc(name + ". " + x.credit)}" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()"></span>`
      : `<span class="at-face">${esc(initials(name))}</span>`;
  }
  const wireLensReg = main => main.querySelectorAll("[data-lreg]").forEach(b => b.onclick = () => { A.lensReg = b.dataset.lreg; render(); });
  async function ragasPage() {
    const R = (await shard("canon/atlas/lenses/ragas.json")).ragas || {};
    const rows = Object.entries(R).map(([raga, byC]) => { const by = {}; for (const ds of Object.values(byC)) for (const [d, n] of Object.entries(ds)) by[d] = (by[d] || 0) + n;
      const lead = Object.entries(byC).map(([c, ds]) => [c, sum(ds)]).sort((a, b) => b[1] - a[1])[0]; return [raga, by, lead]; })
      .sort((a, b) => sum(b[1]) - sum(a[1])).slice(0, 40);
    RG.lens = await ragaLens();
    return `${sceneHead("raga", "")}<div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><span>Lenses</span></nav>
      <div class="at-titlerow"><div><span class="k mono">LENS · HINDI FILM</span><h1>Ragas by the hour</h1><p class="lede">The ragas the canons' film songs were set in, across the hours of the day they belong to. Pick a raga for its page.</p></div></div></div>${sceneTail()}`
      + `<div class="at-wrap at-body">${section("The 40 most sung ragas, by decade", heat(rows.map(([r, by]) => [r, by, ragaHref(r)]), "Raga"), "r-h")}
      ${section("Who sang each most", `<ul class="at-films">${rows.map(([r, , lead]) => `<li><a class="t" href="${ragaHref(r)}">${esc(r)}</a><a class="small" href="#${esc(lead[0])}/ragas">${esc(canonName(lead[0]))}</a><span class="mono muted">${fmt(lead[1])}</span></li>`).join("")}</ul>`, "w-h")}</div>`;
  }
  async function languagesPage() {
    const F = await shard("canon/atlas/lenses/films.json");
    const regs = Object.keys(F.registers).filter(r => (F.registers[r].languages || []).length);
    const films = regs.map(r => section(regName(r) + "s by language", heat(F.registers[r].languages.map(x => [x.language, x.films]), "Language"), "lf-" + r)).join("");
    // canon songs by their language genres (a genre whose name says the language)
    const G = L().genres, langG = Object.keys(G).filter(k => /urdu|punjabi|malayalam|regional|bengali|marathi|tamil|telugu/i.test(k + " " + G[k].name));
    const canonRows = langG.map(k => [genreName(k), Object.values((A.d.entries.genre[k] || {}).songs || {}).reduce((o, by) => { for (const [d, n] of Object.entries(by)) o[d] = (o[d] || 0) + n; return o; }, {}), "#atlas/genre/" + k]).filter(r => sum(r[1]));
    return lensHero("LENS · SONGS AND FILMS", "Languages", "The languages of the films in each register, and the canon songs that are not in the register's main language.")
      + `<div class="at-wrap at-body">${films}${canonRows.length ? section("Canon songs in other languages", heat(canonRows, "Genre"), "lc-h") : ""}
      <p class="small muted">The American register has no language field, so it is not shown.</p></div>`;
  }
  // ---------------------------------------------------------------- people lens (#atlas/lens/people[/<maestro or name>])
  // The register's people network (maestro.network): degrees from any person drawn as grooves on a record (a canon
  // maestro by slug, anyone else by name in the hash), a chain finder over the whole graph (loaded on this page
  // only), most partners, the register's centre and bridges.
  const PP = { reg: null, graph: null, adj: null, byName: null, from: null, to: null, tab: "singers_by_composers" };
  const PROLE = { s: "singer", c: "music director", l: "lyricist", singer: "singer", composer: "music director", lyricist: "lyricist" };
  async function peopleLens() { const P = await shard("canon/atlas/lenses/people.json"); const slug = Object.keys(P.registers)[0]; return [slug, P.registers[slug]]; }
  async function peopleGraph(R) {
    if (PP.graph) return PP.graph;
    const G = await shard(R.graph);
    PP.adj = G.people.map(() => []);
    for (const [a, b, n, , s] of G.edges) { PP.adj[a].push([b, n, s]); PP.adj[b].push([a, n, s]); }
    PP.byName = new Map(); G.people.forEach((p, i) => { const k = p[0].toLowerCase(); if (!PP.byName.has(k)) PP.byName.set(k, i); });
    return (PP.graph = G);
  }
  function pBfs(src) {
    const n = PP.graph.people.length, d = new Int16Array(n).fill(-1), par = new Int32Array(n).fill(-1), q = [src]; d[src] = 0;
    for (let h = 0; h < q.length; h++) { const v = q[h]; for (const [w] of PP.adj[v]) if (d[w] < 0) { d[w] = d[v] + 1; par[w] = v; q.push(w); } }
    return { d, par };
  }
  const pYears = p => p[3] ? (p[3] === p[4] ? p[3] : `${p[3]}–${p[4]}`) : "undated";
  const pChain = path => path.map(s => `${esc(s.to)} <span class="muted">(${esc(s.example.film || "")}${s.example.year ? " " + s.example.year : ""})</span>`).join(" → ");
  // the chain from the BFS root to j, as the same steps the build writes ({to, example})
  function pPath(par, j) {
    const G = PP.graph, seq = [j]; while (par[seq[seq.length - 1]] >= 0) seq.push(par[seq[seq.length - 1]]); seq.reverse();
    return seq.slice(1).map((b, i) => { const a = seq[i], e = PP.adj[a].find(x => x[0] === b), s = G.songs[e[2]]; return { to: G.people[b][0], example: { title: s[0], film: s[1], year: s[2] } }; });
  }
  const pFirst = name => name;
  // the person a hash names: a canon maestro's slug, else a person's name
  function pCentre(R, sub) {
    if (sub && R.canons[sub]) return { name: R.canons[sub].graph_name || R.canons[sub].name, slug: sub };
    if (sub) return { name: sub, slug: Object.keys(R.canons).find(k => (R.canons[k].graph_name || "").toLowerCase() === sub.toLowerCase()) || null };
    return { name: R.degrees.centre, slug: Object.keys(R.canons).find(k => R.canons[k].degree === 0) || null };
  }
  const pHref = (R, name) => { const slug = Object.keys(R.canons).find(k => (R.canons[k].graph_name || "") === name); return "#atlas/lens/people/" + (slug || encodeURIComponent(name)); };
  // rings: [[degree, count, [names]]], drawn as grooves on a record with the centre on its label
  function peopleRecord(name, songs, rings, unreach) {
    const R0 = 92, R1 = 304, total = rings.reduce((a, r) => a + r[1], 0) || 1, wsum = rings.reduce((a, r) => a + Math.sqrt(r[1]), 0) || 1;
    let r = R0, svg = `<defs><radialGradient id="pp-sheen" cx="38%" cy="30%" r="75%"><stop offset="0" stop-color="#3a3366"/><stop offset="1" stop-color="#0b0918"/></radialGradient></defs><circle cx="320" cy="320" r="316" fill="url(#pp-sheen)"/>`;
    rings.forEach(([k, n], ix) => {
      const w = Math.max(10, (R1 - R0) * Math.sqrt(n) / wsum), mid = r + w / 2;
      svg += `<circle cx="320" cy="320" r="${mid.toFixed(1)}" fill="none" stroke="${k <= 3 ? "#e2b75a" : "#a99cff"}" stroke-opacity="${(0.18 + 0.5 * Math.sqrt(n / total)).toFixed(2)}" stroke-width="${(w - 2).toFixed(1)}"/>`;
      for (let t = r + 3; t < r + w - 2; t += 4) svg += `<circle cx="320" cy="320" r="${t.toFixed(1)}" fill="none" stroke="#000" stroke-opacity=".35" stroke-width=".6"/>`;
      const a = -Math.PI / 2 + ix * 0.62 + 0.3, x = 320 + Math.cos(a) * mid, y = 320 + Math.sin(a) * mid;
      svg += `<g><rect x="${(x - 40).toFixed(1)}" y="${(y - 12).toFixed(1)}" width="80" height="24" rx="12" fill="#1b1730" stroke="#e2b75a"/><text x="${x.toFixed(1)}" y="${(y + 5).toFixed(1)}" text-anchor="middle" font-size="14" fill="#f3f0ff">${k}: ${fmt(n)}</text></g>`;
      r += w;
    });
    const cut = name.length > 14 ? (name.lastIndexOf(" ", 14) > 0 ? name.lastIndexOf(" ", 14) : 14) : -1, parts = cut > 0 ? [name.slice(0, cut), name.slice(cut).trim()] : [name];
    svg += `<circle cx="320" cy="320" r="${R0 - 4}" fill="#e2b75a"/><circle cx="320" cy="320" r="${R0 - 12}" fill="none" stroke="#1b1206" stroke-opacity=".35"/><circle cx="320" cy="320" r="5" fill="#1b1730"/>`;
    parts.forEach((t, i) => svg += `<text x="320" y="${(298 + (i - (parts.length - 1) / 2) * 24).toFixed(1)}" text-anchor="middle" font-size="22" font-weight="800" fill="#1b1206" style="font-family:var(--f-display)">${esc(t)}</text>`);
    svg += `<text x="320" y="352" text-anchor="middle" font-size="13" fill="#1b1206">degree 0 · ${fmt(songs)} songs</text>`;
    const mean = rings.reduce((a, [k, n]) => a + k * n, 0) / total;
    return { svg, mean, text: `From the label outwards, the people 1, 2, 3 … links from ${name}: mean degree ${mean.toFixed(2)}. ${fmt(unreach)} people sit in small islands with no chain to them. `
      + rings.slice(0, 3).map(([k, , ns]) => ns && ns.length ? `Degree ${k}: ${ns.slice(0, 3).join(", ")}.` : "").filter(Boolean).join(" ") };
  }
  const P_TABS = [["singers_by_composers", "Singers by music directors"], ["composers_by_singers", "Music directors by singers"], ["lyricists_by_composers", "Lyricists by music directors"],
    ["composers_by_lyricists", "Music directors by lyricists"], ["singers_by_duet_partners", "Singers by duet partners"]];
  function peopleBars(R) {
    const rows = (R.most_collaborators[PP.tab] || []).slice(0, 15), top = rows.length ? rows[0].partners : 1;
    return `<ul class="at-bars pp-bars">${rows.map(r => `<li><span class="r"><span class="l" title="${esc(r.name)}">${esc(r.name)}<small>${r.from ?? ""}–${r.to ?? ""} · most with ${esc(r.most_with.slice(0, 2).map(m => `${m.name} (${m.songs})`).join(", "))}</small></span><span class="b"><i class="pp-all" style="width:${(100 * r.partners / top).toFixed(1)}%"></i><i class="pp-reg" style="width:${(100 * r.regular / top).toFixed(1)}%"></i></span><span class="n mono">${fmt(r.partners)}</span></span></li>`).join("")}</ul>`;
  }
  const pNeverHtml = (centre, rows) => rows.length ? `<ul class="pp-list">${rows.map(r => `<li><b><a href="${r.href}">${esc(r.name)}</a></b> <span class="muted small">${esc(PROLE[r.role] || r.role)}, ${r.from}–${r.to}, ${fmt(r.songs)} songs</span><span class="small">${esc(centre)} → ${pChain(r.path)}</span></li>`).join("")}</ul>` : `<p class="muted">Every one of the register's 200-song names shared a song with ${esc(centre)}.</p>`;
  const pFarHtml = (centre, rows) => `<ul class="pp-list">${rows.map(r => `<li><b>${esc(r.name)}</b>, degree ${r.degree}<span class="small">${esc(centre)} → ${pChain(r.path)}</span></li>`).join("")}</ul>`;
  async function peoplePage() {
    const [slug, R] = await peopleLens(); PP.reg = slug;
    const D = R.degrees, sub = decodeURIComponent(route().split("/").slice(3).join("/")), C = pCentre(R, sub), own = C.slug ? R.canons[C.slug] : null, isMain = C.name === D.centre;
    // what can be shown before the graph loads: the register centre's findings, or a canon maestro's own rings
    const H = isMain ? D.histogram : own ? own.rings : {}, hist = Object.keys(H).filter(k => +k > 0).map(k => [+k, H[k], []]);
    const rec = peopleRecord(C.name, isMain ? D.centre_songs || 0 : own ? own.songs : 0, hist, isMain ? D.unreachable : own ? own.unreachable : 0);
    const never = isMain ? D.big_names_at_2_or_more.filter(r => r.songs >= 200).slice(0, 12).map(r => ({ ...r, href: pHref(R, r.name) })) : null;
    const canons = Object.entries(R.canons).sort((a, b) => b[1].songs - a[1].songs);
    const cl = R.closest_to_everyone.slice(0, 10), bt = R.betweenness.slice(0, 10), bmax = bt.length ? bt[0].betweenness : 1;
    PP.from = C.name;
    return `<section class="at-hero"><div class="at-wrap"><nav class="at-crumbs mono" aria-label="Breadcrumb"><a href="#atlas/more">More</a><span aria-hidden="true">/</span><a href="#atlas/lens/people">People</a>${isMain ? "" : `<span aria-hidden="true">/</span><span aria-current="page">${esc(C.name)}</span>`}</nav>
      <div class="at-herogrid pp-hero"><div class="pp-intro"><span class="k mono">LENS · PEOPLE · ${esc(regName(slug).toUpperCase())}S</span><h1>Degrees of ${esc(pFirst(C.name))}</h1>
        <p class="lede">Every singer, music director and lyricist in the register is a person, and two people are linked when a song credits them both. Like Bacon numbers, a person's degree is the fewest links between them and the centre${isMain ? `. Almost everyone is two or three songs from ${esc(D.centre)}.` : `: here, ${esc(C.name)}.`}</p>
        <dl class="at-stats"><div><dt>PEOPLE</dt><dd>${fmt(R.people)}</dd></div><div><dt>WITHIN 2 LINKS</dt><dd id="pp-within">${hist.length ? fmt(hist.filter(r => r[0] <= 2).reduce((a, r) => a + r[1], 0)) : "…"}</dd></div><div><dt>MEAN DEGREE</dt><dd id="pp-mean">${hist.length ? rec.mean.toFixed(2) : "…"}</dd></div></dl>
        <label class="pp-lab" for="pp-centre">Degrees of anyone: type a name</label><div class="pp-field"><input id="pp-centre" autocomplete="off" value="${esc(C.name)}" disabled placeholder="Loading the network…"><div class="pp-sug" hidden></div></div>
        <p class="small pp-ringtext" id="pp-ringtext">${hist.length ? esc(rec.text) : "Loading the network…"}</p></div>
        <svg id="pp-disc" class="pp-disc" viewBox="0 0 640 640" role="img" aria-label="People by degree from ${esc(C.name)}, as rings">${rec.svg}</svg></div>
        <div class="pp-picker"><span class="k mono">THE MAESTROS</span>${chips(canons.map(([k, c]) => [`#atlas/lens/people/${k}`, c.name]))}</div></div></section>
      <div class="at-wrap at-body">
      ${section("Find the shortest chain between two people", `<p class="small muted">Each step names one song the two share (the earliest). Type any name.</p>
        <div class="pp-pick"><div class="pp-field"><label class="pp-lab" for="pp-from">From</label><input id="pp-from" autocomplete="off" value="${esc(C.name)}" disabled><div class="pp-sug" hidden></div></div>
        <div class="pp-field"><label class="pp-lab" for="pp-to">To</label><input id="pp-to" autocomplete="off" value="${esc(PP.to && PP.to !== C.name ? PP.to : (isMain ? "O P Nayyar" : D.centre))}" disabled><div class="pp-sug" hidden></div></div>
        <button type="button" class="at-btn" id="pp-swap">Swap</button></div><ol class="pp-chain" id="pp-chain"></ol><p class="small muted" id="pp-status" aria-live="polite">Loading the network (about 3 MB)…</p>`, "pc-h")}
      <div class="at-split">
        ${section(`Big names who never shared a song with ${esc(pFirst(C.name))}`, `<div id="pp-never">${never ? pNeverHtml(C.name, never) : `<p class="muted small">Loading…</p>`}</div>`, "pn-h")}
        ${section(`The farthest from ${esc(pFirst(C.name))}`, `<div id="pp-far">${isMain ? pFarHtml(C.name, D.farthest.slice(0, 3)) : `<p class="muted small">Loading…</p>`}</div>
          ${isMain ? `<p class="small">Counting only singers who sang together, ${fmt(D.duets.reachable)} of ${fmt(D.duets.singers)} singers reach ${esc(D.centre)}, at a mean of ${D.duets.mean.toFixed(2)} duets.</p>` : ""}`, "pf-h")}
      </div>
      ${section("Most partners", `<div class="at-toggle light" role="group" aria-label="Pairing">${P_TABS.map(([k, n]) => `<button type="button" data-ptab="${k}" aria-pressed="${k === PP.tab}">${n}</button>`).join("")}</div>
        <div id="pp-bars">${peopleBars(R)}</div><p class="small muted"><span class="pp-key pp-reg"></span>3 or more songs together <span class="pp-key pp-all"></span>1 or 2 songs. After 1985 the register holds only films whose Wikipedia article lists tracks, many with guest voices, so recent names gather one-song partners: compare the regulars.</p>`, "pm-h")}
      <div class="at-split">
        ${section("Closest to everyone", `<p class="small muted">Mean degree to every other person. ${esc(D.centre)} ranks ${R.centre_rank}.</p><ul class="pp-list pp-rank">${cl.map(r => `<li><b><a href="${pHref(R, r.name)}">${esc(r.name)}</a></b><span class="mono">${r.mean_distance.toFixed(2)}</span><span class="muted small">${esc(PROLE[r.role] || r.role)}, ${fmt(r.collaborators)} partners</span></li>`).join("")}</ul>`, "pcl-h")}
        ${section("Most chains run through", `<p class="small muted">Betweenness, scaled to the first = 100, estimated from ${R.betweenness_samples} random starting people.</p>${bars(bt.map(r => [r.name, Math.round(100 * r.betweenness / bmax)]))}`, "pb-h")}
      </div>
      ${section("Bridges between eras", `<p class="small muted">People whose steady partners (songs together in two films or more) began their careers furthest apart.</p><div class="at-tablebox" tabindex="0" role="region" aria-label="Era bridges"><table class="at-table pp-table"><thead><tr><th scope="col">Person</th><th scope="col">Career</th><th scope="col">Earliest partner</th><th scope="col">Newest partner</th></tr></thead><tbody>
        ${R.era_bridges.slice(0, 12).map(r => `<tr><th scope="row"><a href="${pHref(R, r.name)}">${esc(r.name)}</a></th><td>${esc(PROLE[r.role] || r.role)}, ${r.from}–${r.to}</td><td>${esc(r.earliest_partner.name)} (from ${r.earliest_partner.from})</td><td>${esc(r.latest_partner.name)} (from ${r.latest_partner.from})</td></tr>`).join("")}</tbody></table></div>`, "pe-h")}
      ${section("Small output, big bridge", `<p class="small muted">Fewer than 60 songs, yet high on the chains list (rank among everyone).</p><ul class="pp-list pp-cols">${R.small_bridges.slice(0, 10).map(r => `<li><b>${esc(r.name)}</b><span class="muted small">${esc(PROLE[r.role] || r.role)}, ${r.from}–${r.to}, ${r.songs} songs, ${r.collaborators} partners, rank ${r.rank}</span></li>`).join("")}</ul>`, "ps-h")}
      <p class="small muted">Counted from the register's own credits. A reused song adds nothing; a film's songs that open alike are one song; a credit on a recreation of the same person's older song, or on a song dated years after the person died beside newcomers, is the old recording and is left out; ${fmt(R.skipped.names_split || 0)} one-word names with a gap of 15 years between credits are taken as two people. The register is complete for 1931 to 1985 only.</p></div>`;
  }
  function wirePeople(main) {
    main.querySelectorAll("[data-ptab]").forEach(b => b.onclick = async () => { PP.tab = b.dataset.ptab; const [, R] = await peopleLens();
      main.querySelectorAll("[data-ptab]").forEach(x => x.setAttribute("aria-pressed", x.dataset.ptab === PP.tab)); main.querySelector("#pp-bars").innerHTML = peopleBars(R); });
    peopleLens().then(([, R]) => peopleGraph(R).then(G => [R, G])).then(([R, G]) => {
      if (!main.isConnected) return;
      const inputs = ["#pp-centre", "#pp-from", "#pp-to"].map(s => main.querySelector(s)); inputs.forEach(i => { i.disabled = false; i.placeholder = ""; });
      const idx = v => PP.byName.get(String(v || "").trim().toLowerCase());
      const centre = idx(inputs[0].value);
      if (centre == null) { main.querySelector("#pp-ringtext").textContent = `${inputs[0].value} is not in the register's network. Type a name to pick someone.`; }
      else {
        // the centre's rings, lists and figures, computed here for anyone
        const { d, par } = pBfs(centre), max = Math.max(...d), rings = []; let un = 0;
        for (let k = 1; k <= max; k++) rings.push([k, 0, []]);
        d.forEach((v, j) => { if (v > 0) { rings[v - 1][1]++; rings[v - 1][2].push(j); } else if (v < 0) un++; });
        const bySongs = (a, b) => G.people[b][2] - G.people[a][2];
        const far = (rings[rings.length - 1] || [0, 0, []])[2].slice().sort(bySongs).slice(0, 3);
        rings.forEach(r => r[2] = r[2].sort(bySongs).slice(0, 3).map(j => G.people[j][0]));
        const name = G.people[centre][0], rec = peopleRecord(name, G.people[centre][2], rings, un);
        main.querySelector("#pp-disc").innerHTML = rec.svg; main.querySelector("#pp-ringtext").textContent = rec.text;
        main.querySelector("#pp-mean").textContent = rec.mean.toFixed(2);
        main.querySelector("#pp-within").textContent = fmt(rings.filter(r => r[0] <= 2).reduce((a, r) => a + r[1], 0));
        const never = []; for (let j = 0; j < G.people.length && never.length < 12; j++) if (G.people[j][2] >= 200 && d[j] >= 2) never.push(j);  // people are sorted by songs
        main.querySelector("#pp-never").innerHTML = pNeverHtml(name, never.map(j => ({ name: G.people[j][0], role: G.people[j][1], from: G.people[j][3], to: G.people[j][4], songs: G.people[j][2], path: pPath(par, j), href: pHref(R, G.people[j][0]) })));
        main.querySelector("#pp-far").innerHTML = pFarHtml(name, far.map(j => ({ name: G.people[j][0], degree: d[j], path: pPath(par, j) })));
      }
      const showPath = () => {
        const a = idx(inputs[1].value), b = idx(inputs[2].value), out = main.querySelector("#pp-chain"), st = main.querySelector("#pp-status");
        if (a == null || b == null) { out.innerHTML = ""; st.textContent = "Pick both names from the suggestions."; return; }
        PP.from = G.people[a][0]; PP.to = G.people[b][0];
        const { d, par } = pBfs(a);
        if (d[b] < 0) { out.innerHTML = ""; st.textContent = `No chain joins ${G.people[a][0]} and ${G.people[b][0]} in this register.`; return; }
        const seq = [b]; while (seq[seq.length - 1] !== a) seq.push(par[seq[seq.length - 1]]); seq.reverse();
        out.innerHTML = seq.map((p, i) => { let via = "";
          if (i < seq.length - 1) { const e = PP.adj[p].find(x => x[0] === seq[i + 1]), s = G.songs[e[2]]; via = `${e[1] > 1 ? fmt(e[1]) + " songs together, first " : "1 song: "}“${esc(s[0])}”, ${esc(s[1] || "")}${s[2] ? " (" + s[2] + ")" : ""}`; }
          return `<li><span class="dot" aria-hidden="true"></span><div><b><a href="${pHref(R, G.people[p][0])}">${esc(G.people[p][0])}</a></b> <span class="muted small">${PROLE[G.people[p][1]] || ""}, ${pYears(G.people[p])}</span><div class="small muted">${via}</div></div></li>`; }).join("");
        st.textContent = `Degree ${d[b]}.`;
      };
      const suggest = (inp, onpick) => {
        const box = inp.parentNode.querySelector(".pp-sug");
        const show = () => { const q = inp.value.trim().toLowerCase(); if (q.length < 2) { box.hidden = true; return; }
          const hits = []; for (let i = 0; i < G.people.length && hits.length < 8; i++) if (G.people[i][0].toLowerCase().includes(q)) hits.push(i);
          box.innerHTML = hits.map(i => `<button type="button" data-i="${i}"><span>${esc(G.people[i][0])}</span><span class="muted small">${PROLE[G.people[i][1]] || ""}, ${fmt(G.people[i][2])} songs</span></button>`).join(""); box.hidden = !hits.length; };
        inp.addEventListener("input", show);
        box.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; inp.value = G.people[+b.dataset.i][0]; box.hidden = true; onpick(+b.dataset.i); });
        inp.addEventListener("keydown", e => { if (e.key === "Enter") box.querySelector("button")?.click(); if (e.key === "Escape") box.hidden = true; });
        inp.addEventListener("blur", () => setTimeout(() => { box.hidden = true; }, 150));
      };
      suggest(inputs[0], i => { PP.to = null; location.hash = pHref(R, G.people[i][0]); });
      suggest(inputs[1], showPath); suggest(inputs[2], showPath);
      main.querySelector("#pp-swap").onclick = () => { const t = inputs[1].value; inputs[1].value = inputs[2].value; inputs[2].value = t; showPath(); };
      showPath();
    }).catch(() => { const st = main.querySelector("#pp-status"); if (st) st.textContent = "The network could not be loaded."; });
  }
  // a maestro page's place in the network (filled after render, from the people lens)
  function fillPeople(main) {
    const el = main.querySelector("[data-people-slug]"); if (!el) return;
    peopleLens().then(([, R]) => {
      const slug = el.dataset.peopleSlug, p = (R.canons || {})[slug]; if (!p || !el.isConnected) { el.closest("section")?.remove(); return; }
      const D = R.degrees, roles = Object.entries(p.partners || {}), rings = p.rings || {}, near = (rings["1"] || 0) + (rings["2"] || 0);
      el.innerHTML = `<p>${p.degree === 0 ? `${esc(p.name)} is the centre of the register's network.` : p.degree != null ? `${esc(p.name)} is <b>${p.degree}</b> ${p.degree === 1 ? "link" : "links"} from ${esc(D.centre)}: ${esc(D.centre)} → ${pChain(p.path || [])}.` : `No chain joins ${esc(p.name)} to ${esc(D.centre)} in the register.`}
        ${fmt(p.collaborators)} people shared a song with them in the register, and ${fmt(near)} people are within two links (mean degree ${(p.mean || 0).toFixed(2)}).</p>
        <div class="at-grid3">${roles.map(([role, x]) => `<div class="at-card"><span class="k mono">${esc(PROLE[role] || role)}s · ${fmt(x.count)}</span><ul class="pp-list pp-mini">${x.top.map(t => `<li><span>${esc(t.name)}</span><span class="mono muted">${fmt(t.songs)}</span></li>`).join("")}</ul></div>`).join("")}</div>
        <p><a class="at-btn" href="#atlas/lens/people/${esc(slug)}">Degrees of ${esc(pFirst(p.name))}</a></p>`;
    }).catch(() => el.closest("section")?.remove());
  }
  // ---- how the words changed: the lyric-word study (counts only; `maestros/atlas/lyric_study.json`) ----
  const LY = { d: null, Y: null, mode: "period", year: 0, them: "as", co: "raat", picks: ["mohabbat", "ishq", "chanda", "badan"], focus: "ishq", brk: 1, era: 0,
    sets: [["The mehfil", ["mohabbat", "husn", "julf", "ulfat"]], ["Sky to body", ["chanda", "chandani", "badan", "sanso"]], ["Love’s names", ["pyar", "ishq", "preet", "prem"]],
      ["Life and duty", ["jivan", "zindagi", "insan", "dharti"]], ["Friends", ["yaar", "dost", "sathi", "bhai"]], ["After 2000", ["ishq", "pal", "tanha", "baby"]]] };
  const lyW = k => (LY.d.words[k] || [k])[0], lyM = k => (LY.d.words[k] || [])[1] || "", lyPc = v => (v >= 10 ? Math.round(v) : v.toFixed(1)) + "%";
  const lySw = c => `<i class="ly-sw" style="background:var(${c})"></i>`;
  const lyLegend = rows => `<div class="ly-legend">${rows.map(([n, c]) => `<span>${lySw(c)}${esc(n)}</span>`).join("")}</div>`;
  const lyWord = (k, side = "") => !LY.d.words[k] ? `<button class="ly-w ${side}" data-lyw="${esc(k)}" title="Follow ${esc(k)} year by year"><b lang="hi-Latn">${esc(k)}</b></button>` : LY.d.tracks[k] ? `<button class="ly-w ${side}" data-lyw="${esc(k)}" title="Follow ${esc(lyW(k))} through the years"><b lang="hi-Latn">${esc(lyW(k))}</b><span>${esc(lyM(k))}</span></button>`
    : `<button class="ly-w ${side}" data-lyw="${esc(k)}" title="Follow ${esc(lyW(k))} year by year"><b lang="hi-Latn">${esc(lyW(k))}</b><span>${esc(lyM(k))}</span></button>`;
  const lyYears = async () => LY.Y = LY.Y || await shard("canon/atlas/lenses/lyric-words-years.json");
  const lyTable = (head, rows) => `<details class="ly-data"><summary>The numbers</summary><div class="at-tablebox" tabindex="0"><table class="at-table"><thead><tr>${head.map(h => `<th scope="col">${esc(h)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(r => `<tr>${r.map((c, i) => i ? `<td>${esc(c ?? "–")}</td>` : `<th scope="row">${esc(c)}</th>`).join("")}</tr>`).join("")}</tbody></table></div></details>`;
  // One line chart: `xs` labels, `series` [{name, c, ys}], drawn to the box's own width so its text keeps its size.
  function lyLines(box, xs, series, o = {}) {
    const W = Math.max(280, box.clientWidth), H = o.h || 260, phone = W < 520, L = 40, R = o.ends === false ? 28 : phone ? 74 : 96, T = 14, B = 28;
    const all = series.flatMap(s => s.ys).filter(v => v != null), lo = o.lo ?? 0, top = Math.max(...all, o.min || 0), step = [.1, .2, .5, 1, 2, 5, 10, 20, 50].find(q => (top - lo) / q <= 5) || 50, hi = lo + Math.ceil((top - lo) / step - 1e-9) * step;
    const x = i => L + (W - L - R) * (xs.length > 1 ? i / (xs.length - 1) : .5), y = v => T + (H - T - B) * (1 - (v - lo) / (hi - lo)), f = o.fmt || lyPc;
    const grid = []; for (let v = lo; v <= hi + 1e-9; v += step) grid.push(v);
    const path = ys => { let d = "", on = false; ys.forEach((v, i) => { if (v == null) { on = false; return; } d += `${on ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`; on = true; }); return d; };
    // names at the line ends, pushed apart where they would touch
    const ends = o.ends === false ? [] : series.map(s => { let i = s.ys.length - 1; while (i >= 0 && s.ys[i] == null) i--; return i < 0 ? null : { s, i, y: y(s.ys[i]) }; }).filter(Boolean).sort((a, b) => a.y - b.y);
    ends.forEach((e, i) => { e.ty = i ? Math.max(e.y, ends[i - 1].ty + 15) : e.y; });
    for (let i = ends.length - 1, max = H - B; i >= 0; i--) { ends[i].ty = Math.min(ends[i].ty, max); max = ends[i].ty - 15; }
    const every = o.every || (phone && xs.length > 5 ? 2 : 1);
    box.innerHTML = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.label || "")}">
      ${grid.map(v => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="g"/><text x="${L - 7}" y="${y(v) + 4}" text-anchor="end">${o.axis ? o.axis(v) : +v.toFixed(2) + "%"}</text>`).join("")}
      ${(o.marks || []).map(m => `<rect x="${x(m.i) - 9}" y="${T}" width="18" height="${H - T - B}" rx="4" class="m${m.on ? " on" : ""}"/>`).join("")}
      ${o.base != null ? `<line x1="${L}" x2="${W - R}" y1="${y(o.base)}" y2="${y(o.base)}" class="b"/><text x="${W - R - 2}" y="${y(o.base) - 6}" text-anchor="end">${esc(o.baseName)}</text>` : ""}
      ${xs.map((t, i) => (o.tick ? o.tick(t) : i % every === 0) ? `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${esc(t)}</text>` : "").join("")}
      ${series.map(s => `<path d="${path(s.ys)}" style="stroke:var(${s.c})"/>`).join("")}
      ${xs.length < 12 ? series.map(s => s.ys.map((v, i) => v == null ? "" : `<circle cx="${x(i)}" cy="${y(v)}" r="4" style="fill:var(${s.c})"/>`).join("")).join("") : ""}
      ${ends.map(e => `<text class="n" x="${x(e.i) + 9}" y="${e.ty + 4}">${esc(e.s.name)}</text>`).join("")}<line class="h" y1="${T}" y2="${H - B}" hidden/></svg>`;
    const svg = box.querySelector("svg"), hair = svg.querySelector(".h"), at = e => Math.max(0, Math.min(xs.length - 1, Math.round((e.clientX - svg.getBoundingClientRect().left - L) / (W - L - R) * (xs.length - 1))));
    svg.onpointermove = e => { const i = at(e); hair.removeAttribute("hidden"); hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i));
      showTip(e, `<b>${esc(xs[i])}</b><br>` + series.filter(s => s.ys[i] != null).map(s => `${lySw(s.c)}${esc(s.name)}: ${f(s.ys[i])}`).join("<br>")); };
    svg.onpointerleave = () => { hair.setAttribute("hidden", ""); tip.hidden = true; };
    if (o.pick) svg.onclick = e => o.pick(at(e));
  }
  function lyBreak() {
    const b = LY.d.breaks[LY.brk];
    if (LY.year) {
      const [i, o] = LY.d.turn_words[LY.year], r = LY.d.turning.find(x => x[0] === LY.year), near = [r[2], r[3]].filter(v => v != null).every(v => v < 1.1);
      return `<div class="ly-brk"><p><b>${LY.year}</b>. The fifteen words that rose and fell most between the songs just before and just after.${near ? " The words hardly turned this year, so much of this list may be chance." : ""}</p>
        <div class="ly-two"><div><h3>Coming in</h3><div class="ly-ws">${i.map(k => lyWord(k, "in")).join("")}</div></div><div><h3>Going out</h3><div class="ly-ws">${o.map(k => lyWord(k, "out")).join("")}</div></div></div></div>`;
    }
    return `<div class="ly-brk"><p><b>${esc(b.label)}</b>, ${esc(b.who)}. ${esc(b.text)}</p>
      <div class="ly-two"><div><h3>Coming in</h3><div class="ly-ws">${b.in.map(k => lyWord(k, "in")).join("")}</div></div><div><h3>Going out</h3><div class="ly-ws">${b.out.map(k => lyWord(k, "out")).join("")}</div></div></div></div>`;
  }
  function lyVoice() {
    const v = LY.d.voice[LY.era], max = Math.max(...v.women.map(r => r[1]), ...v.men.map(r => r[2]));
    const bar = (n, c, who) => `<div class="ly-bar"><span class="t"><i style="width:${(n / max * 100).toFixed(1)}%;background:var(${c})"></i></span><span class="v">${lyPc(n)}</span><span class="sr-only">${who}</span></div>`;
    const list = rows => rows.map(([k, w, m]) => `<div class="ly-row">${lyWord(k)}<div>${bar(w, "--c1", "of women’s songs")}${bar(m, "--c2", "of men’s songs")}</div></div>`).join("");
    return `${lyLegend([["Women’s solos", "--c1"], ["Men’s solos", "--c2"]])}<div class="ly-two"><div><h3>More in women’s songs</h3>${list(v.women)}</div><div><h3>More in men’s songs</h3>${list(v.men)}</div></div>
      <p class="muted small">Share of songs that use the word, from ${v.women_songs.toLocaleString()} women’s and ${v.men_songs.toLocaleString()} men’s solos.</p>`;
  }
  function lyDots() {
    const rows = LY.d.lyricists, lo = -5.5, hi = 7.5, pos = v => ((v - lo) / (hi - lo) * 100).toFixed(2), fold = s => s.toLowerCase().replace(/[^a-z]/g, "");
    const canon = {}; for (const [slug, c] of Object.entries(A.d.canons)) canon[fold(c.name)] = slug;
    const known = r => { const k = fold(r[0]); return canon[k] || (Object.entries(canon).find(([n]) => n.length > 7 && k.startsWith(n)) || [])[1]; };
    const sure = r => r[4] > 0 ? "ahead" : r[5] < 0 ? "behind" : "";
    return `<div class="ly-dots" role="table" aria-label="How far each lyricist's words run ahead of or behind the year of the song"><div class="ly-dot head" role="row"><span role="columnheader">Lyricist</span><span class="ax" role="columnheader" aria-label="Years"><i style="left:${pos(-4)}%">behind</i><i style="left:${pos(0)}%">on time</i><i style="left:${pos(4)}%">ahead</i></span><span role="columnheader">Years</span></div>
      ${rows.map(r => { const s = known(r), v = (r[3] > 0 ? "+" : r[3] < 0 ? "−" : "") + Math.abs(r[3]).toFixed(1); return `<div class="ly-dot ${sure(r)}" role="row" data-lyd="${esc(`${r[0]}|${v}|${r[4]}|${r[5]}|${r[1]}|${r[2]}`)}"><span role="cell">${s ? `<a href="#atlas/maestro/${s}">${esc(r[0])}</a>` : esc(r[0])}</span>
        <span class="ax" role="cell"><em style="left:${pos(0)}%"></em><b style="left:${pos(Math.max(lo, r[4]))}%;width:${(pos(Math.min(hi, r[5])) - pos(Math.max(lo, r[4]))).toFixed(2)}%"></b><i style="left:${pos(r[3])}%"></i></span><span class="v" role="cell">${v}</span></div>`; }).join("")}</div>`;
  }
  // a typed word among the counted ones: as typed, by its other spelling, or by the words this page glosses
  async function lyFind(q) {
    const Y = await lyYears().catch(() => null); if (!Y) return null;
    const has = x => Object.hasOwn(Y.words, x) ? x : Object.hasOwn(Y.alias, x) ? Y.alias[x] : null, flat = s => s.replace(/aa/g, "a").replace(/ee/g, "i").replace(/oo/g, "u");
    const gloss = Object.keys(LY.d.words).find(x => lyW(x).toLowerCase() === q);
    return has(q) || (gloss && has(gloss)) || has(flat(q)) || Object.keys(Y.words).find(x => flat(x) === flat(q)) || null;
  }
  function lyThemes() {
    const rows = LY.d.themes.map((t, i) => ({ t, i })), ch = t => t.by[6] - t.by[0], max = Math.max(...LY.d.themes.flatMap(t => t.by)), P = LY.d.periods;
    if (LY.them === "up") rows.sort((a, b) => ch(b.t) - ch(a.t)); if (LY.them === "down") rows.sort((a, b) => ch(a.t) - ch(b.t)); if (LY.them === "as") rows.sort((a, b) => b.t.share - a.t.share);
    const note = { rhyme: "held together by rhyme", loose: "a loose group", spelling: "partly a change of spelling" };
    return rows.map(({ t }) => `<div class="ly-th"><h3>${esc(t.name)}</h3><p class="muted small">${t.words.slice(0, 8).map(w => esc(lyW(w))).join(", ")}${note[t.kind] ? ` <em>(${note[t.kind]})</em>` : ""}</p>
      <div class="ly-cols7" role="img" aria-label="${esc(`${t.name}: ` + t.by.map((v, i) => `${P[i]} ${v}%`).join(", "))}">${t.by.map((v, i) => `<span data-lytip="${esc(`${P[i]}|${v}`)}"><i style="height:${(v / max * 100).toFixed(1)}%"></i></span>`).join("")}</div>
      <p class="small ly-ends"><span class="mono">${lyPc(t.by[0])}</span><span class="muted">1948–54 to 2000 on</span><span class="mono">${lyPc(t.by[6])}</span></p></div>`).join("");
  }
  const lyCells = cells => cells.map(([t, l]) => `<td>${l.length ? l.slice().sort((a, b) => b[1] - a[1]).map(([w, c]) => `<div title="${esc(lyM(w))}${lyM(w) ? ": " : ""}${c} of ${t} songs">${esc(lyW(w))} <span class="mono">${Math.round(c / t * 100)}%</span></div>`).join("") : `<span class="muted">none stands out</span>`}</td>`).join("");
  const lyCompany = () => { const k = LY.co; return `<div class="at-tablebox" tabindex="0"><table class="at-table ly-co"><thead><tr><th scope="col">Word</th>${LY.d.company.eras.map(e => `<th scope="col">${esc(e)}</th>`).join("")}</tr></thead><tbody><tr><th scope="row"><b>${esc(lyW(k))}</b><span class="muted">${esc(lyM(k))}</span></th>${lyCells(LY.d.company_all[k])}</tr></tbody></table></div>`; };
  const LYG = [["main", "“I” or “my” (main, mera)"], ["ham", "“We” or “our” (ham)"], ["question", "A question word"], ["negation", "A “no” or “not”"], ["if", "An “if”"], ["future", "A future verb"], ["yaad", "Memory (yaad)"], ["tu", "“You”, close (tu)"], ["tum", "“You”, familiar (tum)"], ["aap", "“You”, courteous (aap)"]];
  const LYF = [["lyricist", "The lyricist"], ["year", "The year"], ["voice", "Woman, man or both"], ["composer", "The composer"], ["genre", "The kind of song"], ["city", "The film’s city"]];
  async function lyricPage() {
    const d = LY.d = LY.d || await shard("canon/atlas/lenses/lyric-words.json"), F = d.form, P = d.periods, M = d.madras, C = d.company, n = x => x.toLocaleString();
    const pair = (k, a, b, max, ca, cb) => `<div class="ly-row">${lyWord(k)}<div>${[[a, ca], [b, cb]].map(([v, c]) => `<div class="ly-bar"><span class="t"><i style="width:${(v / max * 100).toFixed(1)}%;background:var(${c})"></i></span><span class="v">${lyPc(v)}</span></div>`).join("")}</div></div>`;
    return lensHero("LENS · HINDI FILM LYRICS", "How the words changed", `The full lyrics of ${n(d.songs)} songs from ${n(d.films)} Hindi films, counted word by word. The words turned three times in the golden age, and once more after 2000.`) + `<div class="at-wrap at-body ly">
      ${section("When the words turned", `<p class="lede">Each point compares the songs just before a year with those just after it. The higher the line, the more the words changed. Choose a turn, or any year on the chart, to see what came and went.</p>
        ${lyLegend([["Rafi, Lata, Asha and Kishore", "--c1"], ["Other singers", "--c2"]])}<div class="ly-chart" id="ly-turn"></div>
        <div class="at-toggle light" role="group" aria-label="Turn">${d.breaks.map((b, i) => `<button data-lybrk="${i}" aria-pressed="${!LY.year && i === LY.brk}">${esc(b.label)}</button>`).join("")}<label class="ly-any">Any year <select id="ly-year"><option value="">–</option>${Object.keys(d.turn_words).map(y => `<option${+y === LY.year ? " selected" : ""}>${y}</option>`).join("")}</select></label></div><div id="ly-brk">${lyBreak()}</div>
        <p class="muted small">1.0 is what shuffled songs give. The four singers’ songs are thinned to as many as the other singers have, so the two lines compare fairly. The high start in 1949 rests on few early songs, and the rise around 1980 is heard only from the other singers. Small grammar words are left out of the lists for the four turns.</p>
        ${lyTable(["Year", "Four stars", "Other singers"], d.turning.map(r => [r[0], r[2], r[3]]))}`, "ly1")}
      ${section("Follow a word", `<p class="lede">Up to four words at a time, as a share of all songs. Year by year, any word found in at least ${d.min_songs} songs can be followed; by period, ${Object.keys(d.tracks).length} words also show who sang them.</p>
        <div class="at-toggle light" role="group" aria-label="Chart by">${[["period", "By period"], ["year", "Year by year"]].map(([k, t]) => `<button data-lymode="${k}" aria-pressed="${LY.mode === k}">${t}</button>`).join("")}</div>
        <div class="at-toggle light" role="group" aria-label="Sets of words">${LY.sets.map(([t], i) => `<button data-lyset="${i}">${esc(t)}</button>`).join("")}</div>
        <form class="ly-form" id="ly-form" autocomplete="off"><input id="ly-q" type="search" list="ly-list" placeholder="Add a word: dil, moon, eyes…" aria-label="Add a word"><button class="at-btn" type="submit">Add</button>
          <datalist id="ly-list">${Object.keys(d.tracks).map(k => `<option value="${esc(lyW(k))}">${esc(lyM(k))}</option>`).join("")}</datalist></form><p class="muted small" id="ly-miss" role="status"></p>
        <div id="ly-words"></div><p class="muted small">By period, the all-songs line holds the mix of men’s, women’s and shared songs steady, so a word does not rise only because more men are singing. Year by year, three years are pooled and the mix is not held steady. Spellings of a word are counted together.</p>`, "ly2")}
      ${section("In the 1970s the stars got the romance", `<p class="lede">From 1969 to 1975 the songs of God, country, mother and mankind went to other singers.</p>${lyLegend([["Rafi, Lata, Asha and Kishore", "--c1"], ["Other singers", "--c2"]])}
        <div class="ly-cols">${d.moral.map(([k, a, b]) => pair(k, a, b, 60, "--c1", "--c2")).join("")}</div><p class="muted small">Share of songs that use the word. By 1986 to 1999 the two groups sing mostly alike.</p>`, "ly3")}
      ${section("What men and women were given to sing", `<div class="at-toggle light" role="group" aria-label="Years">${d.voice.map((v, i) => `<button data-lyera="${i}" aria-pressed="${i === LY.era}">${esc(v.era)}</button>`).join("")}</div><div id="ly-voice">${lyVoice()}</div>`, "ly4")}
      ${section("How women’s and men’s songs speak", `<p class="lede">Women’s songs said “I” or “my” far more often in the 1950s; men’s songs have nearly caught up. Men’s songs said “if” more, and both ask more questions than they once did.</p>${lyLegend([["Women’s solos", "--c1"], ["Men’s solos", "--c2"]])}
        <div class="ly-small">${LYG.slice(0, 6).map(([k, t]) => `<div><h3>${t}</h3><div class="ly-chart" data-lygram="${k}"></div></div>`).join("")}</div>
        <p class="muted small">Share of solo songs with at least one such word. Longer songs have more chances to hold one, and lyrics grew longer until the 1990s. “If” counts agar, gar and jo, and jo also means “who”; “no” counts na, which can also be a mere “won’t you?”.</p>
        ${lyTable(["Songs that have", ...P], LYG.flatMap(([k, t]) => [["women", "women’s"], ["men", "men’s"]].map(([w, l]) => [`${t}, ${l}`, ...d.grammar[w][k].map(lyPc)])).concat([["women", "women’s"], ["men", "men’s"]].map(([w, l]) => [`Songs counted, ${l}`, ...d.grammar[w].songs.map(n)])))}`, "ly13")}
      ${section("Lyricists ahead of their time", `<p class="lede">A song’s words alone suggest the year it was written. A lyricist whose songs keep sounding later than they are was ahead.</p>${lyDots()}
        <p class="muted small">The dot is the average, the bar its likely range. Coloured dots are clearly ahead or behind; grey ones could be chance. A single song is dated only to within 8 years on average, so read this for lyricists, never for one song. Ahead of the time is not better or worse.</p>`, "ly5")}
      ${section("Who changed the words", `<p class="lede">Until 2000 it was mostly the same lyricists writing differently. After 2000 it was mostly new people.</p>
        <div class="ly-turnover">${d.turnover.map(([a, b, s, c]) => `<div><span class="mono">${esc(a)} to ${esc(b)}</span><span class="t"><i style="width:${c}%"></i></span><span class="v">${c}%</span><span class="muted small">with ${s}% of the songs</span></div>`).join("")}</div>
        <p class="muted small">Share of the change in words that came from lyricists who wrote in both periods, beside the share of songs they wrote.</p>`, "ly6")}
      ${section("What decides a song’s words", `<p class="lede">Mostly, nothing that can be looked up. Knowing who wrote a song helps most in guessing its words; knowing where the film was made hardly helps at all.</p>${lyLegend([["Known alone", "--c1"], ["Added once the rest is known", "--c2"]])}
        <div class="ly-drv">${LYF.map(([k, t]) => { const v = d.drivers.facts[k], max = Math.max(...Object.values(d.drivers.facts).flat()); return `<div class="ly-row"><b>${t}</b><div>${v.map((x, i) => `<div class="ly-bar"><span class="t"><i style="width:${(x / max * 100).toFixed(1)}%;background:var(${i ? "--c2" : "--c1"})"></i></span><span class="v">${x.toFixed(2)}%</span><span class="sr-only">${i ? "added once the rest is known" : "known alone"}</span></div>`).join("")}</div></div>`; }).join("")}</div>
        <p class="muted small">How much guesswork each fact removes about whether a song uses a word, averaged over the ${d.drivers.words} most used words in ${n(d.drivers.songs)} songs of 1945 to 1985, and tested on films the guess had not seen. All six together remove only ${d.drivers.together}%.</p>
        <h3>The words each one says most about</h3>${LYF.filter(([k]) => d.drivers.most[k]).map(([k, t]) => `<div class="ly-row"><b>${t}</b><div class="ly-ws">${d.drivers.most[k].map(w => lyWord(w)).join("")}</div></div>`).join("")}`, "ly14")}
      ${section("The company a word keeps", `<p class="lede">Most words kept the same neighbours for decades. Here are four that did not.</p><div class="at-tablebox" tabindex="0"><table class="at-table ly-co"><thead><tr><th scope="col">Word</th>${C.eras.map(e => `<th scope="col">${esc(e)}</th>`).join("")}</tr></thead>
        <tbody>${Object.entries(C.words).map(([k, cells]) => `<tr><th scope="row"><b>${esc(lyW(k))}</b><span class="muted">${esc(lyM(k))}</span></th>${lyCells(cells)}</tr>`).join("")}</tbody></table></div>
        <ul class="ly-notes">${Object.entries(C.notes).map(([k, t]) => `<li><b>${esc(lyW(k))}.</b> ${esc(t)}</li>`).join("")}</ul>
        <p class="muted small">Words that stand beside it far more often than chance, with the share of its songs that hold both.</p>
        <h3>Look up another word</h3><form class="ly-form" id="ly-cof" autocomplete="off"><input id="ly-coq" type="search" list="ly-col" placeholder="raat, dil, sapna…" aria-label="Word whose company to show"><button class="at-btn" type="submit">Show</button>
          <datalist id="ly-col">${Object.keys(d.company_all).map(k => `<option value="${esc(lyW(k))}">${esc(lyM(k))}</option>`).join("")}</datalist></form><p class="muted small" id="ly-com" role="status">${Object.keys(d.company_all).length} of the most used words have company that stands out.</p><div id="ly-co">${lyCompany()}</div>`, "ly7")}
      ${section("The themes the words fall into", `<p class="lede">Left to sort themselves by the company they keep, the words fall into ${d.themes.length} groups. Some are ideas; some are families of rhyme.</p>
        <div class="at-toggle light" role="group" aria-label="Order">${[["as", "Biggest first"], ["up", "Most risen"], ["down", "Most fallen"]].map(([k, t]) => `<button data-lythem="${k}" aria-pressed="${LY.them === k}">${t}</button>`).join("")}</div><div class="ly-ths" id="ly-ths">${lyThemes()}</div>
        <p class="muted small">Columns show how much of an average song’s words belong to the group in each of seven periods, all on one scale. The groups were found by counting alone; the names are ours.</p>`, "ly12")}
      ${section("How songs say “you”", `<p class="lede">The close tu rose and the courteous aap, always rare, peaked in the 1960s.</p><div class="ly-chart" id="ly-you"></div>
        <p class="muted small">Share of songs with a form of tu, tum or aap. God is also addressed as tu.</p>${lyTable(["Form", ...P], [["tu", ...d.you.tu.map(lyPc)], ["tum", ...d.you.tum.map(lyPc)], ["aap", ...d.you.aap.map(lyPc)]])}`, "ly8")}
      ${section("The shape of a lyric", `<p class="lede">Lyrics grew longer until the 1990s. Since 2000 they repeat and rhyme less, and one in ten uses English.</p><div class="ly-small wide">${[["words", "Words in a song", v => String(v)], ["repeats", "Lines that repeat", lyPc], ["rhyme", "Neighbouring lines that rhyme", lyPc], ["english", "Songs with two or more English words", lyPc]].map(([k, t]) => `<div><h3>${t}</h3><div class="ly-chart" data-lyform="${k}"></div></div>`).join("")}</div>
        ${lyTable(["Measure", ...P], [["Words", ...F.words], ["Different words", ...F.different], ["Repeated lines", ...F.repeats.map(lyPc)], ["Rhymed neighbours", ...F.rhyme.map(lyPc)], ["English", ...F.english.map(lyPc)]])}`, "ly9")}
      ${section("Madras and Bombay", `<p class="lede">Hindi films made in Madras lean a little more to God and family.</p>${lyLegend([["Madras", "--c1"], ["Matching Bombay songs", "--c2"]])}<div class="ly-two"><div><h3>More in Madras</h3>${M.more.map(r => pair(...r, 60, "--c1", "--c2")).join("")}</div><div><h3>Less in Madras</h3>${M.less.map(r => pair(...r, 60, "--c1", "--c2")).join("")}</div></div>
        <p class="muted small">${n(M.songs)} Madras songs against Bombay songs of the same years and kind. The gap is small: ${M.differ} of ${n(M.tested)} words differ clearly, and ${M.chance} would by chance alone. Once the lyricist and the year are known, the city adds almost nothing.</p>`, "ly10")}
      ${section("How far to trust this", `<ul class="ly-notes"><li>The songs are those of ${d.artists} singers, composers and lyricists with canons here, not every Hindi film song. Their choice shapes the result.</li><li>Before 1948 there are only 467 songs, so the charts start there.</li>
        <li>The four stars’ group also holds the songs of Yesudas and Jagjit Kaur, a small part of it.</li><li>Spelling habits differ between lyric sites and years. Known variants are joined, but some small changes may still be spelling.</li><li>Calcutta, Poona and Lahore have too few songs to compare, and the city is unknown for a third of all songs.</li>
        <li>Only counts are kept here. The lyrics themselves are private and never published.</li></ul><p><a class="at-btn ghost" href="#atlas/lens/ragas">Ragas by the hour</a> <a class="at-btn ghost" href="#atlas/maestro/${A.d.canons.sahir ? "sahir" : Object.keys(A.d.canons)[0]}">Open a lyricist’s page</a></p>`, "ly11")}</div>`;
  }
  function wireLyric(main) {
    const d = LY.d, $ = q => main.querySelector(q), COL = ["--c1", "--c2", "--c3", "--c4"];
    const turn = () => lyLines($("#ly-turn"), d.turning.map(r => String(r[0])), [{ name: "Four stars", c: "--c1", ys: d.turning.map(r => r[2]) }, { name: "Other singers", c: "--c2", ys: d.turning.map(r => r[3]) }],
      { lo: .9, h: 280, ends: false, base: 1, baseName: "chance", label: "How much the words changed around each year, for four star singers and for other singers", fmt: v => v.toFixed(2), axis: v => v.toFixed(1), tick: t => t % 10 === 0,
        marks: d.breaks.map((b, i) => ({ i: d.turning.findIndex(r => r[0] === b.year), on: !LY.year && i === LY.brk })).concat(LY.year ? [{ i: d.turning.findIndex(r => r[0] === LY.year), on: 1 }] : []), pick: i => { const y = d.turning[i][0], k = d.breaks.findIndex(b => b.year === y); k >= 0 ? brk(k) : brk(LY.brk, y); } });
    const brk = (i, y = 0) => { LY.brk = i; LY.year = y; $("#ly-year").value = y || ""; main.querySelectorAll("[data-lybrk]").forEach(b => b.setAttribute("aria-pressed", !y && +b.dataset.lybrk === i)); $("#ly-brk").innerHTML = lyBreak(); turn(); };
    const col = (k, i) => d.tracks[k].map(r => r[i]);
    const words = async () => {
      const yr = LY.mode === "year"; main.querySelectorAll("[data-lymode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.lymode === LY.mode));
      if (yr && !LY.Y) { $("#ly-words").innerHTML = `<p class="muted">Loading the word counts…</p>`; try { await lyYears(); } catch { $("#ly-words").innerHTML = `<p class="muted">The yearly counts could not be loaded.</p>`; return; } if (!main.contains($("#ly-words")) || LY.mode !== "year") return; }
      if (!yr) { LY.picks = LY.picks.filter(k => d.tracks[k]); if (!LY.picks.length) LY.picks = ["ishq"]; }
      if (!LY.picks.includes(LY.focus)) LY.focus = LY.picks[LY.picks.length - 1];
      const f = LY.focus, who = d.tracks[f];
      $("#ly-words").innerHTML = `<div class="ly-picks">${LY.picks.map((k, i) => `<span>${lySw(COL[i])}<button data-lyfocus="${esc(k)}" aria-pressed="${k === f}" title="Show who sang it">${esc(lyW(k))} <small>${esc(lyM(k))}</small></button>${LY.picks.length > 1 ? `<button data-lydrop="${esc(k)}" aria-label="Remove ${esc(lyW(k))}">×</button>` : ""}</span>`).join("")}</div>
        <div class="ly-chart" id="ly-main"></div>${!who ? "" : `<h3>Who sang ${esc(lyW(f))}</h3><p class="muted small">Choose another word above to see its singers.</p><div class="ly-small"><div><div class="ly-chart" id="ly-wm"></div></div><div><div class="ly-chart" id="ly-so"></div></div></div>`}
        ${yr ? lyTable(["Year", ...LY.picks.map(lyW)], LY.Y.years.map((y, i) => [y, ...LY.picks.map(k => pooled(k)[i])]).filter(r => r[1] != null).map(r => r.map((v, i) => i ? lyPc(v) : v))) : lyTable(["Word", ...d.periods], LY.picks.map(k => [lyW(k), ...col(k, 0).map(lyPc)]))}`;
      if (yr) { const Y = LY.Y.years, a = Y.indexOf(1946); lyLines($("#ly-main"), Y.slice(a).map(String), LY.picks.map((k, i) => ({ name: lyW(k), c: COL[i], ys: pooled(k).slice(a) })), { h: 300, min: 1, tick: t => t % ($("#ly-main").clientWidth < 520 ? 20 : 10) === 0, label: `Share of songs using ${LY.picks.map(lyW).join(", ")}, year by year` }); }
      else
      lyLines($("#ly-main"), d.periods, LY.picks.map((k, i) => ({ name: lyW(k), c: COL[i], ys: col(k, 0) })), { h: 300, min: 1, label: `Share of songs using ${LY.picks.map(lyW).join(", ")}, by period` });
      if (!who) { bind(); return; }
      const max = Math.max(...[1, 2, 3, 4].flatMap(i => col(f, i)).filter(v => v != null), 1);
      lyLines($("#ly-wm"), d.periods, [{ name: "Women", c: "--c1", ys: col(f, 1) }, { name: "Men", c: "--c2", ys: col(f, 2) }], { h: 200, min: max, every: 2, label: `${lyW(f)} in women's and men's solos` });
      lyLines($("#ly-so"), d.periods, [{ name: "Four stars", c: "--c1", ys: col(f, 3) }, { name: "Others", c: "--c2", ys: col(f, 4) }], { h: 200, min: max, every: 2, label: `${lyW(f)} in the four stars' songs and in other singers'` });
      bind();
    };
    // songs with the word among three years' songs; blank where those hold fewer than 200
    const pooled = k => { const { songs: n, words: w } = LY.Y, s = (a, i) => (a[i - 1] || 0) + a[i] + (a[i + 1] || 0); return n.map((_, i) => s(n, i) < 200 ? null : s(w[k], i) / s(n, i) * 100); };
    const bind = () => {
      main.querySelectorAll("[data-lyfocus]").forEach(b => b.onclick = () => { LY.focus = b.dataset.lyfocus; words(); $(`[data-lyfocus="${LY.focus}"]`).focus(); });
      main.querySelectorAll("[data-lydrop]").forEach(b => b.onclick = () => { LY.picks = LY.picks.filter(k => k !== b.dataset.lydrop); words(); });
    };
    const add = k => { if (!d.tracks[k]) LY.mode = "year"; if (!LY.picks.includes(k)) LY.picks = [...LY.picks, k].slice(-4); LY.focus = k; words(); };
    const rest = () => {
      lyLines($("#ly-you"), d.periods, [["tu", "--c1"], ["tum", "--c2"], ["aap", "--c3"]].map(([k, c]) => ({ name: k, c, ys: d.you[k] })), { label: "Share of songs that say tu, tum and aap, by period" });
      main.querySelectorAll("[data-lygram]").forEach(b => { const k = b.dataset.lygram; lyLines(b, d.periods, [["Women", "women", "--c1"], ["Men", "men", "--c2"]].map(([name, w, c]) => ({ name, c, ys: d.grammar[w][k] })), { h: 190, every: 2, label: `${b.previousElementSibling.textContent}, in women's and men's solos` }); });
      main.querySelectorAll("[data-lyform]").forEach(b => { const k = b.dataset.lyform, w = k === "words"; lyLines(b, d.periods, [{ name: w ? "words" : "songs", c: "--c1", ys: d.form[k] }], { h: 180, ends: false, every: 2, label: b.previousElementSibling.textContent, ...(w ? { fmt: v => String(v), axis: v => v } : {}) }); });
    };
    turn(); words(); rest();
    main.querySelectorAll("[data-lybrk]").forEach(b => b.onclick = () => brk(+b.dataset.lybrk));
    $("#ly-year").onchange = e => brk(LY.brk, +e.target.value);
    main.querySelectorAll("[data-lyset]").forEach(b => b.onclick = () => { LY.picks = LY.sets[+b.dataset.lyset][1].slice(); LY.focus = LY.picks[0]; words(); });
    main.querySelectorAll("[data-lyera]").forEach(b => b.onclick = () => { LY.era = +b.dataset.lyera; main.querySelectorAll("[data-lyera]").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#ly-voice").innerHTML = lyVoice(); });
    $("#ly-form").onsubmit = async e => {
      e.preventDefault(); const q = $("#ly-q").value.trim().toLowerCase(), flat = s => s.toLowerCase().replace(/aa/g, "a").replace(/ee/g, "i").replace(/oo/g, "u").replace(/n$/, ""), ks = Object.keys(d.tracks); if (!q) return;
      const k = ks.find(x => x === q || lyW(x).toLowerCase() === q) || ks.find(x => flat(lyW(x)) === flat(q)) || ks.find(x => lyM(x).toLowerCase().split(/[ ,]+/).includes(q));
      const hit = k || await lyFind(q), miss = $("#ly-miss"); if (!miss) return;
      miss.textContent = hit ? "" : `“${q}” is not in at least ${d.min_songs} songs, or is spelt another way here.`; if (hit) { $("#ly-q").value = ""; add(hit); }
    };
    main.querySelector(".ly").addEventListener("click", e => { const b = e.target.closest("[data-lyw]"); if (b) { add(b.dataset.lyw); $("#ly2").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); } });
    main.querySelectorAll("[data-lyd]").forEach(r => { r.onpointermove = e => { const [who, v, a, b, n, y] = r.dataset.lyd.split("|"); showTip(e, `<b>${esc(who)}</b><br>${v} years (${a} to ${b})<br>${(+n).toLocaleString()} songs, middle year ${y}`); }; r.onpointerleave = () => { tip.hidden = true; }; });
    main.querySelectorAll("[data-lymode]").forEach(b => b.onclick = () => { LY.mode = b.dataset.lymode; words(); });
    main.querySelectorAll("[data-lythem]").forEach(b => b.onclick = () => { LY.them = b.dataset.lythem; main.querySelectorAll("[data-lythem]").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#ly-ths").innerHTML = lyThemes(); });
    $("#ly-ths").onpointermove = e => { const s = e.target.closest("[data-lytip]"); if (!s) { tip.hidden = true; return; } const [p, v] = s.dataset.lytip.split("|"); showTip(e, `<b>${esc(p)}</b><br>${v}% of a song’s words`); }; $("#ly-ths").onpointerleave = () => { tip.hidden = true; };
    $("#ly-cof").onsubmit = async e => { e.preventDefault(); const q = $("#ly-coq").value.trim().toLowerCase(); if (!q) return; const k = Object.keys(d.company_all).find(x => x === q || lyW(x).toLowerCase() === q) || await lyFind(q), ok = k && d.company_all[k], m = $("#ly-com"); if (!m) return;
      m.textContent = ok ? "" : `No company stands out for “${q}”.`; if (ok) { LY.co = k; $("#ly-co").innerHTML = lyCompany(); } };
    let w = innerWidth; const re = () => { if (!main.contains($("#ly-turn"))) { removeEventListener("resize", re); return; } if (innerWidth !== w) { w = innerWidth; turn(); words(); rest(); } }; addEventListener("resize", re);
  }

  const LENSES = { "lyric-words": [lyricPage, wireLyric], "borrowed-tunes": [borrowedPage, wireBorrowed], ragas: [ragasPage], people: [peoplePage, wirePeople],
    teams: [filmsLensPage("teams", "LENS · FILMS", "Teams", "The composer and lyricist pairs who made songs together in the most films, from each song's own credits.",
      (t, F) => [`${t.composer} & ${t.lyricist}`, t.films, null, `<span class="at-pair" aria-hidden="true">${face(F, t.composer)}${face(F, t.lyricist)}</span>`], "Team"), wireLensReg],
    studios: [filmsLensPage("banners", "LENS · FILMS", "Studios and banners", "The banners and studios that made the most films, decade by decade. Spellings of one banner are joined.",
      b => [b.name, b.films], "Banner"), wireLensReg],
    languages: [languagesPage] };

  // ---------------------------------------------------------------- gems page (#atlas/gems): the gem ride
  // One gem plays at a time while the page looks out of a train, car or bus window (ride.js draws it). Each wave is a
  // line with its own vehicle, country and light; the song's place, year and mood choose what stands along the way.
  // Recordings stream from archive.org, or play in YouTube's own player in the corner of the window; nothing is
  // copied. A wave with no recording to play rides in silence, a stop at a time, with links out.
  const GM = { data: null, rare: false, canon: "", q: "", line: null, cur: null, year: 0, on: false, begun: false, run: 0, held: false, win: "", ride: null, raf: 0, audio: null, yt: null, timer: 0, fails: 0, last: 0 };
  const GM_SILENT = 5;  // seconds a song without a recording stays at its stop
  const GM_MOOD = { "theme-moon": ["moon"], "theme-rain": ["rain"], "theme-sad": ["dusk", "cloudy", "moon", "night"], "theme-haunting": ["night", "moon"], "theme-waiting": ["dusk", "moon"], "theme-dream": ["moon", "dawn"], "filmi-lori": ["moon"],
    "theme-festivals": ["dusk"], "theme-party": ["night"], "theme-wedding": ["dusk"], "filmi-mujra": ["night"], "filmi-qawwali": ["night"], "ghazal": ["dusk", "night"], "filmi-ghazal": ["dusk", "moon"], "filmi-bhajan": ["dawn"], "theme-praise": ["gold", "moon"], "theme-happy": ["morning", "noon"], "theme-playful": ["morning", "noon"], "theme-romantic": ["gold", "dawn", "moon", "morning"] };
  // how fast a song of this kind usually goes, in beats a minute: only a guess, used until the recording is heard
  const GM_PACE = { "filmi-lori": 66, "theme-sad": 72, "theme-haunting": 74, "ghazal": 74, "filmi-ghazal": 76, "theme-waiting": 78, "theme-dream": 80, "theme-moon": 82, "theme-complaint": 84, "theme-philosophical": 84, "filmi-bhajan": 84, "theme-praise": 90, "filmi-classical": 88, "theme-romantic": 94, "country": 100, "folk-rock": 104, "filmi-mujra": 106, "filmi-patriotic": 108, "filmi-folk": 112, "theme-motivational": 112, "filmi-children": 116, "theme-teasing": 116, "theme-happy": 118, "theme-wedding": 118, "filmi-qawwali": 118, "qawwali": 118, "theme-funny": 120, "theme-playful": 120, "beat-music": 122, "filmi-disco": 122, "filmi-dance": 126, "filmi-item": 126, "mambo": 126, "theme-party": 128 };
  // a raga's traditional hour (its prahar) as the ride's time of day, and its season or mood as the weather
  const GM_PRAHAR = { d1: "sunrise", d2: "morning", d3: "noon", d4: "gold", n1: "dusk", n2: "moon", n3: "night", n4: "dawn" };
  const GM_HOUR = { d1: "6 to 9 am", d2: "9 am to noon", d3: "noon to 3 pm", d4: "3 to 6 pm", n1: "6 to 9 pm", n2: "9 pm to midnight", n3: "midnight to 3 am", n4: "3 to 6 am" };
  // the hour, weather and place a title names, in words
  const GM_TIME = { sunrise: "sunrise", dawn: "first light", morning: "morning", noon: "broad daylight", gold: "golden hour", dusk: "dusk", moon: "moonlight", night: "night" };
  const GM_WEATHER = { clear: "a clear sky", rain: "rain", overcast: "low cloud", mist: "mist", breeze: "a breeze", spring: "spring blossom" };
  const GM_AT = { sea: "by the sea", river: "by a river", hills: "in the mountains", flowers: "among flowers", village: "through a village", town: "through the town", farm: "through farmland", mustard: "through mustard fields", desert: "across dry country", prairie: "across the prairie", forest: "through forest", temple: "past temples", taj: "past the Taj Mahal", bombay: "through Bombay" };
  const GM_AIR = [[/pathos|renunciation|grave|serious/, "overcast"], [/longing|devotional|seren|meditative|tender/, "mist"], [/joy|cheerful|playful|passionate|heroic|restless/, "breeze"], [/romantic/, "clear"]];
  async function gemsData() {
    if (GM.data) return GM.data;
    const lens = await shard("canon/atlas/lenses/gems.json"), raw = lens.gems || []; GM.ragas = lens.ragas || {};
    const W = L().waves, now = new Date().getFullYear();
    const span = id => ((W[id].end || now) - W[id].start);
    // one song tagged in several canons (its singer's, composer's and lyricist's) is one gem: the build joins its tags
    // (`j`, the song's number) and gives them the same title, year, film and credits (gemfacts.py)
    const songs = [], keyed = new Map();
    for (const g of raw) {
      const j = g.j ?? `${g.canon}:${g.unit}`, was = keyed.get(j);
      if (!was) { const o = { ...g, tags: [g] }; songs.push(o); keyed.set(j, o); continue; }
      was.tags.push(g);
      if (!was.a && g.a) Object.assign(was, { a: g.a, ap: g.ap });
      if (g.e && !/youtube/.test(was.e || "")) was.e = g.e;
      if (!was.v && g.v) was.v = g.v;
      if (was.reg && !g.reg) Object.assign(was, { reg: null, canon: g.canon, unit: g.unit });
      was.rare = was.rare || g.rare;
      for (const f of ["p", "g", "w", "r"]) was[f] = [...new Set([...(was[f] || []), ...(g[f] || [])])];
    }
    const slugs = GM.slugs = new Map(Object.entries(A.d.canons).map(([slug, c]) => [c.name, slug]));
    const gems = songs.map((g, i) => {
      const ws = (g.w || []).filter(w => W[w]);
      // the gem's own wave: the narrowest it sits in (the sharpest picture of its time), a music wave on a tie
      const pw = ws.sort((a, b) => span(a) - span(b) || (isMusic(b) ? 1 : 0) - (isMusic(a) ? 1 : 0))[0] || "~";
      const h = hueOf(g.canon + ":" + g.unit), home = (A.d.canons[g.canon] || {}).home || {};
      const yr = Number.isInteger(g.year) && g.year > 1800 ? g.year : null;
      const yt = /^https:\/\/www\.youtube-nocookie\.com\/embed\/[\w-]{11}$/.test(g.e || "") ? g.e : "";
      // the song's own city where a tag names one, else its country, else the maestro's home
      const ps = g.p || [], place = ps.find(p => (L().places[p] || {}).parent && !["ind", "usa", "gbr", "pak"].includes(p)) || ps[0] || home.city || home.place || "";
      const cr = { by: g.by || [], cm: g.cm || [], ly: g.ly || [], more: !!g.more };
      return { ...g, ...cr, i, pw, yr, yt, v: yt ? `https://www.youtube.com/watch?v=${yt.slice(-11)}` : g.v, place, country: ps.length ? countryOf(place) : home.place || "", at: (yr || 0) + .15 + (h % 70) / 100, h,
        who: gemWho(cr) || canonName(g.canon) };
    });
    const lines = [...new Set(gems.map(g => g.pw))].map(id => {
      const all = gems.filter(g => g.pw === id && g.yr).sort((a, b) => a.at - b.at), w = W[id];
      return { id, all, name: w ? w.name : "Beyond the waves", start: w ? w.start : 9999, end: w ? w.end : null, hue: w ? hueOf(id) : 250, music: !!w && isMusic(id) };
    }).filter(l => l.all.length).sort((a, b) => a.start - b.start || b.all.length - a.all.length);
    return (GM.data = { gems, lines, tags: raw.length });
  }
  const countryOf = p => { let x = L().places[p], id = p; for (let i = 0; i < 6 && x && x.parent && L().places[x.parent] && x.kind !== "country"; i++) { id = x.parent; x = L().places[id]; } return id; };
  // who sings it, then who composed and wrote it; a name with a canon here leads to its page
  const gemAll = (ns, more, f = x => x) => ns.map(f).join(", ").replace(/, (?=[^,]*$)/, more ? ", " : " and ") + (more ? " and others" : "");
  const gemWho = g => g.by.length ? gemAll(g.by, g.more) : g.cm.length ? gemAll(g.cm) : "";
  // who made it: one line where the same people wrote the music and the words
  const gemMade = (g, link) => {
    if (g.cm.length && g.cm.join("|") === g.ly.join("|")) return ` · music and words ${gemAll(g.cm, 0, link)}`;
    return (g.by.length && g.cm.length ? ` · music ${gemAll(g.cm, 0, link)}` : "") + (g.ly.length ? ` · words ${gemAll(g.ly, 0, link)}` : "");
  };
  const gemOn = g => (!GM.rare || g.rare) && (!GM.canon || g.tags.some(t => t.canon === GM.canon));
  const gemPlays = g => !!(g.a || g.yt);
  const gemHref = g => g.reg ? (g.film && g.decade ? `#atlas/film/${g.reg}/${g.decade}/${g.film}` : "") : `#atlas/song/${g.canon}/${g.unit}`;
  const gemYears = l => l.id === "~" ? "" : `${l.start}–${l.end || "now"}`;
  const gemStops = l => { const on = l.all.filter(gemOn), p = on.filter(gemPlays); return p.length ? p : on; };
  // which window a song looks out of: the reader's choice, else the song's own seat (RIDE.seats), given out line by line
  // in the order the ride stops, first to the songs that play, since the ride passes the others by
  const gemRide = g => GM.win === "own" || !g.seat ? RIDE.of(g.pw, g.country) : GM.win || g.seat.ride;
  function gemSeats(G) {
    if (G.seated) return; G.seated = true;
    for (const l of G.lines) for (const some of [l.all.filter(gemPlays), l.all.filter(g => !gemPlays(g))])
      RIDE.seats(some.map(g => ({ wave: g.pw, country: g.country, year: g.yr, place: g.place, genres: g.g || [], at: (g.s || {}).at, asks: g.o }))).forEach((x, i) => { some[i].seat = x; });
  }
  // why a song has left its wave's own window, said in a few words
  const GM_WINDOW = { home: "An apartment window", jet: "An airplane window", taxi: "A taxi", hills: "The hill road", byroad: "The country bus" };
  const gemWhy = g => { const x = g.seat; if (GM.win || !x || !x.by || x.by === "road") return ""; const q = ((x.by === "film" || (g.o || {}).w) ? g.o : g.s || {}).q || []; return `${GM_WINDOW[x.ride] || RIDE.RIDES[x.ride].name}: ${x.by === "mood" ? x.why : `${x.by === "film" ? `the film is ${esc(g.c)}` : `the title says ${q.map(w => `<i>${esc(w)}</i>`).join(", ")}`}`}`; };
  // At the apartment's window the day goes by while a song plays, from the milkman's round to the moonlit street,
  // unless the song's title or its raga names an hour, which then holds.
  const GM_DAY = [[0, "dawn"], [.1, "sunrise"], [.22, "morning"], [.4, "noon"], [.55, "gold"], [.7, "dusk"], [.86, "moon"]];
  const GM_NIGHT = ["filmi-lori", "theme-moon", "theme-haunting", "filmi-mujra", "filmi-qawwali", "qawwali"];  // these keep their own hour
  const gemDays = g => gemPlays(g) && gemRide(g) === "home" && !(g.s || {}).t && !(gemRaga(g) || {}).time && !(g.g || []).some(t => GM_NIGHT.includes(t));
  const gemTitle = g => String(g.title || "").replace(/[\s.…]+$/, "");
  // a dark night only where there are lights to see; out in the country the moon is up
  const gemRaga = g => { const n = (g.r || []).find(r => (GM.ragas[r] || {}).time || (GM.ragas[r] || {}).season) || (g.r || [])[0]; return n ? { n, ...GM.ragas[n] } : null; };
  // what the title itself says of the hour, the weather and the place comes first (title_scenes.tsv), then the raga, then its mood
  const gemAir = g => { if ((g.s || {}).x) return g.s.x; const r = gemRaga(g); if (!r) return ""; if (r.season === "monsoon") return "rain"; if (r.season === "spring") return "spring"; const first = String(r.mood || "").split(/[,;]/)[0]; return (GM_AIR.find(([re]) => re.test(first)) || [0, ""])[1]; };
  const gemGuess = g => { const b = (g.g || []).map(t => GM_PACE[t]).filter(Boolean); return b.length ? b.reduce((x, y) => x + y) / b.length : 0; };
  const gemPace = bpm => Math.max(.5, Math.min(1.8, bpm / 96));
  const gemSky = (g, ride) => { if (ride === "home" && gemDays(g)) return "dawn"; const t = (g.s || {}).t; if (t) return t === "night" && !["taxi", "metro", "highway", "local", "home"].includes(ride) ? "moon" : t; const raga = gemRaga(g); if (raga && raga.time) return GM_PRAHAR[raga.time]; for (const t of g.g || []) if (GM_MOOD[t] && ride !== "local") { const m = GM_MOOD[t][g.h % GM_MOOD[t].length]; return m === "night" && !["taxi", "metro", "highway"].includes(ride) ? "moon" : m; } const T = RIDE.RIDES[ride].tods; return T[g.h % T.length]; };
  // the other windows a line's songs look out of, most songs first
  const gemElse = l => { if (l.id === "~" || GM.win) return ""; const n = {}; for (const g of l.all) if (g.seat && g.seat.by && g.seat.by !== "road") n[g.seat.ride] = (n[g.seat.ride] || 0) + 1; const own = l.all.map(g => RIDE.of(l.id, g.country)); const w = Object.keys(n).filter(r => !own.includes(r)).sort((a, b) => n[b] - n[a]); return w.length ? `; ${w.map(r => `${n[r]} ${RIDE.RIDES[r].seat}`).join(", ")}` : ""; };
  let rideLoad = null;
  const loadRide = () => rideLoad ??= Promise.all(["views.js", "ride.js", "tempo.js", "folk.js"].map(src => new Promise((ok, no) => { const s = document.createElement("script"); s.src = src; s.onload = ok; s.onerror = () => { rideLoad = null; no(new Error("Could not load the ride.")); }; document.head.appendChild(s); })));
  async function gemsPage() {
    const [G] = await Promise.all([gemsData(), loadRide()]); gemSeats(G);
    const n = G.gems.length, rare = G.gems.filter(g => g.rare).length, play = G.gems.filter(gemPlays).length, canons = [...new Set(G.gems.flatMap(g => g.tags.map(t => t.canon)))];
    const opts = canons.map(c => [c, A.d.canons[c] ? canonName(c) : regName(c) + " songs"]).sort((a, b) => a[1].localeCompare(b[1]));
    const undated = G.gems.filter(g => !g.yr);
    const row = g => `<li><button type="button" class="gm-row${g.rare ? " rare" : ""}" data-gm="${g.i}"><span class="gm-j" aria-hidden="true">${gemPlays(g) ? "♪" : "·"}</span><span class="t">${esc(gemTitle(g))}</span><span class="m">${esc(g.who)}${g.c ? " · " + esc(g.c) : ""}</span><span class="y mono">${g.rare ? `<span title="Rare gem">◆</span> ` : ""}${g.yr || "—"}</span></button></li>`;
    const ico = d => `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="currentColor" d="${d}"/></svg>`;
    return `<div class="gm-page"><section class="gr" aria-labelledby="gr-h" tabindex="-1">
        <canvas class="gr-scene" aria-hidden="true"></canvas><canvas class="gr-frame" aria-hidden="true"></canvas><canvas class="gr-folk" aria-hidden="true"></canvas>
        <div class="gr-sign" aria-hidden="true" hidden></div>
        <div class="gr-yt${lsGet("gemYtMin") === "1" ? " min" : ""}" hidden><button type="button" class="gr-ytm" data-gr="yt"></button><div class="v"></div></div>
        <div class="gr-start"><span class="k mono">GEMS</span><h1 id="gr-h">The gem ride</h1>
          <p>${fmt(n)} songs tagged as gems, one at a time, each seen from the window of its own wave.</p>
          <button type="button" class="at-btn gr-go" data-gr="start">▶ Start the ride</button></div>
        <div class="gr-sill">
          <div class="gr-now"><span class="gr-yr mono" aria-hidden="true"></span><div class="gr-song" aria-live="polite"></div></div>
          <div class="gr-ctl" role="group" aria-label="Ride controls">
            <button type="button" data-gr="rew" aria-label="Rewind through the years (hold)" title="Hold to go back through the years">${ico("M11.5 12 20 6v12zM3 12l8.5-6v12z")}</button>
            <button type="button" data-gr="prev" aria-label="Previous song" title="Previous song">${ico("M6 6h2.4v12H6zm3.6 6L19 6v12z")}</button>
            <button type="button" class="gr-pp" data-gr="play" aria-label="Play">${ico("M8 5v14l11-7z")}</button>
            <button type="button" data-gr="next" aria-label="Next song" title="Next song">${ico("M15.6 6H18v12h-2.4zM5 6l9.4 6L5 18z")}</button>
            <button type="button" data-gr="ff" aria-label="Fast forward through the years (hold)" title="Hold to go on through the years">${ico("M4 6l8.5 6L4 18zm8.5 0L21 12l-8.5 6z")}</button></div>
          <div class="gr-clock"><span class="mono" data-gr-t></span><input type="range" min="0" max="1000" value="0" aria-label="Position in the song" data-gr-seek><span class="mono" data-gr-d></span><button type="button" class="gr-fs gr-folkb" data-gr="folk"></button><button type="button" class="gr-fs" data-gr="full"></button></div>
          <div class="gr-years"><canvas tabindex="0" role="slider" aria-label="Year on this line"></canvas></div>
          <div class="gr-lines" role="group" aria-label="Change waves">${G.lines.map(l => `<button type="button" data-line="${esc(l.id)}" aria-pressed="false" style="--h:${l.hue}"><i aria-hidden="true"></i><b>${esc(l.name)}</b><span class="mono"></span></button>`).join("")}</div>
        </div></section>
      <div class="at-wrap at-body">
        <div class="gr-tt"><h2>Every stop</h2><div class="gr-filters"><label class="sr" for="gm-win">Window to look out of</label><select id="gm-win"><option value="">The window that suits each song</option><option value="own">Always the wave's own ride</option><option value="jet">Airplane window</option><option value="home">Apartment window</option></select><button type="button" class="at-chip" data-gm-rare aria-pressed="${GM.rare}">◆ Rare gems only</button>
          <label class="sr" for="gm-canon">Whose gems</label><select id="gm-canon"><option value="">Every maestro</option>${opts.map(([c, nm]) => `<option value="${esc(c)}">${esc(nm)}</option>`).join("")}</select>
          <label class="sr" for="gm-q">Find a gem</label><input id="gm-q" type="search" placeholder="Find a gem" autocomplete="off"></div></div>
        <p class="lede">Pick any song to ride with it. ♪ marks the ${fmt(play)} that play here, from the Internet Archive or YouTube; the ride stops at those. ◆ marks the ${fmt(rare)} rare gems: good songs that never became popular.</p>
        <p class="muted small">The scenery is drawn, not filmed. Each wave has its own train, car or bus. A song leaves it when its title or its film names another place to look from (a house or a lane, the sky in the jet age), and now and then for what it is about: a song of waiting stays at an apartment window, where a day goes by as it plays, a dance song of the 1960s flies. The line under the song says why. The scenery follows the wave, the place tagged on the song (for a film song, mostly the city its film was made in), its year and its mood; a raga-based song takes the raga's traditional hour, and its season or mood sets the weather. The speed follows the tempo heard in an Internet Archive recording; a YouTube video's sound cannot be read, so its speed is guessed from the song's genre and mood. The view does not show where a song was recorded or picturised.</p>
        ${G.lines.map(l => `<section class="at-sec gm-sec"><h2>${l.id === "~" ? esc(l.name) : `<a href="#atlas/wave/${esc(l.id)}">${esc(l.name)}</a>`} <span class="mono muted small">${l.id === "~" ? "" : gemYears(l) + " · "}${plural(l.all.length, "gem")}</span></h2><p class="muted small gr-seat">Mostly seen ${esc(RIDE.RIDES[RIDE.of(l.id, l.all[l.all.length >> 1].country)].seat)}${l.id === "~" ? ", or whatever suits the song's part of the world" : ""}${gemElse(l)}.</p>
          <ul class="gm-list">${l.all.map(row).join("")}</ul></section>`).join("")}
        ${undated.length ? section("Gems with no year", `<ul class="gm-list">${undated.map(row).join("")}</ul>`, "gm-nd") : ""}
      </div></div>`;
  }
  const grEl = s => document.querySelector(".gr " + s);
  const clock = s => isFinite(s) ? `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}` : "";
  // ---- the music: one recording at a time, whole
  function gemHush() {
    clearTimeout(GM.timer); GM.timer = 0; GM.token = {}; GM.bpm = 0; if (GM.ear) { GM.ear.stop(); GM.ear = null; }
    if (GM.audio) { GM.audio.pause(); GM.audio.removeAttribute("src"); GM.audio.load(); GM.audio = null; }
    GM.yt = null; const y = grEl(".gr-yt"); if (y) { y.hidden = true; y.querySelector(".v").innerHTML = ""; }
    document.documentElement.classList.remove("at-playing");
  }
  // YouTube's player, or its icon: the same frame drawn small, so the song never breaks off; the choice is kept
  function gemYtSize(min) {
    const box = grEl(".gr-yt"); if (!box) return; if (min == null) min = box.classList.contains("min"); else lsSet("gemYtMin", min ? "1" : "0");
    const b = box.querySelector(".gr-ytm"), say = min ? "Show the YouTube video" : "Minimize the YouTube video to an icon"; box.classList.toggle("min", min); box.querySelector(".v").inert = min; b.title = say; b.setAttribute("aria-label", say);
    b.innerHTML = min ? `<svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><rect x="1" y="4" width="22" height="16" rx="5" fill="#e02020"/><path fill="#fff" d="M10 8.5v7l6-3.5z"/></svg>` : `<span>YouTube</span><svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path fill="currentColor" d="M5 16h14v2.4H5z"/></svg>`;
  }
  // the passengers, on or off: the choice is kept in this browser
  function gemFolk(on, keep) {
    if (GM.folk) GM.folk.S.off = !on; GM.dirty = true; if (keep) lsSet("gemFolkOff", on ? "0" : "1"); const b = grEl(".gr-folkb"); if (!b) return; const say = (on ? "Hide" : "Show") + " the passengers"; b.setAttribute("aria-pressed", on); b.setAttribute("aria-label", "Passengers"); b.title = say + " (P)";
    b.innerHTML = `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><g fill="currentColor"><circle cx="9" cy="8" r="3.6"/><path d="M2.5 19.5c0-4 2.8-6.4 6.5-6.4s6.5 2.4 6.5 6.4z"/><path d="M15 4.8a3.3 3.3 0 0 1 0 6.4zM16.2 13.4c3 .4 5.2 2.6 5.2 6.1h-4z"/></g>${on ? "" : '<path d="M3 3l18 18" stroke="#14101c" stroke-width="5"/><path d="M3 3l18 18" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/>'}</svg>`;
  }
  // the hour outside the apartment, by how far the song has come; where its length is not known, by three minutes
  function gemDay() {
    const g = GM.cur; if (!g || !GM.ride || !gemDays(g)) return; const a = GM.audio, t = a ? a.currentTime : GM.yt ? GM.yt.t : 0, d = a ? a.duration : GM.yt ? GM.yt.d : 0; if (!t) return;
    const k = t / (d > 30 && isFinite(d) ? d : 180), tod = GM_DAY.filter(x => x[0] <= k).pop()[1]; if (GM.ride.turn(tod, 9)) { GM.dirty = true; gemDraw(); }
  }
  function gemMedia(g) {
    gemHush(); const token = GM.token, live = () => GM.token === token && GM.cur === g; GM.src = "";
    const failed = () => { if (!live()) return; if (g.yt && GM.src === "a") return tube(); if (++GM.fails >= 4) { GM.on = false; gemHush(); GM.msg = "The recordings could not be reached just now. The scenery still runs; try again in a while."; gemDraw(); return; } gemNext(1); };
    const silent = () => { GM.src = ""; GM.left = GM_SILENT; const t0 = performance.now(); GM.timer = setTimeout(() => { if (live() && GM.on) gemNext(1); }, GM_SILENT * 1000); GM.t0 = t0; };
    // a recording that never starts (taken down, or its site out of reach) is given up on; a paused ride waits
    const watch = (dead, secs) => { clearTimeout(GM.timer); GM.timer = setTimeout(() => { if (!live() || !dead()) return; if (GM.on && !GM.held) failed(); else watch(dead, secs); }, secs * 1000); };
    const tube = () => {
      GM.src = "y"; const box = grEl(".gr-yt"); if (!box) return;
      box.hidden = false; gemYtSize(); const v = box.querySelector(".v"); v.innerHTML = `<iframe src="${esc(g.yt)}?autoplay=1&playsinline=1&rel=0&enablejsapi=1&origin=${encodeURIComponent(location.origin)}" title="${esc(g.title)} on YouTube" allow="autoplay; encrypted-media; fullscreen" allowfullscreen></iframe>`;
      const f = v.firstChild, y = GM.yt = { f, t: 0, d: 0, state: -1, say: (func, ...args) => f.contentWindow && f.contentWindow.postMessage(JSON.stringify({ event: "command", func, args }), "https://www.youtube-nocookie.com") };
      f.onload = () => { let n = 0; const hello = () => { if (!live() || y.heard || !f.contentWindow || n++ > 20) return; f.contentWindow.postMessage(JSON.stringify({ event: "listening", id: 1, channel: "widget" }), "https://www.youtube-nocookie.com"); setTimeout(hello, 400); }; hello(); };
      y.failed = failed; watch(() => GM.yt === y && y.state < 1 && !y.d, 8);  // a video that is only waiting behind an advert already tells its length
    };
    const canEmbed = /^https?:$/.test(location.protocol) && !/(^|\.)claude(usercontent)?\.(ai|com)$/.test(location.hostname);
    if (g.a && canEmbed) {
      // archive.org lets a page read its sound (CORS), so the tempo can be heard; where that is refused the
      // recording still plays, and the speed stays with the guess
      const start = cors => {
        GM.src = "a"; const a = GM.audio = new Audio(); a.preload = "auto"; a.volume = .85; if (cors) a.crossOrigin = "anonymous";
        a.onplaying = () => { GM.fails = 0; document.documentElement.classList.add("at-playing"); if (cors) gemListen(a, g, live); };
        a.onseeked = () => { if (GM.ear) GM.ear.reset(); };
        a.onended = () => { if (live() && GM.on) gemNext(1); }; a.onerror = () => { if (!live() || GM.audio !== a) return; if (cors) start(false); else failed(); }; a.src = g.a;
        a.play().catch(e => { if (live() && GM.audio === a && e && e.name === "NotAllowedError") { GM.on = false; GM.msg = "Your browser held the music back: press play."; gemDraw(); } });
      };
      start(!!GM.ctx); watch(() => GM.src === "a" && GM.audio && GM.audio.readyState < 2, 15);
    } else if (g.yt && canEmbed) tube(); else silent();
  }
  // hear the tempo: the sound is led through Web Audio only once that is running, so it can never fall silent
  function gemListen(a, g, live) {
    const c = GM.ctx; if (!c || GM.ear || a.dataset.led) return;
    if (c.state !== "running") { c.resume().then(() => { if (live() && GM.audio === a && !a.paused && c.state === "running") gemListen(a, g, live); }).catch(() => {}); return; }
    try { a.dataset.led = "1"; const n = c.createMediaElementSource(a); n.connect(c.destination);
      GM.ear = TEMPO.listen(c, n, { prior: gemGuess(g) || 96, on: bpm => { if (!live() || !GM.ride) return; GM.bpm = bpm; GM.ride.S.bpm = bpm; GM.ride.S.wantPace = gemPace(bpm); gemMood(g); } }); } catch {}
  }
  // the line that says what sets the hour, the weather and the speed
  function gemMood(g) {
    const el = grEl(".gr-mood"); if (!el) return; const r = gemRaga(g), air = gemAir(g), guess = gemGuess(g), out = [], s = g.s;
    const why = gemWhy(g), told = g.seat && g.seat.by === "title" && !GM.win, at = s && s.at && !(told && s.at === "town") && gemRide(g) !== "jet" ? gemRide(g) === "home" && s.at === "town" ? "a street in town" : GM_AT[s.at] : "";
    if (why) out.push(why); if (s && (s.t || s.x || at)) out.push(`The title says ${s.q.map(q => `<i>${esc(q)}</i>`).join(", ")}: ${[GM_TIME[s.t], GM_WEATHER[s.x], at].filter(Boolean).join(", ")}`);
    if (r) out.push(`<a href="${esc(ragaHref(r.n))}">Raga ${esc(r.n)}</a>${r.time && !(s && s.t) ? `, sung ${GM_HOUR[r.time]}` : ""}${air && !(s && s.x) ? `: ${esc(RIDE.WX_NAME[air])}` : ""}`);
    if (gemRide(g) === "home") { if (gemDays(g)) out.push("the day goes by outside as the song plays"); } else if (gemRide(g) === "jet") {} else out.push(GM.bpm ? `about ${Math.round(GM.bpm)} beats a minute, heard as it plays` : guess ? `${guess < 86 ? "a slow" : guess > 108 ? "a quick" : "a middling"} pace, guessed from its mood` : "an even pace");
    el.innerHTML = out.join(" · "); el.title = el.textContent;
  }
  addEventListener("message", ev => {
    const y = GM.yt; if (!y || ev.source !== y.f.contentWindow || !/^https:\/\/www\.youtube(-nocookie)?\.com$/.test(ev.origin)) return;
    let m; try { m = JSON.parse(ev.data); } catch { return; } if (!y.heard) { y.heard = true; y.say("addEventListener", "onStateChange"); y.say("addEventListener", "onError"); }
    if (m.event === "onError") return y.failed();
    const i = m.info || {}; if (typeof i.currentTime === "number") y.t = i.currentTime; if (i.duration) y.d = i.duration;
    const s = m.event === "onStateChange" ? m.info : i.playerState; if (typeof s !== "number" || s === y.state) return;
    const was = y.state; y.state = s; if (GM.held || GM.run) return;
    if (s === 1) { GM.fails = 0; if (!GM.on) { GM.on = true; gemDraw(); } } else if (s === 2 && was === 1 && GM.on) { GM.on = false; gemDraw(); } else if (s === 0 && GM.on) gemNext(1);
  });
  function gemPause(p) { const a = GM.audio; if (a) p ? a.pause() : a.play().catch(() => {}); if (GM.yt) GM.yt.say(p ? "pauseVideo" : "playVideo"); if (!a && !GM.yt) { clearTimeout(GM.timer); if (!p && GM.cur) gemMedia(GM.cur); } }
  // ---- the ride: which song, which line, which year
  function gemGo(g, on = GM.on, auto = false) {
    const G = GM.data; GM.cur = g; GM.msg = ""; GM.on = on; GM.line = G.lines.find(l => l.id === g.pw) || GM.line || G.lines[0]; GM.year = g.yr ? g.at : (GM.line.all[0] || {}).at;
    if (GM.ride) { const ride = gemRide(g); GM.ride.set({ ride, year: g.yr || 1960, place: g.place, land: g.country, tod: gemSky(g, ride), weather: gemAir(g), to: (g.s || {}).at, pace: gemPace(gemGuess(g) || 96), seed: g.h, auto }); GM.folk.set({ ride, year: g.yr || 1960, place: g.place, seed: g.h }); GM.dirty = true; }
    if (on) { if (typeof soundStop === "function") soundStop(); if (D.cur) { D.cur = null; drawDock(); } gemMedia(g); gemSign(g); } else gemHush();
    gemDraw();
  }
  // the ride goes on by itself, unless `hand` says that someone pressed a button
  function gemNext(d, hand) {
    const G = GM.data, stops = gemStops(GM.line), at = GM.cur ? GM.cur.at : GM.year, n = d > 0 ? stops.find(g => g.at > at) : stops.filter(g => g.at < at).pop();
    if (n) return gemGo(n, GM.on, !hand);
    // the end of this line: change for the next one that has a stop
    const i = G.lines.indexOf(GM.line);
    for (let k = 1; k <= G.lines.length; k++) { const s = gemStops(G.lines[(i + d * k + G.lines.length * 2) % G.lines.length]); if (s.length && (s.some(gemPlays) || d < 0)) return gemGo(d > 0 ? s[0] : s[s.length - 1], GM.on, !hand); }
  }
  function gemLand() { const s = gemStops(GM.line); if (s.length) gemGo(s.reduce((a, g) => Math.abs(g.at - GM.year) < Math.abs(a.at - GM.year) ? g : a)); }
  // the station sign that comes past as a song begins
  function gemSign(g) { const el = grEl(".gr-sign"); if (!el) return; el.hidden = true; void el.offsetWidth; el.dataset.style = RIDE.RIDES[gemRide(g)].sign || "in"; el.innerHTML = `<b>${esc(gemTitle(g))}</b><span>${[g.yr, g.c && g.c.length < 40 ? esc(g.c) : ""].filter(Boolean).join(" · ")}</span>`; el.hidden = false; clearTimeout(GM.signT); GM.signT = setTimeout(() => { el.hidden = true; }, 6500); el.style.animationDuration = GM.src ? "" : GM_SILENT - .3 + "s"; }
  function gemDraw() {
    const g = GM.cur, box = grEl(".gr-song"); if (!box || !g) return;
    const R = RIDE.RIDES[gemRide(g)], href = gemHref(g), pl = L().places[g.place];
    const none = !gemPlays(g), link = n => GM.slugs.has(n) ? `<a href="#atlas/maestro/${esc(GM.slugs.get(n))}">${esc(n)}</a>` : esc(n), who = g.by.length ? gemAll(g.by, g.more, link) : g.cm.length ? gemAll(g.cm, 0, link) : link(g.who);
    box.innerHTML = `<b class="gr-title" title="${esc(gemTitle(g))}">${href ? `<a href="${esc(href)}">${esc(gemTitle(g))}</a>` : esc(gemTitle(g))}</b><span class="gr-who">${g.rare ? `<span class="gr-rare">◆ Rare gem</span> ` : ""}${who}${g.c ? ` · ${esc(g.c)}` : ""}${gemMade(g, link)}</span>
      <span class="gr-way">${GM.msg ? `<strong>${esc(GM.msg)}</strong>` : none ? `<strong>No recording to play here, so the ride moves on in a few seconds.</strong>` : `${esc(R.name)}${pl ? " · " + esc(pl.name) : ""} · ${esc(RIDE.TOD_NAME[GM.ride ? GM.ride.S.tod : gemSky(g, gemRide(g))])}`}${g.a ? (g.ap ? ` · <a href="${esc(g.ap)}" target="_blank" rel="noopener noreferrer">Internet Archive ↗</a>` : "") : g.v ? ` · <a href="${esc(g.v)}" target="_blank" rel="noopener noreferrer">YouTube ↗</a>${g.tk ? ` (${esc(g.tk)})` : ""}` : ""}</span><span class="gr-way gr-mood"></span>`; gemMood(g);
    const pp = grEl(".gr-pp"); pp.setAttribute("aria-label", GM.on ? "Pause" : "Play"); pp.querySelector("path").setAttribute("d", GM.on ? "M7 5h3.6v14H7zm6.4 0H17v14h-3.6z" : "M8 5v14l11-7z");
    grEl(".gr-start").hidden = GM.begun;
    document.querySelectorAll(".gr-lines button").forEach(b => { const l = GM.data.lines.find(x => x.id === b.dataset.line), on = l.all.filter(gemOn), p = on.filter(gemPlays).length, me = l === GM.line; b.disabled = !on.length; b.querySelector("span").textContent = `${gemYears(l) ? gemYears(l) + " · " : ""}${p ? "♪ " + fmt(p) : on.length ? "silent" : "none"}`; if ((b.getAttribute("aria-pressed") === "true") !== me) { b.setAttribute("aria-pressed", me); if (me) { const s = b.parentNode; s.scrollTo({ left: b.offsetLeft - s.clientWidth / 2 + b.offsetWidth / 2, behavior: motionOK() ? "smooth" : "auto" }); } } });
    document.querySelectorAll(".gm-row").forEach(b => b.classList.toggle("now", +b.dataset.gm === g.i));
  }
  function wireGems(main) {
    const G = GM.data, root = main.querySelector(".gr"); if (!G || !root) return;
    const sc = root.querySelector(".gr-scene"), fr = root.querySelector(".gr-frame"), sill = root.querySelector(".gr-sill"), yc = root.querySelector(".gr-years canvas"), yx = yc.getContext("2d"), yr = root.querySelector(".gr-yr"), seek = root.querySelector("[data-gr-seek]"), tEl = root.querySelector("[data-gr-t]"), dEl = root.querySelector("[data-gr-d]");
    gemHush(); GM.on = false; GM.run = 0; GM.held = false; GM.ride = RIDE.create(sc, fr); GM.folk = FOLK.create(root.querySelector(".gr-folk"), GM.ride, sc); GM.last = 0; const still = GM.ride.S.still = !motionOK(); gemFolk(lsGet("gemFolkOff") !== "1");
    if (!GM.cur || !gemOn(GM.cur)) { const l = G.lines.reduce((a, b) => gemStops(b).filter(gemPlays).length > gemStops(a).filter(gemPlays).length ? b : a); GM.cur = gemStops(l)[0] || G.gems[0]; }
    const full = () => root.classList.contains("full");
    const size = () => { const w = root.clientWidth, h = root.clientHeight; if (!w || !h) return; const sh = full() ? Math.round(Math.min(48, h * .06)) : sill.offsetHeight; GM.ride.resize(w, h, sh); GM.folk.resize(w, h, sh); root.style.setProperty("--sill", sh + "px"); const d = Math.min(2, devicePixelRatio || 1); yc.width = yc.clientWidth * d; yc.height = yc.clientHeight * d; GM.dirty = true; };
    gemGo(GM.cur, false); size(); new ResizeObserver(size).observe(root); new ResizeObserver(size).observe(sill);
    // the years on this line: a mark for every song, taller where it plays, gold where it is rare
    const range = () => { const a = GM.line.all; return [a[0].yr - .4, a[a.length - 1].yr + 1.4]; };
    const X = (y, w, [a, b]) => 10 + (y - a) / (b - a) * (w - 20);
    function years() {
      const d = Math.min(2, devicePixelRatio || 1), w = yc.width / d, h = yc.height / d, r = range(), F = getComputedStyle(document.body); if (!w) return; yx.setTransform(d, 0, 0, d, 0, 0); yx.clearRect(0, 0, w, h);
      const base = h - 17; yx.fillStyle = `hsl(${GM.line.hue} 70% 66%)`; yx.fillRect(10, base, w - 20, 3);
      const n = r[1] - r[0], step = [1, 2, 5, 10].find(s => (w - 20) / n * s > 44) || 20; yx.font = "11px " + F.getPropertyValue("--f-mono"); yx.textAlign = "center"; yx.textBaseline = "alphabetic"; yx.fillStyle = "rgba(235,230,245,.78)";
      for (let y = Math.ceil(r[0] / step) * step; y < r[1]; y += step) { const x = X(y + .5, w, r); if (x > 16 && x < w - 16) yx.fillText(String(y), x, h - 2); }
      const stops = new Set(gemStops(GM.line)); for (const g of GM.line.all) { if (!gemOn(g)) continue; const s = stops.has(g), hh = s ? base - 5 : (base - 5) * .42; yx.fillStyle = g.rare ? `rgba(244,196,92,${s ? .95 : .5})` : `rgba(226,220,245,${s ? .72 : .26})`; yx.fillRect(X(g.at, w, r) - .8, base - hh, 1.6, hh); }
      const x = X(Math.max(r[0], Math.min(r[1], GM.year)), w, r); yx.fillStyle = "#fff"; yx.fillRect(x - 1.5, 0, 3, base + 3); yx.beginPath(); yx.arc(x, base + 1.5, 6.5, 0, 7); yx.fill(); yx.fillStyle = `hsl(${GM.line.hue} 80% 40%)`; yx.beginPath(); yx.arc(x, base + 1.5, 3, 0, 7); yx.fill();
      yc.setAttribute("aria-valuemin", Math.ceil(r[0])); yc.setAttribute("aria-valuemax", Math.floor(r[1] - .4)); yc.setAttribute("aria-valuenow", Math.floor(GM.year)); yc.setAttribute("aria-valuetext", `${Math.floor(GM.year)}, ${GM.line.name}`);
    }
    // running through the years: the ride speeds up, the year counts, the light of the day races round
    const TODS = ["dawn", "morning", "gold", "dusk", "moon"];
    const hold = d => { if (!GM.held) { GM.held = true; GM.wasOn = GM.on; gemPause(true); root.classList.add("run"); const s = root.querySelector(".gr-sign"); s.hidden = true; } GM.run = d; GM.runT = 0; GM.y0 = Math.floor(GM.year); };
    const release = () => { if (!GM.held) return; GM.held = false; GM.run = 0; root.classList.remove("run"); GM.ride.S.warp = 1; if (GM.wasOn && GM.begun) GM.on = true; gemLand(); };
    GM.release = release;
    function advance(dt) {
      GM.runT += dt; const v = GM.run * Math.min(7, 1.4 + GM.runT * 1.5); GM.year += v * dt; let r = range();
      if (GM.year > r[1] || GM.year < r[0]) { const i = G.lines.indexOf(GM.line); for (let k = 1; k <= G.lines.length; k++) { const l = G.lines[(i + GM.run * k + G.lines.length * 2) % G.lines.length]; if (gemStops(l).length) { GM.line = l; break; } } r = range(); GM.year = GM.run > 0 ? r[0] + .5 : r[1] - .5; const g = gemStops(GM.line)[0], ride = gemRide(g); GM.cur = GM.run > 0 ? g : gemStops(GM.line).pop(); GM.ride.set({ ride, year: GM.year, place: g.place, land: g.country, tod: TODS[2], cut: true }); GM.folk.set({ ride, year: GM.year, place: g.place, seed: g.h }); gemDraw(); GM.y0 = Math.floor(GM.year); GM.runT = Math.min(GM.runT, 1); }
      const y = Math.floor(GM.year); if (y !== GM.y0) { GM.y0 = y; GM.ride.setYear(y); }
      GM.ride.S.warp = GM.run * Math.min(9, 2 + GM.runT * 4);
    }
    function frame(now) {
      if (!root.isConnected) { cancelAnimationFrame(GM.raf); GM.raf = 0; gemHush(); GM.on = false; GM.held = false; GM.run = 0; GM.unfull(); GM.ride.destroy(); GM.ride = null; return; }
      GM.raf = requestAnimationFrame(frame);
      const dt = GM.last ? Math.min(.25, (now - GM.last) / 1000) : 0; GM.last = now;
      if (GM.on && D.cur) { GM.on = false; gemPause(true); gemDraw(); }  // a film or video in the dock wins
      if (GM.run) { advance(dt); GM.dirty = true; }
      else if (GM.on && now - (GM.dayT || 0) > 500) { GM.dayT = now; gemDay(); }
      GM.ride.S.want = GM.on ? 1 : GM.begun ? 0 : .7;
      const seen = root.getBoundingClientRect().bottom > 0;
      if (seen && (!still || GM.dirty)) { GM.ride.frame(dt); GM.folk.frame(dt); }
      const y = String(GM.cur && !GM.cur.yr && !GM.held ? "—" : Math.floor(GM.year)); if (yr.textContent !== y) yr.textContent = y;
      if (GM.dirty || GM.line !== GM.drawn) { years(); GM.drawn = GM.line; } GM.dirty = false;
      if (now - (GM.tick || 0) > 250) { GM.tick = now; const a = GM.audio, t = a ? a.currentTime : GM.yt ? GM.yt.t : 0, d = a ? a.duration : GM.yt ? GM.yt.d : 0, ok = d > 0 && isFinite(d); seek.disabled = !ok; if (ok && !GM.seeking) { seek.value = Math.round(t / d * 1000); seek.style.setProperty("--p", (t / d * 100).toFixed(1) + "%"); seek.setAttribute("aria-valuetext", `${clock(t)} of ${clock(d)}`); } else if (!ok) { seek.value = 0; seek.style.setProperty("--p", "0%"); } tEl.textContent = ok ? clock(t) : GM.on && GM.src ? "…" : ""; dEl.textContent = ok ? clock(d) : ""; }
    }
    cancelAnimationFrame(GM.raf); GM.raf = requestAnimationFrame(frame);
    seek.oninput = () => { GM.seeking = true; seek.style.setProperty("--p", seek.value / 10 + "%"); }; seek.onchange = () => { GM.seeking = false; const k = seek.value / 1000; if (GM.audio && isFinite(GM.audio.duration)) GM.audio.currentTime = k * GM.audio.duration; if (GM.yt && GM.yt.d) GM.yt.say("seekTo", k * GM.yt.d, true); };
    const wake = () => { try { GM.ctx ??= new (window.AudioContext || window.webkitAudioContext)(); if (GM.ctx.state === "suspended") GM.ctx.resume().catch(() => {}); } catch { GM.ctx = null; } };
    root.addEventListener("pointerdown", wake); root.addEventListener("keydown", wake); main.querySelector(".at-body").addEventListener("pointerdown", wake);
    const toggle = () => { wake(); if (!GM.begun || !GM.on) { const first = !GM.begun; GM.begun = true; GM.fails = 0; if (first || (!GM.audio && !GM.yt)) gemGo(GM.cur, true); else { GM.on = true; GM.msg = ""; if (typeof soundStop === "function") soundStop(); if (D.cur) { D.cur = null; drawDock(); } gemPause(false); gemDraw(); } if (first && innerWidth <= 900) root.scrollIntoView({ behavior: motionOK() ? "smooth" : "auto", block: "start" }); } else { GM.on = false; gemPause(true); gemDraw(); } };
    const skip = d => { const on = GM.on; GM.begun = GM.begun || on; GM.fails = 0; gemNext(d, true); };
    const yearStep = d => { const y = Math.floor(GM.year), s = gemStops(GM.line), n = d > 0 ? s.find(g => g.yr > y) : s.filter(g => g.yr < y).pop(); if (n) gemGo(d > 0 ? n : s.find(g => g.yr === n.yr)); else gemNext(d, true); };
    root.addEventListener("click", ev => { const b = ev.target.closest("[data-gr],[data-line]"); if (!b) return; const k = b.dataset.gr;
      if (b.dataset.line) { const l = G.lines.find(x => x.id === b.dataset.line), s = gemStops(l); if (l !== GM.line && s.length) gemGo(s.find(g => g.at >= GM.year) && l.start <= GM.year ? s.find(g => g.at >= GM.year) : s[0]); return; }
      if (k === "full") goFull(); else if (k === "folk") gemFolk(GM.folk.S.off, true); else if (k === "start" || k === "play") { toggle(); if (k === "start") root.querySelector(".gr-pp").focus({ preventScroll: true }); } else if (k === "yt") gemYtSize(!grEl(".gr-yt").classList.contains("min")); else if (k === "prev") skip(-1); else if (k === "next") skip(1); else if ((k === "ff" || k === "rew") && ev.detail === 0) yearStep(k === "ff" ? 1 : -1); });
    for (const [k, d] of [["ff", 1], ["rew", -1]]) { const b = root.querySelector(`[data-gr="${k}"]`); let t0 = 0; b.addEventListener("pointerdown", ev => { if (ev.button) return; b.setPointerCapture(ev.pointerId); t0 = performance.now(); hold(d); }); const up = () => { if (!t0) return; const tap = performance.now() - t0 < 260; t0 = 0; if (tap) { GM.held = false; GM.run = 0; root.classList.remove("run"); GM.ride.S.warp = 1; if (GM.wasOn) GM.on = true; yearStep(d); } else release(); }; b.addEventListener("pointerup", up); b.addEventListener("pointercancel", up); b.addEventListener("contextmenu", ev => ev.preventDefault()); }
    // dragging along the years
    const yearAt = ev => { const b = yc.getBoundingClientRect(), r = range(); return Math.max(r[0], Math.min(r[1], r[0] + (ev.clientX - b.left - 10) / (b.width - 20) * (r[1] - r[0]))); };
    let drag = null; yc.addEventListener("pointerdown", ev => { if (ev.button) return; yc.setPointerCapture(ev.pointerId); drag = { x: ev.clientX }; hold(0); GM.year = yearAt(ev); GM.dirty = true; });
    yc.addEventListener("pointermove", ev => { if (!drag) return; const y = yearAt(ev), d = y - GM.year; GM.year = y; GM.ride.setYear(Math.floor(y)); GM.ride.S.warp = Math.max(-9, Math.min(9, d * 40)); GM.ride.S.want = 1; GM.dirty = true; clearTimeout(GM.dragT); GM.dragT = setTimeout(() => { if (drag && GM.ride) GM.ride.S.warp = .3; }, 120); });
    const drop = () => { if (drag) { drag = null; release(); } }; yc.addEventListener("pointerup", drop); yc.addEventListener("pointercancel", drop);
    yc.addEventListener("keydown", ev => { const d = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[ev.key]; if (d) { ev.preventDefault(); ev.stopPropagation(); yearStep(d); } else if (ev.key === "Home" || ev.key === "End") { ev.preventDefault(); const s = gemStops(GM.line); gemGo(ev.key === "Home" ? s[0] : s[s.length - 1]); } });
    // keys anywhere on the ride: space plays, arrows step songs, held with Shift they run the years
    root.addEventListener("keydown", ev => { if (/^(INPUT|SELECT)$/.test(ev.target.tagName)) return; const d = { ArrowRight: 1, ArrowLeft: -1 }[ev.key]; if (d && ev.shiftKey) { ev.preventDefault(); if (!GM.held) hold(d); } else if (d) { ev.preventDefault(); if (!ev.repeat) skip(d); } });
    root.addEventListener("keyup", ev => { if (GM.run && (ev.key === "Shift" || /^Arrow/.test(ev.key))) release(); });
    // full screen: the window fills the screen and the controls lie over it, leaving after a few still seconds of a ride.
    // Where a browser has no full screen of its own for a page's part (iPhones, some frames), the ride fills the tab.
    const doc = document, fsNow = () => (doc.fullscreenElement || doc.webkitFullscreenElement) === root, fsB = root.querySelector('[data-gr="full"]'), HOVER = matchMedia("(hover: hover)");
    let restT = 0, lock = null;
    const rouse = () => { clearTimeout(restT); root.classList.remove("rest"); if (full()) restT = setTimeout(() => { if (!full()) return; if (!GM.on || GM.held || GM.seeking || (HOVER.matches && sill.matches(":hover"))) rouse(); else root.classList.add("rest"); }, 3500); };
    const awake = async () => { if (!full() || lock || doc.hidden || !navigator.wakeLock) return; try { const l = await navigator.wakeLock.request("screen"); if (!full() || lock) return l.release(); lock = l; l.addEventListener("release", () => { if (lock === l) lock = null; }); } catch { /* the screen may sleep */ } };
    const setFull = on => {
      const left = full() && !on && root.isConnected;
      root.classList.toggle("full", on); doc.documentElement.classList.toggle("gr-full", on); const say = on ? "Leave full screen" : "Full screen"; fsB.setAttribute("aria-label", say); fsB.title = say + " (F)";
      fsB.innerHTML = `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2.2" d="${on ? "M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" : "M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"}"/></svg>`;
      if (left && root.getBoundingClientRect().top < 0) root.scrollIntoView({ block: "start" });
      rouse(); if (on) awake(); else if (lock) { lock.release().catch(() => {}); lock = null; }
    };
    const goFull = async () => {
      if (full()) { if (fsNow()) (doc.exitFullscreen || doc.webkitExitFullscreen).call(doc); else setFull(false); return; }
      const ask = root.requestFullscreen || root.webkitRequestFullscreen; setFull(true); if (!root.contains(doc.activeElement)) root.focus({ preventScroll: true });
      if (ask) try { await ask.call(root, { navigationUI: "hide" }); } catch { /* the tab is filled instead */ }
    };
    setFull(false);
    const life = new AbortController(), on = (el, ev, f) => el.addEventListener(ev, f, { signal: life.signal }); GM.unfull = () => { life.abort(); clearTimeout(restT); if (full()) setFull(false); clearTimeout(restT); };
    for (const ev of ["fullscreenchange", "webkitfullscreenchange"]) on(doc, ev, () => { if (fsNow() !== full()) setFull(fsNow()); });
    on(doc, "visibilitychange", awake);
    on(doc, "keydown", ev => {
      if (/^(INPUT|SELECT|TEXTAREA)$/.test(ev.target.tagName) && ev.target.type !== "range") return; if (full()) rouse();
      if (ev.key.toLowerCase() === "f" && !ev.ctrlKey && !ev.metaKey && !ev.altKey && !ev.repeat) { ev.preventDefault(); goFull(); }
      else if (ev.key.toLowerCase() === "p" && !ev.ctrlKey && !ev.metaKey && !ev.altKey && !ev.repeat) { ev.preventDefault(); gemFolk(GM.folk.S.off, true); }
      else if (ev.key === "Escape" && full() && !fsNow()) setFull(false);
      else if (ev.key === " " && full() && !ev.target.closest("button, a")) { ev.preventDefault(); toggle(); }
    });
    root.addEventListener("pointermove", ev => { if (full() && ev.pointerType !== "touch") rouse(); });
    root.addEventListener("focusin", () => { if (full()) rouse(); });
    // a touch on the window brings the controls, another sends them off; a double click on it goes in and out
    root.addEventListener("pointerup", ev => { if (!full()) return; const pane = !ev.target.closest(".gr-sill, .gr-yt, .gr-start"); if (pane && ev.pointerType === "touch" && GM.on && !root.classList.contains("rest")) { clearTimeout(restT); root.classList.add("rest"); } else rouse(); });
    let touch = false; root.addEventListener("pointerdown", ev => { touch = ev.pointerType === "touch"; });
    root.addEventListener("dblclick", ev => { if (!touch && !ev.target.closest(".gr-sill, .gr-yt, .gr-start")) goFull(); });
    // the list below, its filters, and boarding any song from it
    const show = () => { main.querySelectorAll("[data-gm]").forEach(b => { const g = G.gems[+b.dataset.gm]; b.parentNode.hidden = !gemOn(g) || (GM.q && !([g.title, g.who, ...g.cm, ...g.ly, g.c || ""].join(" ")).toLowerCase().includes(GM.q)); }); main.querySelectorAll(".gm-page .gm-sec, .gm-page .at-sec").forEach(s => { if (s.querySelector("[data-gm]")) s.hidden = !s.querySelector("li:not([hidden])"); }); GM.dirty = true; gemDraw(); };
    const rb = main.querySelector("[data-gm-rare]"), sel = main.querySelector("#gm-canon"), win = main.querySelector("#gm-win"), q = main.querySelector("#gm-q"); sel.value = GM.canon; q.value = GM.q;
    rb.onclick = () => { GM.rare = !GM.rare; rb.setAttribute("aria-pressed", GM.rare); show(); }; win.value = GM.win; win.onchange = () => { GM.win = win.value; gemGo(GM.cur); show(); }; sel.onchange = () => { GM.canon = sel.value; show(); }; q.oninput = () => { GM.q = q.value.trim().toLowerCase(); show(); };
    main.querySelector(".gm-page").addEventListener("click", ev => { const b = ev.target.closest("[data-gm]"); if (!b) return; GM.begun = true; GM.fails = 0; gemGo(G.gems[+b.dataset.gm], true); root.scrollIntoView({ behavior: motionOK() ? "smooth" : "auto", block: "start" }); });
    show();
  }

  // ---------------------------------------------------------------- docked player and queue
  // Free films (Commons and archive.org embeds only) play in a dock that stays while you move around the atlas.
  // The queue is this browser's own (localStorage).
  const okEmbed = u => /^https:\/\/(commons\.wikimedia\.org\/wiki\/File:|archive\.org\/embed\/|www\.youtube-nocookie\.com\/embed\/[\w-]{11}$)/.test(u || "");
  const D = { q: (() => { try { return JSON.parse(lsGet("atlasQueue") || "[]").filter(x => okEmbed(x.e)); } catch { return []; } })(), cur: null, open: false };
  const saveQ = () => lsSet("atlasQueue", JSON.stringify(D.q.slice(0, 50)));
  function dockEl() {
    let el = document.getElementById("at-dock");
    if (!el) { el = document.createElement("aside"); el.id = "at-dock"; el.className = "at-dock"; el.setAttribute("aria-label", "Player"); document.body.appendChild(el); el.addEventListener("click", dockClick); }
    return el;
  }
  function drawDock() {
    const el = dockEl();
    if (!D.cur && !D.q.length) { el.hidden = true; el.innerHTML = ""; return; }
    el.hidden = false;
    const frame = el.querySelector("iframe");
    const keep = frame && D.cur && frame.dataset.src === D.cur.e;
    const player = D.cur ? (keep ? frame.outerHTML : `<iframe src="${esc(D.cur.e)}" data-src="${esc(D.cur.e)}" title="${esc(D.cur.t)}" allow="fullscreen; autoplay" allowfullscreen></iframe>`) : "";
    if (keep) { el.querySelector(".at-dockinfo").innerHTML = info(); el.querySelector(".at-dockq").innerHTML = queue(); el.classList.toggle("open", D.open); return; }
    el.classList.toggle("open", D.open);
    el.innerHTML = `<div class="at-dockplayer">${player}</div><div class="at-dockinfo">${info()}</div><ol class="at-dockq">${queue()}</ol>`;
    function info() {
      return `${D.cur ? `<span class="k mono">NOW PLAYING</span><a href="${esc(D.cur.h)}">${esc(D.cur.t)}</a>` : `<span class="k mono">QUEUE</span><span>${plural(D.q.length, "film")}</span>`}
        <span class="at-dockbtns">${D.q.length ? `<button type="button" data-dk="next">Next ▸</button>` : ""}<button type="button" data-dk="open" aria-expanded="${D.open}">${D.open ? "Hide queue" : `Queue (${D.q.length})`}</button><button type="button" data-dk="close" aria-label="Close the player">✕</button></span>`;
    }
    function queue() { return D.q.map((x, i) => `<li><a href="${esc(x.h)}">${esc(x.t)}</a><button type="button" data-dk="play" data-i="${i}">Play</button><button type="button" data-dk="rm" data-i="${i}" aria-label="Remove ${esc(x.t)}">✕</button></li>`).join("") || `<li class="muted">Nothing queued. Add a free film from its page.</li>`; }
  }
  function dockPlay(item) { if (!okEmbed(item.e)) return; soundStop(); D.cur = item; drawDock(); }
  function dockClick(ev) {
    const b = ev.target.closest("[data-dk]"); if (!b) return;
    const k = b.dataset.dk, i = +b.dataset.i;
    if (k === "next") { D.cur = D.q.shift() || null; saveQ(); }
    else if (k === "open") D.open = !D.open;
    else if (k === "close") { D.cur = null; if (!D.q.length) D.open = false; }
    else if (k === "play") { D.cur = D.q.splice(i, 1)[0]; saveQ(); }
    else if (k === "rm") { D.q.splice(i, 1); saveQ(); }
    drawDock();
  }
  document.addEventListener("click", ev => {
    const p = ev.target.closest("[data-dock],[data-queue]"); if (!p) return;
    let item; try { item = JSON.parse(p.dataset.dock || p.dataset.queue); } catch { return; }
    if (!okEmbed(item.e)) return;
    if (p.dataset.dock) dockPlay(item);
    else { if (!D.q.some(x => x.e === item.e)) D.q.push(item); saveQ(); p.textContent = "✓ In the queue"; drawDock(); }
  });
  if (D.q.length) addEventListener("DOMContentLoaded", drawDock);

  // ---------------------------------------------------------------- events
  function search(q) {
    const f = s => String(s || "").toLowerCase();
    q = f(q).trim(); if (q.length < 2) return [];
    const out = [];
    for (const [k, p] of Object.entries(L().places)) if (f(p.name).includes(q)) out.push(["#atlas/place/" + k, p.name, "Place"]);
    for (const [k, g] of Object.entries(L().genres)) if (f(g.name).includes(q) && genreCount(k).some(Boolean)) out.push(["#atlas/genre/" + k, g.name, "Genre"]);
    for (const [k, w] of Object.entries(L().waves)) if (f(w.name).includes(q)) out.push(["#atlas/wave/" + k, w.name, "Wave"]);
    for (const [k, c] of Object.entries(A.d.canons)) if (f(c.name).includes(q)) out.push(["#atlas/maestro/" + k, c.name, "Maestro"]);
    if (q.length > 3 && "how the words changed: lyric words, lyrics".includes(q)) out.push(["#atlas/lens/lyric-words", "How the words changed", "Lens"]);
    if (RG.lens) { for (const r of Object.keys(RG.lens.ragas || {})) if (f(r).includes(q)) out.push([ragaHref(r), r, "Raga"]); } else ragaLens().catch(() => {});
    return out.sort((a, b) => f(a[1]).indexOf(q) - f(b[1]).indexOf(q)).slice(0, 8);
  }
  function wire(main) {
    main.querySelectorAll("[data-by]").forEach(b => b.onclick = () => { A.by = b.dataset.by; lsSet("atlasBy", A.by); main.querySelectorAll("[data-by]").forEach(x => x.setAttribute("aria-pressed", x.dataset.by === A.by)); drawMap(); });
    main.querySelectorAll("[data-ind]").forEach(b => b.onclick = () => { A.ind = b.dataset.ind; render(); main.querySelector(`[data-ind="${A.ind}"]`)?.focus(); });
    main.querySelectorAll("[data-wave]").forEach(b => b.onclick = () => { A.wave = b.dataset.wave; render(); main.querySelector(`[data-wave="${A.wave}"]`)?.focus(); });
    main.querySelectorAll("[data-reg]").forEach(a => a.onclick = () => { const i = S.registers.findIndex(r => r.slug === a.dataset.reg); if (i >= 0 && typeof FS !== "undefined") { FS.ri = i; lsSet("filmReg", a.dataset.reg); } });
    main.querySelectorAll("[data-load-films]").forEach(b => b.onclick = () => loadFilms(b.parentNode));
    main.querySelectorAll("[data-load-wall]").forEach(b => b.onclick = () => loadWall(b.parentNode));
    stagger(main);

    const q = main.querySelector("#at-q"), res = main.querySelector("#at-qres");
    if (q) {
      q.oninput = () => { const r = search(q.value); res.hidden = !r.length; res.innerHTML = r.map(([h, n, k]) => `<a role="option" href="${h}"><span>${esc(n)}</span><span class="muted small">${k}</span></a>`).join(""); };
      q.onkeydown = ev => { if (ev.key === "Enter") { const a = res.querySelector("a"); if (a) location.hash = a.getAttribute("href"); } if (ev.key === "Escape") res.hidden = true; };
    }
    if (main.querySelector("#at-map")) drawMap();
    if (main.querySelector("[data-play-century]")) wireCentury(main);
    fillPeople(main);
    fillWaveShelf(main);
    fillHalls(main);
    main.querySelectorAll("[data-ind-go]").forEach(a => a.addEventListener("click", () => { A.ind = a.dataset.indGo; }));
  }

  return { boot, owns, render, leave, navigate, get ok() { return A.ok; } };
})();
