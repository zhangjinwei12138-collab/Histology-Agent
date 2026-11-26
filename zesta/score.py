"""Metrics: Pearson correlation per gene for expression, accuracy / macro-F1 / Cohen's kappa for region labels."""
import numpy as np
import pandas as pd


def pearson_per_gene(pred, truth):
    """Pearson correlation of each column of `pred` with the same column of `truth`, across rows (spots).

    Spots with a missing value are left out for that gene. A gene whose prediction or truth is constant scores 0."""
    out = []
    for j in range(truth.shape[1]):
        p, y = pred[:, j], truth[:, j]
        ok = ~(np.isnan(p) | np.isnan(y))
        if ok.sum() > 2 and p[ok].std() > 0 and y[ok].std() > 0:
            out.append(np.corrcoef(p[ok], y[ok])[0, 1])
        else:
            out.append(0.0)
    return np.nan_to_num(np.array(out))


def label_metrics(truth, pred, classes=None):
    """Accuracy, macro-F1 (over `classes`, default: the classes present in `truth`) and Cohen's kappa."""
    from sklearn.metrics import accuracy_score, cohen_kappa_score, f1_score
    truth, pred = np.asarray(truth), np.asarray(pred)
    classes = sorted(set(truth)) if classes is None else list(classes)
    return dict(n=len(truth), accuracy=accuracy_score(truth, pred),
                macro_F1=f1_score(truth, pred, labels=classes, average='macro', zero_division=0),
                kappa=cohen_kappa_score(truth, pred))


def per_class_f1(truth, pred, classes):
    from sklearn.metrics import f1_score
    return pd.Series(f1_score(np.asarray(truth), np.asarray(pred), labels=list(classes), average=None, zero_division=0), index=list(classes), name='F1')


def accuracy_by_confidence(truth, pred, confidence):
    """Share of correct labels at each level of the confidence stated by the agent."""
    hit = pd.Series(np.asarray(truth) == np.asarray(pred))
    return hit.groupby(np.asarray(confidence)).agg(n='size', accuracy='mean')
