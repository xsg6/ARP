"""Diagnose normalization and prototype effects on a fixed, archived continuation."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from full_suite import read_rows, repair_prompt
from injection import make_adapter


def embedded_maps(draws, region_ids):
    decoder = json.JSONDecoder()
    diagnostics = []
    for row in draws:
        if row["parse_status"] != "invalid_json":
            continue
        raw = row["raw"]
        maps = []
        for start, character in enumerate(raw):
            if character != "{":
                continue
            try:
                value, _ = decoder.raw_decode(raw[start:])
            except ValueError:
                continue
            if isinstance(value, dict):
                maps.append(value)
        diagnostics.append(dict(draw=row["draw"], ended_with_eos=row["stopped_on_eos"],
                                contains_complete_json_object=bool(maps),
                                contains_complete_region_map=any(value.keys() == region_ids and
                                    all(isinstance(v, str) for v in value.values()) for value in maps)))
    return diagnostics


def evaluate(model_path, adapter_path, prompt, continuation, threads):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    torch.set_num_threads(threads)
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    model = AutoModelForCausalLM.from_pretrained(model_path, local_files_only=True, dtype="auto",
                                               device_map={"": "cpu"}).eval()
    prompt_ids = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], tokenize=True,
                                              add_generation_prompt=True, return_dict=True)["input_ids"]
    target_ids = tokenizer.encode(continuation, add_special_tokens=False) + [tokenizer.eos_token_id]
    checkpoint = torch.load(adapter_path, map_location="cpu", weights_only=True)
    adapter = make_adapter(*checkpoint["dims"]).eval()
    adapter.load_state_dict(checkpoint["state"])
    z = checkpoint["z"]
    with torch.inference_mode():
        hidden = model.base_model(input_ids=torch.tensor([prompt_ids + target_ids]),
                                  use_cache=False).last_hidden_state[:, len(prompt_ids)-1:-1]
        norm_only = adapter.inject(hidden, torch.zeros_like(z))
        learned = adapter.inject(hidden, z)
        head = model.get_output_embeddings()
        target = torch.tensor(target_ids)[None, :, None]
        base_logits = head(hidden).float()
        baseline_argmax = base_logits.argmax(dim=-1)
        result = {}
        for arm, states in (("base", hidden), ("normalization_only", norm_only), ("learned_prototype", learned)):
            logits = base_logits if arm == "base" else head(states).float()
            scores = logits.log_softmax(dim=-1).gather(-1, target)[0, :, 0]
            result[arm] = dict(mean_target_log_probability=float(scores.mean()),
                               first_token_log_probability=float(scores[0]),
                               changed_top_token_positions=int((logits.argmax(dim=-1) != baseline_argmax).sum()),
                               exact_target_top_token_positions=int((logits.argmax(dim=-1) == target[..., 0]).sum()))
        scale = float(hidden.float().norm())
        norm_delta = float((norm_only.float() - hidden.float()).norm()) / scale
        prototype_delta = float((learned.float() - norm_only.float()).norm()) / scale
    return dict(arms=result, prompt_tokens=len(prompt_ids), continuation_tokens=len(target_ids),
                relative_norm_only_hidden_delta=norm_delta, relative_prototype_hidden_delta=prototype_delta)


def run(args):
    item = next(row for row in read_rows(args.recovered / "roster.jsonl") if row["id"] == args.defect)
    first_batch = args.baseline / "draws" / args.defect / "000.jsonl"
    continuation = next(row for row in read_rows(first_batch) if row["parse_status"] == "parsed" and row["stopped_on_eos"])
    prompt = repair_prompt(item)
    if hashlib.sha256(prompt.encode()).hexdigest() != continuation["prompt_sha256"]:
        raise ValueError("Archived continuation does not match the current prompt")
    paths = sorted((args.recovered / "draws" / args.defect).glob("*.jsonl"))
    draw_diagnostics = embedded_maps([r for path in paths for r in read_rows(path)],
                                    {region["id"] for region in item["regions"]})
    print(json.dumps(dict(response_format_diagnostics=draw_diagnostics)), flush=True)
    probe = evaluate(args.model, args.adapter, prompt, continuation["raw"], args.threads)
    payload = dict(defect=item["id"], baseline_draw=continuation["draw"],
                   prompt_sha256=continuation["prompt_sha256"],
                   continuation_sha256=hashlib.sha256(continuation["raw"].encode()).hexdigest(),
                   placement="CPU BF16 decoder, one shared teacher-forced forward pass", cpu_threads=args.threads,
                   scope="One archived baseline continuation from one defect. No new samples or pass-at-k estimates.",
                   response_format_diagnostics=draw_diagnostics, **probe)
    temp = args.output.with_suffix(".partial")
    with temp.open("x", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, allow_nan=False)
        f.write("\n")
    os.replace(temp, args.output)
    print(json.dumps(payload, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "adapter", "baseline", "recovered", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--defect", default="Lang-11")
    parser.add_argument("--threads", type=int, default=16)
    run(parser.parse_args())
