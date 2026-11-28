# Derivatives and Basic Probability

Training a model means walking downhill on its loss, so you need to know which way is down. Many models
also answer with a chance, not a number. This primer covers the slopes and the probability the course uses,
and nothing more.

**Read before:** [Day 9](../Phase_2_Supervised_and_Unsupervised_Learning/Day_009_gradient_descent_and_scaling/gradient_descent_and_scaling.md) · about 20 minutes

## A derivative is a slope

The **derivative** of a function at a point is its slope there. It says how fast the output moves when
the input moves by a tiny amount. You can measure it by nudging: move the input a little, and divide the
change in the output by the size of the nudge.

Take the loss $L = (w - 2)^2$ at $w = 0$, where $L = 4$. Nudge $w$ to 0.001, and $L$ becomes
$(-1.999)^2 = 3.996001$. The loss fell by 0.004 for a nudge of 0.001, so the slope is about −4.

The sign is the useful part. A negative slope means the loss falls as $w$ grows, so step right. A positive
slope means step left. At the bottom, the slope is 0. Gradient descent reads this sign and size at every step.

A model has many weights. The **partial derivative** $\frac{\partial L}{\partial w}$ is the slope when only
$w$ moves and every other weight stays put. All of them together form the **gradient**.

You rarely nudge by hand, because a few rules give slopes exactly:

| Function | Its slope |
|---|---|
| a constant, such as 7 | 0 |
| $a w$, such as $3w$ | $a$ |
| $w^2$ | $2w$ |
| $(w - c)^2$ | $2(w - c)$ |
| $\text{ReLU}(z)$, which turns negatives into 0 | 1 when $z > 0$, else 0 |

This checks the rule $2(w - 2)$ against the nudge at four points:

```python
# script_id: primer_a04/slopes
def slope(f, w, eps=1e-3):
    """Nudge w a tiny step each way and see how fast f moves."""
    return (f(w + eps) - f(w - eps)) / (2 * eps)


def loss(w):
    return (w - 2) ** 2


for w in [0, 1, 2, 3]:
    print(f"w = {w}:  loss {loss(w)},  nudged slope {slope(loss, w):+.3f},  rule 2(w - 2) = {2 * (w - 2):+d}")
```

```text
w = 0:  loss 4,  nudged slope -4.000,  rule 2(w - 2) = -4
w = 1:  loss 1,  nudged slope -2.000,  rule 2(w - 2) = -2
w = 2:  loss 0,  nudged slope +0.000,  rule 2(w - 2) = +0
w = 3:  loss 1,  nudged slope +2.000,  rule 2(w - 2) = +2
```

## The chain rule

A network is a chain: a weight sets a hidden value, and the hidden value sets the loss. The **chain rule**
says the slope of the whole chain is the product of the slopes of its links.

Take $h = 3w$, then $L = (h - 4)^2$, at $w = 2$. So $h = 6$.

- How $L$ moves with $h$: $2(h - 4) = 2(6 - 4) = 4$.
- How $h$ moves with $w$: 3.
- How $L$ moves with $w$: $4 \times 3 = 12$.

It makes sense: if $w$ moves by 0.001, $h$ moves 3 times as far, and $L$ moves 4 times as far as $h$.
The nudge agrees:

```python
# script_id: primer_a04/slopes
def h(w):
    return 3 * w                  # link 1: slope 3


def L(h):
    return (h - 4) ** 2           # link 2: slope 2(h - 4)


w = 2
print(f"chain rule: 2({h(w)} - 4) × 3 = {2 * (h(w) - 4) * 3}")
print(f"nudge test: {slope(lambda w: L(h(w)), w):.3f}")
```

```text
chain rule: 2(6 - 4) × 3 = 12
nudge test: 12.000
```

Backpropagation is this rule run along every link of a network, from the loss back to each weight.

## Probability as a share

A **probability** is a number from 0 (never) to 1 (always). From data, it's usually a share: the count of
times something happened, divided by the count of chances. The chance it doesn't happen is $1 - P$.

The bike-share data has 17,379 hours. Call an hour **busy** if it had over 300 rentals: 3,891 were, so
$P(\text{busy}) = 3891 / 17379 \approx 0.224$.

A **conditional probability** $P(A \mid B)$, read "A given B", counts only the rows where B is true.
Of the 1,422 hours with rain or snow ("wet"), 129 were busy. So $P(\text{busy} \mid \text{wet}) = 129 / 1422 \approx 0.091$.
Rain cuts the chance of a busy hour by more than half.

Two events are **independent** when knowing one tells you nothing about the other. Then the chance of both
is the product: $P(A \text{ and } B) = P(A) \times P(B)$. Here the product predicts far more busy, wet hours
than really happened, so busy and wet aren't independent:

```python
# script_id: primer_a04/bike
import os
from pathlib import Path

import pandas as pd

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "bike_sharing" / "hour.csv", parse_dates=["dteday"])
busy = df["cnt"] > 300                         # True for a busy hour
wet = df["weathersit"] >= 3                    # rain or snow
print(f"P(busy)          = {busy.mean():.3f}")
print(f"P(busy | wet)    = {busy[wet].mean():.3f}")
print(f"P(busy and wet)  = {(busy & wet).mean():.4f}")
print(f"P(busy) × P(wet) = {busy.mean() * wet.mean():.4f}")
```

