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
| PyTorch (`torch`) | 2.15.0 | D31 | PyPI only: **APIs not yet introspected** (verify before writing Phase 4) |
| torchvision | 0.29.2 | D33 | PyPI only: **not yet introspected** |
| MLflow | 3.18.0 | D44 | PyPI only: **not yet introspected** |
| FastAPI | 0.165.0 | D46 | PyPI only: **not yet introspected** |
| Pydantic | 2.14.4 | D46 | PyPI only: **not yet introspected** |
| joblib | 1.6.0 | D46 | PyPI only: **not yet introspected** |

The verification venv is `.restructure/ml/venv` (gitignored). `tools/run_scripts.py` uses it for ML lessons.
Install it with:
```bash
python3 -m venv .restructure/ml/venv
.restructure/ml/venv/bin/pip install scikit-learn==1.9.1 numpy==2.5.5 pandas==3.1.1 matplotlib==3.11.2 scipy==1.18.1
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
| `Ridge`, `Lasso` | `alpha=1.0` by default | D11 |
| `cross_val_score` | `cv=None` means 5-fold | D10 |
| `OneHotEncoder` | `sparse_output=True` by default (no `sparse=`); `handle_unknown="error"` by default, so pass `"ignore"` | D15 |
| `SimpleImputer` | `strategy="mean"` by default | D15 |
| `StandardScaler().set_output(transform="pandas")` | available | D15 |
| `KNeighborsClassifier` | `n_neighbors=5`, `metric="minkowski"` (Euclidean with the default `p=2`) | D16 |
| `KMeans` | `n_clusters=8`, `n_init="auto"`, `init="k-means++"` | D17 |
| `PCA` | `n_components=None` keeps all | D18 |
| `TfidfVectorizer` | `smooth_idf=True`, `sublinear_tf=False`, `norm="l2"`, `lowercase=True` | D19 |
| `DecisionTreeClassifier` | `criterion="gini"`, `max_depth=None` | D21 |
| `RandomForestClassifier` | `n_estimators=100`, `max_features="sqrt"`, `oob_score=False` | D23 |
| `HistGradientBoostingClassifier` | `max_bins=255`, `early_stopping="auto"`, `learning_rate=0.1`, `max_iter=100`, `categorical_features="from_dtype"` | D25 |
| `HalvingRandomSearchCV` | **still experimental:** importing it without the enabling import raises an error | D27 |
| `sklearn.inspection.permutation_importance` | `n_repeats=5` | D26 |
| `sklearn.inspection.PartialDependenceDisplay` | available | D26 |
| `train_test_split` | `shuffle=True` by default, so pass `shuffle=False` for a time-ordered split | D06 |
| `TimeSeriesSplit` | `n_splits=5` | D45 |
| pandas chained assignment (`df["a"][0] = …`) | **does nothing** in pandas 3 and warns (`ChainedAssignmentError`); use `df.loc[0, "a"] = …` | D02+ |
| pandas text columns | default dtype is `str` | D02+ |
| matplotlib | the default backend on a Mac is `macosx`; the checks set `MPLBACKEND=Agg`, so lessons never call `matplotlib.use` | all |

**NumPy 2.5.5:** the core array API is present and safe to use without further checks: `array`, `asarray`,
`arange`, `linspace`, `logspace`, `maximum`, `minimum`, `where`, `outer`, `dot`, `matmul`, `sqrt`, `exp`, `log`,
`mean`, `std`, `clip`, `isclose`, `allclose`, `c_`, `column_stack`, `random.default_rng`, and
`linalg.lstsq` (`rcond=None` by default), plus `sum`, `abs`, `max`, `min`, `zeros`, `zeros_like`, `ones`,
`ones_like`, `ndindex`, `argmin`, `argmax`, `round`, `percentile`, `median`, `meshgrid`, `concatenate`, `unique`,
`cumsum`, `diff`, `histogram`; and on `np.random.default_rng(42)`: `uniform`, `normal`, `integers`, `choice`,
`permutation`, `shuffle`, `binomial`. Introspect anything else.

**matplotlib 3.11.2:** `plt.subplots`, `plt.close`; `Figure.savefig`, `colorbar`, `tight_layout`, `suptitle`;
`Axes.plot`, `scatter`, `hist`, `bar`, `barh`, `set`, `legend`, `axhline`, `axvline`, `axhspan`, `vlines`, `hlines`,
`contour`, `contourf`, `clabel`, `loglog`, `semilogy`, `set_xscale`, `set_yscale`, `annotate`, `text`,
`fill_between`, `imshow`, `grid`, `twinx`. All present (checked 2026-11-28).

**Still to verify** (before the day is written): the exact `TfidfVectorizer` IDF formula wording (D19); the
`HalvingRandomSearchCV` enabling-import path (D27); everything in PyTorch, torchvision, MLflow, FastAPI and
Pydantic (Phase 4–5), including `weights=` vs. `pretrained=` and the `torch.load` defaults.

## 3. Datasets

Lessons read data from `ML_DATA` (default `datasets/`); the checks point it at `courses/ml/datasets/`.

| Dataset | Days | Source | Licence | Status |
|---|---|---|---|---|
| Bike Sharing (hourly) | D02–D08, D15, D17, D22 | UCI ML Repository, dataset 275 (Fanaee-T & Gama) | **CC BY 4.0** (UCI page, confirmed by the owner 2026-11-28). Credit it, and cite Fanaee-T & Gama (2013), doi:10.1007/s13748-013-0040-3 | committed unmodified in `datasets/bike_sharing/`, with `ATTRIBUTION.md` |
| SMS Spam Collection | D19, D20, D40 | UCI, dataset 228 | ⚠ to verify | not fetched |
| Default of Credit Card Clients (Taiwan) | D23–D28, D43–D50 | UCI, dataset 350 | ⚠ to verify | not fetched |
| Fashion-MNIST | D33, D37–D42 | Zalando Research (GitHub) | ⚠ to verify | not fetched; commit only a small slice |
| Digits (8×8) | D18 | bundled with scikit-learn (`load_digits`) | ships with scikit-learn | available offline |
| Generated data | D01, D10, D12, D16, D29, D30 … | made in the lesson script with a fixed seed | n/a | always available |

Dataset facts that lessons state (a leaky column, duplicates, odd category codes) must be checked against the
dataset's own documentation once it's downloaded.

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
| Temperature vs. rentals | correlation of °C (`temp × 41`) with `cnt` is 0.40; `LinearRegression` on all rows gives $w = 9.30$ rentals per °C, $b = -0.04$ (as used in D04) |


## 4. Day map

`day_map.json` holds every day's folder, slug, path and `script_id` prefix. Phase folders:
`Phase_1_Foundations` (D01–08), `Phase_2_Supervised_and_Unsupervised_Learning` (D09–20),
`Phase_3_Trees_and_Ensembles` (D21–28), `Phase_4_Deep_Learning` (D29–42), `Phase_5_ML_in_Production` (D43–50).
