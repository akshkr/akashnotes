# Syllabus: Machine Learning in 50 Days

> **Status: draft for the pilot (2026-11-28).** It follows the signed-off plan (`PLAN.md`, v2). Three pilot
> lessons (D04, D12, D30) test this syllabus and `STYLE_GUIDE.md` before the other days are written.
>
> **Conventions:**
> - Each day lists its **main idea** (the one sentence the lesson must land), what to learn, the build, the
>   math with **one worked number** (arithmetic checked), its prerequisites, where it stops, and what's
>   **left out** (not taught that day; it may come up in a later day or not at all).
> - Lessons follow the site-wide [lesson standard](../../docs/LESSON_STANDARD.md). "Build" is a guide: a lesson
>   keeps only the parts its playground and one snippet need.
> - **⚠ verify** marks a claim to check against the pinned library (`REFERENCE.md`) before writing.

## Design rules
1. **One main idea per day**, in the [lesson standard](../../docs/LESSON_STANDARD.md)'s format: no length
   limit, a playground for the idea, a quiz, one short snippet.
2. **Light math:** 1–2 equations a day, each with a symbol table and a worked number; no derivations.
3. **Laptop CPU first:** every script runs in under 2 minutes.
4. **One project per phase**, on a public dataset; each project uses what its phase taught.
5. **Independent of the AI course:** no links to it.

## Phase map

| # | Phase | Days | Project |
|---|---|---|---|
| 1 | Foundations | 1–8 | **D08** bike-share demand (regression) |
| 2 | Supervised & Unsupervised Learning | 9–20 | **D20** SMS spam filter (text classification) |
| 3 | Trees & Ensembles | 21–28 | **D28** credit-default prediction (tabular) |
| 4 | Deep Learning | 29–42 | **D42** clothing-image classifier |
| 5 | ML in Production | 43–50 | **D50** ship and monitor the D28 model |

## Phase 1: Foundations

### D001 · When to Use Machine Learning (and When Not To) · `when_to_use_ml`
- **Why:** You should know when learning from data beats writing rules, and when it doesn't.
- **Main idea:** ML learns rules from examples when hand-written rules are brittle, and labelled examples exist.
- **Learn:** rules vs. a learned filter; training data, features and labels; the map of learning types (supervised, unsupervised, reinforcement); when not to use ML.
- **Build:** a hand-written rule filter vs. a learned filter on a tiny generated message set; the learned one adapts to a new spam trick.
- **Math:** none.
- **Prereqs:** none · **Stops at:** any algorithm detail · **Left out:** self-supervised learning; the formal task/experience/performance definition.

### D002 · Set Up Python, NumPy, pandas and matplotlib · `setup_python_toolkit`
- **Why:** Every later day uses these four tools; one clean setup avoids weeks of friction.
- **Main idea:** load a table, reshape an array, and save one clean chart.
- **Learn:** a virtual environment and the pinned versions; NumPy arrays and vectorized maths; pandas `read_csv`, `.loc`, `groupby`; matplotlib `fig, ax` and `savefig`; pandas 3 habits (reassign; no chained assignment).
- **Build:** a script that loads the bike-share table, prints a summary, and saves the course's first chart.
- **Math:** none.
- **Prereqs:** D01; primers 1–2 if needed · **Stops at:** advanced pandas (multi-index, reshaping) · **Left out:** vectorization timings; why chained assignment silently does nothing in pandas 3.

### D003 · Explore Data Before Modelling · `explore_data`
- **Why:** Most model bugs are data bugs you could have seen in a chart.
- **Main idea:** look at distributions and relationships before you train anything.
- **Learn:** histograms, scatter plots, a time plot; summary statistics; correlation and its limits (not causation; only linear); spotting outliers and leaky columns.
- **Build:** a plotted data report for the bike-share data: target distribution, rentals by hour, temperature vs. rentals, a correlation table.
- **Math:** Pearson correlation $r$. Worked: the points (1, 2), (2, 4), (3, 6) give $r = 1.0$.
- **Prereqs:** D02 · **Stops at:** statistical tests · **Left out:** Spearman rank correlation; robust outlier rules.

### D004 · Fit Your First Model: a Straight Line · `first_model_straight_line`
- **Why:** A line is the simplest model, and every idea later (parameters, loss, fitting) appears here first.
- **Main idea:** a line predicts one number from one feature; "fitting" means choosing its slope and intercept.
- **Learn:** model, parameter, prediction; fitting by eye, then `LinearRegression`; reading `coef_` and `intercept_`; predicting a new value; what a residual is.
- **Build:** predict hourly rentals from temperature: a hand-picked line, then a fitted one, with its residuals plotted.
- **Math:** $\hat{y} = wx + b$. Worked: $w = 2$, $b = 1$, $x = 3$ gives $\hat{y} = 7$.
- **Prereqs:** D03 · **Stops at:** several features (D07), how the fit is computed (D09) · **Left out:** the closed-form least-squares solution.

