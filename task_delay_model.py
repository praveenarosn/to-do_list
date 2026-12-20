"""Task delay analysis and prediction model.

Usage:
  python task_delay_model.py --file "To-Do List DataSet.xlsx" --sheet "Table 1"
"""
from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Analyze task delays and train prediction models.")
    p.add_argument("--file", default="To-Do List DataSet.xlsx", help="Path to the Excel/CSV dataset")
    p.add_argument("--sheet", default="Table 1", help="Sheet name (Excel only)")
    p.add_argument("--test-size", type=float, default=0.2, help="Test split fraction (time-based)")
    return p.parse_args()


def load_data(path: Path, sheet: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {path}\n"
            f"Place the dataset in the working directory or pass --file <path>."
        )
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path, sheet_name=sheet)
    raise ValueError(f"Unsupported file type '{suffix}'. Use .xlsx, .xls, or .csv.")


def load_data_from_bytes(content: bytes, filename: str, sheet: str = "Table 1") -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    bio = io.BytesIO(content)
    if suffix == ".csv":
        return pd.read_csv(bio)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(bio, sheet_name=sheet)
    raise ValueError(f"Unsupported file type '{suffix}'. Use .xlsx, .xls, or .csv.")


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    drop_cols = [
        c for c in df.columns
        if c.lower().startswith("s.no") or c.lower().startswith("unnamed") or c == ""
    ]
    return df.drop(columns=drop_cols, errors="ignore")


def find_col(df: pd.DataFrame, *patterns: str, required: bool = True, exact: bool = False) -> str | None:
    """Find a column by exact name or substring patterns."""
    for pat in patterns:
        for c in df.columns:
            if exact:
                if c == pat:
                    return c
            else:
                if pat.lower() in c.lower():
                    return c
    if required:
        raise KeyError(f"Required column not found. Tried patterns: {patterns}. Available: {list(df.columns)}")
    return None


