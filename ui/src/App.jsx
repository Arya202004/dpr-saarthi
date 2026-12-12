import { useState, useEffect, useRef, useMemo } from "react";
import { getLang, setLang } from "./i18n";
import AlignmentMap from "./AlignmentMap";
import { StructuresTab, QualityTab } from "./RegistryTabs";
import { LuLink2, LuTable2, LuShieldCheck, LuUpload, LuLayers, LuScanSearch, LuFileCheck2, LuSettings, LuSparkles, LuBookOpen, LuDownload, LuCheck, LuX, LuTriangleAlert, LuCpu, LuEye, LuHouse, LuHistory, LuLibrary, LuInfo, LuArrowLeft, LuMessageCircleQuestion, LuActivity, LuBell, LuLogOut, LuUserRound, LuBadgeCheck, LuCircleAlert, LuCircleCheck, LuCircleX, LuClock3 } from "react-icons/lu";

const ls = (k, d = "") => { try { return localStorage.getItem(k) ?? d } catch { return d } };
const sess = () => { try { return JSON.parse(localStorage.getItem("officer") || "null") } catch { return null } };
const hdrs = () => { const o = sess(); return o ? { "X-Officer": o.id, "X-Officer-Name": encodeURIComponent(o.name) } : {} };
const api = {
  get: (u) => fetch(u, { headers: hdrs() }).then(r => r.json()),
  post: (u, body, form) => fetch(u, { method: "POST", headers: form ? hdrs() : { ...hdrs(), "Content-Type": "application/json" }, body: form ? body : JSON.stringify(body || {}) }).then(r => r.json()),
  patch: (u, b) => fetch(u, { method: "PATCH", headers: { ...hdrs(), "Content-Type": "application/json" }, body: JSON.stringify(b) }).then(r => r.json()),
};
const SEV = ["Critical", "Major", "Minor", "Advisory"];
const SEVC = { Critical: "#b91c1c", Major: "#f97316", Minor: "#facc15", Advisory: "#2563eb" };

function useCount(n, ms = 900) { const [v, setV] = useState(0); useEffect(() => { let s = null, raf; const f = t => { s ??= t; const p = Math.min(1, (t - s) / ms); setV(Math.round(n * (1 - Math.pow(1 - p, 3)))); if (p < 1) raf = requestAnimationFrame(f) }; raf = requestAnimationFrame(f); return () => cancelAnimationFrame(raf) }, [n]); return v }
const Stat = ({ n, label, color }) => { const v = useCount(n || 0); return <div className="stat"><b style={{ color }}>{v.toLocaleString()}</b><span>{label}</span></div> };

function useJob(onDone) {
  const [job, setJob] = useState(null);
  useEffect(() => {
    if (!job || job.done) return;
    const t = setInterval(async () => { const j = await api.get("/api/jobs/" + job.id); setJob(j); if (j.done) { clearInterval(t); onDone && onDone(j) } }, 600);
    return () => clearInterval(t);
  }, [job?.id, job?.done]);
  return [job, (id) => setJob({ id, pct: 0, stage: "queued", msg: "", log: [], done: false })];
}

const PSTAGES = { profile: [["ingest", "Reading pages, tables & layout (document intelligence)"], ["structure", "Learning chapters, tables & annexure structure"], ["llm", "AI: reading what the rules cannot see"], ["rules", "Distilling rules, benchmark tables & formulae"], ["visual", "Computer vision: visual DNA"], ["health", "Health-checking the reference itself"]],
 ocr: [["ocr", "Reading drawing sheets (OCR / computer vision)"]],
  ingest: [["ingest", "Reading documents"], ["extract", "Extracting values, tables and drawing details"]],
  cross: [["ingest", "Loading the DPR and supporting documents"], ["cross", "Comparing every document with the technical schedules"], ["supporting", "Checking each document for anomalies"], ["finalise", "Linking evidence"]],
  verify: [["ingest", "Reading submission (PDF / DOCX / XLSX / PPTX)"], ["structure", "Extracting structure, parameters & citations"], ["llm", "AI: grounded reading of edge cases"], ["verify", "Running checks against the IRC / MoRTH baseline"], ["finalise", "Building coverage map"], ["sched", "Technical schedules: reading, checking and cross-checking with the DPR"]] };
function Pipeline({ job, kind }) {
  const stages = PSTAGES[kind]; const cur = Math.max(0, stages.findIndex(s => s[0] === job.stage));
  return <div className="card" style={{ marginTop: 16 }}>
    <h3><LuCpu /> Working… <span className="muted tiny">{job.msg}</span></h3>
    <div className="bar" style={{ margin: "6px 0 14px" }}><i style={{ width: Math.max(4, job.pct * 100) + "%" }} /></div>
    <div className="grid g2"><div className="pipe">{stages.map(([k, l], i) => <div key={k} className={"pstep " + (i < cur ? "done" : i === cur && !job.done ? "act" : "")}>{i < cur ? <LuCheck /> : <LuScanSearch />}{l}</div>)}</div>
      <Scan /></div>
    {job.error && <div className="disc" style={{ marginTop: 12 }}><LuTriangleAlert /> {job.error}</div>}
  </div>;
}
const Scan = () => <div className="scan">{Array.from({ length: 16 }, (_, i) => <div key={i} style={{ left: 12 + (i % 2) * 8 + "%", top: 8 + i * 7 + "px", width: 30 + ((i * 37) % 55) + "%" }} />)}</div>;

function Drop({ onFiles, multiple, label, accept }) {
  const [hov, setHov] = useState(false); const ref = useRef();
  return <div className={"drop" + (hov ? " hov" : "")} onClick={() => ref.current.click()} onDragOver={e => { e.preventDefault(); setHov(true) }} onDragLeave={() => setHov(false)} onDrop={e => { e.preventDefault(); setHov(false); onFiles([...e.dataTransfer.files]) }}>
    <LuUpload /><div style={{ marginTop: 8, fontWeight: 600, color: "var(--tx)" }}>{label}</div><div className="tiny">PDF · DOCX · XLSX · PPTX — drag & drop or click</div>
    <input ref={ref} type="file" hidden multiple={multiple} accept={accept} onChange={e => onFiles([...e.target.files])} /></div>;
}

const HELPERS_OK = true;
async function pollJob(id, onTick) { for (;;) { const j = await api.get("/api/jobs/" + id); onTick && onTick(j); if (j.done) return j; await new Promise(r => setTimeout(r, 600)) } }

function Home({ openRun }) {
  const [files, setFiles] = useState([]); const [sch, setSch] = useState([]); const [job, setJob] = useState(null); const [kind, setKind] = useState("verify"); const [err, setErr] = useState("");
  const busy = job && !job.done;
  const demo = async () => {
    setErr(""); setJob({ stage: "queued", pct: 0, log: [], done: false });
    try { setKind("verify"); const r = await api.post("/api/demo", {}); if (r.error) throw new Error(r.error); const j = await pollJob(r.job, setJob); if (j.error) throw new Error(j.error); openRun(j.result.run_id) }
    catch (e) { setErr(String(e.message || e)); setJob(null) }
  };
  const go = async () => {
    setErr(""); setJob({ stage: "queued", pct: 0, log: [], done: false });
    try {
      setKind("verify"); const f = new FormData();  files.forEach(x => f.append("files", x)); sch.forEach(x => f.append("schedules", x));
      const r = await api.post("/api/verify", f, true); if (r.error) throw new Error(r.error);
      const j = await pollJob(r.job, setJob); if (j.error) throw new Error(j.error);
      setFiles([]); setSch([]); openRun(j.result.run_id);
    } catch (e) { setErr(String(e.message || e)); setJob(null) }
  };
  return <div className="wrap" style={{ maxWidth: 980 }}>
    <div className="hero"><h1 style={{ margin: 0 }}>DPR <b>Saarthi</b></h1>
      <p>Upload a Detailed Project Report and get an evidence-linked review in minutes: missing sections, design-parameter and IRC / MoRTH deviations, arithmetic and chainage errors, and cross-checks with the supporting drawings, schedules and BOQ. Every observation is for the officer to accept or dismiss — Saarthi assists, it never approves or rejects.</p></div>
    {!busy && <div className="card" style={{ marginTop: 18 }}><h3><LuUpload /> Upload the two main documents</h3>
      <div className="grid g2" style={{ marginTop: 8 }}>
        <div><div style={{ fontWeight: 700, marginBottom: 6 }}>1 · Detailed Project Report <span className="tag">required</span></div>
          <Drop multiple onFiles={fs => setFiles(x => [...x, ...fs])} label="Drop the DPR here, or click to browse" />
          {files.map((f, i) => <span key={i} className="tag" style={{ display: "inline-flex", gap: 6, margin: "10px 6px 0 0" }}>{f.name}<span style={{ cursor: "pointer" }} onClick={() => setFiles(files.filter((_, j) => j !== i))}><LuX /></span></span>)}</div>
        <div><div style={{ fontWeight: 700, marginBottom: 6 }}>2 · Technical schedules <span className="tag">recommended</span></div>
          <Drop multiple accept=".xlsx,.xlsm,.pdf,.docx,.csv" onFiles={fs => setSch(x => [...x, ...fs])} label="Drop the technical schedules here, or click to browse" />
          {sch.map((f, i) => <span key={i} className="tag" style={{ display: "inline-flex", gap: 6, margin: "10px 6px 0 0" }}>{f.name}<span style={{ cursor: "pointer" }} onClick={() => setSch(sch.filter((_, j) => j !== i))}><LuX /></span></span>)}</div></div>
      <div style={{ display: "flex", gap: 12, alignItems: "center", marginTop: 14, flexWrap: "wrap" }}>
        <button className="btn" disabled={!files.length} onClick={go}><LuScanSearch /> Analyse DPR</button>
        <button className="btn ghost" onClick={demo}><LuSparkles /> Try a sample DPR</button>
        <span className="tiny muted"><LuShieldCheck /> Both documents are verified against the IRC / MoRTH standards baseline and checked for correctness, consistency and completeness</span></div>
      <div className="tiny muted" style={{ marginTop: 10 }}>The technical schedules are the anchor: drawings, reports, BOQ and alignment data are added next, in Review Library, and cross-validated against them.</div></div>}
    {busy && <Pipeline job={job} kind={kind} />}
    {err && <div className="disc" style={{ marginTop: 12 }}><LuTriangleAlert />{err}</div>}
  </div>;
}

