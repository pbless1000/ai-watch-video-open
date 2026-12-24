#!/usr/bin/env python3
"""
Score detected shot changes (timeline.json "cuts") against a shot test's answer key.
Usage: python score_shots.py answer_key.json results/.../timeline.json
"""
import json
import sys

key = json.load(open(sys.argv[1]))["boundaries"]
found = json.load(open(sys.argv[2]))["cuts"]
tol = {"cut": 0.2, "gradual": 0.7}
used, hits = set(), 0
for b in key:
    match = [i for i, c in enumerate(found) if i not in used and abs(c["t"] - b["t"]) <= tol[b["kind"]]]
    if match:
        i = min(match, key=lambda i: abs(found[i]["t"] - b["t"]))
        used.add(i)
        hits += 1
        print(f"  {b['kind']:<8} true {b['t']:5.2f}s  found {found[i]['t']:5.2f}s ({found[i]['kind']})  OK")
    else:
        print(f"  {b['kind']:<8} true {b['t']:5.2f}s  MISSED")
false = [c for i, c in enumerate(found) if i not in used]
for c in false:
    print(f"  false alarm at {c['t']:.2f}s ({c['kind']})")
print(f"\nshot changes found {hits}/{len(key)} | false alarms {len(false)}")
