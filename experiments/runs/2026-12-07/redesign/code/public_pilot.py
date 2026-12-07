"""Import and time a small, reproducible external Defects4J candidate pool."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
from urllib.parse import quote
from urllib.request import urlopen


PROJECTS = {"Closure": "dev", "Time": "dev", "Chart": "test", "Lang": "test", "Math": "test"}
CORPUS_REV = "7edb0083a4e54d769c789300aa0a28def694c057"
CORPUS_REPO = "claudeyj/patch_correctness"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
FAILURES = re.compile(r"^Failing tests:\s*(\d+)\s*$", re.M)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def read_rows(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def save_rows(path, rows):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    tmp.replace(path)


def parse_region(text):
    lines = text.splitlines()
    hunks = [(i, HUNK.match(line)) for i, line in enumerate(lines) if HUNK.match(line)]
    headers = [line for line in lines if line.startswith(("--- ", "+++ "))]
    if len(hunks) != 1 or len(headers) != 2:
        return None
    before = headers[0][4:].split("\t")[0].strip().lstrip("/").removeprefix("a/")
    after = headers[1][4:].split("\t")[0].strip().lstrip("/").removeprefix("b/")
    paired_files = re.fullmatch(r"buggy\d*\.java", Path(before).name) and re.fullmatch(
        r"tool-patch\d*\.java", Path(after).name
    )
    if not paired_files and (before != after or Path(before).suffix != ".java" or ".." in Path(before).parts):
        return None
    index, match = hunks[0]
    start = int(match[1])
    old_count = int(match[2] or "1")
    new_count = int(match[4] or "1")
    original, patched = [], []
    for line in lines[index + 1 :]:
        if not line or line[0] not in " +-":
            continue
        if len(original) == old_count and len(patched) == new_count:
            break
        if line[0] in " -":
            original.append(line[1:])
        if line[0] in " +":
            patched.append(line[1:])
    if start < 1 or old_count < 1 or len(original) != old_count or len(patched) != new_count:
        return None
    original, patched = "\n".join(original), "\n".join(patched)
    if not patched.strip() or not original.strip() or original == patched:
        return None
    return dict(file="" if paired_files else before, start_line=start, end_line=start + old_count - 1,
                original=original, patch=patched)


def download_patch(root, item):
    relative = item["path"]
    cache = root / "blobs" / item["sha"]
    if cache.exists():
        return cache.read_text(encoding="utf-8")
    git_path = quote("ASE_Patches/" + relative)
    sources = (
        f"https://cdn.jsdelivr.net/gh/{CORPUS_REPO}@{CORPUS_REV}/{git_path}",
        f"https://raw.githubusercontent.com/{CORPUS_REPO}/{CORPUS_REV}/{git_path}",
    )
    for url in sources:
        try:
            with urlopen(url, timeout=8) as response:
                data = response.read()
            blob = f"blob {len(data)}\0".encode() + data
            if hashlib.sha1(blob).hexdigest() != item["sha"]:
                continue
            text = data.decode("utf-8")
            cache.write_text(text, encoding="utf-8")
            return text
        except (OSError, UnicodeDecodeError):
            continue
    return None


def select(args):
    args.output.mkdir(parents=True, exist_ok=True)
    with args.roster.open(encoding="utf-8") as stream:
        classic = {(row["project"], row["bug_id"]) for row in csv.DictReader(stream)}
    tree = json.loads((args.source / "tree.json").read_text())
    if tree.get("truncated"):
        raise ValueError("ASE patch tree was truncated")
    (args.source / "blobs").mkdir(exist_ok=True)
    available = defaultdict(lambda: {0: [], 1: []})
    for item in tree["tree"]:
        parts = item["path"].split("/")
        if len(parts) < 6 or parts[-1] != "src.patch" or parts[1] not in {"Dcorrect", "Doverfitting"}:
            continue
        _, label, tool, project, bug, *_ = parts
        if project in PROJECTS and (project, bug) in classic and item.get("size", 0) <= 12000:
            available[project, bug][int(label == "Dcorrect")].append(dict(item, tool=tool))
    jobs = []
    for project in PROJECTS:
        ids = [bug for name, bug in available if name == project and all(available[name, bug].values())]
        ids.sort(key=lambda bug: digest(f"{args.seed}:{project}:{bug}"))
        for bug in ids[:args.bugs_per_project + 3]:
            for label, items in available[project, bug].items():
                items.sort(key=lambda item: digest(f"{args.seed}:{item['path']}"))
                jobs.extend((project, bug, label, item) for item in items[:args.per_label + 2])
    pool, excluded = defaultdict(dict), []
    with ThreadPoolExecutor(max_workers=16) as executor:
        for (project, bug, label, item), text in zip(
            jobs, executor.map(lambda job: download_patch(args.source, job[-1]), jobs), strict=True
        ):
            source_id = item["path"]
            region = parse_region(text) if text is not None else None
            if region is None:
                excluded.append(dict(source_id=source_id, reason="unsupported_diff" if text else "patch_unavailable"))
                continue
            key = digest(json.dumps([project, bug, region], sort_keys=True))
            entry = pool[project, bug].setdefault(key, dict(
                **region, id=key, project=project, bug=bug, source_ids=[], source_tools=[],
                labels=[], patch_sha256=digest(text),
            ))
            entry["source_ids"].append(source_id)
            entry["source_tools"].append(item["tool"])
            entry["labels"].append(label)
    selected, roster = [], []
    for project, role in PROJECTS.items():
        groups = []
        for (name, bug), by_id in pool.items():
            if name != project:
                continue
            per_label = {0: [], 1: []}
            for entry in by_id.values():
                labels = set(entry.pop("labels"))
                if len(labels) == 1:
                    per_label[labels.pop()].append(entry)
                else:
                    excluded.append(dict(source_ids=entry["source_ids"], reason="conflicting_labels"))
            if all(per_label.values()):
                groups.append((bug, per_label))
        groups.sort(key=lambda pair: digest(f"{args.seed}:{project}:{pair[0]}"))
        for index, (bug, groups_by_label) in enumerate(groups[:args.bugs_per_project]):
            split = "test" if role == "test" else ("cal" if index == 0 else "train")
            candidates = []
            for label, entries in groups_by_label.items():
                entries.sort(key=lambda entry: digest(f"{args.seed}:{entry['id']}"))
                candidates.extend(dict(entry, external_correct=label) for entry in entries[:args.per_label])
            candidates.sort(key=lambda entry: digest(f"{args.seed}:order:{entry['id']}"))
            roster.append(dict(project=project, bug=bug, split=split))
            relevant = args.d4j_root / "framework" / "projects" / project / "relevant_tests" / bug
            test_count = len(relevant.read_text().splitlines()) if relevant.exists() else 0
            for order, entry in enumerate(candidates):
                selected.append(dict(entry, split=split, n_tests=test_count, gen_score=-order))
    save_rows(args.output / "candidates.jsonl", selected)
    save_rows(args.output / "roster.jsonl", roster)
    save_rows(args.output / "selection_excluded.jsonl", excluded)
    print(f"Selected {len(selected)} candidates across {len(roster)} defects", flush=True)
    if {row["split"] for row in selected} != {"train", "cal", "test"}:
        raise ValueError("public selection did not produce three disjoint splits")


def timed(command, cwd, limit, log, env):
    start = time.monotonic()
    with log.open("wb") as output:
        with subprocess.Popen(command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                              env=env, start_new_session=True) as process:
            try:
                status = process.wait(timeout=limit)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                status = 124
    return status, time.monotonic() - start


def locate_region(checkout, candidate, limit, logdir, env):
    if candidate["file"]:
        files = [checkout / candidate["file"]]
    else:
        code, _ = timed(["defects4j", "export", "-p", "dir.src.classes"], checkout,
                        limit, logdir / "source-root.log", env)
        if code:
            return None
        roots = (logdir / "source-root.log").read_text(errors="replace").splitlines()
        source = (checkout / roots[-1].strip()).resolve()
        if not source.is_relative_to(checkout) or not source.is_dir():
            return None
        files = list(source.rglob("*.java"))
    hunk = candidate["original"].split()
    length = candidate["end_line"] - candidate["start_line"] + 1
    matches = []
    for file in files:
        target = file.resolve()
        if not target.is_relative_to(checkout) or not target.is_file():
            continue
        raw = target.read_bytes()
        try:
            content = raw.decode("utf-8")
            encoding = "utf-8"
        except UnicodeDecodeError:
            content = raw.decode("latin-1")
            encoding = "latin-1"
        if hunk[0] not in content:
            continue
        lines = content.splitlines(keepends=True)
        expected_start = candidate["start_line"] - 1
        expected_stop = expected_start + length
        if candidate["file"] and expected_stop <= len(lines):
            if "".join(lines[expected_start:expected_stop]).split() == hunk:
                return target, encoding, lines, expected_start, expected_stop
        for first, line in enumerate(lines):
            last = first + length
            if last > len(lines) or hunk[0] not in line:
                continue
            if "".join(lines[first:last]).split() == hunk:
                matches.append((target, encoding, lines, first, last))
    return matches[0] if len(matches) == 1 else None


def measure(candidate, args):
    identity = candidate["id"]
    checkpoint = args.output / "jobs" / f"{identity}.json"
    if checkpoint.exists():
        return read_rows(checkpoint)[0]
    logdir = args.output / "jobs" / identity
    logdir.mkdir(exist_ok=True)
    env = dict(os.environ, TZ="America/Los_Angeles", JAVA_TOOL_OPTIONS="-Djava.awt.headless=true")
    timing, status, failures = {}, "checkout_failed", None
    start = time.monotonic()
    with tempfile.TemporaryDirectory(dir=args.output / "work") as directory:
        cwd = Path(directory)
        checkout = cwd / "src"
        code, timing["checkout_seconds"] = timed(
            ["defects4j", "checkout", "-p", candidate["project"],
             "-v", candidate["bug"] + "b", "-w", str(checkout)],
            cwd, args.timeout, logdir / "checkout.log", env,
        )
        if code == 0:
            status = "source_span_mismatch"
            apply_start = time.monotonic()
            location = locate_region(checkout, candidate, args.timeout, logdir, env)
            if location is not None:
                target, encoding, lines, first, last = location
                candidate = dict(candidate, resolved_file=str(target.relative_to(checkout)),
                                 resolved_start_line=first + 1, resolved_end_line=last)
                newline = "\r\n" if lines[first].endswith("\r\n") else "\n"
                changed = candidate["patch"].replace("\n", newline) + newline
                target.write_bytes(("".join(lines[:first]) + changed + "".join(lines[last:])).encode(encoding))
                timing["apply_seconds"] = time.monotonic() - apply_start
                code, timing["compile_seconds"] = timed(["defects4j", "compile"], checkout,
                                                         args.timeout, logdir / "compile.log", env)
                status = "compile_timeout" if code == 124 else "compile_failed"
                if code == 0:
                    code, timing["test_seconds"] = timed(["defects4j", "test"], checkout,
                                                          args.timeout, logdir / "test.log", env)
                    found = FAILURES.findall((logdir / "test.log").read_text(errors="replace"))
                    failures = int(found[-1]) if found else None
                    status = ("test_timeout" if code == 124 else "test_harness_error"
                              if code != 0 or failures is None else "passed"
                              if failures == 0 else "tests_failed")
        elif code == 124:
            status = "checkout_timeout"
    wall = time.monotonic() - start
    row = dict(candidate, status=status, failures=failures, wall_seconds=wall, **timing,
               seconds=sum(timing.values()), completed=int(status in {"passed", "tests_failed"}),
               passed=int(status == "passed"))
    save_rows(checkpoint, [row])
    print(f"{candidate['project']}-{candidate['bug']} {identity[:9]} {status} {wall:.2f}s", flush=True)
    return row


def validate(args):
    (args.output / "jobs").mkdir(exist_ok=True)
    (args.output / "work").mkdir(exist_ok=True)
    with (args.output / ".validation.lock").open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        selected = read_rows(args.output / "candidates.jsonl")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            rows = list(pool.map(lambda row: measure(row, args), selected))
        save_rows(args.output / "validation.jsonl", rows)
        consolidate(args.output, rows)


def consolidate(directory, rows=None):
    if rows is None:
        rows = read_rows(directory / "validation.jsonl")
    adjudicated = [
        dict(row, correct=row["external_correct"])
        for row in rows
        if row["status"] in {"passed", "tests_failed"} and (row["passed"] or not row["external_correct"])
    ]
    groups = defaultdict(set)
    for row in adjudicated:
        if row["split"] != "test":
            groups[row["project"], row["bug"]].add(row["correct"])
    qualified = [key for key, labels in groups.items() if labels == {0, 1}]
    if len(qualified) < 2:
        raise ValueError("Need two development defects with both labels after local validation")
    original_cal = {
        (row["project"], row["bug"]) for row in adjudicated if row["split"] == "cal"
    }
    eligible_cal = [key for key in qualified if key in original_cal]
    calibration = set(eligible_cal[: len(qualified) - 1] or qualified[:1])
    roster = read_rows(directory / "roster.jsonl")
    for row in roster + adjudicated:
        if row["split"] != "test":
            row["split"] = "cal" if (row["project"], row["bug"]) in calibration else "train"
    save_rows(directory / "evaluation_roster.jsonl", roster)
    save_rows(directory / "evaluation_manifest.jsonl", adjudicated)
    print(f"Validated {len(rows)} candidates, {len(adjudicated)} have eligible external labels "
          f"and local outcomes; {sum(row['passed'] for row in adjudicated)} passed", flush=True)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="stage", required=True)
    selection = sub.add_parser("select")
    selection.add_argument("source", type=Path)
    selection.add_argument("roster", type=Path)
    selection.add_argument("d4j_root", type=Path)
    selection.add_argument("output", type=Path)
    selection.add_argument("--seed", type=int, default=57)
    selection.add_argument("--bugs-per-project", type=int, default=3)
    selection.add_argument("--per-label", type=int, default=2)
    validation = sub.add_parser("validate")
    validation.add_argument("output", type=lambda value: Path(value).resolve())
    validation.add_argument("--workers", type=int, default=4)
    validation.add_argument("--timeout", type=int, default=240)
    merge = sub.add_parser("consolidate")
    merge.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.stage == "consolidate":
        consolidate(args.output)
    else:
        (select if args.stage == "select" else validate)(args)


if __name__ == "__main__":
    main()