const SevRow = ({ c, nz }) => nz && !SEV.some(k => c?.[k]) ? <span className="tiny muted">No observations</span> : <span style={{ display: "inline-flex", gap: 6, flexWrap: "wrap" }}>{SEV.filter(k => !nz || c?.[k]).map(k => <span key={k} className={"sev " + k} style={{ opacity: (c?.[k] || 0) ? 1 : .35 }}>{c?.[k] || 0} {k}</span>)}</span>;
function ReportPage({ runId, setRunId, goResult, goSupport }) {
  const [R, setR] = useState(null); const [empty, setEmpty] = useState(false);
  useEffect(() => { (async () => { let id = runId; if (!id) { const l = await api.get("/api/runs"); if (!l.length) { setEmpty(true); return } id = l[0].id; setRunId(id) } setR(await api.get(`/api/runs/${id}/report`)); window.__ctx = { run: id, view: "Review report" }; api.post("/api/visit", { run: id, tab: "approval" }) })(); return () => { window.__ctx = null } }, [runId]);
  if (empty) return <div className="wrap"><div className="disc"><LuInfo /> No DPR has been analysed yet.</div></div>;
  if (!R) return <div className="wrap"><Scan /></div>;
  const v = R.verdict, col = VCOL[v.state], X = R.cross, id = runId;
  const H = ({ n, t, sub }) => <h3 style={{ margin: "26px 0 10px" }}><span className="n" style={{ marginRight: 8 }}>{n}</span>{t} {sub && <span className="muted tiny">{sub}</span>}</h3>;
  return <div className="wrap report"><div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}><h2 style={{ margin: 0 }}><LuFileCheck2 /> Review Report</h2><span className="sp" />
    <button className="btn ghost sm noprint" onClick={() => window.print()}>Print / save as PDF</button>
    <a className="btn ghost sm noprint" href={`/api/runs/${id}/export.report`}><LuDownload /> Report (.docx)</a><a className="btn ghost sm noprint" href={`/api/runs/${id}/export.xlsx`}><LuDownload /> All observations (.xlsx)</a><a className="btn ghost sm noprint" href={`/api/runs/${id}/export.summary`}><LuDownload /> Approval record (.docx)</a></div>
    <div className="muted tiny" style={{ margin: "6px 0 14px" }}>{`${R.title} · generated ${R.created} · verified against ${R.verified_against}`}</div>
    <div className="card" style={{ borderLeft: "6px solid " + col }}><div className="tiny muted">Overall result of the IRC / MoRTH verification</div><h2 style={{ margin: "2px 0", color: col }}>{v.label}</h2><div>{v.reason}</div>{v.package && <div style={{ marginTop: 8 }}><b style={{ color: VCOL[v.package.state] }}>{v.package.label}.</b> <span className="tiny">{v.package.reason}</span></div>}</div>

    {R.ai_summary && <div className="card" style={{ marginTop: 12 }}><div className="tiny muted">Summary · drafted by AI from the figures in this report, checked so that it uses no number that is not in them</div><div style={{ marginTop: 4 }}>{R.ai_summary}</div></div>}

    <H n="1" t="IRC / MoRTH verification" sub="the uploaded DPR against the built-in standards baseline and any rule-template packs" />
    <div className="card"><div className="scroll"><table className="t"><thead><tr><th>Verification area</th><th>Observations</th><th>Total</th></tr></thead><tbody>{R.verification.areas.map(a => <tr key={a.area}><td><b>{a.area}</b><div className="tiny muted">{a.hint}</div>{a.top.map(x => <div key={x.id} className="tiny" style={{ marginTop: 3 }}><span className={"sev " + x.severity}>{x.severity}</span> {x.id} · {x.title.slice(0, 90)}</div>)}</td><td><SevRow c={a.counts} /></td><td><b>{a.total}</b></td></tr>)}</tbody></table></div></div>

    <H n="2" t="Analysis summary by document type" sub="what was extracted and found in each uploaded document" />
    <div className="grid g2">{R.types.map(t => <div className="card" key={t.key}><h3>{t.label} {!t.supplied && <span className="tag">not supplied</span>}</h3>
      {!t.supplied ? <span className="muted tiny">{t.key === "dpr" ? "" : "Upload it in Review Library to include it in the cross-validation."}</span> : t.documents.map(d => <div key={d.name} style={{ borderTop: "1px solid var(--line)", padding: "8px 0" }}>
        <b style={{ fontSize: 13 }}>{d.name.slice(0, 60)}</b><div className="tiny muted">{d.pages} pages{d.parameters != null ? ` · ${d.tables ?? 0} tables · ${d.parameters} parameters · ${d.structures ?? 0} structure rows` : ""}</div>
        <div style={{ margin: "6px 0" }}><SevRow c={d.counts} nz /></div>{d.top.map(x => <div key={x.id} className="tiny"><span className={"sev " + x.severity}>{x.severity}</span> {x.id} · {x.title.slice(0, 80)}</div>)}
        {d.elsewhere > 0 && <div className="tiny muted">{t.key === "dpr" ? "Observations on the DPR are listed in section 1." : d.elsewhere + " more listed in section 1 / 3 above."}</div>}</div>)}</div>)}</div>

    <H n="3" t="Cross-validation against the technical schedules" />
    <div className="card">{!X.done ? <div className="disc"><LuTriangleAlert /> Cross-validation has not been run yet. <button className="btn sm" style={{ marginLeft: 10 }} onClick={goSupport}>Open Review Library</button></div> : <>
      {X.stale && <div className="disc" style={{ marginBottom: 10 }}><LuTriangleAlert /> Documents changed since the last cross-validation run — re-run it in Review Library.</div>}
      <p style={{ marginTop: 0 }}>{X.has_schedule ? <>Anchor: <b>{X.anchor.join(", ")}</b>. </> : <b>No technical schedule was supplied — documents were compared with the DPR only. </b>}{X.documents_compared} document(s) compared.</p>
      <div className="grid g4"><Stat n={X.discrepancies} label="discrepancies between documents" color="var(--red)" /><Stat n={X.completeness_observations} label="missing values / completeness" color="var(--blu)" /><Stat n={X.inside_documents} label="anomalies inside documents" color="var(--amb)" /><Stat n={X.parameter_mismatches} label={`of ${X.parameter_comparisons} parameter comparisons differ`} /></div>
      {X.classes.length > 0 && <table className="t" style={{ marginTop: 12 }}><thead><tr><th>Structure type</th><th>Technical schedule</th><th>Other documents</th></tr></thead><tbody>{X.classes.map(c => <tr key={c.cls}><td>{c.cls}</td><td><b>{c.schedule}</b></td><td>{Object.entries(c.docs).map(([k, n]) => <span key={k} style={{ marginRight: 12, color: n === c.schedule ? "var(--grn)" : "var(--red)", fontWeight: 600 }}>{k.slice(0, 22)}: {n}</span>)}{Object.keys(c.docs).length === 0 && <span className="muted">—</span>}</td></tr>)}</tbody></table>}
      <div style={{ marginTop: 12 }}>{X.top.map(x => <div key={x.id} className="tiny" style={{ margin: "3px 0" }}><span className={"sev " + x.severity}>{x.severity}</span> {x.id} · {x.title}</div>)}</div>
      <div style={{ marginTop: 8 }}><button className="btn ghost sm noprint" onClick={goSupport}>Open full anomaly report</button></div></>}</div>

    <H n="4" t="Final severity classes" sub="by the level of inconsistency" />
    <div className="card"><div className="scroll"><table className="t"><thead><tr><th>Class</th><th>Meaning</th><th>Total</th>{R.scopes.map(k => <th key={k}>{k}</th>)}</tr></thead><tbody>{R.classes.map(c => <tr key={c.severity}><td><span className={"sev " + c.severity}>{c.severity}</span></td><td className="tiny">{c.definition}</td><td><b style={{ fontSize: 18, color: SEVC[c.severity] }}>{c.total}</b></td>{R.scopes.map(k => <td key={k}>{c[k]}</td>)}</tr>)}</tbody></table></div>
      <div className="disc" style={{ marginTop: 12 }}><LuShieldCheck /> <span><b>{R.final.total} observations in total.</b> {R.final.conclusion} {`Officer decisions recorded on ${R.final.decided}; ${R.final.undecided_critical_major} Critical/Major still undecided. Approval workflow: ${R.final.workflow === "in_progress" ? "in progress at " + R.final.stage : R.final.workflow}.`}</span></div></div>
    <div className="tiny muted" style={{ marginTop: 14 }}>{R.disclaimer}</div>
    <div className="noprint" style={{ marginTop: 14 }}><button className="btn sm" onClick={goResult}>Go to DPR result & approval</button></div>
  </div>;
}

function Standards({ runId, reverify, back }) {
  return <div className="wrap"><h2 style={{ marginTop: 0 }}><LuBookOpen /> IRC / MoRTH rule template <span className="muted tiny">optional — verify a DPR against additional IRC / MoRTH documents</span></h2>
    {runId && <div className="disc" style={{ marginBottom: 12, alignItems: "center", gap: 10, flexWrap: "wrap" }}><LuBell /><span style={{ flex: 1 }}>Download the template, fill in the requirements from your IRC / MoRTH document, upload it below, then re-verify the DPR you were reviewing.</span><button className="btn sm" onClick={reverify}>Re-verify DPR now</button><button className="btn ghost sm" onClick={back}>Back to review</button></div>}
    <Library embedded />
  </div>;
}

