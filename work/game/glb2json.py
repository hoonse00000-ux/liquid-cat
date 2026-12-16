"""Wrap each GLB as base64 inside a JSON file, because the artifact host only serves listed types (.json yes, .glb no).
Usage: python glb2json.py <game_dir> [name ...]   ->   <name>.glb  =>  <name>-glb.json  {"b64": "..."}
With no names it wraps kitchen, cat, mouse and realcat (a missing optional GLB is skipped).
"""
import base64, json, os, sys

d = sys.argv[1]
names = sys.argv[2:] or ["kitchen", "cat", "mouse", "realcat"]
OPTIONAL = {"realcat"}
for name in names:
    src = os.path.join(d, name + ".glb")
    if not os.path.exists(src) and name in OPTIONAL:
        print(name, "missing, skipped")
        continue
    data = open(src, "rb").read()
    out = os.path.join(d, name + "-glb.json")
    with open(out, "w", encoding="ascii") as f:
        json.dump({"b64": base64.b64encode(data).decode("ascii")}, f)
    print(name, len(data), "->", os.path.getsize(out))
