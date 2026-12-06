# GovOS — India's Exam & Career Navigation Platform

> **The full design record.** It is read on demand, not loaded into every agent session: the short, always-loaded
> rules are in [`AGENTS.md`](../AGENTS.md), the step-by-step exam workflow is the skill in
> [`.claude/skills/govos-exam-records/SKILL.md`](../.claude/skills/govos-exam-records/SKILL.md), and people start at
> [`README.md`](../README.md). Update the section a change touches here, in the same commit.

Single-page React app (light, card-based UI) that turns fragmented Indian government
recruitment notifications into a verified, provenance-cited, personalized exam journey.
SSC CGL 2026 is the "Golden Journey" reference exam and UPSC CSE 2026 is authored to the
same depth from UPSC's own documents; APPSC Group-I 2026 is authored from the Commission's Notification No. 07/2026,
APPSC Group-II from No. 37/2026, and IBPS PO 2026 from IBPS's CRP-PO/MT-XVI documents (both were placeholders until
2026-12-04); the Special
TG TET 2026-II (Telangana's Teacher Eligibility Test for in-service teachers) is authored from the
Department of School Education's own documents and is the register's first eligibility test; JEE (Main)
2026 is authored from the National Testing Agency's own documents and is its first admission test, and JEE (Main)
2027 sits beside it as its own exam — the register's first exam held in two cycles.

## Project layout

```
govt-platform/
├── app.py                     # Flask API + SQLite schema + static serving + research pipeline + Claude wiring
├── index.html                 # HTML shell + all global CSS
├── govos.db                   # SQLite database
├── requirements.txt           # Flask, flask-cors
├── package.json               # React, lucide-react, Vite
├── vite.config.ts             # dev proxy + single-file build
├── tsconfig.json

├── .env / .env.example        # .env (never committed) holds GOVOS_* settings; there is no API key anywhere
├── tools/claude_cli/          # the ONE Claude integration: gateway, job queue, discovery, handlers, routes
├── tools/exam_builder/        # build-time universal pipeline; its verification/ package uses the gateway
├── tools/exam_authoring/      # build-time: read an authority's documents into an Exam record
├── CLAUDE_CLI_INTEGRATION.md  # how Claude is installed, invoked, queued, secured and limited
├── exam_data/                 # generated (gitignored): authored_exams.json for Ask AI's fact sheets

└── src/
    ├── main.tsx               # App shell, global modals, React root
    ├── types.ts               # every interface and union
    ├── data.ts                # exam register + verified resource library + mock papers + study paths
    ├── services.ts            # storage, eligibility engine, profile maths
    └── ui.tsx                 # all 20 components, in dependency order
```

Five frontend source files, one backend file. The build inlines everything into a single
self-contained `dist/index.html` with no runtime CDN dependencies (Google Fonts aside).

## Commands

```bash
npm run dev                # Vite dev server on :3000, proxies /api -> :5000
python app.py              # Flask API + static server on :5000 (override with PORT)
npm run build              # tsc --noEmit, then vite build -> dist/index.html, fully self-contained
npx tsc --noEmit           # type check on its own (a type error now fails the build; keep it clean)
npm run export:authored    # exam_data/authored_exams.json from src/data.ts (also runs before `npm run build`)
npm run check:frontend     # headless checks of the Claude-facing frontend contract (assistant fallback, services fail soft)
npm run docs               # regenerate docs/GovOS_Guide.html, the one-file project guide (also runs in prebuild)
python -m pytest tools test_*.py -q   # backend suite (tools/ and every root test file); never starts the real Claude CLI
                           # (the root conftest.py fails any test whose module-level `check()` records into
                           # `_FAILURES` -- 23 exam_builder suites use that pattern and could not fail under pytest before)
ruff check --select F401 app.py tools test_*.py   # unused imports: clean since 2026-12-05 (115 removed; none was
                           # a re-export or a name a test patches -- check that before removing one)
python -m tools.exam_builder.secondary_ingestion --source manabadi.co.in --exam exam-websitenew-tgpsc-group-i-2024 --walk
                           # read one reviewed secondary source for one exam; read-only, writes exam_data/secondary/*.json

```

For development run both servers. For production, `npm run build` then `python app.py`
serves the built frontend and the API together on 5000.

## The project guide: `docs/GovOS_Guide.html`

One self-contained HTML page (no network, dark/light, searchable) explaining the whole project to someone
who has never programmed **and** to a developer. Chapter 1 tells every screen, part and mechanism twice —
"In simple words" beside "Under the hood", the latter linking into the reference; chapter 2 explains the
technical words; seven flow diagrams (SVG by `svg_flow`) each carry a plain step-by-step; then a reference
**generated from the code** — every frontend declaration, every service/class method, every backend
function/class/method/constant, each with an explanation in simple words, a precise "how it works", its
signature and the notes written in the code, and for components what they keep inside (state, refs,
handlers, effects); every route, SQLite table, localStorage key, `/api/` call site, test and frontend check,
every tracked file, and the design records (`*.md`) rendered in full.

Three sources: `tools/docs/build_guide.py` (the generator and the reference), `tools/docs/guide_text.py`
(chapter 1, the diagram steps, the words — `[[name]]` links a declaration and `{{doc:Heading}}` a CLAUDE.md
heading; the generator warns on a dead one), and `tools/docs/plain.json` (one explanation per declaration,
each with the fingerprint of the code it was written for — when the code changes the page marks it "may be
out of date" rather than describing old code). It is regenerated, only when its content changed, by
`npm run docs`, by `prebuild`, and by the project's Claude Code **Stop hook** (`.claude/settings.json`).
**When you change code:** `python tools/docs/build_guide.py --stale` lists explanations whose code changed,
declarations with none, and explanations whose declaration is gone; rewrite those entries in plain.json
(delete their `hash`), then run `--stamp`. When you change a flow chapter 1 or a diagram describes, edit
guide_text.py / `diagrams()` in the same change.

## Content policy: link, don't store

GovOS stores **no study material**. Every PDF and video in the Resource Library is a link
to the publisher's own server (ssc.gov.in, legislative.gov.in, ncert.nic.in, YouTube), so
nothing is redistributed and nothing goes stale in the repo. `public/` and
`generate_official_pdfs.py` were removed along with 48 MB of stored PDFs; there is no
`/resources/<file>` route any more.

The **only** content GovOS holds is the practice question bank, and each question carries a
`QuestionSource` naming the official document it was written from. `provenanceForSource()`
turns that into the question's `DataProvenance`, and every solution card shows
"Written from the official source: …" with an **Open source** link to the real document.

Two kinds of question exist, and the UI distinguishes them:

- **Sourced** (`OFFICIAL_EXERCISE` / `OFFICIAL_DOCUMENT`) — written by reading the official
  PDF. 15 quantitative questions come from NCERT Exemplar Class 10 Maths (Triangles
  `jeep206.pdf`, Trigonometry `jeep208.pdf`, Surface Areas & Volumes `jeep212.pdf`), and 14
  general-awareness questions from the Constitution of India official text plus the SSC CGL
  2026 notice. Every numeric answer was verified computationally before being committed.
- **GovOS-authored** (`GOVOS_AUTHORED`) — reasoning, English and computer questions written
  to the official syllabus and paper pattern, not taken from a past paper. These render as
  "GovOS practice question" and carry `UNDER_VERIFICATION`, never official authority.

When adding questions, read the official source and cite it; never copy a paper wholesale,
and never label an authored question as officially sourced.


## AI: the installed Claude CLI, and nothing else

GovOS has **one** AI integration: the Claude CLI on the machine that runs `app.py`, called server-side
through `tools/claude_cli/` (one gateway, one persistent job queue, one set of fixed prompt templates).
There is no local model, no model server, no search API, no SDK and **no API key**; authentication is
the host CLI's login (`claude auth login`). It is off unless `GOVOS_CLAUDE_ENABLED=1`. Read
`CLAUDE_CLI_INTEGRATION.md` before touching any of it.

**Claude is machinery, never the factual authority.** It may propose candidate sources, classify,
extract *with exact quotations*, judge completeness, compare a value to its quotation, answer a
candidate from one exam's server-built facts, and write labelled guidance or practice. It never
publishes, never supplies a date/figure/URL that is trusted because it said so, and its failure is an
infrastructure state (`CLAUDE_DISABLED`, `CLAUDE_CLI_TIMEOUT`, …), never `VERIFIED`, `NOT_PUBLISHED` or
`NEEDS_REVIEW`. Deterministic code (arithmetic, eligibility, dates, CRUD, ranking, rendering, schema
and quotation checks, the publication gate) stays deterministic.

Rules that must survive any change:
- Every Claude call goes through `ClaudeGateway.run(Operation, payload)`. The payload is schema fields;
  no caller supplies a prompt, flag, tool, working directory, model or executable path. `runner.py` is
  the only place a process is spawned (array args, no shell, prompt on stdin, narrow env, process-tree kill).
- Output is untrusted: strict-schema validated, reasoning-like keys stripped, every quotation re-checked
  against text GovOS fetched itself. A malformed or schema-rejected reply is never retried as if it were
  transient.
- Slow work is a **job** (`claude_jobs`), never inside a request. `app.py` supplies the database-backed
  hooks (`AppHooks`); `tools/claude_cli` never imports `app.py`.
- Admin operations (discovery, extraction, builds, canonical-changing routes) need `admin_required`:
  `GOVOS_CLAUDE_ADMIN_TOKEN`, or loopback with no proxy headers and no foreign Origin. That is a local
  guard, **not** production authentication, and the docs say so.
- Tests never start the real CLI: use `FakeClaude` / `ByOperation` / `ForbiddenClaude` / `use_gateway`
  from `tools/claude_cli/testing.py`, or `fake_cli.py` for a real child process. The root `conftest.py`
  and the test-mode flag enforce it.

## Architecture

**`PIPELINE.md` is the map of the whole information pipeline** — collect (build time), store, live
flows, serve, show — with every stage's code and the bottlenecks found and fixed on 2026-10-03 (and the
ones found and left, with why). Read it before changing how a fact reaches a candidate.

Two halves joined only by `fetch('/api/...')` calls, all of which live in `services.ts`.

```
Browser (React SPA)                       Flask (app.py)            SQLite (govos.db)
  ui.tsx ──uses──> data.ts, types.ts
     │                                                                     ▲
     └──> services.ts ──> localStorage (source of truth)                   │
                    └──> fetch /api/sqlite/* ──> app.py ───────────────────┘
```

### `src/types.ts`
Every interface and union. The core one is `DataProvenance` — source document, official URL,
page, clause, published/verified dates, verifier, `taxonomyType`
(`FACT | INTERPRETATION | EXPLANATION | RECOMMENDATION`), `verificationLevel`
(`OFFICIALLY_VERIFIED | UNDER_VERIFICATION | SUPERSEDED`) and a quoted excerpt. Nearly every
data object carries one; the UI surfaces it as a "Sourced Clause" button wired to
`onOpenProvenanceModal`, threaded down from `main.tsx`. Superseded dates render
struck-through with a corrigendum badge. **This provenance chain is the product's core idea.**

### Evidence: "where did GovOS get this?", the same way for every fact
Every cited value exposes one **Evidence** action (`EvidenceButton`, `ui.tsx`) that opens one
panel (`EvidencePanel`, mounted by `main.tsx` in place of the old citation modal). All 28 former
"Sourced Clause"/"Provenance"/"Source" buttons were replaced by it, and it was added where facts
had none: the overview's headline facts, corrigenda, official links, admit-card events, exam-day
items, syllabus topics, application steps/rules/exemptions, and each derived pattern figure.

- **Three kinds, stated on the provenance.** `DataProvenance.evidenceType`: `DIRECT` (the value is
  in the quoted words), `RECONCILED` (a later official statement replaced an earlier one —
  `supersedes` on the governing statement, `supersededBy` on the replaced, both shown), `DERIVED`
  (GovOS computed it — `derivation.method` and every input's evidence). Authored records that
  predate the field are typed from what they carry (`evidenceKind`), never assumed to be quotes.
- **Nothing is filled in.** The old modal printed "Page 1" for a missing page, "Section 1.1" for a
  missing clause, and **ssc.gov.in** as the source link of any exam without a URL. The panel shows
  only what the provenance states. A provenance with neither a URL nor words renders **no**
  Evidence action; one claiming OFFICIALLY_VERIFIED without a URL and a page or excerpt is shown
  as "Source incomplete — not presented as verified" (and the builder downgrades it).
- **Identity survives the pipeline.** `tools/exam_builder/runtime_evidence.py` stamps every runtime
  provenance with `evidenceId` = hash of (URL, page, clause, excerpt), plus `authorityName` and the
  type; the page renders it as `data-evidence-id`. Same words on the same page, same id, from the
  canonical citation to the button; different words, different id. `validate_runtime_exam` now
  refuses evidence that is unidentified, untyped, derived without inputs, reconciled without its
  other side, or "verified" without a source.
- **Scalar facts have their own evidence** in `Exam.factEvidence` (`vacanciesTotal`,
  `crucialEligibilityDate`). The overview used to cite `posts[0]` for the whole profile.
- **The homepage link carries no evidence** — it is where the authority was resolved to, not a
  statement in a document. Portal links cite the notice clause naming them; exam pages cite
  themselves.
- **A read date is not a publication date.** `Citation.to_provenance` used to fill `publishedDate`
  with the day GovOS read the document, so the panel said a 2024 notice was "published" in 2026.

Checks: `test_runtime_evidence` (the rules, on an invented authority), `test_tgpsc_v7_fixture`
(now freezes a second digest, `factDigest`, over the runtime with evidence metadata stripped — a
change to how evidence is shown can never hide a changed fact), and the scratchpad
`evidence_ui_test.tsx` (every section of SSC and TGPSC renders only its own exam's evidence; the
Direct/Reconciled/Derived panels; missing evidence is never a button or "verified").

### Nothing stronger than the evidence (the evidence boundary)
A candidate-facing statement may not claim more than GovOS holds for that exam and cycle. What was
overclaiming, and the rule now:

- **No default exam.** An alert, an assistant action or the restored session naming an exam GovOS does not
  hold opens **nothing** and says so (`notificationDestination`, `assistantDestination`; `main.tsx`'s
  `examNotice` banner, `data-exam-notice="unresolved"`). Alerts used to open `ALL_EXAMS[0]` (SSC CGL).
  `getTrackedExams()` returns `[]` for nothing tracked — it returned SSC CGL, so every candidate "tracked"
  it. The calendar's Guide button and the popular-exam cards never fall back to another exam by position.
  My Exams' "the one you last opened" is the stored current exam, not the shell's starting exam (SSC CGL),
  so a candidate who opened nothing sees the empty shelf.
- **An alert says only what is true now.** `generatePersonalizedNotificationsForTrackedExams` used to emit
  every reminder whatever the date, "sent" on hard-coded September 2026 times — a window closed in February
  read "24 Hours Left", a result due next year read "Declared". Each reminder now shows only inside its own
  window (7d: 7→3 days before, 3d: 3→1, 1d: the last 24 h, last day: that day), stamped with when it fell
  due; "opened / released / declared" only once a **firm** date (exact, not tentative) has passed; a date
  printed without a day is never counted down to. The text uses the milestone's own `label` and the
  authority's name — not SSC's "Tier 1 City Intimation", "Computer Based Test" or "cut-off marks announced".
  Two dates of one type (Prelims and Mains) no longer share an alert id.
- **An alert names only the channel that delivered it: the bell.** GovOS has no sender for email or WhatsApp, and
  pushes only the sample alert. Every reminder used to read "Sent via" each channel the candidate switched on, and
  the preferences dialog "verified" a WhatsApp number with an on-screen code (any number passed with 1234). Those two
  channels now say they are not available.
  The sample alert lists a desktop notification only when one was shown (`showTestDesktopNotification`: push on,
  permission granted, the browser accepted it); it used to list one whenever push was switched on.
- **No one is signed in, so no one is named.** The header menu used to greet every visitor as one named
  "Administrator" with "Full Platform & Engine Privileges" and "SQLite 3 Active"; it is now "My GovOS" and says
  GovOS has no sign-in and where the candidate's things are kept.
- **The exam badge counts.** `ExamVerifiedBadge` says "Officially verified" only when every displayed date and
  post is VERIFIED by its own evidence; otherwise "N of M facts officially verified"; an exam with no dates or
  posts gets no badge (0 of 0 is not verified). It used to need only that none was contradicted.
- **A link check is not a content check.** Resource badges read "Link opened when checked <date>" /
  "Link opens now · HTTP 200", never "Link verified".
- **A failed read is not silence.** The syllabus watch has six states (`syllabusWatchState`): LOADING,
  UNREACHABLE (server down — it used to spin "Reading…" forever), NO_BOARD, NOT_READ (a board never fetched
  may not say "nothing published since"), NOTHING_NEW, NOTICES.
- **No invented cycle.** Results has no `|| 2025` year: with no cut-off on record the benchmark reads "no
  cut-off year on record", and the verdict says "GovOS holds no cut-off for this cycle", never "not published".
- **The overview's About is labelled** as GovOS's summary (`data-fact-state="GOVOS_SUMMARY"`), not a quotation.
- Additions, syllabus revisions and discovery relations: see their sections (ownership, UNDER_VERIFICATION,
  THIS_EXAM_CYCLE_UNSTATED, Claude roles).

Checks: `evidence_boundary_check.ts` (all five register exams plus the synthetic future exam, and source scans
for `|| ALL_EXAMS[0]`, `|| 2025`, "Link verified"), the 1b banner cases in `exam_display_check.ts`,
`EvidenceBoundaryTests` in `test_authority_discovery.py`, and the ownership cases in `test_resource_additions.py`.

### Persistence: nothing the candidate saved is silently lost
localStorage is the source of truth and SQLite its copy; there is no Firebase path (the stale `firebase` entry and
its 84 transitive packages were pruned from `package-lock.json` on 2026-12-05). Every defect below was reproduced
on a scratch database first.

- **A save the browser refuses is never shown as made.** `writeStored` is the one write path for what the candidate
  does (tracked exams, ticks, plan, goals, modules, bookmarks, checklist, profile, preferences, the report queue).
  On refusal it returns false and fires `STORAGE_REFUSED_EVENT` on `window`; the shell shows one notice. A refused
  track leaves the list as it was and sends nothing to the server (the button used to read "Tracking", the server
  was told, and the next start reconciled the server back, so the track was lost on both sides). A report neither
  delivered nor queued says "Report Not Sent" and stays open with the text, instead of "Will Sync Shortly".
- **The eligibility form is the candidate's own.** `EligibilityCalculator` opens on `storageService.getProfile()`,
  else empty, and saves edits (`saveProfile`, after typing pauses). It used to open on an invented candidate (born
  2001-05-15, B.Tech, Telangana) and nothing typed was kept. No date of birth makes age `UNKNOWN`, never age 0.
  No form asks for gender, so none is recorded (`UserProfile.gender` is optional); the empty form and the
  exam finder's profile used to set 'Male' and 'Other'.
- **The preferences dialog edits the preferences as they stand** each time it opens (it copied the shell's local
  defaults once at mount, so Save could overwrite the server's preferences adopted later), and reports a refused
  save instead of "saved successfully".

- **One merge rule for an attempt** (`_merge_attempt`, both `POST /mock-attempts` and `sync-all`): an attempt
  id is one submitted attempt, so a later payload may add or correct, never erase. A details entry (paper,
  answers) or a score field is replaced only by a present value; absent, null or `{}` keeps what is stored.
  `details: {}` used to store `{"userAnswers": null, "paperData": null}` over the paper, a payload without a
  score set it to 0, and re-sending an id failed with `UNIQUE constraint failed` **and left the database
  locked**, so the next unrelated save failed too. An id stored under another exam is a 409 / `conflictingAttempts`.
- **Partial profile writes** (`_upsert_profile`): only the fields a request carries. Every absent field was
  written as an SSC default, so choosing a target post reset the stored category and qualification.
- **Server copies never overwrite the browser's choices.** Tracked exams: the browser's list stands and the
  server is reconciled to it; the server's list is adopted only by a browser that never held one.
  Resource bookmarks follow the same rule (`loadBookmarksFromSQLite` POSTs the differences); the union it used
  to store brought back a bookmark removed while the server was unreachable. Preferences: a server with
  nothing stored answers `{stored: false}`, not the defaults the app used to take as the candidate's choice. Attempts loaded from the server are laid over the local record, not swapped for it.
- **Feeds.** A reply that lacks the source's own structure (SSC's `data` list, UPSC's views rows, an Atom
  `<feed>`) is a failed refresh and keeps the last good copy; only a well-formed empty list is an empty board.
- **Registry.** `examRegistryService.loadWithStatus()`: only the newest load writes the cache (a slower, older
  one is SUPERSEDED), and a failed load returns the last good list, never `[]`; the saved-exam notice says
  "removed" or "server unreachable" accordingly.
- **Alerts.** A regenerated alert keeps a stored "sent" time only if it lies inside its own window; read
  state carries over; an alert no longer due is not resurrected.
- **Writes that can fail say so.** `saveMockAttempt` returns `{local, id}`, sends the server copy even when
  the browser refuses the local write, and replaces a same-id record (one id per sitting, so a timer
  auto-submit racing the button cannot duplicate it); the test, essay and Results screens show "not kept"
  instead of "Saved", and the essay is not cleared. `readStoredJson` keeps unreadable JSON aside as
  `<key>__corrupt` rather than letting the next write destroy it; ticks on a corrupt store are kept again.
  Every candidate store reads through it: the report queue, profile, activity, preferences, result entry,
  chat history and exam-day checklist each used to fall back to a default that the next save wrote over the
  original. `getCompletedModules()` is `{}` for a new candidate (it invented two completed modules).
- **Each kind of bookmark has its own key.** Exams: `govos_bookmarked_exams`; resources:
  `govos_bookmarked_resources`. They shared the second, so the resource shelf counted bookmarked exams and the
  server was sent exam ids as resources. A browser with only the old list keeps its exam bookmarks (read from
  its `exam-` ids); resource reads ignore those ids. A refused resource bookmark is neither shown nor sent.
- **Attempts are capped per exam** (`capAttemptsPerExam`, `ATTEMPTS_KEPT_PER_EXAM` = 50, newest first; no date
  sort, since `attempted_at` is dd/mm/yyyy text). The cap was 50 across every exam: practising one exam pushed
  another's history out of the browser, and every load cut the server's copy off again. The loader returns
  what it merged, filtered to the exam asked for.
- **Repeated actions.** `syncAllToSQLite` is single-flight; an identical active resource addition or
  syllabus revision returns the existing one (`deduplicated`) — a double-clicked ADD put a topic on the
  syllabus twice.
- **Extraction states.** Roadmap and Mock Tests take their weakest input's own state (`_derived_input_state`)
  instead of "will activate once the pattern is officially released"; `nextSteps` is classified like every
  field; a field whose reader raised is EXTRACTION_FAILED even when another document of the build was a scan.

Checks: `test_persistence_integrity.py`, `tools/exam_builder/test_extraction_states.py`,
`tools/frontend_checks/persistence_check.ts` (clock-controlled alerts, out-of-order registry loads, refused
writes, corrupt stores, the bookmark split and local-wins merge, the per-exam attempt cap).

### A machine-read exam, looked at as a candidate would
Four candidate-facing gaps on TGPSC, each fixed for every machine-read exam:

- **Syllabus: headings with numbered lists that restart.** `syllabus._read_outline` is a third
  reading beside clause numbering and bullets: stage / paper / section / Roman-numbered unit
  headings over "1. … 2. …" lists that restart under each heading (a number that does not continue
  its list is text; "10.Policies" with no space is still entry 10). It is used only where it keeps
  a hierarchy the others flattened at ≥90% of their entries. Two region rules came with it: a
  "Scheme and Syllabus" heading prints the scheme table first, so the syllabus starts at its own
  inner "SYLLABUS" heading (the table's rows were read as topics); and a line in a list of
  annexures ("Annexure-II Scheme and Syllabus.") is a table of contents, not a heading. TGPSC went
  from 124 siblings under one heading to Preliminary → Main → General English + Papers I–VI →
  Sections → topics; nine other state-PSC notices improved the same way. UPSC CDS prints capital
  headings over prose paragraphs, which no reading handles yet: it reads nothing rather than the
  scheme rows it used to.
- **Flat projection.** `flat_syllabus_from_tree`: a root titled only "Syllabus" names no subject,
  so its papers (or a stage's papers) are the subjects. A named root ("Indicative Syllabus
  (Tier-I)") projects as before.
- **Study roadmap.** `SyllabusRoadmap` (ui.tsx) renders a machine exam's study guidance as the
  exam's own stages, each with its official schedule in the authority's words, each paper a card
  with a topic checklist and progress. No durations or hours — none are published. The study
  order's reason no longer says "by weightage" where no weightage exists.
- **Practice application form.** `runtime_simulator.build_simulator` builds an
  `ApplicationSimulatorSpec` from the record: the window from the earliest opening the authority
  ever printed to the governing close (a re-opening adds days — an application in the original
  window was not late), date of birth against every post's band at once (too young for all is a
  fault; older than all is a warning naming the printed relaxations), and a fee exemption claimed
  with no exempt category. Every check quotes and cites its statement; a record with nothing to
  check gets no form. The existing `ExamApplicationSimulator` renders it unchanged.
- **Tree map.** Opens every subject only up to `TREE_OPEN_ALL_UP_TO` (24) topics — above that, the
  first subject only, so it starts legible (TGPSC fitted at 58% with all open). The "T1+T2" chip is
  SSC's tier vocabulary and appears only for an exam whose own stages are named tiers.
  `examDisplayCode` / `examInitials`: a machine exam's `code` is an id built from its domain
  ("WEBSITENEW_TGPSC…"), so displays use its title.
- **PYQs are not taken from arbitrary websites.** TGPSC's live site publishes no Group-I 02/2024
  paper or key (`/oldquestionp.jsp`, `/keys` checked); the section's "searched, not found" state is
  the truth. A coaching site's copy has no provenance and may carry wrong answers.

### `src/data.ts`
- `SSC_CGL_EXAM` (40 posts, 12 dates incl. four superseded, 4 stages, 22 syllabus topics,
  3 roadmap tracks, 38 resources, 6 FAQs, admit-card events, full application guide),
  `UPSC_CSE_EXAM`, `IBPS_PO_EXAM`, `APPSC_*`, `ALL_EXAMS`. **Every exam in the register is now authored from its
  authority's own documents** (SSC CGL and UPSC CSE first; then APPSC Group-I, TG TET, JEE (Main) 2026; on
  2026-12-04 IBPS PO, APPSC Group-II and JEE (Main) 2027). Never fill a thin exam with material
  derived from another exam — author it from that authority's own documents, as UPSC was.
- A provenance constant exists only if a record cites it: 164 that nothing referenced (left from earlier passes,
  with the `pendingSource` helper) were removed on 2026-12-05; `npx tsc --noEmit --noUnusedLocals` reports
  nothing in `data.ts`. No record referenced them, so no exam's content changed.
- **`UPSC_CSE_EXAM` was read from UPSC's own documents on 2026-09-12**, every one fetched
  from upsc.gov.in and named in a provenance: Examination Notice No. 05/2026-CSE (4 Feb
  2026, the 159-page PDF: services, eligibility, attempts, fee, scheme, syllabi, centres),
  the e-Admit Card press note (15 May), the Preliminary result press notes (15 and 18 June:
  13,343 shortlisted, Mains window 19-28 June, Rs 200 fee, **1,016 vacancies against the
  approx. 933 in the notice** — recorded as the exam's corrigendum), the Main Examination
  press note (19 Aug: 21-23 and 29-30 Aug, QPReP 31 Aug-4 Sep), the Calendar for 2027 (the
  next cycle's dates: 13 Jan / 2 Feb / 23 May / 20 Aug 2027, all `isTentative`), and the
  minimum-qualifying-marks sheets for 2021, 2022, 2023 and 2025 (2024's sheet was not on
  UPSC's cut-off page, so it is absent rather than guessed). The 2026 question booklets are
  scanned; the item counts (GS-I 100, CSAT 80) were read from their back covers with the
  app's own OCR. 23 services with the notice's Group A/B classification; pay is **not** in
  the notice, so `upscPayProvenance` is INTERPRETATION / UNDER_VERIFICATION and says so.
  Topic weightage is GovOS's count of the official papers, marked the same way. 30 resources
  — the notice, the portal, the 2026 Prelims and Mains papers as official PDFs, the cut-off
  and calendar sheets, PIB, PRS, Economic Survey, RBI, NITI, MEA, Sansad, India Code, the
  Constitution, NCERT on DIKSHA, e-Gazette, Sansad TV (official) and six coaching channels
  whose identity and subscriber count were read from each channel page (`/channel/UC...`
  URLs from the page's canonical link) — all HTTP 200 through the app's checker that day.
- **`TG_TET_INSERVICE_2026_II_EXAM` was read on 2026-10-06** from the Department of School Education,
  Government of Telangana's own documents, all published 01.10.2026 on the TG TET portal (tgtet.aptonline.in,
  which the Department's site schooledu.telangana.gov.in links to as "Click Here for TG TET - In-Service
  Teachers - 2026"): the Notification (Rc.No.444, 5 pp.), the Information Bulletin (15 pp.) and the Press Note —
  **all three scans with no text layer, read page by page from their images** — and the Paper I / Paper II
  syllabus files (Telugu medium), served by the syllabus page's ASP.NET postback buttons (no direct file URL, so
  syllabus provenance points at that page). Every value is cited with `tgtet(id, doc, page, clause, excerpt)`;
  the Language-I (Telugu) topics quote the Telugu from the page images (the file's Telugu text layer drops
  conjuncts) with GovOS's English rendering beside it, cited through `tgtetTelugu` as INTERPRETATION /
  UNDER_VERIFICATION. **This cycle is for in-service teachers ONLY and its pass cannot be used for direct
  recruitment** (para 5); the regular TG TET's June 2026 bulletin had already been removed from the portal (404),
  so nothing is taken from it. The record: one CBT stage carrying both papers' sections (two "stages" would have
  made Results invent a Paper-I-then-Paper-II sequence), a `patternTree` CBT → Paper-I / Paper-II → subjects,
  78 syllabus topics plus a `syllabusTree` in the files' own layout, dates with ranges as printed (`displayWhen`;
  the last date carries no closing hour), a Hall Ticket event, a SCHEDULED result, a two-step practice form with
  eleven cited traps, the bulletin's exam-day rules, nine FAQs, and the portal's mock test (hosted on
  g21.digialm.com, labelled so) as the library's one practice tool. **On 2026-12-05 the portal's root had moved on to
  TGTET January 2027** (the three PDFs 404 at `/Documents/`; the root syllabus page serving the 2027 files); the
  Department keeps this cycle's portal at `tgtet.aptonline.in/TGTET-In-Service-II/`, with the same three files (page
  counts, 01.10.2026 metadata and the quoted pages re-read from their images) and the 2026-II syllabus files, so every
  source was re-pointed there (`TGTET_CYCLE`). The mock test is still on the root's menu. No posts, vacancies, pay, age band or
  cut-offs: the pass marks (General/EWS 60%, BC 50%, SC/ST/Differently abled 40%) are its standard, and the
  self-assessment says it holds no cut-off rather than turning a percentage into one.
- **`JEE_MAIN_2026_EXAM` was read on 2026-10-06** from the National Testing Agency's own documents, all linked
  from jeemain.nta.nic.in (files on NTA's store cdnbbsr.s3waas.gov.in): the Information Bulletin – 2026 (91 pp.,
  text layer; cited by the bulletin's **printed** page number, which NTA's own FAQ uses — the PDF page is six
  more), the Syllabus for JEE (Main) - 2026 (17 pp.; the integral types, dy/dx + p(x)y = q(x), ψ/ψ², α and the
  ion lists were lost by the text layer and read from the page images), the FAQs (6 pp.) and the Press Release of
  20 April 2026 declaring the Paper 1 result (a scan, read from its images; its pages listing candidates by name
  are not transcribed). Every value is cited with `jee(id, doc, page, clause, excerpt)`. **The 2026 cycle is
  over**; 2027 is its own exam (next bullet). The record:
  `examNature: 'ADMISSION_TEST'`, no posts; one stage carrying all three papers' sections (Paper 1's totals, the
  others in `qualifyingNature`) because Papers 1, 2A and 2B are alternatives, not a sequence; a `patternTree`
  examination → Paper 1 / 2A / 2B → subjects / parts → Section A (20 MCQ) / B (5 numerical); both sessions' dates
  (Paper 1 held 21–24 and 28 January and 2, 4, 5, 6 and 8 April 2026, from the press release; the bulletin's
  plans for city slips and results kept as tentative); admit-card events as NTA prints them — city slips by month
  and the admit card as a rule ("03-04 days before the date of the Examination"); the declared Paper 1 result; the
  six category-wise **JEE (Advanced) eligibility percentiles** as value-only `cutoffsHistory` rows (`cutoffType`
  says what they are; the marks-based self-assessment never compares a mark to a percentile); 64 syllabus topics
  plus a `syllabusTree`; a three-step practice form with fifteen cited traps; nine NTA question papers (Session 2,
  Paper 1) and three final answer keys as role-tagged links; twelve FAQs. csab.nic.in timed out from this machine
  and is not linked. Its learning library is in the bullet after next.
- **`JEE_MAIN_2027_EXAM` was read on 2026-12-04** from NTA's own 2027 documents: the Public Notice of 24.10.2026, the
  Information Bulletin – 2027 (93 pp.; cited by its **printed** page, which is the PDF page − 1 — 2026's was − 6; the
  Appendix VI form replica is images and was not transcribed), the Syllabus 2027, the advisory of 28.10.2026, the
  clarification of 30.10.2026, the FAQs 2027 and the correction-window notice of 27.11.2026 (a scan, read from its
  images). It is its own exam (`exam-jee-main-2027`), cited with `jee27(…)`; no value is 2026's. The syllabus is word
  for word 2026's on all 17 pages apart from the year (compared page by page, formula images included), so its 64
  topics and tree reuse 2026's structure and are re-cited node by node to the 2027 document (`jee27Recite`, which
  cites nothing rather than borrow a non-syllabus citation). What 2027 changed, all from its bulletin: Class XII
  passed in 2025/2026 or appearing in 2027; a ₹500 late-fee window; Third Gender abroad ₹2,500; 2A+2B PwD time
  4 h 40 min; water allowed and a pen given at the centre; two photographs; no NIT 75% rule printed. Session 2's
  application dates are tentative, as the notice calls them. The 30.10.2026 fresh-form clarification is a
  corrigendum reconciling the bulletin's "more than one form is UFM". 23 cited traps; no result, cut-off or
  percentile exists yet and none is shown; NTA's 2026 Session 2 papers, still listed, are linked as previous-year
  papers; the 43 learning entries were carried over after their links were re-checked. **Two cycles of one exam**
  exposed `examNamedIn` switching cycles on a shared name ("jee" inside 2027 opened 2026): a cycle sharing every
  naming word is named only by its year, and from another exam the named year, else the latest cycle, wins
  (`examNameWords`, `sameExamName`; check: `assistant_action_exam_check.ts` section 5b).
