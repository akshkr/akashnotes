# Machine Learning course: plan (v3)

Status: **v3, 2026-11-28.** The format is now the site-wide **[lesson standard](../../docs/LESSON_STANDARD.md)**,
adopted after the owner reviewed the v2 pilots in the site ("this looks awesome"). The pilots D04, D12 and D30
are written in it. This plan keeps the course-level decisions, the 50-day outline and the review log; the
standard holds the format, voice, playgrounds and site features. Pending: which CS229 topics to add (§8).

## 1. Decisions so far

| Topic | Decision |
|---|---|
| Audience | Students and aspiring ML engineers who know basic Python. Interview readiness matters. |
| Math | **Light math:** 1–2 equations per lesson, every symbol explained, each with a worked number; no derivations. |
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
| Lesson format | **The site-wide [lesson standard](../../docs/LESSON_STANDARD.md):** hook · The idea · A tiny example · The formula · Try it (playground) · In code · Quick check (quiz) · Next. No At a Glance, no Go Deeper, no exercises or interview sections. |
| Length | **No limit:** as long as the idea needs. The pilots run 410–490 words of prose (a 5–6 minute read). |
| Interactivity | **A playground per concept** (`line-fit`, `sigmoid`, `backprop` so far; new ones get built as days need them) and a `quiz` in every lesson. |
| Topics | **Our syllabus, plus a few CS229 topics** (proposal in §8). The CS229 notes set the density: each idea stated once, directly, but simpler. |
| Agents | **Opus for every stage:** writers (high effort), reviewers, fixer. |

## 2. Voice

See the [lesson standard](../../docs/LESSON_STANDARD.md) §3. (The v1 plan calibrated a longer voice against
*Hands-On ML*: 1,800–2,500 words a day, 3–6 charts. The owner rejected it after reading the v1 pilots; it's
kept in git history.)

## 3. Lesson anatomy

See the [lesson standard](../../docs/LESSON_STANDARD.md) §2; ML-specific rules (data env var, banned APIs,
owned topics) are in this folder's `STYLE_GUIDE.md`.

## 4. Outline (50 days)

Generated from `SYLLABUS.md` (the source of truth; this table is a summary). 🏁 = phase project.


### Phase 1: Foundations

| Day | Title | Main idea |
|---|---|---|
| 01 | When to Use Machine Learning (and When Not To) | ML learns rules from examples when hand-written rules are brittle, and labelled examples exist. |
| 02 | Set Up Python, NumPy, pandas and matplotlib | load a table, reshape an array, and save one clean chart. |
| 03 | Explore Data Before Modelling | look at distributions and relationships before you train anything. |
| 04 | Fit Your First Model: a Straight Line | a line predicts one number from one feature; "fitting" means choosing its slope and intercept. |
| 05 | Measure Error: MSE, RMSE and MAE | pick the error measure that matches what a miss costs you. |
| 06 | Split Data Without Leaking | score on data the model never saw, and split in time order when time matters. |
| 07 | Use Many Features: Multiple Linear Regression | each feature gets a weight; the prediction is their weighted sum plus a bias. |
| 08 | 🏁 Project 1: a Bike-Share Demand Baseline | build an honest baseline and report what it can't do yet. |

### Phase 2: Supervised & Unsupervised Learning

