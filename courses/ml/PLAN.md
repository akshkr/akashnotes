# Machine Learning course: plan (draft v2)

Status: **draft v2 for review, 2026-11-28; all open questions decided.** v1 was reviewed by an outside model (Gemini); the accepted
changes are folded in, and every suggestion's outcome is listed in §7. Nothing here is final until you sign it
off. Once you do, it becomes `SYLLABUS.md`, `STYLE_GUIDE.md`, `REFERENCE.md` and `day_map.json` in this folder,
and only then does lesson writing start. Every library version, API, dataset licence and URL below is
**⚠ unverified**, and gets checked against the official source before it lands in `REFERENCE.md`.

## 1. Decisions so far

| Topic | Decision |
|---|---|
| Audience | Students and aspiring ML engineers who know basic Python. Interview readiness matters. |
| Math | **Light math on the main path.** Core equations appear in the text, with every symbol explained and a worked number; derivations go in Go Deeper. |
| Stack | scikit-learn for classic ML; PyTorch for neural networks. NumPy, pandas, matplotlib throughout. |
| Length | **50 days** in five phases: 8 · 12 · 8 · 14 · 8 |
| Projects | **One realistic project per phase**, each on a public dataset; no single product thread. |
| Charts | Lesson scripts save PNG charts next to the lesson; a check regenerates them so they never drift from the code. |
| Relation to the AI course | **Independent:** no links either way. |
| The rule for every day | **One main idea.** Each day in §4 states it in one sentence; if it can't, the day is split or trimmed. |
| Primers | **4 optional primers** of about 20 minutes each, outside the 50 days: Python refresher · NumPy and pandas · vectors and dot products · derivatives and basic probability |
| Math display | **KaTeX in the blog.** Lessons write LaTeX (`$…$`, `$$…$$`), which GitHub also renders. |
| Compute | **Laptop CPU first.** Every core script runs in under 2 minutes; `--full` for longer runs, plus a note for GPU owners. |
| Phase 5 stack | **Local MLflow** (tracking) · **FastAPI + Pydantic** (serving; joblib with a pickle-safety note) · **NumPy/SciPy** drift checks (PSI, KS). Versions to verify. |

## 2. Voice (calibrated against *Hands-On ML*, 2nd ed.)

The target is **a summarized, to-the-point *Hands-On ML***: the book's teaching habits, at half its weight.
Measured on samples of Chapters 1, 2, 4 and 10, against AI-course Days 3, 23 and 45:

| | *Hands-On ML* | AI course | **ML course target** |
|---|---|---|---|
| Words per sentence | 23–26 | 14–17 | **15–18** |
| Flesch reading ease | 45–49 | 65–70 | **≥ 60** (math sections can dip) |
| Core words per unit | 9k–15k per chapter | ~2.9k per day | **1,800–2,500 per day** (max 2,800) |
| Equations | 1–3 per chapter (23 in Ch 4) | ~0 | **1–4 per day on the main path** |
| Figures | 16–25 per chapter | a few Mermaid diagrams | **3–6 generated charts + Mermaid per day** |

What to borrow from the book's approach (the approach only, never its text, examples or exercises):
1. **Hook with an everyday system:** what the hand-written rules looked like, and why learning beats them.
2. **Work a tiny example by hand before any code:** five rows of data, one prediction computed by hand.
3. **Show the failure before the fix:** a 5-line "break it" demo (a leaky split, unscaled gradient descent, an unregularized polynomial).
4. **Use a physical analogy** for every optimizer idea.
5. **Unpack every equation:** a table of what each symbol means, then the same equation with real numbers.
6. **Use real libraries:** short snippets with their real output, except where building from scratch *is* the lesson (D09 gradient descent, D30 backprop, D41 attention).
7. **Be concrete:** "trains on 30,000 rows in 2 s on a laptop", not "fast on large data".

What to do differently:
- 2-hour days, not 40-page chapters.
- Tangents go in Go Deeper.
- Collapsible exercise solutions.
- Every API checked against current docs.

## 3. Lesson anatomy

1. **Hook:** the problem, from an everyday system.
2. **At a Glance:** time · prerequisites · what you'll build · where it stops · fast path · **compute**
   (CPU minutes; GPU optional) · new terms (5 at most).