- **`IBPS_PO_EXAM` was read on 2026-12-04 from IBPS's own CRP-PO/MT-XVI documents**, all listed on
  ibps.in/index.php/management-trainees-xvi/ and fetched from /wp-content/uploads/: the Notification of 01.07.2026
  (54 pp.), the Window Notification, the corrigenda of 20.07 and 27.08.2026 with their updated Annexure I, the PwBD
  notice of 07.08.2026, the Main result of 27.11.2026 and "Process for Arriving at Scores" — cited with
  `ibpsNotice` / `ibpsDoc(id, doc, page, clause, excerpt)` by **PDF** page (the notice prints its own number three
  less; the simulator's old references used printed numbers and were converted). **It replaced a placeholder**
  (4,455 vacancies, ₹36,000 basic, invented dates, a "memory based" PYQ, 2023–24 cut-offs, all on the sourceless
  `ibpsProvenance`, now deleted). The record: 11 banks; 7,565 indicative vacancies (6,715 → 7,365 → 7,565, two
  corrigenda, the latest governing via `factEvidence`); pay as printed (no Scale-I figure is printed); age 20–30 as
  on 01.07.2026 with relaxations; a degree held on the day of registering; a Preliminary that only shortlists
  (100 marks, sectionally timed); a Main of 225 marks (four objective tests, 200 marks in 160 min, plus a 25-mark
  descriptive paper; held 04.10.2026); a Personality Test and Interview (100 marks, 80:20); the declared Main
  interview shortlist of 27.11.2026 (**no registration number transcribed**) and the Main cut-offs on the total out
  of 225 as `tier2Cutoff` rows. **IBPS takes rows down as the cycle moves on**: the Preliminary's dates and result
  were already gone, so they stay at the planned "August, 2026" / "September, 2026", tentative. IBPS prints no
  syllabus, so `syllabus` is empty.
- **`APPSC_GROUP2_EXAM` was read on 2026-12-04 from APPSC Notification No. 37/2026**: the Brief Notification
  (13/10/2026), the Detailed Notification (10/11/2026, 98 pp., text layer complete; fee, vacancy and scheme pages
  checked against the images), the web note and the Corrigendum of 12.11.2026, cited with `apg2(…)` / `apg2Doc(…)`
  by printed page (= PDF page for pp. 1–61). **It replaced a placeholder** (897 vacancies, a 2026 CBT Prelims, a 2024
  cut-off, an "OFFICIAL_PYQ", photo sizes, all on `appscProvenance`, now deleted). The record: 720 vacancies in 30
  post codes (471 Executive, 249 Non-Executive; Junior Office Assistant codes 14–30 print age and pay once, in a
  merged cell) with age bands, pay and local cadre; the brief notice's 686 provisional vacancies, its 30/11 close
  and its GST Officer scale kept as superseded behind a corrigendum; the 12.11.2026 corrigendum makes Sub-Registrar
  Gr-II 18–44 (printed 20–44) — the post is cited to its own row (the corrigendum names it only "PC.No.05") and the
  correction is stated in its conditions. Three stages: an OMR Screening Test (one GSMA paper, 150 marks,
  21/02/2027) shortlisting 50 per vacancy; a CBRT Mains of two objective 150-mark papers the merit is counted on
  (date "announced later"); a qualifying Computer Proficiency Test recorded as `ExamStage.skillTest` at 30/35/40 of
  100 (no EWS standard printed). Negative marking 1/3 in both written stages. 48 syllabus topics from Annexure-II plus
  a `syllabusTree`; the fee ₹250 + ₹80 (exemptions lift only the ₹80); 17 cited traps; 14 FAQs. No cut-offs, no
  practice questions. `APPSCGroup2PracticeEngine` states this pattern.
- **Resource libraries for IBPS PO, APPSC Group-I / Group-II, TG TET and JEE (Main), added 2026-10-06** — every
  link opened from the authoring machine (HTTP 200, final address compared with the one requested), every official
  page's publisher read from the page itself, every YouTube channel's identity and subscriber count read from its own
  `/channel/UC…` page (several obvious `@handles` were impostors or dead). Built with `openResource()` (FACT /
  OFFICIALLY_VERIFIED, the quote is the page's own title, no publication date) and `coachingSource()` (RECOMMENDATION /
  UNDER_VERIFICATION, naming the exam's own authority as the one that governs — `communitySource()` is SSC-worded and
  stays SSC's). Each card carries an explicit `role`, so placement follows the one model: notifications, syllabus
  pages, old papers and keys go to their sections, only study material, lessons and practice tools to the library.
  Learning entries: IBPS 37 (RBI, India Budget / Economic Survey, PIB, DFS, DICGC, NIOS lessons, NCERT maths on
  DIKSHA, NCFE, 8 coaching channels); APPSC Group-I 21 / Group-II 20 (AP budget volumes, the Constitution, the AP
  Reorganisation Act (MHA's copy 404 from 2026-12-04; since 2026-12-05 the Gazette of India copy on the Government of
  Telangana's e-Procurement portal — India Code answered 504 from the user's network), NIOS, ISRO, PRS's budget analysis, 8 Telugu coaching channels; each item filtered to the
  exam it serves); TG TET 34
  (T-SAT's own TG TET 2026 playlists per paper and subject — the Government of Telangana's channel — NIOS D.El.Ed,
  DIKSHA Telangana, 8 coaching channels); JEE 43 (NCERT Class 11–12 books on DIKSHA, SATHEE — Ministry of Education
  with IIT Kanpur — NTA's mock test and Abhyas, IIT-PAL channels, Khan Academy, 9 coaching channels). SATHEE's lessons
  are on a YouTube channel run by Prutor Ai, which sathee.iitk.ac.in links to; it is labelled "linked from SATHEE · not a
  government channel" (RECOMMENDATION / UNDER_VERIFICATION) — a link from an official site does not make it official.
  **Removed on 2026-10-07** because they stopped answering from this machine (connection timed out, in curl and in the
  browser): apsdps.ap.gov.in (AP Socio Economic Survey 2024-25, Swarna Andhra @2047, the Publications page) and
  cse.ap.gov.in (AP school textbooks) — 4 cards from each APPSC library; add them back once they open. Left out on
  purpose: SCERT Telangana's 74 textbook PDFs (the host dropped ~70% of connections — add them once they open from
  the candidate's network), DIKSHA's "English" Class 11 Maths book (it serves NCERT's Hindi chapters), a budget PDF
  whose address contains a literal "...", India Year Book (sold, not free), and every re-hosted copy. A study page its
  publisher titles "Syllabus" (NIOS's course outline) is retitled "course material", so "what is the syllabus" never
  hands it over.
- **`APPSC_GROUP1_EXAM` was read on 2026-10-07 from APPSC Notification No. 07/2026 (06/10/2026)**, the Commission's
  66-page PDF (text layer; the fee amounts and a few words the text layer drops were read from the page images),
  cited by page with `apg1(id, page, clause, excerpt)`. **It replaced a record with no APPSC document behind it** — a
  January 2026 notification, an April 2026 Prelims, 89 vacancies, a 2024 cut-off of 84.50, an "OFFICIAL_PYQ" and a
  photo spec of 3.5 × 4.5 cm, all cited to one homepage provenance (`appscProvenance`, which Group-II still uses). The
  record: 166 vacancies (5 carried forward) in 13 posts with their age bands (18–44; DSP (Civil) 21–30; DSP
  (Communications) 18–30, which also needs a B.E./B.Tech. in ECE/ETE/Radio — a post `ruleGroup`) and pay scales;
  applications 06–27/10/2026 11:59 PM — **extended to 09.11.2026 by APPSC's web note of 27/10/2026** (read 2026-12-05 from the
  portal's ATTENTION list; `corr-appsc1-extension`, the notice's 27/10 kept SUPERSEDED; the BC/EWS certificate window and
  the correction window follow the closing date, so their texts name 09.11.2026), corrections for 7 days after at ₹100 each (a tentative date, since it is a
  rule); the Screening Test on 24/01/2027 and **no Mains date** ("announced later"); three stages — a Screening Test of
  two 120-mark papers that only shortlists (50 per vacancy), a descriptive Mains (Telugu and English qualifying at
  40/35/30%, Papers I–V 750 marks) and a 75-mark interview (825); age relaxations as printed (SC, ST, BC and EWS 5,
  PBD 10, service-based ones as conditions); 86 syllabus topics from Annexure-II plus a `syllabusTree` in its layout;
  the fee (₹250 processing + ₹120 examination, the latter exempt for SC/ST/BC/PBD/ESM, white-card families and
  unemployed youth); BC Non-Creamy Layer and EWS certificate windows; Hall Tickets as a release rule; exam-day rules
  from Annexure-III; 14 FAQs. No cut-offs and no practice questions: APPSC publishes neither for this cycle. The
  Mains Paper-II node uses the syllabus heading "History, Culture and Geography…" (the scheme table prints
  "History and Cultural…"), which is what lets the study plan split its 150 marks between History and Geography.
- **Resource library (SSC CGL only), links only.** `officialSource()` / `pendingSource()` build
  `DataProvenance` for external links. Every `OFFICIAL_PORTAL` entry was HTTP-checked on 2026-09-09 and carries
  `linkVerifiedDate`; `ncert.nic.in` timed out from the authoring machine so it is marked
  `UNDER_VERIFICATION` ("Link check pending") rather than claimed verified. `isEssential`
  pins a resource to the "Start here" shelf. Sources are government/regulator domains only
  (SSC portal, PIB, e-Gazette, Legislative Dept, NDLI, SWAYAM, NIOS, MoSPI, Census,
  National Portal, NCERT, India Code, Sansad, RBI, NPTEL). **38 entries, all answering HTTP 200
  on 2026-09-09**: 3 direct PDFs, 20 official portals, 6 single video lessons, 8 YouTube
  channels, 1 practice tool.
- **Coaching content is listed, and labelled as such.** The eight most-followed free SSC
  YouTube channels (Adda247 SSC, Gagan Pratap, Rakesh Yadav, Rankers Gurukul, SSC Wallah,
  Parmar SSC, Piyush Varshney, English With Rani Mam) are in the library because candidates
  actually use them, but they are not government sources. `communitySource()` records them as
  `RECOMMENDATION` / `UNDER_VERIFICATION`, with the subscriber count and check date as the
  stated basis, an explicit "GovOS does not endorse this and has not fact-checked its
  lessons", and the rule that the SSC notice governs where they disagree. Channel identity
  was confirmed by fetching each channel page, not assumed from memory. PRS Legislative
  Research is listed the same way: useful, widely cited, not official.
- **The library is not static.** Four things refresh on the server without a code edit
  (see `app.py` → "Live resources"):
  1. **SSC's own notice board**, read from the portal's public API
     (`ssc.gov.in/api/general-website/portal/notice-boards` with the site's own attribute list;
     attachments become `ssc.gov.in/api/attachment/<path>` links). Shown as a "Latest from SSC's
     notice board" shelf in section 12 Official Links (`OfficialNoticeBoards`; it used to sit at
     the top of the library, but a notice is not study material), for the exams `LIVE_NOTICE_BOARDS` lists,
     CGL-filtered by headline with an "All SSC notices" toggle. Official by construction — it is SSC's board — so it carries a
     LIVE · OFFICIAL badge and the fetch time. Cached 6 h.
  2. **Channel uploads** from each YouTube channel's public Atom feed
     (`youtube.com/feeds/videos.xml?channel_id=UC…`, no API key). The three newest appear on
     the channel card with the fetch time. Cached 6 h per channel.
  3. **Link health on a schedule.** The library registers its URLs on load
     (`POST /api/resources/health/sync`); a daemon thread re-checks anything older than 12 h and
     stores results in `resource_link_health`, so badges are current without clicking. New
     URLs are checked in the background and the page re-polls once after 15 s. "Verify all
     links now" forces a sweep (`/health/recheck`) and stores it for the next visitor.
  4. **Verifier additions.** A PROMOTED research finding gets "Add to Resource Library" in the
     Trust Panel (`POST /api/resources/additions`, admin). **An addition belongs to one exam**
     (`resource_additions.exam_id`, required on every new addition; `GET ?exam_id=` filters, and the
     library asks for its own exam's only) — it used to appear in every exam's library. The server
     derives the **source kind from the URL and the addition's exam on every read** (`_addition_source_kind`)
     and never stores or accepts it from a client, so a coaching site can not be filed as official.
     **Officiality is ownership, not a domain suffix:** OFFICIAL only on the exam's own authority's estate
     (`estate_of` of its `officialDomain`); any other government host is GOVERNMENT_SITE ("GOVERNMENT SITE ·
     NOT THIS AUTHORITY'S OWN"), so pib.gov.in or ssc.gov.in added to UPSC is never UPSC's source, and an
     exam GovOS does not hold has no official estate at all; then TRUSTED_PUBLIC / THIRD_PARTY. OFFICIAL
     appears via `additionToResource()` labelled "ADDED <date> · VERIFIER-APPROVED FROM LIVE SOURCE
     RESEARCH", with `UNDER_VERIFICATION` provenance, no excerpt and no publication date — adding a link
     quotes nothing from it (it used to be OFFICIALLY_VERIFIED with GovOS's own sentence as the quote and
     the day added as "published"); anything else is `type: THIRD_PARTY`
     (`resourceFormat: EXTERNAL_PAGE`, "Third-party (not official)" filter group, amber "THIRD-PARTY LINK"
     card, tag "THIRD-PARTY · NOT OFFICIAL · NOT FACT-CHECKED", `RECOMMENDATION` / `UNDER_VERIFICATION`
     provenance, never counted among "official government sources"). Its link joins the health schedule.
     First use: the Manabadi.com list of 77 TSPSC papers was added to TGPSC Group-I on 2026-10-01 (none
     of them is the 02/2024 paper; its description says so).
     `…/retire` hides it again. This is the only path by which research reaches candidates,
     and it is a deliberate second click after Promote — **enforced by the server**: an addition
     naming a `findingId` must name a PROMOTED finding and carry that finding's own link (the UI
     only hid the button), and one made without a finding does not claim to come from research.
  The background loop wakes hourly and refreshes only what is past its own interval, so
  upstream sites are not hammered; a failed refresh keeps serving the last good copy and says
  so (`stale`/`error`). **A request never waits on an upstream** (`_feed_cached`): a stale copy is
  served at once and refreshed behind it, one fetch runs per feed at a time, a failed upstream is
  not retried for 15 minutes, and a forced `?refresh=1` of a copy under a minute old serves the
  copy. Each step of the hourly loop runs on its own, so one failure no longer skips the rest. The
  link checker answers anyone, so it reaches **only public addresses**, on every redirect hop
  (`_public_link`). Everything lives in three tables: `resource_link_health`,
  `live_feed_cache`, `resource_additions`. The static list in `data.ts` remains the seed and
  the fallback when the server is down.
- **`YOUTUBE_CHANNEL` vs `YOUTUBE_COURSE`.** A channel has no single video to embed, so it
  opens on YouTube; only a `YOUTUBE_COURSE` with a real `youtubeEmbedId` plays in the reader.
  The player used to fall back to a hardcoded video id when the field was missing, which
  silently showed the wrong lesson; it now renders only with a real id.
- `ALL_POST_STUDY_PATHS` + `getPostStudyPath(id)` — resolves current, legacy and
  equivalent post ids to an authored study path.
- Mock repository: `OFFICIAL_10_MOCK_PAPERS`, `NEW_DISCOVERED_PAPERS`, `SUBJECT_MOCK_TESTS`,
  `TOPIC_DRILL_TESTS`, `generateCustomMockTest(config)`.

**Full-shift papers are template-cycled.** 35 `*_TEMPLATES` entries exist (4 reasoning,
14 GA, 15 quant, 1 English, 1 computer); `buildFullPaperQuestions()` cycles them with
`i % len` to fill each "100-question" paper, so all papers share the same underlying items.
Adding real past-paper questions means extending those arrays.

**Custom tests are topic-scoped, not template-cycled.** `TOPIC_CATALOG` lists 47 topics (34 in-syllabus, 13 recognised as out-of-syllabus) —
key, label, subject, recognition aliases, `inSyllabus`, and an optional `generate()`. Asking
for "12 questions on calculus" must produce twelve calculus questions, so:

- `parseTestRequest(query)` turns a chat message into `{subjects, topics, numQuestions,
  difficulty, durationMinutes?, focusGoal, unrecognised}`. Aliases match on **word
  boundaries** (plural-tolerant): substring matching read "quantum physics" as Quantitative
  Aptitude, "Framework" as Time & Work and "Similar Triangles" as Simple Interest. The count
  comes from a number attached to a question-word, never from "in 10 minutes". `simple` and
  `speed` are topic words, so they are not read as difficulty.
- `generateCustomMockTest` draws per requested topic: matching bank questions first, then
  the topic's generator. Each bank question belongs to exactly **one** topic — the one whose
  longest alias its name contains (`ownerOf`) — so a trigonometry question never fills a
  speed-and-distance drill.
- **Question sources.** 12 procedural generators (calculus, percentage, ratio, average,
  SI/CI, profit & loss, time & work, speed-time-distance, algebra, number series,
  coding-decoding, direction sense) build questions from seeded random values and compute
  the answer, the distractors and the worked steps. 5 curated sets (synonyms/antonyms,
  idioms, error spotting, active-to-passive voice, computer basics — 58 items) are written
  and checked by hand, because language and factual items cannot be generated safely. All of
  it is `GOVOS_AUTHORED` and renders as "GovOS practice question"; never label it official.
- **A topic with nothing to serve is refused, not substituted.** `topicHasSupply()` is true
  when the bank or a generator can supply it. If every named topic lacks supply, the chat
  says "X is in the SSC CGL syllabus, but GovOS has no questions on it yet", lists what it
  can build in that subject, and builds nothing — "history 10 questions" must not quietly
  become a polity test. Subject fills (`suppliersForSubject`) exclude off-syllabus topics,
  so a mixed Tier-1 test never opens on calculus, and `rotateStart` varies the opening topic.
  A request with no recognisable topic in any phrasing ("cooking recipes 10 questions")
  strips request grammar and reports the leftover words as unrecognised.
- **Scarcity is stated, never hidden.** If a topic runs out the test widens to the rest of
  that subject, then to the other Tier-1 sections, and finally stops short — a question is
  never repeated inside one paper. Every decision lands in `generationNotes[]`, which the
  chat prints back, plus `requestSummary` and the count of questions actually on the
  requested topic in `description`.
- **Typos are forgiven, and said so.** Exact alias matching runs first; only if it finds no
  topic does `containsAliasFuzzy` retry, accepting a word once repeated letters collapse
  ("workk") or within one edit for 5+ letters, two for 9+. Words under four letters stay
  exact, so "si"/"ci" cannot drift. Every correction lands in `corrections[]` and the chat
  prints "(I read "workk" as "work".)" — a silent correction would hide a wrong guess.
- **Out of syllabus is named, not guessed around.** `TOPIC_CATALOG` carries thirteen
  `inSyllabus: false` topics with no generator (matrices, vectors, complex numbers,
  differential equations, programming, ML, essay writing, Hindi, foreign languages, law,
  accounting, medical, engineering) purely so the chat can say "X is not part of the SSC CGL
  syllabus" and list the nearest in-syllabus topics, instead of "could not match". Calculus
  keeps its generator and is still built with a syllabus note, because the user asked for
  that. A request matching nothing at all produces no test; the chat says it may be spelled
  differently or be outside the syllabus, and offers examples.
- Pace words are stripped before topic matching, so a "speed drill on Indian Polity" is not
  read as speed-time-distance. Watch for aliases that belong to two topics: "articles" means
  constitutional articles here, so grammar claims "article usage" instead.
- **"Test my weak areas"** (the fourth quick-prompt pill) reads `pastAttempts`, tallies
  answered questions by catalogue topic via `matchTopicByName`, and drills the four topics
  below 60%, naming each with its accuracy. With no answered questions on record it says so
  and gives a mixed test instead of pretending to personalise.

A harness that re-derives every generated answer from the question text lives in the
session scratchpad (`gen_test.ts`); the last run checked 1090 answers with 0 mismatches.
Re-run it after touching a generator: copy it to `src/`, `npx esbuild src/__gen_test.ts
--bundle --platform=node --format=cjs --outfile=<tmp>.cjs`, `node <tmp>.cjs`, then delete it
(the repo keeps 5 source files).

### Two exams, one page: nothing SSC-shaped is baked into a section
`ExamDetailView` renders every section from the record. Prose the components used to carry
for SSC moved into the SSC record, and the UPSC record supplies its own:
- Section 03 maps `exam.eligibilityHighlights` (title, body, provenance) — four cards for
  UPSC (age, attempts, degree, fee), three for SSC; with none it lists `globalRuleGroup`.
- Section 06 names `exam.syllabusSourceNote`; the Post Study Plan view appears only where
  `examHasStudyPaths(exam)` — SSC's posts differ in papers, UPSC's services are all selected
  by the same papers, so UPSC gets a sentence saying so rather than the ASO path.
  **It also opens on the view that exam has content in** (`defaultSyllabusView`, re-run on
  `exam.id`): defaulting everything to Post Study Plan meant UPSC's fully authored 18-topic
  syllabus looked *empty*, because the first thing shown was the notice explaining why there
  are no post-wise paths. An exam without study paths opens on the Official Gazette Syllabus,
  and that notice now carries buttons into the syllabus, the tree map and the roadmap rather
  than dead-ending. This is read from the register, so a newly added exam behaves correctly the
  day it lands.
- **The Trust Panel's syllabus revisions are no longer SSC-only.** The Corrigendum tab pinned
  `syllabusExam` to `SSC_CGL_EXAM`, so no other exam's syllabus could be revised at all — the
  watch, the topic dropdown, the form and the applied list were all SSC's. It now has an exam
  picker over every register entry with a syllabus, opens on the candidate's current exam, and
  re-reads the board and the revisions when the exam changes; the form resets with it, because
  a topic id from one exam means nothing in another. Verified end to end: a UPSC AMEND applied
  through the API is listed in the panel under UPSC, reaches UPSC's syllabus list and carries a
  REV chip on its tree-map node, and is absent when the picker is switched back to SSC.
- Section 10's heading and column labels come from the exam's cut-off years and stages, so
  UPSC reads "Preliminary ... (General Studies Paper-I, of 200)" and "Main ... (of 1750)".
- Section 12 maps `exam.officialLinks` (six for UPSC, SSC's three).
- `ApplicationGuide` names the guide's own portal, and **each exam's mock application form is
  its own**. `ApplicationSimulatorSpec` (types.ts) holds one exam's form as data — the portal's
  own cards, the fields it collects, and a list of traps, each firing on a declarative rule
  (`VALUE_IN`, `VALUE_IN_ALL`, `DATE_OUTSIDE`) and quoting the clause it breaks with its page.
  `ExamApplicationSimulator` renders whatever spec it is handed and holds no form content of
  its own, so a new exam gets a working simulator by authoring its form from its own notice and
  nothing else. It carries `examId` and refuses to render for any other exam, the same rule the
  practice engines follow. Order of preference in the guide: the exam's own spec, then SSC's
  bespoke `PracticeApplicationSimulator` (kept because it validates real image uploads against
  SSC's published pixel specs — no other authority prints those in its notice), then an honest
  "not authored yet" note. **Never point one exam at another's form.**
- **UPSC CSE's form was read from the notice on 2026-09-15** and follows the portal's real four
  cards: Account creation → Universal Registration (URN) → Common Application Form (CAF) → the
  examination-specific module (notice p.1). Fifteen traps, all the notice's own: the signature
  is signed **three times, one below the other, in black ink** (p.2, NOTE 3); the photograph is
  **uploaded *and* captured live**, neither replacing the other (NOTE 2); there is **no
  withdrawal and no correction of any field** after submission (§2.1); the one-time URN edit
  applies only to applications submitted after it is re-locked (NOTE 1); the URN is registered
  once in a lifetime; centres are **first-apply-first-allot** with a ceiling on all but Chennai,
  Dispur, Kolkata and Nagpur (p.10); the fee is ₹100 by net banking/card/UPI only, exempt for
  Female/SC/ST/PwBD, and any other mode is **summarily rejected** (p.16, §4 Note I); the window
  closes at **6:00 PM** on the last date, not midnight (p.3); the age band is 2 Aug 1994 to
  1 Aug 2005 (p.14). Reading the notice for this also corrected two clauses the record had
  wrong — it had said the live capture replaces the upload, and that blue ink was acceptable.
  Where the notice defers to the portal's own upload screen for sizes, the form says so rather
  than printing a made-up specification.
- **A notice PDF is not the last word on a date — check the Commission's examination page.**
  The notice (revised 06.02.2026) prints 24 February 2026, 6:00 PM as the CSE 2026 last date.
  UPSC's own page for Civil Services (Preliminary) Examination, 2026 records **27/02/2026 -
  6:00pm**: the Commission extended the window by three days after publishing the notice, which
  is its habitual step (upsconline.nic.in was showing the same "extended by three (03) days"
  wording for an unrelated post the day this was checked). The user caught this; the form had
  been built from the notice alone, which by construction cannot see a later extension. Both
  dates are now in the record — 27 February operative and cited to the page
  (`upscProvenanceLastDate`), 24 February kept as a `SUPERSEDED` entry, and `corr-upsc-02`
  explaining the move — so the timeline shows one struck through and the chat answers with the
  other. **Rule: for anything that can be extended or rescheduled (application windows, exam
  dates, fee windows), the authority's examination page outranks the notice PDF, and a
  discrepancy is a corrigendum to record, never a value to silently overwrite.** Since UPSC's
  rebuild (below) the old exam page is gone; the same date is printed in the Commission's
  Archived Examination Notifications table (`/exam-notification/archives/`, "27/02/2026, 06:00 PM"),
  which `upscProvenanceLastDate` now cites.
- **upsc.gov.in was rebuilt on 19 Nov 2026** (a Next.js site; the old Drupal one is gone). Every
  `/sites/default/files/…` file and `/examinations/…` page returned 404 — 160 of the 172 UPSC addresses
  in the repo. On 2026-12-03 they were re-pointed: files now live under `/uploads/YYYY/MM/` (the folder
  is the upload month, not the document's date), matched to the record's old file **by name**, by name
  plus the new store's upload suffix (`-1`, `_0-1`), or — where UPSC renamed the file
  (`civil-services-examination-2025-1.pdf` for the 2025 cut-off sheet) — **by the exam and title UPSC
  files it under** in the page data. The notice is byte-identical under its new name. Nothing was
  matched by guess; the file contents were not re-read except the notice. Two documents UPSC no longer
  lists anywhere: the 18 June 2026 Prelims name list (linked as the Internet Archive's copy of UPSC's
  file, and titled so) and the 15 May e-admit-card press note plus the admit-card row of the old exam
  page (no copy exists: they keep their quoted words and carry **no link**, so the Evidence panel says
  the source is incomplete). The page addresses that moved: question papers `/exam-documents/question-papers/`
  (older years `/archived-exam-documents/…`), cut-offs `/exam-documents/cut-off-marks/`, notifications
  `/exam-notification/` (+ `archives/`), calendar `/examination-calendar/`, past exams
  `/previous-exam-details/`, active exams `/active-examinations/<slug>/`. **The new pages put each
  document's address only in the page's embedded data** (the table shows a "View" button whose title
  is the file name); read the `"url":"https://www.upsc.gov.in/uploads/…"` records, not `<a href>`.
  "Latest Updates" is built in the browser by script and cannot be read server-side.
  `tools/exam_authoring/adapters/upsc.py` still reads the old `/examinations/active-exams` and does not
  work against the new site.
- `EligibilityCalculator` takes `exam` (main passes `liveExam`); the JSO and physical
  checks appear only where the exam has such posts. It opens on the candidate's saved profile, else empty (see
  Persistence).
- **The practice bank belongs to one exam.** `PRACTICE_BANK_EXAM_ID` in `data.ts` is SSC
  CGL; `PracticeEngine` offers the shift papers, sectionals and drills only there and shows
  an honest empty state pointing other exams at their official papers in Resources. The test
  creator still builds aptitude drills for any exam and names the exam it judges syllabus
  membership for (`syllabusName` in `planPracticeRequest`).
- The unions in `types.ts` widened rather than loosened: `SyllabusSubject` (SSC's six plus
  UPSC's areas), `ExamStage.tier` and `ImportantDate.type` gained `INTERVIEW`, and
  `ResourceItem.subject` gained the UPSC library's groups.

**UPSC has a live board as SSC does.** UPSC's RSS lists only recruitment advertisements and its
old What's New page went with the November 2026 rebuild, so `app.py` reads the **Active
Examinations** page and each active examination's own page (`_fetch_upsc_notices`, at most 15
pages): every document record in the page data, with **UPSC's own upload date** (`dd/mm/yyyy` or
`16 Sep 2026`). One item per examination, document type and date — a day's 104 Mains question
papers are one item linked to the exam's page; the site logo (a record with no type) and a
notification's Hindi copy (`id` ending `-hin`) are not items. `firstSeen` is still carried across
refreshes for anything UPSC left undated. A listing with no examinations, or exam pages with no
document data, is a failed read (the last good copy stays); one exam page failing is not. Cached
six hours as `upsc-notices`, refreshed in the hourly loop, served at
`GET /api/resources/live/upsc-notices?scope=cse|all`. The Official Links section shows "Latest
from UPSC's examination pages — Civil Services" for a UPSC exam ("uploaded <date>", or "first
seen" only where UPSC printed none), and the syllabus watch judges UPSC items by UPSC's date.
Tests: `UpscBoardReadsTheRebuiltSite` in `test_persistence_integrity.py`, on fixtures shaped like the
real pages (escaped JSON inside a script string).

### The exam pattern is read from the authority's own scheme

`tools/exam_builder/pattern.py` reads an examination's structure out of whatever its
authority published, and `PATTERN_AUDIT.md` records what four real notices actually look
like. There is no `TIER_1`: the model is a recursive `PatternNode` carrying the authority's
own word for each level (`level_label`), so Stage → Paper → Section, Stage → Subject and a
single stage on its own are one shape at different depths.

Four captured notices lay their scheme out four different ways, and no two share a layout:
a clause-numbered heading over a flattened table whose duration cell spans every row and
whose marks read `60*3 = 180`; two lettered headings over tables with a totals row in the
middle; a phase heading with the penalty in prose and the minimum marks split across
`SC/ST/PWBD` and `Others` columns; and one with no table at all, just labelled lines under
"Qualifying Papers:" and "Papers to be counted for merit:". What the reader keys off is
structure and vocabulary every authority shares — a marked heading, a table whose own header
names its columns, rows delimited by the labels they carry, and rules stated beside the table
they govern.

Rules that cost real defects to learn, all of them in the file's comments:

- **A heading has no verb.** In a flattened PDF no line ends in a full stop, so "Tier-II will
  consist of Paper-I, Paper-II and" read as a heading and one notice produced 31 stages.
- **A row's ordinal must continue the sequence.** "35 30 English and" is the middle of a row,
  not row 35.
- **A table's reading runs past row-shaped headings** ("Paper-II Statistics" is a row) but
  stops at one with its own table under it, or one carrying a stage's own label.
- **A merged cell is refused.** A row that sums itself across parts the table does not
  separate is `NEEDS_REVIEW` with its raw text kept; a confident wrong mark is worse than a gap.
- **A derived figure is never a printed one.** `Fact.derived_from` keeps them apart, and the
  UI prints "(computed)".
- **A qualifying statement attaches to the node it names**, by that node's code, anywhere in
  the document — the sentence that says a stage's marks are not counted for the merit sits
  pages away from the stage.

`may_supply_pattern()` is the gate: a document that belongs to another exam supplies nothing,
and one that merely mentions this exam supplies nothing unless its own title block names it.
`pattern_merge.py` folds the result into the record field by field — never overwriting an
authored figure — and `compat.pattern_tree()` projects it into `Exam.patternTree`, which
section 05 renders at whatever depth it has. The section's heading no longer says "2-Tier",
and `stageBadge()` shows the authority's own label ("Tier-I", "Phase I") or the stage's
position, never the internal `TIER_1`.

### Previous-year papers and answer keys: the paper is the identity

`tools/exam_builder/pyq.py` reads three different things and keeps them apart — a catalogue
of the papers an authority publishes, the questions of a paper whose text can be read, and
the answer keys it issues. `PYQ_AUDIT.md` records what the four captured authorities
actually publish, which is the reason for that split.

**Identity is `PaperIdentity`, never exam-plus-year.** Exam and year identify a *cycle*; a
cycle holds many papers, a paper may be sat in several shifts and printed in several
languages, and a key belongs to exactly one of them. `OfficialQuestion.identity_key()` is
the paper *and* the number, because two shifts of one day both have a question 47. Nothing
in `pyq_merge.py` compares a question number, a question's text or an answer before it has
compared the paper.

**A listing page cannot vouch for a file.** One authority publishes 702 PDFs for every
examination it conducts on one page; 424 carry this exam's own codes and 410 resolve to a
paper-level identity read from the file's own naming. The caller supplies which codes are
its exam's and what they mean (`CSM` is that authority's Main examination), because only the
caller knows; everything else is refused and counted.

**Every one of those papers is a scan with no text layer.** Each is catalogued with its
identity and its link, and its contents are `NOT_EXTRACTED` with the reason — a fact about
the file, not about the authority. Nothing is OCR'd into questions: OCR of a scanned booklet
loses word spacing and misreads option labels, and a wrong option label is a wrong answer.

**An answer key can exist without a paper, and does.** Another authority publishes no
question papers and announces every key in a dated notice naming the examination and the
tier. Those become `AnswerKey` records with the kind the notice calls them, the publication
date, the challenge window and the access route, and `entries: []` — the key exists, its
paper is exact, and its answers are served only to each candidate through their own login.
A final key records the provisional one it supersedes; both are kept.

Rules the real documents taught: a question number and an option label look identical in
extracted text, so each is read as whatever *sequence* it continues, and where a paper
numbers its options as it numbers its questions the question says the boundary was read from
the sequence rather than the page. A key whose paper cannot be identified is not recorded at
all — never attached to the nearest-looking paper. And no answer is ever produced from
another year's key, another shift's key, a coaching site or the question looking obvious.

`compat.official_papers()` and `compat.answer_keys()` project into `Exam.officialPapers` and
`Exam.answerKeys`, which `OfficialPaperCatalogue` and `AnswerKeyPanel` render inside Practice
& PYQs for every engine. Both render nothing where an authority publishes nothing, so they
carry no exam of their own.

### The syllabus is read from the authority's own document

`tools/exam_builder/syllabus.py` reads a syllabus out of whatever its authority published,
at whatever depth that is; `SYLLABUS_AUDIT.md` records what the four captured notices
actually contain. The model is `SyllabusNode` — recursive, with `level_label` carrying the
authority's own word for each level and `scope` binding a node to the paper, stage or
section the document places it under. There is no closed subject union and no fixed depth.

Two of the four notices publish a syllabus, in two different layouts, and both are read:

- **A numbered clause hierarchy.** `13.10 Indicative Syllabus (Tier-I):` → `13.10.1 General
  Intelligence & Reasoning:` → prose; `13.11.1 Part A of Section-I of Paper-I (Mathematical
  Abilities):` → `13.11.1.1 Number Systems: …`. The clause number *is* the hierarchy and
  its depth is its own part count. **A clause is read whole, not line by line** — a flattened
  PDF breaks a title wherever the column ran out, so the colon that ends it is regularly on
  the next line.
- **Headings and bullets.** `SECTION III: SYLLABI FOR THE EXAMINATION` → `Part A—Preliminary
  Examination` → `Paper I - (200 marks)` → bullets, each one entry of that paper's syllabus.
  The bullet glyph is **U+F0B7**, the Symbol-font bullet a Word-authored PDF carries through
  extraction; without that one character in the class, that authority's whole syllabus read
  as nothing.

Rules that cost real defects to learn: a syllabus's own "Part A" heading does not end the
syllabus (only another section of the notice, an annexure, or a sibling syllabus clause
does); a heading must be numbered or marked, or the wrapped tail of a bullet becomes a
heading; and two sibling syllabuses at the same clause depth are two roots, not one nested
in the other.

`may_supply_syllabus()` is the gate and it is the pattern gate: a document belonging to
another exam — or to another *cycle*, since identity checks the year — supplies nothing, and
one that merely mentions this exam supplies nothing unless its own title block names it.
`syllabus_merge.py` folds the result into the record's authored topics without overwriting
any of them, and **a revision must say it revises the syllabus**: a notice whose file name
ends "Rev" is not a corrigendum, and treating it as one nearly superseded two topics.
`compat.syllabus_tree()` projects it into `Exam.syllabusTree`, which section 06's Official
Syllabus view renders above the flat topic list — the list stays, because the checkboxes,
the weightage, the tree map and the verifier's revisions are all built on it. The projection
makes node ids unique, but UPSC CSE's tree in `data.ts` predates that and repeats ids among
siblings (119 repeats, e.g. 18 `…-section-a` under its Main Examination), so the renderer keys
each level with `syllabusNodeKeys` (the id; a repeat becomes `id~2`, `id~3`), never the bare id.
Check: `syllabus_tree_keys_check.ts`.

**An exam whose authority publishes no syllabus gets no tree and says so.** Two of the four
publish none; the section states that in words and points at the Exam Pattern section, which
has those papers and their sections from the same notice.

### The admit card is read as events, never as one card per exam

`tools/exam_builder/admit_card.py` reads an exam's admit-card events out of whatever its
authority published; `ADMIT_CARD_AUDIT.md` records what four real authorities publish and
what the old model assumed. The unit is an **event** -- `Exam → Stage → Admit Card Event` --
because no two of the four publish the same shape: SSC puts a city-intimation date, an
admit-card date and the examination's own date in one sentence; UPSC publishes a row on the
exam's page; IBPS publishes two call letters, one per stage, at **month precision**; LIC
publishes a **rule** ("7 days before examination") and no date at all.

Three separations are the whole design, and each was a real defect:

- **A city intimation is not an admit card.** The record named one SSC milestone "Tier 1
  City Intimation Slip & Admit Card Release", `cityIntimationAvailable` was a boolean, and
  `cityIntimationDate` was computed as `label.includes('city') || type === 'ADMIT_CARD'`, so
  any admit-card date doubled as the city date. `AdmitCardNoticeKind` keeps them apart and
  the merge refuses to join them.
- **A release date is not an examination date.** They share sentences. `exam_date` is its
  own field, and where a notice states two exam dates the one after its own supersession
  marker governs while the earlier is named in the fact's note.
- **A homepage is not a download link.** The section's download button was
  `href={exam.officialDomain}` labelled "Official Download Portal" for every exam. `classify_url`
  calls a path-less URL a PORTAL; `downloadUrl` is emitted only where the authority published
  a file link, which is **nowhere** among the four -- all of them serve the document behind
  each candidate's own login.

Rules that cost real defects to learn, all in the file's comments: a date belongs to the cue
it sits **beside** (measured from where the cue ends), and a rival cue standing between a cue
and a date takes that date; a date in another **sentence** belongs to another statement; a
notice's **dateline** is not an event date; a **range** is quoted whole ("2/3 days", not
"3 days"); a **cell seam** in a flattened table ends a value, or one row's release becomes the
next row's exam date; and `Tier–1` with an en dash still names a tier.

`SourceOutcome` (schema.py) is where a fetch failure, an unreachable network or an unreadable
file is recorded. It is deliberately **not** a `Status`: NOT_PUBLISHED is a finding about an
authority, and "we could not reach the page" may never become one. `may_supply_admit_card()`
is the pattern gate, so another cycle's notice supplies nothing -- which is why **SSC CGL 2026
has no events**: all four notices that name the CGL are for the **2025** cycle.

`compat.admit_card_events()` projects into `Exam.admitCardEvents`, which section 14 renders as
one card per document, with the authority's own word for it, the row it was listed in, the
release as a date **or** a rule, the precision it was printed at, and a portal link labelled as
a portal. The section has **four** states, not three: the fourth says GovOS has not read this
exam's sources, because "not announced yet" is a claim about the authority. Green requires a
read source *and* a release date that has passed, and says GovOS cannot see the candidate's own
login -- it used to read "your Call Letter and reporting schedule are live" off a stale
`status: 'AVAILABLE'` in a record that had never been re-read. The sample hall ticket prints
the **names** of its fields; it used to print a roll number, a shift, a gate time and a named
centre that came from no authority.

### Results are read as declarations, not a self-assessment

`tools/exam_builder/results.py` reads an exam's **result declarations** out of whatever its
authority published; `RESULTS_AUDIT.md` records what four real authorities publish. This is
the authority's own act of declaring a result, and it is a different thing from section 16's
existing candidate self-assessment (`MultiTierResultEntry` — the marks a candidate types in,
compared against `cutoffsHistory`), which is untouched and stays.

The unit is a `ResultDeclaration` scoped to a stage (and post where named), never a fixed
Prelims→Mains→Final progression — the stage is the authority's own word. Three separations
are the design:

- **A declared result is not a scheduled one.** UPSC declares a written result as a dated
  PDF row on its exam page; IBPS only *schedules* one ("Result … September, 2026", month
  precision). A SCHEDULED kind carries `expected_at`, never `published_at`, so an expectation
  can never render as a declaration a candidate could act on.
- **"Qualified" is not "selected".** `QualificationState` is read only where the source
  states it — a shortlist is SHORTLISTED, never SELECTED — and `next_step` is read, never
  inferred from a fixed workflow.
- **A homepage is not a result link.** `documentUrl` is emitted only where the authority
  published a file link on its own host (the publisher takes the page's own `href`, never a
  constructed path); a portal is a separate key.

Identity is exam · cycle · kind · stage · post · document, so SSC CGL **2025**'s many result
notices stay out of the 2026 record, and UPSC's roll-number list and name list are two
distinct documents of one Preliminary result rather than a conflict. `results_merge.py`
carries a revision lifecycle (ORIGINAL → REVISED → CANCELLED → SUPERSEDED): a later official
revision supersedes the earlier declaration and *keeps* it; two declarations that disagree
with no revision between them are CONFLICTED and neither wins on timestamp. `SourceOutcome`
keeps a fetch failure off the field status, so "we could not reach the page" never becomes
"no result declared".

`compat.result_declarations()` projects into `Exam.resultDeclarations`, which section 16's
new "Official results from <authority>" panel renders above the self-assessment tool: one
card per declaration with its kind, stage, cycle, declared-or-expected date, outcome and
count where stated, a document or portal link, a Sourced Clause button, and a superseded
fold. It has an honest empty state — "GovOS has not read a result declaration … that is a
gap here, not a statement that no result has been declared" — never "not declared". Published:
UPSC CSE 2026 two Preliminary written-result declarations; IBPS PO 2026 two scheduled result
rows; SSC CGL 2026 and LIC AAO 2027 nothing (only prior cycles / no result row); APPSC not
read. No candidate-level data (roll numbers, names, ranks, marks) is published for any exam.

### Authority source discovery: the authority first, then the exam

Exam discovery (`discover.py`) looks for one exam's documents. `authority_discovery.py` looks at the
authority first — its navigation, its repositories (old question papers, notifications, results,
keys), its registration portal, the retired domain its pages still link to, its own channel and
accounts — and records everything in a **source graph** (`source_graph.py`): `SourceNode` (one
resource per normalised URL: role, node type, source class, status, content hash), `SourceEdge`
(how it was reached: `OFFICIAL_LINK`, `OFFICIAL_ARCHIVE_LINK`, `REPOSITORY_ITEM`, `APPLICATION_LINK`,
`REFERENCE_LINK`, `DISCOVERED_BY_SEARCH`, `SECONDARY_REFERENCE`, `DISCOVERY_SIGNAL`) and
`DiscoveryRun` (limits, frontier left unexplored and why, fetch failures, leads, Claude use). Runs
are stored whole in SQLite (`source_discovery_runs`, `SourceGraphStore`), never overwritten — an
audit record, not a fact store. Nothing in these modules names an authority or an exam.

- **Bounded and deterministic.** `<a href>` links are read from the HTML with the list label or
  heading each sits under (`1.AE.` above `1.AE-CIVIL.`); items listed without a link are kept as
  "listed, not obtainable". **A link in a table row keeps its row** (`Link.row`, `table_heading`):
  TGPSC lists every recruitment as a row whose documents are all called "Addendum", so the link's own
  words identify nothing and the row ("05/2026 - GROUP-I SERVICES …") is what the exam gate judges. A
  row too long (600 chars) or carrying too many links (8) is layout or navigation and is not used. Limits: 2 links deep, 25 pages, 40 files, 600 nodes. Off the
  authority's estate nothing is crawled except an archive one hop out; services (portals, logins),
  videos and social links are recorded, never fetched; files are fetched only to hash them, so one
  file at two addresses is one resource. Site chrome (About, RTI, Contact) is counted, not followed.
  **The limits are hard.** A link expected to be a file that turns out to be a page once the page
  budget is spent is charged to the file budget and not read (PAGE_BUDGET); a listing of pages that
  look like files once read 125 pages against the 25.
- **Officiality is ownership, and is not trust.** `source_trust.classify_source` gives
  `PRIMARY_OFFICIAL` only to the authority's estate and to a government host its own page links to (a
  retired domain stays official). **Being linked from an official page makes nothing official**: a
  file, page or account on anyone else's host keeps its owner — `TRUSTED_SECONDARY` through a reviewed
  `SourceTrustProfile` for its named roles, `DISCOVERY_ONLY` for social posts, `SECONDARY` otherwise —
  and `source_ownership` records `owner` and a `relationship` (OWNED_BY_AUTHORITY, GOVERNMENT_HOST,
  LINKED_FROM_OFFICIAL, INDEPENDENT) on every node, shown to candidates as "Run by …, not by the
  authority; the authority's own page links to it." (A file on another host used to be official by
  its address; a Manabadi PDF on a TGPSC page would have been.) `UNVERIFIED` for refused addresses.
  `source_trust_profiles.json` is the reviewed-source registry: GovOS invents no trusted list, and
  popularity is never trust. It holds exactly the sources the owner has reviewed (manabadi.co.in, for
  TGPSC, since 2026-10-02 — see "Trusted-secondary ingestion"), each a complete review record. A profile cannot make anything official. Live runs found two leaks this closes: an
  item of an official repository was once read as "a file" and a coaching page became official with
  every link on it.
- **Roles** (`resource_roles.classify_link`) are read from the link's words, then `classify_kind`,
  then the repository it sits in. Lone words misled live runs and are not cues: "SERVICES" (a
  recruitment — it hid TGPSC's own Group-I notification), "Backward Classes" (a caste category,
  read as lectures), "Notes", "Courses".
- **Per exam, the existing gate decides.** `admit_for_exam` judges every official item with
  `discover.gate()` on its own listing text (never the repository's, which is every exam's) and
  `pyq.identity_from_text` for its cycle: THIS_EXAM / THIS_EXAM_CYCLE_UNSTATED / THIS_EXAM_OTHER_CYCLE /
  OTHER_EXAM / NOT_THIS_EXAM / UNIDENTIFIABLE. **An item naming the exam but no cycle is
  THIS_EXAM_CYCLE_UNSTATED**, not THIS_EXAM: it still goes to the pipeline (whose gates read the cycle from the
  document), but it is not `identified`, its role's search state is FOUND_AMBIGUOUS ("name this exam but not
  its cycle"), and it proves no section banner. It used to be THIS_EXAM, so an undated listing proved the
  current cycle's section. `discover(..., authority_run=)` admits THIS_EXAM documents through
  that gate *before* any search, so a kind the walk supplied is never searched for again; `build()`
  takes an opt-in `authority_discovery` callable (the `BUILD_EXAM` job's `authorityDiscovery: true`),
  off by default, so every existing build is unchanged. Everything admitted still goes through
  identity, extraction, evidence, completeness and the publication gate.
- **A service is offered to an exam only when it is that exam's, never for its role alone**
  (`_serves_exam`, used by `project_for_exam`'s portal list, which feeds Application & Documents and
  Official Links). It is offered when its listing identifies this exam in this cycle (THIS_EXAM), or
  when it is the authority's own service for every recruitment. For that, its listing must name no exam
  and no cycle, its own words or address must make it the service (not a role read from the row it sits
  in), and the site must link to it as a service, not only as a listing entry. Live TGPSC showed why:
  a "Web note" in the row "Notification No: 04/2026 … Online application" of the Departmental
  Examinations table took APPLICATION_PORTAL from its row and was offered to Group-I 02/2024 as its
  application portal. The genuine OTR links are NOT_THIS_EXAM by the gate too (their words identify a
  service, not a recruitment), so the relation alone could not separate them. Anything left out stays
  in the run for the audit, with its role unchanged. Tests: `test_exam_scoped_portals.py`.
- **Six search states, never merged** (`role_search_state`): FOUND_VERIFIED, FOUND_AMBIGUOUS,
  FOUND_UNREADABLE, NOT_FOUND_AFTER_DISCOVERY, SEARCH_INCOMPLETE and NOT_SEARCHED. **"Not found" means
  every relevant listing and item discovered was read** (`unsearched()` is empty) and each names
  something else. Anything relevant left unread — for the file, page or item budget, the depth limit,
  a script-built page, a failed fetch or a refused address — makes it SEARCH_INCOMPLETE (some listings
  read) or NOT_SEARCHED (none), never "not found". Every skip is recorded on its node (`skipped`, a
  `SkipReason`) and counted as `skipped_due_to_<reason>` in the coverage and in the state's `notRead`;
  candidates read "N listings and M items that could hold it were not read". An unread *item* whose own
  words name another exam or cycle is ruled out; an unread *listing* never is. "Not found" is also
  refused when any item on those listings names the exam under another role, or is listed without a link.
  **A page can be the resource.** A page of the role whose own listing names this exam is this exam's,
  found (FOUND_VERIFIED, saying when GovOS did not reach the file behind it) — the paper's own page that
  links to the PDF used to be left out as a "page", and the state read NOT_FOUND_AFTER_DISCOVERY while the
  panel listed that page as this exam's. A page the walk went no further than — off the authority's site
  (recorded, links not followed), or read with nothing on it kept ("Click here" to a file) — is
  `links_not_followed`: never a listing read in full, an unread item instead (LINKS_NOT_FOLLOWED), ruled
  out only by its own words. Tests: `test_page_resource_states.py`.
- **Leads.** A social post or news item (`add_social_signal`) becomes a lead — "look for an
  official admit-card notice" — that is `UNCONFIRMED` until an official source of that role is found;
  never `HALL_TICKET_RELEASED = TRUE`. A post on an account the authority links to is still a lead
  (DISCOVERY_ONLY, LINKED_FROM_OFFICIAL), not an official statement.
- **Claims** (`claims.py`): every source's statement of a field is a `SourceClaim` whose quotation
  must be in text GovOS fetched. The official value governs; a trusted source agreeing corroborates;
  anyone disagreeing is recorded as a conflict, never a correction; a secondary value with no
  official statement stays the source's claim (`NEEDS_REVIEW`, no value). Two official statements
  that disagree publish nothing. Nothing is averaged, chosen by recency or arbitrated by Claude.
  `SourceEvidence.source_class` (empty = the pipeline's own official reading) makes
  `Fact.is_publishable` require **official** verbatim evidence.
- **Claude, narrowly.** Only when a walk asks (`useClaude`), only for official links the rules left
  UNKNOWN, one batched `CLASSIFY_SOURCE` call that may name a role from the vocabulary and nothing
  else — never a source class, never a new link. Disabled, signed out, slow or schema-rejected:
  the role stays UNKNOWN. **A role Claude assigned is a reading, never evidence**: the node carries
  `role_reason = CLAUDE_ROLE_REASON` (`role_by_claude()`), `role_search_state` counts it only as
  FOUND_AMBIGUOUS ("only Claude read them as this kind of document"), the projection marks the item
  `roleFrom: 'CLAUDE'`, and `provesSection` (ui.tsx) refuses it. Tests: `EvidenceBoundaryTests` in
  `test_authority_discovery.py` (cases A, C, D, E and a foreign government host).
- **Runtime.** `DISCOVER_AUTHORITY` job (admin; starts only from an exam GovOS already holds, at its
  official address — a request can not supply an address), `POST /api/sources/discover`,
  `GET /api/sources/exam/<id>` (the latest run for the exam's estate, projected per exam on read, so
  a classification fix applies without walking again), `GET /api/sources/runs` and
  `…/runs/<id>/coverage` (admin). The Trust Panel's Live Source Research tab has an "Authority source
  discovery" card. Candidates see the projection in the section each role belongs to (the placement
  model below), labelled by source, with the walk's coverage in words.

TGPSC (live, 2026-10-02): 14 pages, 42 files, ~590 nodes; repositories Notifications (146),
Notifications for All Recruitments (162), Scheme & Syllabus (8), Old Question Papers (22 + 1 listed
without a link), Results/Keys/OMR (3) and others; Group-I: notification 02/2024 THIS_EXAM, 04/2022
THIS_EXAM_OTHER_CYCLE, syllabus found, OTR and application portals found, question papers
**SEARCH_INCOMPLETE**: the two listings read hold only other recruitments' papers, but two
script-built listings and 24 items that could hold one were not read. (It used to say
NOT_FOUND_AFTER_DISCOVERY, which the walk had not earned.) Tests: `test_authority_discovery.py`
(the spec's 26 cases over `authority_fixture_site.py`, an invented commission),
`test_authority_integration.py`, `test_app_sources.py`, and `test_candidate_trust_fixes.py` (a
listing skipped for the file budget is never "not found", ownership over linking, row context,
the placement table, the secondary status).

### Trusted-secondary ingestion: a reviewed source's claims, never the authority's facts

`secondary_ingestion.py` reads one **reviewed** secondary source for one exam and compares what it
says with the official record. It is built on the frozen discovery layer and changes none of it
(link reading, role and source classification, the exam gate, paper identity and `claims.reconcile`
are reused as they are). It is manual — a CLI, no job, no schedule, no endpoint — and read-only: it
writes only its JSON report. **The report says so itself**: its `status` is `TRUSTED_SECONDARY` /
`COMMAND_LINE_ONLY` / `NOT_PUBLISHED`, every claim and resolution row carries the last two, and the
CLI prints the line before its counts. Nothing in `app.py` or `src/` reads it (a test checks).

- **Registry.** The source's profile in `source_trust_profiles.json` (REVIEWED, TRUSTED_SECONDARY,
  authorities covered, roles trusted for, who reviewed it, when, on what basis) carries an
  `ingestion` block: the source's own listings to read per authority, all on its own domain. A
  review wrong anywhere (not REVIEWED, not TRUSTED_SECONDARY, a listing off-domain, an unknown role)
  is refused whole. The frozen classifier ignores the block.
- **Reading.** Only the configured listings and, within a page budget (8), the pages of this exam's
  current cycle. A portal's "Group 1"/"Gp-2" is written as a designation ("Group-I") before the
  existing gate judges it — never "Gr-1", which is a grade. Items of another cycle are recorded, not
  read; another exam's are counted, not recorded. A link to the authority's own site is a **pointer**
  (a lead for authority discovery), never official. A paged listing ("1 - 25 of 77" behind ASP.NET
  page buttons) and a redirect off the source are reported as unexplored, never as absence.
- **Classes.** Every resource and claim is TRUSTED_SECONDARY (a reviewed role) or SECONDARY (any
  other role) — never PRIMARY_OFFICIAL, even if the classifier were to say so (it is downgraded).
- **Claims** come from `Label | Value` table rows (a generic vocabulary: vacancies, notification,
  application start/last date, edit window, preliminary/main exam, result date; an "Exam Date" row is
  placed by its table's "Exam Name" row), from sentences stating a vacancy count that name the exam,
  and from listing lines ("an answer key is listed"). Each keeps its exact words, re-checked against
  the page text; a claim is compared only where it or its page names this exam's cycle.
- **Cross-check** (`claims.reconcile`): official statements come from the exam record's
  OFFICIALLY_VERIFIED provenance (dates, `vacanciesTotal` + `factEvidence`, result declarations) and,
  with `--walk`, from a read-only walk of the authority's listings. A source repeating a superseded
  official date is told so. Two official statements that disagree publish nothing.
- **The rule, tested on every publication rule in the contract** (`Fact`, `AnswerEntry`,
  `OfficialQuestion`, `AnswerKey`, `AdmitCardNotice`, `ResultDeclaration`, and `unsourced_facts`):
  secondary evidence — trusted or not, any number of sources — never makes a value publishable;
  beside official evidence it is corroboration.

TGPSC Group-I 02/2024 against Manabadi (live, 2026-10-02): 3 listings (764 links, 12 naming
Group-I), 12 resources, all TRUSTED_SECONDARY (3 for 2024, 1 whose cycle its listing does not state,
8 of earlier cycles: 2022, 2017, 2016, 2011), 20 claims. **Corroborated (9):** 563 vacancies,
notification 19/02/2024, applications open 23/02/2024, edit window 23–27/03/2024, Preliminary
May/June 2024, Mains 21–27/10/2024 (start and end), a result listed. **Contested (2):** last date —
Manabadi gives 14/03/2024, the date TGPSC first printed before extending it to 16/03/2024; result
date — Manabadi says 10/03/2025, the record holds the General Ranking List of 30/03/2025 (possibly a
different release the record lacks). **Secondary only (1):** a 2024 answer key — TGPSC's listings
did not identify one; it stays a lead. The paper list shows 25 of 77; the rest is unexplored.
Tests: `test_secondary_ingestion.py` over `secondary_fixture_site.py`.

### The syllabus, also as a map
`SyllabusTreeMap` is section 06's **third view** — the switcher reads Post Study Plan ·
Official Gazette Syllabus · Tree Map — not a card stacked under the others. It reads
`exam.syllabus` — the same merged, revision-aware array the list above it renders — and lays it
out left to right: the exam's syllabus, its subjects (grouped by `topic.subject`, in register
order), each subject's topics, and a topic's `subtopics` only where the record has them. It
**holds no syllabus content of its own**: every label is a field of a `SyllabusTopic`, so it
cannot drift from the list and cannot become a second dataset. The count is the check — the
blueprint renders one `#syllabus-topic-<id>` anchor per topic and the map one topic node, and
those two numbers must stay equal (22 for SSC CGL, 18 for UPSC).

**Because it reads the merged array, a verifier's revision reaches it for free**, and this was
checked against a running server rather than assumed: an ADD grows the subject's branch (and
starts a new subject branch if the topic names one the exam did not have), an AMEND renames the
node in place, a RETIRE removes it, and retiring the revisions rolls all of it back to the
register's seed. A changed topic carries a small amber **NEW / REV** chip with the notice in its
tooltip, and its subject carries one too, so a change is visible without opening the branch —
the same fact the list states with its REVISED / ADDED badge. Opening section 06 calls
`onSyllabusOpened`, which makes `main.tsx` re-read `/api/syllabus/revisions`, so a change applied
in the Trust Panel appears on the next visit to the section instead of only after leaving the
exam page. Switching exam clears `expanded` and `selectedId`: node ids are built from subject
names and topic ids, and two exams sharing a subject name would otherwise inherit each other's
open branches.

**A node has two hit targets, and it must.** The label opens the topic's entry in the Official
Syllabus view — which switches section 06 and therefore *unmounts the map* — while the chevron
only unfolds the branch. They shared one handler at first, so every attempt to expand a topic
navigated away in the same click and nothing ever appeared to open. Opening a topic also leaves
full screen, or the list scrolls behind the overlay. Subjects open by default, subtopics on a
chevron, so a long syllabus stays readable.

**The view is the candidate's once they touch it.** The opening fit runs for a *new canvas*
only — first measurement, a change of exam, entering or leaving full screen, crossing the narrow
breakpoint — and `adjustedRef` stops even those once they have zoomed or panned by hand. It used
to depend on the tree's height, so every chevron re-fitted and threw their view away. Only **Fit**
and the full-screen toggle deliberately take it back.

**Gestures.** One pointer drags, two pinch (`pointersRef` holds every pointer down; the second
turns the drag into a pinch measured from the span it started at), and ctrl/meta+wheel zooms —
that is what a trackpad pinch and a mouse ctrl+wheel both send. A plain wheel is deliberately
left alone so the page still scrolls. **The pinch is one for one with the finger span** — the
span doubles, the tree doubles — and the wheel is a fixed 1.08 notch. A damping exponent and a
dead zone were tried over several rounds (0.55, 0.8, 0.9); the user asked for the original
straight mapping back each time, so leave it linear unless they ask again. Because every frame
is measured from the span the gesture *started* at, a slow pinch and a fast one land on the same
zoom — nothing accumulates. **On Windows and macOS a trackpad pinch arrives as a ctrl+wheel
event, not as two pointers**, so on a laptop it is the wheel step that governs how the gesture
feels and the pointer path only runs on a real touchscreen; tune the one actually in use.
Every zoom goes through `zoomAbout(z, sx, sy)`, which
keeps the content under the fingers (or under the box centre, for the buttons) fixed; the
buttons used to scale about the origin and the tree jumped. `touchAction` is `none` only in full
screen, where the map owns the window; inline it is `pan-y`, so a vertical swipe scrolls past
the map instead of being trapped by it.

**Making 22 topics actually viewable is the whole design problem**, and three things solve it.
Pan by dragging, ± to zoom and **Fit** to put the whole tree in the box. **Full screen** renders
the same card through a portal over the page (Esc or a click outside closes it, body scroll is
locked while it is open) — on a 1366×900 window Fit lands at 80% there against 71% inline, which
is the difference between readable and squinting. And the row pitch is deliberately tight
(30 px + 6), because that is what keeps a 22-topic tree near 800 px tall and therefore fittable
at a legible zoom. Two things are measured, not assumed: a `ResizeObserver` on the viewport
(it changes size on expand/collapse and rotation, not only on a window resize), and from it the
choice of column geometry — under 560 px the **columns narrow rather than the tree scaling
down**, and the opening view stays at 100% with the root on screen instead of fitting, because
fitting a phone would land on the 0.5 floor and a map you cannot read is not a map.

### Conversation context — one model, three chats
Every chat answers from the same context, assembled per message by `buildChatContext(exam,
channel)` in `services.ts`: the active exam, the target post (`storageService.getTargetPost()`
resolved against `exam.posts`), the saved `UserProfile`, the journey stage, and the recent
turns for that chat. Priority is the platform's: the message, then the thread, then the
selected exam/post, then the candidate's own data, then the register.

- **Meaning is read before words are scored.** Four layers sit in front of the keyword
  tables, and the scratchpad `ctx_test.tsx` (48 self-scoring cases: paraphrases with no
  listed keyword, trap words in another sense, negation, refinement follow-ups, a pronoun
  exam switch, UPSC-vocabulary questions, and concept phrasings for the test creator and
  navigator) is the check that they still hold — it went 30/48 before this layer, 48/48 after:
  1. `ASSISTANT_PARAPHRASES` appends what a phrasing means ("till when can i fill the form"
     → *last date to apply*, "wrong tick" → *negative marking*, "hall pass" → *admit card*,
     "how many times can i sit" → *attempts*) so a phrasing the tables never listed lands.
     `COMMON_WORDS` keeps the typo corrector off ordinary English ("till" is not "tell").
  2. `questionFocus()` takes the clause after the last question word; "my resources are
     limited, what is the fee" is a fee question, whatever noun came first.
  3. A short refinement ("and for OBC?", "and tier 2?", "and the inspector?", "for OBC?")
     re-enters the previous intent through `FACT_CANONICAL` and is kept only if it lands on
     the same subject the thread was on — so it refines rather than jumps.
  4. An exam switch sticks: `threadExam()` reads the last assistant turn's `examId`, and
     `AssistantReply.switchedExamId` is what the turn is stored under, so "and for upsc?"
     moves the thread and "and the age limit there?" answers for UPSC. `examNamedIn()` names
     an exam only by its code tokens and distinctive title words (`GENERIC_EXAM_WORDS`):
     "how many services" is a vacancy question, not APPSC Group-I Services.
  The fact branches read the question too: cut-offs by category and year (and the qualifying
  rule when a qualifying paper like CSAT is asked about), dates by the stage named (tier 1 /
  prelims / mains / interview / admit card / result / last date), negative marking on its
  own, and three intents that were missing — `attempts` and `fee` from the exam's
  `eligibilityHighlights`, `physical` from posts with `physicalRequired`, `tentative` from
  the dates' `isTentative`. The test creator has `PRACTICE_CONCEPTS` ("money problems",
  "odd one out", "the whole thing" → a full mock, "the law of the land" → polity) and the
  navigator `NAVIGATOR_CONCEPTS` ("the government's own paper", "bills explained simply").