const FAQ = [
  ["How do I analyse a DPR?", "Open Home, drop your DPR (PDF, Word, Excel or PowerPoint) into the upload box and press “Analyse DPR”. The review opens automatically when it finishes — usually within a minute or two."],
  ["What do the severities mean?", "Critical – affects approval (figures or facts that change the sanctioned basis). Major – material deviation to fix before acceptance. Minor – completeness or hygiene points for the next revision. Advisory – for awareness only."],
  ["How do I add drawings, schedules or BOQ?", "Open Review Library and upload each file under its type (reports, technical schedules, drawings & GADs, BOQ & cost estimates, alignment data, other). Then press “Run cross-validation”: every document is compared with the technical schedules and a report of anomalies and discrepancies is produced."],
  ["Where is the evidence for an observation?", "Click any observation. The side panel shows the document, chapter, page, table or drawing reference, the extracted value, the code clause relied upon, the page image with the spot highlighted and the suggested action. The “Evidence register” tab lists all of them in one table and can be exported."],
  ["Can I accept or dismiss an observation?", "Yes. In the side panel choose Accept or Dismiss. Saarthi only suggests; the decision always stays with the officer."],
  ["How does approval work?", "Open the “Summary & approval” tab. The DPR moves through the four DPR-Cell stages (PIU, Regional Office, DPR Cell & Technical Division HQ, Apex). Each role can recommend, return with a comment, or approve. At Level 1 every PIU officer can approve; at the other levels only the final officer of the stage can. Approval is blocked while Critical observations are undecided."],
  ["How do I download the results?", "Use the XLSX, DOCX or JSON buttons at the top of a review. The Extracted data tab has its own XLSX with all tables, structures and drawing details."],
  ["What is the rule template for?", "It is optional. After the DPR is verified against the built-in IRC / MoRTH standards you can verify it against additional IRC / MoRTH documents: download the Excel rule template, fill in the requirements, upload it under Rule Template and press Re-verify. The normal review does not need it."],
  ["Which file types are supported?", "DPR and reports: PDF, DOCX. Schedules and BOQ: XLSX, PDF. Drawings: PDF. Alignment data: KML, KMZ, CSV. Other: PPTX and the above."],
  ["Why is an observation marked “evidence-unverified”?", "Saarthi re-checks every quoted text against the cited page. If the quote could not be found there, the observation is tagged so you can verify it manually before relying on it."],
  ["Something looks stuck or old", "Close the black server window, double-click START_DPR_GUARDIAN.bat in the project folder, and refresh the browser."],
];
function Faq() {
  const [open, setOpen] = useState(false); const [q, setQ] = useState(""); const [chat, setChat] = useState([{ who: "bot", t: "Hi, I’m the Saarthi guide. Ask how to use the app, or pick a question." }]); const end = useRef();
  const ask = text => {
    const w = text.toLowerCase().split(/\W+/).filter(x => x.length > 2);
    const sc = FAQ.map(([qq, aa]) => { const hay = (qq + " " + aa).toLowerCase(); return [w.reduce((n, x) => n + (hay.includes(x) ? (qq.toLowerCase().includes(x) ? 3 : 1) : 0), 0), aa] }).sort((a, b) => b[0] - a[0]);
    const ans = sc[0][0] >= 2 ? sc[0][1] : "I couldn’t find that. Try one of the questions below, or ask about uploading a DPR, severities, supporting documents, evidence, approval or exports.";
    setChat(c => [...c, { who: "me", t: text }, { who: "bot", t: ans }]); setQ("");
    setTimeout(() => end.current?.scrollIntoView({ behavior: "smooth" }), 50);
  };
  return <>{!open && <button className="faqfab" onClick={() => setOpen(true)} aria-label="Open help"><LuMessageCircleQuestion /> Help</button>}
    {open && <div className="faqbox"><div className="faqhead"><b><LuMessageCircleQuestion /> How to use DPR Saarthi</b><span style={{ cursor: "pointer" }} onClick={() => setOpen(false)}><LuX /></span></div>
      <div className="faqbody">{chat.map((m, i) => <div key={i} className={"bub " + m.who}>{m.t}</div>)}<div ref={end} /></div>
      <div className="faqchips">{FAQ.slice(0, 6).map(([qq]) => <button key={qq} onClick={() => ask(qq)}>{qq}</button>)}</div>
      <form className="faqin" onSubmit={e => { e.preventDefault(); if (q.trim()) ask(q) }}><input value={q} onChange={e => setQ(e.target.value)} placeholder="Ask how to do something…" /><button className="btn sm">Ask</button></form></div>}</>;
}


const VCOL = { not_valid: "#e5384d", revise: "#e08a00", valid: "#12a36b" };
function Verdict({ run, hide, setHide, goStandards, reverify }) {
  const v = run.verdict; if (!v) return null; const col = VCOL[v.state];
  const Ic = v.state === "valid" ? LuCircleCheck : v.state === "revise" ? LuCircleAlert : LuCircleX;
  return <div className="card" style={{ marginBottom: 14, borderLeft: "6px solid " + col }}>
    <div style={{ display: "flex", gap: 16, alignItems: "center", flexWrap: "wrap" }}><Ic style={{ fontSize: 38, color: col, flex: "none" }} />
      <div style={{ flex: 1, minWidth: 260 }}><div className="tiny muted">Result of the IRC / MoRTH-based verification</div><h2 style={{ margin: "2px 0", color: col }}>{v.label}</h2><div>{v.reason}</div><div className="tiny muted" style={{ marginTop: 4 }}>{v.basis}</div>
        {v.package && <div style={{ marginTop: 8, padding: "6px 10px", background: "#f7f9fc", borderRadius: 6, borderLeft: "4px solid " + VCOL[v.package.state] }}><b style={{ color: VCOL[v.package.state] }}>{v.package.label}</b> <span className="tiny">— {v.package.reason}{v.package.stale ? " (re-run cross-validation to refresh)" : ""}</span></div>}</div>
      <div style={{ display: "flex", gap: 8 }}>{[["Critical", v.critical], ["Major", v.major], ["Minor", v.minor], ["Advisory", v.advisory]].map(([k, n]) => <div className="stat" key={k} style={{ minWidth: 70 }}><b style={{ color: SEVC[k] }}>{n}</b><span>{k}</span></div>)}</div></div>
    {!hide && <div className="disc" style={{ marginTop: 12, alignItems: "center", flexWrap: "wrap", gap: 10 }}><LuBell /><span style={{ flex: 1, minWidth: 240 }}><b>Want to verify this DPR against other IRC / MoRTH documents as well?</b> Fill the optional rule template with their requirements, upload it, and re-verify. Or continue with the supporting documents.</span>
      <button className="btn sm" onClick={goStandards}>Yes, add rule template</button><button className="btn ghost sm" onClick={() => setHide(true)}>No, continue</button></div>}
  </div>;
}

function FlowSteps({ run, view, setView, goSupport }) {
  const sup = run.support || []; const hasS = sup.some(s => s.category === "schedules"); const A = run.approval; const sm = A ? A.state : "in_progress";
  const pend = scopes => (run.findings || []).filter(f => scopes.includes(f.scope || "dpr") && !f.decision).length;
  const p1 = pend(["dpr"]), p3 = pend(["cross", "supporting"]);
  const steps = [["dpr", "IRC / MoRTH verification", p1 === 0 ? "done" : "todo", p1 === 0 ? "Completed" : p1 + " awaiting officer decision"], ["cross", "Supporting documents", sup.length ? "done" : "todo", sup.length ? sup.length + " uploaded" : "Upload below"],
    ["cross", "Cross-check with technical schedules", hasS && run.cross && p3 === 0 ? "done" : "todo", !hasS ? "Needs schedules" : !run.cross ? "Pending" : p3 === 0 ? "Completed" : p3 + " awaiting officer decision"], ["approval", "Final summarised review", view === "approval" ? "active" : "todo", "Summary & severity"],
    ["approval", "Approval", sm === "approved" ? "done" : sm === "rejected" ? "bad" : "todo", sm === "in_progress" ? "Stage " + ((A?.current || 0) + 1) + " of 4" : sm]];
  return <div className="flowsteps">{steps.map(([tab, l, st, sub], i) => <div key={i} className={"fstep " + st} onClick={() => tab === "cross" ? goSupport() : setView(tab)}><span className="fdot">{st === "done" ? <LuCheck /> : st === "bad" ? <LuX /> : i + 1}</span><div><b>{l}</b><div className="tiny muted">{sub}</div></div></div>)}</div>;
}

function ScheduleCard({ run, sup }) {
  const S = run.cross?.schedule; const has = sup.some(s => s.category === "schedules");
  if (!has) return <div className="disc" style={{ marginTop: 14 }}><LuTriangleAlert /> <span><b>Technical schedules are the reference for cross-validation.</b> Upload them under “Technical schedules”; the DPR, reports, drawings and BOQ are then checked against the structures and values they list, and missing values and discrepancies are reported.</span></div>;
  if (!S) return null;
  const docs = [...new Set(S.classes.flatMap(c => Object.keys(c.docs)))];
  return <div className="card" style={{ marginTop: 14 }}><h3><LuLink2 /> Cross-validation against technical schedules <span className="muted tiny">anchor: {S.anchor.join(", ")}</span></h3>
    <div className="tiny muted" style={{ margin: "4px 0 8px" }}>{S.docs.length} document(s) compared · {S.classes.reduce((n, c) => n + c.schedule, 0)} structures listed in the schedule. Findings are listed below.</div>
    {S.classes.length > 0 ? <div className="scroll"><table className="t"><thead><tr><th>Structure type</th><th>Technical schedule</th>{docs.map(d => <th key={d}>{d.slice(0, 26)}</th>)}</tr></thead><tbody>{S.classes.map(c => <tr key={c.cls}><td>{c.cls}</td><td><b>{c.schedule}</b></td>{docs.map(d => { const n = c.docs[d]; return <td key={d} style={{ color: n == null ? "var(--mut)" : n === c.schedule ? "var(--grn)" : "var(--red)", fontWeight: 600 }}>{n == null ? "—" : n}</td> })}</tr>)}</tbody></table></div> : <span className="muted tiny">No chainage-listed structures were recognised in the schedule tables.</span>}
  </div>;
}

function Login({ onIn }) {
  const [D, setD] = useState(null); const [st, setSt] = useState(null); const [oid, setOid] = useState(""); const [name, setName] = useState(ls("lastname", "")); const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/officers").then(setD) }, []);
  const go = async () => { setErr(""); const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: oid, name }) }).then(r => r.json()); if (r.error) setErr(r.error); else { localStorage.setItem("lastname", name); localStorage.setItem("officer", JSON.stringify(r)); onIn(r) } };
  return <div className="loginwrap"><div style={{ position: "fixed", top: 16, right: 20 }}><LangToggle /></div><div className="card logincard">
    <div className="brand" style={{ marginBottom: 14 }}><i><Logo size={44} /></i><div style={{ fontSize: 22 }}>DPR Saarthi<small>AI-assisted DPR review</small></div></div>
    <h3 style={{ margin: "6px 0" }}>Sign in as a checker</h3><div className="muted tiny" style={{ marginBottom: 12 }}>Choose your level in the DPR Cell hierarchy, then your role.</div>
    {!D ? <Scan /> : <>
      <div className="grid g2">{D.stages.map((s, i) => <div key={s.id} className={"lvl" + (st === s.id ? " on" : "")} onClick={() => { setSt(s.id); setOid("") }}><span className="n">{i + 1}</span><div><b>{s.name}</b><div className="tiny muted">{s.office}</div></div></div>)}</div>
      {st && <div style={{ marginTop: 14 }}><label>Role</label><div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>{D.officers.filter(o => o.stage_id === st).map(o => <button key={o.id} className={"btn sm " + (oid === o.id ? "" : "ghost")} onClick={() => setOid(o.id)}>{o.role}{(o.final || st === "piu") ? " · approves" : ""}</button>)}</div></div>}
      {oid && <div style={{ marginTop: 14 }}><label>Your name</label><input value={name} onChange={e => setName(e.target.value)} placeholder="e.g. A. Kumar" onKeyDown={e => e.key === "Enter" && go()} /></div>}
      {err && <div className="disc" style={{ marginTop: 10 }}><LuTriangleAlert />{err}</div>}
      <div style={{ marginTop: 16 }}><button className="btn" disabled={!oid || !name.trim()} onClick={go}><LuUserRound /> Sign in</button></div>
      <div className="tiny muted" style={{ marginTop: 12 }}>Demonstration sign-in: role and name only, no password. In production this sits behind NHAI single sign-on.</div></>}
  </div></div>;
}

