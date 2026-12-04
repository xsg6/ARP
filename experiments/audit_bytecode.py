"""Verify passing repairs whose compiled component matches the official repair."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import tempfile

from full_suite import ENV, apply_edits, checkout_command, read_one
from public_pilot import read_rows, save_rows, timed


JAVA = """import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.stream.*;
import org.objectweb.asm.*;

class BytecodeAudit {
  static byte[] normalizeParserConfig(byte[] bytes) throws IOException {
    Properties config = new Properties();
    config.load(new ByteArrayInputStream(bytes));
    config.remove("compiler.date");
    ByteArrayOutputStream result = new ByteArrayOutputStream();
    try (DataOutputStream out = new DataOutputStream(result)) {
      for (String key : new TreeSet<String>(config.stringPropertyNames())) {
        out.writeUTF(key);
        out.writeUTF(config.getProperty(key));
      }
    }
    return result.toByteArray();
  }

  public static void main(String[] arguments) throws Exception {
    Path root = Paths.get(arguments[0]);
    try (Stream<Path> paths = Files.walk(root)) {
      for (Path path : paths.filter(Files::isRegularFile).sorted().collect(Collectors.toList())) {
        byte[] bytes = Files.readAllBytes(path);
        if (path.toString().endsWith(".class")) {
          ClassWriter writer = new ClassWriter(0);
          ClassVisitor visitor = new ClassVisitor(Opcodes.ASM9, writer) {
            @Override public void visitSource(String source, String debug) {}
            @Override public MethodVisitor visitMethod(int access, String name, String descriptor,
                String signature, String[] exceptions) {
              return new MethodVisitor(Opcodes.ASM9,
                  super.visitMethod(access, name, descriptor, signature, exceptions)) {
                @Override public void visitLineNumber(int line, Label start) {}
                @Override public void visitLocalVariable(String name, String descriptor, String signature,
                    Label start, Label end, int index) {}
              };
            }
          };
          new ClassReader(bytes).accept(visitor, 0);
          bytes = writer.toByteArray();
        } else if (root.relativize(path).toString().equals("com/google/javascript/jscomp/parsing/ParserConfig.properties")) {
          bytes = normalizeParserConfig(bytes);
        }
        byte[] hash = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder entry = new StringBuilder();
        for (byte b : hash) entry.append(String.format("%02x", b & 0xff));
        System.out.println(entry + "  " + root.relativize(path));
      }
    }
  }
}
"""


def run_checked(args, cwd, limit, log):
    code, seconds = timed(args, cwd, limit, log, ENV)
    if code:
        raise ValueError(f"returned {code}: {log}")
    return seconds


def inventory(item, role, args):
    key = item["id"] if role == "candidate" else item["defect"]
    checkpoint = args.output / role / (key + ".json")
    if checkpoint.exists():
        existing = read_one(checkpoint)
        if existing["status"] == "complete" and existing.get("normalizer_sha256") == args.normalizer_sha256:
            return existing
    log = args.output / role / key
    log.mkdir(exist_ok=True)
    row = dict(id=key, role=role, status="failed", normalizer_sha256=args.normalizer_sha256)
    with tempfile.TemporaryDirectory(dir=args.output / "work") as directory:
        cwd = Path(directory)
        repo = cwd / "project"
        d4j = item["executable"]
        try:
            row["checkout_seconds"] = run_checked(checkout_command(d4j, item, "b", repo), cwd, args.timeout,
                                                  log / "checkout.log")
            apply_edits(repo, item)
            row["compile_seconds"] = run_checked([d4j, "compile"], repo, args.timeout, log / "compile.log")
            classes_log = log / "classes.log"
            run_checked([d4j, "export", "-p", "dir.bin.classes"], repo, args.timeout, classes_log)
            classes = (repo / classes_log.read_text(errors="replace").splitlines()[-1].strip()).resolve()
            if not classes.is_relative_to(repo) or not classes.is_dir():
                raise ValueError("unexpected compiled output directory")
            output = log / "class-manifest.txt"
            run_checked(["java", "-cp", str(args.output) + os.pathsep + str(args.jar), "BytecodeAudit", str(classes)],
                        repo, args.timeout, output)
            lines = output.read_bytes().splitlines()
            entries = [line for line in lines if line[64:66] == b"  "]
            class_count = sum(line.endswith(b".class") for line in entries)
            if not class_count:
                raise ValueError("output contains no compiled Java classes")
            row.update(status="complete", entries=len(entries), class_count=class_count,
                       bytecode_manifest_sha256=hashlib.sha256(b"\n".join(entries)).hexdigest())
        except (ValueError, OSError) as exc:
            row["error"] = str(exc)
    save_rows(checkpoint, [row])
    print(role, key, row["status"], row.get("class_count", ""), flush=True)
    return row


def eligible_items(args):
    reviewed = {row["id"] for row in read_rows(args.verdicts)} if args.verdicts and args.verdicts.exists() else set()
    by_bug = defaultdict(list)
    for path in sorted((args.run / "jobs").glob("*.json")):
        outcome = read_one(path)
        if outcome["status"] != "passed" or outcome["id"] in reviewed:
            continue
        defect = outcome["defect"]
        controls = [args.run / "controls" / f"{defect}-{variant}.json" for variant in ("b", "f")]
        if not all(path.exists() for path in controls) or [read_one(f)["status"] for f in controls] != ["tests_failed", "passed"]:
            continue
        item = read_one(args.run / "candidate-spool" / (outcome["id"] + ".json"))
        by_bug[defect].append(item)
    if args.limit:
        by_bug = {key: by_bug[key] for key in sorted(by_bug)[:args.limit]}
    return by_bug


def audit_bug(items, args):
    defect = items[0]["defect"]
    localized = read_one(args.run / "references" / (defect + ".json"))["replacements"]
    reference = inventory(dict(items[0], replacements=localized), "reference-localized", args)
    results = []
    for item in items:
        candidate = inventory(item, "candidate", args) if reference["status"] == "complete" else {}
        same = (reference["status"] == candidate.get("status") == "complete"
                and reference["bytecode_manifest_sha256"] == candidate["bytecode_manifest_sha256"])
        results.append(dict(id=item["id"], defect=item["defect"], correct=1 if same else None,
                            reviewer="compiled output audit", fixed_manifest=reference, candidate_manifest=candidate,
                            matched_compiled_output=same,
                            evidence="Compiled classes and resources match the localized official edit in the same buggy checkout after removing debug tables and the Closure build timestamp." if same else None))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=lambda path: Path(path).resolve())
    parser.add_argument("jar", type=lambda path: Path(path).resolve())
    parser.add_argument("--verdicts", type=Path)
    parser.add_argument("--limit", type=int, default=0, help="limit number of defects during a smoke run")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    for name in ("work", "reference-localized", "candidate"):
        (args.output / name).mkdir(parents=True, exist_ok=True)
    java = args.output / "BytecodeAudit.java"
    args.normalizer_sha256 = hashlib.sha256(JAVA.encode() + args.jar.read_bytes()).hexdigest()
    java.write_text(JAVA, encoding="utf-8")
    run_checked(["javac", "-cp", str(args.jar), str(java)], args.output, args.timeout, args.output / "normalizer-compile.log")
    by_bug = eligible_items(args)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        evidence = [record for group in pool.map(lambda items: audit_bug(items, args), by_bug.values()) for record in group]
    save_rows(args.output / "evidence.jsonl", evidence)
    save_rows(args.output / "verdicts.jsonl", [row for row in evidence if row["correct"] == 1])
    print(json.dumps(dict(defects=len(by_bug), candidates=len(evidence), equivalent=sum(row["correct"] == 1 for row in evidence))),
          flush=True)


if __name__ == "__main__":
    main()
