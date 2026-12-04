"""Export public-safe, compact progress and candidate measurements from the server."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import shutil
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from full_suite import read_one, snapshot
from public_pilot import read_rows, save_rows


def save_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def export_public(run, output):
    output.mkdir(exist_ok=True)
    raw = read_rows(run / "validation.jsonl")
    eligible = {row["id"]: row for row in read_rows(run / "evaluation_manifest.jsonl")}
    selected = read_rows(run / "candidates.jsonl")
    roster = read_rows(run / "evaluation_roster.jsonl")
    keys = ("id", "project", "bug", "source_ids", "external_correct", "status", "failures", "passed", "seconds",
            "checkout_seconds", "apply_seconds", "compile_seconds", "test_seconds", "patch_sha256")
    outcomes = []
    for row in raw:
        listing = eligible.get(row["id"])
        outcomes.append(dict({key: row.get(key) for key in keys}, eligible=listing is not None,
                             split=listing["split"] if listing else row["split"]))
    save_rows(output / "validation-outcomes.jsonl", outcomes)
    save_rows(output / "roster.jsonl", roster)
    save_json(output / "validation-summary.json", dict(
        candidates=len(selected), defects=len(roster), observed=len(raw), eligible=len(eligible),
        eligible_test_passed=sum(row["passed"] for row in eligible.values()),
        status=dict(Counter(row["status"] for row in raw)),
        selection_exclusion=dict(Counter(row["reason"] for row in read_rows(run / "selection_excluded.jsonl"))),
        defects_by_split=dict(Counter(row["split"] for row in roster)),
        eligibility_by_split={split: {f"passed={passed},correct={correct}": count for (s, passed, correct), count in
                                     Counter((row["split"], row["passed"], row["correct"]) for row in eligible.values()).items() if s == split}
                              for split in ("train", "cal", "test")},
        input_hashes={name: hashlib.sha256((run / name).read_bytes()).hexdigest()
                      for name in ("candidates.jsonl", "validation.jsonl", "evaluation_manifest.jsonl", "evaluation_roster.jsonl")},
    ))
    cache = run / "analysis/features.npz.json"
    if cache.is_file():
        shutil.copyfile(cache, output / "feature-profile.json")
    for name in ("labelled-plausible", "labelled-all", "alternate-calibration"):
        export_assessment(run / "analysis" / name, output / name)
    for name in ("original-all", "calibrated-plausible-57", "calibrated-plausible-731", "original-all-with-ods"):
        extended = run / "core-analysis" / (name + "-cached")
        export_assessment(extended if (extended / "settings.json").is_file() else run / "core-analysis" / name, output / name)
    for seed in (57, 731):
        split = run / f"core-analysis/split-{seed}/split-settings.json"
        if split.is_file():
            shutil.copyfile(split, output / f"alternate-split-{seed}.json")
    if (run / "ods-independent/complete.txt").is_file():
        shutil.copyfile(run / "ods-independent/ods-scores.jsonl.settings.json", output / "ods-settings.json")
        scores = read_rows(run / "ods-independent/ods-scores.jsonl")
        save_rows(output / "ods-scores.jsonl", [
            {key: row[key] for key in ("id", "project", "bug", "split", "correct", "passed", "ods_score")} for row in scores
        ])


def export_assessment(source, destination):
    if not (source / "settings.json").is_file():
        return
    destination.mkdir(exist_ok=True)
    for name in ("settings.json", "quality.csv", "rank_all_bugs.csv", "rank_repairable.csv", "rank_by_bug.csv", "schedule.csv",
                 "paired.csv", "reliability.csv", "fixed_k_cost.csv", "fixed_k_cost_by_bug.csv", "random_repairable.csv",
                 "auc_ci.csv", "validation_studies.csv", "validation_contrasts.csv", "cost_errors_by_project.csv",
                 "schedule_by_project.csv", "ranking_by_project.csv", "cached_schedule.csv", "cached_schedule_paired.csv"):
        if (source / name).is_file():
            shutil.copyfile(source / name, destination / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    save_json(args.output / "snapshot-time.json", dict(timestamp=datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")))
    main = args.root / "full-suite-01"
    snapshot(SimpleNamespace(run=main, output=args.output))
    shutil.copyfile(main / "generation-settings.json", args.output / "generation-settings.json")
    lang = args.root / "full-suite-lang25"
    item = read_one(lang / "roster/Lang-25.json")
    save_json(args.output / "lang25-recovery.json", dict(
        id=item["id"], patch_encoding=item["patch_encoding"], harness=item["harness"],
        coordinates=[{key: region[key] for key in ("file", "start", "stop", "encoding")} for region in item["regions"]],
        official_patch_sha256=item["official_patch_sha256"], generation_complete=(lang / "generation-complete.json").is_file(),
        controls=[read_one(path) for path in sorted((lang / "controls").glob("*.json"))],
    ))
    export_public(args.root / "public-expanded-01", args.output / "public-expanded")
    audit = args.root / "closure-semantic-audit-01"
    if (audit / "complete.txt").is_file():
        closure = args.output / "closure-audit"
        closure.mkdir(exist_ok=True)
        for source, name in (("verdicts.jsonl", "verdicts.jsonl"), ("expression-results.log", "expression-results.log"),
                             ("candidate/probe-results.log", "candidate-probe.log"),
                             ("official/probe-results.log", "official-probe.log")):
            shutil.copyfile(audit / source, closure / name)
    bytecode = args.root / "bytecode-audit-smoke"
    if (bytecode / "complete.txt").is_file():
        result = args.output / "bytecode-audit-smoke"
        result.mkdir(exist_ok=True)
        for name in ("evidence.jsonl", "verdicts.jsonl"):
            shutil.copyfile(bytecode / name, result / name)
    adapter = args.root / "rq5-adapter-smoke"
    if (adapter / "attachment.json").is_file():
        shutil.copyfile(adapter / "attachment.json", args.output / "rq5-adapter-attachment.json")
    coverage = main / "progress-analysis/coverage.json"
    if coverage.is_file():
        shutil.copyfile(coverage, args.output / "adjudication-coverage.json")
    ods = args.root / "ods-pilot-01"
    if (ods / "complete.txt").is_file():
        export_assessment(ods / "results", args.output / "ods-pilot")
        shutil.copyfile(ods / "ods-scores.jsonl.settings.json", args.output / "ods-pilot/ods-settings.json")
        scores = read_rows(ods / "ods-scores.jsonl")
        save_rows(args.output / "ods-pilot/ods-scores.jsonl", [
            {key: row[key] for key in ("id", "project", "bug", "split", "correct", "passed", "ods_score")} for row in scores
        ])


if __name__ == "__main__":
    main()
