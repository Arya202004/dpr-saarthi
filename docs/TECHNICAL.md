# Technical Documentation

## Architecture
React UI (Standards Studio, Review Desk, evidence drawer) → Flask API (`server/app.py`, job polling) → pipeline:
`ingest` (pdfplumber words/lines/tables in parallel chunks; OpenCV page features; Tesseract OCR fallback; hidden-text detection; DOCX/XLSX/PPTX readers) → `intel` (structure/TOC & headings, parameter lexicon + table key-values, rules, formulae, IRC/IS/MoRTH citations, chainages) → `profile` (reference DNA) / `verify.engine` (checks) → reports (XLSX/DOCX/JSON) and page renderer with evidence boxes.

## Validation logic (checks)
Structure completeness (chapters, sections, annexures); benchmark-table comparison (aggregated when tables are absent); parameter conformance vs reference values (soft keys → Advisory); rules (only rules mapped to a lexicon key are enforced; others reference-only); code citations (missing/mixed/older/newer editions, no edition, catalogue cross-check); formula differences; arithmetic of totals (Critical in cost context), serial duplicates/gaps; chainage maths (extent, reversal, length vs difference, gaps/overlaps); single-valued fact consistency; contamination by foreign NH numbers/states; placeholders / broken references; number-word mismatch; unresolved Table/Fig references; duplicated passages; visual/CV (hidden text, scanned or image-only pages, caption without figure, mixed revisions); mixed dates; XLSX hygiene (errors, hidden sheets, external links, hard-coded totals); cross-document register.
Every finding: id, check, category, severity, description, evidence[] (role, doc, page, printed label, quote, value, table, bbox), requirement {text, source, status}, action, confidence, status = "For officer review".

## Gemini on a free key
REST client, token-bucket RPM limit (default 10), per-job budget (default 60), disk cache by prompt hash, fallback models, JSON-schema responses, grounding guard (any number in generated text must occur in evidence). Tasks: fact extraction on pages the lexicon cannot read (quote must appear verbatim), rule normalisation, vision page classification, grounded explanations. **Status: tested with the offline double only; the live-API path has not been exercised in the build environment – run "Test key" in Settings first.**

## Accuracy (honest summary)
Measured on NH-98 reference (profile) and NH-753B draft DPR (target): structure/chapter, chainage, arithmetic, cited-edition and hidden-text findings are deterministic and traceable. Known limits: totals in multi-block tables can be mis-attributed (check "Column total…" evidence before relying on it); unit normalisation of cost facts (₹ vs crore) can yield false "conflicting values"; heading detection depends on a parseable TOC; rules extracted from prose are mostly informational; the reference itself has internal inconsistencies (Reference health tab); IRC catalogue is a public mirror, not an official edition register; scanned drawings get page-level checks only (no geometric validation).
No formal precision/recall study was performed; use as a triage aid.

## Limitations & next steps
Per-clause IRC library with official text; unit-normalised fact model; drawing-geometry checks (CAD/KMZ); officer feedback loop to tune severities; multi-user auth and queue (Celery/Redis); on-prem LLM option.

## Standards Library (officer-supplied IRC / MoRTH packs)
Officers download `DPR_Guardian_Standards_Pack_Template.xlsx` (sheets: Instructions, Codes, Rules, ParameterKeys; dropdowns for parameter/operator/severity) and upload it in *Standards Library*. Template rows with a valid parameter_key, operator and numeric value are enforced while the pack is enabled; other rows are kept as text. Uploading an IRC/MoRTH PDF/DOCX instead yields auto-extracted *candidate* rules that are never enforced until an officer enables each one. Findings cite pack, code, edition and clause and carry the basis status `officer-supplied`. Pack editions also extend the edition catalogue. Code: `server/library.py`, `check_library` in `server/verify/checks_data.py`.

## Supporting documents & cross-validation (evidence linking)
After the DPR is analysed, officers upload supporting documents under six types (Supporting reports, Technical schedules, Drawings, BOQ & cost estimates, Alignment & curve data, Other). Each upload re-runs `server/verify/cross.py`:
- **Parameter matrix** – 20 lexicon parameters (length, cost, lanes, design speed, widths, CBR, EIRR…) extracted from the DPR and each supporting document are compared (±1 %, percent/fraction aware); context-dependent parameters (widths, CBR, growth) are Advisory only.
- **Extent / chainage** – DPR project extent vs each document's extent; chainages outside the extent.
- **Structure registers** – counts and chainage drift of culverts, bridges, junctions… between DPR, schedules, drawings and BOQ.
- **BOQ reconciliation** – BOQ totals vs DPR cost in crore/lakh/rupee units (Advisory).
- **Coverage** – types mentioned in the DPR but not supplied.
- **Intrinsic checks on each supporting document** (arithmetic, placeholders, hidden text, formula hygiene, contamination, scanned pages).
Every finding carries evidence from both documents: document, document type, chapter/section, page (printed label), table or drawing reference (drawing no./rev/scale from title blocks), extracted value, requirement relied upon and suggested action (Evidence register tab and XLSX export). Column totals are only flagged when the stated total is within 0.5–2× of the recomputed sum and the table is not a continuation page, to avoid false alarms on mixed summary rows.


