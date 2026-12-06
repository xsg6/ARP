"""Replay a revised budget experiment using frozen scores and measured validations.

Run ``python redo_schedule_design.py COMBINED FROZEN_RUN OUTPUT`` on the server.
``COMBINED`` is full-suite-combined. ``FROZEN_RUN`` is an evaluate.py output with
predictions.csv and settings.json. An optional --audit accepts a separately
adjudicated candidate audit from the same cohort and split.

The scored-cohort replay holds the archived probabilities and uncertainties
fixed, changes one scheduling factor at a time, and compares their paired
effect. The all-timed-candidates replay uses generator scores only because the
excluded candidates lack semantic-ensemble predictions. Correctness bounds
keep passing patches with unresolved labels in that second replay. Durations
are measured wall-clock times from prior validations. Budget replays are
simulations, and a candidate exceeding the remaining time yields no result.
"""

import argparse
import bisect
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, replace
import hashlib
import json
import math
from pathlib import Path
import random
import statistics


SCOPE_SCORED = "frozen_semantic_subset"
SCOPE_FULL = "all_timed_candidates"
GATES = ("hard_prediction", "runtime_cap")
BETAS = (0.0, 0.25)
RETURN_RULES = ("first", "best")


@dataclass(frozen=True)
class Candidate:
    identifier: str
    project: str
    bug: str
    split: str
    status: str
    seconds: float
    passed: bool
    correct: int | None
    size: int
    generation: float
    probability: float = 0.0
    uncertainty: float = 0.0
    archived_cost: float = 0.0
    overhead: float = 0.0

    @property
    def defect(self):
        return self.project, self.bug


def load_records(path):
    with path.open(encoding="utf-8") as source:
        return [json.loads(line) for line in source if line.strip()]


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def number(value, name, *, minimum=None):
    answer = float(value)
    if not math.isfinite(answer) or (minimum is not None and answer < minimum):
        raise ValueError(f"Invalid {name}: {value}")
    return answer


def load(combined, frozen, audit_path):
    settings = json.loads((frozen / "settings.json").read_text(encoding="utf-8"))
    for key in ("manifest", "roster"):
        if digest(Path(settings[key])) != settings["sha256"][key]:
            raise ValueError(f"Archived {key} changed")
    roster = load_records(Path(settings["roster"]))
    split_by_defect = {(str(row["project"]), str(row["bug"])): row["split"] for row in roster}
    if len(split_by_defect) != len(roster):
        raise ValueError("Roster must contain each defect once")
    test_defects = [key for key, split in split_by_defect.items() if split == "test"]
    candidates, excluded, seen = {}, Counter(), set()
    for row in load_records(audit_path):
        identifier = row["id"]
        if identifier in seen:
            raise ValueError(f"Duplicate audit ID: {identifier}")
        seen.add(identifier)
        result_path = combined / "jobs" / f"{identifier}.json"
        if not result_path.is_file():
            excluded["missing_job"] += 1
            continue
        result = load_records(result_path)[0]
        item = load_records(combined / "candidate-spool" / f"{identifier}.json")[0]
        if not (result["id"] == item["id"] == identifier and result["status"] == row["status"]):
            raise ValueError(f"Candidate, validation and audit disagree: {identifier}")
        project, bug = str(result["project"]), str(result["bug"])
        split = split_by_defect[project, bug]
        if row["split"] != split:
            raise ValueError(f"Audit split differs from frozen roster: {identifier}")
        seconds = number(result["seconds"], "validation duration", minimum=0.0)
        if seconds == 0.0:
            excluded["zero_duration"] += 1
            continue
        passed = bool(result["passed"])
        correct = row["correct"]
        if correct not in (None, 0, 1) or (correct == 1 and not passed):
            raise ValueError(f"Invalid correctness label: {identifier}")
        candidates[identifier] = Candidate(
            identifier, project, bug, split, result["status"], seconds, passed, correct,
            sum(len(piece) for piece in item["replacements"]), number(item["gen_score"], "generator score"),
        )

    manifest = load_records(Path(settings["manifest"]))
    frozen_ids = {row["id"] for row in manifest if row["split"] == "test"}
    frozen_development_ids = {row["id"] for row in manifest if row["split"] in {"train", "cal"}}
    scored = {}
    with (frozen / "predictions.csv").open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            identifier = row["id"]
            item = candidates[identifier]
            if identifier in scored or item.split != "test" or item.defect != (row["project"], row["bug"]):
                raise ValueError(f"Invalid frozen prediction: {identifier}")
            if not math.isclose(item.seconds, float(row["seconds"]), rel_tol=1e-9, abs_tol=1e-9):
                raise ValueError(f"Frozen and recorded validation costs differ: {identifier}")
            parameters = dict(probability=number(row["p"], "p", minimum=0.0),
                              uncertainty=number(row["u"], "u", minimum=0.0),
                              archived_cost=number(row["cost"], "archived cost", minimum=1e-9),
                              overhead=number(row["overhead"], "feature overhead", minimum=0.0))
            if parameters["probability"] > 1.0:
                raise ValueError(f"Invalid probability: {identifier}")
            scored[identifier] = replace(item, **parameters)
    if scored.keys() != frozen_ids:
        raise ValueError("Frozen predictions and the archived test manifest differ")
    return settings, test_defects, candidates, scored, frozen_development_ids, excluded


