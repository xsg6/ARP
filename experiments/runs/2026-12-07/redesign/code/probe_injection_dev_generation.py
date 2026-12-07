"""Sample an identical development-only prompt in three RQ5 ablation arms."""

import argparse
import hashlib
from importlib.metadata import version
from pathlib import Path
import time

from full_suite import json_file, parse_output, read_rows, repair_prompt, save_rows
from injection import make_adapter


ARMS = ("base", "normalization_only", "learned_prototype")


def select_cases(roster, manifest, tokenizer, per_format, max_prompt):
    calibration = {(row["project"], str(row["bug"])) for row in read_rows(manifest) if row["split"] == "cal"}
    groups = {"java": [], "json": []}
    for item in sorted(read_rows(roster), key=lambda row: row["id"]):
        if (item["split"] != "development" or item["status"] != "ready" or
                (item["project"], str(item["bug"])) not in calibration):
            continue
        regions = item["regions"]
        format_name = "java" if len(regions) == 1 and regions[0]["original"] else "json"
        prompt = repair_prompt(item)
        tokens = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], tokenize=True,
                                               add_generation_prompt=True, return_dict=True)["input_ids"]
        if len(tokens) <= max_prompt:
            groups[format_name].append((item, prompt, tokens, format_name))
    selected = [sorted(group, key=lambda case: (len(case[2]), case[0]["id"]))[:per_format] for group in groups.values()]
    if any(len(group) != per_format for group in selected):
        eligible = {key: len(group) for key, group in groups.items()}
        raise ValueError(f"Expected {per_format} calibration defects per format; eligible counts: {eligible}")
    return [case for pair in zip(*selected, strict=True) for case in pair]


def matching_sampler(seed):
    import torch
    from transformers import LogitsProcessor, TemperatureLogitsWarper, TopPLogitsWarper

    class CommonUniform(LogitsProcessor):
        def __init__(self):
            self.rng = torch.Generator(device="cpu").manual_seed(seed)
            self.temperature = TemperatureLogitsWarper(0.8)
            self.top_p = TopPLogitsWarper(0.95)

        def __call__(self, input_ids, scores):
            warped = self.top_p(input_ids, self.temperature(input_ids, scores.float()))
            cumulative = warped.softmax(dim=-1).cumsum(dim=-1)
            cumulative[:, -1] = 1.0
            quantile = torch.rand((), generator=self.rng).expand(len(scores), 1).contiguous()
            chosen = torch.searchsorted(cumulative, quantile, right=True)
            return torch.full_like(scores, -float("inf")).scatter_(1, chosen, 0.0)

    return CommonUniform()


def generation(model, adapter, prototype, tokenizer, case, limit, seed):
    import torch

    item, prompt, prompt_ids, format_name = case
    case_seed = int(hashlib.sha256(f"{seed}:{item['id']}".encode()).hexdigest()[:12], 16)
    tokens = torch.tensor([prompt_ids] * len(ARMS))
    zero = torch.zeros_like(prototype)

    def arm_hook(module, args):
        baseline, norm, learned = args[0].chunk(len(ARMS), dim=0)
        return (torch.cat((baseline, adapter.inject(norm, zero), adapter.inject(learned, prototype))), *args[1:])

    hook = model.get_output_embeddings().register_forward_pre_hook(arm_hook)
    start = time.monotonic()
    try:
        with torch.inference_mode():
            sequences = model.generate(input_ids=tokens, attention_mask=torch.ones_like(tokens),
                                       do_sample=False, logits_processor=[matching_sampler(case_seed)],
                                       temperature=None, top_p=None, top_k=None, max_new_tokens=limit,
                                       pad_token_id=tokenizer.eos_token_id, use_cache=True)
    finally:
        hook.remove()
    seconds = time.monotonic() - start
    eos = model.generation_config.eos_token_id
    ends = {eos} if isinstance(eos, int) else set(eos or [tokenizer.eos_token_id])
    results = []
    for arm, sequence in zip(ARMS, sequences[:, len(prompt_ids):].tolist(), strict=True):
        length = next((i + 1 for i, token in enumerate(sequence) if token in ends), len(sequence))
        generated = sequence[:length]
        raw = tokenizer.decode(generated, skip_special_tokens=True)
        replacements, status = parse_output(raw, item)
        results.append(dict(defect=item["id"], split="cal", output_format=format_name, arm=arm,
                            seed=case_seed, prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                            prompt_tokens=len(prompt_ids), token_ids=generated, raw=raw, parse_status=status,
                            stopped_on_eos=generated[-1] in ends, replacements=replacements, batch_seconds=seconds))
    return results


