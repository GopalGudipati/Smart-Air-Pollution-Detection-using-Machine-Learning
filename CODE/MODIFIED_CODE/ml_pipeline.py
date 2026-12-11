"""Level-1 corrected ML pipeline.

Fixes vs. the original code:
1. Real measured PM2.5 is used. It is NEVER overwritten with PM10*0.75-1.72.
2. PM2.5 is excluded from model *features* because the NAQI label is computed
   from PM2.5 (among other pollutants) -- including it would be target leakage.
3. Missing values are imputed (per-city median), not deleted with dropna()
   (which discarded 78.5% of rows and 17 of 26 cities).
4. Train/test split is by TIME (last 20% of dates are the test set),
   not a random shuffle of a time series.
5. Target is the official CPCB NAQI category (6 classes), not a made-up
   binary cut at PM2.5 > 115.
"""
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from aqi import CATEGORIES, compute_aqi

REQUIRED_COLUMNS = ["City", "Date", "PM2.5", "PM10", "NO", "NO2", "NOx", "NH3",
                    "CO", "SO2", "O3", "Benzene", "Toluene", "Xylene"]
POLLUTANTS = ["PM2.5", "PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3",
              "Benzene", "Toluene", "Xylene"]
# PM2.5 deliberately excluded -- see docstring point 2.
NUMERIC_FEATURES = ["PM10", "NO", "NO2", "NOx", "NH3", "CO", "SO2", "O3",
                    "Benzene", "Toluene", "Xylene", "month", "dayofweek"]
CATEGORICAL_FEATURES = ["City"]
FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES
TARGET = "AQI_Category"


def add_features(df):
    """Parse dates, coerce numeric columns, derive calendar features."""
    out = df.copy()
    # Parse ISO dates strictly first (Level 3.36): pandas 3's dayfirst=True inference
    # swaps month/day for dd<=12 and coerces dd>12 ISO dates to NaT (silently dropping
    # ~60% of rows downstream); pandas 2 parsed ISO leniently, which is how the shipped
    # preprocessed_v2.csv was made. Non-ISO (e.g. DD/MM/YYYY) dates keep dayfirst parsing.
    parsed = pd.to_datetime(out["Date"], errors="coerce", format="ISO8601")
    needs_fallback = parsed.isna() & out["Date"].notna()
    if needs_fallback.any():
        parsed.loc[needs_fallback] = pd.to_datetime(out["Date"][needs_fallback], errors="coerce", dayfirst=True)
    out["Date"] = parsed
    for col in POLLUTANTS:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    out["month"] = out["Date"].dt.month
    try:
        out["dayofweek"] = out["Date"].dt.day_of_week
    except AttributeError:  # pandas < 2.2
        out["dayofweek"] = out["Date"].dt.dayofweek
    return out


