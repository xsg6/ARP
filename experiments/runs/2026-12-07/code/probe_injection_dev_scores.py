"""Compare three adapter interventions on untouched development calibration targets.

Run ``python probe_injection_dev_scores.py MANIFEST LOCAL_MODEL ADAPTER OUTPUT``.
The frozen BF16 CPU backbone executes once per case. The unedited states,
zero-prototype adapter states and frozen-prototype adapter states are projected
separately through the same language-model head. This is teacher-forced target
scoring, so it does not estimate free-generation parse rates or pass@k.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import time


FORMATS = ("json", "java")


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def target_format(text):
    if re.fullmatch(r"\s*```java[^\S\n]*\n.*?\n?```\s*", text, re.S):
        return "java"
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict) and parsed and all(isinstance(value, str) for value in parsed.values()):
        return "json"
    return None


def choose_cases(path, limit, seed):
    groups = {kind: defaultdict(list) for kind in FORMATS}
    unsupported = 0
    with path.open(encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            if row["split"] != "cal" or row["correct"] != 1 or row["passed"] != 1:
                continue
            target, prompt = row["generation_target"], row["prompt"]
            kind = target_format(target)
            if kind is None or not prompt:
                unsupported += 1
                continue
            key = str(row["project"]), str(row["bug"])
            groups[kind][key].append(row)

    def stable_order(*values):
        data = json.dumps((seed, *values), separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(data.encode()).hexdigest()

    candidates = {kind: sorted(choices, key=lambda key: stable_order(kind, *key)) for kind, choices in groups.items()}
    format_order = sorted(FORMATS, key=lambda kind: len(candidates[kind]))
    taken, cases = set(), []
    while len(cases) < limit:
        count = len(cases)
        for kind in format_order:
            key = next((choice for choice in candidates[kind] if choice not in taken), None)
            if key is None:
                continue
            case = min(groups[kind][key], key=lambda row: stable_order(kind, row["id"]))
            cases.append((kind, case))
            taken.add(key)
            if len(cases) == limit:
                break
        if len(cases) == count:
            break
    if not cases:
        raise ValueError("No calibration candidates have a known correct label and an eligible generation target.")
    coverage = {kind: dict(defects=len(groups[kind]), candidates=sum(map(len, groups[kind].values()))) for kind in FORMATS}
    return cases, coverage, unsupported


def tokenize_case(tokenizer, case):
    message = [{"role": "user", "content": case["prompt"]}]
    prompt = tokenizer.apply_chat_template(message, tokenize=False, add_generation_prompt=True)
    prefix = tokenizer.encode(prompt, add_special_tokens=False)
    target = tokenizer.encode(case["generation_target"], add_special_tokens=False) + [tokenizer.eos_token_id]
    if not prefix or not target or tokenizer.eos_token_id is None:
        raise ValueError(f"Missing prompt, target or configured EOS for {case['id']}")
    return prefix, target


def score_tokens(head, hidden, target, eos, chunk_tokens):
    import torch

    log_probabilities = []
    for start in range(0, len(target), chunk_tokens):
        stop = min(start + chunk_tokens, len(target))
        logits = head(hidden[start:stop]).float()
        normalizer = logits.logsumexp(dim=1)
        ids = torch.tensor(target[start:stop], dtype=torch.long)
        log_probabilities.extend((logits.gather(1, ids[:, None]).squeeze(1) - normalizer).tolist())
        if start == 0:
            first_eos = float(logits[0, eos] - normalizer[0])
    values = [*log_probabilities, first_eos]
    if not all(map(math.isfinite, values)):
        raise ValueError("The frozen head produced nonfinite token log probabilities.")
    return dict(mean_target_token_log_p=sum(log_probabilities) / len(log_probabilities),
                mean_non_eos_target_token_log_p=(sum(log_probabilities[:-1]) / (len(target) - 1) if len(target) > 1 else None),
                first_target_token_log_p=log_probabilities[0], first_target_token_p=math.exp(log_probabilities[0]),
                eos_at_target_end_log_p=log_probabilities[-1], eos_at_target_end_p=math.exp(log_probabilities[-1]),
                eos_at_first_step_p=math.exp(first_eos))


def evaluate_case(model, adapter, prototype, prefix, target, eos, chunk_tokens):
    import torch

    started = time.monotonic()
    ids = torch.tensor([prefix + target], dtype=torch.long)
    with torch.inference_mode():
        hidden = model.base_model(input_ids=ids, use_cache=False).last_hidden_state[0, len(prefix)-1:-1]
        if hidden.shape[0] != len(target):
            raise ValueError("Target tokens do not match the causal hidden-state slice.")
        norm_only = adapter.inject(hidden, torch.zeros_like(prototype))
        learned = adapter.inject(hidden, prototype)
        baseline = hidden.float()
        baseline_norm = max(float(torch.linalg.vector_norm(baseline)), 1e-12)
        head = model.get_output_embeddings()
        results = {}
        for name, states in (("no_hook", hidden), ("zero_z", norm_only), ("frozen_z", learned)):
            results[name] = score_tokens(head, states, target, eos, chunk_tokens)
            results[name]["hidden_delta_over_no_hook_l2"] = float(torch.linalg.vector_norm(states.float() - baseline)) / baseline_norm
        gate = adapter.gate(torch.cat([hidden.to(prototype.dtype), prototype.expand_as(hidden)], dim=-1)).sigmoid()
        ratios = dict(pre_layer_norm_gate_times_z_over_no_hook_l2=float(torch.linalg.vector_norm(gate * prototype)) / baseline_norm,
                      frozen_z_minus_zero_z_over_no_hook_l2=float(torch.linalg.vector_norm(learned.float() - norm_only.float())) / baseline_norm)
    return dict(arms=results, **ratios, elapsed_seconds=time.monotonic() - started)


def run(args):
    if args.output.exists():
        raise FileExistsError(args.output)
    cases, coverage, unsupported = choose_cases(args.manifest, args.max_defects, args.sample_seed)
    report = dict(
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        scope="calibration split only; passed and independently labeled correct candidates",
        sample_rule="At most one candidate per defect; alternate JSON and Java starting from the rarer format; order defects and candidates by SHA256 keyed with the sample seed.",
        sample_seed=args.sample_seed, requested_defects=args.max_defects, eligible_calibration=coverage,
        unsupported_calibration_candidates=unsupported, manifest_sha256=sha256(args.manifest),
        plan_only=args.plan_only, cases=[dict(id=row["id"], project=row["project"], bug=row["bug"], format=kind,
                                             prompt_sha256=hashlib.sha256(row["prompt"].encode()).hexdigest(),
                                             target_sha256=hashlib.sha256(row["generation_target"].encode()).hexdigest())
                                        for kind, row in cases],
    )
    if not args.plan_only:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        from injection import make_adapter

        torch.set_num_threads(args.threads)
        checkpoint = torch.load(args.adapter, map_location="cpu", weights_only=True)
        if args.model.resolve() != Path(checkpoint["model"]).resolve() or checkpoint["revision"] != args.revision:
            raise ValueError("The requested model and revision do not match the frozen adapter.")
        tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True, revision=args.revision)
        encoded = [tokenize_case(tokenizer, row) for _, row in cases]
        model = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.bfloat16, low_cpu_mem_usage=True,
                                                     local_files_only=True, revision=args.revision).eval()
        adapter = make_adapter(*checkpoint["dims"]).eval()
        adapter.load_state_dict(checkpoint["state"])
        prototype = checkpoint["z"]
        if prototype.dtype != torch.float32 or prototype.shape != (model.config.hidden_size,):
            raise ValueError("The frozen prototype must match the backbone width and adapter working dtype.")
        model_manifest = args.model / "download-manifest.json"
        report.update(model_path=str(args.model.resolve()), model_revision=args.revision, device="cpu", dtype="bfloat16",
                      adapter_sha256=sha256(args.adapter), model_manifest_sha256=sha256(model_manifest) if model_manifest.is_file() else None,
                      backbone_passes_per_case=1, torch_threads=args.threads, logit_chunk_tokens=args.logit_chunk_tokens,
                      eos_token_id=tokenizer.eos_token_id,
                      definition="EOS is measured after conditioning on the entire recorded target; all log probabilities use the natural log and include that EOS unless specified.")
        for result, (prefix, target) in zip(report["cases"], encoded, strict=True):
            result.update(prompt_tokens=len(prefix), target_tokens_including_eos=len(target), first_target_token_id=target[0],
                          **evaluate_case(model, adapter, prototype, prefix, target, tokenizer.eos_token_id, args.logit_chunk_tokens))
            print(f"Completed {result['project']}-{result['bug']} ({result['format']}).", flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2)
        target.write("\n")
    print(f"Recorded {len(cases)} distinct calibration defects in {args.output}.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("model", type=Path)
    parser.add_argument("adapter", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", default="local")
    parser.add_argument("--max-defects", type=int, default=4)
    parser.add_argument("--sample-seed", type=int, default=57)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--logit-chunk-tokens", type=int, default=16)
    parser.add_argument("--plan-only", action="store_true", help="Write the deterministic sample without loading the model")
    args = parser.parse_args()
    if min(args.max_defects, args.threads, args.logit_chunk_tokens) < 1:
        parser.error("Defect, thread and chunk limits must be positive.")
    run(args)
