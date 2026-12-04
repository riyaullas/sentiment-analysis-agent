// Sentinel Core: a faceted intelligence object rendered with raw WebGL (no library).
// Mounted by app/lab/core3d.py through st.components.v2. Decorative: every number it encodes is also shown as text.
//
// data = { shares: [pos, neu, neg, hu] (fractions of the REAL distribution), colors: {...}, state: "idle"|"analysing",
//          height: px, label: "accessible description" }

const VS = `
attribute vec3 aPos; attribute vec3 aNormal; attribute vec3 aColor; attribute float aSeed;
uniform mat4 uProj; uniform mat4 uView; uniform mat4 uModel;
uniform vec3 uLight; uniform float uUnlit; uniform float uTime; uniform float uPulse; uniform vec3 uSignal;
varying vec3 vColor;
void main() {
  vec4 world = uModel * vec4(aPos, 1.0);
  vec3 n = normalize(mat3(uModel) * aNormal);
  float diff = max(dot(n, normalize(uLight)), 0.0);
  float light = mix(0.58 + 0.42 * diff, 1.0, uUnlit);
  float flick = step(0.82, fract(sin(aSeed * 91.7 + floor(uTime * 9.0)) * 43758.5)) * uPulse;
  vColor = mix(aColor * light, uSignal, flick * (1.0 - uUnlit));
  gl_Position = uProj * uView * world;
}`;
const FS = `
precision mediump float; varying vec3 vColor; uniform float uAlpha;
void main() { gl_FragColor = vec4(vColor, uAlpha); }`;

function hex(c) {
  const v = parseInt(c.replace("#", ""), 16);
  return [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255];
}

// ---------------------------------------------------------------- minimal matrix math (column-major)
function perspective(fovy, aspect, near, far) {
  const f = 1 / Math.tan(fovy / 2), nf = 1 / (near - far);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0];
}
function mul(a, b) {
  const o = new Array(16).fill(0);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++)
    for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
  return o;
}
function rotX(t) { const c = Math.cos(t), s = Math.sin(t); return [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1]; }
function rotY(t) { const c = Math.cos(t), s = Math.sin(t); return [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1]; }
function scale(k) { return [k, 0, 0, 0, 0, k, 0, 0, 0, 0, k, 0, 0, 0, 0, 1]; }
function translate(x, y, z) { return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]; }

// ---------------------------------------------------------------- geometry
function icosphere() {
  const t = (1 + Math.sqrt(5)) / 2;
  let v = [[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
           [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]].map(p => { const l = Math.hypot(...p); return p.map(x => x / l); });
  let f = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6],
           [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]];
  const mid = (a, b) => { const m = a.map((x, i) => (x + b[i]) / 2); const l = Math.hypot(...m); return m.map(x => x / l); };
  const out = [];
  for (const [a, b, c] of f) {
    const A = v[a], B = v[b], C = v[c], ab = mid(A, B), bc = mid(B, C), ca = mid(C, A);
    out.push([A, ab, ca], [B, bc, ab], [C, ca, bc], [ab, bc, ca]);
  }
  return out;   // 80 faces
}

function buildCore(colors) {
  const pos = [], nrm = [], col = [], seed = [], edges = [];
  const base = hex(colors.facet), sig = hex(colors.signal), dark = hex(colors.facetDark);
  icosphere().forEach((tri, i) => {
    const [a, b, c] = tri;
    const u = b.map((x, k) => x - a[k]), w = c.map((x, k) => x - a[k]);
    let n = [u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]];
    const l = Math.hypot(...n); n = n.map(x => x / l);
    const ctr = [0, 1, 2].map(k => (a[k] + b[k] + c[k]) / 3);
    if (n[0] * ctr[0] + n[1] * ctr[1] + n[2] * ctr[2] < 0) n = n.map(x => -x);
    const color = i % 13 === 0 ? sig : (i % 5 === 0 ? dark : base);
    for (const p of [a, b, c]) { pos.push(...p); nrm.push(...n); col.push(...color); seed.push(i / 80); }
    for (const [p, q] of [[a, b], [b, c], [c, a]]) edges.push(...p.map(x => x * 1.004), ...q.map(x => x * 1.004));
  });
  return { pos, nrm, col, seed, edges };
}