### D005 · Measure Error: MSE, RMSE and MAE · `measuring_error`
- **Why:** You can't improve, or compare, a model you can't score.
- **Main idea:** pick the error measure that matches what a miss costs you.
- **Learn:** residuals → MAE, MSE, RMSE; why squaring punishes big misses; a baseline that always predicts the mean; `root_mean_squared_error`; $R^2$ in one paragraph.
- **Build:** metric functions written from scratch, checked against scikit-learn, comparing D04's line with the mean baseline.
- **Math:** $\text{MAE} = \frac{1}{n}\sum |y_i - \hat{y}_i|$, $\text{RMSE} = \sqrt{\frac{1}{n}\sum (y_i - \hat{y}_i)^2}$. Worked: errors 1, 1, 1, 9 give MAE = 3, RMSE = √21 ≈ 4.58. The one big miss dominates RMSE.
- **Prereqs:** D04 · **Stops at:** classification metrics (D13) · **Left out:** Huber loss; MAPE and its traps; when $R^2$ misleads.

### D006 · Split Data Without Leaking · `splitting_without_leakage`
- **Why:** A score on data the model has seen is a fake score.
- **Main idea:** score on data the model never saw, and split in time order when time matters.
- **Learn:** train/test split; leakage (a feature that contains the answer, and preprocessing on all the data); the chronological split for time-ordered rows; the test set stays locked until the end.
- **Build:** the same model scored with a leaky setup (shuffled hours, a target-derived column) vs. a clean, time-ordered split, showing the gap.
- **Math:** none (the error gap is the lesson).
- **Prereqs:** D05 · **Stops at:** cross-validation (D10), grouped and production splits (D45) · **Left out:** subtle leakage (target encoding, duplicates); nested evaluation.
- **Owns:** train/test split, leakage, time-ordered split.

### D007 · Use Many Features: Multiple Linear Regression · `multiple_linear_regression`
- **Why:** Real targets depend on many inputs at once.
- **Main idea:** each feature gets a weight; the prediction is their weighted sum plus a bias.
- **Learn:** feature vectors and the dot product; reading weights (sign, size, and why units matter); adding features step by step; what a linear model can't capture (curves, interactions).
- **Build:** a rentals model on temperature, humidity, wind and hour; compare its test RMSE with D04's one-feature line.
- **Math:** $\hat{y} = \mathbf{w}\cdot\mathbf{x} + b$. Worked: $\mathbf{w} = (20, -3)$, $\mathbf{x} = (10, 5)$, $b = 40$ gives $\hat{y} = 200 - 15 + 40 = 225$.
- **Prereqs:** D04, D06 · **Stops at:** categorical features (D15), feature scaling (D09) · **Left out:** the matrix form $\hat{\mathbf{y}} = X\mathbf{w}$; collinearity.

### D008 · Project 1: a Bike-Share Demand Baseline · `project_bike_share_baseline`
- **Why:** Put Phase 1 together, end to end, the way you would at work.
- **Main idea:** build an honest baseline and report what it can't do yet.
- **Learn:** frame the problem; drop the leaky rider-count columns (⚠ verify against the dataset docs); time-based split; mean baseline → one feature → many features; a one-page report with charts.
- **Build:** a script and a short Markdown report: test RMSE for three models, a residuals-by-hour chart, and the blind spots (hour treated as a number) that D15 later fixes.
- **Math:** RMSE against the mean baseline (relative improvement).
- **Prereqs:** D01–D07 · **Stops at:** tuning, encoding · **Left out:** cyclical time features (sin/cos of the hour).

## Phase 2: Supervised & Unsupervised Learning

### D009 · Gradient Descent, and Why Scaling Matters · `gradient_descent_and_scaling`
- **Why:** Most models (and every neural network) are trained by gradient descent.
- **Main idea:** a model learns by stepping downhill on its loss; unscaled features make the walk slow and zig-zag.
- **Learn:** the loss as a landscape; the gradient as a slope; the learning rate (too small, too big); standardization; the "lost in fog" analogy.
- **Build:** gradient descent written in NumPy for D07's model, with loss-curve charts for three learning rates, run with and without scaling.
- **Math:** $w \leftarrow w - \eta \frac{\partial L}{\partial w}$; $z = \frac{x - \mu}{\sigma}$. Worked: $w = 0$, gradient $-4$, $\eta = 0.1$ gives $w = 0.4$. $x = 80$, $\mu = 50$, $\sigma = 15$ gives $z = 2$.
- **Prereqs:** D07 · **Stops at:** optimizers beyond plain GD (D34) · **Left out:** batch vs. mini-batch vs. stochastic GD; deriving the MSE gradient.
- **Owns:** gradient descent; feature scaling.

### D010 · Spot Overfitting with Cross-Validation · `overfitting_and_cross_validation`
- **Why:** Training error flatters a model; you need an honest estimate before tuning anything.
- **Main idea:** compare training error with cross-validated error to see overfitting and underfitting.
- **Learn:** polynomial features; underfit vs. overfit; bias vs. variance in plain words; k-fold cross-validation (`cross_val_score`, 5 folds by default); reading the mean and spread of scores.
- **Build:** polynomial degrees 1–12 on a noisy curve, plotting training vs. CV error (the U-shape).
- **Math:** degree-2 features of $x = 3$ are $(3, 9)$; 5-fold CV trains 5 times, each time on 80% of the rows.
- **Prereqs:** D09 · **Stops at:** fixing overfitting (D11) · **Left out:** learning curves; stratified and repeated CV.
- **Owns:** k-fold cross-validation.

