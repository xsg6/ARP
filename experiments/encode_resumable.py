"""Extract the same representation cache in restartable, ordered shards."""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

from prepare import records


def atomic_text(path, text):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def extract(args):
    source = Path(__file__).resolve().with_name("prepare.py")
    # A deployment may symlink prepare.py while keeping orchestration in a separate directory.
    if not source.is_file():
        raise ValueError("prepare.py must be installed beside encode_resumable.py")
    cache = args.output.parent / (args.output.stem + ".checkpoints")
    cache.mkdir(parents=True, exist_ok=True)
    config = dict(input_sha256=hashlib.sha256(args.input.read_bytes()).hexdigest(), shard_size=args.shard_size,
                  prepare_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), model_root=str(args.models),
                  model_manifests={p.parent.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in args.models.glob("*/download-manifest.json")},
                  context=args.context)
    settings = cache / "settings.json"
    if settings.exists() and json.loads(settings.read_text()) != config:
        raise ValueError("encoder cache input or configuration has changed")
    atomic_text(settings, json.dumps(config, indent=2, sort_keys=True) + "\n")
    rows = records(args.input)
    if not rows:
        raise ValueError("cannot encode an empty candidate cohort")
    for start in range(0, len(rows), args.shard_size):
        selection = rows[start:start + args.shard_size]
        name = f"{start:06d}"
        shard = cache / (name + ".npz")
        profile = shard.with_suffix(".json")
        if shard.is_file() and profile.is_file():
            continue
        with tempfile.TemporaryDirectory(dir=cache, prefix=name + "-") as location:
            directory = Path(location)
            manifest = directory / "input.jsonl"
            output = directory / "data.npz"
            manifest.write_text("".join(json.dumps(row) + "\n" for row in selection), encoding="utf-8")
            model = args.models
            subprocess.run([
                sys.executable, str(source), "encode", str(manifest), str(output), "--device", "cpu",
                "--encoder", str(model / "unixcoder-base"), "--encoder-revision", "local",
                "--decoders", str(model / "Qwen2.5-Coder-1.5B"), str(model / "Qwen2.5-Coder-7B"),
                str(model / "Qwen2.5-Coder-0.5B"), "--decoder-revisions", "local", "local", "local",
                "--context", str(args.context),
            ], check=True)
            with np.load(output, allow_pickle=False) as measured:
                if list(measured["ids"]) != [row["id"] for row in selection]:
                    raise ValueError("feature shard order differs from the source")
            output.replace(shard)
            output.with_suffix(".npz.json").replace(profile)
        print(f"Encoded {start + len(selection)}/{len(rows)} candidates", flush=True)

    files = sorted(cache.glob("*.npz"))
    with ExitStack() as stack:
        parts = [stack.enter_context(np.load(path, allow_pickle=False)) for path in files]
        fileset = parts[0].files
        if any(part.files != fileset or not np.array_equal(part["widths"], parts[0]["widths"]) for part in parts):
            raise ValueError("incompatible feature shard schemas")
        result = {key: np.concatenate([part[key] for part in parts], axis=int(key == "decoder_seconds"))
                  for key in fileset if key != "widths"}
        result["widths"] = parts[0]["widths"]
    if list(result["ids"]) != [row["id"] for row in rows]:
        raise ValueError("merged feature cache did not preserve manifest order")
    temp = args.output.with_suffix(".tmp")
    with temp.open("wb") as stream:
        np.savez(stream, **result)
    temp.replace(args.output)
    profiles = [json.loads(path.with_suffix(".json").read_text())["profile"] for path in files]
    summary = []
    for group in zip(*profiles, strict=True):
        summary.append(dict(model=group[0]["model"],
                            extraction_seconds=sum(row["extraction_seconds"] for row in group),
                            feature_bytes=sum(row["feature_bytes"] for row in group), peak_cuda_bytes=None))
    atomic_text(Path(str(args.output) + ".json"), json.dumps(dict(**config, profile=summary), indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("models", type=Path)
    parser.add_argument("--shard-size", type=int, default=32)
    parser.add_argument("--context", type=int, default=1024)
    cmd = parser.parse_args()
    if cmd.shard_size < 1:
        parser.error("shard size must be positive")
    extract(cmd)
