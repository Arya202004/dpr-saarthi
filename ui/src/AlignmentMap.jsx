import { useState, useEffect, useRef } from "react";
import { LuMap, LuDownload, LuTriangleAlert, LuSearch, LuInfo } from "react-icons/lu";

const SEV = ["Critical", "Major", "Minor", "Advisory"];
const COL = { Critical: "#d62f2f", Major: "#f58c1e", Minor: "#e6b800", Advisory: "#3a8fd9" };
const TILES = {
  sat: { url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", attr: "Imagery © Esri, Maxar, Earthstar Geographics", max: 18 },
  street: { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", attr: "© OpenStreetMap contributors", max: 19 },
};

let leafletP = null;      // Leaflet is loaded only when the map tab is opened, so the rest of the app is unaffected
const loadLeaflet = () => leafletP ??= new Promise((res, rej) => {
  if (window.L) return res(window.L);
  const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "vendor/leaflet/leaflet.css"; document.head.appendChild(l);
  const s = document.createElement("script"); s.src = "vendor/leaflet/leaflet.js"; s.onload = () => res(window.L);
  s.onerror = () => { leafletP = null; rej(new Error("The map library could not be loaded.")) }; document.head.appendChild(s);
});

let c3P = null;
const load3d = () => c3P ??= new Promise((res, rej) => {
  if (window.Corridor3D) return res(window.Corridor3D);
  const s = document.createElement("script"); s.src = "vendor/corridor3d.js"; s.onload = () => res(window.Corridor3D);
  s.onerror = () => { c3P = null; rej(new Error("The 3D viewer could not be loaded.")) }; document.head.appendChild(s);
});

function View3D({ D, on, openPin }) {
  const el = useRef(), v = useRef(); const [err, setErr] = useState(""); const [mode, setMode] = useState("orbit"); const [playing, setPlaying] = useState(true); const [ex, setEx] = useState(10); const [spd, setSpd] = useState(60); const [ch, setCh] = useState(""); const [tex, setTex] = useState("");
  useEffect(() => {
    let dead = false;
    load3d().then(C => { if (dead || !el.current) return; try { v.current = C.createCorridor(el.current, D, { onPick: openPin }); v.current.setSev(on); setTimeout(() => setTex(v.current?.texture() || ""), 4000) } catch (e) { setErr("The 3D view could not start: " + String(e.message || e).slice(0, 120)) } }).catch(e => setErr(String(e.message || e)));
    const t = setInterval(() => { const x = v.current; if (x && x.driving()) setCh(fmtCh(x.info.ch || 0)) }, 300);
    return () => { dead = true; clearInterval(t); v.current?.dispose(); v.current = null };
  }, [D]);
  useEffect(() => { v.current?.setSev(on) }, [on]);
  const go = m => { setMode(m); const x = v.current; if (!x) return; x.setExag(m === "drive" ? 1 : ex); if (m === "orbit") x.overview(); else x.startDrive(m); setPlaying(true) };
  if (err) return <div className="disc" style={{ marginTop: 10 }}><LuTriangleAlert /> {err}</div>;
  return <div>
    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", margin: "0 0 10px" }}>
      <div className="fchips">{[["orbit", "Overview / orbit"], ["chase", "Fly along"], ["drive", "Drive-through"]].map(([k, l]) => <button key={k} className={"fchip" + (mode === k ? " on" : "")} onClick={() => go(k)}>{l}</button>)}</div>
      {mode !== "orbit" && <><button className="btn ghost sm" onClick={() => { v.current?.play(!playing); setPlaying(!playing) }}>{playing ? "Pause" : "Play"}</button>
        <label className="tiny muted">Speed <input type="range" min="20" max="400" value={spd} onChange={e => { setSpd(+e.target.value); v.current?.setSpeed(+e.target.value) }} /></label>
        <label className="tiny muted">Position <input type="range" min="0" max="1000" defaultValue="0" onChange={e => v.current?.seek(e.target.value / 1000)} /></label>
        {ch && <b className="tiny">Ch. {ch}</b>}</>}
      <span style={{ flex: 1 }} /><label className="tiny muted">Road width ×{ex} <input type="range" min="1" max="40" value={ex} onChange={e => { setEx(+e.target.value); v.current?.setExag(+e.target.value) }} /></label></div>
    <div ref={el} style={{ height: 540, borderRadius: 12, overflow: "hidden", border: "1px solid var(--line)", background: "#9ec5e8" }} />
    <div className="tiny muted" style={{ marginTop: 8, lineHeight: 1.6 }}>3D built from the surveyed alignment: drag to orbit, scroll to zoom, right-drag to pan; click a beacon to open the observation. Ground: {tex || "loading imagery…"}. The road width is exaggerated for visibility and there is no terrain elevation, so heights are indicative only.</div>
  </div>;
}

const chToM = q => { const m = String(q).trim().match(/^(?:ch\.?\s*)?(\d{1,3})\s*\+\s*(\d{1,3})$/i); return m ? +m[1] * 1000 + +m[2] : null };
const fmtCh = m => `${Math.floor(m / 1000)}+${String(Math.round(m % 1000)).padStart(3, "0")}`;

export default function AlignmentMap({ run, openFinding }) {
  const [D, setD] = useState(null); const [err, setErr] = useState(""); const [on, setOn] = useState({ Critical: true, Major: true, Minor: true, Advisory: true });
  const [dim, setDim] = useState("2d"); const [tile, setTile] = useState("sat"); const [q, setQ] = useState(""); const [msg, setMsg] = useState(""); const [ready, setReady] = useState(false);
  const el = useRef(), map = useRef(), pinL = useRef(), tileL = useRef(), flag = useRef();

  useEffect(() => { let live = true; fetch(`/api/runs/${run.id}/alignment`).then(r => r.json()).then(d => live && setD(d)).catch(() => live && setErr("Could not load the alignment.")); return () => { live = false } }, [run.id]);

  useEffect(() => {
    if (!D?.available || !el.current) return; let dead = false;
    loadLeaflet().then(L => {
      if (dead || !el.current) return;
      const m = L.map(el.current, { zoomControl: true, preferCanvas: true }); map.current = m;
      L.polyline(D.alignment.map(a => [a[0], a[1]]), { color: "#ffffff", weight: 7, opacity: .9 }).addTo(m);
      D.lines.forEach(l => L.polyline(l, { color: "#ffe9b0", weight: 1.5, opacity: .8 }).addTo(m));
      L.polyline(D.alignment.map(a => [a[0], a[1]]), { color: "#f08000", weight: 4 }).addTo(m);
      D.alignment.filter(a => Math.round(a[2]) % 1000 === 0).forEach(a => L.marker([a[0], a[1]], { interactive: false, icon: L.divIcon({ className: "", html: `<div style="background:#14213dcc;color:#fff;font:600 10px system-ui;padding:1px 5px;border-radius:6px;white-space:nowrap;transform:translate(6px,-14px)">${fmtCh(a[2])}</div>`, iconSize: [0, 0] }) }).addTo(m));
      m.fitBounds(D.bounds, { padding: [30, 30] }); pinL.current = L.layerGroup().addTo(m); setReady(true);
    }).catch(e => setErr(String(e.message || e)));
    return () => { dead = true; if (map.current) { map.current.remove(); map.current = null } setReady(false) };
  }, [D?.available]);

  useEffect(() => {
    if (!ready || !window.L) return; const L = window.L, m = map.current;
    if (tileL.current) m.removeLayer(tileL.current); const t = TILES[tile];
    tileL.current = L.tileLayer(t.url, { attribution: t.attr, maxZoom: t.max }).addTo(m); tileL.current.bringToBack();
  }, [ready, tile]);

  useEffect(() => {
    if (!ready || !window.L) return; const L = window.L; pinL.current.clearLayers();
    D.pins.filter(p => on[p.sev]).forEach(p => {
      const c = L.circleMarker([p.lat, p.lon], { radius: 8, color: "#fff", weight: 2, fillColor: COL[p.sev] || "#666", fillOpacity: 1 }).addTo(pinL.current);
      c.bindTooltip(`<b>${p.sev}</b> · ${p.ch}<br>${p.title.replace(/</g, "&lt;")}`, { direction: "top" });
      c.on("click", () => { const f = run.findings.find(x => x.id === p.id); if (f) openFinding(f) });
    });
  }, [ready, on, D]);

  const find = () => {
    const ch = chToM(q); if (ch == null) { setMsg("Enter a chainage like 120+400."); return }
    const A = D.alignment; if (ch < A[0][2] || ch > A[A.length - 1][2]) { setMsg(`Outside the surveyed alignment (${D.range_label[0]} to ${D.range_label[1]}).`); return }
    let i = A.findIndex(a => a[2] >= ch); if (i < 1) i = 1; const a = A[i - 1], b = A[i], t = b[2] === a[2] ? 0 : (ch - a[2]) / (b[2] - a[2]); const ll = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    setMsg(""); map.current.flyTo(ll, 16); const L = window.L; if (flag.current) map.current.removeLayer(flag.current); flag.current = L.marker(ll).addTo(map.current).bindPopup(`Chainage ${fmtCh(ch)}`).openPopup();
  };

  if (err) return <div className="disc" style={{ marginTop: 12 }}><LuTriangleAlert /> {err}</div>;
  if (!D) return <div className="muted" style={{ marginTop: 14 }}>Loading alignment…</div>;
  if (!D.available) return <div className="disc" style={{ marginTop: 12 }}><LuInfo /> <span>{D.reason || "Upload the alignment KMZ / KML under Supporting documents → “Alignment & curve data” to see it on the map."}</span></div>;
  const n = s => D.pins.filter(p => p.sev === s).length;
  return <div className="card" style={{ marginTop: 12 }}>
    <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
      <h3 style={{ margin: 0 }}><LuMap /> Alignment map <span className="muted tiny">{D.source} · {D.range_label[0]} → {D.range_label[1]}</span></h3><span style={{ flex: 1 }} />
      <div className="fchips"><button className={"fchip" + (dim === "2d" ? " on" : "")} onClick={() => { setDim("2d"); setTimeout(() => map.current?.invalidateSize(), 50) }}>2D map</button><button className={"fchip" + (dim === "3d" ? " on" : "")} onClick={() => setDim("3d")}>3D corridor</button></div>
      <a className="btn ghost sm" href={`/api/runs/${run.id}/observations.kmz`}><LuDownload /> Open in Google Earth (.kmz)</a></div>
    <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", margin: "12px 0" }}>
      <div className="fchips">{SEV.map(s => <button key={s} className={"fchip" + (on[s] ? " on" : "")} onClick={() => setOn({ ...on, [s]: !on[s] })}><span style={{ display: "inline-block", width: 10, height: 10, borderRadius: 9, background: COL[s], marginRight: 6 }} />{s}<b>{n(s)}</b></button>)}</div>
      <span style={{ flex: 1 }} />
      <div className="fchips" style={{ display: dim === "2d" ? "flex" : "none" }}><button className={"fchip" + (tile === "sat" ? " on" : "")} onClick={() => setTile("sat")}>Satellite</button><button className={"fchip" + (tile === "street" ? " on" : "")} onClick={() => setTile("street")}>Street</button></div>
      <form onSubmit={e => { e.preventDefault(); find() }} style={{ display: dim === "2d" ? "flex" : "none", gap: 6 }}><input value={q} onChange={e => setQ(e.target.value)} placeholder="Go to chainage, e.g. 120+400" style={{ width: 200 }} /><button className="btn sm" type="submit"><LuSearch /> Go</button></form></div>
    {msg && <div className="tiny" style={{ color: "var(--red)", marginBottom: 6 }}>{msg}</div>}
    {dim === "3d" && <View3D D={D} on={on} openPin={p => { const f = run.findings.find(x => x.id === p.id); if (f) openFinding(f) }} />}
    <div ref={el} style={{ display: dim === "2d" ? "block" : "none", height: 540, borderRadius: 12, overflow: "hidden", border: "1px solid var(--line)", background: "#e8edf7" }} />
    <div className="tiny muted" style={{ marginTop: 8, lineHeight: 1.6, display: dim === "2d" ? "block" : "none" }}>Click a pin to open the observation and its evidence. {D.pins.length} of {D.total} observations carry a chainage inside the surveyed alignment and are shown; the other {D.total - D.pins.length} are not tied to a location. Only map tiles are requested from third-party servers; your documents stay on this server.</div>
  </div>;
}
