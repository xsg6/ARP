"""Check availability of paired development inputs without reading outcomes."""
import hashlib
import json
import math
from pathlib import Path

if not __debug__:
    raise SystemExit("Enable assertions")
ROOT = Path(__file__).resolve().parent.parent / "e1"
PINS = {
    "qwen": "36421acc7a6fac48eb5d8e92f433ec141365af1f892d66f00e22bb9f1712a2fb",
    "deepseek": "fb75cbab0a3b8a888b7ea56c6eed0bae841e4abcb06e14d9f934e2abc01d831a",
}
METHODS = ("light", "multi")
BUGS = {"Codec": 18, "Csv": 15, "Gson": 15, "JacksonCore": 22}
result = {}
names = None
for generator, digest in PINS.items():
    raw = (ROOT / (generator + "_frozen.json")).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == digest
    table = json.loads(raw)
    if names is None:
        names = set(table)
    assert names == set(table) and len(table) == 70
    assert {p:sum(n.startswith(p + "-") for n in table) for p in BUGS} == BUGS
    sizes = []
    for row in table.values():
        n = len(row["light"]["order"])
        sizes.append(n)
        for key in METHODS:
            r = row[key]
            assert len(r["score"]) == n and all(math.isfinite(v) for v in r["score"])
            assert sorted(r["order"]) == list(range(n))
            assert math.isfinite(r["prep"]) and r["prep"] >= 0
    result[generator] = dict(sha256=digest, bugs=len(table), empty=sizes.count(0),
                             requests=sum(sizes), orders=list(METHODS))
print(json.dumps(result, indent=2, sort_keys=True))
