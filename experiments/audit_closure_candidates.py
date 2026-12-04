"""Adjudicate selected passing Closure candidates using independent Java checks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import tempfile

from full_suite import ENV, apply_edits, checkout_command, read_one
from public_pilot import digest, save_rows, timed


CASES = {
    "Closure-52": ["0b191f9a1cee537d38002dedce5559511d9ea6f49853206b2da0903a4dab597b"],
    "Closure-97": ["2490fd3703fd317565f19752e165afbd76a71f1eef5e29d89bb4a57fdba567e1",
                   "498e2a7a921a77605a13bc7959d35ff92931476294590e9582f4f59e61eb137f"],
    "Closure-10": ["2f2aae009cfefeaaae44439a0e1fdebdaf7d4466fc1c55b4e1ceea831234850f",
                   "7a3fb83be3b12fb69d8fe25a613291fd5e870451614f818808801a3a85f6974d"],
}


def invoke(command, cwd, log, timeout=600):
    code, _ = timed(command, cwd, timeout, log, ENV)
    if code:
        raise ValueError(f"Command returned {code}. See {log}")
    return log.read_text(encoding="utf-8", errors="replace").strip()


def method_body(source):
    start = source.index("  static boolean isSimpleNumber(String s) {")
    stop = source.index("\n  }", start) + len("\n  }")
    return source[start:stop]


def check_equivalent(run, out):
    key = CASES["Closure-52"][0]
    regions = read_one(run / "candidate-spool" / (key + ".json"))["regions"]
    reference = read_one(run / "references/Closure-52.json")["replacements"][0]
    before = next((run / "jobs" / key).glob("*/before.java")).read_text(encoding="utf-8")
    candidate = next((run / "jobs" / key).glob("*/after.java")).read_text(encoding="utf-8")
    original_method = method_body(before)
    assert original_method.count(regions[0]["original"]) == 1
    functions = [original_method.replace(regions[0]["original"], reference).replace("isSimpleNumber", "expected"),
                 method_body(candidate).replace("isSimpleNumber", "candidate")]
    key97 = CASES["Closure-97"][0]
    source = next((run / "jobs" / key97).glob("*/before.java")).read_text(encoding="utf-8")
    assert "if (!(rval >= 0 && rval < 32))" in source and "if (rvalInt != rval)" in source
    expected = read_one(run / "references/Closure-97.json")["replacements"][0]
    snippets = [expected, *(read_one(run / "candidate-spool" / (key + ".json"))["replacements"][0]
                           for key in CASES["Closure-97"])]
    for index, patch in enumerate(snippets):
        functions.append(f"static double shift{index}(int lvalInt, int rvalInt) {{ double result; {patch} return result; }}")
    test = """
    public static void main(String[] args) {
      String[] examples = {"", "0", "00", "01", "1", "10", "-1", "1e3", "١", "9\\0", "123456789012345678901"};
      for (String s : examples) if (candidate(s) != expected(s)) throw new AssertionError(s);
      for (int first = 0; first <= 65535; first++) {
        for (String suffix : new String[]{"", "7", "a"}) {
          String s = Character.toString((char) first) + suffix;
          if (candidate(s) != expected(s)) throw new AssertionError(first);
        }
      }
      java.util.Random random = new java.util.Random(57);
      for (int shift = 0; shift < 32; shift++) {
        int[] boundaries = {Integer.MIN_VALUE, Integer.MAX_VALUE, -1, -2, 0, 1, 2};
        for (int value : boundaries) compare(value, shift);
        for (int i = 0; i < 100000; i++) compare(random.nextInt(), shift);
      }
      System.out.println("Closure-52 equivalent on 196619 representative strings");
      System.out.println("Closure-97 both candidates match on 3200224 operand and valid-shift combinations");
    }
    static void compare(int value, int shift) {
      double reference = shift0(value, shift);
      if (reference != shift1(value, shift) || reference != shift2(value, shift))
        throw new AssertionError(value + ":" + shift);
    }
    """
    java = out / "ExpressionAudit.java"
    java.write_text("class ExpressionAudit {\n" + "\n".join(functions) + test + "}\n", encoding="utf-8")
    invoke(["javac", "-encoding", "UTF-8", str(java)], out, out / "expression-compile.log")
    invoke(["java", "-cp", str(out), "ExpressionAudit"], out, out / "expression-results.log")
    evidence = {
        "Closure-52": "After the existing nonempty guard, startsWith(\"0\") tests the same first UTF-16 unit as charAt(0) == '0'. The remaining method is unchanged.",
        "Closure-97": "The caller permits integral shifts 0 through 31. The masked long is the unsigned interpretation of the int, and masking after the int logical shift gives the same unsigned bits for each allowed shift.",
    }
    return [dict(id=identity, defect=defect, correct=1, evidence=evidence[defect],
                 evidence_file=str(out / "expression-results.log"), reviewer="reconstruction audit")
            for defect in ("Closure-52", "Closure-97") for identity in CASES[defect]]


PROBE = """package com.google.javascript.jscomp;
import com.google.javascript.rhino.Node;
import com.google.javascript.rhino.Token;

