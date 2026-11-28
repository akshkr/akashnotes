# From Neurons to a Multilayer Perceptron

Logistic regression draws one straight boundary. Real classes often curve: picture two half-moons of points
hooked into each other. No straight cut separates them, but a stack of simple units can bend around them.

## The idea

A **neuron** does two things. First it takes a weighted sum of its inputs plus a bias, the score $z$ from
[D12](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_012_logistic_regression/logistic_regression.md).
Then it passes $z$ through an **activation**, a fixed function that bends it. The two common ones:

- **ReLU** (rectified linear unit) keeps a positive $z$ and turns a negative one into 0.
- The **sigmoid** from D12 squashes $z$ into a number between 0 and 1.

A **layer** is a row of neurons that all read the same inputs. A **multilayer perceptron** (MLP) chains
layers: each layer's outputs are the next layer's inputs. The layers between the input and the output are
**hidden layers**.

```mermaid
flowchart LR
    X1["x1"] --> H1["h1"] & H2["h2"] & H3["h3"]
    X2["x2"] --> H1 & H2 & H3
    H1 & H2 & H3 --> Y["output ŷ"]
```

The activation is what makes stacking worth it. Without it, every layer is a weighted sum, and a weighted
sum of weighted sums is just one more weighted sum. Ten such layers still draw one straight boundary. With
ReLU, each neuron adds a kink, and the next layer adds the kinked pieces up into a bent boundary. Training
picks all the weights to lower the loss (log loss for a classifier), by gradient descent
([D09](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_009_gradient_descent_and_scaling/gradient_descent_and_scaling.md)).

## A tiny example

One input $x$ feeds two hidden ReLU neurons: $h_1 = \text{ReLU}(x)$ and $h_2 = \text{ReLU}(-x)$. The output
adds them: $\hat{y} = h_1 + h_2$.

| $x$ | −2 | −1 | 0 | 1 | 2 |
|---|---|---|---|---|---|
| $h_1 = \text{ReLU}(x)$ | 0 | 0 | 0 | 1 | 2 |
| $h_2 = \text{ReLU}(-x)$ | 2 | 1 | 0 | 0 | 0 |
| $\hat{y} = h_1 + h_2$ | 2 | 1 | 0 | 1 | 2 |

The output falls, then rises: a V. No straight line does that. Now delete both ReLUs. Then
$h_1 + h_2 = x + (-x) = 0$ for every $x$, a flat line. The bend came only from the activation.

## The formula

A neuron's output is its activation of the weighted sum:

$$h = \text{ReLU}(z) = \max(0,\ z), \qquad z = \mathbf{w}\cdot\mathbf{x} + b$$

| Symbol | Meaning |
|---|---|
| $h$ | the neuron's output, also called its activation |
| $z$ | the weighted sum: the dot product of weights and inputs, plus the bias ([D07](../../Phase_1_Foundations/Day_007_multiple_linear_regression/multiple_linear_regression.md)) |
| $\mathbf{x}$ | the neuron's inputs: the features, or the previous layer's outputs |
| $\mathbf{w}$, $b$ | the neuron's own weights and bias, learned in training |
| $\max(0,\ z)$ | the larger of 0 and $z$: ReLU passes positives and turns negatives into 0 |

Worked: $w = 2$, $x = 1$ and $b = -3$ give $z = 2 \times 1 - 3 = -1$, so $h = \max(0, -1) = 0$. The neuron is
off. At $x = 2$, $z = 1$ and $h = 1$.

## Try it

```toy weighted-sum
{"title": "Can one neuron learn overtime?",
 "features": ["Hours worked"],
 "rows": [[30], [35], [40], [45], [50], [55]],
 "targets": [0, 0, 0, 5, 10, 15],
 "w": [{"min": -1, "max": 2, "step": 0.1, "initial": 0.5}],
 "b": {"min": -60, "max": 20, "step": 1, "initial": 0},
 "activation": "none", "activationSwitch": true}
```

The target is overtime: the hours past 40 in a week. With **no activation** the neuron is a straight line,
and its RMSE (the typical miss, from
[D05](../../Phase_1_Foundations/Day_005_measuring_error/measuring_error.md)) starts at about 16.4. The best
line gets to about 2.2 (near $w_1 = 0.6$, $b = -21$), yet it predicts −3 overtime hours for a 30-hour week.
Click **ReLU** and set $w_1 = 1$, $b = -40$: the RMSE drops to 0, because the kink sits at 40 hours.

## In code

scikit-learn's `MLPClassifier` is an MLP for classes. `(16, 16)` is its `hidden_layer_sizes`: two hidden
layers of 16 neurons each, and `activation="identity"` removes the activation. The data is 500 points in two noisy half-moons,
scored on a held-out quarter
([D06](../../Phase_1_Foundations/Day_006_splitting_without_leakage/splitting_without_leakage.md)).

