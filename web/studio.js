// The page round the Blood core. It draws, listens and asks; it never decides what a command means.
'use strict';
const $ = i => document.getElementById(i), el = (t, p = {}, ...k) => { const e = Object.assign(document.createElement(t), p); e.append(...k); return e };
const SHAPES = ['box','ball','cylinder','cone','pyramid','wedge','roof','ring','pill','dome','gem','star','heart','tube'];

// ── The core ──────────────────────────────────────────────────────────────────────────────
let Core;
function unpack(src) {
  let bytes;
  if (Uint8Array.fromBase64) bytes = Uint8Array.fromBase64(src);
  else {
    const raw = atob(src);
    bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; ++i) bytes[i] = raw.charCodeAt(i);
  }
  return new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
}
function openCore(e) {
  const enc = new TextEncoder, dec = new TextDecoder;
  e.__wasm_call_ctors?.();
  const h = e.skit_new();
  const alloc = n => e.blood_alloc(n || 1, 16) >>> 0;
  const send = (list, f) => {
    const ps = list.map(s => { const b = enc.encode(s), p = alloc(b.length); new Uint8Array(e.memory.buffer).set(b, p); return [p, b.length] });
    const r = f(...ps.flat());
    ps.forEach(([p, n]) => e.blood_free(p, n || 1));
    return r;
  };
  const read = () => { const n = e.skit_len(h), p = alloc(n); e.skit_read(h, p, n); const s = dec.decode(new Uint8Array(e.memory.buffer, p, n)); e.blood_free(p, n || 1); return s };
  let cap = 0, pi = 0, pcs = 64, pc = alloc(256); const pb = alloc(32), pp = alloc(128), pq = alloc(320), pw = alloc(4096), pm = alloc(288000);
  return {
    run(cmds, group = 0) { const ok = send([JSON.stringify(cmds)], (p, n) => e.skit_run(h, p, n, group)); return { ok: !!ok, msg: read() } },
    tool(name, args) {
      const code = send([name, JSON.stringify(args)], (a, b, c, d) => e.skit_tool(h, a, b, c, d)), text = read();
      if (code === 5) { const n = e.skit_pic_len(h), p = alloc(n); e.skit_pic(h, p, n); const b = e.memory.buffer.slice(p, p + n); e.blood_free(p, n); return { code, text, bytes: b } }
      if (code !== 2) return { code, text };
      const n = e.skit_pic_len(h), p = alloc(n); e.skit_pic(h, p, n);
      const v = new DataView(e.memory.buffer, p, 8), w = v.getUint32(0, true), hh = v.getUint32(4, true);
      const img = new ImageData(new Uint8ClampedArray(e.memory.buffer.slice(p + 8, p + n)), w, hh);
      e.blood_free(p, n); return { code, text, img };
    },
    tools() { e.skit_tools(h); return JSON.parse(read()) },
    state() { e.skit_state(h); return JSON.parse(read()) },
    save() { e.skit_save(h); return read() },
    load(s) { const ok = send([s], (p, n) => e.skit_load(h, p, n)); return { ok: !!ok, msg: read() } },
    mirror: s => send([s], (p, n) => e.skit_mirror(h, p, n)),
    undo: () => !!e.skit_step(h, 1), redo: () => !!e.skit_step(h, 2),
    pose(id, t) { if (!e.skit_pose(h, id, t, pp, 29)) return null; const f = new Float32Array(e.memory.buffer, pp, 29).slice(), g = i => [f[i * 3], f[i * 3 + 1], f[i * 3 + 2]]; return { pos: g(0), turn: g(1), scale: g(2), x: g(3), y: g(4), z: g(5), at: g(6), mid: g(7), ext: g(8), fov: f[27], glow: f[28] } },
    pick: (t, o, d) => e.skit_pick(h, t, ...o, ...d),
    // How many meshes there are, and which round of numbering they belong to.
    meshes() { const n = e.skit_meshes(h) >>> 0; return [n & 65535, n >>> 16] },
    mesh(s) {
      const v = e.skit_mesh_len(h, s, 0) * 3, k = e.skit_mesh_len(h, s, 1), p = alloc(v * 4), n = alloc(v * 4), x = alloc(k * 4); e.skit_mesh(h, s, p, v, n, v, x, k); const b = e.memory.buffer;
      const m = { p: new Float32Array(b, p, v).slice(), n: new Float32Array(b, n, v).slice(), ix: new Uint32Array(b, x, k).slice() };
      e.blood_free(p, v * 4 || 1); e.blood_free(n, v * 4 || 1); e.blood_free(x, k * 4 || 1); return m;
    },
    // Shapes that bend: which mesh and rig each one uses, and its joints' matrices.
    skins() { const n = e.skit_skins(h, pw, 1024, pm, 72000), b = e.memory.buffer, w = new Uint32Array(b, pw, n * 4); return Array.from({ length: n }, (_, i) => ({ mesh: w[i * 4], rig: w[i * 4 + 1], mats: new Float32Array(b, pm + w[i * 4 + 3] * 48, w[i * 4 + 2] * 12) })) },
    rig(k, points) { const a = alloc(points * 4), c = alloc(points * 16); e.skit_rig(h, k, a, points * 4, c, points * 4); const b = e.memory.buffer, o = { who: new Uint8Array(b, a, points * 4).slice(), much: new Float32Array(b, c, points * 4).slice() }; e.blood_free(a, points * 4); e.blood_free(c, points * 16); return o },
    curve(id, ch, a, b, n) { const p = alloc(n * 4), ok = e.skit_curve(h, id, ch, a, b, p, n), o = ok ? Array.from(new Float32Array(e.memory.buffer, p, n)) : null; e.blood_free(p, n * 4); return o },
    light(t) { const n = e.skit_light(h, t, pq, 80), f = new Float32Array(e.memory.buffer, pq, 80); return { n, f: Array.from(f.subarray(0, 24)), at: Array.from({ length: 24 }, (_, i) => f[24 + (i / 3 | 0) * 7 + i % 3]), col: Array.from({ length: 32 }, (_, i) => f[24 + (i >> 2) * 7 + 3 + (i & 3)]) } },
    face(id, t, o, d) { const p = alloc(4096), n = e.skit_face(h, id, t, ...o, ...d, p, 1024), f = Array.from(new Float32Array(e.memory.buffer, p, (n + 2) * 3)); e.blood_free(p, 4096); const g = i => f.slice(i * 3, i * 3 + 3); return n ? { id, mid: g(0), facing: g(1), ring: Array.from({ length: n }, (_, i) => g(i + 2)) } : null },
    frame(t, want) {
      if (want > cap) { if (cap) e.blood_free(pi, cap * 80); cap = Math.max(256, want * 2); pi = alloc(cap * 80) }
      const kinds = e.skit_meshes(h) & 65535; if (kinds > pcs) { e.blood_free(pc, pcs * 4); pcs = kinds * 2; pc = alloc(pcs * 4) }
      const n = e.skit_frame(h, t, pi, cap * 20, pc, kinds, pb, 6), b = e.memory.buffer;
      return { n, data: new Float32Array(b, pi, n * 20), counts: new Uint32Array(b, pc, kinds), box: new Float32Array(b, pb, 6) };
    },
  };
}

// ── Small vector help for the camera and handles ──────────────────────────────────────────
const V = { add: (a, b) => a.map((x, i) => x + b[i]), sub: (a, b) => a.map((x, i) => x - b[i]), mul: (a, s) => a.map(x => x * s), dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], len: a => Math.hypot(...a), unit: a => { const l = Math.hypot(...a) || 1; return a.map(x => x / l) }, cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]] };
const RAD = Math.PI / 180, r3 = x => Math.round(x * 1000) / 1000, clamp = (x, a, b) => Math.min(b, Math.max(a, x));

// ── State ─────────────────────────────────────────────────────────────────────────────────
let S, sel = 0, t = 0, playing = false, mode = 'move', dirty = true, keyPick = null, lookThrough = 0;
const cam = { at: [0, .5, 0], yaw: .5, pitch: .38, dist: 6 };
const byId = id => S.objects.find(o => o.id === id), has = (o, ch) => !!o?.tracks && Object.keys(o.tracks).some(k => k.startsWith(ch));
let toastT; const toast = m => { const x = $('toast'); x.textContent = m; x.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => x.classList.remove('on'), 1200 + m.length * 45) };
// Only a scene saved by an explicit opt-in is eligible for restoration.
const storageKey = 'skit-autosave-v1';
function storeScene() {
  try {
    localStorage.setItem(storageKey, Core.save());
    $('storage-help').textContent = 'Turn off to remove the browser copy.';
  } catch {
    $('autosave').checked = false;
    $('storage-help').textContent = 'Autosave failed. Use Save to keep a file.';
  }
}
$('autosave').onchange = () => {
  if (link) return;
  if ($('autosave').checked) return storeScene();
  try {
    localStorage.removeItem(storageKey);
    $('storage-help').textContent = 'Use Save to download a .skit file.';
  } catch {
    $('storage-help').textContent = 'Autosave is off. Clear site data to remove the stored copy.';
  }
};
// A cleared copy should stay cleared even when another studio tab is open.
addEventListener('storage', e => {
  if (!link && (!e.key || e.key === storageKey) && e.newValue === null) {
    $('autosave').checked = false;
    $('storage-help').textContent = 'Autosave was turned off. Use Save to keep a file.';
  }
});
function changed(state = Core.state()) {
  S = state; S.soft = S.objects.some(o => o.skin); if (sel && !byId(sel)) { sel = 0; keyPick = null } if (face && face.id !== sel) face = null; if (lookThrough && !byId(lookThrough)) lookThrough = 0;
  if (t > S.length) t = S.length; if (face && !drag) refind(); else panels(); dirty = true;
  if (!link && $('autosave').checked) storeScene();
}
function run(cmds, group = 0) { const r = Core.run(cmds, group); if (r.ok) { changed(); post(cmds, group) } else toast(r.msg); return r.ok }
const back = (n = 1) => { if (link) return step('undo', n); while (n-- > 0 && Core.undo()); changed() }, forth = () => { if (link) return step('redo', 1); Core.redo(); changed() };

// ── Live link ─────────────────────────────────────────────────────────────────────────────
// Served by skit-mcp, this page shows the scene an agent is working on. Changes made here are
// drawn at once and sent on; whatever the server says is the truth.
let link = null, queue = [], sending = false;
const send = (u, body) => fetch(u, { method: 'POST', headers: { 'x-skit': '1' }, body });
// A local edit is optimistic. Invalidate any in-flight read and get an
// authoritative snapshot after the queue drains, even on a rejected drag.
function post(cmds, group) {
  if (!link) return;
  link = {};
  if (group && queue.at(-1)?.group === group) queue.pop();
  queue.push({ body: JSON.stringify(cmds), group }); flush();
}
async function flush() {
  if (sending) return;
  sending = true;
  try {
    while (queue.length) {
      const q = queue.shift(), r = await send('/live/run/' + q.group, q.body);
      if (!r.ok) toast(await r.text());
    }
  } catch { queue.length = 0; toast('Connection lost. Unconfirmed edits may be missing when Skit reconnects.') }
  sending = false; pull();
}
async function step(way, n) { while (n-- > 0) await send('/live/step/' + way); pull() }