3. **Intuition callout:** `> **The idea in one picture**`, a plain-words version with a figure.
4. **The core ladder:** problem → intuition → hand-worked example → name the parts (figure) → **the math**
   (equation, symbol table, worked numbers) → minimal code → break it → realistic version → trade-offs.
5. **Go Deeper (optional):** derivations, variants, edge cases (≤ 1,500 words).
6. Common Pitfalls · the "Where we stop" box · Key Takeaways (5) · **Quick Reference (≤ 10 lines: the day's API calls)**.
7. **Interview check:** 2–3 questions with short answers (collapsible). Skip it on setup and project days.
8. **Exercises:** 2 core + 1 stretch, with collapsible solutions · References · What's Next.

Code follows the AI course's `script_id` model (`day_NNN_<slug>/<name>`), one runnable file per id.
Every core script runs on a laptop CPU in **under 2 minutes**; heavier runs sit behind a `--full` flag.

## 4. Outline (50 days)

🏁 = the phase project. *Main idea* is the one sentence the day must land.

### Phase 1: Foundations (D01–D08) · project: **bike-share demand** (regression)
| Day | Title | Main idea | Build · math on the main path |
|---|---|---|---|
| 01 | When to use machine learning (and when not to) | ML learns rules from examples when hand-written rules are brittle. | Rules vs. learned filter on toy data; the map of learning types |
| 02 | Set up Python, NumPy, pandas and matplotlib | Load a table, reshape an array, save one clean chart. | Environment; first saved chart (no `inplace=` habits) |
| 03 | Explore data before modelling | Look at distributions and correlations before any model. | A plotted data report; correlation *r* |
| 04 | Fit your first model: a straight line | A line predicts one number from one feature. | Fit by hand, then `LinearRegression`; *ŷ = wx + b* |
| 05 | Measure error: MSE, RMSE, MAE | Pick the error measure that matches what a miss costs. | Metrics from scratch; why squaring punishes big misses |
| 06 | Split data without leaking | Score on data the model never saw, in time order when time matters. | A leaky split vs. a clean one; the chronological split |
| 07 | Use many features: multiple linear regression | Each feature gets a weight; the prediction is their weighted sum. | *ŷ = w·x + b*; dot products |
| 08 | 🏁 Project 1: bike-share demand baseline | Build an honest baseline and report what it can't do. | Time-based split → numeric-feature baseline → RMSE vs. a mean-predictor; its blind spots motivate D15 |

### Phase 2: Supervised & unsupervised learning (D09–D20) · project: **SMS spam filter** (classification)
| Day | Title | Main idea | Build · math on the main path |
|---|---|---|---|
| 09 | Gradient descent, and why scaling matters | Models learn by stepping downhill on the loss; unscaled features make the walk slow. | NumPy gradient descent; *w ← w − η·∂L/∂w*; standardization |
| 10 | Spot overfitting with cross-validation | Compare training error with cross-validated error to see over- and underfitting. | Polynomial features; k-fold CV; bias vs. variance (learning curves → Go Deeper) |
| 11 | Regularize with ridge and lasso | Penalize big weights: a little more bias for much less variance. | L2/L1 penalties; `Pipeline` + CV to pick α (elastic net → Go Deeper) |
| 12 | Logistic regression | Squash a linear score into a probability, and train it with log loss. | Sigmoid, log loss, decision boundary |
| 13 | Classification metrics and thresholds | Moving the threshold trades false alarms for missed positives. | Confusion matrix, precision, recall, F1 |
| 14 | Imbalanced classes: ROC and PR curves | Accuracy lies when one class is rare. | ROC-AUC, PR-AUC, class weights (calibration, resampling → Go Deeper) |
| 15 | Prepare messy tabular data | Fill gaps, encode categories and scale, inside one leak-free pipeline. | `SimpleImputer`, `OneHotEncoder`, `ColumnTransformer` |
| 16 | Predict by distance: k-nearest neighbours | Similar inputs get similar answers, if the features are scaled. | Euclidean distance, choosing *k*, the curse of dimensionality (SVMs → Go Deeper + an interview question) |
| 17 | Group unlabeled data with k-means | Find groups by moving each centre to the middle of its points. | Centroids, inertia, elbow, silhouette |
| 18 | Compress features with PCA | Keep the few directions that hold most of the variation. | Variance explained; 2D projection |
| 19 | Turn text into features: bag-of-words and TF-IDF | Count words, weight rare ones up, and feed the vectors to a model. | `TfidfVectorizer` in a pipeline; tf·idf |
| 20 | 🏁 Project 2: SMS spam filter | Ship a text classifier and study its worst mistakes. | Deduplicate before splitting → TF-IDF + logistic regression → tuned threshold → error analysis |

D16–D18 aren't used by Project 2. They complete the classic toolkit, and Project 2's stretch exercise compares a k-NN baseline.

### Phase 3: Trees and ensembles (D21–D28) · project: **credit-default prediction** (tabular)
| Day | Title | Main idea | Build · math on the main path |
|---|---|---|---|
| 21 | How a decision tree picks a split | Ask the question that makes each side purest. | Gini impurity by hand (entropy → Go Deeper + an interview question) |
| 22 | Control tree depth; regression trees | Depth limits stop memorizing; leaves can also predict numbers. | Depth vs. error curve; variance reduction (cost-complexity pruning → Go Deeper) |
| 23 | Bagging and random forests | Averaging many varied trees cuts variance. | Bootstrap, feature subsampling, out-of-bag score |
| 24 | Boosting: learning from mistakes | Each small tree fixes the errors of the trees before it. | Residual fitting by hand; learning rate |
| 25 | Gradient-boosted trees in practice | Histogram boosting is the strong default for tables. | `HistGradientBoosting*`, early stopping, native categorical handling |
| 26 | Explain a model's predictions | Measure which features matter and how predictions move with them. | Permutation importance, partial dependence (SHAP → Go Deeper) |
| 27 | Tune within a budget | Spend a fixed compute budget where it pays. | Random search, successive halving |
| 28 | 🏁 Project 3: credit-default model | Beat a simple baseline, and explain why the winner wins. | Logistic baseline → forest → boosting → explanation report |

### Phase 4: Deep learning (D29–D42) · project: **clothing-image classifier**
| Day | Title | Main idea | Build · math on the main path |
|---|---|---|---|
| 29 | From neurons to a multilayer perceptron | Linear layers plus nonlinear activations can bend decision boundaries. | Perceptron, hidden layers, ReLU |
| 30 | Backpropagation by hand | Gradients flow backward by multiplying local slopes. | Scalar chain rule on a one-neuron-per-layer net (matrix form → Go Deeper) |
| 31 | PyTorch basics: tensors and autograd | PyTorch computes the gradients you derived by hand. | D09's gradient descent redone with `.backward()` |
| 32 | The training loop | Every PyTorch model trains with the same few steps. | `Dataset`, `DataLoader`, `nn.Module`, optimizer step; `eval()` + `no_grad()` for validation |
| 33 | Losses, logits and softmax | Match the output layer and the loss to the task. | MSE, `BCEWithLogitsLoss`, softmax + `CrossEntropyLoss`; multiclass metrics |
| 34 | Optimizers and learning-rate schedules | Momentum-style optimizers reach a good minimum faster. | SGD, momentum, AdamW, a cosine schedule |
| 35 | Keep deep nets trainable | Bad scales make gradients vanish or explode; good initialization and normalization fix them. | Vanishing-gradient demo, He initialization, BatchNorm |
| 36 | Regularize networks: dropout and weight decay | Make the net rely on no single unit, and keep its weights small. | Dropout scaling, weight decay (a one-line recap of early stopping from D25) |
| 37 | Convolutional networks | Small filters slide over an image to find edges and shapes. | Convolution, pooling, output-size math |
| 38 | Build a CNN image classifier | A small CNN with augmentation beats an MLP on images. | Small CNN + augmentation on Fashion-MNIST |
| 39 | Transfer learning | Reuse a pretrained network's features when you have little data. | Frozen pretrained backbone + a new head on a small resized subset (full fine-tuning → Go Deeper) |
| 40 | Embeddings: tokens as vectors | Learn a vector per token so similar tokens sit close together. | `nn.Embedding`; a pooled text classifier (RNNs → Go Deeper) |
| 41 | Self-attention from scratch | Each token mixes in the others, weighted by relevance. | Single-head scaled dot-product attention, by hand and in PyTorch (multi-head, full transformer → Go Deeper) |
| 42 | 🏁 Project 4: clothing-image classifier | Tune a CNN and diagnose what it confuses. | Tuned CNN, 10×10 confusion matrix, error gallery |

D40–D41 aren't used by Project 4. They're the course's step beyond images into sequences, each with its own small build.

### Phase 5: ML in production (D43–D50) · project: **ship the Phase 3 model**
| Day | Title | Main idea | Build · math on the main path |
|---|---|---|---|
| 43 | From notebook to reproducible script | Same inputs, same model, every run. | Seeds, a config file, module layout, a data hash (DVC → Go Deeper) |
| 44 | Track experiments | Log every run so model choices can be audited. | Local MLflow: params, metrics, artifacts; comparing runs fairly |
| 45 | Validate for production data | Time order and groups change how you must split. | `TimeSeriesSplit`, `GroupKFold`, train–serving skew |
| 46 | Serve a model behind an API | Ship the whole pipeline, and validate every request. | Save/load with joblib (pickle-safety warning); FastAPI + Pydantic endpoint |
| 47 | Detect drift | Watch inputs and outputs so silent decay gets caught. | PSI and KS checks in NumPy/SciPy; prediction-distribution checks; retraining triggers |
| 48 | Fairness and model cards | Measure outcome gaps across groups and write down the model's limits. | Group disparity metrics on Phase 3 data; a one-page model card |
| 49 | Design an ML system | Walk one problem from business goal to monitoring. | One structured design walkthrough |
| 50 | 🏁 Project 5: ship and monitor the credit model | — | The Phase 3 model as a service + a simulated drift check + its model card |

### Datasets (⚠ licences, sizes and facts to verify)
| Phase | Candidate | Why | Traps to teach |
|---|---|---|---|
| 1 | Bike-sharing demand (UCI), hourly | Real, small, intuitive daily and weekly patterns; avoids the book's flagship housing example | The rider-count columns that add up to the target leak it, so drop them (⚠ verify against the dataset docs). Split by time. |
| 2 | SMS Spam Collection (UCI) | Small, real, imbalanced text classification | Duplicate messages: deduplicate **before** splitting. Text-encoding quirks. |
| 3 | Default of Credit Card Clients (UCI, Taiwan) | Direct credit-risk framing; has demographic columns for the D48 fairness audit | Undocumented category codes; class imbalance |
| 4 | Fashion-MNIST | Small images; trains on a CPU | Too big to commit: fetch it with a script, and commit only a small slice for offline checks. Look-alike classes (shirt vs. T-shirt) make a good error gallery. |
| 5 | Reuses Phase 3 | The focus is shipping, not new data | — |

D39's pretrained weights are a one-time download, so its scripts need network access unless the weights are cached.

### API drift watch-list (⚠ all unverified; check before `REFERENCE.md`)
From the review; each item marks a likely trap, not a confirmed fact:
- scikit-learn:
  - an RMSE function replacing a `squared=` flag (D05);
  - `OneHotEncoder` output-format argument renamed (D15);
  - `LogisticRegression(multi_class=…)` deprecated (D12, D33);
  - the halving searches still experimental (D27);
  - `HistGradientBoosting*` categorical defaults (D25).
- PyTorch / torchvision:
  - `pretrained=` replaced by `weights=` (D39);
  - `torch.load` safe-loading defaults (D32, D46).
- pandas: Copy-on-Write breaking chained assignment and `inplace=` habits (D02–D03).

## 5. Work this needs beyond writing

**Notes repo:**
- Charts: give each lesson a `figures/` folder, and have scripts save PNGs there with a fixed seed and style.
  A new check reruns the scripts and fails when a chart is missing or stale.
- Data: committed, licence-checked small copies in `courses/ml/datasets/` (plus a fetch script) so checks run
  offline. `DATA_ENV` in `tools/courses.py` gets an ML entry (e.g. `ML_DATA`).
- `lesson_check.py`: per-course template sections (intuition callout, interview check, 2 + 1 exercises)
  and a per-course deprecated-API list (seeded from the watch-list above, once verified).
- Compute: every core script runs on a CPU in under 2 minutes; heavier runs go behind `--full`.

**ai-blog:**
- `/ml/day|phase|primer` routes (the AI pages, reused for the ML course).
- Rendering lesson images, with the PNGs copied into the build.
- KaTeX math rendering (`$…$` inline, `$$…$$` display).
- The site's ML card: rename Phase 2 to "Supervised & unsupervised learning" in `site-content/tracks/machine-learning.md`.

## 6. Decided questions (2026-11-28)
1. **Phase 2 name:** "Supervised & unsupervised learning" (the site card still needs updating).
2. **Phase 1 dataset:** bike-share demand. It isn't derivative of the book, and it teaches leakage and time splits early.
3. **Primers:** yes, 4 optional ones (§1).
4. **Math display:** KaTeX in the blog (§1).
5. **Compute:** laptop CPU first (§1).
6. **Phase 5 libraries:** local MLflow, FastAPI + Pydantic, NumPy/SciPy drift checks (§1).

## 7. Review log: the outside review of v1

| Suggestion | Outcome | Why |
|---|---|---|
| Project 1 used multiple features before they were taught → multiple regression to D07, gradient descent + scaling to D09 | **Accepted** | Real ordering gap; scaling matters exactly when gradient descent arrives |
| Bike-share is time-ordered → chronological split in D06 | **Accepted** | A random split leaks; this is a valuable early lesson |
| Cross-validation came after the days that need it → CV in D10, `Pipeline` in D11 | **Accepted** | Picking α needs CV |
| D19 packed four topics → text features only | **Accepted** | One main idea per day |
| No lesson on filling gaps or encoding categories → D15 | **Accepted** | A real gap for tabular work |
| Cross-entropy taught twice → softmax to D33 | **Accepted** | Neither tabular project is multiclass; Fashion-MNIST is |
| k-NN + SVM in one day → SVMs to Go Deeper | **Accepted, with an interview question kept** | SVMs still come up in interviews |
| Difficulty spikes at D30, D35, D41 | **Accepted** | Scoped to a scalar chain rule, one stability story, single-head attention |
| Transfer learning on 28×28 grayscale images | **Accepted** | Frozen backbone on a small resized subset fits a CPU |
| Replace Adult with Taiwan credit default | **Accepted (licence to verify)** | Direct credit-risk framing; avoids Adult's known traps |
| Trim D21 (Gini only), D43 (no DVC), D48 (calibration → D14 Go Deeper), D49 (one walkthrough) | **Accepted** | One main idea per day |
| Augmentation to D38; early stopping only recapped in D36 | **Accepted** | Augmentation is image-specific; avoids teaching early stopping twice |
| `eval()`/`no_grad()` in D32; pickle-safety warning in D46 | **Accepted** | Common beginner bugs |
| Core prose cut to 1,800–2,400 words | **Modified:** 1,800–2,500, max 2,800 | Brevity is the goal, but "the old budget takes 3–4 hours" is overstated |
| Interview check 2–3 questions; exercises 2 + 1 | **Accepted** | The interview check adds practice, so 2 + 1 exercises is enough |
| Fold Quick Reference into Key Takeaways | **Rejected** | An API cheat sheet is valuable here; capped at 10 lines instead |
| Phase 2 named "Core ML: supervised and unsupervised" | **Modified:** "Supervised & unsupervised learning" | Shorter and plainer |
| The tool-deprecation table | **Kept as an unverified watch-list** | Plausible, but nothing is asserted until checked |
| Per-day worked numbers | **Deferred to the syllabus stage** | Spot-checked: most are right, but D11's are wrong (penalties should be 2.5 vs. 1.5) and D17's are garbled |
| Using one-hot encoding in Project 1 | **Not adopted** (our addition) | Project 1 uses numeric features; its blind spots motivate D15, so encoding is taught once |