def fit_cost_model(name, data):
    overall = statistics.median(row.seconds for row in data)
    if name == "global_median":
        return lambda item: overall
    if name != "size_band_median":
        raise ValueError(f"Undefined cost model: {name}")
    sizes = sorted(row.size for row in data)
    edges = sorted({sizes[len(sizes) // 3], sizes[len(sizes) * 2 // 3]})
    bands = defaultdict(list)
    for row in data:
        bands[bisect.bisect_right(edges, row.size)].append(row.seconds)
    median_by_band = {i: statistics.median(times) for i, times in bands.items() if len(times) >= 20}
    return lambda item: median_by_band.get(bisect.bisect_right(edges, item.size), overall)


def select_cost_model(development):
    projects = sorted({row.project for row in development})
    if len(projects) < 2:
        raise ValueError("Cost model selection needs at least two development projects")
    folds, pooled = [], {}
    for model in ("global_median", "size_band_median"):
        by_defect = defaultdict(list)
        for project in projects:
            # Duration limits yield a measured cost; censored cases are excluded from fitting.
            train = [row for row in development if row.project != project and not row.status.endswith("timeout")]
            test = [row for row in development if row.project == project and not row.status.endswith("timeout")]
            if not train or not test:
                raise ValueError(f"No uncensored cost data in development fold {project}")
            estimator = fit_cost_model(model, train)
            fold = defaultdict(list)
            for row in test:
                error = abs(estimator(row) - row.seconds)
                fold[row.defect].append(error)
                by_defect[row.defect].append(error)
            folds.append(dict(model=model, held_out_project=project, defects=len(fold), candidates=len(test),
                              defect_macro_mae=statistics.mean(map(statistics.mean, fold.values()))))
        pooled[model] = statistics.mean(map(statistics.mean, by_defect.values()))
    selected = min(pooled, key=lambda name: (pooled[name], name))
    uncensored = [row for row in development if not row.status.endswith("timeout")]
    return selected, fit_cost_model(selected, uncensored), folds, pooled


def replay(items, cost, budget, rule, gate, beta, *, charge_features, priority):
    overhead = sum(row.overhead for row in items) if charge_features else 0.0
    elapsed = min(overhead, budget)
    execution_budget = budget - overhead
    available = sorted(items, key=lambda row: row.identifier)
    chosen, interrupted, scale = [], None, 1.0
    # Only score, guessed costs and past observations are visible before validation.
    while available and elapsed < budget:
        remaining = budget - elapsed
        feasible = available if gate == "runtime_cap" else [row for row in available if cost(row) * scale <= remaining]
        if not feasible:
            break
        if priority == "generator_score":
            candidate = max(feasible, key=lambda row: row.generation)
        else:
            bonus = beta * remaining / execution_budget
            candidate = max(feasible, key=lambda row: (row.probability + bonus * row.uncertainty) / (cost(row) * scale))
        available.remove(candidate)
        if candidate.seconds > remaining:
            interrupted = candidate.identifier
            elapsed = budget
            break
        elapsed += candidate.seconds
        chosen.append(candidate)
        error = min(1.0, max(-1.0, math.log((candidate.seconds + 1e-6) / (cost(candidate) + 1e-6))))
        scale = math.exp(0.75 * math.log(scale) + 0.25 * error)
        if rule == "first" and candidate.passed:
            break

    passing = [row for row in chosen if row.passed]
    returned = None
    if passing:
        if rule == "first":
            returned = passing[0]
        else:
            selection = (lambda row: row.generation) if priority == "generator_score" else (lambda row: row.probability)
            returned = max(passing, key=selection)
    return dict(attempted=len(chosen) + int(interrupted is not None), completed=len(chosen),
                returned=int(returned is not None), correct_lower=int(returned is not None and returned.correct == 1),
                correct_upper=int(returned is not None and returned.correct != 0),
                unknown_returned=int(returned is not None and returned.correct is None),
                retained_lower=int(any(row.passed and row.correct == 1 for row in chosen)),
                retained_upper=int(any(row.passed and row.correct != 0 for row in chosen)),
                elapsed_seconds=elapsed, order=json.dumps([row.identifier for row in chosen], separators=(",", ":")),
                returned_id=returned.identifier if returned else "", interrupted_id=interrupted or "")


def aggregate(decisions):
    total = defaultdict(Counter)
    for row in decisions:
        key = tuple(row[name] for name in CONFIG_FIELDS)
        counts = total[key]
        counts["defects"] += 1
        for name in SCORE_FIELDS:
            counts[name] += row[name]
    for key, counts in total.items():
        yield dict(zip(CONFIG_FIELDS, key, strict=True), **dict(counts))


CONFIG_FIELDS = ("scope", "features", "cost_model", "gate", "beta", "budget", "rule")
SCORE_FIELDS = ("attempted", "completed", "returned", "correct_lower", "correct_upper", "unknown_returned",
                "retained_lower", "retained_upper", "elapsed_seconds")


def bootstrap(delta):
    observed = statistics.mean(delta)
    if min(delta) == max(delta):
        return observed, observed, observed
    rng = random.Random(20261206)
    samples = sorted(statistics.mean(rng.choices(delta, k=len(delta))) for _ in range(2000))
    return observed, samples[49], samples[1949]


def compare_beta(decisions):
    groups = defaultdict(dict)
    fields = ("features", "cost_model", "gate", "budget", "rule")
    for row in decisions:
        if row["scope"] == SCOPE_SCORED:
            key = tuple(row[name] for name in fields)
            groups[key][row["project"], row["bug"], row["beta"]] = row
    for key, table in groups.items():
        pairs = [(row, table[project, bug, 0.25]) for (project, bug, beta), row in table.items() if beta == 0]
        low = [0 if old["returned_id"] == new["returned_id"] else new["correct_lower"] - old["correct_upper"]
               for old, new in pairs]
        high = [0 if old["returned_id"] == new["returned_id"] else new["correct_upper"] - old["correct_lower"]
                for old, new in pairs]
        if low == high:
            effect, lower, upper = bootstrap(low)
        else:
            effect, lower, upper = None, None, None
        yield dict(zip(fields, key, strict=True), defects=len(pairs),
                   changed_orders=sum(old["order"] != new["order"] for old, new in pairs),
                   correct_difference_lower=sum(low), correct_difference_upper=sum(high),
                   difference_rate=effect, bootstrap_ci_low=lower, bootstrap_ci_high=upper)


def write_csv(path, rows):
    rows = iter(rows)
    first = next(rows, None)
    if first is None:
        raise ValueError(f"No results for {path.name}")
    with path.open("x", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=list(first))
        writer.writeheader()
        writer.writerow(first)
        writer.writerows(rows)


def experiment(args):
    audit = args.audit or args.combined / "analysis/adjudication-audit.jsonl"
    settings, defects, records, scored, frozen_development_ids, excluded = load(args.combined, args.frozen, audit)
    full_development = [row for row in records.values() if row.split in {"train", "cal"}]
    scored_development = [row for row in full_development if row.identifier in frozen_development_ids]
    selections, diagnostics, cost_folds = {}, {}, []
    for scope, development in ((SCOPE_SCORED, scored_development), (SCOPE_FULL, full_development)):
        selected, estimator, folds, errors = select_cost_model(development)
        selections[scope] = estimator
        diagnostics[scope] = dict(selected=selected, development_defect_macro_mae=errors,
                                  development_projects=dict(Counter(row.project for row in development)))
        cost_folds.extend(dict(scope=scope, **fold) for fold in folds)
    budgets = sorted(set(float(value) for value in settings["budgets"]))
    if 60.0 not in budgets or any(not math.isfinite(value) or value <= 0 for value in budgets):
        raise ValueError("Budget settings must include a positive, finite 60-second main budget")
    datasets = {SCOPE_SCORED: defaultdict(list), SCOPE_FULL: defaultdict(list)}
    for row in scored.values():
        datasets[SCOPE_SCORED][row.defect].append(row)
    for row in records.values():
        if row.split == "test":
            datasets[SCOPE_FULL][row.defect].append(row)

    designs = []
    for charged in (True, False):
        for name, cost in (("archived_ridge", lambda row: row.archived_cost), ("dev_selected", selections[SCOPE_SCORED])):
            for beta in BETAS:
                designs.append((SCOPE_SCORED, charged, name, cost, beta, "ratio"))
    designs.append((SCOPE_FULL, False, "dev_selected", selections[SCOPE_FULL], 0.0, "generator_score"))

    decisions = []
    for scope, charged, name, cost, beta, priority in designs:
        for gate in GATES:
            for budget in budgets:
                for rule in RETURN_RULES:
                    for project, bug in defects:
                        outcome = replay(datasets[scope][project, bug], cost, budget, rule, gate, beta,
                                         charge_features=charged, priority=priority)
                        decisions.append(dict(scope=scope, features="archived" if charged else "precomputed",
                                              cost_model=name, gate=gate, beta=beta, budget=budget, rule=rule,
                                              project=project, bug=bug, **outcome))

    args.output.mkdir(parents=True, exist_ok=False)
    write_csv(args.output / "dev_cost_folds.csv", cost_folds)
    write_csv(args.output / "summary.csv", aggregate(decisions))
    write_csv(args.output / "paired_beta.csv", compare_beta(decisions))
    write_csv(args.output / "by_defect.csv", decisions)
    meta = dict(
        inputs=dict(predictions_sha256=digest(args.frozen / "predictions.csv"), manifest_sha256=settings["sha256"]["manifest"],
                    roster_sha256=settings["sha256"]["roster"], audit_sha256=digest(audit),
                    scorer_settings_sha256=digest(args.frozen / "settings.json")),
        protocol=dict(main_budget_seconds=60, sensitivity_budgets_seconds=[b for b in budgets if b != 60],
                      gates=list(GATES), fixed_betas=list(BETAS), return_rules=list(RETURN_RULES),
                      test_defects=len(defects), cost_selection="leave one development project out; macro MAE by defect",
                      semantic_scope=("grouped, development-calibrated predictions on the frozen adjudicated candidate subset"
                                      if "calibration" in settings else "archived predictions, no recalibration"),
                      full_scope="generator-ranking only, feature overhead omitted",
                      tail_cost="last validation attempt wall time; timeouts consume recorded duration but excluded from cost fitting"),
        cost_selection=diagnostics,
        coverage=dict(scored_candidates=len(scored), all_timed_test_candidates=sum(map(len, datasets[SCOPE_FULL].values())),
                      unobserved_or_zero_time=dict(excluded),
                      test_status=dict(Counter(row.status for row in records.values() if row.split == "test")),
                      test_passing_without_semantic_verdict=sum(row.split == "test" and row.passed and row.correct is None
                                                                for row in records.values())),
    )
    (args.output / "protocol.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("combined", type=Path)
    parser.add_argument("frozen", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--audit", type=Path, help="Optional matching audit with additional semantic verdicts")
    experiment(parser.parse_args())
