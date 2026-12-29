"""Recompute the G206 descriptive reanalysis with Python 3.10+.
Place this file next to the three public G136 JSON files, then run
python -I -B G206_AUDIT.py. Existing output is compared byte for byte.
"""
from collections import Counter
from fractions import Fraction as F
from itertools import product
from math import comb, lcm
from pathlib import Path
import hashlib
import json

if not __debug__:
    raise RuntimeError("assertions required")
ROOT = Path(__file__).resolve().parent
PINS = {"UNIQUE": "683cd44059b2fccb1c004bcf4c1a249631d447c936345bd3c976535d11c06d76", "RAW": "32a02b152f8c58b99fd234708589b41a589ac011c2e423bd1b4a03819de3ebe9", "TESTS": "c4cf8586f6b8a682a1df9219d4458a36dabf037b6f29ada07c38f39bb471df34"}
PATH = ("G", "G0", "G0B", "RC", "J10")
METRICS = ("mrr", "top1", "top5")
PRIMARY = {"J10__" + x for x in ("G0B", "RC", "J1", "C10x")}
Q = lcm(*range(1, 11))
TOL = F(1, 2 * 10**10) + F(1, 10**14)


def read(name):
    data = (ROOT / ("G136_" + name + ".json")).read_bytes()
    assert hashlib.sha256(data).hexdigest() == PINS[name]
    return json.loads(data, parse_float=F)


def close(a, b):
    assert abs(a - b) <= TOL, (a, b)


def rat(x):
    return [x.numerator, x.denominator]


def exact(w, l):
    assert min(w, l) >= 0 and type(w) is type(l) is int
    n = w + l
    a = min(F(1), F(2 * sum(comb(n, i) for i in range(min(w, l) + 1)), 2**n))
    p = F(1, 2**n)
    b = F()
    for i in range(n + 1):
        if abs(2*i - n) >= abs(w - l):
            b += p
        p = p * (n-i) / (i+1)
    assert p == 0 and a == b
    return a


def flip(ds):
    scale = lcm(*(d.denominator for d in ds))
    ints = [int(scale * d) for d in ds]
    obs = abs(sum(ints))
    total = 2 ** len(ds)
    extreme = sum(abs(sum(x*s for x, s in zip(ints, signs))) >= obs
                  for signs in product((-1, 1), repeat=len(ds)))
    dist = Counter({0: 1})
    for d in ds:
        nxt = Counter()
        for score, n in dist.items():
            nxt[score + d] += n
            nxt[score - d] += n
        dist = nxt
    assert sum(dist.values()) == total
    unscaled_obs = abs(sum(ds))
    assert extreme == sum(v for k, v in dist.items() if abs(k) >= unscaled_obs)
    return F(extreme, total)


def holm(values):
    out = {}
    cur = F()
    for i, k in enumerate(sorted(values, key=values.get)):
        assert 0 <= values[k] <= 1
        cur = max(cur, min(F(1), values[k] * (len(values)-i)))
        out[k] = cur
    alt = {x: x * sum(y >= x for y in values.values()) for x in set(values.values())}
    for k, v in values.items():
        expected = max(val for x,val in alt.items() if x <= v)
        assert out[k] == min(expected, F(1))
    return out


def totals(block):
    n = block["n"]
    assert n > 0
    out = {}
    for name, row in block["methods"].items():
        if name == "random":
            continue
        m, one, five, before = row[:4]
        scale = Q * n
        u = round(m * scale)
        close(m, F(u, scale))
        assert 2 * TOL * scale < 1 and one <= five <= n
        assert all(type(i) == int and i >= 0 for i in (one, five, before))
        assert Q*n//10 <= u <= Q*n and before == sum(row[4:])
        assert one*Q + (five-one)*Q//5 + (n-five)*Q//10 <= u
        assert u <= one*Q + (five-one)*Q//2 + (n-five)*Q//6
        out[name] = (F(u, Q), one, five, before)
    return out


