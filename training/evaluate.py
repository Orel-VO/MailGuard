import numpy as np
from sklearn.metrics import confusion_matrix


def metrics(labels, scores, threshold):
    tn, fp, fn, tp = map(
        int, confusion_matrix(labels, scores >= threshold, labels=[0, 1]).ravel()
    )
    return dict(
        caught=tp,
        missed=fn,
        false_alarms=fp,
        correct_ham=tn,
        precision=tp / max(tp + fp, 1),
        recall=tp / max(tp + fn, 1),
        f2=5 * tp / max(5 * tp + 4 * fn + fp, 1),
    )


def tune(model, val):
    scores = model.predict_proba(val.message)[:, 1]
    masks = [val.lang.eq("ru"), val.lang.eq("en")]

    def objective(t):
        values = [metrics(val.label[mask], scores[mask], t) for mask in masks]
        return (
            np.mean([m["f2"] for m in values]),
            np.mean([m["recall"] for m in values]),
            t,
        )

    f2, recall, threshold = max(objective(i / 100) for i in range(1, 91))
    return dict(threshold=threshold, macro_f2=f2, macro_recall=recall)
