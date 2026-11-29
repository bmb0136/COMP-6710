import csv
import glob
import json
import os
import pandas as pd
import sys
import zipfile
from collections.abc import Mapping
from typing import cast
from sklearn.metrics import make_scorer, precision_score, recall_score, f1_score
from sklearn.model_selection import RepeatedStratifiedKFold, cross_validate
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

# make LSP shut up about types when parsing the JSON
type JSON = Mapping[str, JSON] | list[JSON] | str | int | float | bool | None

DATASET_ZIP_PATH = 'dataset.zip'
DATASET_DIR = 'dataset'
OUTPUT_SOLIDITY = 'solidity.csv'
OUTPUT_ACCURACY = 'accuracy.txt'

def main() -> int:
    if not os.path.exists(DATASET_ZIP_PATH):
        print(f"Error: {DATASET_ZIP_PATH} does not exist.")
        return -1

    # Step 1: extract dataset
    if not os.path.exists(DATASET_DIR):
        with zipfile.ZipFile(DATASET_ZIP_PATH, 'r') as zip_ref:
            zip_ref.extractall(DATASET_DIR)

    json_files = glob.glob(os.path.join(DATASET_DIR, '**', '*.json'), recursive=True)

    data_rows: list[dict[str, int | str]] = []

    for json_file in json_files:
        filename = os.path.basename(json_file)
        try:
            with open(json_file, 'r') as f:
                content = cast(dict[str, JSON], json.load(f))
                
            findings = content.get('findings', [])
            assert isinstance(findings, list)

            for finding in findings:
                assert isinstance(finding, dict)
                f_id = finding.get('id')
                assert isinstance(f_id, int)
                
                # Step 2: CWE count and File count
                category = finding.get('category', {})
                num_cwes = 0
                if isinstance(category, dict):
                    for cwes in category.values():
                        assert isinstance(cwes, list)

                        num_cwes += len(cwes)
                files = finding.get('files', [])
                assert isinstance(files, list)
                file_count = len(files)

                # Step 3: identify severity
                severity = finding.get('severity')
                if severity is None:
                    continue
                assert isinstance(severity, str)
                severity = severity.upper()
                
                data_rows.append({
                    'ID': f_id,
                    'SEVERITY': severity.upper(),
                    'CWECOUNT': num_cwes,
                    'FILECOUNT': file_count,
                    'JSONFILENAME': filename
                })
        except Exception as e:
            print(f"Error processing {json_file}: {e}")

    # Step 4: Create CSV
    if not data_rows:
        print("No vulnerability entries found.")
        return -2

    fieldnames = ['ID', 'SEVERITY', 'CWECOUNT', 'FILECOUNT', 'JSONFILENAME']
    with open(OUTPUT_SOLIDITY, 'w', newline='') as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data_rows)

    # Step 5: decision tree and SVM
    df = pd.read_csv(OUTPUT_SOLIDITY)
    if df.empty:
        print("CSV is empty, cannot train models.")
        return -3

    # Prepare data
    X = df[['CWECOUNT', 'FILECOUNT']]
    y = df['SEVERITY']

    # Models
    cv = RepeatedStratifiedKFold(n_splits=10, n_repeats=10, random_state=42)
    models = {
        "Decision tree": DecisionTreeClassifier(random_state=42),
        "SVM": make_pipeline(StandardScaler(), SVC(kernel="rbf")),
    }

    results: list[str] = []

    for name, model in models.items():
        scores = cross_validate(
            model,
            X,
            y,
            cv=cv,
            scoring={
                "precision": make_scorer(precision_score, average="macro", zero_division=0),
                "recall": make_scorer(recall_score, average="macro", zero_division=0),
                "f1": make_scorer(f1_score, average="macro", zero_division=0),
            },
            n_jobs=-1,
        )

        results.append(f"Model: {name}")
        results.append(f"\tPrecision: {scores['test_precision'].mean():.4f}")
        results.append(f"\tRecall: {scores['test_recall'].mean():.4f}")
        results.append(f"\tF-measure: {scores['test_f1'].mean():.4f}")

    # Step 6: Report in accuracy.txt
    with open(OUTPUT_ACCURACY, 'w') as f:
        for line in results:
            _ = f.write(f"{line}\n")

    return 0

if __name__ == '__main__':
    code = main()
    if isinstance(code, int):
        sys.exit(code)