// Keep unchanged panel records. Object ids are sorted the same way as in Doc.
function mergeObjects(st) {
  const objects = S.objects.slice();
  function put(id, o) {
    let lo = 0, hi = objects.length;
    while (lo < hi) { const mid = (lo + hi) >>> 1; if (objects[mid].id < id) lo = mid + 1; else hi = mid }
    if (objects[lo]?.id === id) { if (o) objects[lo] = o; else objects.splice(lo, 1) }
    else if (o) objects.splice(lo, 0, o);
  }
  for (const id of st.gone) put(id);
  for (const o of st.objects) put(o.id, o);
  return objects;
}
async function pull() {
  if (!link || sending || queue.length || drag) return;
  const prior = link;
  try {
    const path = prior.epoch ? '/live/state/' + prior.epoch + '/' + prior.rev : '/live/state';
    const r = await fetch(path, { cache: 'no-store' });
    if (r.status === 204) return;
    if (!r.ok) throw Error('Live state unavailable');
    const body = await r.text();
    if (link !== prior || sending || queue.length || drag) return;
    const st = JSON.parse(body), old = S.objects.length, delta = st.base != null;
    if (delta && (st.base !== prior.rev || st.epoch !== prior.epoch)) { link = {}; return }
    const boardOnly = delta && !st.objects.length && !st.gone.length && st.count === S.count;
    if (delta) { st.objects = boardOnly ? S.objects : mergeObjects(st); delete st.base; delete st.gone }
    if (!boardOnly && !Core.mirror(body)) { link = {}; return }
    link = { rev: st.rev, epoch: st.epoch }; teamTab(st);
    if (boardOnly) { st.soft = S.soft; S = st; return }
    changed(st);
    if (!old) fit(0);
    $('hint').textContent = 'Live: you and your agent share this scene.';
  } catch { $('hint').textContent = 'The Skit server has stopped. Your last view of the scene is still here.' }
}
// A live page needs only the shared state. Fetch it while WebAssembly compiles.
async function liveState() {
  if (!/^(127\.0\.0\.1|localhost)$/.test(location.hostname)) return;
  try {
    const response = await fetch('/live/state');
    if (response.ok && response.headers.get('Content-Type')?.includes('application/json')) return await response.text();
  } catch { }
}
function connect(st) {
  link = { rev: st.rev, epoch: st.epoch }; teamTab(st);
  $('hint').textContent = 'Live: you and your agent share this scene.';
  setInterval(pull, 250);
}
// The agents' board: who is here, what is being done, and what they say to each other.
let heard = [];
function teamTab(st) {
  if (!TABS.team && !st.team?.length && !st.posts?.length && !st.jobs?.length) return;
  if (!TABS.team) { TABS.team = 'Team'; addTab('team') }
  const line = (cls, ...kids) => el('p', { className: cls }, ...kids);
  $('who').replaceChildren(...st.team.map(([n, w]) => { const m = el('small', { textContent: w === 'waiting' ? 'free to help' : w }); if (w === 'working') m.className = 'on'; return el('div', {}, el('b', { textContent: n }), m) }));
  $('jobs').replaceChildren(...st.jobs.map(([what, who, k], i) => line(k === 2 ? 'ok' : '', `${i + 1}. ${what} `, el('small', { textContent: k === 2 ? `done by ${who}` : k ? `${who} is on it` : who ? `for ${who}` : 'open' }))));
  if (!st.jobs.length) $('jobs').append(line('empty', 'The agents have not listed any jobs.'));
  // The board sends a rolling window, so its length can stay fixed as messages arrive.
  if (st.posts.length === heard.length && st.posts.every((row, i) => row.every((field, j) => heard[i][j] === field))) return;
  heard = st.posts;
  $('posts').replaceChildren(...heard.map(([from, to, what]) => line(from === 'you' ? 'me' : '', el('b', { textContent: `${from === 'you' ? 'You' : from}${to ? ` to ${to}` : ''} ` }), what)));
  $('posts').scrollTop = 1e9;
}
$('tell').onsubmit = async e => { e.preventDefault(); const w = $('word').value.trim(); if (!w || !link) return; $('word').value = ''; await send('/live/post', w); pull() };
$('word').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('tell').requestSubmit() } };
// An animated field can only be changed with a key; anything else changes the resting value.
function change(field, value, group = 0, extra = {}) {
  const o = byId(sel); if (!o) return;
  const ch = field === 'by' ? 'pos' : field === 'twist' ? 'turn' : field, anim = ['pos', 'turn', 'scale', 'fov', 'glow'].includes(ch) && (has(o, ch) || $('auto').checked);
  return run(anim ? { op: 'key', object: sel, time: r3(t), [field]: value, ease: $('ease').value, ...extra } : { op: 'edit', object: sel, [field]: value, ...extra }, group);
}

