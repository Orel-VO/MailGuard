import argparse
import json
from pathlib import Path
from time import perf_counter

import joblib
from sklearn.frozen import FrozenEstimator
from sklearn.model_selection import FixedThresholdClassifier
from threadpoolctl import threadpool_limits

from .corpus import datasets
from .evaluate import metrics, tune
from .model import make_model


def train(cache, output):
    output.mkdir(parents=True, exist_ok=True)
    train_data, val, test = datasets(cache)
    model = make_model()
    start = perf_counter()
    model.fit(train_data.message, train_data.label)
    elapsed = perf_counter() - start
    selection = tune(model, val)
    classifier = FixedThresholdClassifier(
        FrozenEstimator(model),
        threshold=selection["threshold"],
        response_method="predict_proba",
        pos_label=1,
    )
    classifier.fit(val.message, val.label)
    path = output / "email_v3.joblib"
    joblib.dump(classifier, path, compress=3)
    saved = joblib.load(path)
    scores = saved.predict_proba(test.message)[:, 1]
    report = dict(
        train_rows=len(train_data),
        validation_rows=len(val),
        fit_seconds=elapsed,
        selection=selection,
        enron=metrics(test.label, scores, saved.threshold),
    )
    result = json.dumps(report, indent=2)
    (output / "metrics.json").write_text(result + "\n", encoding="utf8")
    print(result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cache", type=Path, default=Path.home() / ".cache" / "mailguard"
    )
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    with threadpool_limits(1):
        train(args.cache, args.output)


if __name__ == "__main__":
    main()
