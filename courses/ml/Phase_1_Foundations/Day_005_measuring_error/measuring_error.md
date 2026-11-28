# Measure Error: MSE, RMSE and MAE

Two models predict tomorrow's bike rentals. One is off by a few bikes every hour. The other is spot on
most hours, then misses the evening rush by 300. Which is better depends on what a miss costs you, and you
need a single score to say so.

## The idea

A model's **error** on one row is its residual: the real value minus the prediction
([Day 4](../Day_004_first_model_straight_line/first_model_straight_line.md)). To score a whole model, you
squash all the residuals into one number. There are two common ways.

- **MAE** (mean absolute error) drops the signs and averages the misses. Every bike you're off counts the
  same.
- **RMSE** (root mean squared error) squares each miss, averages the squares, then takes the square root.
  Squaring makes a miss of 10 count 100 times as much as a miss of 1, so big misses dominate.

Both come out in the same units as the target, here rentals per hour. The average of the squares, before
the root, is **MSE** (mean squared error). Its units are rentals squared, which is hard to read, but it's
the number least squares makes as small as it can.

So pick the measure that matches the cost. If every missing bike loses one rental fee, use MAE. If one empty
dock at rush hour costs you a customer for good, use RMSE.

A score alone means little. Compare it with a **baseline**: the dumbest model you could ship, such as
always predicting the average. A real model has to beat it.

## A tiny example

Two models each predict four hours. Their misses, in bikes:

| Model | Misses | MAE | RMSE |
|---|---|---|---|
| Steady | 3, 3, 3, 3 | 12 ÷ 4 = **3** | √(36 ÷ 4) = √9 = **3** |
| Spiky | 1, 1, 1, 9 | 12 ÷ 4 = **3** | √(84 ÷ 4) = √21 ≈ **4.58** |

MAE calls them equal. RMSE says the spiky model is worse, because its one miss of 9 squares to 81. That is
almost all of its total of 84.

## The formula

$$\text{MAE} = \frac{1}{n}\sum_{i=1}^{n} |y_i - \hat{y}_i|$$

$$\text{RMSE} = \sqrt{\frac{1}{n}\sum_{i=1}^{n} (y_i - \hat{y}_i)^2}$$

| Symbol | Meaning |
|---|---|
| $n$ | the number of rows |
| $y_i$ | the real value in row $i$ |
| $\hat{y}_i$ | the model's prediction for row $i$ |
| $y_i - \hat{y}_i$ | the residual: the miss in row $i$ |
| $\sum$ | add up over every row, from $i = 1$ to $n$ |
| $\lvert \cdot \rvert$ | the absolute value: drop the minus sign |

Worked, the spiky model: $\text{MAE} = \frac{1 + 1 + 1 + 9}{4} = 3$, and
$\text{RMSE} = \sqrt{\frac{1 + 1 + 1 + 81}{4}} = \sqrt{21} \approx 4.58$. MSE is RMSE before the root: 21.

## Try it

```toy line-fit
{"title": "One festival hour: do RMSE and MAE agree?",
 "points": [[5, 50], [10, 120], [15, 150], [20, 190], [25, 260], [30, 290], [15, 420]],
 "xLabel": "Temperature (°C)", "yLabel": "Rentals per hour",
 "w": {"min": 0, "max": 20, "step": 0.5, "initial": 3},
 "b": {"min": -50, "max": 150, "step": 1, "initial": 0},
 "metric": "rmse", "metricSwitch": true, "showBest": true}
```

These are Day 4's dock hours plus a 30 °C hour and one festival hour: 420 rentals at 15 °C. Line up with
the six ordinary hours (near $w = 10$, $b = 10$) and use the pills to note both scores: MAE about 47, RMSE about 99.
Then press **Show the best line** under RMSE. It floats up toward the festival, which drops RMSE to about 93
but raises MAE to about 65. Switch to MAE and press it again: this best line ignores the festival and sits on
the ordinary hours (MAE about 45). Each measure has its own best line.

## In code

First, the three measures written from scratch on the tiny example, checked against scikit-learn.