function Logo({ size = 32 }) { return <img src="logo.png" width={size} height={size} alt="DPR Saarthi" style={{ display: "block", objectFit: "contain" }} /> }
function LangToggle() {
  const [l, setL] = useState(getLang());
  return <div className="langtog" role="group" aria-label="Language / भाषा"><button className={l === "en" ? "on" : ""} onClick={() => { setLang("en"); setL("en") }}>English</button><button className={l === "hi" ? "on" : ""} onClick={() => { setLang("hi"); setL("hi") }}>हिन्दी</button></div>;
}
const STC = { done: "var(--grn)", doing: "var(--amb)", todo: "var(--mut)", blocked: "var(--red)" };
const STL = { done: "Done", doing: "Undecided items", todo: "Not started", blocked: "Needs schedules" };
const SCOL = { Approved: "var(--grn)", Rejected: "var(--red)", Returned: "var(--amb)", Commented: "var(--amb)" };
function Dashboard({ openRun, me }) {
  const [D, setD] = useState(null); const [sel, setSel] = useState(null);
  useEffect(() => { let on = true; const f = () => api.get("/api/dashboard").then(d => on && setD(d)); f(); const t = setInterval(f, 3000); return () => { on = false; clearInterval(t) } }, []);
  if (!D) return <div className="wrap"><Scan /></div>;
  const online = D.officers.filter(o => o.online).length; const r = D.runs.find(x => x.id === sel) || D.runs.find(x => x.id === ls("activeRun")) || D.runs[0];
  return <div className="wrap"><h2 style={{ marginTop: 0 }}><LuActivity /> Approval Dashboard <span className="muted tiny">live · refreshes every 3 s · {online} officer(s) online</span></h2>
    {!r && <div className="card"><span className="muted">No DPR has been analysed yet.</span></div>}
    {r && <>
      <div className="card" style={{ marginBottom: 16 }}>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          {D.runs.length > 1 ? <select value={r.id} onChange={e => setSel(e.target.value)} style={{ maxWidth: 360 }}>{D.runs.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select> : <h3 style={{ margin: 0 }}>{r.name}</h3>}
          <span className="tag">{r.state === "approved" ? "Approved" : r.state === "rejected" ? "Rejected" : "At " + r.stage_name}</span>
          <span className="muted tiny">{r.created} · {r.critical} Critical · {r.major} Major</span>{r.accepted > 0 && <span className="okpill">✓ Accepted {r.accepted}/{r.total}</span>}<span className="sp" /><button className="btn ghost sm" onClick={() => openRun(r.id)}>Open DPR</button></div>
        <div className="grid g4" style={{ marginTop: 12 }}>{D.stages.map((s, i) => { const x = r.steps[i]; const col = x.status === "approved" ? "var(--grn)" : x.status === "rejected" ? "var(--red)" : x.status === "active" ? "var(--saf)" : x.status === "returned" ? "var(--amb)" : "var(--mut)";
          return <div key={s.id} style={{ borderTop: "4px solid " + col, background: "#f7f9fc", padding: "8px 10px", borderRadius: 6 }}>
            <div className="tiny muted">Level {i + 1} · {s.office}</div><b style={{ fontSize: 13 }}>{s.name}</b>
            <div className="tiny" style={{ color: col, fontWeight: 600, marginTop: 4 }}>{x.status === "active" ? (r.state === "in_progress" ? "In review" : "") : x.status === "pending" ? "Awaiting" : x.status[0].toUpperCase() + x.status.slice(1)}</div>
            <div className="tiny muted">{x.actor ? x.actor + " · " + x.role + (x.at ? " · " + x.at.slice(5, 16) : "") : "Approver: " + s.final_role}</div>
            {x.comment && <div className="tiny" style={{ marginTop: 3 }}>“{x.comment.slice(0, 80)}”</div>}</div> })}</div>
        {r.recs.length > 0 && <div className="tiny muted" style={{ marginTop: 10 }}>Latest: {r.recs.slice(-3).reverse().map((l, i) => <span key={i}>{i ? " · " : ""}<b>{l.actor}</b> ({l.role}) {({ approve: "approved", recommend: "commented", return: "returned", reject: "rejected" })[l.action]}{l.comment ? " — “" + l.comment.slice(0, 40) + "”" : ""}</span>)}</div>}
      </div>
      <div className="card" style={{ padding: 0, overflow: "auto" }}><table className="dtab"><thead><tr><th>Officer</th><th>Presence</th><th>IRC / MoRTH verification</th><th>Cross-validation</th><th>Final summary</th><th>Decision</th></tr></thead><tbody>
        {D.stages.map((s, si) => [<tr key={s.id} className="grp"><td colSpan={6}><span className="n" style={{ marginRight: 8 }}>{si + 1}</span><b>{s.name}</b> <span className="muted tiny">{s.office}</span></td></tr>,
          ...D.officers.filter(o => o.stage_id === s.id).map(o => { const p = o.runs.find(x => x.run_id === r.id);
            return <tr key={o.id} style={o.id === me.id ? { background: "#fff7ec" } : null}>
              <td><b>{o.role}</b>{o.final && <span className="tag" style={{ marginLeft: 6 }}>approver</span>}{o.id === me.id && <span className="tag" style={{ marginLeft: 6 }}>you</span>}<div className="tiny muted">{o.name || "Not signed in yet"}</div></td>
              <td><span className={"dotp " + (o.online ? "on" : "")} />{o.online ? "Online" : o.name ? "Offline" : "—"}<div className="tiny muted">{o.online ? (o.viewing || "") : o.name ? (o.seen_ago < 90 ? o.seen_ago + " s" : Math.round(o.seen_ago / 60) + " min") + " ago" : ""}</div></td>
              {p ? p.steps.map((st, i) => <td key={i} title={st.text}><span style={{ color: STC[st.state], fontWeight: 600, display: "inline-flex", gap: 4, alignItems: "center" }}>{st.state === "done" ? <LuCheck /> : st.state === "blocked" ? <LuTriangleAlert /> : <LuClock3 />}{STL[st.state]}</span></td>) : <td colSpan={3} className="muted tiny">Not at this level yet</td>}
              <td>{p ? <><span className="tag" style={{ color: SCOL[p.status] || "var(--mut)" }}>{p.status}</span>{p.comment && <div className="tiny muted">“{p.comment.slice(0, 50)}”</div>}</> : "—"}</td></tr> })])}
      </tbody></table></div></>}
  </div>;
}

function Bell({ openRun, goStandards, openSupport }) {
  const [N, setN] = useState({ items: [], unread: 0 }); const [open, setOpen] = useState(false); const [toast, setToast] = useState(null); const last = useRef(null);
  useEffect(() => { let on = true; const f = () => api.get("/api/notifications").then(n => { if (!on) return; setN(n); const fresh = n.items.find(x => x.unread); if (fresh && fresh.id !== last.current) { if (last.current !== null || true) { setToast(fresh); setTimeout(() => setToast(t => t && t.id === fresh.id ? null : t), 9000) } last.current = fresh.id } }); f(); const t = setInterval(f, 4000); return () => { on = false; clearInterval(t) } }, []);
  const read = () => api.post("/api/notifications/read").then(() => setN(n => ({ items: n.items.map(x => ({ ...x, unread: false })), unread: 0 })));
  const act = n => { setOpen(false); setToast(null); read(); if (n.kind === "template") goStandards(n.run); else if (n.kind === "cross") openSupport(n.run); else openRun(n.run) };
  const box = useRef(); useEffect(() => { if (!open) return; const f = e => { if (box.current && !box.current.contains(e.target)) setOpen(false) }; document.addEventListener("mousedown", f); return () => document.removeEventListener("mousedown", f) }, [open]);
  return <div ref={box} style={{ position: "relative" }}><button className="btn ghost sm" onClick={() => { setOpen(!open); if (!open) read() }}><LuBell />{N.unread > 0 && <span className="badge">{N.unread}</span>}</button>
    {open && <div className="notebox"><div className="faqhead"><b>Notifications</b></div><div style={{ maxHeight: 380, overflow: "auto" }}>{N.items.length === 0 && <div className="muted tiny" style={{ padding: 14 }}>Nothing yet.</div>}
      {N.items.map(n => <div key={n.id} className={"note" + (n.unread ? " un" : "")} onClick={() => act(n)}><div className="tiny muted">{n.at} · {n.kind}</div><div style={{ fontSize: 13 }}>{n.text}</div></div>)}</div></div>}
    {toast && <div className="toast" onClick={() => act(toast)}><b>{toast.kind === "template" ? "Verify against other IRC / MoRTH documents?" : toast.kind === "approval" ? "Approval update" : toast.kind === "verdict" ? "Verification result" : "Update"}</b><div style={{ fontSize: 13 }}>{toast.text}</div></div>}</div>;
}

function Ring({ value, color }) { const v = useCount(value, 1000); const r = 52, c = 2 * Math.PI * r; return <svg width="130" height="130" className="ring"><circle cx="65" cy="65" r={r} stroke="#14213d14" strokeWidth="10" fill="none" /><circle cx="65" cy="65" r={r} stroke={color} strokeWidth="10" fill="none" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c * (1 - value / 100)} /><text x="65" y="72" textAnchor="middle" className="" style={{ transform: "rotate(90deg)", transformOrigin: "65px 65px", fill: "#14213d", fontSize: 28, fontWeight: 800 }}>{v}</text></svg> }


const CATS = [["reports", "Supporting reports", "Traffic, pavement, survey, hydrology, geotechnical, environmental (PDF/DOCX)"], ["schedules", "Technical schedules", "Widening, structures, junctions, curves, land, utility schedules (XLSX/PDF)"], ["drawings", "Drawings & GADs", "Plan & profile, cross-sections, road furniture, structure drawings, General Arrangement Drawings (PDF / DXF)"], ["boq", "BOQ & cost estimates", "Bill of quantities, rate analysis, cost estimate (XLSX/PDF)"], ["alignment", "Alignment & curve data", "Horizontal / vertical alignment, curve reports (XLSX/CSV/PDF)"], ["other", "Other / presentations", "Presentations, minutes, correspondence (PPTX/PDF/DOCX)"]];
const ROLE = { dpr: "DPR", support: "Supporting doc", target: "Submission", reference: "IRC/MoRTH baseline", other: "Calculation" };