## Computer vision / AI-ML configuration (document intelligence and drawings)

| Layer | Technology | Where | Always on? |
|---|---|---|---|
| Text, tables, hidden-text | pdfplumber (parallel), pypdfium2 fast path for CAD sheets > 30 MB | `server/ingest/pdf.py` | yes |
| Page visuals (figures, frames, title blocks) | OpenCV | `_visual` | yes |
| Scanned pages / drawing text | Tesseract OCR via pytesseract | `server/cv/engines.py` | yes (if binary present) |
| Drawing OCR (dimensions, GD&T, title-block tables) | **eDOCr2** (Keras/TensorFlow; Hugging Face Space `jeyanthangj2004/ocr`, code `javvi51/edocr2`) | `server/cv/edocr2_adapter.py` | optional – `setup_edocr2.bat` |
| Alignment data | KML/KMZ/CSV readers (haversine path length vs chainage) | `server/ingest/geo.py` | yes |
| Language model | Gemini (free key), on demand and in background only | `server/llm/gemini.py` | optional |

* Engine choice (Auto / eDOCr2 / OpenCV+Tesseract) is in Settings; Auto prefers eDOCr2 when installed and falls back per sheet.
* Drawing OCR runs automatically after a drawing set is added and appears under Extracted data → Drawing OCR.
* eDOCr2 was trained on mechanical engineering drawings; on highway plan-and-profile sheets it is best at title blocks and tables. It could not be run in the build environment (no TensorFlow / network), so only the adapter and fallback path are tested there.
* Speed: Gemini is no longer on the critical path (profile enrichment runs in a background thread; verification is deterministic); analysis results are cached on disk; CAD PDFs are read through pdfium (58 sheets / 294 MB: 158 s → 3 s).

## Estimate checks, drawings, AI and assurance (added)
| Area | What it does | Needs network / key |
|---|---|---|
| BOQ recompute (`verify/checks_estimate.py`) | quantity × rate = amount per line; unit of quantity vs unit of rate; duplicated lines (same description, quantity and rate); rate outliers by a robust median / MAD test on log-rate across lines of the same item | no |
| DXF drawings (`ingest/dxf.py`) | ASCII DXF annotation text, dimensions, layers and block references become virtual pages; chainages and structures on a sheet are read like any other text | no |
| Drawing ↔ schedule (`cross.cross_drawings`) | gaps between the chainage ranges printed on sheets; structures drawn but absent from the technical schedule; scheduled structures inside a sheet's range that are not labelled | no |
| AI vision read of drawing sheets (`cv/engines.ai_read_document`) | optional; transcribes legible annotations of up to 6 sheets per drawing file using the server-side Gemini key. Lines are marked `[AI-read]`, never cached as ingest, and any finding resting on them is downgraded to Advisory with the tag `ai-read-unverified` | Gemini key |
| AI executive summary (`llm_exec_summary`) | optional; drafted only from the report's own figures, discarded if it contains a number that is not in them | Gemini key |
| Approval-log integrity (`approval.verify_log`) | each entry holds a hash of its content and of the previous entry; the Review Report shows whether the chain is intact | no |
| Atomic run files (`config.write_atomic`) | write-then-rename so a crash or concurrent reader never sees a half-written run | no |

Check the Gemini key with `TEST_AI.bat` (or `python -m server.llm.selftest`): it pings the key, tries the JSON-schema mode and the vision read, and tests the number-grounding guard.

## Known limitations
* **IRC / MoRTH baseline.** The built-in verification is based on a single public reference document and the public IRC edition catalogue, not on the official clause text of the codes, MoRTH Specifications or NHAI circulars. It shows where a DPR departs from that reference; clause-level compliance needs official requirement packs, which the rule template loads without code changes.
* Drawing geometry is not interpreted (spans, clearances, cross-section dimensions are compared only where they appear as text). Design quantities are not re-derived from drawings; pavement thickness, traffic projection and economic returns are not recomputed.
* The AI features were built against the Gemini REST API but could not be exercised with a live key in the build environment; run `TEST_AI.bat` once on a networked machine.
* Sign-in is a demonstration (role and name, no password); storage is JSON files.

## Benchmarks
`python3 tests/benchmark.py` → `docs/BENCHMARK.md` (seeded errors: recall and false positives on clean copies). `python3 tests/scale.py 40` builds a ~3,000-page PDF from the sample DPR; measured here: ingestion ≈ 30 s cold (2 cores, 222 MB file, peak ≈ 850 MB), checks a few seconds. The pages are repeated copies of one real DPR, so real 3,000-page sets with more varied content will be slower.
