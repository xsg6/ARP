"""Generate a new, auditable candidate pool for localized benchmark repairs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

from prepare import repair_prompt
from public_pilot import digest, locate_region, measure, parse_region, read_rows, save_rows, timed


def reverse_source_patch(text):
    def reverse(line):
        if line.startswith("@@ "):
            return re.sub(r"^@@ -([0-9,]+) \+([0-9,]+) @@", r"@@ -\2 +\1 @@", line)
        if line.startswith(("--- ", "+++ ")):
            return line
        if line.startswith(("-", "+")):
            return ("+" if line.startswith("-") else "-") + line[1:]
        return line
    return "\n".join(reverse(line) for line in text.splitlines())


def trim_shared_context(region):
    original, reference = region["original"].splitlines(), region["patch"].splitlines()
    first, last = 0, 0
    while first < min(len(original), len(reference)) and original[first] == reference[first]:
        first += 1
    while last < min(len(original), len(reference)) - first and original[-1 - last] == reference[-1 - last]:
        last += 1
    old_stop = len(original) - last
    new_stop = len(reference) - last
    if not original[first:old_stop] or not reference[first:new_stop]:
        raise ValueError("This pilot requires a nonempty replacement region")
    return dict(region, start_line=region["start_line"]+first, end_line=region["end_line"]-last,
                original="\n".join(original[first:old_stop]), patch="\n".join(reference[first:new_stop]))


def build(args):
    args.output.mkdir(parents=True, exist_ok=True)
    logs = args.output / "roster-logs"
    logs.mkdir(exist_ok=True)
    roster, references = [], []
    for key in args.defects:
        project, bug = key.split("-", 1)
        metadata = args.d4j / "framework/projects" / project
        reference = (metadata / "patches" / f"{bug}.src.patch").read_text()
        region = parse_region(reverse_source_patch(reference))
        if region is None:
            raise ValueError(f"{key}: official source patch is outside the single-region pilot")
        if args.changed_line_region:
            region = trim_shared_context(region)
        with tempfile.TemporaryDirectory(dir=args.output) as directory:
            work = Path(directory)
            checkout = work / "buggy"
            code, _ = timed(["defects4j", "checkout", "-p", project, "-v", bug+"b", "-w", str(checkout)],
                            work, 240, logs / f"{key}.log", os.environ)
            if code:
                raise RuntimeError(f"{key}: checkout failed; see {logs / (key + '.log')}")
            location = locate_region(checkout, region, 90, logs, os.environ)
            if location is None:
                raise ValueError(f"{key}: cannot uniquely locate the original region")
            target, encoding, lines, first, last = location
            failure = (metadata / "trigger_tests" / bug).read_text(errors="replace")[:3000]
            relevant = metadata / "relevant_tests" / bug
            split = "dev" if project in {"Closure", "Mockito", "Time"} else "test"
            roster.append(dict(
                id=key, project=project, bug=bug, split=split, encoding=encoding,
                file=str(target.relative_to(checkout)), start_line=first+1, end_line=last,
                original="".join(lines[first:last]).rstrip("\r\n"),
                buggy_context="".join(lines[max(0, first-24):min(len(lines), last+24)]),
                failure=failure, n_tests=len(relevant.read_text().splitlines()) if relevant.exists() else 0,
            ))
            references.append(dict(id=key, reference=region["patch"], official_patch_sha256=digest(reference)))
    save_rows(args.output / "roster.jsonl", roster)
    save_rows(args.output / "references.jsonl", references)


def generate(args):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    profile = args.output / "generation-settings.json"
    settings = dict(draws=args.draws, seed=args.seed, max_tokens=args.max_tokens, temperature=.8, top_p=.95,
                    prompt_version=args.prompt_version,
                    roster_sha256=hashlib.sha256((args.output/"roster.jsonl").read_bytes()).hexdigest(),
                    model_sha256=hashlib.sha256((args.model/"download-manifest.json").read_bytes()).hexdigest())
    if profile.exists() and settings != json.loads(profile.read_text()):
        raise ValueError("Generation resumption requires the original configuration and roster")
    profile.write_text(json.dumps(settings, indent=2) + "\n")
    spool = args.output / "draws"
    spool.mkdir(exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    if torch.cuda.device_count() < 2:
        raise RuntimeError("Two visible GPUs are needed for this sharded generation pilot")
    model = AutoModelForCausalLM.from_pretrained(
        args.model, local_files_only=True, dtype="auto", device_map="balanced",
        max_memory={index: "9GiB" for index in range(torch.cuda.device_count())},
    ).eval()
    device = model.get_input_embeddings().weight.device
    all_draws, candidates = [], []
    for defect in read_rows(args.output / "roster.jsonl"):
        prompt = repair_prompt(defect)
        if args.prompt_version == "localized":
            prompt += ("\nReplace only the text shown under Region. Return one complete Java code block. "
                       "Do not include any surrounding method lines or explanation.")
        else:
            prompt += "\nReturn the entire replacement region, including unchanged context lines."
        messages = [{"role": "user", "content": prompt}]
        batch = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                              return_tensors="pt", return_dict=True).to(device)
        prompt_tokens = batch.input_ids.shape[1]
        dedup = {}
        for index in range(args.draws):
            checkpoint = spool / f"{defect['id']}-{index}.json"
            if checkpoint.exists():
                row = read_rows(checkpoint)[0]
            else:
                seed = int(digest(f"{args.seed}:{defect['id']}:{index}")[:12], 16)
                torch.manual_seed(seed)
                start = time.monotonic()
                with torch.inference_mode():
                    tokens = model.generate(**batch, do_sample=True, temperature=.8, top_p=.95,
                                            max_new_tokens=args.max_tokens, pad_token_id=tokenizer.eos_token_id)
                    generated = tokens[0, prompt_tokens:]
                    logits = model(tokens).logits[0, prompt_tokens-1:-1].float().log_softmax(-1)
                    score = logits.gather(1, generated.to(logits.device)[:, None]).mean().item()
                text = tokenizer.decode(generated, skip_special_tokens=True).strip()
                fenced = re.search(r"```(?:java)?[^\S\n]*\n(.*?)\n?```", text, re.S)
                incomplete = text.startswith("```") and fenced is None
                patch = "" if incomplete else (fenced.group(1) if fenced else text).strip()
                row = dict(defect=defect["id"], draw=index, seed=seed, prompt_sha256=digest(prompt),
                           raw=text, patch=patch, gen_score=score, generated_tokens=len(generated),
                           generation_seconds=time.monotonic()-start,
                           token_limit_hit=len(generated) == args.max_tokens,
                           parse_status="incomplete_fence" if incomplete else "parsed" if patch else "empty")
                save_rows(checkpoint, [row])
                print(f"{defect['id']} draw {index+1}/{args.draws}: {len(generated)} tokens", flush=True)
            all_draws.append(row)
            patch = row["patch"]
            if patch:
                if patch not in dedup:
                    dedup[patch] = dict(defect, id=digest(f"{defect['id']}:{patch}"), patch=patch,
                                        gen_score=row["gen_score"], source_draws=[])
                dedup[patch]["source_draws"].append(index)
        candidates.extend(dedup.values())
    save_rows(args.output / "draws.jsonl", all_draws)
    save_rows(args.output / "candidates.jsonl", candidates)


def label(args):
    references = {row["id"]: row["reference"] for row in read_rows(args.output/"references.jsonl")}
    candidates = read_rows(args.output/"candidates.jsonl")
    for name in ("jobs", "work"):
        (args.output/name).mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        measured = list(pool.map(lambda row: measure(row, args), candidates))
    for row in measured:
        reference = references[row["project"]+"-"+row["bug"]]
        same = [line.strip() for line in row["patch"].splitlines()] == [
            line.strip() for line in reference.splitlines()
        ]
        if row["status"] == "tests_failed":
            row.update(correct=0, label_basis="local_test_failure")
        elif row["passed"] and same:
            row.update(correct=1, label_basis="exact_reference_and_local_tests_passed")
        else:
            row.update(correct=None, label_basis="independent_semantic_label_unavailable")
    save_rows(args.output / "validation.jsonl", measured)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    roster = sub.add_parser("roster")
    roster.add_argument("d4j", type=Path)
    roster.add_argument("defects", nargs="+")
    roster.add_argument("--changed-line-region", action="store_true")
    generation = sub.add_parser("generate")
    generation.add_argument("model", type=Path)
    generation.add_argument("--draws", type=int, default=4)
    generation.add_argument("--seed", type=int, default=11)
    generation.add_argument("--max-tokens", type=int, default=128)
    generation.add_argument("--prompt-version", choices=["context", "localized"], default="context")
    validation = sub.add_parser("validate")
    validation.add_argument("--timeout", type=int, default=240)
    validation.add_argument("--workers", type=int, default=3)
    for command in (roster, generation, validation):
        command.add_argument("output", type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    {"roster": build, "generate": generate, "validate": label}[args.action](args)


if __name__ == "__main__":
    main()