```python
# script_id: day_029_neurons_to_mlp/moons
from sklearn.datasets import make_moons
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier

X, y = make_moons(n_samples=500, noise=0.2, random_state=42)   # two interleaved half-moons
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)

models = {
    "logistic regression": LogisticRegression(),
    "MLP, no activation": MLPClassifier((16, 16), activation="identity", max_iter=2000, random_state=42),
    "MLP, ReLU": MLPClassifier((16, 16), activation="relu", max_iter=2000, random_state=42),
}
for name, model in models.items():
    model.fit(X_train, y_train)
    print(f"{name:20s} test accuracy {model.score(X_test, y_test):.3f}")

mlp = models["MLP, ReLU"]
print("weight matrices:", [w.shape for w in mlp.coefs_])
print("weights and biases:", sum(w.size for w in mlp.coefs_) + sum(b.size for b in mlp.intercepts_))
print("training passes:", mlp.n_iter_, "| output activation:", mlp.out_activation_)
```

```text
logistic regression  test accuracy 0.856
MLP, no activation   test accuracy 0.856
MLP, ReLU            test accuracy 0.984
weight matrices: [(2, 16), (16, 16), (16, 1)]
weights and biases: 337
training passes: 597 | output activation: logistic
```

Without an activation, 337 weights and biases score exactly what logistic regression does. ReLU lifts the
accuracy from 0.856 to 0.984, after 597 passes over the training data. The output neuron is a sigmoid (`logistic`), so the last layer is logistic
regression, run on 16 features that the hidden layers learned. The chart shows both boundaries:

```python
# script_id: day_029_neurons_to_mlp/moons
import os
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

FIG_DIR = Path(os.environ.get("ML_FIG_DIR", "figures"))
FIG_DIR.mkdir(exist_ok=True)
g1, g2 = np.meshgrid(np.linspace(-1.6, 2.6, 300), np.linspace(-1.1, 1.6, 300))
grid = np.c_[g1.ravel(), g2.ravel()]           # every point of the plot, to colour by class
fig, axes = plt.subplots(1, 2, figsize=(6, 4), sharey=True)
for ax, name in zip(axes, ["logistic regression", "MLP, ReLU"]):
    p = models[name].predict_proba(grid)[:, 1].reshape(g1.shape)
    ax.contourf(g1, g2, p, levels=[0, 0.5, 1], colors=["#cfe0f3", "#f6d5c4"])
    ax.contour(g1, g2, p, levels=[0.5], colors="black", linewidths=1)   # the boundary, p = 0.5
    ax.scatter(X_test[:, 0], X_test[:, 1], c=y_test, cmap="coolwarm", s=10, edgecolors="none")
    ax.set(title=f"{name}: {models[name].score(X_test, y_test):.3f}", xlabel="x1")
axes[0].set_ylabel("x2")
fig.suptitle("A line cuts across the moons; the MLP bends around them")
fig.tight_layout()
fig.savefig(FIG_DIR / "moons_boundaries.png", dpi=120)
plt.close(fig)
```

![A line cuts across the moons; the MLP bends around them](figures/moons_boundaries.png)

The MLP's boundary is a chain of straight pieces joined at kinks, which is what adding up ReLUs gives.

> **Watch out:** `MLPClassifier` stops after `max_iter=200` passes by default. This network needs 597, so
> with the default it stops early and warns `ConvergenceWarning: ... Maximum iterations (200) reached`.

## Quick check

```toy quiz
{"questions": [
  {"q": "A ReLU neuron has w = (1, −1), b = 0.5 and gets x = (2, 3). What does it output?",
   "options": ["−0.5", "0", "0.5"], "answer": 1,
   "why": "z = 2 − 3 + 0.5 = −0.5, and ReLU turns a negative z into 0."},
  {"q": "An MLP has three hidden layers but no activation. What boundary can it draw?",
   "options": ["Only a straight one", "A curve with up to three bends", "Any shape, given enough neurons"],
   "answer": 0,
   "why": "A weighted sum of weighted sums is one weighted sum, which is why the run above scored 0.856, the same as logistic regression."},
  {"q": "What does MLPClassifier((16, 16)) build?",
   "options": ["One hidden layer of 32 neurons", "Two hidden layers of 16 neurons each", "A network with 16 inputs and 16 outputs"],
   "answer": 1,
   "why": "Each number in hidden_layer_sizes is one hidden layer's width; the inputs and output come from the data."}
]}
```

## Next

[D30: Backpropagation by Hand](../Day_030_backpropagation_by_hand/backpropagation_by_hand.md) opens up
training: how each of those 337 weights and biases learns which way to move.
