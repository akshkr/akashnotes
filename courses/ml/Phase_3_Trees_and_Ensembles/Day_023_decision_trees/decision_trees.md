# Decision Trees: How a Split Is Chosen, and When to Stop

A card issuer wants to flag customers who may miss next month's payment, and its risk team must be able to
read the rule. "Two months behind on the last bill? Then high risk" is a rule anyone can check. A decision
tree learns a stack of questions like that from the data.

## The idea

A **decision tree** predicts by asking yes/no questions, one after another. Each question is a **split**:
"is this feature ≤ some threshold?" Rows that answer yes go left, the rest go right. A **node** is a group of
rows waiting at one point in the tree. A **leaf** is a node with no more questions. It predicts the class most
of its training rows had, and its share of class 1 is the predicted probability.

To grow a tree, start with every row in one node. Try each feature, and each threshold halfway between two
neighbouring values. Keep the split whose two sides are **purest**: each side as close to one class as it can
get. Then do the same on each side.

Left alone, a tree keeps splitting until every leaf is pure, even a leaf with one customer in it. That tree
has memorized its training rows: it overfits
([D10](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_010_overfitting_and_cross_validation/overfitting_and_cross_validation.md)).
Two settings stop it sooner:

- `max_depth`: the most questions on any path from the top to a leaf.
- `min_samples_leaf`: the fewest training rows a leaf may hold.

A split only compares a value with a threshold, so trees need no feature scaling. Multiply a column by 1,000
and the threshold grows with it, but every row lands in the same leaf. To predict a number instead, a
**regression tree** gives each leaf the mean of its rows, and picks the split that most shrinks the squared
error around those means.

## A tiny example

Eight customers: the share of their credit limit they used, and whether they defaulted next month.

| Used (%) | 10 | 20 | 30 | 40 | 50 | 60 | 75 | 90 |
|---|---|---|---|---|---|---|---|---|
| Defaulted | no | no | no | yes | no | no | yes | yes |

Five paid and three defaulted. The candidate thresholds are the 7 midpoints: 15, 25, 35, 45, 55, 67.5 and
82.5. Compare two of them:

- **Used ≤ 45?** Left: 10, 20, 30, 40, so 3 paid and 1 default. Right: 2 paid and 2 defaults, a coin flip.
- **Used ≤ 67.5?** Left: the first six, so 5 paid and 1 default. Right: 75 and 90, both defaults. That side
  is pure.

The second question sorts the customers better. One question deep, the tree is:

```mermaid
flowchart TD
    R["all 8: 5 paid, 3 defaults<br/>used ≤ 67.5%?"] -->|yes| L["leaf: 5 paid, 1 default<br/>predict paid, p(default) = 1/6"]
    R -->|no| D["leaf: 0 paid, 2 defaults<br/>predict default, p(default) = 1"]
```

## The formula

**Gini impurity** puts a number on how mixed a node is:

$$G = 1 - \sum_k p_k^2$$

| Symbol | Meaning |
|---|---|
| $G$ | the node's Gini impurity: 0 when pure, 0.5 at worst for two classes |
| $k$ | a class (here: paid, default) |
| $p_k$ | the share of the node's rows in class $k$ |

Worked: the left side of "used ≤ 45" holds 3 paid and 1 default, so $G = 1 - (0.75^2 + 0.25^2) = 0.375$. A
pure side has $G = 1 - 1^2 = 0$, and 2 against 2 gives 0.5.

A split is scored by its two sides' impurity, each weighted by its share of the rows:

$$G_{\text{split}} = \frac{n_L}{n}\, G_L + \frac{n_R}{n}\, G_R$$

| Symbol | Meaning |
|---|---|
| $n$ | rows in the node being split |
| $n_L$, $n_R$ | rows sent left and right |
| $G_L$, $G_R$ | the Gini impurity of each side |

Worked: "used ≤ 45" scores $\frac{4}{8}(0.375) + \frac{4}{8}(0.5) = 0.438$. "Used ≤ 67.5" scores
$\frac{6}{8}(0.278) + \frac{2}{8}(0) = 0.208$, since 5 against 1 gives $1 - (\frac{5}{6})^2 - (\frac{1}{6})^2 = 0.278$.
Before any split, 5 against 3 gives 0.469.