function SupportPage({ runId, setRunId, goResult }) {
  const [run, setRun] = useState(null); const [sel, setSel] = useState(null); const [xf, setXf] = useState("all"); const [err, setErr] = useState(""); const [job, setJob] = useState(null); const [kind, setKind] = useState("ingest"); const [empty, setEmpty] = useState(false);
  const reload = async id => setRun(await api.get("/api/runs/" + (id || runId)));
  useEffect(() => { (async () => { let id = runId; if (!id) { const l = await api.get("/api/runs"); if (!l.length) { setEmpty(true); return } id = l[0].id; setRunId(id) } reload(id) })() }, [runId]);
  useEffect(() => { if (run) { api.post("/api/visit", { run: run.id, tab: "cross" }); window.__ctx = { run: run.id, view: "Supporting documents & cross-validation" } } return () => { window.__ctx = null } }, [run?.id]);
  if (empty) return <div className="wrap"><div className="disc"><LuInfo /> No DPR has been analysed yet. Upload one on Home first; its supporting documents are added here.</div></div>;
  if (!run) return <div className="wrap"><Scan /></div>;
  const busy = job && !job.done; const sup = run.support || []; const hasS = sup.some(s => s.category === "schedules");
  const cross = run.findings.filter(f => f.scope === "cross" || f.scope === "supporting"); const M = run.cross?.matrix || []; const sd = run.docs.filter(d => d.category && d.category !== "dpr");
  const sevn = k => cross.filter(f => f.severity === k).length;
  const up = async (cat, fs) => { setErr(""); setKind("ingest"); const f = new FormData(); f.append("category", cat); fs.forEach(x => f.append("files", x)); const r = await api.post(`/api/runs/${run.id}/support`, f, true); if (r.error) return setErr(r.error);
    const j = await pollJob(r.job, setJob); if (j.error) setErr(j.error); else if (cat === "drawings") api.post(`/api/runs/${run.id}/drawing-ocr`, {}); setJob(null); reload() };
  const del = async id => { await fetch(`/api/runs/${run.id}/support/${id}`, { method: "DELETE", headers: hdrs() }); reload() };
  const runCross = async () => { setErr(""); setKind("cross"); const r = await api.post(`/api/runs/${run.id}/cross-validate`); const j = await pollJob(r.job, setJob); if (j.error) setErr(j.error); setJob(null); reload() };
  const decide = async (f, d) => { await api.patch(`/api/runs/${run.id}/findings/${f.id}`, { decision: d }); const nf = { ...f, decision: d, status: d === "accept" ? "Accepted by officer" : d === "dismiss" ? "Dismissed by officer" : "For officer review" }; setRun({ ...run, findings: run.findings.map(x => x.id === f.id ? nf : x) }); setSel(nf) };
  const FILT = { all: () => true, sched: f => (f.tags || []).includes("schedule-anchor"), disc: f => f.scope === "cross", miss: f => f.category === "Completeness", within: f => f.scope === "supporting" };
  const dname = run.docs.filter(d => (d.category || "dpr") === "dpr").map(d => d.name).join(", ");
  return <div className="wrap"><h2 style={{ marginTop: 0 }}><LuLibrary /> Review Library <span className="muted tiny">supporting documents for {dname}</span></h2>
    <div style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 14 }}>{run.verdict && <span className="tag" style={{ color: VCOL[run.verdict.state] }}>DPR: {run.verdict.label}</span>}<button className="btn ghost sm" onClick={goResult}>View DPR result</button></div>
    <h3 style={{ margin: "0 0 8px" }}><span className="n" style={{ marginRight: 8 }}>1</span>Upload supporting documents <span className="muted tiny">each type has its own section · values are extracted from every file</span></h3>
    <div className="grid g3">{CATS.map(([k, l, h]) => { const files = sup.filter(s => s.category === k); return <div className="card" key={k}><h3><LuLink2 /> {l}</h3><div className="muted tiny" style={{ minHeight: 32 }}>{h}</div>
      {files.map(s => <div key={s.id + k} className="tag" style={{ display: "flex", justifyContent: "space-between", gap: 6, margin: "6px 0" }}><span title={s.name}>{s.name.slice(0, 30)}<div className="tiny muted">{s.npages || "?"} pages · {s.tables ?? 0} tables · {s.facts ?? 0} parameters · {s.structures ?? 0} structure rows{run.cross ? ` · ${run.findings.filter(f => f.evidence.some(e => e.docid === s.id)).length} observations` : ""}</div></span><span style={{ cursor: "pointer" }} onClick={() => del(s.id)}><LuX /></span></div>)}
      <label className="btn ghost sm" style={{ marginTop: 8 }}><LuUpload /> Add files<input type="file" hidden multiple accept=".pdf,.docx,.xlsx,.xlsm,.pptx,.kml,.kmz,.dxf,.csv" onChange={e => { up(k, [...e.target.files]); e.target.value = "" }} /></label></div> })}</div>
    {err && <div className="disc" style={{ marginTop: 12 }}><LuTriangleAlert />{err}</div>}
    {busy && kind === "ingest" && <Pipeline job={job} kind="ingest" />}
    <h3 style={{ margin: "24px 0 8px" }}><span className="n" style={{ marginRight: 8 }}>2</span>Cross-validate against the technical schedules</h3>
    <div className="card"><p style={{ margin: "0 0 10px" }}>Every uploaded document — and the DPR itself — is compared with the <b>technical schedules</b>: structure counts and chainages, dimensions, quantities and parameters. Missing values, inconsistencies and discrepancies are reported with the page, chapter, table or drawing in both documents.</p>
      <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}><button className="btn" disabled={busy || !sup.length} onClick={runCross}><LuScanSearch /> {run.cross ? "Re-run cross-validation" : "Run cross-validation"}</button>
        <span className="tiny">{hasS ? <span style={{ color: "var(--grn)" }}><LuCheck /> Technical schedules: {sup.filter(s => s.category === "schedules").map(s => s.name).join(", ")}</span> : <span style={{ color: "var(--amb)" }}><LuTriangleAlert /> No technical schedule uploaded — documents will only be compared with the DPR.</span>}</span>
        {run.cross_stale && <span className="tag" style={{ color: "var(--amb)" }}>Documents changed since the last run</span>}</div></div>
    {busy && kind === "cross" && <Pipeline job={job} kind="cross" />}
    {run.cross && !busy && <>
      <h3 style={{ margin: "24px 0 8px" }}><span className="n" style={{ marginRight: 8 }}>3</span>Report of anomalies and discrepancies <span className="sp" />
        {["xlsx", "docx"].map(f => <a key={f} className="btn ghost sm" style={{ marginLeft: 6 }} href={`/api/runs/${run.id}/export.${f}?scope=cross`}><LuDownload /> {f.toUpperCase()}</a>)}</h3>
      <ScheduleCard run={run} sup={sup} />
      {M.length > 0 && <div className="card" style={{ marginTop: 16 }}><h3><LuTable2 /> Parameter comparison <span className="muted tiny">DPR value vs each supporting document</span></h3><div className="scroll"><table className="t"><thead><tr><th>Parameter</th><th>DPR</th>{sd.map(d => <th key={d.id}>{d.name.slice(0, 22)}<div className="tiny muted">{(CATS.find(c => c[0] === d.category) || [])[1]}</div></th>)}</tr></thead><tbody>{M.map(m => <tr key={m.key}><td>{m.label}</td><td><b>{m.dpr.value}</b> <span className="muted tiny">p.{m.dpr.plabel || m.dpr.page}</span></td>{sd.map(d => { const c = m.support[d.id]; return <td key={d.id}>{c ? <span style={{ color: c.match ? "var(--grn)" : "var(--red)", fontWeight: 600 }}>{c.match ? "✓" : "✗"} {c.value} <span className="muted tiny">p.{c.plabel || c.page}</span></span> : <span className="muted">—</span>}</td> })}</tr>)}</tbody></table></div></div>}
      <h3 style={{ margin: "20px 0 10px" }}>Observations <span className="muted tiny">click one for the evidence in both documents, the requirement relied upon and the suggested action</span></h3>
      {[["all", "All"], ["sched", "Against technical schedules"], ["disc", "Between documents"], ["miss", "Missing values & completeness"], ["within", "Inside each document"]].map(([k, l]) => <button key={k} className={"btn sm " + (xf === k ? "" : "ghost")} style={{ marginRight: 6, marginBottom: 8 }} onClick={() => setXf(k)}>{l} ({cross.filter(FILT[k]).length}) ({cross.filter(FILT[k]).length})</button>)}
      <BulkBar run={run} list={cross.filter(FILT[xf])} setRun={setRun} />
      {cross.filter(FILT[xf]).slice(0, 200).map((f, i) => <FindingRow key={f.id} f={f} i={i} sel={sel?.id === f.id} onClick={() => setSel(f)} />)}</>}
    {sel && <Drawer f={sel} focus={focus} onClose={() => { setSel(null); setFocus(null) }} decide={decide} runId={run.id} onUpdate={nf => { setRun({ ...run, findings: run.findings.map(x => x.id === nf.id ? nf : x) }); setSel(nf) }} />}
  </div>;
}

function BulkBar({ run, list, setRun }) {
  const [by, setBy] = useState("severity"); const [ask, setAsk] = useState(null); const [busy, setBusy] = useState(false); const [msg, setMsg] = useState("");
  const keys = by === "severity" ? SEV : [...new Set(list.map(f => f.category))];
  const groups = keys.map(k => { const L = list.filter(f => (by === "severity" ? f.severity : f.category) === k); return { k, L, pend: L.filter(f => !f.decision), acc: L.filter(f => f.decision === "accept").length } }).filter(g => g.L.length);
  const go = async (g, d) => { setBusy(true); const ids = (d === "accept" || d === "dismiss" ? g.pend : g.L).map(f => f.id);
    await api.post(`/api/runs/${run.id}/findings/bulk`, { ids, decision: d }); const S = new Set(ids);
    setRun(r => ({ ...r, findings: r.findings.map(f => S.has(f.id) ? { ...f, decision: d, status: d === "accept" ? "Accepted by officer" : d === "dismiss" ? "Dismissed by officer" : "For officer review" } : f) }));
    setMsg(`${ids.length} observations ${d === "accept" ? "confirmed" : d === "dismiss" ? "dismissed" : "reset"}`); setAsk(null); setBusy(false) };
  if (!groups.length) return null;
  return <div className="card bulk"><div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap", marginBottom: 8 }}><h3 style={{ margin: 0 }}>Review in bulk</h3><span className="muted tiny">decide a whole group in one click — you can still open any observation and change it</span><span className="sp" /><div className="fchips">{[["severity", "By severity"], ["category", "By category"]].map(([k, l]) => <button key={k} className={"fchip" + (by === k ? " on" : "")} onClick={() => { setBy(k); setAsk(null) }}>{l}</button>)}</div></div>
    {groups.map(g => { const key = g.k; const asking = ask && ask.k === key;
      return <div key={key} className="bulkrow">{by === "severity" ? <span className={"sev " + key} style={{ width: 78, textAlign: "center" }}>{key}</span> : <span className="tag" style={{ minWidth: 130 }}>{key}</span>}
        <span className="tiny" style={{ flex: 1 }}><b>{g.L.length}</b> observations · <b>{g.pend.length}</b> awaiting decision{g.acc > 0 && <span className="okt"> · ✓ {g.acc} confirmed</span>}</span>
        {asking ? <><span className="tiny">{ask.d === "accept" ? "Confirm" : "Dismiss"} {g.pend.length} {key} observations?</span><button className={"btn sm" + (ask.d === "accept" ? " ok" : "")} disabled={busy} onClick={() => go(g, ask.d)}>Yes, apply</button><button className="btn ghost sm" onClick={() => setAsk(null)}>Cancel</button></>
          : <><button className="btn sm" disabled={!g.pend.length} onClick={() => setAsk({ k: key, d: "accept" })}><LuCheck /> Confirm all {g.pend.length}</button><button className="btn ghost sm" disabled={!g.pend.length} onClick={() => setAsk({ k: key, d: "dismiss" })}>Dismiss all</button><button className="btn ghost sm" disabled={!g.L.some(f => f.decision)} onClick={() => go(g, "")}>Reset</button></>}</div> })}
    {msg && <div className="tiny okt" style={{ marginTop: 6 }}>✓ {msg}</div>}</div>;
}

