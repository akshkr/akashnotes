# akashnotes: course content

The Markdown courses behind the akashnotes site. The site (a separate Next.js repo) clones this
repo's `main` branch at build time and renders every course listed in [`courses.json`](courses.json).

| Course | Folder | Status | Start here |
|---|---|---|---|
| AI Engineering: 100 days from software engineer to AI engineer | [`courses/ai/`](courses/ai/) | live | [Course index](courses/ai/index.md) |
| Machine Learning: 50 days, from first model to production | [`courses/ml/`](courses/ml/) | live | [Course index](courses/ml/index.md) |

## Running a lesson's code

Each lesson's Python blocks run as scripts. To check one from a clone of this repo:

```bash
python3 tools/run_scripts.py courses/ai/Phase_0_Start_Here/Day_002_setup_first_call/setup_first_call.md
```

The AI course's lessons read the Orbit dataset from `ORBIT_DATA`. In your own project, copy
`courses/ai/datasets/orbit/` next to your code, or point `ORBIT_DATA` at it.

## Checks

```bash
python3 tools/lesson_check.py . --budget   # every lesson in every course
python3 tools/course_qa.py                 # links, What's Next chain, prerequisites
```

Contributor and assistant rules: [`CLAUDE.md`](CLAUDE.md), plus each course's own `CLAUDE.md`.