def parse_dates(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in df.columns:
        lc = c.lower()
        if "date" in lc or c in ("Deadline", "Due Date"):
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def to_binary_series(s: pd.Series) -> pd.Series:
    """Coerce a mixed yes/no/1/0/bool column to 0/1 ints."""
    if pd.api.types.is_bool_dtype(s):
        return s.astype(int)
    if pd.api.types.is_numeric_dtype(s):
        return (pd.to_numeric(s, errors="coerce").fillna(0) > 0).astype(int)
    mapped = s.astype(str).str.strip().str.lower().map(
        {"yes": 1, "no": 0, "true": 1, "false": 0, "1": 1, "0": 0, "y": 1, "n": 0}
    )
    return mapped.fillna(0).astype(int)


def safe_daypart(series: pd.Series, attr: str) -> pd.Series:
    dt = pd.to_datetime(series, errors="coerce")
    vals = getattr(dt.dt, attr)
    return vals.astype("float64")


def build_pipeline(cat_cols: list[str], num_cols: list[str], clf) -> Pipeline:
    pre = ColumnTransformer(
        transformers=[
            ("cat", Pipeline([
                ("imputer", SimpleImputer(strategy="most_frequent")),
                ("onehot", OneHotEncoder(handle_unknown="ignore")),
            ]), cat_cols),
            ("num", Pipeline([
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
            ]), num_cols),
        ],
        remainder="drop",
    )
    return Pipeline([("pre", pre), ("clf", clf)])


def _rate_table(df: pd.DataFrame, group_col: str) -> list[dict[str, Any]]:
    if group_col not in df.columns:
        return []
    tmp = df[df["is_delayed_fixed"].notna()].copy()
    if tmp.empty:
        return []
    tmp["is_delayed_fixed"] = tmp["is_delayed_fixed"].astype(int)
    rates = tmp.groupby(group_col)["is_delayed_fixed"].mean().sort_values(ascending=False)
    counts = tmp.groupby(group_col)["is_delayed_fixed"].size()
    return [
        {"name": str(k), "delay_rate": round(float(v), 4), "count": int(counts[k])}
        for k, v in rates.items()
    ]


def _evaluate_model(name: str, model: Pipeline, X_train, y_train, X_test, y_test) -> dict[str, Any]:
    model.fit(X_train, y_train)
    if hasattr(model, "predict_proba"):
        p = model.predict_proba(X_test)[:, 1]
    else:
        scores = model.decision_function(X_test)
        p = (scores - scores.min()) / (scores.max() - scores.min() + 1e-9)
    pred = (p >= 0.5).astype(int)

    result: dict[str, Any] = {"name": name, "model": model, "proba": p, "pred": pred}
    if len(np.unique(y_test)) > 1:
        result["auc"] = float(roc_auc_score(y_test, p))
    else:
        result["auc"] = None
    report = classification_report(y_test, pred, digits=3, zero_division=0, output_dict=True)
    # normalize keys for JSON
    clean_report: dict[str, Any] = {}
    for k, v in report.items():
        if isinstance(v, dict):
            clean_report[str(k)] = {kk: (round(float(vv), 4) if isinstance(vv, (int, float, np.floating)) else vv) for kk, vv in v.items()}
        else:
            clean_report[str(k)] = round(float(v), 4) if isinstance(v, (int, float, np.floating)) else v
    result["report"] = clean_report
    return result
def analyze_dataset(df_raw: pd.DataFrame, test_size: float = 0.2) -> dict[str, Any]:
    """Run the full analysis pipeline and return a JSON-serializable result dict."""
    df = normalize_columns(df_raw)
    df = parse_dates(df)

    creation = find_col(df, "Task Creation")
    due = find_col(df, "Due Date", exact=True)
    completed = find_col(df, "Date Completed", "Date Complete")
    deadline = find_col(df, "Deadline", exact=True)
    actual_c = find_col(df, "Actual Complete", required=False) or completed
    priority = find_col(df, "Priority")
    category = find_col(df, "Category")
    is_rep = find_col(df, "is_repeated")
    lead = find_col(df, "allocated_lead")
    is_del = find_col(df, "is_delayed")
    reptask = find_col(df, "Repeated Task", required=False)
    shift_reason = find_col(df, "Shift Reason", required=False)
    is_shifted = find_col(df, "is_shifted", required=False, exact=True)
    shift_count = find_col(df, "shift_count", required=False, exact=True)
    shift_days = find_col(df, "shift_days", required=False, exact=True)
    dur_col = find_col(df, "actual_duration", "actual_duratio", required=False)

    # Recompute target (fixes shift/label bugs)
    actual_dt = pd.to_datetime(df[actual_c], errors="coerce")
    deadline_dt = pd.to_datetime(df[deadline], errors="coerce")
    df["completion_difference_days"] = (actual_dt - deadline_dt).dt.days
    for c in list(df.columns):
        if c != "completion_difference_days" and "completion_dif" in c.lower():
            df = df.drop(columns=[c])

    df["is_delayed_fixed"] = (df["completion_difference_days"] > 0).astype("Int64")
    missing_dates = actual_dt.isna() | deadline_dt.isna()
    df.loc[missing_dates, "is_delayed_fixed"] = pd.NA
    df["delay_status_fixed"] = np.select(
        [df["completion_difference_days"] > 0, df["completion_difference_days"] < 0],
        ["Delayed", "Early"],
        default="On Time",
    )
    df.loc[missing_dates, "delay_status_fixed"] = "Unknown"

    # Rule check
    rule_match = None
    comparable_rows = 0
    if is_del in df.columns:
        original = to_binary_series(df[is_del])
        fixed = df["is_delayed_fixed"]
        comparable = fixed.notna()
        comparable_rows = int(comparable.sum())
        if comparable_rows > 0:
            rule_match = float((original[comparable] == fixed[comparable].astype(int)).mean())

    # Cleaning / feature engineering
    df["is_repeated_bin"] = to_binary_series(df[is_rep])
    df["repeated_freq"] = df[reptask].fillna("None").astype(str).str.strip() if (reptask and reptask in df.columns) else "None"
    df["shift_reason_clean"] = df[shift_reason].fillna("None").astype(str).str.strip() if (shift_reason and shift_reason in df.columns) else "None"

    creation_dt = pd.to_datetime(df[creation], errors="coerce")
    df["creation_dow"] = safe_daypart(creation_dt, "dayofweek")
    df["creation_dom"] = safe_daypart(creation_dt, "day")
    df["creation_month"] = safe_daypart(creation_dt, "month")

    for c in [lead, shift_count, shift_days]:
        if c and c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if is_shifted and is_shifted in df.columns:
        df[is_shifted] = to_binary_series(df[is_shifted])

    # EDA
    status_counts = df["delay_status_fixed"].value_counts(dropna=False)
    status_dist = [
        {"status": str(k), "count": int(v), "pct": round(float(v) / max(len(df), 1), 4)}
        for k, v in status_counts.items()
    ]

    eda = {
        "delay_status_distribution": status_dist,
        "delay_rate_by_priority": _rate_table(df, priority),
        "delay_rate_by_category": _rate_table(df, category),
        "delay_rate_by_is_repeated": _rate_table(df, "is_repeated_bin"),
        "delay_rate_by_is_shifted": _rate_table(df, is_shifted) if is_shifted else [],
    }

    # Features (Scenario A = planning-time only)
    cat_a = [priority, category, "repeated_freq"]
    num_a = [lead, "is_repeated_bin", "creation_dow", "creation_dom", "creation_month"]
    missing_a = [c for c in cat_a + num_a if c not in df.columns]
    if missing_a:
        raise KeyError(f"Missing feature columns for Scenario A: {missing_a}")

    df_model = df[df["is_delayed_fixed"].notna()].copy()
    df_model["is_delayed_fixed"] = df_model["is_delayed_fixed"].astype(int)
    df_model = df_model.sort_values(creation).reset_index(drop=True)
    if len(df_model) < 10:
        raise ValueError(f"Not enough labeled rows to train (got {len(df_model)}).")

    split_idx = int(len(df_model) * (1 - test_size))
    split_idx = max(1, min(split_idx, len(df_model) - 1))
    train_df, test_df = df_model.iloc[:split_idx].copy(), df_model.iloc[split_idx:].copy()

    X_train_a = train_df[cat_a + num_a]
    y_train = train_df["is_delayed_fixed"]
    X_test_a = test_df[cat_a + num_a]
    y_test = test_df["is_delayed_fixed"]

    model_defs = {
        "LogReg_A": build_pipeline(cat_a, num_a, LogisticRegression(max_iter=2000)),
        "RF_A": build_pipeline(cat_a, num_a, RandomForestClassifier(n_estimators=300, random_state=42, n_jobs=-1)),
        "HGB_A": build_pipeline(cat_a, num_a, HistGradientBoostingClassifier(random_state=42)),
    }
    results: dict[str, Any] = {}
    for name, model in model_defs.items():
        results[name] = _evaluate_model(name, model, X_train_a, y_train, X_test_a, y_test)

    # Scenario B (leaky, post-shift)
    scenario_b = None
    shift_feats_available = all(c is not None and c in df_model.columns for c in [is_shifted, shift_count, shift_days])
    if shift_feats_available:
        cat_b = [priority, category, "repeated_freq", "shift_reason_clean"]
        num_b = [lead, "is_repeated_bin", "creation_dow", "creation_dom", "creation_month", is_shifted, shift_count, shift_days]
        missing_b = [c for c in cat_b + num_b if c not in df_model.columns]
        if not missing_b:
            m_b = build_pipeline(cat_b, num_b, HistGradientBoostingClassifier(random_state=42))
            scenario_b = _evaluate_model("HGB_B_leaky", m_b, train_df[cat_b + num_b], y_train, test_df[cat_b + num_b], y_test)

    # Error analysis (best = HGB_A)
    best_name = "HGB_A"
    best_res = results[best_name]
    pred = best_res["pred"]
    cm = confusion_matrix(y_test, pred).tolist()
    error_analysis = {
        "best_model": best_name,
        "confusion_matrix": {"labels": [0, 1], "matrix": cm},  # rows=true [0,1], cols=pred [0,1]
        "false_negatives": int(((y_test == 1) & (pred == 0)).sum()),
        "false_positives": int(((y_test == 0) & (pred == 1)).sum()),
    }

    # Deadline suggestion
    stats = None
    dur_source = None
    if dur_col and dur_col in df.columns:
        df[dur_col] = pd.to_numeric(df[dur_col], errors="coerce")
        dur_source = df[df[dur_col].notna()].copy()
        if not dur_source.empty:
            stats = (
                dur_source.groupby([category, priority, "is_repeated_bin"])[dur_col]
                .agg(p50="median", p75=lambda s: s.quantile(0.75), p90=lambda s: s.quantile(0.90))
                .reset_index()
            )

    def suggest_deadline(task_creation, due_date, priority_val, category_val, is_repeated_val, model=best_res["model"]) -> dict[str, Any]:
        task_creation_dt = pd.to_datetime(task_creation)
        due_date_dt = pd.to_datetime(due_date)
        if pd.isna(task_creation_dt) or pd.isna(due_date_dt):
            raise ValueError("task_creation and due_date must be valid dates")
        lead_days = (due_date_dt - task_creation_dt).days
        row = pd.DataFrame([{
            lead: lead_days,
            priority: priority_val,
            category: category_val,
            "is_repeated_bin": int(is_repeated_val),
            "repeated_freq": "None",
            "creation_dow": float(task_creation_dt.dayofweek),
            "creation_dom": float(task_creation_dt.day),
            "creation_month": float(task_creation_dt.month),
        }])
        prob = float(model.predict_proba(row[cat_a + num_a])[0, 1])
        base = task_creation_dt + pd.Timedelta(days=lead_days)
        buffer = 0
        if stats is not None and dur_source is not None:
            s = stats[(stats[category] == category_val) & (stats[priority] == priority_val) & (stats["is_repeated_bin"] == int(is_repeated_val))]
            if s.empty:
                s = stats[(stats[category] == category_val) & (stats[priority] == priority_val)]
            if s.empty:
                global_target = float(dur_source[dur_col].quantile(0.75) if prob > 0.5 else dur_source[dur_col].median())
                buffer = max(0, int(round(global_target - lead_days)))
            else:
                target_days = float(s["p75"].iloc[0] if prob > 0.5 else s["p50"].iloc[0])
                buffer = max(0, int(round(target_days - lead_days)))
        suggested = base + pd.Timedelta(days=buffer)
        return {
            "delay_probability": round(prob, 3),
            "base_deadline": base.date().isoformat(),
            "recommended_buffer_days": buffer,
            "suggested_deadline": suggested.date().isoformat(),
        }

    sample_suggestion = None
    try:
        sample = df_model.iloc[0]
        sample_suggestion = suggest_deadline(sample[creation], sample[due], sample[priority], sample[category], int(sample["is_repeated_bin"]))
        sample_suggestion["example"] = {
            "task_creation": str(pd.to_datetime(sample[creation]).date()),
            "due_date": str(pd.to_datetime(sample[due]).date()),
            "priority": str(sample[priority]),
            "category": str(sample[category]),
            "is_repeated": int(sample["is_repeated_bin"]),
        }
    except Exception:
        sample_suggestion = None

    # Serialize model results (drop non-JSON objects)
    def pack_model(r: dict[str, Any]) -> dict[str, Any]:
        return {"name": r["name"], "auc": round(r["auc"], 4) if r.get("auc") is not None else None, "report": r["report"]}

    return {
        "overview": {
            "raw_rows": int(len(df_raw)),
            "rows_after_cleaning": int(len(df)),
            "comparable_label_rows": comparable_rows,
            "label_match_rate": round(rule_match, 4) if rule_match is not None else None,
            "train_size": int(len(train_df)),
            "test_size": int(len(test_df)),
            "train_delay_rate": round(float(y_train.mean()), 4),
            "test_delay_rate": round(float(y_test.mean()), 4),
        },
        "eda": eda,
        "models": {
            "scenario_a": [pack_model(results["LogReg_A"]), pack_model(results["RF_A"]), pack_model(results["HGB_A"])],
            "scenario_b_leaky": pack_model(scenario_b) if scenario_b else None,
            "scenario_b_note": "Scenario B uses post-shift info and is NOT valid for pre-deadline prediction." if scenario_b else "Scenario B skipped (shift features not available).",
        },
        "error_analysis": error_analysis,
        "sample_deadline_suggestion": sample_suggestion,
        "meta": {
            "detected_columns": {
                "creation": creation, "due": due, "deadline": deadline, "actual_complete": actual_c,
                "priority": priority, "category": category, "is_repeated": is_rep, "lead_days": lead,
            },
            "features_used_a": {"categorical": cat_a, "numeric": num_a},
        },
    }

def main() -> int:
    args = parse_args()
    path = Path(args.file)
    df = load_data(path, args.sheet)
    print("Raw shape:", df.shape)
    print("Columns:", list(df.columns))

    result = analyze_dataset(df, test_size=args.test_size)
    ov = result["overview"]
    print("After cleaning rows:", ov["rows_after_cleaning"])
    if ov["label_match_rate"] is not None:
        print(f"Rule check is_delayed match (on comparable rows): {ov['label_match_rate']:.3f}")
        print(f"Comparable rows: {ov['comparable_label_rows']} / {ov['raw_rows']}")

    print("\nDelay status distribution:")
    for r in result["eda"]["delay_status_distribution"]:
        print(f"  {r['status']}: count={r['count']} pct={r['pct']:.4f}")

    def print_rates(title: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        print(f"\n{title}:")
        for r in rows:
            print(f"  {r['name']}: delay_rate={r['delay_rate']:.4f} (n={r['count']})")

    print_rates("Delay rate by priority", result["eda"]["delay_rate_by_priority"])
    print_rates("Delay rate by is_repeated", result["eda"]["delay_rate_by_is_repeated"])
    print_rates("Delay rate by is_shifted", result["eda"]["delay_rate_by_is_shifted"])
    print_rates("Delay rate by category", result["eda"]["delay_rate_by_category"])

    print(f"\nTrain size: {ov['train_size']}, Test size: {ov['test_size']}")
    print(f"Train delay rate: {ov['train_delay_rate']:.3f}, Test delay rate: {ov['test_delay_rate']:.3f}")

    for m in result["models"]["scenario_a"]:
        auc = m["auc"]
        print(f"\n{m['name']} AUC: {auc:.3f}" if auc is not None else f"\n{m['name']} AUC: n/a")
        rep = m["report"]
        # pretty print key lines
        for label in ["0", "1"]:
            if label in rep:
                r = rep[label]
                print(f"  class {label}: precision={r['precision']:.3f} recall={r['recall']:.3f} f1={r['f1-score']:.3f} support={r['support']}")
        if "accuracy" in rep:
            print(f"  accuracy: {rep['accuracy']:.3f}")

    sb = result["models"]["scenario_b_leaky"]
    if sb:
        auc = sb["auc"]
        print(f"\nScenario B (post-shift, LEAKY) {sb['name']} AUC: {auc:.3f}" if auc is not None else f"\nScenario B AUC: n/a")
        rep = sb["report"]
        for label in ["0", "1"]:
            if label in rep:
                r = rep[label]
                print(f"  class {label}: precision={r['precision']:.3f} recall={r['recall']:.3f} f1={r['f1-score']:.3f} support={r['support']}")
        if "accuracy" in rep:
            print(f"  accuracy: {rep['accuracy']:.3f}")
    print(result["models"]["scenario_b_note"])

    ea = result["error_analysis"]
    print(f"\nConfusion matrix ({ea['best_model']}, Scenario A):")
    print(np.array(ea["confusion_matrix"]["matrix"]))
    print("False negatives (delayed but predicted 0):", ea["false_negatives"])
    print("False positives (on-time but predicted 1):", ea["false_positives"])

    if result["sample_deadline_suggestion"]:
        print("\nSample deadline suggestion (based on first training row):")
        print(result["sample_deadline_suggestion"])

    print("\nDone.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1)