- **Exam-agnostic answers must not carry one exam's wording.** Eight chat answers ran for whichever
exam was selected but named SSC: the vacancy answer credited "SSC" and listed *SSC CGL's* posts
(Assistant Section Officer to Junior Statistical Officer) under APPSC, the fee and application
answers named "SSC's own portal", the resources answer said "verified entries for SSC CGL", the
admit-card answer named SSC's regional websites, three citations labelled any exam's provenance
"SSC CGL 2026 Official Notice", and the practice answer described SSC's shift papers and Tier-1
marking. They now read `exam.authorityName`, `exam.posts` and `exam.title`. **When you write an
answer inside a `factId` branch, every noun must come from `exam`** — the branch runs for all five.

**Every chat is scoped to the exam in hand, visibly.** `AIAssistant` shows a "current exam
  context" strip naming the exam and saying that naming another exam switches it;
  `ResourceAIAssistant` names the library it is searching. `namedResourceAnswer`, `dateOfType`
  and the live official-domain search all take the exam from context instead of reading
  `SSC_CGL_EXAM`. One guard matters: the navigator weights a term by how few entries carry
  it, which means nothing in a library of one or two — every word is then "rare" and the
  single entry answers everything — so `namedResourceAnswer` refuses to claim the candidate
  named a document when the exam's library holds fewer than 5 entries.
