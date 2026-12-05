---
name: govos-exam-records
description: Use when authoring, updating or auditing a GovOS exam record in src/data.ts — adding an exam or a new cycle, replacing a placeholder, recording a corrigendum or extension, checking a record against what its authority has since published, fixing dead source links, or verifying that every displayed fact is supported by its quoted source.
---

# Exam records: audit, author, verify

An exam record is only as good as its evidence. Every value is read from the authority's own document and cited
with the document, page, clause and exact words. This skill is the workflow; the rules it serves are in
`AGENTS.md`, and the reasoning and history behind each part of the model are in `docs/DESIGN.md` (search it).

## 1. Audit: is the record still current?

1. Find the record's newest read date and newest dated item in `src/data.ts` (each record has a `*_CHECK` date).
2. Read the authority's own listings for anything published since (see §5 for where each authority keeps them).
   Look for: extensions, corrigenda, vacancy changes, admit-card/hall-ticket notices, answer keys, results,
   cut-offs, a new cycle's notification.
3. Sweep the record's links: `npm run export:authored`, then
   `python .claude/skills/govos-exam-records/scripts/link_sweep.py <exam-id>`.
4. Report per exam: what is superseded (quote the official words), what is new, what links died, what could not be
   read and why. Several authorities can be audited in parallel by subagents. Brief each one read-only, with its
   own scratch folder.

## 2. Author or update

- **One exam, one cycle, one record.** A new cycle is a new exam (`exam-jee-main-2027` beside `-2026`), never an edit
  of the old one. Add it to `ALL_EXAMS`.
- **Cite through a helper** that names the document set and stamps the check date, as `apg2Doc(doc, id, page,
  clause, excerpt)`, `jee27(…)` and `ibpsDoc(…)` do. Keep a `*_SOURCES`/`*_DOCS` table of every document read (title,
  URL, publication date). Say how a page is numbered: printed page vs PDF page differs by authority.
- **Quote the words that carry the value.** A post's quote must name the post; a date's must print the date. Ranges
  and months are kept as printed in `displayWhen`; only exact, firm dates are counted down to.
- **Supersede, never overwrite.** Keep the earlier value `SUPERSEDED`, link both sides with a `*Replaced(newer,
  older)` helper, and add a `corrigendums` entry. The authority's own exam page or listing outranks the notice PDF.
- **Model the exam, don't bend it.** `examNature` (`ELIGIBILITY_TEST`, `ADMISSION_TEST`) for no-post exams; stages
  in the authority's words (alternative papers sit in one stage); `patternTree` at its real depth; `skillTest` for
  qualifying skill stages; admit-card events as printed (a date, a month or a rule); `resultDeclarations` declared vs
  `SCHEDULED`; cut-offs with `cutoffType` saying what the number is; application-simulator traps quoting their clause;
  FAQs only in the notice's own words; resources with an explicit `role`.
- **Leave empty what the authority hasn't published.** Empty `cutoffsHistory`, `resultDeclarations` or `syllabus`
  render honest empty states. Delete any placeholder provenance once nothing uses it.
- **Scans:** read them from page images (render with `pypdfium2`); say so in the `how` of the citation. Never OCR a
  question paper into questions, and never transcribe candidates' names or numbers.
- If the change exposes a generic defect (a check fails for a reason that isn't this exam's data), fix the rule for
  every exam, never with an exam-id branch, and add a case to the relevant check.

## 3. Verify (all of it, every time)

```bash
npx tsc --noEmit
npm run export:authored && npm run check:frontend
python -m pytest tools test_*.py -q
```

- **Evidence probe:** every displayed date and post must be VERIFIED by its own quote. Run:
  `npx esbuild .claude/skills/govos-exam-records/scripts/badge_probe.ts --bundle --platform=node --format=cjs
  --jsx=automatic --log-level=error --outfile=exam_data/badge_probe.cjs && node exam_data/badge_probe.cjs <exam-id>`.
  A `claim … quote …` line means that quote does not contain that value: re-cite it, don't weaken the check.
- **Spot-check key figures against the PDFs yourself** (vacancies, dates, fees, marks), even when a subagent read them.
- **In the browser, on a scratch database:** `npm run build`, then run
  `python .claude/skills/govos-exam-records/scripts/scratch_app.py --serve` (port 5055) as a launch configuration
  (add it to `.claude/launch.json` for the check, remove it after). Open every section of the exam and look for
  console errors and empty or `undefined` text.
- **Guide:** `python tools/docs/build_guide.py --stale`; rewrite the listed entries in `tools/docs/plain.json`
  (citation constants follow one pattern: "The citation behind one <exam> fact: <document>, page N, <clause>. Its
  Evidence button shows <authority>'s own words: “…”"), delete their `hash`, then `--stamp`.
- **Records of the change:** the exam's bullet in `docs/DESIGN.md` (`### src/data.ts`), the register table in
  `AGENTS.md` and `README.md` (the test `tools/docs/test_agent_docs.py` fails if they disagree with `ALL_EXAMS`).

## 4. Integrating subagent work

Subagent worktrees are cut from `main`, not the current branch. Take each one's changes as a patch:
`git -C <worktree> diff > x.patch`, then `git apply --check x.patch && git apply x.patch` in the main checkout. Use
`--3way` only on a clean index. Resolve overlapping hunks by hand (usually the `import` list of `src/data.ts`). Before
removing a worktree, unlink any `node_modules` junction with `cmd /c rmdir <path>`, so the removal can't follow it
into the real `node_modules`.

## 5. Where each authority publishes

| Authority | Listings and files | Quirks |
|---|---|---|
| SSC | notice board JSON API `ssc.gov.in/api/general-website/portal/notice-boards` (needs the site's attribute list; see `_fetch_ssc_notices` in `app.py`); files `ssc.gov.in/api/attachment/<path>` | the web pages need JavaScript; the API doesn't |
| UPSC | `upsc.gov.in/active-examinations/<slug>/`, `/previous-exam-details/`, `/exam-notification/`, `/exam-notification/archives/`, `/exam-documents/question-papers/`, `/exam-documents/cut-off-marks/`; files `/uploads/YYYY/MM/` | rebuilt 19 Nov 2026: document URLs are only in the page's embedded data (`"url":"https://www.upsc.gov.in/uploads/…"`); "Latest Updates" is script-built |
| IBPS | one WordPress page per CRP (e.g. `ibps.in/index.php/management-trainees-xvi/`); PDFs `ibps.in/wp-content/uploads/<name>.pdf` | rows are taken down as the cycle moves on (save documents early); candidate links are logins; notice PDF page = printed + 3; curl needs `--ssl-no-revoke` |
| APPSC | live list `portal-psc.ap.gov.in/Default.aspx`; PDFs `psc.ap.gov.in/Documents/NotificationDocuments/` | extensions are separate web notes; a brief notice is provisional (the detailed notice governs); grey-printed amounts can drop from the text layer |
| TG TET (School Education, Telangana) | `tgtet.aptonline.in` (linked from `schooledu.telangana.gov.in`) | serves only the current cycle (old PDFs 404); notices are scans; syllabus files behind ASP.NET postbacks |
| NTA (JEE Main) | `jeemain.nta.nic.in`; files on `cdnbbsr.s3waas.gov.in/…/uploads/YYYY/MM/` | cite the bulletin's printed page (2026: PDF − 6; 2027: PDF − 1); previous cycle moves under `/2026-archive/` |
| TGPSC | `websitenew.tgpsc.gov.in` listings; retired `tspsc.gov.in` | machine-built record in `govos.db`'s `exam_registry`; see `docs/DESIGN.md` on authority discovery |
