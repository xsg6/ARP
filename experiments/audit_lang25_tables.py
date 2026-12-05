"""Compare passing Lang-25 candidates on the finite public entity tables."""
import argparse
from base64 import b64decode
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

from audit_mockito_calibration import invoke
from full_suite import apply_edits, checkout_command, read_one


PROBE = r"""
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.nio.charset.StandardCharsets;
import java.util.Base64;

public class EntityTableProbe {
    private static String encode(String value) {
        return value == null ? "NULL" : Base64.getEncoder().encodeToString(value.getBytes(StandardCharsets.UTF_16BE));
    }

    public static void main(String[] args) throws Exception {
        Class<?> entity = Class.forName("org.apache.commons.lang3.text.translate.EntityArrays");
        for (Method method : entity.getDeclaredMethods()) {
            int flags = method.getModifiers();
            if (Modifier.isPublic(flags) && Modifier.isStatic(flags) && method.getParameterCount() == 0
                    && method.getReturnType().equals(String[][].class)) {
                for (String[] row : (String[][]) method.invoke(null)) {
                    System.out.println(method.getName() + "\t" + encode(row[0]) + "\t" + encode(row[1]));
                }
            }
        }
    }
}
"""

LITERALS = re.compile(r'\s*(?:\{\s*"(?:\\.|[^"\\])*"\s*,\s*"(?:\\.|[^"\\])*"\s*\}\s*,?\s*(?://[^\n]*\n?\s*)?)*')


def decode(value):
    return None if value == "NULL" else b64decode(value).decode("utf-16-be")


def probe(repo, item, target, classpath, probe_classes, folder):
    original = target.read_bytes()
    try:
        apply_edits(repo, item)
        source_hash = hashlib.sha256(target.read_bytes()).hexdigest()
        classes = folder / "classes"
        classes.mkdir()
        invoke(["javac", "-encoding", "ISO-8859-1", "-cp", classpath, "-d", str(classes), str(target)],
               repo, folder / "compile.log")
        cp = os.pathsep.join((str(probe_classes), str(classes), classpath))
        lines = invoke(["java", "-cp", cp, "EntityTableProbe"], repo, folder / "tables.tsv").splitlines()
        ordered = {}
        for line in lines:
            method, key, value = line.split("\t")
            ordered.setdefault(method, []).append((decode(key), decode(value)))
        if "ISO8859_1_ESCAPE" not in ordered:
            raise ValueError("The expected public method was not probed")
        return ordered, source_hash
    finally:
        target.write_bytes(original)


def compare(expected, observed):
    differences = []
    for method in sorted(set(expected) | set(observed)):
        left, right = dict(expected.get(method, [])), dict(observed.get(method, []))
        sentinel = object()
        for key in set(left) | set(right):
            if left.get(key, sentinel) != right.get(key, sentinel):
                differences.append(dict(method=method, key=key, expected=left.get(key), observed=right.get(key)))
    return sorted(differences, key=lambda row: (row["method"], str(row["key"])))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=lambda name: Path(name).resolve())
    parser.add_argument("output", type=lambda name: Path(name).resolve())
    args = parser.parse_args()
    rows = [json.loads(line) for line in (args.run / "analysis/adjudication-audit.jsonl").open()]
    items = [read_one(args.run / "candidate-spool" / (row["id"] + ".json")) for row in rows
             if row["defect"] == "Lang-25" and row["split"] == "test"
             and row["label_basis"] == "passing_but_correctness_unresolved"]
    if not items:
        raise ValueError("The frozen Lang-25 audit has no unresolved candidates")
    first = items[0]
    args.output.mkdir(parents=True, exist_ok=False)
    file = args.output / "EntityTableProbe.java"
    file.write_text(PROBE)
    probe_classes = args.output / "probe-classes"
    probe_classes.mkdir()
    results = []
    with tempfile.TemporaryDirectory(dir=args.output) as directory:
        repo = Path(directory) / "buggy"
        executable = first["executable"]
        invoke(checkout_command(executable, first, "b", repo), args.output, args.output / "checkout.log")
        invoke([executable, "compile"], repo, args.output / "baseline.log")
        classpath = invoke([executable, "export", "-p", "cp.test"], repo, args.output / "classpath.log")
        invoke(["javac", "-d", str(probe_classes), str(file)], repo, args.output / "compile-probe.log")
        target = repo / first["regions"][0]["file"]
        official = read_one(args.run / "references" / "Lang-25.json")
        reference_dir = args.output / "official"
        reference_dir.mkdir()
        expected, ref_hash = probe(repo, dict(first, replacements=official["replacements"]), target, classpath, probe_classes, reference_dir)
        for item in items:
            candidate = args.output / item["id"]
            candidate.mkdir()
            observed, source_hash = probe(repo, item, target, classpath, probe_classes, candidate)
            different = compare(expected, observed)
            if different:
                correct = 0
                reason = "A returned public entity mapping differs from the official mapping."
            elif observed == expected and LITERALS.fullmatch(item["replacements"][0]):
                correct = 1
                reason = "A literal-only change yields identical ordered entries across every public entity table."
            else:
                correct = None
                reason = "No public mapping discrepancy was found; semantic equivalence remains unresolved."
            results.append(dict(id=item["id"], defect="Lang-25", correct=correct, reviewer="Lang-25 lookup-table audit",
                                evidence=reason, differing_mappings=len(different), examples=different[:6],
                                tables_measured=len(expected), official_source_sha256=ref_hash,
                                candidate_source_sha256=source_hash))
    (args.output / "evidence.json").write_text(json.dumps(results, indent=2) + "\n")
    with (args.output / "verdicts.jsonl").open("w") as file:
        for row in results:
            if row["correct"] is not None:
                file.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
