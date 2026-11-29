from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    roc_auc_score,
)
from sklearn.model_selection import GroupShuffleSplit


FEATURES = [
    "capacity",
    "load",
    "load_ratio",
    "latency",
    "reliability",
    "degree",
    "level",
    "failed_neighbors",
    "overloaded_neighbors",
    "incident_affected",
    "incident_severity",
    "incident_duration",
]

TARGET = "label"
GROUP = "scenario_group"


def load_dataset(path: Path) -> pd.DataFrame:
    """Load and validate the training dataset."""

    df = pd.read_csv(path)

    required = FEATURES + [TARGET, GROUP]

    missing = [column for column in required if column not in df.columns]

    if missing:
        raise ValueError(
            f"Dataset is missing required columns: {missing}"
        )

    return df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train a Random Forest cascade prediction model."
    )

    parser.add_argument(
        "--dataset",
        required=True,
        help="Path to the AI training CSV.",
    )

    parser.add_argument(
        "--output",
        default="./dataset/cascade_model.joblib",
        help="Where to save the trained model.",
    )

    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    output_path = Path(args.output)

    print("Loading dataset...")
    df = load_dataset(dataset_path)

    print(f"Rows: {len(df)}")
    print(f"Scenarios: {df[GROUP].nunique()}")
    print(f"Positive labels: {df[TARGET].sum()}")
    print(f"Negative labels: {(df[TARGET] == 0).sum()}")
    print()

    X = df[FEATURES]
    y = df[TARGET]
    groups = df[GROUP]

    # Split by scenario rather than individual rows.
    splitter = GroupShuffleSplit(
        n_splits=1,
        test_size=0.20,
        random_state=42,
    )

    train_indices, test_indices = next(
        splitter.split(X, y, groups=groups)
    )

    X_train = X.iloc[train_indices]
    X_test = X.iloc[test_indices]

    y_train = y.iloc[train_indices]
    y_test = y.iloc[test_indices]

    train_groups = groups.iloc[train_indices]
    test_groups = groups.iloc[test_indices]

    print(f"Training rows: {len(X_train)}")
    print(f"Testing rows:  {len(X_test)}")
    print(f"Training scenarios: {train_groups.nunique()}")
    print(f"Testing scenarios:  {test_groups.nunique()}")
    print()

    print("Training Random Forest...")

    model = RandomForestClassifier(
        n_estimators=300,
        max_depth=None,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )

    model.fit(X_train, y_train)

    print("Training complete.")
    print()

    probabilities = model.predict_proba(X_test)[:, 1]

    predictions = (probabilities >= 0.5).astype(int)

    print("Classification report:")
    print(
        classification_report(
            y_test,
            predictions,
            target_names=["No failure", "Failure"],
            zero_division=0,
        )
    )

    print("Confusion matrix:")
    print(confusion_matrix(y_test, predictions))
    print()

    if y_test.nunique() == 2:
        auc = roc_auc_score(y_test, probabilities)
        print(f"ROC-AUC: {auc:.4f}")
    else:
        print("ROC-AUC: unavailable (test set contains one class).")

    print()
    print("Feature importance:")

    importance = sorted(
        zip(FEATURES, model.feature_importances_),
        key=lambda item: item[1],
        reverse=True,
    )

    for feature, score in importance:
        print(f"  {feature:25s} {score:.4f}")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    joblib.dump(
        {
            "model": model,
            "features": FEATURES,
        },
        output_path,
    )

    print()
    print(f"Model saved to: {output_path}")


if __name__ == "__main__":
    main()