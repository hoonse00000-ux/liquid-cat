// sfx.js: synthesised acoustic sound effects for Tiny Jelly Cat (SPEC2.md "Sound API"; the API is unchanged).
//
// No audio files. Every sound is synthesised at startup into small mono AudioBuffers (22.05 / 24 / 32 kHz),
// in time slices of at most ~5 ms, using physical models only:
//   water   - van den Doel bubbles (decaying sines whose pitch rises) + filtered noise splashes
//   glass, ice, wood - modal synthesis (inharmonic two-pole resonators struck by a short excitation)
//   paws, air, breath, hiss - shaped band/low-passed noise
//   rubber  - stick-slip pulse trains through formant resonators (creaks, squeezes)
//   squeaks, birds - short harmonic chirps with pitch contour, jitter and breath noise
// Loops are synthesised circularly (periodic noise + two-pass filtering + wrapped events), so they are seamless.
// A short synthetic small-kitchen reverb is shared by all voices. Levels are balanced automatically per sound
// from a crude K-weighted loudness measurement against the targets in the recipe table.
//
// Public API (see SPEC2.md): createSfx() -> { ready, unlocked, onUnlock, play, loop, listener, ambience, setMaster, duck, names }
// Nothing here throws; unknown names and calls before the first tap/key are silent no-ops
// (loops and ambience asked for before unlock start when audio unlocks, unless stopped first).

export function createSfx() {
  try { return makeSfx(); } catch (e) { try { console.warn('sfx disabled:', e); } catch (_) { /* ignore */ } return stubSfx(); }
}

function stubSfx() {
  const noop = () => {};
  const h = { stop: noop, setVol: noop, setRate: noop, setPos: noop };
  return { ready: Promise.resolve(), get unlocked() { return false; }, onUnlock: noop, play() { return null; }, loop() { return h; },
    listener: noop, ambience: noop, setMaster: noop, duck: noop, names: [] };
}

// =====================================================================================================
// tiny DSP kit
// =====================================================================================================
const TAU = Math.PI * 2;
const LP = 1, BP = 2, HP = 3, WN = 4;

// Hot loops live in plain functions processing a block of samples; generators only orchestrate (a yield inside a hot loop
// is ~4x slower). Each layer starts with a short block and grows it while a step stays well under 1 ms, so one step takes
// about 1 ms on whatever device runs it (fast desktop or slow phone), even for a heavy loop that is not yet optimised.
const WARM = 0.15;      // loops: filters are pre-run over the last 0.15 s so the state at the start equals the state at the end
const now = typeof performance !== 'undefined' && performance.now ? () => performance.now() : () => Date.now();
function* drive(st, run, n) {
  let blk = 512;
  for (let b = 0; b < n;) {
    const e = Math.min(n, b + blk), t = now();
    run(st, b, e);
    const dt = now() - t;
    if (e - b === blk) { if (dt < 0.4 && blk < 8192) blk *= 2; else if (dt > 1.2 && blk > 256) blk >>= 1; }
    b = e;
    yield;
  }
}
// plain-function helpers for whole-buffer passes (kept out of generator bodies)
function fillNoise(w) { let r = _s; for (let i = 0; i < w.length; i++) { r ^= r << 13; r ^= r >>> 17; r ^= r << 5; w[i] = r * NI; } _s = r; }

let _s = 1;                                                   // seeded PRNG (xorshift32, inlined in noise loops): same sounds every load
const NI = 4.656612873077393e-10;                             // int32 -> [-1, 1)
function seed(str) { let h = 2166136261; for (let i = 0; i < str.length; i++) { h ^= str.charCodeAt(i); h = Math.imul(h, 16777619); } _s = (h | 0) || 1; for (let i = 0; i < 4; i++) rnd(); }
function rnd() { let x = _s; x ^= x << 13; x ^= x >>> 17; x ^= x << 5; _s = x; return (x >>> 0) / 4294967296; }
const rr = (a, b) => a + (b - a) * rnd();
const rn = () => rnd() * 2 - 1;
const rlog = (a, b) => a * Math.pow(b / a, rnd());
const tauP = f => 1 / (0.043 * f + 0.0014 * Math.pow(f, 1.5));   // van den Doel bubble damping -> e-fold time (s)

// Topology-preserving state-variable filter (Zavalishin/Simper). run() returns low-pass; .b = unity-peak band-pass, .h = high-pass
class SVF {
  constructor(sr) { this.sr = sr; this.s1 = 0; this.s2 = 0; this.k = 1.4; this.a1 = 1; this.a2 = 0; this.a3 = 0; this.b = 0; this.h = 0; }
  set(f, q) {
    const g = Math.tan(Math.PI * Math.min(Math.max(f, 8), this.sr * 0.46) / this.sr);
    this.k = 1 / q; this.a1 = 1 / (1 + g * (g + this.k)); this.a2 = g * this.a1; this.a3 = g * this.a2; return this;
  }
  run(x) {
    const v3 = x - this.s2, v1 = this.a1 * this.s1 + this.a2 * v3, v2 = this.s2 + this.a2 * this.s1 + this.a3 * v3;
    this.s1 = 2 * v1 - this.s1; this.s2 = 2 * v2 - this.s2; this.b = this.k * v1; this.h = x - this.k * v1 - v2; return v2;
  }
}

// smooth random modulator advanced once per sample (value noise, smoothstep)
function vnoise(sr, rate) {
  let a = rn(), b = rn(), ph = 0; const inc = rate / sr;
  return () => { ph += inc; if (ph >= 1) { ph -= 1; a = b; b = rn(); } const s = ph * ph * (3 - 2 * ph); return a + (b - a) * s; };
}
// periodic smooth random function of u in [0,1) with K control points (for loops)
function cyc(K) {
  K = Math.max(2, Math.round(K)); const v = new Float32Array(K); for (let i = 0; i < K; i++) v[i] = rn();
  return u => { const x = (u - Math.floor(u)) * K, i = x | 0, f = x - i, a = v[i % K], b = v[(i + 1) % K]; return a + (b - a) * f * f * (3 - 2 * f); };
}
// envelopes / modulators in the noise layers are evaluated every CR samples and interpolated (cheap, still smooth)
const CR = 8;
// irregular wet flutter for noise(): gain between 1-depth and 1 (called once per control block)
const flut = (sr, rate, depth) => { const v = vnoise(sr / CR, rate); return () => 1 - depth * (0.5 + 0.5 * v()); };
// SVF coefficients into a scratch array (no closures in the hot loops)
const CO = new Float64Array(3);
function coef(f, k, sr) { const g = Math.tan(Math.PI * Math.min(Math.max(f, 8), sr * 0.46) / sr); CO[0] = 1 / (1 + g * (g + k)); CO[1] = g * CO[0]; CO[2] = g * CO[1]; }
// envelopes as functions of u in [0,1]
const AD = (dur, att, tau) => { const k = Math.exp(-Math.max(dur - att, 1e-4) / tau); return u => { const t = u * dur; if (t < att) { const s = Math.sin(t / att * Math.PI / 2); return s * s; } return (Math.exp(-(t - att) / tau) - k) / (1 - k); }; };
const HUMP = (p, a = 2, b = 2) => u => (u < p ? Math.pow(u / p, a) : Math.pow(Math.max(0, 1 - u) / (1 - p), b));
const AR = (a, r) => u => { let e = 1; if (u < a) { const s = Math.sin(u / a * Math.PI / 2); e = s * s; } if (u > 1 - r) { const s = Math.sin(Math.max(0, 1 - u) / r * Math.PI / 2); e *= s * s; } return e; };
const ONE = () => 1;

