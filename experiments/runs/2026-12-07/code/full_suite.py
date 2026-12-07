"""Restartable generation and validation for the classic Defects4J cohort."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import textwrap
import time

from public_pilot import FAILURES, HUNK, digest, read_rows, save_rows, timed


TRANSIENT = {"checkout_timeout", "checkout_failed", "compile_timeout", "test_timeout", "test_harness_error"}
ENV = dict(os.environ, TZ="America/Los_Angeles", JAVA_TOOL_OPTIONS="-Djava.awt.headless=true")


def json_file(path, value):
    save_rows(path, [value])


def read_one(path):
    return read_rows(path)[0]


def checkout_command(executable, item, variant, work):
    return [executable, "checkout", "-p", item["project"], "-v", item["bug"] + variant, "-w", str(work)]


def bounded_test(executable, repo, logs, timeout, stats):
    code, stats["compile_seconds"] = timed([executable, "compile"], repo, timeout, logs / "compile.log", ENV)
    if code:
        return ("compile_timeout" if code == 124 else "compile_failed"), None
    code, stats["test_seconds"] = timed([executable, "test"], repo, timeout, logs / "test.log", ENV)
    failures = FAILURES.findall((logs / "test.log").read_text(errors="replace"))
    if code == 124:
        return "test_timeout", None
    if code or not failures:
        return "test_harness_error", None
    failures = int(failures[-1])
    return ("tests_failed" if failures else "passed"), failures


def reverse_hunks(text):
    """Defects4J source patches encode fixed -> buggy; emit buggy spans."""
    lines = text.splitlines()
    paths = [None, None]
    index = 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if line.startswith(("--- ", "+++ ")):
            part = int(line.startswith("+++ "))
            paths[part] = line[4:].split("\t", 1)[0].removeprefix(("a/", "b/")[part])
            continue
        match = HUNK.match(line)
        if match is None:
            continue
        if not paths[0] or paths[0] != paths[1] or Path(paths[1]).suffix != ".java":
            raise ValueError("non_java_or_non_matching_file_headers")
        fixed_count, buggy_count = int(match[2] or "1"), int(match[4] or "1")
        before, after = [], []
        while len(before) < buggy_count or len(after) < fixed_count:
            if index >= len(lines):
                raise ValueError("truncated_official_hunk")
            entry = lines[index]
            index += 1
            if entry.startswith("\\ No newline at end of file"):
                continue
            if not entry or entry[0] not in " +-":
                raise ValueError("invalid_official_hunk")
            if entry[0] in " +":
                before.append(entry[1:])
            if entry[0] in " -":
                after.append(entry[1:])
        if (len(before), len(after)) != (buggy_count, fixed_count) or before == after:
            raise ValueError("invalid_official_span")
        offset = int(match[3]) - int(buggy_count != 0)
        yield paths[1], offset, before, after


def source_file(repo, relative):
    path = (repo / relative).resolve()
    if not path.is_relative_to(repo.resolve()) or not path.is_file():
        raise ValueError("invalid_source_file")
    content, encoding = decode_source(path.read_bytes())
    return path, encoding, content.splitlines(keepends=True)


def decode_source(raw):
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def resolve_edit(repo, index, hunk):
    relative, advertised, before, after = hunk
    _, encoding, lines = source_file(repo, relative)
    stripped = [line.rstrip("\r\n") for line in lines]
    if not 0 <= advertised <= len(lines) or stripped[advertised:advertised + len(before)] != before:
        matches = [i for i, line in enumerate(stripped) if before and line == before[0]
                   and stripped[i:i + len(before)] == before]
        if len(matches) != 1:
            raise ValueError("official_hunk_does_not_match_buggy_checkout")
        advertised = matches[0]
    prefix = 0
    while prefix < min(len(before), len(after)) and before[prefix] == after[prefix]:
        prefix += 1
    before_end, after_end = len(before), len(after)
    while before_end > prefix and after_end > prefix and before[before_end - 1] == after[after_end - 1]:
        before_end -= 1
        after_end -= 1
    start, stop = advertised + prefix, advertised + before_end
    region = dict(id=str(index), file=relative, encoding=encoding, start=start, stop=stop,
                  original="\n".join(before[prefix:before_end]),
                  context="".join(lines[max(0, start - 16):min(len(lines), stop + 16)]))
    return region, "\n".join(after[prefix:after_end])


def inventory(base):
    classic_root = base / "tools/defects4j-1.2.0/framework/projects"
    modern_root = base / "tools/defects4j/framework/projects"
    with (base / "datasets/defects4j-395.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 395 or len({(row["project"], row["bug_id"]) for row in rows}) != 395:
        raise ValueError("expected the canonical 395-defect roster")
    active = {}
    for project in {row["project"] for row in rows}:
        path = modern_root / project / "active-bugs.csv"
        with path.open(newline="", encoding="utf-8") as stream:
            active[project] = {row[0]: tuple(row[1:3]) for row in list(csv.reader(stream))[1:]}
    for row in rows:
        project, bug = row["project"], row["bug_id"]
        revisions = row["buggy_revision"], row["fixed_revision"]
        modern = active[project].get(bug) == revisions
        root = modern_root if modern else classic_root
        split = row["paper_split"]
        key = f"{project}-{bug}"
        yield dict(id=key, project=project, bug=bug, split=split,
                   buggy_revision=revisions[0], fixed_revision=revisions[1], metadata=str(root / project),
                   executable="defects4j" if modern else str(base / "bin/defects4j-395"),
                   harness="2.0.1/java8" if modern else "1.2.0/java7")


def build_one(item, run, timeout):
    checkpoint = run / "roster" / (item["id"] + ".json")
    if checkpoint.exists():
        return read_one(checkpoint)
    metadata = Path(item["metadata"])
    log = run / "roster-logs" / (item["id"] + ".log")
    result = dict(item)
    try:
        raw_patch = (metadata / "patches" / f"{item['bug']}.src.patch").read_bytes()
        patch, patch_encoding = decode_source(raw_patch)
        hunks = list(reverse_hunks(patch))
        if not hunks:
            raise ValueError("no_official_source_hunk")
        with tempfile.TemporaryDirectory(dir=run / "work") as directory:
            cwd = Path(directory)
            repo = cwd / "project"
            code, elapsed = timed(checkout_command(item["executable"], item, "b", repo), cwd, timeout, log, ENV)
            result["roster_checkout_seconds"] = elapsed
            if code:
                raise ValueError("roster_checkout_timeout" if code == 124 else "roster_checkout_failed")
            edits = [resolve_edit(repo, index, hunk) for index, hunk in enumerate(hunks, 1)]
        trigger = metadata / "trigger_tests" / item["bug"]
        relevant = metadata / "relevant_tests" / item["bug"]
        result.update(status="ready", regions=[region for region, _ in edits],
                      failure=trigger.read_text(errors="replace")[:3000] if trigger.exists() else "",
                      n_tests=len(relevant.read_text(errors="replace").splitlines()) if relevant.exists() else 0,
                      patch_encoding=patch_encoding, official_patch_sha256=hashlib.sha256(raw_patch).hexdigest())
        json_file(run / "references" / (item["id"] + ".json"),
                  dict(id=item["id"], replacements=[reference for _, reference in edits]))
    except (ValueError, FileNotFoundError) as exc:
        result.update(status=str(exc) if isinstance(exc, ValueError) else "source_metadata_missing")
    json_file(checkpoint, result)
    print(item["id"], result["status"], flush=True)
    return result


def build(args):
    for folder in ("roster", "roster-logs", "work", "references"):
        (args.run / folder).mkdir(parents=True, exist_ok=True)
    items = list(inventory(args.base))
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        results = list(executor.map(lambda item: build_one(item, args.run, args.timeout), items))
    save_rows(args.run / "roster.jsonl", results)
    print(dict(Counter(row["status"] for row in results)), flush=True)


def repair_prompt(item):
    if len(item["regions"]) == 1 and item["regions"][0]["original"]:
        region = item["regions"][0]
        return ("Repair the localized buggy Java region. Return exactly one fenced Java code block containing "
                "only the replacement. Use an empty block if the region should be deleted.\n"
                f"File: {region['file']}\nContext:\n{region['context']}\n"
                f"Region:\n{region['original']}\nFailing test and diagnostic:\n{item['failure']}")
    prompt = ("Repair the localized Java defect using only the marked regions. Return exactly one JSON object "
              "whose keys are the given region numbers and whose values are Java replacement strings. "
              "Supply every region. An empty original marks an insertion point and an empty replacement deletes "
              "the original. Encode newlines within the JSON strings as \\n.\n")
    for region in item["regions"]:
        context = region["context"][:4200]
        prompt += (f"\nRegion {region['id']} in {region['file']}, original lines "
                   f"{region['start'] + 1}..{region['stop']}:\n{region['original']}\nContext:\n{context}\n")
    return prompt + "\nFailing test and diagnostic:\n" + item["failure"]


def parse_output(text, item):
    one = len(item["regions"]) == 1 and item["regions"][0]["original"]
    match = re.fullmatch(r"\s*```(?:java|json)?[^\S\n]*\n(.*?)\n?```\s*", text, re.S)
    if one:
        if not match:
            return None, "expected_complete_java_fence"
        replacements = [match[1].strip("\r\n")]
    else:
        try:
            result = json.loads(match[1] if match else text)
        except json.JSONDecodeError:
            return None, "invalid_json"
        keys = [region["id"] for region in item["regions"]]
        if not isinstance(result, dict) or result.keys() != set(keys) or any(not isinstance(v, str) for v in result.values()):
            return None, "invalid_region_map"
        replacements = [result[key].strip("\r\n") for key in keys]
    if any("\x00" in value for value in replacements):
        return None, "invalid_nul"
    if all(textwrap.dedent(value) == textwrap.dedent(region["original"])
           for value, region in zip(replacements, item["regions"], strict=True)):
        return None, "no_change"
    return replacements, "parsed"


def model_settings(args):
    from importlib.metadata import version
    settings = dict(model="Qwen/Qwen2.5-Coder-7B-Instruct", draws=args.draws, max_tokens=args.max_tokens,
                batch_size=args.batch_size, long_prompt_batch_size=args.long_prompt_batch_size,
                temperature=.8, top_p=.95, top_k=0, seed=args.seed,
                max_input_tokens=args.max_input_tokens, prompt_version="full_regions_v1", log_probability="raw_mean",
                roster_sha256=hashlib.sha256((args.run / "roster.jsonl").read_bytes()).hexdigest(),
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                model_manifest_sha256=hashlib.sha256((args.model / "download-manifest.json").read_bytes()).hexdigest(),
                adapter_sha256=hashlib.sha256(args.adapter.read_bytes()).hexdigest() if args.adapter else None,
                gpu_visible=os.environ.get("CUDA_VISIBLE_DEVICES"), max_memory_gib=args.max_memory_gib,
                libraries={name: version(name) for name in ("torch", "transformers", "accelerate")})
    if args.inference_placement != "balanced":
        settings["inference_placement"] = args.inference_placement
    return settings


def generate_batch(model, tokenizer, inputs, count, seed, limit):
    import torch

    torch.manual_seed(seed)
    eos = model.generation_config.eos_token_id
    eos_ids = {eos} if isinstance(eos, int) else set(eos or [tokenizer.eos_token_id])
    start = time.monotonic()
    with torch.inference_mode():
        output = model.generate(**inputs, do_sample=True, temperature=.8, top_p=.95, top_k=0,
                                max_new_tokens=limit, pad_token_id=tokenizer.eos_token_id,
                                num_return_sequences=count, output_logits=True, return_dict_in_generate=True)
        tokens = output.sequences[:, inputs.input_ids.shape[1]:]
        token_lists = tokens.cpu().tolist()
        likelihoods = torch.stack([logits.log_softmax(dim=-1).gather(1, tokens[:, step:step + 1].to(logits.device))
                                   for step, logits in enumerate(output.logits)], dim=1).squeeze(-1).cpu().tolist()
    seconds = time.monotonic() - start
    rows = []
    for sequence, scores in zip(token_lists, likelihoods, strict=True):
        length = next((index + 1 for index, token in enumerate(sequence) if token in eos_ids), len(sequence))
        rows.append(dict(raw=tokenizer.decode(sequence[:length], skip_special_tokens=True), generated_tokens=length,
                         stopped_on_eos=sequence[length - 1] in eos_ids, gen_score=sum(scores[:length]) / length,
                         generation_batch_seconds=seconds))
    return rows


def defect_candidates(item, draws):
    by_id = {}
    for draw in draws:
        replacements = draw.get("replacements")
        if replacements is None:
            continue
        key = digest(json.dumps([item["id"], replacements], ensure_ascii=True))
        row = by_id.setdefault(key, dict(item, id=key, defect=item["id"], replacements=replacements,
                                         gen_score=draw["gen_score"], source_draws=[]))
        row["source_draws"].append(draw["draw"])
    return [dict(row, draw_count=len(row["source_draws"])) for row in by_id.values()]


def load_generator(args):
    import torch
    from transformers import AutoConfig, AutoModelForCausalLM

    if args.inference_placement == "cuda-single":
        if torch.cuda.device_count() != 1:
            raise ValueError("single-GPU generation requires one designated GPU")
        model = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True, dtype="auto", device_map={"": 0}).eval()
        return model, torch.device("cuda:0")

    if args.inference_placement == "balanced":
        if torch.cuda.device_count() != 2:
            raise ValueError("balanced generation requires two designated GPUs")
        model = AutoModelForCausalLM.from_pretrained(
            args.model, local_files_only=True, dtype="auto", device_map="balanced",
            max_memory={index: f"{args.max_memory_gib}GiB" for index in range(2)},
        ).eval()
        if set(model.hf_device_map.values()) - {0, 1}:
            raise ValueError("decoder did not fit on the two designated GPUs")
        return model, model.get_input_embeddings().weight.device

    if args.inference_placement == "cpu":
        model = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True, dtype="auto",
                                                   device_map={"": "cpu"}).eval()
        return model, torch.device("cpu")

    if torch.cuda.device_count() != 1:
        raise ValueError("CPU weight offload requires exactly one designated GPU")
    config = AutoConfig.from_pretrained(args.model, local_files_only=True)
    if config.model_type != "qwen2" or not 0 <= args.resident_layers < config.num_hidden_layers:
        raise ValueError("invalid CUDA-resident layer count for Qwen2")
    placement = {"model.embed_tokens": 0, "model.norm": 0, "model.rotary_emb": 0, "lm_head": 0}
    placement.update({f"model.layers.{i}": 0 if i < args.resident_layers else "cpu"
                      for i in range(config.num_hidden_layers)})
    model = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True, dtype="auto",
                                               device_map=placement, offload_buffers=True).eval()
    if model.get_output_embeddings().weight.device.type != "cuda":
        raise ValueError("the output head must remain on the GPU for the adapter")
    return model, torch.device("cuda:0")


def verify_baseline(args, model, tokenizer, device, items, settings):
    reference = args.verify_baseline
    if reference is None:
        return
    before = read_one(reference / "generation-settings.json")
    keys = ("draws", "batch_size", "long_prompt_batch_size", "temperature", "top_p", "top_k", "seed",
            "max_tokens", "max_input_tokens", "prompt_version", "log_probability", "roster_sha256",
            "model_manifest_sha256", "libraries")
    changes = [key for key in keys if before.get(key) != settings.get(key)]
    if changes or before.get("adapter_sha256") is not None:
        raise ValueError(f"incompatible frozen baseline input fields: {changes}")
    if (args.run / "placement-baseline-check.json").is_file():
        return
    by_id = {item["id"]: item for item in items}
    short = []
    for path in (reference / "draws").glob("*/000.jsonl"):
        rows = read_rows(path)
        if rows and path.parent.name in by_id:
            short.append((max(item["generated_tokens"] for item in rows), path.parent.name, rows))
    if not short:
        raise ValueError("no frozen baseline batch to verify")
    comparisons = []
    for _, key, archived in sorted(short)[:2]:
        prompt = repair_prompt(by_id[key])
        if digest(prompt) != archived[0]["prompt_sha256"]:
            raise ValueError(f"prompt construction changed for {key}")
        inputs = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], tokenize=True,
                                               add_generation_prompt=True, return_tensors="pt", return_dict=True).to(device)
        measured = generate_batch(model, tokenizer, inputs, len(archived), archived[0]["batch_seed"], args.max_tokens)
        matching = [old["raw"] == new["raw"] and old["generated_tokens"] == new["generated_tokens"]
                    for old, new in zip(archived, measured, strict=True)]
        comparisons.append(dict(defect=key, draws=len(matching), identical_outputs=sum(matching),
                                max_logprob_difference=max(abs(old["gen_score"] - new["gen_score"])
                                                           for old, new in zip(archived, measured, strict=True))))
    json_file(args.run / "placement-baseline-check.json", dict(baseline_settings_sha256=hashlib.sha256(
        (reference / "generation-settings.json").read_bytes()).hexdigest(), comparisons=comparisons, fields_checked=keys))
    print("Frozen baseline placement canary:", comparisons, flush=True)


def generate(args):
    from transformers import AutoTokenizer

    if min(args.draws, args.batch_size, args.long_prompt_batch_size, args.max_tokens) < 1:
        raise ValueError("positive generation limits required")
    settings = model_settings(args)
    path = args.run / "generation-settings.json"
    if path.exists() and read_one(path) != settings:
        raise ValueError("generation resume configuration changed")
    if not path.exists():
        json_file(path, settings)
    items = read_rows(args.run / "roster.jsonl")
    for folder in ("draws", "candidate-spool", "generation-audit"):
        (args.run / folder).mkdir(exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    model, device = load_generator(args)
    print(f"Inference placement {args.inference_placement}; resident layers {args.resident_layers}; input {device}",
          flush=True)
    verify_baseline(args, model, tokenizer, device, items, settings)
    if args.adapter:
        from injection import attach
        from types import SimpleNamespace
        attach(model, SimpleNamespace(adapter=args.adapter, model=args.model, revision="local"))
    ready = [item for item in items if item["status"] == "ready"]
    # Reach the development pool first so calibration and injection can start earlier.
    ready.sort(key=lambda item: (item["split"] == "test", digest(f"{args.seed}:{item['id']}")))
    for item in ready:
        finish = args.run / "generation-audit" / (item["id"] + ".json")
        if finish.exists():
            continue
        prompt = repair_prompt(item)
        prompt_hash = digest(prompt)
        inputs = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], tokenize=True,
                                               add_generation_prompt=True, return_tensors="pt", return_dict=True)
        size = inputs.input_ids.shape[1]
        if size > args.max_input_tokens:
            json_file(finish, dict(id=item["id"], status="prompt_too_long", prompt_tokens=size, prompt_sha256=prompt_hash))
            continue
        inputs = inputs.to(device)
        spool = args.run / "draws" / item["id"]
        spool.mkdir(exist_ok=True)
        draws = []
        batch_size = min(args.batch_size, args.long_prompt_batch_size) if size > 3072 else args.batch_size
        for index in range(0, args.draws, batch_size):
            checkpoint = spool / f"{index:03}.jsonl"
            if checkpoint.exists():
                draws.extend(read_rows(checkpoint))
                continue
            seed = int(digest(f"{args.seed}:{item['id']}:{index}")[:12], 16)
            count = min(batch_size, args.draws - index)
            batch = generate_batch(model, tokenizer, inputs, count, seed, args.max_tokens)
            for offset, row in enumerate(batch):
                replacements, status = parse_output(row["raw"], item)
                row.update(defect=item["id"], draw=index + offset, batch_index=index, batch_seed=seed,
                           prompt_sha256=prompt_hash, replacements=replacements, parse_status=status,
                           prompt_tokens=size, token_limit_hit=not row["stopped_on_eos"])
            save_rows(checkpoint, batch)
            draws.extend(batch)
            # Publish accumulated unique candidates after each batch so validation can overlap inference.
            for candidate in defect_candidates(item, draws):
                candidate_path = args.run / "candidate-spool" / (candidate["id"] + ".json")
                json_file(candidate_path, candidate)
            print(item["id"], len(draws), "/", args.draws, flush=True)
        candidates = defect_candidates(item, draws)
        for candidate in candidates:
            json_file(args.run / "candidate-spool" / (candidate["id"] + ".json"), candidate)
        json_file(finish, dict(id=item["id"], status="complete", draws=len(draws), unique=len(candidates),
                               parse=dict(Counter(row["parse_status"] for row in draws))))
    json_file(args.run / "generation-complete.json", dict(ready=len(ready), draws_per_defect=args.draws))


def apply_edits(repo, item):
    by_path = defaultdict(list)
    for region, replacement in zip(item["regions"], item["replacements"], strict=True):
        by_path[region["file"]].append((region, replacement))
    changes = []
    for relative, edits in sorted(by_path.items()):
        path, encoding, lines = source_file(repo, relative)
        original = "".join(lines).encode(encoding)
        end = len(lines)
        for region, replacement in sorted(edits, key=lambda pair: (pair[0]["start"], pair[0]["stop"]), reverse=True):
            first, last = region["start"], region["stop"]
            span = "\n".join(line.rstrip("\r\n") for line in lines[first:last])
            if not 0 <= first <= last <= end or span != region["original"]:
                raise ValueError("source_span_mismatch")
            newline = "\r\n" if (lines and lines[min(first, len(lines) - 1)].endswith("\r\n")) else "\n"
            patch = replacement.splitlines()
            lines[first:last] = [line + newline for line in patch]
            end = first
        changes.append((path, original, "".join(lines).encode(encoding)))
    for path, _, patched in changes:
        path.write_bytes(patched)
    return changes


def validation_job(item, run, timeout, variant, attempt):
    control = variant is not None
    identity = item["id"] + ("-" + variant if control else "")
    checkpoint = run / ("controls" if control else "jobs") / (identity + ".json")
    log = checkpoint.parent / identity / f"attempt-{attempt:02}"
    log.mkdir(parents=True, exist_ok=True)
    stats = {}
    with tempfile.TemporaryDirectory(dir=run / "work") as directory:
        cwd = Path(directory)
        repo = cwd / "project"
        executable = item["executable"]
        code, stats["checkout_seconds"] = timed(checkout_command(executable, item, variant or "b", repo), cwd,
                                                timeout, log / "checkout.log", ENV)
        if code:
            status, failures = ("checkout_timeout" if code == 124 else "checkout_failed"), None
        else:
            try:
                start = time.monotonic()
                changes = [] if control else apply_edits(repo, item)
                stats["apply_seconds"] = time.monotonic() - start
                status, failures = bounded_test(executable, repo, log, timeout, stats)
                if status == "passed" and not control and len(changes) == 1:
                    _, before, after = changes[0]
                    (log / "before.java").write_bytes(before)
                    (log / "after.java").write_bytes(after)
            except (ValueError, OSError) as exc:
                (log / "apply.log").write_text(str(exc) + "\n", encoding="utf-8")
                status, failures = "source_span_mismatch", None
    row = dict(id=identity, defect=item.get("defect", item["id"]), project=item["project"], bug=item["bug"],
               variant=variant, harness=item["harness"], status=status, failures=failures, attempt=attempt,
               seconds=sum(stats.values()), completed=int(status in {"passed", "tests_failed"}),
               passed=int(status == "passed"), **stats)
    json_file(log / "result.json", row)
    json_file(checkpoint, row)
    print(item["project"], item["bug"], identity[:12], status, round(row["seconds"], 3), flush=True)
    return row


def validate(args):
    pool_name = "controls" if args.controls else "jobs"
    folder = args.run / pool_name
    folder.mkdir(exist_ok=True)
    with (args.run / ("." + pool_name + ".lock")).open("w") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        while True:
            if args.controls:
                items = [(item, variant) for item in read_rows(args.run / "roster.jsonl")
                         if item["status"] == "ready" for variant in ("f", "b")]
            else:
                items = [(read_one(path), None) for path in sorted((args.run / "candidate-spool").glob("*.json"))]
            pending = []
            for item, variant in items:
                identity = item["id"] + ("-" + variant if variant else "")
                checkpoint = folder / (identity + ".json")
                previous = read_one(checkpoint) if checkpoint.exists() else None
                if previous and (previous["status"] not in TRANSIENT or previous["attempt"] >= args.attempts):
                    continue
                pending.append((item, variant, 1 if previous is None else previous["attempt"] + 1))
            if pending:
                with ThreadPoolExecutor(max_workers=args.workers) as executor:
                    jobs = [executor.submit(validation_job, item, args.run, args.timeout, variant, attempt)
                            for item, variant, attempt in pending]
                    for future in as_completed(jobs):
                        future.result()
            if args.controls or not args.follow:
                break
            if (args.run / "generation-complete.json").exists() and not pending:
                missing = any(not (folder / (path.stem + ".json")).exists()
                              for path in (args.run / "candidate-spool").glob("*.json"))
                if not missing:
                    break
            if not pending:
                time.sleep(10)


def snapshot(args):
    run = args.run
    roster = [read_one(path) for path in sorted((run / "roster").glob("*.json"))]
    generation = [read_one(path) for path in sorted((run / "generation-audit").glob("*.json"))]
    controls = [read_one(path) for path in sorted((run / "controls").glob("*.json"))]
    validation = [read_one(path) for path in sorted((run / "jobs").glob("*.json"))]
    per_defect = Counter(row["defect"] for row in validation)
    candidate_counts = Counter(path.parent.name for path in (run / "draws").glob("*/*.jsonl"))
    draws = [row for path in sorted((run / "draws").glob("*/*.jsonl")) for row in read_rows(path)]
    ready = [row for row in roster if row["status"] == "ready"]
    stats = dict(expected_roster=395, observed_roster=len(roster), roster=dict(Counter(row["status"] for row in roster)),
                 ready_by_harness=dict(Counter(row["harness"] for row in ready)),
                 ready_by_project=dict(Counter(row["project"] for row in ready)),
                 generation=dict(Counter(row["status"] for row in generation)), draw_count=len(draws),
                 draw_parse=dict(Counter(row["parse_status"] for row in draws)),
                 token_limit_hits=sum(row["token_limit_hit"] for row in draws),
                 generated_defects=len(candidate_counts), validated_defects=len(per_defect),
                 candidate_count=sum(1 for _ in (run / "candidate-spool").glob("*.json")),
                 validation=dict(Counter(row["status"] for row in validation)),
                 controls=dict(Counter(f"{row['variant']}:{row['status']}" for row in controls)))
    print(json.dumps(stats, indent=2, sort_keys=True))
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "status.json").write_text(json.dumps(stats, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        safe_roster = [dict({key: value for key, value in row.items() if key not in {"failure", "regions", "metadata", "executable"}},
                            regions=len(row.get("regions", ()))) for row in roster]
        save_rows(args.output / "roster-audit.jsonl", safe_roster)
        save_rows(args.output / "generation-audit.jsonl", generation)
        save_rows(args.output / "controls.jsonl", controls)
        save_rows(args.output / "validation-outcomes.jsonl", validation)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=lambda path: Path(path).resolve())
    stages = parser.add_subparsers(dest="action", required=True)
    roster = stages.add_parser("roster")
    roster.add_argument("base", type=lambda path: Path(path).resolve())
    roster.add_argument("--workers", type=int, default=12)
    roster.add_argument("--timeout", type=int, default=240)
    generation = stages.add_parser("generate")
    generation.add_argument("model", type=Path)
    generation.add_argument("--draws", type=int, default=50)
    generation.add_argument("--max-tokens", type=int, default=512)
    generation.add_argument("--max-input-tokens", type=int, default=3072)
    generation.add_argument("--max-memory-gib", type=int, default=9)
    generation.add_argument("--batch-size", type=int, default=5)
    generation.add_argument("--long-prompt-batch-size", type=int, default=2)
    generation.add_argument("--seed", type=int, default=11)
    generation.add_argument("--adapter", type=Path)
    generation.add_argument("--inference-placement", choices=("balanced", "cuda-offload", "cuda-single", "cpu"), default="balanced")
    generation.add_argument("--resident-layers", type=int, default=4)
    generation.add_argument("--verify-baseline", type=Path)
    validation = stages.add_parser("validate")
    validation.add_argument("--workers", type=int, default=12)
    validation.add_argument("--timeout", type=int, default=600)
    validation.add_argument("--attempts", type=int, default=2)
    validation.add_argument("--controls", action="store_true")
    validation.add_argument("--follow", action="store_true")
    report = stages.add_parser("snapshot")
    report.add_argument("--output", type=Path)
    args = parser.parse_args()
    {"roster": build, "generate": generate, "validate": validate, "snapshot": snapshot}[args.action](args)


if __name__ == "__main__":
    main()
