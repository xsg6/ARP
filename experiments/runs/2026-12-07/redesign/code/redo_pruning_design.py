"""Select each pruning policy at the same development retention target.

All calibration and threshold decisions use grouped development folds. The
held-out projects are scored once by the resulting fold ensemble. The default
linear backend uses fixed pooling of frozen features for a fast diagnostic;
the paper backend uses the existing learned attention and ranking loss.
Costs and correctness are conditional on the adjudicated candidate manifest.
"""

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate import load


FIXED_K = (1, 3, 5, 10, 20)
METHODS = ("fusion", "last", "small", "generation")


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def grouped_folds(rows, ids, count, seed):
    ys = rows.correct.to_numpy()[ids]
    groups = rows.group.to_numpy()[ids]
    for label in (0, 1):
        available = len(set(groups[ys == label]))
        if available < count:
            raise ValueError(f"Label {label} only appears in {available} defect groups; need {count} grouped folds.")
    for offset in range(32):
        splitter = StratifiedGroupKFold(n_splits=count, shuffle=True, random_state=seed + offset)
        parts = [ids[part] for _, part in splitter.split(ids, ys, groups)]
        if all(np.unique(rows.correct.to_numpy()[part]).size == 2 for part in parts):
            return sorted(parts, key=len, reverse=True)
    raise ValueError("No group-disjoint folds with both labels were found in development data.")


def design(rows, dev, count, seed, needs_early_stop):
    result = []
    for number, out_of_fold in enumerate(grouped_folds(rows, dev, count, seed), 1):
        remaining = np.setdiff1d(dev, out_of_fold)
        inner = grouped_folds(rows, remaining, 3, seed + number * 101)
        calibration = inner[-1]
        stop = inner[-2] if needs_early_stop else np.array([], dtype=int)
        train = np.setdiff1d(remaining, np.r_[calibration, stop])
        pieces = dict(train=train, early_stop=stop, calibration=calibration, out_of_fold=out_of_fold)
        group_parts = [set(rows.group.iloc[values]) for values in pieces.values()]
        if len(set.union(*group_parts)) != sum(map(len, group_parts)):
            raise RuntimeError("The development split leaked defects across roles.")
        result.append(pieces)
    return result


def fit_calibrator(raw, labels):
    center = raw.mean()
    width = max(raw.std(), 1e-6)
    normalized = (raw - center) / width
    matrix = np.column_stack((normalized, np.ones(len(raw))))

    def objective(theta):
        logits = matrix @ theta
        loss = np.mean(np.logaddexp(0, logits) - labels * logits) + .5e-3 * theta[0] ** 2
        gradient = matrix.T @ (expit(logits) - labels) / len(labels)
        gradient[0] += 1e-3 * theta[0]
        return loss, gradient

    fit = minimize(objective, [1., 0.], jac=True, method="L-BFGS-B", bounds=[(0., None), (None, None)])
    if not fit.success:
        raise RuntimeError(f"Development-only Platt fit failed: {fit.message}")
    return dict(center=float(center), scale=float(width), slope=float(fit.x[0]), intercept=float(fit.x[1]))


def calibrated(raw, parameters):
    return expit((raw - parameters["center"]) / parameters["scale"] * parameters["slope"] + parameters["intercept"])


def features_for(method, diff, prefix, widths):
    if method == "small":
        return prefix[:, :, :widths[0]].mean(1)
    pooled = prefix[:, -1] if method == "last" else prefix.mean(1)
    return np.concatenate((diff, pooled), axis=1)


def raw_scores(method, rows, diff, prefix, widths, pieces, args, linear_features):
    if method == "generation":
        return rows.gen_score.to_numpy(float)
    if args.backend == "linear":
        train = pieces["train"]
        model = make_pipeline(StandardScaler(), LogisticRegression(C=.1, class_weight="balanced", solver="liblinear",
                                                                    max_iter=300, random_state=args.seed))
        model.fit(linear_features[train], rows.correct.iloc[train])
        return model.decision_function(linear_features)
    from scorer import train_head

    options = SimpleNamespace(device=args.device, attention_width=64, hidden_width=512, dropout=.2,
                              learning_rate=1e-3, weight_decay=1e-4, batch_size=64, epochs=args.epochs,
                              patience=args.patience, rank_weight=.5, rank_margin=.2)
    train, stop = (np.isin(np.arange(len(rows)), pieces[role]) for role in ("train", "early_stop"))
    return np.mean([train_head(method, seed, rows, diff, prefix, train, stop, widths, options)
                    for seed in args.head_seeds], axis=0)


