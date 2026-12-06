# GovOS — agent guide

GovOS turns Indian government exam notifications into a verified, personalised exam journey. **Every fact a
candidate sees is cited to the authority's own document, with the page and the words quoted.** That provenance
chain is the product; protect it above everything else.

This file is loaded into every session, so it holds only what must be true on every change. Detail lives in:

| Need | Read |
|---|---|
| Why the code is the way it is (every subsystem, every past defect) | `docs/DESIGN.md` — search it, don't read it whole |
| Authoring, updating or auditing an exam record | the skill `.claude/skills/govos-exam-records/SKILL.md` |
| How a fact flows from authority to screen | `PIPELINE.md` |
| The Claude integration (gateway, jobs, security) | `CLAUDE_CLI_INTEGRATION.md` |
| A plain-language tour, generated from the code | `docs/GovOS_Guide.html` |
| What the project is, for people | `README.md` |

## Layout

| Path | What |
|---|---|
| `src/types.ts` | every interface; `DataProvenance` is the core one |
| `src/data.ts` | the exam register (`ALL_EXAMS`) and resource libraries — data only |
| `src/services.ts` | storage (localStorage first, SQLite copy), eligibility engine, every `fetch('/api/…')` |
| `src/ui.tsx` | every component; `src/main.tsx` the shell (no router; `navigate()` is the one entry point) |
| `index.html` | the HTML shell and all CSS |
| `app.py` | Flask API, SQLite schema, live feeds, link health, research pipeline |
| `tools/claude_cli/` | the only Claude integration |
| `tools/exam_builder/`, `tools/exam_authoring/` | build-time readers of authorities' documents |
| `tools/frontend_checks/` | headless checks of the frontend (`npm run check:frontend`) |
| `tools/docs/` | the guide generator, its hand-written text and `plain.json` |

## Commands

```bash
npm run dev                         # Vite on :3000, proxies /api to :5000
python app.py                       # API + built frontend on :5000
npm run build                       # tsc, then dist/index.html (runs export:authored and docs first)
npx tsc --noEmit                    # type check — npm run build runs it first; must stay clean
npm run check:frontend              # headless frontend checks
python -m pytest tools test_*.py -q # backend suite; never starts the real Claude CLI
npm run export:authored             # exam_data/authored_exams.json from src/data.ts
npm run docs                        # regenerate docs/GovOS_Guide.html
python tools/docs/build_guide.py --stale   # guide explanations out of date with the code
```

## Rules that never bend

1. **Nothing stronger than the evidence.** Every value cites its document, page/clause and the exact words
   (`DataProvenance`). Nothing is filled in, guessed, rounded or carried over from another exam or cycle. A
   value its quote doesn't contain is shown as unverified; the exam badge counts what is actually verified.
2. **Absence is a claim.** `NOT_PUBLISHED` (the authority published none, shown by its own material) and
   `NOT_EXTRACTED` / a failed fetch (GovOS couldn't read it) are never merged. A failed read is never "nothing new".
3. **Later official statements supersede; they never overwrite.** Record a corrigendum and keep the replaced
   value (`SUPERSEDED`, `supersedes`/`supersededBy`). For dates that can move, the authority's own exam page or
   listing outranks the notice PDF.
4. **Officiality is ownership**, not a domain suffix or a link from an official page. Coaching and third-party
   content is labelled as such and never counted as official.
5. **Adding an exam is adding data, never a branch.** No `if (exam.id === …)`, no authority name in shared
   code. A generic rule is proved on the synthetic exam in `tools/frontend_checks/future_exam_check.ts`.
6. **No exam inherits another's content** — questions, pattern, marking, labels, history. Practice engines are
   registered by exam id in `PRACTICE_ENGINES`; there is no default and no fallback.
7. **Link, don't store.** No study material in the repo. A link counts only if it opens from the user's network;
   a dead one is replaced or removed, never kept.
8. **Claude is machinery, never the authority.** Every call goes through `ClaudeGateway.run`; output is
   schema-checked and every quote re-found in text GovOS fetched itself; slow work is a job. Tests use
   `tools/claude_cli/testing.py` fakes, never the real CLI.
9. **No candidate's personal data** (names, roll/registration numbers, marks) is ever transcribed from a result.
10. **Do not modify or commit `govos.db`.** Importing `app.py` runs `init_database()` on it: verify against a
    scratch copy. Never read, print or commit `.env`.

## Definition of done

- `npx tsc --noEmit` clean, `npm run check:frontend` passes, `python -m pytest tools test_*.py -q` passes.
- Something visible was checked in the built app (on a scratch copy of the database).
- `python tools/docs/build_guide.py --stale` is empty: rewrite the listed entries in `tools/docs/plain.json`
  (drop their `hash`), then `--stamp`. Edit `tools/docs/guide_text.py` when a described flow changes.
- `docs/DESIGN.md` updated in the section the change touches; this file, `README.md` and the skill updated if
  what they state changed (`tools/docs/test_agent_docs.py` holds them to the code).

## The exam register

`ALL_EXAMS` in `src/data.ts`, each authored from the authority's own documents (read date in brackets):

| id | exam | authority |
|---|---|---|
| `exam-ssc-cgl-2026` | SSC CGL 2026 (2026-09-29; Tier-I held dates 2026-12-05) | Staff Selection Commission |
| `exam-upsc-cse-2026` | UPSC Civil Services 2026 (2026-09-12; links re-pointed 2026-12-03) | Union Public Service Commission |
| `exam-ibps-po-2026` | IBPS PO, CRP PO/MT-XVI (2026-12-04) | Institute of Banking Personnel Selection |
| `exam-appsc-group1-2026` | APPSC Group-I, Notification 07/2026 (2026-10-07; extension 2026-12-05) | Andhra Pradesh PSC |
| `exam-appsc-group2-2026` | APPSC Group-II, Notification 37/2026 (2026-12-04) | Andhra Pradesh PSC |
| `exam-tgtet-inservice-2026-ii` | Special TG TET 2026-II, in-service teachers (2026-10-06; links re-pointed 2026-12-05) | School Education Dept, Telangana |
| `exam-jee-main-2026` | JEE (Main) 2026 (2026-10-06) | National Testing Agency |
| `exam-jee-main-2027` | JEE (Main) 2027 (2026-12-04) | National Testing Agency |

Machine-built exams live in `govos.db`'s `exam_registry` (TGPSC Group-I 02/2024) and join the register at run time.
Records go stale as authorities publish: before trusting one, check its authority (the skill says how).

## Traps that cost time before

- The Bash tool runs Git Bash: a quoted heredoc still mangles backslashes. Write patch scripts with the Write tool.
- Windows `curl` needs `--ssl-no-revoke` for some government hosts; many hosts are intermittent — retry before
  calling a link dead.
- Frontend checks are bundled with esbuild (`tools/frontend_checks/run.mjs`); a one-off probe can be bundled the same way.
- A subagent's worktree is cut from `main`, not the current branch: integrate its diff, don't merge its branch blindly.