| Day | Title | Main idea |
|---|---|---|
| 09 | Gradient Descent, and Why Scaling Matters | a model learns by stepping downhill on its loss; unscaled features make the walk slow and zig-zag. |
| 10 | Spot Overfitting with Cross-Validation | compare training error with cross-validated error to see overfitting and underfitting. |
| 11 | Regularize with Ridge and Lasso | a penalty on weight size trades a little bias for much less variance. |
| 12 | Logistic Regression | squash a linear score into a probability, and train it with log loss. |
| 13 | Classification Metrics: Thresholds, ROC and PR Curves | pick the metric and the threshold from what each mistake costs; on rare classes, judge with precision, recall and PR curves, not accuracy. |
| 14 | Prepare Messy Tabular Data | fill gaps, encode categories and scale columns inside one leak-free pipeline. |
| 15 | Predict by Distance: k-Nearest Neighbours | similar inputs get similar answers, as long as the features are scaled. |
| 16 | Support Vector Machines | an SVM picks the boundary with the widest margin, and kernels let it draw curved boundaries. |
| 17 | Group Unlabeled Data with k-Means | find groups by moving each centre to the middle of its points until nothing changes. |
| 18 | Gaussian Mixtures and EM | a Gaussian mixture gives each point a probability of belonging to each cluster, and EM alternates between guessing those probabilities and refitting the clusters. |
| 19 | Compress Features with PCA | keep the few directions that hold most of the variation. |
| 20 | Turn Text into Features: Bag-of-Words and TF-IDF | count words, weight rare ones up, and feed the vectors to a linear model. |
| 21 | Naive Bayes | Naive Bayes scores each class by how likely its words are, treating the words as independent, and Bayes' rule turns those scores into a probability. |
| 22 | 🏁 Project 2: an SMS Spam Filter | a strong text classifier is a clean split, TF-IDF, a tuned threshold and a hard look at its mistakes. |

### Phase 3: Trees & Ensembles

| Day | Title | Main idea |
|---|---|---|
| 23 | Decision Trees: How a Split Is Chosen, and When to Stop | a tree asks the question that makes each side purest, and depth limits stop it from memorizing. |
| 24 | Bagging and Random Forests | averaging many trees, each trained on a different sample, cuts variance. |
| 25 | Boosting: Learning from Mistakes | each small tree fixes the errors the trees before it left, and histogram boosting with early stopping is the strong default for tables. |
| 26 | Explain a Model's Predictions | measure which features matter, and how predictions move as a feature changes. |
| 27 | Tune Within a Budget | random search and successive halving find good settings for a fixed compute budget. |
| 28 | 🏁 Project 3: a Credit-Default Model | beat a simple baseline, and explain why the winner wins. |

### Phase 4: Deep Learning

| Day | Title | Main idea |
|---|---|---|
| 29 | From Neurons to a Multilayer Perceptron | stacking linear layers with nonlinear activations lets a model bend its decision boundary. |
| 30 | Backpropagation by Hand | gradients flow backward through a network by multiplying local slopes. |
| 31 | PyTorch Basics: Tensors and Autograd | build a computation with tensors, call `.backward()`, and read the gradients. |
| 32 | The Training Loop | forward, loss, backward, step, zero, repeated over batches, with a separate evaluation pass. |
| 33 | Losses, Logits and Softmax | match the output layer and the loss to the task, and feed the loss raw logits. |
| 34 | Optimizers and Learning-Rate Schedules | momentum-style optimizers and a decaying learning rate reach a good minimum faster. |
| 35 | Keep Deep Nets Trainable | bad scales make gradients vanish or explode; good initialization and normalization fix them. |
| 36 | Regularize Networks: Dropout and Weight Decay | make the net rely on no single unit, and keep its weights small. |
| 37 | Convolutional Networks and an Image Classifier | small filters slide over an image to find edges, then shapes, and a small CNN with augmentation beats an MLP on images. |
| 38 | Transfer Learning | freeze a pretrained network's feature layers and train only a new head. |
| 39 | 🏁 Project 4: a Clothing-Image Classifier | tune a CNN, then diagnose what it confuses and why. |
| 40 | Embeddings: Tokens as Vectors | learn a vector per token, so similar tokens end up close together. |
| 41 | Self-Attention from Scratch | each token builds its new vector by mixing in the others, weighted by relevance. |
| 42 | Self-Supervised Learning and Foundation Models | a model can make its own labels from raw data, such as hiding a word and predicting it, and the features it learns carry over to many tasks. |
| 43 | Reinforcement Learning Basics | an agent learns which actions lead to the most future reward by estimating each state's value and then acting greedily on it. |