def predict(method, rows, diff, prefix, widths, folds, test, args):
    linear = features_for(method, diff, prefix, widths) if args.backend == "linear" and method != "generation" else None
    oof = np.full(len(rows), np.nan)
    raw_order = np.full(len(rows), np.nan)
    test_scores, raw_test, raw_logits, priors, parameters = [], [], [], [], []
    for number, pieces in enumerate(folds, 1):
        raw = raw_scores(method, rows, diff, prefix, widths, pieces, args, linear)
        cal = pieces["calibration"]
        params = fit_calibrator(raw[cal], rows.correct.iloc[cal].to_numpy())
        fold_ids = pieces["out_of_fold"]
        oof[fold_ids] = calibrated(raw[fold_ids], params)
        raw_order[fold_ids] = raw[fold_ids]
        test_scores.append(calibrated(raw[test], params))
        raw_test.append(expit(raw[test]))
        raw_logits.append(raw[test])
        priors.append(float(rows.correct.iloc[pieces["train"]].mean()))
        parameters.append(dict(fold=number, **params))
        print(f"{method} dev fold {number}/{len(folds)} scored.", flush=True)
    oof[test] = np.mean(test_scores, axis=0)
    raw_order[test] = np.mean(raw_logits, axis=0)
    return oof, raw_order, np.mean(raw_test, axis=0), float(np.mean(priors)), parameters


def ranked_groups(rows, ids, scores, raw_order):
    durations = rows.seconds.to_numpy(float)
    labels = rows.correct.to_numpy(int)
    for bug, entries in rows.loc[ids].groupby("group", sort=False):
        indexes = entries.index.to_numpy()
        order = indexes[np.lexsort((indexes, -raw_order[indexes], -scores[indexes]))]
        hit = np.flatnonzero(labels[order])
        yield bug, order, np.r_[0., durations[order].cumsum()], int(hit[0] + 1) if len(hit) else None


def choose_policy(groups, scores, target):
    thresholds = np.unique(np.r_[0., np.concatenate([scores[order] for _, order, _, _ in groups])])
    ks = np.arange(1, max(len(order) for _, order, _, _ in groups) + 1)
    cost = np.zeros((len(ks), len(thresholds)))
    retained = np.zeros(cost.shape, dtype=int)
    repairable = 0
    for _, order, seconds, hit in groups:
        before_threshold = np.searchsorted(-scores[order], -thresholds, side="right")
        count = np.minimum(ks[:, None], before_threshold[None, :])
        cost += seconds[count]
        if hit is not None:
            repairable += 1
            retained += count >= hit
    if repairable == 0:
        raise ValueError("The development pool contains no known repairable defects.")
    eligible = retained / repairable >= target
    if not eligible.any():
        raise ValueError("The development retention target is infeasible.")
    row, col = np.unravel_index(np.where(eligible, cost, np.inf).argmin(), cost.shape)
    return dict(k=int(ks[row]), threshold=float(thresholds[col]), dev_retained=int(retained[row, col]),
                dev_repairable=repairable, dev_retention=float(retained[row, col] / repairable),
                dev_validation_seconds=float(cost[row, col]))


def per_bug(groups, scores, feature_seconds, roster, method, policy, k, threshold):
    by_bug = {bug: (order, seconds, hit) for bug, order, seconds, hit in groups}
    for row in roster.itertuples():
        order, seconds, hit = by_bug.get(row.group, (np.array([], int), np.array([0.]), None))
        n = min(k, int(np.count_nonzero(scores[order] >= threshold)))
        yield dict(method=method, policy=policy, project=row.project, bug=row.bug, group=row.group,
                   scored_candidates=len(order), validated=n, retained=int(hit is not None and hit <= n),
                   repairable=int(hit is not None), correct_rank=hit, mrr=1 / hit if hit else 0.,
                   validation_seconds=float(seconds[n]), feature_seconds=float(feature_seconds[order].sum()))


