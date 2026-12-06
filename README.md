# GovOS — India's exam and career navigation platform

GovOS turns scattered Indian government recruitment and entrance-exam notifications into one clear journey per
exam: eligibility, dates, the exam pattern, syllabus, how to apply, admit cards, results and what to do next.

**Every fact is cited to the authority's own document.** Each date, vacancy figure, fee or rule has an *Evidence*
button showing the official document, the page and the exact words it was read from. When an authority changes
something, the old value stays visible, struck through, beside the corrigendum that replaced it. When GovOS
doesn't know something, it says so instead of guessing.

## Exams it holds

| Exam | Authority | Read from its documents on |
|---|---|---|
| SSC CGL 2026 (`exam-ssc-cgl-2026`) | Staff Selection Commission | 2026-09-29 (Tier-I held dates 2026-12-05) |
| UPSC Civil Services 2026 (`exam-upsc-cse-2026`) | Union Public Service Commission | 2026-09-12 (links re-pointed 2026-12-03) |
| IBPS PO, CRP PO/MT-XVI (`exam-ibps-po-2026`) | Institute of Banking Personnel Selection | 2026-12-04 |
| APPSC Group-I 2026 (`exam-appsc-group1-2026`) | Andhra Pradesh Public Service Commission | 2026-10-07 (extension 2026-12-05) |
| APPSC Group-II 2026 (`exam-appsc-group2-2026`) | Andhra Pradesh Public Service Commission | 2026-12-04 |
| Special TG TET 2026-II (`exam-tgtet-inservice-2026-ii`) | School Education Department, Telangana | 2026-10-06 (links re-pointed 2026-12-05) |
| JEE (Main) 2026 (`exam-jee-main-2026`) | National Testing Agency | 2026-10-06 |
| JEE (Main) 2027 (`exam-jee-main-2027`) | National Testing Agency | 2026-12-04 |

TGPSC Group-I 02/2024 is a machine-read exam, stored in the database and added at run time. Authorities keep
publishing, so a record is current as of its read date. `docs/DESIGN.md` records what each one was read from.

## Running it

You need Python 3.12+ and Node.js 20+.

```bash
pip install -r requirements.txt     # Flask; the OCR libraries are optional
npm ci                              # exact versions from package-lock.json, built for this machine's OS

# development: two servers
python app.py                       # API on http://localhost:5000
npm run dev                         # app on http://localhost:3000 (proxies /api to :5000)

# production: one server
npm run build                       # type-checks, then builds dist/index.html, one self-contained file
python app.py                       # serves the app and the API on :5000 (PORT to change)
```

`node_modules` holds binaries for the OS it was installed on (esbuild, Rollup), so never copy it between machines:
run `npm ci` on each one.

To share the source, make the archive from git rather than zipping the folder:

```bash
git archive --format=zip --output govos-source.zip HEAD
```

It holds only tracked files, so `.env`, `node_modules`, `dist`, `.exam_cache`, `.exam_staging`, Python and pytest
caches, scratch logs and `.claude/worktrees` stay out, and `.gitattributes` leaves out `govos.db` (the live
database, with candidate data). Zipping the folder by hand includes all of them.

While `app.py` runs, an hourly background loop refreshes SSC's and UPSC's notice boards, YouTube channel uploads
and link health. Nothing refreshes while it is stopped.

Optional settings go in `.env` (see `.env.example`). `GOVOS_CLAUDE_ENABLED=1` turns on the Claude-assisted features
(Ask AI's fallback, source research), which use the Claude CLI installed and signed in on the same machine. GovOS
holds no API keys.

## Checks

```bash
npx tsc --noEmit                    # type check on its own (npm run build runs it first too)
npm run check:frontend              # headless checks of the frontend's rules
python -m pytest tools test_*.py -q # backend suite (never calls the real Claude CLI)
```

## How it's built

| Part | Where |
|---|---|
| Frontend (React, one page, no router) | `src/main.tsx`, `src/ui.tsx`, `src/services.ts`, `src/types.ts`, `index.html` |
| The exam register — all exam data | `src/data.ts` |
| Backend (Flask + SQLite) | `app.py`, `govos.db` |
| Claude integration | `tools/claude_cli/` |
| Reading authorities' documents (build time) | `tools/exam_builder/`, `tools/exam_authoring/` |
| Frontend checks | `tools/frontend_checks/` |
| Project guide generator | `tools/docs/` |

## Documentation

| For | Read |
|---|---|
| A plain-language tour of every screen and mechanism, generated from the code | `docs/GovOS_Guide.html` (open in a browser) |
| The full design record: why each part works as it does | `docs/DESIGN.md` |
| How a fact travels from an authority to the screen | `PIPELINE.md` |
| The Claude integration | `CLAUDE_CLI_INTEGRATION.md` |
| Rules for anyone (or any coding agent) changing the code | `AGENTS.md` |
| Adding or updating an exam | `.claude/skills/govos-exam-records/SKILL.md` |

## Contributing

GovOS stores no study material: the Resource Library links to the publishers' own servers. Data changes are
read from the authority's own documents and cited. A change to how something works is a rule for every exam,
never a special case for one. `AGENTS.md` lists the rules and the checks a change has to pass.