## Try it

```toy split
{"title": "Find the purest split for the eight customers",
 "points": [[10, 0], [20, 0], [30, 0], [40, 1], [50, 0], [60, 0], [75, 1], [90, 1]],
 "threshold": {"min": 0, "max": 100, "step": 2.5, "initial": 45},
 "xLabel": "share of the limit used (%)", "classes": ["paid", "defaulted"]}
```

The threshold starts at 45, with a weighted Gini of 0.438. Slide it to find a lower score, then press **Best split**: it tries all 7
midpoints and lands on x ≤ 67.5 (0.208). Notice that x ≤ 35 comes second (0.3): its left side is pure too, but
it leaves a mixed 2-against-3 on the right.

## In code

scikit-learn's `DecisionTreeClassifier` runs the same search (Gini is its default `criterion`). With
`max_depth=1` it may ask one question, and `export_text` prints the tree it grew:

```python
# script_id: day_023_decision_trees/eight_rows
import pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text

X = pd.DataFrame({"used_pct": [10, 20, 30, 40, 50, 60, 75, 90]})  # share of the credit limit used
y = [0, 0, 0, 1, 0, 0, 1, 1]                                       # 1 = defaulted next month

stump = DecisionTreeClassifier(max_depth=1, random_state=42).fit(X, y)
print(export_text(stump, feature_names=["used_pct"], show_weights=True))
new = pd.DataFrame({"used_pct": [50, 80]})
print("p(default) at 50% and 80%:", stump.predict_proba(new)[:, 1].round(2))
```

```text
|--- used_pct <= 67.50
|   |--- weights: [5.00, 1.00] class: 0
|--- used_pct >  67.50
|   |--- weights: [0.00, 2.00] class: 1

p(default) at 50% and 80%: [0.17 1.  ]
```

The weights are the class counts in each leaf: paid, then default. It found the same 67.5 threshold.

Now 30,000 real customers from Taiwan, with the split, settings and test score shared by all of Phase 3. The
score is ROC AUC on the test rows
([D13](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_013_classification_metrics/classification_metrics.md)):
0.5 is guessing and 1 is perfect. The loop grows trees of rising depth:

```python
# script_id: day_023_decision_trees/credit_depth
import os
from pathlib import Path

import pandas as pd
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.tree import DecisionTreeClassifier, export_text

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "credit_default" / "default_of_credit_card_clients.csv")
df = df.drop(columns="ID").rename(columns={"default payment next month": "default"})
X, y = df.drop(columns="default"), df["default"]
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)


def auc(tree, X, y):
    return roc_auc_score(y, tree.predict_proba(X)[:, 1])


for depth in [2, 4, 6, 10, None]:
    tree = DecisionTreeClassifier(max_depth=depth, random_state=42).fit(X_tr, y_tr)
    print(f"max_depth={str(depth):4}  leaves {tree.get_n_leaves():4d}  "
          f"train AUC {auc(tree, X_tr, y_tr):.3f}  test AUC {auc(tree, X_te, y_te):.3f}")
tree = DecisionTreeClassifier(min_samples_leaf=100, random_state=42).fit(X_tr, y_tr)
print(f"min_samples_leaf=100: depth {tree.get_depth()}, leaves {tree.get_n_leaves()}, "
      f"test AUC {auc(tree, X_te, y_te):.3f}\n")
shallow = DecisionTreeClassifier(max_depth=2, random_state=42).fit(X_tr, y_tr)
print(export_text(shallow, feature_names=list(X.columns), show_weights=True))
```

```text
max_depth=2     leaves    4  train AUC 0.694  test AUC 0.690
max_depth=4     leaves   16  train AUC 0.749  test AUC 0.735
max_depth=6     leaves   55  train AUC 0.776  test AUC 0.745
max_depth=10    leaves  306  train AUC 0.823  test AUC 0.721
max_depth=None  leaves 3782  train AUC 1.000  test AUC 0.608
min_samples_leaf=100: depth 20, leaves 183, test AUC 0.751

|--- PAY_0 <= 1.50
|   |--- PAY_2 <= 1.50
|   |   |--- weights: [16868.00, 2804.00] class: 0
|   |--- PAY_2 >  1.50
|   |   |--- weights: [1067.00, 767.00] class: 0
|--- PAY_0 >  1.50
|   |--- BILL_AMT1 <= 2207.50
|   |   |--- weights: [114.00, 106.00] class: 0
|   |--- BILL_AMT1 >  2207.50
|   |   |--- weights: [642.00, 1632.00] class: 1
```