// ── Drawing ───────────────────────────────────────────────────────────────────────────────
const gl = $('gl').getContext('webgl2', { antialias: true, alpha: false, preserveDrawingBuffer: false, powerPreference: 'high-performance' });
const COMMON = `#version 300 es
precision highp float;precision highp sampler2DShadow;
uniform vec3 S[8];uniform int nl;uniform vec3 lp[8];uniform vec4 lc[8];
#define L S[0]
vec3 lin(vec3 c){return c*c;}
vec3 film(vec3 x){x=max(x,0.);return sqrt(x*(1.+x*.12)/(1.+x*.18));}
vec3 sky(float y){return mix(S[5],S[4],clamp(y*1.6+.08,0.,1.));}
uniform sampler2DShadow sm;uniform mat4 sun;
float lit(vec3 p){vec4 q=sun*vec4(p,1.);vec3 c=q.xyz*.5+.5;if(c.x<.002||c.y<.002||c.x>.998||c.y>.998||c.z>1.)return 1.;float s=0.;for(int i=-1;i<2;i++)for(int j=-1;j<2;j++)s+=texture(sm,vec3(c.xy+vec2(i,j)*.00075,c.z-.0012));return s/9.;}
vec3 bounce(vec3 b,vec3 f0,vec3 n,vec3 v,vec3 l,float nv,float r,float m){float nl=max(0.,dot(n,l));if(nl<=0.)return vec3(0.);vec3 h=normalize(l+v);float nh=max(0.,dot(n,h)),a=max(.045,r*r),q=nh*nh*(a*a-1.)+1.,d=a*a/(3.14159*q*q),k=(r+1.)*(r+1.)/8.,mk=.25/((nl*(1.-k)+k)*(nv*(1.-k)+k));
vec3 fr=f0+(1.-f0)*pow(1.-max(0.,dot(h,v)),5.);return (b*(1.-m)/3.14159+fr*d*mk)*nl;}
vec3 shade(vec3 p,vec3 b,vec3 n,vec3 v,float r,float m,float g,float s){float nv=max(.02,dot(n,v));vec3 f0=mix(vec3(.04),b,m),o=bounce(b,f0,n,v,L,nv,r,m)*S[1]*s;
for(int i=0;i<nl;i++){vec3 to=lp[i]-p;float far=dot(to,to),k=far/(lc[i].w*lc[i].w);if(k<1.)o+=bounce(b,f0,n,v,to/sqrt(far+1e-7),nv,r,m)*lc[i].rgb*(1.-k*k)*(1.-k*k)/(far+.004);}
o+=b*(1.-m)*mix(S[3],S[2],n.y*.5+.5);float ry=reflect(-v,n).y;vec3 env=mix(S[7],sky(ry),smoothstep(-.25-r*.5,.25+r*.5,ry));
return o+env*(f0+pow(1.-nv,5.)*(1.-r)*(1.-r))*(1.-r*.45)+b*g;}
`;
const prog = (vs, fs) => {
  const p = gl.createProgram();
  for (const [k, s] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const x = gl.createShader(k); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x)); gl.attachShader(p, x) }
  gl.linkProgram(p); const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name.replace('[0]', ''); u[n] = gl.getUniformLocation(p, n) } return { p, u };
};
const ATT = `layout(location=0)in vec3 p;layout(location=1)in vec3 n;layout(location=2)in vec3 mx;layout(location=3)in vec3 my;layout(location=4)in vec3 mz;layout(location=5)in vec3 mt;layout(location=6)in vec4 c;layout(location=7)in vec4 k;
vec3 X,Y,Z,T;
#ifdef SKIN
layout(location=8)in vec4 much;layout(location=9)in uvec4 who;uniform vec4 J[180];
void S(){vec4 a=vec4(0.),b=a,c=a;for(int i=0;i<4;i++){int k=int(who[i])*3;a+=J[k]*much[i];b+=J[k+1]*much[i];c+=J[k+2]*much[i];}X=vec3(a.x,b.x,c.x);Y=vec3(a.y,b.y,c.y);Z=vec3(a.z,b.z,c.z);T=vec3(a.w,b.w,c.w);}
#else
void S(){X=mx;Y=my;Z=mz;T=mt;}
#endif
vec3 W(vec3 q){return X*q.x+Y*q.y+Z*q.z+T;}vec3 N(vec3 q){return normalize(cross(Y,Z)*q.x+cross(Z,X)*q.y+cross(X,Y)*q.z);}`;
const G = {};
// The same shader twice: for shapes drawn many at once, and for one that bends.
const both = (vs, fs) => { const p = prog(vs, fs); p.soft = prog(vs.replace('#version 300 es\n', '#version 300 es\n#define SKIN\n'), fs); return p };
function setup() {
  G.main = both(`#version 300 es\n${ATT}uniform mat4 vp;out vec3 w,nn,col;out vec3 mat;void main(){S();w=W(p);nn=N(n);col=c.rgb;mat=vec3(c.a,k.x,k.y);gl_Position=vp*vec4(w,1.);}`,
    COMMON + `in vec3 w,nn,col,mat;uniform vec3 eye;uniform float tx;out vec4 o;void main(){vec3 n=normalize(nn);o=vec4(film(shade(w,lin(col),n,normalize(eye-w),clamp(mat.x,0.,1.),clamp(mat.y,0.,1.),mat.z,lit(w+n*tx))),1.);}`);
  G.deep = both(`#version 300 es\n${ATT}uniform mat4 vp;void main(){S();gl_Position=vp*vec4(W(p),1.);}`, `#version 300 es\nprecision highp float;void main(){}`);
  G.rim = both(`#version 300 es\n${ATT}uniform mat4 vp;uniform float id;uniform vec2 px;void main(){S();vec4 q=vp*vec4(W(p),1.);vec4 m=vp*vec4(W(p)+N(n)*.01,1.);vec2 d=m.xy/m.w-q.xy/q.w;q.xy+=normalize(d/px+1e-6)*px*2.4*q.w;gl_Position=abs(k.z-id)<.5?q:vec4(2.,2.,2.,1.);}`, `#version 300 es\nprecision highp float;out vec4 o;void main(){o=vec4(1.,.353,.235,1.);}`);
  G.ground = prog(`#version 300 es\nuniform mat4 ivp;out vec4 a,b;void main(){vec2 q=vec2(gl_VertexID&1,gl_VertexID>>1)*4.-1.;gl_Position=vec4(q,.99999,1.);a=ivp*vec4(q,-1.,1.);b=ivp*vec4(q,1.,1.);}`,
    COMMON + `in vec4 a,b;uniform vec3 eye;uniform mat4 vp;uniform float gnd;out vec4 o;void main(){vec3 d=normalize(b.xyz/b.w-a.xyz/a.w);gl_FragDepth=.99999;if(gnd<.5||d.y>-.0005||eye.y<=0.){o=vec4(film(sky(d.y)),1.);return;}
float s=-eye.y/d.y;vec3 p=eye+d*s;vec4 q=vp*vec4(p,1.);gl_FragDepth=clamp(q.z/q.w*.5+.5,0.,.99999);vec3 c=shade(p,S[6],vec3(0,1,0),-d,.95,0.,0.,lit(p));vec2 f=abs(fract(p.xz+.5)-.5),w=fwidth(p.xz)*1.1+.002;float l=max(1.-f.x/w.x,1.-f.y/w.y);c*=1.-.17*clamp(l,0.,1.)*(1.-clamp(s/34.,0.,1.));o=vec4(film(mix(c,sky(0.),sqrt(clamp((s-14.)/60.,0.,1.)))),1.);}`);
  G.flat = prog(`#version 300 es\n${ATT}uniform mat4 vp;out vec3 col;void main(){S();vec3 n1=N(n);col=c.rgb*(.72+.28*clamp(dot(n1,normalize(vec3(.4,.8,.5)))*.5+.5,0.,1.))+k.y;gl_Position=vp*vec4(W(p),1.);}`, `#version 300 es\nprecision highp float;in vec3 col;out vec4 o;void main(){o=vec4(col,1.);}`);
  G.inst = gl.createBuffer(); G.meshes = []; G.round = 0; G.rigs = new Map;
  G.load = i => {
    const m = Core.mesh(i), bufs = [], buf = () => { const b = gl.createBuffer(); bufs.push(b); return b }, vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    for (const [k, d] of [[0, m.p], [1, m.n]]) { gl.bindBuffer(gl.ARRAY_BUFFER, buf()); gl.bufferData(gl.ARRAY_BUFFER, d, gl.STATIC_DRAW); gl.enableVertexAttribArray(k); gl.vertexAttribPointer(k, 3, gl.FLOAT, false, 0, 0) }
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buf()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, m.ix, gl.STATIC_DRAW);
    for (let k = 2; k < 8; k++) { gl.enableVertexAttribArray(k); gl.vertexAttribDivisor(k, 1) }
    return { vao, bufs, n: m.ix.length, points: m.p.length / 3 };
  };
  G.empty = gl.createVertexArray(); G.none = gl.createTexture();
  G.sm = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, G.sm); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT32F, 2048, 2048);
  for (const [k, v] of [[gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  G.fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, G.fb); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, G.sm, 0); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE);
}
// Modelled shapes come and go; load the new ones and drop those that were numbered afresh.
function syncMeshes() {
  const [n, round] = Core.meshes();
  if (round !== G.round) { G.round = round; for (const m of [...G.meshes.splice(SHAPES.length), ...G.rigs.values()]) { gl.deleteVertexArray(m.vao); m.bufs.forEach(b => gl.deleteBuffer(b)) } G.rigs.clear() }
  while (G.meshes.length < n) G.meshes.push(G.load(G.meshes.length));
}
function shapesPass(data, counts) {
  gl.bindBuffer(gl.ARRAY_BUFFER, G.inst); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STREAM_DRAW);
  let off = 0;
  for (let i = 0; i < counts.length; i++) { const c = counts[i]; if (!c) continue; const m = G.meshes[i]; gl.bindVertexArray(m.vao); gl.bindBuffer(gl.ARRAY_BUFFER, G.inst);
    INST(off);
    gl.drawElementsInstanced(gl.TRIANGLES, m.n, gl.UNSIGNED_INT, 0, c); off += c * 80 }
}
// The vertex layout of a bending shape: its mesh's points plus four joints and shares for each.
function rigVao(k) {
  let g = G.rigs.get(k.rig); if (g) return g; const m = G.meshes[k.mesh], q = Core.rig(k.rig, m.points), vao = gl.createVertexArray(), bufs = [gl.createBuffer(), gl.createBuffer()]; gl.bindVertexArray(vao);
  for (const a of [0, 1]) { gl.bindBuffer(gl.ARRAY_BUFFER, m.bufs[a]); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 3, gl.FLOAT, false, 0, 0) } gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.bufs[2]);
  gl.bindBuffer(gl.ARRAY_BUFFER, bufs[0]); gl.bufferData(gl.ARRAY_BUFFER, q.much, gl.STATIC_DRAW); gl.enableVertexAttribArray(8); gl.vertexAttribPointer(8, 4, gl.FLOAT, false, 0, 0);
  gl.bindBuffer(gl.ARRAY_BUFFER, bufs[1]); gl.bufferData(gl.ARRAY_BUFFER, q.who, gl.STATIC_DRAW); gl.enableVertexAttribArray(9); gl.vertexAttribIPointer(9, 4, gl.UNSIGNED_BYTE, 0, 0);
  for (let a = 2; a < 8; a++) { gl.enableVertexAttribArray(a); gl.vertexAttribDivisor(a, 1) } g = { vao, bufs, n: m.n }; G.rigs.set(k.rig, g); return g;
}
// Draws everything with one of the paired shaders. `set` fills in what the shader needs.
function pass(p, set, f) {
  gl.useProgram(p.p); set(p); shapesPass(f.data, f.counts); if (!f.skins.length) return;
  gl.useProgram(p.soft.p); set(p.soft); let off = f.counts.reduce((a, b) => a + b, 0) * 80;
  for (const k of f.skins) { const g = rigVao(k); gl.bindVertexArray(g.vao); gl.bindBuffer(gl.ARRAY_BUFFER, G.inst); INST(off); gl.uniform4fv(p.soft.u.J, k.mats); gl.drawElementsInstanced(gl.TRIANGLES, g.n, gl.UNSIGNED_INT, 0, 1); off += 80 }
}
const INST = off => [3, 3, 3, 3, 4, 4].reduce((at, n, k) => (gl.vertexAttribPointer(k + 2, n, gl.FLOAT, false, 80, off + at), at + n * 4), 0);
const mat = (r, u, f, e) => [r[0], u[0], -f[0], 0, r[1], u[1], -f[1], 0, r[2], u[2], -f[2], 0, -V.dot(r, e), -V.dot(u, e), V.dot(f, e), 1];
const mm = (a, b) => { const o = new Float32Array(16); for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) for (let k = 0; k < 4; k++) o[i * 4 + j] += a[k * 4 + j] * b[i * 4 + k]; return o };
function inv(m) { const o = new Float32Array(16), a = Array.from(m); const r = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]; for (let i = 0; i < 4; i++) { let p = i; for (let j = i; j < 4; j++) if (Math.abs(a[j * 4 + i]) > Math.abs(a[p * 4 + i])) p = j; for (let k = 0; k < 4; k++) { [a[i * 4 + k], a[p * 4 + k]] = [a[p * 4 + k], a[i * 4 + k]];[r[i * 4 + k], r[p * 4 + k]] = [r[p * 4 + k], r[i * 4 + k]] } const d = a[i * 4 + i]; for (let k = 0; k < 4; k++) { a[i * 4 + k] /= d; r[i * 4 + k] /= d } for (let j = 0; j < 4; j++) if (j !== i) { const f = a[j * 4 + i]; for (let k = 0; k < 4; k++) { a[j * 4 + k] -= f * a[i * 4 + k]; r[j * 4 + k] -= f * r[i * 4 + k] } } } o.set(r); return o }
let view = {};
function camera() {
  const c = $('gl'), w = film?.[0] ?? c.clientWidth, h = film?.[1] ?? c.clientHeight; let eye, f, r, u, fov = 38;
  const o = lookThrough && Core.pose(lookThrough, t);
  if (o) { eye = o.at; f = V.mul(V.unit(o.z), -1); r = V.unit(o.x); u = V.unit(o.y); fov = o.fov }
  else { const cp = Math.cos(cam.pitch); f = [-Math.sin(cam.yaw) * cp, -Math.sin(cam.pitch), -Math.cos(cam.yaw) * cp]; eye = V.sub(cam.at, V.mul(f, cam.dist)); r = V.unit(V.cross(f, [0, 1, 0])); u = V.cross(r, f) }
  const k = 1 / Math.tan(fov * RAD / 2), n = .03, z = 400, asp = w / h, kx = w < h ? k : k / asp, ky = w < h ? k * asp : k;
  const P = [kx, 0, 0, 0, 0, ky, 0, 0, 0, 0, (z + n) / (n - z), -1, 0, 0, 2 * z * n / (n - z), 0];
  view = { eye, f, r, u, kx, ky, w, h, vp: mm(P, mat(r, u, f, eye)) };
}
const toScreen = p => { const d = V.sub(p, view.eye), z = V.dot(d, view.f); return z < .03 ? null : [(V.dot(d, view.r) * view.kx / z * .5 + .5) * view.w, (.5 - V.dot(d, view.u) * view.ky / z * .5) * view.h, z] };
const rayAt = (x, y) => V.unit(V.add(view.f, V.add(V.mul(view.r, (x / view.w * 2 - 1) / view.kx), V.mul(view.u, (1 - y / view.h * 2) / view.ky))));