def panel(name, x, t, vals, out):
    base = x["coverage"]["known"]
    n = base["n"]
    assert n == 144 and x["coverage"]["pass"]["n"] == 196
    assert sum(x["total"]) == {"unique": 4798, "raw": 4800}[name]
    assert x["total"][3] == 196 and sum(x["total"][-2:]) == 220
    fields = set(x["strata"]) - {"fit", "validation", "target", "outside"}
    assert len(fields) == 17
    groups = {k: x["strata"][k] for k in sorted(fields) if x["strata"][k]["n"]}
    counts = {k: b["n"] for k, b in groups.items()}
    assert len(groups) == 15 and sum(counts.values()) == n
    agg = totals(base)
    part = {k: totals(g) for k, g in groups.items()}
    assert all(set(agg) == set(a) for a in part.values())
    for method, arm in agg.items():
        assert all(sum(p[method][j] for p in part.values()) == arm[j] for j in range(4))
    effects = {}
    for a in PATH:
        u, i, h, b = agg[a]
        effects[a] = [rat(u/n), i, h, b]
    for j in range(4):
        assert sum(agg[a][j]-agg[b][j] for a,b in zip(PATH[1:],PATH)) == (
            agg[PATH[-1]][j]-agg[PATH[0]][j])
    assert len(x["contrasts"]) == 18 and set(x["contrasts"]) == set(t)
    assert {k for k in t if "p" in t[k]} == {k for k in t if "holm" in t[k]} == PRIMARY
    for pair, c in x["contrasts"].items():
        a, b = pair.split("__")
        check = t[pair]
        assert c["project_count"] == len(groups)
        assert set(check["omitted"]) == set(groups)
        for j, metric in enumerate(METRICS):
            d = agg[a][j] - agg[b][j]
            z = {k: u[a][j]-u[b][j] for k,u in part.items()}
            assert sum(z.values()) == d
            per = [F(z[k], counts[k]) for k in groups]
            pe = sum(per) / len(groups)
            mean = F(d, n)
            omit = {k: F(d - v, n-counts[k]) for k,v in z.items()}
            extra = {}
            if j == 0:
                w, ties, l = c["wtl"]
                assert w+ties+l == n and F(w,90)-F(9*l,10) <= d <= F(9*w,10)-F(l,90)
                close(mean, c["delta"])
                close(pe, c["project_equal"])
                for k in groups:
                    close(omit[k], check["omitted"][k])
                close(min(omit.values()), c["omit"][0])
                close(max(omit.values()), c["omit"][1])
                lo, hi = c["boot"]
                assert -1 <= lo <= hi <= 1
                extra["boot"] = [float(lo), float(hi)]
            else:
                w,l = check["gains_losses"]["1" if j == 1 else "5"]
                ties = n-w-l
                both = agg[a][j]-w
                assert d == w-l and 0 <= both == agg[b][j]-l <= ties
                assert w >= sum(max(0,u) for u in z.values())
                assert l >= sum(max(0,-u) for u in z.values())
            assert ties >= 0
            key = name + "_" + pair + "_" + metric
            assert key not in out
            vals["defect"][key] = exact(w,l)
            vals["project"][key] = flip(per)
            out[key] = dict(wtl=[w, ties, l], mean=rat(mean), project=rat(pe),
                            signs=[sum(x>0 for x in per), sum(x==0 for x in per),
                                   sum(x<0 for x in per)],
                            omit=[rat(min(omit.values())),rat(max(omit.values()))], **extra)
    p4 = {k: vals["defect"][name+"_"+k+"_mrr"] for k in PRIMARY}
    adjusted = holm(p4)
    for k in PRIMARY:
        a,b = k.split("__")
        assert F(*t[k]["p"]) == p4[k] and F(*t[k]["holm"]) == adjusted[k]
        decision = agg[a][0] > agg[b][0] and agg[a][2] >= agg[b][2]
        assert decision == t[k]["meets"]
        out[name + "_" + k + "_mrr"]["original4"] = rat(adjusted[k])
    return effects


def run():
    test = read("TESTS")["tests"]
    vals = {"defect": {}, "project": {}}
    rows = {}
    path = {name: panel(name, read(name.upper()), test[name]["contrasts"], vals, rows)
            for name in ("unique", "raw")}
    assert len(rows) == 108
    joint = holm({(label,k): p for label,v in vals.items() for k,p in v.items()})
    assert len(joint) == 216
    for label, values in vals.items():
        assert set(values) == set(rows)
        adjusted = holm(values)
        for k in rows:
            rows[k][label + "_p"] = [rat(v) for v in
                                    (values[k], adjusted[k], joint[label, k])]
    return dict(path=path, rows=rows)


if __name__ == "__main__":
    payload = (json.dumps(run(), separators=(",", ":"), sort_keys=True)+"\n").encode()
    target = ROOT / "G206_VERIFIED.json"
    if not target.exists():
        with target.open("xb") as fp:
            fp.write(payload)
    assert target.read_bytes() == payload
    print("verified", hashlib.sha256(payload).hexdigest())