// reusable zeroed scratch arrays (one layer is alive at a time), so synthesis makes little garbage
let SCR = new Float32Array(1 << 17), SCR2 = new Float32Array(1 << 17);
function scratch(n) { if (SCR.length < n) SCR = new Float32Array(n); const t = SCR.subarray(0, n); t.fill(0); return t; }
function scratch2(n) { if (SCR2.length < n) SCR2 = new Float32Array(n); return SCR2.subarray(0, n); }
function mk(sr, dur, loop) {
  const n = Math.max(1, Math.ceil(sr * dur));
  return { sr, L: n, dur, loop: !!loop, d: new Float32Array(n + (loop ? Math.ceil(sr * 0.25) : 0)) };   // loops get a tail that folds back
}
function addNorm(S, tmp, i0, amp) {
  let p = 0; for (let i = 0; i < tmp.length; i++) { const a = Math.abs(tmp[i]); if (a > p) p = a; }
  if (!(p > 0)) return;
  const g = amp / p, d = S.d, n = Math.min(tmp.length, d.length - i0);
  for (let i = 0; i < n; i++) d[i0 + i] += tmp[i] * g;
}
// filtered noise layer, normalised to peak `amp`. f: Hz or fn(u); env(u); mod: closure called once per control block
function* noise(S, t0, dur, amp, env, type, f, q = 0.707, mod = null) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), n = Math.min(Math.round(dur * sr), S.d.length - i0);
  if (n <= 0) return;
  const fn = typeof f === 'function', k = 1 / q;
  coef(fn ? f(0) : f, k, sr);
  const st = { tmp: scratch(n), n, sr, k, type, env, mod, fn, f, a1: CO[0], a2: CO[1], a3: CO[2], s1: 0, s2: 0, eb: env(0), mb: mod ? mod() : 1, e: 0, m: 1, de: 0, dm: 0 };
  yield* drive(st, noiseRun, n);
  addNorm(S, st.tmp, i0, amp);
}
function noiseRun(st, b, end) {
  const tmp = st.tmp, n = st.n, sr = st.sr, k = st.k, type = st.type, env = st.env, mod = st.mod, fn = st.fn, f = st.f;
  let a1 = st.a1, a2 = st.a2, a3 = st.a3, s1 = st.s1, s2 = st.s2, eb = st.eb, mb = st.mb, e = st.e, m = st.m, de = st.de, dm = st.dm, r = _s;
  for (let i = b; i < end; i++) {
    if ((i & 7) === 0) {
      const ea = eb, ma = mb; eb = env(Math.min(i + CR, n) / n); mb = mod ? mod() : 1; de = (eb - ea) / CR; dm = (mb - ma) / CR; e = ea; m = ma;
      if (fn && (i & 15) === 0) { coef(f(i / n), k, sr); a1 = CO[0]; a2 = CO[1]; a3 = CO[2]; }
    }
    r ^= r << 13; r ^= r >>> 17; r ^= r << 5;
    const x = r * NI, v3 = x - s2, v1 = a1 * s1 + a2 * v3, v2 = s2 + a2 * s1 + a3 * v3;
    s1 = 2 * v1 - s1; s2 = 2 * v2 - s2;
    tmp[i] = (type === BP ? k * v1 : type === LP ? v2 : type === HP ? x - k * v1 - v2 : x) * e * m; e += de; m += dm;
  }
  _s = r; st.a1 = a1; st.a2 = a2; st.a3 = a3; st.s1 = s1; st.s2 = s2; st.eb = eb; st.mb = mb; st.e = e; st.m = m; st.de = de; st.dm = dm;
}
// one noise source through a bank of parallel filters [[f, q, gain, type]] sharing one envelope (cheaper than layers)
function* nbank(S, t0, dur, amp, env, forms, mod = null) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), n = Math.min(Math.round(dur * sr), S.d.length - i0);
  if (n <= 0) return;
  const M = forms.length, c = new Float64Array(M * 4), ty = new Int8Array(M), gn = new Float64Array(M);
  for (let j = 0; j < M; j++) { const fm = forms[j], k = 1 / fm[1]; coef(fm[0], k, sr); c[j * 4] = CO[0]; c[j * 4 + 1] = CO[1]; c[j * 4 + 2] = CO[2]; c[j * 4 + 3] = k; gn[j] = fm[2]; ty[j] = fm.length > 3 ? fm[3] : BP; }
  const st = { tmp: scratch(n), n, M, c, ty, gn, z: new Float64Array(M * 2), env, mod, eb: env(0), mb: mod ? mod() : 1, e: 0, m: 1, de: 0, dm: 0 };
  yield* drive(st, nbankRun, n);
  addNorm(S, st.tmp, i0, amp);
}
function nbankRun(st, b, end) {
  const tmp = st.tmp, n = st.n, M = st.M, c = st.c, ty = st.ty, gn = st.gn, z = st.z, env = st.env, mod = st.mod;
  let eb = st.eb, mb = st.mb, e = st.e, m = st.m, de = st.de, dm = st.dm, r = _s;
  for (let i = b; i < end; i++) {
    if ((i & 7) === 0) { const ea = eb, ma = mb; eb = env(Math.min(i + CR, n) / n); mb = mod ? mod() : 1; de = (eb - ea) / CR; dm = (mb - ma) / CR; e = ea; m = ma; }
    r ^= r << 13; r ^= r >>> 17; r ^= r << 5;
    const x = r * NI; let y = 0;
    for (let j = 0; j < M; j++) {
      const o = j * 4, s1 = z[j * 2], s2 = z[j * 2 + 1], k = c[o + 3], v3 = x - s2, v1 = c[o] * s1 + c[o + 1] * v3, v2 = s2 + c[o + 1] * s1 + c[o + 2] * v3;
      z[j * 2] = 2 * v1 - s1; z[j * 2 + 1] = 2 * v2 - s2;
      y += gn[j] * (ty[j] === BP ? k * v1 : ty[j] === LP ? v2 : x - k * v1 - v2);
    }
    tmp[i] = y * e * m; e += de; m += dm;
  }
  _s = r; st.eb = eb; st.mb = mb; st.e = e; st.m = m; st.de = de; st.dm = dm;
}
// periodic filtered noise (loops): a noise table filtered twice round, so the end flows into the start. env, f, mod: fn(u)
function* pnoise(S, amp, env, type, f, q = 0.707, mod = null) {
  const sr = S.sr, L = S.L, w = scratch2(L), fn = typeof f === 'function', k = 1 / q;
  fillNoise(w);
  yield;
  coef(fn ? f(0) : f, k, sr);
  const Wm = Math.min(L, Math.round(WARM * sr));
  const st = { w, tmp: scratch(L), L, Wm, sr, k, type, env, mod, fn, f, a1: CO[0], a2: CO[1], a3: CO[2], s1: 0, s2: 0, e: 0, de: 0 };
  yield* drive(st, pnoiseRun, L + Wm);
  addNorm(S, st.tmp, 0, amp);
  yield;
}
function pnoiseRun(st, b, end) {
  const w = st.w, tmp = st.tmp, L = st.L, Wm = st.Wm, sr = st.sr, k = st.k, type = st.type, env = st.env, mod = st.mod, fn = st.fn, f = st.f;
  let a1 = st.a1, a2 = st.a2, a3 = st.a3, s1 = st.s1, s2 = st.s2, e = st.e, de = st.de;
  for (let j = b; j < end; j++) {
    const out = j >= Wm, i = out ? j - Wm : L - Wm + j;
    if (fn && (j & 15) === 0) { coef(f(i / L), k, sr); a1 = CO[0]; a2 = CO[1]; a3 = CO[2]; }
    if (out && (i & 7) === 0) { const u0 = i / L, u1 = Math.min(i + CR, L) / L, ea = env(u0) * (mod ? mod(u0) : 1), eb = env(u1) * (mod ? mod(u1 >= 1 ? 0 : u1) : 1); de = (eb - ea) / CR; e = ea; }
    const x = w[i], v3 = x - s2, v1 = a1 * s1 + a2 * v3, v2 = s2 + a2 * s1 + a3 * v3;
    s1 = 2 * v1 - s1; s2 = 2 * v2 - s2;
    if (out) { tmp[i] = (type === BP ? k * v1 : type === LP ? v2 : type === HP ? x - k * v1 - v2 : x) * e; e += de; }
  }
  st.a1 = a1; st.a2 = a2; st.a3 = a3; st.s1 = s1; st.s2 = s2; st.e = e; st.de = de;
}
// excitation signal through parallel SVF resonators [[f|fn(u), q, gain, type?]]; circ = periodic two-pass (loops)
function* filt(S, t0, ex, forms, amp, circ) {
  const sr = S.sr, n = ex.length, i0 = Math.max(0, Math.round(t0 * sr)), tmp = scratch(n);
  for (const fm of forms) {
    const fn = typeof fm[0] === 'function', k = 1 / fm[1];
    coef(fn ? fm[0](0) : fm[0], k, sr);
    const Wm = circ ? Math.min(n, Math.round(WARM * sr)) : 0;
    const st = { ex, tmp, n, Wm, sr, k, a: fm[2], ty: fm.length > 3 ? fm[3] : BP, fn, f: fm[0], a1: CO[0], a2: CO[1], a3: CO[2], s1: 0, s2: 0 };
    yield* drive(st, filtRun, n + Wm);
  }
  addNorm(S, tmp, i0, amp);
}
function filtRun(st, b, end) {
  const ex = st.ex, tmp = st.tmp, n = st.n, Wm = st.Wm, sr = st.sr, k = st.k, a = st.a, ty = st.ty, fn = st.fn, f = st.f;
  let a1 = st.a1, a2 = st.a2, a3 = st.a3, s1 = st.s1, s2 = st.s2;
  for (let j = b; j < end; j++) {
    const out = j >= Wm, i = out ? j - Wm : n - Wm + j;
    if (fn && (j & 15) === 0) { coef(f(i / n), k, sr); a1 = CO[0]; a2 = CO[1]; a3 = CO[2]; }
    const x = ex[i], v3 = x - s2, v1 = a1 * s1 + a2 * v3, v2 = s2 + a2 * s1 + a3 * v3;
    s1 = 2 * v1 - s1; s2 = 2 * v2 - s2;
    if (out) tmp[i] += a * (ty === BP ? k * v1 : ty === LP ? v2 : x - k * v1 - v2);
  }
  st.a1 = a1; st.a2 = a2; st.a3 = a3; st.s1 = s1; st.s2 = s2;
}
// modal synthesis: two-pole resonators [[f, tau, gain]] driven by an excitation (unit-area pulse => mode amplitude ~ gain)
function* modal(S, t0, modes, exc, amp) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), lim = S.d.length - i0;
  if (lim <= 0) return;
  let n = 0;
  for (const m of modes) n = Math.max(n, Math.ceil(m[1] * 7 * sr) + exc.length);
  n = Math.min(n, lim);
  const tmp = scratch(n);
  for (const m of modes) { modeRun(tmp, n, m[0], m[1], m[2], exc, sr); yield; }
  addNorm(S, tmp, i0, amp);
}
function modeRun(tmp, n, f, tau, a, exc, sr) {
  if (f >= sr * 0.46) return;
  const E = exc.length, r = Math.exp(-1 / (tau * sr)), th = TAU * f / sr, c = 2 * r * Math.cos(th), r2 = r * r, g = a * Math.sin(th), m = Math.min(n, Math.ceil(tau * 7 * sr) + E);
  let y1 = 0, y2 = 0;
  for (let i = 0; i < m; i++) { const y = (i < E ? exc[i] * g : 0) + c * y1 - r2 * y2; y2 = y1; y1 = y; tmp[i] += y; }
}
// raised-cosine contact pulse of width w (s), unit area: short = hard/bright, long = soft/dull
function pulse(sr, w) {
  const n = Math.max(1, Math.round(w * sr)), e = new Float32Array(n); let s = 0;
  for (let i = 0; i < n; i++) { e[i] = 0.5 - 0.5 * Math.cos(TAU * (i + 0.5) / n); s += e[i]; }
  for (let i = 0; i < n; i++) e[i] /= s;
  return e;
}
// decaying noise burst excitation (unit energy), optionally low-passed
function nburst(sr, w, lpF) {
  const n = Math.max(2, Math.round(w * sr)), e = new Float32Array(n), F = lpF ? new SVF(sr).set(lpF, 0.7) : null; let s = 0;
  for (let i = 0; i < n; i++) { let x = rn() * Math.exp(-4 * i / n); if (F) x = F.run(x); e[i] = x; s += x * x; }
  s = Math.sqrt(s) || 1; for (let i = 0; i < n; i++) e[i] /= s;
  return e;
}
function mixExc(a, b, gb) { const e = new Float32Array(Math.max(a.length, b.length)); for (let i = 0; i < a.length; i++) e[i] += a[i]; for (let i = 0; i < b.length; i++) e[i] += gb * b[i]; return e; }
// direct decaying partials (impulse response of a few modes), added at absolute amplitude
function ping(S, t0, modes, amp) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), d = S.d;
  for (const [f, tau, a] of modes) {
    if (f >= sr * 0.46) continue;
    const w = TAU * f / sr, dec = Math.exp(-1 / (tau * sr)), m = Math.min(Math.ceil(tau * 7 * sr), d.length - i0);
    let e = a * amp;
    for (let i = 0; i < m; i++) { d[i0 + i] += e * Math.sin(w * i + 0.6); e *= dec; }
  }
}
// van den Doel bubble: f0 (Hz), tau (s amplitude e-fold), rise (relative pitch rise per tau), amp
function bubble(S, t0, f0, tau, rise, amp) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), d = S.d;
  if (i0 >= d.length) return;
  let dur = tau * 5.5;
  if (rise > 0) dur = Math.min(dur, (sr * 0.42 / f0 - 1) * tau / rise);
  const n = Math.min(d.length - i0, Math.ceil(dur * sr)), nt = Math.max(1, Math.floor(n * 0.15)), dec = Math.exp(-1 / (tau * sr)), sg = rise / tau;
  let e = amp, c = 1, s = 0, cw = 1, sw = 0;                          // quadrature oscillator, frequency updated every 16 samples
  for (let i = 0; i < n; i++) {
    if ((i & 15) === 0) { const w = TAU * f0 * (1 + sg * (i + 8) / sr) / sr; cw = Math.cos(w); sw = Math.sin(w); const nm = 1 / Math.sqrt(c * c + s * s); c *= nm; s *= nm; }
    const c2 = c * cw - s * sw; s = s * cw + c * sw; c = c2;
    const r = n - 1 - i;
    d[i0 + i] += (r < nt ? e * r / nt : e) * s; e *= dec;
  }
}
// cloud of bubbles following a density envelope dens(u)
function* cloud(S, t0, dur, count, fmin, fmax, amin, amax, rise, dm, dens) {
  for (let k = 0; k < count; k++) {
    let u, g = 0; do { u = rnd(); } while (rnd() > dens(u) && ++g < 60);
    const f = rlog(fmin, fmax);
    bubble(S, t0 + u * dur, f, tauP(f) * dm * rr(0.8, 1.25), rise * rr(0.5, 1.5), rr(amin, amax));
    if ((k & 15) === 15) yield;
  }
}
// water drop: tiny impact tick + rising "plink" bubble
function* drop(S, t, f, a) {
  yield* noise(S, t, 0.008, a * 0.22, AD(0.008, 0.0004, 0.0015), HP, 2500, 0.7);
  bubble(S, t + 0.0015, f, rr(0.02, 0.034), rr(0.35, 0.7), a);
}
// sparse sharp resonant clicks (ice crackle, grit)
function* crackle(S, t0, dur, count, dens, fmin, fmax, tmin, tmax, amp) {
  const sr = S.sr, i00 = Math.max(0, Math.round(t0 * sr)), n = Math.min(Math.round((dur + 0.03) * sr), S.d.length - i00);
  if (n <= 0) return;
  const tmp = scratch(n);
  for (let k = 0; k < count; k += 16) { crackleRun(tmp, n, sr, Math.min(16, count - k), dur, dens, fmin, fmax, tmin, tmax); yield; }
  addNorm(S, tmp, i00, amp);
}
function crackleRun(tmp, n, sr, cnt, dur, dens, fmin, fmax, tmin, tmax) {
  for (let k = 0; k < cnt; k++) {
    let u, g = 0; do { u = rnd(); } while (rnd() > dens(u) && ++g < 60);
    const a = (0.12 + 0.88 * Math.pow(rnd(), 2.5)) * (rnd() < 0.5 ? -1 : 1), cl = rnd() < 0.3 ? 2 + (rnd() * 2 | 0) : 1;
    let t = u * dur;
    for (let c = 0; c < cl; c++) {
      const f = rlog(fmin, fmax), tau = rr(tmin, tmax), w = TAU * f / sr, dec = Math.exp(-1 / (tau * sr)), i0 = Math.round(t * sr), m = Math.min(Math.ceil(tau * 7 * sr), n - i0);
      let e = c ? a * rr(0.3, 0.7) : a;
      for (let i = 0; i < m; i++) { tmp[i0 + i] += e * Math.sin(w * i + 0.8); e *= dec; }
      t += rr(0.0008, 0.004);
    }
  }
}
// dry noise grains through wide resonators (leaf contacts)
function* grains(S, t0, dur, count, dens, fmin, fmax, gmin, gmax, amp) {
  const sr = S.sr, i00 = Math.max(0, Math.round(t0 * sr)), n = Math.min(Math.round((dur + gmax) * sr), S.d.length - i00);
  if (n <= 0) return;
  const tmp = scratch(n);
  for (let k = 0; k < count; k += 64) { grainRun(tmp, n, sr, Math.min(64, count - k), dur, dens, fmin, fmax, gmin, gmax); yield; }
  addNorm(S, tmp, i00, amp);
}
function grainRun(tmp, n, sr, cnt, dur, dens, fmin, fmax, gmin, gmax) {
  for (let k = 0; k < cnt; k++) {
    let u, g = 0; do { u = rnd(); } while (rnd() > dens(u) && ++g < 60);
    const f = rlog(fmin, fmax), len = Math.round(rr(gmin, gmax) * sr), i0 = Math.round(u * dur * sr), a = 0.1 + 0.9 * Math.pow(rnd(), 2);
    const r = Math.exp(-Math.PI * f / (2 * sr)), c = 2 * r * Math.cos(TAU * f / sr), r2 = r * r; let y1 = 0, y2 = 0;
    for (let i = 0; i < len && i0 + i < n; i++) { const y = rn() * Math.sin(Math.PI * i / len) * a + c * y1 - r2 * y2; y2 = y1; y1 = y; tmp[i0 + i] += y; }
  }
}
// harmonic chirp with a pitch contour f(u), jitter, shimmer, optional roughness (screech) and breath noise
function* chirp(S, t0, dur, f, harm, amp, jit = 0.01, rough = 0, breath = 0, att = 0.006, rel = 0.014) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), n = Math.min(Math.round(dur * sr), S.d.length - i0);
  if (n <= 0) return;
  const tmp = scratch(n), jv = vnoise(sr / CR, 70), sh = vnoise(sr / CR, 45), rf = rr(170, 260);
  const st = {
    tmp, n, sr, f, harm, H: harm.length, jv, sh, jit, rough, breath, B: breath ? new SVF(sr).set(Math.min(5500, sr * 0.4), 1) : null,
    na: Math.max(1, att * sr), nr: Math.max(1, rel * sr), ny: sr * 0.45, rw: TAU * rf / sr,
    c: 1, s: 0, cw: 1, sw: 0, fi: 0, g: 1, rp: 0,                      // quadrature oscillator; pitch/jitter/shimmer at control rate
  };
  yield* drive(st, chirpRun, n);
  addNorm(S, tmp, i0, amp);
}
function chirpRun(st, b, end) {
  const tmp = st.tmp, n = st.n, sr = st.sr, f = st.f, harm = st.harm, H = st.H, jv = st.jv, sh = st.sh, jit = st.jit, rough = st.rough, breath = st.breath, B = st.B;
  const na = st.na, nr = st.nr, ny = st.ny, rw = st.rw;
  let c = st.c, s = st.s, cw = st.cw, sw = st.sw, fi = st.fi, g = st.g, rp = st.rp;
  for (let i = b; i < end; i++) {
    if ((i & 7) === 0) {
      fi = f(i / n) * (1 + jit * jv()); const w = TAU * fi / sr; cw = Math.cos(w); sw = Math.sin(w);
      const nm = 1 / Math.sqrt(c * c + s * s); c *= nm; s *= nm; g = 1 + 0.12 * sh();
    }
    const c1 = c * cw - s * sw; s = s * cw + c * sw; c = c1;
    const c2 = 2 * c;
    let y = harm[0] * s, a = s, a0 = 0;
    for (let k = 2; k <= H; k++) { const sk = c2 * a - a0; a0 = a; a = sk; if (k * fi < ny) y += harm[k - 1] * sk; }
    let e = g;
    if (i < na) { const q = Math.sin(i / na * Math.PI / 2); e *= q * q; }
    const r = n - 1 - i; if (r < nr) { const q = Math.sin(r / nr * Math.PI / 2); e *= q * q; }
    if (rough) { rp += rw; e *= 1 - rough * (0.5 + 0.5 * Math.sin(rp)); }
    if (B) { B.run(rn()); y += breath * 2.5 * B.b; }
    tmp[i] = y * e;
  }
  st.c = c; st.s = s; st.cw = cw; st.sw = sw; st.fi = fi; st.g = g; st.rp = rp;
}
// stick-slip creak: jittered pulse train at rate(u) through formants (rubber squeaks, squeezes)
function* creak(S, t0, dur, rate, forms, amp, env, jit = 0.06) {
  const sr = S.sr, i0 = Math.max(0, Math.round(t0 * sr)), n = Math.min(Math.round(dur * sr), S.d.length - i0);
  if (n <= 0) return;
  const ex = scratch2(n); ex.fill(0);
  for (let t = 0; t < dur;) {
    const u = t / dur, i = Math.round(t * sr); if (i >= n) break;
    ex[i] += env(u) * (0.6 + 0.4 * rnd()) * (rnd() < 0.06 ? 0.25 : 1);
    t += (1 / rate(u)) * (1 + jit * rn());
  }
  yield* filt(S, t0, ex, forms, amp, false);
}
// glass vessel struck: cylindrical-shell modes n=2..5 (ratios 1, 2.83, 5.42, 8.88), each a split degenerate pair (slow beats)
function* glass(S, t0, f0, tau, amp, bright, beat = 1.5) {
  const R = [1, 2.83, 5.42, 8.88], A = bright ? [1, 0.6, 0.4, 0.22] : [1, 0.35, 0.15, 0.06], TT = [1, 0.55, 0.3, 0.16], m = [];
  for (let k = 0; k < 4; k++) {
    const f = f0 * R[k] * (1 + 0.003 * rn());
    m.push([f, tau * TT[k], A[k] * 0.7], [f + beat * (k + 1) * rr(0.6, 1.4), tau * TT[k] * 0.9, A[k] * 0.3]);
  }
  const ex = bright ? mixExc(pulse(S.sr, 0.0001), nburst(S.sr, 0.0008), 0.3) : pulse(S.sr, 0.0012);
  yield* modal(S, t0, m, ex, amp);
}
// one glottal pulse of the purr: a 16 ms noise burst, 1.5 ms rise, 4.5 ms decay
function burst(ex, i0, sr, A) {
  const bl = Math.round(0.016 * sr), att = 0.0015 * sr, dec = Math.exp(-1 / (0.0045 * sr));
  let e = A;
  for (let j = 0; j < bl; j++) { ex[i0 + j] += e * rn() * Math.min(1, j / att); e *= dec; }
}
// tiny claw tick on wood
function claw(S, t, a) { ping(S, t, [[rr(3500, 6500), rr(0.0008, 0.0015), 1], [rr(1600, 2300), 0.002, 0.3], [rr(7000, 9500), 0.0005, 0.4]], a); }
// soft saturation (adds upper harmonics so low thumps survive phone speakers)
function peakOf(d) { let p = 0; for (let i = 0; i < d.length; i++) { const a = Math.abs(d[i]); if (a > p) p = a; } return p; }
function* sat(S, k) { const p = peakOf(S.d); if (!p) return; yield* drive({ d: S.d, k: k / p, g: p / Math.tanh(k) }, satRun, S.d.length); }
function satRun(st, b, end) { const d = st.d, k = st.k, g = st.g; for (let i = b; i < end; i++) d[i] = Math.tanh(k * d[i]) * g; }
// distance through the window: gentle low-pass, high-pass and one outdoor reflection
function* distant(S, Wd, lpF, hpF, dly, eg) { distantRun(S, Wd, lpF, hpF, dly, eg); yield; }
function distantRun(S, Wd, lpF, hpF, dly, eg) {
  const sr = S.sr, d = Wd.d, n = Math.min(d.length, S.d.length), a = 1 - Math.exp(-TAU * lpF / sr), h = Math.exp(-TAU * hpF / sr), D = Math.round(dly * sr), tmp = scratch(n);
  let l1 = 0, l2 = 0, hx = 0, hy = 0;
  for (let i = 0; i < n; i++) { l1 += a * (d[i] - l1); l2 += a * (l1 - l2); hy = h * (hy + l2 - hx); hx = l2; tmp[i] = hy; }
  for (let i = n - 1; i >= D; i--) tmp[i] += eg * tmp[i - D];
  addNorm(S, tmp, 0, 1);
}
function lowpass(S, f) { const a = 1 - Math.exp(-TAU * f / S.sr), d = S.d; let l1 = 0, l2 = 0; for (let i = 0; i < d.length; i++) { l1 += a * (d[i] - l1); l2 += a * (l1 - l2); d[i] = l2; } }