const AX = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], AXC = [[.9, .22, .2], [.25, .7, .3], [.2, .42, .92]];
let hover = -1, drag = null, face = null;
const ACTS = { extrude: ['Extrude', d => ({ by: d })], inset: ['Inset', d => ({ by: Math.max(.002, Math.abs(d)) })], push: ['Push', (d, f) => ({ by: V.mul(f.facing, d).map(r3) })] }; let act = 'extrude';
// Which face the steps mean: the one whose middle is nearest this point.
const faceRef = f => ({ near: f.mid.map(r3), facing: f.facing.map(r3) });
function handles() {
  const o = byId(sel); if (!o || playing || lookThrough) return null;
  const p = Core.pose(sel, t); if (!p) return null;
  if (mode === 'face') {
    if (!face || face.id !== sel) return null;
    const at = V.mul(face.ring.reduce(V.add), 1 / face.ring.length), s = toScreen(at); if (!s) return null;
    const n = V.unit(V.add(V.add(V.mul(V.unit(p.x), face.facing[0]), V.mul(V.unit(p.y), face.facing[1])), V.mul(V.unit(p.z), face.facing[2])));
    return { p, size: s[2] / view.ky / view.h * 170, ax: [n], at };
  }
  const s = toScreen(p.at); if (!s) return null;
  const size = s[2] / view.ky / view.h * 170;
  // Turn and size work along the object's own axes; moving works along the world's.
  const ax = mode === 'move' ? AX : [V.unit(p.x), V.unit(p.y), V.unit(p.z)];
  return { p, size, ax, at: p.at };
}
function drawHandles(g) {
  const list = { 0: [], 2: [], 3: [], 7: [] }, put = (shape, x, y, z, at, c, hot) => list[shape].push(...x, ...y, ...z, ...at, ...c, 1, 0, hot ? .25 : 0, 0, 0);
  g.ax.forEach((a, i) => {
    const s = g.size, b = V.unit(V.cross(a, Math.abs(a[1]) > .9 ? [1, 0, 0] : [0, 1, 0])), c = V.cross(b, a), hot = hover === i || drag?.axis === i, q = mode === 'face' ? [.1, .36, .95] : AXC[i];
    if (mode === 'turn') return put(7, V.mul(b, s * 1.7), V.mul(V.cross(a, b), s * 1.7), V.mul(a, s * .07), g.at, q, hot);
    put(2, V.mul(b, s * .035), V.mul(a, s * .85), V.mul(c, s * .035), V.add(g.at, V.mul(a, s * .425)), q, hot);
    const e = V.add(g.at, V.mul(a, s * .95));
    if (mode === 'move' || mode === 'face') put(3, V.mul(b, s * .17), V.mul(a, s * .26), V.mul(c, s * .17), e, q, hot); else put(0, V.mul(b, s * .13), V.mul(a, s * .13), V.mul(c, s * .13), e, q, hot);
  });
  const data = [], n = new Uint32Array(SHAPES.length); for (const k of [0, 2, 3, 7]) { n[k] = list[k].length / 20; data.push(...list[k]) }
  gl.clear(gl.DEPTH_BUFFER_BIT); gl.useProgram(G.flat.p); gl.uniformMatrix4fv(G.flat.u.vp, false, view.vp); shapesPass(new Float32Array(data), n);
}
function overHandle(x, y) {
  const g = handles(); if (!g) return -1; let best = 13, hit = -1;
  g.ax.forEach((a, i) => {
    const pts = []; if (mode === 'turn') { const b = V.unit(V.cross(a, Math.abs(a[1]) > .9 ? [1, 0, 0] : [0, 1, 0])), c = V.cross(a, b); for (let k = 0; k <= 40; k++) { const q = k / 40 * Math.PI * 2; pts.push(V.add(g.at, V.add(V.mul(b, Math.cos(q) * g.size * .73), V.mul(c, Math.sin(q) * g.size * .73)))) } } else pts.push(V.add(g.at, V.mul(a, g.size * .2)), V.add(g.at, V.mul(a, g.size * 1.08)));
    const s = pts.map(toScreen);
    for (let k = 1; k < s.length; k++) { const [p, q] = [s[k - 1], s[k]]; if (!p || !q) continue; const dx = q[0] - p[0], dy = q[1] - p[1], u = clamp(((x - p[0]) * dx + (y - p[1]) * dy) / (dx * dx + dy * dy || 1), 0, 1), d = Math.hypot(p[0] + dx * u - x, p[1] + dy * u - y); if (d < best) { best = d; hit = i } }
  });
  return hit;
}
let spent = [];
function draw() {
  const c = $('gl'), dpr = Math.min(devicePixelRatio || 1, 2), w = film?.[0] ?? Math.round(c.clientWidth * dpr), h = film?.[1] ?? Math.round(c.clientHeight * dpr);
  if (!w || !h) return; if (c.width !== w || c.height !== h) { c.width = w; c.height = h }
  camera(); syncMeshes(); let f; const take = () => { f = Core.frame(t, S.objects.length + 1); f.skins = S.soft ? Core.skins() : [] }; take();
  // Loading a new rig can move the core's memory, so read the frame again afterwards.
  const fresh = f.skins.filter(k => !G.rigs.has(k.rig)).map(k => ({ mesh: k.mesh, rig: k.rig })); if (fresh.length) { fresh.forEach(rigVao); take() } const b = f.box;
  const mid = [0, 1, 2].map(i => (b[i] + b[i + 3]) / 2), rad = clamp(Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]) * .55 + .3, .5, 60), light = Core.light(t), L = light.f.slice(0, 3), su = V.unit(V.cross([0, 1, 0], L)), sv = V.cross(L, su), i = 1 / rad;
  const lit = p => { gl.uniform3fv(p.u.S, light.f); gl.uniform1i(p.u.nl, light.n); gl.uniform3fv(p.u.lp, light.at); gl.uniform4fv(p.u.lc, light.col) };
  const sun = mm([i, 0, 0, 0, 0, i, 0, 0, 0, 0, -i / 1.6, 0, 0, 0, 0, 1], mat(su, sv, V.mul(L, -1), mid));
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, null);
  gl.bindFramebuffer(gl.FRAMEBUFFER, G.fb); gl.viewport(0, 0, 2048, 2048); gl.clear(gl.DEPTH_BUFFER_BIT); gl.enable(gl.POLYGON_OFFSET_FILL); gl.polygonOffset(1.5, 2); pass(G.deep, p => gl.uniformMatrix4fv(p.u.vp, false, sun), f); gl.disable(gl.POLYGON_OFFSET_FILL);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, h); gl.clear(gl.DEPTH_BUFFER_BIT | gl.COLOR_BUFFER_BIT); gl.bindTexture(gl.TEXTURE_2D, G.sm);
  pass(G.main, p => { lit(p); gl.uniformMatrix4fv(p.u.vp, false, view.vp); gl.uniformMatrix4fv(p.u.sun, false, sun); gl.uniform3fv(p.u.eye, view.eye); gl.uniform1f(p.u.tx, rad / 2048 * 5) }, f);
  gl.useProgram(G.ground.p); lit(G.ground); gl.uniformMatrix4fv(G.ground.u.vp, false, view.vp); gl.uniformMatrix4fv(G.ground.u.ivp, false, inv(view.vp)); gl.uniformMatrix4fv(G.ground.u.sun, false, sun); gl.uniform3fv(G.ground.u.eye, view.eye); gl.uniform1f(G.ground.u.gnd, S.ground ? 1 : 0); gl.bindVertexArray(G.empty); gl.disable(gl.CULL_FACE); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.enable(gl.CULL_FACE);
  if (sel && !playing && !lookThrough) { gl.cullFace(gl.FRONT); for (const id of family(sel)) pass(G.rim, p => { gl.uniformMatrix4fv(p.u.vp, false, view.vp); gl.uniform2f(p.u.px, 2 * dpr / w, 2 * dpr / h); gl.uniform1f(p.u.id, id) }, f); gl.cullFace(gl.BACK) }
  if (mode === 'face' && face && face.id === sel && !playing && !lookThrough) drawFace();
  const g = handles(); if (g) drawHandles(g);
}
// The chosen face's edge, as thin rods that are the same width on screen at any distance.
function drawFace() {
  const list = [], c = [.1, .36, .95]; face.ring.forEach((a, i) => {
    const b = face.ring[(i + 1) % face.ring.length], d = V.sub(b, a), l = V.len(d), s = toScreen(a); if (l < 1e-6 || !s) return; const w = s[2] / view.ky / view.h * 7, y = V.mul(d, 1 / l), x = V.unit(V.cross(y, Math.abs(y[1]) > .9 ? [1, 0, 0] : [0, 1, 0])), z = V.cross(x, y);
    list.push(...V.mul(x, w), ...d, ...V.mul(z, w), ...V.mul(V.add(a, b), .5), ...c, 1, 0, .2, 0, 0) });
  const n = new Uint32Array(SHAPES.length); n[2] = list.length / 20; gl.clear(gl.DEPTH_BUFFER_BIT); gl.useProgram(G.flat.p); gl.uniformMatrix4fv(G.flat.u.vp, false, view.vp); shapesPass(new Float32Array(list), n);
}
const model = (step, g = 0) => run({ op: 'model', object: sel, steps: [step] }, g);
const family = id => { const out = [id]; for (let i = 0; i < out.length && out.length < 24; i++) S.objects.forEach(o => { if (o.parent === out[i]) out.push(o.id) }); return out };
let last = 0;
function tick(now) {
  if (playing) { t += Math.min(.1, (now - last) / 1000); if (t >= S.length) t %= S.length; dirty = true; playhead(); if (curvesOn) curves() }
  last = now;
  // Nothing moving means nothing drawn, so the computer stays cool.
  if (dirty && !film) { dirty = false; const a = performance.now(); draw(); spent.push(performance.now() - a); if (spent.length > 600) spent.shift() }
  requestAnimationFrame(tick);
}

