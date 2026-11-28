# Plan: restructure the notes repo for multiple courses

Status: **S0–S2 and the blog side of S1/S3 applied in the working trees (2026-11-28); nothing committed or pushed.**
ML is a placeholder only (`courses/ml/README.md`, `"status": "soon"`), so S4 (ML lesson routes), S5 and S6 are
deferred until the ML course is designed. Remaining steps are under "Cutover checklist" at the end.

## Decisions (signed off)

| # | Decision | Choice |
|---|---|---|
| 1 | Layout | Every course under `courses/<id>/`; AI moves to `courses/ai/` with `git mv` |
| 2 | Scope | Generic for N courses: AI live now, ML next, SD (system design) later |
| 3 | Content branch | `main` becomes the content branch; the blog clones `main`; `claude_notes` retires |
| 4 | Old notes | The old `data/` notes on `main` stay where they are, untouched |
| 5 | ML course design | **Deferred.** Default starting point is the blog's card: 50 days, 5 phases, "maths kept friendly" |

## Facts this plan rests on

**The site (`../ai-blog`, Next.js)**
- At build time, `scripts/sync-content.sh` clones `akashnotes@claude_notes` into `./content/`. Locally, `CONTENT_PATH` in `.env.local` points at a folder instead.
- `lib/content.ts` reads `Phase_*/Day_*`, `index.md` and `Appendix_Primers/` at the content root. It handles exactly one course.
- `lib/content-links.ts` rewrites relative lesson links into `/100-days-ai/...` (`COURSE_HREF` is hardcoded).
- Lesson URLs take their slug from the day's folder name, not its path, so moving the AI course into a subfolder changes no public URL.
- `lib/tracks.ts` knows the codes `AI | ML | SD`. The AI card comes from content; the ML and SD cards come from `site-content/tracks/*.md`, hand-written "coming soon" manifests.
- Progress is stored per track in the browser (`localStorage["akn:v1"]`), so two courses can use the same slug without clashing.
- The old `data/` notes on `main` aren't read anywhere in the blog.
- Existing bug: local-mode sync copies only `Phase_*` and `index.md`, not `Appendix_Primers/`.

**The notes repo**
- `main` and `claude_notes` have **no common ancestor**. `main` holds only `.gitignore` and `data/` (14 commits); `claude_notes` holds the v2 course.
- Lessons link to each other with relative `../../` paths and never link to root files, so moving the whole tree keeps every link valid.
- Lesson code finds the dataset through `ORBIT_DATA`, defaulting to `datasets/orbit` relative to the working directory.
- Root-layout assumptions to fix:
  - every tool in `tools/` (`ROOT`, `Phase_*` globs, `tools/day_map.json`, `datasets/orbit`, the obsolete `v2/` staging fallback)
  - `.github/workflows/check-lessons.yml`
  - the three files in `.claude/workflows/*.js`
  - `CLAUDE.md`
  - the stale `v2/...` path line in `STYLE_GUIDE.md` §2

## Target layout (notes repo, `main`)

```
README.md                 what the repo is; a list of courses
courses.json              the manifest the blog reads (below)
CLAUDE.md                 repo-wide rules; each course adds its own CLAUDE.md
courses/
  ai/                     the current course, moved as-is
    CLAUDE.md index.md SYLLABUS.md STYLE_GUIDE.md REFERENCE.md GLOSSARY.md
    DATASET_SPEC.md CHANGELOG.md day_map.json
    Phase_*/Day_*/  Appendix_Primers/  datasets/orbit/  docs/
  ml/                     created later, with the same skeleton
  sd/                     later
tools/                    one copy; each tool takes --course <id>|all
archive/v1/               unchanged
data/                     old notes, untouched (decision 4)
```

`courses.json`, one entry per course:
```json
[{ "id": "ai", "code": "AI", "title": "AI Engineering", "root": "courses/ai",
   "href": "/100-days-ai", "status": "live" },
 { "id": "ml", "code": "ML", "title": "Machine Learning", "root": "courses/ml",
   "href": "/ml", "status": "soon", "days": 50, "opens": "2027", "phases": [ ... ] }]
```
A course is live once its `root` has lessons. The hand-written blog cards in `site-content/tracks/` move into this file.

Root clutter goes into `courses/ai/docs/history/` or gets deleted, **with your OK, item by item**:
- `ANALYSIS_REPORT.md`, `CURRICULUM_REPORT.md`, `IMPROVEMENT_PLAN.md`, `TRACK6_REPURPOSE_SPECS.md`
- the `.analysis_*`, `.apply_*` and `.batch5_*` JSON files
- `RESTRUCTURE_PROMPT.md`, `temp.py`

## Stages

Each stage ends with a check. Nothing is committed or pushed until you ask.

**S0 · Baseline (notes + blog).** Record, per lesson:
- notes repo: `lesson_check --budget`, `course_qa` and `run_scripts` results
- blog: the list of built routes, the sitemap and the search index