```text
P(busy)          = 0.224
P(busy | wet)    = 0.091
P(busy and wet)  = 0.0074
P(busy) × P(wet) = 0.0183
```

## e and ln

The number $e$ is about 2.718. It turns up in the sigmoid, the S-curve that turns a score into a chance, $\frac{1}{1 + e^{-z}}$, and in the bell curve below. The **natural log** $\ln$ undoes it: $\ln(e^x) = x$.

Two facts about $\ln$ carry most of the course:

1. **The log of a chance is never above 0.** $\ln 1 = 0$, and $\ln p$ sinks as $p$ shrinks toward 0. So
   $-\ln p$ is a penalty that is small for a confident right answer and huge for a confident wrong one.
   That's log loss.
2. **Logs turn products into sums:** $\ln(ab) = \ln a + \ln b$. Multiply 200 chances of 0.01 and a computer
   rounds the answer to 0. Add their logs instead, and the number stays usable.

```python
# script_id: primer_a04/logs
import numpy as np

p = np.full(200, 0.01)                         # 200 words, each with a chance of 0.01
print("product:     ", np.prod(p))             # 1e-400 is too small for a float
print("sum of logs: ", np.log(p).sum().round(2))
print("-ln p for p = 0.95, 0.5, 0.05:", (-np.log([0.95, 0.5, 0.05])).round(2).tolist())
```

```text
product:      0.0
sum of logs:  -921.03
-ln p for p = 0.95, 0.5, 0.05: [0.05, 0.69, 3.0]
```

## The bell curve

Some values, such as heights or the time a bus arrives, cluster around a middle and thin out
both ways. The **Gaussian** (or normal) curve describes them:

$$p(x) = \frac{1}{\sigma\sqrt{2\pi}}\, e^{-\frac{(x - \mu)^2}{2\sigma^2}}$$

| Symbol | Meaning |
|---|---|
| $\mu$ | the mean: the centre of the bell |
| $\sigma$ | the standard deviation: how wide the bell is |
| $p(x)$ | the **density**: the height of the curve at $x$ |

Worked: at the centre of a bell with $\mu = 0$ and $\sigma = 1$, the $e$ part is $e^0 = 1$, so
$p(0) = \frac{1}{\sqrt{2\pi}} \approx 0.399$.

A density is not a probability. A taller curve means more typical, but a narrow bell can rise above 1.
The probability of landing in a range is the area under the curve there, and the whole area is 1.

```python
# script_id: primer_a04/bell
import numpy as np


def density(x, mu, sigma):
    return np.exp(-((x - mu) ** 2) / (2 * sigma**2)) / (sigma * np.sqrt(2 * np.pi))


print("heights at 0, 1, 2:", density(np.array([0, 1, 2]), mu=0, sigma=1).round(3))
print("narrow bell at 0:  ", density(0, mu=0, sigma=0.1).round(2))
xs = np.linspace(-1, 1, 20_001)
print(f"area from -1 to 1:  {np.trapezoid(density(xs, 0, 1), xs):.3f}")
```

```text
heights at 0, 1, 2: [0.399 0.242 0.054]
narrow bell at 0:   3.99
area from -1 to 1:  0.683
```

About 68% of the values land within one standard deviation of the mean.

## Quick check

```toy quiz
{"questions": [
  {"q": "At w = 5, the slope of the loss is +3. Which way should w move to lower the loss?",
   "options": ["Up, above 5", "Down, below 5", "It should stay at 5"], "answer": 1,
   "why": "A positive slope means the loss rises as w grows, so step the other way."},
  {"q": "h = 2w, and L moves with h at a rate of 5. How fast does L move with w?",
   "options": ["2.5", "7", "10"], "answer": 2,
   "why": "The chain rule multiplies the links: 5 × 2 = 10."},
  {"q": "Of 50 texts containing 'prize', 40 are spam. What is P(spam | prize)?",
   "options": ["0.8", "0.4", "It depends on how many texts there are in total"], "answer": 0,
   "why": "A conditional probability counts only the rows where the condition holds: 40 / 50 = 0.8."}
]}
```

## Next

Slopes drive [Day 9](../Phase_2_Supervised_and_Unsupervised_Learning/Day_009_gradient_descent_and_scaling/gradient_descent_and_scaling.md)
and [Day 30](../Phase_4_Deep_Learning/Day_030_backpropagation_by_hand/backpropagation_by_hand.md), and
chances, logs and bells drive [Day 12](../Phase_2_Supervised_and_Unsupervised_Learning/Day_012_logistic_regression/logistic_regression.md),
[Day 18](../Phase_2_Supervised_and_Unsupervised_Learning/Day_018_gaussian_mixtures_em/gaussian_mixtures_em.md)
and [Day 21](../Phase_2_Supervised_and_Unsupervised_Learning/Day_021_naive_bayes/naive_bayes.md).

Data: Bike Sharing Dataset ([UCI Machine Learning Repository, dataset 275](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)), CC BY 4.0; cite Fanaee-T, H. and Gama, J. (2013), "Event labeling combining ensemble detectors and background knowledge", *Progress in Artificial Intelligence*, [doi:10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3).