function buildRing(shares, colors) {
  // annulus band split into 4 arcs proportional to the real sentiment shares, with small gaps
  const pos = [], nrm = [], col = [], seed = [];
  const r1 = 1.5, r2 = 1.72, h = 0.05, gap = 0.05, step = Math.PI / 90;
  const keys = ["positive", "neutral", "negative", "highly_unsatisfied"];
  const usable = Math.PI * 2 - gap * 4;
  let a0 = 0;
  keys.forEach((k, i) => {
    const span = Math.max(0, shares[i]) * usable, color = hex(colors[k]);
    for (let a = a0; a < a0 + span - 1e-6; a += step) {
      const b = Math.min(a + step, a0 + span), ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
      const quad = (p1, p2, p3, p4, n) => {
        for (const p of [p1, p2, p3, p1, p3, p4]) { pos.push(...p); nrm.push(...n); col.push(...color); seed.push(i / 4); }
      };
      quad([r1 * ca, h, r1 * sa], [r2 * ca, h, r2 * sa], [r2 * cb, h, r2 * sb], [r1 * cb, h, r1 * sb], [0, 1, 0]);
      quad([r2 * ca, -h, r2 * sa], [r2 * cb, -h, r2 * sb], [r2 * cb, h, r2 * sb], [r2 * ca, h, r2 * sa], [ca, 0, sa]);
    }
    a0 += span + gap;
  });
  // outer technical ticks (lines)
  const ticks = [];
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * Math.PI * 2, len = i % 6 === 0 ? 0.16 : 0.07;
    ticks.push(1.86 * Math.cos(a), 0, 1.86 * Math.sin(a), (1.86 + len) * Math.cos(a), 0, (1.86 + len) * Math.sin(a));
  }
  return { pos, nrm, col, seed, ticks };
}

// ---------------------------------------------------------------- fallback
function svgFallback(root, colors, label) {
  root.innerHTML = `<svg viewBox="0 0 200 200" role="img" aria-label="${label}" style="width:100%;height:100%">
    <polygon points="100,30 160,65 160,135 100,170 40,135 40,65" fill="${colors.facet}" stroke="${colors.edge}" stroke-width="1.5"/>
    <polygon points="100,30 160,65 100,100 40,65" fill="${colors.facetDark}" opacity=".35"/>
    <line x1="100" y1="100" x2="100" y2="170" stroke="${colors.edge}"/>
    <ellipse cx="100" cy="100" rx="88" ry="22" fill="none" stroke="${colors.signal}" stroke-width="5" stroke-dasharray="60 8"/>
  </svg>`;
}

