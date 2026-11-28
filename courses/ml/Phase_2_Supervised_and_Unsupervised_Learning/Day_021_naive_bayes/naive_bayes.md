# Naive Bayes

A text arrives: "Claim your free prize now." Every word in it is a clue, and your filter has thousands of
labelled texts to learn from. Naive Bayes learns those clues just by counting words, and Bayes' rule turns
them into a chance that the text is spam.

## The idea

A spam filter needs two kinds of knowledge.

1. **The prior:** how common spam is before you read a word. If 1 text in 5 is spam, $P(\text{spam}) = 0.2$.
2. **The likelihoods:** how typical each word is of each class. $P(\text{free} \mid \text{spam})$, read
   "the chance of *free* given spam", is how often spam uses the word *free*.

You can count likelihoods from labelled texts. But you want the reverse: the chance of spam given the words.
**Bayes' rule** flips one into the other.

A message has many words, so Naive Bayes multiplies their likelihoods together. That is only right if the
words are **independent** once you know the class: seeing *free* says nothing about whether *prize* shows up.
Real spam breaks this, since *free* and *prize* travel together. Assuming it anyway is the **naive** part.

Training is one pass of counting, with no gradient descent, so it fits in seconds. It differs from
[logistic regression](../Day_012_logistic_regression/logistic_regression.md), which learns one weight per
word to separate the classes. Naive Bayes instead learns how each class writes.

## A tiny example

Six short texts, two of them spam:

| Spam | Ham (not spam) |
|---|---|
| free cash | lunch today |
| free prize | call later |
| | free lunch |
| | see you |

- **Prior:** 2 of 6 texts are spam, so $P(\text{spam}) = 1/3$ and $P(\text{ham}) = 2/3$.
- **Likelihoods:** spam has 4 words, and 2 are *free*, so $P(\text{free} \mid \text{spam}) = 2/4$. Ham has
  8 words, and 1 is *free*, so $P(\text{free} \mid \text{ham}) = 1/8$.

Score a new text, "free". Multiply each class's prior by its likelihood:

- spam: $1/3 \times 1/2 = 1/6$
- ham: $2/3 \times 1/8 = 1/12$

As a probability, $P(\text{spam} \mid \text{free}) = \frac{1/6}{1/6 + 1/12} = 2/3$.

Now score "free lunch". *Lunch* never appears in spam, so $P(\text{lunch} \mid \text{spam}) = 0$. The spam
score becomes 0, and the answer is "certainly ham", whatever else the text says. One unseen word vetoes
everything.

The fix is **Laplace smoothing:** add 1 to every word's count in every class, so no likelihood is ever 0.
The formula below finishes this example with it.

## The formula

Bayes' rule turns the likelihood of a word into the probability of spam:

$$P(\text{spam} \mid \text{word}) = \frac{P(\text{word} \mid \text{spam})\, P(\text{spam})}{P(\text{word} \mid \text{spam})\, P(\text{spam}) + P(\text{word} \mid \text{ham})\, P(\text{ham})}$$

| Symbol | Meaning |
|---|---|
| $P(\text{spam})$ | the prior: the share of texts that are spam |
| $P(\text{ham})$ | $1 - P(\text{spam})$ |
| $P(\text{word} \mid \text{spam})$ | the likelihood: how often spam uses the word |
| $P(\text{spam} \mid \text{word})$ | the answer: the chance of spam once you've seen the word |

The bottom line is just the top line plus the same score for ham, so the two answers add up to 1.

Worked, for a filter with $P(\text{spam}) = 0.2$, $P(\text{free} \mid \text{spam}) = 0.3$ and
$P(\text{free} \mid \text{ham}) = 0.02$: $\frac{0.3 \times 0.2}{0.3 \times 0.2 + 0.02 \times 0.8} = \frac{0.06}{0.06 + 0.016} \approx 0.79$.
*Free* is 15 times as common in spam, so a 20% prior jumps to 79%.

For a whole message, each class gets a score: its prior times the likelihood of every word in the text.

$$\text{score}(c) = P(c) \prod_{i=1}^{k} P(w_i \mid c), \qquad P(w \mid c) = \frac{\text{count}(w, c) + 1}{\text{words}(c) + V}$$