- `conversationService` keeps up to 12 turns per channel (`ASSISTANT` | `PRACTICE` |
  `RESOURCES`) in `govos_chat_history`. A turn records what the assistant took it to be
  about (`subject`), and for the practice chat what it built (`topics`, `count`,
  `difficulty`) — that is what makes "make it harder" and "20 more" work.
- `deriveCandidateStage(exam)` reads the exam's own dates — never a guess — to give
  BEFORE_NOTIFICATION / APPLICATION_OPEN / APPLICATION_CLOSED / PRE_EXAM / POST_EXAM, and
  `daysToApplicationClose` supplies the countdown. This is what "what should I do next?"
  answers from.
- **Inheriting a subject is deliberate, not automatic.** `needsInheritedSubject()` is true
  only when a message names nothing of its own ("when is it?", "what about that?");
  `resolveWithHistory()` then prepends the thread's subject. A message that does name
  something ("am I eligible?") never inherits, or it would answer the previous question
  again. The reply says "Taking that as a follow-up about …" so a wrong inheritance is
  visible. The navigator applies the same test on its own reading: a query naming a format
  but no subject ("any video on that?", "pdf instead") inherits.
- **Switching exam is detected and announced.** `examNamedIn()` spots another exam from
  `ALL_EXAMS` in the message; the answer is given for that exam with a one-line note. Ask GovOS
  AI clears its thread (stored and on screen) when `exam.id` changes and greets with the exam in
  hand (it used to greet with SSC CGL whatever was open). The practice and resources chats keep
  one thread per exam: `buildChatContext` hands them only turns whose `examId` is this exam's.