def calibration_rows(rows, test, method, scores, raw, prior):
    labels = rows.correct.iloc[test].to_numpy()
    passed = rows.passed.iloc[test].to_numpy(bool)
    for cohort, mask in (("adjudicated", np.ones(len(test), bool)), ("plausible", passed)):
        target = labels[mask]
        if not len(target):
            continue
        variants = [("grouped_platt", scores[test]), ("constant_train_prior", np.full(len(test), prior)),
                    ("constant_half", np.full(len(test), .5))]
        if method != "generation":
            variants.append(("raw_sigmoid", raw))
        for variant, values in variants:
            p = values[mask]
            yield dict(method=method, cohort=cohort, variant=variant, count=len(target), correct=int(target.sum()),
                       roc_auc=float(roc_auc_score(target, p)) if np.unique(target).size == 2 else None,
                       brier=float(np.mean((p - target) ** 2)))


def paired(table, seed):
    main = table.loc[table.policy == "equal_dev_retention"].copy()
    main["total_seconds"] = main.validation_seconds + main.feature_seconds
    rng = np.random.default_rng(seed + 7)
    for metric in ("retained", "total_seconds"):
        covered = main.loc[main.repairable == 1] if metric == "retained" else main
        values = covered.pivot(index="group", columns="method", values=metric)
        if "fusion" not in values or values.empty:
            continue
        for other in values.columns.drop("fusion"):
            differences = (values.fusion - values[other]).to_numpy(float)
            samples = differences[rng.integers(len(differences), size=(2000, len(differences)))].mean(axis=1)
            yield dict(metric=metric, reference="fusion", comparison=other, defects=len(differences),
                       difference=float(differences.mean()), lo=float(np.quantile(samples, .025)),
                       hi=float(np.quantile(samples, .975)))