```python
# script_id: day_005_measuring_error/from_scratch
import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, root_mean_squared_error

def mae(y, y_hat):
    return np.mean(np.abs(y - y_hat))

def mse(y, y_hat):
    return np.mean((y - y_hat) ** 2)

def rmse(y, y_hat):
    return np.sqrt(mse(y, y_hat))

y = np.array([50, 120, 150, 190])        # real rentals in four hours
steady = y - np.array([3, -3, 3, -3])    # misses by 3 every hour
spiky = y - np.array([1, -1, 1, -9])     # misses by 1, 1, 1, then 9
for name, y_hat in [("steady", steady), ("spiky", spiky)]:
    print(f"{name}: MAE {mae(y, y_hat):.2f}  MSE {mse(y, y_hat):.2f}  RMSE {rmse(y, y_hat):.2f}")
print("scikit-learn agrees:",
      np.isclose(mae(y, spiky), mean_absolute_error(y, spiky)),
      np.isclose(mse(y, spiky), mean_squared_error(y, spiky)),
      np.isclose(rmse(y, spiky), root_mean_squared_error(y, spiky)))
```

```text
steady: MAE 3.00  MSE 9.00  RMSE 3.00
spiky: MAE 3.00  MSE 21.00  RMSE 4.58
scikit-learn agrees: True True True
```

> **Watch out:** older tutorials get RMSE by passing a `squared` argument to `mean_squared_error`. That
> argument no longer exists (scikit-learn 1.9 raises a `TypeError`); call `root_mean_squared_error` instead.

Now Day 4's temperature line on all 17,379 hours, against a baseline that always predicts the average.

```python
# script_id: day_005_measuring_error/bikes
import os
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "bike_sharing" / "hour.csv", parse_dates=["dteday"])
X, y = df[["temp"]] * 41, df["cnt"]                   # °C, rentals per hour

line = LinearRegression().fit(X, y).predict(X)         # Day 4's line
baseline = np.full(len(y), y.mean())                   # always guess the average
for name, y_hat in [("mean baseline", baseline), ("temperature line", line)]:
    print(f"{name:16}  MAE {mean_absolute_error(y, y_hat):6.1f}  "
          f"RMSE {root_mean_squared_error(y, y_hat):6.1f}  R² {r2_score(y, y_hat):.3f}")
```

```text
mean baseline     MAE  142.4  RMSE  181.4  R² 0.000
temperature line  MAE  125.5  RMSE  165.9  R² 0.164
```

The line beats the baseline, but only by about 16 bikes an hour on RMSE. RMSE sits above MAE because a few
hours have very large misses: the rush hours a temperature-only line can't see.

The last column, **$R^2$**, compares the model's MSE with the baseline's: $R^2 = 1 - \text{MSE}_\text{model} / \text{MSE}_\text{baseline}$.
The baseline scores 0 and a perfect model scores 1. Here $1 - (165.9 / 181.4)^2 \approx 0.164$: the line
removes about 16% of the baseline's squared error.

## Quick check

```toy quiz
{"questions": [
  {"q": "Model A misses by 2, 2, 2, 2. Model B misses by 0, 0, 0, 8. Which statement is true?",
   "options": ["They have the same MAE, and B has the higher RMSE", "They have the same RMSE, and B has the higher MAE", "A is worse on both"],
   "answer": 0, "why": "Both MAE are 8 ÷ 4 = 2. B's RMSE is √(64 ÷ 4) = 4, against A's 2, because squaring blows up the one big miss."},
  {"q": "Each bike you're short costs one lost rental, no matter how big the miss. Which measure matches that cost?",
   "options": ["MSE", "RMSE", "MAE"],
   "answer": 2, "why": "MAE counts every bike of error the same, so its score tracks the total cost of the misses."},
  {"q": "A model scores R² = 0 on the bike data. What does that mean?",
   "options": ["It is perfect", "It is no better than always predicting the average", "It predicts 0 rentals every hour"],
   "answer": 1, "why": "R² compares the model's squared error with the mean baseline's; equal errors give 1 − 1 = 0."}
]}
```

## Next

These scores come from the same hours the line learned from, which flatters it.
[Day 6: Split Data Without Leaking](../Day_006_splitting_without_leakage/splitting_without_leakage.md) scores
on hours the model never saw.

Data: Bike Sharing Dataset ([UCI Machine Learning Repository, dataset 275](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)), CC BY 4.0; cite Fanaee-T, H. and Gama, J. (2013), "Event labeling combining ensemble detectors and background knowledge", *Progress in Artificial Intelligence*, [doi:10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3).
