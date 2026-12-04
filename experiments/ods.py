"""Extract ODS features with Coming and train the held-out-project baseline."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import json
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd
from xgboost import XGBClassifier
from prepare import records


def add_feature(counter, name, value):
    scalar = str(value).strip()
    if scalar in {"True", "true", "False", "false"}:
        counter[name] += int(scalar.lower() == "true")
    elif scalar:
        try:
            counter[name] += float(scalar)
        except ValueError:
            counter[name + "=" + scalar] += 1


def flatten_json(output):
    result = Counter()
    families = set()
    for file in output["files"]:
        for feature in file["features"]:
            for name, value in feature.items():
                if name == "repairPatterns":
                    families.add("repairPatterns")
                    for key, count in value.items():
                        add_feature(result, name + "/" + key, count)
                elif name.startswith("P4J_"):
                    families.add("P4J")
                    add_feature(result, name, value)
                elif name.startswith("FEATURES_") and isinstance(value, dict):
                    families.add("context")
                    for entity in value.values():
                        if isinstance(entity, dict):
                            for key, atom in entity.items():
                                if not isinstance(atom, (list, dict)):
                                    add_feature(result, name + "/" + key, atom)
                elif not isinstance(value, (list, dict)):
                    families.add("context")
                    add_feature(result, "context/" + name, value)
    if not result or not families:
        raise ValueError("Coming returned no feature families for the patch")
    return dict(result), sorted(families)


def extract(row, args):
    existing = args.work / row["id"]
    existing.mkdir(exist_ok=True)
    checkpoint = existing / "features.json"
    fingerprint = dict(jar=args.jar_sha, source=hashlib.sha256(Path(row["ods_s"]).read_bytes()).hexdigest(),
                       target=hashlib.sha256(Path(row["ods_t"]).read_bytes()).hexdigest(),
                       implementation=args.code_sha)
    if checkpoint.exists():
        cached = json.loads(checkpoint.read_text())
        if cached["fingerprint"] == fingerprint:
            return cached
    with TemporaryDirectory(dir=args.work) as tmp:
        work = Path(tmp)
        pair = work / "input" / "change" / "File"
        pair.mkdir(parents=True)
        for version in ("s", "t"):
            shutil.copyfile(row["ods_" + version], pair / f"change_File_{version}.java")
        with (existing / "coming.log").open("w") as log:
            subprocess.run(["java", "-Xmx1g", "-XX:ActiveProcessorCount=2", "-classpath", str(Path(args.jar).resolve()),
                            "fr.inria.coming.main.ComingMain", "-input", "files", "-mode", "features",
                            "-location", str(work / "input"), "-output", str(work / "out")], cwd=work, check=True,
                           stdout=log, stderr=subprocess.STDOUT, timeout=args.timeout)
        tables = list(work.rglob("test.csv"))
        changes = list((work / "out").glob("features_*.json"))
        if len(tables) == 1:
            table = pd.read_csv(tables[0])
            if len(table) != 1:
                raise ValueError("Coming CSV does not contain exactly one candidate")
            values = table.iloc[0, 1:].to_dict()
            backend, families = "coming_csv", []
        elif len(changes) == 1:
            shutil.copyfile(changes[0], existing / "coming-output.json")
            values, families = flatten_json(json.loads(changes[0].read_text()))
            backend = "coming_json_counted_context"
        else:
            raise ValueError("Coming did not produce a supported output for " + row["id"])
    result = dict(fingerprint=fingerprint, backend=backend, families=families, features=values)
    temporary = checkpoint.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(checkpoint)
    return result


def main(args):
    rows = records(args.manifest)
    args.work = (args.work or Path(args.out).with_suffix(".feature-jobs")).resolve()
    args.work.mkdir(parents=True, exist_ok=True)
    args.jar_sha = hashlib.sha256(Path(args.jar).read_bytes()).hexdigest()
    args.code_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        features = list(pool.map(lambda row: extract(row, args), rows))
    backends = {value["backend"] for value in features}
    if len(backends) != 1:
        raise ValueError("inconsistent Coming feature backend across candidates")
    train=np.array([r["split"]=="train" and r["passed"]==1 for r in rows])
    labels=np.array([r["correct"] for r in rows],dtype=int)
    if set(labels[train]) != {0, 1}:
        raise ValueError("ODS requires correct and incorrect passing candidates in the training partition")
    columns = sorted({key for value, is_train in zip(features, train, strict=True)
                      if is_train for key in value["features"]})
    matrix = pd.DataFrame([{key: row["features"].get(key, 0) for key in columns} for row in features],
                          columns=columns).to_numpy(dtype=float)
    model=XGBClassifier(max_depth=6,gamma=.5,learning_rate=.3,random_state=args.seed,n_jobs=1)
    model.fit(matrix[train],labels[train])
    scores=model.predict_proba(matrix)[:,list(model.classes_).index(1)]
    with Path(args.out).open("x") as f:
        for r,score in zip(rows,scores):
            f.write(json.dumps({**r,"ods_score":float(score)},ensure_ascii=False)+"\n")
    settings = dict(jar_sha256=args.jar_sha, xgboost_model=model.get_params(), feature_backends=sorted(backends),
                    feature_count=len(columns), feature_names=columns, train_examples=int(train.sum()),
                    training_labels=dict(Counter(int(value) for value in labels[train])),
                    family_coverage=dict(Counter(name for value in features for name in value["families"])))
    Path(args.out + ".settings.json").write_text(json.dumps(settings, indent=2, default=str) + "\n", encoding="utf-8")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    for key in ["manifest","jar","out"]:
        ap.add_argument(key)
    ap.add_argument("--timeout",type=int,default=300);ap.add_argument("--seed",type=int,default=42)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--work", type=Path)
    main(ap.parse_args())