public class CandidateAuditProbe {
  public static void main(String[] args) {
    Node condition = Node.newString(Token.NAME, "flag");
    Node mixedBR = new Node(Token.HOOK, condition, new Node(Token.TRUE), Node.newNumber(1));
    System.out.println("flag ? true : 1=" + NodeUtil.mayBeString(mixedBR));
    Node condition2 = Node.newString(Token.NAME, "flag");
    Node mixedSR = new Node(Token.HOOK, condition2, Node.newString("x"), Node.newNumber(1));
    System.out.println("flag ? 'x' : 1=" + NodeUtil.mayBeString(mixedSR));
  }
}
"""


def check_node_util_variant(item, out, variant):
    logs = out / variant
    logs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as location:
        cwd = Path(location)
        repo = cwd / "project"
        d4j = item["executable"]
        invoke(checkout_command(d4j, item, "f" if variant == "official" else "b", repo), cwd, logs / "checkout.log")
        if variant != "official":
            apply_edits(repo, item)
        invoke([d4j, "compile"], repo, logs / "compile.log")
        classes = invoke([d4j, "export", "-p", "dir.bin.classes"], repo, logs / "classes.log").splitlines()[-1]
        deps = invoke([d4j, "export", "-p", "cp.test"], repo, logs / "classpath.log").splitlines()[-1]
        java = cwd / "CandidateAuditProbe.java"
        java.write_text(PROBE, encoding="utf-8")
        cp = classes + ":" + deps
        invoke(["javac", "-encoding", "UTF-8", "-cp", cp, "-d", str(cwd), str(java)], repo, logs / "probe-compile.log")
        return invoke(["java", "-cp", str(cwd) + ":" + cp, "com.google.javascript.jscomp.CandidateAuditProbe"],
                      repo, logs / "probe-results.log")


def check_node_util(run, out):
    candidates = [read_one(run / "candidate-spool" / (key + ".json")) for key in CASES["Closure-10"]]
    assert len({tuple(text.strip() for text in row["replacements"]) for row in candidates}) == 1
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda variant: check_node_util_variant(candidates[0], out, variant),
                                    ("official", "candidate")))
    expected, candidate = [dict(re.findall(r"^(flag \? .+)=(true|false)$", item, flags=re.M)) for item in results]
    if expected.get("flag ? true : 1") != "false" or candidate.get("flag ? true : 1") != "true":
        raise ValueError("the Closure-10 independent Java check did not establish the expected divergence")
    return [dict(id=row["id"], defect="Closure-10", correct=0, reviewer="reconstruction audit",
                 evidence="NodeUtil calls on the compiled Closure variants disagree for flag ? true : 1. Both branches are non-string values. One shared probe covers the two candidates, which differ only in surrounding indentation.",
                 evidence_file=str(out / "candidate/probe-results.log"), probe_sha256=digest(PROBE),
                 official_probe=expected, candidate_probe=candidate) for row in candidates]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=lambda path: Path(path).resolve())
    parser.add_argument("output", type=lambda path: Path(path).resolve())
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    equivalent = check_equivalent(args.run, args.output)
    save_rows(args.output / "equivalence-verdicts.jsonl", equivalent)
    counterexamples = check_node_util(args.run, args.output)
    save_rows(args.output / "verdicts.jsonl", equivalent + counterexamples)
    print(json.dumps(equivalent + counterexamples, indent=2), flush=True)
