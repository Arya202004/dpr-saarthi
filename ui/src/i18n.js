// Runtime Hindi / English switch for the whole portal.
// Text nodes and placeholder / title attributes are translated through an exact-match dictionary (hi.json) plus patterns for strings that carry numbers.
// The English original of every node is remembered, so switching back restores it exactly. Text taken from the documents themselves (observation wording,
// quotes, file names) is not translated: it stays as written in the source.
import HI from "./hi.json";

const r = (re, f) => [re, f];
const n = x => x;
const SEVHI = { Critical: "अति गंभीर", Major: "प्रमुख", Minor: "मामूली", Advisory: "सलाहात्मक" };
const PAT = [
  r(/^(\d+) pages? · (\d+) tables · (\d+) parameters · (\d+) structure rows$/, (a, b, c, d) => `${a} पृष्ठ · ${b} तालिकाएँ · ${c} पैरामीटर · ${d} संरचना पंक्तियाँ`),
  r(/^· (\d+) tables · (\d+) parameters · (\d+) structure rows$/, (a, b, c) => `· ${a} तालिकाएँ · ${b} पैरामीटर · ${c} संरचना पंक्तियाँ`),
  r(/^(\d+) pages?$/, a => `${a} पृष्ठ`), r(/^(\d+) obs$/, a => `${a} अवलोकन`), r(/^(\d+) observations?$/, a => `${a} अवलोकन`),
  r(/^· (\d+) observations?$/, a => `· ${a} अवलोकन`), r(/^(\d+) uploaded$/, a => `${a} अपलोड किए`), r(/^Stage (\d+) of 4$/, a => `चरण ${a} / 4`),
  r(/^p\.(\d+)( · (\d+) obs)?$/, (a, _b, c) => `पृ.${a}${c ? ` · ${c} अवलोकन` : ""}`),
  r(/^(\d+) (s|min) ago$/, (a, u) => `${a} ${u === "s" ? "सेकंड" : "मिनट"} पहले`),
  r(/^At (.+)$/, (a, t) => `${t(a)} पर`), r(/^in progress at (.+)$/, (a, t) => `${t(a)} पर प्रगति में`),
  r(/^Level (\d) · (.+)$/, (a, b, t) => `स्तर ${a} · ${t(b)}`), r(/^Approver: (.+)$/, (a, t) => `अनुमोदक: ${t(a)}`),
  r(/^Anchor: (.+)$/, a => `आधार: ${a}`), r(/^(\d+) document\(s\) compared\.?$/, a => `${a} दस्तावेज़ों की तुलना की गई।`),
  r(/^of (\d+) parameter comparisons differ$/, a => `${a} पैरामीटर तुलनाओं में से भिन्न`),
  r(/^(\d+) (Critical|Major|Minor|Advisory)$/, (a, k) => `${a} ${SEVHI[k]}`),
  r(/^(\d+) observations in total\.$/, a => `कुल ${a} अवलोकन।`),
  r(/^No Critical deviations, but (\d+) Major deviation\(s\) need correction before acceptance\.$/, a => `कोई अति गंभीर विचलन नहीं, किंतु स्वीकृति से पहले ${a} प्रमुख विचलनों में सुधार आवश्यक है।`),
  r(/^(\d+) Critical deviation\(s\) affect the sanctioned basis and must be resolved first\.$/, a => `${a} अति गंभीर विचलन स्वीकृत आधार को प्रभावित करते हैं और पहले सुलझाए जाने चाहिए।`),
  r(/^No Critical observations, but (\d+) Major observation\(s\) need resolution before acceptance\.$/, a => `कोई अति गंभीर अवलोकन नहीं, किंतु स्वीकृति से पहले ${a} प्रमुख अवलोकनों का समाधान आवश्यक है।`),
  r(/^(\d+) Critical observation\(s\) affect the sanctioned basis; the DPR should not proceed until they are resolved\.$/, a => `${a} अति गंभीर अवलोकन स्वीकृत आधार को प्रभावित करते हैं; इनके समाधान तक DPR आगे नहीं बढ़ना चाहिए।`),
  r(/^No Critical or Major observations were found\.$/, () => "कोई अति गंभीर या प्रमुख अवलोकन नहीं मिला।"),
  r(/^Including the supporting documents and cross-validation: (\d+) Critical and (\d+) Major observation\(s\) across (\d+); (\d+) of the Critical and (\d+) of the Major arise outside the DPR itself\.$/,
    (a, b, c, d, e) => `सहायक दस्तावेज़ों और क्रॉस-सत्यापन सहित: कुल ${c} में से ${a} अति गंभीर और ${b} प्रमुख अवलोकन; इनमें ${d} अति गंभीर और ${e} प्रमुख DPR से बाहर के हैं।`),
  r(/^Cross-validation against the technical schedules is complete: (\d+) anomalies \/ discrepancies reported\.$/, a => `तकनीकी अनुसूचियों के विरुद्ध क्रॉस-सत्यापन पूर्ण: ${a} विसंगतियाँ / अंतर दर्ज।`),
  r(/^(.+): (Valid|Valid with revisions required|Not valid as submitted) — (\d+) Critical, (\d+) Major\.$/, (nm, lab, c, m, t) => `${nm}: ${t(lab)} — ${c} अति गंभीर, ${m} प्रमुख।`),
  r(/^(.+) \((.+)\) (commented|approved|returned|rejected) on “(.+)”\.(?: Comment: (.*))?$/, (who, role, act, nm, cm, t) => `${who} (${t(role)}) ने “${nm}” पर ${({ commented: "टिप्पणी की", approved: "अनुमोदन दिया", returned: "पुनः कार्य हेतु लौटाया", rejected: "अस्वीकृत किया" })[act]}।${cm ? " टिप्पणी: " + cm : ""}`),
  r(/^IRC \/ MoRTH verification: (\d+) Critical\/Major still undecided \((\d+) decided by this officer\)$/, (a, b) => `IRC / MoRTH सत्यापन: ${a} अति गंभीर/प्रमुख पर निर्णय शेष (${b} इस अधिकारी द्वारा तय)`),
  r(/^Cross-validation: (\d+) Critical\/Major still undecided \((\d+) decided by this officer\)$/, (a, b) => `क्रॉस-सत्यापन: ${a} अति गंभीर/प्रमुख पर निर्णय शेष (${b} इस अधिकारी द्वारा तय)`),
  r(/^Only (.+) can approve this stage; you can comment, return or reject\.$/, (a, t) => `इस चरण को केवल ${t(a)} अनुमोदित कर सकते हैं; आप टिप्पणी, वापसी या अस्वीकृति कर सकते हैं।`),
  r(/^verified — (\d+) hash-chained entr(?:y|ies)$/, a => `सत्यापित — ${a} हैश-शृंखलाबद्ध प्रविष्टियाँ`), r(/^BROKEN at entry (\d+)$/, a => `प्रविष्टि ${a} पर भंग`),
  r(/^Showing (\d+) of (\d+) observations$/, (a, b) => `${b} में से ${a} अवलोकन दिखाए जा रहे हैं`), r(/^Page (\d+)$/, a => `पृष्ठ ${a}`), r(/^(\d+) observations on this page$/, a => `इस पृष्ठ पर ${a} अवलोकन`),
  r(/^All \((\d+)\)$/, a => `सभी (${a})`), r(/^(\d+) document\(s\) compared · (\d+) structures listed in the schedule\. Findings are listed below\.$/, (a, b) => `${a} दस्तावेज़ों की तुलना · अनुसूची में ${b} संरचनाएँ सूचीबद्ध। निष्कर्ष नीचे सूचीबद्ध हैं।`),
  r(/^Technical schedules: (.+)$/, a => `तकनीकी अनुसूचियाँ: ${a}`), r(/^(\d+) pages? · (\d+) tables · (\d+) parameters · (\d+) structure rows · (\d+) observations?$/, (a, b, c, d, e) => `${a} पृष्ठ · ${b} तालिकाएँ · ${c} पैरामीटर · ${d} संरचना पंक्तियाँ · ${e} अवलोकन`),
  r(/^(\d+) more listed in section 1 \/ 3 above\.$/, a => `${a} और ऊपर अनुभाग 1 / 3 में सूचीबद्ध हैं।`),
  r(/^\((\d+) to prioritise\)$/, a => `(${a} प्राथमिकता हेतु)`),
  r(/^(.*) · compared with (.+)$/, (a, b, t) => `${a} · तुलना: ${t(b)}`),
  r(/^(.*) · generated (.*) · verified against (.*)$/, (a, b, c, t) => `${a} · तैयार: ${b} · सत्यापन आधार: ${t(c)}`),
  r(/^Officer decisions recorded on (\d+); (\d+) Critical\/Major still undecided\. Approval workflow: (.+)\.$/, (a, b, c, t) => `अधिकारी निर्णय ${a} पर दर्ज; ${b} अति गंभीर/प्रमुख पर निर्णय शेष। अनुमोदन कार्यप्रवाह: ${t(c.replace(/^in progress at /, "")) } पर प्रगति में।`),
  r(/^(\d+) structure\(s\) in the Technical Schedule are not found in (.+)$/, (a, b) => `तकनीकी अनुसूची की ${a} संरचनाएँ ${b} में नहीं मिलीं`),
];