The depth-2 tree's first question is `PAY_0 ≤ 1.5`. `PAY_0` is last month's repayment status, where 2 means
two months late, so this is the risk team's rule from the top of the page. Test AUC climbs to about 0.745 by depth 6,
holds there to depth 8, then falls. With no limit, the tree grows 3,782 leaves, about 6 training rows each. It scores a perfect 1.000
on those rows and 0.608 on new ones: it memorized them. `min_samples_leaf=100` lets the tree grow 20 levels
deep but keeps every leaf at 100 customers or more, and scores 0.751. A scaled logistic regression on this
split scores 0.708.

The same loop over every depth from 1 to 20 draws the chart:

```python
# script_id: day_023_decision_trees/credit_depth
import matplotlib.pyplot as plt

FIG_DIR = Path(os.environ.get("ML_FIG_DIR", "figures"))
FIG_DIR.mkdir(exist_ok=True)
depths = range(1, 21)
trees = [DecisionTreeClassifier(max_depth=d, random_state=42).fit(X_tr, y_tr) for d in depths]
fig, ax = plt.subplots(figsize=(6, 4))
ax.plot(depths, [auc(t, X_tr, y_tr) for t in trees], color="#2a78d6", marker="o", ms=4, label="train")
ax.plot(depths, [auc(t, X_te, y_te) for t in trees], color="#eb6834", marker="o", ms=4, label="test")
ax.set(title="Train AUC keeps rising; test AUC peaks near depth 6 to 8",
       xlabel="max_depth", ylabel="ROC AUC", xticks=[1, 5, 10, 15, 20])
ax.legend()
fig.tight_layout()
fig.savefig(FIG_DIR / "depth_vs_auc.png", dpi=120)
```

![Train AUC keeps rising; test AUC peaks near depth 6 to 8](figures/depth_vs_auc.png)

> **Watch out:** this page compares depths on the test set to show the trend. To choose a depth for real,
> use cross-validation on the training rows
> ([D11](../../Phase_2_Supervised_and_Unsupervised_Learning/Day_011_ridge_and_lasso/ridge_and_lasso.md)), or
> the test score stops being honest.

## Quick check

```toy quiz
{"questions": [
  {"q": "A leaf holds 2 paid and 2 defaulted customers. What is its Gini impurity?",
   "options": ["0", "0.25", "0.5"], "answer": 2,
   "why": "G = 1 − (0.5² + 0.5²) = 0.5, the most mixed a two-class node can be."},
  {"q": "With no depth limit, a tree scores train AUC 1.000 and test AUC 0.608. What happened?",
   "options": ["It underfit: it is too simple", "It memorized its training rows", "The test set is broken"],
   "answer": 1,
   "why": "It split until every leaf was pure, about 6 rows each, so it learned noise that new customers don't share."},
  {"q": "You multiply the LIMIT_BAL column by 1,000 and refit. What happens to the tree?",
   "options": ["Its predictions change, so you should scale first", "Its thresholds on LIMIT_BAL grow 1,000×, but every row lands in the same leaf", "It can no longer split on LIMIT_BAL"],
   "answer": 1,
   "why": "A split only asks whether a value is above or below a threshold, so the order of the values is all that matters."}
]}
```

## Next

One tree changes a lot when its training rows change; [D24](../Day_024_random_forests/random_forests.md) grows
hundreds of trees on different samples and averages them into a random forest.

Data: Default of Credit Card Clients ([UCI Machine Learning Repository, dataset 350](https://archive.ics.uci.edu/dataset/350/default+of+credit+card+clients)), CC BY 4.0; cite Yeh, I.-C. and Lien, C.-H. (2009), "The comparisons of data mining techniques for the predictive accuracy of probability of default of credit card clients", *Expert Systems with Applications* 36(2).
