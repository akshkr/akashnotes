# Validate for Production Data

Cross-validation says your bike-rental model misses by about 42 rentals an hour. Replay the last four months
of 2012 as if they were the future, and it misses by 68. Same model, same data: only the split changed.

## The idea

A validation score is only honest if the test rows relate to the training rows the way tomorrow's data will
relate to today's. Production data breaks the random split in two ways.

**Time.** In use, the model always predicts rows that come after everything it learned from. A random split
hides future rows in training, so the model fills gaps instead of forecasting
([Day 6](../../Phase_1_Foundations/Day_006_splitting_without_leakage/splitting_without_leakage.md)).
scikit-learn's **`TimeSeriesSplit`** turns this into cross-validation
([Day 10](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_010_overfitting_and_cross_validation/overfitting_and_cross_validation.md)).
It cuts the time-ordered rows into 6 nearly equal parts, and each fold trains on the past and tests on the next part:

| Fold | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Train on parts | 1 | 1–2 | 1–3 | 1–4 | 1–5 |
| Test on part | 2 | 3 | 4 | 5 | 6 |

**Groups.** Rows often come in bundles that share a hidden cause: the hours of one day share its weather and
events, and the rows of one customer share their habits. Call each bundle a **group**. If some of a group's
rows sit in training, the model has already met the group. **`GroupKFold`** keeps every group whole: each group's
rows all land in the same test fold.

A third gap no split can show: **train–serving skew**, when a feature means something different in training
than in the live service. This data has the recorded temperature of each hour. A service that plans tomorrow
only has a forecast, so the score you measure is better than the one you'll get. Train on what the service
will really see.

Before you trust a score, run this **leakage audit**:

1. Is every feature known at the moment you predict?
2. Is every preprocessing step fitted inside the folds, in a `Pipeline`
   ([Day 11](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_011_ridge_and_lasso/ridge_and_lasso.md))?
3. Does the split match the job: future rows, unseen groups, or both?
4. Do copies of the same row appear in both training and test?
5. Will the service compute each feature the same way, from the same source?
6. Is the test set used once, at the end?

## A tiny example

Two days at one dock. Tuesday was rainy.

| Hour | 7 am | 8 am | 9 am |
|---|---|---|---|
| Monday | 300 | 520 | 410 |
| Tuesday | 120 | 210 | 160 |

A random fold tests Tuesday 8 am but trains on Tuesday 7 am and 9 am. Averaging those neighbours gives
(120 + 160) / 2 = 140, a miss of 70. Now hold out all of Tuesday, as `GroupKFold` would. The closest known
hour is Monday 8 am, so the guess is 520, a miss of 310.

The first score is easy because it peeks at Tuesday. In production, when you plan Tuesday on Monday night,
no Tuesday hour is known yet.

## Try it

```toy holdout
{"title": "Sixteen months of rentals: test on the future",
 "points": [[1, 178], [2, 166], [3, 142], [4, 118], [5, 131], [6, 149], [7, 222], [8, 243],
            [9, 263], [10, 282], [11, 274], [12, 288], [13, 304], [14, 281], [15, 213], [16, 167]],
 "xLabel": "Month (1 = Sep 2011, 16 = Dec 2012)", "yLabel": "Mean rentals per hour",
 "testFraction": 0.25, "modes": ["time", "random"], "peek": false}
```

These are the real monthly averages from the data. It starts on **Split by time**: the test is September to
December 2012, when rentals fall from 304 to 167 an hour. The line learned a year of growth and keeps
climbing, so the test RMSE is about 110 against 33 in training. Switch to **Random split** and the test RMSE
drops to 44. No random split can show this: the line has never seen rentals turn down, just as fold 3's trees never saw
2012.

## In code

This scores one model three ways: a `HistGradientBoostingRegressor` (boosted trees, from
[Day 25](../../Phase_3_Trees_and_Ensembles/Day_025_boosting/boosting.md)) on
[Day 8](../../Phase_1_Foundations/Day_008_project_bike_share_baseline/project_bike_share_baseline.md)'s 12
features. Phase 5's credit data has one row per customer and no dates, so it has no time order or groups to split on;
the bike-share hours have both. Only the `cv` splitter changes. `GroupKFold` takes the date of each row as its group.