// =====================================================================================================
// recipes. L = target loudness (dB, ~K-weighted 100 ms max RMS; loops: mean RMS), pv = pitch variation (semitones),
// vv = volume variation (dB), thr = min seconds between plays of this name, max = simultaneous copies, wet = reverb send 0..3
// =====================================================================================================
const RECIPES = [];
function def(name, o) { RECIPES.push(Object.assign({ name, sr: 24000, dur: 0.5, n: 1, loop: false, L: -24, pv: 0.6, vv: 1.5, thr: 0.05, max: 2, wet: 1 }, o)); }

// ---------- JIT warm-up (internal, never played): runs the hot loops on tiny buffers first, so the first big
// buffers are not processed by unoptimised code (keeps the first slices short on slow phones) ----------
def('_warm', { sr: 8000, dur: 0.08, loop: true, L: -60, pv: 0, vv: 0, wet: 0, *gen(S) {
  const ex = new Float32Array(S.L); ex[3] = 1;
  for (let r = 0; r < 4; r++) {
    yield* pnoise(S, 0.1, ONE, LP, 500, 0.7);
    yield* filt(S, 0, ex, [[400, 2, 1], [900, 3, 0.5, LP]], 0.1, true);
    yield* noise(S, 0, 0.05, 0.1, AD(0.05, 0.002, 0.01), BP, u => 600 + 400 * u, 1, flut(S.sr, 30, 0.5));
    yield* nbank(S, 0, 0.05, 0.1, ONE, [[300, 1, 1, LP], [1200, 2, 0.5]]);
    yield* chirp(S, 0, 0.05, u => 1000 + 500 * u, [1, 0.3], 0.1, 0.01, 0.1, 0.05);
    yield* modal(S, 0, [[700, 0.01, 1]], pulse(S.sr, 0.001), 0.1);
    bubble(S, 0.01, 900, 0.01, 0.3, 0.1);
    yield* sat(S, 1.2);
    kLoud(S.d, S.sr, false); finish({ sr: S.sr, L: S.L, d: S.d.slice() }, { loop: false });
  }
} });

// ---------- ambience (internal) ----------
def('_room', { sr: 22050, dur: 3, loop: true, L: -54, pv: 0, vv: 0, wet: 0, *gen(S) {
  const a = cyc(7), b = cyc(11);                                       // quiet room tone: distant low air + soft hiss
  yield* pnoise(S, 1, u => 0.85 + 0.15 * a(u), LP, 900, 0.6);
  yield* pnoise(S, 0.9, u => 0.8 + 0.2 * b(u), LP, 150, 0.7);
  yield* pnoise(S, 0.1, ONE, BP, 2600, 0.7);
} });
def('_bird', { sr: 22050, dur: 1.75, n: 5, L: -42, pv: 0.5, vv: 3, thr: 0, max: 3, wet: 1, *gen(S, v) {
  const Wd = mk(S.sr, S.dur); let lpF = 5200, hpF = 450;
  if (v === 0) {                                                       // sparrow: a few quick inverted-V chirps
    let t = 0.02; const k = 3 + (rnd() * 3 | 0);
    for (let j = 0; j < k; j++) {
      const d = rr(0.05, 0.08), a = rr(3000, 3500), b = rr(4800, 5600), c = rr(2600, 3000), pk = rr(0.2, 0.35);
      yield* chirp(Wd, t, d, u => (u < pk ? a + (b - a) * Math.sin(u / pk * Math.PI / 2) : b + (c - b) * Math.sin((u - pk) / (1 - pk) * Math.PI / 2)), [1, 0.15], rr(0.6, 1), 0.01, 0, 0, 0.004, 0.01);
      t += d + rr(0.08, 0.17);
    }
  } else if (v === 1) {                                                // blackbird: mellow fluted phrase, then a soft twitter
    let t = 0.03; const k = 4 + (rnd() * 3 | 0);
    for (let j = 0; j < k && t < 1.25; j++) {
      const d = rr(0.08, 0.2), f0 = rr(1700, 2900), f1 = f0 * rr(0.8, 1.25), vb = rr(0.006, 0.02), vr = rr(25, 40);
      yield* chirp(Wd, t, d, u => (f0 + (f1 - f0) * u) * (1 + vb * Math.sin(TAU * vr * u * d)), [1, 0.12, 0.04], rr(0.5, 1), 0.006, 0, 0.02, 0.012, 0.03);
      t += d + rr(0.03, 0.09);
    }
    for (let j = 0; j < 3 && t < 1.6; j++) { const d = rr(0.03, 0.045), f0 = rr(4000, 5200); yield* chirp(Wd, t, d, u => f0 * (1 - 0.25 * u), [1, 0.1], 0.3, 0.01, 0, 0, 0.004, 0.01); t += d + 0.03; }
  } else if (v === 2) {                                                // collared dove: soft "coo-COOO-coo"
    hpF = 220; lpF = 3500;
    const notes = [[0.03, 0.22, 590, 560, 0.7], [0.37, 0.55, 620, 540, 1], [1.07, 0.36, 570, 520, 0.75]];
    for (const [t, d, a, b, g] of notes) yield* chirp(Wd, t, d, u => (u < 0.25 ? a * (1 + 0.04 * Math.sin(u / 0.25 * Math.PI / 2)) : a * 1.04 + (b - a * 1.04) * Math.pow((u - 0.25) / 0.75, 1.5)), [1, 0.25, 0.08], g, 0.004, 0, 0.06, 0.03, 0.07);
  } else if (v === 3) {                                                // great tit: "tea-cher tea-cher tea-cher"
    let t = 0.03;
    for (let j = 0; j < 3; j++) {
      yield* chirp(Wd, t, 0.06, u => 6300 - 500 * u, [1], 0.8, 0.006, 0, 0, 0.004, 0.012); t += 0.075;
      yield* chirp(Wd, t, 0.09, u => 4300 - 700 * u, [1, 0.1], 1, 0.006, 0, 0, 0.005, 0.015); t += 0.09 + rr(0.1, 0.14);
    }
  } else {                                                             // robin-like quick varied trill
    let t = 0.03; const k = 8 + (rnd() * 6 | 0);
    for (let j = 0; j < k && t < 1.6; j++) { const d = rr(0.03, 0.06), f0 = rr(3200, 6000), f1 = f0 * rr(0.7, 1.3); yield* chirp(Wd, t, d, u => f0 + (f1 - f0) * u, [1, 0.1], rr(0.4, 1), 0.01, 0, 0, 0.004, 0.01); t += d + rr(0.015, 0.05); }
  }
  yield* distant(S, Wd, lpF, hpF, rr(0.07, 0.12), 0.18);
} });
def('_leaves', { sr: 22050, dur: 2.4, n: 1, L: -46, pv: 1, vv: 3, thr: 0, max: 2, wet: 1, *gen(S) {
  const gust = HUMP(0.4, 1.6, 1.8);                                    // breeze through the leaves outside: dry contacts + air
  yield* grains(S, 0.05, 2.25, 340, u => Math.pow(gust(u), 1.5), 1500, 6500, 0.002, 0.006, 1);
  yield* noise(S, 0.05, 2.25, 0.35, gust, BP, 2800, 0.6, flut(S.sr, 6, 0.5));
  lowpass(S, 6000);
} });
def('tick', { sr: 32000, dur: 0.08, n: 2, L: -32, pv: 0.15, vv: 0.5, thr: 0.05, max: 2, wet: 2, *gen(S, v) {
  const k = v ? 0.87 : 1;                                              // wall clock: escapement double click in a small case
  for (const [t, a] of [[0.002, 1], [0.0055, 0.55]]) ping(S, t, [[2300 * k, 0.004, 1], [3900 * k, 0.003, 0.7], [6100 * k, 0.002, 0.45], [1100 * k, 0.008, 0.3]], a);
  yield;
} });

