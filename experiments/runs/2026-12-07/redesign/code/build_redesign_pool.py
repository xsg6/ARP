"""Export all candidates independently of label availability, preserving known verdicts."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from full_analysis import feature_inputs, training_input
from full_suite import read_rows, json_file


def digest(path):
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def run(args):
    args.output.mkdir(parents=True, exist_ok=False)
    audit = {r["id"]: r for r in read_rows(args.audit)}
    roster = read_rows(args.combined / "analysis/roster.jsonl")
    splits = {(r["project"], str(r["bug"])): r["split"] for r in roster}
    controls = {(r["defect"], r["variant"]): r["status"]
                for p in (args.combined / "controls").glob("*.json") for r in read_rows(p)}
    manifest = []
    for path in sorted((args.combined / "candidate-spool").glob("*.json")):
        item = read_rows(path)[0]
        outcome = read_rows(args.combined / "jobs" / path.name)[0]
        label = audit[item["id"]]
        correct, basis = label["correct"], label["label_basis"]
        if (outcome["status"] == "compile_failed" and
                (controls.get((item["defect"], "b")), controls.get((item["defect"], "f"))) == ("tests_failed", "passed")):
            correct, basis = 0, "compiler_rejection_with_verified_buggy_and_fixed_controls"
        manifest.append(dict(outcome, **feature_inputs(item), **training_input(item),
                             split=splits[item["project"], str(item["bug"])], correct=correct,
                             label_basis=basis, n_tests=item["n_tests"], gen_score=item["gen_score"], draw_count=item["draw_count"]))
    if len(manifest) != len(audit) or len({r["id"] for r in manifest}) != len(manifest):
        raise ValueError("The full candidate pool differs from its adjudication audit")
    for name, records in (("manifest.jsonl", manifest), ("roster.jsonl", roster)):
        with (args.output / name).open("x", encoding="utf-8") as stream:
            stream.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in records)
    json_file(args.output / "coverage.json", dict(
        candidates=len(manifest), statuses=dict(Counter(r["status"] for r in manifest)),
        by_split={split: dict(candidates=sum(r["split"] == split for r in manifest),
                             labels=dict(Counter(str(r["correct"]) for r in manifest if r["split"] == split)),
                             passing_labels=dict(Counter(str(r["correct"]) for r in manifest if r["split"] == split and r["passed"])))
                  for split in ("train", "cal", "test")},
        source_audit=str(args.audit), source_audit_sha256=digest(args.audit),
        manifest_sha256=digest(args.output / "manifest.jsonl"),
        membership="All original deduplicated candidate IDs, regardless of validation or semantic verdict"))
    print((args.output / "coverage.json").read_text(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("combined", "audit", "output"):
        parser.add_argument(key, type=Path)
    run(parser.parse_args())
