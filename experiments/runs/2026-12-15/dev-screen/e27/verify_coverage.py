"""Check E27 inclusion against E1 identifiers without accessing experimental outcomes."""
import hashlib
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parent.parent
sealed = (root / "e27/sealed.json").read_bytes()
digest = hashlib.sha256(sealed).hexdigest()
assert digest == "0442a8fc82006e83b0e5b1e9cc72f3567d7544784e9d5c128d12dca9295713eb"
plan = json.loads(sealed)
pools = {(v["bug"], v["gen"]): v for v in plan["plan"]}
empty = set(map(tuple, plan["empty"]))
assert len(pools) == len(plan["plan"]) and len(empty) == len(plan["empty"])
assert not empty.intersection(pools)
arms = {"B0", "B1", "B2", "B3", "P", "A", "R", "M0", "M3"}
seen = set()
sources = {}
for gen in ("qwen", "deepseek"):
    raw = (root / "e1" / (gen + "_frozen.json")).read_bytes()
    source = json.loads(raw)
    if seen:
        assert {b for b, _ in seen} == set(source)
    by_project = {}
    for bug, rec in source.items():
        key = bug, gen
        seen.add(key)
        proj = bug.split("-")[0]
        count = by_project.setdefault(proj, Counter(defects=0, candidates=0, empty=0))
        count["defects"] += 1
        n = len(rec["light"]["order"])
        count["candidates"] += n
        if n == 0:
            assert key in empty and not rec["multi"]["order"]
            count["empty"] += 1
            continue
        pool = pools[key]
        assert pool["n"] == n
        assert len(pool["arms"]) == len(arms) and set(pool["arms"]) == arms
        for rank in ("light", "multi"):
            order = pool["orders"][rank]
            assert order == rec[rank]["order"] and sorted(order) == list(range(n))
    sources[gen] = dict(sha256=hashlib.sha256(raw).hexdigest(), projects=by_project,
                        defects=len(source), candidates=sum(v["candidates"] for v in by_project.values()))
assert set(pools) | empty == seen
result = dict(run=plan["run"], scope="E1 frozen development cohort only", sealed_sha256=digest,
              sources=sources, empty_pools=len(empty), nonempty_pools=len(pools),
              planned_jobs=len(arms)*len(pools), planned_processing=len(arms)*sum(p["n"] for p in pools.values()),
              all_identifiers_and_orders_match=True)
print(json.dumps(result, indent=2, sort_keys=True))
