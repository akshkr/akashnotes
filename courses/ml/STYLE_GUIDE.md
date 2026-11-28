# STYLE_GUIDE: the ML course's rules

Every ML lesson follows the site-wide **[lesson standard](../../docs/LESSON_STANDARD.md)**: the format (§2),
voice (§3), math (§4), code (§5), playgrounds (§6), charts (§7) and workflow (§9). Read it first. This file adds
only what's specific to the ML course. If the two ever disagree, the standard wins; fix this file.

Also see `SYLLABUS.md` (each day's main idea, worked number and stop line), `REFERENCE.md` (pinned versions,
verified APIs and defaults, dataset facts) and `day_map.json` (paths and slugs).

## 1. Paths and data

- **Lesson:** `courses/ml/<phase_dir>/<folder>/<slug>.md` (from `day_map.json`); charts in its `figures/`.
- **Data:** read from `DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))`; the tools point `ML_DATA` at
  `courses/ml/datasets/`. Tiny examples may generate their data inline with a fixed seed.
- **Credit:** a lesson that uses a dataset ends `## Next` with the line from that dataset's `ATTRIBUTION.md`,
  e.g. `Data: Bike Sharing Dataset (UCI), CC BY 4.0; cite Fanaee-T & Gama (2013).`
- **Compute:** CPU only, under 2 minutes per script; nothing needs a GPU.

## 2. Banned in code (the checker enforces these)

| Don't | Do |
|---|---|
| `mean_squared_error(…, squared=False)` | `root_mean_squared_error` |
| `OneHotEncoder(sparse=…)` | `sparse_output=…` |
| `LogisticRegression(multi_class=…)` | nothing: multinomial is automatic |
| `LogisticRegression(penalty=…)` | `l1_ratio` + `C` (penalty is deprecated since 1.8) |
| `inplace=True`, chained assignment `df["a"][i] = …` | reassign; `df.loc[i, "a"] = …` (pandas 3) |
| `matplotlib.use(…)` | nothing: the checks set `MPLBACKEND` |
| `torchvision … pretrained=True` | `weights=<Model>_Weights.DEFAULT` (⚠ verify when Phase 4 is written) |
| Pydantic `@validator`, FastAPI `@app.on_event` | `@field_validator`, lifespan |

## 3. Playgrounds available

The catalogue and settings are in the standard §6: `line-fit`, `sigmoid`, `backprop` and `quiz`. A day whose
idea needs a different widget (e.g. k-means steps, a decision-tree split, a convolution) gets one built first;
see "Adding a playground" there. Until it exists, the writer describes the widget it needs in their report.

## 4. Links

- Relative links only, inside `courses/ml/`. **No links to the AI course.**
- Link an earlier day the first time you rely on it, and the next day in `## Next`.
- Cross-phase links go through the phase folder: `../../Phase_2_Supervised_and_Unsupervised_Learning/Day_009_…/….md`.

## 5. Owned topics (teach once; later days link back)

| Topic | Owner |
|---|---|
| Train/test split, leakage, time-ordered split | D06 |
| Gradient descent; feature scaling | D09 |
| k-fold cross-validation | D10 |
| `Pipeline`; choosing a hyperparameter by CV | D11 |
| Threshold tuning; precision/recall | D13 |
| Imputation, one-hot encoding, `ColumnTransformer` | D14 |
| TF-IDF text features | D20 |
| Early stopping | D25 |
| Random search and successive halving | D27 |
| The PyTorch training loop | D32 |
| Softmax and cross-entropy | D33 |
| Image augmentation | D37 |
| Model serialization | D46 |
| Naive Bayes; Bayes' rule | D21 |
| Experiment tracking (MLflow) | D44 |

## 6. Gates

The standard's §9 commands, with `--course=ml` for `course_qa.py`. Preview the lesson in the site with
`PREVIEW_COURSES=ml` and try its playgrounds before sign-off.