// ── Pointer ───────────────────────────────────────────────────────────────────────────────
const fingers = new Map; let group = 1;
const spot = e => { const b = $('gl').getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top] };
function fit(id) { let lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9]; if (id) { const p = Core.pose(id, t); lo = V.sub(p.mid, V.mul(p.ext, .5)); hi = V.add(p.mid, V.mul(p.ext, .5)) } else { const n = S.objects.some(o => o.tracks || o.pins) ? 12 : 0; for (let i = 0; i <= n; i++) { const b = Core.frame(n ? S.length * i / n : t, S.objects.length + 1).box; lo = lo.map((x, k) => Math.min(x, b[k])); hi = hi.map((x, k) => Math.max(x, b[k + 3])) } } cam.at = V.mul(V.add(lo, hi), .5); cam.dist = clamp(V.len(V.sub(hi, lo)) * 1.5, .8, 120); dirty = true }
const pan = (dx, dy) => { const k = cam.dist / view.ky / view.h * 2; cam.at = V.add(cam.at, V.add(V.mul(view.r, -dx * k), V.mul(view.u, dy * k))) };
$('gl').addEventListener('pointerdown', e => {
  $('gl').focus({ preventScroll: true }); $('gl').setPointerCapture(e.pointerId); const [x, y] = spot(e); fingers.set(e.pointerId, [x, y]);
  if (fingers.size === 2) { drag = { kind: 'pinch' }; return }
  camera(); const a = e.button === 0 && !e.shiftKey ? overHandle(x, y) : -1;
  if (a >= 0) { const g = handles(); drag = { kind: 'handle', axis: a, g, x, y, group: ++group, start: along(g, a, x, y), face }; if (mode === 'turn') { drag.v0 = spin(g, a, x, y) } }
  else drag = { kind: e.button === 1 || e.shiftKey ? 'pan' : 'orbit', x, y, moved: 0 };
  dirty = true;
});
// How far along an axis line the pointer is, in metres.
function along(g, a, x, y) { const d = rayAt(x, y), n = V.cross(d, V.cross(g.ax[a], d)), k = V.dot(g.ax[a], n); return Math.abs(k) < 1e-5 ? 0 : V.dot(V.sub(view.eye, g.at), n) / k }
function spin(g, a, x, y) { const c = toScreen(g.at); return Math.atan2(y - c[1], x - c[0]) * (V.dot(g.ax[a], view.f) > 0 ? 1 : -1) }
$('gl').addEventListener('pointermove', e => {
  const [x, y] = spot(e), was = fingers.get(e.pointerId);
  if (!was) { if (!playing) { camera(); const h = overHandle(x, y); if (h !== hover) { hover = h; dirty = true } $('gl').style.cursor = h >= 0 ? 'grab' : '' } return }
  const dx = x - was[0], dy = y - was[1];
  if (drag?.kind === 'pinch') { const o = [...fingers].find(q => q[0] !== e.pointerId)?.[1]; if (o) { const a = Math.hypot(was[0] - o[0], was[1] - o[1]), b = Math.hypot(x - o[0], y - o[1]); cam.dist = clamp(cam.dist * a / (b || 1), .2, 200); pan(dx / 2, dy / 2); lookThrough = 0; dirty = true } fingers.set(e.pointerId, [x, y]); return }
  fingers.set(e.pointerId, [x, y]); if (!drag) return;
  if (drag.kind === 'orbit') { drag.moved += Math.hypot(dx, dy); if (drag.moved > 4) { if (lookThrough) { lookThrough = 0; $('cam').value = 'free' } cam.yaw -= dx * .008; cam.pitch = clamp(cam.pitch + dy * .008, -1.5, 1.55); dirty = true } }
  else if (drag.kind === 'pan') { pan(dx, dy); dirty = true }
  else {
    const snap = (v, s) => e.ctrlKey || e.metaKey ? Math.round(v / s) * s : v, a = drag.axis, g = drag.g;
    if (mode === 'turn') { let v = (spin(g, a, x, y) - drag.v0) / RAD; v = ((v + 540) % 360) - 180; v = snap(v, 15); const q = [0, 0, 0]; q[a] = r3(v); change('twist', q, drag.group) }
    else if (mode === 'face') {
      const d = r3(snap(along(g, a, x, y) - drag.start, .05)), f = drag.face; if (!d) return;
      if (model({ [act]: faceRef(f), ...ACTS[act][1](d, f) }, drag.group)) { drag.last = d; const q = act === 'inset' ? 0 : d; face = { ...f, mid: V.add(f.mid, V.mul(f.facing, q)), ring: f.ring.map(p => V.add(p, V.mul(g.ax[0], q))) } }
    } else {
      let d = along(g, a, x, y) - drag.start;
      if (mode === 'move') { d = snap(d, .1); change('by', V.mul(g.ax[a], d).map(r3), drag.group, { space: 'world' }) }
      else { const o = byId(sel); if (o.kind !== 'shape') return; drag.size ??= o.size ?? [1, 1, 1]; const q = [...drag.size]; q[a] = r3(Math.max(.01, snap(q[a] + d * 2, .1))); if (e.shiftKey) { const k = q[a] / drag.size[a]; q.forEach((_, i) => q[i] = r3(drag.size[i] * k)) } run({ op: 'edit', object: sel, size: q }, drag.group) }
    }
  }
});
const lift = e => {
  if (!fingers.delete(e.pointerId)) return; const d = drag; if (fingers.size === 0) drag = null; if (d?.face && d.last && face) refind();
  if (d?.kind === 'orbit' && d.moved <= 4 && e.type === 'pointerup' && mode === 'face') { camera(); const o = view.eye, ray = rayAt(...spot(e)), id = Core.pick(t, o, ray); if (id && byId(id)?.kind === 'shape') { if (id !== sel) select(id); face = Core.face(id, t, o, ray) } else { face = null; if (!id) select(0) } panels() }
  else if (d?.kind === 'orbit' && d.moved <= 4 && e.type === 'pointerup') { camera(); const id = Core.pick(t, view.eye, rayAt(...spot(e))); if (id && id === sel) { const p = byId(id).parent; if (p) select(p) } else select(id && !e.altKey ? whole(id) : id) }
  dirty = true;
};
// After a change, take hold of the same face again from just outside it.
function refind() { const at = V.mul(face.ring.reduce(V.add), 1 / face.ring.length), p = Core.pose(sel, t), n = V.unit(V.add(V.add(V.mul(V.unit(p.x), face.facing[0]), V.mul(V.unit(p.y), face.facing[1])), V.mul(V.unit(p.z), face.facing[2]))); face = Core.face(sel, t, V.add(at, V.mul(n, V.len(p.ext) * .1 + .01)), V.mul(n, -1)); panels(); dirty = true }
// Clicking a part picks the whole thing first; clicking again goes to what was clicked.
let lastHit = 0; const whole = id => { const top = i => { const o = byId(i); return o?.parent ? top(o.parent) : i }, r = top(id), again = lastHit === id && sel === r; lastHit = id; return again ? id : r };
$('gl').addEventListener('pointerup', lift); $('gl').addEventListener('pointercancel', lift);
$('gl').addEventListener('wheel', e => { e.preventDefault(); lookThrough = 0; if ($('cam').value !== 'free') $('cam').value = 'free'; if (e.ctrlKey || Math.abs(e.deltaX) < 1) cam.dist = clamp(cam.dist * Math.exp(e.deltaY * (e.ctrlKey ? .008 : .0014)), .2, 200); else pan(-e.deltaX, -e.deltaY); dirty = true }, { passive: false });
$('gl').addEventListener('contextmenu', e => e.preventDefault());
function select(id, inspect = true) {
  sel = id || 0; keyPick = null; if (face?.id !== sel) face = null; dirty = true;
  if (inspect && sel && tab === 'scene' && innerWidth > 759) openTab('object'); else panels();
}