function FindingRow({ f, i, sel, onClick }) {
  return <div className={"finding" + (sel ? " sel" : "")} style={{ animationDelay: Math.min(i, 20) * 25 + "ms" }} onClick={onClick}><span className={"sev " + f.severity}>{f.severity}</span><div><h5>{f.title}</h5><p>{f.description.slice(0, 170)}</p></div><div style={{ textAlign: "right" }}><span className="tag">{f.category}</span><div className={"tiny " + (f.decision === "accept" ? "okt" : "muted")}>{f.decision ? (f.decision === "accept" ? "✓ " : "") + f.status : "For officer review"}</div></div></div>;
}

function Register({ run, openFinding }) {
  const rows = run.findings; const [q, setQ] = useState("");
  const shown = rows.filter(f => !q || (f.title + f.id + f.evidence.map(e => e.doc + (e.chapter || "")).join(" ")).toLowerCase().includes(q.toLowerCase()));
  const pick = f => f.evidence.find(e => e.role === "target" || e.role === "dpr") || f.evidence[0] || {};
  const other = (f, t) => f.evidence.find(e => e !== t && ["support", "reference"].includes(e.role));
  return <div className="card"><h3><LuFileCheck2 /> Evidence register <span className="muted tiny">every observation → document · chapter · page · table/drawing · extracted value · clause relied upon · action</span></h3>
    <input placeholder="Filter by text, document or chapter…" value={q} onChange={e => setQ(e.target.value)} style={{ marginBottom: 10 }} />
    <div className="scroll" style={{ maxHeight: 640 }}><table className="t"><thead><tr><th>ID</th><th>Sev.</th><th>Observation</th><th>Document</th><th>Chapter / section</th><th>Page</th><th>Table / drawing</th><th>Value</th><th>Compared with</th><th>Requirement relied upon</th><th>Suggested action</th></tr></thead>
      <tbody>{shown.slice(0, 400).map(f => { const t = pick(f), o = other(f, t); return <tr key={f.id} style={{ cursor: "pointer" }} onClick={() => openFinding(f)}><td>{f.id}</td><td><span className={"sev " + f.severity}>{f.severity}</span></td><td>{f.title}</td><td>{t.doc}<div className="muted tiny">{ROLE[t.role] || ""}{t.doc_category && t.doc_category !== "dpr" ? " · " + t.doc_category : ""}</div></td><td className="tiny">{[t.chapter, t.section].filter(Boolean).join(" › ") || "—"}</td><td>{t.plabel || t.page}</td><td className="tiny">{[t.table, t.drawing_ref].filter(Boolean).join(" · ") || "—"}</td><td>{t.value ?? "—"}</td><td className="tiny">{o ? `${o.doc} p.${o.plabel || o.page}${o.value != null ? " = " + o.value : ""}` : "—"}</td><td className="tiny">{(f.requirement || {}).text}<div className="muted">{(f.requirement || {}).status}</div></td><td className="tiny">{f.action}</td></tr> })}</tbody></table></div></div>;
}


function Approval({ run, openFinding }) {
  const [D, setD] = useState(null); const me = sess() || {}; const [note, setNote] = useState(""); const [err, setErr] = useState("");
  const load = () => api.get(`/api/runs/${run.id}/approval`).then(setD); useEffect(() => { load() }, [run.findings.map(f => f.decision || "").join("")]);
  if (!D) return <Scan />;
  const { approval: A, summary: S, stages } = D; const cur = stages[A.current]; const closed = A.state !== "in_progress";
    const act = async action => { setErr(""); const r = await api.post(`/api/runs/${run.id}/approval`, { stage: A.current, action, comment: note }); if (r.error) setErr(r.error); else { setD(r); setNote("") } };
  const pct = S.total ? Math.round(S.decided / S.total * 100) : 0;
  return <div className="grid" style={{ gridTemplateColumns: "1.1fr 1fr", alignItems: "start" }}>
    <div className="grid">
      <div className="card"><h3><LuSparkles /> Consolidated summary <span className="muted tiny">across all documents and sections</span></h3><ul style={{ paddingLeft: 18, lineHeight: 1.8, margin: "6px 0" }}>{S.points.map((p, i) => <li key={i}>{p}</li>)}</ul>
        <div style={{ marginTop: 14 }} className="tiny muted">Officer decisions recorded: {S.decided}/{S.total}</div><div className="bar" style={{ marginTop: 4 }}><i style={{ width: pct + "%" }} /></div></div>
      <div className="card"><h3>By document</h3><table className="t"><thead><tr><th>Document</th><th>Type</th><th>Crit.</th><th>Major</th><th>Minor</th><th>Adv.</th></tr></thead><tbody>{S.documents.map((d, i) => <tr key={i}><td>{d.doc.slice(0, 40)}</td><td className="tiny muted">{d.category}</td><td>{d.Critical || 0}</td><td>{d.Major || 0}</td><td>{d.Minor || 0}</td><td>{d.Advisory || 0}</td></tr>)}</tbody></table></div>
      <div className="card"><h3>Key observations needing the approver's attention</h3>{S.top.length === 0 && <span className="muted">None.</span>}{S.top.map(t => <div key={t.id} className="finding" style={{ gridTemplateColumns: "auto 1fr auto" }} onClick={() => openFinding(run.findings.find(f => f.id === t.id))}><span className={"sev " + t.severity}>{t.severity}</span><div><h5>{t.id} · {t.title}</h5></div><span className="tag">{t.decision ? (t.decision === "accept" ? "confirmed" : "dismissed") : "undecided"}</span></div>)}</div></div>
    <div className="grid">
      <div className="card"><h3><LuShieldCheck /> Approval workflow <span className="muted tiny">DPR Cell hierarchy</span></h3>
        {stages.map((s, i) => { const st = A.stages[i]; const act = i === A.current && !closed; return <div key={s.id} style={{ display: "flex", gap: 12, padding: "10px 0", borderTop: i ? "1px solid var(--line)" : 0 }}>
          <div style={{ width: 30, height: 30, borderRadius: "50%", display: "grid", placeItems: "center", fontWeight: 700, flex: "none", background: st.status === "approved" ? "var(--grn)" : act ? "var(--saf)" : st.status === "rejected" ? "var(--red)" : "var(--line)", color: st.status === "pending" ? "var(--mut)" : "#fff", animation: act ? "pulse 1.4s infinite" : "none" }}>{st.status === "approved" ? <LuCheck /> : i + 1}</div>
          <div style={{ flex: 1 }}><b>{s.name}</b> <span className="tag">{s.office}</span><div className="tiny muted">{s.roles.join(" → ")}</div><div className="tiny">{s.purpose}</div>
            {st.actor && <div className="tiny" style={{ marginTop: 4, color: st.status === "approved" ? "var(--grn)" : "var(--amb)" }}>{st.status} by {st.actor} ({st.role}) · {st.at}{st.comment ? " — “" + st.comment + "”" : ""}</div>}</div></div> })}
        {closed && <div className="disc" style={{ marginTop: 10, color: A.state === "approved" ? "var(--grn)" : "var(--red)" }}><LuCheck /> Workflow {A.state}.</div>}</div>
      {!closed && <div className="card"><h3>Your action — {me.role}</h3>
        <div className="tiny muted" style={{ marginBottom: 8 }}>Signed in as <b>{me.name}</b> · {me.office}. The DPR is currently at stage {A.current + 1}: <b>{cur.name}</b> ({cur.office}).</div>
        {me.stage_idx !== A.current ? <div className="disc"><LuClock3 /> {me.stage_idx < A.current ? "Your stage has already acted on this DPR." : "This DPR has not reached your stage yet."} You can still read everything; actions open when it is with your office.</div> : <>
          <label>Comment</label><input value={note} onChange={e => setNote(e.target.value)} placeholder="Required to comment, return or reject" />
          {err && <div className="disc" style={{ marginTop: 10 }}><LuTriangleAlert />{err}</div>}
          <div style={{ display: "flex", gap: 8, marginTop: 12, flexWrap: "wrap" }}>{(me.final || me.stage_idx === 0) && <button className="btn sm" onClick={() => act("approve")}><LuCheck /> Approve & forward</button>}<button className="btn ghost sm" onClick={() => act("recommend")}>Comment</button><button className="btn ghost sm" onClick={() => act("return")}>Return for rework</button><button className="btn ghost sm" onClick={() => act("reject")}>Reject</button></div>
          <div className="tiny muted" style={{ marginTop: 8 }}>{(me.final || me.stage_idx === 0) ? (me.final ? "As the final officer of this stage you can approve and forward." : "At Level 1 any PIU officer can approve and forward.") : `Only ${cur.final_role} can approve this stage; you can comment, return or reject.`} Critical observations must be decided before approval. Every action notifies all levels.</div></>}</div>}
      <div className="card"><h3>Audit trail</h3>{A.log.length === 0 && <span className="muted">No actions yet.</span>}{[...A.log].reverse().map((e, i) => <div key={i} className="ev" style={{ cursor: "default", borderColor: e.action === "approve" ? "var(--grn)" : e.action === "recommend" ? "var(--blu)" : "var(--amb)" }}><b>{e.action.toUpperCase()}</b> · {e.stage_name} · {e.role} ({e.actor})<div className="muted tiny">{e.at} · snapshot: {e.snapshot.total} obs, {e.snapshot.critical} Critical, {e.snapshot.undecided_critical} undecided</div>{e.comment && <q>{e.comment}</q>}</div>)}
        <a className="btn ghost sm" href={`/api/runs/${run.id}/export.summary`}><LuDownload /> Summary & approval record (.docx)</a></div></div></div>;
}