### D011 · Regularize with Ridge and Lasso · `ridge_and_lasso`
- **Why:** Penalizing big weights is the cheapest cure for overfitting.
- **Main idea:** a penalty on weight size trades a little bias for much less variance.
- **Learn:** L2 (ridge) shrinks weights; L1 (lasso) zeroes some; the strength α (and `C = 1/strength` in classifiers); scaling before regularizing; `Pipeline`; choosing α by CV.
- **Build:** the D10 degree-12 model, tamed with ridge; a lasso that drops useless features; a weight-path chart; α chosen by CV in a `Pipeline`.
- **Math:** $L = \text{MSE} + \alpha \sum w_j^2$ (ridge) and $\text{MSE} + \alpha \sum |w_j|$ (lasso). Worked: $\mathbf{w} = (2, -1)$, $\alpha = 0.5$ gives a ridge penalty of 2.5 and a lasso penalty of 1.5.
- **Prereqs:** D10 · **Stops at:** elastic net details · **Left out:** elastic net; why L1 produces exact zeros (the diamond picture).
- **Owns:** `Pipeline`; choosing a hyperparameter by CV.

### D012 · Logistic Regression · `logistic_regression`
- **Why:** Most real decisions are yes/no: fraud, spam, churn.
- **Main idea:** squash a linear score into a probability, and train it with log loss.
- **Learn:** why linear regression fails for 0/1 targets; the sigmoid; log loss (confident mistakes cost the most); the decision boundary; `predict_proba`; regularization via `C` (no `penalty=`; scikit-learn 1.8+ uses `l1_ratio`).
- **Build:** a fraud-vs-legit classifier on a small generated transaction set: the sigmoid chart, the boundary chart, and log loss for good and bad predictions.
- **Math:** $p = \sigma(z) = \frac{1}{1 + e^{-z}}$; $L = -[y \ln p + (1 - y)\ln(1 - p)]$. Worked: $z = 3$ gives $p \approx 0.95$; when $y = 1$, $L \approx 0.05$; a confident miss, $p = 0.05$, costs $L \approx 3.0$ (nearly 60× as much).
- **Prereqs:** D09, D11 · **Stops at:** thresholds and metrics (D13), many classes (D33) · **Left out:** maximum-likelihood derivation; odds and log-odds.

### D013 · Classification Metrics and Thresholds · `classification_metrics`
- **Why:** "95% accurate" can still mean "useless"; you need the right score for the decision.
- **Main idea:** moving the threshold trades false alarms for missed positives.
- **Learn:** the confusion matrix; precision, recall, F1; choosing the threshold from the cost of each mistake; `classification_report`.
- **Build:** D12's classifier evaluated at three thresholds, with a precision–recall-vs-threshold chart and a threshold picked for a stated cost.
- **Math:** $P = \frac{TP}{TP + FP}$, $R = \frac{TP}{TP + FN}$, $F_1 = \frac{2PR}{P + R}$. Worked: TP = 8, FP = 2, FN = 4 gives P = 0.80, R ≈ 0.67, F1 ≈ 0.73.
- **Prereqs:** D12 · **Stops at:** curves and imbalance (D14) · **Left out:** $F_\beta$; cost-weighted thresholds.
- **Owns:** threshold tuning; precision/recall.

### D014 · Imbalanced Classes: ROC and PR Curves · `imbalanced_classes`
- **Why:** When one class is rare, accuracy lies, and most real problems are imbalanced.
- **Main idea:** judge rare-class models with PR curves and fix them with class weights, not accuracy.
- **Learn:** the "always say no" baseline; ROC curve and AUC; PR curve and average precision (and why PR is the honest one for rare classes); `class_weight="balanced"`.
- **Build:** a 13%-positive dataset: accuracy vs. PR-AUC for a naive model and a weighted one, with ROC and PR charts.
- **Math:** $\text{FPR} = \frac{FP}{FP + TN}$. Worked: FP = 5, TN = 95 gives FPR = 0.05. A "never positive" model on 13% positives scores 87% accuracy and 0 recall.
- **Prereqs:** D13 · **Stops at:** resampling methods · **Left out:** SMOTE and its caveats; probability calibration.

### D015 · Prepare Messy Tabular Data · `tabular_preprocessing`
- **Why:** Real tables have gaps and text categories; models need numbers, prepared without leaks.
- **Main idea:** fill gaps, encode categories and scale columns inside one leak-free pipeline.
- **Learn:** `SimpleImputer` (mean is the default; median is safer); `OneHotEncoder(handle_unknown="ignore")`; `ColumnTransformer`; why preprocessing is fitted on training rows only; `set_output(transform="pandas")`.
- **Build:** revisit Project 1: treat hour and weather as categories, and see the RMSE drop. Plus a small messy table with missing values.
- **Math:** the median of 2, 4, (missing), 10 is 4; one-hot of 3 categories gives 3 columns (each row has a single 1).
- **Prereqs:** D06, D11 · **Stops at:** target encoding · **Left out:** ordinal vs. one-hot; target encoding and its leakage risk.
- **Owns:** imputation, one-hot encoding, `ColumnTransformer`.

