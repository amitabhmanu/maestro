// Fellow passengers of the gem ride (#atlas/gems), life size against the window and never shown whole: a hand that
// lifts a kulhad to a half-seen face, an arm stretched out to point, someone waving, a face looking out, fingers
// keeping time on the sill. They lean in from the edges, do what people did on such a journey in the song's years,
// and lean back, so that the view is mostly free. Silhouettes drawn by code on their own canvas. Loaded with
// ride.js, whose light, motion and beat they share.
const FOLK = (() => {
  const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), ease = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); }, lerp = (a, b, t) => a + (b - a) * t;
  const rgb = (c, a = 1) => `rgba(${c.map(v => Math.round(v)).join()},${a})`, mix = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
  const hash = s => { let h = 2166136261; for (const c of String(s)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };

  // Who does what on each ride: [moment, dress (hair or hat, sleeve, cup and so on), from year, to year].
  // Sleeves: bare, bangles, kurta, shirt, coat, watch.
  const SOUTH_ASIA = ["bombay", "calcutta", "madras", "lahore", "karachi", "ind"];
  const CAST = {
    steam: [["sip", { cup: "kulhad", hair: "turban", tache: 1, sleeve: "kurta" }], ["point", { sleeve: "bangles" }], ["gaze", { hair: "pallu", woman: 1 }], ["fan", { sleeve: "bangles" }], ["paper", { sleeve: "coat" }], ["wave", { sleeve: "kurta" }]],
    golden: [["sip", { cup: "kulhad", hair: "short", tache: 1, sleeve: "kurta" }], ["point", { sleeve: "bangles" }], ["bar", { sleeve: "watch" }], ["gaze", { hair: "pallu", woman: 1 }], ["wave", { sleeve: "bangles" }], ["child", { hair: "plaits" }], ["sip", { cup: "kulhad", hair: "bun", woman: 1, sleeve: "bangles" }], ["fan", { sleeve: "bangles" }], ["paper", { sleeve: "shirt" }], ["radio", { sleeve: "shirt" }, 1958], ["tap", { sleeve: "watch" }]],
    express: [["sip", { cup: "kulhad", hair: "short", sleeve: "watch" }], ["gaze", { hair: "long", woman: 1 }], ["wave", { sleeve: "bangles" }], ["point", { sleeve: "shirt" }], ["child", { hair: "short" }], ["phone", { sleeve: "bangles" }, 2006], ["tap", { sleeve: "bare" }]],
    byroad: [["sip", { cup: "kulhad", hair: "short", tache: 1, sleeve: "shirt" }], ["point", { sleeve: "bangles" }], ["gaze", { hair: "pallu", woman: 1 }, 0, 1995], ["child", { hair: "plaits" }], ["wave", { sleeve: "bangles" }], ["radio", { sleeve: "shirt" }, 1958, 1992], ["phone", { sleeve: "shirt" }, 2008], ["tap", { sleeve: "watch" }]],
    abroad: [["sip", { cup: "mug", hair: "short", sleeve: "shirt" }], ["point", { sleeve: "shirt" }], ["gaze", { hair: "bob", woman: 1 }], ["child", { hair: "short" }], ["paper", { sleeve: "coat" }, 0, 1990], ["wave", { sleeve: "bare" }], ["phone", { sleeve: "bare" }, 2008], ["tap", { sleeve: "watch" }]],
    jet: [["gaze", { hair: "bob", woman: 1, shades: 1 }], ["sip", { cup: "tea", hair: "short", sleeve: "coat" }], ["point", { sleeve: "bangles" }], ["camera", { sleeve: "watch" }], ["paper", { sleeve: "coat" }], ["child", { hair: "short" }], ["gaze", { hair: "short", tache: 1 }], ["tap", { sleeve: "watch" }]],
    home: [["sip", { cup: "glass", hair: "short", tache: 1, sleeve: "kurta" }], ["gaze", { hair: "long", woman: 1 }], ["wave", { sleeve: "bangles" }], ["paper", { sleeve: "kurta" }], ["sip", { cup: "tea", hair: "bun", woman: 1, sleeve: "bangles" }], ["radio", { sleeve: "shirt" }, 1958, 1995], ["fan", { sleeve: "bangles" }, 0, 1985], ["child", { hair: "plaits" }], ["knit", { sleeve: "bangles" }], ["phone", { sleeve: "bare" }, 2008], ["tap", { sleeve: "watch" }]],
    painted: [["sip", { cup: "glass", hair: "karakul", tache: 1, sleeve: "kurta" }], ["point", { sleeve: "kurta" }], ["gaze", { hair: "pallu", woman: 1 }], ["radio", { sleeve: "kurta" }, 1958], ["wave", { sleeve: "bangles" }], ["sip", { cup: "glass", hair: "turban", beard: 1, sleeve: "kurta" }], ["tap", { sleeve: "watch" }]],
    local: [["strap", { sleeve: "watch" }], ["phone", { sleeve: "bare" }, 2006], ["gaze", { hair: "short" }], ["strap", { sleeve: "bangles" }], ["paper", { sleeve: "shirt" }, 0, 2012], ["tap", { sleeve: "shirt" }]],
    metro: [["phone", { sleeve: "bare" }], ["gaze", { hair: "long", woman: 1, cans: 1 }], ["sip", { cup: "paper", hair: "bun", woman: 1, sleeve: "shirt" }], ["strap", { sleeve: "shirt" }], ["point", { sleeve: "bangles" }], ["tap", { sleeve: "watch" }]],
    boxcar: [["harp", { hair: "flat", sleeve: "coat" }], ["strum", { sleeve: "shirt" }], ["gaze", { hair: "fedora", beard: 1 }], ["sip", { cup: "mug", hair: "flat", beard: 1, sleeve: "coat" }], ["wave", { sleeve: "coat" }], ["point", { sleeve: "shirt" }]],
    british: [["sip", { cup: "tea", hair: "hat", woman: 1, sleeve: "coat" }], ["paper", { sleeve: "coat" }], ["knit", { sleeve: "shirt" }], ["point", { sleeve: "coat" }], ["gaze", { hair: "mop" }, 1962], ["gaze", { hair: "bowler", tache: 1 }, 0, 1961], ["child", { hair: "short" }], ["wave", { sleeve: "coat" }], ["tap", { sleeve: "shirt" }]],
    highway: [["sip", { cup: "mug", hair: "fedora", sleeve: "coat" }, 0, 1968], ["sip", { cup: "bottle", hair: "tail", woman: 1, sleeve: "bare" }], ["point", { sleeve: "shirt" }], ["strum", { sleeve: "shirt" }, 1960], ["gaze", { hair: "bob", woman: 1 }], ["child", { hair: "short" }], ["wave", { sleeve: "bare" }], ["tap", { sleeve: "watch" }]],
    hills: [["scarf", { hair: "scarf", woman: 1, shades: 1 }], ["point", { sleeve: "bangles" }], ["wave", { sleeve: "bare" }], ["camera", { sleeve: "shirt" }], ["tap", { sleeve: "watch" }]],
    taxi: [["gaze", { hair: "long", woman: 1, shades: 1 }], ["sip", { cup: "glass", hair: "short", tache: 1, sleeve: "watch" }], ["point", { sleeve: "bangles" }], ["paper", { sleeve: "shirt" }], ["wave", { sleeve: "bangles" }], ["tap", { sleeve: "watch" }]],
    pickup: [["tap", { sleeve: "shirt" }], ["sip", { cup: "bottle", hair: "tail", woman: 1, sleeve: "bare" }], ["point", { sleeve: "shirt" }], ["gaze", { hair: "cowboy" }], ["wave", { sleeve: "bare" }]],
    mambo: [["fan", { sleeve: "bare" }], ["wave", { sleeve: "bangles" }], ["gaze", { hair: "panama", tache: 1 }], ["point", { sleeve: "coat" }], ["sip", { cup: "bottle", hair: "panama", sleeve: "coat" }], ["tap", { sleeve: "watch" }]],
    riviera: [["scarf", { hair: "scarf", woman: 1, shades: 1 }], ["camera", { sleeve: "bare" }], ["point", { sleeve: "bare" }], ["wave", { sleeve: "bare" }], ["tap", { sleeve: "watch" }]] };
  const CAR = { hills: "coat", taxi: "kurta", pickup: "shirt", mambo: "coat", riviera: "shirt" };  // the driver's sleeve
  // What people do turns with the hour and the weather: how likely each moment is at [dawn, day, midday heat, dusk,
  // night], and what rain does to it. A moment with no chance now is not begun, and one under way is ended.
  const WHEN = { sip: [4, 1, .5, 3, .5], point: [1.5, 2, 1, 1.5, .4], wave: [1, 2, 1, .7, 0], gaze: [1.5, 1.5, 1, 2, 1], scarf: [1, 2, 2, 1, .4], child: [.8, 2, 1.5, .8, 0], bar: [1, 1, 1, 1, .7], fan: [0, .5, 5, .3, 0], paper: [3, 1.5, .8, .3, 0], radio: [.7, .8, .8, 3, 1.5], phone: [1, 1, 1, 1.5, 1.2], camera: [1.5, 2, 1, 2, 0], harp: [.5, 1, .8, 3, 2.5], strum: [.5, 1, .8, 3, 2], knit: [.5, 2, 1.5, 1.5, .5], strap: [1, 1, 1, 1, 1], tap: [.5, 1, 1, 1, .5],
    doze: [1.5, .1, 1, .2, 6], yawn: [4, 0, .1, .3, 2], shade: [.6, .8, 4, .6, 0], lamp: [.3, 0, 0, 1.5, 4], pray: [5, 0, 0, 0, 0], drops: [0, 0, 0, 0, 0] };
  const WET = { drops: 6, sip: 2, fan: 0, shade: 0, camera: .2, wave: .3, pray: .5, scarf: .5 };
  const hourOf = R => ({ sunrise: 0, dawn: 0, morning: 1, cloudy: 1, rain: 1, noon: 2, gold: 1, dusk: 3 })[R.tod] ?? 4, wetness = R => /rain/i.test(R.tod) || R.weather === "rain";
  // what anyone may do on a ride, whoever they are: sleep, yawn, shade the eyes, hold a hand out into the rain, light a
  // lantern where there was no electric light, and greet the sunrise with joined hands on the older rides of India
  function also(ride, year, list) {
    const faces = list.filter(x => x[1].hair && x[0] !== "child").map(x => x[1]), arms = list.filter(x => x[0] === "point" || x[0] === "wave").map(x => x[1]), f = i => ({ ...(faces[i % faces.length] || { hair: "short" }), shades: 0, cans: 0 }), out = [["doze", f(0)], ["doze", f(1)], ["yawn", f(1)], ["shade", f(0)]];
    if (ride === "jet") return [["doze", f(0)], ["doze", f(1)], ["yawn", f(1)], ["shade", f(0)]]; if (ride !== "metro") for (const a of arms) out.push(["drops", a]);
    if (year < { steam: 9999, golden: 1958, painted: 1965, home: 1945, byroad: 1970, boxcar: 1960 }[ride]) out.push(["lamp", arms[0] || { sleeve: "shirt" }]);
    if (["steam", "golden", "byroad", "express", "home"].includes(ride)) out.push(["pray", { sleeve: "bangles" }]);
    return out;
  }
  const HOLD = { doze: 16, yawn: 5.5, shade: 9, lamp: 12, pray: 8, drops: 10, sip: 11, point: 6, wave: 5.5, gaze: 12, scarf: 13, child: 11, bar: 10, fan: 9, paper: 13, radio: 12, phone: 10, camera: 9, harp: 12, strum: 13, knit: 12, strap: 14, tap: 11 };

  // ---- drawing: every part is laid with a thread of outside light round it, so that fingers part from each other
  function tools(c, K) {
    let pass = "";  // "rim": lay the outline of all parts; "ink": fill them, a faint thread between fingers only
    const part = (path, f = K.ink, rim = 1) => { if (pass && f === K.ink) { c.beginPath(); path(); c.lineJoin = c.lineCap = "round"; if (pass === "rim") { c.strokeStyle = K.rim; c.lineWidth = K.px * 2.6; c.stroke(); return; } if (rim > 1) { c.strokeStyle = K.thread; c.lineWidth = K.px * 2.2; c.stroke(); } c.fillStyle = f; c.fill(); return; } c.beginPath(); path(); if (rim) { c.strokeStyle = K.rim; c.lineWidth = K.px * 2.6 * rim; c.lineJoin = c.lineCap = "round"; c.stroke(); } c.fillStyle = f; c.fill(); };
    const flat = (pts, f, rim) => part(() => { pts.forEach((q, i) => i ? c.lineTo(...q) : c.moveTo(...q)); c.closePath(); }, f, rim);
    const soft = pts => { const n = pts.length, P = i => pts[(i + n) % n]; c.moveTo(...pts[0]); for (let i = 0; i < n; i++) { const a = P(i - 1), b = P(i), d = P(i + 1), e = P(i + 2); c.bezierCurveTo(b[0] + (d[0] - a[0]) / 6, b[1] + (d[1] - a[1]) / 6, d[0] - (e[0] - b[0]) / 6, d[1] - (e[1] - b[1]) / 6, d[0], d[1]); } c.closePath(); };
    const blob = (pts, f, rim) => part(() => soft(pts), f, rim);
    const oval = (x, y, rx, ry, f, a = 0, rim = 1) => part(() => c.ellipse(x, y, rx, ry, a, 0, TAU), f, rim);
    const line = (pts, w, f = K.ink) => { c.strokeStyle = f; c.lineWidth = w; c.lineCap = c.lineJoin = "round"; c.beginPath(); pts.forEach((q, i) => i ? c.lineTo(...q) : c.moveTo(...q)); c.stroke(); };
    // a tapering chain through points, each with its half width: a finger, an arm
    const chain = (pts, f = K.ink, rim = 1) => {
      const L = [], R = []; for (let i = 0; i < pts.length; i++) { const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)], n = Math.atan2(b[1] - a[1], b[0] - a[0]) + Math.PI / 2, [x, y, w] = pts[i]; L.push([x + Math.cos(n) * w, y + Math.sin(n) * w]); R.unshift([x - Math.cos(n) * w, y - Math.sin(n) * w]); }
      const e = pts[pts.length - 1], q = pts[pts.length - 2], g = Math.atan2(e[1] - q[1], e[0] - q[0]);
      part(() => { c.moveTo(...L[0]); for (let i = 1; i < L.length; i++) { const p = L[i - 1], n = L[i]; if (i < L.length - 1) c.quadraticCurveTo(...n, (n[0] + L[i + 1][0]) / 2, (n[1] + L[i + 1][1]) / 2); else c.lineTo(...n); } c.arc(e[0], e[1], e[2], g + Math.PI / 2, g - Math.PI / 2, true); for (let i = 1; i < R.length; i++) { const n = R[i]; if (i < R.length - 1) c.quadraticCurveTo(...n, (n[0] + R[i + 1][0]) / 2, (n[1] + R[i + 1][1]) / 2); else c.lineTo(...n); } c.closePath(); }, f, rim);
    };
    const at = (x, y, a, f, s = 1) => { c.save(); c.translate(x, y); c.rotate(a); c.scale(s, s); f(); c.restore(); };
    const whole = f => { for (const p of ["rim", "ink"]) { pass = p; f(); } pass = ""; };
    return { part, flat, blob, soft, oval, line, chain, at, whole };
  }

  // ---- a hand: the wrist at 0, the fingers along x, the thumb's side up; one unit from wrist to knuckles
  const FINGERS = [[.97, -.28, .5, .3, .24, .124], [1.03, -.09, .55, .34, .25, .127], [.99, .11, .5, .32, .24, .121], [.89, .29, .38, .23, .21, .106]];
  function finger(T, i, bend, o = {}) { const [x, y, a, b, d, w] = FINGERS[i], X = o.x ?? x, Y = o.y ?? y, k = o.k || 1; let g = bend[0]; const p = [[X - Math.cos(g) * .12, Y - Math.sin(g) * .12, w * 1.05], [X, Y, w * 1.06]]; let u = X, v = Y; [a, b, d].forEach((l, j) => { g = j ? g + bend[j] : g; u += Math.cos(g) * l * k; v += Math.sin(g) * l * k; p.push([u, v, w * [.98, .9, .76][j]]); }); T.chain(p, undefined, 2); return [u, v]; }
  const thumb = (T, a, b, x = .3, y = -.2) => { const p = [[x, y, .17], [x + Math.cos(a) * .42, y + Math.sin(a) * .42, .15]]; p.push([p[1][0] + Math.cos(a + b) * .34, p[1][1] + Math.sin(a + b) * .34, .13]); p.push([p[2][0] + Math.cos(a + b * 1.5) * .22, p[2][1] + Math.sin(a + b * 1.5) * .22, .1]); T.chain(p, undefined, 2); T.oval(x + .06, y + .05, .2, .19); };
  const palm = T => T.blob([[-.12, -.22], [.25, -.31], [.7, -.39], [.98, -.39], [1.08, -.12], [1.04, .2], [.88, .4], [.45, .36], [-.12, .23]]);
  const HAND = {
    open(T, o) { const s = o.s || 0; [[-.24, .04, .03], [-.05, .02, .02], [.12, .02, .03], [.34, .02, .05]].forEach((b, i) => finger(T, i, [b[0], b[1] + s * .12, b[2] + s * .1])); thumb(T, -.92, .3); palm(T); },
    point(T) { finger(T, 3, [.5, 1.75, 1.2], { x: .8, y: .27, k: .9 }); finger(T, 2, [.42, 1.8, 1.2], { x: .9, y: .15, k: .86 }); finger(T, 1, [.34, 1.85, 1.2], { x: .97, y: -.02, k: .82 }); finger(T, 0, [-.03, .05, .04], { y: -.2, k: 1.05 }); palm(T); thumb(T, .12, .3, .38, -.16); },
    // round a cup, a stick or a bar held across the fingers
    grip(T, o) { const r = o.r ?? .42; palm(T); [3, 2, 1, 0].forEach(i => finger(T, i, [.05 + (i - 1.5) * .03, .28, .35 + (o.curl || 0)], { x: FINGERS[i][0] - .1, y: FINGERS[i][1] * 1.08, k: r / .42 * .62 })); if (o.thumb !== 0) thumb(T, o.thumb ?? -.5, .5, .42, -.22); },
    // seen from its edge: a palm held level, over the eyes or out to the rain
    flat(T, o) { for (const i of [3, 2, 1, 0]) finger(T, i, [-.02 + (3 - i) * .03, -.1, -.16].map(b => b * (o.up ?? 1)), { x: .92 + (3 - i) * .05, y: .06 - (3 - i) * .035, k: 1 }); T.blob([[-.14, -.2], [.3, -.12], [.75, -.06], [1.1, -.12], [1.14, .12], [.7, .3], [.2, .3], [-.14, .24]]); if (!o.tuck) thumb(T, -.75, .5, .3, -.02); },
    pinch(T, o) { finger(T, 3, [.1 + (o.pinky ? -.35 : 0), o.pinky ? .5 : 1.3, .6], { y: .26 }); finger(T, 2, [.18, 1.25, .8], { y: .12 }); finger(T, 1, [.08, 1.0, .55]); palm(T); finger(T, 0, [-.12, .78, .5]); thumb(T, -.12, .52, .36, -.1); } };
  // each pose as one shape, with the wrist joined to the arm
  for (const n of Object.keys(HAND)) { const f = HAND[n]; HAND[n] = (T, o = {}) => T.whole(() => { f(T, o); T.oval(-.06, 0, .24, .215); }); }
  // the arm behind a hand, from the elbow to the wrist, with its sleeve
  function arm(T, K, from, to, sleeve, P) {
    const g = Math.atan2(to[1] - from[1], to[0] - from[0]), d = Math.hypot(to[0] - from[0], to[1] - from[1]), pt = (s, w) => [to[0] - Math.cos(g) * s, to[1] - Math.sin(g) * s, w * P];
    T.chain([pt(d, .56), pt(Math.min(d, 1.5 * P), .43), pt(.5 * P, .28), pt(-.02 * P, .235)]);
    T.at(to[0], to[1], g, () => {
      if (sleeve === "bangles") { for (let i = 0; i < 5; i++) { const x = -.34 - i * .105 + Math.sin(K.t * 3 + i) * .012; T.part(() => T.ellipse(x, 0, .05, .3 + i * .008), "rgba(0,0,0,0)", 0); T.line([[x + .02, -.29 - i * .008], [x + .05, 0], [x + .02, .29 + i * .008]], .055, [K.gold, K.red, K.gold, K.greenb, K.gold][i]); } }
      else if (sleeve === "watch") { T.flat([[-.42, -.27], [-.24, -.26], [-.24, .26], [-.42, .27]], K.dark); T.oval(-.33, -.02, .17, .19, K.tin); T.oval(-.33, -.02, .12, .14, K.pale, 0, 0); T.line([[-.33, -.02], [-.33, -.11]], .025, K.ink); T.line([[-.33, -.02], [-.27, .02]], .025, K.ink); }
      else if (sleeve !== "bare") { const e = sleeve === "coat" ? [.28, .38, .62] : sleeve === "kurta" ? [.75, .5, .74] : [.42, .36, .6], far = -d / P - .2, cl = sleeve === "coat" ? K.cloth2 : K.cloth; if (sleeve === "coat") T.flat([[-e[0] + .16, -.31], [-e[0] - .1, -.32], [-e[0] - .1, .32], [-e[0] + .16, .31]], K.sheet); T.blob([[-e[0], -e[1]], [-e[0] - .03, 0], [-e[0], e[1]], [-1.4, e[2]], [far, e[2] + .06], [far, -e[2] - .06], [-1.4, -e[2] * .92]], cl); if (sleeve !== "kurta") T.line([[-e[0] - .2, -e[1] - .01], [-e[0] - .23, 0], [-e[0] - .2, e[1] + .01]], .02, K.fold); T.line([[-1.0, -.1], [-1.5, .16]], .025, K.fold); T.line([[-1.2, -.3], [-1.7, -.12]], .025, K.fold); }
    }, P);
  }
  // cups, held upright at the origin
  const CUP = {
    kulhad(T, K) { T.flat([[-.42, -.62], [.42, -.62], [.29, .52], [-.29, .52]], K.clay); T.oval(0, -.62, .42, .1, K.clay2); T.oval(0, -.61, .34, .07, K.dark, 0, 0); T.line([[-.375, -.28], [.375, -.28]], .03, K.clay2); T.line([[-.36, -.18], [.36, -.18]], .02, K.clay2); },
    glass(T, K) { T.flat([[-.32, -.62], [.32, -.62], [.25, .5], [-.25, .5]], K.glass); T.flat([[-.3, -.42], [.3, -.42], [.245, .44], [-.245, .44]], K.tea, 0); for (const x of [-.14, 0, .14]) T.line([[x * 1.1, -.36], [x, .4]], .02, K.glass); T.oval(0, -.62, .32, .07, K.glass); },
    mug(T, K) { T.part(() => T.ellipse(.5, -.02, .24, .28), "rgba(0,0,0,0)"); T.line([[.4, -.26], [.66, -.2], [.68, .12], [.4, .22]], .08, K.tin); T.flat([[-.42, -.52], [.42, -.52], [.42, .46], [-.42, .46]], K.tin); T.oval(0, -.52, .42, .09, K.pale); T.oval(0, -.51, .36, .06, K.dark, 0, 0); },
    tea(T, K) { T.line([[.38, -.32], [.62, -.24], [.5, .04], [.3, .1]], .07, K.pale); T.blob([[-.46, -.44], [0, -.47], [.46, -.44], [.36, .04], [.16, .28], [-.16, .28], [-.36, .04]], K.pale); T.oval(0, -.44, .46, .08, K.sheet); T.line([[-.4, -.2], [.4, -.2]], .03, K.red); },
    paper(T, K) { T.flat([[-.36, -.6], [.36, -.6], [.26, .66], [-.26, .66]], K.pale); T.flat([[-.335, -.3], [.335, -.3], [.29, .28], [-.29, .28]], K.wood, 0); T.flat([[-.4, -.74], [.4, -.74], [.4, -.58], [-.4, -.58]], K.dark); },
    bottle(T, K) { T.part(() => { c0(T, [[-.25, -.35], [-.11, -.75], [-.11, -1.2], [.11, -1.2], [.11, -.75], [.25, -.35], [.27, .8], [-.27, .8]]); }, K.green); T.flat([[-.13, -1.26], [.13, -1.26], [.13, -1.14], [-.13, -1.14]], K.tin); } };
  const c0 = (T, pts) => T.soft(pts);

  // ---- a face in profile, looking right, in heads (crown 0, chin 1); only its front half comes into the window
  const PROFILE = [[.2, .04], [.34, .15], [.4, .27], [.412, .355], [.382, .425], [.405, .5], [.462, .58], [.51, .635], [.503, .678], [.445, .692], [.412, .705], [.425, .74], [.455, .765], [.447, .788], [.408, .797], [.438, .817], [.432, .848], [.392, .868], [.402, .915], [.402, .96], [.36, 1.012], [.27, 1.035], [.15, 1.055], [.06, 1.13], [.05, 1.32]];
  const TIED = [[.36, .16], [.2, -.05], [-.18, -.08], [-.52, .18], [-.5, .66], [-.3, .8], [-.16, .5], [.02, .28]];
  const HAIR = { short: [[.37, .19], [.3, -.01], [.05, -.1], [-.35, -.04], [-.54, .25], [-.5, .7], [-.32, .84], [-.2, .5], [.05, .28]], mop: [[.43, .35], [.42, .08], [.12, -.12], [-.35, -.05], [-.62, .35], [-.55, .9], [-.3, .95], [-.1, .7], [.1, .4], [.28, .38]], bob: [[.39, .22], [.27, -.04], [-.12, -.11], [-.52, .1], [-.62, .6], [-.5, 1.04], [-.1, 1.04], [.12, .94], [.06, .6], [.14, .3]], bun: TIED, tail: TIED, hat: TIED, plaits: TIED, long: [[.37, .18], [.22, -.05], [-.18, -.09], [-.54, .18], [-.5, .9], [-.16, 1.1], [-.02, .6], [.1, .26]] };
  function face(c, T, K, p, t) {
    const w = p.woman, kid = p.kid, wind = K.wind, H = p.hair, shape = PROFILE.map(([x, y]) => { const n = x > .4 && y > .48 && y < .7 ? (x - .4) * (kid ? .5 : w ? .74 : 1) : x - .4; return [.4 + (x > .4 ? n : x - .4), y]; });
    // shoulders and neck, which go down behind the sill
    T.blob([[-.36, 1.0], [.06, 1.08], [.1, 1.36], [.32, 1.58], [.62, 1.95], [.74, 2.7], [.74, 4], [-1.4, 4], [-1.4, 1.8], [-.6, 1.48]], K.cloth);
    if (p.shawl) { T.blob([[-.5, 1.12], [.02, 1.3], [.36, 1.52], [.74, 1.95], [.9, 2.8], [.9, 4], [-1.5, 4], [-1.5, 1.7]], K.shawl); T.line([[.0, 1.36], [.32, 1.62], [.64, 2.05], [.78, 2.8]], .03, K.fold); T.line([[-.2, 1.4], [.1, 1.72], [.34, 2.2], [.44, 2.9]], .03, K.fold); }
    c.save(); c.translate(-.05, 1.2); c.rotate(p.tilt || 0); if (p.shut) K = { ...K, wind: K.wind * .3 }; c.translate(.05, -1.2);
    const stream = (x, y, n, len, wd, f = K.ink, dir = -1) => { for (let k = 0; k < n; k++) { const q = []; for (let i = 0; i <= 8; i++) { const u = i / 8; q.push([x + dir * u * len * (.25 + .75 * wind), y + k * .1 + u * len * (1 - wind) * .95 + Math.sin(u * 5.5 - t * 5.5 + k * .9) * .11 * u * (wind + .12), wd * (1 - u * .82)]); } T.chain(q, f, .6); } };
    if (H === "long") { T.blob([[.2, .02], [-.2, -.08], [-.55, .2], [-.62, 1], [-.66, 1.9], [-.2, 2.0], [-.08, 1.2], [.05, .5]]); }
    const hair = HAIR[H]; if (hair) T.blob(hair); T.blob([...shape, [-.3, 1.32], [-.5, .7], [-.5, .25], [-.15, -.01]]); if (hair) { T.blob(hair, K.ink, 0); T.line([...hair.slice(-3), hair[0]], .014, K.fold); }
    // the ear, the eye with its lashes, and what light there is on them
    if (!["pallu", "scarf", "long", "bob"].includes(H)) T.line([[-.1, .5], [-.15, .42], [-.08, .37], [-.01, .44], [-.05, .56], [-.08, .64]], .016, K.fold);
    const blink = p.shut || (t + (p.ph || 0)) % 4.3 < .14; if (!p.shades) { T.line([[.25, .455], [.31, blink ? .468 : .432], [.375, blink ? .478 : .44]], .012, K.fold); if (w || kid) T.line([[.37, blink ? .475 : .44], [.43, blink ? .5 : .415]], .013); }
    if (w && !kid) { T.line([[-.07, .66], [-.07, .72]], .012, K.gold); T.oval(-.07, .77, .042, .06, K.gold, 0, .5); if (H === "pallu") T.oval(.452, .655, .012, .014, K.gold, 0, 0); }
    if (p.tache) T.blob([[.37, .695], [.45, .71], [.478, .748], [.36, .762], [.22, .775], [.2, .74]], K.ink, 0);
    if (p.beard) T.blob([[.41, .72], [.46, .755], [.43, .86], [.44, 1.0], [.34, 1.2], [.12, 1.26], [-.05, 1.0], [-.1, .62], [.0, .66], [.14, .78], [.3, .74]], K.ink, 0);
    if (H === "short" || H === "mop" || H === "bob") ;
    else if (H === "bun" || H === "tail" || H === "hat" || H === "plaits") { T.oval(-.62, .55, .24, .22); if (H === "tail") stream(-.55, .35, 3, 1, .12); if (H === "plaits") for (let i = 0; i < 8; i++) T.oval(-.36 + i * .02, .82 + i * .16, .11 - i * .004, .1, K.ink, 0, .6); if (H === "hat") { T.blob([[.36, .1], [.28, -.16], [-.1, -.24], [-.46, -.1], [-.5, .12], [-.05, .08]], K.cloth2); T.flat([[-.62, .1], [.56, .05], [.58, .11], [-.62, .17]], K.cloth2); T.oval(.14, -.08, .09, .08, K.red, 0, .6); } }
    else if (H === "long") { if (wind > .2) stream(-.1, .5, 5, 1.1, .07, K.ink, 1); }
    else if (H === "pallu") { T.blob([[.27, .12], [.24, -.08], [-.1, -.17], [-.6, .05], [-.72, .8], [-.9, 1.8], [-.5, 2.6], [.42, 2.3], [.3, 1.6], [-.02, 1.2], [-.06, .7], [.08, .34]], K.cloth2); T.line([[.24, -.05], [.08, .32], [-.05, .7], [-.0, 1.2], [.3, 1.6], [.42, 2.3]], .05, K.gold); }
    else if (H === "scarf") { T.blob([[.36, .15], [.24, -.07], [-.12, -.14], [-.56, .06], [-.6, .7], [-.4, 1.08], [.1, 1.16], [.24, 1.08], [.1, .84], [.06, .44], [.16, .26]], K.red); stream(.1, 1.12, 2, 1.7, .11, K.red, 1); for (const [x, y] of [[-.1, .1], [-.25, .35], [-.12, .62], [-.35, .7], [.06, .04]]) T.oval(x, y, .03, .03, K.pale, 0, 0); }
    else if (H === "turban") { T.blob([[.44, .2], [.47, -.02], [.24, -.27], [-.2, -.34], [-.62, -.08], [-.62, .3], [-.3, .4], [.1, .28]], K.cloth); for (let i = 0; i < 4; i++) T.line([[-.55 + i * .08, .28 - i * .13], [-.05, .08 - i * .1], [.43 - i * .05, .13 - i * .1]], .018, K.fold); }
    else { const back = [[.02, .2], [-.5, .14], [-.5, .66], [-.32, .8], [-.18, .5], [-.1, .3], [.0, .48]]; T.blob(back);
      if (H === "karakul") T.flat([[.42, .2], [.34, -.26], [-.46, -.2], [-.54, .26]], K.cloth2);
      else if (H === "flat") T.blob([[.66, .2], [.44, .0], [.05, -.13], [-.45, -.04], [-.58, .22], [-.1, .22], [.36, .17]], K.cloth2);
      else if (H === "bowler") { T.blob([[.38, .12], [.32, -.24], [-.05, -.37], [-.4, -.22], [-.46, .12], [0, .16]], K.dark); T.chain([[-.62, .06, .035], [-.1, .16, .035], [.3, .15, .035], [.6, .05, .03]], K.dark); }
      else { const cb = H === "cowboy", f = H === "panama" ? K.straw : K.cloth2; T.blob([[.38, .14], [.35, -.28], [.16, -.38], [-.05, -.28], [-.26, -.4], [-.42, -.24], [-.48, .14], [0, .2]], f); T.line([[-.46, .07], [0, .13], [.38, .08]], .08, K.dark); T.chain(cb ? [[-.9, -.08, .03], [-.3, .18, .045], [.4, .18, .045], [.86, -.02, .03]] : [[-.68, .08, .03], [-.1, .19, .035], [.36, .18, .035], [.68, .12, .028]], f); } }
    if (p.shades) { T.blob([[.24, .39], [.43, .38], [.425, .5], [.36, .56], [.26, .53]], K.dark); T.line([[.25, .43], [-.1, .42]], .025, K.dark); T.line([[.3, .42], [.36, .41]], .014, K.eye); }
    if (p.cans) { T.oval(-.08, .5, .14, .19, K.tin); T.line([[-.08, .32], [-.1, .02], [-.16, -.12]], .06, K.dark); }
    c.restore();
  }

  function create(cv, ride, view) {
    const c = cv.getContext("2d"), S = { W: 0, H: 0, sill: 0, q: 1, a: 0, ride: "", year: 0, all: [], slot: [null, null], wait: [1.2, 8], last: ["", ""], n: 0, want: null, t: 0, off: false };
    const cast = o => (CAST[["byroad", "home"].includes(o.ride) && !SOUTH_ASIA.includes(o.place) ? "abroad" : o.ride] || CAST.abroad).filter(x => o.year >= (x[2] || 0) && o.year <= (x[3] || 9999));
    const people = o => { const l = cast(o); return l.concat(also(o.ride, o.year, l)); }, chance = m => { const w = (WHEN[m] || [1, 1, 1, 1, 1])[hourOf(ride.S)]; return wetness(ride.S) ? m === "drops" ? WET.drops : w * (WET[m] ?? 1) : w; };
    function next(side) {
      const other = S.slot[1 - side], busy = m => other && (other.m === m || m === "sip" && other.m === "harp"), pool = S.all.filter(x => x[0] !== S.last[side] && !busy(x[0]) && !(side && S.ride === "boxcar" && x[0] === "strum")); if (!pool.length) return null;
      // the likelier for the hour the oftener; the first to be seen is what the hour is best known by
      const h = hash(`${S.seed}|${S.n}`), odds = pool.map(x => chance(x[0]) / pool.filter(y => y[0] === x[0]).length), sum = odds.reduce((a, b) => a + b, 0); if (!sum) return null;
      let k = h % 1000 / 1000 * sum, i = 0; while (i < pool.length - 1 && (k -= odds[i]) >= 0) i++; if (S.n === 0) i = odds.indexOf(Math.max(...odds)); if (!odds[i]) return null;
      const got = pool[i]; S.n++; S.last[side] = got[0]; return { m: got[0], p: { ...got[1], ph: h % 9 }, t: 0, hold: HOLD[got[0]], h: (h >>> 8) % 100 / 100 };
    }

    // ---- the moments: k says how far someone has come in (0 away, 1 there), s how long they have been there
    const M = {
      sip(T, K, u, P, y1, k, s, p) {
        const up = s < 2 ? 0 : s < 3.3 ? ease((s - 2) / 1.3) : s < 5.2 ? 1 : s < 6.6 ? 1 - ease((s - 5.2) / 1.4) : 0, fx = lerp(-.75, .06, k) * u, fy = y1 - 1.72 * u;
        T.at(fx, fy, 0, () => face(c, T, K, { ...p, tilt: .05 - up * .15 + Math.sin(s * .5) * .015 }, s + 1), u);
        const rest = [fx + .98 * u, y1 - .62 * P], lip = [fx + .73 * u, fy + .97 * u], x = lerp(rest[0], lip[0], up), y = lerp(rest[1], lip[1], up), tilt = -up * .62, tea = p.cup === "tea", g = tilt + (tea ? -.1 : -.12);
        const wrist = tea ? [x + .1 * P, y + .72 * P] : [x - .74 * P * Math.cos(g) - .2 * P * Math.sin(g), y + .2 * P * Math.cos(g) - .74 * P * Math.sin(g)];
        if (!up && ["kulhad", "glass", "mug", "tea"].includes(p.cup)) steam(T, K, x, y - .8 * P, P, s);
        if (tea) { T.at(x, y, tilt, () => CUP.tea(T, K), P); arm(T, K, [fx + .5 * u, y1 + 1.6 * P], [x - .12 * P, y + 1.0 * P], p.sleeve, P); T.at(x - .12 * P, y + 1.0 * P, -1.25 + tilt * .5, () => HAND.pinch(T, { pinky: 1 }), P * .92); return; }
        arm(T, K, [fx + .1 * u, y1 + 1.5 * P], wrist, p.sleeve, P); T.at(x, y, tilt, () => CUP[p.cup](T, K), P); T.at(wrist[0], wrist[1], g, () => HAND.grip(T, { r: .4, thumb: -.62 }), P);
      },
      point(T, K, u, P, y1, k, s, p) { const y = y1 - lerp(1.5, 2.15, p.h ?? .5) * u * .8, sway = Math.sin(s * .9) * .05, g = -.12 + sway - (1 - k) * .1, x = lerp(-3, 1.35, k) * P + Math.sin(s * 2.2) * .03 * P; arm(T, K, [x - 3.4 * P, y + 1.5 * P], [x, y], p.sleeve, P); T.at(x, y, g, () => HAND.point(T), P); },
      // asleep against the window, the head sinking a little at a time and coming up with a start
      doze(T, K, u, P, y1, k, s, p) { const n = s % 6.5, sink = n < 5.4 ? ease(n / 5.4) : 1 - ease((n - 5.4) / .5); T.at(lerp(-.8, .12, k) * u, y1 - 1.6 * u + sink * .03 * u, 0, () => face(c, T, K, { ...p, shut: 1, shawl: 1, tilt: .16 + sink * .17 + Math.sin(s * 1.25) * .012 }, s), u); },
      yawn(T, K, u, P, y1, k, s, p) {
        const up = ease((s - 1.4) / .8) * (1 - ease((s - 4.8) / .9)), fx = lerp(-.75, .06, k) * u, fy = y1 - 1.74 * u, tilt = .05 - up * .24; T.at(fx, fy, 0, () => face(c, T, K, { ...p, shut: up > .3, tilt }, s + 1), u);
        const w = [fx + lerp(1.1, .74, up) * u, lerp(y1 + 1.4 * P, fy + 1.1 * u, up)]; arm(T, K, [fx + .9 * u, y1 + 2.2 * P], w, p.sleeve || "shirt", P); T.at(w[0], w[1], -2.25, () => HAND.grip(T, { r: .4, curl: .1, thumb: .1 }), P);
      },
      // a hand held flat over the brow against the glare
      shade(T, K, u, P, y1, k, s, p) { const up = ease((s - .8) / .9), fx = lerp(-.75, .02, k) * u, fy = y1 - 1.74 * u, look = Math.sin(s * .7) * .05; T.at(fx, fy, 0, () => face(c, T, K, { ...p, tilt: look }, s), u); const w = [fx + (1.02 + look * .5) * u, lerp(y1 + 1.4 * P, fy + .3 * u, up)]; arm(T, K, [fx + 1.05 * u, y1 + 1.9 * P], w, p.sleeve || "shirt", P); T.at(w[0], w[1], -3.0 + look, () => HAND.flat(T, { up: -.6, tuck: 1 }), P * .95); },
      // an open palm held out to the rain, and the drops that land on it
      drops(T, K, u, P, y1, k, s, p) {
        const x = lerp(-3, 1.7, k) * P + Math.sin(s * .9) * .06 * P, y = y1 - 1.55 * P + Math.sin(s * 1.4) * .05 * P; arm(T, K, [x - 3.4 * P, y + 1.25 * P], [x, y], p.sleeve, P); T.at(x, y, -.06, () => HAND.flat(T, {}), P);
        for (let i = 0; i < 5; i++) { const v = (s * 1.7 + i * .37) % 1, X = x + (.45 + (i * .618 % 1) * 1.25) * P, Y = y - .16 * P; if (v < .6) { const d = Y - (.6 - v) * 3.4 * P; T.line([[X, d - .2 * P], [X, d]], .03 * P, K.drop); } else for (const a of [-1, -.35, .4, 1]) { const q = (v - .6) / .4; T.oval(X + a * q * .26 * P, Y - Math.sin(q * Math.PI) * (.3 - Math.abs(a) * .1) * P, .032 * P, .032 * P, K.drop, 0, 0); } }
      },
      // joined hands for the rising sun
      pray(T, K, u, P, y1, k, s, p) { const x = 1.75 * P, y = y1 - lerp(-2.6, .62, k) * P, g = -1.42 + Math.sin(s * .8) * .03; arm(T, K, [x + 1.5 * P, y1 + 1.9 * P], [x + .16 * P, y + .06 * P], p.sleeve, P); arm(T, K, [x - 1.7 * P, y1 + 1.9 * P], [x, y], p.sleeve, P); T.at(x, y, g, () => T.whole(() => { T.chain([[.5, .2, .2], [1.0, .17, .13], [1.55, .1, .12], [2.0, .06, .09]], undefined, 2); T.chain([[.5, -.02, .24], [1.0, -.02, .14], [1.58, 0, .125], [2.08, .02, .09]], undefined, 2); T.blob([[-.14, -.2], [.35, -.26], [.95, -.17], [1.05, .1], [.9, .32], [.3, .33], [-.14, .24]]); T.chain([[.3, -.2, .15], [.75, -.3, .125], [1.1, -.24, .095]], undefined, 2); T.oval(-.06, 0, .24, .215); }), P); },
      // a hurricane lantern held up to the dark, and the light it throws
      lamp(T, K, u, P, y1, k, s, p) {
        const x = lerp(-3, 1.6, k) * P, y = y1 - 2.75 * P + Math.sin(s * 1.1) * .04 * P, sw = Math.sin(s * 1.9) * .06, f = .88 + .08 * Math.sin(s * 11) + .04 * Math.sin(s * 23), X = x + .35 * P, Y = y + 1.35 * P, g = c.createRadialGradient(X, Y, 0, X, Y, 3.6 * P); g.addColorStop(0, `rgba(255,190,96,${.5 * f * k})`); g.addColorStop(.35, `rgba(255,164,70,${.16 * f * k})`); g.addColorStop(1, "rgba(255,150,60,0)"); c.fillStyle = g; c.fillRect(X - 3.6 * P, Y - 3.6 * P, 7.2 * P, 7.2 * P);
        arm(T, K, [x - 2.4 * P, y + 2.6 * P], [x - .55 * P, y + .3 * P], p.sleeve, P); T.at(x + .3 * P, y + .05 * P, sw, () => { T.part(() => { c.moveTo(-.5, 1.0); c.quadraticCurveTo(-.55, 0, 0, 0); c.quadraticCurveTo(.55, 0, .5, 1.0); }, "rgba(0,0,0,0)"); T.line([[-.5, 1], [-.44, .3], [0, 0], [.44, .3], [.5, 1]], .06, K.dark); T.flat([[-.26, .42], [.26, .42], [.36, .72], [-.36, .72]], K.dark); T.blob([[-.32, .74], [.32, .74], [.46, 1.2], [.32, 1.72], [-.32, 1.72], [-.46, 1.2]], `rgba(255,${200 + 20 * f | 0},130,.62)`); T.oval(0, 1.36, .12 * f, .26 * f, "rgba(255,246,206,.95)", 0, 0); T.line([[-.5, .8], [-.52, 1.8]], .055, K.dark); T.line([[.5, .8], [.52, 1.8]], .055, K.dark); T.flat([[-.56, 1.74], [.56, 1.74], [.62, 2.2], [-.62, 2.2]], K.dark); }, P); T.at(x - .55 * P, y + .3 * P, -.32, () => HAND.grip(T, { r: .24, curl: 1.2, thumb: -.2 }), P);
      },
      wave(T, K, u, P, y1, k, s, p) { const g = -Math.PI / 2 + Math.sin(s * 6.4) * .3 * k + .12, x = 1.9 * P, y = y1 - lerp(-2.4, 1.35, k) * P, el = [x - .7 * P, y + 2.6 * P], w = [x + Math.sin(s * 6.4 - .5) * .16 * P, y]; arm(T, K, el, w, p.sleeve, P); T.at(w[0], w[1], g, () => HAND.open(T, { s: Math.sin(s * 6.4 - 1) }), P); },
      gaze(T, K, u, P, y1, k, s, p) { T.at(lerp(-.75, .1 + .06 * Math.sin(s * .4), k) * u, y1 - 1.78 * u, 0, () => face(c, T, K, { ...p, tilt: .02 + Math.sin(s * .55) * .05 }, s), u); },
      scarf(T, K, u, P, y1, k, s, p) { const up = ease((s - 5) / 1.2) * (1 - ease((s - 8.5) / 1.2)), fx = lerp(-.75, .12, k) * u, fy = y1 - 1.78 * u; T.at(fx, fy, 0, () => face(c, T, K, { ...p, tilt: -.04 + Math.sin(s * .5) * .04 }, s), u); if (up > .01) { const w = [fx + .62 * u, lerp(y1 + P, fy + .98 * u, up)]; arm(T, K, [fx + .8 * u, y1 + 2 * P], w, "bangles", P); T.at(w[0], w[1], -2.0, () => HAND.pinch(T, {}), P * .9); } },
      child(T, K, u, P, y1, k, s, p) {
        const v = u * .8, Q = P * .66, fx = lerp(-.75, .16, k) * u, fy = y1 - 1.28 * v, up = ease((s - 2.6) / .7) * (1 - ease((s - 7.4) / .8)); T.at(fx, fy, 0, () => face(c, T, K, { ...p, kid: 1, tilt: -.07 + Math.sin(s * 1.1) * .05 }, s), v);
        const w = [fx + lerp(.55, .98, up) * v, lerp(y1 - .28 * Q, fy + .78 * v, up)]; arm(T, K, [fx - .1 * v, y1 + .9 * Q], w, "shirt", Q); if (up > .35) T.at(w[0], w[1], -.3 + Math.sin(s * 5) * .05, () => HAND.point(T), Q); else T.at(w[0], w[1], .02, () => HAND.grip(T, { r: .36, curl: .5, thumb: -.1 }), Q);
      },
      bar(T, K, u, P, y1, k, s, p) { const top = S.W < 700 ? 14 : 30, n = S.W < 700 ? 4 : 5, h = y1 - top - (S.W < 700 ? 6 : 12), yb = top + h * 4 / (n + 1), x = S.W * (S.W < 700 ? .2 : .13), w = [x, lerp(y1 + 1.6 * P, yb + .82 * P, k)], idle = Math.sin(s * 1.1) * .02; arm(T, K, [x - .9 * P, y1 + 2.4 * P], w, p.sleeve, P); T.at(w[0], w[1], -Math.PI / 2 + idle, () => HAND.grip(T, { r: .22, curl: 1.5 + (Math.sin(s * 2.4) > .8 ? -.3 : 0), thumb: -.12 }), P); },
      fan(T, K, u, P, y1, k, s, p) { const g = Math.sin(s * 4.2) * .26, x = 1.7 * P, y = y1 - lerp(-3.6, .75, k) * P; arm(T, K, [x - 1.7 * P, y + 2 * P], [x, y], p.sleeve, P); T.at(x + .75 * P, y - .3 * P, g + .12, () => { T.line([[0, .75], [0, -.7]], .13, K.wood); T.blob([[0, -.55], [.62, -.8], [.86, -1.5], [.5, -2.1], [0, -2.25], [-.5, -2.1], [-.86, -1.5], [-.62, -.8]], K.straw); for (let i = -4; i <= 4; i++) T.line([[0, -.6], [i * .19, -2.12 + Math.abs(i) * .1]], .02, K.fold); T.line([[-.8, -1.45], [-.3, -1.62], [.3, -1.62], [.8, -1.45]], .035, K.red); }, P); T.at(x, y, -.35 + g * .35, () => HAND.grip(T, { r: .27, curl: 1, thumb: -.75 }), P); },
      paper(T, K, u, P, y1, k, s, p) {
        const x = lerp(-3.6, 0, k) * P, f = Math.sin(s * 1.3) * .03, y = y1 - 2.95 * P, w = [x + 3.05 * P, y + 2.75 * P], q = [[-1.2, .2], [2.5 + f, -.05], [2.75 + f, 3.6], [-1.2, 3.7]].map(([a, b]) => [x + a * P, y + b * P]);
        arm(T, K, [w[0] - 1.2 * P, y1 + 2.4 * P], w, p.sleeve, P); T.at(w[0], w[1], -1.95, () => HAND.open(T, { s: 3 }), P); T.flat(q, K.pale); const ln = (a, b, d, e, wd, f2) => T.line([[x + a * P, y + b * P], [x + d * P, y + e * P]], wd * P, f2);
        ln(-.6, .5, 2.3 + f, .37, .16, K.print); ln(-.6, .72, 1.5, .64, .05, K.print); for (const [a, b] of [[-.7, .25], [.42, 1.32], [1.5, 2.34]]) for (let i = 0; i < 15; i++) ln(a + i * .012, .98 + i * .155 - a * .03, b - (i % 5 === 4 ? .3 : 0) + i * .012, .98 + i * .155 - b * .03, .035, K.print2); T.flat([[.42, 1.02], [1.3, 1, 0], [1.34, 1.75], [.45, 1.78]].map(([a, b]) => [x + a * P, y + b * P]), K.print2, 0);
        T.at(w[0], w[1], -1.95, () => T.whole(() => thumb(T, -.62, .35, .34, -.2)), P);
      },
      radio(T, K, u, P, y1, k, s, p) {
        const x = lerp(-3, .35, k) * P, y = y1 - 1.62 * P, dial = Math.sin(s * .8) * .5; T.line([[x + 2.25 * P, y + .1 * P], [x + 3 * P, y - 1.75 * P]], .045 * P, K.tin); T.flat([[0, 0], [2.4, 0], [2.4, 1.62], [0, 1.62]].map(([a, b]) => [x + a * P, y + b * P]), K.wood); T.flat([[.12, .14], [1.42, .14], [1.42, 1.48], [.12, 1.48]].map(([a, b]) => [x + a * P, y + b * P]), K.dark, 0); for (let i = 0; i < 9; i++) T.line([[x + (.2 + i * .142) * P, y + .22 * P], [x + (.2 + i * .142) * P, y + 1.4 * P]], .035 * P, K.tin); T.flat([[1.55, .18], [2.28, .18], [2.28, .5], [1.55, .5]].map(([a, b]) => [x + a * P, y + b * P]), K.pale, 0); T.line([[x + (1.92 + dial * .5) * P, y + .2 * P], [x + (1.92 + dial * .5) * P, y + .48 * P]], .04 * P, K.red); T.oval(x + 1.92 * P, y + 1.02 * P, .27 * P, .27 * P, K.tin);
        const w = [x + 2.95 * P, y + 1.95 * P]; arm(T, K, [x + 2.2 * P, y1 + 3 * P], w, p.sleeve, P); T.at(w[0], w[1], -2.15 + dial * .16, () => { T.at(0, 0, 0, () => HAND.pinch(T, {}), 1); }, P * .92);
      },
      phone(T, K, u, P, y1, k, s, p) {
        const x = lerp(-1.6, 1.75, k) * P, y = y1 - 1.72 * P + Math.sin(s * 1.2) * .03 * P, snap = s % 4.6 > 4.4, w = [x - .35 * P, y + 1.5 * P], bw = 1.5, bh = 2.9; arm(T, K, [x - 1.6 * P, y1 + 2.4 * P], w, p.sleeve, P); T.at(w[0], w[1], -1.35, () => T.whole(() => { palm(T); T.oval(-.06, 0, .24, .215); }), P);
        T.at(x, y, .04 + Math.sin(s * .7) * .02, () => { for (let i = 0; i < 3; i++) T.chain([[.5, .22 + i * .27, .12], [bw / 2 + .06, .2 + i * .27, .115], [bw / 2 + .1, .2 + i * .27, .1]]); T.part(() => c.roundRect(-bw / 2, -bh / 2, bw, bh, .2), K.dark); const a = -bw / 2 + .09, b = -bh / 2 + .14, e = bw - .18, f = bh - .28;
          if (view && view.width) { const r = view.width / S.W, sw = S.W * .2, sh = sw * f / e, sx = clamp(S.flip ? S.W - x - sw * .5 : x - sw * .5, 0, S.W - sw) , sy = clamp((y1 - sh) * .62, 0, y1); c.save(); c.beginPath(); c.roundRect(a, b, e, f, .1); c.clip(); if (S.flip) { c.translate(a + e, b); c.scale(-1, 1); c.translate(-a, -b); } c.filter = "none"; c.drawImage(view, sx * r, sy * r, sw * r, Math.min(sh, y1 - sy) * r, a, b, e, f); c.restore(); }
          c.fillStyle = "rgba(0,0,0,.35)"; c.fillRect(a, b + f - .42, e, .42); T.oval(0, b + f - .21, .13, .13, "rgba(255,255,255,.92)", 0, 0); if (snap) { c.fillStyle = "rgba(255,255,255,.75)"; c.fillRect(a, b, e, f); } const tap = snap ? 0 : .1; T.chain([[-bw / 2 - .18, 1.25, .2], [-bw / 2 + .08, .98 + tap, .165], [-.16, 1.02 + tap, .13], [-.02, 1.08 + tap, .1]]); }, P);
      },
      camera(T, K, u, P, y1, k, s, p) { const x = lerp(-2, 1.55, k) * P, y = y1 - lerp(.2, 1.75, k) * P, snap = s % 4 > 3.85 ? .05 : 0; arm(T, K, [x - 1.8 * P, y1 + 2 * P], [x - .95 * P, y + .85 * P], p.sleeve, P); arm(T, K, [x + .3 * P, y1 + 2.6 * P], [x + 1.05 * P, y + .95 * P], p.sleeve, P); T.at(x, y, Math.sin(s * .8) * .02, () => { T.part(() => c.roundRect(-1.05, -.62, 2.1, 1.3, .14), K.dark); T.flat([[-.42, -.62], [-.3, -.92], [.3, -.92], [.42, -.62]], K.tin); T.flat([[-.14, -.84], [.14, -.84], [.14, -.68], [-.14, -.68]], K.eye, 0); T.flat([[-1.05, -.3], [1.05, -.3], [1.05, -.22], [-1.05, -.22]], K.tin, 0); T.flat([[.62, -.76 + snap], [.86, -.76 + snap], [.86, -.6], [.62, -.6]], K.tin); T.oval(-.72, -.46, .1, .1, K.tin); }, P); T.at(x - .95 * P, y + .85 * P, -1.25, () => HAND.grip(T, { r: .3, curl: .7, thumb: -.05 }), P * .92); c.save(); c.translate(x + 1.05 * P, y + .95 * P); c.scale(-1, 1); T.at(0, 0, -1.25, () => HAND.grip(T, { r: .3, curl: .6 + snap * 4, thumb: -.05 }), P * .92); c.restore(); },
      harp(T, K, u, P, y1, k, s, p) {
        const sl = Math.sin(s * 2.1) * .035, fx = lerp(-.75, .0, k) * u, fy = y1 - 1.74 * u, tilt = .05 + Math.sin(s * 2.1) * .03, flap = (.5 + .5 * Math.sin(s * 7)) * .28;
        const x = fx + (.5 + sl) * u, y = fy + .765 * u, w = [x + .95 * P, y + 1.32 * P];
        T.at(x, y, tilt, () => { T.flat([[-.16, -.15], [.62, -.15], [.62, .15], [-.16, .15]], K.tin); T.line([[-.1, 0], [.58, 0]], .05, K.ink); }, P); T.at(fx, fy, 0, () => face(c, T, K, { ...p, tilt }, s), u);
        arm(T, K, [fx + .5 * u, y1 + 1.6 * P], w, p.sleeve, P); T.at(w[0], w[1], -1.86 + flap * .5, () => HAND.grip(T, { r: .4, curl: .05 - flap, thumb: -.75 }), P);
      },
      strum(T, K, u, P, y1, k, s, p) { const x = lerp(-3.4, 0, k) * P, y = y1 + .35 * P, g = -.5 + Math.sin(s * 1.6) * .015, ch = Math.floor(s / 2.1) % 3, w = 2.55 + ch * .34; T.at(x, y, g, () => { T.flat([[-1, -.27], [4.5, -.19], [4.5, .19], [-1, .27]], K.wood); for (let i = 0; i < 13; i++) T.line([[4.4 - i * .42, -.2 - i * .004], [4.4 - i * .42, .2 + i * .004]], .03, K.tin); T.blob([[4.45, -.2], [5.0, -.36], [5.75, -.3], [5.8, .3], [5.0, .36], [4.45, .2]], K.wood); for (let i = 0; i < 3; i++) { T.oval(4.85 + i * .32, -.46, .09, .1, K.pale, 0, .5); T.oval(4.85 + i * .32, .46, .09, .1, K.pale, 0, .5); } for (let i = 0; i < 6; i++) T.line([[-1, -.18 + i * .072], [4.9, -.13 + i * .052 + Math.sin(s * 40 + i) * .004]], .013, K.pale); }, P);
        const X = x + Math.cos(g) * w * P, Y = y + Math.sin(g) * w * P, wr = [X + .35 * P, Y + 1.05 * P]; arm(T, K, [X - .5 * P, y1 + 3 * P], wr, p.sleeve, P); T.at(wr[0], wr[1], -Math.PI / 2 - .32, () => HAND.grip(T, { r: .34, curl: .8 - ch * .15, thumb: -.15 }), P * .95); },
      knit(T, K, u, P, y1, k, s, p) { const y = y1 - lerp(-2, .75, k) * P, a = Math.sin(s * 6) * .1, x = 1.55 * P; T.blob([[-.7, .1], [.1, -.1], [1.0, .1], [1.15, 1.2], [1, 2.4], [-.7, 2.4], [-.85, 1.1]].map(([q, r]) => [x + (q + .45) * P, y + r * P]), K.red); for (let i = 0; i < 8; i++) T.line([[x - .25 * P, y + (.3 + i * .2) * P], [x + 1.45 * P, y + (.26 + i * .2) * P]], .025 * P, K.fold); T.line([[x + (-.5 + a) * P, y - .95 * P], [x + (1.35 + a) * P, y + .3 * P]], .075 * P, K.pale); T.line([[x + (1.75 - a) * P, y - .95 * P], [x + (-.2 - a) * P, y + .3 * P]], .075 * P, K.pale); T.line([[x + (1.3 - a) * P, y - .1 * P], [x + 2.2 * P, y + .3 * P], [x + 2.4 * P, y1 + P]], .035 * P, K.red); arm(T, K, [x - 2.2 * P, y1 + 1.1 * P], [x - (.85 - a) * P, y + .35 * P], p.sleeve, P); T.at(x - (.85 - a) * P, y + .35 * P, -.42 + a, () => HAND.pinch(T, {}), P * .9); arm(T, K, [x + 3 * P, y1 + 1.6 * P], [x + (2.1 - a) * P, y + .5 * P], p.sleeve, P); c.save(); c.translate(x + (2.1 - a) * P, y + .5 * P); c.scale(-1, 1); T.at(0, 0, -.5 - a, () => HAND.pinch(T, {}), P * .9); c.restore(); },
      strap(T, K, u, P, y1, k, s, p) { const x = 1.7 * P + Math.sin(s * 1.3) * .08 * P, y = y1 * .3 + lerp(4 * P, 0, k), sw = Math.sin(s * 1.3) * .04; T.line([[x - .1 * P, -20], [x, y1 * .3 - .62 * P]], .16 * P, K.dark); T.part(() => { c.moveTo(x, y1 * .3 - .72 * P); c.lineTo(x + .82 * P, y1 * .3 + .16 * P); c.lineTo(x - .82 * P, y1 * .3 + .16 * P); c.closePath(); c.moveTo(x, y1 * .3 - .42 * P); c.lineTo(x - .5 * P, y1 * .3 + .02 * P); c.lineTo(x + .5 * P, y1 * .3 + .02 * P); c.closePath(); }, K.tin); const w = [x, y + 1.12 * P]; arm(T, K, [x - .9 * P, y1 + 2.5 * P], w, p.sleeve, P); T.at(w[0], w[1], -Math.PI / 2 + sw, () => HAND.grip(T, { r: .27, curl: 1.1, thumb: -.2 }), P); },
      // fingers that keep the song's time on the sill
      tap(T, K, u, P, y1, k, s, p) { const x = lerp(-2.6, 1.5, k) * P, y = y1 - .78 * P, b = K.bpm ? K.beat * 2 % 1 : s * 1.6 % 1, hit = i => Math.max(0, Math.sin(clamp((b - i * .07) * 1.5, 0, 1) * Math.PI)); arm(T, K, [x - 3.4 * P, y + .5 * P], [x, y], p.sleeve, P); T.at(x, y, .06, () => { for (const i of [3, 2, 1, 0]) finger(T, i, [-.02 - hit(3 - i) * .3, .62, .62], { x: .86 + (3 - i) * .1, y: .02 + (3 - i) * .03, k: 1 }); T.blob([[-.12, -.23], [.3, -.3], [.8, -.24], [1.18, -.06], [1.14, .16], [.7, .26], [-.12, .23]]); thumb(T, .42, .25, .42, .1); }, P); },
      // the driver, all the while: hands on the wheel
      wheel(T, K, u, P, y1, k, s, p) { const R = 2.15 * P, x = -.35 * P, y = y1 + .55 * P, turn = Math.sin(s * .8) * .09 + Math.sin(s * .33) * .06; c.strokeStyle = K.rim; c.lineWidth = .3 * P + 3 * K.px; c.beginPath(); c.ellipse(x, y, R * .8, R, .1, 0, TAU); c.stroke(); c.strokeStyle = K.dark; c.lineWidth = .3 * P; c.stroke(); T.at(x, y, turn, () => { T.line([[0, 0], [1.6, -.5]], .22, K.dark); T.line([[0, 0], [-.4, -2]], .22, K.dark); }, P); for (const a of [-.62, -1.28]) { const X = x + Math.cos(a + turn) * R * .8, Y = y + Math.sin(a + turn) * R, w = [X - .62 * P, Y + (a < -1 ? .62 : .78) * P]; arm(T, K, [w[0] - 2.6 * P, w[1] + 1.4 * P], w, p.sleeve, P); T.at(w[0], w[1], -.75, () => HAND.grip(T, { r: .27, curl: 1.1, thumb: -.35 }), P * .95); } } };
    function steam(T, K, x, y, P, s) { for (let i = 0; i < 4; i++) { const v = (s * .3 + i / 4) % 1, d = Math.sin((s + i) * 1.7) * .16; c.strokeStyle = `rgba(250,246,238,${.42 * Math.sin(v * Math.PI)})`; c.lineWidth = .085 * P; c.lineCap = "round"; const X = x + (i - 1.5) * .17 * P, Y = y - v * 1.3 * P; c.beginPath(); c.moveTo(X, Y); c.bezierCurveTo(X + d * P, Y - .22 * P, X - d * P, Y - .42 * P, X + d * .5 * P, Y - .66 * P); c.stroke(); } }

    return { S, moments: Object.keys(M),
      resize(W, H, sill) { Object.assign(S, { W, H, sill, q: Math.min(1.5, devicePixelRatio || 1) }); cv.width = W * S.q; cv.height = H * S.q; },
      set(o) { S.want = { ...o }; },
      frame(dt) {
        const { W, H, sill, q } = S, R = ride.S; if (!W || !H) return; dt = Math.min(dt, .1); S.t += dt;
        // on the same ride they stay; another carriage has other people, who come once the mist has brought it
        const w = S.want; if (w && w.ride === S.ride) { S.all = people(w); S.year = w.year; S.want = null; } const go = !!S.want; S.a = R.still ? +!S.off : clamp(S.a + (S.off ? -dt / .5 : go ? -dt / 1.2 : dt / 1.6), 0, 1);
        if (go && !S.off && (S.a <= 0 || !S.ride || R.still) && w.ride === R.ride) { S.ride = w.ride; S.year = w.year; S.seed = w.seed; S.all = people(w); S.slot = [null, null]; S.last = ["", ""]; S.n = 0; S.wait = [1.4, 8.5]; S.wheel = 0; S.want = null; }
        c.setTransform(q, 0, 0, q, 0, 0); c.clearRect(0, 0, W, H); const L = R.light; if (!S.ride || S.a <= 0 || !L) return; cv.style.opacity = ease(S.a);
        const phone = W < 700, y1 = H - sill, vh = y1 - (phone ? 14 : 24), u = Math.min(vh * .37, W * (phone ? .5 : .2)), P = u * .43, night = L.night, car = CAR[S.ride];
        // life size: a head is about a third of a carriage window, a hand as long as a face
        const base = mix([30, 21, 18], [10, 12, 22], night), edge = mix(L.hor, L.haze, .3), tone = (f, k = .5) => rgb(mix(base, f, k * (1 - .5 * night)));
        const K = { t: S.t, px: 1, base, ink: rgb(base), rim: rgb(edge, .5 - .2 * night), thread: rgb(edge, .3 - .1 * night), eye: rgb(edge, .5), fold: rgb(edge, .16), dark: rgb(mix(base, [0, 0, 0], .45)), cloth: tone([92, 74, 70], .34), cloth2: tone([78, 66, 84], .42), pale: tone([240, 228, 200], .72), sheet: tone([240, 228, 200], .5), print: rgb(base, .62), print2: rgb(base, .3), tin: tone([184, 192, 198], .56), clay: tone([190, 92, 50], .8), clay2: tone([222, 130, 80], .85), tea: tone([206, 128, 56], .85), glass: tone([214, 226, 224], .55), green: tone([70, 140, 96], .6), greenb: tone([60, 170, 110], .75), straw: tone([214, 172, 96], .72), wood: tone([150, 84, 42], .62), red: tone([192, 48, 58], .72), gold: tone([236, 184, 84], .85), shawl: tone([120, 74, 60], .5), drop: "rgba(222,234,244,.8)", wind: (["hills", "mambo", "riviera", "express", "boxcar"].includes(S.ride) ? .92 : ["golden", "byroad", "painted", "pickup", "taxi"].includes(S.ride) ? .5 : .06) * clamp(Math.abs(R.speed), 0, 1), bpm: R.bpm, beat: R.beat };
        const [bx, by] = R.shake || [0, 0], draw = (m, side, k, s, p, h) => { S.flip = !!side; c.save(); c.beginPath(); c.rect(0, 0, W, y1 + 1); c.clip(); c.translate(-bx * .5, -by * .7); if (side) { c.translate(W, 0); c.scale(-1, 1); } const T = tools(c, K); T.ellipse = (x, y, a, b) => c.ellipse(x, y, a, b, 0, 0, TAU); const at = T.at; T.at = (x, y, a, f, z = 1) => { const px = K.px; K.px = px / z; at(x, y, a, f, z); K.px = px; }; M[m](T, K, u, P, y1, k, s, { ...p, h }); c.restore(); };
        if (car && !phone) draw("wheel", 0, 1, S.t, { sleeve: car });
        for (const side of phone ? [0] : car ? [1] : [0, 1]) {
          let g = S.slot[side]; if (!g) { if (R.still || (S.wait[side] -= dt) <= 0) g = S.slot[side] = next(side); if (!g) continue; }
          if (!R.still && !chance(g.m) && g.t < 1.5 + g.hold) g.t = Math.max(1.5 + g.hold, g.t); g.t = R.still ? 4 : g.t + dt; const k = R.still ? 1 : ease(g.t / 1.5) * (1 - ease((g.t - 1.5 - g.hold) / 1.5)); if (g.t > 3 + g.hold) { S.slot[side] = null; S.wait[side] = 3 + hash(`${S.seed}|w${S.n}`) % 60 / 10; continue; }
          draw(g.m, side, k, g.t, night > .6 && g.p.shades ? { ...g.p, shades: 0 } : g.p, g.h);
        }
      } };
  }
  return { create, CAST };
})();
