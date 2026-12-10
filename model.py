from collections.abc import Sequence
from pathlib import Path

import joblib
from contracts import Prediction


class SpamDetector:
    def __init__(self):
        self.model = joblib.load(Path(__file__).with_name("email_v3.joblib"))
        if (
            list(self.model.classes_) != [0, 1]
            or self.model.pos_label != 1
            or self.model.response_method != "predict_proba"
        ):
            raise ValueError("Expected a binary classifier with SPAM as class 1")
        self.threshold = float(self.model.threshold)
        if not 0 <= self.threshold <= 1:
            raise ValueError("Invalid model threshold")

    def predict(self, messages: Sequence[str]) -> list[Prediction]:
        return [
            Prediction(
                label="SPAM" if score >= self.threshold else "HAM",
                spam_probability=float(score),
                threshold=self.threshold,
            )
            for score in self.model.predict_proba(messages)[:, 1]
        ]