- **Exam-scoped state stays with its exam.** `ExamDetailView` is keyed by the exam id in
  `main.tsx`, and each section also resets or reloads its own exam-scoped state on a switch, during
  render (no frame shows the previous exam's): the open section and panels, the Application tab,
  the planner's goals and track, the Exam-Day ticks (`examChecklistKey` — the ticks are held with
  the key they were read from; they used to be written under the next exam's key), and the Ask AI
  thread. A scorecard read is applied only if it is the latest and was started on the exam on screen
  (`isCurrentScorecardRequest`); a switch invalidates it. Global by design: the profile, tracked
  exams, the current exam, bookmarks (exam bookmarks and resource ids in separate lists, each library
  counting its own resources).
  The app has no URL/history model, so browser Back/Forward does not move between exams.
  Check: `exam_isolation_check.ts`; the A → B → A transitions on one mounted component were run in the
  dev server's browser (`exam_data/isolation_harness.tsx`, gitignored).
- **An action opens the exam its answer was about.** `AssistantAction.examId` is stamped at
  generation (`actionForExam`, at the end of `answerCandidateQuery` and in `claudeAnswerAction`)
  on every action into a view that shows one exam (`EXAM_BOUND_TABS`), and `main.tsx`'s
  `navigate(tab, section, examId)` resolves it with `assistantDestination` — that exam, never
  the one open at click time; an exam not in the register opens nothing. Actions to Compare or
  the Trust Panel carry no exam and leave the current one alone. It used to be `{tab, section}`
  only, so an SSC answer given while UPSC was open opened UPSC's section.
  Check: `assistant_action_exam_check.ts`.
- **Context changes the answer, not just the wording.** Eligibility runs the candidate's
  saved profile through `evaluateCandidateEligibility` and names their target post's age
  band; with no profile it asks for date of birth, degree and category rather than answering
  in general. Pay lists the target post first when no post is named. "What should I study?"
  names the target post and its special qualification, or asks the candidate to choose one.
- **An answer about one entry hands over the entry.** `AssistantReply.resourceLink` carries
  the title, URL and a label matched to the kind ("Launch the tool", "Open the PDF", "Watch
  the video"), and the chat renders it as a direct button. `namedResourceAnswer()` sets it,
  and any section answer whose action points at Resources picks it up too — describing which
  tab to open, when the thing itself is one click away, is not an answer.
- **Four kinds of claim, four badges.** `AssistantReply.sourceKind` is OFFICIAL (from the
  register, cited), PLATFORM (how GovOS works), GUIDANCE (derived advice — "not an official
  rule"), CLARIFY (a question back) or UNVERIFIED (not in the register; live search offered).
  The chat renders each differently. Nothing from a live search is ever badged as official.
- The scratchpad `conv_test.tsx` drives multi-turn threads across all three chats with a
  stubbed `localStorage`; it is the fastest way to see whether context still holds.

### The syllabus is watched, and revised only by a verifier
The register's syllabus is the seed and carries the date it was verified. It changes at
runtime through the same two-step rule as resource additions, never from a scrape:

1. **Watch.** `GET /api/syllabus/watch?exam_id=&since=` reads the cached SSC notice board
   for the notices that can change a syllabus (the exam's own notice, and any corrigendum,
   addendum or revision to it) dated after the syllabus's `verifiedDate`. The Syllabus
   section shows them in an amber banner with the notice link and says plainly that the
   syllabus below is the last verified version; with nothing newer it says so in green, with
   the fetch time. Exams without a wired board get an honest "no live board yet". A notice
   is a reason to check, not a change.
2. **Revise.** The Trust Panel's Corrigendum tab shows the same list with "Use as basis"
   and a form to ADD, AMEND or RETIRE a topic citing the notice (`POST
   /api/syllabus/revisions`, table `syllabus_revisions`, `…/<id>/retire` to undo). The server
   refuses a revision with neither a notice URL nor a note. `applySyllabusRevisions(exam,
   revisions)` in `services.ts` merges active revisions over the seed; `main.tsx` fetches
   them per exam (and again on entering the exam page) and hands the merged `liveExam` to
   the exam page, practice engine, planner, library and assistant, so the syllabus count in
   a chat answer and the weights in the practice analysis agree with the Syllabus section.
   A revised topic carries a REVISED / ADDED badge linking the notice and provenance naming
   the verifier. **Every revision is `UNDER_VERIFICATION`, with or without a notice URL** — a URL is a
   pointer, and nothing deterministic has checked the notice's words against the change; the verifier's
   note is never printed as the notice's excerpt, and a note-only revision cites no document ("Verifier note
   (no notice cited)", no URL, no date) instead of borrowing the seed's citation or the homepage. The notice
   date is the publication date; nothing else is. `applySyllabusRevisions` returns the same object when there is
   nothing to apply, so nothing re-renders for no reason.
   Revisions are read with `syllabusLiveService.revisionsOrNull` only: the Trust Panel says "could not be read",
   not "none applied", when the server does not answer (`revisions()`, which turned a failure into `[]`, is gone),
   and drops a reply for an exam it has since left. An undo the server does not confirm says the revision is
   still applied; the same goes for the research tab's library additions, reviews and fact statuses.

### `src/services.ts`
- `storageService` — the **only** place that talks to the API. localStorage is written
  first and is the effective source of truth; every SQLite call is fire-and-forget inside
  `try/catch`, so the app works fully offline. Keys: `govos_target_post_id`,
  `govos_completed_modules`, `govos_mock_attempts` (capped at 50), `govos_candidate_profile`,
  `govos_bookmarked_resources`, `govos_bookmarked_exams`, `govos_tracked_exams`, `govos_notification_preferences`,
  `govos_candidate_notifications`, `govos_completed_syllabus_topics`, `govos_roadmap_goals`,
  `govos_pending_reports`. `toggleResourceBookmark()` / `loadBookmarksFromSQLite()` back the
  library's Saved shelf; `verifyResourceLinks(urls)` asks the server to HTTP-check links
  (browsers can't, because of CORS). Also owns
  `generatePersonalizedNotificationsForTrackedExams()`, which walks each tracked exam's
  dates, emits notifications with stable ids (`notif-<examId>-deadline-3d`), honours
  `eventSubscriptions` + `reminderSchedule`, and preserves `isRead`/`createdAt` across
  regeneration by id.
- `evaluateEligibility` / `evaluatePostEligibility` — per-post age vs `maxAge + relaxation`,
  physical/colour-blindness restrictions, and **the educational qualification the record declares**
  (`evaluateQualification`): the post's own `ruleGroup`, else the exam's `globalRuleGroup`. There is no
  default degree. It used to require a Bachelor's of every post (a Class 12 post rejected a Class 12
  candidate) and to carry SSC's JSO / Statistical Investigator rules as `post.id === …` branches; those
  rules are now SSC record data (Para 8.1–8.5). `DEGREE_REQUIRED` is read as a level (a Class 12 post
  accepts a graduate), `BRANCH_SPECIALIZATION` as degree subjects, `PERCENTAGE_MIN` by `subject`/`level`,
  `APPEARING_ALLOWED` lets a final-year candidate in only where the notice says so (SSC Para 8.5; UPSC's
  record quotes no such clause yet, so a final-year UPSC candidate is NOT DETERMINED), and
  `STATED_CONDITION` is a condition no profile answers (SSC's state-cadre language rule). No rule, an
  unanswerable rule or an unreadable qualification is `qualStatus: 'UNKNOWN'` → `postVerdictState` NOT
  DETERMINED, never a fail and never a pass. The calculator asks the Mathematics / Statistics questions
  only where a rule reads them (`qualificationQuestionsFor`). Aggregates to `ELIGIBLE | CONDITIONAL |
  INELIGIBLE | NOT_EVALUABLE`.
- **A cut-off is the candidate's category's or none.** `matchCutoffRow(rows, category)`: the exact label,
  else the one category code both sides name in `CATEGORY_WORDINGS` ("UR", "General (UR)" and the
  profile's "GENERAL" are one), a category's own row before a combined one ("SC/ST"); otherwise
  NO_ROW_FOR_CATEGORY / AMBIGUOUS / NO_CATEGORY / NO_CUTOFFS, and Results says "Cut-off not available for
  your selected category". Results used to fall back to the year's first row (SSC's SC row for a "General"
  candidate) and to start every candidate on that row's category; it now starts on the saved entry's or
  the profile's category, else none, and offers only categories with a stage cut-off
  (`verdictCutoffRows`). Check: `eligibility_cutoffs_check.ts`.
- `calculateAge`, `calculateDetailedAge`, `getCategoryAgeRelaxation`
  (OBC +3, SC/ST +5, PwBD +10).
- `researchService` — `getStatus`, `startSearch(query, mode, examId?)` (queues a discovery job),
  `getRun`, `extract(findingId)` (deterministic page-text fetch), `extractFactsWithClaude`, `history`,
  `getFinding`, `setFindingStatus`, `extractFacts`/`listFacts`/`setFactStatus`. Returns a
  `ResearchOutcome<T>` discriminated union so the UI can render the Claude setup notice on a 503
  `CLAUDE_UNAVAILABLE` instead of a generic error.
- `claudeService` — `health`/`healthCached`, `getJob`, `waitForJob` (gives up after a timeout so a slow
  Claude never blocks a candidate), `cancel`, `retry`, `listJobs`, `ask`, `practice`. Every call swallows
  network errors into `ok: false`, so a feature can always fall back to its deterministic form.
  `adminToken` / `adminHeaders()` carry the optional admin token (sessionStorage, this tab only) on every
  Trust Panel mutation.
- `conversationService` / `buildChatContext` / `deriveCandidateStage` / `daysToApplicationClose`
  — the shared conversation context described above.
- `syllabusLiveService` — `watch`, `revisions`, `addRevision`, `retireRevision`; plus the pure
  `applySyllabusRevisions(exam, revisions)`.
- `resourceLiveService` — `healthSync`, `recheck`, `sscNotices`, `channelUploads`, `additions`,
  `addResource`, `retireResource`, `status`. Every call swallows network errors and returns
  null/empty, so the library degrades to its static seed when the server is down.

### `src/ui.tsx`
All 20 components, ordered leaves-first so composites can reference them:

`Header` · `ExamFinder` · `EligibilityCalculator` · `ExamCompare` · `ExamCalendar` ·
`AIAssistant` · `AdminVerificationPanel` · `NotificationCenterModal` ·
`NotificationPreferencesModal` · `ResourceReaderModal` · `ResourceAIAssistant` ·
`PreparationPlanner` · `PostStudyPathEngine` · `PracticeEngine` ·
`PracticeApplicationSimulator` · `ApplicationGuide` · `AdmitCardSection` ·
`UpscPracticeEngine` · `ExamPracticeEngine` · `SyllabusTreeMap` ·
`ExamDayChecklistSection` · `ResultNextStepsSection` · `ResourceLibrary` · `ExamDetailView`

**Every pop-up window holds the keyboard.** `useDialogFocus(ref, open)` moves focus into the dialog on open,
keeps Tab and Shift+Tab inside it (only the top one, via the `openDialogs` stack) and returns focus on close. It is
on the notification drawer and preferences, the resource reader, the finder's activity log, the full-screen tree
map, and `main.tsx`'s evidence and report windows; each is `role="dialog"`, `aria-modal`, `tabIndex={-1}`. Focus
used to stay on the page behind, so a keyboard user tabbed through hidden content and lost their place on close.

**The assistant answers, it does not deflect.** `AIAssistant` used to have three hardcoded
branches, so "where should I check my eligibility in this platform" hit the fallback.
`answerCandidateQuery(query)` now returns `{text, verified, citation?, action?}`:

- `asksLocation()` detects "where / which tab / how do I / take me", and `PLATFORM_MAP`
  answers it — 20 entries covering eligibility, resources, practice, the application
  simulator, past attempts, saved items, target post, calendar, syllabus, application,
  admit card, cutoffs, roadmap, compare, trust/report, results, exam day, corrigenda, FAQs
  and posts. Each carries an `AssistantAction` that `main.tsx` turns into a working button,
  including a guide section number where relevant.
- **Intents are scored, never first-match.** `bestMatch()` picks the highest-scoring entry
  in `PLATFORM_MAP` and in `FACT_INTENTS`; `scoreKey()` gives a multi-word key roughly four
  times a single word's weight, and its words need not be adjacent. This is what makes
  "where is application mock practice" reach the Application Practice Simulator instead of
  Practice & Mocks: taking the first entry containing any keyword meant a generic
  "practice" beat a specific "application practice". Navigation wins when the question asks
  where something is, or when a multi-word phrase scores 6+ and beats the factual match;
  otherwise the winning `FACT_INTENTS` id selects the branch, so where a branch sits in the
  file no longer decides what it answers. **Add keys as phrases, not lone words** — a lone
  word competes badly and drags unrelated questions in.
- Factual intents read `SSC_CGL_EXAM` at answer time — age bands computed across all posts,
  the non-superseded dates, the real stage/section tables, pay by post, syllabus counts,
  resource counts by format — and cite the provenance of the record they came from. Nothing
  is retyped into the answer text, so the answers cannot drift from the register.
- The fallback still exists and still offers the live official-domain search, but it now
  lists what the assistant *can* answer instead of dead-ending. Application fee deliberately
  answers `verified: false`: the register has no fee field.
- Starter-question chips under the input make the scope visible. `renderAssistantText`
  turns `**bold**` into real bold runs; message bubbles are `pre-wrap`.
- Greetings and thanks get a human reply, not "not in the register". A post named in a pay
  question ("tax assistant") is listed first.
- **Spelling is repaired before anything is matched.** `correctAssistantQuery()` maps each
  word of four letters or more onto `assistantVocab()` (every key word, plus whole-word
  expansions of the stems, plus resource titles) when it is within a typo's distance and
  starts with the same letter; the reply opens with "(I read "whree" as "where".)".
  Without this, "whree is thr typing test tool" never registered as a "where" question and
  `asksLocation()` never fired. `bestMatch(…, loose=true)` is still the second chance for
  words the corrector left alone.
- **Each word of a question scores once.** `scoreKeys` credits keys highest-first and skips
  any that covers no new word — listing both "channel" and "channels" used to score one word
  twice and push a weak, generic match past the confidence gate.
- **A weak match is not an answer.** When the best score is under 3 and the question has two
  or more content words, the assistant looks for a resource the candidate named instead of
  replying with a generic section blurb: one stray word ("test") must not produce a
  confident Practice & Mocks answer for a question about the typing tool.
- **Naming an item beats naming a section.** `namedResourceAnswer()` runs the navigator's
  ranking over the library; a score of 10+ answers with the item itself ("The Constitution
  of India — Official Full Text (PDF)") even for a "where" question, 6+ is used on the weak
  path and once more before refusing.

**All three chats are testable headlessly.** `answerCandidateQuery`, `planPracticeRequest`
(the test creator's whole decision: BUILT / OFF_SYLLABUS / NO_MATCH, pulled out of the
component so it can be exercised) and `rankResourcesForQuery` are pure exports. The
scratchpad `all_bots_test.tsx` runs ~130 phrasings across them — typos, Hinglish, filler
words, off-topic — and prints destination/kind/top results; copy it into `src/`, bundle with
esbuild (`--jsx=automatic`), run, delete. Every behavioural fix in this area came from
reading that output, and it is the fastest way to see a regression.

**Live Source Research (Claude discovery).** The Admin Trust Panel's "Live Source Research" tab runs a
discovery **job**: Claude proposes candidate sources (scope: official domains only / any host), and
the server checks every one itself — syntax, public address on every redirect hop, reachability,
page identity — and classifies it by domain: `OFFICIAL` (`*.gov.in`, `*.nic.in`, statutory bodies),
`TRUSTED_PUBLIC` (`*.ac.in`, `*.edu`, PRS), or `UNVERIFIED`. A redirect can lower trust, never raise it,
and nothing is official because Claude said so. Results are stored in `research_runs` /
`research_findings` (with the server's checks in `meta_json` and the full manifest, rejected
candidates included, in `manifest_json`) and reviewed by a human (promote / reviewed / reject).
"Fetch page text" is deterministic (the server fetches the finding's own URL); "Read with Claude"
is a second, explicit job whose proposed values are kept only where their quotation is printed in that
page text, and land as `pending` facts labelled "CLAUDE-ASSISTED · QUOTE VERIFIED". A "Claude jobs"
panel shows state, safe errors, cancel and retry. Runs made by the earlier search provider stay,
labelled `LEGACY_SEARCH`. Nothing from research reaches candidates as verified; promoting a finding
records the decision, and adding it to `data.ts` with provenance remains a deliberate edit. The
candidate-facing `AIAssistant` has **no** live web search any more (discovery is admin-only): for a
question the register cannot place, and only when Claude is ready, it asks Claude to answer from that
exam's server-built facts (`POST /api/claude/ask`), shows the answer with each cited fact's own state and
Evidence, and falls back to the register's own reply with a
note when Claude is off, signed out, slow (60 s) or its answer fails the server's checks. A matched
fact, a "where is it" answer and a request for the candidate's details never go to Claude. **Verified is
a property of a fact's evidence, never of Claude's `basis`.** Each fact on the sheet carries a `claim` and a
state from `context.fact_verification` — VERIFIED only for an OFFICIALLY_VERIFIED, unsuperseded provenance
with a URL and a page or quote *whose quoted words contain the claim*; otherwise UNSUPPORTED,
UNDER_VERIFICATION, SUPERSEDED or UNVERIFIED (no source at all: the exam's name, cycle, "About"). The
answer's `verification` is VERIFIED only when every cited fact is, PARTLY_VERIFIED when some are; only
VERIFIED earns "FROM GOVOS VERIFIED DATA". The page re-derives each state itself (`factVerification`,
`citationVerification`) and never shows a fact verified on the server's word alone. The rule is one table,
`tools/claude_cli/fact_verification_cases.json`, run by `test_ask_verification.py` and
`ask_verification_check.ts`; on SSC CGL's sheet 11 of 94 facts are VERIFIED — the composites (a post with
its age band and pay) are UNSUPPORTED because their quotes print only part of them. Shared
helpers: `researchTrustMeta`, `ClaudeSetupNotice`, `ClaudeJobsPanel`, `AdminTokenField`,
`ClaudePracticePanel` (optional Claude-written practice on one verified syllabus topic, rendered beside
every exam's own practice engine by `ExamPracticeRouter`, labelled GovOS-authored, never scored; every
answer key is confirmed by a second, independent `SOLVE_PRACTICE` call that never sees the key, a
question is dropped where the two disagree, and nothing is served if that check cannot run).

`ResourceLibrary` is both **its own top-level tab** (the candidate-facing entry point — the
user could not find it when it was only a guide sub-section) and guide section 08. Pass
`showSectionNumber={false}` for the tab, which drops the "08 —" prefix and adds the
link-don't-store note. Either way `onOpenResource` opens `ResourceReaderModal`, so the tab
needs that modal mounted in `main.tsx` too. Contents: "Start here" essentials shelf, search, type-group and
subject chips derived from the exam's own resources (so UPSC/IBPS never show empty SSC
filters), results grouped by subject, one primary action per card chosen by
`resourceFormat`, bookmark toggle, per-card link-status badge, and a "Verify all links now"
button that shows live HTTP results. The old `ResourceAIAssistant` sits inside it, collapsed.

**The library lists learning material only, by content role, never by file type.**
`resourceRoleOf(r)` (ui.tsx) reads what each card is *for* — the one vocabulary of
`discover.DocKind` — and only `STUDY_MATERIAL`, `LECTURE_VIDEO` and `PRACTICE_TOOL` are listed. A
notice PDF, a reopening notice, a previous-year paper, an answer-key page, a calendar, an
application portal or the e-Gazette is not study material because it is a PDF or a link; each goes
to the section a candidate would look in. **There is one placement model**: `RESOURCE_SECTION`
(ui.tsx, role → section, with `SECTION_OF_PLACEMENT` giving each section's stable number and the
label the page shows) mirrors `resource_roles.SECTION_FOR_ROLE`, and both are pinned to
`resource_role_cases.json`'s `sectionForRole`. Question papers and keys → **Practice & PYQs**
(`QuestionPaperSourcesPanel`, rendered by `ExamPracticeRouter` for every engine except on the Mock
Tests door); OTR, application portal and how-to-apply → **Application & Documents**
(`ApplicationSourcesPanel`); notifications, exam pages and portals → **Official Portals & Links**
(`OfficialDocumentsPanel`); corrigenda/addenda → **Corrigenda Log**; admit card, results, syllabus,
cut-offs, exam-day instructions, the calendar, the pattern and exam guides → their own sections
(one `SectionSourcesPanel`, mounted once by `ExamDetailView` for whichever of those is open). Each
entry appears in exactly one place, each row labelled "Official source" or "Third-party source — not
verified". A news video is a lead and is shown nowhere. **The assistant routes the same way**:
`namedResourceAnswer` says "I found it under **Corrigenda Log**" with a button to that section for
anything not in the library — it used to say "the card in Resources shows …" for a notice that the
Resource Library no longer lists. The Constitution's text stays: a law's text is study material for a polity paper.
SSC 38 → 31 listed (7 moved), UPSC 32 → 17 (15 moved), IBPS/APPSC/TGPSC → 0 with an honest empty
state. The Python twin is `resource_roles.classify_resource_item`; both are held to one table,
`tools/exam_builder/resource_role_cases.json` (every real card plus edge cases), by the Python suite
and `npm run check:frontend` — **change one and the table, never one alone**. `{resources}` in
assistant text counts learning entries only.

`ExamCalendar` is **time-aware and self-updating**. `relativeWhen(dateTimeStr, now)` turns a
milestone into "in 16 days" / "today" / "3 days ago". **Every countdown counts calendar days** with
`calendarDaysBetween` (services.ts): `relativeWhen`, `nextMilestoneOf` (My Exams, home), `daysToApplicationClose`
and `studyPlanDefaultDays`. They used to round differently (up, nearest), so one deadline read "7 days" on My Exams
and "6 days" on the timeline. A one-minute interval re-reads the
clock, so a deadline moves from tomorrow to today to done with the page open. My Exam
Timeline shows only what is still ahead, with a NEXT banner and countdown on the nearest
milestone and completed ones behind a "Show N completed" toggle; when everything has passed
it says the cycle is complete rather than showing a wall of old dates. All Exams Calendar
defaults to Upcoming (All and Completed are one click away), and the month chips are derived
from the events actually present — the old hardcoded `['FEB','MAR',…]` list with a "2026"
label could not survive the year turning.

## Adding an exam is adding data, never a branch

GovOS keeps adding exams, so a fix is a data-driven rule or it is not done. Before writing
`if (exam.id === …)` ask what the model is missing, and add that instead. What this looks like today:

- **Assistant answers read the record's fields.** `skillTestInRecord` finds a typing test in a stage's
  section, name or mode with `SKILL_TEST_WORDS` (no authority's acronym in it); IBPS needed no branch,
  only reading the `mode` its record already had.
- **Section banners read evidence, not exams.** `resolveSectionState(exam, sectionNum, discovered)`:
  exam id → section id → evidence roles (`sectionStates[id].evidenceRoles` from the record, else
  `SECTION_EVIDENCE_ROLES` by section id) → an item of that role, official, `THIS_EXAM`, openable, in a
  projection whose `examId` is this exam's. A new section declares its roles in the record.
- **A paper states its own marking.** `MockPaper.marking` is required; there is no default, so no exam's
  paper can be scored by another's rule. `mockPaperProblems(paper)` holds every paper of every exam to the
  same rules (marking with clause, totals = questions × marks, no "harder/easier" claim, a stated level
  equal to most of its own questions).
- **Open vocabularies.** `SyllabusSubject` and `SyllabusTopic.tier` accept any authority's words.
- **Results & Next Steps renders the record.** A skill test exists only where a stage carries
  `ExamStage.skillTest` (`SkillTestSpec`: name, description, qualifying, duration, requirements, the
  stage sections it is made of, and `metrics` with the standard *as printed*, by category). The pure
  `skillTestsOf` / `evaluateSkillTest` / `skillStandardFor` / `skillScoreOf` interpret it; `SkillTestCard`
  shows it and names what the record does not state ("NOT STATED", never a pass). A candidate's figures
  live in `MultiTierResultEntry.skillScores` by metric key, and a scorecard reading's fields are kept only
  where this exam's metrics declare them. `ExamStage.meritMarks` is the merit maximum (SSC Tier-II
  Paper-I: 390 of 450), and next steps name the stage's merit sections (`meritSectionsOf`) and its skill
  test. SSC's CKT (Para 16.1) and DEST (Para 16.2) standards are SSC record data now; the engine used to
  hold them as constants, decide skill stages by a stage-name regex, and showed the CKT/DEST card to any
  exam with "typing" in a section name. The CSE's bespoke engine and the IBPS PO scorecard fields are
  chosen by exact id (`RESULT_SCHEMES`), never by "UPSC"/"IBPS"/"civil services" in a code or title.
  Check: `results_skill_check.ts` (register exams plus future exams A/B/C, scans the engine).
- **The next-step pathways are built from the record too.** Every exam but the UPSC CSE gets five tabs (the
  stage-two plan, after both stages, the stage-two gap, the stage-one comeback, the skill test). Their panels
  were deleted with the CSE engine (b473776) and the tabs opened onto nothing; the panels they lost were SSC
  CGL's prose ("298+ out of 390", CKT/DEST, an invented document list). `resultPathway(exam, id, standing)`
  rebuilds each one from the exam's stages (marks, time, penalty and how it counts as printed, merit
  sections), recorded cut-offs for the candidate's category, the syllabus topics tied to the stage's tier,
  later stages, declared next steps, certificate rules, listed documents, posts' printed physical standards,
  eligibility highlights and next-cycle dates; `ResultPathwayPanel` renders it with Evidence, and a block
  the record cannot fill says what is missing instead of borrowing. Check: `results_pathways_check.ts`.
- **An eligibility test is a kind of exam, not a special case.** `Exam.examNature: 'ELIGIBILITY_TEST'` (a TET)
  fills no post. Any exam with no posts answers age, vacancy, pay, physical, target-post, study-plan and
  eligibility questions through `noPostsReply` — what its record states instead (its eligibility highlights),
  never "0 posts" or "Infinity to -Infinity" — and a `{posts}` navigation answer the same way. The header shows a
  second exam-date tile only where a second stage or its date exists; Quick Info says an eligibility test fills
  no post. Adding TG TET also exposed answers that stated one authority's rules for every exam, now fixed for
  all: the fee answer reads `applicationGuide.fee` and no longer claims "women, SC, ST, PwBD and ex-servicemen
  are exempted"; the admit-card answer lists the record's own instructions instead of "carry an original photo
  ID"; attempts says GovOS holds no limit rather than that "the notice sets none"; "No cut-off is on record" when
  none is; a `documents` intent reads `requiredDocuments`; "who can apply" is an eligibility question; and
  `faqAnswerFor` answers from the exam's own FAQs before the assistant refuses. The finder's field filter offers
  any `careerFields` value a record declares ('Teaching & Education'). Check: `eligibility_test_check.ts` (TG TET
  and a synthetic eligibility test from the future-exam fixture, plus the fee and admit-card rules over every
  register exam).
- **So is an admission test** (`examNature: 'ADMISSION_TEST'`, JEE (Main)): `noPostsReply` names it as one, and
  Quick Info says it fills no post and prints the exam level in words. Adding JEE fixed, for every exam: an
  admit-card question with no admit-card date answers with the record's `admitCardEvents` (a release rule or
  month) instead of every date; a cut-off line carries its `cutoffType`, says "published for this cycle" when its
  year is the record's own exam year (it used to say "this cycle's cut-off does not exist yet" of the current
  cycle) and does not mention vacancies for an exam with none; asked for a pass mark the record lacks, it says so
  before listing cut-offs; "what next" after a declared result names it; a question one of the exam's own FAQs
  carries word for word (`faqAnswerFor(…, whole)`, on the candidate's words via `withoutParaphrases`) is answered
  by that FAQ ahead of a section pointer or a document; FAQ questions join the typo vocabulary ("percentile" is
  not "percentage"). Results & Next Steps offers a one-stage exam no second-stage marks box or tabs and opens on
  its stage-one plan, and "for  is on record" reads "for your category". The no-engine practice page lists the
  authority's own question-paper PDFs (`OfficialPapersPanel`). Checks: `eligibility_test_check.ts` (JEE and a
  synthetic admission test), `results_pathways_check.ts` (one-stage exams).
- **Every exam gets a study plan, built from its record.** Section 07 opens on `GeneratedStudyPlan`: the candidate
  picks 60/90/120/180 days (or the days left to a firm, exact exam date — `studyPlanDefaultDays`) and hours a day;
  `generateStudyPlan` splits the days ~60/25/15 into learning, a second pass and full papers on the clock, and lays
  learning out week by week with every subject moving together. `studyPlanUnits` decides the weights and says how in
  `basis`: a subject's share follows the marks of the pattern stage that names most subjects (`patternMarkNodes`,
  `patternNodesFor`; a qualifying paper and an unnamed subject take the average — a screening stage "not counted for
  merit" is still competitive), a topic's share its `weightagePercentage` where every topic of the subject has one, else
  its sub-topic count; a syllabus under `PLAN_THIN_SYLLABUS` (10) topics is planned from the pattern's sections and
  modules (printed question counts where given). Alternative papers ("Paper X · Subject": JEE, TG TET) are a choice
  (`studyPlanTracks`); subjects can be left out; ticked syllabus topics drop out and the rest is re-planned. Choices in
  `govos_study_plan`. `PreparationPlanner` shows only authored tracks with phases (SSC, UPSC). Check: `study_plan_check.ts`.
- **Placeholder records say they are placeholders.** IBPS PO and APPSC Group-II were written before GovOS read their
  authorities' documents; their one shared provenance each (`ibpsProvenance`, `appscProvenance`) named an invented
  advertisement page and a "Senior Verification Officer #108 / #404" and claimed OFFICIALLY_VERIFIED. They were first
  made to say "No … document read yet (placeholder record)", with no URL, no quote and UNDER_VERIFICATION, and on
  2026-12-04 both were authored from their notifications (see `src/data.ts`); no placeholder record remains. The rule
  stays for the next one: a provenance with no source and no words is counted as unverified, never as "not in its
  quoted source" (`withClaim`), and the home hero's countdown stickers take only dates verified by their own evidence.
- **A cut-off line states each figure once.** A row recorded only at its later stage (IBPS's Main totals: `value` and
  `tier2Cutoff` both 75.16) printed the figure twice in the chat; the stage-two part is now added only when it is a
  different figure. Check: `eligibility_cutoffs_check.ts`, over every register exam.
- **"Is there an interview?"** is its own intent (`interview`), answered from the record's stages — a stage whose tier is
  INTERVIEW or whose name says interview / personality test — with its marks and rule, or "No interview is on record"
  with the stages listed.
- **The home page lists what the register holds.** The exam deck is one card per exam in `exams` (register plus
  published registry), its sketch from the record (`authoritySketchOf`: category, then career fields — teaching and
  engineering got drawings of their own); the hero chips open each held exam. It used to be five hand-written cards
  (one an exam GovOS does not hold, RRB NTPC) found by `id.includes(...)`. `namedResourceAnswer` ignores the words that
  only name the exam (its code, its authority's acronym): "syllabus for ibps po" no longer hands over the IBPS notice.
- **A live notice board is on record, not read off the id.** `OfficialNoticeBoards` takes the exam's board from
  `LIVE_NOTICE_BOARDS` (data.ts, by exam id: SSC CGL's notice board, the CSE's examination pages) through
  `liveNoticeBoardOf`; the board's exam name (`scopeLabel`) fills its heading, chip and empty states. It used to
  test `exam.id.includes('ssc')` / `includes('upsc')`, so the synthetic exam (`exam-zssc-…`) would have been shown
  SSC CGL's board. The sample alert from the preferences dialog names no exam (`examId: ''`) and has no Take Action;
  it named SSC CGL, which Take Action then opened for every candidate.
- **A cut-off column names only what the record states.** The two-stage cut-off table's first column says
  "(of N)" only for a stage with at most one section. It used to guess that a multi-section first stage's
  cut-off was on its first section ("General Studies Paper-I, of 200"), with SSC CGL excluded by id; the CSE's
  rows carry that basis in their own evidence (2025: "Cut off marks on the basis of GS Paper-I only"), not in
  the header.
- **The proof is `future_exam_check.ts`.** It runs an invented exam (`future_exam_fixture.ts`, typed
  against `Exam` by `check:frontend`) through the unchanged assistant, banners, exam page and paper rules,
  checks no other exam's words or evidence reach it, and scans the functions above for exam ids,
  constants and authority names. Add a case there when you add a generic rule.

Still exam-keyed by design, not by accident: `PRACTICE_ENGINES` (an interactive engine is registered by
id; an unregistered exam gets `UnavailablePracticeEngine` plus its own pattern), `PRACTICE_BANK_EXAM_ID`
(the authored bank is SSC's), SSC's bespoke application simulator, `LIVE_NOTICE_BOARDS` (the boards the
server reads), and `RESULT_SCHEMES` (the CSE's
three-stage result engine and the IBPS PO scorecard fields). The scorecard reader in `app.py`
(`/api/results/parse`) still extracts SSC-, UPSC- and IBPS-named fields; the frontend keeps only the
fields the exam's own record declares, so they cannot surface on another exam.

## The exam is the unit of navigation

Everything that belongs to one exam lives inside that exam. Resources, Practice, Mocks, the
Timeline, the Application guide and both chats read the **current exam** and show only its
content; a candidate inside UPSC never meets SSC material.

`ExamDetailView` is that page: the exam's **13 parts** as the section row, then a quieter
"Also in this exam" row for the four reference sections. That is the **only** navigation on
the page. A 9-stage "candidate lifecycle" card grid used to sit above it and repeated the
same stages under different names; it was removed as a duplicate visual layer, and nothing
it pointed at went with it — every section, jump button and feature is reached from the row.

```
<exam>
├── Overview            ├── Resources
├── Dates & Timeline    ├── Practice & PYQs
├── Eligibility & Posts ├── Mock Tests
├── Application & Docs  ├── Admit Card
├── Exam Pattern        ├── Exam Day
├── Syllabus            └── Results & Next Steps
└── Study Roadmap
   also in this exam: FAQs · Corrigenda · Official Links · Cutoff History
```

`EXAM_SECTIONS` and `REFERENCE_SECTIONS` (top of the ExamDetailView block in `ui.tsx`) are
the whole structure; add a part by adding an entry and a render block, not by renumbering.

**Section numbers are the app's deep-link vocabulary** (notification `actionPayload:
{section: N}`, `AssistantAction.section` and the `initialSection` prop target them), so a
section's `num` is its **stable id, not its position**. The ids therefore keep their
historical values and Mock Tests took a fresh number rather than pushing the others along:
1 Overview · 2 Dates & Timeline · 3 Eligibility & Posts · 4 Application & Documents ·
5 Exam Pattern · 6 Syllabus · 7 Study Roadmap · 8 Resources · 9 Practice & PYQs ·
**17 Mock Tests** · 14 Admit Card · 15 Exam Day · 16 Results & Next Steps, with reference
sections 10 Cutoffs · 11 FAQs · 12 Official Links · 13 Corrigenda.

**Global navigation, as specified:** Home · Exam Finder (scrolls to the discovery engine) ·
My Exams (`MyExams`: the exams tracked, bookmarked or last opened, over the same storage the
finder and exam page write; Open and Track are the existing handlers) · Compare Exams · Ask
GovOS AI · My Timeline · Trust Panel, then the notification bell and the profile avatar
(opens the candidate profile, which is the eligibility engine's form). When an exam page is
open its name shows as the active pill. The home page, after the hero, has four quick-action
cards, "How GovOS works", featured exams (every register entry, each opening its workspace)
and a trust strip; the recommendation and discovery engines follow unchanged. The exam
header is compact: Officially verified / Tracking active / vacancies badges and Track,
Official Website, Report Error, bookmark and Ask actions.

**Earlier layout note.** The header's first row is the platform
(Find Exam · the current exam · Ask GovOS AI · Trust Panel · the notification bell); the
second, quieter row is "across all exams" (Am I Eligible? · Compare Exams · All-Exam
Calendar). Practice, Resources and the Study Roadmap used to be top-level tabs **as well as**
sections of the exam they describe, so a candidate met the same feature twice under two
names; they are now only inside the exam.

**Nothing was renamed away.** `GovOSTab` still carries `PRACTICE`, `RESOURCES` and `PLANNER`,
and `navigate(tab, section?)` in `main.tsx` — the single entry point every button, assistant
action and notification goes through — translates them into `EXAM_DETAIL` at sections 9, 8
and 7. `main.tsx` still renders those three tabs as a safety net for any path that sets the
tab directly. When you move a feature, update `EXAM_SCOPED_TABS` and `PLATFORM_MAP` in the
same edit.

### The exam chooses its practice engine
**No exam may inherit another exam's practice context** — questions, PYQs, topics, pattern,
marking, timer, mock configuration, labels or history. That isolation outranks code reuse.
`ExamPracticeRouter` is the single place an exam is matched to an engine, and **all three entry
points go through it** (section 09, section 17, and the `PRACTICE` safety-net tab), so no two
can disagree:

```
PRACTICE_ENGINES            keyed by the exam's stable id — never its title or array position
  exam-ssc-cgl-2026      -> PracticeEngine             PYQs · sectionals · drills · creator
  exam-upsc-cse-2026     -> UPSCPracticeEngine         Prelims/Mains papers, UPSC marking
  exam-ibps-po-2026      -> IBPSPracticeEngine         sectional timing, −0.25
  exam-appsc-group1-2026 -> APPSCGroup1PracticeEngine  descriptive Mains, −0.33
  exam-appsc-group2-2026 -> APPSCGroup2PracticeEngine  two objective Mains papers, −0.33
  (no entry)             -> UnavailablePracticeEngine
```

**Group-I and Group-II are different exams** and have deliberately separate engines, ids,
configs and histories, even though APPSC conducts both: Group-I's Mains is conventional and
descriptive, Group-II's is two objective papers. Never point one at the other.

Each engine **serves exactly one id and checks it** — `assertExamMatches()` refuses to render
and logs when handed the wrong exam, rather than relabelling. Only four things are shared, all
pure renderers of whatever `Exam` they are given: `PracticeShell`, `ExamPatternPanel`,
`OfficialPapersPanel`, `ExamAttemptHistory`. None of them may import `TOPIC_CATALOG`,
`SSC_CGL_EXAM` or any other exam-specific data, **and `TOPIC_CATALOG` must stay inside SSC's
boundary** — it is SSC's topic list and reaching it from another engine would judge that exam by
SSC's syllabus.

`UnavailablePracticeEngine` is the point of the design, not a stub. **Never add a fallback to
another exam's engine**, and never add a default. `key={exam.id}` on the router remounts on every
switch, so no question, score, timer, topic or label survives it — verified mid-test: an SSC
paper running at 59:23 with a 100-button palette leaves nothing behind on UPSC.

**Questions are the limit, not the architecture**, and the limit is the *authorities'* publishing,
not the code. What was actually checked on 2026-09-15:

| exam | official papers | official answer key |
|---|---|---|
| SSC CGL | (authored bank) | n/a |
| UPSC CSE | 7, all **scanned images, no text layer** | **none published** — the Answer Keys page lists nothing for 2026 |
| IBPS PO | none — ibps.in publishes no papers or keys | none |
| APPSC Group-I / II | none found on psc.ap.gov.in | none |

So three of the four cannot be given questions at all, and UPSC's Prelims cannot be *scored*:
without a key, marking would mean inventing answers.

**`OfficialPaperQuestion` (types.ts) is how a real question is stored**, and
`officialQuestionsForExam(examId)` is the only accessor an engine may use — it filters on the
exact id, so one exam's paper cannot surface in another. Three rules are baked into the type:
`examId` is stored, never inferred from subject, wording or screen; `officialAnswerKey` is `null`
wherever the authority has published none and is never filled in by inference; `provenance` names
the document **and page**, so every item can be checked against the original.

**What shipped: the CSE 2026 Essay paper**, `UPSC_OFFICIAL_QUESTIONS` — all 8 topics UPSC printed,
125 marks each, two to attempt (one per section). A descriptive paper needs no key, which is
exactly why it could ship when the Prelims could not, and GovOS records the attempt (words, time)
without scoring it, because the Commission marks it by examiner assessment too. The items were
read from the PDF by **OCR** and carry `UNDER_VERIFICATION` with the page number until a person
checks them — the same honesty the scorecard OCR path uses. **OCR is not transcription:** sampling
the Prelims booklet showed lost word spacing and an option label `(b)` read as `(q)`, which is why
no Prelims item was published.

To add an exam: give it a stable id, write its `PracticeEngineEntry` config, write its engine,
register it by id, add only its own verified data. Adding one must not touch another's entry.

**An attempt must name its exam — on every route.** `POST /api/sqlite/mock-attempts` used to
default a missing `exam_id` to SSC CGL, so any caller that forgot the field silently filed under
another exam; it now answers 400. `POST /api/sqlite/sync-all` had the **same defect and survived
the first fix**: it defaulted to the *legacy* `'ssc-cgl-2026'`, which both mis-filed the attempt
and re-introduced an id matching no registered exam. It now skips such attempts and returns them
in `skippedAttemptsWithoutExamId`. When you add a write path for attempts, require the exam id
there too — the release audit found the second one only by replaying the first one's test.
`target_exam_id` defaults likewise use the canonical id, never the legacy one. **Practice history is scoped by exam, in the query.** `getMockAttempts(examId)` filters the
store and `GET /api/sqlite/mock-attempts?exam_id=` filters in SQL — rows for another exam never
leave the database, rather than being fetched and filtered in the UI. A record whose `exam_id`
does not match is dropped and logged, never re-labelled. This was a real leak: Past Tests History
read every attempt, so IBPS PO displayed 13 SSC attempts as its own.

`canonicalExamId` / `LEGACY_EXAM_ID_ALIASES` resolve one short id (`ssc-cgl-2026`) an earlier
build wrote; `init_database()` migrates those rows once and prints what it moved. That map holds
only *known* associations — every one of those 8 rows was an Application Simulator or SSC engine
attempt. An attempt whose exam cannot be known is never reassigned: it is left alone and printed
as `[SQLite] REVIEW:` for a human.

**`UpscPracticeEngine` is being built in order, and step 1 is what exists: Previous Year Papers.**
It lists the 7 question papers already in the UPSC record (2 Preliminary, 5 Main) grouped by
stage, each opening at upsc.gov.in with its provenance — `officialQuestionPapers(exam)` derives
them from `subject: 'Previous Year Papers'` + `type: 'OFFICIAL_PDF'`, which is a marker any exam
can use, so nothing is duplicated and a new exam's papers appear by tagging them. Prelims carries
the stage's real negative-marking rule from the record; Mains says plainly there is no key.
Steps 2-5 (subject/topic practice, CSAT kept separate because it is only qualifying at 33%,
full-length tests, attempt history) are listed on the page as **not built**, with nothing on
screen pretending otherwise.

**The separation is the point, and it is stated on the page.** GovOS holds no CSE question items
and has written none; every paper here is UPSC's own. When authored CSE practice arrives it must
render as GovOS-authored and sit apart from these — a generated question presented as a past
paper would be a lie about provenance, which is the one thing this product cannot do. The same
rule already governs the SSC bank (`GOVOS_AUTHORED` vs `OFFICIAL_EXERCISE`).

**One engine, two doors.** `PracticeEngine` takes `scope`: `PRACTICE` offers PYQ shift
papers, subject sectionals and topic drills; `MOCKS` opens on the AI test creator; `ALL` is
the untouched original. Both always keep `ACTIVE_TEST` and `PAST_ANALYTICS`, so a test
started in either can be sat, submitted and reviewed, and one Past Tests History serves both.
The question bank, the CBT clock, the scoring, the attempt records and the review chain are
literally the same code — only the tab row differs.

**Section 02 is the exam's own timeline**, not a copy of the calendar: it reads `exam.dates`
against a clock that re-reads itself every minute, puts what is still ahead first with a NEXT
banner, and hides completed milestones behind a toggle. A **`SUPERSEDED` date is never the
"next" milestone** — it is still listed, struck through, because the corrigendum that
replaced it is part of the record, but announcing it would send the candidate at a deadline
that no longer exists. The cross-exam view (`ExamCalendar`, the All-Exam Calendar button)
still covers every exam at once; that is the one timeline that cannot belong to a single exam.

**The current exam is stored** (`storageService.getCurrentExamId()` /
`setCurrentExamId()`, key `govos_current_exam_id`), so reopening GovOS lands where the
candidate left off, and `handleSelectExam` resets the open section to the new exam's
Overview.

`PracticeEngine` is the largest component: six views (`PAPERS_LIST`, `SUBJECT_TESTS`,
`TOPIC_DRILLS`, `AI_CHAT_ASSISTANT`, `ACTIVE_TEST`, `PAST_ANALYTICS`), a real CBT clock that
auto-submits at zero, a question palette, scoring by **the paper's own marking** (`MockPaper.marking`
with the clause that sets it; SSC Tier-I's +2 / −0.5 by default, the Tier-II computer module's
+3 / −1 from Para 13.9 and 13.9.8),
weak/medium/strong topic diagnosis, a derived daily-study-hours plan, and five-layer
solutions. `handleReviewPastAttempt` reconstructs old attempts through a 7-step fallback
chain so review never crashes.

### `src/main.tsx`
The `App` shell: one `activeTab` string for all ten views (three of which are now reached through `navigate()` inside the exam page rather than from the header) (`FINDER | ELIGIBILITY |
EXAM_DETAIL | PLANNER | PRACTICE | RESOURCES | COMPARE | CALENDAR | AI_ASSISTANT | ADMIN`,
exported from `ui.tsx` as `GovOSTab`) — **no router** — plus `examSection`, which lets
anything deep-link into an Exam Guide section, the resource reader modal, the provenance
modal, the report-error modal, the two notification modals, and the React root.
`handleAssistantNavigate(tab, section?)` is what the assistant's "take me there" buttons
call.

### Motion and type (presentation only)
`ANIMATION_REVERSE_ENGINEERING.md` records how the Aardvark Book Club site's motion is built (GSAP, Lenis and
Barba call-sites, read from its own unminified script); GovOS takes the *timing and choreography*, not the library
or the content, and adds no dependency.

- **One easing family** (`:root` in `index.html`): `--ease-osmo` for travel, `--ease-energy` for small UI,
  `--ease-elastic` (a CSS `linear()` sampled from elastic-out, GovOS's own) for anything that lands,
  `--ease-bounce` / `--ease-soft-overshoot` for hover recoveries.
- **Reveals** — `installRevealObserver` (ui.tsx, installed once by `main.tsx`): every `.glass-card`, `.stat-tile`,
  `.feature-*-card`, `.popular-exam-card` and `[data-reveal]` fades and rises once, the first time it enters the
  viewport, staggered 55 ms when several mount together. Only the outermost card reveals; overlays, the top bar and
  `[data-no-reveal]` never wait. Content is hidden only by `.rv-wait`, which only that observer adds and always
  removes, so a server render, a check or a failed script never hides anything.
- **Lerped wheel** — `installSmoothWheel`: lerp 0.22 per 60 Hz frame for the document and for panes marked
  `data-smooth-scroll` (the exam page's two panes), **for a mouse wheel's notches only** (40 px and up). A touchpad
  sends small pixel deltas already eased by the system's own inertia; smoothing them a second time made scrolling lag
  behind the fingers, so once a fine delta is seen the stream stays native until it pauses for 300 ms. It leaves native scrolling alone for ctrl/meta (the syllabus
  map's pinch), horizontal wheels, nested scrollers that can still move, modals, keyboard/scrollbar, touch and
  reduced motion, and it hands over at once if anything else moves the scroller.
- **Transitions** — `useReplayOnChange(ref, key, class)` replays `view-enter` on `<main>` when the tab changes and
  `section-enter` on the exam page's section card when the section changes, **without remounting** anything
  inside (keying the wrapper would have reset component state). One-shot animations use `backwards` fill, so no
  transform lingers to become a containing block for fixed-position children.
- **Hero** — `SplitWords` springs the title in word by word (88 ms stagger, elastic), then the eyebrow, paragraph,
  search, chips and CTAs rise (`--hi`); the illustration opens with a clip-path ellipse and drifts on a
  CSS scroll timeline (no script). `JiggleLabel` makes a CTA's letters squash and spring on hover/focus. Split text
  keeps one `.sr-only` copy for screen readers.
- **Buttons** squash fast and recover with overshoot (`scale` plus its exact inverse `transform`); interactive cards
  lift with a bounce onto `--shadow-stage`. Hover motion runs only on a fine pointer.
- **Type** — `h1`/`h2` use Bricolage Grotesque (`--font-display`); `.accent-serif` is Instrument Serif italic for a
  single accent word. Body text stays Plus Jakarta Sans.
- **`prefers-reduced-motion` turns all of it off** (and the runtime never installs). Windows' Settings →
  Accessibility → Visual effects → *Animation effects* off makes every browser report reduced motion — the
  development machine had it off, which is why the motion was verified in headless Edge with the media feature
  emulated.

**Composition (the visual redesign).** Presentation only; every handler, data source and flow is the one it was.
- **Visual system — the "club" look** (`index.html`, the "CLUB" block, which overrides the earlier "GOVOS VISUAL
  SYSTEM" block): the reference site's own palette, read from its CSS — violet `#3b308f` (now `--primary`), yellow
  `#ffd24a`, magenta `#ff008c`, bright pink `#fd48f2`, cyan, green, orange and their pale/soft variants — as flat
  colour fields with black type, 2 px black outlines and flat offset shadows on stickers, pill buttons, wavy grounds
  (`ClubWaves`, drawn here) and a hand-lettered accent (`.accent-serif` and `Handwritten` use Caveat Brush). The
  reference's logo, book covers, illustrations, copy and licensed fonts are **not** used: GovOS has its own mark
  (`GovOSMark`), its own content, and Google fonts. Five authority **tones** (`.pass-ink|saffron|jade|plum|tide`)
  picked by `passToneOf(authorityName)` now map to violet / yellow / pale green / pale pink / pale blue, each setting
  `--tone-fg` (white on violet, black on the rest); every component placed on a tone reads `--tone-fg`.
- **Dawn — GovOS's own colours over that composition** (`index.html`, the "DAWN" block; the ROAD TO THE GATE,
  SUNRISE, THE JOURNEY, THE DECK and CHOOSE FROM blocks follow it, then reduced motion): a navy sky (`--d-navy`), a saffron sun rising over marigold and saffron hills, India green, coral and sky
  blue, on cream paper — the morning of "Exams today. A better tomorrow." The reference's palette is no longer used;
  its composition and motion are. Tones: navy / marigold / pale green / pale coral / pale sky.
- **The bar blends into what is under it.** `Header` samples the colour beneath its bottom edge (at most ~10 reads a
  second while scrolling with a trailing read when it stops, and on a view change) into `--bar-rgb` and `data-surface="dark|light"`; only a field
  the width of the screen counts, so a card or row passing under it never makes it flicker. Scrolled, the bar is that
  colour at 90 %; on a dark field its wordmark and links turn light.
- **More motion, all of it off under reduced motion.** The hero's sun rises, its stars fade in and its hills rise on
  load; scrolling sets the sun, parts the hills, lifts the book away and drifts the words up (scroll timelines); the
  book tilts toward the pointer; the book, the stickers, the sun and the stars move gently **only while the hero is on
  screen** (`data-live`, an IntersectionObserver pauses them otherwise — decoration never animates out of view).
  Exam cards are dealt onto the table as they arrive, the band's label strips wipe in, the footer wordmark springs up
  letter by letter, and `PageWipe` sweeps a saffron ribbon off the screen whenever the top-level view changes (set in
  a layout effect, so the swap itself is never seen).
- **Home**, in the reference's order: `ClubIntro` (first visit per session only, never under reduced motion: violet
  field, the mark pops in and out, a violet ribbon sweeps off; it sets `html.intro-run`, which delays the hero by
  `--intro-delay`, and removes itself after 2.3 s) → `ClubHero` (full-bleed yellow field with waves; the headline
  springs in word by word; search, CTAs, popular chips and the register's counts; `ClubSkyline` — **the journey, happening**: a candidate (a
  boy with a backpack and the notice under his arm) stands at the start of a road to the gate of a domed government
  building at dawn; the **Discover** milestone glows on, the camera eases forward and the road fills in under his
  feet as he walks to **Apply**, which lights up gold with a ring; then **Exam**; then **Result**, where the
  building's windows bloom gold and sparks burst; the loop holds, settles back and begins again (17 s). **One clock**
  (`journeyAt(t)` + a requestAnimationFrame loop) drives the walk, the camera push, the road fill and the stage, so
  they can never drift apart; the milestones light from `data-stage` and his legs move only while `data-walking`.
  Milestone posts stand on the roadside (the path's normal, measured from `ROAD_D`) and he stops a step short of each,
  so he never covers a label. It runs only while the hero is on screen (`live`), never jumps after a background tab,
  and under reduced motion the finished journey is shown, still. The four stages are generic on purpose — no exam's
  dates; the nearest milestones the register holds float beside it as stickers that open their exam. The hero has
  its own palette: background #0B1633, hills #173B68 / #245B86, building #101B3D, accent blue #3B82F6, gold #F4B942,
  road #E8EEF5, white cards with #14213D text) → `ExamPassRail` (the same five popular
  exams and handlers as a **fanned deck**: overlapping tilted cards, each in its authority's colour with a line-art
  sketch of that authority's world — `AuthoritySketch` selection / civil / banking / state / railway, passed on the
  item — the exam set large, tags read from the record and the next milestone. Pointing at a card (or focusing it)
  grows its flex slot until it is fully in view, lifts and straightens it and wakes its sketch, while the others tuck
  under; on touch and under 1100 px it is a swipeable rail. **The sketches are not the authorities' logos or the State
  Emblem** — the Emblem's use is restricted by law and a commission's logo on a non-government site reads as
  endorsement; do not substitute them) → `ClubCategories` (**a pinned scene**: the section is
  `100svh + lines × 34svh` tall (26svh on a phone) and its stage is `position: sticky`, so the page holds still while its scroll moves
  the list — every exam code and every career field the records name — one line at a time, dwelling on each
  (smoothstep between lines), the centre line full size and the rest dimmed and blurred by distance; one
  `getBoundingClientRect` per frame, written straight to the DOM. The user found it too quick to read, so it is
  slowed three ways: the extra height; `data-scroll-rate="0.55"`, which `installSmoothWheel` honours while a marked
  zone fills the screen (wheel notches eased at 55 %, a touchpad's own deltas scaled to 55 %); and a settle 220 ms
  after the scroll stops that glides on to the next line in the direction of travel once 15 % of the way there, else
  back — so one wheel notch steps exactly one line, and a line is never left half-way. It settles only while pinned,
  so the page leaves the scene freely at either end. The section must be `overflow: clip`, never
  `hidden`, or it becomes a scroll container and the stage never sticks. Under reduced motion it is a plain list. An
  exam line opens that exam, a field line sets the browse engine's interest filter) → `ClubBand` (sky blue, words only: "Think inside the notice." in
  label strips, one line and the eligibility and timeline buttons; the user asked for the illustration to be taken out) → eligibility
  (`ExamDiscovery`) → `JourneyStory` → the recommendation and discovery engines → `ClubFAQ` (colour-coded questions
  about how GovOS works, with sticky categories; every answer is a statement this file supports) → `ClubFooter`.
  Full-bleed fields use `.bleed`; the sideways clip lives on `#root` (`overflow-x: clip`), not on `.homepage`, or the
  fields stop at the content column. `nextMilestoneOf` never counts down to a date printed without a day.
- **Exam page:** the header is a **command stage** (`.exam-hero` on the exam's tone): authority, title, badges,
  "Next on record" from the live dates, a **stage rail** read from `exam.stages` (works for any exam, no rail
  with fewer than two), and the same actions. The four date tiles are one ticket strip; the description is an
  editorial lead; the current part in the side navigation sits on ink. `.exam-main-content > *` never shrinks
  (the pane is a fixed-height flex column on a desktop, and an `overflow: hidden` child collapsed to nothing).
- **Shell:** the top bar is sticky and condenses once the page scrolls (`data-scrolled`); under 600 px it wraps,
  with the navigation as a full-width swipeable row.
- **Top-level pages** open on one `PageStage` (a flat colour field per page — `colour` prop — with a wavy foot) (eyebrow, display title with one serif accent, lede, the page's
  own actions and figures). My Exams is a shelf of passes on each exam's tone; Compare puts the two exams as passes
  facing each other ("vs"), then the matrix, which stacks into one card per attribute under 760 px; My Timeline shows
  each tracked exam on its tone with its milestones as stops on a line, and the all-exams calendar as a month agenda.
  **Each agenda date names its own evidence state** (`factVerification` of the date — "Officially verified",
  "Verification pending", "Not in its quoted source", "No official source on record", "Superseded"); it used to
  print VERIFIED under every live date. A date printed without a day is never counted down to there either, and
  milestone kinds read as words ("last date", "examination"), never the internal `EXAM_TIER1` bucket.
- **Ask GovOS AI's greeting** is `PLATFORM` ("how GovOS works"), not a fact from the record, so it no longer wears
  the "verified from the official record" badge.
- **Exam page:** the section card opens with the part's position ("Part 03 of 13") and a step bar of the 13 parts,
  and closes with a previous / next pager (`turnTo`, which brings the new part's top into view); a reference section
  leads back to the part it backs up. The active corrigendum is a ribbon; eligibility highlights are one numbered
  ledger style (`.rule-card`), each as tall as its own words.

Checks after touching any of this: the 375/768/1024/1440 overflow sweep over every section of every exam, the
contrast sweep, and `npm run check:frontend`.

### Styling
All CSS lives in `index.html`'s `<style>` block. It was built in layers: later passes restate earlier
selectors, so a token or rule's effective value is its **last** definition (for example `--primary` ends as
`var(--d-navy)`). On 2026-12-05 the 360 declarations that a later rule with the same selector, in the same media
context, always overrode were removed, with the 89 rules and blocks that left empty and four comments about them;
a computed-style comparison of every element and pseudo-element on every top-level view, the exam page, at 1440
and 375 px, found no difference. Same-rule duplicates (fallbacks) were left alone. The look is the light, card-based design
from the user's mockup (white cards on `#f4f7fb`, blue `--primary: #2f6bff`, soft shadows,
14–16 px radii). **Token and class names were kept from the earlier dark theme** so that the
~14k lines of inline styles did not have to change: `--bg-dark` is now the light page ground,
`.glass-card` is a white card, and `.btn-*`, `.badge-*`, `.taxonomy-*`, `.modal-*`,
`.stepper`, `.corrigendum-bar`, `.animate-fade-in`, `.trick-card-animated` all still exist.
New surface tokens: `--surface-2` / `--surface-3` (tinted insets), `--primary-soft`,
`--emerald-soft`, `--amber-soft`, `--rose-soft`. New layout classes for the mockup: `.topbar`,
`.nav-link(.active)`, `.icon-btn`, `.chip`, `.exam-layout`, `.side-nav`,
`.side-link(.active|.minor)`, `.side-heading`, `.stat-tile`, `.exam-logo`, `.exam-banner`,
`.info-row`/`.info-icon`.

**Rules that match nothing are removed** (2026-12-05): 211 rules (the first hero, `.search-bar`, `.avatar`,
`.feature-*`, `.quote-strip`, `.stepper`/`.step-*`, `.taxonomy-*`, the `cine-*` hero, `pass-*` cards, `club-book*`/
`club-card*`/`club-cover*`, `sky-pin*`) and the 14 keyframes only they used, after a browser sweep of every view and
every section of five exams at desktop and mobile width found no element any of their selectors match. Declarations
that later layers override (CLUB → DAWN chiefly) are still there: folding them needs a visual comparison. The
Evidence button and the home journey links are at least 24 px tall (32 px on a touch screen).

**Inline colours were re-mapped, not rewritten.** The scratchpad `p24_light_colors.py`
walked every `style={{…}}` block and mapped literals that only made sense on near-black:
`color: 'white'` → `var(--text-primary)` except where the same block has a solid brand fill
(a blue icon box, a red badge — 9 kept), pale accents (`#93c5fd`, `#a5b4fc`, `#34d399`,
`#fbbf24`, `#cbd5e1`…) → their dark equivalents (`#2563eb`, `#4f46e5`, `#15803d`, `#b45309`,
`#334155`…), translucent-white surfaces → `--surface-2/3`, translucent-black insets →
`--surface-3`, and the dark gradient panels (`rgba(17,24,39,…)`, `rgba(15,23,42,…)`) → white.
When adding UI, write colours as tokens; a new hex meant for a dark ground will read wrong.

**The hero illustration is the user's reference art, not a drawing.** `src/hero-illustration.png`
is cropped from the GovOS reference mockup (the hero's right panel), with its handwritten
caption filled from the neighbouring sky and upscaled 3x. It is the one non-source file under
`src/`; do not replace it with a generated scene — the user asked for this image specifically.
**It is not shown at present**: the user asked for it to be removed from the home page
(2026-10-05), so nothing imports it and it is not in the build. Import it again from `ui.tsx`
(Vite inlines it; the `vite/client` reference at the top of `ui.tsx` types the import) if it returns.

**The light re-skin left a tail of dark-theme colours, now cleared.** A colour written for a
near-black ground (`color: 'white'`, `#d1d5db`, `#facc15`, `#d1fae5`, `rgba(255,255,255,0.4)`)
is invisible on a white card, and several survived `p24_light_colors.py` because they sat in a
ternary (`isChecked ? '#334155' : 'white'`) or in a `let color = 'white'` default rather than in
a plain `style={{…}}` literal — that made every milestone title in Dates & Timeline and every
item in the Exam-Day checklist white-on-white. They now read from the tokens. A contrast sweep
over every tab and all 17 exam sections is the check: walk the DOM, compare each text node's
colour against its nearest opaque background, and flag anything under 3:1. Run it again after
touching colours; **never introduce a bare light hex as a text colour.**

**Every text colour now clears WCAG AA against the background it is actually painted on**, and
the sweep that proves it is the check to re-run after touching any colour. Two kinds of defect
were found across all six tabs, all 17 sections of all five exams, and the modals:

1. **Dark text on a solid brand fill.** The candidate's chat bubble is a `--primary` fill but
   carried `var(--text-primary)` (3.97:1) with a `#4f46e5` label on top of it — indigo on blue
   at **1.40:1**, which is what the user reported as unreadable. The SSC application stepper's
   active step had the same shape (3.44:1). A solid brand fill takes white text; that rule was
   already followed for the nine brand-filled boxes the light re-skin kept.
2. **Accent colours a little too light for their own tints.** `--amber` on the corrigendum bar
   was 2.83:1 across 34 places, `--cyan` 3.28, `--primary` on `--primary-soft` 3.94, and so on.
   Each token was darkened by **the smallest amount that clears 4.5:1 on every background it is
   actually painted on**, computed in the browser, not guessed: `--primary` #2f6bff→#2b62eb,
   `--emerald` #15803d→#147a3a, `--amber` #d97706→#a55a05, `--cyan` #0891b2→#067590,
   `--text-muted` #6b7689→#656f81. Hue is untouched, so the theme reads the same; where a colour
   is *also* a fill under white text, darkening improves that direction too (white on `--primary`
   went 4.50→5.17). The literals that duplicate the tokens had to move with them — ~380
   occurrences of `#dc2626`, `#15803d`, `#2563eb`, `#b45309`, `#a16207`, `#0284c7`, `#64748b`,
   `#ef4444` — or the same colour would render two different ways.

Result: **669 failures across 51 colour pairs → 0.** Re-run the sweep after any colour change.

**The audit itself must composite backgrounds correctly, or it invents defects.** The first
version walked ancestors accumulating `background-color` but flattened the first translucent
layer to opaque and stopped, which reported colours that are never painted — "red on red at
1.0:1", "red on green at 1.52:1" — for badges that were merely `rgba(…, 0.2)` over a white card.
Acting on those numbers would have meant "fixing" things that were fine and reporting false
severity. The correct method: **collect the background stack inner→outer until an opaque layer,
then composite outermost-first over the page ground**, and only then compare. Thresholds are
4.5:1 for body text and 3:1 for large text (≥24px, or ≥18.66px bold).

**The page must not scroll sideways.** `repeat(N, 1fr)` has a min-content floor, so a long
authority name in the Popular Exams row widened its track and pushed the whole document into a
horizontal scroll; every fixed-count grid is `repeat(N, minmax(0, 1fr))` and `.how-grid`
collapses to one column under 1100 px. `.homepage` carries `overflow-x: clip` so the decorative
glow and the illustration may bleed past the content column without ever creating a scrollbar.

**A flex item's `min-width` is `auto`, and that is what clips buttons on a phone.** Three chat
bars (Ask GovOS AI, the test creator, the resource navigator) put a `flex: 1` text input beside a
`nowrap` button. `flex: 1` sets the basis to 0 but not the *minimum*, and an `<input>`'s
min-content width is its `size=20` width (~192 px), so at 375 px the row needed 304 px in a 220 px
box and pushed Send out of a card whose `overflow-x` is `hidden` — the button was cut in half,
not merely off-centre. The input now carries `minWidth: 0` and the button `flexShrink: 0`. The
same trap caught `.exam-banner`, a nowrap flex row: APPSC Group-II's description plus the "Ask
about this exam" button overflowed the viewport by 3 px on every one of its 17 sections. It now
carries `flex-wrap: wrap` (the corrigendum bar right below it always did) and its description
`minWidth: 0`; nothing moves at 820 px or 1366 px, where both still fit one row. **When you put a
control next to a growing text field, give the field `minWidth: 0` and the control
`flexShrink: 0`** — the release sweep is the check: walk every section at 1366 / 820 / 375 and
flag any control whose `right` exceeds `clientWidth` *and* which sits in no `overflow-x: auto`
scroller (the stepper, post picker and practice tab rows are deliberate scrollers and must be
excluded, or they read as false positives).

**Decoration must not animate forever.** An interactive particle canvas with a `MutationObserver`
on the whole body, plus two 600 px blurred glows on infinite keyframes, repainted continuously in
a React app that re-renders often — the page never idled. The glows are static now and the canvas
is gone; the ambience is unchanged to look at.

**Under 960 px the exam page's section list is a horizontal chip row**, not an 18-item column
that pushes the exam itself off the first screen; the same buttons and handlers, only the
direction changes, and an effect on `activeSection` scrolls the active chip into view. The top
bar's nav scrolls horizontally, and an edge fades only on a side with more to scroll to (`Header` sets
`data-more` to `left`, `right` or both from the scroll position), so a clipped label reads as "there is more"
rather than as a broken word. The fade used to sit on the right edge always, dimming the last link at the end of
the scroll and on wide screens where nothing was clipped.

**Three layouts follow the mockup.** `Header` is the `.topbar` (Home · the current exam ·
Compare · My Timeline · Ask AI, then Am I Eligible? and Trust Panel as subtle links, bell,
avatar; **My Exams is always present** — it used to render only while it was already open,
which made it unreachable). `ExamFinder` opens with the `.hero` (headline, search bound to the finder's own
`searchQuery`, popular chips, an illustration built in CSS), five `.feature-card`s that open
the real features through `onNavigate` (the shell's `navigate()`), and the quote strip; the
recommendation engine and the discovery engine follow unchanged. `ExamDetailView` is the
`.exam-layout` grid: a sticky `.side-nav` with Back to Home, the 13 parts, the four reference
sections and a "Need Help? Ask GovOS AI" card (`onBackHome` / `onAskAI` props), then the
header card (exam initials tile, title, authority, Tracking / Share / Bookmark / Report /
"Ask about this exam!"), four `.stat-tile`s read from `exam.dates` by type, the banner, the
corrigendum bar, and the sections. Overview gains **Quick Info** (authority, level, posts,
selection process from `exam.stages`, official site) and **Latest Updates** (corrigenda and
dates, most recently published first, then upcoming nearest first). No component logic moved.

### `app.py`
Flask + flask-cors, no ORM, no auth. Creates its tables on startup and, on a new database, a
`default-candidate` user with no post, exam, category or qualification and no tracked exam (it
used to seed SSC CGL as tracked). **Every endpoint takes `user_id` from a query
param defaulting to `'default-candidate'`** — single-user by design. Every connection a request
opens is closed at teardown (`_close_request_connections`), so a route that raises never leaves a
write transaction holding the database.

`/` and `/<path>` serve `dist/index.html` (SPA fallback); `/resources/<file>` serves the
PDFs. API: `/api/sqlite/status`, `/profile`, `/progress`, `/mock-attempts`, `/sync-all`,
`/tracked-exams`, `/notifications` (GET/POST/DELETE), `/notifications/read`,
`/notifications/preferences`, `/api/sqlite/bookmarks` (GET/POST), `/api/reports`
(GET/POST), `/api/reports/<id>/status` (POST), and `/api/resources/verify-links`
(POST `{urls: []}` → HEAD-then-GET each with browser-like headers and a cookie jar, 8
threads, 10s timeout; classifies HEALTHY / REDIRECT / BLOCKED / BROKEN / UNREACHABLE.
Only GET results are trusted, because several portals answer HEAD with 404).

Syllabus (`/api/syllabus/*`): `GET watch?exam_id=&since=` · `GET|POST revisions?exam_id=` ·
`POST revisions/<id>/retire`. Table `syllabus_revisions`.

Authority sources (`/api/sources/*`, see "Authority source discovery"): `POST discover {examId, useClaude?}`
(admin; a `DISCOVER_AUTHORITY` job) · `GET exam/<id>` (candidates; the latest run projected onto the
exam, or `NOT_DISCOVERED`) · `GET runs` · `GET runs/<id>/coverage` (admin). Table `source_discovery_runs`.

Live resources (`/api/resources/*`): `POST health/sync {urls}` (register + current health,
background-checks new URLs) · `POST health/recheck {urls}` (immediate sweep, stored) ·
`GET live/ssc-notices?scope=cgl|all&limit=N` · `GET live/upsc-notices?scope=cse|all&limit=N` ·
`GET live/channel-uploads?ids=UC…,UC…` ·
`GET live/status` · `GET|POST additions` · `POST additions/<id>/retire`. Feeds are cached in
`live_feed_cache` for 6 h, health in `resource_link_health` for 12 h; `_start_background_refresh()`
runs the hourly daemon from `__main__`.

Research pipeline (`/api/research/*`): `GET status` (Claude readiness, run/pending counts, official
domain list, whether an admin token is required) · `POST search {query, mode, exam_id?, max_results?}`
(admin; queues a `DISCOVER_SOURCES` job, `202` + poll URL, `503 CLAUDE_UNAVAILABLE` with a setup hint when
Claude is not ready) · `GET runs/<id>` · `POST extract {finding_id}` (admin; the server fetches that
finding's own URL, never an arbitrary one, through `fetch_checked`, and stores the text; a failed fetch or
a scanned PDF is reported as a fetch fact, never as "not published") · `GET history?limit` ·
`GET findings/<id>` · `POST findings/<id>/status` (admin) · `POST facts/extract` (admin; rule-based, or
`{claude: true, finding_id}` for a Claude job) · `GET facts` · `POST facts/<id>/status` (admin).
Scope is enforced server-side: in OFFICIAL mode only candidates the server classifies OFFICIAL are kept,
and every proposed-but-rejected URL is recorded with its reasons. `_load_dotenv` (no python-dotenv)
reads **only** `GOVOS_*` settings and `PORT` from `.env`, so no other secret is ever loaded into the
process.

Claude (`tools/claude_cli`, mounted as a blueprint): `GET /api/claude/health` · `POST|GET
/api/claude/jobs` (admin) · `GET /api/claude/jobs/<id>` · `POST …/cancel` · `POST …/retry` (admin) ·
`POST /api/claude/ask` and `/practice` (candidates; rate limited; per-job token). `POST /api/exams/build`
is a job too (admin; `claude` defaults to false). `/api/llm/health` answers `410` naming
`/api/claude/health`. Canonical-changing routes (syllabus revisions, resource additions, overlays, their
retire routes, report status) and the research writes sit behind `admin_required`. CORS is limited to
localhost origins. The hooks (`_persist_discovery`, `_load_finding`, `_ingest_claude_facts`) and the
queue are created at import; `__main__` calls `ensure_started()` so jobs a dead process left `RUNNING`
are recovered.

Tables: `users`, `study_progress`, `source_discovery_runs`, `research_runs` (+ `engine`, `job_id`, `manifest_json`),
`research_findings` (+ `meta_json`), `research_facts`, `claude_jobs`, `claude_job_events`,
`claude_invocations` (audit: never prompt or output text), `claude_decision_cache` (cache of valid decisions,
keyed by input fingerprint + template version), `resource_link_health`,
`live_feed_cache`, `resource_additions`, `mock_attempts` (with `details_json` holding
`userAnswers` + the whole `paperData`), `bookmarked_resources`, `candidate_notes`,
`audit_reports`, `tracked_exams`, `notification_preferences`, `candidate_notifications`.
`candidate_notes` has a schema but no endpoints and no frontend writers — harmless, but
nothing reads it. `bookmarked_resources` backs the Resource Library's Saved shelf.

## Authoring an exam from its authority's documents

`tools/exam_authoring` turns an exam's name into a `data.ts`-shaped `Exam` record read from
**that authority's own** pages and PDFs. It is a build-time tool, not part of the app; the
runtime is still five frontend files and `app.py`. See its README for the full contract.

```bash
python -m tools.exam_authoring "Civil Services"                  # list matches
python -m tools.exam_authoring "Civil Services Preliminary 2026" --pick 0 --emit out.ts
```

**Every field lands in one of four states, and the last two must never be merged.** `FOUND`
is sourced with document and page; `NEEDS_REVIEW` is read but unconfident and is emitted
`UNDER_VERIFICATION`; `NOT_PUBLISHED` means the authority genuinely publishes no such thing,
established from its own listing; `NOT_EXTRACTED` means the document was read but no pattern
matched — **a gap in the tool, not a fact about the authority**. Reporting the fourth as the
third would tell a candidate "UPSC publishes no answer key" when the truth is "our regex
missed it", which is the exact class of discrepancy this product exists to avoid. There is
no state for "guessed": an unsourced field is emitted as an empty array, and the UI already
renders honest empty states for those.

**Isolation is enforced before emission, not after.** `verify.py` refuses to emit when a run
read a URL outside the exam's own authority, or when the exam id is malformed. One record
holds one exam, adapters never import each other, and a mention of another authority inside
an extracted value is *reported* for a person to judge rather than silently stripped — a
state notice may legitimately cite a central rule.

**The UPSC adapter covers every UPSC exam, not just the CSE**, because the Commission
publishes the same two things for all of them: `/examinations/active-exams` links each exam
to `/examinations/<name>`, and that page is a label/value table plus a link to the notice
PDF. Verified on CSE (Prelims and Main), Engineering Services, Combined Medical Services and
Combined Defence Services; each produced a record that compiles against `Exam`.

**Checking the generated record against the real interface is part of the job, not optional.**
Typechecking the emitted file is what caught `ImportantDate.type` having no `TIER_1` or
`OTHER` member, and `PostRequirement.classification` being a required union. The second is
instructive: UPSC prints "Group 'A'" for most services but not for the IAS, IFS or IPS, and
those three being Group A is knowledge from outside the document — so the emitter writes the
posts whose Group is printed and **names the rest in the file header** for a person to
complete, rather than supplying the answer from memory.

**Extraction bugs found by checking output against the hand-authored UPSC record**, all of
which would otherwise have read as "the authority is silent":
- every date pattern required a `20xx` year, so a `19xx` birth year — the one place a 19xx
  year must appear — could never parse;
- PDFs wrap sentences mid-clause, so matching raw page text missed every multi-line rule;
  `pages_of()` normalises each page first and keeps the page number for the citation;
- a service name was matched as a run of non-bracket characters, which truncated
  "Indian Railway Management Service (Traffic), Group 'A'" to its first four words and
  collapsed the Traffic, Personnel and Accounts services into three identical entries. Items
  are now the text *between* list markers;
- the Group letter is wrapped in curly quotation marks in the PDFs, not ASCII apostrophes.

**Two rules from this repo are encoded in the pipeline.** A notice PDF is not the last word
on a date — the authority's examination page carries later changes, so dates come from the
page, rules from the PDF, and a disagreement is emitted as a `SUPERSEDED` date plus a
corrigendum. The pipeline reproduces the CSE 2026 24→27 February correction on its own. And
a scanned PDF is reported as unreadable rather than empty, because "we could not read it"
and "they published nothing" are different claims.

## Known issues

`npx tsc --noEmit` is **clean (0 errors)** — keep it that way; the build does not typecheck,
so run it yourself.

Remaining by design, not defects:

- **Chats are context-aware and deterministic first.** They read the thread, the selected
  exam and post, the profile and the stage, and answer from the register without any model call.
  The one exception is Ask GovOS AI for a question the register cannot place, which may go to Claude
  (see the Claude section above). When you add an intent, give it a `FACT_SUBJECTS` phrase too, or
  follow-ups after it will have nothing to inherit.
- **Authored data yes, invented personalisation no.** The register (dates, posts, syllabus,
  resources, question bank) is authored on purpose and carries provenance — that is the
  product. What must never be hardcoded is anything presented as *the candidate's*:
  - Daily study hours come from an input in the practice analysis
    (`storageService.getDailyStudyHours()`, null until they answer). The split across
    sections uses the Tier-1 marks from `exam.stages` and is boosted by the *share* of the
    candidate's weak topics in each section, capped at double — counting weak topics
    outright let one quant drill swallow three quarters of the day.
  - Weak-area cards state what was measured ("0 right, 0 wrong, 1 not attempted out of 1")
    and the topic's real weight from `exam.syllabus` (`weightagePercentage`, `avgQuestions`,
    `isHighYield`). They used to assert a cause GovOS cannot know ("prone to sign errors")
    and an invented weight ("3-4 Qs guaranteed in TCS exam pattern").
  - Nothing is ticked or done on the candidate's behalf: the exam page used to open with four SSC
    syllabus topics marked complete, and the home page had a "Behaviour Simulation Lab" whose buttons
    wrote made-up activity into the candidate's own history (which drives their recommendations). Both
    are gone, and `evidence_boundary_check.ts` scans for them.
  - A recommendation's percentage is shown only when the candidate's own activity points at the exam
    (`ExamRecommendation.fromActivity`). With nothing done yet every card read "0% activity match"; now they
    read "No activity yet" and the shortlist says there is nothing to rank by.
  - `getTargetPost()` returns `''` when the candidate has not chosen, never `post-aso-css`.
    Labels say "not chosen yet" and point at section 01; the statistics slice appears when
    the chosen post actually needs statistics, read from the post, not from its id.
  - The application simulator records real elapsed time and a score of passed checks over
    checks run; both were constants (120 seconds, 100 − 25 × mistakes). It is labelled as SSC
    application *practice* (it was "REAL SSC APPLICATION SIMULATOR"): nothing is sent to SSC, its file checks
    do not guarantee the portal accepts a file, its pre-filled candidate is marked as sample data, and the
    declaration is left for the candidate to tick (it was pre-ticked).
  - Counts inside answer text are placeholders (`{posts}`, `{resources}`, `{syllabus}`,
    `{exam}`) filled by `fillCounts()` from the register, so "25 verified links" cannot
    survive the library growing to 38.
- **Most "AI" features are deterministic local logic, on purpose.** `ResourceAIAssistant` is a ranked
  search (`rankResourcesForQuery`: `readNavigatorQuery` extracts a format — pdf / video /
  channel / portal / tool — plus subjects from its own word lists and topics via
  `parseTestRequest`, then scores every resource on title, author, tag, subject and blurb,
  keeps only results in the same league as the best, and shows nothing when nothing fits —
  it used to substring-match the whole sentence and dump the first three entries on a miss,
  with an invented 4.9/5 on every card). Terms are weighted by rarity — a word in one or two
  entries ("exemplar", "prs", "sansad") identifies the item, a word in half the library
  ("ncert", "ssc") barely narrows it — and an exact format match outranks a near one, so
  "english grammar video" returns the video above the channel; `AIAssistant` is an intent engine over `PLATFORM_MAP` + `SSC_CGL_EXAM`
  (`answerCandidateQuery`); the PracticeEngine chat is a written parser over
  `TOPIC_CATALOG`; the admin SHA-256 monitor and the PDF extraction sample are fixtures.
  None of these calls a model; the only Claude paths are the ones in the Claude section (Ask AI
  fallback, Claude-written practice panel, Trust Panel discovery/reading, builder verification, and an
  authority walk's opt-in `CLASSIFY_SOURCE` for links the rules could not read).
  Preserve the framing; don't wire anything else to Claude unasked, and never to format a value the
  register already holds.
  When you add a view or move a feature, update `PLATFORM_MAP` in the same edit — a stale
  map sends candidates to the wrong tab, which is worse than no answer.
- **The past-paper corpus is 35 templates** (see `data.ts` above). Custom tests are not
  limited to it — they generate per topic — but full shift papers still cycle these.
- **IBPS and APPSC Group-II datasets are thin** next to the authored exams, but the *features* now
  work for all five and the thin parts say precisely what is missing rather than showing an
  empty shell. Every exam has its own posts, dates, stages, syllabus, resources, FAQs,
  cutoffs, roadmap track and application guide; `officialLinks`, `eligibilityHighlights` and
  `admitCardDetails` are authored only for SSC and UPSC (the others fall back to the
  authority's own domain), and `examDayChecklist` / `resultNextSteps` are authored for none.

  **A shared workflow must take its labels from the exam, not from SSC.** Results & Next Steps
  offered every exam "Tier-1 Prelims, Tier-2 Mains, Skill Test, CKT" and a **Skill Test / DEST**
  tab — DEST is SSC CGL's Data Entry Speed Test, which IBPS and APPSC do not have. Stage names
  now come from `exam.stages` (`stageOneName` / `stageTwoName`) and the skill tab renders only
  where the record carries such a stage (`hasSkillStage`). The Admit Card badge was a binary, so
  an exam with no admit-card milestone was told "CITY INTIMATION RELEASED" while the same panel
  read "To be announced"; it has a third `hasAnnouncedDate` state. The Study Roadmap rendered
  "0 of 0 milestones" under two empty headings for exams whose track has no authored phases —
  the track is real and stays, and each empty panel names the missing piece. Corrigenda Log
  showed a bare heading for exams with none.

- **A bare `minmax(Npx, 1fr)` breaks phones.** A track with that floor cannot shrink below N, so
  SSC's Practice section pushed the page 22 px sideways at 375 px. All 43 inline grid tracks in
  `ui.tsx` use `minmax(min(Npx, 100%), 1fr)`, as `.grid-2`/`.grid-3` already did; desktop layout
  is unchanged. Write new grids that way.
- **YouTube's Atom feed refused this machine while UPSC's channels were added** (404/500 on
  known-good IDs too), so their upload shelves were not seen live; the ids are the channel
  pages' canonical ids and the library already tolerates a failed refresh.
- **Section 16 reads the candidate's result instead of asking them to classify themselves.**
  They type their Tier-1 marks and category, or upload the scorecard: `POST /api/results/parse`
  pulls the text out of a generated PDF with `zlib` and regexes — no OCR engine, no new
  dependency — and returns marks, category, roll number and any printed "qualified"
  declaration for the candidate to confirm. **The file is parsed in memory and never stored**,
  in line with the content policy. Text in SSC PDFs is laid out character by character, so
  every match tolerates spaces inside words (`_loose()`) and split digits are rejoined
  (`_join_numbers()`); a number found next to a "marks obtained" label is HIGH confidence, a
  bare decimal is LOW and is offered as a list to pick from. **A photo or a scanned PDF is
  read by OCR**: RapidOCR (ONNX models, `pip install rapidocr-onnxruntime`, no system binary)
  reads a JPEG/PNG directly, and pypdfium2 rasterises the first three pages of a PDF with no
  text layer at ~160 dpi first. Small photos are upscaled to 1400 px wide before recognition,
  and lines are re-ordered top-to-bottom, left-to-right so the same `_parse_scorecard` runs
  over both paths. The response carries `method: TEXT_LAYER | OCR`; an OCR read adds the note
  that a digit can be misread and the UI shows "Read from your scan by OCR — CHECK THE
  DIGITS". The four OCR libraries are optional (listed in `requirements.txt`): without them
  the route answers `OCR_NOT_INSTALLED` with the install hint and the candidate types the
  marks, so the app never depends on them to start. The marks
  are then compared against `cutoffsHistory` for that category and the **year is stated**,
  because this cycle's cutoff does not exist yet; a declaration printed on the scorecard
  outranks the comparison — but only while the marks are the ones it was read with. The
  declaration is stored on the applied entry, not held in the live parse result, so typing a
  different number over an upload drops it; keeping it there once let an old "qualified"
  override 120 typed marks. The panels state their basis rather than asserting a result:
  the Tier-2 panel reads "your scorecard says you are through", "on last year's bar, X
  clears Tier-1", or "the Tier-2 plan, if you are shortlisted" when opened by hand.
- **Section 15** uses component-local content. `ExamDayChecklistItem` and
  `ResultNextStepStage` exist on `Exam` as optional fields for when per-exam data is
  authored; until then the generic CBT content shows for every exam.
- **SSC CGL 2026 is read from SSC's own documents (candidate-truth audit, 2026-09-29).** Every
  provenance in the record quotes the document and page it cites, built with `sscNotice()` /
  `sscDocument()` at the top of the SSC block; `sscReplaced(newer, older)` links a later SSC
  statement to the one it replaced, so the Evidence panel shows both. The sources: the Notice of
  Examination (21.05.2026, 132 pp.), the re-opening notice (23.06.2026: close 25.06, fee 26.06,
  correction 01-03.07.2026), the schedule notice (12.09.2026: Tier-I 30.09-30.10.2026, superseded by the answer-key
  write-up of 04.11.2026, "conducted ... from 30.09.2026 to 28.10.2026" — read 2026-12-05; SSC posted no rescheduling
  notice, so the held dates are the record's Tier-I and the schedule stays as SUPERSEDED), the city /
  admission-certificate notice (21.09.2026: a release *rule*, 2/3 days before each candidate's own
  date, no date), the tentative vacancy list (24.09.2026: 10,731 in 59 rows, reconciled to its
  printed total), and the CGLE 2025 result write-up, its corrigendum (14.01.2026) and the FRTA
  write-up for cut-offs. The record used to carry a 10-08-2026 notification, a 27-09-2026 close,
  two corrigenda SSC never issued, 17,727 vacancies, an 18-10-2026 admit card and exact Tier-I/II
  dates, all cited to a "Gazette Notification.pdf" at the homepage; 2022-2024 cut-offs cited to a
  2026 notice that prints none; and twelve template-cycled practice papers titled as SSC shifts
  under "Cryptographically Verified with RTI Shift Keys". All of that is gone. **When SSC publishes
  a later notice, read it and record it as a revision; the brief's own values can be out of date
  too** (the audit brief said "Aug-Sep 2026" and "~12,256"; SSC had since published both changes).
- **A date printed without a day or as a range is shown as printed.** `ImportantDate.displayWhen`
  ("May/June 2024", "30-09-2026 to 30-10-2026") is what the tiles, timeline, calendar and chat
  show (`shownWhen()` in `ui.tsx`); `dateTimeStr` then holds the range's last day, only for
  ordering, and is never counted down to. TGPSC's header used to show "2024-06-01" for "May/June".
- **TGPSC's registry record was corrected at data level (v13), not rebuilt.** 145 citation pages
  were moved to the page their excerpt is printed on (syllabus in document order from p.27), plus
  the 5:00 PM close, the edit-window opening, the held Mains range superseding the tentative one,
  certificate verification and medical board no longer typed INTERVIEW, the OTR portal read from
  the Commission's own home page, and the notice's own clauses for General English minimum marks,
  fee mode/refund/04-2022, PH exemption, 95% local reservation, centres and the 16.6 gadget ban.
  The builder's readers do not track pages, so **a rebuild of TGPSC from source would bring the
  page errors back**, and the corrections would have to be applied again to the new record.
- **Government hosts are intermittent from Indian networks; links must open for the candidate.**
  `ncert.nic.in` timed out in the user's own browser (ERR_CONNECTION_TIMED_OUT) even though it
  answered from a server-side crawler, so every NCERT link now points at a host that answers: the question
  sources and the Exemplar entry use a copy on the Internet Archive
  (`archive.org/download/ncert-jeep2/jeepNNN.pdf`, identical file codes) — **not NCERT's own upload**, as this file
  used to say: its "creator: NCERT" is only the author field, and the uploader is an anonymous account
  (patron-library-collection, June 2021, pre-2023 editions; found 2026-10-06). They should move to NCERT's books on
  DIKSHA; until then they are third-party mirrors. The textbook-portal entry uses DIKSHA (`diksha.gov.in/ncert`,
  Ministry of Education). Census likewise links to the data.gov.in census catalogue with
  censusindia.gov.in named as canonical. `egazette.gov.in` occasionally exceeds the checker's
  10 s timeout but answers in under a second on retry, so it stays. Rule going forward: a link
  that fails from the candidate's network is replaced or removed, never kept on the strength
  of working elsewhere. The UI marks anything it cannot reach amber "open to confirm", never
  red; red is reserved for a real HTTP error on GET.
