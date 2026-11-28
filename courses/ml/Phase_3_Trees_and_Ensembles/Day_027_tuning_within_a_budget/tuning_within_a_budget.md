# Tune Within a Budget

Your boosted model has four knobs worth tuning. Five values for each makes 625 settings, and with 3-fold
cross-validation that's 1,875 fits. You need a good setting without paying for every one.

## The idea

A **hyperparameter** is a setting you choose before training, such as the learning rate. One full choice of
them is a **candidate**. Tuning tests candidates by cross-validation
([D10](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_010_overfitting_and_cross_validation/overfitting_and_cross_validation.md))
and keeps the best.

**Grid search**, as in [D11](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_011_ridge_and_lasso/ridge_and_lasso.md),
tries every combination of a few values per knob. It has two problems. Its cost multiplies with each knob
you add. And usually only one or two knobs matter, so most of its tries repeat the same few values of them.

Two methods spend a fixed **budget** (the compute you allow, decided up front) better:

- **Random search** draws each candidate at random from ranges you give. Every try tests a fresh value of
  every knob, so the knobs that matter get many values.
- **Successive halving** trains many candidates on a small slice of the rows. It keeps the best third, gives
  them three times the rows, and repeats. Weak candidates drop out cheaply.

Both pick by cross-validation on the training rows only. The test set stays out until the very end, scored
once.

## A tiny example

You have 9 tries for two knobs: the learning rate, which matters, and a second knob, which barely does.

- A 3 × 3 grid tests only 3 learning rates, each three times.
- 9 random tries test 9 different learning rates.

Now halving with 9 candidates, a factor of 3, and 9,000 rows:

| Round | Candidates | Rows each | Rows used |
|---|---|---|---|
| 1 | 9 | 1,000 | 9,000 |
| 2 | 3 | 3,000 | 9,000 |
| 3 | 1 | 9,000 | 9,000 |

That's 27,000 rows in total. Training all 9 on the full 9,000 rows would use 81,000, three times as much.

## The formula

How many random tries do you need? Each one lands in the best fraction $q$ of the space with chance $q$. So
the chance that at least one of $k$ tries does is:

$$P = 1 - (1 - q)^k$$

| Symbol | Meaning |
|---|---|
| $P$ | the chance that at least one try lands in the best fraction |
| $q$ | that fraction of the search space, e.g. 0.05 for the top 5% |
| $k$ | the number of random tries |

Worked: for the top 5% with $k = 60$, $P = 1 - 0.95^{60} = 1 - 0.046 \approx 0.95$. With $k = 20$ it's
$1 - 0.36 = 0.64$. The count doesn't depend on how many knobs there are.

## Try it

```toy search
{"title": "Spend the same budget two ways",
 "budget": {"min": 4, "max": 36, "step": 1, "initial": 9},
 "seed": 42}
```

At 9 trials, the 3 × 3 grid tests 3 values of A (the knob that matters) and its best score is 0.551. Random search tests 9 values and
reaches 0.900. Raise **budget (trials)** to 36: the 6 × 6 grid scores only 0.717, worse than its 0.877 at 16,
because its values of A step over the narrow good band.

## In code

This tunes the boosting model from [D25](../Day_025_boosting/boosting.md) on the Phase 3 split. The budget is
counted in rows: candidates times the rows each one trains on (both searches then run 3 folds). Rows, not
seconds, because a row count is the same on every laptop and time isn't. Random search
gets 20 candidates on all 24,000 training rows.

```python
# script_id: day_027_tuning_within_a_budget/tune
import os
from pathlib import Path

import pandas as pd
from scipy.stats import loguniform, randint
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import RandomizedSearchCV, cross_val_score, train_test_split

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "credit_default" / "default_of_credit_card_clients.csv")
df = df.drop(columns="ID").rename(columns={"default payment next month": "default"})
X, y = df.drop(columns="default"), df["default"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)

model = HistGradientBoostingClassifier(random_state=42)          # the D25 model
space = {"learning_rate": loguniform(0.01, 0.3), "max_leaf_nodes": randint(4, 64),
         "min_samples_leaf": randint(20, 500), "l2_regularization": loguniform(0.01, 100)}
default_cv = cross_val_score(model, X_train, y_train, cv=3, scoring="roc_auc").mean()
print(f"default settings: CV AUC {default_cv:.3f}")

rand = RandomizedSearchCV(model, space, n_iter=20, cv=3, scoring="roc_auc", n_jobs=-1, random_state=42)
rand.fit(X_train, y_train)
scores = rand.cv_results_["mean_test_score"]
print(f"random: 20 candidates x {len(X_train):,} rows = {20 * len(X_train):,} rows")
print(f"  CV AUC from {scores.min():.3f} to {scores.max():.3f}")
print("  best:", ", ".join(f"{k}={v:.3g}" for k, v in rand.best_params_.items()))
```