// ── Panels ────────────────────────────────────────────────────────────────────────────────
let tab = 'scene'; const TABS = { scene: 'Scene', object: 'Object', steps: 'History' };
function openTab(k) { tab = k; for (const q in TABS) $(q).hidden = q !== k;[...$('tabs').children].forEach(b => b.setAttribute('aria-selected', b.dataset.k === k)); panels() }
function addTab(k) { const b = el('button', { textContent: TABS[k], onclick: () => openTab(k) }); b.dataset.k = k; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', tab === k); $('tabs').append(b) }
Object.keys(TABS).forEach(addTab);
function numbers(label, vals, step, f, keyed) {
  const r = el('div', { className: 'row' + (keyed ? ' keyed' : '') }, el('label', { textContent: label }));
  vals.forEach((v, i) => { const n = el('input', { type: 'number', step, value: r3(v), id: `n-${label}-${i}` }); n.setAttribute('aria-label', `${label} ${'xyz'[i]}`); n.onchange = () => { if (n.value === '') return panels(); const q = vals.map(r3); q[i] = +n.value; f(q) }; r.append(n) }); return r;
}
function objectTab() {
  const box = $('object'), o = byId(sel), f = document.activeElement?.id; box.textContent = '';
  if (!o) { box.append(el('p', { className: 'empty', textContent: 'Click something in the view, or add a shape, to change it here.' })); return }
  const p = Core.pose(sel, t), name = el('input', { value: o.name, className: 'wide', id: 'n-name' }); name.onchange = () => run({ op: 'edit', object: sel, name: name.value });
  const row = (l, ...x) => el('div', { className: 'row' }, el('label', { textContent: l }), ...x);
  box.append(row('Name', name), numbers('Place', p.pos, .1, q => change('pos', q), has(o, 'pos')), numbers('Turn', p.turn, 5, q => change('turn', q), has(o, 'turn')));
  if (o.kind === 'shape') {
    box.append(numbers('Size', o.size ?? [1, 1, 1], .1, q => run({ op: 'edit', object: sel, size: q })));
    const c = el('input', { type: 'color', value: o.color ?? '#b9c0cc', className: 'wide', id: 'n-color' }); let g; c.oninput = () => run({ op: 'edit', object: sel, color: c.value }, g ??= ++group); c.onchange = () => g = 0; box.append(row('Color', c));
    for (const [k, l, d, m] of [['rough', 'Rough', .6, 1], ['metal', 'Metal', 0, 1], ['glow', 'Glow', 0, 3]]) { const s = el('input', { type: 'range', min: 0, max: m, step: .01, value: o[k] ?? d, id: 'n-' + k }); let q; s.oninput = () => run({ op: 'edit', object: sel, [k]: +s.value }, q ??= ++group); s.onchange = () => q = 0; box.append(row(l, s)) }
  } else box.append(numbers('Scale', p.scale, .1, q => change('scale', q), has(o, 'scale')));
  if (o.kind === 'lamp') { const c = el('input', { type: 'color', value: o.color ?? '#ffe0b0', className: 'wide', id: 'n-color' }); c.onchange = () => run({ op: 'edit', object: sel, color: c.value }); const s = el('input', { type: 'number', step: .1, min: 0, value: r3(p.glow), className: 'wide', id: 'n-glow' }); s.onchange = () => change('glow', +s.value); box.append(row('Color', c), row('Brightness', s)) }
  if (o.kind === 'camera') { const s = el('input', { type: 'number', value: r3(p.fov), className: 'wide', id: 'n-fov' }); s.onchange = () => change('fov', +s.value); const w = row('Lens', s); if (has(o, 'fov')) w.classList.add('keyed'); box.append(w) }
  if (o.kind === 'shape') box.append(...stepsPanel(o, row));
  if (o.kind === 'shape' && S.objects.some(x => x.kind === 'group')) { const k = el('select', { className: 'wide', id: 'n-skin' }, el('option', { value: 0, textContent: 'Nothing, it stays stiff' }), ...S.objects.filter(x => x.kind === 'group' && (!x.parent || o.skin?.[0] === x.id || S.objects.some(y => y.parent === x.id && y.kind === 'group'))).map(x => el('option', { value: x.id, textContent: x.name }))); k.value = o.skin?.[0] ?? 0; k.title = 'The surface bends with this group and every group inside it'; k.onchange = () => run({ op: 'edit', object: sel, skin: +k.value || null }); box.append(row('Bends with', k)) }
  const par = el('select', { className: 'wide', id: 'n-parent' }, el('option', { value: 0, textContent: 'Nothing' }), ...S.objects.filter(x => x.id !== sel).map(x => el('option', { value: x.id, textContent: x.name }))); par.value = o.parent ?? 0; par.onchange = () => run({ op: 'edit', object: sel, parent: +par.value || null }); box.append(row('Inside', par));
  const b = (l, f) => el('button', { className: 'btn', textContent: l, onclick: f });
  box.append(el('div', { className: 'acts' }, b('Put on ground', () => run(has(o, 'pos') ? { op: 'key', object: sel, time: r3(t), on: 'ground' } : { op: 'move', object: sel, on: 'ground' })), b('Copy', copySel), b(o.hidden ? 'Show' : 'Hide', () => run({ op: 'edit', object: sel, hidden: !o.hidden })), b('Delete', del)));
  if (f && drag === null) $(f)?.focus?.();
}
// The recipe that shapes this object. Every step stays editable.
const NEW = { extrude: { extrude: 'top', by: .2 }, inset: { inset: 'top', by: .05 }, bevel: { bevel: .03 }, smooth: { smooth: 2 }, loop: { loop: 'y', count: 1 }, cut: { cut: 'cylinder', size: [.4, 2, .4] }, join: { join: 'box', size: [.3, 1.4, .3] }, taper: { taper: 'y', by: .6 }, twist: { twist: 'y', by: 45 }, bend: { bend: 'y', by: 45 }, mirror: { mirror: 'x' }, repeat: { repeat: 3, by: [1.2, 0, 0] } };
function stepsPanel(o, row) {
  const out = [], steps = o.steps ?? [], put = (list, g = 0) => run({ op: 'edit', object: o.id, steps: list }, g), here = mode === 'face' && face?.id === o.id;
  if (mode === 'face') out.push(el('div', { className: 'seg' }, ...Object.entries(ACTS).map(([k, [n]]) => { const b = el('button', { textContent: n, onclick: () => { act = k; panels() } }); b.setAttribute('aria-pressed', act === k); return b })), el('p', { className: 'empty', textContent: here ? 'Drag the arrow on the face.' : 'Click a face in the view.' }));
  steps.forEach((s, i) => {
    const kind = Object.keys(NEW).concat('push', 'keep').find(k => k in s) ?? Object.keys(s)[0], set = (k, v) => put(steps.map((q, j) => j === i ? { ...q, [k]: v } : q)), li = el('div', { className: 'step' }, el('b', { textContent: kind }));
    if (typeof s[kind] === 'string') li.append(el('span', { textContent: s[kind] }));
    for (const [k, v] of Object.entries(s)) {
      const nums = typeof v === 'number' ? [v] : Array.isArray(v) && v.length === 3 && v.every(x => typeof x === 'number') ? v : null; if (!nums) continue;
      const w = el('div', { className: 'nums' }, el('small', { textContent: k === kind ? '' : k })); nums.forEach((n, q) => { const f = el('input', { type: 'number', step: kind === 'twist' || kind === 'bend' || k === 'turn' || k === 'spin' ? 5 : kind === 'smooth' || kind === 'repeat' || k === 'count' || k === 'times' ? 1 : .01, value: r3(n), id: `s${i}-${k}-${q}` }); f.setAttribute('aria-label', `${kind} ${k} ${nums.length > 1 ? 'xyz'[q] : ''}`); f.onchange = () => { if (f.value === '') return panels(); set(k, nums.length > 1 ? nums.map((x, j) => j === q ? +f.value : x) : +f.value); panels() }; w.append(f) }); li.append(w);
    }
    const x = el('button', { className: 'x', title: 'Remove this step', textContent: '\u00d7', onclick: () => put(steps.filter((_, j) => j !== i)) }); x.setAttribute('aria-label', `Remove ${kind}`); li.append(x); out.push(li);
  });
  const add = el('select', { className: 'wide', id: 'n-step' }, el('option', { value: '', textContent: steps.length ? 'Add a step...' : 'Bevel, extrude, cut...' }), ...Object.keys(NEW).map(k => el('option', { textContent: k }))); add.onchange = () => { const k = add.value; if (k) model(k === 'extrude' || k === 'inset' ? { ...NEW[k], [k]: here ? faceRef(face) : 'top' } : k === 'cut' || k === 'join' ? { ...NEW[k], size: (o.size ?? [1, 1, 1]).map((x, i) => r3(k === 'cut' ? x * (i === 1 ? 1.5 : .4) : x * (i === 1 ? 1.4 : .5))) } : k === 'repeat' ? { ...NEW[k], by: [r3((o.size?.[0] ?? 1) * 1.2), 0, 0] } : NEW[k]); panels() };
  out.push(row('Shape it', add)); return out;
}
function sceneTab() {
  const box = $('scene'); box.textContent = ''; if (!S.objects.length) box.append(el('p', { className: 'empty', textContent: 'Nothing here yet. Add a shape from the left edge of the view.' }));
  const m = el('select', { className: 'wide' }, el('option', { value: '', textContent: 'Custom' }), ...['day', 'sunset', 'night', 'overcast', 'studio', 'dark'].map(k => el('option', { textContent: k }))); m.value = S.mood ?? ''; m.setAttribute('aria-label', 'Light'); m.onchange = () => m.value && run({ op: 'scene', light: m.value });
  const sun = (k, lo, hi) => { const s = el('input', { type: 'range', min: lo, max: hi, step: 1, value: S.light[k] }); let q; s.setAttribute('aria-label', 'Sun ' + k); s.oninput = () => run({ op: 'scene', light: { [k]: +s.value } }, q ??= ++group); s.onchange = () => { q = 0; panels() }; return s }, row = (l, x) => el('div', { className: 'row' }, el('label', { textContent: l }), x);
  box.prepend(row('Light', m), row('Sun turn', sun('turn', -180, 180)), row('Height', sun('height', 1, 90)));
  const walk = (p, d) => S.objects.filter(o => (o.parent ?? 0) === p).forEach(o => { if (d > 30) return; const i = el('i'); i.style.background = o.kind === 'shape' ? o.color ?? '#b9c0cc' : 'transparent'; if (o.kind !== 'shape') i.style.border = '2px solid currentColor'; const b = el('button', { className: 'li', onclick: () => select(o.id, false), ondblclick: () => fit(o.id) }, i, el('span', { textContent: o.name })); b.style.paddingLeft = 8 + d * 14 + 'px'; if (o.tracks || o.pins) b.append(el('small', { textContent: 'keys' })); if (o.hidden) b.append(el('small', { textContent: 'hidden' })); if (o.id === sel) b.setAttribute('aria-current', true); box.append(b); walk(o.id, d + 1) }); walk(0, 0);
}
function stepsTab() { const box = $('steps'); box.textContent = ''; if (!S.steps.length) box.append(el('p', { className: 'empty', textContent: 'Your changes will appear here. Use Undo to go back one step.' })); [...S.steps].reverse().forEach(([l, w], i) => { const b = el('button', { className: 'li', title: 'Go back to just after this step', onclick: () => back(i) }, el('span', { textContent: l }), el('small', { textContent: w })); if (w !== 'you') b.lastChild.style.color = 'var(--ai)'; box.append(b) }) }
function panels() { if (drag === null && tab === 'scene' && document.activeElement?.type === 'range') return; if (tab === 'object') objectTab(); if (tab === 'scene') sceneTab(); if (tab === 'steps') stepsTab(); $('undo').disabled = !S.count; $('redo').disabled = !S.redo; if (document.activeElement !== $('title')) $('title').value = S.name; if (document.activeElement !== $('len')) $('len').value = r3(S.length); $('setkey').disabled = !sel; $('delkey').disabled = !keyPick; views(); timeline(); curves() }
function views() { const c = $('cam'), v = lookThrough ? 'c' + lookThrough : c.value || 'free', want = ['free', 'front', 'right', 'top', ...S.objects.filter(o => o.kind === 'camera').map(o => 'c' + o.id)]; if (c.dataset.k !== want + S.objects.filter(o => o.kind === 'camera').map(o => o.name)) { c.dataset.k = want + S.objects.filter(o => o.kind === 'camera').map(o => o.name); c.textContent = ''; c.append(...want.map(k => el('option', { value: k, textContent: { free: 'Free view', front: 'Front', right: 'Right side', top: 'Top' }[k] ?? byId(+k.slice(1)).name }))) } c.value = want.includes(v) ? v : 'free' }
$('cam').onchange = e => { const k = e.target.value; lookThrough = k[0] === 'c' ? +k.slice(1) : 0; const a = { front: [0, .08], right: [Math.PI / 2, .08], top: [0, 1.55] }[k]; if (a) { [cam.yaw, cam.pitch] = a; fit(0) } dirty = true };
$('title').onchange = e => run({ op: 'scene', name: e.target.value || 'Untitled' });

// ── Timeline ──────────────────────────────────────────────────────────────────────────────
const times = o => { const m = new Map; for (const [ch, ks] of Object.entries(o.tracks ?? {})) for (const [a, v, e] of ks) { const k = r3(a); m.has(k) || m.set(k, []); m.get(k).push([ch, a, v, e]) } return m };
const pct = x => clamp(x / S.length, 0, 1) * 100 + '%';
function timeline() {
  const box = $('rows'), top = box.scrollTop; box.textContent = ''; const step = [.25, .5, 1, 2, 5, 10, 30, 60].find(s => S.length / s <= 8) ?? 120;
  const lane = el('div', { className: 'lane' }); for (let x = 0; x <= S.length + 1e-6; x += step) { const m = el('em', { textContent: r3(x) + 's' }); m.style.left = pct(x); lane.append(m) }
  const ruler = el('div', { className: 'tr', id: 'ruler' }, el('span'), lane); box.append(ruler); scrub(lane);
  for (const [n, at] of S.beats ?? []) { const m = el('em', { className: 'beat', textContent: n, title: `${n}, ${r3(at)}s` }); m.style.left = 100 * at / S.length + '%'; lane.append(m) }
  S.objects.filter(o => o.tracks || o.pins || o.id === sel).forEach(o => { const l = el('div', { className: 'lane' }), r = el('div', { className: 'tr' + (o.id === sel ? ' on' : '') }, el('span', { textContent: o.name, onclick: () => select(o.id) }), l); for (const q of o.pins ?? []) { const b = el('button', { className: 'pin', title: `${o.name} is pinned from ${r3(q[0])}s to ${r3(q[1])}s. Delete lets go.` }), a = r3(q[0]); b.setAttribute('aria-label', b.title); b.style.left = pct(q[0]); b.style.width = `max(6px, ${clamp((q[1] - q[0]) / S.length, 0, 1) * 100}%)`; if (keyPick?.id === o.id && keyPick.pin === a) b.classList.add('pick'); b.onclick = () => { sel = o.id; keyPick = { id: o.id, pin: a, end: q[1] }; goTo(q[0]); panels(); dirty = true }; l.append(b) } for (const [k, list] of times(o)) { const b = el('button', { title: `${o.name}, ${k}s` }); b.setAttribute('aria-label', `Key on ${o.name} at ${k} seconds`); b.style.left = pct(k); if (keyPick?.id === o.id && keyPick.k === k) b.className = 'pick'; retime(b, l, o, k, list); l.append(b) } scrub(l); box.append(r) });
  const h = el('div', { id: 'head' }); box.append(h); box.scrollTop = top; playhead();
}
function playhead() { const l = document.querySelector('#ruler .lane'), h = $('head'); if (h && l) { h.style.left = l.offsetLeft + l.offsetWidth * clamp(t / S.length, 0, 1) + 'px'; h.style.height = $('rows').scrollHeight + 'px' } $('now').textContent = t.toFixed(2) + 's' }
const timeAt = (l, x) => { const b = l.getBoundingClientRect(); return clamp((x - b.left) / b.width, 0, 1) * S.length };
function goTo(x) { t = clamp(x, 0, S.length); dirty = true; playhead(); curves(); if (tab === 'object' && !playing) objectTab() }
function scrub(l) { l.onpointerdown = e => { if (e.target !== l) return; l.setPointerCapture(e.pointerId); play(false); goTo(Math.round(timeAt(l, e.clientX) * 60) / 60); l.onpointermove = q => goTo(Math.round(timeAt(l, q.clientX) * 60) / 60); l.onpointerup = l.onpointercancel = () => l.onpointermove = null } }
function retime(b, l, o, k, list) {
  b.onclick = e => e.stopPropagation();
  b.onpointerdown = e => {
    e.stopPropagation(); b.setPointerCapture(e.pointerId); let to = k, moved = false;
    b.onpointermove = q => { const x = Math.round(timeAt(l, q.clientX) * 20) / 20; if (Math.abs(q.clientX - e.clientX) > 3) moved = true; if (moved) { to = x; b.style.left = pct(to); goTo(to) } };
    b.onpointerup = () => { b.onpointermove = null; if (moved && to !== k) { const c = list.flatMap(([ch, a]) => ({ op: 'unkey', object: o.id, channel: ch, time: a })).concat(list.map(([ch, , v, ez]) => ({ op: 'key', object: o.id, channel: ch, time: to, value: v, ease: ez }))); keyPick = { id: o.id, k: r3(to) }; sel = o.id; run(c) } else { sel = o.id; keyPick = { id: o.id, k, list }; $('ease').value = list[0][3] ?? 'smooth'; goTo(k); panels(); dirty = true } };
  };
}

// ── Curves ────────────────────────────────────────────────────────────────────────────────
const CH = ['pos.x', 'pos.y', 'pos.z', 'turn.x', 'turn.y', 'turn.z', 'scale.x', 'scale.y', 'scale.z', 'fov', 'glow'], CHC = ['#e5484d', '#2f9e58', '#3a72e0']; let curvesOn = false, shown = null, cvDrag = null, cvBox = null;
$('curvesbtn').onclick = () => { curvesOn = !curvesOn; $('curvesbtn').setAttribute('aria-pressed', curvesOn); $('curves').hidden = !curvesOn; $('rows').hidden = curvesOn; $('time').classList.toggle('tall', curvesOn); shown = null; panels(); dirty = true };
const cvColor = c => CHC[CH.indexOf(c) % 3];
function curves() {
  if (!curvesOn) return; const o = byId(sel), have = Object.keys(o?.tracks ?? {}), box = $('pickch');
  // Start with whichever of place, turn or size moves; numbers of one kind share a scale.
  if (!shown || shown.id !== sel) shown = { id: sel, on: new Set(have.filter(c => c.split('.')[0] === have[0]?.split('.')[0])) };
  box.textContent = ''; if (!have.length) box.append(el('p', { className: 'empty', textContent: o ? 'No keys yet.' : 'Select something.' }));
  for (const c of have) { const i = el('i'); i.style.background = cvColor(c); const b = el('button', { onclick: () => { shown.on.has(c) ? shown.on.delete(c) : shown.on.add(c); curves() } }, i, c); b.setAttribute('aria-pressed', shown.on.has(c)); box.append(b) }
  const cv = $('cv'), d = Math.min(devicePixelRatio || 1, 2), w = cv.clientWidth, h = cv.clientHeight; if (!w) return; cv.width = w * d; cv.height = h * d; const g = cv.getContext('2d'); g.scale(d, d); const css = getComputedStyle(document.documentElement), ink = getComputedStyle(cv).color;
  const list = have.filter(c => shown.on.has(c)).map(c => ({ c, keys: o.tracks[c], line: Core.curve(sel, CH.indexOf(c), 0, S.length, Math.min(600, w)) }));
  if (!cvDrag) { let lo = Infinity, hi = -Infinity; for (const x of list) for (const v of x.line) { lo = Math.min(lo, v); hi = Math.max(hi, v) } if (!(hi > lo)) { lo = (lo === Infinity ? 0 : lo) - .5; hi = lo + 1 } const m = (hi - lo) * .14; cvBox = { lo: lo - m, hi: hi + m } }
  const X = a => 8 + a / S.length * (w - 22), Y = v => h - 6 - (v - cvBox.lo) / (cvBox.hi - cvBox.lo) * (h - 12); cvBox.X = X; cvBox.Y = Y; cvBox.w = w; cvBox.h = h;
  g.font = '11px system-ui, sans-serif'; g.fillStyle = ink; g.strokeStyle = ink; g.lineWidth = 1; const step = 10 ** Math.floor(Math.log10((cvBox.hi - cvBox.lo) / 2)), gap = (cvBox.hi - cvBox.lo) / step > 5 ? step * 2 : step;
  for (let v = Math.ceil(cvBox.lo / gap) * gap; v <= cvBox.hi; v += gap) { g.globalAlpha = .12; g.beginPath(); g.moveTo(0, Y(v)); g.lineTo(w, Y(v)); g.stroke(); g.globalAlpha = .6; g.fillText(+v.toFixed(3), 10, Y(v) - 3) }
  g.globalAlpha = 1; for (const x of list) { g.strokeStyle = cvColor(x.c); g.lineWidth = 2; g.beginPath(); x.line.forEach((v, i) => g.lineTo(X(i / (x.line.length - 1) * S.length), Y(v))); g.stroke() }
  for (const x of list) for (const [a, v] of x.keys) { const on = keyPick?.k === r3(a) && keyPick.id === sel; g.fillStyle = on ? css.getPropertyValue('--hot') : cvColor(x.c); g.beginPath(); g.arc(X(a), Y(v), on ? 5.5 : 4.5, 0, 7); g.fill() }
  g.fillStyle = css.getPropertyValue('--hot'); g.fillRect(X(t) - 1, 0, 2, h); cvBox.list = list;
}
const cvAt = e => { const b = $('cv').getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top] }, cvTime = x => clamp((x - 8) / (cvBox.w - 22), 0, 1) * S.length, cvVal = y => cvBox.lo + (cvBox.h - 6 - y) / (cvBox.h - 12) * (cvBox.hi - cvBox.lo);
$('cv').onpointerdown = e => {
  if (!cvBox?.list) return; const [x, y] = cvAt(e); $('cv').setPointerCapture(e.pointerId); play(false); let best = 14, hit = null; for (const q of cvBox.list) for (const k of q.keys) { const d = Math.hypot(cvBox.X(k[0]) - x, cvBox.Y(k[1]) - y); if (d < best) { best = d; hit = { c: q.c, k } } }
  if (hit) { cvDrag = { ...hit, group: ++group, x, y, moved: false }; keyPick = { id: sel, k: r3(hit.k[0]) }; $('ease').value = hit.k[2] ?? 'smooth'; goTo(hit.k[0]); panels() } else { cvDrag = { scrub: true }; goTo(Math.round(cvTime(x) * 60) / 60) } };