// ---------------------------------------------------------------- mount
export default function (component) {
  const { data, parentElement } = component;
  const st = parentElement.__saCore;
  if (st) { st.update(data); return; }   // re-render: keep the GL context, only update inputs

  const height = data.height || 360;
  const wrap = document.createElement("div");
  wrap.style.cssText = `position:relative;width:100%;height:${height}px;`;
  wrap.setAttribute("role", "img");
  wrap.setAttribute("aria-label", data.label || "Sentinel Core");
  parentElement.appendChild(wrap);
  const canvas = document.createElement("canvas");
  canvas.style.cssText = "width:100%;height:100%;display:block;touch-action:pan-y;";
  canvas.setAttribute("aria-hidden", "true");
  wrap.appendChild(canvas);

  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const gl = canvas.getContext("webgl", { antialias: true, premultipliedAlpha: true, alpha: true });
  if (!gl) { svgFallback(wrap, data.colors, data.label || "Sentinel Core"); parentElement.__saCore = { update() {} }; return; }

  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FS));
  gl.linkProgram(prog); gl.useProgram(prog);
  const A = n => gl.getAttribLocation(prog, n), U = n => gl.getUniformLocation(prog, n);
  const loc = { pos: A("aPos"), nrm: A("aNormal"), col: A("aColor"), seed: A("aSeed") };

  function mesh(pos, nrm, col, seed) {
    const mk = arr => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(arr), gl.STATIC_DRAW); return b; };
    return { pos: mk(pos), nrm: mk(nrm), col: mk(col), seed: mk(seed), n: pos.length / 3 };
  }
  function lines(arr, color) {
    const n = arr.length / 3;
    return mesh(arr, new Array(arr.length).fill(0), Array.from({ length: n }, () => color).flat(), new Array(n).fill(0));
  }
  function bind(m) {
    for (const [k, size] of [["pos", 3], ["nrm", 3], ["col", 3], ["seed", 1]]) {
      gl.bindBuffer(gl.ARRAY_BUFFER, m[k]); gl.enableVertexAttribArray(loc[k]); gl.vertexAttribPointer(loc[k], size, gl.FLOAT, false, 0, 0);
    }
  }

  let core, coreEdges, ring, ringTicks, colors = data.colors, shares = data.shares, mode = data.state || "idle";
  function rebuild() {
    const c = buildCore(colors), r = buildRing(shares, colors);
    core = mesh(c.pos, c.nrm, c.col, c.seed);
    coreEdges = lines(c.edges, hex(colors.edge));
    ring = mesh(r.pos, r.nrm, r.col, r.seed);
    ringTicks = lines(r.ticks, hex(colors.edge));
  }
  rebuild();

  gl.enable(gl.DEPTH_TEST); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  const ptr = { x: 0, y: 0, tx: 0, ty: 0 };
  const onMove = e => {
    const r = canvas.getBoundingClientRect();
    ptr.tx = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / (r.width / 2)));
    ptr.ty = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / (r.height / 2)));
  };
  if (!reduce) window.addEventListener("pointermove", onMove, { passive: true });

  let visible = true;
  const io = new IntersectionObserver(es => { visible = es[0].isIntersecting; if (visible) kick(); });
  io.observe(canvas);

  function size() {
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h);
  }

  const stats = (window.__saCoreStats = window.__saCoreStats || { frames: 0, ms: 0 });
  let pulse = mode === "analysing" ? 1 : 0, spin = 0, last = performance.now(), raf = 0, running = false;

  function draw(now) {
    const t0 = performance.now(), dt = Math.min(0.05, (now - last) / 1000); last = now;
    size();
    const target = mode === "analysing" ? 1 : 0;
    pulse += (target - pulse) * Math.min(1, dt * 3);
    spin += dt * (0.25 + 2.2 * pulse);
    ptr.x += (ptr.tx - ptr.x) * Math.min(1, dt * 4); ptr.y += (ptr.ty - ptr.y) * Math.min(1, dt * 4);
    const t = now / 1000, breathe = reduce ? 1 : 1 + 0.025 * Math.sin(t * Math.PI / 3);
    const tiltX = 0.38 + ptr.y * 0.32, tiltY = ptr.x * 0.32;

    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniformMatrix4fv(U("uProj"), false, perspective(0.62, canvas.width / canvas.height, 0.1, 50));
    gl.uniformMatrix4fv(U("uView"), false, translate(0, 0, -7.2));
    gl.uniform3fv(U("uLight"), [0.4, 0.9, 0.6]);
    gl.uniform1f(U("uTime"), t); gl.uniform1f(U("uPulse"), pulse); gl.uniform3fv(U("uSignal"), hex(colors.signal));
    gl.uniform1f(U("uAlpha"), 1);

    const coreM = mul(mul(rotX(tiltX), rotY(tiltY + spin * 0.6)), scale(breathe));
    const ringM = mul(mul(rotX(tiltX + 0.22), rotY(tiltY - spin)), scale(1));
    for (const [m, model, unlit, mode_] of [[core, coreM, 0, gl.TRIANGLES], [coreEdges, coreM, 1, gl.LINES],
                                            [ring, ringM, 0, gl.TRIANGLES], [ringTicks, ringM, 1, gl.LINES]]) {
      gl.uniformMatrix4fv(U("uModel"), false, model); gl.uniform1f(U("uUnlit"), unlit);
      bind(m); gl.drawArrays(mode_, 0, m.n);
    }
    stats.frames++; stats.ms += performance.now() - t0;
  }

  function loop(now) {
    running = false;
    if (!canvas.isConnected) { cleanup(); return; }                 // unmounted by Streamlit
    if (!visible || document.hidden) return;                         // paused; resumed by observers
    draw(now);
    if (!reduce || mode === "analysing") { running = true; raf = requestAnimationFrame(loop); }
  }
  function kick() { if (!running) { running = true; last = performance.now(); raf = requestAnimationFrame(loop); } }
  const onVis = () => { if (!document.hidden) kick(); };
  document.addEventListener("visibilitychange", onVis);
  function cleanup() {
    cancelAnimationFrame(raf); io.disconnect(); window.removeEventListener("pointermove", onMove);
    document.removeEventListener("visibilitychange", onVis);
  }

  parentElement.__saCore = {
    update(d) {
      const changed = JSON.stringify(d.shares) !== JSON.stringify(shares) || JSON.stringify(d.colors) !== JSON.stringify(colors);
      shares = d.shares; colors = d.colors; mode = d.state || "idle";
      if (d.label) wrap.setAttribute("aria-label", d.label);
      if (changed) rebuild();
      kick();
    },
  };
  kick();
}