// ---------- story: realistic cat and the anomaly ----------
def('purr', { sr: 22050, dur: 4.4, loop: true, L: -28, pv: 0.3, vv: 1, thr: 0.5, max: 1, wet: 1, *gen(S) {
  // ~25 Hz laryngeal pulses (24 Hz breathing out, 27 Hz in) of short noise bursts, low-passed through chest/nose resonances
  const sr = S.sr, L = S.L, D = L / sr, P = D / 2;
  const lvl = x => { const v = x / P; if (v >= 0.03 && v < 0.46) return 0.1 + 0.45 * Math.pow(Math.sin(Math.PI * (v - 0.03) / 0.43), 0.6); if (v >= 0.52 && v < 0.97) return 0.1 + 0.9 * Math.pow(Math.sin(Math.PI * (v - 0.52) / 0.45), 0.5); return 0.1; };
  const T = []; let t = 0;
  while (t < D) { T.push(t); t += (1 / ((t % P) / P >= 0.5 ? 24 : 27)) * (1 + 0.05 * rn()); }
  const sc = D / t, ex = scratch2(L + Math.round(0.016 * sr) + 2); ex.fill(0);
  for (let k = 0; k < T.length; k++) { const ts = T[k] * sc; burst(ex, Math.round(ts * sr), sr, lvl(ts % P) * (0.75 + 0.25 * rnd())); }
  for (let i = L; i < ex.length; i++) ex[i - L] += ex[i];            // wrap: periodic excitation
  yield;
  yield* filt(S, 0, ex.subarray(0, L), [[230, 0.8, 1, LP], [170, 2, 0.6], [360, 2.5, 0.35], [720, 3, 0.15], [1400, 3, 0.05]], 1, true);
  yield* pnoise(S, 0.05, u => { const v = ((u * D) % P) / P; return v >= 0.03 && v < 0.46 ? Math.sin(Math.PI * (v - 0.03) / 0.43) : v >= 0.52 && v < 0.97 ? 0.6 * Math.sin(Math.PI * (v - 0.52) / 0.45) : 0; }, BP, 1200, 0.6);
} });
def('catStep', { sr: 22050, dur: 0.2, n: 4, L: -38, pv: 1.2, vv: 2, thr: 0.08, max: 2, wet: 1, *gen(S) {
  yield* noise(S, 0.003, 0.12, 1, AD(0.12, 0.004, 0.025), LP, rr(380, 520), 0.7);   // padded paw: muffled contact
  yield* modal(S, 0.004, [[rr(140, 200), 0.025, 1], [rr(320, 420), 0.015, 0.5]], pulse(S.sr, 0.006), 0.55);   // floorboard
  yield* noise(S, 0.005, 0.03, 0.05, AD(0.03, 0.002, 0.01), HP, 3000, 0.7);   // fur brush
} });
def('catLand', { sr: 22050, dur: 0.45, n: 2, L: -30, pv: 0.8, thr: 0.2, max: 1, wet: 2, *gen(S) {
  const t2 = rr(0.06, 0.09);                                           // front paws, then hind paws
  for (const [t, a] of [[0.003, 1], [t2, 0.8]]) {
    yield* noise(S, t, 0.15, a, AD(0.15, 0.004, 0.035), LP, 450, 0.7);
    yield* modal(S, t + 0.001, [[rr(105, 125), 0.04, 1], [rr(220, 250), 0.03, 0.6], [rr(380, 430), 0.015, 0.3]], pulse(S.sr, 0.008), a * 0.7);
  }
  yield* noise(S, 0.02, 0.3, 0.1, HUMP(0.2, 1.2, 2), BP, 1200, 0.7);
} });
def('hiss', { dur: 1.0, L: -21, pv: 0.6, thr: 0.5, max: 1, wet: 2, *gen(S) {
  const D = 0.9, env = u => (u < 0.03 ? Math.pow(Math.sin(u / 0.03 * Math.PI / 2), 2) : 1) * (u > 0.62 ? Math.pow(1 - (u - 0.62) / 0.38, 1.6) : 1);
  yield* noise(S, 0.003, 0.02, 0.6, AD(0.02, 0.0005, 0.005), HP, 800, 0.7);   // spit onset
  // forced air through the open mouth: one noise through mouth/tract bands (gains ~ level / sqrt(bandwidth)), tremor
  yield* nbank(S, 0.004, D, 1, env, [[3000, 1.6, 1, BP], [6000, 2, 0.55, BP], [1400, 1.2, 0.38, BP], [7000, 0.7, 0.15, HP]], flut(S.sr, 9, 0.28));
} });
def('jarClink', { dur: 1.4, L: -24, pv: 0.5, thr: 0.1, max: 2, wet: 3, *gen(S) {
  yield* glass(S, 0.002, rr(620, 700), 0.5, 1, true, 0.9);            // big thick jar, tapped by a claw
  yield* noise(S, 0.002, 0.006, 0.15, AD(0.006, 0.0003, 0.001), HP, 4000, 0.7);
  yield* modal(S, 0.002, [[210, 0.03, 1], [520, 0.015, 0.5]], pulse(S.sr, 0.001), 0.2);
} });
def('pour', { sr: 22050, dur: 3.4, L: -24, pv: 0.3, thr: 1, max: 1, wet: 2, *gen(S) {
  const sr = S.sr, D = 2.95, Wd = mk(sr, S.dur);
  const se = u => { const t = u * D; return (t < 0.07 ? t / 0.07 : 1) * (1 + 0.35 * Math.exp(-Math.pow((t - 0.15) / 0.08, 2))) * (t > 2.45 ? Math.pow(Math.max(0, (D - t) / 0.5), 1.3) : 1) * (0.85 + 0.15 * Math.sin(TAU * 1.7 * t + Math.sin(TAU * 0.6 * t))); };
  yield* cloud(Wd, 0, D, 420, 500, 3200, 0.08, 0.35, 0.2, 1.2, se);  // entrained bubbles
  yield* noise(Wd, 0, D, 0.5, se, BP, 1800, 0.5, flut(sr, 35, 0.5));  // stream turbulence
  // air column above the rising liquid (quarter-wave, open top): its resonance climbs as the jar fills
  yield* drive({ F: new SVF(sr), d: S.d, w: Wd.d, sr, D }, pourRun, Wd.d.length);
  yield* drop(S, 3.02, rr(1200, 1700), 0.35); yield* drop(S, 3.2, rr(1200, 1700), 0.2);
} });
function pourRun(st, b, end) {
  const { F, d, w, sr, D } = st;
  for (let i = b; i < end; i++) {
    if ((i & 15) === 0) { const t = Math.min(i / sr, D) / D, Lc = 0.30 - 0.24 * t; F.set(343 / (4 * (Lc + 0.05)), 3.5); }
    F.run(w[i]); d[i] += 0.55 * w[i] + 1.1 * F.b;
  }
}
def('bubbles', { dur: 2.0, L: -25, pv: 0.8, thr: 0.5, max: 1, wet: 2, *gen(S) {
  let t = 0.01, k = 0;                                                 // sparse rising blubs, some in short trains, thinning out
  while (t < 1.75) {
    const f = rlog(280, 1100), m = rnd() < 0.4 ? 2 + (rnd() * 3 | 0) : 1, a = rr(0.35, 1) * Math.pow(400 / f, 0.3);
    for (let j = 0; j < m; j++) bubble(S, t + j * rr(0.03, 0.06), f * (1 + 0.06 * j) * rr(0.97, 1.03), tauP(f) * rr(1.3, 2), rr(0.2, 0.5), a * Math.pow(0.8, j));
    t += rr(0.04, 0.2) * (1 + 2.5 * t / 1.75);
    if ((++k & 7) === 0) yield;
  }
  yield* noise(S, 0, 1.95, 0.02, AD(1.95, 0.05, 0.5), HP, 3000, 0.7);
} });
def('mouseScurry', { dur: 1.2, loop: true, L: -31, pv: 0.5, thr: 0.2, max: 1, wet: 1, *gen(S) {
  const D = S.L / S.sr, N = Math.round(D / 0.1), per = D / N, offs = [0, 0.009, 0.02, 0.028];   // gallop: 4 quick footfalls per stride
  for (let k = 0; k < N; k++) for (const o of offs) { const t = 0.003 + k * per + o + rr(-0.002, 0.002); claw(S, t, rr(0.45, 1)); if (rnd() < 0.3) claw(S, t + rr(0.003, 0.006), rr(0.2, 0.5)); }
  yield;
  yield* pnoise(S, 0.06, u => 0.4 + 0.6 * Math.pow(0.5 + 0.5 * Math.cos(TAU * N * u), 2), BP, 3500, 0.8);   // body brushing
} });
def('rumble', { sr: 22050, dur: 3.6, L: -21, pv: 0.4, thr: 1, max: 1, wet: 1, *gen(S) {
  const env = u => (u < 0.58 ? Math.pow(u / 0.58, 2.2) : Math.pow((1 - u) / 0.42, 1.4)) * (0.8 + 0.2 * Math.sin(TAU * 2.6 * u + 1.7 * Math.sin(TAU * 1.1 * u)));
  // deep low-passed noise swell, with the house structure humming along (gains ~ level / sqrt(bandwidth))
  yield* nbank(S, 0, 3.6, 1, env, [[75, 0.9, 1, LP], [220, 0.7, 0.23, LP], [48, 5, 1.1, BP], [70, 5, 0.7, BP], [98, 5, 0.5, BP]]);
  yield;
  yield* sat(S, 1.6);
} });
def('shimmer', { sr: 22050, dur: 3.4, L: -23, pv: 0.3, thr: 1, max: 1, wet: 3, *gen(S) {
  // wet finger round a wine-glass rim: the rim modes ring as split pairs (slow beats), stick-slip friction noise on top
  const sr = S.sr, n = S.d.length, f1 = rr(800, 840), T1 = 2.3, circ = rr(0.9, 1.2), cph = rr(0, TAU);
  const M = 6, st = {
    sr, Fq: [f1, f1 + 1.3, f1 * 2.83, f1 * 2.83 + 3.1, f1 * 5.42, f1 * 5.42 + 4.6], A: new Float64Array([0.6, 0.4, 0.13, 0.09, 0.035, 0.025]), M,
    C: new Float64Array(M).fill(1), Sn: new Float64Array(M), CW: new Float64Array(M), SW: new Float64Array(M), tmp: scratch(n),
    wob: vnoise(sr / 32, 3), Fn: new SVF(sr).set(f1, 8), Fh: new SVF(sr).set(3000, 1), r0: 0, r1: 0, q0: 0, q1: 0,
    gains: t => {                                                       // CO[0] = ring (glass), CO[1] = rub (finger contact)
      const rub = t < 0.9 ? Math.pow(Math.sin(t / 0.9 * Math.PI / 2), 2) : t < T1 ? 1 : Math.max(0, 1 - (t - T1) / 0.08);
      const am = 1 + 0.16 * Math.sin(TAU * circ * t + cph);           // the finger circling past the mode's nodes
      CO[0] = (t < T1 ? rub : Math.exp(-(t - T1) / 0.4)) * am; CO[1] = rub * am;
    },
  };
  yield* drive(st, shimmerRun, n);
  addNorm(S, st.tmp, 0, 1);
} });
function shimmerRun(st, b, end) {
  const { sr, Fq, A, M, C, Sn, CW, SW, tmp, wob, Fn, Fh, gains } = st;
  let r0 = st.r0, r1 = st.r1, q0 = st.q0, q1 = st.q1;
  for (let i = b; i < end; i++) {
    const j = i & 31;
    if (j === 0) {
      const fm = 1 + 0.0007 * wob();                                   // stick-slip pitch wobble
      for (let k = 0; k < M; k++) { const w = TAU * Fq[k] * fm / sr; CW[k] = Math.cos(w); SW[k] = Math.sin(w); const nm = 1 / Math.sqrt(C[k] * C[k] + Sn[k] * Sn[k]); C[k] *= nm; Sn[k] *= nm; }
      gains(i / sr); r0 = CO[0]; q0 = CO[1]; gains((i + 32) / sr); r1 = CO[0]; q1 = CO[1];
    }
    const w = j / 32, ring = r0 + (r1 - r0) * w, rub = q0 + (q1 - q0) * w;
    let y = 0;
    for (let k = 0; k < M; k++) { const c2 = C[k] * CW[k] - Sn[k] * SW[k]; Sn[k] = Sn[k] * CW[k] + C[k] * SW[k]; C[k] = c2; y += A[k] * Sn[k]; }
    const z = rn(); Fn.run(z); Fh.run(z);
    tmp[i] = y * ring + (Fn.b + Fh.b * 0.08) * rub;
  }
  st.r0 = r0; st.r1 = r1; st.q0 = q0; st.q1 = q1;
}
def('shrink', { dur: 1.1, L: -21, pv: 0.4, thr: 0.5, max: 1, wet: 2, *gen(S) {
  // rubbery squeeze sliding down (rate and formants fall), then a small pop
  yield* creak(S, 0.01, 0.85, u => 320 * Math.pow(110 / 320, u), [[u => 1800 * Math.pow(0.39, u), 4, 1], [u => 3200 * Math.pow(0.47, u), 5, 0.5], [u => 700 * Math.pow(0.6, u), 3, 0.5]], 0.8, AR(0.07, 0.15), 0.06);
  yield* noise(S, 0.01, 0.85, 0.2, AR(0.1, 0.2), BP, u => 1500 * Math.pow(0.4, u), 1.5, flut(S.sr, 40, 0.6));
  bubble(S, 0.9, 700, 0.025, 1.0, 0.8);
  yield* noise(S, 0.9, 0.006, 0.4, AD(0.006, 0.0003, 0.001), HP, 1500, 0.7);
} });
def('whoosh', { dur: 0.9, n: 2, L: -23, pv: 0.8, thr: 0.2, max: 2, wet: 1, *gen(S) {
  const env = HUMP(0.55, 2.2, 1.5), f = u => (u < 0.55 ? 300 * Math.pow(1300 / 300, u / 0.55) : 1300 * Math.pow(500 / 1300, (u - 0.55) / 0.45));
  yield* noise(S, 0, 0.9, 0.8, env, BP, f, 1.1);                        // air pushed past: band sweeps up and back
  yield* noise(S, 0, 0.9, 0.45, env, LP, 500, 0.7);
  yield* noise(S, 0, 0.9, 0.05, env, HP, 3000, 0.7);
} });
def('thud', { sr: 22050, dur: 0.8, L: -20, pv: 0.5, thr: 0.2, max: 2, wet: 2, *gen(S) {
  const ex = mixExc(pulse(S.sr, 0.014), nburst(S.sr, 0.02, 500), 0.4);   // heavy soft body on floorboards
  yield* modal(S, 0.003, [[62, 0.12, 1], [96, 0.09, 0.7], [148, 0.07, 0.5], [230, 0.04, 0.35], [390, 0.025, 0.2]], ex, 1);
  yield* noise(S, 0.003, 0.2, 0.5, AD(0.2, 0.002, 0.04), LP, 400, 0.7);
  yield* sat(S, 1.8);
} });