| Symbol | Meaning |
|---|---|
| $c$ | a class: spam or ham |
| $w_1, \dots, w_k$ | the $k$ words in the text |
| $\prod$ | multiply all the terms together |
| $\text{count}(w, c)$ | how many times word $w$ appears in class $c$'s training texts |
| $\text{words}(c)$ | the total number of words in class $c$'s training texts |
| $V$ | the vocabulary size: how many different words training saw |

$P(\text{spam} \mid \text{text})$ is then the spam score divided by the sum of both scores.

Worked, "free lunch" with smoothing: the six texts use $V = 9$ different words, so spam's likelihoods become
$\frac{2+1}{4+9} = \frac{3}{13}$ for *free* and $\frac{0+1}{13}$ for *lunch*. Ham's are $\frac{1+1}{8+9} = \frac{2}{17}$
and $\frac{2+1}{17} = \frac{3}{17}$. The spam score is $\frac{1}{3} \times \frac{3}{13} \times \frac{1}{13} \approx 0.0059$,
and the ham score is $\frac{2}{3} \times \frac{2}{17} \times \frac{3}{17} \approx 0.0138$. So
$P(\text{spam} \mid \text{free lunch}) = \frac{0.0059}{0.0059 + 0.0138} \approx 0.30$: unlikely, but no longer
ruled out.

## Try it

```toy bayes
{"title": "Read a text word by word",
 "prior": {"min": 0.01, "max": 0.99, "step": 0.01, "initial": 0.5},
 "words": [
   {"word": "free", "pSpam": 0.3, "pHam": 0.02},
   {"word": "prize", "pSpam": 0.1, "pHam": 0.002},
   {"word": "call", "pSpam": 0.4, "pHam": 0.05},
   {"word": "you", "pSpam": 0.33, "pHam": 0.29},
   {"word": "later", "pSpam": 0.01, "pHam": 0.1},
   {"word": "sorry", "pSpam": 0.005, "pHam": 0.025}
 ]}
```

The prior starts at 0.5, but spam is far rarer than half. Set it to 0.2 and tick *free* to get the worked
0.79, then tick *later* and watch it fall to 0.27. Ticking
*free* and *prize* gives 0.99, because the filter counts two clues that usually come together as separate
evidence. Then drag the prior to 0.01 with only *free* ticked: the same word now gives just 0.13.

## In code

`MultinomialNB` is scikit-learn's Naive Bayes for word counts, and `CountVectorizer` makes the counts. On
the six texts it reproduces the hand numbers.

```python
# script_id: day_021_naive_bayes/toy
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.naive_bayes import MultinomialNB

texts = ["free cash", "free prize",                                    # spam
         "lunch today", "call later", "free lunch", "see you"]        # ham
labels = [1, 1, 0, 0, 0, 0]                                            # 1 = spam

vec = CountVectorizer()
nb = MultinomialNB().fit(vec.fit_transform(texts), labels)             # alpha=1.0: add 1 to every count
probs = np.exp(nb.feature_log_prob_)                                   # rows: ham, spam
for word in ["free", "lunch"]:
    j = vec.vocabulary_[word]
    print(f"P({word} | spam) = {probs[1, j]:.3f}   P({word} | ham) = {probs[0, j]:.3f}")
print(f"P(spam) = {np.exp(nb.class_log_prior_[1]):.3f}")
print(f"P(spam | 'free lunch') = {nb.predict_proba(vec.transform(['free lunch']))[0, 1]:.2f}")
```

```text
P(free | spam) = 0.231   P(free | ham) = 0.118
P(lunch | spam) = 0.077   P(lunch | ham) = 0.176
P(spam) = 0.333
P(spam | 'free lunch') = 0.30
```

These are $3/13$, $2/17$, $1/13$ and $3/17$ from the smoothed formula. `alpha` is the number added to every
count: 1.0 by default. The model stores log probabilities (`feature_log_prob_`), because multiplying hundreds
of small numbers would round down to 0.

Now the real SMS Spam Collection: 5,574 texts, 13.4% of them spam. The script drops the 403 repeated texts
first, so no copy lands in both the training and test sets
([D06](../../Phase_1_Foundations/Day_006_splitting_without_leakage/splitting_without_leakage.md)). Then it
puts Naive Bayes next to [D20](../Day_020_text_features_tfidf/text_features_tfidf.md)'s TF-IDF + logistic
regression, each in a [`Pipeline`](../Day_011_ridge_and_lasso/ridge_and_lasso.md).