$('cv').onpointermove = e => { if (!cvDrag) return; const [x, y] = cvAt(e); if (cvDrag.scrub) return goTo(Math.round(cvTime(x) * 60) / 60); if (!cvDrag.moved && Math.hypot(x - cvDrag.x, y - cvDrag.y) < 3) return; cvDrag.moved = true;
  // Shift keeps the time, so only the value changes.
  const [a, , ez] = cvDrag.k, at = e.shiftKey ? r3(a) : r3(Math.round(cvTime(x) * 60) / 60), v = r3(cvVal(y)); keyPick = { id: sel, k: at }; run([{ op: 'unkey', object: sel, channel: cvDrag.c, time: a }, { op: 'key', object: sel, channel: cvDrag.c, time: at, value: v, ease: ez }], cvDrag.group); goTo(at) };
$('cv').onpointerup = $('cv').onpointercancel = () => { cvDrag = null; curves() };
const picked = () => keyPick?.k != null && times(byId(keyPick.id) ?? {}).get(keyPick.k);
function setKey() { if (!sel) return toast('Select something first.'); if (run({ op: 'key', object: sel, time: r3(t), ease: $('ease').value })) keyPick = { id: sel, k: r3(t) }; panels() }
function delKey() { if (keyPick?.pin != null) { if (run({ op: 'unpin', object: keyPick.id, from: keyPick.pin, to: keyPick.end })) keyPick = null; return panels() } const l = picked(); if (l && run(l.map(([ch, a]) => ({ op: 'unkey', object: keyPick.id, channel: ch, time: a })))) keyPick = null; panels() }
$('setkey').onclick = setKey; $('delkey').onclick = delKey;
$('ease').onchange = () => { const l = picked(); if (l) run(l.map(([ch, a, v]) => ({ op: 'key', object: keyPick.id, channel: ch, time: a, value: v, ease: $('ease').value }))) };
$('len').onchange = e => run({ op: 'scene', length: +e.target.value || 5 });
function play(on = !playing) { playing = on; $('play').innerHTML = `<svg class="i" viewBox="0 0 24 24" style="fill:currentColor"><path d="${on ? 'M7 5h3v14H7zM14 5h3v14h-3z' : 'M7 5v14l11-7z'}"/></svg>`; $('play').setAttribute('aria-label', on ? 'Pause' : 'Play'); if (on && t >= S.length - .01) t = 0; dirty = true; if (!on) panels() }
$('play').onclick = () => play();