// ---------- tiny jelly cat ----------
def('pawJelly', { dur: 0.15, n: 6, L: -36, pv: 1.5, vv: 2, thr: 0.05, max: 3, wet: 1, *gen(S) {
  const t0 = 0.002;                                                    // tiny gummy paw: squishy contact, micro bubble, sticky release
  yield* noise(S, t0, 0.06, 1, AD(0.06, 0.002, 0.012), BP, u => 2400 * Math.pow(0.3, u), 1.2);
  yield* noise(S, t0 + rr(0.004, 0.01), 0.07, 0.45, HUMP(0.25, 1.5, 2), LP, 1100, 0.8, flut(S.sr, 160, 0.6));
  bubble(S, t0 + rr(0.006, 0.02), rr(750, 1300), rr(0.01, 0.018), rr(0.2, 0.5), rr(0.15, 0.3));
  if (rnd() < 0.7) yield* noise(S, t0 + rr(0.06, 0.09), 0.012, 0.12, AD(0.012, 0.0005, 0.002), HP, 3000, 0.7);
} });
def('jump', { dur: 0.34, n: 3, L: -28, pv: 1, thr: 0.12, max: 2, wet: 1, *gen(S) {
  yield* noise(S, 0.003, 0.09, 0.8, AD(0.09, 0.003, 0.025), BP, u => 500 * Math.pow(5, u), 2);   // paws peel off the floor
  bubble(S, 0.012, rr(600, 800), 0.02, rr(0.5, 0.8), 0.35);
  yield* noise(S, 0.01, 0.3, 0.35, HUMP(0.25, 1.5, 2.5), LP, u => 900 - 300 * u, 0.7);           // little air movement
  yield* modal(S, 0.004, [[rr(170, 200), 0.04, 1], [rr(300, 340), 0.025, 0.4]], pulse(S.sr, 0.004), 0.3);
} });
def('land', { dur: 0.42, n: 3, L: -26, pv: 1, thr: 0.1, max: 2, wet: 2, *gen(S) {
  const t0 = 0.003;                                                    // gummy body hits wood: soft thump + wet squish
  yield* modal(S, t0, [[rr(150, 175), 0.05, 1], [rr(250, 280), 0.032, 0.5], [rr(400, 450), 0.02, 0.3]], pulse(S.sr, 0.006), 1);
  yield* noise(S, t0, 0.12, 0.6, AD(0.12, 0.001, 0.025), LP, 600, 0.7);
  yield* noise(S, t0 + 0.004, 0.13, 0.5, HUMP(0.2, 1.5, 2), BP, u => 1500 * Math.pow(0.33, u), 1.5, flut(S.sr, 120, 0.5));
  for (let k = 0; k < 3; k++) bubble(S, t0 + rr(0.01, 0.07), rr(700, 1500), rr(0.008, 0.015), rr(0.2, 0.5), rr(0.1, 0.22));
} });
def('dive', { dur: 1.15, L: -22, pv: 0.6, thr: 0.3, max: 1, wet: 2, *gen(S) {
  const tp = 0.36;                                                     // whoosh, then a plop into the water in the glass
  yield* noise(S, 0, tp + 0.02, 0.6, HUMP(0.75, 2, 1.2), BP, u => 350 * Math.pow(4, u), 1.0);
  yield* noise(S, 0, tp + 0.02, 0.3, HUMP(0.75, 2, 1.2), LP, 500, 0.7);
  yield* noise(S, tp, 0.03, 0.7, AD(0.03, 0.0005, 0.007), LP, 2500, 0.7);
  bubble(S, tp + 0.003, 545, 0.045, 0.6, 0.9);
  yield* cloud(S, tp + 0.01, 0.28, 12, 900, 3000, 0.08, 0.28, 0.25, 1.5, u => Math.exp(-3 * u));
  yield* noise(S, tp + 0.002, 0.25, 0.25, AD(0.25, 0.003, 0.06), BP, 2500, 0.8);
  yield* glass(S, tp + 0.004, 1050, 0.35, 0.4, false);
} });
def('splash', { dur: 0.75, n: 2, L: -22, pv: 0.8, thr: 0.15, max: 2, wet: 2, *gen(S) {
  const t0 = 0.003;
  yield* noise(S, t0, 0.04, 0.6, AD(0.04, 0.0005, 0.01), BP, 2500, 0.5);
  yield* noise(S, t0 + 0.002, 0.32, 0.5, AD(0.32, 0.004, 0.08), BP, u => 3000 * Math.pow(0.5, u), 0.7, flut(S.sr, 90, 0.6));
  yield* cloud(S, t0, 0.35, 22, 900, 3800, 0.1, 0.35, 0.2, 1.3, u => Math.exp(-4 * u));
  for (let k = 0; k < 3; k++) yield* drop(S, t0 + rr(0.15, 0.48), rr(1200, 2000), rr(0.12, 0.25));   // droplets falling back
  yield* glass(S, t0 + 0.002, rr(1100, 1200), 0.4, 0.22, false);
} });
def('glassClink', { dur: 1.0, n: 2, L: -26, pv: 0.6, thr: 0.08, max: 3, wet: 3, *gen(S) {
  yield* glass(S, 0.002, rr(1180, 1320), 0.35, 1, true);               // the floor tumbler, tapped
  yield* noise(S, 0.002, 0.006, 0.18, AD(0.006, 0.0003, 0.001), HP, 4000, 0.7);
} });
def('slurp', { dur: 1.15, L: -22, pv: 0.7, thr: 0.3, max: 1, wet: 2, *gen(S) {
  const tp = 0.3;                                                      // suction slurp, cork-like pop, then drips
  yield* noise(S, 0, tp + 0.01, 0.6, HUMP(0.92, 1.6, 0.5), BP, u => (550 + 500 * u) * (1 + 0.25 * Math.sin(TAU * 5.3 * u) + 0.12 * Math.sin(TAU * 9.1 * u + 1)), 4, flut(S.sr, 30, 0.8));
  for (let k = 0; k < 8; k++) bubble(S, rr(0.03, tp - 0.02), rr(600, 1300), rr(0.012, 0.025), rr(0.1, 0.4), rr(0.15, 0.35));
  bubble(S, tp, 520, 0.03, 1.0, 1.0);
  yield* noise(S, tp, 0.012, 0.5, AD(0.012, 0.0005, 0.003), LP, 3000, 0.7);
  for (const [t, a] of [[0.47, 0.35], [0.64, 0.26], [0.86, 0.2], [1.02, 0.12]]) yield* drop(S, t + rr(-0.02, 0.02), rr(1200, 1800), a);
} });
def('drip', { dur: 0.25, n: 5, L: -30, pv: 1, thr: 0.05, max: 4, wet: 2, *gen(S) {
  yield* drop(S, 0.003, rr(1150, 1900), 1);
  if (rnd() < 0.5) bubble(S, rr(0.03, 0.06), rr(2200, 3000), 0.006, 0.3, 0.15);
} });

// ---------- abilities ----------
def('melt', { dur: 0.8, n: 2, L: -21, pv: 0.8, thr: 0.25, max: 1, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.6, 0.8, HUMP(0.3, 1, 1.8), BP, u => 1400 * Math.pow(0.2, u), 3, flut(S.sr, 40, 0.7));   // squelch flattening
  yield* noise(S, 0.002, 0.4, 0.45, HUMP(0.3, 1.2, 2), LP, 380, 0.8);
  for (let k = 0; k < 8; k++) { const u = k / 8; bubble(S, 0.01 + u * 0.45 + rr(0, 0.03), 1100 * Math.pow(0.45, u) * rr(0.85, 1.15), rr(0.018, 0.035), rr(0.3, 0.8), rr(0.2, 0.45)); }
  yield* noise(S, 0.3, 0.48, 0.1, HUMP(0.35, 1.5, 1.5), HP, 2500, 0.7);   // thin spreading film
} });
def('reform', { dur: 0.55, n: 2, L: -22, pv: 0.8, thr: 0.25, max: 1, wet: 2, *gen(S) {
  const tp = 0.3;
  yield* noise(S, 0.002, tp, 0.6, HUMP(0.9, 1.6, 0.6), BP, u => 300 * Math.pow(4.3, u), 3, flut(S.sr, 35, 0.7));
  for (let k = 0; k < 4; k++) bubble(S, 0.05 + k * 0.06 + rr(0, 0.02), 600 * Math.pow(2, k / 3) * rr(0.9, 1.1), 0.018, rr(0.3, 0.6), rr(0.18, 0.3));
  bubble(S, tp, rr(400, 450), 0.045, 0.9, 1);                          // gloopy pop back to shape
  yield* noise(S, tp, 0.015, 0.3, AD(0.015, 0.0005, 0.004), LP, 2000, 0.7);
  yield* noise(S, tp + 0.08, 0.04, 0.15, AD(0.04, 0.003, 0.012), BP, 900, 1.5);
  yield* noise(S, tp + 0.15, 0.04, 0.08, AD(0.04, 0.003, 0.012), BP, 800, 1.5);
} });
def('slither', { sr: 22050, dur: 2.0, loop: true, L: -30, pv: 0.5, thr: 0.1, max: 2, wet: 1, *gen(S) {
  const D = S.L / S.sr, k1 = Math.round(2.2 * D), k2 = Math.max(1, Math.round(0.4 * D));   // wet sliding, pushed in irregular waves
  const und = u => 0.5 + 0.5 * Math.pow(0.5 + 0.5 * Math.sin(TAU * k1 * u + 0.6 * Math.sin(TAU * k2 * u)), 1.5);
  const wf = cyc(D * 2), fl = cyc(D * 25);
  yield* pnoise(S, 0.7, und, BP, u => 950 * (1 + 0.3 * wf(u)), 1.2, u => 0.6 + 0.4 * fl(u));
  yield* pnoise(S, 0.3, und, LP, 420, 0.7);
  for (let k = 0, nb = Math.round(D * 7); k < nb; k++) bubble(S, rr(0, D), rr(900, 2300), rr(0.007, 0.015), 0.3, rr(0.06, 0.16));
  for (let k = 0, nc = Math.round(D * 4); k < nc; k++) yield* noise(S, rr(0, D), 0.004, rr(0.04, 0.1), AD(0.004, 0.0003, 0.001), HP, 3000, 0.7);
} });
def('split', { dur: 0.7, L: -20, pv: 0.6, thr: 0.3, max: 1, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.2, 0.8, AD(0.2, 0.003, 0.05), BP, u => 1800 * Math.pow(0.33, u), 1.5, flut(S.sr, 60, 0.5));
  for (const t of [0.008, 0.035, 0.06, 0.095, 0.14, 0.2]) bubble(S, t + rr(0, 0.012), rr(350, 900), rr(0.02, 0.04), rr(0.5, 1), rr(0.5, 0.9));   // burst of wet pops
  for (let k = 0; k < 3; k++) { const t = rr(0.25, 0.5); yield* noise(S, t, 0.05, 0.28, AD(0.05, 0.001, 0.01), LP, 1500, 0.7); bubble(S, t + 0.002, rr(900, 1500), 0.012, 0.4, 0.15); }   // blobs land
} });
def('merge', { dur: 0.5, L: -22, pv: 0.6, thr: 0.25, max: 1, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.2, 0.6, HUMP(0.85, 1.5, 1), BP, u => 1200 * Math.pow(0.33, u), 3, flut(S.sr, 40, 0.6));
  bubble(S, 0.17, 380, 0.05, 0.7, 1);                                  // one big gloop
  yield* noise(S, 0.17, 0.02, 0.3, AD(0.02, 0.001, 0.005), LP, 1800, 0.7);
  bubble(S, 0.26, rr(900, 1200), 0.015, 0.4, 0.2); bubble(S, 0.31, rr(1300, 1600), 0.012, 0.4, 0.12);
} });
def('pop', { dur: 0.15, n: 3, L: -28, pv: 1.5, thr: 0.04, max: 4, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.004, 0.5, AD(0.004, 0.0002, 0.0008), HP, 1500, 0.7);   // film rupture
  bubble(S, 0.0025, rr(1500, 2200), 0.012, rr(0.6, 1), 0.7);
} });
def('stretch', { dur: 0.9, n: 2, L: -22, pv: 0.8, thr: 0.3, max: 1, wet: 2, *gen(S) {
  // taffy/rubber under rising tension: stick-slip creak whose rate climbs, with a sticky wet layer
  yield* creak(S, 0.01, 0.85, u => 90 * Math.pow(2.9, u), [[750, 4, 1], [1700, 5, 0.6], [3200, 6, 0.3]], 0.9, AR(0.15, 0.12), 0.08);
  yield* noise(S, 0.01, 0.85, 0.12, AR(0.1, 0.2), BP, 1200, 1, flut(S.sr, 50, 0.7));
} });
def('snap', { dur: 0.4, n: 2, L: -21, pv: 0.8, thr: 0.2, max: 1, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.03, 0.7, AD(0.03, 0.0004, 0.004), BP, 2500, 0.7);   // slap
  yield* modal(S, 0.002, [[rr(200, 230), 0.035, 1], [rr(330, 360), 0.02, 0.5], [rr(85, 100), 0.05, 0.6]], pulse(S.sr, 0.003), 0.9);   // rubbery thwap
  yield* noise(S, 0.05, 0.05, 0.3, AD(0.05, 0.002, 0.012), BP, 700, 1.2);   // jelly wobbles settling
  yield* noise(S, 0.1, 0.05, 0.15, AD(0.05, 0.002, 0.012), BP, 650, 1.2);
  yield* modal(S, 0.05, [[150, 0.03, 1]], pulse(S.sr, 0.006), 0.2);
} });
def('freeze', { dur: 1.2, n: 2, L: -21, pv: 0.5, thr: 0.4, max: 1, wet: 2, *gen(S) {
  yield* crackle(S, 0, 1.1, 45, HUMP(0.35, 1.2, 1.5), 2000, 7500, 0.0004, 0.003, 1);   // ice crackling as it forms
  for (let k = 0; k < 3; k++) { const f = rr(1300, 2200); yield* modal(S, rr(0.1, 0.75), [[f, rr(0.008, 0.02), 1], [f * 1.71, 0.01, 0.6], [f * 2.63, 0.006, 0.4]], pulse(S.sr, 0.0002), rr(0.5, 0.85)); }
  yield* noise(S, 0, 1.15, 0.06, HUMP(0.3, 1.5, 2), HP, 3000, 0.7);    // cold mist
} });
def('iceSlide', { dur: 2.0, loop: true, L: -28, pv: 0.4, thr: 0.1, max: 1, wet: 1, *gen(S) {
  const D = S.L / S.sr, g1 = cyc(D * 140), g2 = cyc(D * 23), sp = u => 0.8 + 0.2 * Math.sin(TAU * Math.max(1, Math.round(D * 0.7)) * u);
  const gr = u => 0.35 + 0.65 * Math.abs(g1(u)) * (0.6 + 0.4 * g2(u));   // wood-grain roughness
  yield* pnoise(S, 0.6, sp, BP, 1600, 1.5, gr);                        // ice scraping across the planks
  yield* pnoise(S, 0.3, sp, BP, 3800, 2, gr);
  yield* pnoise(S, 0.35, sp, LP, 250, 0.8);                            // the block's body rattling
  yield* crackle(S, 0, D, Math.round(D * 25), ONE, 2000, 5500, 0.003, 0.009, 0.15);   // grit
  for (let k = 0; k < 4; k++) yield* modal(S, 0.15 + k * D / 4, [[rr(200, 240), 0.03, 1], [rr(450, 520), 0.015, 0.5], [2300, 0.006, 0.3]], pulse(S.sr, 0.0015), 0.35);   // plank seams
} });
def('iceMelt', { dur: 1.6, L: -22, pv: 0.5, thr: 0.4, max: 1, wet: 2, *gen(S) {
  yield* crackle(S, 0, 0.45, 16, HUMP(0.2, 1, 1.5), 2000, 6500, 0.0005, 0.002, 0.8);
  yield* noise(S, 0.25, 0.55, 0.35, HUMP(0.3, 1.5, 2), LP, u => 1200 - 700 * u, 0.8, flut(S.sr, 25, 0.5));   // wet slump
  for (let k = 0; k < 4; k++) bubble(S, rr(0.3, 0.6), rr(500, 900), rr(0.02, 0.03), 0.4, rr(0.12, 0.25));
  for (const [t, a] of [[0.62, 0.6], [0.86, 0.45], [1.07, 0.35], [1.32, 0.25]]) yield* drop(S, t + rr(-0.03, 0.03), rr(1100, 1700), a);
} });
def('iceBump', { sr: 32000, dur: 0.45, n: 2, L: -23, pv: 0.8, thr: 0.12, max: 2, wet: 2, *gen(S) {
  const b = rr(0.9, 1.1);                                              // ice block knocked: bright inharmonic modes + floor thock
  yield* modal(S, 0.002, [[2300 * b, 0.04, 1], [3700 * b, 0.03, 0.7], [5300 * b, 0.02, 0.5], [6900 * b, 0.015, 0.35], [8800 * b, 0.01, 0.2]], pulse(S.sr, 0.0005), 0.6);
  yield* modal(S, 0.002, [[rr(170, 200), 0.03, 1], [rr(400, 450), 0.02, 0.6], [rr(740, 800), 0.015, 0.4]], pulse(S.sr, 0.002), 0.6);
  yield* noise(S, 0.006, 0.08, 0.15, AD(0.08, 0.003, 0.03), BP, 2000, 1.2, flut(S.sr, 140, 0.6));
} });
def('fridgeHum', { sr: 22050, dur: 2.0, loop: true, L: -44, pv: 0.1, vv: 0.5, thr: 0.5, max: 1, wet: 0, *gen(S) {
  // compressor shaking at ~48 Hz with loose-panel chatter, through cabinet resonances; plus low airflow
  const sr = S.sr, L = S.L, D = L / sr, N = Math.round(D * 48), per = D / N, ex = scratch2(L + 512); ex.fill(0);
  const shake = pulse(sr, 0.0025), chat = pulse(sr, 0.0006);          // smooth shaking push, sharper loose-panel tap
  const add = (i, p, a) => { for (let j = 0; j < p.length; j++) ex[i + j] += a * p[j]; };
  for (let k = 0; k < N; k++) {
    const t = 0.004 + k * per + per * 0.03 * rn(), u = t / D, A = 0.7 + 0.3 * Math.sin(TAU * 2 * u + 1.2 * Math.sin(TAU * 3 * u)), i = Math.round(t * sr);
    add(i, shake, A * (0.8 + 0.2 * rnd()));
    if (rnd() < 0.4) add(i + Math.round(rr(0.001, 0.004) * sr), chat, A * rr(0.1, 0.3) * (rnd() < 0.5 ? -1 : 1));
  }
  for (let i = L; i < ex.length; i++) ex[i - L] += ex[i];
  yield* filt(S, 0, ex.subarray(0, L), [[96, 4, 1], [144, 5, 0.7], [240, 6, 0.55], [430, 8, 0.4], [660, 8, 0.28], [1150, 10, 0.12]], 1, true);
  yield* pnoise(S, 0.25, ONE, LP, 300, 0.7);
} });

