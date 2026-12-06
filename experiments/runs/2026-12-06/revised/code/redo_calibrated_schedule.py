"""Train grouped, calibrated fusion heads for the revised scheduling replay.

Run ``python redo_calibrated_schedule.py ARCHIVED_GPU_RUN OUTPUT``. Then pass
``OUTPUT`` as FROZEN_RUN to redo_schedule_design.py. Candidate IDs, archived
costs, validation durations and feature timing must match the archived run.
Only the learned probability and seed disagreement are replaced. All fitting
uses development defects, grouped and split into score fitting, early stop,
calibration and out-of-fold validation. The test projects never choose settings.
"""

import argparse
import csv
import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from redo_pruning_design import calibrated, design, digest, fit_calibrator, load


MEASURED = ("id", "project", "bug", "cost", "seconds", "overhead")


def component_statistics(logits, parameters):
    """Calibrate the mean logit and measure variation across seeds in one fold."""
    mean_probability = calibrated(logits.mean(axis=0), parameters)
    within_seed_variance = calibrated(logits, parameters).var(axis=0, ddof=1)
    return mean_probability, within_seed_variance


def aggregate_folds(components):
    """Average the fold probability and pool only the within-fold seed variance."""
    probability, within_variance = zip(*components, strict=True)
    return np.mean(probability, axis=0), np.sqrt(np.mean(within_variance, axis=0))


def source_inputs(folder):
    original = folder / "settings.json"
    settings = json.loads(original.read_text(encoding="utf-8"))
    paths = {}
    for name in ("manifest", "cache", "roster"):
        path = Path(settings[name]).resolve()
        if digest(path) != settings["sha256"][name]:
            raise ValueError(f"Archived {name} differs from its recorded hash")
        paths[name] = path
    budgets = settings["budgets"]
    if 60 not in budgets or any(not math.isfinite(b) or b <= 0 for b in budgets):
        raise ValueError("The archived budget list must include the 60-second main budget")
    return settings, paths, digest(original)


def measured_rows(path, rows):
    expected = {row.id: row for row in rows.itertuples(index=False)}
    archived = {}
    with path.open(encoding="utf-8", newline="") as source:
        for record in csv.DictReader(source):
            identifier = record["id"]
            row = expected.get(identifier)
            if row is None or identifier in archived or (record["project"], record["bug"]) != (row.project, row.bug):
                raise ValueError(f"Archived prediction ID/project/defect mismatch: {identifier}")
            cost, seconds, overhead = (float(record[key]) for key in ("cost", "seconds", "overhead"))
            if not all(map(math.isfinite, (cost, seconds, overhead))) or cost < 1e-9 or overhead < 0:
                raise ValueError(f"Invalid archived timing for candidate {identifier}")
            if not math.isclose(seconds, row.seconds, rel_tol=1e-9, abs_tol=1e-9):
                raise ValueError(f"Archived validation duration differs from the manifest: {identifier}")
            archived[identifier] = {key: record[key] for key in MEASURED}
    if archived.keys() != expected.keys():
        raise ValueError("Held-out candidate IDs differ between the manifest and archived predictions")
    return [archived[identifier] for identifier in rows.id]


def train_components(rows, diff, prefix, widths, dev, test, args):
    from scorer import train_head

    folds = design(rows, dev, args.folds, args.seed, needs_early_stop=True)
    options = SimpleNamespace(device=args.device, attention_width=64, hidden_width=512, dropout=.2,
                              learning_rate=1e-3, weight_decay=1e-4, batch_size=64, epochs=args.epochs,
                              patience=args.patience, rank_weight=.5, rank_margin=.2)
    labels = rows.correct.to_numpy(int)
    indexes = np.arange(len(rows))
    held_out, details = [], []
    oof = np.full(len(rows), np.nan)
    priors = np.full(len(rows), np.nan)
    for number, pieces in enumerate(folds, 1):
        train, stop = (np.isin(indexes, pieces[role]) for role in ("train", "early_stop"))
        heads = []
        for seed in args.head_seeds:
            heads.append(train_head("fusion", seed, rows, diff, prefix, train, stop, widths, options))
            print(f"Fold {number}/{len(folds)} seed {seed} finished.", flush=True)
        heads = np.stack(heads)
        if heads.shape != (len(args.head_seeds), len(rows)) or not np.isfinite(heads).all():
            raise RuntimeError(f"Invalid head predictions in fold {number}")
        cal = pieces["calibration"]
        params = fit_calibrator(heads[:, cal].mean(axis=0), labels[cal])
        oof_ids = pieces["out_of_fold"]
        oof[oof_ids], _ = component_statistics(heads[:, oof_ids], params)
        priors[oof_ids] = labels[train].mean()
        held_out.append(component_statistics(heads[:, test], params))
        roles = {role: dict(candidates=len(ids), positives=int(labels[ids].sum()), defects=sorted(set(rows.group.iloc[ids])))
                 for role, ids in pieces.items()}
        details.append(dict(fold=number, calibrator=params, roles=roles))
    if not np.isfinite(oof[dev]).all() or not np.isfinite(priors[dev]).all():
        raise RuntimeError("Some development candidates were not scored out of fold")
    metrics = dict(grouped_out_of_fold_brier=float(np.mean((oof[dev] - labels[dev]) ** 2)),
                   grouped_constant_train_prior_brier=float(np.mean((priors[dev] - labels[dev]) ** 2)))
    return (*aggregate_folds(held_out), details, options, metrics)


