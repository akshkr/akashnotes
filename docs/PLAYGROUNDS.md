# Playground catalogue

The interactive widgets lessons embed with ```` ```toy <name> ```` + one JSON object (see the
[lesson standard](LESSON_STANDARD.md) §6). This file is the **contract** between lesson writers (who write the
settings) and the blog (which renders them). Every setting is optional unless marked **required**; defaults
are in brackets. All maths runs in the browser on the given data, deterministically (seeded where random).

Status: ✅ built (2026-11-28: all 32 widgets are built and registered).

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

## Day → playground map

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