```python
# script_id: day_021_naive_bayes/sms
import os
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import make_pipeline

DATA_DIR = Path(os.environ.get("ML_DATA", "datasets"))
df = pd.read_csv(DATA_DIR / "sms_spam" / "SMSSpamCollection", sep="\t", header=None,
                 names=["label", "text"], quoting=3)
df = df.drop_duplicates("text")                    # 403 repeats out, before splitting
y = (df["label"] == "spam").astype(int)
X_tr, X_te, y_tr, y_te = train_test_split(df["text"], y, test_size=0.25, stratify=y, random_state=42)

models = {"Naive Bayes, counts": make_pipeline(CountVectorizer(), MultinomialNB()),
          "LogReg, TF-IDF (D20)": make_pipeline(TfidfVectorizer(), LogisticRegression())}
for name, model in models.items():
    p = model.fit(X_tr, y_tr).predict_proba(X_te)[:, 1]
    pred = (p > 0.5).astype(int)
    sure = np.mean((p < 0.01) | (p > 0.99))        # share of near-certain answers
    print(f"{name:21} precision {precision_score(y_te, pred):.3f}  recall {recall_score(y_te, pred):.3f}  "
          f"near-certain {sure:.0%}")

nb_model = models["Naive Bayes, counts"]
vec, nb = nb_model[0], nb_model[1]
ratio = np.exp(nb.feature_log_prob_[1] - nb.feature_log_prob_[0])   # P(word | spam) / P(word | ham)
top = np.argsort(ratio)[::-1][:5]
words = vec.get_feature_names_out()
print("strongest spam words:", ", ".join(f"{words[i]} x{ratio[i]:.0f}" for i in top))
```

```text
Naive Bayes, counts   precision 0.949  recall 0.914  near-certain 91%
LogReg, TF-IDF (D20)  precision 0.967  recall 0.730  near-certain 1%
strongest spam words: claim x183, prize x172, nokia x112, 150p x106, co x93
```

Precision and recall are
[D13](../Day_013_classification_metrics/classification_metrics.md)'s. At the default 0.5 cut-off, Naive Bayes
catches 91% of the test spam, and logistic regression catches 73%. Part of that gap is the cut-off itself,
which D13 shows how to move. The word ratios are the playground's ratio column, learned from real texts:
*claim* is 183 times as likely in spam.

> **Watch out:** Naive Bayes counts correlated words as separate clues, so its probabilities are too extreme:
> 91% of its test answers are below 0.01 or above 0.99. Trust its ranking of texts more than its numbers.

## Quick check

```toy quiz
{"questions": [
  {"q": "P(spam) = 0.5, P(\"free\" | spam) = 0.3 and P(\"free\" | ham) = 0.02. What is P(spam | \"free\")?",
   "options": ["0.3", "0.5", "About 0.94"], "answer": 2,
   "why": "0.3 × 0.5 = 0.15 and 0.02 × 0.5 = 0.01, so 0.15 / 0.16 ≈ 0.94. The same word gave 0.79 when spam was rarer: the prior matters."},
  {"q": "A word never appeared in any training spam. Without smoothing, what happens to a new text that contains it?",
   "options": ["Its spam score becomes 0, whatever its other words say", "The word is skipped", "Its spam score doubles"],
   "answer": 0,
   "why": "The likelihood is 0, and a product with a 0 in it is 0. Adding 1 to every count (alpha = 1.0) fixes it."},
  {"q": "What is \"naive\" about Naive Bayes?",
   "options": ["It ignores the prior", "It treats the words as independent once the class is known", "It uses only one word per text"],
   "answer": 1,
   "why": "Multiplying the likelihoods assumes no word tells you about another, which is why free + prize together look extra certain."}
]}
```

## Next

[D22: Project 2: an SMS Spam Filter](../Day_022_project_sms_spam_filter/project_sms_spam_filter.md) pits Naive
Bayes against logistic regression under one protocol, with a tuned cut-off and a look at their mistakes.

Data: SMS Spam Collection v.1 ([UCI Machine Learning Repository, dataset 228](https://archive.ics.uci.edu/dataset/228/sms+spam+collection)), CC BY 4.0; cite Almeida, T. A., Gómez Hidalgo, J. M. and Yamakami, A. (2011), "Contributions to the Study of SMS Spam Filtering: New Collection and Results", *Proceedings of the 2011 ACM Symposium on Document Engineering*.