let lang = "en"; try { lang = localStorage.getItem("lang") || "en" } catch { }
const orig = new WeakMap(); const origAttr = new WeakMap();
function tr(s) {
  if (!s) return s; const t = s.trim(); if (!t) return s;
  let out = HI[t];
  if (out == null) { const lead = s.match(/^\s*/)[0]; const tail = s.match(/\s*$/)[0]; if (HI[s] != null) return HI[s];                       // keys with meaningful spaces
    for (const [re, f] of PAT) { const m = t.match(re); if (m) { out = f(...m.slice(1), x => tr(x)); break } }
    if (out == null) return s; return lead + out + tail }
  return s.replace(t, out);
}
const SKIP = new Set(["SCRIPT", "STYLE", "TEXTAREA", "INPUT", "CODE"]);
function node(n) {
  if (n.nodeType === 3) {
    if (!n.parentNode || SKIP.has(n.parentNode.nodeName)) return;
    const o = orig.get(n);
    if (lang === "hi") { if (o && n.nodeValue === o.out) return; const cur = n.nodeValue; const out = tr(cur); if (out !== cur) { orig.set(n, { en: cur, out }); n.nodeValue = out } else orig.delete(n) }
    else if (o) { if (n.nodeValue === o.out) n.nodeValue = o.en; orig.delete(n) }
  } else if (n.nodeType === 1) {
    if (SKIP.has(n.nodeName) && n.nodeName !== "INPUT") return;
    for (const a of ["placeholder", "title"]) if (n.hasAttribute && n.hasAttribute(a)) {
      const m = origAttr.get(n) || {}; const v = n.getAttribute(a);
      if (lang === "hi") { if (m[a] && v === m[a].out) continue; const out = tr(v); if (out !== v) { m[a] = { en: v, out }; origAttr.set(n, m); n.setAttribute(a, out) } }
      else if (m[a]) { if (v === m[a].out) n.setAttribute(a, m[a].en); delete m[a] }
    }
    if (n.nodeName === "INPUT") return;
    for (const c of n.childNodes) node(c);
  }
}
let queued = false, pending = new Set();
function flush() { queued = false; const L = [...pending]; pending.clear(); obs.disconnect(); try { for (const x of L) if (x.isConnected !== false) node(x) } finally { watch() } }
const obs = new MutationObserver(ms => { for (const m of ms) { pending.add(m.type === "childList" ? m.target : m.target); } if (!queued) { queued = true; requestAnimationFrame(flush) } });
function watch() { obs.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["placeholder", "title"] }) }
export const getLang = () => lang;
export function setLang(l) {
  lang = l; try { localStorage.setItem("lang", l) } catch { }
  document.documentElement.lang = l === "hi" ? "hi" : "en"; obs.disconnect(); try { node(document.body) } finally { watch() }
  window.dispatchEvent(new Event("langchange"));
}
export const t = tr;
if (typeof document !== "undefined") {
  const start = () => { document.documentElement.lang = lang === "hi" ? "hi" : "en"; watch(); if (lang === "hi") node(document.body) };
  if (document.body) start(); else document.addEventListener("DOMContentLoaded", start);
}
