"""Adjudicate the seven passing Mockito calibration patches using their real Java classes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from full_suite import apply_edits, checkout_command, read_one


PROBE = r"""
import java.lang.reflect.Method;
import org.hamcrest.BaseMatcher;
import org.hamcrest.Description;
import org.hamcrest.Matcher;
import org.hamcrest.StringDescription;
import org.mockito.internal.matchers.Same;

public class MockitoCalibrationProbe {
    static String describe(Object wanted) {
        StringDescription desc = new StringDescription();
        new Same(wanted).describeTo(desc);
        return desc.toString();
    }

    static boolean compare(String text, Object argument) throws Exception {
        Class<?> type = Class.forName("org.mockito.internal.verification.argumentmatching.ArgumentMatchingTool");
        Method method = type.getDeclaredMethod("toStringEquals", Matcher.class, Object.class);
        method.setAccessible(true);
        Matcher<Object> matcher = new BaseMatcher<Object>() {
            public boolean matches(Object value) { return false; }
            public void describeTo(Description desc) { desc.appendText(text); }
        };
        return (Boolean) method.invoke(type.getDeclaredConstructor().newInstance(), matcher, argument);
    }

    public static void main(String[] args) throws Exception {
        if ("29".equals(args[0])) {
            System.out.println("describe_null\t" + describe(null));
            System.out.println("describe_text\t" + describe("word"));
            System.out.println("describe_custom\t" + describe(new Object() {
                public String toString() { return "custom description"; }
            }));
        } else {
            System.out.println("matcher_null_argument_null\t" + compare("null", null));
            System.out.println("matcher_other_argument_null\t" + compare("other", null));
            System.out.println("matcher_same_text\t" + compare("word", "word"));
            System.out.println("matcher_other_text\t" + compare("other", "word"));
        }
    }
}
"""


def invoke(command, cwd, log):
    proc = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=600)
    log.write_text(proc.stdout + proc.stderr)
    proc.check_returncode()
    return proc.stdout.strip("\n")


def cases(repo, patch, path, build, probe_classes, source_root, classpath, logs):
    pristine = path.read_bytes()
    try:
        apply_edits(repo, patch)
        source_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        build.mkdir()
        invoke(["javac", "-sourcepath", str(source_root), "-cp", classpath, "-d", str(build), str(path)],
               repo, logs / "javac.log")
        overlay = os.pathsep.join((str(probe_classes), str(build), classpath))
        output = invoke(["java", "-cp", overlay, "MockitoCalibrationProbe", patch["bug"]], repo, logs / "probe.log")
        return dict(line.split("\t", 1) for line in output.splitlines()), source_hash
    finally:
        path.write_bytes(pristine)


def no_spaces(code):
    return re.sub(r"\s+", "", code)


def evidence(item, expected, observed):
    bug = item["bug"]
    if bug == "29" and expected["describe_null"] == "same(null)" and observed["describe_null"] == "same()":
        return 0, "Same(null).describeTo must append the official null description; this candidate appends nothing."
    if bug == "38" and expected["matcher_null_argument_null"] == "true" and observed["matcher_null_argument_null"] == "false":
        return 0, "An argument of null matches the literal description null in the official comparison; an early false changes that outcome."
    equivalents = [
        'description.appendText(String.valueOf(wanted));',
        'if (wanted != null) { description.appendText(wanted.toString()); } else { description.appendText("null"); }',
        'description.appendText(wanted != null ? wanted.toString() : "null");',
    ]
    if bug == "29" and expected == observed and no_spaces(item["replacements"][0]) in map(no_spaces, equivalents):
        return 1, "Across both null and non-null branches, the same string is appended once; wanted has declared type Object."
    return None, "The targeted comparison did not establish semantic equivalence or refute correctness."


def audit(group, run, output):
    first = group[0]
    defect = first["defect"]
    folder = output / defect
    folder.mkdir()
    probe_file = folder / "MockitoCalibrationProbe.java"
    probe_file.write_text(PROBE)
    results = []
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        repo = Path(tmp) / "buggy"
        executable = first["executable"]
        invoke(checkout_command(executable, first, "b", repo), folder, folder / "checkout.log")
        invoke([executable, "compile"], repo, folder / "baseline-compile.log")
        classpath = invoke([executable, "export", "-p", "cp.test"], repo, folder / "cp-test.log")
        source = invoke([executable, "export", "-p", "dir.src.classes"], repo, folder / "source-root.log")
        probe_dir = folder / "probe-classes"
        probe_dir.mkdir()
        invoke(["javac", "-cp", classpath, "-d", str(probe_dir), str(probe_file)], repo, folder / "probe-compile.log")
        target = repo / first["regions"][0]["file"]
        reference = read_one(run / "references" / f"{defect}.json")
        variants = [("official", dict(first, replacements=reference["replacements"]))]
        variants.extend((row["id"], row) for row in group)
        expected, reference_hash = None, None
        for name, item in variants:
            detail = folder / name
            detail.mkdir()
            observed, source_hash = cases(repo, item, target, detail / "classes", probe_dir, repo / source, classpath, detail)
            if name == "official":
                expected, reference_hash = observed, source_hash
                continue
            correct, reason = evidence(item, expected, observed)
            results.append(dict(id=item["id"], defect=defect, correct=correct, reviewer="Mockito differential audit",
                                evidence=reason, expected=expected, observed=observed,
                                official_source_sha256=reference_hash, candidate_source_sha256=source_hash))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    audit_rows = [json.loads(line) for line in (args.run / "analysis/adjudication-audit.jsonl").open()]
    args.output.mkdir(parents=True, exist_ok=False)
    results = []
    for defect in ("Mockito-29", "Mockito-38"):
        items = [read_one(args.run / "candidate-spool" / (row["id"] + ".json")) for row in audit_rows
                 if row["defect"] == defect and row["split"] == "cal" and row["label_basis"] == "passing_but_correctness_unresolved"]
        results.extend(audit(items, args.run, args.output))
    (args.output / "evidence.json").write_text(json.dumps(results, indent=2) + "\n")
    with (args.output / "verdicts.jsonl").open("w") as file:
        for row in results:
            if row["correct"] is not None:
                file.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