def run(args):
    import torch

    if args.output.exists():
        raise FileExistsError(args.output)
    if args.device == "cpu":
        torch.set_num_threads(args.threads)
    settings, paths, settings_hash = source_inputs(args.frozen)
    rows, diff, prefix, _ = load(paths["manifest"], paths["cache"])
    with np.load(paths["cache"], allow_pickle=False) as cache:
        widths = list(map(int, cache["widths"]))
    if len(widths) != 2 or sum(widths) != prefix.shape[-1] or min(widths) <= 0:
        raise ValueError("Invalid prefix-cache decoder widths")
    dev = np.flatnonzero(rows.split.ne("test"))
    test = np.flatnonzero(rows.split.eq("test"))
    original = args.frozen / "predictions.csv"
    archived = measured_rows(original, rows.iloc[test])
    p, u, folds, options, metrics = train_components(rows, diff, prefix, widths, dev, test, args)
    if not np.isfinite(p).all() or not np.isfinite(u).all() or (p < 0).any() or (p > 1).any() or (u < 0).any():
        raise RuntimeError("Invalid calibrated p/u values")

    args.output.mkdir(parents=True, exist_ok=False)
    with (args.output / "predictions.csv").open("x", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=["id", "project", "bug", "p", "u", "cost", "seconds", "overhead"])
        writer.writeheader()
        writer.writerows(dict(record, p=float(probability), u=float(disagreement))
                         for record, probability, disagreement in zip(archived, p, u, strict=True))
    newly_frozen = dict(
        **{name: str(path) for name, path in paths.items()}, sha256=settings["sha256"], budgets=settings["budgets"],
        costs=dict(source_run=str(args.frozen.resolve()), source_settings_sha256=settings_hash,
                   source_predictions_sha256=digest(original), preserved_columns=list(MEASURED)),
        calibration=dict(backend="paper_attention_fusion", fitting_scope="development defects only",
                         group_split_seed=args.seed, head_seeds=args.head_seeds, training=vars(options), folds=folds,
                         probability="mean across folds of Platt(mean seed logit); nonnegative Platt slope",
                         uncertainty="sqrt(mean across folds of within-fold sample variance across Platt(seed logits)); no between-fold variance",
                         metrics=metrics),
        observed_scope=dict(development_candidates=len(dev), scored_test_candidates=len(test),
                            semantics="adjudicated subset; score fitting and calibration use both known labels"),
    )
    (args.output / "settings.json").write_text(json.dumps(newly_frozen, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(dict(heldout_candidates=len(test), development_candidates=len(dev), **metrics), indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--folds", type=int, default=3)
    parser.add_argument("--seed", type=int, default=57)
    parser.add_argument("--head-seeds", nargs="+", type=int, default=(11, 23))
    parser.add_argument("--epochs", type=int, default=30)
    parser.add_argument("--patience", type=int, default=6)
    args = parser.parse_args()
    if args.folds < 2 or min(args.threads, args.epochs, args.patience) < 1 or len(set(args.head_seeds)) < 2:
        parser.error("Need at least two folds and head seeds, and positive training limits.")
    if len(args.head_seeds) != len(set(args.head_seeds)):
        parser.error("Head seeds must differ.")
    run(args)