// ── Tools ─────────────────────────────────────────────────────────────────────────────────
const I = { box: 'M12 3 4 7v10l8 4 8-4V7zM4 7l8 4 8-4M12 11v10', ball: 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16M5 9.5c4 3 10 3 14 0', cylinder: 'M6 6v12c0 3 12 3 12 0V6M6 6c0 3 12 3 12 0S6 3 6 6', cone: 'M12 3 5 18c0 3 14 3 14 0z', pyramid: 'M12 4 4 17l7 4 9-5zM12 4l-1 17', wedge: 'M4 19V8l16 11zM4 8l4-3 13 11-1 3', roof: 'M4 18 9 7l5 11zM9 7l7-2 5 10-7 3', ring: 'M12 5c-5 0-9 3-9 7s4 7 9 7 9-3 9-7-4-7-9-7M12 10c-2 0-3 1-3 2s1 2 3 2 3-1 3-2-1-2-3-2', pill: 'M8 9a4 4 0 0 1 8 0v6a4 4 0 0 1-8 0z', dome: 'M4 16a8 9 0 0 1 16 0c0 3-16 3-16 0', gem: 'M8 5h8l4 5-8 10L4 10zM4 10h16', star: 'm12 3 2.7 5.8 6.3.7-4.700 4.200 1.300 6.300L12 16.900 6.400 20l1.300-6.300L3 9.500l6.300-.7z', tube: 'M6 6v12c0 3 12 3 12 0V6M6 6c0 3 12 3 12 0S6 3 6 6M9.500 6c0 1 5 1 5 0s-5-1-5 0', heart: 'M12 20C5 15 3 12 3 9a4.500 4.500 0 0 1 9-1.500A4.500 4.500 0 0 1 21 9c0 3-2 6-9 11', lamp: 'M9 17a6.500 6.500 0 1 1 6 0v2H9zM10 22h4', group: 'M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4', camera: 'M3 8h11v9H3zM14 11l6-3v9l-6-3', face: 'M4 8l8-4 8 4-8 4zM12 12v8M9 17l3 3 3-3', move: 'M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3', turn: 'M19 8a8 8 0 1 0 1 6M20 3v5h-5', size: 'M4 14v6h6M20 10V4h-6M4 20 20 4' };
const icon = k => `<svg class="i" viewBox="0 0 24 24"><path d="${I[k]}"/></svg>`, CHEER = ['#ff5a3c', '#f7c948', '#3a7fdc', '#5ab04f', '#f48fb1', '#a67ee4', '#5ccde0'];
$('shapes').append(...[...SHAPES, 'lamp', 'group', 'camera'].map(k => { const b = el('button', { title: `Add ${k}`, innerHTML: icon(k), onclick: () => add(k) }); b.setAttribute('aria-label', `Add ${k}`); return b }));
function add(k) {
  const c = { op: 'add', shape: k };
  if (k === 'camera') Object.assign(c, { pos: view.eye.map(r3), turn: [r3(Math.asin(clamp(view.f[1], -1, 1)) / RAD), r3(Math.atan2(-view.f[0], -view.f[2]) / RAD), 0] }); else { if (k !== 'group' && k !== 'lamp') c.color = CHEER[S.objects.length % CHEER.length]; if (k === 'lamp') c.pos = [r3(cam.at[0]), r3(cam.at[1] + 1.2), r3(cam.at[2] + .6)]; else c.on = 'ground' }
  if (run(c)) { const o = S.objects.at(-1); select(o.id) }
}
const copySel = () => { if (sel && run({ op: 'copy', object: sel, next_to: sel })) select(S.objects.filter(o => (o.parent ?? 0) === (byId(sel).parent ?? 0)).at(-1).id) }, del = () => { if (sel && run({ op: 'delete', object: sel })) select(0) };
$('modes').append(...[['move', 'Move (W)'], ['turn', 'Turn (E)'], ['size', 'Size (R)'], ['face', 'Faces (Q): click a face, then drag its arrow']].map(([k, n]) => { const b = el('button', { title: n, innerHTML: icon(k), onclick: () => setMode(k) }); b.dataset.k = k; b.setAttribute('aria-label', n); return b }));
function setMode(k) { mode = k; if (k !== 'face') face = null; if (k === 'face' && sel) openTab('object');[...$('modes').children].forEach(b => b.setAttribute('aria-pressed', b.dataset.k === k)); dirty = true }
$('undo').onclick = () => back(); $('redo').onclick = forth;
$('new').onclick = () => { if (link) { run(S.objects.filter(o => !o.parent).map(o => ({ op: 'delete', object: o.id }))); return } Core.tool('file', { action: 'new' }); t = 0; changed(); toast('New scene. Undo brings the old one back.') };
const liveImport = 'This scene is live. Ask your agent to load the file on the server.';
async function openScene(file, rewind = false) {
  if (!file) return;
  if (link) return toast(liveImport);
  let r;
  try { r = Core.load(await file.text()) } catch { return toast('Could not open this file.') }
  toast(r.msg);
  if (r.ok) { if (rewind) t = 0; changed(); fit(0) }
}
$('open').onclick = () => link ? toast(liveImport) : $('file').click();
$('file').onchange = e => { openScene(e.target.files[0], true); e.target.value = '' };
addEventListener('dragover', e => e.preventDefault());
addEventListener('drop', e => { e.preventDefault(); openScene(e.dataTransfer?.files[0]) });
const fileName = () => S.name.replace(/[^\w -]/g, '') || 'scene';
function keep(filename, blob, said) {
  if (!blob) return toast('Could not create the download.');
  const href = URL.createObjectURL(blob);
  el('a', { href, download: filename }).click();
  setTimeout(() => URL.revokeObjectURL(href), 60000);
  toast(said);
}
// Draws at a fixed size with no handles, whatever the window is.
let film = null; const clean = async (w, h, f) => { const was = [sel, t, playing]; film = [w, h]; sel = 0; playing = false; try { return await f() } finally { film = null; [sel, t] = was; playing = false; play(false); panels(); dirty = true } };
const EXPORT = {
  glb: async () => { const f = fileName() + '.glb', r = Core.tool('file', { action: 'export', path: f, ...(sel ? { object: sel } : {}) }); if (!r.bytes) return toast(r.text); await keep(f, new Blob([r.bytes], { type: 'model/gltf-binary' }), r.text) },
  png: () => clean(1920, 1080, async () => { draw(); const blob = await new Promise(r => $('gl').toBlob(r, 'image/png')); await keep(fileName() + '.png', blob, 'Saved a 1920 by 1080 picture.') }),
  video: () => clean(1280, 720, async () => {
    const type = ['video/mp4;codecs=avc1.42E01F', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm'].find(x => window.MediaRecorder?.isTypeSupported(x)); if (!type) return toast("This browser can't record video.");
    const stream = $('gl').captureStream(0), track = stream.getVideoTracks()[0], rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 12e6 }), parts = [], done = new Promise(r => rec.onstop = r); rec.ondataavailable = e => e.data.size && parts.push(e.data); let stop = false; const esc = e => { if (e.key === 'Escape') stop = true }; addEventListener('keydown', esc);
    // Recorders stamp frames by the clock, so the scene plays at its real speed while it records.
    t = 0; draw(); track.requestFrame(); rec.start(); const from = performance.now(); let shown = 0;
    for (;;) { await new Promise(requestAnimationFrame); const x = (performance.now() - from) / 1000; if (stop || x >= S.length) break; t = Math.floor(x * 60) / 60; playhead(); if (x - shown > .5 || !shown) { shown = x; toast(`Recording ${Math.ceil(S.length - x)}s left. Escape stops.`) } draw(); track.requestFrame() }
    removeEventListener('keydown', esc); rec.stop(); await done; track.stop(); if (stop) return toast('Stopped recording.'); const mp4 = type.includes('mp4'); await keep(fileName() + (mp4 ? '.mp4' : '.webm'), new Blob(parts, { type: type.split(';')[0] }), 'Saved the video.');
  }),
};
$('export').onchange = async e => { const k = e.target.value; e.target.value = ''; if (k && !film) await EXPORT[k]() };
$('save').onclick = () => keep(fileName() + '.skit', new Blob([Core.save()], { type: 'application/json' }), 'Scene download requested.');
addEventListener('keydown', e => {
  if (/INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && e.target.type !== 'checkbox' && e.target.type !== 'range') return; const c = e.ctrlKey || e.metaKey, k = e.key.toLowerCase();
  const m = c ? { z: () => e.shiftKey ? forth() : back(), y: forth, d: copySel, s: () => $('save').click() } : { w: () => setMode('move'), e: () => setMode('turn'), r: () => setMode('size'), q: () => setMode('face'), k: setKey, c: () => $('curvesbtn').click(), f: () => fit(sel), delete: () => keyPick ? delKey() : del(), backspace: () => keyPick ? delKey() : del(), ' ': () => play(), escape: () => select(0), arrowleft: () => goTo(t - 1 / 30), arrowright: () => goTo(t + 1 / 30), home: () => goTo(0) };
  if (k === ' ' && (e.target.tagName === 'BUTTON' || e.target.type === 'checkbox')) return; if (m[k]) { e.preventDefault(); m[k]() }
});

// ── Start ─────────────────────────────────────────────────────────────────────────────────
async function boot() {
  const wasm = new Response(unpack(SKIT_WASM), { headers: { 'Content-Type': 'application/wasm' } });
  window.SKIT_WASM = null;
  const loading = WebAssembly.instantiateStreaming(wasm, {});
  const body = await liveState();
  const { instance } = await loading;
  Core = openCore(instance.exports);
  const live = body && Core.mirror(body) ? JSON.parse(body) : null;
  let fresh = false;
  if (!live) {
    $('storage').hidden = false;
    $('autosave').checked = false;
    try {
      const saved = localStorage.getItem(storageKey);
      if (saved) {
        $('autosave').checked = Core.load(saved).ok;
        $('storage-help').textContent = $('autosave').checked
          ? 'Turn off to remove the browser copy.'
          : 'Could not restore the browser copy. Open a saved .skit file.';
      }
    } catch {
      $('storage-help').textContent = 'Browser storage unavailable. Use Save to keep a file.';
    }
    if (!$('autosave').checked && window.SKIT_START) {
      const demo = window.SKIT_START;
      const initial = demo.gzip ? await new Response(unpack(demo.gzip)).text() : demo;
      fresh = !!Core.mirror(initial);
    }
  }
  window.SKIT_START = null;
  window.skit = { Core, run: c => run(c), get state() { return S }, frameTimes: () => [...spent], go: goTo, play, select, setMode, fit, cam, redraw: () => dirty = true };
  S = live ?? Core.state(); S.soft = S.objects.some(o => o.skin);
  if (fresh) { const c = S.objects.find(o => o.kind === 'camera'); if (c) { lookThrough = c.id; t = 3 } }
  setup(); setMode('move'); openTab('scene'); fit(0);
  new ResizeObserver(() => { dirty = true; playhead() }).observe($('view'));
  if (live) connect(live);
  requestAnimationFrame(tick);
}
async function start() {
  $('app').inert = true;
  try { await boot(); $('app').inert = false }
  catch (err) { $('hint').textContent = 'Could not start Skit. ' + err.message; console.error(err) }
}
if (!gl) $('hint').textContent = 'This browser has no WebGL 2, so the 3D view cannot show.'; else start();