### D016 · Predict by Distance: k-Nearest Neighbours · `k_nearest_neighbours`
- **Why:** Some of the best baselines just ask, "what did similar examples do?"
- **Main idea:** similar inputs get similar answers, as long as the features are scaled.
- **Learn:** distance; voting and averaging; choosing $k$ (small = jumpy, large = blurry); why scaling decides who's "near"; the curse of dimensionality.
- **Build:** k-NN with and without scaling (a big accuracy gap); a decision-region chart for $k$ = 1, 5 and 25.
- **Math:** $d = \sqrt{\sum (a_i - b_i)^2}$. Worked: (0, 0) to (3, 4) gives $d = 5$.
- **Prereqs:** D09, D15 · **Stops at:** SVMs · **Left out:** support vector machines (margin, kernels); fast neighbour search.

### D017 · Group Unlabeled Data with k-Means · `k_means_clustering`
- **Why:** Often there are no labels, only a question like "what kinds of customers do we have?"
- **Main idea:** find groups by moving each centre to the middle of its points until nothing changes.
- **Learn:** unsupervised learning; centroids; assign → update; inertia; picking $k$ with the elbow and silhouette; scaling again.
- **Build:** cluster bike-share hours into usage patterns; an elbow chart and a chart of each cluster's profile.
- **Math:** $J = \sum_k \sum_{x \in C_k} \lVert x - \mu_k \rVert^2$. Worked: points 1 and 3 with centre 2 give $J = 1 + 1 = 2$.
- **Prereqs:** D16 · **Stops at:** density-based clustering · **Left out:** k-means++; DBSCAN; Gaussian mixtures.

### D018 · Compress Features with PCA · `pca`
- **Why:** Many columns carry overlapping information; fewer, better ones are faster and easier to see.
- **Main idea:** keep the few directions that hold most of the variation.
- **Learn:** variance as information; principal components as new axes; explained variance; projecting to 2D for plots; PCA before a model (speed vs. accuracy).
- **Build:** PCA on a 64-pixel digit dataset bundled with scikit-learn: an explained-variance chart, a 2D map, and a model trained on 10 components vs. all 64.
- **Math:** explained-variance ratio $= \lambda_k / \sum_j \lambda_j$. Worked: variances 8 and 2 mean the first component keeps 80%.
- **Prereqs:** D17 · **Stops at:** nonlinear embeddings · **Left out:** the SVD view; t-SNE and UMAP (for plots only).