// ---------- mouse ----------
def('mouseStep', { sr: 32000, dur: 0.06, n: 6, L: -34, pv: 1.5, vv: 2, thr: 0.035, max: 3, wet: 1, *gen(S) {
  const k = 1 + (rnd() * 2.6 | 0); let t = 0.002;                      // 1-3 claw ticks + a faint pad
  for (let j = 0; j < k; j++) { claw(S, t, j ? rr(0.4, 0.7) : 1); t += rr(0.004, 0.009); }
  yield* noise(S, 0.002, 0.012, 0.18, AD(0.012, 0.0005, 0.003), LP, 900, 0.7);
} });
def('squeak', { sr: 32000, dur: 0.38, n: 6, L: -25, pv: 1.2, thr: 0.12, max: 2, wet: 2, *gen(S) {
  const nc = 1 + (rnd() * 2.7 | 0); let t = 0.004;                     // 1-3 chirps, rise-fall contour, jitter, breath
  for (let c = 0; c < nc && t < 0.3; c++) {
    const d = Math.min(rr(0.05, 0.13) * (c ? 0.8 : 1), 0.37 - t), fs = rr(2600, 3800), fp = fs * rr(1.12, 1.4), fe = fs * rr(0.78, 1.0), pk = rr(0.25, 0.55);
    yield* chirp(S, t, d, u => (u < pk ? fs + (fp - fs) * Math.sin(u / pk * Math.PI / 2) : fp + (fe - fp) * (1 - Math.cos((u - pk) / (1 - pk) * Math.PI / 2))), [1, 0.35, 0.12, 0.05], c ? rr(0.5, 0.85) : 1, 0.012, 0, 0.05);
    t += d + rr(0.03, 0.07);
  }
} });
def('squeakAlert', { sr: 32000, dur: 0.36, n: 2, L: -22, pv: 0.6, thr: 0.25, max: 1, wet: 2, *gen(S) {
  yield* chirp(S, 0.004, 0.045, u => 3900 + 400 * Math.sin(u * Math.PI), [1, 0.4, 0.15], 0.55, 0.015, 0.2, 0.06);
  const f0 = rr(3700, 4000), f1 = f0 * rr(1.3, 1.4);                   // sharp "ee-EEK" with a scratchy edge
  yield* chirp(S, 0.075, 0.2, u => (u < 0.15 ? f0 + (f1 - f0) * Math.sin(u / 0.15 * Math.PI / 2) : f1 * (1 - 0.12 * (u - 0.15) / 0.85)) - (u > 0.85 ? (u - 0.85) / 0.15 * 600 : 0), [1, 0.5, 0.25, 0.1], 1, 0.02, 0.35, 0.08);
} });
def('sniff', { dur: 0.42, n: 3, L: -30, pv: 1, thr: 0.25, max: 1, wet: 1, *gen(S) {
  const k = 3 + (rnd() < 0.5 ? 1 : 0), fc = rr(3800, 5200); let t = 0.003;   // rapid little inhalations
  for (let j = 0; j < k; j++) { const d = rr(0.03, 0.045); yield* noise(S, t, d, j === k - 1 ? 0.7 : rr(0.85, 1), HUMP(0.3, 1.2, 1.5), BP, fc * rr(0.92, 1.08), 1.5); t += rr(0.07, 0.095); }
} });
def('mouseLunge', { sr: 32000, dur: 0.55, L: -20, pv: 0.6, thr: 0.3, max: 1, wet: 2, *gen(S) {
  for (let k = 0; k < 14; k++) claw(S, 0.003 + Math.pow(rnd(), 1.3) * 0.22, rr(0.4, 1));   // scrabble
  yield* noise(S, 0.003, 0.28, 0.3, HUMP(0.4, 1.5, 2), BP, u => 1200 * Math.pow(2, u), 1);
  yield* chirp(S, 0.06, 0.26, u => 4200 + 1200 * Math.sin(Math.min(1, u * 1.6) * Math.PI / 2) - (u > 0.6 ? (u - 0.6) * 2800 : 0), [1, 0.45, 0.2], 0.7, 0.02, 0.25, 0.06);   // squeal
} });
def('chomp', { dur: 0.3, n: 2, L: -22, pv: 0.8, thr: 0.2, max: 1, wet: 2, *gen(S) {
  ping(S, 0.003, [[3200, 0.0015, 1], [4800, 0.001, 0.6]], 0.5); ping(S, 0.011, [[3000, 0.0015, 1], [4500, 0.001, 0.6]], 0.35);   // teeth meet
  yield* modal(S, 0.004, [[rr(170, 190), 0.03, 1], [rr(320, 340), 0.02, 0.5]], pulse(S.sr, 0.005), 0.8);   // soft bite thump
  yield* noise(S, 0.004, 0.08, 0.4, AD(0.08, 0.001, 0.02), LP, 500, 0.7);
  yield* noise(S, 0.008, 0.1, 0.4, AD(0.1, 0.004, 0.035), BP, u => 1100 - 500 * u, 1.5, flut(S.sr, 80, 0.5));   // jelly squish
  bubble(S, 0.03, rr(700, 900), 0.015, 0.4, 0.15);
} });

// ---------- game ----------
def('caught', { dur: 1.1, L: -17, pv: 0.4, thr: 0.5, max: 1, wet: 2, *gen(S) {
  yield* modal(S, 0.003, [[110, 0.07, 1], [175, 0.05, 0.6], [290, 0.03, 0.35], [460, 0.015, 0.2]], pulse(S.sr, 0.008), 1);   // thump
  yield* noise(S, 0.003, 0.15, 0.6, AD(0.15, 0.001, 0.03), LP, 700, 0.7);
  yield* noise(S, 0.012, 0.34, 0.6, HUMP(0.15, 1.2, 1.8), BP, u => 1600 * Math.pow(0.22, u), 2.5, flut(S.sr, 45, 0.6));   // squish
  for (let k = 0; k < 5; k++) bubble(S, rr(0.02, 0.3), rr(400, 900), rr(0.02, 0.035), rr(0.4, 0.8), rr(0.25, 0.5));
  const wf = u => (u < 0.5 ? 500 * Math.pow(3.2, u * 2) : 1600 * Math.pow(0.5, (u - 0.5) * 2));   // whoosh away
  yield* noise(S, 0.25, 0.82, 0.45, HUMP(0.4, 2, 1.6), BP, wf, 1.2);
  yield* noise(S, 0.25, 0.82, 0.25, HUMP(0.4, 2, 1.6), LP, 600, 0.7);
} });
def('respawn', { dur: 0.45, L: -24, pv: 0.6, thr: 0.4, max: 1, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.12, 0.3, HUMP(0.6, 1.5, 1.5), BP, u => 700 + 300 * u, 2);
  bubble(S, 0.06, 450, 0.05, 0.8, 1);                                  // soft gloop
  bubble(S, 0.15, rr(1200, 1400), 0.012, 0.4, 0.2); bubble(S, 0.22, rr(1500, 1700), 0.01, 0.4, 0.12);
} });
def('heartbeat', { sr: 22050, dur: 0.62, L: -23, pv: 0.3, vv: 0.8, thr: 0.25, max: 2, wet: 0, *gen(S) {
  yield* modal(S, 0.004, [[55, 0.06, 1], [85, 0.045, 0.6], [140, 0.03, 0.35], [240, 0.015, 0.12]], pulse(S.sr, 0.015), 1);   // lub
  yield* noise(S, 0.004, 0.15, 0.3, AD(0.15, 0.005, 0.04), LP, 160, 0.7);
  yield* modal(S, 0.3, [[70, 0.04, 1], [110, 0.03, 0.6], [180, 0.02, 0.35], [300, 0.01, 0.1]], pulse(S.sr, 0.01), 0.75);   // dub
  yield* noise(S, 0.3, 0.1, 0.2, AD(0.1, 0.003, 0.025), LP, 200, 0.7);
  yield* sat(S, 2.2);
} });
def('promptShow', { dur: 0.35, L: -29, pv: 0.3, vv: 0.5, thr: 0.08, max: 2, wet: 2, *gen(S) {
  yield* noise(S, 0.002, 0.004, 0.1, AD(0.004, 0.0002, 0.0008), HP, 2500, 0.7);   // soft water-drop plink
  bubble(S, 0.003, 1250, 0.04, 0.5, 1);
  bubble(S, 0.032, 2100, 0.01, 0.3, 0.12);
} });
def('viewSwitch', { dur: 0.38, n: 2, L: -30, pv: 0.8, thr: 0.12, max: 1, wet: 1, *gen(S) {
  yield* noise(S, 0, 0.38, 0.8, HUMP(0.45, 1.6, 2), BP, u => 600 * Math.pow(3, u), 0.9);   // soft air whoosh
  yield* noise(S, 0, 0.38, 0.3, HUMP(0.45, 1.6, 2), LP, 700, 0.7);
} });
def('mouseLost', { dur: 0.7, n: 2, L: -27, pv: 0.8, thr: 0.5, max: 1, wet: 1, *gen(S) {
  const fc = rr(4000, 5000);                                           // two sniffs and a little huff
  yield* noise(S, 0.003, 0.035, 0.7, HUMP(0.3, 1.2, 1.5), BP, fc, 1.5);
  yield* noise(S, 0.085, 0.035, 0.6, HUMP(0.3, 1.2, 1.5), BP, fc * 1.05, 1.5);
  yield* noise(S, 0.22, 0.42, 0.8, AD(0.42, 0.015, 0.09), BP, u => 2200 * Math.pow(0.65, u), 0.8);
  yield* noise(S, 0.22, 0.42, 0.35, AD(0.42, 0.015, 0.09), LP, 900, 0.7);
} });

