import { useState, useEffect, useMemo } from "react";
import { LuDownload, LuTriangleAlert, LuCheck, LuX } from "react-icons/lu";

const STC = { "Consistent": "#12a36b", "Chainage differs": "#e5384d", "Not in all documents": "#e08a00" };
const get = u => fetch(u, { headers: (() => { try { const o = JSON.parse(localStorage.getItem("officer") || "null"); return o ? { "X-Officer": o.id, "X-Officer-Name": encodeURIComponent(o.name) } : {} } catch { return {} } })() }).then(r => r.json());
const tile = (n, l, c) => <div className="stat" key={l}><b style={{ color: c }}>{n}</b><span>{l}</span></div>;

export function StructuresTab({ run }) {
  const [D, setD] = useState(null); const [err, setErr] = useState(""); const [st, setSt] = useState("All"); const [ty, setTy] = useState("All");
  useEffect(() => { get(`/api/runs/${run.id}/structures`).then(d => d.error ? setErr(d.error) : setD(d)).catch(() => setErr("Could not load the structures register.")) }, [run.id]);
  const rows = useMemo(() => D ? D.structures.filter(s => (st === "All" || s.status === st) && (ty === "All" || s.type === ty)) : [], [D, st, ty]);
  if (err) return <div className="disc" style={{ marginTop: 12 }}><LuTriangleAlert /> {err}</div>;
  if (!D) return <div className="muted" style={{ marginTop: 14 }}>Building the structures register…</div>;
  if (!D.structures.length) return <div className="disc" style={{ marginTop: 12 }}>No structures with chainages were found in the uploaded documents. Add the structures schedule under Supporting documents to populate this register.</div>;
  const csv = () => {
    const q = v => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const t = [["Chainage", "Type", "Status", "Note", "Sources"].map(q).join(",")].concat(D.structures.map(s => [s.chainage, s.type, s.status, s.note, s.sources.map(x => `${x.doc} p.${x.page} @ ${x.chainage}`).join("; ")].map(q).join(",")));
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob(["﻿" + t.join("\n")], { type: "text/csv" })); a.download = `structures_register_${run.id}.csv`; a.click();
  };
  const S = D.summary;
  return <div className="card" style={{ marginTop: 12 }}>
    <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}><h3 style={{ margin: 0 }}>Structures register <span className="muted tiny">by chainage · compared across {D.documents.length} document{D.documents.length === 1 ? "" : "s"}</span></h3><span style={{ flex: 1 }} /><button className="btn ghost sm" onClick={csv}><LuDownload /> Download CSV</button></div>
    <div className="stats" style={{ display: "flex", gap: 14, margin: "12px 0", flexWrap: "wrap" }}>{[tile(S.total, "Structures", "var(--tx)"), tile(S.consistent, "Consistent", STC.Consistent), tile(S.differs, "Chainage differs", STC["Chainage differs"]), tile(S.partial, "Not in all documents", STC["Not in all documents"])]}</div>
    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 10 }}>
      <div className="fchips">{["All", "Consistent", "Chainage differs", "Not in all documents"].map(k => <button key={k} className={"fchip" + (st === k ? " on" : "")} onClick={() => setSt(k)}>{k}</button>)}</div>
      <div className="fchips">{["All", ...Object.keys(D.by_type)].map(k => <button key={k} className={"fchip" + (ty === k ? " on" : "")} onClick={() => setTy(k)}>{k}{k !== "All" && <b>{D.by_type[k]}</b>}</button>)}</div></div>
    <div style={{ overflowX: "auto" }}><table className="tbl" style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
      <thead><tr style={{ textAlign: "left", borderBottom: "2px solid var(--line)" }}><th style={{ padding: 6 }}>Chainage</th><th>Type</th><th>Status</th><th>Where it appears</th></tr></thead>
      <tbody>{rows.map((s, i) => <tr key={i} style={{ borderBottom: "1px solid var(--line)", verticalAlign: "top" }}>
        <td style={{ padding: 6, whiteSpace: "nowrap", fontWeight: 700 }}>{s.chainage}</td><td style={{ textTransform: "capitalize" }}>{s.type}</td>
        <td><span style={{ color: STC[s.status], fontWeight: 700 }}>{s.status}</span>{s.note && <div className="tiny muted">{s.note}</div>}</td>
        <td className="tiny">{s.sources.map((x, j) => <div key={j}>{x.doc} · p.{x.page} · {x.chainage}</div>)}</td></tr>)}</tbody></table></div>
    <div className="tiny muted" style={{ marginTop: 8 }}>Structures are read from tables that carry a chainage. Entries within 250 m of each other, of the same type, in different documents are treated as the same structure. For the officer to verify.</div>
  </div>;
}

export function QualityTab({ run }) {
  const [Q, setQ] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { get(`/api/runs/${run.id}/quality`).then(d => d.error ? setErr(d.error) : setQ(d)).catch(() => setErr("Could not load.")) }, [run.id, run.findings]);
  if (err) return <div className="disc" style={{ marginTop: 12 }}><LuTriangleAlert /> {err}</div>;
  if (!Q) return <div className="muted" style={{ marginTop: 14 }}>Loading…</div>;
  const d = Q.decisions, B = Q.benchmark;
  return <div className="card" style={{ marginTop: 12 }}>
    <h3 style={{ margin: 0 }}>Review quality <span className="muted tiny">how well-founded these observations are</span></h3>
    <div className="stats" style={{ display: "flex", gap: 14, margin: "12px 0", flexWrap: "wrap" }}>{[tile(Q.total, "Observations", "var(--tx)"), tile(Q.evidence_rate + "%", "Linked to evidence", "#12a36b"), tile(Q.confidence.high, "High confidence", "#12a36b"), tile(Q.confidence.medium, "Medium", "#e08a00"), tile(Q.confidence.low, "Low", "#e5384d")]}</div>
    <div className="tiny" style={{ marginBottom: 6 }}><b>Officer decisions:</b> {d.accept} accepted · {d.dismiss} dismissed · {d.pending} awaiting{Q.officer_precision != null && <> — <b>{Q.officer_precision}%</b> of decided observations were accepted as valid</>}</div>
    {B && <div style={{ marginTop: 16 }}>
      <h4 style={{ margin: "0 0 4px" }}>Benchmark on the sample DPR: {B.found} of {B.total} planted defects found</h4>
      <div className="tiny muted" style={{ marginBottom: 8 }}>The sample DPR contains {B.total} deliberate inconsistencies, so this can be scored exactly. It is a small, self-made check, not a statistical accuracy claim; misses are shown as they are.</div>
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}><tbody>{B.rows.map((r, i) => <tr key={i} style={{ borderBottom: "1px solid var(--line)", verticalAlign: "top" }}>
        <td style={{ padding: 6, width: 26, color: r.found ? "#12a36b" : "#e5384d" }}>{r.found ? <LuCheck /> : <LuX />}</td><td>{r.defect}</td><td className="tiny muted">{r.found ? "Found by: " + r.by : "Not detected"}</td></tr>)}</tbody></table></div>}
    {!B && <div className="tiny muted" style={{ marginTop: 10 }}>Upload-specific accuracy can’t be scored without a known answer key. Open “Try a sample DPR” on Home to see a scored benchmark.</div>}
  </div>;
}