def preprocess_dataframe(df, missing_drop_threshold=0.40):
    """Clean an uploaded/raw frame and add NAQI label columns.

    Returns (clean_df, info_dict). Rows are kept unless the date is invalid or
    every NAQI pollutant is missing (so no AQI label can be computed).
    Columns missing in >threshold of rows are dropped and reported -- the
    pipeline imputer handles the rest at train/predict time, and per-city
    median imputation is applied here so the saved CSV is usable directly.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")

    out = add_features(df)
    out = out.drop_duplicates(subset=["City", "Date"], keep="first")
    out = out[out["Date"].notna()]

    # Columns are reported, not physically dropped: dropping one here would
    # break the fixed FEATURES list the saved pipeline was trained with.
    # They are per-city median imputed like every other pollutant.
    dropped_cols = [c for c in POLLUTANTS if out[c].isna().mean() > missing_drop_threshold]
    for city_median_col in POLLUTANTS:
        city_median = out.groupby("City")[city_median_col].transform("median")
        out[city_median_col] = out[city_median_col].fillna(city_median)
        out[city_median_col] = out[city_median_col].fillna(out[city_median_col].median())

    labels = out.apply(compute_aqi, axis=1, result_type="expand")
    labels.columns = ["AQI", "AQI_Category", "AQI_Category_Name", "Dominant_Pollutant"]
    out = pd.concat([out.reset_index(drop=True), labels], axis=1)
    out = out[out["AQI"].notna()].sort_values("Date").reset_index(drop=True)

    info = {
        "rows_in": int(len(df)),
        "rows_kept": int(len(out)),
        "cities": sorted(out["City"].dropna().unique().tolist()),
        "columns_high_missing_imputed": dropped_cols,
        "date_min": str(out["Date"].min().date()) if len(out) else None,
        "date_max": str(out["Date"].max().date()) if len(out) else None,
        "category_counts": {CATEGORIES[int(k)]: int(v)
                            for k, v in out[TARGET].value_counts().sort_index().items()},
    }
    return out, info


def time_split(df, test_fraction=0.20):
    """Split by date: the most recent test_fraction of the timeline is the test set."""
    cutoff = df["Date"].quantile(1 - test_fraction)
    train = df[df["Date"] <= cutoff]
    test = df[df["Date"] > cutoff]
    if train.empty or test.empty:
        raise ValueError("Time split produced an empty train or test set; check the date range.")
    return train, test, cutoff


def build_pipeline(algo):
    """algo: 'lr' | 'rf' | 'dt' | 'catboost'. Returns a fitted-ready Pipeline."""
    needs_scaling = algo == "lr"
    numeric_steps = [("imputer", SimpleImputer(strategy="median"))]
    if needs_scaling:
        numeric_steps.append(("scaler", StandardScaler()))
    numeric_pipe = Pipeline(numeric_steps)
    categorical_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("onehot", OneHotEncoder(handle_unknown="ignore")),
    ])
    preprocess = ColumnTransformer([
        ("num", numeric_pipe, NUMERIC_FEATURES),
        ("cat", categorical_pipe, CATEGORICAL_FEATURES),
    ])
    if algo == "lr":
        clf = LogisticRegression(max_iter=1000, class_weight="balanced")
    elif algo == "rf":
        clf = RandomForestClassifier(n_estimators=200, n_jobs=-1,
                                     class_weight="balanced_subsample", random_state=42)
    elif algo == "dt":
        clf = DecisionTreeClassifier(class_weight="balanced", random_state=42)
    elif algo == "catboost":
        from catboost import CatBoostClassifier  # optional dependency, imported lazily
        clf = CatBoostClassifier(verbose=False, auto_class_weights="Balanced", random_seed=42)
    else:
        raise ValueError(f"Unknown algorithm '{algo}'. Choose lr, rf, dt or catboost.")
    return Pipeline([("preprocess", preprocess), ("model", clf)])


ALGO_NAMES = {"lr": "Logistic Regression", "rf": "Random Forest",
              "dt": "Decision Tree", "catboost": "CatBoost"}


def evaluate(pipeline, X_test, y_test):
    pred = pipeline.predict(X_test)
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_test, pred, average="macro", zero_division=0)
    metrics = {
        "accuracy": float(accuracy_score(y_test, pred)),
        "precision_macro": float(precision),
        "recall_macro": float(recall),
        "f1_macro": float(f1),
        "confusion_matrix": confusion_matrix(y_test, pred, labels=list(range(len(CATEGORIES)))).tolist(),
        "classes": CATEGORIES,
    }
    return metrics, pred


def train_and_evaluate(train_df, test_df, algo):
    pipeline = build_pipeline(algo)
    pipeline.fit(train_df[FEATURES], train_df[TARGET].astype(int))
    metrics, _ = evaluate(pipeline, test_df[FEATURES], test_df[TARGET].astype(int))
    metrics["algorithm"] = ALGO_NAMES[algo]
    metrics["train_rows"] = int(len(train_df))
    metrics["test_rows"] = int(len(test_df))
    return pipeline, metrics