### Phase 5: ML in Production

| Day | Title | Main idea |
|---|---|---|
| 44 | From Notebook to Reproducible, Tracked Training | same inputs give the same model on every run, and every run is logged. |
| 45 | Validate for Production Data | time order and groups change how you must split. |
| 46 | Serve a Model Behind an API | ship the whole pipeline, and validate every request. |
| 47 | Detect Drift | watch inputs and outputs, so you catch decay before your users do. |
| 48 | Fairness and Model Cards | measure outcome gaps across groups, and write down the model's limits. |
| 49 | Design an ML System | walk one problem from business goal to monitoring, with a clear framework. |
| 50 | 🏁 Project 5: Ship and Monitor the Credit Model | a model is production-ready when it's reproducible, served, monitored and documented. |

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

## 5. Work beyond writing

| Item | Status |
|---|---|
| All 50 lessons written in the v2 format, each reviewed by an Opus reviewer and fixed (2026-11-28) | done |
| Charts generated by scripts, checked by `tools/figures.py` | done |
| Readability targets checked by `tools/readability.py` | done |
| `lesson_check.py` ML profile: v2 anatomy, playground fences (names, JSON, duplicate keys), price escaping, banned APIs | done |
| Datasets: bike share, SMS spam, credit default (CSV), Fashion-MNIST slice, each with `ATTRIBUTION.md` | done |
| Shared protocols per phase (Phase 3 credit split, Phase 4 Fashion-MNIST split, Phase 5 D28 model) in `REFERENCE.md` §3 | done |
| PyTorch, torchvision, MLflow, FastAPI, Pydantic, SciPy APIs introspected into `REFERENCE.md` | done |
| Blog: ML lesson pages, phase pages, preview mode, lesson images, KaTeX, all 32 playgrounds | done (blog branch `ml-course`, not pushed) |
| UCI codebook meanings for the credit data (EDUCATION, MARRIAGE, PAY_*, SEX) | verified against the UCI page, 2026-11-28 |
| Primers (4) | to write |
| Go live: flip `courses.json` to `"live"` | owner's call |

## 6. Decided questions (2026-11-28)

The format questions (length, sections, interactivity) are answered in the lesson standard §1. Earlier:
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

## 8. CS229 topics and the merge map (decided 2026-11-28)

The owner added all five CS229 candidates and approved keeping 50 days by merging five concept-plus-follow-up
pairs. Phase sizes change from 8/12/8/14/8 to **8/14/6/15/7** (the site card follows).

| Change | Days |
|---|---|
| Merge | D13 classification metrics + D14 ROC/PR curves |
| Merge | D21 decision-tree splits + D22 tree depth |
| Merge | D24 boosting + D25 boosted trees in practice |
| Merge | D37 convolution + D38 CNN image classifier |
| Merge | D43 reproducible training + D44 experiment tracking |
| Add (Phase 2) | Naive Bayes · Support vector machines · Gaussian mixtures and EM |
| Add (end of Phase 4) | Self-supervised learning and foundation models · Reinforcement-learning basics |

## 9. How the rest gets written (decided 2026-11-28)

- **All 47 remaining lessons in one run**, reviewed by the owner at the end (in preview mode).
- **Every lesson:** an Opus writer (high effort), all the checks, an **Opus reviewer**, fixes, and a UI check.
  Estimated 15–20M subagent tokens (a guess from the pilots).
- **New playgrounds first** for the days that need them, built and tested in the blog before their lessons.
- **Site:** ML course and phase pages built now (preview only until the course goes live).
- **Data:** SMS Spam Collection (CC BY 4.0), Default of Credit Card Clients (CC BY 4.0, converted from .xls to
  CSV), Fashion-MNIST (MIT; full files gitignored, a small slice committed).
- **The AI course stays in its v1 format** (owner, 2026-11-28).
- **Git:** commit locally at checkpoints; push when the owner asks.
