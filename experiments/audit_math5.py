import json
from pathlib import Path
import subprocess
import sys
import time


run = Path(sys.argv[1]).resolve()
records = [json.loads(line) for line in (run / "validation.jsonl").read_text().splitlines()]
candidate, = [row for row in records if row["project"] == "Math" and row["bug"] == "5" and row["passed"]]
audit = run / "semantic-audit"
audit.mkdir(exist_ok=False)
driver = audit / "Math5Audit.java"
driver.write_text("""import org.apache.commons.math3.complex.Complex;
public class Math5Audit {
    public static void main(String[] args) {
        Complex actual = Complex.ZERO.reciprocal();
        System.out.println("real=" + actual.getReal());
        System.out.println("imaginary=" + actual.getImaginary());
        System.out.println("equals_INF=" + actual.equals(Complex.INF));
        System.out.println("same_object_as_INF=" + (actual == Complex.INF));
        System.out.println("isInfinite=" + actual.isInfinite());
        System.out.println("isNaN=" + actual.isNaN());
    }
}
""")


def invoke(command, directory, output):
    start = time.monotonic()
    with output.open("w") as log:
        process = subprocess.run(command, cwd=directory, stdout=log, stderr=subprocess.STDOUT,
                                 timeout=240, check=True)
    assert process.returncode == 0
    return time.monotonic() - start


evidence = {}
for name in ("reference", "candidate"):
    checkout = audit / name
    invoke(["defects4j", "checkout", "-p", "Math", "-v", "5f", "-w", str(checkout)],
           audit, audit / f"{name}-checkout.log")
    if name == "candidate":
        source = checkout / candidate["resolved_file"]
        lines = source.read_text().splitlines(keepends=True)
        index = candidate["resolved_start_line"] - 1
        if lines[index].strip() != "return INF;":
            raise ValueError("Expected the developer reference return on the candidate's recorded line")
        indentation = lines[index][:len(lines[index]) - len(lines[index].lstrip())]
        lines[index] = indentation + candidate["patch"].strip() + "\n"
        source.write_text("".join(lines))
    compile_seconds = invoke(["defects4j", "compile"], checkout, audit / f"{name}-compile.log")
    export = subprocess.run(["defects4j", "export", "-p", "dir.bin.classes"], cwd=checkout,
                            capture_output=True, text=True, check=True, timeout=90)
    classes = checkout / export.stdout.strip().splitlines()[-1]
    invoke(["javac", "-cp", str(classes), "-d", str(audit), str(driver)],
           checkout, audit / f"{name}-probe-compile.log")
    invoke(["java", "-cp", f"{audit}:{classes}", "Math5Audit"], checkout, audit / f"{name}-probe.log")
    evidence[name] = dict(
        line.split("=", 1) for line in (audit / f"{name}-probe.log").read_text().splitlines() if "=" in line
    )
    evidence[name]["compile_seconds"] = compile_seconds
summary = dict(candidate_id=candidate["id"], scope="observable zero-reciprocal behavior",
               result=evidence, adjudication=None,
               note="Numeric and value-equality observations agree. Object identity differs.")
assert evidence["reference"]["same_object_as_INF"] == "true"
assert evidence["candidate"]["same_object_as_INF"] == "false"
assert evidence["reference"]["equals_INF"] == evidence["candidate"]["equals_INF"] == "true"
(audit / "audit.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary))