def run(args):
    rows, diff, prefix, archived_times = load(args.manifest, args.features)
    with np.load(args.features, allow_pickle=False) as cache:
        widths = list(cache["widths"].astype(int))
        if len(widths) < 2 or sum(widths) != prefix.shape[2]:
            raise ValueError("Cache decoder widths do not match the frozen prefix feature dimensions.")
        if "edit_seconds" not in cache or "decoder_seconds" not in cache:
            raise ValueError("Per-component feature timing is required for a fair wall-time comparison.")
        edit = cache["edit_seconds"]
        decoder = cache["decoder_seconds"]
    if edit.shape != (len(rows),) or decoder.shape[0] < 2 or decoder.shape[1:] != edit.shape:
        raise ValueError("Cache timing arrays do not align with the manifest.")
    if (not np.isfinite(edit).all() or not np.isfinite(decoder).all() or
            min(edit.min(), decoder.min()) < 0 or not np.allclose(edit + decoder[:2].sum(0), archived_times)):
        raise ValueError("Invalid or inconsistent component timings in the frozen cache.")
    times = dict(fusion=archived_times, last=archived_times, small=decoder[0], generation=np.zeros(len(rows)))
    dev = np.flatnonzero(rows.split.ne("test"))
    test = np.flatnonzero(rows.split.eq("test"))
    folds = design(rows, dev, args.folds, args.seed, args.backend == "paper")
    roster = pd.read_json(args.roster, lines=True, dtype={"project": str, "bug": str})
    roster = roster.loc[roster.split == "test", ["project", "bug"]].copy()
    roster["group"] = [json.dumps(g) for g in zip(roster.project, roster.bug, strict=True)]
    if roster.group.duplicated().any() or not set(rows.group.iloc[test]).issubset(roster.group):
        raise ValueError("Test roster is missing defects from the manifest or contains duplicates.")

    args.output.mkdir(parents=True, exist_ok=False)
    cv_roles = []
    for number, pieces in enumerate(folds, 1):
        for role, ids in pieces.items():
            cv_roles.extend(dict(fold=number, role=role, group=bug) for bug in sorted(set(rows.group.iloc[ids])))
    pd.DataFrame(cv_roles).to_csv(args.output / "development_folds.csv", index=False)
    decisions, policies, calibration, predictions = [], [], [], []
    calibrators = {}
    for method in args.methods:
        scores, raw_order, raw, prior, parameters = predict(method, rows, diff, prefix, widths, folds, test, args)
        calibrators[method] = parameters
        if not np.isfinite(scores).all() or not np.isfinite(raw_order).all():
            raise ValueError(f"Missing out-of-fold or held-out score for {method}.")
        dev_groups = list(ranked_groups(rows, dev, scores, raw_order))
        cal_policy = choose_policy(dev_groups, scores, args.retention_target)
        policies.append(dict(method=method, **cal_policy, dev_total_seconds=cal_policy["dev_validation_seconds"] +
                             float(times[method][dev].sum())))
        test_groups = list(ranked_groups(rows, test, scores, raw_order))
        variants = [("equal_dev_retention", cal_policy["k"], cal_policy["threshold"])]
        variants.extend((f"fixed_k_{k}", k, 0.) for k in FIXED_K)
        for policy, k, threshold in variants:
            decisions.extend(per_bug(test_groups, scores, times[method], roster, method, policy, k, threshold))
        calibration.extend(calibration_rows(rows, test, method, scores, raw, prior))
        predictions.append(rows[["id", "project", "bug", "split", "passed", "correct"]].assign(
            method=method, p=scores, tie_break_score=raw_order))
    control = np.zeros(len(rows))
    exhaustive = list(ranked_groups(rows, test, control, control))
    decisions.extend(per_bug(exhaustive, control, control, roster, "exhaustive", "all_adjudicated", len(rows), 0.))

    by_bug = pd.DataFrame(decisions)
    summary = by_bug.groupby(["method", "policy"], as_index=False).agg(defects=("group", "size"),
        scored_defects=("scored_candidates", lambda n: int(n.gt(0).sum())), validated=("validated", "sum"),
        repairable=("repairable", "sum"), retained=("retained", "sum"), validation_seconds=("validation_seconds", "sum"),
        feature_seconds=("feature_seconds", "sum"), mrr_all=("mrr", "mean"))
    known_mrr = by_bug.loc[by_bug.repairable == 1].groupby(["method", "policy"]).mrr.mean().rename("mrr_repairable")
    summary = summary.join(known_mrr, on=["method", "policy"])
    summary.loc[summary.method == "exhaustive", ["mrr_repairable", "mrr_all"]] = np.nan
    summary["test_retention"] = summary.retained / summary.repairable.replace(0, np.nan)
    summary["meets_test_target"] = summary.test_retention >= args.retention_target
    summary["total_seconds"] = summary.validation_seconds + summary.feature_seconds
    exhaustive_seconds = float(summary.loc[summary.method == "exhaustive", "total_seconds"].iloc[0])
    summary["savings_vs_exhaustive"] = 1 - summary.total_seconds / exhaustive_seconds
    summary.to_csv(args.output / "pruning_summary.csv", index=False)
    by_bug.to_csv(args.output / "pruning_by_bug.csv", index=False)
    pd.DataFrame(policies).to_csv(args.output / "dev_operating_points.csv", index=False)
    pd.DataFrame(calibration).to_csv(args.output / "calibration.csv", index=False)
    pd.DataFrame(paired(by_bug, args.seed)).to_csv(args.output / "paired_pruning.csv", index=False)
    pd.concat(predictions, ignore_index=True).to_csv(args.output / "predictions.csv", index=False)
    settings = dict(backend=args.backend, methods=args.methods, folds=args.folds, seed=args.seed,
                    head_seeds=args.head_seeds, epochs=args.epochs, patience=args.patience, device=args.device,
                    retention_target=args.retention_target, heldout_projects=sorted(roster.project.unique()),
                    dev_candidates=len(dev), test_candidates=len(test), test_defects=len(roster),
                    calibrators=calibrators,
                    training_scope="all candidates with known labels; AUC requires both plausible correctness classes",
                    selection_scope="out-of-fold development predictions; each score has separate training and calibration defects",
                    timing_scope="archived component feature and validation times; generation upstream to every policy",
                    data_scope="adjudicated subset; unidentified or unlabeled candidates not assigned zero correctness",
                    inputs={name: {"path": str(path), "sha256": digest(path)}
                            for name, path in (("manifest", args.manifest), ("features", args.features), ("roster", args.roster))})
    (args.output / "settings.json").write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    print(summary.loc[summary.policy.isin(["equal_dev_retention", "all_adjudicated"])].to_string(index=False), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("features", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--roster", type=Path, required=True)
    parser.add_argument("--backend", choices=("linear", "paper"), default="linear")
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=METHODS)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--seed", type=int, default=57)
    parser.add_argument("--head-seeds", nargs="+", type=int, default=(11, 23))
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=6)
    parser.add_argument("--retention-target", type=float, default=.95)
    args = parser.parse_args()
    if args.folds < 2 or min(args.epochs, args.patience) < 1 or not 0 < args.retention_target <= 1:
        parser.error("Need at least two folds, positive training limits and a retention target in (0, 1].")
    if len(args.methods) != len(set(args.methods)) or len(args.head_seeds) != len(set(args.head_seeds)):
        parser.error("Methods and seeds must each be unique.")
    run(args)
