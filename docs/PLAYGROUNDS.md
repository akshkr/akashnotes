# Playground catalogue

The interactive widgets lessons embed with ```` ```toy <name> ```` + one JSON object (see the
[lesson standard](LESSON_STANDARD.md) §6). This file is the **contract** between lesson writers (who write the
settings) and the blog (which renders them). Every setting is optional unless marked **required**; defaults
are in brackets. All maths runs in the browser on the given data, deterministically (seeded where random).

Status: ✅ built: the 32 widgets of 2026-11-28, plus the AI course's `flow-stepper` and `grounding` (2026-11-30, `ai-blog` branch `ai-v3`).

## Shared conventions
- `title` (string) on every widget; a sensible default otherwise.
- A slider range is `{"min", "max", "step", "initial"}`.
- Points are `[x, y]` pairs; labelled points are `[x, y, label]` with label 0 or 1 (2D) or `[x, label]` (1D).
- Every widget starts in a state the reader should improve, and shows its key number(s) live.
- Readouts use the lesson's notation (ŷ, w, b, η, L).

---

## Built

| Name | Days | Summary |
|---|---|---|
| ✅ `line-fit` | D04, D05 | See the standard §6. added `"metricSwitch": true`: pills to switch RMSE / MAE / MSE live (D05). "As good as it gets" and **Show the best line** follow the selected metric: least squares for RMSE/MSE, the least-absolute-deviation line for MAE (the button's note says which). |
| ✅ `sigmoid` | D12, D13 | See the standard §6. when `thresholdSlider` is on, it also shows the confusion matrix (TP, FP, FN, TN), precision and recall (D13). |
| ✅ `backprop` | D30, D31 | See the standard §6. |
| ✅ `quiz` | every lesson | See the standard §6. |

## Built for the ML course

### Phase 1
**✅ `rule-filter`** (D01): hand-written rules vs a learned filter.
`messages` **required** `[{"text", "spam": 0|1}]` (6–12), `keywords` (string list the reader can toggle as
rules), `adapted` (a second message list shown after **Spammers adapt**, e.g. "fr3e"). Shows caught/missed
counts for the rules; **Learn from examples** fits a word-count filter on the messages seen so far and shows
its counts too.

**✅ `correlation`** (D03): drag points, watch Pearson r.
`points` **required**, `xLabel`, `yLabel`. Points are draggable in both directions; shows r (2 decimals) and the least-squares line;
**Reset**.

**✅ `holdout`** (D06, D45): why you score on unseen data, and why order matters.
`points` **required** `[[t, y]…]` in time order, `testFraction` [0.25], `modes` [["random", "time"]],
`peek` [true: offers a "fit on all rows, test included" toggle]. Fits a least-squares line on the training rows;
shows train RMSE and test RMSE; highlights test points. Exact behaviour: "time" tests the **last**
round(n × testFraction) points; "random" tests a seeded random set of the same size; the first entry of `modes`
is the starting mode; with peek on, the line is fitted on all points but test RMSE is still scored on the test
points only.

**✅ `weighted-sum`** (D07, D29): a prediction is a weighted sum (+ activation).
`features` **required** (names), `rows` **required** `[[x1, x2…], …]`, `targets` (optional `[y…]`),
`w` (one range per feature), `b` (range), `activation` ["none" | "relu" | "sigmoid"], `activationSwitch` [false].
Shows each row's z, activation and prediction; RMSE when targets are given.

### Phase 2
**✅ `gradient-descent`** (D09, D34): step downhill on a loss curve.
`loss` ["bowl" ((w − w*)², i.e. a = 1: zig-zags for η > 0.5, diverges for η > 1) | "bumpy" (the bowl plus a ripple)], `wStar` [3], `start` [−4], `lr` (range),
`optimizers` [["sgd"]; any of "sgd", "momentum", "adam"], `beta` [0.9]. Buttons **Step**, **Run 20**, **Reset**;
draws the path on the curve and the loss per step; flags divergence.

**✅ `poly-fit`** (D10, D11, D36): complexity vs. generalization.
`points` **required** (train), `valPoints` **required** (validation), `degree` (range, 1–12), `alpha` (optional
range: an L2 penalty slider, labelled by `alphaLabel` ["α (ridge)"]). Fits by (ridge) least squares on train;
shows the curve, train RMSE and validation RMSE, and the weights' size.

**✅ `prep`** (D14): fill gaps and encode categories.
`columns` **required** `[{"name", "type": "number"|"category"}]`, `rows` **required** (arrays in column order;
null = missing; keep nulls out of category columns unless the strategy is most frequent).
Controls: impute strategy (mean / median / most frequent) and one-hot on/off. Shows the before and after tables.

**✅ `classify-2d`** (D15): k-nearest neighbours decision regions.
`points` **required** `[[x, y, label]…]` (labels 0/1), `k` (range [1–15, step 2, from 1]), `testPoints` (optional,
scored), `scaleSwitch` [false: toggles standardizing distances, to show why scaling matters], `xLabel`, `yLabel`,
`classes` (two class names). Shades the decision regions; shows accuracy. Built behaviour: the scaler uses the
training points' mean and population std, and the chart stays in raw units; training accuracy counts each point
as its own neighbour (as scikit-learn's `score` does); a tied vote goes to the nearest neighbour's label.

**✅ `margin`** (D16): the widest-margin boundary.
`points` **required** `[[x, y, ±1]…]` (both classes present), `angle` (range [0–180], degrees from the x-axis),
`offset` (range [−5…5]: slides the line along its normal, measured from the points' **mean**), `xLabel`, `yLabel`.
Shows the line, both margin edges, the margin width 2/‖w‖, the points on or inside the margin (support vectors),
and the total hinge loss Σ max(0, 1 − y·f). The +1 side is whichever side classifies more points right. **Show
the best** snaps to the hard-margin line (matches scikit-learn only with a large C); if no line separates the
points it snaps to the lowest total hinge loss and says so.

**✅ `kmeans`** (D17, D18): assign, update, repeat.
`points` **required**, `k` (range [1–6, from 3]), `soft` [false: Gaussian-mixture mode, with points coloured by
responsibility and EM steps], `seed` [42], `xLabel`, `yLabel`. Buttons **Assign** (E-step), **Update** (M-step),
**Run**, **Reset**; shows inertia (hard) or the total log-likelihood (soft). Built behaviour: the start picks k
distinct points at random with the seed (Forgy, not k-means++); soft mode uses **diagonal** covariances, so its
2σ ellipses can't tilt.

**✅ `pca`** (D19): keep the direction with the most variance.
`points` **required**, `angle` (range [0–180], degrees counter-clockwise from the +x axis, in data units),
`xLabel`, `yLabel`. Draws the axis and each point's projection; shows the variance captured
(%) along it; **Snap to PC1**.

**✅ `tfidf`** (D20): count words, weight rare ones up.
`docs` **required** (3–5 short strings), `word` (initial selection). Shows tf, df, idf and tf-idf per document for
the selected word, using scikit-learn's formula: idf = ln((1 + n)/(1 + df)) + 1, rows L2-normalized (stated
in the widget).

**✅ `bayes`** (D21): Naive Bayes from word likelihoods.
`prior` (range for P(spam)), `words` **required** `[{"word", "pSpam", "pHam"}]`. The reader ticks the words a
message contains; shows each word's evidence and P(spam | message).

### Phase 3
**✅ `split`** (D23): the purest split.
`points` **required** `[[x, label]…]`, `threshold` (range), `xLabel` ["x"], `classes` (names for 0 and 1). Shows the left/right class counts, each side's Gini,
and the weighted Gini; **Best split** snaps to the minimum.

**✅ `ensemble`** (D24, D25): many small trees.
`points` **required** (1D regression), `mode` ["boosting" | "bagging"], `lr` (range, boosting), `seed` [42], `xLabel`, `yLabel`.
**Add a tree** adds a depth-1 stump (fitted to the residuals in boosting; to a bootstrap sample in bagging);
shows the ensemble's prediction and RMSE by number of trees; **Reset**.

**✅ `permutation`** (D26): shuffle a column, watch the score drop.
`features` **required**, `rows` **required**, `targets` **required** (0/1), `weights` **required** + `bias`
(a fixed logistic model). **Shuffle** per feature (seeded) shows the accuracy drop.

**✅ `search`** (D27): grid vs. random search on a fixed budget.
`budget` (range), `seed` [42]. A fixed 2-hyperparameter score landscape, where one parameter matters much more
than the other. Shows the points each strategy tries and the best score each finds.

### Phase 4
**✅ `minibatch`** (D32, D44): the training loop, batch by batch.
`points` **required** (a line + noise), `batchSize` (range), `lr` (range), `epochs` [5], `seedSwitch` [false:
"fix the seed" toggle, to show two runs match only with it]. Trains ŷ = wx + b by mini-batch SGD; shows steps
per epoch, the loss curve and the final w, b.

**✅ `softmax`** (D33, D41, D42): scores to probabilities.
`labels` **required** (2–6 classes or tokens), `logits` **required** (initial values; one slider each, −5…5),
`trueClass` (index; shows cross-entropy −ln p), `scale` [1: divide the scores by it, e.g. √d], `topLabel` ["most likely"], `scoreLabel`
["logit"]. Shows the probability bars.

**✅ `depth`** (D35): vanishing and exploding gradients.
`layers` (range, 1–30), `activations` [["sigmoid", "relu"]], `inits` [["naive", "he"]]. Shows the expected
gradient size at each layer (a bar per layer, log scale), from the product of per-layer factors (stated in the
widget). The teaching model: activation factor sigmoid 0.25, ReLU √½ ≈ 0.71; weight gain naive 8 (std 1.0 ×
√64 inputs), He √2. Per layer: sigmoid + naive 2 (explodes), sigmoid + He 0.35 (vanishes), ReLU + naive 5.7
(explodes), ReLU + He 1.0 (stable).

**✅ `convolution`** (D37): slide a filter over an image.
`image` **required** (a small grid, 6–10 cells square, values 0–1), `kernel` (3×3), `presets` (named kernels,
e.g. "vertical edge", "blur"), `stride` [1], `padding` [0]. Shows the output feature map, the cell being
computed, and the output-size formula.

**✅ `layers`** (D38): freeze the backbone, train the head.
`layers` **required** `[{"name", "params"}]`. A freeze toggle per layer; shows trainable vs. frozen parameter counts.

**✅ `embedding`** (D40): words as vectors.
`words` **required** `[{"word", "x", "y"}]` (2D). Pick two words: shows their cosine similarity and each word's
nearest neighbours; points are draggable.

**✅ `gridworld`** (D43): value iteration.
`rows`, `cols` [4, 4], `rewards` **required** `{"r,c": value}`, `walls` (list of `"r,c"`), `gamma` (range),
`stepReward` [0]. **One sweep** / **Run** / **Reset**; shows each state's value and the greedy policy as arrows.

### Phase 5
**✅ `latency`** (D46): p50 vs. p95.
`median` [40] (ms), `spread` (range: lognormal σ), `requests` [500], `seed` [42]. Shows a histogram and the
p50/p95/p99 markers.

**✅ `drift`** (D47): PSI and KS on a shifted feature.
`reference` **required** (values), `shift` (range), `scale` (range), `bins` [10], `alertPsi` [0.2]. Shows both
histograms, PSI, the KS statistic and an alert when PSI ≥ `alertPsi`.

**✅ `fairness`** (D48): one threshold, two groups.
`groups` **required** `[{"name", "scores": [...], "labels": [0/1…]}]` (2 groups), `threshold` (range),
`perGroup` [false: a threshold per group]. Shows each group's selection rate, TPR and FPR, and the
demographic-parity difference.

**✅ `capacity`** (D49): back-of-envelope sizing.
`requestsPerDay` (range), `peakFactor` (range), `latencyMs` (range), `perServerConcurrency` [10]. Shows average
and peak requests per second and the servers needed at peak.

---

## Day → playground map (ML)

Setup and project days (D02, D08, D22, D28, D39, D50) have no playground.

| Day | Playground | Day | Playground | Day | Playground |
|---|---|---|---|---|---|
| 01 | rule-filter | 18 | kmeans (soft) | 35 | depth |
| 03 | correlation | 19 | pca | 36 | poly-fit (α as weight decay) |
| 04 | line-fit ✅ | 20 | tfidf | 37 | convolution |
| 05 | line-fit (metricSwitch) | 21 | bayes | 38 | layers |
| 06 | holdout | 23 | split | 40 | embedding |
| 07 | weighted-sum | 24 | ensemble (bagging) | 41 | softmax (scale = √d) |
| 09 | gradient-descent | 25 | ensemble (boosting) | 42 | softmax (masked word) |
| 10 | poly-fit | 26 | permutation | 43 | gridworld |
| 11 | poly-fit (α) | 27 | search | 44 | minibatch (seedSwitch) |
| 12 | sigmoid ✅ | 29 | weighted-sum (activation) | 45 | holdout (time order) |
| 13 | sigmoid (thresholdSlider) | 30 | backprop ✅ | 46 | latency |
| 14 | prep | 31 | backprop | 47 | drift |
| 15 | classify-2d | 32 | minibatch | 48 | fairness |
| 16 | margin | 33 | softmax | 49 | capacity |
| 17 | kmeans | 34 | gradient-descent (optimizers) | | |

---

## The AI course (v3)

The AI course has a playground only where interacting makes the idea clearer than a diagram (LESSON_STANDARD
§6; the day's `Type:` line in `courses/ai/SYLLABUS.md` names it). The site can't call a model, so every widget
simulates in the browser or replays recorded data.

### ✅ `flow-stepper`: step through a run (D08, D35, D48, D55)
Messages between actors (app, model, tool, person), drawn as a sequence diagram that grows one step at a time:
**Next message**, **Back**, **Run to the end**, **Reset**. Optional sliders set an agent loop's stop rules. The check
happens before each call to the model: the call doesn't happen if it would pass the turn cap or the token
budget, and the run stops there with its reason (D48).

| Setting | Meaning |
|---|---|
| `actors` **required** | 2–5 names, left to right |
| `steps` **required** | 1–30 `{"from", "to", "label", "note"?, "tokens"?}`; `from`/`to` are actors; count a call's `tokens` on the step sent to the model |
| `model` | the actor that counts as the model [the one named "model", else the second] |
| `turns` | a slider range for the most model turns allowed [none]; give it to show the cap |
| `tokens` | a slider range for the run's token budget [none]; give it to show the budget |
| `stopNote` | the line where the run stops ["The loop stops here and returns what it has so far."] |
| `hint` | the line under the title ["Press Next message to send one message at a time."] |

Start it wrong: for D48, set the budget's `initial` below the run's total, so the reader sees the loop stop and
then finds the budget that lets it finish. D55's approve / edit / reject branch isn't supported yet (steps are
linear), so show one path, or add `choices` before D55 is written.

### ✅ `grounding`: keep only what the sources say (D28)
The question, the sources as toggles (in the prompt or not), and the model's claims, each with the quote it cites.
With **Check every quote** on, a claim is kept only if its quote is in its source word for word (ignoring case,
curly quotes and line breaks). Otherwise it's struck. A claim whose source isn't in the prompt is greyed out ("not
in the prompt"). When nothing survives, the answer is "I don't know".

| Setting | Meaning |
|---|---|
| `sources` **required** | 1–8 `{"id", "text", "title"?}`, unique ids |
| `claims` **required** | 1–8 `{"text", "quote", "source"}`; `source` is a source id |
| `question` | shown above the sources |
| `include` | the source ids in the prompt at the start [all] |
| `check` | whether the quote check starts on [false: the reader turns it on] |
| `checkSwitch` | show the check's switch [true] |

### ✅ `cost`: what will this prompt cost? (D07, D18)
Drag the prompt's length in words, and see tokens and price per row (a language or content type, each with
its own tokens-per-word ratio). With `cacheMinTokens`, each row also says whether a prompt that long can be
cached, and with `cachedPerMillion`, what a cache hit costs (D18).

| Setting | Meaning |
|---|---|
| `pricePerMillion` | US dollars per 1M input tokens [2.5] |
| `languages` | 1–6 rows `{"name", "perWord", "color"?}` [English 1.33, Python 1.9, Hindi 3.4] |
| `min`, `max`, `step`, `initial` | the word slider [100, 20,000, 100, 2,000] |
| `cacheMinTokens` | the shortest prompt the provider caches, in tokens [none: no cache column] |
| `cachedPerMillion` | US dollars per 1M cached input tokens, shown as the hit price on rows that can cache [none] |

### Day → playground map (AI)

23 days. ✅ built · ✦ planned · ◇ build only if a diagram can't do the job.

| Day | Playground | Day | Playground | Day | Playground |
|---|---|---|---|---|---|
| 04 | tokenizer ✅ | 23 | embedding ✅ | 46 | judge-agreement ◇ |
| 05 | context-budget ✦ | 25 | chunker ◇ | 48 | flow-stepper ✅ (pilot) |
| 06 | softmax ✅ | 28 | grounding ✅ (pilot) | 49 | context-budget ✦ |
| 07 | cost ✅ | 29 | rank-metrics ✦ | 55 | flow-stepper ✅ (needs `choices`) |
| 08 | flow-stepper ✅ | 31 | rank-metrics ✦ | 69 | attack-defence ◇ |
| 09 | run-compare ✦ (needs recorded outputs, Q4) | 32 | context-budget ✦ | 84 | resilience ◇ |
| 15 | schema-check ◇ | 35 | flow-stepper ✅ | 86 | drift ✅ |
| 18 | cost ✅ | | | 93 | capacity ✅ |

**Planned:**
- **`context-budget`:** the reader packs system text, history, sources and tools into a window and sees the cost
  and what gets cut.
- **`rank-metrics`:** the reader reorders results and sees recall@k and MRR change.
- **`run-compare`:** recorded runs side by side (prompt A/B, effort low/high).
