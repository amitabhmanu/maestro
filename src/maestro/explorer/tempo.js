"use strict";
// Tempo by ear (used by the gem ride): reads the beat of a recording while it plays, from the sound itself.
// Nothing is stored or sent: every 20 ms it marks where new sound starts (how much the low, middle and
// high sounds have grown) and finds the beat those starts repeat at (autocorrelation over the last 14 seconds).
//   const ear = TEMPO.listen(audioContext, sourceNode, { prior: 90, on: bpm => ... }); ear.stop();
const TEMPO = (() => {
  const RATE = 50, KEEP = 14;
  // the beat of an onset curve sampled RATE times a second. A pulse can be counted at half or double speed, so the
  // count nearest `prior` (what the song's mood suggests) wins when both fit. Returns { bpm, sure: 0..1 } or null.
  function estimate(env, prior = 96) {
    const n = env.length; if (n < RATE * 7) return null;
    // take off the local average, so that a loud passage does not count as a beat
    const x = new Float32Array(n), w = 12; let sum = 0; const pre = new Float32Array(n + 1); for (let i = 0; i < n; i++) pre[i + 1] = sum += env[i];
    for (let i = 0; i < n; i++) { const a = Math.max(0, i - w), b = Math.min(n, i + w + 1); x[i] = Math.max(0, env[i] - (pre[b] - pre[a]) / (b - a)); }
    let mean = 0; for (const v of x) mean += v / n; let e0 = 0; for (let i = 0; i < n; i++) { x[i] -= mean; e0 += x[i] * x[i]; } if (e0 < 1e-6) return null; e0 /= n;
    const max = Math.min(n >> 1, RATE * 7), ac = new Float32Array(max + 2); for (let l = 5; l <= max + 1; l++) { let s = 0; for (let i = l; i < n; i++) s += x[i] * x[i - l]; ac[l] = s / (n - l) / e0; }
    const at = l => { const i = Math.floor(l), f = l - i; return i + 1 > max ? 0 : ac[i] * (1 - f) + ac[i + 1] * f; }, near = l => Math.max(at(l - .6), at(l), at(l + .6));
    // the rhythm's own cycle (a taal, a bar): the shortest stretch of a second or more that repeats about as well as
    // any does. A beat goes a whole number of times into it, which a count of every third half-beat does not.
    let top = 0, cycle = 0; for (let l = RATE; l <= max; l++) top = Math.max(top, ac[l]);
    for (let l = RATE; l < max && !cycle; l++) if (ac[l] > top * .88 && ac[l] >= ac[l - 1] && ac[l] >= ac[l + 1]) cycle = l;
    let best = null;
    for (let bpm = 46; bpm <= 190; bpm += .5) {
      const lag = RATE * 60 / bpm, fit = (near(lag) + near(lag * 2) * .8 + near(lag * 3) * .5 + near(lag * 4) * .6) / 2.9, o = Math.log2(bpm / prior), c = cycle / lag, whole = !cycle || Math.abs(c - Math.round(c)) < .05 * Math.max(1, c / 3), score = fit * Math.exp(-o * o / (2 * .55 * .55)) * (whole ? 1 : .72);
      if (!best || score > best.score) best = { bpm, score, fit };
    }
    return { bpm: best.bpm, sure: Math.max(0, Math.min(1, best.fit)) };
  }
  // runs beside the page, on the audio thread, so that a busy page never blurs the beat: every 20 ms, how much
  // louder the low, middle and high sounds have grown
  const WORK = `registerProcessor("onsets", class extends AudioWorkletProcessor {
    constructor() { super(); this.f = [0, 0, 0, 0]; this.e = [0, 0, 0]; this.p = null; this.n = 0; this.hop = Math.round(sampleRate / ${RATE}); this.out = []; }
    process(inp) {
      const c = inp[0]; if (!c.length) return true; const k1 = 1 - Math.exp(-6.283 * 180 / sampleRate), k2 = 1 - Math.exp(-6.283 * 1600 / sampleRate), f = this.f, e = this.e;
      for (let i = 0; i < c[0].length; i++) {
        let x = 0; for (const ch of c) x += ch[i]; x /= c.length;
        f[0] += k1 * (x - f[0]); f[1] += k1 * (f[0] - f[1]); f[2] += k2 * (x - f[2]); f[3] += k2 * (f[2] - f[3]);
        const lo = f[1], mid = f[3] - f[1], hi = x - f[3]; e[0] += lo * lo; e[1] += mid * mid; e[2] += hi * hi;
        if (++this.n === this.hop) { const l = e.map(v => Math.log(1e-6 + v / this.hop)); let s = 0; if (this.p) for (let b = 0; b < 3; b++) s += Math.max(0, l[b] - this.p[b]) * [1.4, 1, .8][b]; this.p = l; this.out.push(s); e.fill(0); this.n = 0; if (this.out.length === 25) { this.port.postMessage(this.out); this.out = []; } }
      }
      return true;
    } });`;
  const ready = new WeakMap();
  function listen(ctx, node, { prior = 96, on = () => {} } = {}) {
    let env = [], heard = [], fresh = 0, w = null, off = false;
    if (!ready.has(ctx)) { const u = URL.createObjectURL(new Blob([WORK], { type: "text/javascript" })); ready.set(ctx, ctx.audioWorklet ? ctx.audioWorklet.addModule(u) : Promise.reject(new Error("no worklet"))); }
    ready.get(ctx).then(() => {
      if (off) return; w = new AudioWorkletNode(ctx, "onsets", { numberOfOutputs: 1 }); node.connect(w); w.connect(ctx.destination);  // it puts out silence; joined only so that it runs
      w.port.onmessage = ev => {
        env.push(...ev.data); fresh += ev.data.length; if (env.length > KEEP * RATE) env.splice(0, env.length - KEEP * RATE);
        if (fresh < RATE * 1.5 || env.length < RATE * 7.2) return; fresh = 0;
        const e = estimate(env, prior); if (!e || e.sure < .16) return;
        heard.push(e.bpm); if (heard.length > 5) heard.shift(); const mid = heard.slice().sort((p, q) => p - q)[heard.length >> 1];
        if (heard.filter(b => Math.abs(b / mid - 1) < .06).length >= 2) on(mid);
      };
    }).catch(() => {});  // no worklet: the speed stays with the guess
    return { stop() { off = true; if (w) { w.port.onmessage = null; try { node.disconnect(w); } catch {} w.disconnect(); } }, reset() { env = []; heard = []; } };
  }
  return { estimate, listen };
})();
