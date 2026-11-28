# Backpropagation by Hand

A network's prediction misses, and each of its weights played a part. To learn, it needs each weight's
share of the blame. Nudging one weight at a time costs extra runs for every weight. Backpropagation gets every
share from one pass backward through the network.

## The idea

A network is a chain of small steps (drawn as a **computational graph**, as below): a weight changes a hidden value, which changes the prediction, which
changes the loss. Each step has a **local slope**: how much its output moves when its input moves by 1.
The slope of the whole chain is the product of the local slopes along it.

**Backpropagation** walks the chain from the loss back to each weight, multiplying local slopes as it
goes. The result is the weight's **gradient**, the slope of the loss with respect to that weight, which
gradient descent uses to update it
([D09](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_009_gradient_descent_and_scaling/gradient_descent_and_scaling.md)).
The slopes near the loss are shared by every weight, so each is computed once.

```mermaid
flowchart RL
    L["loss L = 1"] -->|"slope −2"| YH["prediction ŷ = 3"]
    YH -->|"slope 0.5"| H["hidden value h = 6"]
    H -->|"slope 3"| W1["weight w1 = 2<br/>gradient (−2)(0.5)(3) = −3"]
```

## A tiny example

Take the smallest network with layers: one hidden neuron, one output neuron, no biases. The hidden neuron
computes $h = \text{ReLU}(w_1 x)$, where ReLU (from [D29](../Day_029_neurons_to_mlp/neurons_to_mlp.md))
turns negative numbers into 0. The output is $\hat{y} = w_2 h$, and the loss is $L = (\hat{y} - y)^2$.
Use one example, $x = 3$ and $y = 4$, with $w_1 = 2$ and $w_2 = 0.5$.

**Forward pass** (left to right, keeping every value):

| Step | Calculation | Value |
|---|---|---|
| the score $z = w_1 x$ | $2 \times 3$ | 6 |
| hidden output $h = \text{ReLU}(z)$ | $z$ is positive, so it passes | 6 |
| prediction $\hat{y} = w_2 h$ | $0.5 \times 6$ | 3 |
| loss $L = (\hat{y} - y)^2$ | $(3 - 4)^2$ | 1 |

**Backward pass** (right to left, one local slope per step):

| Local slope | Rule | Value |
|---|---|---|
| loss vs. prediction | $2(\hat{y} - y) = 2(3 - 4)$ | −2 |
| prediction vs. $h$ | $\hat{y} = w_2 h$, so the slope is $w_2$ | 0.5 |
| $h$ vs. $z$ | ReLU's slope: 1, since $z > 0$ | 1 |
| $z$ vs. $w_1$ | $z = w_1 x$, so the slope is $x$ | 3 |

Multiply them: the gradient for $w_1$ is $(-2)(0.5)(1)(3) = -3$. The chain for $w_2$ is shorter. The
prediction moves with $w_2$ at rate $h = 6$, so its gradient is $(-2)(6) = -12$. Both are negative, so
raising either weight lowers the loss.

One update with learning rate $\eta = 0.01$ gives $w_1 = 2 - 0.01 \times (-3) = 2.03$ and
$w_2 = 0.5 - 0.01 \times (-12) = 0.62$.

## The formula

The **chain rule** gives a weight's gradient as the product of the local slopes between it and the loss:

$$
\frac{\partial L}{\partial w_1} = \frac{\partial L}{\partial \hat{y}} \cdot \frac{\partial \hat{y}}{\partial h} \cdot \frac{\partial h}{\partial w_1}
$$

| Symbol | Meaning |
|---|---|
| $L$ | the loss, $(\hat{y} - y)^2$ |
| $w_1$ | the hidden neuron's weight |
| $h$ | the hidden output, $\text{ReLU}(w_1 x)$ |
| $\hat{y}$ | the prediction, $w_2 h$ |
| $\partial a / \partial b$ | the slope of $a$ when only $b$ changes |

Worked: $\frac{\partial L}{\partial w_1} = (-2)(0.5)(3) = -3$.

To check a hand-derived gradient, estimate it numerically: nudge the weight a tiny step each way and
measure how the loss moves. This **gradient check** needs no calculus, so it catches mistakes in the
backward pass:

