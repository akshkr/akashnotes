# Fit Your First Model: a Straight Line

Tomorrow afternoon will be 25 °C, and a city bike-share must decide how many bikes to put out. "Warm days
are busy" is true, but a truck driver can't load "busy". A straight line turns that hunch into a number.

## The idea

A **model** is a rule that turns an input into a guess. Here the input, called the **feature**, is the
temperature. The guess, called the **prediction**, is the number of rentals in one hour.

A straight line is the simplest model. It has two **parameters**, numbers you are free to choose. The
**slope** says how many extra rentals each extra degree brings. The **intercept** is the guess at 0 °C.

**Fitting** means choosing those two numbers so the line runs through the middle of the data. Each point's
**residual** is the real value minus the prediction. A good fit leaves small residuals.

## A tiny example

Here are five hours at one small dock:

| Temperature (°C) | 5 | 10 | 15 | 20 | 25 |
|---|---|---|---|---|---|
| Rentals | 50 | 120 | 150 | 190 | 260 |

Rentals rise by about 50 every 5 degrees, so the slope is about 10 per degree. The 25 °C hour had 260
rentals, so the intercept is 260 − 10 × 25 = 10. The line is: rentals ≈ 10 × temperature + 10.

- At 15 °C the line predicts 10 × 15 + 10 = 160. The real count was 150, so the residual is
  150 − 160 = −10. The line guessed 10 bikes too many.
- For a new 18 °C hour, it predicts 10 × 18 + 10 = 190.

## The formula

The prediction is the slope times the feature, plus the intercept:

$$\hat{y} = wx + b$$

| Symbol | Meaning |
|---|---|
| $\hat{y}$ | the prediction ("y-hat"; the hat marks a guess) |
| $x$ | the feature, here the temperature in °C |
| $w$ | the weight, or slope: how much $\hat{y}$ rises when $x$ grows by 1 |
| $b$ | the bias, or intercept: the prediction when $x = 0$ |

Worked: $w = 2$, $b = 1$ and $x = 3$ give $\hat{y} = 2 \times 3 + 1 = 7$.

For a row whose real value is $y$, the residual is $y - \hat{y}$.

## Try it

```toy line-fit
{"title": "Fit the line to the five dock hours",
 "points": [[5, 50], [10, 120], [15, 150], [20, 190], [25, 260]],
 "xLabel": "Temperature (°C)", "yLabel": "Rentals per hour",
 "w": {"min": 0, "max": 20, "step": 0.1, "initial": 3},
 "b": {"min": -50, "max": 100, "step": 1, "initial": 0},
 "metric": "rmse", "showBest": true}
```

The line starts far too flat. Drag $w$ to tilt it and $b$ to slide it, until the residuals look small. The
error shown is RMSE, a typical miss size in rentals ([Day 5](../Day_005_measuring_error/measuring_error.md)
defines it). Then press **Show the best line**: it jumps to $w = 9.8$, $b = 7$, and still misses every point a little.

## In code

scikit-learn's `LinearRegression` does the fitting. It picks the line whose squared residuals add up to the
smallest total, a rule called **least squares**.

```python
# script_id: day_004_first_model_straight_line/tiny_fit
import numpy as np
from sklearn.linear_model import LinearRegression

temps = np.array([[5], [10], [15], [20], [25]])   # 5 rows, 1 column: the feature
rentals = np.array([50, 120, 150, 190, 260])      # the real values

model = LinearRegression().fit(temps, rentals)    # fitting: choose w and b
print(f"w = {model.coef_[0]:.2f}, b = {model.intercept_:.2f}")
print(f"prediction at 18 °C: {model.predict([[18]])[0]:.1f}")
print("residuals:", np.round(rentals - model.predict(temps), 1))
```

```text
w = 9.80, b = 7.00
prediction at 18 °C: 183.4
residuals: [ -6.  15.  -4. -13.   8.]
```

The fitted line, $\hat{y} = 9.8x + 7$, is close to the hand guess. `coef_` holds $w$ and `intercept_`
holds $b$; the trailing underscore marks values that `fit` learned.

> **Watch out:** the feature must be a table (rows and columns), even with one column. A flat
> `np.array([5, 10, 15, 20, 25])` raises `ValueError: Expected 2D array, got 1D array instead`. Fix it with
> `.reshape(-1, 1)` on that array, or with double brackets in pandas: `df[["temp_c"]]`.

Now the same fit on 17,379 real hours of Capital Bikeshare rentals in Washington, D.C. The file stores the
temperature as °C ÷ 41, so the script multiplies it back.

```python
# script_id: day_004_first_model_straight_line/bikes
import os
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LinearRegression

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "bike_sharing" / "hour.csv", parse_dates=["dteday"])
df = df.assign(temp_c=df["temp"] * 41)                    # undo the ÷ 41
model = LinearRegression().fit(df[["temp_c"]], df["cnt"])  # cnt: rentals that hour

print(f"w = {model.coef_[0]:.2f} rentals per °C, b = {model.intercept_:.2f}")
new = pd.DataFrame({"temp_c": [25.0, -5.0]})
for t, p in zip(new["temp_c"], model.predict(new)):
    print(f"{t:5.1f} °C -> {p:6.1f} rentals per hour")
```

```text
w = 9.30 rentals per °C, b = -0.04
 25.0 °C ->  232.5 rentals per hour
 -5.0 °C ->  -46.5 rentals per hour
```

Each extra degree adds about 9.3 rentals an hour, so at 25 °C the crew should plan for about 232, whatever the hour. At
−5 °C the line predicts −46.5 rentals, which is impossible. The coldest hour in the data was 0.8 °C, and a
line never bends, so past the data it keeps falling below zero.

## Quick check

```toy quiz
{"questions": [
  {"q": "The bike-share line has w = 9.30. What does that mean?",
   "options": ["About 9.3 rentals an hour at 0 °C", "About 9.3 more rentals an hour for each extra °C", "The line misses by about 9.3 rentals"],
   "answer": 1, "why": "The slope w is how much the prediction rises when the feature grows by one unit."},
  {"q": "An hour had 120 rentals, and the line predicted 110. What is the residual?",
   "options": ["+10: the line guessed too low", "−10: the line guessed too high", "110"],
   "answer": 0, "why": "Residual = real − predicted = 120 − 110 = +10, and a positive residual means the guess was too low."},
  {"q": "Why does the line predict −46.5 rentals at −5 °C?",
   "options": ["The data contains negative counts", "A line never bends, and −5 °C is colder than any hour it learned from", "The slope is negative"],
   "answer": 1, "why": "The coldest training hour was 0.8 °C; beyond the data, a straight line just keeps falling."}
]}
```

## Next

Is this line any good? [Day 5: Measure Error](../Day_005_measuring_error/measuring_error.md) turns
residuals into one score and checks the line against simply predicting the average.

Data: Bike Sharing Dataset ([UCI Machine Learning Repository, dataset 275](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)), CC BY 4.0; cite Fanaee-T, H. and Gama, J. (2013), "Event labeling combining ensemble detectors and background knowledge", *Progress in Artificial Intelligence*, [doi:10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3).
