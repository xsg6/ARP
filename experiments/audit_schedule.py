"""Audit affordability and feature time using a frozen scheduling run."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from evaluate import replay


POLICIES = ("ratio", "joint")
RULES = ("first", "best")
INDEX = ["group", "policy", "budget", "rule"]
TRACE = ["attempts", "completed", "retained", "returned", "success", "order", "returned_id", "interrupted_id"]


def span(values):
    return dict(min=float(values.min()), median=float(values.median()), max=float(values.max()))


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def group_ids(table):
    return [json.dumps(pair) for pair in zip(table.project, table.bug, strict=True)]


def load(run):
    settings = json.loads((run / "settings.json").read_text())
    manifest, roster_path = [Path(settings[name]) for name in ("manifest", "roster")]
    for name, path in (("manifest", manifest), ("roster", roster_path)):
        if digest(path) != settings["sha256"][name]:
            raise ValueError(f"{name} differs from the frozen evaluation input")
    types = {"id": str, "project": str, "bug": str}
    rows = pd.read_json(manifest, lines=True, dtype=types)
    roster = pd.read_json(roster_path, lines=True, dtype=types).query('split == "test"').copy()
    predictions = pd.read_csv(run / "predictions.csv", dtype=types)
    labels = rows.query('split == "test"')[["id", "correct", "passed"]]
    if set(predictions.id) != set(labels.id):
        raise ValueError("Test prediction and label sets differ")
    test = predictions.merge(labels, on="id", validate="one_to_one", sort=False)
    test["group"] = group_ids(test)
    roster["group"] = group_ids(roster)
    return settings, rows, test, roster


def gpu_overhead(path, rows, test):
    with np.load(path, allow_pickle=False) as cache:
        model_times = pd.Series(cache["seconds"], index=cache["ids"])
    if set(model_times.index) != set(rows.id) or not model_times.index.is_unique:
        raise ValueError("GPU feature cache does not use the same candidates")
    times = model_times.loc[test.id].to_numpy()
    if not np.isfinite(times).all() or (times < 0).any():
        raise ValueError("GPU per-candidate feature timings are invalid")
    return times


def decisions(test, roster, settings, mandatory):
    produced = []
    observed = dict(list(test.groupby("group")))
    for budget in settings.budgets:
        for rule in RULES:
            for policy in POLICIES:
                for record in roster.itertuples(index=False):
                    group = observed.get(record.group)
                    if group is None:
                        outcome = dict(group=record.group, attempts=0, completed=0, repairable=0, retained=0,
                                       returned=0, success=0, order="[]", returned_id="", interrupted_id="")
                    else:
                        outcome = replay(group, policy, budget, rule, settings, enforce_affordability=mandatory)
                    produced.append(dict(policy=policy, budget=budget, rule=rule, **outcome))
    return pd.DataFrame(produced)


def verify_frozen(frame, path):
    expected = pd.read_csv(path, keep_default_na=False)
    expected = expected[expected.policy.isin(POLICIES)].set_index(INDEX)[TRACE].sort_index()
    actual = frame.set_index(INDEX)[TRACE].sort_index()
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False)


def planning(test, budgets):
    groups = list(test.groupby("group"))
    output = []
    for budget in budgets:
        limited = [g for _, g in groups if g.seconds.le(budget).any() and g.cost.gt(budget).all()]
        offset = [g for _, g in groups if g.cost.le(budget).any()]
        output.append(dict(budget=budget, actual_can_run=int(sum(g.seconds.le(budget).any() for _, g in groups)),
                           expected_can_run=len(offset), blocked_despite_actual_duration=len(limited),
                           blocked_despite_affordable_correct=int(sum((g.seconds.le(budget) & g.correct.eq(1)).any() for g in limited))))
    return output


def report(args):
    settings, rows, test, roster = load(args.run)
    options = SimpleNamespace(**settings)
    durations = {"cpu_features": test.overhead.to_numpy(), "features_cached": np.zeros(len(test))}
    if args.gpu_features:
        durations["gpu_features"] = gpu_overhead(args.gpu_features, rows, test)
    costs = {"published_ridge": test.cost.to_numpy(), "training_median": rows.query('split == "train"').seconds.median()}
    runs = []
    for scope, overhead in durations.items():
        for model, cost in costs.items():
            impacted = test.assign(overhead=overhead, cost=cost)
            for gate in (True, False):
                frame = decisions(impacted, roster, options, gate)
                if gate and model == "published_ridge" and scope in {"cpu_features", "features_cached"}:
                    prefix = "cached_" if scope == "features_cached" else ""
                    verify_frozen(frame, args.run / f"{prefix}schedule_by_bug.csv")
                runs.append(frame.assign(overhead=scope, cost_model=model, gate=gate))
    all_runs = pd.concat(runs, ignore_index=True)
    axes = ["overhead", "cost_model", "gate", "policy", "budget", "rule"]
    table = all_runs.groupby(axes, as_index=False).agg(defects=("group", "size"), attempted=("attempts", "sum"),
                returned=("returned", "sum"), correct=("success", "sum"), retained=("retained", "sum"))
    calibration = rows.loc[rows.split == "cal"]
    training = rows.loc[rows.split == "train"]
    audit = dict(
        frozen_trace_verified=True,
        inputs=dict(predictions_sha256=digest(args.run / "predictions.csv"), manifest_sha256=settings["sha256"]["manifest"],
                    gpu_features_sha256=digest(args.gpu_features) if args.gpu_features else None),
        training_projects=dict(Counter(training.project)),
        calibration=dict(defects=len(set(group_ids(calibration))), candidates=len(calibration),
                         plausible_candidates=int(calibration.passed.sum()), temperature=settings["calibration_temperatures"]["fusion"],
                         p=span(test.p), u=span(test.u), relative_bonus_at_start=span(settings["reward"] * test.u / test.p),
                         brier_raw=float(np.mean((test.raw_p - test.correct)**2)),
                         brier_calibrated=float(np.mean((test.p - test.correct)**2)), brier_half=0.25),
        planning=dict(estimate_seconds=span(test.cost), actual_seconds=span(test.seconds),
                      no_feature_overhead=planning(test, options.budgets)),
        feature_time_seconds={scope: span(test.assign(elapsed=times).groupby("group").elapsed.sum())
                              for scope, times in durations.items()},
    )
    args.output.mkdir(parents=True, exist_ok=False)
    all_runs.to_csv(args.output / "decisions.csv", index=False)
    table.to_csv(args.output / "controlled_replay.csv", index=False)
    (args.output / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--gpu-features", type=Path)
    report(parser.parse_args())