### D019 · Turn Text into Features: Bag-of-Words and TF-IDF · `text_features_tfidf`
- **Why:** Models need numbers; text needs a way in.
- **Main idea:** count words, weight rare ones up, and feed the vectors to a linear model.
- **Learn:** tokens and vocabulary; bag-of-words; TF-IDF (scikit-learn's smoothed formula); sparse matrices; n-grams; a text `Pipeline`.
- **Build:** TF-IDF + logistic regression on a small message set; the top-weighted words per class as a chart.
- **Math:** textbook $\text{tfidf} = \text{tf}\cdot\log\frac{N}{df}$. Worked (log base 10): tf = 2, N = 100, df = 10 gives 2. Note that scikit-learn uses $\ln\frac{1 + N}{1 + df} + 1$ and then normalizes each row (⚠ verify the exact formula in the pinned docs).
- **Prereqs:** D12, D15 · **Stops at:** embeddings (D40) · **Left out:** character n-grams; hashing vectorizer; sublinear TF.
- **Owns:** TF-IDF text features.

### D020 · Project 2: an SMS Spam Filter · `project_sms_spam_filter`
- **Why:** Ship a text classifier the way a team would.
- **Main idea:** a strong text classifier is a clean split, TF-IDF, a tuned threshold and a hard look at its mistakes.
- **Learn:** deduplicate *before* splitting; stratified split; TF-IDF + logistic regression pipeline; threshold for a stated cost; error analysis.
- **Build:** a spam filter with a PR curve, a chosen threshold, and a table of its worst false positives and false negatives. Stretch: a k-NN baseline.
- **Math:** precision and recall at the chosen threshold.
- **Prereqs:** D10–D19 · **Stops at:** deep text models · **Left out:** Naive Bayes as a comparison.

## Phase 3: Trees & Ensembles

### D021 · How a Decision Tree Picks a Split · `decision_tree_splits`
- **Why:** Trees are the backbone of the strongest tabular models.
- **Main idea:** a tree asks the question that makes each side purest, then repeats.
- **Learn:** nodes, splits and leaves; Gini impurity; searching thresholds; reading a printed tree; trees need no scaling.
- **Build:** a split chosen by hand on 8 rows, then `DecisionTreeClassifier`, drawn and explained.
- **Math:** $G = 1 - \sum_k p_k^2$. Worked: 3 spam and 1 ham give $G = 1 - (0.75^2 + 0.25^2) = 0.375$.
- **Prereqs:** D13 · **Stops at:** depth control (D22) · **Left out:** entropy and information gain. entropy".

### D022 · Control Tree Depth; Regression Trees · `tree_depth_and_regression_trees`
- **Why:** An unlimited tree memorizes its training data.
- **Main idea:** depth and leaf-size limits stop memorizing; leaves can also predict numbers.
- **Learn:** `max_depth`, `min_samples_leaf`; depth vs. train/CV error; regression trees split to reduce variance; their step-shaped predictions.
- **Build:** a depth-vs-error chart; a regression tree on bike-share data next to D07's linear model.
- **Math:** leaf variance. Worked: leaf values 10 and 14 have mean 12 and variance 4.
- **Prereqs:** D10, D21 · **Stops at:** ensembles (D23) · **Left out:** cost-complexity pruning (`ccp_alpha`).

### D023 · Bagging and Random Forests · `random_forests`
- **Why:** One tree is unstable; many varied trees are reliable.
- **Main idea:** averaging many trees, each trained on a different sample, cuts variance.
- **Learn:** bootstrap samples; random feature choice at each split (`max_features="sqrt"` by default for classifiers); out-of-bag score; more trees vs. diminishing returns.
- **Build:** one tree vs. a forest on Phase 3 data; a chart of number-of-trees vs. score; the OOB score vs. CV.
- **Math:** the chance a row is left out of a bootstrap sample is $(1 - 1/n)^n$, which approaches 36.8% as $n$ grows. Worked: $n = 100$ gives $0.99^{100} \approx 0.366$, so about 37 rows are out-of-bag.
- **Prereqs:** D22 · **Stops at:** boosting (D24) · **Left out:** extra trees; why averaging reduces variance.

### D024 · Boosting: Learning from Mistakes · `boosting`
- **Why:** Boosted trees win most tabular competitions and production systems.
- **Main idea:** each small tree fixes the errors left by the trees before it.
- **Learn:** residuals; adding shallow trees one at a time; the learning rate (shrinkage); boosting vs. bagging.
- **Build:** boosting written by hand with three shallow regression trees, plotting the fit after each one; then scikit-learn's `GradientBoostingRegressor` gives the same picture.
- **Math:** $\hat{y}^{(m)} = \hat{y}^{(m-1)} + \eta\, h_m(x)$. Worked: $y = 10$, $\hat{y} = 7$ leaves a residual of 3; a tree predicting 3 with $\eta = 0.1$ gives $7.3$.
- **Prereqs:** D23 · **Stops at:** fast histogram boosting (D25) · **Left out:** AdaBoost; second-order (Newton) boosting.

### D025 · Gradient-Boosted Trees in Practice · `gradient_boosted_trees`
- **Why:** This is the strong default model for tables, so learn to use it well.
- **Main idea:** histogram-based boosting is fast and strong, and early stopping picks the number of trees for you.
- **Learn:** `HistGradientBoostingClassifier` (255 bins; early stopping on automatically for large data; native missing values; `categorical_features="from_dtype"`); key knobs (learning rate, depth, leaves).
- **Build:** boosting on Phase 3 data vs. the forest; the validation-loss curve with the early-stopping point.
- **Math:** binning: 30,000 values into 255 bins means sorting only 255 split candidates per feature.
- **Prereqs:** D24 · **Stops at:** third-party libraries · **Left out:** XGBoost, LightGBM, CatBoost trade-offs; monotonic constraints.
- **Owns:** early stopping.

### D026 · Explain a Model's Predictions · `explaining_models`
- **Why:** Stakeholders, regulators and you yourself need to know *why* a model decides.
- **Main idea:** measure which features matter, and how predictions move as a feature changes.
- **Learn:** impurity importance and its bias; permutation importance on held-out data; partial dependence plots; correlated-feature pitfalls.
- **Build:** permutation importance and partial-dependence charts for the D25 model.
- **Math:** importance = score drop after shuffling. Worked: AUC 0.85 → 0.72 gives an importance of 0.13.
- **Prereqs:** D25 · **Stops at:** SHAP · **Left out:** SHAP values; ICE curves.

### D027 · Tune Within a Budget · `tuning_within_a_budget`
- **Why:** Tuning can eat days of compute; spend it where it pays.
- **Main idea:** random search and successive halving find good settings for a fixed compute budget.
- **Learn:** grid vs. random search; `RandomizedSearchCV`; successive halving (still experimental: needs its enabling import, ⚠ verify); budgets; keeping the test set out.
- **Build:** tune the D25 model with random search and halving at equal time budgets, and compare the results.
- **Math:** the chance that $k$ random tries hit the top 5% is $1 - 0.95^k$. Worked: $k = 60$ gives about 95%.
- **Prereqs:** D25 · **Stops at:** Bayesian optimization · **Left out:** Bayesian optimization; nested CV.
- **Owns:** random search and successive halving.

### D028 · Project 3: a Credit-Default Model · `project_credit_default`
- **Why:** Bring Phase 3 together on a real risk problem.
- **Main idea:** beat a simple baseline, and explain why the winner wins.
- **Learn:** clean the undocumented category codes; logistic baseline → forest → boosting, under one CV protocol; PR-AUC for an imbalanced target; an explanation report.
- **Build:** a model comparison table, the tuned boosting model, and its importance and dependence charts, saved for Phase 5.
- **Math:** PR-AUC comparison.
- **Prereqs:** D21–D27 · **Stops at:** fairness (D48) · **Left out:** profit-weighted thresholds; calibration plots.

## Phase 4: Deep Learning

### D029 · From Neurons to a Multilayer Perceptron · `neurons_to_mlp`
- **Why:** Neural networks power images, text and speech; they start from a simple unit.
- **Main idea:** stacking linear layers with nonlinear activations lets a model bend its decision boundary.
- **Learn:** the neuron (weighted sum + activation); ReLU and sigmoid; layers; why no activation means "still linear"; an MLP from scikit-learn on a curved dataset.
- **Build:** logistic regression vs. an MLP on two interleaved half-moons, with both decision-boundary charts.
- **Math:** $a = \text{ReLU}(\mathbf{w}\cdot\mathbf{x} + b)$. Worked: $w = 2$, $x = 1$, $b = -3$ gives $z = -1$, so $a = 0$.
- **Prereqs:** D12 · **Stops at:** training internals (D30) · **Left out:** the universal approximation idea; GELU.

### D030 · Backpropagation by Hand · `backpropagation_by_hand`
- **Why:** Every network learns by backprop; understanding it removes the magic.
- **Main idea:** gradients flow backward through a network by multiplying local slopes.
- **Learn:** the forward pass; the chain rule; a computational graph; local derivatives; one weight update; checking a gradient numerically.
- **Build:** a two-weight network with one neuron per layer, worked forward and backward by hand, then checked in plain Python with finite differences.
- **Math:** $\frac{\partial L}{\partial w_1} = \frac{\partial L}{\partial \hat{y}} \cdot \frac{\partial \hat{y}}{\partial h} \cdot \frac{\partial h}{\partial w_1}$. Worked: $(-2)(0.5)(3) = -3$.
- **Prereqs:** D09, D29; primer 4 if needed · **Stops at:** matrix form; autograd (D31) · **Left out:** vectorized backprop; forward- vs. reverse-mode differentiation.

### D031 · PyTorch Basics: Tensors and Autograd · `pytorch_tensors_autograd`
- **Why:** PyTorch computes the gradients you derived by hand, for any size of network.
- **Main idea:** build a computation with tensors, call `.backward()`, and read the gradients.
- **Learn:** tensors, dtypes and devices; `requires_grad`; `.backward()` and `.grad`; zeroing gradients; D09's gradient descent rewritten with autograd.
- **Build:** D09's linear-model training loop in PyTorch, matching the NumPy result.
- **Math:** $y = x^2 \Rightarrow \frac{dy}{dx} = 2x$. Worked: at $x = 3$, `x.grad` is 6.
- **Prereqs:** D09, D30 · **Stops at:** `nn.Module` (D32) · **Left out:** the autograd graph; `detach()` vs. `no_grad()`.

### D032 · The Training Loop · `training_loop`
- **Why:** Every PyTorch model trains with the same few steps; master them once.
- **Main idea:** forward, loss, backward, step, zero, repeated over batches, with a separate evaluation pass.
- **Learn:** `Dataset`, `DataLoader`; `nn.Module` and `nn.Sequential`; an optimizer; epochs and batches; `model.eval()` + `torch.no_grad()` for validation; saving a `state_dict`.
- **Build:** an MLP trained on a tabular task, with train and validation loss curves.
- **Math:** steps per epoch $= \lceil N / B \rceil$. Worked: $N = 1000$, $B = 64$ gives 16.
- **Prereqs:** D31 · **Stops at:** choosing losses (D33) · **Left out:** a custom `collate_fn`; mixed precision.
- **Owns:** the PyTorch training loop.

### D033 · Losses, Logits and Softmax · `losses_logits_softmax`
- **Why:** The wrong output layer or loss silently ruins training.
- **Main idea:** match the output layer and the loss to the task, and feed the loss raw logits.
- **Learn:** MSE for regression; `BCEWithLogitsLoss` for yes/no; softmax and `CrossEntropyLoss` for many classes; logits; multiclass metrics (macro vs. micro).
- **Build:** a 10-class Fashion-MNIST MLP baseline, plus a demo of the "softmax applied twice" bug.
- **Math:** $p_k = \frac{e^{z_k}}{\sum_j e^{z_j}}$; $L = -\ln p_y$. Worked: logits (2, 1, 0) give probabilities ≈ (0.67, 0.24, 0.09); when the true class is the first, $L \approx 0.41$.
- **Prereqs:** D12, D32 · **Stops at:** optimizer choice (D34) · **Left out:** the log-sum-exp trick; label smoothing.
- **Owns:** softmax and cross-entropy.

### D034 · Optimizers and Learning-Rate Schedules · `optimizers_and_schedules`
- **Why:** The optimizer decides how fast, and whether, a network learns.
- **Main idea:** momentum-style optimizers and a decaying learning rate reach a good minimum faster.
- **Learn:** SGD; momentum; Adam/AdamW in plain words; a cosine schedule; a learning-rate sweep.
- **Build:** the D33 model trained with SGD, momentum and AdamW, overlaid on one loss chart.
- **Math:** $v_t = \beta v_{t-1} + g_t$. Worked: $\beta = 0.9$, $v_0 = 1$, $g_1 = 0.5$ gives $v_1 = 1.4$.
- **Prereqs:** D09, D33 · **Stops at:** optimizer internals · **Left out:** Adam's bias correction; one-cycle schedules.

### D035 · Keep Deep Nets Trainable · `trainable_deep_nets`
- **Why:** Deeper networks often fail to train at all, and you need to see why.
- **Main idea:** bad scales make gradients vanish or explode; good initialization and normalization fix them.
- **Learn:** vanishing/exploding gradients (a demo); He initialization; batch normalization; gradient-norm monitoring.
- **Build:** a 10-layer MLP with naive init vs. He init vs. BatchNorm, charting per-layer gradient sizes.
- **Math:** He init $\sigma = \sqrt{2 / n_{in}}$. Worked: $n_{in} = 128$ gives $\sigma = 0.125$.
- **Prereqs:** D34 · **Stops at:** residual connections · **Left out:** Xavier init; LayerNorm; gradient clipping; residual connections.

### D036 · Regularize Networks: Dropout and Weight Decay · `dropout_and_weight_decay`
- **Why:** Networks have enough capacity to memorize anything.
- **Main idea:** make the net rely on no single unit, and keep its weights small.
- **Learn:** dropout (train vs. eval behaviour); weight decay in AdamW; early stopping recapped (owned by D25).
- **Build:** an overfitting MLP fixed by dropout and weight decay, with train/validation curves for each.
- **Math:** inverted dropout scales kept activations by $\frac{1}{1 - p}$. Worked: $p = 0.5$ turns a kept 2.0 into 4.0.
- **Prereqs:** D35 · **Stops at:** augmentation (D38) · **Left out:** L2 vs. decoupled weight decay; mixup.

### D037 · Convolutional Networks · `convolutional_networks`
- **Why:** Images have local patterns that dense layers waste parameters on.
- **Main idea:** small filters slide over an image to find edges, then shapes, then objects.
- **Learn:** convolution, kernels and feature maps; stride and padding; pooling; parameter sharing; output-size arithmetic.
- **Build:** a hand-made edge filter applied to an image, then `nn.Conv2d` feature maps visualized.
- **Math:** $O = \lfloor \frac{W - K + 2P}{S} \rfloor + 1$. Worked: $W = 28$, $K = 3$, $P = 0$, $S = 1$ gives $O = 26$.
- **Prereqs:** D32 · **Stops at:** full classifier (D38) · **Left out:** receptive fields; depthwise-separable convolutions.

### D038 · Build a CNN Image Classifier · `cnn_image_classifier`
- **Why:** Put convolution to work on a real image task.
- **Main idea:** a small CNN with simple augmentation beats an MLP on images.
- **Learn:** a conv–pool–dense stack; parameter counting; augmentation (flips, small shifts) applied to training data only; CPU-sized training.
- **Build:** a CNN on Fashion-MNIST vs. the D33 MLP, with and without augmentation.
- **Math:** conv parameters $(K^2 C_{in} + 1) C_{out}$. Worked: 3×3, 1 → 16 channels gives 160.
- **Prereqs:** D33, D36, D37 · **Stops at:** pretrained models (D39) · **Left out:** ResNet-style blocks.
- **Owns:** image augmentation.

### D039 · Transfer Learning · `transfer_learning`
- **Why:** With little data, reuse what a big network already learned.
- **Main idea:** freeze a pretrained network's feature layers and train only a new head.
- **Learn:** pretrained weights (`weights=…`, not `pretrained=`; ⚠ verify); freezing parameters; matching the input format (3 channels, resizing, normalization); trainable vs. frozen parameter counts.
- **Build:** a small pretrained CNN as a frozen feature extractor on a small resized subset, compared with D38's model. CPU-sized (the weights are a one-time download).
- **Math:** trainable parameters before and after freezing.
- **Prereqs:** D38 · **Stops at:** full fine-tuning · **Left out:** unfreezing with lower learning rates; domain shift.

### D040 · Embeddings: Tokens as Vectors · `embeddings`
- **Why:** Words and IDs aren't numbers; embeddings give them learned meaning.
- **Main idea:** learn a vector per token, so similar tokens end up close together.
- **Learn:** `nn.Embedding` as a lookup table; pooling a sequence (mean); a small text classifier; cosine similarity between learned vectors; why order still matters (a motivation for D41).
- **Build:** an embedding-bag text classifier on D20's messages, with nearest-neighbour words after training.
- **Math:** table size $V \times D$. Worked: $V = 5{,}000$, $D = 32$ gives 160,000 parameters.
- **Prereqs:** D19, D32 · **Stops at:** recurrent networks · **Left out:** RNN/LSTM equations; word2vec.

### D041 · Self-Attention from Scratch · `self_attention`
- **Why:** Attention is the core of modern sequence models.
- **Main idea:** each token builds its new vector by mixing in the others, weighted by relevance.
- **Learn:** queries, keys and values; scaled dot-product attention; the softmax over scores; an attention-weights heatmap.
- **Build:** 3-token attention worked by hand, then about 10 lines of PyTorch matching it.
- **Math:** $\text{Attn}(Q, K, V) = \text{softmax}\left(\frac{QK^\top}{\sqrt{d_k}}\right)V$. Worked: $d_k = 4$ scales the scores by $\frac{1}{2}$.
- **Prereqs:** D33, D40 · **Stops at:** multi-head attention, full transformers · **Left out:** multi-head attention; positional encodings; the transformer block.

### D042 · Project 4: a Clothing-Image Classifier · `project_clothing_classifier`
- **Why:** Train, tune and diagnose a real image model.
- **Main idea:** tune a CNN, then diagnose what it confuses and why.
- **Learn:** a train/validation/test protocol; a small tuning sweep; the 10×10 confusion matrix; an error gallery; per-class precision and recall.
- **Build:** a tuned CNN, its confusion matrix, an error gallery of look-alike classes, and a saved model.
- **Math:** per-class precision from the confusion matrix.
- **Prereqs:** D32–D39 · **Stops at:** deployment (Phase 5) · **Left out:** test-time augmentation; saliency maps.

## Phase 5: ML in Production

### D043 · From Notebook to Reproducible Script · `reproducible_training`
- **Why:** A model you can't rebuild is a model you can't trust or fix.
- **Main idea:** same inputs, same model, every run.
- **Learn:** seeds everywhere; a config file; a small package layout; a data hash; one command to train.
- **Build:** the D28 notebook-style code refactored into `train.py` + config, producing identical metrics twice.
- **Math:** none.
- **Prereqs:** D28 · **Stops at:** data-versioning tools · **Left out:** DVC; containers.

### D044 · Track Experiments · `experiment_tracking`
- **Why:** "Which run was best, and with what settings?" needs an answer months later.
- **Main idea:** log every run's parameters, metrics and artifacts, so model choices can be audited.
- **Learn:** local MLflow (⚠ verify APIs against the pinned version): runs, params, metrics, artifacts; comparing runs; picking a model fairly.
- **Build:** the D43 script logging to a local MLflow store, plus a comparison of several runs.
- **Math:** none.
- **Prereqs:** D43 · **Stops at:** remote tracking servers · **Left out:** the model registry.

### D045 · Validate for Production Data · `production_validation`
- **Why:** Production data arrives in time order and in groups; random splits overstate your score.
- **Main idea:** time order and groups change how you must split.
- **Learn:** `TimeSeriesSplit`; `GroupKFold`; train–serving skew; a leakage audit checklist.
- **Build:** the same model scored with random, time-based and grouped CV, showing how far the estimates move.
- **Math:** none.
- **Prereqs:** D06, D10, D43 · **Stops at:** online experiments · **Left out:** purged/embargoed CV; A/B tests.

### D046 · Serve a Model Behind an API · `serving_a_model`
- **Why:** A model only helps once something can call it.
- **Main idea:** ship the whole pipeline, and validate every request.
- **Learn:** saving a pipeline with joblib (never load untrusted pickles); FastAPI + Pydantic request models (⚠ verify against the pinned versions); latency (p50/p95).
- **Build:** a `/predict` endpoint for the D43 model, with input validation and a latency check.
- **Math:** p50 vs. p95 over 100 calls.
- **Prereqs:** D43 · **Stops at:** containers, scaling · **Left out:** skops/ONNX safe serialization; batching.
- **Owns:** model serialization.

### D047 · Detect Drift · `drift_detection`
- **Why:** Models decay silently when the world changes.
- **Main idea:** watch inputs and outputs, so you catch decay before your users do.
- **Learn:** data drift vs. concept drift; PSI and the KS test with NumPy/SciPy; prediction-distribution checks; alert thresholds; retraining triggers.
- **Build:** a drift report comparing training data with a simulated shifted batch.
- **Math:** $\text{PSI} = \sum (p_i - q_i)\ln\frac{p_i}{q_i}$. Worked: one bin moving from 0.20 to 0.35 contributes about 0.084.
- **Prereqs:** D46 · **Stops at:** monitoring platforms · **Left out:** why KS p-values mislead on huge samples.

### D048 · Fairness and Model Cards · `fairness_and_model_cards`
- **Why:** Models can treat groups differently; you need to measure it and say so.
- **Main idea:** measure outcome gaps across groups, and write down the model's limits.
- **Learn:** group metrics (selection rate, recall by group); demographic parity difference; trade-offs between fairness definitions; a one-page model card.
- **Build:** a group-metrics table and chart for the D28 model, plus its model card.
- **Math:** demographic parity difference. Worked: approval rates of 0.60 and 0.42 give 0.18.
- **Prereqs:** D28 · **Stops at:** legal frameworks · **Left out:** equalized odds; why not all fairness metrics can hold at once.

### D049 · Design an ML System · `ml_system_design`
- **Why:** Interviews and real projects ask you to design the whole system, not just a model.
- **Main idea:** walk one problem from business goal to monitoring, with a clear framework.
- **Learn:** a design framework (goal → metric → data → baseline → model → serving → monitoring); back-of-envelope sizing; trade-offs to state out loud.
- **Build:** one complete written design (e.g. a fraud-scoring service), with a Mermaid architecture diagram.
- **Math:** 10 million requests a day ≈ 116 requests a second on average.
- **Prereqs:** D43–D48 · **Stops at:** a second case study · **Left out:** a recommender-system design.

### D050 · Project 5: Ship and Monitor the Credit Model · `project_ship_and_monitor`
- **Why:** Close the loop: a trained model becomes a monitored service.
- **Main idea:** a model is production-ready when it's reproducible, served, monitored and documented.
- **Learn:** reuse D43–D48: train script, tracked run, API, drift check, model card.
- **Build:** the D28 model as a FastAPI service, with a tracked training run, a drift report on a shifted batch and a model card.
- **Math:** PSI on the shifted batch; p95 latency.
- **Prereqs:** D43–D49 · **Stops at:** cloud deployment · **Left out:** canary releases; automated retraining.

## Appendix primers (outside the 50 days)
Optional, about 20 minutes each, written after the pilot. The paths are fixed now so lessons can link them
(`course_qa` counts a link to one of these as "not written yet", not as broken):
1. `Appendix_Primers/A01_python_refresher.md`: functions, lists and dicts, comprehensions, `pathlib`.
2. `Appendix_Primers/A02_numpy_pandas.md`: NumPy and pandas basics.
3. `Appendix_Primers/A03_vectors_dot_products.md`: vectors and dot products.
4. `Appendix_Primers/A04_derivatives_probability.md`: derivatives and basic probability.