```python
# script_id: day_045_production_validation/three_cvs
import os
from pathlib import Path

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import GroupKFold, KFold, TimeSeriesSplit, cross_val_score

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "bike_sharing" / "hour.csv", parse_dates=["dteday"])
features = ["season", "yr", "mnth", "hr", "holiday", "weekday", "workingday",
            "weathersit", "temp", "atemp", "hum", "windspeed"]
X, y, days = df[features], df["cnt"], df["dteday"]          # rows are in time order
model = HistGradientBoostingRegressor(random_state=42)

splits = {
    "random KFold": (KFold(5, shuffle=True, random_state=42), None),
    "GroupKFold by day": (GroupKFold(5), days),
    "TimeSeriesSplit": (TimeSeriesSplit(5), None),
}
for name, (cv, groups) in splits.items():
    rmse = -cross_val_score(model, X, y, groups=groups, cv=cv, scoring="neg_root_mean_squared_error")
    print(f"{name:<18} mean {rmse.mean():5.1f}   folds {rmse.round(1)}")

for fold, (train, test) in enumerate(TimeSeriesSplit(5).split(X), start=1):
    print(f"fold {fold}: train {len(train):>6,} hours to {days[train[-1]]:%Y-%m-%d}, "
          f"test {days[test[0]]:%Y-%m-%d} to {days[test[-1]]:%Y-%m-%d}")
```

```text
random KFold       mean  41.7   folds [40.9 41.  42.7 40.9 43.2]
GroupKFold by day  mean  44.6   folds [46.9 44.6 43.6 44.7 43. ]
TimeSeriesSplit    mean  74.5   folds [ 62.1  52.3 119.4  70.7  68.1]
fold 1: train  2,899 hours to 2011-05-05, test 2011-05-05 to 2011-09-03
fold 2: train  5,795 hours to 2011-09-03, test 2011-09-03 to 2012-01-02
fold 3: train  8,691 hours to 2012-01-02, test 2012-01-02 to 2012-05-02
fold 4: train 11,587 hours to 2012-05-02, test 2012-05-03 to 2012-08-31
fold 5: train 14,483 hours to 2012-08-31, test 2012-08-31 to 2012-12-31
```

Grouping by day costs 2.9 rentals: the weather columns already tell the model most of what a day's other hours
would. Time order costs far more, and the mean RMSE rises by about 80%. Fold 3 is the worst at 119.4. It trains on
2011 and two days of 2012, so it has barely seen `yr = 1`, and trees can't extend a trend they never saw. Rentals grew in 2012,
which is exactly what production looks like: the future isn't a copy of the past. Fold 5 is closest to the
real job, training on everything before September and missing by 68.1. Part of that is the season: random KFold
scores those same autumn hours at 51.8, so about 16 rentals an hour is the cost of not knowing the future. Early
folds also train on less data, which is one more reason fold 5 is the fairer number.

> **Watch out:** `TimeSeriesSplit` trusts the row order. Sort by time first; here `instant` already
> increases. Record the splitter next to every score, as in
> [Day 44](../Day_044_reproducible_training/reproducible_training.md)'s runs: 41.7 and 74.5 describe the same model.

## Quick check

```toy quiz
{"questions": [
  {"q": "Random KFold tests Tuesday 8 am and trains on Tuesday 7 am. Why does that flatter the score?",
   "options": ["The model already knows how busy Tuesday was", "The test fold has too few rows", "Shuffling changes the target values"],
   "answer": 0,
   "why": "Hours of one day share its weather and events; GroupKFold keeps the whole day in one test fold."},
  {"q": "TimeSeriesSplit(5) runs on rows sorted by time. What does fold 3 train and test on?",
   "options": ["All parts except part 3, tested on part 3", "Parts 1–3, tested on part 4", "A random 80%, tested on the rest"],
   "answer": 1,
   "why": "Each fold trains on every part before its test part, so the model only ever predicts forward in time."},
  {"q": "You trained on each hour's recorded temperature, but the live service only has yesterday's forecast. What is this?",
   "options": ["Overfitting", "Train–serving skew", "A grouping problem"],
   "answer": 1,
   "why": "The feature means something different in training and in service, so the live error will be worse than the validated one."}
]}
```

## Next

With a score you can trust, [Day 46](../Day_046_serving_a_model/serving_a_model.md) puts the credit model behind an
API that other programs can call.

Data: Bike Sharing Dataset ([UCI Machine Learning Repository, dataset 275](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)), CC BY 4.0; cite Fanaee-T, H. and Gama, J. (2013), "Event labeling combining ensemble detectors and background knowledge", *Progress in Artificial Intelligence*, [doi:10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3).
