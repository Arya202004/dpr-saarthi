# Concept Note – DPR Guardian

**Problem.** DPR review is manual across thousands of pages (reports, BOQs, schedules, drawings); inconsistencies (copied text from other projects, wrong totals, chainage errors, missing chapters, outdated code editions) surface late.

**Idea – "Reference DNA".** Instead of hard-coding rules, DPR Guardian *learns* a Compliance Profile from a DPR that NHAI already regards as verified, and checks new submissions against it. Standards can be refreshed by uploading a newer reference; officers can enable/disable learned rules.

**Innovations.** (1) Profile learned from a reference, with a *health check of the reference itself*. (2) Evidence-first findings: document · page · table · extracted value · basis · action, with the evidence box drawn on the page image. (3) Basis honesty: each requirement is tagged reference-profile / public-mirror catalogue / deterministic calculation – nothing is invented. (4) Hybrid AI built for free-tier limits: deterministic engine does the bulk; Gemini only reads edge cases, with call budget, rate limiter, cache and a grounding guard (generated numbers must exist in evidence); fully functional offline. (5) Computer vision & OCR for scanned pages, hidden text, figure/drawing-sheet checks. (6) Cross-document consistency (report ↔ xlsx ↔ pptx).

**Feasibility.** Runs on a laptop (112-page reference profiled in ~15 s, 77-page DPR verified in ~9 s, 2 CPUs). Open-source stack; Gemini optional.

**Scalability & sustainability.** Stateless workers + job queue; profiles are JSON and versionable; new check = one function; reference-DPR swap updates the standard without code changes. Human-in-the-loop by design: assists, never replaces, the officer.