```text
default settings: CV AUC 0.779
random: 20 candidates x 24,000 rows = 480,000 rows
  CV AUC from 0.769 to 0.784
  best: l2_regularization=0.0921, learning_rate=0.102, max_leaf_nodes=47, min_samples_leaf=283
```

`loguniform(0.01, 0.3)` draws as many values between 0.01 and 0.03 as between 0.1 and 0.3, which suits
knobs whose effect grows by ratios. `randint(4, 64)` draws whole numbers from 4 to 63.

Halving gets 60 candidates. Starting at 2,666 rows, a ninth of the data, makes its three rounds add up to
about the same budget.

```python
# script_id: day_027_tuning_within_a_budget/tune
from sklearn.experimental import enable_halving_search_cv  # noqa: F401
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import HalvingRandomSearchCV

halv = HalvingRandomSearchCV(model, space, n_candidates=60, factor=3, min_resources=2_666, cv=3,
                             scoring="roc_auc", n_jobs=-1, random_state=42)
halv.fit(X_train, y_train)
for k, r in zip(halv.n_candidates_, halv.n_resources_):
    print(f"halving round: {k:2d} candidates x {r:6,} rows = {k * r:,} rows")
print(f"  total {sum(k * r for k, r in zip(halv.n_candidates_, halv.n_resources_)):,} rows")
print("  best:", ", ".join(f"{k}={v:.3g}" for k, v in halv.best_params_.items()))

print(f"best CV AUC: random {rand.best_score_:.3f}, halving {halv.best_score_:.3f}")
winner = max([rand, halv], key=lambda s: s.best_score_)
print(f"winner's test ROC AUC (scored once): {roc_auc_score(y_test, winner.predict_proba(X_test)[:, 1]):.3f}")
```

```text
halving round: 60 candidates x  2,666 rows = 159,960 rows
halving round: 20 candidates x  7,998 rows = 159,960 rows
halving round:  7 candidates x 23,994 rows = 167,958 rows
  total 487,878 rows
  best: l2_regularization=0.63, learning_rate=0.0383, max_leaf_nodes=39, min_samples_leaf=289
best CV AUC: random 0.784, halving 0.783
winner's test ROC AUC (scored once): 0.772
```

For the same rows, halving screened three times as many candidates and finished level with random search.
Both landed at the top: random search's 20 candidates ranged from 0.769 to 0.784.

The test score is the honest part. The untuned model scored 0.781 on this test set in D25, so the 0.005 gain
in CV didn't survive. A search's best CV score is the highest of many noisy scores, so it runs high. Here the
defaults were already near the top; tuning mainly guards against bad settings.

> **Watch out:** halving is still experimental. Without the `enable_halving_search_cv` import first,
> importing `HalvingRandomSearchCV` raises `ImportError`.

## Quick check

```toy quiz
{"questions": [
  {"q": "You have 16 tries and only the learning rate matters. How many learning rates do a 4 × 4 grid and 16 random tries test?",
   "options": ["4 and 16", "16 and 16", "4 and 4"], "answer": 0,
   "why": "The grid repeats each of its 4 learning rates 4 times; every random try draws a new one."},
  {"q": "Halving with a factor of 3 starts 27 candidates on 1,000 rows each. What does round 2 look like?",
   "options": ["27 candidates on 3,000 rows", "9 candidates on 3,000 rows", "9 candidates on 1,000 rows"], "answer": 1,
   "why": "It keeps the best third (9) and gives each three times the rows, so every round costs about 27,000 rows."},
  {"q": "Why score the test set only once, after the search?",
   "options": ["The test set is too small to score twice", "Picking by test score makes that score optimistic, like the search's best CV score", "Scoring is slower than training"],
   "answer": 1,
   "why": "Whatever you choose by becomes a tuned number. An untouched test set is the only fair estimate left."}
]}
```

## Next

[D28](../Day_028_project_credit_default/project_credit_default.md) brings Phase 3 together: a baseline, a
forest and tuned boosting, compared under one protocol on the credit-default data.

Data: Default of Credit Card Clients ([UCI Machine Learning Repository, dataset 350](https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients)), CC BY 4.0; cite Yeh, I.-C. and Lien, C.-H. (2009), "The comparisons of data mining techniques for the predictive accuracy of probability of default of credit card clients", *Expert Systems with Applications* 36(2).