const PUBLIC_NAMES = RECIPES.map(r => r.name).filter(n => n[0] !== '_');

// =====================================================================================================
// post-processing and level measurement
// =====================================================================================================
const PEAK = 0.79;      // -2 dBFS
const LOUD = 3;         // global offset (dB) on every loudness target
// DC removal, silent-tail trim (-54 dB), 1.5 ms fade-in, short fade-out. Loops: fold the tail back, remove the mean, no fades
function finish(S, rec) {
  let d = S.d; const sr = S.sr;
  if (rec.loop) {
    const L = S.L;
    for (let i = L; i < d.length; i++) d[i - L] += d[i];
    d = d.subarray(0, L);
    let m = 0; for (let i = 0; i < L; i++) m += d[i]; m /= L; for (let i = 0; i < L; i++) d[i] -= m;
    return d;
  }
  const R = Math.exp(-TAU * 15 / sr); let x1 = 0, y1 = 0, p = 0;
  for (let i = 0; i < d.length; i++) { const x = d[i], y = x - x1 + R * y1; x1 = x; y1 = y; d[i] = y; const a = Math.abs(y); if (a > p) p = a; }
  let end = d.length; const th = p * 0.002;
  while (end > 1 && Math.abs(d[end - 1]) < th) end--;
  end = Math.min(d.length, end + Math.round(0.01 * sr));
  if (end < d.length) d = d.subarray(0, end);
  const fi = Math.min(d.length, Math.max(2, Math.round(0.0015 * sr)));
  for (let i = 0; i < fi; i++) { const s = Math.sin(i / fi * Math.PI / 2); d[i] *= s * s; }
  const fo = Math.min(Math.round(d.length * 0.2), Math.round(0.05 * sr));
  for (let i = 0; i < fo; i++) { const s = Math.sin(i / fo * Math.PI / 2); d[d.length - 1 - i] *= s * s; }
  return d;
}
function normPeak(d) {
  let p = 0; for (let i = 0; i < d.length; i++) { const a = Math.abs(d[i]); if (a > p) p = a; }
  if (p > 0) { const g = PEAK / p; for (let i = 0; i < d.length; i++) d[i] *= g; }
}
// crude K-weighting (2x high-pass 100 Hz, +4 dB shelf above 2 kHz); one-shots: max 100 ms RMS, loops: mean RMS. dBFS
function kLoud(d, sr, loop) {
  const a = Math.exp(-TAU * 100 / sr), b = 1 - Math.exp(-TAU * 2000 / sr), win = Math.round(0.1 * sr), q = scratch(d.length);
  let x1 = 0, y1 = 0, x2 = 0, y2 = 0, l = 0, tot = 0;
  for (let i = 0; i < d.length; i++) {
    const x = d[i], h1 = a * (y1 + x - x1); x1 = x; y1 = h1; const h2 = a * (y2 + h1 - x2); x2 = h1; y2 = h2;
    l += b * (h2 - l); const w = h2 + 0.6 * (h2 - l); q[i] = w * w; tot += q[i];
  }
  if (loop) return 10 * Math.log10(tot / d.length + 1e-12);
  let s = 0, mx = 0;
  for (let i = 0; i < d.length; i++) { s += q[i]; if (i >= win) s -= q[i - win]; if (s > mx) mx = s; }
  return 10 * Math.log10(mx / win + 1e-12);
}

// small-kitchen impulse response (stereo, ~0.4 s RT60, early reflections off tile and cabinets, darkening tail), unit energy
function makeIR(ctx) {
  const sr = ctx.sampleRate, len = Math.round(sr * 0.55), ir = ctx.createBuffer(2, len, sr), rt = 0.42, pre = Math.round(0.004 * sr);
  let e = 0;
  for (let c = 0; c < 2; c++) {
    const d = ir.getChannelData(c);
    for (let k = 0; k < 12; k++) { const t = 0.003 + Math.random() * 0.03, i = Math.round(t * sr); d[i] += (Math.random() * 2 - 1) * 0.9 * Math.exp(-t / 0.02); }
    let lp = 0;
    for (let i = pre; i < len; i++) {
      const t = (i - pre) / sr, env = Math.exp(-6.9 * t / rt) * Math.min(1, t / 0.012), a = 0.2 + 0.65 * Math.exp(-t / 0.07);
      lp += a * ((Math.random() * 2 - 1) - lp); d[i] += lp * env * 0.6;
    }
    const fo = Math.round(0.03 * sr); for (let i = 0; i < fo; i++) d[len - 1 - i] *= i / fo;
    for (let i = 0; i < len; i++) e += d[i] * d[i];
  }
  const g = 1 / Math.sqrt(e / 2 || 1);
  for (let c = 0; c < 2; c++) { const d = ir.getChannelData(c); for (let i = 0; i < len; i++) d[i] *= g; }
  return ir;
}

// =====================================================================================================
// engine
// =====================================================================================================
const MAXV = 16;                                       // one-shot voice cap
const REF = 0.3, ROLL = (REF / 0.15 - REF) / (2.5 - REF);   // inverse distance: 1 inside 0.3 m, 0.15 at 2.5 m
const SEND = [0, 0.1, 0.18, 0.28];                     // reverb send levels (unit-energy IR)

