// 3D corridor viewer. Bundled separately (ui/dist/vendor/corridor3d.js) and loaded only when the 3D tab is opened.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const COL = { Critical: 0xd62f2f, Major: 0xf58c1e, Minor: 0xe6b800, Advisory: 0x3a8fd9 };
const R = 6378137;
const merc = (lat, lon) => [R * lon * Math.PI / 180, R * Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360))];
const lonTile = (lon, z) => (lon + 180) / 360 * 2 ** z;
const latTile = (lat, z) => (1 - Math.log(Math.tan(lat * Math.PI / 180) + 1 / Math.cos(lat * Math.PI / 180)) / Math.PI) / 2 * 2 ** z;
const tileLon = (x, z) => x / 2 ** z * 360 - 180;
const tileLat = (y, z) => Math.atan(Math.sinh(Math.PI * (1 - 2 * y / 2 ** z))) * 180 / Math.PI;

function label(text, bg = "#14213d") {
  const c = document.createElement("canvas"); c.width = 256; c.height = 64; const g = c.getContext("2d");
  g.fillStyle = bg; g.globalAlpha = .85; g.beginPath(); g.roundRect(4, 8, 248, 48, 14); g.fill(); g.globalAlpha = 1;
  g.fillStyle = "#fff"; g.font = "bold 30px system-ui,sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(text, 128, 33);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false, transparent: true })); s.renderOrder = 10; return s;
}

