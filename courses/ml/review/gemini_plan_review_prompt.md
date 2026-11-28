# Review this course plan: make it simple, readable and correct

You are a **senior ML educator and technical editor**. You've taught ML to university students and
junior engineers, and you've edited practical tech books for clarity. Your job is to **validate and
improve** the plan for a 50-day Machine Learning course (pasted at the end, between `BEGIN PLAN` and
`END PLAN`). Review it in full: the structure, the sequencing, every day's content, the math level, the
projects, the datasets and the tooling.

## The target (judge everything against this)

The course should read like **a summarized, to-the-point version of *Hands-On Machine Learning*
(O'Reilly)**:
- Keep the book's strengths: everyday examples, tiny worked examples before code, real libraries, honest
  failure cases, lots of charts, practical advice.
- Cut its weight: no long chapters, no tangents on the main path, no jargon pile-ups.
- A reader should finish each day thinking "that was clear, and I can do it now".

Concretely, every day must be:
1. **Simple:** one main idea per day. A new term is defined the first time it's used, in plain words.
2. **Readable:** short sentences (about 15–18 words), plain verbs, active voice, no filler.
3. **To the point:** about 2 hours of core work (about 2,500–3,200 words plus code). Anything that isn't
   needed to *do* the day's build goes to an optional "Go Deeper" section.
4. **Easy to understand:** intuition → a tiny example worked by hand → the math (each symbol explained,
   then real numbers) → minimal code → a "break it" demo → the realistic version.
5. **Correct and current:** no outdated APIs and no made-up facts.

**Audience:** students and aspiring ML engineers who know basic Python. **Math** appears on the main path,
but lightly: core equations only, every symbol explained, derivations optional. **Stack:** scikit-learn
for classic ML, PyTorch for neural networks. **Length is fixed:** 50 days in 5 phases (8 / 12 / 8 / 14 / 8).
Don't propose changing the day count or the phase sizes. You may move topics between days and phases,
merge or split topics within a day, rename days and rename phases.

## Ground rules
- **Don't copy or closely paraphrase O'Reilly's text, examples or exercises.** Use the book only as the
  standard for tone and teaching approach.
- **Don't invent facts.** For each library version, API, dataset licence or URL:
  - If you can browse, check it against the official source and cite the link.
  - If you can't, mark it `UNVERIFIED` and say what to check.
- **Be specific.** "Day 16 is overloaded" isn't enough. Say what to cut or move, and where.
- **Prefer cutting to adding.** Add a topic only if leaving it out would leave a real gap for an
  entry-level ML engineer, and then say what makes room for it.

## What to check

### A. The plan as a whole
1. Does the sequence build without gaps? Flag any day that uses a concept before it's taught.
2. Are there duplicates, or topics taught twice?
3. Is anything important for an entry-level ML engineer missing? Is anything there that isn't worth a day?
4. Is the difficulty curve smooth? Flag spikes, especially D07, D16, D30, D35 and D41.
5. Does each phase project actually use what that phase taught?
6. Is the math level right? Name every day where the math is too heavy or too thin for the audience.

### B. Each of the 50 days
For **every** day, give:
- **Verdict:** `OK`, `TRIM` (too much for 2 hours), `SPLIT-INTO-NEIGHBOUR`, `MOVE`, `RENAME` or `REPLACE`.
- **One-line reason.**
- **The single main idea** of the day, in one plain sentence. If you can't state one, the day is unfocused.
- **The core math** (if any), stated as an equation plus the worked number it should be shown with.
- **What goes to Go Deeper.**

### C. Readability of the plan itself
1. Rewrite any day title that's vague, jargon-heavy or longer than about 8 words. Good titles say what you'll be able to do.
2. Check the voice targets, lesson anatomy and "Interview check" section. Are they workable and clear?
   Suggest concrete simplifications.

### D. Projects and datasets
1. Is each project realistic, small enough for one day, and runnable on a laptop CPU?
2. For each dataset: licence, size, whether it can be committed to a repo, and data-quality traps.
   Suggest a better alternative if one fits the target better.

### E. Tooling and stack
1. Flag any scikit-learn or PyTorch API or tool in the plan that is deprecated or likely to change.
   Give the current replacement (verified, or marked UNVERIFIED).
2. Are the open questions in section 6 the right ones? Recommend an answer for each, with a reason.

### F. Prove the voice: one sample
Write a **sample opening for Day 12 (Logistic regression)**, about 400 words, in the target voice:
- a hook from an everyday system;
- an example small enough to work in your head;
- the sigmoid and log loss, each symbol explained, with a worked number;
- a ≤15-line scikit-learn snippet, with the output you'd expect it to print (marked as illustrative).

Keep it original, not based on the book's wording.

## Output format (use exactly these sections)
1. **Verdict (5 lines max):** is the plan ready to write from? What are the top 3 changes?
2. **Must-fix issues:** a table with columns `# | Where | Problem | Fix | Severity (high/med/low)`.
3. **Day-by-day review:** a table of all 50 days with columns `Day | Verdict | Main idea | Core math | Go Deeper | Reason`.
4. **Revised outline:** the full 50-day outline after your fixes, with the same table columns as the plan.
   Mark changed rows with ✱.
5. **Datasets and stack check:** one table each, every claim either cited or marked UNVERIFIED.
6. **Answers to the open questions.**
7. **Sample: Day 12 opening.**
8. **Readability notes:** the 5 most important rules the lesson writers should follow, one line each.

Be concise. Use tables wherever you can, and no preamble.

---
BEGIN PLAN
# Machine Learning course: plan (draft)

Status: **draft for review, 2026-11-28.** Nothing here is final until you sign it off. Once you do, it
becomes `SYLLABUS.md`, `STYLE_GUIDE.md`, `REFERENCE.md` and `day_map.json` in this folder, and only then
does lesson writing start. Every library version, API, dataset licence and URL below is
**⚠ unverified**, and gets checked against the official source before it lands in `REFERENCE.md`.

## 1. Decisions so far

| Topic | Decision |
|---|---|
| Audience | Students and aspiring ML engineers. Interview readiness matters. |
| Math | **Light math on the main path.** Core equations appear in the text, with every symbol explained and a worked number; derivations go in Go Deeper. |
| Stack | scikit-learn for classic ML; PyTorch for neural networks. NumPy, pandas, matplotlib throughout. |
| Length | **50 days** in the five phases on the site's card: Foundations 8 · Supervised 12 · Trees & ensembles 8 · Deep learning 14 · ML in production 8 |
| Projects | **One realistic project per phase**, each on a public dataset; no single product thread. |
| Charts | Lesson scripts save PNG charts next to the lesson; a check regenerates them so they never drift from the code. |
| Relation to the AI course | **Independent:** no links either way. |

## 2. Voice (calibrated against *Hands-On ML*, 2nd ed.)

Measured on samples of Chapters 1, 2, 4 and 10, against AI-course Days 3, 23 and 45:

| | *Hands-On ML* | AI course | **ML course target** |
|---|---|---|---|
| Words per sentence | 23–26 | 14–17 | **15–18** |
| Flesch reading ease | 45–49 | 65–70 | **≥ 60** (math sections can dip) |
| Words per unit | 9k–15k per chapter | ~2.9k per day | **2.5k–3.2k core per day** |
| Equations | 1–3 per chapter (23 in Ch 4) | ~0 | **2–5 per day on the main path** |
| Figures | 16–25 per chapter | a few Mermaid diagrams | **3–6 generated charts + Mermaid per day** |

What to borrow from the book's approach (the approach only, never its text or examples):
1. **Hook with an everyday system:** what the old, hand-written rules looked like, and why learning beats them.
2. **Work a tiny example by hand before any code:** five rows of data, one prediction computed by hand.
3. **Stage the failure:** a training error of exactly 0 → "too good to be true" → overfitting → cross-validation.
4. **Use a physical analogy for every optimizer idea:** lost in fog, follow the slope.
5. **Unpack every equation:** a table of what each symbol means, then the same equation with real numbers.
6. **Use real libraries:** short snippets with their real output, not toy reimplementations (except where building from scratch *is* the lesson, e.g. gradient descent and backprop).

What to do differently:
- 2-hour days, not 40-page chapters.
- Tangents (norms, SVD, complexity proofs) go in Go Deeper.
- Collapsible solutions to the exercises.
- Every API checked against current docs.

## 3. Lesson anatomy (adapted from the AI course's)

1. **Hook:** the problem, from an everyday system.
2. **At a Glance:** time · prerequisites · what you'll build · where it stops · fast path · **compute**
   (CPU minutes; GPU optional) · new terms (5 at most).
3. **Intuition callout:** `> **The idea in one picture**`, a plain-words version with a figure. (This replaces the AI
   course's "Coming from Software Engineering?" callout, given this course's audience.)
4. **The core ladder:** problem → intuition → hand-worked example → name the parts (figure) → **the math**
   (equation, symbol table, worked numbers) → minimal code → break it → realistic version → trade-offs.
5. **Go Deeper (optional):** derivations, variants, edge cases (≤ 1,500 words).
6. Common Pitfalls · the "Where we stop" box · Key Takeaways (5) · Quick Reference.
7. **Interview check:** 3–5 questions an ML interviewer would ask, with short answers (collapsible).
8. Exercises (3 + 1 stretch, collapsible solutions) · References · What's Next.

Code follows the AI course's `script_id` model (`day_NNN_<slug>/<name>`), one runnable file per id.

## 4. Draft outline (50 days)

🏁 = the phase project. *Build* is what the learner has at the end of the day.

### Phase 1: Foundations (D01–D08) · project: **bike-share demand** (regression)
| Day | Title | Build / math on the main path |
|---|---|---|
| 01 | What machine learning is (and when not to use it) | Rules vs. learned filter on a toy dataset; the map of learning types |
| 02 | Setup and the ML toolkit: NumPy, pandas, matplotlib | Environment; first saved chart |
| 03 | Look at your data first | Distributions, correlations, a plotted data report |
| 04 | Your first model: a straight line | Fit by hand, then `LinearRegression`; *y = wx + b* |
| 05 | Measuring error: MSE, RMSE, MAE | Metric functions from scratch; why squaring punishes big misses |
| 06 | Generalization: train/test splits and leakage | A split that leaks and one that doesn't |
| 07 | How models learn: gradient descent from scratch | NumPy gradient descent; derivative, update rule, learning rate |
| 08 | 🏁 Project 1: bike-share demand baseline | End-to-end: data → model → honest test score → short report |

### Phase 2: Supervised learning (D09–D20) · project: **SMS spam filter** (classification)
| Day | Title | Build / math on the main path |
|---|---|---|
| 09 | Many features: multiple regression and scaling | Vectors, dot products, standardization |
| 10 | Model complexity: polynomial features and overfitting | Learning curves; bias vs. variance |
| 11 | Regularization: ridge, lasso, elastic net | Penalty terms; sparsity from L1 |
| 12 | Logistic regression | Sigmoid, log loss, decision boundary |
| 13 | Classification metrics and thresholds | Confusion matrix, precision, recall, F1 |
| 14 | ROC, PR curves and imbalanced classes | AUC; class weights; resampling |
| 15 | Many classes: softmax and multiclass metrics | Softmax, cross-entropy |
| 16 | Distance and margins: k-nearest neighbours and SVMs | Distance metrics; margin; the kernel idea |
| 17 | Unsupervised: clustering with k-means | Inertia, the elbow, silhouette |
| 18 | Unsupervised: PCA and dimensionality reduction | Variance explained; projection |
| 19 | Pipelines, text features and cross-validation | `Pipeline`, `ColumnTransformer`, bag-of-words/TF-IDF, CV, search |
| 20 | 🏁 Project 2: SMS spam filter | Text pipeline, tuned threshold, error analysis |

### Phase 3: Trees and ensembles (D21–D28) · project: **income / credit-risk prediction** (tabular)
| Day | Title | Build / math on the main path |
|---|---|---|
| 21 | Decision trees: how a split is chosen | Gini impurity, entropy, information gain |
| 22 | Taming trees: depth, pruning, regression trees | Overfitting curve against depth |
| 23 | Bagging and random forests | Bootstrap; out-of-bag score |
| 24 | Boosting: learning from mistakes | Residual fitting by hand |
| 25 | Gradient-boosted trees in practice | `HistGradientBoosting*`; early stopping |
| 26 | Explaining models | Permutation importance, partial dependence |
| 27 | Tuning that scales | Random search, successive halving, time budgets |
| 28 | 🏁 Project 3: income / credit-risk model | Baseline → forest → boosting, with an explanation report |

### Phase 4: Deep learning (D29–D42) · project: **clothing-image classifier**
| Day | Title | Build / math on the main path |
|---|---|---|
| 29 | From neurons to networks | Perceptron, MLP, activations |
| 30 | Backpropagation | Chain rule on a 2-layer net by hand |
| 31 | PyTorch basics: tensors and autograd | D07's gradient descent redone with autograd |
| 32 | The training loop | `Dataset`, `DataLoader`, `nn.Module`, optimizer step |
| 33 | Losses and output layers | MSE vs. cross-entropy; logits |
| 34 | Optimizers and learning-rate schedules | SGD, momentum, Adam |
| 35 | Training deep nets well | Initialization, normalization, vanishing/exploding gradients |
| 36 | Regularizing networks | Dropout, weight decay, early stopping, augmentation |
| 37 | Convolutional networks | Convolution, pooling, feature maps |
| 38 | Building a CNN image classifier | A small CNN on the project dataset |
| 39 | Transfer learning | Fine-tune a pretrained CNN |
| 40 | Sequences and embeddings | Embedding layers; RNN intuition |
| 41 | Attention and transformers in one day | Scaled dot-product attention in a few lines |
| 42 | 🏁 Project 4: clothing-image classifier | Tuned CNN, confusion matrix, error gallery |

### Phase 5: ML in production (D43–D50) · project: **ship the Phase 3 model**
| Day | Title | Build / math on the main path |
|---|---|---|
| 43 | From notebook to project | Reproducible training: seeds, config, layout, data versions |
| 44 | Experiment tracking and model selection | Logged runs; comparing models fairly |
| 45 | Validation you can trust | Time-based and grouped splits; leakage hunt |
| 46 | Serving a model | Save/load; a prediction API |
| 47 | Monitoring and drift | Data and prediction drift; retraining triggers |
| 48 | Responsible ML | Fairness metrics, calibration, model cards |
| 49 | ML system design and interviews | Design walkthroughs; the interview loop |
| 50 | 🏁 Project 5: ship and monitor | Phase 3 model as a monitored service |

### Datasets (⚠ licences and availability to verify)
| Phase | Candidate | Why |
|---|---|---|
| 1 | Bike-sharing demand (UCI) | Real, small, regression with clear features; avoids copying the book's flagship housing example |
| 2 | SMS Spam Collection (UCI) | Small, real text classification; imbalanced |
| 3 | Adult / Census Income (UCI), or a credit-default set | Classic mixed-type tabular data; fairness angle for D48 |
| 4 | Fashion-MNIST | Small images; CPU-trainable |
| 5 | Reuses Phase 3 | Focus on shipping, not new data |

## 5. Work this needs beyond writing

**Notes repo:**
- Charts: give each lesson a `figures/` folder, and have scripts save PNGs there with a fixed seed and style.
  A new check reruns the scripts and fails when a chart is missing or stale.
- Data: committed, licence-checked small copies in `courses/ml/datasets/` (plus a fetch script) so checks
  run offline. `DATA_ENV` in `tools/courses.py` gets an ML entry (e.g. `ML_DATA`).
- `lesson_check.py`: the template sections and the deprecated-API list are per course today in spirit only.
  Give the ML course its own template (intuition callout, interview check) and deprecation list
  (scikit-learn and PyTorch removals).
- Compute: Phase 4 scripts must finish on a CPU within the run timeout, so use small subsets with a "full run" flag.

**ai-blog:**
- `/ml/day|phase|primer` routes (the AI pages, reused for the ML course).
- Rendering lesson images, with the PNGs copied into the build.
- Math rendering (e.g. KaTeX) for the equations on the main path.

**Site card:** the phases already match the outline. If the Phase 2 name changes (see Q1), update `site-content/tracks/machine-learning.md`.

## 6. Open questions
1. **Unsupervised learning has no phase on the card.** The draft puts clustering and PCA in Phase 2
   (D17–D18). Rename that phase to "Supervised & unsupervised learning", or keep the name?
2. **Phase 1 dataset:** bike-share demand (above), or California housing (the book's flagship example,
   public but makes the course feel derivative)?
3. **Fresher support:** add short primers (Python, NumPy, pandas, the math refreshers: vectors, derivatives,
   probability), or assume them?
4. **Math rendering:** OK to add KaTeX to the blog for equations, or keep equations as plain-text/code formulas?
5. **Phase 4 compute:** CPU-only (smaller models and subsets), or assume a free GPU notebook for D38–D42?

END PLAN
