# CLAUDE.md: Working on this repository

This orients Claude (and any AI assistant) to what this repo is, how it's laid out, and the rules
for editing it. Read it before making changes. Each course has its own `CLAUDE.md` with its
course-specific rules (audience, providers, lesson contract): read that one too before you touch the
course.

## 1. What this is
This repo is the **content for the akashnotes site**: several courses, written as Markdown lessons,
plus the small `tools/` that verify them. It is content only.

- The site is the separate `ai-blog` repo (Next.js). At build time it clones this repo's **`main`**
  branch, reads `courses.json`, and renders each course's folder. Mermaid becomes diagrams; Python
  blocks are syntax-highlighted and extracted and executed.
- `courses.json` is the contract with the site. Each entry has an `id` (also the folder name under
  `courses/`), a track `code` (`AI`, `ML`, `SD`), a `title`, its `root` folder, the site `href`, and a
  `status`: `live` (has lessons) or `soon` (placeholder; the site shows a "coming soon" card).
- Lesson URLs on the site come from the day folder names (`Day_028_rag_pipeline` →
  `/100-days-ai/day/day-028-rag-pipeline`), not from the folder's path.

| Course | Folder | Status | Rules |
|---|---|---|---|
| AI Engineering (100 days) | `courses/ai/` | live | `courses/ai/CLAUDE.md` |
| Machine Learning (50 days) | `courses/ml/` | live | `courses/ml/CLAUDE.md` |

## 2. Repository map
```
courses.json        the course list the site reads (see §1)
README.md           what the repo is; the course list
courses/<id>/       one folder per course: index.md, SYLLABUS.md, STYLE_GUIDE.md, REFERENCE.md,
                    GLOSSARY.md, CHANGELOG.md, day_map.json, Phase_*/Day_*/, Appendix_Primers/, datasets/
tools/              shared by every course: lesson_check.py, run_scripts.py, course_qa.py,
                    build_index.py, check_snippets.py, courses.py (reads courses.json)
docs/               LESSON_STANDARD.md (how every lesson is written, site-wide), MULTI_COURSE_PLAN.md
archive/v1/         the AI course's previous (v1) version, kept for reference; never edited or checked
data/               (on main only) the older ML / deep-learning notes, kept as they were; the site doesn't read them
.restructure/       scratch from the AI v2 rewrite (gitignored); not course content
```

## 3. Inside a course
**Lessons follow the site-wide [lesson standard](docs/LESSON_STANDARD.md)** (format, voice, playgrounds, site
features, workflow). The ML course is on it; new courses start on it; the AI course's 100 lessons are on it on the `ai-v3` branch
(its own structure, §2.2; the v2 lessons stay on `main` until the one cut-over).

Every course folder follows the same shape, so the tools and the site treat them alike:
- Lessons live at `Phase_<N>_<Name>/Day_<NNN>_<slug>/<slug>.md`; primers at `Appendix_Primers/A<NN>_<slug>.md`.
- Lessons link to each other with **relative paths** that stay inside the course folder.
- `day_map.json` lists every day (`day`, `phase`, `phase_dir`, `slug`, `folder`, `path` relative to the
  course folder, `script_id_prefix`). `index.md` is generated from `SYLLABUS.md` + `day_map.json`.
- Python blocks follow the `script_id` model in the course's `CLAUDE.md`; `run_scripts.py` extracts
  each course into its own folder, so two courses can both have a `day_001_…` id.
- A course's datasets live in its own `datasets/`; `run_scripts.py` points the course's data env var
  (`ORBIT_DATA` for AI) at it.

## 4. Gates (CI runs these for every course)
```bash
python3 tools/lesson_check.py . --budget          # every lesson in every course (archive/ is skipped)
python3 tools/lesson_check.py <file> --mermaid    # render every diagram (needs mmdc)
python3 tools/run_scripts.py <file>               # extract + run a lesson's scripts
python3 tools/course_qa.py                        # every live course; --course=<id> for one
python3 tools/check_snippets.py                   # every live course; --course=<id> for one
python3 tools/build_index.py --course=<id>        # regenerate a course's index.md after a syllabus change
python3 tools/releases.py check                   # capstone release folders (courses/<id>/releases/)
```

## 5. Adding a course
1. Create `courses/<id>/` with at least a `README.md`, and add the entry to `courses.json` with
   `"status": "soon"`.
2. Write its `CLAUDE.md`, `SYLLABUS.md`, `STYLE_GUIDE.md`, `REFERENCE.md` and `day_map.json` before any lesson.
3. Flip it to `"live"` only when its lessons exist **and** the site has routes for its `href`
   (today only the AI course has lesson pages in `ai-blog`). The site's build fails if a live course
   has no `Phase_*` folders.

## 6. Rules
**Do:**
- Keep each course self-contained: no lesson links into another course's folder yet (the site
  doesn't resolve cross-course links).
- Keep code runnable and current; follow the course's `CLAUDE.md`.
- Surface anomalies instead of silently proceeding.

**Don't** (without explicit owner approval):
- Rename or move a course folder, change a course's `href`, or rename day folders: the site's URLs
  and learners' saved progress depend on them.
- Commit or push unless asked.