**S1 · Blog reads both layouts (blog repo, ships first).**
- `lib/content.ts` takes a course root. When `courses.json` exists it uses that; otherwise it falls back to today's root layout.
- `lib/content-links.ts` takes a URL base per course instead of `COURSE_HREF`.
- `lib/tracks.ts` builds its cards from `courses.json`, with the old manifests as fallback.
- Fix local-mode `sync-content.sh` so it copies the whole tree.
- *Check:* against today's content, every built route, the sitemap and the search index are identical to S0.

**S2 · Move the AI course (notes, new branch off `claude_notes`).**
- `git mv` the course into `courses/ai/`, rename `SYLLABUS_V2.md` → `SYLLABUS.md`, add `courses.json`.
- Make the tools course-aware and remove the `v2/` staging fallback. CI runs once per course listed in `courses.json`, and the `.claude/workflows` paths get updated.
- Split `CLAUDE.md`: repo-wide rules stay at the root; AI-specific rules move to `courses/ai/CLAUDE.md`. The "low ML ceiling" invariant applies to AI only.
- Lesson text: Day 2 setup and anything describing where to run code says to work from `courses/ai/` (so `ORBIT_DATA`'s default still resolves).
- *Check:* every gate result matches S0 exactly. The blog, built against this branch, matches S0 exactly.

**S3 · Make `main` the content branch.**
- Merge the S2 branch into `main` with `--allow-unrelated-histories`. `data/` and `courses/` don't overlap; only `.gitignore` conflicts, and the fix is to combine both files.
- Switch `sync-content.sh` to `--branch main`.
- *Order:* merge to `main` first, then deploy the blog change, then retire `claude_notes` (keep it on the remote until the first deploy from `main` is verified).
- *Check:* a production deploy from `main` matches S0.

**S4 · Blog routes for additional courses.**
- Generalize the `100-days-ai/{day,phase,primer}` pages into shared components, then add `/ml/...` (and later `/sd/...`) routes.
- Search and the sitemap cover all live courses. A course without lessons keeps its "coming soon" page.
- Remove the old single-layout fallback from S1.
- *Check:* AI is unchanged; a two-lesson ML test fixture renders, links and appears in search.

**S5 · ML course skeleton (once the design is settled).**
- Create `courses/ml/`: `SYLLABUS.md`, `STYLE_GUIDE.md` (which inherits the shared rules and sets its own math ceiling), `REFERENCE.md` with verified library versions, a dataset spec and `day_map.json`.
- No lessons get written before the syllabus is signed off.

**S6 · Cross-links between courses.**
- In the AI course: D1 ("AI engineer vs ML engineer") and primers A06, A11a, A11b and A12 point to the matching ML days.
- The ML course's last day leads into AI Day 1.
- Cross-course links use a stable form, `../../../ml/...` resolved by `course_qa`, which learns to check links between courses.

## Risks

| Risk | Mitigation |
|---|---|
| The blog deploys the new layout before it can read it, leaving the AI course empty | S1 ships first and reads both layouts; S3 changes the branch only after S2 is verified |
| Public lesson URLs change | They don't: slugs come from folder names. S1/S2 checks compare the full route list |
| Two courses produce the same `script_id` (`day_001_...`) | `run_scripts` extracts into `out/<course>/`; ML ids get an `ml_` prefix (decide in S5) |
| Learners' existing clones and run paths break | Day 2 and the README say `cd courses/ai`; `ORBIT_DATA` keeps working when set explicitly |
| Merging unrelated histories muddles `main`'s log | A single, clearly labelled merge commit; the backup branch stays local |
| AI rules (low ML ceiling, OpenAI-only) leak into ML | Split `CLAUDE.md` and style guide into shared and per-course parts (S2) |

## Still open (design of the ML course; decide before S5)

1. Format: the same day-based contract (~2 h lessons, runnable `script_id` code, checks)?
2. Audience and math ceiling: SWEs with intuition first, or a full ML-engineer track?
3. Length and phases: keep the blog's 50 days / 5 phases, or redesign?
4. Project thread and dataset: a product built across releases like Atlas? A new synthetic dataset, or real public data?
5. Relationship to the AI course: prequel (ML → AI), parallel, or independent?
6. Shared primers: move the ML-ish AI primers (A06, A11a, A11b, A12) into a shared folder, or keep them per course?
7. Stack: scikit-learn + PyTorch? Which versions get pinned in `REFERENCE.md`?

## Cutover checklist (what's left; needs git writes, so it waits for you)

1. **Notes repo:** commit the restructure on `claude_notes`, then merge it into `main`:
   `git checkout -b main notes/main && git merge --allow-unrelated-histories claude_notes`
   (only `.gitignore` conflicts: keep both files' lines). Push `main`.
2. **Blog repo:** commit and deploy the content-layer change. Its build clones `main` by default
   (`NOTES_BRANCH` overrides it), and fails rather than deploying a live course with no lessons.
   Order matters: push notes `main` (step 1) **before** the blog deploys, or the build fails on the old `main`.
3. After the first deploy from `main` is verified, retire `claude_notes` on the remote.
4. Later, when ML lessons exist: add its `day_map.json` and docs, add `/ml/day|phase|primer` routes in the
   blog (reuse the `100-days-ai` pages with `course="ml"`), then flip `"status": "live"`.
