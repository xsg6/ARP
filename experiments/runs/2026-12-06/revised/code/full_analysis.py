"""Prepare independent experimental cohorts and auditable candidate outcomes."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile
import textwrap

from full_suite import ENV, checkout_command, read_one, repair_prompt
from public_pilot import digest, locate_region, read_rows, save_rows, timed


def splits(roster, seed):
    groups = defaultdict(list)
    for row in roster:
        if row["split"] != "test":
            groups[row["project"]].append(row["id"])
    calibration = set()
    for ids in groups.values():
        ordered = sorted(ids, key=lambda key: digest(f"{seed}:{key}"))
        calibration.update(ordered[:round(len(ids) * .2)])
    return {row["id"]: "test" if row["split"] == "test" else "cal" if row["id"] in calibration else "train"
            for row in roster}


def feature_inputs(item):
    chunks = [[], [], [], []]
    for i, (region, replacement) in enumerate(zip(item["regions"], item["replacements"], strict=True), 1):
        header = f"// region {i}: {region['file']}\n"
        original = region["original"]
        context_lines = region["context"].splitlines(keepends=True)
        start = min(16, region["start"])
        end = start + region["stop"] - region["start"]
        patched_context = "".join(context_lines[:start]) + (replacement + "\n" if replacement else "")
        patched_context += "".join(context_lines[end:])
        prefix = header if len(item["regions"]) != 1 else ""
        values = original, replacement, region["context"], patched_context
        for group, value in zip(chunks, values, strict=True):
            group.append(prefix + value)
    original, patch, buggy, patched = map("\n".join, chunks)
    return dict(original=original, patch=patch or "/* deleted region */", buggy_context=buggy,
                patched_context=patched)


def training_input(item):
    regions = item["regions"]
    if len(regions) == 1 and regions[0]["original"]:
        target = "```java\n" + item["replacements"][0] + "\n```"
    else:
        target = json.dumps(dict(zip((region["id"] for region in regions), item["replacements"], strict=True)),
                            ensure_ascii=False)
    return dict(prompt=repair_prompt(item), generation_target=target)


def label_reason(item, outcome, controls, reference, manual):
    if outcome is None:
        return None, "validation_pending"
    baseline = controls.get((item["defect"], "b")), controls.get((item["defect"], "f"))
    if baseline != ("tests_failed", "passed"):
        return None, "control_unverified_or_failed"
    if outcome["status"] == "tests_failed":
        return 0, "local_test_failure_with_matching_controls"
    if outcome["status"] != "passed":
        return None, outcome["status"]
    if all(textwrap.dedent(a) == textwrap.dedent(b)
           for a, b in zip(item["replacements"], reference, strict=True)):
        return 1, "same_reference_text_after_common_indent_and_green_tests"
    verdict = manual.get(item["id"])
    if verdict:
        return verdict["correct"], "independent_review"
    return None, "passing_but_correctness_unresolved"


def evaluation_coverage(roster, candidates):
    result = {}
    for split in ("train", "cal", "test"):
        rows = [row for row in candidates if row["split"] == split]
        result[split] = dict(
            defects=sum(row["split"] == split for row in roster),
            defects_with_labels=len({(row["project"], row["bug"]) for row in rows}),
            all_labels=dict(Counter(row["correct"] for row in rows)),
            plausible_labels=dict(Counter(row["correct"] for row in rows if row["passed"])),
        )
    return result


def full_manifest(args):
    run = args.run
    source_roster = read_rows(run / "roster.jsonl")
    partition = splits(source_roster, args.split_seed)
    roster = [dict(project=row["project"], bug=row["bug"], split=partition[row["id"]],
                   harness=row["harness"], roster_status=row["status"]) for row in source_roster]
    controls = {(row["defect"], row["variant"]): row["status"]
                for path in (run / "controls").glob("*.json") for row in [read_one(path)]}
    references = {path.stem: read_one(path)["replacements"] for path in (run / "references").glob("*.json")}
    outcomes = {path.stem: read_one(path) for path in (run / "jobs").glob("*.json")}
    manual = {}
    for path in args.verdicts:
        for row in read_rows(path):
            if row["id"] in manual or type(row["correct"]) is not int or row["correct"] not in (0, 1):
                raise ValueError("independent reviews require unique IDs and binary labels")
            if not row.get("evidence") or not row.get("reviewer"):
                raise ValueError("independent review requires reviewer and evidence")
            manual[row["id"]] = row
    candidates, audit = [], []
    for path in sorted((run / "candidate-spool").glob("*.json")):
        item = read_one(path)
        outcome = outcomes.get(item["id"])
        correct, basis = label_reason(item, outcome, controls, references[item["defect"]], manual)
        split = partition[item["defect"]]
        audit.append(dict(id=item["id"], defect=item["defect"], split=split, draw_count=item["draw_count"],
                          correct=correct, label_basis=basis, status=outcome["status"] if outcome else "pending"))
        if correct is not None:
            candidates.append(dict(outcome, **feature_inputs(item), **training_input(item), split=split, correct=correct,
                                   label_basis=basis, n_tests=item["n_tests"], gen_score=item["gen_score"],
                                   draw_count=item["draw_count"], generation_sampling_seed=11,
                                   **(dict(review=manual[item["id"]]) if basis == "independent_review" else {})))
    stats = dict(seed=args.split_seed, coverage=evaluation_coverage(roster, candidates),
                 candidate_status=dict(Counter(row["status"] for row in audit)),
                 label_basis=dict(Counter(row["label_basis"] for row in audit)),
                 candidate_draws=dict(Counter({basis: sum(row["draw_count"] for row in audit if row["label_basis"] == basis)
                                               for basis in {row["label_basis"] for row in audit}})))
    args.output.mkdir(parents=True, exist_ok=True)
    save_rows(args.output / "adjudication-audit.jsonl", audit)
    save_rows(args.output / "manifest.jsonl", candidates)
    save_rows(args.output / "roster.jsonl", roster)
    (args.output / "coverage.json").write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(stats, indent=2, sort_keys=True), flush=True)


def external_sources(item, destination, timeout):
    target = destination / item["id"]
    target.mkdir(exist_ok=True)
    paths = {"ods_s": str(target / "before.java"), "ods_t": str(target / "after.java")}
    if not (target / "complete.json").exists():
        with tempfile.TemporaryDirectory(dir=destination) as directory:
            cwd = Path(directory)
            repo = cwd / "project"
            code, _ = timed(checkout_command("defects4j", item, "b", repo), cwd, timeout, target / "checkout.log", ENV)
            if code:
                return dict(item, source_status="checkout_failed")
            span = locate_region(repo, item, timeout, target, ENV)
            if span is None:
                return dict(item, source_status="source_span_mismatch")
            _, encoding, lines, first, last = span
            newline = "\r\n" if lines[first].endswith("\r\n") else "\n"
            source = "".join(lines)
            result = "".join(lines[:first]) + item["patch"].replace("\n", newline) + newline + "".join(lines[last:])
            Path(paths["ods_s"]).write_bytes(source.encode(encoding))
            Path(paths["ods_t"]).write_bytes(result.encode(encoding))
        save_rows(target / "complete.json", [dict(encoding=encoding, source=digest(source), patched=digest(result))])
    return dict(item, **paths, source_status="ready")


def export_external(args):
    location = args.output / "source-pairs"
    location.mkdir(parents=True, exist_ok=True)
    rows = read_rows(args.run / "evaluation_manifest.jsonl")
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        data = list(pool.map(lambda item: external_sources(item, location, args.timeout), rows))
    save_rows(args.output / "ods-input.jsonl", [row for row in data if row["source_status"] == "ready"])
    save_rows(args.output / "ods-source-audit.jsonl", [dict(id=row["id"], status=row["source_status"]) for row in data])
    print(dict(Counter(row["source_status"] for row in data)), flush=True)


def alternate(args):
    rows = read_rows(args.run / "evaluation_manifest.jsonl")
    roster = read_rows(args.run / "evaluation_roster.jsonl")
    labels = defaultdict(set)
    original = set()
    for row in rows:
        key = row["project"], row["bug"]
        if row["split"] != "test" and row["passed"]:
            labels[key].add(row["correct"])
        if row["split"] == "cal":
            original.add(key)
    viable = [key for key, values in labels.items() if values == {0, 1}]
    candidates = [key for key in viable if key not in original]
    if len(viable) < 2 or not candidates:
        raise ValueError("no distinct calibration split with both plausible classes")
    keys = sorted(candidates, key=lambda key: digest(f"{args.seed}:{key[0]}:{key[1]}"))
    calibration_size = max(1, min(len(keys), len(viable) - 1, round(len(viable) * .25)))
    chosen = set(keys[:calibration_size])
    for row in rows + roster:
        if row["split"] != "test":
            row["split"] = "cal" if (row["project"], row["bug"]) in chosen else "train"
    args.output.mkdir(parents=True, exist_ok=True)
    save_rows(args.output / "manifest.jsonl", rows)
    save_rows(args.output / "roster.jsonl", roster)
    save_rows(args.output / "split-settings.json", [dict(seed=args.seed, calibration=sorted(chosen))])


def assemble(args):
    main, supplement, output = args.run, args.supplement.resolve(), args.output
    primary = read_rows(main / "roster.jsonl")
    recovered = {row["id"]: row for row in read_rows(supplement / "roster.jsonl")}
    if not recovered.keys() <= {row["id"] for row in primary if row["status"] != "ready"}:
        raise ValueError("supplement must represent only unavailable primary defects")
    output.mkdir(parents=True, exist_ok=True)
    rows = [recovered.get(row["id"], row) for row in primary]
    overflow = args.overflow.resolve() if args.overflow else None
    overflow_ids = set()
    if overflow:
        overflow_ids = {row["id"] for row in read_rows(overflow / "roster.jsonl")}
        expected = {row["id"] for path in (main / "generation-audit").glob("*.json") for row in [read_one(path)]
                    if row["status"] == "prompt_too_long"}
        if overflow_ids != expected:
            raise ValueError("overflow cohort differs from the skipped primary defects")
    save_rows(output / "roster.jsonl", rows)
    for name in ("candidate-spool", "jobs", "controls", "references", "generation-audit"):
        folder = output / name
        folder.mkdir(exist_ok=True)
        sources = (main, supplement, overflow) if overflow else (main, supplement)
        for directory in sources:
            for path in (directory / name).glob("*.json"):
                if name == "generation-audit" and directory == main and path.stem in overflow_ids:
                    continue
                target = folder / path.name
                if target.exists():
                    if not target.samefile(path) and target.read_bytes() != path.read_bytes():
                        raise ValueError(f"conflicting duplicate {name}/{path.name}")
                    continue
                os.link(path, target)
    save_rows(output / "source-runs.json", [dict(primary=str(main), supplement=str(supplement),
                                                overflow=str(overflow) if overflow else None)])


def overflow_inputs(args):
    main, output = args.run, args.output
    if not (main / "generation-complete.json").is_file():
        raise ValueError("the primary generation must finish before selecting its overflow cases")
    output.mkdir(parents=True, exist_ok=True)
    skips = [read_one(path) for path in sorted((main / "generation-audit").glob("*.json"))]
    skips = [row for row in skips if row["status"] == "prompt_too_long"]
    ids = {row["id"] for row in skips}
    roster = [row for row in read_rows(main / "roster.jsonl") if row["id"] in ids]
    save_rows(output / "roster.jsonl", roster)
    save_rows(output / "primary-prompt-audit.jsonl", skips)
    for directory in ("work", "references"):
        (output / directory).mkdir(exist_ok=True)
    for item in roster:
        filename = item["id"] + ".json"
        target = output / "references" / filename
        if not target.exists():
            os.link(main / "references" / filename, target)


def injection_inputs(args):
    run = args.run
    roster = [item for item in read_rows(run / "roster.jsonl") if item["split"] == "test"]
    if len(roster) != 197:
        raise ValueError("expected the 197 held-out defects for RQ5")
    for arm in ("baseline", "injected"):
        directory = args.output / arm
        for name in ("controls", "references", "work"):
            (directory / name).mkdir(exist_ok=True, parents=True)
        save_rows(directory / "roster.jsonl", roster)
        for item in roster:
            for path in [run / "references" / (item["id"] + ".json"),
                         *(run / "controls" / f"{item['id']}-{variant}.json" for variant in ("f", "b"))]:
                destination = directory / path.parent.name / path.name
                if path.exists() and not destination.exists():
                    os.link(path, destination)


def injection_bounds(args):
    arms = {}
    for name, path in (("baseline", args.run), ("injected", args.injected)):
        if not (path / "generation-complete.json").exists():
            raise ValueError(f"{name} generation has not completed")
        config = read_one(path / "generation-settings.json")
        planned = config["draws"]
        roster = read_rows(path / "roster.jsonl")
        statuses = {path.stem: read_one(path) for path in (path / "generation-audit").glob("*.json")}
        outcomes = {path.stem: read_one(path) for path in (path / "jobs").glob("*.json")}
        audit = read_rows(path / "analysis/adjudication-audit.jsonl")
        by_bug = defaultdict(list)
        for row in audit:
            by_bug[row["defect"]].append(row)
        per_bug = []
        for item in roster:
            key = item["id"]
            status = statuses.get(key, {})
            if status.get("draws") != planned:
                per_bug.append(dict(id=key, status=status.get("status", item["status"])))
                continue
            candidates = by_bug[key]
            if any(row["id"] not in outcomes for row in candidates):
                raise ValueError(f"{name} candidate validation has not completed for {key}")
            known = sum(row["draw_count"] for row in candidates if row["correct"] == 1)
            plausible = sum(row["draw_count"] for row in candidates if row["status"] == "passed")
            uncertain = sum(row["draw_count"] for row in candidates if row["correct"] is None
                            and row["status"] not in {"compile_failed", "tests_failed"})
            data = dict(id=key, status="complete", correct_draws_lower=known, plausible_draws=plausible,
                        unresolved_draws=uncertain)
            for k in (1, 10):
                data[f"pass_at_{k}_lower"] = 1 - math.comb(planned - known, k) / math.comb(planned, k)
                data[f"pass_at_{k}_upper"] = 1 - math.comb(planned - known - uncertain, k) / math.comb(planned, k)
            per_bug.append(data)
        arms[name] = config, per_bug
    base, injected = arms.values()
    for key in ("roster_sha256", "model_manifest_sha256", "temperature", "top_p", "draws", "seed", "max_tokens",
                "batch_size", "long_prompt_batch_size", "max_input_tokens", "prompt_version", "top_k",
                "log_probability", "libraries"):
        if base[0][key] != injected[0][key]:
            raise ValueError(f"RQ5 comparison changed {key}")
    placement = None
    if args.placement_check:
        placement_evidence = read_one(args.placement_check)
        archived_digest = hashlib.sha256((args.run / "generation-settings.json").read_bytes()).hexdigest()
        if placement_evidence["baseline_settings_sha256"] != archived_digest:
            raise ValueError("RQ5 placement probe does not match the archived baseline")
        checks = placement_evidence["comparisons"]
        if not checks or {check["defect"] for check in checks} - {row["id"] for row in base[1]}:
            raise ValueError("RQ5 placement probe has invalid defect coverage")
        placement = dict(baseline_gpus=base[0]["gpu_visible"], injected_gpus=injected[0]["gpu_visible"],
                         injected_placement=injected[0].get("inference_placement", "balanced"),
                         probe_draws=sum(check["draws"] for check in checks),
                         identical_probe_outputs=sum(check["identical_outputs"] for check in checks),
                         baseline_implementation=base[0]["implementation_sha256"],
                         injected_implementation=injected[0]["implementation_sha256"],
                         cross_placement_sensitivity=True)
    elif base[0]["implementation_sha256"] != injected[0]["implementation_sha256"]:
        raise ValueError("RQ5 comparison changed generation implementation")
    eligible = ({row["id"] for row in base[1] if row["status"] == "complete"}
                & {row["id"] for row in injected[1] if row["status"] == "complete"})
    result = dict(matched_complete_defects=len(eligible), planned_defects=len(base[1]), draws_per_defect=base[0]["draws"])
    if placement:
        result["placement_audit"] = placement
    for name, (_, rows) in arms.items():
        selected = [row for row in rows if row["id"] in eligible]
        means = {key: sum(row[key] for row in selected) / len(selected) if selected else None
                 for key in ("pass_at_1_lower", "pass_at_1_upper", "pass_at_10_lower", "pass_at_10_upper")}
        result[name] = dict(**means, correct_draws_lower=sum(row["correct_draws_lower"] for row in selected),
                            plausible_draws=sum(row["plausible_draws"] for row in selected), by_defect=rows)
    if eligible:
        result["injected_minus_baseline_bounds"] = {
            str(k): dict(lower=result["injected"][f"pass_at_{k}_lower"] - result["baseline"][f"pass_at_{k}_upper"],
                         upper=result["injected"][f"pass_at_{k}_upper"] - result["baseline"][f"pass_at_{k}_lower"])
            for k in (1, 10)
        }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "pass-at-k-bounds.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=lambda path: Path(path).resolve())
    parser.add_argument("output", type=lambda path: Path(path).resolve())
    sub = parser.add_subparsers(dest="stage", required=True)
    manifest = sub.add_parser("manifest")
    manifest.add_argument("--split-seed", type=int, default=57)
    manifest.add_argument("--verdicts", type=Path, action="append", default=[])
    ods = sub.add_parser("ods-sources")
    ods.add_argument("--workers", type=int, default=6)
    ods.add_argument("--timeout", type=int, default=240)
    secondary = sub.add_parser("alternate")
    secondary.add_argument("--seed", type=int, default=731)
    merge = sub.add_parser("assemble")
    merge.add_argument("supplement", type=Path)
    merge.add_argument("--overflow", type=Path)
    sub.add_parser("overflow-inputs")
    sub.add_parser("injection-inputs")
    comparison = sub.add_parser("injection-bounds")
    comparison.add_argument("injected", type=Path)
    comparison.add_argument("--placement-check", type=Path)
    args = parser.parse_args()
    {"manifest": full_manifest, "ods-sources": export_external,
     "alternate": alternate, "assemble": assemble, "overflow-inputs": overflow_inputs, "injection-inputs": injection_inputs,
     "injection-bounds": injection_bounds}[args.stage](args)


if __name__ == "__main__":
    main()