def digest(path):
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def run(args):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(args.threads)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    cases = select_cases(args.roster, args.manifest, tokenizer, args.cases_per_format, args.max_prompt_tokens)
    settings = dict(scope="Calibration-defect free-generation diagnostic, one draw per arm per defect",
                    sampling="Same uniform draw per token across three arms after temperature and nucleus filtering",
                    selection="Shortest eligible calibration prompts per output format, sorted by prompt token count then defect ID",
                    cases=[dict(defect=item["id"], prompt_tokens=len(ids), output_format=fmt) for item, _, ids, fmt in cases],
                    device="cpu", dtype=args.dtype, threads=args.threads, seed=args.seed, max_new_tokens=args.max_new_tokens,
                    max_prompt_tokens=args.max_prompt_tokens, temperature=0.8, top_p=0.95, arms=list(ARMS),
                    model=str(args.model), model_manifest_sha256=digest(args.model / "download-manifest.json"),
                    adapter_sha256=digest(args.adapter), roster_sha256=digest(args.roster), manifest_sha256=digest(args.manifest),
                    implementation_sha256=digest(Path(__file__)),
                    libraries={name: version(name) for name in ("torch", "transformers", "accelerate")})
    args.output.mkdir(parents=True, exist_ok=True)
    settings_path = args.output / "settings.json"
    if settings_path.exists():
        from json import loads
        if loads(settings_path.read_text()) != settings:
            raise ValueError("Resume settings differ from the original generation probe")
    else:
        json_file(settings_path, settings)
    print(settings["cases"], flush=True)
    checkpoint = torch.load(args.adapter, map_location="cpu", weights_only=True)
    if (str(checkpoint["model"]), checkpoint["revision"]) != (str(args.model), "local"):
        raise ValueError("The adapter checkpoint belongs to another decoder")
    adapter = make_adapter(*checkpoint["dims"]).eval()
    adapter.load_state_dict(checkpoint["state"])
    model = AutoModelForCausalLM.from_pretrained(args.model, local_files_only=True, dtype=getattr(torch, args.dtype),
                                               device_map={"": "cpu"}).eval()
    for case in cases:
        path = args.output / (case[0]["id"] + ".jsonl")
        if path.exists():
            continue
        results = generation(model, adapter, checkpoint["z"], tokenizer, case, args.max_new_tokens, args.seed)
        save_rows(path, results)
        print(case[0]["id"], [(r["arm"], r["parse_status"], len(r["token_ids"])) for r in results], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "adapter", "roster", "manifest", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--cases-per-format", type=int, default=2)
    parser.add_argument("--max-prompt-tokens", type=int, default=1536)
    parser.add_argument("--max-new-tokens", type=int, default=64)
    parser.add_argument("--threads", type=int, default=8)
    parser.add_argument("--dtype", choices=("float32", "bfloat16"), default="float32")
    parser.add_argument("--seed", type=int, default=57)
    args = parser.parse_args()
    if min(args.cases_per_format, args.max_prompt_tokens, args.max_new_tokens, args.threads) < 1:
        parser.error("Case count, token limits, and threads must be positive")
    run(args)
