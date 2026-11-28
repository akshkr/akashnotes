# REFERENCE: the ML course's source of truth

Versions, verified APIs and datasets. A lesson may use an API only if it's listed here as verified (or the
writer introspects it against the pinned version first and adds it here). **Facts first:** change this file,
then every lesson that restates the fact, then add a line to the changelog.

Last verified: **2026-11-28**.

## 1. Pinned stack

The latest release of each package on PyPI, checked with `pip index versions` on 2026-11-28.

| Package | Version | Used from | Verified how |
|---|---|---|---|
| Python | 3.12 | D02 | the verification venv |
| NumPy | 2.5.5 | D02 | installed in the verification venv |
| pandas | 3.1.1 | D02 | installed |
| matplotlib | 3.11.2 | D02 | installed |
| SciPy | 1.18.1 | D47 | installed |
| scikit-learn | 1.9.1 | D04 | installed; the APIs in §2 introspected |
| PyTorch (`torch`) | 2.15.0 | D31 | installed; APIs in §2b introspected |
| torchvision | 0.29.2 | D33 | installed; APIs in §2b introspected |
| MLflow | 3.18.0 | D44 | installed; APIs in §2b introspected |
| FastAPI | 0.165.0 | D46 | installed; APIs in §2b introspected |
| Pydantic | 2.14.4 | D46 | installed; APIs in §2b introspected |
| xlrd | 2.0.2 | data prep only | installed (converting the credit-default `.xls`; not used in lessons) |
| httpx2 | 2.16.2 | D46 | installed (FastAPI's `TestClient` needs it without a deprecation warning) |
| joblib | 1.6.0 | D46 | installed; APIs in §2b introspected |

The verification venv is `.restructure/ml/venv` (gitignored). `tools/run_scripts.py` uses it for ML lessons.
Install it with:
```bash
python3 -m venv .restructure/ml/venv
.restructure/ml/venv/bin/pip install scikit-learn==1.9.1 numpy==2.5.5 pandas==3.1.1 matplotlib==3.11.2 scipy==1.18.1 \
    torch==2.15.0 torchvision==0.29.2 mlflow==3.18.0 fastapi==0.165.0 pydantic==2.14.4 joblib==1.6.0 httpx2==2.16.2
```

## 2. Verified APIs and defaults (scikit-learn 1.9.1, pandas 3.1.1)

Introspected from the installed packages (`inspect.signature`, docstrings) on 2026-11-28.

| API | Fact | Days |
|---|---|---|
| `sklearn.metrics.root_mean_squared_error(y_true, y_pred, *, sample_weight=None, multioutput="uniform_average")` | exists; `mean_squared_error` has **no** `squared=` parameter any more | D05+ |
| `LogisticRegression` | **no `multi_class`** parameter. **`penalty` is deprecated since 1.8 (removed in 1.10):** use `l1_ratio` (0 = L2, the default 0.0; 1 = L1) and `C` (default 1.0; `C=np.inf` = unpenalized). Default solver `lbfgs`. | D12, D33 |
| `sklearn.metrics.log_loss(y_true, y_proba=None, *, normalize=True, sample_weight=None, labels=None, y_pred="deprecated")` | `y_pred` was renamed **`y_proba`** in 1.9 (the old name goes in 1.11); pass the probabilities positionally | D12+ |
| `LogisticRegression(penalty=…)` | raises a `FutureWarning` ("deprecated in version 1.8 and will be removed in 1.10") | D12 |
| `LogisticRegression(l1_ratio=1)` | needs `solver="liblinear"` or `"saga"`: the default `lbfgs` raises `ValueError` ("supports only 'l2' or None penalties") | D11, D12 |
| `LogisticRegression.predict` (binary) | predicts 1 when `decision_function > 0`, i.e. $p > 0.5$ strictly | D12, D13 |
| `LinearRegression(*, fit_intercept=True, copy_X=True, tol=1e-06, n_jobs=None, positive=False)` | a 1-D NumPy array or list as `X` raises `ValueError: Expected 2D array, got 1D array instead`; a pandas Series (`df["col"]`) raises `ValueError: Expected a 2-dimensional container but got <class 'pandas.Series'> instead` (use `df[["col"]]`); fitting on a DataFrame and then predicting on a bare array warns "X does not have valid feature names" | D04+ |
| `mean_absolute_error(y_true, y_pred, *, sample_weight=None, multioutput="uniform_average")`; `r2_score(…, force_finite=True)` | available; `mean_squared_error(…, squared=False)` raises `TypeError` (unexpected keyword) | D05 |
| `CountVectorizer` | `lowercase=True`, `token_pattern="(?u)\b\w\w+\b"` (drops one-letter words), `binary=False` | D01, D21 |
| `train_test_split(…, shuffle=False, random_state=42)` | runs warning-free | D06+ |
| pandas `df.dropna(inplace=True)` | returns `None` and warns `Pandas4Warning` ("the inplace keyword … is deprecated"): reassign instead | D02 |
| `PolynomialFeatures(degree=2, *, interaction_only=False, include_bias=True, order="C")` | degree 2 of x = 3 with `include_bias=False` gives `[3, 9]` | D10 |
| `KFold(n_splits=5, *, shuffle=False, random_state=None)`; `cross_val_score(cv=None)` | an int/None `cv` means `KFold` for regressors and `StratifiedKFold` for classifiers, both unshuffled; scorer `"neg_root_mean_squared_error"` exists | D10 |
| `Ridge`, `Lasso` | `alpha=1.0` by default | D11 |
| `SVC`, `LinearSVC` | `SVC`: `C=1.0`, `kernel="rbf"`, `gamma="scale"`; `LinearSVC`: `C=1.0`, `loss="squared_hinge"`, `dual="auto"` | D16 |
| `GaussianMixture` | `n_components=1`, `covariance_type="full"`, `max_iter=100`, `n_init=1`; has `predict_proba` and `bic` | D18 |
| `MultinomialNB` | `alpha=1.0` (Laplace smoothing), `fit_prior=True`; `ComplementNB` also exists | D01, D21 |
| `cross_val_score` | `cv=None` means 5-fold | D10 |
| `OneHotEncoder` | `sparse_output=True` by default (no `sparse=`); `handle_unknown="error"` by default, so pass `"ignore"` | D14 |
| `SimpleImputer` | `strategy="mean"` by default | D14 |
| `StandardScaler().set_output(transform="pandas")` | available | D14 |
| `KNeighborsClassifier` | `n_neighbors=5`, `metric="minkowski"` (Euclidean with the default `p=2`) | D15 |
| `KMeans` | `n_clusters=8`, `n_init="auto"`, `init="k-means++"` | D17 |
| `PCA` | `n_components=None` keeps all | D19 |
| `TfidfVectorizer` | `smooth_idf=True`, `sublinear_tf=False`, `norm="l2"`, `lowercase=True`. idf = ln((1 + n)/(1 + df)) + 1 (checked numerically: df = n gives 1.0; n = 3, df = 1 gives 1.6931). The default `token_pattern` `(?u)\b\w\w+\b` **drops one-letter words** | D20 |
| `DecisionTreeClassifier` | `criterion="gini"`, `max_depth=None` | D23 |
| `RandomForestClassifier` | `n_estimators=100`, `max_features="sqrt"`, `oob_score=False` | D24 |
| `RandomForestClassifier` (more) | `bootstrap=True`; `oob_score_` is **accuracy** unless `oob_score` is given a callable `metric(y_true, y_pred)`; `oob_decision_function_` holds the out-of-bag probabilities. Each tree in `estimators_` is fitted without feature names: score one on `X.to_numpy()` to avoid a warning. On the Phase 3 split, `max_features_` = 4 of 23 | D24 |
| `MLPClassifier` | `hidden_layer_sizes=(100,)`, `activation="relu"` (also `"identity"`, `"logistic"`, `"tanh"`), `solver="adam"`, `alpha=0.0001`, `learning_rate_init=0.001`, `max_iter=200`, `early_stopping=False`; fitted: `coefs_`, `intercepts_`, `n_iter_`, `out_activation_` (`"logistic"` for binary). Hitting `max_iter` raises `ConvergenceWarning` | D29 |
| `HistGradientBoostingClassifier` | `max_bins=255`, `early_stopping="auto"`, `learning_rate=0.1`, `max_iter=100`, `categorical_features="from_dtype"` | D25 |
| `HalvingRandomSearchCV`, `HalvingGridSearchCV` | **still experimental:** first `from sklearn.experimental import enable_halving_search_cv  # noqa: F401`, then import them from `sklearn.model_selection` | D27 |
| `sklearn.inspection.permutation_importance` | `n_repeats=5` | D26 |
| `sklearn.inspection.PartialDependenceDisplay` | available | D26 |
| `train_test_split` | `shuffle=True` by default, so pass `shuffle=False` for a time-ordered split | D06 |
| `TimeSeriesSplit` | `n_splits=5` | D45 |
| `GroupKFold(n_splits=5, *, shuffle=False, random_state=None)` | keeps each group (e.g. one day's hours) inside one fold; pass `groups=` to `cross_val_score` | D45 |
| pandas chained assignment (`df["a"][0] = …`) | **does nothing** in pandas 3 and warns (`ChainedAssignmentError`); use `df.loc[0, "a"] = …` | D02+ |
| pandas text columns | default dtype is `str` | D02+ |
| matplotlib | the default backend on a Mac is `macosx`; the checks set `MPLBACKEND=Agg`, so lessons never call `matplotlib.use` | all |
| `ColumnTransformer` | `remainder="drop"` by default (also `"passthrough"`); `verbose_feature_names_out=True`; an empty column list in a step is allowed | D14 |
| `FunctionTransformer(func=None, inverse_func=None, *, validate=False, …)`; `ColumnTransformer(remainder=<transformer>)` | wraps a stateless function as a pipeline step; `remainder` also accepts a transformer, applied to the unlisted columns | D28 |
| `OneHotEncoder(handle_unknown="error")` (default) | an unseen category at transform raises `ValueError: Found unknown categories ['snow'] in column 0 during transform`. With `set_output(transform="pandas")` it raises "Pandas output does not support sparse data…": pass `sparse_output=False` | D14 |
| `SVC` / `LinearSVC` (more) | `SVC(probability=…)` defaults to `"deprecated"`; a fitted linear `SVC` has `coef_`, `intercept_`, `support_vectors_`, `n_support_`; `LinearSVC` has **no** `support_vectors_` | D16 |
| `make_moons(n_samples=100, *, shuffle=True, noise=None, random_state=None)` | signature | D16, D29 |
| `KNeighborsRegressor` | `n_neighbors=5`, `weights="uniform"`, `metric="minkowski"`, `p=2` | D15 |
| `KMeans` (more) | `max_iter=300`, `algorithm="lloyd"`; fitted: `inertia_`, `labels_`, `cluster_centers_`; `predict`, `fit_predict` | D17 |
| `silhouette_score(X, labels, *, metric="euclidean", sample_size=None, random_state=None, **kwds)` | signature (all 17,379 bike rows take about 2 s) | D17 |
| `GaussianMixture` (more) | `init_params="kmeans"`, `tol=0.001`, `reg_covar=1e-06`, `max_iter=100`, `n_init=1`, `random_state=None`; has `aic`, `bic`, `score`, `score_samples`, `predict_proba` | D18 |
| `MultinomialNB(*, alpha=1.0, force_alpha=True, fit_prior=True, class_prior=None)` | signature; fitted: `feature_log_prob_`, `class_log_prior_` | D21 |
| `precision_score`, `recall_score` | `average="binary"`, `zero_division="warn"` | D13, D21 |
| `precision_recall_curve(y_true, y_score, *, pos_label=None, sample_weight=None, drop_intermediate=False)`; `average_precision_score(y_true, y_score, *, average="macro", pos_label=1, sample_weight=None)` | signatures | D22, D28 |
| `StratifiedKFold(n_splits=5, *, shuffle=False, random_state=None)`; `cross_val_predict(…, method="predict")` | signatures; pass `method="predict_proba"` for probabilities | D22, D28 |
| `load_digits(*, n_class=10, return_X_y=False, as_frame=False)` | 1,797 images × 64 pixels, values 0–16; bundled with scikit-learn (no download) | D19 |
| `CountVectorizer` / `TfidfVectorizer` `token_pattern` | default `(?u)\b\w\w+\b` drops one-letter tokens; `r"(?u)\b\w+\b"` keeps "i" and "2" | D20 |
| `GridSearchCV(estimator, param_grid, *, scoring=None, n_jobs=None, refit=True, cv=None, …)` | `cv=None` means 5-fold; `refit=True` refits the best settings on all the rows it was given | D11, D27 |
| `make_pipeline(...)` step names | the lower-cased class names (`standardscaler`, `ridge`), so a grid uses `ridge__alpha`; `pipe[-1]` is the last step | D11+ |
| `confusion_matrix(y, y_pred).ravel()` (binary) | returns `tn, fp, fn, tp` in that order | D13 |
| `roc_curve(y_true, y_score, *, pos_label=None, sample_weight=None, drop_intermediate=True)`; `roc_auc_score(y_true, y_score, *, average="macro", …)` | signatures; ROC AUC needs scores or probabilities, not labels | D13, D23+ |
| `class_weight="balanced"` | each class is weighted n / (2 · n_class): with 9 negatives and 1 positive, 0.56 and 5.0 | D13 |
| `export_text(decision_tree, *, feature_names=None, class_names=None, max_depth=10, spacing=3, decimals=2, show_weights=False)` | signature; trees also have `get_depth()`, `get_n_leaves()` | D23 |
| `HistGradientBoostingClassifier` (more) | `max_iter=100`, `learning_rate=0.1`, `max_leaf_nodes=31`, `min_samples_leaf=20`, `l2_regularization=0.0`, `max_bins=255`, `validation_fraction=0.1`, `n_iter_no_change=10`, `scoring="loss"`, `tol=1e-07`; **no** `feature_importances_`; fitted `validation_score_` (negative loss, `n_iter_`+1 entries, [0] before any tree). Early stopping "auto" is on above 10,000 rows; the model keeps all `n_iter_` trees (no rollback to the best). NaN in X fits without error | D25–D28 |
| `partial_dependence(estimator, X, features, *, …, response_method="auto", percentiles=(0.05, 0.95), grid_resolution=100, custom_values=None, method="auto", kind="average")` | raises `ValueError` on **integer** columns (cast with `X.astype(float)`); on boosting, `method="auto"` uses recursion and returns log-odds, so pass `method="brute", response_method="predict_proba"` for probabilities | D26, D28 |
| `permutation_importance(estimator, X, y, *, scoring=None, n_repeats=5, n_jobs=None, random_state=None, sample_weight=None, max_samples=1.0)` | signature | D26, D28 |
| `RandomizedSearchCV` | `n_iter=10`, `cv=None` (5-fold), `refit=True`, `random_state=None`; distributions from `scipy.stats.loguniform`, `randint` | D27 |
| `HalvingRandomSearchCV` | importing it without `from sklearn.experimental import enable_halving_search_cv` raises `ImportError`; `n_candidates="exhaust"`, `factor=3`, `resource="n_samples"`, `min_resources="smallest"`, `max_resources="auto"`, `cv=5`; fitted `n_candidates_`, `n_resources_` per round | D27 |
| `f1_score(y_true, y_pred, *, labels=None, pos_label=1, average="binary", sample_weight=None, zero_division="warn")` | signature; `average="macro"`, `"micro"` or `None` for multi-class | D33, D39 |

**NumPy 2.5.5:** the core array API is present and safe to use without further checks: `array`, `asarray`,
`arange`, `linspace`, `logspace`, `maximum`, `minimum`, `where`, `outer`, `dot`, `matmul`, `sqrt`, `exp`, `log`,
`mean`, `std`, `clip`, `isclose`, `allclose`, `c_`, `column_stack`, `random.default_rng`, and
`linalg.lstsq` (`rcond=None` by default), plus `sum`, `abs`, `max`, `min`, `zeros`, `zeros_like`, `ones`,
`ones_like`, `ndindex`, `argmin`, `argmax`, `round`, `percentile`, `median`, `meshgrid`, `concatenate`, `unique`,
`cumsum`, `diff`, `histogram`; and on `np.random.default_rng(42)`: `uniform`, `normal`, `integers`, `choice`,
`permutation`, `shuffle`, `binomial`. Introspect anything else.

**SciPy 1.18.1:** `scipy.stats.ks_2samp(data1, data2, alternative='two-sided', method='auto', *, axis=0, nan_policy='propagate', keepdims=False)` returns `.statistic`, `.pvalue`, `.statistic_location` (D47, D50); `loguniform`, `randint` (D27).

**matplotlib 3.11.2:** `plt.subplots`, `plt.close`; `Figure.savefig`, `colorbar`, `tight_layout`, `suptitle`;
`Axes.plot`, `scatter`, `hist`, `bar`, `barh`, `set`, `legend`, `axhline`, `axvline`, `axhspan`, `vlines`, `hlines`,
`contour`, `contourf`, `clabel`, `loglog`, `semilogy`, `set_xscale`, `set_yscale`, `annotate`, `text`,
`fill_between`, `imshow`, `grid`, `twinx`. All present (checked 2026-11-28).

## 2b. Verified APIs (PyTorch 2.15.0, torchvision 0.29.2, MLflow 3.18.0, FastAPI 0.165.0, Pydantic 2.14.4)

Introspected 2026-11-28.

| API | Fact | Days |
|---|---|---|
| `torch.load` | `weights_only=True` by default (safe loading); never load untrusted files | D32, D46 |
| `torch.manual_seed`, `torch.no_grad`, `torch.inference_mode` | available | D31+ |
| `nn.MSELoss`, `nn.BCEWithLogitsLoss`, `nn.CrossEntropyLoss` | available; `CrossEntropyLoss` has `label_smoothing` | D33 |
| `optim.SGD`, `optim.Adam`, `optim.AdamW` | SGD `momentum=0` by default; AdamW `weight_decay=0.01` by default | D34, D36 |
| `optim.lr_scheduler.CosineAnnealingLR`, `StepLR`, `OneCycleLR` | available | D34 |
| `nn.init.kaiming_normal_` (He), `nn.init.xavier_uniform_` | available | D35 |
| `nn.Linear`, `Conv2d`, `MaxPool2d`, `BatchNorm1d/2d`, `Dropout`, `Embedding`, `EmbeddingBag`, `Flatten`, `ReLU`, `Sequential`, `MultiheadAttention` | available | D29–D42 |
| `torch.utils.data.DataLoader`, `TensorDataset` | available | D32+ |
| `torchvision.models.resnet18(weights=…)` | takes `weights=`; **no `pretrained=`** parameter | D38 |
| `models.ResNet18_Weights`, `models.MobileNet_V3_Small_Weights` | exist; `MobileNet_V3_Small_Weights.DEFAULT` is `IMAGENET1K_V1` (a one-time download) | D38 |
| `mobilenet_v3_small(*, weights=None, progress=True)` | 2,542,856 parameters (features 927,008; ImageNet classifier 1,615,848: `Linear(576, 1024)`, Hardswish, Dropout(0.2), `Linear(1024, 1000)`); `weights.transforms()` resizes to 256, crops 224, normalizes with ImageNet mean/std; `transforms.v2.RGB()` turns 1 channel into 3. The weights file is `mobilenet_v3_small-047dcff4.pth`, 10,306,551 bytes, SHA-256 starts `047dcff4` (checked). `requires_grad=False` does **not** freeze BatchNorm's running stats in `train()` mode | D38 |
| `torchvision.transforms.v2` | import it explicitly (`import torchvision.transforms.v2 as T`); has `RandomHorizontalFlip`, `Normalize` | D37, D38 |
| `mlflow.set_tracking_uri`, `set_experiment`, `start_run`, `log_param(s)`, `log_metric(s)`, `log_artifact`, `search_runs` | available; set `MLFLOW_DISABLE_AGENT_HINT=1` to silence an install hint in output | D44 |
| `fastapi.FastAPI(lifespan=…)`, `fastapi.testclient.TestClient` | available; `TestClient` runs warning-free with `httpx2` installed | D46 |
| `pydantic.BaseModel`, `field_validator`, `ConfigDict` | available (v2 API) | D46 |
| MLflow tracking store (3.18.0) | the plain-folder store (`./mlruns`, `file://…`) **raises** `MlflowException` ("filesystem tracking backend … is in maintenance mode"): use SQLite, `mlflow.set_tracking_uri("sqlite:///mlflow.db")` (a relative path lands in the script's folder). The first run creates the tables and logs INFO lines, and SQLAlchemy emits a `SADeprecationWarning` from inside MLflow; `search_runs()` returns a DataFrame (`run_id`, `params.*`, `metrics.*`). Checked 2026-11-28 | D44, D50 |
| FastAPI 0.165 + Pydantic 2.14 + `TestClient` | a `BaseModel` request with `Field(ge=0)` returns 422 on a bad value; `TestClient(app).post(...)` runs warning-free under `-W error` (checked) | D46, D50 |
| `pydantic.create_model(name, __config__=ConfigDict(extra="forbid"), field=(type, Field(...)), …)` | builds a request model from a dict of fields; rejects bad values and extra keys (checked). `with TestClient(app):` is what runs the app's lifespan | D46, D50 |
| tensors and autograd | default dtype `float32`; `torch.from_numpy` keeps `float64`; `.backward()` **adds** into `.grad` (x² at 3: 6, then 12), so zero it each step; `.numpy()` on a tensor that requires grad raises (use `.detach()`); an in-place update of a leaf that requires grad outside `torch.no_grad()` raises `RuntimeError`; mixing float64 and float32 in a matmul raises | D31 |
| `optim.SGD` / `Adam` / `AdamW` defaults | SGD `lr=0.001`, `momentum=0`, `dampening=0`, `nesterov=False` (its buffer is v = βv + g); Adam and AdamW `lr=0.001`, `betas=(0.9, 0.999)`; Adam `weight_decay=0`, AdamW `0.01` (AdamW with `weight_decay=0` equals Adam). AdamW multiplies each weight by (1 − lr·wd) each step, so 0.01 at lr 1e-3 barely acts | D34, D36 |
| `lr_scheduler.CosineAnnealingLR(optimizer, T_max, eta_min=0.0, last_epoch=-1)` | signature | D34 |
| `nn.Dropout` | `p=0.5` by default; only active in `model.train()` mode, so call `model.eval()` before scoring | D36 |
| `torch.save(obj, f)`; `Module.state_dict()`; `load_state_dict(state_dict, strict=True, assign=False)` | signatures; save the `state_dict`, not the whole module | D32, D39, D46 |
| `torchvision.datasets.FashionMNIST.classes` | `['T-shirt/top', 'Trouser', 'Pullover', 'Dress', 'Coat', 'Sandal', 'Shirt', 'Sneaker', 'Bag', 'Ankle boot']` (labels 0–9; a class attribute, no download needed) | D33+ |
| `F.scaled_dot_product_attention(query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False, scale=None, enable_gqa=False)` | with `scale=None` it divides by √(query.size(−1)); matches `softmax(Q @ K.T / √d) @ V` (checked); the value width can differ from d_k | D41 |
| `nn.EmbeddingBag` | `mode="mean"` by default; with `padding_idx` the padding rows are left out of the mean | D40, D42 |
| `transforms.v2` on a batch | `RandomHorizontalFlip(p=0.5)`; called on a batch tensor `(N, 1, 28, 28)` it makes **one** random choice for the whole batch (all flip or none, checked), so apply it per image: `torch.stack([augment(x) for x in xb])` | D37, D39 |

**Still to verify:** any API not listed in §2 or §2b, before the day that uses it is written.

## 3. Datasets

Lessons read data from `ML_DATA` (default `datasets/`); the checks point it at `courses/ml/datasets/`.

| Dataset | Days | Source | Licence | Status |
|---|---|---|---|---|
| Bike Sharing (hourly) | D02–D09, D14, D17, D31, D32, D45 | UCI ML Repository, dataset 275 (Fanaee-T & Gama) | **CC BY 4.0** (UCI page, confirmed by the owner 2026-11-28). Credit it, and cite Fanaee-T & Gama (2013), doi:10.1007/s13748-013-0040-3 | committed unmodified in `datasets/bike_sharing/`, with `ATTRIBUTION.md` |
| SMS Spam Collection | D20–D22, D40, D42 | UCI, dataset 228 (Almeida & Gómez Hidalgo) | **CC BY 4.0** (UCI page, read 2026-11-28) | committed unmodified in `datasets/sms_spam/`, with `ATTRIBUTION.md` |
| Default of Credit Card Clients (Taiwan) | D23–D28, D44–D48, D50 | UCI, dataset 350 (Yeh) | **CC BY 4.0** (UCI page, read 2026-11-28) | committed as CSV (converted from .xls) in `datasets/credit_default/`, with `ATTRIBUTION.md` |
| Fashion-MNIST | D33–D39 | Zalando Research (GitHub) | **MIT** (repository `LICENSE`) | a class-balanced slice committed in `datasets/fashion_mnist/`; full files local only (`full/`, gitignored) |
| Digits (8×8) | D19 | bundled with scikit-learn (`load_digits`) | ships with scikit-learn | available offline |
| Generated data | D01, D10, D12, D15–D18, D29, D30 … | made in the lesson script with a fixed seed | n/a | always available |

Dataset facts that lessons state (a leaky column, duplicates, odd category codes) must be checked against the
dataset's own documentation once it's downloaded.

### SMS Spam Collection: verified facts (checked 2026-11-28)
| Fact | Value |
|---|---|
| File | `SMSSpamCollection`: tab-separated `label<TAB>text`, no header, UTF-8. Load: `pd.read_csv(DATA_DIR / "sms_spam" / "SMSSpamCollection", sep="\t", header=None, names=["label", "text"], quoting=3)` |
| Size | 5,574 messages: 4,827 ham, 747 spam (13.4%) |
| **Duplicates** | 403 exact duplicate texts (5,171 unique): deduplicate before splitting |
| After deduplicating | 5,171 messages: 4,518 ham, 653 spam (12.6%). No text appears with both labels, so `drop_duplicates("text")` loses no labels |
| `&lt;#&gt;` | the HTML-escaped placeholder `<#>` appears in 197 unique messages (214 raw), all ham, so the tokens "lt" and "gt" become ham signals |
| Order | not chronological (per the readme) |

### Default of Credit Card Clients: verified facts (checked 2026-11-28)
| Fact | Value |
|---|---|
| File | `default_of_credit_card_clients.csv`, 30,000 rows, 25 columns, no missing values |
| Columns | `ID, LIMIT_BAL, SEX, EDUCATION, MARRIAGE, AGE, PAY_0, PAY_2…PAY_6, BILL_AMT1…6, PAY_AMT1…6, default payment next month` (target) |
| Target | `default payment next month`: 22.1% are 1 |
| **Undocumented codes** | `EDUCATION` takes 0–6 (0, 5 and 6 aren't documented); `MARRIAGE` takes 0–3 (0 isn't documented); `PAY_0` takes −2…8 |
| Demographic columns (D48 fairness audit) | `SEX` (1, 2), `EDUCATION`, `MARRIAGE`, `AGE` |
| Codebook meanings (UCI page, read 2026-11-28) | `SEX` 1 = male, 2 = female; `EDUCATION` 1 graduate school, 2 university, 3 high school, 4 others; `MARRIAGE` 1 married, 2 single, 3 others; `PAY_0` = repayment status in September 2005 (the latest month; `PAY_2`…`PAY_6` go back to April), −1 = pay duly, 1–8 = that many months late, 9 = nine or more. Codes −2 and 0 (PAY), 0/5/6 (EDUCATION) and 0 (MARRIAGE) aren't documented. `LIMIT_BAL` includes family (supplementary) credit, in NT dollars |

**Phase 3 shared protocol (D23–D28; computed 2026-11-28, sklearn 1.9.1).** Every Phase 3 lesson uses this split
so their numbers line up: drop `ID`, rename the target to `default`, then
`train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)` → 24,000 train / 6,000 test rows, 22.1%
default in each. Raw codes as numbers until D28 cleans them (trees don't need it). Main metric: ROC AUC on the
test set (`roc_auc_score` on `predict_proba(...)[:, 1]`); always predicting "no default" scores accuracy 0.779.

| Model (test set) | ROC AUC | PR-AUC | Accuracy |
|---|---|---|---|
| `StandardScaler` + `LogisticRegression(max_iter=1000)` | 0.708 | 0.494 | 0.808 |
| `DecisionTreeClassifier(max_depth=d, random_state=42)`, d = 2 / 4 / 6 / 10 / None | 0.690 / 0.735 / 0.745 / 0.721 / 0.608 | 0.425 / 0.478 / 0.501 / 0.466 / 0.284 | 0.817 / 0.818 / 0.816 / 0.810 / 0.718 |
| `RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=42)` | 0.755 | 0.536 | 0.812 |
| same, `min_samples_leaf=20` | 0.775 | 0.554 | 0.818 |
| `HistGradientBoostingClassifier(random_state=42)` (early stopping "auto" is on: >10,000 rows; stops at `n_iter_` 72) | 0.781 | 0.556 | 0.817 |
| **D28 model (Phase 5 reuses it):** `clean` (EDUCATION 0/5/6 → 4, MARRIAGE 0 → 3, `astype(float)`) + `HistGradientBoostingClassifier(random_state=42)`; CV PR-AUC 0.563 | 0.781 | 0.551 | stops at `n_iter_` 65 |

### Fashion-MNIST: verified facts (checked 2026-11-28)
| Fact | Value |
|---|---|
| Full set | 60,000 training + 10,000 test images, 28×28 grayscale, 10 classes of 6,000 training images each |
| Committed slice | `fashion_mnist_slice.npz`: `X_train` (6,000, 28, 28) uint8, `y_train`, `X_test` (1,000, 28, 28), `y_test`; 600/100 per class |
| Load | `np.load(DATA_DIR / "fashion_mnist" / "fashion_mnist_slice.npz")` |

**Phase 5 shared protocol (D44–D50).** "The D28 model" is the D28 row of the Phase 3 table above (`clean` + `HistGradientBoostingClassifier(random_state=42)` on the Phase 3 split). Every Phase 5 lesson rebuilds it in its own script (it trains in a few seconds), so each lesson runs on its own. Files a lesson writes (MLflow store, saved models, configs) go under the script's own folder or `ML_MODEL_DIR`, never into the repo.

**Phase 4 shared protocol (D33–D39; computed 2026-11-28, torch 2.15.0, 6 CPU threads).** Pixels as
`float32 / 255`. Validation: `train_test_split(X_train, y_train, test_size=1000, stratify=y_train,
random_state=42)` → 5,000 train / 1,000 validation (100 per class). The slice's 1,000 test images stay locked
until D39 scores its final model once. Training: `torch.manual_seed(42)` before building the model, a
`DataLoader(..., batch_size=64, shuffle=True, generator=torch.Generator().manual_seed(42))`,
`nn.CrossEntropyLoss()`, `torch.optim.Adam(lr=1e-3)`. Runs repeat exactly with these seeds.

| Model (validation set) | Params | 10 epochs: val loss / acc | 25 epochs: val loss / acc | Time (10 ep.) |
|---|---|---|---|---|
| **D33 MLP:** `Flatten, Linear(784, 128), ReLU, Linear(128, 10)` | 101,770 | 0.427 / 0.840 | 0.404 / 0.866 | ~2.5 s |
| Small CNN: `Conv2d(1, 16, 3), ReLU, MaxPool2d(2), Conv2d(16, 32, 3), ReLU, MaxPool2d(2), Flatten, Linear(800, 10)` | 12,810 | 0.454 / 0.830 | 0.409 / 0.845 | ~14 s |
| Wider CNN (D39 `make_cnn(c=32)`): `Conv2d(1, 32, 3), ReLU, MaxPool2d(2), Conv2d(32, 64, 3), ReLU, MaxPool2d(2), Flatten, Linear(1600, 10)` | 34,826 | val acc 0.845 | 15 epochs: 0.859 (D39's winner; test 0.842, scored once) | ~25–40 s for 15 epochs |

Honest caveat: on this 5,000-image slice, a CNN **matches** the MLP rather than beating it at these settings
(the small one with 8× fewer weights). The MLP's validation accuracy also jumps around from epoch to epoch
(0.806–0.840 over epochs 5–10). Don't promise a CNN win unless your own run shows one.

### Bike Sharing: verified facts (`hour.csv`, checked 2026-11-28)
| Fact | Value |
|---|---|
| Files | `hour.csv` (17,379 rows), `day.csv` (731 rows), `Readme.txt`. The zip's SHA-256 is `b70182d0…845401` |
| Columns | `instant, dteday, season, yr, mnth, hr, holiday, weekday, workingday, weathersit, temp, atemp, hum, windspeed, casual, registered, cnt` |
| Target | `cnt`, hourly rentals: min 1, median 142, mean 189.5, max 977 |
| **Leak** | `cnt == casual + registered` on **every** row, so drop `casual` and `registered` before modelling |
| Time span | 2011-01-01 to 2012-12-31, rows in time order (`instant` increases); 165 of 17,544 hours are absent (no rows); 8,645 rows in 2011 (`yr = 0`) and 8,734 in 2012 (`yr = 1`) |
| Missing values | none |
| Scaled columns | `temp` = °C ÷ 41 (0.02–1.0, i.e. 0.8–41 °C); `atemp` ÷ 50; `hum` ÷ 100; `windspeed` ÷ 67 (per the Readme) |
| Categories coded as numbers | `season` 1–4, `weathersit` 1–4 (4 = heavy rain/snow: only 3 hours), `weekday` 0–6, `hr` 0–23 |
| Source | Capital Bikeshare, Washington D.C.; weather from freemeteo (per the Readme) |
| Load it | `pd.read_csv(DATA_DIR / "bike_sharing" / "hour.csv", parse_dates=["dteday"])` |
| Shared baselines on that split (D06–D08) | test RMSE: mean predictor 236.5; temperature only 217.2 |
| Time-ordered split (D06) | `train_test_split(…, test_size=0.25, shuffle=False)`: training rows 2011-01-01 → 2012-07-02 (13,034), test rows 2012-07-02 → 2012-12-31 (4,345); mean `cnt` 167.8 (train) vs. 254.6 (test) |
| Temperature vs. rentals | correlation of °C (`temp × 41`) with `cnt` is 0.40; `LinearRegression` on all rows gives $w = 9.30$ rentals per °C, $b = -0.04$ (as used in D04) |


## 4. Day map

`day_map.json` holds every day's folder, slug, path and `script_id` prefix. Phase folders:
`Phase_1_Foundations` (D01–08), `Phase_2_Supervised_and_Unsupervised_Learning` (D09–22),
`Phase_3_Trees_and_Ensembles` (D23–28), `Phase_4_Deep_Learning` (D29–43), `Phase_5_ML_in_Production` (D44–50).