function Extracted({ run }) {
  const [X, setX] = useState(null); const [di, setDi] = useState(0); const [tab, setTab] = useState("parameters");
  useEffect(() => { api.get(`/api/runs/${run.id}/extraction`).then(setX) }, [run.id, run.docs.length]);
  if (!X) return <div><Scan /><div className="muted tiny" style={{ marginTop: 6 }}>Reading structured data from every document…</div></div>;
  const e = X[Math.min(di, X.length - 1)]; const TABS = [["parameters", "Parameters"], ["tables", "Tables"], ["structures", "Structure register"], ["boq_totals", "BOQ / cost totals"], ["drawings", "Drawing sheets"], ["drawing_ocr", "Drawing OCR"], ["codes", "Code citations"], ["outline", "Chapters"]];
  const rows = e[tab] || []; const cols = rows[0] ? Object.keys(rows[0]).filter(k => k !== "key") : [];
  return <div className="card"><h3><LuTable2 /> Extracted information <span className="muted tiny">structured data pulled from each document, with page references</span></h3>
    <div className="tabs" style={{ marginTop: 0 }}>{X.map((d, i) => <button key={d.id} className={di === i ? "on" : ""} onClick={() => setDi(i)}>{d.doc.slice(0, 28)}</button>)}<span className="sp" /><a className="btn ghost sm" href={`/api/runs/${run.id}/extraction.xlsx`}><LuDownload /> All extracted data (.xlsx)</a></div>
    <div className="tabs">{TABS.map(([k, l]) => <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l} ({(e[k] || []).length})</button>)}</div>
    {rows.length === 0 ? <span className="muted">Nothing of this kind was found in this document.</span> : <div className="scroll"><table className="t"><thead><tr>{cols.map(c => <th key={c}>{c.replace(/_/g, " ")}</th>)}</tr></thead><tbody>{rows.slice(0, 400).map((r, i) => <tr key={i}>{cols.map(c => <td key={c} className={typeof r[c] === "string" && r[c].length > 60 ? "tiny" : ""}>{String(r[c] ?? "")}</td>)}</tr>)}</tbody></table></div>}</div>;
}

function Review({ runId, onBack, goSupport, reverify, tplOpen }) {
  const [run, setRun] = useState(null); const [sev, setSev] = useState("All"); const [cat, setCat] = useState("All"); const [sel, setSel] = useState(null); const [view, setView] = useState("dpr"); const [focus, setFocus] = useState(null); const pickF = f => { setFocus(null); setSel(f) }; const [tpl, setTpl] = useState(!!tplOpen); const tplRef = useRef();
  useEffect(() => { if (tpl) setTimeout(() => tplRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 200) }, [tpl, !!tplOpen]);
  useEffect(() => { api.get("/api/runs/" + runId).then(setRun) }, [runId]);
  useEffect(() => { if (run) { api.post("/api/visit", { run: runId, tab: view }); window.__ctx = { run: runId, view: ({ dpr: "IRC/MoRTH verification", cross: "Supporting documents & cross-validation", register: "Evidence register", extract: "Extracted data", approval: "Summary & approval" })[view] } } return () => { window.__ctx = null } }, [view, !!run]);
  const [hidePrompt, setHidePrompt] = useState(ls("tpl_" + runId) === "1");
  const cats = useMemo(() => run ? ["All", ...Object.keys(run.stats.by_category)] : [], [run]);
  const baseF = run ? run.findings.filter(f => (f.scope || "dpr") === "dpr") : [];
  const shown = run ? run.findings.filter(f => (f.scope || "dpr") === "dpr" && (sev === "All" || f.severity === sev) && (cat === "All" || f.category === cat)) : [];
  const decide = async (f, d) => { await api.patch(`/api/runs/${run.id}/findings/${f.id}`, { decision: d }); const nf = { ...f, decision: d, status: d === "accept" ? "Accepted by officer" : d === "dismiss" ? "Dismissed by officer" : "For officer review" }; setRun({ ...run, findings: run.findings.map(x => x.id === f.id ? nf : x) }); setSel(nf) };
  const urgent = run ? (run.stats.by_severity.Critical || 0) + (run.stats.by_severity.Major || 0) : 0; const score = run ? Math.round(urgent / Math.max(1, run.stats.total) * 100) : 0;
  return <div className="wrap"><button className="btn ghost sm" onClick={onBack}><LuArrowLeft /> Upload another DPR</button><h2 style={{ margin: "12px 0" }}><LuScanSearch /> {run ? run.docs.filter(d => (d.category || "dpr") === "dpr").map(d => d.name).join(", ") : "Review"} <span className="muted tiny">{run ? run.created + " · compared with " + run.profile_name : ""}</span></h2>
    {!run && <div className="muted">Loading analysis…</div>}
    {run && <>
      <Verdict run={run} hide={hidePrompt} setHide={v => { localStorage.setItem("tpl_" + runId, v ? "1" : "0"); setHidePrompt(v) }} goStandards={() => setTpl(true)} reverify={reverify} />
      {tpl && <div ref={tplRef} className="card" style={{ marginBottom: 14, borderLeft: "6px solid var(--saf)" }}><div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}><LuBookOpen style={{ fontSize: 26 }} /><div style={{ flex: 1, minWidth: 260 }}><h3 style={{ margin: 0 }}>Verify against other IRC / MoRTH documents <span className="muted tiny">optional</span></h3><div className="tiny muted">Download the rule template, fill in the requirements from your IRC / MoRTH document, upload it below, then re-verify this DPR.</div></div><button className="btn sm" onClick={reverify}>Re-verify DPR now</button><button className="btn ghost sm" onClick={() => setTpl(false)}>Close</button></div><div style={{ marginTop: 12 }}><Library embedded /></div></div>}
      <FlowSteps run={run} setView={setView} view={view} goSupport={goSupport} />
      <div className="tabs" style={{ marginTop: 18 }}>{[["dpr", "IRC / MoRTH verification"], ["register", "Evidence register"], ["extract", "Extracted data"], ["structs", "Structures register"], ...((run.support || []).some(s => /\.(kmz|kml)$/i.test(s.name || "")) ? [["map", "Alignment map"]] : []), ["quality", "Review quality"], ["approval", "Summary & approval"]].map(([k, l]) => <button key={k} className={view === k ? "on" : ""} onClick={() => setView(k)}>{l}{k === "cross" && run.cross ? ` (${run.cross.n_cross + run.cross.n_supporting})` : ""}</button>)}</div>
      {view === "register" && <Register run={run} openFinding={pickF} />}{view === "extract" && <Extracted run={run} />}{view === "map" && <AlignmentMap run={run} openFinding={pickF} />}{view === "structs" && <StructuresTab run={run} />}{view === "quality" && <QualityTab run={run} />}{view === "approval" && <Approval run={run} openFinding={pickF} />}
      {view === "dpr" && <><div className="card filters">
        <div className="frow"><span className="flabel">Severity</span><div className="fchips">{["All", ...SEV].map(k => <button key={k} className={"fchip" + (sev === k ? " on" : "")} onClick={() => setSev(k)}>{k}<b>{baseF.filter(f => (cat === "All" || f.category === cat) && (k === "All" || f.severity === k)).length}</b></button>)}</div></div>
        <div className="frow"><span className="flabel">Category</span><div className="fchips">{cats.map(k => <button key={k} className={"fchip" + (cat === k ? " on" : "")} onClick={() => setCat(k)}>{k}<b>{baseF.filter(f => (sev === "All" || f.severity === sev) && (k === "All" || f.category === k)).length}</b></button>)}</div></div>
        <div className="frow fmeta" style={{ gridTemplateColumns: "1fr auto" }}><span className="muted tiny">{`Showing ${shown.length} of ${baseF.length} observations`}</span>{(sev !== "All" || cat !== "All") && <button className="linkbtn" onClick={() => { setSev("All"); setCat("All") }}>Clear filters</button>}</div></div>
      <details className="tiny muted" style={{ margin: "0 0 10px" }}><summary style={{ cursor: "pointer" }}>How severities are assigned</summary><div style={{ lineHeight: 1.6, marginTop: 4 }}><b>Critical</b> – affects approval (figures or facts that change the sanctioned basis). <b>Major</b> – material deviation to resolve before acceptance. <b>Minor</b> – completeness / hygiene for the next revision. <b>Advisory</b> – for awareness; context-dependent or not officially verifiable.</div></details>
      <BulkBar run={run} list={shown} setRun={setRun} />
      {shown.slice(0, 300).map((f, i) => <FindingRow key={f.id} f={f} i={i} sel={sel?.id === f.id} onClick={() => pickF(f)} />)}</>}
      {sel && <Drawer f={sel} onClose={() => setSel(null)} decide={decide} runId={run.id} onUpdate={nf => { setRun({ ...run, findings: run.findings.map(x => x.id === nf.id ? nf : x) }); setSel(nf) }} />}</>}</div>;
}

