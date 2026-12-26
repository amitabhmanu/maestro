// Fellow passengers of the gem ride (#atlas/gems): people in silhouette at the sides of the window, doing what
// people did on such a journey in the song's years: tea from a kulhad on the mail train, knitting in a British
// compartment, a mouth organ in a boxcar, a phone on the metro. Drawn by code, live, on their own canvas, dark
// against the light outside. Loaded with ride.js, whose light and motion they share.
const FOLK = (() => {
  const TAU = Math.PI * 2, clamp = (v, a, b) => Math.max(a, Math.min(b, v)), ease = t => t * t * (3 - 2 * t), lerp = (a, b, t) => a + (b - a) * t;
  const rgb = (c, a = 1) => `rgba(${c.map(v => Math.round(v)).join()},${a})`, mix = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));
  const hash = s => { let h = 2166136261; for (const c of String(s)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };

  // who rides: [what they do, hair or hat, more, from year, to year]
  const SOUTH_ASIA = ["bombay", "calcutta", "madras", "lahore", "karachi", "ind"];
  const CAST = {
    steam: [["kulhad", "turban", { tache: 1 }], ["fan", "pallu"], ["paper", "topi", { specs: 1 }], ["sleep", "turban", { beard: 1 }], ["tiffin", "short", { tache: 1 }], ["gaze", "pallu"]],
    golden: [["kulhad", "topi", { tache: 1 }], ["fan", "pallu"], ["paper", "short", { specs: 1 }], ["kulhad", "bun"], ["tiffin", "short", { tache: 1 }], ["point", "plaits", { child: 1 }], ["sleep", "turban", { beard: 1 }], ["radio", "quiff", {}, 1958], ["knit", "bun", { specs: 1 }]],
    express: [["kulhad", "short", { tache: 1 }], ["gaze", "long"], ["paper", "short", { specs: 1 }], ["walkman", "long", {}, 1984, 2004], ["phone", "short", {}, 2005], ["tiffin", "bun"], ["point", "plaits", { child: 1 }]],
    byroad: [["kulhad", "short", { tache: 1 }], ["fan", "pallu", {}, 0, 1975], ["paper", "short", { specs: 1 }], ["radio", "quiff", {}, 1958, 1992], ["sleep", "turban", { beard: 1 }], ["gaze", "plait"], ["phone", "short", {}, 2008]],
    abroad: [["paper", "fedora", {}, 0, 1968], ["sleep", "flat", {}, 0, 1990], ["book", "bun", { specs: 1 }], ["mug", "short"], ["walkman", "long", {}, 1980, 2004], ["phone", "short", {}, 2008], ["gaze", "long"]],
    painted: [["glass", "karakul", { tache: 1 }], ["gaze", "pallu"], ["radio", "short", { tache: 1 }, 1958], ["glass", "turban", { beard: 1 }], ["sleep", "karakul", { beard: 1 }], ["fan", "pallu"]],
    local: [["strap", "short", { bag: 1 }], ["phone", "short", {}, 2005], ["strap", "plait", { bag: 1 }], ["paper", "short", { specs: 1 }], ["sleep", "short"], ["walkman", "long", {}, 1984]],
    metro: [["phone", "long", {}, 2005], ["phone", "short", { cans: 1 }, 2008], ["paperCup", "bun"], ["strap", "short", { bag: 1 }], ["book", "bun", { specs: 1 }]],
    boxcar: [["harp", "flat"], ["guitar", "short"], ["sleep", "fedora", { beard: 1 }], ["mug", "flat", { beard: 1 }], ["guitar", "flat"]],
    british: [["paper", "bowler", { tache: 1 }, 0, 1975], ["knit", "hat", { specs: 1 }], ["teacup", "hat"], ["radio", "mop", {}, 1960, 1975], ["book", "bob"], ["paper", "mop", {}, 1964], ["walkman", "long", {}, 1980, 2004]],
    highway: [["mug", "fedora", {}, 0, 1968], ["book", "bob"], ["sleep", "cowboy"], ["guitar", "long", {}, 1964, 1985], ["paper", "short", { specs: 1 }], ["bottle", "tail"]],
    hills: [["wheel", "quiff"], ["scarf", "scarf", { shades: 1 }], ["camera", "bun", { shades: 1 }], ["harp", "quiff"]],
    taxi: [["wheel", "peaked", { tache: 1 }], ["scarf", "scarf", { shades: 1 }], ["paper", "short", { specs: 1 }], ["walkman", "long", {}, 1982], ["glass", "short", { tache: 1 }]],
    pickup: [["wheel", "cowboy"], ["bottle", "tail"], ["mug", "cowboy"], ["harp", "flat"]],
    mambo: [["wheel", "panama", { tache: 1 }], ["fan", "bun"], ["bottle", "panama"]],
    riviera: [["wheel", "beret"], ["scarf", "scarf", { shades: 1 }], ["camera", "bob", { shades: 1 }]] };
  const CAR = ["hills", "taxi", "pickup", "mambo", "riviera"];

  // ---- one figure: facing right, in heads (the crown is y 0, the chin y 1), y down
  function figure(c, p, t, K) {
    const ink = K.ink, hue = f => K.rim ? ink : f, cyc = (d, ph = 0) => ((t + p.ph + ph) % d) / d;
    const poly = (pts, f = ink) => { c.fillStyle = f; c.beginPath(); const n = pts.length, P = i => pts[(i + n) % n]; c.moveTo(...pts[0]); for (let i = 0; i < n; i++) { const a = P(i - 1), b = P(i), d = P(i + 1), e = P(i + 2); c.bezierCurveTo(b[0] + (d[0] - a[0]) / 6, b[1] + (d[1] - a[1]) / 6, d[0] - (e[0] - b[0]) / 6, d[1] - (e[1] - b[1]) / 6, d[0], d[1]); } c.fill(); };
    const flat = (pts, f = ink) => { c.fillStyle = f; c.beginPath(); pts.forEach((q, i) => i ? c.lineTo(...q) : c.moveTo(...q)); c.fill(); };
    const oval = (x, y, rx, ry, f = ink, a = 0) => { c.fillStyle = f; c.beginPath(); c.ellipse(x, y, rx, ry, a, 0, TAU); c.fill(); };
    const line = (pts, w, f = ink) => { c.strokeStyle = f; c.lineWidth = w; c.lineCap = c.lineJoin = "round"; c.beginPath(); pts.forEach((q, i) => i ? c.lineTo(...q) : c.moveTo(...q)); c.stroke(); };
    // raised now and then: up, held, down, and a rest
    const lift = (d, held = .2, ph = 0) => { const u = cyc(d, ph), r = .12; return u < r ? ease(u / r) : u < r + held ? 1 : u < 2 * r + held ? 1 - ease((u - r - held) / r) : 0; };
    // a thinning limb from the shoulder through a bending elbow to the hand
    const arm = (h, s = [-.1, 1.72], down = 1) => {
      const A = 1.12, B = 1.08; let dx = h[0] - s[0], dy = h[1] - s[1], d = Math.hypot(dx, dy); const D = Math.min(d, A + B - .02), k = Math.acos(clamp((A * A + D * D - B * B) / (2 * A * D), -1, 1)), a = Math.atan2(dy, dx) + k * down, e = [s[0] + Math.cos(a) * A, s[1] + Math.sin(a) * A];
      const limb = (a, b, w0, w1) => { const n = Math.atan2(b[1] - a[1], b[0] - a[0]) + Math.PI / 2, x = Math.cos(n), y = Math.sin(n); flat([[a[0] + x * w0, a[1] + y * w0], [b[0] + x * w1, b[1] + y * w1], [b[0] - x * w1, b[1] - y * w1], [a[0] - x * w0, a[1] - y * w0]]); oval(a[0], a[1], w0, w0); oval(b[0], b[1], w1, w1); };
      limb(s, e, p.woman ? .2 : .25, .16); limb(e, h, .16, .09); oval(h[0] + .03, h[1], .14, .11, ink, Math.atan2(h[1] - e[1], h[0] - e[0]));
    };
    const at = (x, y, a, f) => { c.save(); c.translate(x, y); c.rotate(a); f(); c.restore(); };
    const steam = (x, y) => { if (K.rim || !K.day) return; for (let i = 0; i < 3; i++) { const u = cyc(3.2, i * 1.07), w = Math.sin((t + i) * 1.8) * .1; c.strokeStyle = `rgba(245,240,232,${.34 * Math.sin(u * Math.PI)})`; c.lineWidth = .06; c.beginPath(); c.moveTo(x + (i - 1) * .1, y - u * .7); c.quadraticCurveTo(x + (i - 1) * .1 + w, y - u * .7 - .2, x + (i - 1) * .1 - w, y - u * .7 - .42); c.stroke(); } };
    const breath = Math.sin((t + p.ph) * 1.3) * .012, act = p.act; let tilt = Math.sin((t + p.ph) * .37) * .035, up = 0, over = () => {};
    let far = null, near = [.95, 2.62];
    const drink = (shape, hot) => { up = lift(10.5, .16); near = [lerp(1.02, .68, up), lerp(2.12, .93, up)]; tilt -= up * .13; over = () => { at(near[0] + .07, near[1] - .02, -up * .85, shape); if (hot) steam(near[0] + .08, near[1] - .34); }; };
    if (act === "kulhad") drink(() => { flat([[-.17, -.3], [.17, -.3], [.12, .16], [-.12, .16]], hue(K.clay)); oval(0, -.3, .17, .045, hue(K.clay2)); line([[-.15, -.13], [.15, -.13]], .025, hue(K.clay2)); }, 1);
    else if (act === "glass") drink(() => { flat([[-.12, -.28], [.12, -.28], [.095, .14], [-.095, .14]], hue(K.tea)); line([[-.12, -.28], [.12, -.28]], .03, hue(K.pale)); }, 1);
    else if (act === "teacup") { drink(() => { poly([[-.2, -.2], [.2, -.2], [.13, .04], [-.13, .04]], hue(K.pale)); line([[.2, -.14], [.28, -.1], [.2, -.03]], .035, hue(K.pale)); }, 1); far = [1.05, 2.42]; const o = over; over = () => { oval(1.15, 2.3, .3, .05, hue(K.pale)); o(); }; }
    else if (act === "mug") drink(() => { flat([[-.16, -.24], [.16, -.24], [.16, .14], [-.16, .14]], hue(K.tin)); line([[.16, -.16], [.27, -.12], [.27, .02], [.16, .06]], .04, hue(K.tin)); }, 1);
    else if (act === "paperCup") drink(() => { flat([[-.15, -.32], [.15, -.32], [.1, .16], [-.1, .16]], hue(K.pale)); flat([[-.17, -.38], [.17, -.38], [.17, -.3], [-.17, -.3]], ink); }, 0);
    else if (act === "bottle") drink(() => { flat([[-.1, -.12], [-.045, -.34], [-.045, -.55], [.045, -.55], [.045, -.34], [.1, -.12], [.1, .26], [-.1, .26]], hue(K.green)); }, 0);
    else if (act === "tiffin") { up = lift(5.2, .06); near = [lerp(1.0, .56, up), lerp(2.42, .86, up)]; far = [1.25, 2.72]; tilt += .1 - up * .06; over = () => { for (let i = 0; i < 3; i++) flat([[.82, 2.62 + i * .2], [1.44, 2.62 + i * .2], [1.44, 2.79 + i * .2], [.82, 2.79 + i * .2]], hue(K.tin)); }; }
    else if (act === "paper" || act === "book") {
      const f = Math.sin(t * 1.1 + p.ph) * .03, b = act === "book"; near = b ? [.98, 1.98] : [1.02, 1.95]; far = b ? [1.2, 1.9] : [1.45, 1.75]; tilt += (b ? .16 : .05) + Math.sin(cyc(12) * TAU) * .03;
      over = () => { if (b) { flat([[.72, 1.42], [1.18, 1.78], [1.06, 1.98], [.62, 1.62]], hue(K.pale)); flat([[1.18, 1.78], [1.62, 1.36 + f], [1.68, 1.58 + f], [1.1, 1.98]], hue(K.sheet)); return; }
        const q = [[.72, .82 + f], [1.12, .72], [1.36, 2.22], [.94, 2.36]], r = [[1.12, .72], [1.72, .5 - f], [1.96, 2.02 - f], [1.36, 2.22]]; flat(r, hue(K.sheet)); flat(q, hue(K.pale)); if (!K.rim) for (const [s, w] of [[r, .5], [q, .8]]) for (let i = 1; i < 9; i++) { const u = i / 9.5, a = [lerp(s[0][0], s[3][0], u), lerp(s[0][1], s[3][1], u)], d = [lerp(s[1][0], s[2][0], u), lerp(s[1][1], s[2][1], u)]; for (const [m, n] of [[.1, .44], [.54, .9]]) line([[lerp(a[0], d[0], m), lerp(a[1], d[1], m)], [lerp(a[0], d[0], n), lerp(a[1], d[1], n)]], i === 1 ? .07 : .022, rgb(K.base, .55 * w)); } };
    } else if (act === "phone") { near = [.98, 1.92]; tilt += .2; const tap = Math.sin(t * 5 + p.ph) > .7 ? .03 : 0; over = () => { at(1.08, 1.72 + tap, .35, () => { flat([[-.05, -.3], [.03, -.3], [.03, .22], [-.05, .22]]); if (!K.rim) { c.fillStyle = "rgba(190,220,255,.9)"; c.fillRect(-.075, -.27, .03, .45); } }); if (!K.rim) { const g = c.createRadialGradient(.95, 1.6, 0, .95, 1.6, 1.15); g.addColorStop(0, `rgba(170,205,255,${.16 + .2 * K.night})`); g.addColorStop(1, "rgba(170,205,255,0)"); c.fillStyle = g; c.fillRect(-.2, .3, 2.3, 2.4); } }; }
    else if (act === "fan") { const w = Math.sin(t * 3.4 + p.ph) * .42 * (.45 + .55 * lift(14, .5)); near = [.92, 1.92]; over = () => at(.98, 1.86, .15 + w, () => { line([[0, .25], [0, -.4]], .05, hue(K.wood)); oval(0, -.68, .4, .36, hue(K.straw)); if (!K.rim) for (let i = -3; i < 4; i++) line([[0, -.36], [i * .11, -.95 + Math.abs(i) * .05]], .014, rgb(K.base, .5)); }); }
    else if (act === "harp") { const s = Math.sin(t * 2.2 + p.ph) * .07; near = [.62 + s, .86]; far = [.72 + s, .9]; tilt += .06 + Math.sin(t * 2.2 + p.ph) * .05; over = () => flat([[.4 + s, .72], [.8 + s, .72], [.8 + s, .82], [.4 + s, .82]], hue(K.tin)); }
    else if (act === "guitar") { const s = Math.sin(t * 6 + p.ph) * .13; far = [1.62, 2.02]; near = [.62, 2.5 + s]; tilt += .14 + Math.sin(t * 1.5) * .04; over = () => { line([[.9, 2.5], [2.1, 1.72]], .13, hue(K.wood)); flat([[2.06, 1.84], [2.34, 1.64], [2.26, 1.5], [1.98, 1.7]], hue(K.wood)); oval(.42, 2.82, .56, .48, hue(K.wood), -.5); oval(.86, 2.54, .38, .34, hue(K.wood), -.5); oval(.78, 2.6, .13, .12, ink); line([[.35, 2.86], [2.1, 1.72]], .02, hue(K.pale)); }; }
    else if (act === "knit") { const s = Math.sin(t * 7 + p.ph) * .06; near = [.92 + s, 2.24]; far = [1.2 - s, 2.2]; tilt += .2; over = () => { line([[.62 + s, 1.92], [1.36 + s, 2.3]], .035, hue(K.pale)); line([[1.5 - s, 1.9], [.84 - s, 2.32]], .035, hue(K.pale)); poly([[.8, 2.22], [1.3, 2.22], [1.4, 2.95], [.72, 3]], hue(K.wool)); }; }
    else if (act === "radio") { near = [1.0, 2.5]; tilt += .05 + Math.sin(t * 2.6 + p.ph) * .035; over = () => { line([[1.42, 2.1], [1.86, 1.02]], .025, hue(K.tin)); flat([[.78, 2.1], [1.52, 2.1], [1.52, 2.62], [.78, 2.62]], hue(K.wood)); oval(1.02, 2.36, .17, .17, hue(K.tin)); line([[1.28, 2.24], [1.44, 2.24]], .04, hue(K.pale)); }; }
    else if (act === "walkman") { near = [.98, 2.58]; tilt += Math.sin(t * 3.1 + p.ph) * .06; p.cans = 1; over = () => { flat([[.86, 2.3], [1.2, 2.3], [1.2, 2.62], [.86, 2.62]], hue(K.tin)); line([[.86, 2.36], [.5, 1.9], [.02, 1.1]], .025); }; }
    else if (act === "sleep") { const u = cyc(11); tilt += .34 + (u < .82 ? ease(u / .82) * .16 : (1 - ease((u - .82) / .18)) * .16); near = [.72, 2.42]; far = [.8, 2.55]; }
    else if (act === "wheel") { const s = Math.sin(t * .9) * .07; near = [1.3, 2.1 + s]; far = [1.52, 1.9 - s]; over = () => { c.strokeStyle = ink; c.lineWidth = .1; c.beginPath(); c.ellipse(1.5, 2.42, .22, .74, .3, 0, TAU); c.stroke(); line([[1.5, 2.42], [2, 2.85]], .12); }; }
    else if (act === "camera") { up = lift(13, .4); near = [lerp(.95, .66, up), lerp(2.3, .62, up)]; far = [lerp(1.2, .86, up), lerp(2.35, .72, up)]; over = () => at(near[0] + .1, near[1] - .14, 0, () => { flat([[-.18, -.17], [.2, -.17], [.2, .15], [-.18, .15]], hue(K.tin)); flat([[.2, -.09], [.38, -.09], [.38, .09], [.2, .09]]); }); }
    else if (act === "strap") { near = [.62, -.62 + Math.sin(t * 1.1) * .03]; over = () => { line([[.66, -3.4], [.64, -.9]], .07); c.strokeStyle = ink; c.lineWidth = .07; c.beginPath(); c.ellipse(.64, -.7, .17, .2, 0, 0, TAU); c.stroke(); }; }
    else if (act === "point") { up = lift(8, .3); near = [lerp(.95, 1.72, up), lerp(2.3, 1.12, up)]; tilt -= .04 + up * .05; }
    else if (act === "gaze") { near = [.5, 1.16]; tilt += .05; }
    else if (act === "scarf") { up = lift(12, .25); near = [lerp(.95, .3, up), lerp(2.55, .22, up)]; tilt -= .04; }

    if (far) arm(far, [.12, 1.78]);
    // the body, from the neck down to the seat
    const w = p.woman, b = 1 + breath; poly(w ? [[-.2, 1.02], [.12, 1.12], [.2, 1.42], [.46, 1.92], [.42, 2.5], [.62, 3.2], [1.5, 3.62], [1.5, 4.6], [-.86, 4.6], [-.72, 3], [-.72, 2.2 * b], [-.62, 1.62], [-.3, 1.36]] : [[-.24, 1.02], [.14, 1.1], [.24, 1.4], [.52, 1.86], [.54, 2.6], [.66, 3.2], [1.6, 3.6], [1.6, 4.6], [-1, 4.6], [-.9, 3], [-.92, 2.1 * b], [-.78, 1.56], [-.36, 1.34]]);
    if (p.bag) { poly([[-.75, 1.62], [-1.2, 1.75], [-1.32, 2.7], [-.8, 2.9]]); }
    // the head turns on the neck
    c.save(); c.translate(-.04, 1.12); c.rotate(tilt); c.translate(.04, -1.12);
    const wind = K.wind, tail = (x, y, n, len, wd) => { for (let k = 0; k < n; k++) { const pts = []; for (let i = 0; i <= 7; i++) { const u = i / 7; pts.push([x - u * len * (.35 + .65 * wind) - k * .05, y + k * .12 + u * len * (1 - wind) * .9 + Math.sin(u * 5 - t * 5 + k) * .13 * u * (wind + .15)]); } for (let i = 0; i < 7; i++) line([pts[i], pts[i + 1]], wd * (1 - i / 9)); } };
    c.fillStyle = ink; c.beginPath(); c.moveTo(-.27, 1.3); c.lineTo(-.29, .82); c.bezierCurveTo(-.5, .62, -.5, .1, -.05, .02); c.bezierCurveTo(.2, -.02, .34, .12, .35, .3); c.quadraticCurveTo(.34, .38, .37, .44); c.lineTo(.485, .6); c.quadraticCurveTo(.49, .645, .385, .655); c.quadraticCurveTo(.375, .69, .415, .72); c.quadraticCurveTo(.42, .75, .372, .765); c.quadraticCurveTo(.415, .79, .39, .82); c.quadraticCurveTo(.35, .84, .372, .89); c.quadraticCurveTo(.36, 1.0, .24, .99); c.quadraticCurveTo(.12, .97, .1, 1.06); c.lineTo(.16, 1.3); c.fill();
    const H = p.hair, brim = (y, x0, x1, th = .07, sag = 0) => { c.fillStyle = ink; c.beginPath(); c.moveTo(x0, y - sag); c.quadraticCurveTo(0, y + sag, x1, y - sag * .6); c.lineTo(x1, y + th - sag * .6); c.quadraticCurveTo(0, y + th + sag, x0, y + th - sag); c.fill(); };
    if (H === "short") poly([[.3, .2], [.12, -.06], [-.25, -.05], [-.49, .22], [-.47, .6], [-.34, .78], [-.22, .5], [.05, .24]]);
    else if (H === "quiff") poly([[.42, .12], [.36, -.14], [.05, -.2], [-.3, -.08], [-.52, .24], [-.48, .66], [-.32, .8], [-.18, .45], [.1, .2]]);
    else if (H === "mop") poly([[.38, .34], [.3, .02], [0, -.12], [-.4, .02], [-.58, .4], [-.5, .84], [-.3, .92], [-.12, .7], [-.05, .4]]);
    else if (H === "bob") poly([[.36, .3], [.22, -.04], [-.12, -.1], [-.48, .08], [-.6, .5], [-.56, .98], [-.3, 1.08], [-.02, .92], [-.05, .45]]);
    else if (H === "long") { poly([[.34, .22], [.16, -.06], [-.2, -.08], [-.5, .16], [-.6, .7], [-.7, 1.4], [-.62, 1.95], [-.3, 1.8], [-.12, .9], [-.05, .4]]); if (wind > .3) tail(-.42, .5, 4, .9, .14); }
    else if (H === "bun" || H === "hat") { poly([[.32, .2], [.14, -.06], [-.22, -.05], [-.5, .2], [-.46, .7], [-.3, .82], [-.1, .4]]); oval(-.56, .6, .24, .22); if (H === "hat") { oval(-.02, -.02, .44, .2); brim(.06, -.56, .52, .06, -.03); line([[-.2, -.12], [-.42, -.5]], .05); } }
    else if (H === "plait" || H === "plaits") { poly([[.32, .2], [.14, -.06], [-.22, -.05], [-.5, .2], [-.46, .7], [-.3, .82], [-.1, .4]]); for (let i = 0; i < 7; i++) oval(-.46 - i * .035 + Math.sin(t * 1.4 + i * .3) * .012 * i, .78 + i * .2, .12 - i * .006, .13); if (H === "plaits") poly([[-.3, 2.02], [-.62, 1.86], [-.58, 2.12], [-.9, 2.2], [-.62, 2.02]]); }
    else if (H === "tail") { poly([[.34, .2], [.16, -.07], [-.2, -.07], [-.5, .16], [-.44, .6], [-.28, .72], [-.1, .4]]); tail(-.44, .3, 3, .85, .17); }
    else if (H === "pallu") { poly([[.3, .1], [.2, -.1], [-.15, -.17], [-.56, .06], [-.7, .6], [-.72, 1.2], [-1.02, 1.8], [-.6, 2.1], [.1, 1.62], [-.02, 1.1], [.0, .55]]); }
    else if (H === "scarf") { poly([[.32, .16], [.18, -.1], [-.18, -.13], [-.54, .1], [-.56, .6], [-.36, .92], [.1, 1.06], [.22, 1.02], [.08, .7], [.1, .3]]); tail(.0, 1.06, 2, 1.25, .13); tail(-.45, .7, 1, 1, .2); }
    else if (H === "turban") { poly([[.44, .22], [.42, -.08], [.12, -.3], [-.3, -.26], [-.6, 0], [-.58, .34], [-.3, .42], [.1, .3]]); if (!K.rim) for (let i = 0; i < 3; i++) line([[-.5 + i * .1, .26 - i * .14], [.05, .02 - i * .1], [.4 - i * .05, .12 - i * .12]], .016, rgb(K.edge, .22)); poly([[-.5, .3], [-.36, .42], [-.5, 1.3], [-.68, 1.25]]); }
    else if (H === "topi") poly([[.42, .16], [.32, -.12], [-.1, -.2], [-.5, .06], [-.54, .3], [-.1, .24]], hue(K.sheet));
    else if (H === "karakul") flat([[.4, .2], [.3, -.22], [-.44, -.16], [-.52, .28]]);
    else if (H === "flat") { poly([[.62, .2], [.36, -.02], [0, -.12], [-.44, -.02], [-.56, .24], [-.2, .24], [.3, .16]]); }
    else if (H === "peaked") { poly([[.34, .14], [.36, -.1], [0, -.2], [-.48, -.06], [-.5, .24], [0, .2]]); poly([[.3, .1], [.64, .24], [.6, .3], [.28, .2]]); }
    else if (H === "beret") { poly([[.46, .06], [.24, -.12], [-.2, -.16], [-.62, .04], [-.56, .24], [0, .16]]); line([[-.05, -.14], [-.02, -.24]], .05); }
    else if (H === "bowler") { poly([[.34, .12], [.28, -.24], [-.05, -.36], [-.38, -.22], [-.44, .12]]); brim(.1, -.62, .56, .07, .05); }
    else if (H === "fedora" || H === "panama" || H === "cowboy") { const cb = H === "cowboy"; flat([[.34, .14], [.3, -.3], [.12, -.38], [-.05, cb ? -.26 : -.32], [-.24, -.4], [-.4, -.26], [-.46, .14]]); brim(.12, cb ? -.86 : -.68, cb ? .84 : .68, .06, cb ? .11 : .04); if (H === "panama" && !K.rim) line([[-.43, .08], [.34, .08]], .06, rgb(K.edge, .25)); }
    if (["topi", "karakul", "flat", "peaked", "beret", "bowler", "fedora", "panama", "cowboy"].includes(H)) poly([[-.05, .2], [-.48, .16], [-.46, .66], [-.32, .76], [-.2, .5]]);
    if (p.beard) poly([[.4, .74], [.4, .98], [.28, 1.26], [.06, 1.16], [-.12, .8], [.1, .74]]);
    if (p.tache) poly([[.35, .685], [.45, .725], [.41, .76], [.22, .745]]);
    if (p.specs) { line([[.36, .43], [-.2, .4]], .025); if (!K.rim) { c.strokeStyle = rgb(K.edge, .5); c.lineWidth = .022; c.beginPath(); c.ellipse(.36, .46, .05, .09, 0, 0, TAU); c.stroke(); } else oval(.38, .46, .06, .1); }
    if (p.shades) { poly([[.44, .38], [.42, .54], [.24, .54], [.22, .4]]); line([[.3, .42], [-.2, .42]], .04); }
    if (p.cans) { oval(-.08, .5, .13, .18, hue(K.tin)); c.strokeStyle = ink; c.lineWidth = .06; c.beginPath(); c.arc(-.08, .38, .48, Math.PI * .98, TAU * .995); c.stroke(); }
    c.restore();
    if (H === "pallu") poly([[-.6, 1.5], [.1, 1.5], [.5, 1.95], [.3, 3], [-.9, 3.4], [-1.05, 2.2]]);
    if (["guitar"].includes(act)) { over(); arm(near); } else { arm(near); over(); if (act === "paper") oval(1.0, 2.0, .12, .09); if (["radio", "tiffin"].includes(act)) oval(.98, 2.6, .13, .1); }
  }

  function create(cv, ride) {
    const c = cv.getContext("2d"), S = { W: 0, H: 0, top: 0, sill: 0, q: 1, a: 0, who: [], ride: "", want: null, t: 0, since: 1e9 };
    // two people of the ride's company who suit the year, one of them drinking, eating or making music where it can be
    const pickTwo = (rest, id, h) => { const l = id === "boxcar" ? rest.filter(x => x[0] !== "guitar") : rest; return l[h % l.length]; };  // a guitar already leans on the boxcar's right wall
    function company(o) {
      const id = o.ride === "byroad" && !SOUTH_ASIA.includes(o.place) ? "abroad" : o.ride, all = (CAST[id] || CAST.abroad).filter(x => o.year >= (x[3] || 0) && o.year <= (x[4] || 9999)), h = hash(`${o.seed}|${id}`);
      const first = CAR.includes(id) ? all[0] : all[h % all.length], rest = all.filter(x => x[0] !== first[0]), two = pickTwo(rest, id, h >>> 8);
      return [first, two].filter(Boolean).map(([act, hair, more], i) => ({ act, hair, ...more, woman: ["pallu", "bun", "bob", "long", "plait", "plaits", "tail", "scarf", "hat"].includes(hair), ph: (h >>> (i * 5)) % 40 }));
    }
    const fits = o => S.who.length && S.ride === o.ride && S.year && Math.abs(S.year - o.year) < 8 && S.since < 45;
    return { S,
      resize(W, H, sill) { Object.assign(S, { W, H, sill, q: Math.min(1.5, devicePixelRatio || 1) }); cv.width = W * S.q; cv.height = H * S.q; },
      // the next song's company; when songs follow one another quickly the same people stay on
      set(o) { S.want = fits(o) ? null : { ...o }; },
      frame(dt) {
        const { W, H, sill, q } = S, R = ride.S; if (!W || !H) return; dt = Math.min(dt, .1); S.t += dt; S.since += dt;
        // they leave as the light turns, or in the mist with their carriage, and others are sitting there
        const go = S.want && (S.want.ride !== S.ride || S.want.ride === R.ride); if (go) { S.a = R.still ? 0 : Math.max(0, S.a - dt / 1.4); if (S.a <= 0 && S.want.ride === R.ride) { S.who = company(S.want); S.ride = S.want.ride; S.year = S.want.year; S.since = 0; S.want = null; } } else S.a = R.still ? 1 : Math.min(1, S.a + dt / 2.2);
        c.setTransform(q, 0, 0, q, 0, 0); c.clearRect(0, 0, W, H); const L = R.light; if (!S.who.length || S.a <= 0 || !L) return;
        const phone = W < 700, car = CAR.includes(S.ride), y1 = H - sill, vh = y1 - (phone ? 14 : 24), u0 = phone ? clamp(vh * .1, 34, 56) : clamp(Math.min(vh * .125, W * .062), 44, 96), night = L.night, base = mix([24, 17, 15], [7, 9, 17], night), edge = mix(L.hor, L.haze, .3);
        const tone = (f, k = .5) => rgb(mix(base, f, k * (1 - .45 * night)));
        const K = { base, edge, night, day: 1, wind: (["hills", "mambo", "riviera", "express", "boxcar"].includes(S.ride) ? .9 : .12) * clamp(Math.abs(R.speed), 0, 1), clay: tone([196, 98, 52], .72), clay2: tone([226, 134, 80], .75), pale: tone([240, 226, 196], .66), sheet: tone([240, 226, 196], .5), tin: tone([178, 188, 194], .5), tea: tone([206, 128, 56], .75), green: tone([88, 150, 112], .6), straw: tone([214, 172, 96], .6), wood: tone([150, 84, 42], .6), wool: tone([176, 60, 70], .6) };
        const [bx, by] = R.shake || [0, 0]; cv.style.opacity = ease(S.a);  // the whole picture fades, so that no limb shows through another
        S.who.slice(0, phone ? 1 : 2).map((p, i) => [p, i]).reverse().forEach(([p, i]) => {
          const stand = p.act === "strap", kid = p.child ? .74 : 1, u = u0 * kid * (car && i ? .86 : 1), left = car || !i, x = car ? W * (phone ? .13 : i ? .27 : .1) : (left ? 1 : -1) * W * (phone ? .13 : .085) + (left ? 0 : W), y = y1 - u * (stand ? 4.1 : car ? 3.05 : 3.35);
          const lean = Math.sin(S.t * .8 + p.ph) * .008 + bx * .0016;
          const place = (dx, dy) => { c.setTransform(q, 0, 0, q, 0, 0); c.beginPath(); c.rect(0, 0, W, y1 + 1); c.clip(); c.translate(x + bx * .5 + dx, y1 - by * .35 + dy); c.rotate(lean); c.translate(0, y - y1); c.scale(left ? u : -u, u); };
          c.save(); if (!car && !stand && S.ride !== "boxcar") { place(0, 0); c.fillStyle = rgb(mix(base, [0, 0, 0], .2)); c.beginPath(); c.roundRect(-1.75, 1.35, .82, 4, .3); c.fill(); } c.restore();
          // light from the window along every edge that faces it, then the dark figure
          c.save(); place(left ? 1.6 : -1.6, -1.4); figure(c, p, S.t, { ...K, rim: 1, ink: rgb(edge, .62 - .25 * night) }); c.restore();
          c.save(); place(0, 0); figure(c, p, S.t, { ...K, ink: rgb(base) }); c.restore();
        });
      } };
  }
  return { create, CAST };
})();
