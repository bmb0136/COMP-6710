import csv
import glob
import json
import os
import pandas as pd
import sys
import zipfile
from collections.abc import Mapping
from typing import cast
from sklearn.metrics import make_scorer, precision_score, recall_score, f1_score  # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate       # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from sklearn.pipeline import make_pipeline                                        # pyright: ignore[reportMissingTypeStubs, reportUnknownVariableType]
from sklearn.preprocessing import StandardScaler                                  # pyright: ignore[reportMissingTypeStubs]
from sklearn.svm import SVC                                                       # pyright: ignore[reportMissingTypeStubs]
from sklearn.tree import DecisionTreeClassifier                                   # pyright: ignore[reportMissingTypeStubs]

# make LSP shut up about types when parsing the JSON
type JSON = Mapping[str, JSON] | list[JSON] | str | int | float | bool | None

DATASET_ZIP_PATH = "dataset.zip"
DATASET_DIR = "dataset"
OUTPUT_SOLIDITY = "solidity.csv"
OUTPUT_ACCURACY = "accuracy.txt"

def main() -> int:
    if not os.path.exists(DATASET_ZIP_PATH):
        print(f"Error: {DATASET_ZIP_PATH} does not exist.")
        return -1

    # Step 1: Extract dataset
    if not os.path.exists(DATASET_DIR):
        with zipfile.ZipFile(DATASET_ZIP_PATH, "r") as zip_ref:
            zip_ref.extractall(DATASET_DIR)

    json_files = glob.glob(os.path.join(DATASET_DIR, "**", "*.json"), recursive=True)

    data: list[dict[str, int | str]] = []

    for json_file in json_files:
        filename = os.path.basename(json_file)
        try:
            with open(json_file, "r") as f:
                content = cast(dict[str, JSON], json.load(f))
                
            findings = content.get("findings", [])
            assert isinstance(findings, list)

            for finding in findings:
                assert isinstance(finding, dict)

                # Step 1: Extract id 
                f_id = finding.get("id")
                assert isinstance(f_id, int)
                
                # Step 2: CWE count and File count
                category = finding.get("category", {})
                num_cwes = 0
                if isinstance(category, dict):
                    for cwes in category.values():
                        assert isinstance(cwes, list)

                        num_cwes += len(cwes)
                files = finding.get("files", [])
                assert isinstance(files, list)
                file_count = len(files)

                # Step 3: Get severity
                severity = finding.get("severity")
                if severity is None:
                    continue
                assert isinstance(severity, str)
                severity = severity.upper()
                
                data.append({
                    "ID": f_id,
                    "SEVERITY": severity.upper(),
                    "CWECOUNT": num_cwes,
                    "FILECOUNT": file_count,
                    "JSONFILENAME": filename
                })
        except Exception as e:
            print(f"Error processing {json_file}: {e}")

    # Step 4: Create CSV
    if not data:
        print("No vulnerability entries found.")
        return -2

    fieldnames = ["ID", "SEVERITY", "CWECOUNT", "FILECOUNT", "JSONFILENAME"]
    with open(OUTPUT_SOLIDITY, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)

    # Step 5: Decision Tree and SVM
    df: pd.DataFrame = pd.read_csv(OUTPUT_SOLIDITY)
    if df.empty:
        print("CSV is empty, cannot train models.")
        return -3

    X = df[["CWECOUNT", "FILECOUNT"]]
    Y = df["SEVERITY"]

    # Models
    models = {
        "Decision Tree": DecisionTreeClassifier(random_state=67),
        "SVM": make_pipeline(StandardScaler(), SVC(random_state=42069)),
    }
    cv_10x10 = RepeatedStratifiedKFold(n_splits=10, n_repeats=10, random_state=1337)

    results: list[str] = []
    for name, model in models.items():
        scores = cross_validate(  # pyright: ignore[reportUnknownVariableType]
            model,
            X,
            Y,
            cv=cv_10x10,
            scoring={
                "precision": make_scorer(precision_score, average="macro", zero_division=0),
                "recall": make_scorer(recall_score, average="macro", zero_division=0),
                "f1": make_scorer(f1_score, average="macro", zero_division=0),
            }
        )

        results.append(f"Model: {name}")
        results.append(f"\tPrecision: {cast(float, scores["test_precision"].mean()):.4f}") # pyright: ignore[reportUnknownMemberType]
        results.append(f"\tRecall: {cast(float, scores["test_recall"].mean()):.4f}")       # pyright: ignore[reportUnknownMemberType]
        results.append(f"\tF-measure: {cast(float, scores["test_f1"].mean()):.4f}")        # pyright: ignore[reportUnknownMemberType]

    # Step 6: Create accuracy.txt
    with open(OUTPUT_ACCURACY, "w") as f:
        for line in results:
            _ = f.write(f"{line}\n")

    return 0

if __name__ == "__main__":
    sys.exit(main())