function makeSfx() {
  const W = typeof window !== 'undefined' ? window : null;
  const AC = W && (W.AudioContext || W.webkitAudioContext);
  const perf = () => (W && W.performance ? W.performance.now() : Date.now());
  let canAB = false;
  try { canAB = typeof AudioBuffer !== 'undefined' && !!new AudioBuffer({ length: 1, sampleRate: 22050, numberOfChannels: 1 }).copyToChannel; } catch (e) { canAB = false; }

  const SND = Object.create(null);                     // name -> { v: [AudioBuffer | Float32Array], kg: [gain], sr, rec, last }
  const REC = Object.create(null); for (const r of RECIPES) REC[r.name] = r;
  const stats = { synthMs: 0, cpuMs: 0, maxSliceMs: 0, maxStepMs: 0, maxStepAt: '', steps: 0, over2: 0, over4: 0, slow: [], bytes: 0, buffers: 0, done: false, loud: {}, cpu: {} };
  let ctx = null, master = null, fxBus = null, bedBus = null, everRan = false, masterVol = 1;
  const sends = [];
  const voices = [], loopVoices = [], pending = [], cbs = [], lastAt = Object.create(null);
  const LIS = { x: 0, y: 0, z: 0, fx: 0, fz: -1 };
  const num = (v, d) => (typeof v === 'number' && isFinite(v) ? v : d);
  const R2 = () => Math.random() * 2 - 1;

  // ---------------- synthesis, time-sliced ----------------
  let readyRes; const ready = new Promise(r => { readyRes = r; });
  let ji = 0, vi = 0, gen = null, cur = null, sn = 0;
  const t0 = perf();
  const mc = typeof MessageChannel !== 'undefined' ? new MessageChannel() : null;
  const post = mc ? () => mc.port2.postMessage(0) : () => setTimeout(pump, 0);
  if (mc) mc.port1.onmessage = pump;
  // one variant of one recipe, as a resumable job: synthesise, post-process, measure, store
  function* job(rec, v) {
    seed(rec.name + ':' + v);
    const Sx = mk(rec.sr, rec.dur, rec.loop);
    yield* rec.gen(Sx, v);
    yield;
    const d = finish(Sx, rec);
    yield;
    normPeak(d);
    yield;
    const L = kLoud(d, Sx.sr, rec.loop);
    yield;
    const kg = Math.min(Math.pow(10, (rec.L + LOUD - L) / 20), 1.0 / PEAK);   // never push a single voice past full scale
    let b = d;
    if (canAB) { try { b = new AudioBuffer({ length: d.length, sampleRate: Sx.sr, numberOfChannels: 1 }); b.copyToChannel(d, 0); } catch (e) { b = d; } }
    const e = SND[rec.name] || (SND[rec.name] = { v: [], kg: [], sr: Sx.sr, rec, last: -1 });
    e.v[v] = b; e.kg[v] = kg;
    stats.bytes += d.length * 4; stats.buffers++;
    (stats.loud[rec.name] || (stats.loud[rec.name] = [])).push(+L.toFixed(1));
  }
  function pump() {
    const ts = perf();
    try {
      while (perf() - ts < 3) {
        if (!gen) {
          if (ji >= RECIPES.length) { finishAll(ts); return; }
          cur = RECIPES[ji]; gen = job(cur, vi); sn = 0;
        }
        let done; const tg = perf();
        try { done = gen.next().done; } catch (e) { try { console.warn('sfx recipe failed:', cur.name, e); } catch (_) { /* ignore */ } done = true; }
        const tq = perf() - tg; stats.cpu[cur.name] = (stats.cpu[cur.name] || 0) + tq; if (tq > stats.maxStepMs) { stats.maxStepMs = tq; stats.maxStepAt = cur.name; }
        stats.steps++; sn++; if (tq > 2) { stats.over2++; if (stats.slow.length < 40) stats.slow.push(cur.name + ':' + vi + '#' + sn + '=' + tq.toFixed(1)); } if (tq > 4) stats.over4++;
        if (done) {
          gen = null;
          if (++vi >= cur.n) { vi = 0; ji++; }
          if (pending.length) startPending();
        }
      }
    } catch (e) { /* keep going */ }
    const dt = perf() - ts; stats.cpuMs += dt; if (dt > stats.maxSliceMs) stats.maxSliceMs = dt;
    post();
  }
  function finishAll(ts) {
    const dt = perf() - ts; stats.cpuMs += dt; if (dt > stats.maxSliceMs) stats.maxSliceMs = dt;
    stats.synthMs = perf() - t0; stats.done = true;
    SCR = new Float32Array(0); SCR2 = new Float32Array(0);           // release the synthesis scratch (~1 MB); scratch() regrows if needed
    if (mc) { try { mc.port1.onmessage = null; mc.port1.close(); mc.port2.close(); } catch (e) { /* ignore */ } }
    startPending();
    readyRes();
  }
  post();

  // ---------------- context, unlock ----------------
  function initCtx() {
    if (ctx || !AC) return;
    try { ctx = new AC({ latencyHint: 'interactive' }); } catch (e) { try { ctx = new AC(); } catch (e2) { ctx = null; return; } }
    master = ctx.createGain(); master.gain.value = masterVol;
    const comp = ctx.createDynamicsCompressor();                       // safety limiter only
    comp.threshold.value = -4; comp.knee.value = 4; comp.ratio.value = 10; comp.attack.value = 0.003; comp.release.value = 0.2;
    fxBus = ctx.createGain(); bedBus = ctx.createGain();
    fxBus.connect(master); bedBus.connect(master); master.connect(comp); comp.connect(ctx.destination);
    for (let i = 0; i < SEND.length; i++) { const g = ctx.createGain(); g.gain.value = SEND[i]; sends.push(g); }
    if (ctx.addEventListener) ctx.addEventListener('statechange', onState); else ctx.onstatechange = onState;
    setTimeout(() => {                                                // the reverb is built just after the gesture
      try { const conv = ctx.createConvolver(); conv.normalize = false; conv.buffer = makeIR(ctx); for (let i = 1; i < sends.length; i++) sends[i].connect(conv); conv.connect(master); } catch (e) { /* dry only */ }
    }, 0);
  }
  function gesture() {
    if (ctx && ctx.state === 'running') return;
    try {
      initCtx(); if (!ctx) return;
      const b = ctx.createBuffer(1, 1, 22050), s = ctx.createBufferSource();   // iOS: a silent 1-sample buffer inside the gesture
      s.buffer = b; s.connect(ctx.destination); s.start(0);
      if (ctx.state !== 'running') { const p = ctx.resume(); if (p && p.then) p.then(onState, () => {}); }
      onState();
    } catch (e) { /* ignore */ }
  }
  function onState() {
    if (!ctx || ctx.state !== 'running' || everRan) return;
    everRan = true;
    startPending();
    if (AMB.on) ambStart();
    const l = cbs.splice(0); for (const cb of l) { try { cb(); } catch (e) { /* ignore */ } }
  }
  if (W && W.addEventListener) {
    for (const ev of ['pointerdown', 'keydown', 'touchend', 'pointerup', 'mousedown']) W.addEventListener(ev, gesture, { capture: true, passive: true });
    try { document.addEventListener('visibilitychange', () => { if (!document.hidden && ctx && everRan && ctx.state !== 'running') { const p = ctx.resume(); if (p && p.catch) p.catch(() => {}); } }); } catch (e) { /* ignore */ }
  }
  const running = () => !!ctx && ctx.state === 'running';

  // ---------------- voices ----------------
  function getBuf(e, i) {
    let b = e.v[i];
    if (b && !(typeof AudioBuffer !== 'undefined' && b instanceof AudioBuffer) && ctx) {   // old Safari: convert lazily
      const ab = ctx.createBuffer(1, b.length, e.sr); ab.getChannelData(0).set(b); e.v[i] = b = ab;
    }
    return b;
  }
  function pick(e) {
    const n = e.v.length; if (n <= 1) return 0;
    let i = (Math.random() * n) | 0; if (i === e.last) i = (i + 1 + ((Math.random() * (n - 1)) | 0)) % n;
    e.last = i; return i;
  }
  function spatial(v) {
    let g = 1, p = v.pan;
    const a = v.at;
    if (a) {
      const dx = a.x - LIS.x, dy = a.y - LIS.y, dz = a.z - LIS.z, d = Math.sqrt(dx * dx + dy * dy + dz * dz);
      g = d <= REF ? 1 : REF / (REF + ROLL * (d - REF));
      const h = Math.sqrt(dx * dx + dz * dz);
      if (h > 1e-5) {
        p += ((-dx * LIS.fz + dz * LIS.fx) / h) * 0.8 * Math.min(1, h / 0.08);   // right = (-fz, fx)
        const fw = (dx * LIS.fx + dz * LIS.fz) / h; if (fw < 0) g *= 1 + 0.15 * fw;   // a little quieter behind
      }
    }
    v.dg = g; v.dp = p < -1 ? -1 : p > 1 ? 1 : p;
  }
  function applyLevel(v, ramp) {
    const t = ctx.currentTime, lv = v.base * v.user * v.dg;
    if (ramp) v.g.gain.setTargetAtTime(lv, t, ramp); else v.g.gain.value = lv;
    if (v.pn) { if (ramp) v.pn.pan.setTargetAtTime(v.dp, t, ramp); else v.pn.pan.value = v.dp; }
  }
  function mkVoice(name, e, i, o) {
    const buf = getBuf(e, i); if (!buf) return null;
    const src = ctx.createBufferSource(), f = ctx.createGain(), g = ctx.createGain();
    src.buffer = buf; src.loop = !!o.loop; src.playbackRate.value = o.rate;
    const v = { name, src, f, g, pn: null, base: o.base, user: o.vol, pan: o.pan, at: null, dg: 1, dp: 0, loop: !!o.loop, when: o.when, dead: false, h: null, list: o.list, vr: o.vr };
    if (o.at) v.at = { x: num(+o.at.x, 0), y: num(+o.at.y, 0), z: num(+o.at.z, 0) };
    src.connect(f); f.connect(g);
    let out = g;
    if ((v.at || v.pan || v.loop) && ctx.createStereoPanner) { v.pn = ctx.createStereoPanner(); g.connect(v.pn); out = v.pn; }
    out.connect(o.bus);
    if (o.wet && sends[o.wet]) out.connect(sends[o.wet]);
    spatial(v); applyLevel(v, 0);
    if (o.fade > 0) { f.gain.setValueAtTime(0, o.when); f.gain.linearRampToValueAtTime(1, o.when + o.fade); }
    src.onended = () => { v.dead = true; const k = v.list.indexOf(v); if (k >= 0) v.list.splice(k, 1); try { (v.pn || g).disconnect(); } catch (err) { /* ignore */ } };
    src.start(o.when);
    v.list.push(v);
    return v;
  }
  function stopVoice(v, fade) {
    if (!v || v.dead) return;
    try {
      const t = Math.max(ctx.currentTime, 0), fd = Math.max(0.005, num(fade, 0.15));
      v.f.gain.cancelScheduledValues(t); v.f.gain.setValueAtTime(v.f.gain.value, t); v.f.gain.linearRampToValueAtTime(0, t + fd);
      v.src.stop(Math.max(t + fd + 0.02, v.when + 0.001));
      v.dead = true; const k = v.list.indexOf(v); if (k >= 0) v.list.splice(k, 1);
    } catch (e) { /* ignore */ }
  }
  function handleFor(v) {
    return {
      stop(fade) { try { stopVoice(v, fade); } catch (e) { /* ignore */ } },
      setVol(x, ramp) { try { if (v.dead) return; v.user = Math.max(0, num(x, 1)); applyLevel(v, Math.max(0.005, num(ramp, 0.1)) / 3); } catch (e) { /* ignore */ } },
      setRate(r) { try { if (v.dead) return; v.src.playbackRate.setTargetAtTime(Math.min(4, Math.max(0.25, num(r, 1))) * v.vr, ctx.currentTime, 0.04); } catch (e) { /* ignore */ } },
      setPos(p) { try { if (v.dead || !p) return; if (!v.at) v.at = { x: 0, y: 0, z: 0 }; v.at.x = num(+p.x, 0); v.at.y = num(+p.y, 0); v.at.z = num(+p.z, 0); spatial(v); applyLevel(v, 0.03); } catch (e) { /* ignore */ } },
    };
  }

  function play(name, o) {
    try {
      const e = SND[name]; if (!e || !running()) return null;
      o = o || {};
      const rec = e.rec, t = ctx.currentTime, when = t + Math.max(0, num(o.delay, 0));
      const lp = lastAt[name]; if (lp !== undefined && Math.abs(when - lp) < rec.thr) return null;   // per-name throttle
      lastAt[name] = when;
      let cnt = 0, oldest = null;
      for (const v of voices) if (v.name === name) { cnt++; if (!oldest) oldest = v; }
      if (cnt >= rec.max && oldest) stopVoice(oldest, 0.03);
      if (voices.length >= MAXV) stopVoice(voices[0], 0.03);
      const i = pick(e), vr = Math.pow(2, R2() * rec.pv / 12);
      const v = mkVoice(name, e, i, {
        base: e.kg[i] * Math.pow(10, R2() * rec.vv / 20), vol: Math.max(0, num(o.vol, 1)), rate: Math.min(4, Math.max(0.25, num(o.rate, 1))) * vr, vr,
        pan: Math.max(-1, Math.min(1, num(o.pan, 0))), at: o.at || null, when, loop: false, bus: fxBus, wet: rec.wet, fade: 0, list: voices,
      });
      if (!v) return null;
      v.h = handleFor(v);
      return v.h;
    } catch (err) { return null; }
  }

  // loops: a handle is always returned; it starts as soon as audio is unlocked and the buffer exists (unless stopped first)
  function loop(name, o) {
    const P = { name, o: o || {}, v: null, stopped: false, user: 1, rate: null, at: null };
    try {
      P.user = Math.max(0, num(P.o.vol, 1));
      if (P.o.at) P.at = { x: num(+P.o.at.x, 0), y: num(+P.o.at.y, 0), z: num(+P.o.at.z, 0) };
    } catch (e) { /* ignore */ }
    const h = {
      stop(fade) { try { P.stopped = true; const k = pending.indexOf(P); if (k >= 0) pending.splice(k, 1); if (P.v) P.v.h.stop(fade); } catch (e) { /* ignore */ } },
      setVol(x, ramp) { try { P.user = Math.max(0, num(x, 1)); if (P.v) P.v.h.setVol(x, ramp); } catch (e) { /* ignore */ } },
      setRate(r) { try { P.rate = num(r, 1); if (P.v) P.v.h.setRate(r); } catch (e) { /* ignore */ } },
      setPos(p) { try { if (!p) return; P.at = { x: num(+p.x, 0), y: num(+p.y, 0), z: num(+p.z, 0) }; if (P.v) P.v.h.setPos(p); } catch (e) { /* ignore */ } },
    };
    try { if (REC[name]) { pending.push(P); startPending(); } } catch (e) { /* ignore */ }
    return h;
  }
  function startPending() {
    if (!running() || !pending.length) return;
    for (let k = pending.length - 1; k >= 0; k--) {
      const P = pending[k], e = SND[P.name];
      if (P.stopped) { pending.splice(k, 1); continue; }
      if (!e || !e.v.length) continue;
      pending.splice(k, 1);
      try {
        const rec = e.rec, vr = Math.pow(2, R2() * rec.pv / 12), rate = Math.min(4, Math.max(0.25, num(P.rate !== null ? P.rate : P.o.rate, 1))), i = pick(e);
        const v = mkVoice(P.name, e, i, {
          base: e.kg[i], vol: P.user, rate: rate * vr, vr, pan: 0, at: P.at, when: ctx.currentTime + 0.01, loop: true, bus: bedBus,
          wet: rec.wet, fade: Math.max(0.01, num(P.o.fade, 0.15)), list: loopVoices,
        });
        if (v) {
          v.h = handleFor(v); P.v = v;
          if (rec.loop) { try { v.src.loopStart = 0; v.src.loopEnd = v.src.buffer.duration; } catch (e2) { /* ignore */ } }
        }
      } catch (err) { /* ignore */ }
    }
  }

  function listener(pos, fwd) {
    try {
      if (pos) { LIS.x = num(+pos.x, LIS.x); LIS.y = num(+pos.y, LIS.y); LIS.z = num(+pos.z, LIS.z); }
      if (fwd) {
        const fx = num(+fwd.x, 0), fz = num(fwd.z !== undefined ? +fwd.z : +fwd.y, 0), l = Math.sqrt(fx * fx + fz * fz);
        if (l > 1e-6) { LIS.fx = fx / l; LIS.fz = fz / l; }
      }
      if (!running()) return;
      for (let k = 0; k < 2; k++) {
        const list = k ? loopVoices : voices;
        for (let j = 0; j < list.length; j++) {
          const v = list[j]; if (!v.at || v.dead) continue;
          const g0 = v.dg, p0 = v.dp; spatial(v);
          if (Math.abs(v.dg - g0) > 0.004 || Math.abs(v.dp - p0) > 0.004) applyLevel(v, 0.04);
        }
      }
    } catch (e) { /* ignore */ }
  }

  // ---------------- ambience: room tone + birds outside + wall clock + leaves, self-scheduled ----------------
  const AMB = { on: false, room: null, timer: 0, nb: 0, nl: 0, nt: 0, tock: 0, lastBird: -1, lastLeaf: -1, sched: [] };
  function ambVoice(name, i, when, vol, pan, rateVar) {
    const e = SND[name]; if (!e || !e.v[i]) return;
    const vr = Math.pow(2, R2() * rateVar / 12);
    const v = mkVoice(name, e, i, { base: e.kg[i], vol, rate: vr, vr, pan, at: null, when, loop: false, bus: bedBus, wet: e.rec.wet, fade: 0, list: AMB.sched });
    return v;
  }
  function ambTick() {
    try {
      if (!AMB.on || !running()) return;
      const t = ctx.currentTime;
      if (!AMB.nt || AMB.nt < t) AMB.nt = Math.ceil(t + 0.05);
      while (AMB.nt < t + 1.2) { ambVoice('tick', AMB.tock, AMB.nt, 0.2, 0.35, 0.05); AMB.tock ^= 1; AMB.nt += 1; }
      if (!AMB.nb) AMB.nb = t + 2 + Math.random() * 4;
      if (t >= AMB.nb) {
        const e = SND._bird;
        if (e) { let i = (Math.random() * e.v.length) | 0; if (i === AMB.lastBird) i = (i + 1) % e.v.length; AMB.lastBird = i; ambVoice('_bird', i, t + 0.05, 0.55 + Math.random() * 0.45, R2() * 0.4, 0.5); }
        AMB.nb = t + (Math.random() < 0.25 ? 1.5 + Math.random() * 2 : 6 + Math.random() * 10);
      }
      if (!AMB.nl) AMB.nl = t + 10 + Math.random() * 15;
      if (t >= AMB.nl) {
        const e = SND._leaves;
        if (e) { const i = (AMB.lastLeaf + 1) % e.v.length; AMB.lastLeaf = i; ambVoice('_leaves', i, t + 0.05, 0.6 + Math.random() * 0.4, R2() * 0.3, 0.6); }
        AMB.nl = t + 18 + Math.random() * 27;
      }
    } catch (e) { /* ignore */ }
  }
  function ambStart() {
    if (!AMB.room) AMB.room = loop('_room', { vol: 1, fade: 2.5 });
    if (!AMB.timer) AMB.timer = setInterval(ambTick, 250);
    AMB.nt = 0; AMB.nb = 0; AMB.nl = 0;
    ambTick();
  }
  function ambience(on) {
    try {
      on = !!on; if (on === AMB.on) return; AMB.on = on;
      if (on) { if (running()) ambStart(); }
      else {
        if (AMB.room) { AMB.room.stop(1.2); AMB.room = null; }
        if (AMB.timer) { clearInterval(AMB.timer); AMB.timer = 0; }
        if (ctx) { const t = ctx.currentTime; for (const v of AMB.sched.slice()) if (v.when > t) stopVoice(v, 0.01); }
      }
    } catch (e) { /* ignore */ }
  }

  function setMaster(v) {
    try { masterVol = Math.max(0, Math.min(2, num(v, 1))); if (master) master.gain.setTargetAtTime(masterVol, ctx.currentTime, 0.03); } catch (e) { /* ignore */ }
  }
  // duck: lower the beds (ambience and loops) by `amount` (0..1) for `sec` seconds, then recover; one-shots are untouched
  function duck(amount, sec) {
    try {
      if (!bedBus || !running()) return;
      const a = 1 - Math.max(0, Math.min(1, num(amount, 0.5))), s = Math.max(0, num(sec, 0.5)), g = bedBus.gain, t = ctx.currentTime;
      g.cancelScheduledValues(t); g.setValueAtTime(g.value, t); g.linearRampToValueAtTime(a, t + 0.06); g.setValueAtTime(a, t + 0.06 + s); g.linearRampToValueAtTime(1, t + 0.06 + s + 0.5);
    } catch (e) { /* ignore */ }
  }

  return {
    ready,
    get unlocked() { return running(); },
    onUnlock(cb) { try { if (typeof cb !== 'function') return; if (running() && everRan) cb(); else cbs.push(cb); } catch (e) { /* ignore */ } },
    play, loop, listener, ambience, setMaster, duck,
    names: PUBLIC_NAMES.slice(),
    stats,                 // synthMs (wall), cpuMs, maxSliceMs, bytes, buffers, done, loud{name: [dB per variant]}
    _snd: SND,             // debug: raw buffers
  };
}
