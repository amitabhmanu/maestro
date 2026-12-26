"use strict";
// The two windows of the gem ride (#atlas/gems) that look on no road or railway: an airliner's, high over land and
// sea (VIEWS.sky), and an apartment's, still above a street whose life follows the hour (VIEWS.street): milkmen,
// sweepers and children on their way to school in the morning, hardly anyone under the midday sun, a market and
// traffic in the evening, and moonlight on an empty street at night. Loaded with ride.js, which calls them with its
// own canvas, light and painting tools (`k`). All of it is drawn by code.
const VIEWS = (() => {
  const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), lerp = (a, b, t) => a + (b - a) * t, ease = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

  // ================================================================ the sky
  // Metres again, but thousands of them: the land is ALT below, drawn a thin row at a time from one map that repeats,
  // and clouds stand at their own depth, so near ones slide by and far ones hardly move.
  const ALT = 5200, MAP = 1024, SPAN = 15000, LAP = 150000, SEA = [62000, 128000];  // of every LAP of the way, this much is sea
  function sky(k) {
    const { ctx, S, css, mix, lite, rng, hash, canvas } = k; let day = null, night = null, puffs = null, tint = "", inked = null;
    // the land from above: fields in all directions, woods, a river, roads, and towns, which are all one sees at night
    function maps() {
      day = canvas(MAP, MAP); night = canvas(MAP, MAP); const d = day.getContext("2d"), n = night.getContext("2d"), r = rng(23), U = MAP; d.fillStyle = "#7d8a55"; d.fillRect(0, 0, U, U);
      const wrap = (c, x, y, R, f) => { for (const a of [-U, 0, U]) for (const b of [-U, 0, U]) if (x + a > -R && x + a < U + R && y + b > -R && y + b < U + R) { c.save(); c.translate(x + a, y + b); f(c); c.restore(); } };
      const FIELD = ["#8f9a58", "#6f8a4a", "#b7a565", "#5f7c45", "#a88f5c", "#93a35f", "#c2b070", "#7d6f4b", "#53703f", "#9c8a55"];
      for (let i = 0; i < 260; i++) { const x = r() * U, y = r() * U, a = Math.floor(r() * 6) * .5 + r() * .12, w = 40 + r() * 70, h = 34 + r() * 60, seed = Math.floor(r() * 1e9); wrap(d, x, y, 90, c => { const q = rng(seed); c.rotate(a); const m = 2 + Math.floor(q() * 3); for (let u = 0; u < m; u++) for (let v = 0; v < 3; v++) { c.fillStyle = css(FIELD[Math.floor(q() * FIELD.length)], .9); c.fillRect(-w / 2 + u * w / m, -h / 2 + v * h / 3, w / m - 1, h / 3 - 1); if (q() < .4) { c.strokeStyle = "rgba(40,46,20,.16)"; c.lineWidth = .8; for (let e = 3; e < w / m; e += 3.4) { c.beginPath(); c.moveTo(-w / 2 + u * w / m + e, -h / 2 + v * h / 3); c.lineTo(-w / 2 + u * w / m + e, -h / 2 + (v + 1) * h / 3); c.stroke(); } } } }); }
      for (let i = 0; i < 34; i++) { const x = r() * U, y = r() * U, R = 14 + r() * 34, seed = Math.floor(r() * 1e9); wrap(d, x, y, 90, c => { const q = rng(seed); for (let e = 0; e < 70; e++) { const a = q() * TAU, l = Math.sqrt(q()) * R; c.fillStyle = css(["#2f4a2c", "#3b5a33", "#4a6a3a"][Math.floor(q() * 3)], .8); c.beginPath(); c.arc(Math.cos(a) * l * 1.6, Math.sin(a) * l, 2 + q() * 4, 0, TAU); c.fill(); } }); }
      const path = (c, w, col, f) => { c.strokeStyle = col; c.lineWidth = w; c.lineCap = c.lineJoin = "round"; for (const b of [-U, 0, U]) { c.beginPath(); for (let x = -20; x <= U + 20; x += 8) c.lineTo(x, f(x) + b); c.stroke(); } };
      const river = x => U * .3 + Math.sin(x / U * TAU) * 90 + Math.sin(x / U * TAU * 3 + 1) * 34 + Math.sin(x / U * TAU * 7) * 9, road = x => U * .72 + Math.sin(x / U * TAU + 2) * 46 + Math.sin(x / U * TAU * 2) * 20;
      path(d, 17, "rgba(214,200,150,.6)", river); path(d, 11, "#5f8f9c", river); path(d, 2.4, "#d8cfb2", road); path(n, 11, "rgba(110,140,190,.22)", river);
      n.globalCompositeOperation = "lighter"; const lampAt = (x, y, a, f = "255,196,112") => { n.fillStyle = `rgba(${f},${a})`; n.fillRect(((x % U) + U) % U, ((y % U) + U) % U, 2.6, 2.2); };
      for (let x = 0; x < U; x += 5) if (r() < .7) lampAt(x, road(x), .8);
      for (let i = 0; i < 15; i++) {
        const big = i < 3, x = r() * U, y = i % 2 ? river(x) + 20 : road(x) + (r() - .5) * 30, R = big ? 62 : 14 + r() * 20, m = big ? 900 : 130; wrap(n, x, y, R * 2, c => { const g = c.createRadialGradient(0, 0, 0, 0, 0, R * 1.5); g.addColorStop(0, `rgba(255,186,104,${big ? .4 : .26})`); g.addColorStop(1, "rgba(255,180,100,0)"); c.fillStyle = g; c.fillRect(-R * 1.5, -R * 1.5, R * 3, R * 3); });
        for (let e = 0; e < m; e++) { const a = r() * TAU, l = r() ** .8 * R, u = Math.round(Math.cos(a) * l * 1.3 / 5) * 5, v = Math.round(Math.sin(a) * l / 5) * 5 + r() * 1.4, X = ((x + u) % U + U) % U, Y = ((y + v) % U + U) % U; d.fillStyle = css(["#d9cfbd", "#b9a690", "#c98f73", "#9d958a", "#e8e0cf"][Math.floor(r() * 5)], .85); d.fillRect(X, Y, 2 + r() * 2.4, 2 + r() * 1.6); if (r() < .75) lampAt(X, Y, .35 + r() * .65, r() < .82 ? "255,196,112" : "220,232,255"); }
      }
    }
    // cumulus: a flat foot and a heap of soft balls, lit from above
    function heap() {
      puffs = []; for (let v = 0; v < 7; v++) { const c = canvas(420, 230), x = c.getContext("2d"), r = rng(70 + v * 13); const n = 60 + v * 8, H = v > 4 ? 178 : 120;
        for (let i = 0; i < n; i++) { const u = (r() + r() + r()) / 3, a = 1 - Math.abs(u - .5) * 2, R = 16 + r() * 34 * (.4 + a), X = 40 + u * 340, Y = 200 - R * .6 - r() * H * a ** 1.3 * .8, up = clamp((200 - Y) / H, 0, 1), g = x.createRadialGradient(X - R * .3, Y - R * .45, R * .05, X, Y, R); const w = 214 + 41 * up; g.addColorStop(0, `rgba(${w + 6 | 0},${w + 4 | 0},${w + 2 | 0},.95)`); g.addColorStop(.6, `rgba(${w * .97 | 0},${w * .97 | 0},${w * .99 | 0},.6)`); g.addColorStop(1, `rgba(${w * .95 | 0},${w * .96 | 0},${w | 0},0)`); x.fillStyle = g; x.fillRect(X - R, Y - R, 2 * R, 2 * R); }
        x.globalCompositeOperation = "destination-in"; const f = x.createLinearGradient(0, 150, 0, 214); f.addColorStop(0, "#000"); f.addColorStop(1, "rgba(0,0,0,0)"); x.fillStyle = f; x.fillRect(0, 0, 420, 230); puffs.push(c); }
    }
    // the clouds in the colours of the hour: mixed again only when the light has turned a little
    function dyed(L) {
      const f = mix(mix(L.cloud, "#ffffff", .5 * (1 - L.night)), L.sun && !L.moon ? L.sun : L.cloud, .3), lo = mix(L.haze, L.mid, .4), key = [...f, ...lo].map(v => v >> 3).join(); if (inked && key === tint) return inked; tint = key;
      inked ??= puffs.map(p => canvas(p.width, p.height)); puffs.forEach((p, i) => { const x = inked[i].getContext("2d"); x.globalCompositeOperation = "source-over"; x.clearRect(0, 0, 420, 230); x.drawImage(p, 0, 0); x.globalCompositeOperation = "multiply"; const g = x.createLinearGradient(0, 40, 0, 210); g.addColorStop(0, css(lite(f, .25))); g.addColorStop(1, css(mix(f, lo, .5))); x.fillStyle = g; x.fillRect(0, 0, 420, 230); x.globalCompositeOperation = "destination-in"; x.drawImage(p, 0, 0); }); return inked;
    }
    const shoreAt = z => Math.sin(z / 2600) * 1500 + Math.sin(z / 900 + 1) * 480 + Math.sin(z / 7100 + 2) * 3400;
    return { draw(L, W, H, dt) {
      if (!day) { maps(); heap(); } const { hy, foc, top } = k.at(), cam = S.cam, n = L.night, low = H - S.sill + 30, over = clamp((L.over || 0) + (L.rain || 0) * 1.1, 0, 1);
      // land and sea
      const seaHi = css(mix(L.hor, L.haze, .4)), step = 2, sun = L.sun && L.sunA > .02 ? L.sun : null, sx = W * .69;
      ctx.fillStyle = seaHi; ctx.fillRect(-40, hy, W + 80, low - hy); const rows = f => { for (let y = hy + 3; y < low; y += step) { const z = ALT * foc / (y - hy), half = W * .54 * z / foc; f(y, z, cam - half, cam + half, X => W / 2 + (X - cam) * foc / z, (Math.floor(z / SPAN * MAP) % MAP)); } };
      if (n < .97) rows((y, z, a, b, x, v) => { const w = SPAN * foc / z; for (let X = Math.floor(a / SPAN) * SPAN; X < b; X += SPAN) ctx.drawImage(day, 0, v, MAP, 1, x(X), y, w + 1, step + 1); });
      if (n > .02) { ctx.fillStyle = css("#0a1024", .93 * n); ctx.fillRect(-40, hy, W + 80, low - hy); ctx.globalCompositeOperation = "lighter"; rows((y, z, a, b, x, v) => { const w = SPAN * foc / z; ctx.globalAlpha = n * (.45 + .55 * Math.exp(-z / 46000)); for (let X = Math.floor(a / SPAN) * SPAN; X < b; X += SPAN) ctx.drawImage(night, 0, v, MAP, 1, x(X), y, w + 1, step); }); ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over"; }
      const deep = css(mix(mix("#1f6a86", L.top, .35), "#070d1e", .82 * n)), shoal = css(mix("#5fa8ac", "#1a2a44", n)), sand = css(mix("#e9dcb4", "#2a3450", n));
      for (const [f, m] of [[sand, -.4], [shoal, 0], [deep, 1]]) { ctx.fillStyle = f; rows((y, z, a, b, x) => { for (let lap = Math.floor((a - 9000) / LAP); lap <= Math.floor((b + 9000) / LAP); lap++) { const s = m * Math.max(1.5, 420 * foc / z), l = Math.max(-40, x(lap * LAP + SEA[0] + shoreAt(z)) + s), e = Math.min(W + 40, x(lap * LAP + SEA[1] + shoreAt(z + 4e4)) - s); if (e > l) ctx.fillRect(l, y, e - l, step + 1); } }); }
      // the haze that swallows the distance
      const mist = ctx.createLinearGradient(0, hy, 0, low); for (let i = 0; i <= 14; i++) { const u = (i / 14) ** 2, z = ALT * foc / Math.max(2, u * (low - hy)); mist.addColorStop(u, css(mix(L.haze, L.hor, .35), clamp(1 - Math.exp(-z / 46000), 0, .97) * (1 - .5 * n))); } ctx.fillStyle = mist; ctx.fillRect(-40, hy, W + 80, low - hy);
      if (n < .9) { ctx.globalCompositeOperation = "multiply"; ctx.fillStyle = css(L.land.map(v => clamp(v * 255, 0, 255)), 1); ctx.fillRect(-40, hy, W + 80, low - hy); ctx.globalCompositeOperation = "source-over"; }
      // the sun or the moon on the water
      if (sun) { const r = rng(5), sea = X => { const m = ((X % LAP) + LAP) % LAP; return m > SEA[0] + 3000 && m < SEA[1] - 3000; }; for (let i = 0; i < 200; i++) { const u = r() ** 1.5, y = lerp(hy + 6, low, u), z = ALT * foc / (y - hy), x = sx + (r() + r() - 1) * W * (.05 + .16 * u), X = cam + (x - W / 2) * z / foc; if (!sea(X)) continue; ctx.fillStyle = css(sun, L.sunA * (.16 + .5 * Math.abs(Math.sin(S.t * 2.2 + i * 1.7))) * (1 - over)); ctx.fillRect(x, y, 2 + 12 * u * r(), 1 + u); } }
      // clouds, far to near; under low cloud or rain a whole floor of them hides the land
      const im = dyed(L), decks = [[62000, 14000, .95], [42000, 11000, .9], [28000, 8500, .85], [19000, 7000, .8], [13500, 6000, .75], [9800, 5200, .7]];
      if (over > .02) { const g = ctx.createLinearGradient(0, hy, 0, low); g.addColorStop(0, css(mix(L.haze, L.cloud, .4), .3 * over)); g.addColorStop(.25, css(mix(L.haze, L.cloud, .6), .85 * over)); g.addColorStop(1, css(mix(L.cloud, L.mid, .35), .95 * over)); ctx.fillStyle = g; ctx.fillRect(-40, hy, W + 80, low - hy); }
      for (const [z0, cell, a0] of decks) {
        const half = W * .56 * z0 / foc + cell, i0 = Math.floor((cam - half) / cell), i1 = Math.ceil((cam + half) / cell);
        for (let i = i0; i <= i1; i++) for (let j = 0; j < (over > .4 ? 3 : 1); j++) {
          const h = hash(`${i}|${z0}|${j}`), f = m => (h >>> m & 255) / 255; if (f(0) > lerp(.68, 1, over) - (L.moon || n > .6 ? .16 : 0)) continue;
          const z = z0 * (1 + f(8) * .3), X = (i + f(16)) * cell, tall = f(4) > .84 && z0 > 25000, w = (1500 + 3600 * f(20)) * (tall ? 2 : 1) * (z0 > 25000 ? 1.5 : 1) * (1 + over * .6) * foc / z, hh = w * .5 * (tall ? 1.5 : 1), x = W / 2 + (X - cam) * foc / z, y = hy + (tall ? 1500 : lerp(3000, 2300, f(12))) * foc / z; if (x + w < -40 || x - w > W + 40) continue;
          const fade = clamp(1 - z / 120000, .3, 1); if (n < .5 && over < .5 && z0 < 30000) { const gy = hy + ALT * foc / z, q = w * .42; ctx.fillStyle = `rgba(18,24,40,${.2 * (1 - over) * (1 - 2 * n)})`; ctx.beginPath(); ctx.ellipse(x - q * .5, gy, q, q * .22, 0, 0, TAU); ctx.fill(); }
          ctx.globalAlpha = a0 * fade * lerp(1, .72, n); ctx.drawImage(im[(h >>> 5) % 7], x - w / 2, y - hh, w, hh * 1.05);
        }
        const g = ctx.createLinearGradient(0, hy - 30, 0, hy + 160); g.addColorStop(0, css(L.haze, 0)); g.addColorStop(.25, css(mix(L.haze, L.hor, .4), .1)); g.addColorStop(1, css(L.haze, 0)); ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.fillRect(-40, hy - 30, W + 80, 190);
      }
      // far lightning inside the rain clouds
      if (L.rain > .4) { const f = Math.floor(S.t * 7), r = rng(f); if (hash(f >> 3) % 5 === 0 && r() < .6) { const x = (hash(f >> 4) % 100) / 100 * W, y = hy + (low - hy) * .3, g = ctx.createRadialGradient(x, y, 0, x, y, W * .24); g.addColorStop(0, `rgba(226,232,255,${.5 * L.rain})`); g.addColorStop(1, "rgba(210,220,255,0)"); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = g; ctx.fillRect(x - W * .24, y - W * .24, W * .48, W * .48); ctx.globalCompositeOperation = "source-over"; } }
      wing(L, W, H, hy, low);
      // now and then a shred of cloud goes over the wing
      const u = (S.t * .045 * Math.max(.2, Math.abs(S.speed)) + .5) % 1.6; if (u < 1 || over > .5) { const g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1), x = W * (1.7 - 2.4 * (u % 1)), a = .32 * Math.sin((u % 1) * Math.PI) * (1 + over * .4); g.addColorStop(0, css(mix(L.cloud, L.haze, .3), a)); g.addColorStop(1, css(L.cloud, 0)); ctx.save(); ctx.translate(x, hy + (low - hy) * .3); ctx.scale(W * .7, (low - top) * .5); ctx.fillStyle = g; ctx.fillRect(-1, -1, 2, 2); ctx.restore(); }
    } };

    // The wing, seen from behind it with the nose to the right: until the end of the 1950s a straight wing with
    // propellers, from then on a jet's, swept back.
    function wing(L, W, H, hy, low) {
      const jet = S.year >= 1959, phone = W < 700, n = L.night, h = low - hy, flex = Math.sin(S.t * 1.3) * h * .006 + Math.sin(S.t * 3.7) * h * .002, X = u => W * (phone ? (u - .5) * 1.35 + .5 : u), Y = (v, t = 0) => hy + h * v + flex * (1 + 3 * t);
      const tipB = jet ? [X(.33), Y(.2, 1)] : [X(.47), Y(.2, 1)], tipF = jet ? [X(.375), Y(.165, 1)] : [X(.56), Y(.165, 1)], back = jet ? [X(.68), low + 30] : [X(.5), low + 30], front = jet ? [X(1.1), Y(.62)] : [X(.93), low + 30];
      const at = (a, b, t) => [lerp(a[0], b[0], t), lerp(a[1], b[1], t)], line = (a, b, w, f) => { ctx.strokeStyle = f; ctx.lineWidth = w; ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke(); }, metal = (c, t = 0) => css(mix(mix(c, L.hor, .2 + t), "#0c1226", .74 * n));
      if (!jet) for (const t of [.46, .74]) { const [x, y] = at(tipF, front, t), s = h * (.1 + .24 * (t - .3)), g = ctx.createLinearGradient(0, y - s * .8, 0, y + s * .7); g.addColorStop(0, metal("#e8edf0")); g.addColorStop(.5, metal("#a7b0b6")); g.addColorStop(1, metal("#59626a")); ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(x - s * 1.5, y - s * .1); ctx.quadraticCurveTo(x - s * .2, y - s * .62, x + s * 1.1, y - s * .42); ctx.quadraticCurveTo(x + s * 1.75, y, x + s * 1.1, y + s * .5); ctx.lineTo(x - s * 1.4, y + s * .5); ctx.fill(); ctx.fillStyle = metal("#c2452f"); ctx.beginPath(); ctx.ellipse(x + s * 1.4, y + s * .02, s * .34, s * .2, 0, 0, TAU); ctx.fill();
        // the blades are only a shimmer, seen nearly edge on
        const px = x + s * 1.46, R = s * 1.9; ctx.fillStyle = `rgba(230,236,242,${.13 - .05 * n})`; ctx.beginPath(); ctx.ellipse(px, y, R * .24, R, 0, 0, TAU); ctx.fill(); ctx.strokeStyle = `rgba(255,214,90,${.34 - .16 * n})`; ctx.lineWidth = 2.4; ctx.stroke(); for (let i = 0; i < 3; i++) { const a = S.t * 23 + i * TAU / 3; line([px, y], [px + Math.cos(a) * R * .24, y + Math.sin(a) * R], s * .1, `rgba(40,44,52,${.24})`); } }
      const g = ctx.createLinearGradient(tipB[0], tipB[1], W * .9, low); g.addColorStop(0, metal("#eef3f6", .2)); g.addColorStop(.45, metal("#c3ccd2")); g.addColorStop(1, metal("#87929b")); ctx.fillStyle = g; ctx.beginPath(); ctx.moveTo(...tipB); ctx.quadraticCurveTo(tipF[0] - 6, tipF[1] - 5, ...tipF); ctx.lineTo(...front); if (jet) ctx.lineTo(W + 80, low + 30); ctx.lineTo(...back); ctx.fill();
      // a bright leading edge, panels, flaps and their joints
      line(tipF, front, phone ? 2.4 : 4, metal("#ffffff", .1)); const seam = css("#1a2430", .32), P = (t, u) => at(at(tipB, back, t), at(tipF, front, t), u);
      for (const u of [.24, .3]) line(P(.05, u), P(1, u), 1.2, seam); for (const u of [.62, .8]) line(P(.04, u), P(1, u), .8, css("#1a2430", .16)); for (const t of [.16, .3, .46, .64, .84]) line(P(t, 0), P(t, t < .4 ? .24 : .3), 1.4, seam); for (const t of [.22, .38, .55, .74]) line(P(t, .3), P(t + .02, 1), .8, css("#1a2430", .16));
      ctx.fillStyle = seam; for (const t of [.3, .56, .84]) { const [x, y] = P(t, .02), s = 5 + 26 * t; ctx.beginPath(); ctx.ellipse(x, y + 2, s, s * .22, Math.atan2(back[1] - tipB[1], back[0] - tipB[0]) + 1.5, 0, TAU); ctx.fill(); }
      if (L.sun && !L.moon && L.glow > .3) { const q = ctx.createRadialGradient(W * .69, hy + h * .4, 0, W * .69, hy + h * .4, W * .26); q.addColorStop(0, css(L.sun, .3 * L.sunA)); q.addColorStop(1, css(L.sun, 0)); ctx.save(); ctx.beginPath(); ctx.moveTo(...tipB); ctx.lineTo(...tipF); ctx.lineTo(...front); ctx.lineTo(...back); ctx.clip(); ctx.fillStyle = q; ctx.fillRect(0, hy, W, h); ctx.restore(); }
      // the lights at the tip: a steady red one, for this is the left wing, and after dark a white flash
      const glow = (x, y, R, f, a) => { const q = ctx.createRadialGradient(x, y, 0, x, y, R); q.addColorStop(0, `rgba(${f},${a})`); q.addColorStop(.2, `rgba(${f},${a * .5})`); q.addColorStop(1, `rgba(${f},0)`); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = q; ctx.fillRect(x - R, y - R, 2 * R, 2 * R); ctx.globalCompositeOperation = "source-over"; };
      const [tx, ty] = at(tipB, tipF, .6); ctx.fillStyle = "#d8322a"; ctx.beginPath(); ctx.arc(tx, ty, phone ? 2 : 3, 0, TAU); ctx.fill(); if (n > .15) { glow(tx, ty, h * .12, "255,60,44", .9 * n); if (S.t % 1.5 < .09) glow(tx, ty, h * .17, "255,255,255", .85 * n); }
    }
  }

  // ================================================================ the street
  // Who is about at each hour: how many at most, how long until the next comes, and the odds of each; `cars` is the
  // traffic, `stalls` whether the market is out, `rest` whether the dogs lie in the shade.
  const DAY = {
    dawn: { most: 13, every: 1.1, who: { sweep: 4, milk: 5, paper: 2, walk: 1, dog: 1 }, cars: .08 },
    sunrise: { most: 15, every: 1, who: { milk: 5, sweep: 3, kids: 3, paper: 2, walk: 1, dog: 1 }, cars: .2 },
    morning: { most: 18, every: .8, who: { kids: 7, milk: 2, office: 3, sweep: 2, walk: 1, bike: 2 }, cars: .4 },
    cloudy: { most: 11, every: 1.3, who: { kids: 3, office: 3, walk: 3, bike: 2, milk: 1, sweep: 1 }, cars: .5 },
    noon: { most: 2, every: 6, who: { shade: 3, haul: 2 }, cars: .1, rest: 1 },
    gold: { most: 15, every: .9, who: { walk: 6, office: 3, bike: 2, balloon: 1, kids: 1 }, cars: .8, stalls: 1 },
    dusk: { most: 20, every: .55, who: { walk: 8, office: 3, bike: 2, balloon: 1 }, cars: 1.3, stalls: 1 },
    night: { most: 1, every: 11, who: { guard: 3, dog: 1 }, cars: .02, late: 1, rest: 1 },
    moon: { most: 1, every: 11, who: { guard: 3, dog: 1 }, cars: 0, late: 1, rest: 1 },
    rain: { most: 8, every: 1.6, who: { shade: 6, bike: 1 }, cars: .5 },
    rainNight: { most: 2, every: 7, who: { shade: 3, guard: 1 }, cars: .12, late: 1 } };
  const PACE = { sweep: .3, milk: 2.4, paper: 3, walk: 1.05, dog: .9, kids: 1.25, office: 1.4, bike: 2.8, shade: 1.1, haul: .7, balloon: .5, guard: .6 };  // metres a second
  const hourly = S => (S.weather === "rain" && !/rain/i.test(S.tod) ? DAY[["night", "moon"].includes(S.tod) ? "rainNight" : "rain"] : DAY[S.tod]) || DAY.gold;

  function street(k) {
    const { ctx, S, css, mix, hash } = k; let folk = [], stalls = [], next = 0, n = 0, was = "", X0 = null, light = null, g = null;
    const abroad = () => k.abroad(), R = Math.random, one = a => a[Math.floor(R() * a.length)];
    // ---- drawing, in metres, y up from the ground, walking to the right
    let C = null;  // a colour as the hour shows it at this distance
    const poly = (pts, f) => { ctx.fillStyle = f; ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(...p) : ctx.moveTo(...p)); ctx.closePath(); ctx.fill(); };
    const oval = (x, y, a, b, f, r = 0) => { ctx.fillStyle = f; ctx.beginPath(); ctx.ellipse(x, y, a, b, r, 0, TAU); ctx.fill(); };
    const line = (pts, w, f) => { ctx.strokeStyle = f; ctx.lineWidth = w; ctx.lineCap = ctx.lineJoin = "round"; ctx.beginPath(); pts.forEach((p, i) => i ? ctx.lineTo(...p) : ctx.moveTo(...p)); ctx.stroke(); };
    const box = (x, y, w, h, f) => { ctx.fillStyle = f; ctx.fillRect(x, y, w, h); };
    const put = (x, y, s, f, r = 0) => { ctx.save(); ctx.translate(x, y); ctx.rotate(r); ctx.scale(s, s); f(); ctx.restore(); };
    const SKIN = ["#8a5a3c", "#7a4b32", "#9c6a48", "#6b4230"], PALE = ["#d9a98a", "#e3b797", "#c78f70", "#8a5a3c"];
    // someone 1.7 metres tall; a = the stride's phase (null: standing)
    function person(p, a, o = {}) {
      const s = a == null ? 0 : Math.sin(a), c = a == null ? 0 : Math.cos(a), bob = a == null ? 0 : Math.abs(c) * .025, lean = o.lean || 0, hip = [0, .88 + bob], sh = [Math.sin(lean) * .54, hip[1] + Math.cos(lean) * .54], skin = C(p.skin), top = C(p.top), low = C(p.low), dark = C("#1d1716");
      const leg = (q, up, f, w) => { const x = q * .3, lift = Math.max(0, up) * .13; line([[0, hip[1]], [x * .55 + .05, .47 + lift * .6], [x - (up > 0 ? .06 : 0), .07 + lift]], w, f); line([[x - (up > 0 ? .06 : 0), .05 + lift], [x + .13, .035 + lift]], .07, dark); };
      const arm = (q, f) => { const e = [sh[0] - q * .16, sh[1] - .3], h = [sh[0] - q * .3 + .06, sh[1] - .56]; line([sh, e], .1, f); line([e, h], .075, p.sleeves ? f : skin); return h; };
      if (!o.arms) arm(-s * .8, C(mix(p.top, "#000000", .25)));
      if (p.dress === "pants" || p.dress === "shorts" || p.dress === "dhoti") { const bare = p.dress !== "pants"; leg(-s, c, bare ? skin : C(mix(p.low, "#000000", .3)), bare ? .09 : .14); leg(s, -c, bare ? skin : low, bare ? .09 : .14); if (bare) poly([[-.15, .95], [.15, .95], [.18 + Math.abs(s) * .08, p.dress === "dhoti" ? .3 : .55], [-.17 - Math.abs(s) * .08, p.dress === "dhoti" ? .26 : .55]], low); }
      else { const hem = p.dress === "skirt" ? .42 : .09; if (hem > .2) { leg(-s, c, skin, .08); leg(s, -c, skin, .08); } else { oval(s * .2 + .06, .05, .1, .045, dark); oval(-s * .2 + .06, .05, .1, .045, dark); } poly([[-.14, 1.0], [.14, 1.0], [.2 + Math.max(0, s) * .1, hem], [-.21 - Math.max(0, -s) * .1, hem]], low); if (p.dress === "sari") line([[-.2, hem + .04], [.2, hem + .04]], .05, C(p.edge || p.top)); }
      poly([[hip[0] - .14, hip[1] - .04], [hip[0] + .14, hip[1] - .04], [sh[0] + .17, sh[1] - .06], [sh[0] + .08, sh[1] + .07], [sh[0] - .1, sh[1] + .07], [sh[0] - .18, sh[1] - .08]], top); if (p.dress === "sari") poly([[hip[0] + .15, hip[1]], [sh[0] + .1, sh[1] + .06], [sh[0] - .13, sh[1] + .08], [sh[0] - .24, hip[1] - .3], [sh[0] - .16, hip[1] - .3], [sh[0] - .06, sh[1] - .15]], C(mix(p.low, "#ffffff", .12)));
      if (p.kurta) poly([[hip[0] - .15, hip[1] + .04], [hip[0] + .15, hip[1] + .04], [hip[0] + .19, .56], [hip[0] - .19, .56]], top); if (p.pack) { ctx.fillStyle = C(p.pack); ctx.beginPath(); ctx.roundRect(sh[0] - .4, sh[1] - .5, .24, .44, .06); ctx.fill(); }
      const hx = sh[0] + .02 + Math.sin(lean) * .12, y = sh[1] + .2; line([[sh[0], sh[1]], [hx, y]], .09, skin); oval(hx + .015, y + .04, .1, .125, skin); if (p.scarf) { oval(hx - .035, y + .06, .115, .14, C(p.scarf)); poly([[hx - .14, y + .05], [hx + .01, y - .06], [sh[0] - .1, sh[1] - .1], [sh[0] - .22, sh[1] - .1]], C(p.scarf)); oval(hx + .05, y + .03, .06, .09, skin); } else { oval(hx - .03, y + .085, .105, .09, dark); if (p.bun) oval(hx - .14, y + .02, .06, .06, dark); if (p.plait) line([[hx - .1, y], [hx - .16 - Math.abs(s) * .03, y - .32]], .05, dark); }
      if (p.turban) { oval(hx - .02, y + .12, .135, .085, C(p.turban)); } if (p.cap) { oval(hx - .01, y + .12, .11, .06, C(p.cap)); line([[hx + .02, y + .1], [hx + .17, y + .09]], .035, C(p.cap)); } if (p.hat) { line([[hx - .17, y + .1], [hx + .17, y + .1]], .035, C(p.hat)); ctx.fillStyle = C(p.hat); ctx.fillRect(hx - .1, y + .1, .2, .11); }
      const head = [hx, y], hand = o.arms ? o.arms(sh, skin, top, head) : arm(s * .8, top); return { sh, head, hand };
    }
    const reach = (sh, to, skin, top, w = .095) => { const m = [(sh[0] + to[0]) / 2 + .03, (sh[1] + to[1]) / 2 - .07]; line([sh, m], w, top); line([m, to], w * .8, skin); };
    const wheel = (x, y, r, a) => { ctx.strokeStyle = C("#22201f"); ctx.lineWidth = .045; ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.stroke(); for (let i = 0; i < 5; i++) line([[x - Math.cos(a + i * .63) * r, y - Math.sin(a + i * .63) * r], [x + Math.cos(a + i * .63) * r, y + Math.sin(a + i * .63) * r]], .009, C("#9aa0a4")); };
    const brolly = (h, head, f) => { const t = [head[0] + .06, head[1] + .52]; line([h, t], .025, C("#2a2522")); ctx.fillStyle = C(f); ctx.beginPath(); ctx.moveTo(t[0] - .56, t[1] - .2); ctx.quadraticCurveTo(t[0] - .4, t[1] + .13, t[0], t[1] + .15); ctx.quadraticCurveTo(t[0] + .4, t[1] + .13, t[0] + .56, t[1] - .2); for (let i = 3; i >= -3; i -= 2) ctx.quadraticCurveTo(t[0] + (i + .0) * .14, t[1] - .1, t[0] + (i - 1) * .14, t[1] - .2); ctx.fill(); };
    function cycle(o, load) {  // a bicycle and its rider
      const a = o.go * 2.9, p = o.p, ped = a * .45, f = C("#26282b"); if (load) load(-1); wheel(-.52, .34, .33, a); wheel(.55, .34, .33, a); line([[-.52, .34], [-.05, .36], [.38, .82], [-.18, .84], [-.05, .36]], .04, f); line([[-.52, .34], [-.18, .84]], .035, f); line([[.55, .34], [.36, .95], [.5, 1.02]], .04, f); line([[-.28, .92], [-.06, .92]], .07, f);
      const hip = [-.17, .98], sh = [.1, 1.48], skin = C(p.skin), low = C(p.low); for (const q of [Math.PI, 0]) { const ft = [-.05 + Math.cos(ped + q) * .16, .36 - Math.sin(ped + q) * .16], kn = [(hip[0] + ft[0]) / 2 + .24, (hip[1] + ft[1]) / 2 + .1]; line([hip, kn, ft], .115, q ? C(mix(p.low, "#000000", .3)) : p.dress === "dhoti" ? skin : low); if (!q && p.dress === "dhoti") poly([hip, [hip[0] + .05, hip[1] + .08], [kn[0] + .02, kn[1] + .08], [kn[0] - .06, kn[1] - .2], [hip[0] - .08, hip[1] - .1]], low); }
      poly([[hip[0] - .13, hip[1] - .05], [hip[0] + .13, hip[1] - .03], [sh[0] + .1, sh[1] - .06], [sh[0], sh[1] + .06], [sh[0] - .16, sh[1] - .02]], C(p.top)); reach(sh, [.44, 1.02], skin, C(p.top)); const hx = sh[0] + .1, y = sh[1] + .19; line([sh, [hx, y]], .09, skin); oval(hx + .01, y + .03, .1, .125, skin); if (p.turban) oval(hx - .03, y + .11, .14, .085, C(p.turban)); else { oval(hx - .035, y + .075, .105, .09, C("#1d1716")); if (p.cap) { oval(hx - .01, y + .11, .11, .06, C(p.cap)); line([[hx, y + .09], [hx + .17, y + .08]], .035, C(p.cap)); } } if (load) load(1);
    }
    const can = (x, y, s = 1) => { box(x - .15 * s, y, .3 * s, .36 * s, C("#aeb6ba")); box(x - .15 * s, y, .08 * s, .36 * s, C("#dfe6e8")); poly([[x - .15 * s, y + .36 * s], [x + .15 * s, y + .36 * s], [x + .08 * s, y + .46 * s], [x - .08 * s, y + .46 * s]], C("#c6cdd0")); box(x - .1 * s, y + .46 * s, .2 * s, .05 * s, C("#8c9599")); };
    const bottle = (x, y) => { box(x - .035, y, .07, .17, C("#f4f2ea")); box(x - .02, y + .17, .04, .07, C("#f4f2ea")); };
    const glow = (x, y, r, a, f = "255,206,128") => { if (a < .03) return; const q = ctx.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, `rgba(${f},${a})`); q.addColorStop(.25, `rgba(${f},${a * .35})`); q.addColorStop(1, `rgba(${f},0)`); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = q; ctx.fillRect(x - r, y - r, 2 * r, 2 * r); ctx.globalCompositeOperation = "source-over"; };
    const DRAW = {
      walk(o) { if (o.brolly) return DRAW.shade(o); const q = person(o.p, o.go * 3.1); if (o.bag) { line([[q.hand[0] - .06, q.hand[1] - .1], q.hand, [q.hand[0] + .06, q.hand[1] - .1]], .018, C("#4a3a2a")); poly([[q.hand[0] - .11, q.hand[1] - .1], [q.hand[0] + .11, q.hand[1] - .1], [q.hand[0] + .13, q.hand[1] - .4], [q.hand[0] - .13, q.hand[1] - .4]], C(o.bag)); } if (o.p2) put(-.55, 0, .94, () => person(o.p2, o.go * 3.1 + 1.3)); },
      office(o) { const q = person(o.p, o.go * 3.3); box(q.hand[0] - .2, q.hand[1] - .3, .4, .27, C(o.bag)); },
      shade(o) { person(o.p, o.go * 3.1, { arms: (sh, skin, top, head) => { const h = [sh[0] + .22, sh[1] - .12]; brolly(h, head, o.brolly); reach(sh, h, skin, top); return h; } }); },
      // children on their way to school: two to four, satchels on their backs, one of them always skipping
      kids(o) { o.kids.forEach((p, i) => { const hop = p.skip ? Math.abs(Math.sin(o.go * 3.4 + i)) * .13 : 0; put(-i * .62 + (p.skip ? Math.sin(o.go * .8) * .16 : 0), hop, p.size, () => person(p, o.go * (p.skip ? 5 : 4.2) + i * 1.9)); }); },
      milk(o) {
        if (o.float) { const a = o.go * 3; box(-1.6, .4, 3.0, .16, C("#d9d4c4")); box(.7, .5, .85, 1.35, C("#f1ede0")); box(1.0, 1.05, .45, .5, C("#5d7482")); box(-1.6, 1.75, 3.15, .12, C(o.p.low)); for (const x of [-1.55, -.8, 0, .62]) box(x, .5, .05, 1.3, C("#cfc9b8")); for (let y = 0; y < 2; y++) for (let i = 0; i < 9; i++) bottle(-1.42 + i * .235, .56 + y * .5); box(-1.6, 1.0, 2.25, .04, C("#8a8f92")); wheel(-1.0, .3, .28, a); wheel(1.05, .3, .28, a); return; }
        if (o.foot) { const q = person(o.p, o.go * 3.1); box(q.hand[0] - .2, q.hand[1] - .3, .4, .06, C("#8a8f92")); for (let i = 0; i < 4; i++) bottle(q.hand[0] - .15 + i * .1, q.hand[1] - .25); line([[q.hand[0] - .19, q.hand[1] - .26], q.hand, [q.hand[0] + .19, q.hand[1] - .26]], .015, C("#8a8f92")); return; }
        cycle(o, s => { if (s < 0) can(-.88, .38, .95); else { can(-.56, .42, 1.05); can(-.42, .92, .72); } }); },
      paper(o) { cycle(o, s => { if (s > 0) { ctx.save(); for (let i = 0; i < 5; i++) box(-.78, .86 + i * .055, .5, .045, C(i % 2 ? "#e9e4d4" : "#d2ccba")); ctx.restore(); } }); },
      bike(o) { cycle(o, o.pillion ? s => { if (s < 0) put(-.62, .32, .84, () => { person({ ...o.pillion, dress: "sari" }, null); }); } : null); },
      sweep(o) {
        const a = S.t * 3.1 + o.ph, w = Math.sin(a), hand = [.5 + w * .1, .92]; for (let i = 0; i < 6; i++) { const u = (a / 6.28 + i / 6) % 1; oval(1.0 + u * .8, .06 + u * .22, .07 + u * .16, .05 + u * .1, css(k.lit("#cdb892", light, o.z), .2 * (1 - u))); }
        const tip = [1.02 + w * .4, .03]; person(o.p, o.go * 3, { lean: abroad() ? .22 : .52, arms: (sh, skin, top) => { reach(sh, [hand[0] - .12, hand[1] + .1], skin, top); reach(sh, hand, skin, top); return hand; } }); line([[hand[0] - .16, hand[1] + .24], tip], .03, C("#8a6a42")); const b = [lerp(hand[0], tip[0], .72), lerp(hand[1], tip[1], .72)]; poly([[b[0] - .03, b[1]], [b[0] + .04, b[1] + .02], [tip[0] + .16, 0], [tip[0] - .12, 0]], C("#b79a5c")); },
      haul(o) { put(1.05, 0, 1, () => person(o.p, o.go * 3.6, { lean: .34, arms: (sh, skin, top) => { reach(sh, [-.22, .82], skin, top); return [0, 0]; } })); line([[.86, .82], [-.2, .72]], .05, C("#7a5636")); box(-1.9, .68, 1.9, .09, C("#7a5636")); for (let i = 0; i < 5; i++) oval(-1.6 + i * .34, .92 + (i % 2) * .12, .27, .17, C(["#b89a68", "#a88958"][i % 2])); wheel(-.95, .42, .42, o.go * 2.4); },
      balloon(o) { const q = person(o.p, o.go * 3, { arms: (sh, skin, top) => { const h = [sh[0] + .24, sh[1] - .06]; reach(sh, h, skin, top); return h; } }), t = S.t; for (let i = 0; i < 9; i++) { const x = q.hand[0] + Math.sin(i * 2.4) * .36 + Math.sin(t * 1.2 + i) * .04, y = q.hand[1] + 1.1 + (i % 4) * .2; line([q.hand, [x, y - .15]], .008, C("#e8e2d4")); oval(x, y, .13, .165, C(["#e0483e", "#f0b93a", "#3f8fc4", "#5aa65a", "#d85a9c"][i % 5])); } },
      dog(o) { const a = o.go * 7, f = C(o.coat); for (const [x, q] of [[-.22, 0], [-.16, 2], [.2, 3], [.26, 1]]) line([[x, .34], [x + Math.sin(a + q) * .1, .02]], .05, f); oval(0, .4, .33, .115, f); line([[.26, .46], [.42, .6]], .11, f); oval(.47, .64, .1, .075, f); line([[.52, .62], [.62, .6]], .05, f); poly([[.4, .68], [.38, .8], [.47, .71]], f); line([[-.3, .44], [-.48, .62 + Math.sin(S.t * 9) * .04]], .04, f); },
      lie(o) { const f = C(o.coat), b = Math.sin(S.t * 1.7 + o.ph) * .008; oval(0, .12, .4, .115 + b, f); oval(.42, .1, .12, .08, f); line([[.5, .08], [.6, .06]], .05, f); poly([[.38, .14], [.36, .24], [.44, .17]], f); line([[-.36, .08], [-.6, .04], [-.7, .09]], .04, f); line([[.1, .05], [.34, .03]], .05, f); },
      // the watchman of the small hours, with his stick and his lantern
      guard(o) { const q = person(o.p, o.go * 3, { arms: (sh, skin, top) => { const h = [sh[0] + .3, sh[1] - .3]; reach(sh, h, skin, top); return h; } }), beat = Math.max(0, Math.sin(o.go * 1.5)); line([[q.hand[0] + .02, q.hand[1] + .5], [q.hand[0] + .06, .02 + beat * .12]], .035, C("#6b4a2c")); const x = -.26, y = .74; line([[-.12, .95], [x, y]], .02, C("#2a2522")); box(x - .06, y - .2, .12, .2, "#ffe2a0"); glow(x, y - .1, 2.4, .8 * light.night); },
      // a barrow of the evening market: its goods in heaps, the seller behind, buyers in front, a lamp overhead
      stall(o) {
        put(-.1, 0, 1, () => person(o.p, o.go ? o.go * 3 : null, { arms: (sh, skin, top) => { const h = [sh[0] + .32, sh[1] - .34 + (o.go ? 0 : Math.max(0, Math.sin(S.t * 1.4 + o.ph)) * .3)]; reach(sh, h, skin, top); return h; } }));
        const f = C("#7d5a3a"); wheel(-.7, .34, .34, o.x2 * 2.9); wheel(.7, .34, .34, o.x2 * 2.9); box(-1.15, .7, 2.3, .11, f); box(-1.15, .7, 2.3, .035, C("#4e3725")); const G = o.goods; if (G.cloth) { for (let i = 0; i < 6; i++) box(-1.05 + i * .36, .81, .33, .13 + (i * 7 % 3) * .07, C(G.of[i % G.of.length])); } else for (let m = 0; m < 3; m++) { const x = -.74 + m * .74, c = G.of[m % G.of.length]; for (let y = 0; y < 4; y++) for (let i = 0; i < 5 - y; i++) oval(x + (i - (4 - y) / 2) * .13, .87 + y * .1, .075, .07, C(i % 2 ? c : mix(c, "#ffffff", .16))); }
        for (const x of [-1.1, 1.1]) line([[x, .75], [x, 2.05]], .035, f); const a = C(o.awn); ctx.fillStyle = a; ctx.beginPath(); ctx.moveTo(-1.3, 2.0); ctx.lineTo(1.3, 2.0); ctx.lineTo(1.12, 2.3); ctx.lineTo(-1.12, 2.3); ctx.fill(); for (let i = 0; i < 6; i++) if (i % 2) poly([[-1.3 + i * .433, 2], [-.867 + i * .433, 2], [-.75 + i * .374, 2.3], [-1.12 + i * .374, 2.3]], C("#efe6d2"));
        if (!o.go) o.buy.forEach((p, i) => { put(i ? 1.35 : -1.45, -.06, p.size || 1, () => { if (i) ctx.scale(-1, 1); person(p, null, { arms: (sh, skin, top) => { const h = [sh[0] + .34, sh[1] - .3 + Math.sin(S.t * 1.1 + i * 2) * .06]; reach(sh, h, skin, top); return h; } }); }); });
        box(-.05, 1.72, .1, .14, "#ffe9b8"); line([[0, 1.86], [0, 2]], .015, f); glow(0, 1.78, 3.1, 1.05 * light.night); if (light.night > .1) { ctx.save(); ctx.scale(1, .16); glow(0, 0, 3, .5 * light.night); ctx.restore(); } } };

    // ---- casting: what people wore, by place and year
    function dress(kind) {
      const y = S.year, sa = !abroad(), skin = one(sa ? SKIN : PALE), man = kind !== "woman" && (kind === "man" || R() < .55), hue = ["#b8433a", "#2f7a74", "#c98a2c", "#4a5fa0", "#8c3f76", "#5b8a4a", "#d8c9a8", "#c65f82"];
      if (sa) return man ? y < 1962 && R() < .55 || R() < .1 ? { skin, dress: "dhoti", top: one(["#e9e2d2", "#d9cfb8", "#cdbb98"]), low: "#efe9da", kurta: 1, turban: R() < .35 ? one(["#d8a13a", "#b8433a", "#e9e2d2"]) : 0, cap: 0 } : { skin, dress: "pants", top: one(["#e6e0d2", "#8fb0c4", "#c9b48a", "#a9b89a", "#d08a6a"]), low: one(["#4a4a52", "#5d5140", "#33405a", "#6f6a60"]) } : y > 1990 && R() < .45 ? { skin, dress: "pants", kurta: 1, sleeves: 1, top: one(hue), low: one(["#e9e2d2", "#33405a", "#3a3036"]), plait: 1 } : { skin, dress: "sari", top: one(hue), low: one(hue), edge: one(["#e0b04a", "#f2e6c8", "#b8433a"]), bun: 1, scarf: 0 };
      return man ? { skin, dress: "pants", sleeves: 1, top: one(y < 1965 ? ["#4a4a52", "#6b5a48", "#3a4656", "#7a7264"] : ["#8a5a3a", "#4f6f8a", "#b8a27a", "#6a7a4a"]), low: one(["#3a3a42", "#5d5140", "#2f3a50"]), hat: y < 1963 && R() < .7 ? one(["#3a332c", "#6b5a48", "#2a2a30"]) : 0 } : { skin, dress: y > 1972 && R() < .5 ? "pants" : "skirt", sleeves: 1, top: one(hue), low: one(["#33405a", "#8c3f4a", "#5b6a4a", "#c9b48a"]), bun: 1 };
    }
    function make(t, x, dir) {
      const near = R() < .42, sa = !abroad(), o = { t, x, dir, z: near ? Math.min(10.9, Math.max(9.4, nearest()) + R() * .9) : lerp(19.2, 22, R()), v: PACE[t] * (.85 + R() * .3), go: R() * 9, ph: R() * 9, p: dress(["milk", "paper", "guard", "balloon", "haul", "bike"].includes(t) ? "man" : t === "sweep" ? (sa && R() < .6 ? "woman" : "man") : "") }; o.v0 = o.v;
      if (["milk", "paper", "bike", "haul"].includes(t)) o.z = dir > 0 ? lerp(16.6, 17.8, R()) : lerp(11.6, 12.4, R()); if (t === "sweep") o.z = near ? 11.2 : 18.4;
      if (t === "milk") { if (sa) o.p = { skin: one(SKIN), dress: "dhoti", top: "#e6dcc4", low: "#efe9da", turban: one(["#e9e2d2", "#d8a13a", "#c0503a"]) }; else { o.p = { skin: one(PALE), dress: "pants", top: "#f1ede0", low: one(["#33507a", "#3f6b54"]), cap: "#f1ede0", sleeves: 1 }; if (R() < .55) o.float = 1; else { o.foot = 1; o.z = near ? 10 : 20; o.v = o.v0 = 1.3; } } }
      if (t === "paper") o.p = { ...o.p, dress: "pants", cap: one(["#5d5140", "#7a3a30"]), turban: 0 };
      if (t === "sweep") o.p = o.p.dress === "sari" ? { ...o.p, scarf: o.p.low } : { ...o.p, dress: "pants", top: sa ? "#c0a070" : "#4f6a5a", low: "#5d5a50", cap: sa ? 0 : "#4a4a52", turban: sa ? "#c0503a" : 0, kurta: 0 };
      if (t === "guard") o.p = { ...o.p, dress: "pants", top: "#8a7650", low: "#6f6040", sleeves: 1, cap: "#5a4a30", turban: 0, hat: 0, kurta: 0 };
      if (t === "walk") { if (R() < .4) o.bag = one(["#c9a868", "#b8433a", "#5b7a5a", "#e6dcc4"]); if (R() < .35) { o.p2 = dress(); o.v = o.v0 = .95; } }
      if (t === "office") { o.p = { ...dress("man"), kurta: 0 }; o.bag = one(["#4a2f20", "#6b4a30", "#2a2a30"]); }
      if (t === "shade") o.brolly = one(S.year > 1985 ? ["#1f1d22", "#b8433a", "#33507a", "#d8a13a"] : ["#1f1d22", "#1f1d22", "#2c2a30"]);
      if (t === "bike" && R() < .3 && sa) o.pillion = dress("woman");
      if (t === "dog") o.coat = one(["#a57a4a", "#3a2f28", "#cbb08a", "#7a5a3c"]);
      if (t === "kids") { const u = one(sa ? [["#f0ede2", "#33405a"], ["#dfe8ee", "#5b3a3a"], ["#f0ede2", "#6f6a50"]] : [["#5d6a78", "#3a3a42"], ["#7a2f36", "#4a4a52"]]), m = 2 + Math.floor(R() * 3); o.kids = Array.from({ length: m }, (_, i) => { const girl = R() < .5; return { skin: one(sa ? SKIN : PALE), dress: girl ? "skirt" : "shorts", top: u[0], low: u[1], pack: one(["#8a5a32", "#5a6a3a", "#a5402f", "#c49a5a"]), plait: girl, cap: !sa && !girl ? u[1] : 0, size: .62 + R() * .16, skip: i === m - 1 }; }); }
      return o;
    }
    const GOODS = [{ of: ["#e8902a", "#d8b43a", "#c0392f"] }, { of: ["#5f9a3f", "#c0392f", "#7a3f7a"] }, { of: ["#e6c23a", "#5f9a3f", "#e8902a"] }, { of: ["#f0ece0", "#f0a92a", "#d8486a"] }, { cloth: 1, of: ["#b8433a", "#2f7a74", "#d8a13a", "#4a5fa0", "#c65f82"] }];
    const stand = (x, z, i) => ({ t: "stall", home: x, x: x + (x < 0 ? -1 : 1) * 24, x2: 0, z, dir: 1, go: 0, ph: i * 2.3, p: dress("man"), goods: GOODS[(i + hash(S.seed)) % GOODS.length], awn: one(["#b8433a", "#2f7a74", "#d8a13a", "#4a5fa0"]), buy: [dress("woman"), dress()].slice(0, 1 + (i % 2)) });
    // the nearest spot on the pavement whose feet are seen over the sill
    const nearest = () => { const { hy, foc } = k.at(); return 5.6 * foc / Math.max(1, S.H - S.sill - (S.W < 700 ? 14 : 24) - hy); };
    const edge = z => S.W * .53 * z / k.at().foc + 2.2;
    const flip = o => { const D = hourly(S), all = Object.entries(D.who); let s = all.reduce((a, b) => a + b[1], 0) * R(); const t = (all.find(e => (s -= e[1]) <= 0) || all[0])[0], dir = R() < .5 ? 1 : -1, m = make(t, 0, dir); m.x = o == null ? -dir * edge(m.z) : o * edge(m.z); return m; };

    return {
      reset() { folk = []; stalls = []; was = ""; X0 = null; next = .5; n = 0; }, day: () => hourly(S), count: () => folk.length + stalls.length,
      // everyone on the street now, each with their distance, for ride.js to paint in turn with the houses and cars
      list(dt, L) {
        light = L; const D = hourly(S), run = S.still ? 0 : dt * clamp(Math.abs(S.warp) > 1 ? 1 + Math.abs(S.warp) * .8 : 1, 1, 6), key = S.tod + (S.weather === "rain"), out = [];
        if (key !== was) {
          const first = !was; was = key; const W2 = edge(19);
          // on opening the shutters the street is already going about its hour; when the hour turns, it changes hands
          if (first) { const m = D.most; for (let i = 0; i < Math.round(m * .7) || i < Math.min(1, m); i++) folk.push(flip((i + .5) / (m * .7) * 1.8 - .9)); }
          else for (const o of folk) if (!D.who[o.t]) o.v = Math.max(o.v0, 1.7);
          if (D.stalls && !stalls.length) { const wide = Math.min(W2 - 1.5, 17); for (let i = 0, x = -wide + 1.5 + R(); x < wide - 1; x += 4.6 + R() * 1.6, i++) { const s = stand(x, 19.1 + R() * .4, i); if (first) s.x = s.home; stalls.push(s); } if (S.W >= 700) { const s = stand(-3.4 + R() * 2, 10.6, 7); s.goods = GOODS[3]; if (first) s.x = s.home; stalls.push(s); } }
          for (const s of stalls) s.off = !D.stalls;
          if (D.rest && !folk.some(o => o.t === "lie")) for (const x of [-.34, .22].slice(0, S.W < 700 ? 1 : 2)) folk.push({ t: "lie", x: x * edge(20), z: x < 0 ? 20.4 : 21.6, dir: x < 0 ? 1 : -1, v: 0, go: 0, ph: x * 9, coat: one(["#a57a4a", "#cbb08a", "#7a5a3c"]) });
        }
        next -= run; const busy = folk.filter(o => o.t !== "lie").length; if (next <= 0 && busy < D.most * (S.W < 700 ? .6 : 1)) { folk.push(flip(null)); next = D.every * (.5 + R()); }
        if (!D.rest) for (const o of folk) if (o.t === "lie") { o.t = "dog"; o.v = PACE.dog; }
        for (const o of folk) { o.x += o.dir * o.v * run; o.go += o.v * run; } folk = folk.filter(o => Math.abs(o.x) < edge(o.z) + 1);
        for (const s of stalls) { const to = s.off ? (s.home < 0 ? -1 : 1) * 30 : s.home, d = to - s.x, m = Math.min(Math.abs(d), 1.9 * run) * Math.sign(d); s.x += m; s.x2 += m; s.go = Math.abs(d) > .02 ? s.go + Math.abs(m) + 1e-6 : 0; } stalls = stalls.filter(s => !(s.off && Math.abs(s.x) > 28));
        for (const o of folk.concat(stalls)) out.push({ X: S.cam + o.x, z: o.z, draw: () => paint(o, L) }); return out;
      } };
    function paint(o, L) {
      const { foc } = k.at(), z = foc / o.z, x = k.PX(S.cam + o.x, o.z), y = k.PY(o.z), nt = L.night; if (x < -4 * z || x > S.W + 4 * z) return;
      C = c => css(k.lit(mix(c, [16, 24, 60], .6 * nt), L, o.z * .6)); const wide = { stall: 1.3, milk: .8, bike: .8, paper: .8, haul: 1.6, kids: 1, lie: .5, dog: .4 }[o.t] || .32, noon = S.tod === "noon";
      if (L.rain < .3) { ctx.fillStyle = `rgba(20,18,30,${(noon ? .42 : .24) * (1 - .6 * nt)})`; ctx.beginPath(); ctx.ellipse(x - (noon ? 0 : z * .3), y, z * wide * (noon ? .95 : 1.25), z * .09, 0, 0, TAU); ctx.fill(); }
      ctx.save(); ctx.translate(x, y); ctx.scale(z * o.dir, -z); DRAW[o.t](o); ctx.restore();
    }
  }
  return { sky, street, DAY };
})();