const evPick = (f, focus) => { const i = focus ? f.evidence.findIndex(e => e.docid === focus.docid && e.page === focus.page) : -1; return i >= 0 ? i : Math.max(0, f.evidence.findIndex(x => x.role === "target" || x.role === "dpr")) };
function Drawer({ f, focus, onClose, decide, runId, onUpdate }) {
  const [ei, setEi] = useState(evPick(f, focus)); const [img, setImg] = useState(null); const e = f.evidence[ei];
  useEffect(() => { setEi(evPick(f, focus)) }, [f.id]);
  useEffect(() => { let url; setImg(null); if (!e || e.docid === "baseline") return; const boxes = e.loc?.box ? [{ box: e.loc.box, role: e.role }] : [];
    fetch("/api/page", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ docid: e.docid, page: e.page, boxes, width: 900 }) }).then(r => r.blob()).then(b => { url = URL.createObjectURL(b); setImg(url) }); return () => url && URL.revokeObjectURL(url) }, [f.id, ei]);
  const rq = f.requirement || {};
  return <div className="drawer"><div className="l"><div style={{ display: "flex", justifyContent: "space-between" }}><span className={"sev " + f.severity}>{f.severity}</span><button className="btn ghost sm" onClick={onClose}><LuX /></button></div>
    <h3 style={{ fontSize: 18, margin: "10px 0" }}>{f.id} · {f.title}</h3><p>{f.description}</p>
    {f.ai_observation && <div className="card" style={{ background: "#eaf1ff" }}><h3><LuSparkles /> AI review <span className="tag">grounded in evidence</span></h3><p style={{ margin: "6px 0" }}>{f.ai_observation}</p>{f.ai_action && <p style={{ margin: "6px 0" }}><b>Suggested action:</b> {f.ai_action}</p>}<div className="tiny muted">Drafted by Gemini from the evidence shown; the officer decides.</div></div>}
    <h4>Evidence</h4>{f.evidence.map((x, i) => <div key={i} className={"ev " + x.role + (i === ei ? " on" : "")} onClick={() => setEi(i)}><b>{ROLE[x.role] || "Evidence"}</b> · {x.doc} · p.{x.plabel || x.page}{x.table ? " · " + x.table : ""}{(x.chapter || x.section) && <div className="muted tiny">{[x.chapter, x.section].filter(Boolean).join(" › ")}{x.drawing_ref ? " · " + x.drawing_ref : ""}</div>}<q>“{(x.quote || "").slice(0, 220)}”</q>{x.verified === true && <span className="tag" style={{ color: "var(--grn)" }}>✓ quote found on cited page</span>}{x.verified === false && <span className="tag" style={{ color: "var(--amb)" }}>⚠ quote not matched – verify manually</span>}</div>)}
    {rq.text && <><h4>Basis relied on</h4><div className="fsmall">{rq.text}<br /><span className="tag">{rq.status || "—"}</span> {rq.source && <span className="muted">{rq.source}</span>}</div></>}
    {f.severity_reason && <div className="fsmall" style={{ marginTop: 10 }}><b>Why {f.severity}:</b> {f.severity_reason}</div>}{rq.clause_note && <div className="fsmall" style={{ marginTop: 6 }}>{rq.clause_note}</div>}<h4>Suggested compliance action</h4><div>{f.action}</div>
    <div className="fsmall" style={{ marginTop: 8 }}>Confidence {Math.round(f.confidence * 100)}% · check {f.check} · {f.grounded === true ? "all evidence verified in source" : f.grounded === false ? "some evidence unverified" : "derived by calculation"}</div>
    <div style={{ display: "flex", gap: 8, marginTop: 18 }}><button className={"btn sm" + (f.decision === "accept" ? " ok" : "")} onClick={() => decide(f, "accept")}><LuCheck /> {f.decision === "accept" ? "Confirmed" : "Confirm observation"}</button><button className="btn ghost sm" onClick={() => decide(f, "dismiss")}>Dismiss</button><button className="btn ghost sm" onClick={() => decide(f, "")}>Reset</button></div>
    <div className="fsmall" style={{ marginTop: 8 }}>Status: <b className={f.decision === "accept" ? "okt" : ""}>{f.status}</b></div>{!f.ai_observation && window.__ai && <button className="btn ghost sm" style={{ marginTop: 10 }} onClick={async () => { const r = await fetch(`/api/runs/${runId}/findings/${f.id}/explain`, { method: "POST", headers: hdrs() }).then(r => r.json()); if (!r.error) onUpdate(r); else alert(r.error) }}><LuSparkles /> Explain with AI</button>}</div>
    <div className="r">{e && e.docid === "baseline" ? <div className="card" style={{ margin: 14 }}><h3><LuShieldCheck /> IRC / MoRTH standards baseline</h3><p className="muted">This requirement comes from the built-in baseline, not from an uploaded document, so there is no page to show. The text relied upon is quoted on the left.</p><blockquote style={{ margin: 0, padding: "8px 12px", background: "#f4f6fb", borderRadius: 8 }}>{e.quote}</blockquote></div> : img ? <img src={img} alt="evidence page" /> : <Scan />}<div className="fsmall" style={{ textAlign: "center", marginTop: 6 }}>{e && (e.docid === "baseline" ? e.doc : `${e.doc} · page ${e.plabel || e.page}`)}</div></div></div>;
}


function Library({ embedded }) {
  const [packs, setPacks] = useState([]); const [msg, setMsg] = useState(""); const [open, setOpen] = useState(null);
  const load = () => api.get("/api/library").then(setPacks); useEffect(() => { load() }, []);
  const up = async fs => { const f = new FormData(); f.append("file", fs[0]); setMsg("Importing…"); const r = await fetch("/api/library", { method: "POST", body: f }).then(r => r.json()); setMsg(r.error ? "✗ " + r.error : `✓ ${r.name}: ${r.rules.length} rules. ` + (r.warnings || []).join(" ")); load(); if (!r.error) setOpen(r.id) };
  const patch = async (id, b) => { await api.patch("/api/library/" + id, b); load() };
  const del = async id => { await fetch("/api/library/" + id, { method: "DELETE", headers: hdrs() }); load() };
  return <div className={embedded ? "" : "wrap"}><p className="muted" style={{ marginTop: 0 }}>Optional: attach your own IRC / MoRTH requirements using the Excel template. Enabled packs are applied on top of every DPR analysis.</p>
    <div className="grid g2"><div className="card"><h3>1 · Download the template</h3><p className="muted">Fill one row per code edition and one row per checkable requirement (code, clause, parameter, operator, value, unit, severity). Dropdowns guide each column; a ParameterKeys sheet lists what can be checked.</p><a className="btn" href="/api/library/template.xlsx"><LuDownload /> Standards Pack Template (.xlsx)</a>
      <h3 style={{ marginTop: 18 }}>2 · Upload</h3><Drop onFiles={up} label="Filled template (.xlsx/.csv) or an IRC/MoRTH PDF" accept=".xlsx,.csv,.pdf,.docx" /><div className="tiny" style={{ marginTop: 8 }}>{msg}</div></div>
      <div className="card"><h3><LuShieldCheck /> How it is used</h3><ul className="muted" style={{ lineHeight: 1.9, paddingLeft: 18 }}><li><b>Template rows</b> are enforced as soon as the pack is enabled.</li><li><b>PDF uploads</b> only yield <i>candidate</i> rules – nothing is enforced until an officer switches it on.</li><li>Findings cite the pack, code, edition and clause and are tagged <span className="tag">officer-supplied</span>.</li><li>Code editions in a pack extend the edition catalogue.</li><li>Packs are applied to every review while enabled.</li></ul></div></div>
    <div className="card" style={{ marginTop: 16 }}><h3>Packs</h3>{packs.length === 0 && <span className="muted">No packs yet – the built-in public-mirror IRC edition catalogue is always used.</span>}
      {packs.map(p => <div key={p.id} style={{ borderTop: "1px solid var(--line)", padding: "10px 0" }}><div style={{ display: "flex", gap: 12, alignItems: "center" }}><button className={"sw " + (p.enabled ? "on" : "")} onClick={() => patch(p.id, { enabled: !p.enabled })} /><b>{p.name}</b><span className="tag">{p.kind === "template" ? "template" : "auto-extracted"}</span><span className="muted tiny">{p.rules.length} rules · {p.codes.length} codes · {p.created}</span><span className="sp" /><button className="btn ghost sm" onClick={() => setOpen(open === p.id ? null : p.id)}>{open === p.id ? "Hide" : "Rules"}</button><button className="btn ghost sm" onClick={() => del(p.id)}><LuX /></button></div>
        {open === p.id && <div className="scroll" style={{ marginTop: 8 }}><table className="t"><thead><tr><th>ID</th><th>Code · clause</th><th>Check</th><th>Severity</th><th>Enforce</th></tr></thead><tbody>{p.rules.map(r => <tr key={r.id}><td>{r.id}</td><td>{r.code}{r.edition ? ":" + r.edition : ""} · {r.clause}<div className="muted tiny">{(r.text || "").slice(0, 150)}</div></td><td>{r.key ? `${r.key} ${r.op} ${r.value} ${r.unit}` : <span className="muted">text only</span>}</td><td><span className={"sev " + r.severity}>{r.severity}</span></td><td>{r.key ? <button className={"sw " + (r.status === "approved" ? "on" : "")} onClick={() => patch(p.id, { rules: { [r.id]: r.status === "approved" ? "disabled" : "approved" } })} /> : "—"}</td></tr>)}</tbody></table></div>}</div>)}</div></div>;
}

export default function App() {
  const [me, setMe] = useState(sess()); const [view, setView] = useState("home"); const [runId, setRunId0] = useState(ls("activeRun") || null); const [tplRun, setTplRun] = useState(null); const [h, setH] = useState({}); const [busy, setBusy] = useState(null);
  const setRunId = id => { setRunId0(id); try { id ? localStorage.setItem("activeRun", id) : localStorage.removeItem("activeRun") } catch { } };
  useEffect(() => { api.get("/api/health").then(x => { window.__ai = !!x.ai; setH(x) }).catch(() => { }) }, []);
  useEffect(() => { if (!me) return; const f = () => api.post("/api/heartbeat", { run: window.__ctx?.run || runId, view: window.__ctx?.view || ({ home: "Home", result: "DPR result", library: "Review Library", report: "Review report", dash: "Dashboard", standards: "Rule template" })[view] }); f(); const t = setInterval(f, 5000); return () => clearInterval(t) }, [me, view, runId]);
  if (!me) return <Login onIn={setMe} />;
  const open = id => { setRunId(id); setView("result") };
  const openSupport = id => { setRunId(id); setView("library") };
  const signOut = async () => { await api.post("/api/logout"); localStorage.removeItem("officer"); setMe(null); setView("home") };
  const reverify = async rid => { const id = rid || runId; if (!id) return; setBusy("Re-verifying the DPR with your requirements…"); const r = await api.post(`/api/runs/${id}/reverify`); const j = await pollJob(r.job); setBusy(null); if (!j.error) { setTplRun(null); open(id) } else alert(j.error) };
  const N = [["home", LuHouse, "Home"], ...(runId ? [["result", LuScanSearch, "DPR Result"]] : []), ["library", LuLibrary, "Review Library"], ["report", LuFileCheck2, "Review Report"], ["dash", LuActivity, "Approval Dashboard"]];
  return <><div className="top"><div className="brand"><i><Logo /></i><div>DPR Saarthi<small>AI-assisted DPR review</small></div></div>
    <div className="nav">{N.map(([k, I, l]) => <button key={k} className={view === k ? "on" : ""} onClick={() => { setView(k); setTplRun(null) }}><I />{l}</button>)}</div><span className="sp" />
    <LangToggle /><Bell openRun={open} openSupport={openSupport} goStandards={rid => { setRunId(rid); setTplRun(rid); setView("result") }} />
    <div className="whoami"><LuUserRound /><div><b>{me.name}</b><small>{me.role} · {me.stage_name}</small></div></div><button className="btn ghost sm" onClick={signOut}><LuLogOut /> Sign out</button></div>
    {h.ok && h.api !== 12 && <div className="disc" style={{ margin: "10px 28px", color: "#b3261e", borderColor: "#e5384d" }}><LuTriangleAlert /> The server running on this port is an older version than this screen. Close it and double-click START_DPR_GUARDIAN.bat in the project folder, then refresh.</div>}
    {busy && <div className="disc" style={{ margin: "10px 28px" }}><LuScanSearch /> {busy}</div>}
    {view === "home" && <Home openRun={open} />}
    {view === "result" && runId && <Review key={runId + (tplRun === runId ? "t" : "")} runId={runId} tplOpen={tplRun === runId} onBack={() => setView("home")} goSupport={() => setView("library")} reverify={() => reverify(runId)} />}
    {view === "library" && <SupportPage runId={runId} setRunId={setRunId} goResult={() => setView("result")} />}
    {view === "report" && <ReportPage runId={runId} setRunId={setRunId} goResult={() => setView("result")} goSupport={() => setView("library")} />}
    {view === "dash" && <Dashboard openRun={open} me={me} />}
    <Faq /></>;
}