$$
\frac{\partial L}{\partial w} \approx \frac{L(w + \varepsilon) - L(w - \varepsilon)}{2\varepsilon}
$$

| Symbol | Meaning |
|---|---|
| $w$ | the weight being checked; all others stay fixed |
| $\varepsilon$ | a tiny step, such as 0.001 |
| $L(w \pm \varepsilon)$ | the loss from a forward pass with the weight nudged up or down |

Worked, for $w_1 = 2$ and $\varepsilon = 0.001$: $\frac{0.997002 - 1.003002}{0.002} = -3$, the same as
backpropagation.

## Try it

```toy backprop
{"title": "Step through backprop", "x": 3, "y": 4, "w1": 2, "w2": 0.5, "lr": 0.01}
```

Check the slopes against the tables above, then click **Take a step** a few times. The prediction climbs
from 3 toward 4, and the gradients shrink toward 0 as the miss disappears. Then press **Reset** and drag the
weights: push $w_2$ to 1 and watch the gradient for $w_1$ flip sign, or pull $w_1$ below 0 and watch ReLU
cut it off.

## In code

The backward pass is three lines, and the gradient check referees it:

```python
# script_id: day_030_backpropagation_by_hand/backprop
x, y = 3.0, 4.0


def loss(w1: float, w2: float) -> float:
    return (w2 * max(w1 * x, 0.0) - y) ** 2


def backprop(w1: float, w2: float) -> tuple[float, float]:
    z = w1 * x                                # forward pass, keeping each value
    h = max(z, 0.0)                           # ReLU
    y_hat = w2 * h
    d_yhat = 2 * (y_hat - y)                  # backward: slope of the loss
    d_w1 = d_yhat * w2 * (1.0 if z > 0 else 0.0) * x  # times the slopes of w2*h, ReLU, w1*x
    return d_w1, d_yhat * h                   # dL/dw1, dL/dw2


g1, g2 = backprop(2.0, 0.5)
eps = 1e-3
n1 = (loss(2.0 + eps, 0.5) - loss(2.0 - eps, 0.5)) / (2 * eps)
n2 = (loss(2.0, 0.5 + eps) - loss(2.0, 0.5 - eps)) / (2 * eps)
print(f"dL/dw1: backprop {g1:+.6f}, numeric {n1:+.6f}")
print(f"dL/dw2: backprop {g2:+.6f}, numeric {n2:+.6f}")
w1, w2 = 2.0 - 0.01 * g1, 0.5 - 0.01 * g2
print(f"after one step: w1 = {w1:.2f}, w2 = {w2:.2f}, loss = {loss(w1, w2):.4f}")
```

```text
dL/dw1: backprop -3.000000, numeric -3.000000
dL/dw2: backprop -12.000000, numeric -12.000000
after one step: w1 = 2.03, w2 = 0.62, loss = 0.0503
```

One step cuts the loss from 1 to 0.0503.

> **Watch out:** drop the 2 from `d_yhat` and both gradients halve, to −1.5 and −6. Training still
> lowers the loss, just more slowly. Nothing crashes, so the gradient check is what catches it.

## Quick check

```toy quiz
{"questions": [
  {"q": "Keep x = 3, y = 4 and w1 = 2, but set w2 = 1. What is dL/dw1?",
   "options": ["-3", "-6", "+12", "0"], "answer": 2,
   "why": "Now ŷ = 6, so the loss slope is 2(6 - 4) = +4, and (4)(1)(3) = +12: w1 should shrink."},
  {"q": "With x = 3 and w1 = -1, what gradient does w1 get?",
   "options": ["0", "-3", "+3", "It depends on w2"], "answer": 0,
   "why": "z = -3 is negative, so ReLU's slope is 0, and a product with a 0 in it is 0."},
  {"q": "Backprop says -1.5, but the gradient check says -3.000000. What is most likely?",
   "options": ["The check is noisy", "The backward pass lost a factor, such as the 2 from the square", "The learning rate is too big"],
   "answer": 1,
   "why": "A correct backward pass matches the check to many digits; a clean factor of 2 points to a lost constant."}
]}
```

## Next

In [D31: PyTorch Basics: Tensors and Autograd](../Day_031_pytorch_tensors_autograd/pytorch_tensors_autograd.md),
PyTorch runs this backward pass for you: one call to `.backward()` fills in every gradient.