export function createCorridor(el, D, opts = {}) {
  const onPick = opts.onPick || (() => {});
  const W = () => el.clientWidth, H = () => el.clientHeight;
  const renderer = new THREE.WebGLRenderer({ antialias: true }); renderer.setPixelRatio(Math.min(2, devicePixelRatio)); renderer.setSize(W(), H()); el.appendChild(renderer.domElement);
  const scene = new THREE.Scene(); scene.background = new THREE.Color(0x9ec5e8); scene.fog = new THREE.Fog(0x9ec5e8, 4000, 60000);
  const cam = new THREE.PerspectiveCamera(50, W() / H(), 2, 200000);
  scene.add(new THREE.HemisphereLight(0xffffff, 0x556b3a, 1.1)); const sun = new THREE.DirectionalLight(0xffffff, 1.2); sun.position.set(-3000, 5000, 2000); scene.add(sun);

  // local metric frame: x east, z south, origin at the first station
  const A = D.alignment, [ox, oy] = merc(A[0][0], A[0][1]), k = Math.cos(A[0][0] * Math.PI / 180);
  const P = (lat, lon, y = 0) => { const [mx, my] = merc(lat, lon); return new THREE.Vector3((mx - ox) * k, y, -(my - oy) * k) };
  const pts = A.map(a => P(a[0], a[1])); const chs = A.map(a => a[2]);
  const bounds = new THREE.Box3().setFromPoints(pts); const size = bounds.getSize(new THREE.Vector3()), ctr = bounds.getCenter(new THREE.Vector3());
  const span = Math.max(size.x, size.z, 800);

  // ground (flat plane; satellite imagery draped on it when the tile server allows cross-origin use)
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(span * 4, span * 4), new THREE.MeshLambertMaterial({ color: 0x6f8f4e })); ground.rotation.x = -Math.PI / 2; ground.position.set(ctr.x, -0.5, ctr.z); scene.add(ground);
  const grid = new THREE.GridHelper(span * 4, 40, 0x4f6b35, 0x5d7a40); grid.position.set(ctr.x, -0.4, ctr.z); grid.material.opacity = .35; grid.material.transparent = true; scene.add(grid);
  let texNote = "flat ground (satellite texture unavailable)";
  (async () => {
    try {
      const lat = D.bounds.map(b => b[0]), lon = D.bounds.map(b => b[1]); let z = 15;
      const pad = 0.25, dl = (Math.max(...lon) - Math.min(...lon)) * pad + .004, da = (Math.max(...lat) - Math.min(...lat)) * pad + .004;
      const w = Math.min(...lon) - dl, e = Math.max(...lon) + dl, s = Math.min(...lat) - da, n = Math.max(...lat) + da;
      while (z > 8 && (Math.floor(lonTile(e, z)) - Math.floor(lonTile(w, z)) + 1) * (Math.floor(latTile(s, z)) - Math.floor(latTile(n, z)) + 1) > 36) z--;
      const x0 = Math.floor(lonTile(w, z)), x1 = Math.floor(lonTile(e, z)), y0 = Math.floor(latTile(n, z)), y1 = Math.floor(latTile(s, z)), T = 256;
      const cv = document.createElement("canvas"); cv.width = (x1 - x0 + 1) * T; cv.height = (y1 - y0 + 1) * T; const g = cv.getContext("2d");
      await Promise.all(Array.from({ length: (x1 - x0 + 1) * (y1 - y0 + 1) }, (_, i) => new Promise((res, rej) => {
        const tx = x0 + i % (x1 - x0 + 1), ty = y0 + Math.floor(i / (x1 - x0 + 1)); const im = new Image(); im.crossOrigin = "anonymous";
        im.onload = () => { g.drawImage(im, (tx - x0) * T, (ty - y0) * T); res() }; im.onerror = rej; im.src = `https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/${z}/${ty}/${tx}`;
      })));
      g.getImageData(0, 0, 1, 1);                                     // throws if the canvas is tainted
      const tw = tileLon(x0, z), te = tileLon(x1 + 1, z), tn = tileLat(y0, z), ts = tileLat(y1 + 1, z);
      const [m0x, m0y] = merc(tn, tw), [m1x, m1y] = merc(ts, te);
      const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
      const gw = (m1x - m0x) * k, gh = (m0y - m1y) * k; const gm = new THREE.Mesh(new THREE.PlaneGeometry(gw, gh), new THREE.MeshBasicMaterial({ map: tex }));
      gm.rotation.x = -Math.PI / 2; gm.position.set((m0x - ox) * k + gw / 2, -0.2, -((m0y + m1y) / 2 - oy) * k); scene.add(gm); grid.visible = false; texNote = "satellite imagery";
    } catch (e) { /* keep flat ground */ }
  })();

  // road ribbon built from the alignment; width is exaggerated so it is visible from the air
  let road = null, edges = null, exag = 10;
  const HALF = 11;                                                      // 2 x 7.5 m carriageway + 4.5 m median ~ 22 m
  const build = () => {
    if (road) { scene.remove(road); road.geometry.dispose(); scene.remove(edges); edges.geometry.dispose() }
    const pos = [], idx = [], ep = []; const hw = HALF * exag / 2;
    pts.forEach((p, i) => {
      const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)]; const t = new THREE.Vector3().subVectors(b, a).setY(0).normalize(); const nx = -t.z, nz = t.x;
      pos.push(p.x + nx * hw, 0.4, p.z + nz * hw, p.x - nx * hw, 0.4, p.z - nz * hw);
      if (i) { const j = i * 2; idx.push(j - 2, j - 1, j, j - 1, j + 1, j) }
    });
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
    road = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: 0x2f3440, side: THREE.DoubleSide, polygonOffset: true, polygonOffsetFactor: -2 })); scene.add(road);
    const c = new THREE.BufferGeometry().setFromPoints(pts.map(p => new THREE.Vector3(p.x, 0.9, p.z)));
    edges = new THREE.Line(c, new THREE.LineBasicMaterial({ color: 0xf58c1e })); scene.add(edges);
  };
  build();

  // chainage markers every km, structures/observation pins as beacons
  A.forEach((a, i) => { if (Math.round(a[2]) % 1000 === 0) { const s = label(`${Math.floor(a[2] / 1000)}+000`); s.position.set(pts[i].x, span * .018 + 25, pts[i].z); s.scale.set(span * .05, span * .0125, 1); scene.add(s) } });
  const pinObjs = [], beaconH = span * .03, bw = Math.max(6, span * .0016);
  const near = ch => { let b = 0, d = 1e18; chs.forEach((c, i) => { const q = Math.abs(c - ch); if (q < d) { d = q; b = i } }); return b };
  D.pins.forEach(p => {
    const i = near(p.ch_m), base = pts[i]; const m = new THREE.Mesh(new THREE.CylinderGeometry(bw, bw, beaconH, 10), new THREE.MeshLambertMaterial({ color: COL[p.sev] || 0x888888 }));
    m.position.set(base.x, beaconH / 2, base.z); m.userData = { pin: p }; scene.add(m);
    const top = new THREE.Mesh(new THREE.SphereGeometry(bw * 2.2, 16, 12), new THREE.MeshLambertMaterial({ color: COL[p.sev] || 0x888888 })); top.position.set(base.x, beaconH + bw, base.z); top.userData = { pin: p }; scene.add(top); pinObjs.push(m, top);
  });
  const setSev = on => pinObjs.forEach(o => o.visible = !!on[o.userData.pin.sev]);

  const controls = new OrbitControls(cam, renderer.domElement); controls.enableDamping = true; controls.maxPolarAngle = Math.PI / 2.02;
  const drive = { on: false, s: 0, speed: 60, view: "drive", playing: true };
  const overview = () => { controls.enabled = true; drive.on = false; cam.position.set(ctr.x - span * .15, span * .55, ctr.z + span * .65); controls.target.copy(ctr); controls.update() };
  overview();

  // drive-through: camera follows the alignment at eye height
  const cum = [0]; for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + pts[i].distanceTo(pts[i - 1])); const total = cum[cum.length - 1];
  const at = s => { s = Math.max(0, Math.min(total, s)); let i = 1; while (i < cum.length - 1 && cum[i] < s) i++; const t = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1); return { p: pts[i - 1].clone().lerp(pts[i], t), i } };
  const startDrive = (view = "drive") => { drive.on = true; drive.view = view; controls.enabled = false; drive.playing = true };
  const info = { ch: "" };

  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(); let downAt = null;
  renderer.domElement.addEventListener("pointerdown", e => { downAt = [e.clientX, e.clientY] });
  renderer.domElement.addEventListener("pointerup", e => {
    if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 4) return; const r = renderer.domElement.getBoundingClientRect();
    mouse.set((e.clientX - r.left) / r.width * 2 - 1, -(e.clientY - r.top) / r.height * 2 + 1); ray.setFromCamera(mouse, cam);
    const hit = ray.intersectObjects(pinObjs.filter(o => o.visible))[0]; if (hit) onPick(hit.object.userData.pin);
  });

  let raf = 0, last = performance.now(), alive = true;
  const loop = now => {
    if (!alive) return; raf = requestAnimationFrame(loop); const dt = Math.min(.1, (now - last) / 1000); last = now;
    if (drive.on) {
      if (drive.playing) { drive.s += drive.speed * dt; if (drive.s > total) drive.s = 0 }
      const { p, i } = at(drive.s), q = at(drive.s + (drive.view === "drive" ? 60 : 200)).p; info.ch = chs[i];
      if (drive.view === "drive") { cam.position.set(p.x, 3.2, p.z); cam.lookAt(q.x, 2.5, q.z) }
      else { const d = new THREE.Vector3().subVectors(q, p).setY(0).normalize(); cam.position.set(p.x - d.x * 180, 90, p.z - d.z * 180); cam.lookAt(q.x, 0, q.z) }
    } else controls.update();
    renderer.render(scene, cam);
  };
  raf = requestAnimationFrame(loop);
  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix() }); ro.observe(el);

  return {
    setSev, overview, startDrive, info, totalM: total,
    play: v => { drive.playing = v }, isPlaying: () => drive.playing, setSpeed: v => { drive.speed = v },
    setExag: v => { exag = v; build() }, seek: f => { drive.s = f * total }, progress: () => drive.s / total, driving: () => drive.on,
    texture: () => texNote,
    dispose: () => { alive = false; cancelAnimationFrame(raf); ro.disconnect(); controls.dispose(); renderer.dispose(); el.innerHTML = "" },
  };
}
window.Corridor3D = { createCorridor };
